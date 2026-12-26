#!/usr/bin/env python3
"""RC3 QA. Runs as the unprivileged SSH account. No credential logging."""
import argparse, json, os, re, socket, subprocess as sp, tempfile, time, math, statistics as st
import warnings, sys, getpass, hashlib, signal, threading, datetime, urllib.request, base64
from pathlib import Path
warnings.simplefilter('error',getpass.GetPassWarning)
M=time.monotonic
# Test bench mapping. Override AP IPs/SSH/MGMT interface with environment
# variables; defaults are RFC 5737 documentation addresses and common ifnames.
AP_MAP={"a":{"label":"AP-A","ip":os.environ.get("QA_AP_A_IP","192.0.2.11"),"board":"rax3000me"},
        "d":{"label":"AP-D","ip":os.environ.get("QA_AP_D_IP","192.0.2.12"),"board":"wr30u"}}
SSH_USER=os.environ.get("QA_SSH_USER","root")
SSH_BIND=os.environ.get("QA_SSH_BIND")
MGMT_IF=os.environ.get("QA_MGMT_IF","eno1")
KO="344153b4f9da5cb63b908130e43f1646be960e103db49907062de167b12d0056"
FW=["4066ca3118a0b550dbd7d36aa9bd33725a1a2fc4dfb569ae806cc90ee8a1e2e3",
"0284e9639ddf861392562b0c68bc9830f0dd819a677728966148afaf6bb7e766",
"44d78cb3c8a5b51a7f2647b249eb109e773e1b7c4aa580ecfc54a6c1beeb1d65"]
META="""uname -r
ubus call system board | jsonfilter -e '@.release.revision'
cat /tmp/sysinfo/board_name
sha256sum "$(find /lib/modules/$(uname -r) -name mt_wifi.ko |head -1)" /lib/firmware/WIFI_RAM_CODE_MT7981.bin /lib/firmware/7981_WACPU_RAM_CODE_release.bin /lib/firmware/mt7981_patch_e1_hdr.bin | awk '{print $1}'
uci -q get system.@system[0].conloglevel
grep -c '^mt_wifi ' /proc/modules
"""
SAMPLE="""cat /proc/sys/kernel/random/boot_id /proc/uptime /proc/sys/kernel/printk
grep '^cpu' /proc/stat
grep -E '^(MemAvailable|Slab|SUnreclaim|MemTotal):' /proc/meminfo
echo LOG
dmesg | grep -Ei 'Oops:|Kernel panic|BUG:|soft lockup|rcu.*stall|Out of memory:|oom-kill|mcu.*(timeout|timed out)|SAE deinit waiting|invalid status code|4Way-MSG1|callbacks suppressed' || :
"""
FATAL=re.compile(r'Oops:|Kernel panic|BUG:|soft lockup|rcu.*stall|Out of memory:|oom-kill|mcu.*(timeout|timed out)',re.I)
class Stop(Exception): pass
def need(x,msg):
    if not x: raise Stop(msg)
def run(*argv,timeout=12):
    p=sp.run(argv,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=timeout)
    need(p.returncode==0,'command failed: '+argv[0])
    return p.stdout.decode(errors='replace').strip()
def ssh(cmd):
    args=['ssh','-T']
    if SSH_BIND: args+=['-b',SSH_BIND]
    args+=['-oBatchMode=yes','-oStrictHostKeyChecking=yes','-oConnectTimeout=4',
        '-oClearAllForwardings=yes',SSH_USER+'@'+ip,cmd]
    return run(*args)
def pct(xs,q):
    return sorted(xs)[math.ceil(q*len(xs))-1] if xs else None
def emit(kind,**values):
    row=dict(ts=datetime.datetime.now(datetime.timezone.utc).isoformat(),kind=kind,**values)
    with lock:
        with (folder/'events.jsonl').open('a') as f: print(json.dumps(row),file=f)
        if kind!='sample': print(json.dumps(row),flush=True)
def identity():
    s=ssh(META).splitlines()
    need(len(s)==9,'metadata incomplete (check build revision and module file)')
    expected=AP_MAP[a.ap]['board']
    need(expected in s[2].lower(),'board mismatch')
    need(s[4:7]==FW and s[7:]==['3','1'],'firmware / conloglevel / driver mismatch')
    if a.rc2:
        need(a.rc2[0]!='r0+38578-910bfbd0304' and s[1]==a.rc2[0] and s[3]==a.rc2[1],'RC2 identity mismatch')
    else:
        need(s[0:2]==['6.12.122','r0+38578-910bfbd0304'] and s[3]==KO,'RC3 identity mismatch')
    return dict(kernel=s[0],rev=s[1],board=s[2],ko=s[3],fw=s[4:7])
