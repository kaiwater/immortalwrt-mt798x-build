import unittest,tempfile,json,types,subprocess,sys
from pathlib import Path
from unittest.mock import patch
import qa
def raw(boot='B',up=100,t=100,log=''):
    return f"{boot}\n{up} 0\n3 7 1 15\n"+''.join(f"cpu{i} {t} 0 0 {3*t} 0 0 0 0\n" for i in ('',0,1))+"MemTotal: 240000 kB\nMemAvailable: 60000 kB\nSlab: 4000 kB\nSUnreclaim: 3000 kB\nLOG\n"+log
class Tests(unittest.TestCase):
    def setUp(self):
        qa.a=types.SimpleNamespace(case='cache',mode='sae',ap='a',rc2=None)
        qa.review=[]
    def test_cpu(self):
        v=qa.usage(qa.parse(raw())[2],qa.parse(raw(t=200))[2])
        self.assertEqual(v['cpu1'],25)
    def test_board(self):
        with patch.object(qa,'ssh',return_value='\n'.join(['6.12.122','r0+38578-910bfbd0304','cmcc,rax3000me-256m',qa.KO]+qa.FW+['3','1'])):
            self.assertEqual(qa.identity()['ko'],qa.KO)
            qa.a.ap='d'
            with self.assertRaises(qa.Stop):qa.identity()
    def test_monitor(self):
        for bad in [raw('C'),raw(log='[1] BUG: simulated'),raw(up=20),raw().replace('3 7 1','4 7 1')]:
            with patch.object(qa,'ping',return_value=1),patch.object(qa,'ssh',side_effect=[raw(),bad]),patch.object(qa,'emit'):
                w=qa.Watch();w.sample()
                with self.assertRaises(qa.Stop):w.sample()
    def test_cache(self):
        qa.watch=types.SimpleNamespace(wait=lambda _:None)
        for mark,review in [([],True),(['CACHE'],False),(['CACHE','SAE'],True),(['SAE'],True)]:
            qa.review=[]
            x=qa.Sta.__new__(qa.Sta);x.b='dummy';x.freq=2412
            x.ask=lambda _:x.b;x.ok=lambda _:None;x.verified=lambda:True
            with patch.object(qa,'markers',side_effect=[[],mark]),patch.object(qa,'emit'):x.connect(1)
            self.assertEqual(bool(qa.review),review)
    def test_ab(self):
        with tempfile.TemporaryDirectory() as d:
            dirs=[]
            for i in range(6):
                p=Path(d)/str(i);p.mkdir();dirs.append(str(p))
                r=dict(status='PASS',case='series',mode='sae',ap='a',rounds=20,idle=30,interval=5,
                    sae_traced=20,join_ms=dict(n=20,p50=100,p95=200),freqs=[2412],radio='x',
                    identity=dict(rev='r0+38578-910bfbd0304' if i%2 else 'old',ko=str(i%2),kernel='k',board='b',fw=[]),
                    metrics={k:dict(n=30,avg=20,p50=20,p95=25) for k in 'cpu cpu0 cpu1 cpu_softirq MemAvailable SUnreclaim Slab ping'.split()})
                (p/'summary.json').write_text(json.dumps(r))
            def compare():return subprocess.run([sys.executable,'compare.py']+dirs,capture_output=True).returncode
            self.assertEqual(compare(),0)
            r['freqs']=[5180];(p/'summary.json').write_text(json.dumps(r))
            self.assertNotEqual(compare(),0)
if __name__=='__main__':unittest.main()
