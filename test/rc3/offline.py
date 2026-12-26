"""Execute selected hash-pinned RC3 functions locally with fake time, lock and timer."""
import hashlib, subprocess, pathlib, tempfile, sys
def read(path, expected):
    data=pathlib.Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:
        raise SystemExit("SKIP: B1 source hash mismatch, check file version or CRLF")
    return data.decode('latin1').splitlines()
s=read(sys.argv[1],"f2f727bea0421393c98854fa1e7388b6a325a253b4b2c1b0b72ae3733fa8a5d4")
h=read(sys.argv[2],"b7de9e7d225ee2f71df1a7299591e9cc253498ba2480a728a42c08bc26b3265f")
def fn(start):
    return '\n'.join(s[start-1:s.index('}',start)+1])+'\n'
c=r"""
#include <string.h>
#include <assert.h>
#include <stdio.h>
#define IN
#define VOID void
#define TRUE 1
#define FALSE 0
#define MAC_ADDR_LEN 6
#define COPY_MAC_ADDR(a,b) memcpy(a,b,6)
#define RTMPEqualMemory(a,b,n) (!memcmp(a,b,n))
#define N 8
#define WTBL_MAX_NUM(x) N
#define SAE_ACCEPTED_TIMEOUT 30000UL
#define SAE_EXPIRY_SCAN_INTERVAL 100UL
#define NdisAcquireSpinLock(x) do {assert(!locked); locked=1;} while(0)
#define NdisReleaseSpinLock(x) do {assert(locked); locked=0;} while(0)
#define NdisGetSystemUpTime(x) do {assert(locked); *(x)=tick;} while(0)
#define MTWF_DBG(...)
typedef unsigned int UINT32,UINT16,BOOLEAN;
typedef unsigned char UCHAR;
typedef unsigned long ULONG;
enum {SAE_ACCEPTED,SAE_COMMITTED,SAE_CONFIRMED,SAE_NOTHING};
typedef struct A {int valid,state,destroying,consumed,removable,pmkid_valid,sae_retry_timer;
 UINT32 auth_gen; ULONG accepted_at; UCHAR own_mac[6],peer_mac[6];struct A *same_mac_ins;} SAE_INSTANCE;
typedef struct {int pAd;UINT32 total_ins,pending_reclaim,sae_anti_clogging_threshold;
 ULONG last_expiry_scan;SAE_INSTANCE sae_ins[N];} SAE_CFG;
static SAE_CFG cfg;
static int locked,stops,inject;
static ULONG tick;
#define a cfg.sae_ins
static void check(void){
 unsigned p=0,t=0;
 for(int i=0;i<N;i++){t+=a[i].valid;p+=a[i].valid&&a[i].destroying==1;}
 assert(p==cfg.pending_reclaim&&t==cfg.total_ins&&p<=t);
}
static void reset(int n){
 assert(!locked);memset(&cfg,0,sizeof cfg);cfg.pAd=1;cfg.total_ins=n;tick=1;stops=0;
 for(int i=0;i<n;i++)a[i]=(SAE_INSTANCE){.auth_gen=i+1,.valid=1,.state=SAE_ACCEPTED,
 .accepted_at=1,.pmkid_valid=1,.sae_retry_timer=i};
 check();
}
"""
c+='\n'.join(h[430:444])+'\n'+fn(721)+fn(731)+fn(750)+fn(777)
c+=r"""
static void RTMPShutdownTimer(int *t){
 assert(!locked&&a[*t].destroying==2);stops++;check();
 locked=1;
 assert(!sae_take_reclaim_locked(&cfg,&a[*t]));
 if(inject){sae_mark_reclaim_locked(&cfg,&a[0]);inject=0;}
 check();locked=0;
}
static void sae_free_instance_locked(SAE_INSTANCE *p){
 assert(locked&&p->valid&&p->destroying==2);
 memset(p,0,sizeof *p);cfg.total_ins--;check();
}
"""
c+=fn(840)+fn(519)+fn(1071)
c+=r"""
int main(void){
 reset(0);assert(!sae_reap_pending(&cfg,2,0));tick=2;assert(!sae_reap_pending(&cfg,2,0));
 assert(cfg.last_expiry_scan==1&&!stops);puts("PASS idle fast return");
 reset(1);tick=30001;assert(!sae_reap_pending(&cfg,2,1));tick++;
 assert(!sae_reap_pending(&cfg,2,0));assert(sae_instance_expired_locked(a,tick));
 assert(sae_reap_pending(&cfg,2,1)==1);check();puts("PASS expiry and forced scan");
 reset(N);locked=1;sae_mark_reclaim_locked(&cfg,&a[5]);sae_mark_reclaim_locked(&cfg,&a[5]);
 check();locked=0;inject=1;assert(sae_reap_pending(&cfg,2,0)==1);check();
 assert(cfg.pending_reclaim==1&&sae_reap_pending(&cfg,2,0)==1);
 puts("PASS double mark, exclusive take, lower-slot mark while unlocked");
 reset(N);tick=30002;assert(sae_reap_pending(&cfg,2,0)==2);check();
 assert(cfg.pending_reclaim==N-2&&delete_all_removable_sae_instance(&cfg));
 assert(!cfg.total_ins&&stops==N);puts("PASS budget and full expiry drain");
 reset(N);a[4].removable=1;assert(delete_all_removable_sae_instance(&cfg));
 assert(cfg.total_ins==N-1&&stops==1);check();puts("PASS full table retains active slots");
 reset(N);assert(sae_using_anti_clogging(&cfg));cfg.sae_anti_clogging_threshold=2;
 a[0].state=SAE_COMMITTED;assert(!sae_using_anti_clogging(&cfg));a[1].state=SAE_CONFIRMED;
 assert(sae_using_anti_clogging(&cfg));puts("PASS threshold 0/1/2 open");
 for(int i=0;i<2;i++){
 reset(2);locked=1;UCHAR z[6]={0};a[i].same_mac_ins=&a[1-i];a[1-i].same_mac_ins=&a[i];
 a[i].state=SAE_COMMITTED;assert(!sae_pick_pmk_cache_locked(&cfg,z,z,tick));
 assert(sae_pick_search_same_mac_locked(&cfg,&a[1-i],tick)==&a[i]);
 a[i].state=SAE_ACCEPTED;assert(!sae_pick_pmk_cache_locked(&cfg,z,z,tick));
 a[i].accepted_at=0;tick=30001;assert(!sae_pick_pmk_cache_locked(&cfg,z,z,tick));
 assert(sae_pick_pmk_cache_locked(&cfg,z,z,tick)==&a[1-i]);check();locked=0;}
 puts("PASS cache ambiguity both orders and subsequent unique lookup");
}
"""
with tempfile.TemporaryDirectory() as d:
    exe=d+'/test'
    subprocess.run(['cc','-std=c11','-O0','-x','c','-','-o',exe],input=c.encode('latin1'),check=True)
    subprocess.run([exe],check=True)
