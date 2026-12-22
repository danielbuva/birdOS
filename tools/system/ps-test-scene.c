/* A generated PlayStation scene for comparing emulator cores: 60 lit, dithered
 * and textured cubes, a third of them see-through, 64 sprites, 24 voices with
 * reverb and some plain integer work. Every picture depends only on the frame
 * number, so two cores that both keep up draw the same sequence.
 * Builds with PSn00bSDK. No game data. */
#include <stdint.h>
#include <psxgpu.h>
#include <psxgte.h>
#include <psxspu.h>
#include <psxapi.h>
#include <inline_c.h>
#include <hwregs_c.h>
#define OT 1024
static struct { DISPENV disp; DRAWENV draw; uint32_t ot[OT]; char p[40000]; } db[2];
static SVECTOR V[8] = {{-100,-100,-100},{100,-100,-100},{-100,100,-100},{100,100,-100},{100,-100,100},{-100,-100,100},{100,100,100},{-100,100,100}};
static SVECTOR N[8];
static const uint8_t I[6][4] = {{0,1,2,3},{4,5,6,7},{5,4,0,1},{6,7,3,2},{0,2,5,7},{3,1,6,4}};
static MATRIX colour = {{{3072,1024,0},{2048,2048,512},{1024,3072,1024}}}, light = {{{-2048,-2048,-2048},{2048,0,-1024},{0,2048,0}}};
static uint32_t seed = 1, work[512]; volatile uint32_t sum, frame_no;
static uint16_t tex[128 * 32], clut[16]; static uint32_t adpcm[1024];
static uint32_t rnd(void) { seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5; return seed; }
static void sound(int f) {
  int c = (f / 6) % 24;
  if (f % 6) return;
  SPU_KEY_OFF1 = (1 << c) & 0xffff; SPU_KEY_OFF2 = (1 << c) >> 16;
  SpuSetVoiceVolume(c, 0x600 + (c << 6), 0xc00 - (c << 6));
  SpuSetVoicePitch(c, 0x400 + ((f * 37) & 0xfff));
  SpuSetVoiceStartAddr(c, 0x1010 + (c & 3) * 1024);
  SPU_CH_ADSR1(c) = 0x80ff - (c << 8); SPU_CH_ADSR2(c) = 0x5fc0 + (c & 7);
  SPU_KEY_ON1 = (1 << c) & 0xffff; SPU_KEY_ON2 = (1 << c) >> 16;
}
int main(void) {
  int i, j, a = 0; RECT r;
  ResetGraph(0);
  SetDefDispEnv(&db[0].disp, 0, 0, 320, 240); SetDefDrawEnv(&db[0].draw, 0, 240, 320, 240);
  SetDefDispEnv(&db[1].disp, 0, 240, 320, 240); SetDefDrawEnv(&db[1].draw, 0, 0, 320, 240);
  for (i = 0; i < 2; i++) { setRGB0(&db[i].draw, 16, 32, 64); db[i].draw.isbg = 1; db[i].draw.dtd = 1; ClearOTagR(db[i].ot, OT); }
  InitGeom(); gte_SetGeomOffset(160, 120); gte_SetGeomScreen(200); gte_SetBackColor(32, 32, 32); gte_SetColorMatrix(&colour);
  for (i = 0; i < 8; i++) { N[i].vx = V[i].vx * 23; N[i].vy = V[i].vy * 23; N[i].vz = V[i].vz * 23; }
  for (i = 0; i < 128 * 32; i++) tex[i] = rnd();
  for (i = 0; i < 16; i++) clut[i] = 0x8000 | (i * 2) | (i * 2) << 5 | (31 - i) << 10;
  setRECT(&r, 640, 0, 32, 128); LoadImage(&r, (uint32_t *)tex); setRECT(&r, 640, 256, 16, 1); LoadImage(&r, (uint32_t *)clut); DrawSync(0);
  SpuInit();
  for (i = 0; i < 1024; i += 4) { adpcm[i] = (rnd() & 0xffff0000) | ((i & 255) == 252 ? 0x0300 : (i & 255) == 0 ? 0x0400 : 0) | ((rnd() % 5) << 4) | (4 + rnd() % 5); adpcm[i+1] = rnd(); adpcm[i+2] = rnd(); adpcm[i+3] = rnd(); }
  SpuSetTransferMode(SPU_TRANSFER_BY_DMA); SpuSetTransferStartAddr(0x1010); SpuWrite(adpcm, sizeof adpcm); SpuIsTransferCompleted(SPU_TRANSFER_WAIT);
  { static const uint16_t rv[32] = {0x033D,0x0231,0x7E00,0x5000,0xB400,0xB000,0x4C00,0xB000,0x6000,0x5400,0x1ED6,0x1A31,0x1D14,0x183B,0x1BC2,0x16B2,0x1A32,0x15EF,0x15EE,0x1055,0x1334,0x0F2D,0x11F6,0x0C5D,0x1056,0x0AE1,0x0AE0,0x07A2,0x0464,0x0232,0x8000,0x8000};
    for (i = 0; i < 32; i++) ((volatile uint16_t *)0xbf801dc0)[i] = rv[i]; }
  SpuSetReverbAddr(0x80000 - 0xade0); SPU_REVERB_VOL_L = 0x2000; SPU_REVERB_VOL_R = 0x2000; SPU_REVERB_ON1 = 0xffff; SPU_REVERB_ON2 = 0xff; SPU_CTRL = 0xc080;
  SetDispMask(1);
  for (;;) {
    int f = frame_no; char *p = db[a].p; uint32_t *ot = db[a].ot;
    for (i = 0; i < 60; i++) {
      SVECTOR rot = {f * 16 + i * 200, f * 24 + i * 77, i * 300}; VECTOR pos = {(i % 10) * 260 - 1170, (i / 10 % 3) * 330 - 330, 900 + (i / 30) * 500 + (f * 4 + i * 60) % 600}; MATRIX m, l;
      RotMatrix(&rot, &m); TransMatrix(&m, &pos); MulMatrix0(&light, &m, &l); gte_SetRotMatrix(&m); gte_SetTransMatrix(&m); gte_SetLightMatrix(&l);
      for (j = 0; j < 6; j++) {
        POLY_GT4 *q = (POLY_GT4 *)p; int z; CVECTOR c = {128, 128, 128, 0};
        gte_ldv3(&V[I[j][0]], &V[I[j][1]], &V[I[j][2]]); gte_rtpt(); gte_nclip(); gte_stopz(&z); if (z <= 0) continue;
        setPolyGT4(q); gte_stsxy3(&q->x0, &q->x1, &q->x2); gte_ldv0(&V[I[j][3]]); gte_rtps(); gte_stsxy(&q->x3); gte_avsz4(); gte_stotz(&z); z >>= 1; if (z <= 0 || z >= OT) continue;
        gte_ldrgb(&c); gte_ldv3(&N[I[j][0]], &N[I[j][1]], &N[I[j][2]]); gte_ncct(); gte_strgb3(&q->r0, &q->r1, &q->r2); gte_ldv0(&N[I[j][3]]); gte_nccs(); gte_strgb(&q->r3);
        setPolyGT4(q); setSemiTrans(q, i % 3 == 0); setUVWH(q, 0, 0, 127, 127); q->tpage = getTPage(0, i & 1, 640, 0); q->clut = getClut(640, 256); addPrim(ot + z, q); p += sizeof *q;
      }
    }
    for (i = 0; i < 64; i++) { SPRT_16 *s = (SPRT_16 *)p; setSprt16(s); setRGB0(s, 128, 128, 128); setXY0(s, (f * 2 + i * 41) % 336 - 16, (f + i * 67) % 256 - 16); setUV0(s, (i & 7) * 16, 0); s->clut = getClut(640, 256); addPrim(ot + 1, s); p += sizeof *s; }
    { DR_TPAGE *t = (DR_TPAGE *)p; setDrawTPage(t, 0, 0, getTPage(0, 0, 640, 0)); addPrim(ot + 1, t); }
    for (i = 0; i < 512; i++) work[i] = (i * 2654435761u) ^ f;
    for (i = 1; i < 512; i++) { uint32_t v = work[i]; for (j = i; j >= 24 && work[j - 24] > v; j -= 24) work[j] = work[j - 24]; work[j] = v; }
    for (i = 0; i < 512; i++) sum = sum * 31 + work[i] / (i + 3);
    sound(f);
    DrawSync(0); VSync(0);
    PutDispEnv(&db[a ^ 1].disp); PutDrawEnv(&db[a].draw); DrawOTag(ot + OT - 1);
    a ^= 1; ClearOTagR(db[a].ot, OT); frame_no = f + 1;
  }
}
