/* Linked to the built core. The battery code reaches the clock through its
 * board, so give it one. Select a flash bank, replace its backing once
 * or twice, program it, then return to the original with and without writeback. */
#include <mgba/internal/gba/gba.h>
#include <mgba/internal/gba/savedata.h>
#include <mgba/core/timing.h>
#include <mgba-util/vfs.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
static void cmd(struct GBASavedata*s,uint8_t c){GBASavedataWriteFlash(s,0x5555,0xAA);GBASavedataWriteFlash(s,0x2AAA,0x55);GBASavedataWriteFlash(s,0x5555,c);}
int main(void){
  int bad=0,total=0;
  for(int bank=0;bank<2;bank++)for(int wb=0;wb<2;wb++)for(int twice=0;twice<2;twice++)for(int clean=0;clean<2;clean++){
    static uint8_t real[0x20000],m1[0x20000],m2[0x20000],want[0x20000];
    for(int b=0;b<2;b++){memset(real+b*0x10000,b?0x22:0x11,0x10000);}
    memcpy(m1,real,sizeof real);memcpy(m2,real,sizeof real);memcpy(want,real,sizeof real);
    static struct GBA gba;memset(&gba,0,sizeof gba);int32_t rel=0,next=0;mTimingInit(&gba.timing,&rel,&next);
    struct GBASavedata s;memset(&s,0,sizeof s);s.p=&gba;
    GBASavedataInit(&s,VFileFromMemory(real,sizeof real));GBASavedataForceType(&s,GBA_SAVEDATA_FLASH1M);
    cmd(&s,0xB0);GBASavedataWriteFlash(&s,0,bank);
    GBASavedataMask(&s,VFileFromMemory(m1,sizeof m1),wb);
    if(twice)GBASavedataMask(&s,VFileFromMemory(m2,sizeof m2),wb);
    int ok=GBASavedataReadFlash(&s,0x1234)==(bank?0x22:0x11);
    cmd(&s,0xA0);GBASavedataWriteFlash(&s,0x1234,0x44);
    if(wb)want[bank*0x10000+0x1234]=0x44;
    GBASavedataUnmask(&s);
    ok&=GBASavedataReadFlash(&s,0x2000)==(bank?0x22:0x11);
    ok&=!memcmp(real,want,sizeof real);
    if(clean){cmd(&s,0xA0);GBASavedataWriteFlash(&s,0x3000,0x55);want[bank*0x10000+0x3000]=0x55;ok&=!memcmp(real,want,sizeof real);}
    total++;bad+=!ok;
  }
  fprintf(stderr,"flash bank: %d of %d cases wrong\n",bad,total);return bad||total!=16;}