def parse(raw):
    pre,sep,log=raw.partition('\nLOG')
    need(sep,'snapshot incomplete')
    lines=pre.splitlines()
    need(lines[2].split()==['3','7','1','15'],'printk drift')
    cpu={}; mem={}
    for line in lines[3:]:
        fields=line.split()
        if line.startswith('cpu'):
            v=list(map(int,fields[1:9]));cpu[fields[0]]=v
        else: mem[fields[0][:-1]]=int(fields[1])
    need(len(cpu)>=3 and len(mem)==4,'incomplete proc')
    return lines[0],float(lines[1].split()[0]),cpu,mem,log.strip().splitlines()
def usage(old,new):
    result={}
    for k,v in new.items():
        d=[y-x for x,y in zip(old[k],v)]
        total=sum(d)
        if total>0:
            result[k]=round(100*(total-d[3]-d[4])/total,3)
            result[k+'_softirq']=round(100*d[6]/total,3)
    return result
def ping():
    try:
        r=run('ping','-n','-I',MGMT_IF,'-c','1','-W','1',ip,timeout=3)
        return float(re.search(r'time[=<]([\d.]+)',r).group(1))
    except Exception: return None
class Watch:
    def __init__(self):
        self.prev=None;self.seen=set();self.bad=0;self.hot=0;self.low=0
        self.halt=threading.Event();self.failure=None;self.rows=[];self.errors=0
    def sample(self):
        p=ping()
        boot,up,cpu,mem,logs=parse(ssh(SAMPLE))
        old=self.prev; metrics={}
        if old:
            need(old[0]==boot and up>=old[1],'unexpected reboot')
            metrics=usage(old[2],cpu)
        self.prev=boot,up,cpu
        for line in logs:
            key=hashlib.sha256(line.encode()).digest()
            if key in self.seen:continue
            self.seen.add(key)
            fatal=FATAL.search(line)
            label='kernel-fatal' if fatal else next((k for k in ('SAE deinit waiting','invalid status code','4Way-MSG1','callbacks suppressed') if k.lower() in line.lower()),'other')
            emit('kernel',event=label,baseline=not bool(old))
            need(not fatal,'kernel event, inspect dmesg locally')
        row=dict(t=M(),up=up,ping=p,**mem,**metrics)
        self.rows.append(row);emit('sample',**row)
        self.bad=self.bad+1 if p is None else 0
        need(self.bad<3,'three wired ping failures')
        now=M()
        self.hot=(self.hot or now) if metrics.get('cpu',0)>=90 else 0
        self.low=(self.low or now) if mem['MemAvailable']<mem['MemTotal']*.05 else 0
        need(not self.hot or now-self.hot<120,'CPU >=90% sustained')
        need(not self.low or now-self.low<300,'available memory <5% sustained')
    def start(self):
        self.sample()
        def loop():
            missed=0;due=M()
            while True:
                due+=a.interval
                if self.halt.wait(max(0,due-M())):return
                try:
                    self.sample();missed=0
                except Exception as e:
                    missed+=1;self.errors+=1
                    emit('gap',error=type(e).__name__)
                    if missed>=3 or (isinstance(e,Stop) and not str(e).startswith('command failed')):
                        self.failure=str(e) if isinstance(e,Stop) else 'SSH collection failed'
                        self.halt.set();return
                due=max(M(),due)
        self.thread=threading.Thread(target=loop,daemon=True);self.thread.start()
    def wait(self,n):
        if self.halt.wait(n):raise Stop(self.failure or 'stopped')
    def end(self):
        self.halt.set();self.thread.join()
        need(not self.failure,self.failure)
        self.sample()
        if self.errors:review.append('SSH gaps')
        if any(y['t']-x['t']>a.interval*2+3 for x,y in zip(self.rows,self.rows[1:])):review.append('sampling gap')
        if any(r['ping'] is None for r in self.rows):review.append('ping loss')
        if a.case=='soak':
            if self.rows[-1]['up']-self.rows[0]['up']<3600*a.hours-2: review.append('short uptime window')
            n=max(1,len(self.rows)//10)
            for key in ['MemAvailable','SUnreclaim']:
                first,last=[st.median(x[key] for x in chunk) for chunk in (self.rows[:n],self.rows[-n:])]
                emit('trend',metric=key,first_kib=first,last_kib=last)
                if (key=='MemAvailable' and first-last>self.rows[0]['MemTotal']*.15) or (key=='SUnreclaim' and last-first>8192):
                    review.append(key+' trend')
            if a.hours<24:review.append('soak smoke only')
def ks():
    n=len(run('pgrep','-x','kismet').splitlines())
    need(run('systemctl','is-active','kismet')=='active' and n==1,'Kismet service/process')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):return None
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    base='http://127.0.0.1:'+str(a.port)
    with op.open(base+'/',timeout=5) as r:need(r.status==200,'HTTP')
    auth=getpass.getpass('Kismet username:password (hidden, local only): ')
    req=urllib.request.Request(base+'/datasource/all_sources.json',headers={'Authorization':'Basic '+base64.b64encode(auth.encode()).decode()})
    with op.open(req,timeout=5) as r: data=json.load(r)
    count=sum(x.get('kismet.datasource.running') in (True,1,'1') for x in data)
    emit('kismet',process=n,web=200,running=count,listed=len(data))
    need(count==len(data)==6,'Kismet sources')
