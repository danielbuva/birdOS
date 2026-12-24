#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t (*readfn)(uint32_t);
typedef void (*writefn)(uint32_t,uint8_t);
struct bus {uint8_t MPR[9];readfn read[256];writefn write[256];};
static struct bus bus;
static uint8_t BaseRAM[32768+8192], Other[8192];
static uint64_t side;
static inline uint8_t raw_base(uint32_t a){return BaseRAM[(size_t)a-0xf8*8192];}
static inline void raw_store(uint32_t a,uint8_t v){BaseRAM[(size_t)a-0xf8*8192]=v;}
__attribute__((noinline)) static uint8_t base_read(uint32_t a){return raw_base(a);}
__attribute__((noinline)) static void base_write(uint32_t a,uint8_t v){raw_store(a,v);}
__attribute__((noinline)) static uint8_t mirror_read(uint32_t a){return BaseRAM[a&8191];}
__attribute__((noinline)) static void mirror_write(uint32_t a,uint8_t v){BaseRAM[a&8191]=v;}
__attribute__((noinline)) static uint8_t other_read(uint32_t a){side+=1;return Other[a&8191];}
__attribute__((noinline)) static void other_write(uint32_t a,uint8_t v){side+=2;Other[a&8191]=v;}
static inline uint8_t rd(unsigned a){
 uint8_t b=bus.MPR[a>>13];readfn fn=bus.read[b];unsigned off=a&8191;
#if K_READ
 if(b==0xf8 && fn==base_read)return BaseRAM[off];
#if K_READ==2
 if(b>=0xf9 && b<=0xfb && fn==mirror_read)return BaseRAM[off];
#endif
#endif
 return fn((b<<13)|off);
}
static inline void wr(unsigned a,uint8_t v){
 uint8_t b=bus.MPR[a>>13];writefn fn=bus.write[b];unsigned off=a&8191;
#if K_WRITE
 if(b==0xf8 && fn==base_write){BaseRAM[off]=v;return;}
#if K_WRITE==2
 if(b>=0xf9 && b<=0xfb && fn==mirror_write){BaseRAM[off]=v;return;}
#endif
#endif
 fn((b<<13)|off,v);
}
__attribute__((noinline)) static uint8_t step(unsigned a,uint8_t add){uint8_t v=rd(a);v+=add;wr(a,v);return v;}
__attribute__((noinline)) static uint8_t reference(unsigned a,uint8_t add) {
 uint8_t b=bus.MPR[a>>13];unsigned off=a&8191;
 uint8_t v=bus.read[b]((b<<13)|off);v+=add;bus.write[b]((b<<13)|off,v);return v;
}
static uint32_t seed=0x1bca22d3;
static uint32_t rng(void){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed;}
int main(int argc,char**argv){
 if(argc!=3)return 2;
 unsigned n=strtoul(argv[2],0,10),mode=atoi(argv[1]);
 for(unsigned j=0;j<256;j++){bus.read[j]=other_read;bus.write[j]=other_write;}
 bus.read[0xf8]=base_read;bus.write[0xf8]=base_write;
 for(unsigned j=0xf9;j<=0xfb;j++){bus.read[j]=mirror_read;bus.write[j]=mirror_write;}
 for(unsigned j=0;j<sizeof BaseRAM;j++)BaseRAM[j]=(uint8_t)rng();
 for(unsigned j=0;j<sizeof Other;j++)Other[j]=(uint8_t)rng();
 unsigned h=0;
 for(unsigned i=0;i<n;i++){
  unsigned a=rng()&65535,bank;
  if(mode==0)bank=(rng()&3)?0xf8:0xff;
  else bank=(rng()&1)?0xf8:(rng()%5==0?0xff:0xf9+rng()%3);
  bus.MPR[a>>13]=bank;
  /* Explicitly exercise changed callback at the same ordinary RAM bank. */
  int remap=(i%17)==0;
  if(remap){bus.read[bank]=other_read;bus.write[bank]=other_write;}
  unsigned off=a&8191;uint8_t oldbase=BaseRAM[off],oldother=Other[off],add=(uint8_t)rng();
  uint64_t oldside=side;
  uint8_t got=step(a,add),newbase=BaseRAM[off],newother=Other[off];uint64_t got_side=side;
  BaseRAM[off]=oldbase;Other[off]=oldother;side=oldside;
  uint8_t want=reference(a,add);
  if(got!=want||BaseRAM[off]!=newbase||Other[off]!=newother||side!=got_side){fprintf(stderr,"mismatch %u\n",i);return 1;}
  if(remap){if(bank==0xf8){bus.read[bank]=base_read;bus.write[bank]=base_write;}else if(bank>=0xf9&&bank<=0xfb){bus.read[bank]=mirror_read;bus.write[bank]=mirror_write;}}
  h=33*h+got;
 }
 printf("%08x %llu\n",h,(unsigned long long)side);return 0;
}
