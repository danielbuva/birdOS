/* Actual pinned PipeWire deadline adjustment for ordinary quantum changes. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#ifndef __aarch64__
#error This baseline observation requires the tested ARM64 conversion behavior
#endif
struct state {uint64_t next_time;uint32_t rate;};
static __attribute__((noinline)) uint64_t adjust(uint64_t next,uint32_t rate,unsigned old,unsigned now,double corr){
    struct state s={next,rate},*state=&s;
    int32_t diff=(int32_t)(old-now);
#include "wake-expression.inc"
    return state->next_time;
}
int main(void){
    volatile unsigned quantum[]={64,128,256,512,1024};
    volatile unsigned rates[]={44100,48000};
    volatile double corrections[]={.999,1.0,1.001};
    unsigned cases=0,changes=0,reference_mismatches=0;
    const uint64_t next=1000000000000ULL;
    for(unsigned r=0;r<2;r++)for(unsigned c=0;c<3;c++)for(unsigned i=0;i<5;i++)for(unsigned j=0;j<5;j++){
        unsigned old=quantum[i],now=quantum[j],rate=rates[r];double corr=corrections[c];
        uint64_t expected=next;
        if(now>old){expected-=(uint64_t)((double)(now-old)/corr*1e9/rate);changes++;}
        uint64_t actual=adjust(next,rate,old,now,corr);cases++;
        if(actual!=expected)reference_mismatches++;
#ifdef BIRD_CANDIDATE
        assert(actual==expected);
#else
        // Baseline's negative float-to-unsigned conversion is undefined in C.
        // Verify this specific emitted ARM64 implementation, not every host.
        assert(actual==next);
#endif
    }
    printf("WAKE_ADJUST_OK cases=%u increases=%u reference_mismatches=%u\n",cases,changes,reference_mismatches);
}