def markers():
    return Path('/run/rc3qa/markers').read_text().splitlines()
class Sta:
    def __init__(self):
        need(a.iface and re.fullmatch(r'wl[\w]{1,13}',a.iface),'specify dedicated --iface')
        self.id=None
        self.tmp=tempfile.TemporaryDirectory(dir='/tmp')
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        self.sock.settimeout(4);self.sock.bind(self.tmp.name+'/s')
        self.sock.connect('/run/rc3qa/ctrl/'+a.iface)
    def ask(self,msg):
        self.sock.send(msg.encode())
        reply=self.sock.recv(65536).decode(errors='replace').strip()
        need(not reply.startswith(('FAIL','UNKNOWN')),'supplicant rejected '+msg.split()[0])
        return reply
    def ok(self,msg):need(self.ask(msg)=='OK','unexpected ctrl status')
    def status(self):
        return dict(x.split('=',1) for x in self.ask('STATUS').splitlines() if '=' in x)
    def config(self):
        need(self.ask('PING')=='PONG' and len(self.ask('LIST_NETWORKS').splitlines())==1,'dedicated ctrl must start empty')
        ssid=getpass.getpass('SSID (hidden): ').encode()
        self.b=getpass.getpass('Target BSSID (hidden): ').strip().lower()
        need(re.fullmatch(r'(?:[0-9a-f]{2}:){5}[0-9a-f]{2}',self.b) and 1<=len(ssid)<=32,'SSID/BSSID format')
        need(self.b in ssh("for f in /sys/class/net/ra*/address; do cat \"$f\"; done").lower().splitlines(),'BSSID not on target AP')
        pw=getpass.getpass('Test WLAN passphrase (hidden): ')
        need(8<=len(pw.encode())<=63 and not any(c in pw for c in '\x00\n\r"\\'),'use supported 8-63 byte passphrase')
        self.id=self.ask('ADD_NETWORK');need(self.id.isdigit(),'ADD_NETWORK')
        sae=a.mode=='sae'
        fields={'ssid':ssid.hex(),'bssid':self.b,'proto':'RSN','key_mgmt':'SAE' if sae else 'WPA-PSK',
                'ieee80211w':'2' if sae else '1','psk':'"'+pw+'"'}
        if a.freq:fields['scan_freq']=str(a.freq)
        for k,v in fields.items():self.ok(f'SET_NETWORK {self.id} {k} {v}')
        self.tag=hashlib.sha256((self.b+str(a.freq)+a.iface).encode()).hexdigest()[:16]
    def close(self):
        try:
            if self.id is not None and self.id.isdigit():
                self.ok('REMOVE_NETWORK '+self.id)
                self.ok('PMKSA_FLUSH')
        finally:
            self.sock.close();self.tmp.cleanup()
    def verified(self):
        v=self.status()
        if v.get('wpa_state')!='COMPLETED':return False
        need(v.get('bssid','').lower()==self.b and v.get('id')==self.id,'wrong BSSID/network')
        need(v.get('key_mgmt') in (('SAE','SAE-EXT-KEY') if a.mode=='sae' else ('WPA2-PSK','WPA2-PSK-SHA256')),'wrong negotiated AKM')
        if a.mode=='sae':
            need(v.get('pmf','1')!='0','PMF disabled')
            if 'pmf' not in v and 'mgmt_group_cipher' not in v and 'pmf evidence missing' not in review:
                review.append('pmf evidence missing')
        self.freq=int(v.get('freq',0))
        if a.freq:need(self.freq==a.freq,'frequency changed')
        return True
    def down(self):
        self.ok('DISCONNECT')
        for _ in range(50):
            if self.status().get('wpa_state') in ('DISCONNECTED','INACTIVE'):return
            watch.wait(.1)
        raise Stop('disconnect timeout')
    def connect(self,i,flush=False,first=False):
        if flush:self.ok('PMKSA_FLUSH')
        before=self.b in self.ask('PMKSA').lower()
        if flush:need(not before,'client cache not empty')
        offset=len(markers());start=M()
        self.ok('SELECT_NETWORK '+self.id if first else 'RECONNECT')
        while not self.verified():
            need(M()-start<25,'association timeout')
            watch.wait(.1)
        ms=round(1000*(M()-start),2)
        watch.wait(1);need(self.verified(),'early disconnect')
        events=markers()[offset:]
        evidence='SAE' if 'SAE' in events else ('CACHE' if 'CACHE' in events and before else 'unknown')
        emit('join',index=i,elapsed_ms=ms,cache_pre=before,cache_post=self.b in self.ask('PMKSA').lower(),
             evidence=evidence,freq=self.freq,disconnects=events.count('DOWN'))
        if 'DOWN' in events:review.append('transient disconnect')
        cache_first = ('CACHE' in events and ('SAE' not in events or events.index('CACHE') < events.index('SAE')))
        if cache_first and 'SAE' in events:review.append('ambiguous trace')
        if flush and 'CACHE' in events and 'SAE' not in events:review.append('unexpected cache marker')
        if a.mode=='sae' and (flush or first) and evidence!='SAE':review.append('full SAE trace unconfirmed')
        if a.case=='cache' and i and evidence!='CACHE':review.append('cache reuse unconfirmed')
    def hold(self,seconds):
        start=len(markers());end=M()+seconds
        while M()<end:
            need(self.verified(),'STA lost association');watch.wait(min(1,max(0,end-M())))
        need('DOWN' not in markers()[start:],'disconnect during hold')
