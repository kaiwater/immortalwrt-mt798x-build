"""Input >=3 paired runs in RC2 RC3 order. No AP actions."""
import sys,json,statistics as st
from pathlib import Path
args=sys.argv[1:]
if len(args)<6 or len(args)%2:sys.exit('usage: python3 compare.py RC2dir RC3dir ... (>=3 pairs)')
runs=[json.loads((Path(d)/'summary.json').read_text()) for d in args]
for i,r in enumerate(runs):
    if not (r['status']=='PASS' and r['case']=='series' and r['mode']=='sae' and
            r['rounds']==r['sae_traced']==r['join_ms']['n'] and len(r['freqs'])==1 and
            r['freqs'][0] and r['metrics']['cpu'].get('n',0)>=10 and
            (r['identity']['rev']=='r0+38578-910bfbd0304')==bool(i%2)):
        sys.exit('REVIEW: incomplete evidence or ordering at '+args[i])
    for k in ['ap','radio','freqs','rounds','interval','idle']:
        if r[k]!=runs[0][k]:sys.exit('REVIEW: mismatch '+k)
    for k in ['kernel','board','fw']:
        if r['identity'][k]!=runs[0]['identity'][k]:sys.exit('REVIEW: mismatch '+k)
    if r['identity']!=runs[i%2]['identity']:sys.exit('REVIEW: build drift')
if runs[0]['identity']['ko']==runs[1]['identity']['ko']:sys.exit('REVIEW: same module')
for k in ['cpu','cpu0','cpu1','cpu_softirq','MemAvailable','SUnreclaim','Slab','ping','join_ms']:
    for stat in (['p50','p95'] if k in ('ping','join_ms') else ['avg']):
        x=[(r if k=='join_ms' else r['metrics'])[k][stat] for r in runs]
        diff=[round(b-a,3) for a,b in zip(x[::2],x[1::2])]
        print(k,stat,'RC2',st.median(x[::2]),'RC3',st.median(x[1::2]),'paired deltas',diff,'median',st.median(diff))
