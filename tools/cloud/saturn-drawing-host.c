/* check-saturn-drawing.py builds this over the core's vidogl.c, with bird_draw.h and without: random tiles
 * and sprites, one line for each with a sum of the texture and of what lies around it. */
#include "vidogl.c"
#include <stdio.h>
#include <time.h>
Ygl *_Ygl; u8 *Vdp1Ram, *Vdp2Ram, *Vdp2ColorRam; Vdp2 *Vdp2Regs;
int PixelIsSpecialPriority(int code, int dot) { return code >> ((dot & 15) >> 1) & 1; }
Vdp2Internal_struct Vdp2Internal;
static u8 cram[0x1000 + 64];
static u64 seed = 88172645463325252ull;
static u32 any(u32 below) { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return (u32)(seed >> 16) % below; }
static u8 ram1[0x80000 + 64], ram2[0x80000 + 64];
static u32 out[1 << 21];
static Vdp2 regs;
static u32 sum;
static void note(const void *p, size_t n) { const u8 *b = p; for (size_t i = 0; i < n; i++) sum = (sum ^ b[i]) * 16777619u; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void memory(void)
{
  /* many 0, F and FF, and colors of every kind */
  for (int i = 0; i < 0x80000; i++) { ram1[i] = any(4) ? any(256) : any(2) ? 0 : any(2) ? 0xFF : any(16) * 17; ram2[i] = any(3) ? any(256) : 0; }
}
static void tile(int k, int print)
{
  static vdp2draw_struct info; static YglTexture t;
  memset(&info, 0, sizeof info);
  int bitmap = !any(8);
  info.colornumber = any(8) ? any(2) : any(5);
  info.cellw = bitmap ? 512 << any(2) : 8 << any(2); info.cellh = bitmap ? 32 << any(3) : info.cellw;
  info.charaddr = any(16) ? any(0x80000 / 32) * 32 : 0x80000 - 32 * (1 + any(8));
  for (int i = 0; i < 4; i++) info.char_bank[i] = any(6) != 0;
  info.alpha = any(3) ? 0xFF : any(256); info.transparencyenable = any(2); info.paladdr = any(128); info.coloroffset = any(8) * 256;
  info.priority = any(8); info.specialprimode = any(2) ? 0 : any(3); info.specialfunction = any(2); info.specialcode = any(256);
  info.specialcolormode = any(2) ? 0 : any(4); info.specialcolorfunction = any(2);
  regs.CCCTL = any(65536);
  t.w = any(64); t.textdata = out + 8;
  const size_t n = (size_t)(info.cellw + t.w) * info.cellh + 16;
  memset(out, 0xEE, n * 4); sum = 2166136261u;
  if (bitmap) Vdp2DrawBitmap(&info, &t); else Vdp2DrawCell(&info, &t);
  note(out, n * 4); note(&info.charaddr, 4);
  if (print) printf("tile %d %08x end %ld: %d colors, %dx%d at %x\n", k, sum, (long)(t.textdata - out), info.colornumber, info.cellw, info.cellh, info.charaddr);
}
static void sprite(int k, int print)
{
  static vdp1cmd_struct c; static YglSprite s; static YglTexture t;
  memset(&c, 0, sizeof c); memset(&s, 0, sizeof s);
  const int mode = any(8) ? any(4) : 4 + any(2);
  c.CMDSRCA = any(16) ? any(65536) : 65535 - any(16); c.CMDCOLR = any(2) ? any(65536) : any(2) ? any(256) * 8 : 0x7FE - any(200);
  c.CMDPMOD = mode << 3 | any(2) << 6 | any(2) << 7 | (any(6) ? 0 : 0x8000);
  s.w = 8 * (1 + any(12)); s.h = 1 + any(64);
  regs.SPCTL = any(65536); regs.CCCTL = any(65536); regs.PRISA = any(65536); regs.CCRSA = any(65536);
  if (mode == 1 && any(4)) {             /* a table of one kind of color, as games have them */
    const u32 at = c.CMDCOLR * 8 & 0x7FFFF; const int rgb = any(2);
    if (rgb) regs.SPCTL |= 0x20;
    for (int i = 0; i < 16 && at + 32 <= 0x80000; i++) { ram1[at + i * 2] = rgb ? any(256) | 0x80 : any(128); ram1[at + i * 2 + 1] = any(255) + 1; }
  }
  if (any(3))                            /* rows without end codes */
    for (u32 i = 0, at = c.CMDSRCA * 8 & 0x7FFFF; i < (u32)s.w * s.h && at + i < 0x80000; i++) if (!any(3)) ram1[at + i] &= 0x77;
  t.w = any(64); t.textdata = out + 8;
  const size_t n = (size_t)(s.w + t.w) * s.h + 16;
  memset(out, 0xEE, n * 4); sum = 2166136261u;
  Vdp1ReadTexture(&c, &s, &t);
  note(out, n * 4); note(&c, sizeof c);
  if (print) printf("sprite %d %08x end %ld: mode %d, %dx%d, pmod %x, colr %x\n", k, sum, (long)(t.textdata - out), mode, s.w, s.h, c.CMDPMOD, c.CMDCOLR);
}
/* what a game asks for most, in nanoseconds a pixel */
static void speed(void)
{
  static vdp2draw_struct info; static vdp1cmd_struct c; static YglSprite s; static YglTexture t;
  for (int kind = 0; kind < 6; kind++) {
    double best = 1e9; int w = 8;
    for (int r = 0; r < 7; r++) {
      double a = now(); const int n = 2000;
      for (int i = 0; i < n; i++) {
        t.textdata = out + (i & 63) * 8; t.w = 1024 - 8;
        if (kind < 2) { memset(&info, 0, sizeof info); info.char_bank[0] = info.char_bank[1] = info.char_bank[2] = info.char_bank[3] = 1; info.colornumber = kind; info.cellw = info.cellh = 8; info.charaddr = (i * 64) & 0x7FFFF; info.alpha = 255; info.transparencyenable = 1; info.paladdr = 3; regs.CCCTL = 0; Vdp2DrawCell(&info, &t); }
        else { static const int modes[] = { 0, 1, 3, 4 }; w = 32; t.w = 1024 - 32; c.CMDSRCA = i * 16 & 0x7FFF; c.CMDCOLR = 0x100; c.CMDPMOD = modes[kind - 2] << 3 | 0x80; s.w = 32; s.h = 8; regs.SPCTL = 0x20; Vdp1ReadTexture(&c, &s, &t); }
      }
      a = (now() - a) * 1e6 / n / (w * 8); if (a < best) best = a;
    }
    printf("{\"%s\": %.2f}\n", (const char *[]){ "tile, 4 bits", "tile, 8 bits", "sprite, 4 bits", "sprite, 4 bits, own colors", "sprite, 7 bits", "sprite, 8 bits" }[kind], best);
  }
}
int main(int argc, char **argv)
{
  const int runs = argc > 1 ? atoi(argv[1]) : 20000;
  Vdp2ColorRam = cram; for (int i = 0; i < 0x1000; i++) cram[i] = any(256);
  Vdp1Ram = ram1; Vdp2Ram = ram2; fixVdp2Regs = &regs; Vdp2Regs = &regs;
  static Ygl ygl; _Ygl = &ygl;
  memory();
  if (runs == 0) { for (int i = 0; i < 0x80000; i++) ram1[i] = i % 7 ? 0x11 * (1 + i % 14) : 0x10; for (int i = 0; i < 16; i++) ram1[0x800 + i * 2] |= 0x80; speed(); return 0; }
  setvbuf(stdout, NULL, _IOLBF, 0);
  for (int k = 0; k < runs; k++) { if (k % 500 == 499) { memory(); Vdp2Internal.ColorMode = any(3); } if (k & 1) tile(k, 1); else sprite(k, 1); }
  return 0;
}