def recover(sta):
    action=a.case
    need(not a.rc2 and a.confirm==action+'-'+a.ap,'explicit --confirm required')
    old=watch.prev[0];watch.end()
    start=M();offset=len(markers())
    emit('maintenance',action=action)
    try:ssh('wifi reload' if action=='reload' else 'reboot')
    except (Stop,sp.TimeoutExpired):
        if action=='reload':raise
    saw=False
    while M()-start<240:
        time.sleep(2)
        if not sta.verified():saw=True
        try:boot=ssh('cat /proc/sys/kernel/random/boot_id')
        except (Stop,sp.TimeoutExpired):continue
        if action=='reload':need(boot==old,'reload rebooted AP')
        if (boot!=old if action=='reboot' else saw or 'DOWN' in markers()[offset:]) and sta.verified() and ping() is not None:
            need(identity()==meta,'identity changed');emit('recovered',elapsed_s=round(M()-start,1))
            w=Watch();w.sample()
            start2=len(markers())
            for _ in range(30):time.sleep(1);need(sta.verified(),'unstable recovery')
            need('DOWN' not in markers()[start2:],'recovery disconnect');w.sample();return
    raise Stop('no confirmed recovery within window')
def active():
    sta=Sta()
    try:
        sta.config()
        emit('radio',tag=sta.tag)
        watch.start()
        watch.wait(a.idle)
        sta.connect(0,True,True)
        if a.case in ('reload','reboot'):return recover(sta)
        if a.case=='hold':sta.hold(a.hold)
        if a.case=='expiry':
            sta.down();emit('pause',seconds=315);watch.wait(315);sta.connect(1,True)
        if a.case in ('series','cache','mixed'):
            emit('begin',t=M())
            for i in range(1,a.rounds+1):
                sta.down();watch.wait(3);sta.connect(i,a.case!='cache')
                sta.hold(2)
            emit('finish',t=M())
        sta.hold(5);watch.end()
    finally:
        watch.halt.set()
        sta.close()
