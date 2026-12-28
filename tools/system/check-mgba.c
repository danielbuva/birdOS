/* Linked to the built core. The battery code reaches the clock through its
 * board, so give it one. Select a flash bank, replace its backing once
 * or twice, program it, then return to the original with and without writeback. */
#include <mgba/internal/gba/gba.h>
#include <mgba/internal/gba/savedata.h>
#include <mgba/core/core.h>
#include <mgba/core/timing.h>
#include <mgba/gb/core.h>
#include <mgba/gba/core.h>
#include <mgba-util/image.h>
#include <mgba-util/vfs.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
static void cmd(struct GBASavedata*s,uint8_t c){GBASavedataWriteFlash(s,0x5555,0xAA);GBASavedataWriteFlash(s,0x2AAA,0x55);GBASavedataWriteFlash(s,0x5555,c);}
/* A Game Boy cartridge whose own chip keeps 512 half bytes, less than one bank (MBC2). It writes 5 and
 * 9 to the first two and reads them back into its working memory. */
static int half_bytes(void){
  static uint8_t rom[0x8000],save[0x20000];
  static const uint8_t code[]={0x3E,0x0A,0xEA,0,0, 0x3E,0x05,0xEA,0,0xA0, 0x3E,0x09,0xEA,1,0xA0,
    0xFA,0,0xA0,0xEA,0,0xC0, 0xFA,1,0xA0,0xEA,1,0xC0, 0x18,0xFE};
  memcpy(rom+0x100,"\x00\xC3\x50\x01",4);memcpy(rom+0x150,code,sizeof code);rom[0x147]=6;
  struct mCore*core=GBCoreCreate();static mColor picture[256*224];
  if(!core||!core->init(core))return 1;
  mCoreInitConfig(core,NULL);core->setVideoBuffer(core,picture,256);
  int bad=!core->loadROM(core,VFileFromConstMemory(rom,sizeof rom));
  if(!bad){core->reset(core);bad=!core->loadSave(core,VFileFromMemory(save,sizeof save));} /* the order of libretro.c */
  if(!bad){for(int i=0;i<4;i++)core->runFrame(core);
    bad=save[0]!=0x95||core->rawRead8(core,0xC000,-1)!=0xF5||core->rawRead8(core,0xC001,-1)!=0xF9;}
  mCoreConfigDeinit(&core->config);core->deinit(core);
  fprintf(stderr,"half bytes: %s\n",bad?"wrong":"ok");return bad;}
/* What a Game Boy Advance game shows before its first picture: black, not the white of a display that is
 * off, also after a restart and after a position is loaded. Later on, white when the game turns it off. */
static mColor shown[240*160];
static bool all(struct mCore*core,mColor want){core->runFrame(core);
  for(int i=0;i<240*160;i++)if(shown[i]!=want)return false;
  return true;}
static struct mCore*start(void){
  static uint8_t rom[0x100];memcpy(rom,"\xFE\xFF\xFF\xEA",4);rom[0xB2]=0x96; /* a branch to itself */
  struct mCore*core=GBACoreCreate();
  if(!core||!core->init(core))exit(1);
  mCoreInitConfig(core,NULL);core->setVideoBuffer(core,shown,240);
  if(!core->loadROM(core,VFileFromConstMemory(rom,sizeof rom)))exit(1);
  memset(shown,0x55,sizeof shown);core->reset(core);return core;}
static int first_picture(void){
  struct mCore*core=start(),*other;int bad=0;
  #define CHECK(x) do{if(!(x)){fprintf(stderr,"first picture: line %d: %s\n",__LINE__,#x);bad++;}}while(0)
  void*state=malloc(core->stateSize(core));
  CHECK(all(core,0));CHECK(all(core,0));
  core->busWrite16(core,0x05000000,0x001F);core->busWrite16(core,0x04000000,0); /* on, no layer: the red backdrop */
  mColor red=(core->runFrame(core),shown[0]);CHECK(red&&red!=M_COLOR_WHITE);CHECK(all(core,red));
  core->busWrite16(core,0x04000000,0x80);CHECK(all(core,M_COLOR_WHITE));CHECK(all(core,M_COLOR_WHITE));
  core->saveState(core,state);
  other=start();CHECK(other->loadState(other,state));CHECK(all(other,0));
  other->busWrite16(other,0x04000000,0);CHECK(all(other,red));
  other->busWrite16(other,0x04000000,0x80);CHECK(all(other,M_COLOR_WHITE));
  CHECK(other->loadState(other,state));CHECK(all(other,M_COLOR_WHITE));
  other->reset(other);CHECK(all(other,0));
  /* On from the middle of a picture: the lines above it are black once, and nothing of it stays. */
  while(((struct GBA*)other->board)->video.vcount!=80)other->step(other);
  other->busWrite16(other,0x05000000,0x001F);other->busWrite16(other,0x04000000,0);other->runFrame(other);
  CHECK(shown[79*240]==0&&shown[159*240]==red);
  other->busWrite16(other,0x04000000,0x80);CHECK(all(other,M_COLOR_WHITE));
  mCoreConfigDeinit(&core->config);core->deinit(core);mCoreConfigDeinit(&other->config);other->deinit(other);free(state);
  fprintf(stderr,"first picture: %s\n",bad?"wrong":"ok");return bad;}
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
  fprintf(stderr,"flash bank: %d of %d cases wrong\n",bad,total);return first_picture()+half_bytes()+bad||total!=16;}
