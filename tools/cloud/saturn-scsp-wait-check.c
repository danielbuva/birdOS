/* Exact pinned follow-thread wait loop, with authored counter/restore/stop
 * events. Counts requests only: not real scheduler timing or audio. */
#include <assert.h>
#include <stdint.h>
#include <stdatomic.h>
#include <stdio.h>
typedef uint64_t u64;
typedef uint32_t u32;
#define SCSP_FRACTIONAL_BITS 20
#define FOLLOW_HOLD 0xFFFFFFFFu
static _Atomic u32 follow_from;
static int thread_running, reads, sleeps, zero_reads, restore_read, stop_read, after_restore;
static u64 getM68KCounter(void) {
    ++reads;
    if(reads==restore_read) { atomic_store(&follow_from,201); after_restore=1; return 100ULL<<SCSP_FRACTIONAL_BITS; }
    if(reads==stop_read) thread_running=0;
    u64 base=after_restore?200:100;
    if(reads>zero_reads) base+=16;
    return base<<SCSP_FRACTIONAL_BITS;
}
static void YabThreadUSleep(unsigned us) { assert(us==50); assert(thread_running); ++sleeps; }
static void test(int zeros,int restore,int stop,int wanted_sleep,u64 wanted_pre,u64 wanted_cycle) {
    reads=sleeps=after_restore=0; zero_reads=zeros; restore_read=restore; stop_read=stop; thread_running=1; atomic_store(&follow_from,0);
    u64 m68k_integer_part=0, pre_m68k_cycle=100, m68k_inc=8; int frame=0; const int samplecnt=256;
#include "scsp-wait.inc"
    assert(pre_m68k_cycle==wanted_pre && m68k_cycle==wanted_cycle);
    assert(atomic_load(&follow_from)==0);
    if(restore) { assert(m68k_inc==200 && frame==0); }
#ifdef BIRD_CANDIDATE
    assert(sleeps==wanted_sleep);
#else
    (void)wanted_sleep; assert(!sleeps);
#endif
    printf("timeline reads=%d stop=%d pre=%llu cycle=%llu restore_inc=%llu sleep_requests=%d\n",reads,!thread_running,(unsigned long long)pre_m68k_cycle,(unsigned long long)m68k_cycle,(unsigned long long)m68k_inc,sleeps);
}
int main(void) {
    test(63,0,0,0,100,16);
    test(64,0,0,1,100,16);
    test(80,0,0,17,100,16);
    test(80,0,64,0,100,0);
    // 64 idle reads, restore, then 63 reads on the restored counter.
    test(128,65,0,1,200,16);
    puts("SATURN_SCSP_WAIT_OK"); return 0;
}