def summary():
    rows=[json.loads(x) for x in (folder/'events.jsonl').read_text().splitlines()]
    samples=[x for x in rows if x['kind']=='sample']
    def stats(vals):
        return dict(n=len(vals),avg=round(st.mean(vals),3),p50=pct(vals,.5),p95=pct(vals,.95),p99=pct(vals,.99),peak=max(vals)) if vals else {}
    def get(key,items):return stats([x[key] for x in items if x.get(key)!=None])
    def ts(kind,default):return next((x['t'] for x in rows if x['kind']==kind),default)
    begin=ts('begin',0);end=ts('finish',float('inf'))
    perf=[y for x,y in zip(samples,samples[1:]) if begin<=x['t']<y['t']<=end]
    joins=[x for x in rows if x['kind']=='join' and x['index']]
    return dict(case=a.case,ap=a.ap,mode=a.mode,interval=a.interval,rounds=a.rounds,idle=a.idle,
        identity=meta,radio=next((x['tag'] for x in rows if x['kind']=='radio'),None),
        freqs=sorted(set(x['freq'] for x in joins)),samples=len(samples),
        join_ms=get('elapsed_ms',joins),metrics={k:get(k,perf) for k in ['cpu','cpu0','cpu1','cpu_softirq','MemAvailable','SUnreclaim','Slab','ping']},
        loss=sum(x['ping']==None for x in samples),sae_traced=sum(x['evidence']=='SAE' for x in joins))
def main():
    global ip,watch,meta
    if a.case=='kismet':ks();return
    ip=AP_MAP[a.ap]['ip']
    need('dev '+MGMT_IF in run('ip','route','get',ip),'route must use '+MGMT_IF)
    meta=identity();emit('identity',**meta)
    watch=Watch()
    if a.case=='pre':watch.sample();need(watch.rows[-1]['ping']!=None,'wired ping')
    elif a.case=='soak':
        watch.start();watch.wait(3600*a.hours);watch.end()
    else:
        need(sys.stdin.isatty(),'interactive terminal required')
        need(a.mode=='sae' or a.case in ('mixed','hold'),'select SAE for this case')
        active()
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('case',choices='pre kismet soak series cache expiry mixed hold reload reboot'.split())
    p.add_argument('--ap',choices=AP_MAP,default='a')
    p.add_argument('--rc2',nargs=2,metavar=('REV','KO_SHA256'))
    p.add_argument('--mode',choices=['psk','sae'],default='sae')
    p.add_argument('--iface');p.add_argument('--freq',type=int)
    p.add_argument('--rounds',type=int,default=20,choices=range(1,31))
    p.add_argument('--idle',type=int,default=30)
    p.add_argument('--hours',type=float,default=24)
    p.add_argument('--interval',type=int);p.add_argument('--port',type=int,default=2501)
    p.add_argument('--confirm');p.add_argument('--hold',type=int,default=600)
    a=p.parse_args()
    if os.geteuid()==0: p.error('run as an unprivileged user')
    if a.case=='series' and a.rounds<15:p.error('series requires 15-30 rounds')
    if a.interval is None:a.interval=60 if a.case=='soak' else 5
    if not(3<=a.interval<=120 and 0<a.hours<=48 and 0<=a.idle<=600 and 10<=a.hold<=172800):p.error('timing bounds')
    if a.case in ('reload','reboot') and (a.rc2 or a.confirm!=a.case+'-'+a.ap):p.error('explicit --confirm ACTION-AP required on RC3')
    if a.case=='kismet' and not sys.stdin.isatty():p.error('use terminal')
    os.umask(0o077);lock=threading.Lock();review=[];meta={}
    folder=Path('runs')/(time.strftime('%Y%m%d-%H%M%S')+'-'+a.ap+'-'+a.case+'-'+str(os.getpid()))
    folder.mkdir(parents=True);print(folder,flush=True)
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(130))
    import fcntl
    guard=open(Path('runs')/('.'+('radio' if a.case not in ('pre','soak','kismet') else a.ap+'-'+a.case)+'.lock'),'a')
    try:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        main()
        outcome='REVIEW' if review else 'PASS'
    except (Exception,KeyboardInterrupt,SystemExit) as e:
        outcome='FAIL'
        emit('error',detail=str(e) if isinstance(e,Stop) else type(e).__name__)
    emit('result',status=outcome,reasons=sorted(set(review)))
    report=dict(summary(),status=outcome,reasons=sorted(set(review)))
    (folder/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    sys.exit({'PASS':0,'REVIEW':2,'FAIL':1}[outcome])
