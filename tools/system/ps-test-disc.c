/* Reads a file from the disc in 32-sector pieces for ten seconds, shows a
 * running checksum as a colour, then plays the disc's audio track. */
#include <stdint.h>
#include <stdio.h>
#include <psxgpu.h>
#include <psxspu.h>
#include <psxcd.h>
#include <psxapi.h>
#include <hwregs_c.h>
static uint32_t buf[32 * 512];
int main(void) {
  DISPENV d; DRAWENV e; CdlFILE f; CdlLOC l; uint32_t sum = 0, pieces = 0; uint8_t r[16], mode = 0x80;
  ResetGraph(0); SetDefDispEnv(&d, 0, 0, 320, 240); SetDefDrawEnv(&e, 0, 0, 320, 240); e.isbg = 1; PutDispEnv(&d); SetDispMask(1);
  SpuInit(); CdInit();
  if (!CdSearchFile(&f, "\\DATA.BIN;1")) { printf("no file\n"); setRGB0(&e, 255, 0, 0); PutDrawEnv(&e); for (;;) VSync(0); }
  int base = CdPosToInt(&f.pos), n = f.size / 2048;
  while (VSync(-1) < 600) {
    CdIntToPos(base + (pieces * 32) % (n - 32), &l); CdControl(CdlSetloc, &l, 0); CdRead(32, buf, CdlModeSpeed);
    if (CdReadSync(0, 0) < 0) { printf("read error\n"); }
    for (int i = 0; i < 32 * 512; i++) sum = (sum << 1 | sum >> 31) ^ buf[i];
    pieces++; setRGB0(&e, sum, sum >> 8, sum >> 16); PutDrawEnv(&e);
    printf("%d %08x\n", (int)pieces, (unsigned)sum);
  }
  printf("play\n"); SPU_CD_VOL_L = 0x7fff; SPU_CD_VOL_R = 0x7fff; SPU_CTRL = 0xc001; mode = 0; CdControlB(CdlSetmode, &mode, r);
  { uint8_t t = 2; CdControlB(CdlPlay, &t, r); }
  for (;;) { VSync(0); }
}
