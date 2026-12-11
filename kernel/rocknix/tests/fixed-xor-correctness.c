
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
#define __maybe_unused __attribute__((unused))
struct xor_block_template {
 struct xor_block_template *next;
 const char *name;
 int speed;
 void (*do_2)(unsigned long, unsigned long *, const unsigned long *);
 void (*do_3)(unsigned long, unsigned long *, const unsigned long *, const unsigned long *);
 void (*do_4)(unsigned long, unsigned long *, const unsigned long *, const unsigned long *, const unsigned long *);
 void (*do_5)(unsigned long, unsigned long *, const unsigned long *, const unsigned long *, const unsigned long *, const unsigned long *);
};
#include "generic-xor.h"
static unsigned long data[5][1026], before[5][1026], expected[1026];
static uint64_t state=0x76543210abcdef01ULL;
static unsigned long random_word(void) {
 state ^= state << 13; state ^= state >> 7; state ^= state << 17; return state;
}
int main(void) {
 size_t cases=0;
 for (unsigned count=2; count<=5; count++)
  for (unsigned words=8; words<=1024; words*=2)
   for (unsigned offset=0; offset<=1; offset++)
    for (unsigned pattern=0; pattern<64; pattern++) {
     for (unsigned b=0;b<5;b++) for(unsigned i=0;i<1026;i++)
      data[b][i]=pattern==0 ? 0 : pattern==1 ? ~0UL : random_word();
     memcpy(before,data,sizeof data); memcpy(expected,data[0],sizeof expected);
     for(unsigned b=1;b<count;b++) for(unsigned i=offset;i<words+offset;i++) expected[i]^=data[b][i];
     unsigned long *d=data[0]+offset; unsigned long n=words*sizeof(long);
     switch(count) {
      case 2: xor_block_32regs.do_2(n,d,data[1]+offset);break;
      case 3: xor_block_32regs.do_3(n,d,data[1]+offset,data[2]+offset);break;
      case 4: xor_block_32regs.do_4(n,d,data[1]+offset,data[2]+offset,data[3]+offset);break;
      case 5: xor_block_32regs.do_5(n,d,data[1]+offset,data[2]+offset,data[3]+offset,data[4]+offset);break;
     }
     assert(!memcmp(expected,data[0],sizeof expected));
     assert(!memcmp(before[1],data[1],sizeof data-sizeof data[0]));
     cases++;
    }
 printf("upstream 32regs XOR: %zu cases passed; output, source buffers, and guards verified\n",cases);
 return 0;
}
