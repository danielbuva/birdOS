// GPL-2.0-or-later. Use the real HBlank handler without drawing a frame.
// "before" checks the old scroll table for every renderer. "after" also
// checks that OpenGL leaves its unused table alone. Compare stdout as bytes.
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "vdp1.h"
#include "vdp2.h"
#include "vidogl.h"
#include "vidsoft.h"
#include "yabause.h"

#ifndef VIDCORE_OGL
#error Use -DHAVE_LIBGL as in the libretro recipe
#endif

extern std::atomic<int> vdp1_clock;
alignas(16) static u8 ram[0x80000];
static u32 seed = 0x5c4017;

static u32 next()
{
   u32 x = seed;
   x ^= x << 13;
   x ^= x >> 17;
   return seed = x ^ (x << 5);
}

static void fill(void *p, size_t bytes)
{
   u8 *s = static_cast<u8 *>(p);
   while (bytes--) *s++ = next();
}

static void fail(const char *reason, unsigned sample)
{
   std::fprintf(stderr, "HBlank difference in %s, video core %d, case %u\n", reason, VIDCore->id, sample);
   std::exit(1);
}

static void record(const void *p, size_t size)
{
   if (std::fwrite(p, size, 1, stdout) != 1) std::exit(2);
}

// VDP2 RAM is big endian and repeats every 512 KiB. VCSTA is in words.
// This reads four bytes directly so it does not share the core's load.
static u32 scroll(u32 vcsta, unsigned column)
{
   u32 a = ((vcsta << 1) + column * 4) & 0x7fffc;
   return (u32)ram[a] << 24 | (u32)ram[a + 1] << 16 | (u32)ram[a + 2] << 8 | ram[a + 3];
}

static int flags(const Vdp2 &first, const Vdp2 &line)
{
   int change = (first.BGON ^ line.BGON) & 31;
   u16 a = first.CCRNA ^ line.CCRNA, b = first.CCRNB ^ line.CCRNB;
   if (a & 0xff) change |= 1;
   if (a >> 8) change |= 2;
   if (b >> 8) change |= 4;
   if (b & 0xff) change |= 8;
   if (first.CCRR != line.CCRR) change |= 16;
   if (first.COAR != line.COAR || first.COBR != line.COBR || first.CLOFSL != line.CLOFSL)
      change |= line.CLOFEN;
   if (first.PRISA != line.PRISA) change |= 0x40;
   if (first.SCXN3 != line.SCXN3 || first.SCYN3 != line.SCYN3) change |= 0x80;
   if (first.SCXN2 != line.SCXN2 || first.SCYN2 != line.SCYN2) change |= 0x100;
   return change;
}

static void vary(Vdp2 &line, unsigned mode)
{
   if (mode < 5) line.BGON ^= 1 << mode;
   else if (mode < 7) line.CCRNA ^= 1 << ((mode - 5) * 8);
   else if (mode < 9) line.CCRNB ^= 1 << ((mode - 7) * 8);
   else if (mode == 9) line.CCRR ^= 1;
   else if (mode == 10) line.COAR ^= 1;
   else if (mode == 11) line.COBR ^= 1;
   else if (mode == 12) line.CLOFSL ^= 1;
   else if (mode == 13) line.PRISA ^= 1;
   else if (mode == 14) line.SCXN2 ^= 1;
   else if (mode == 15) line.SCYN2 ^= 1;
   else if (mode == 16) line.SCXN3 ^= 1;
   else if (mode == 17) line.SCYN3 ^= 1;
   else if (mode == 18) line.PRINA ^= 1;
   else fill(&line, sizeof line);
}

static void one(unsigned i, bool after)
{
   static const u32 tables[] = {0, 1, 0x3fffe, 0x40000, 0x7fffe, 0xffffffff};
   const unsigned line = i % 270;
   const int blank = i / 270 % 2 ? 257 : 225;
   const bool visible = line < (unsigned)blank;
   const bool skip = after && VIDCore->id == VIDCORE_OGL;
   Vdp2 &source = *Vdp2Regs;
   fill(&Vdp2Lines[0], sizeof source);
   if (line) fill(&Vdp2Lines[line], sizeof source);
   std::memcpy(&source, &Vdp2Lines[0], sizeof source);
   vary(source, i % 23);
   source.TVSTAT |= 4;
   source.VCSTA.all = i % 3 ? next() : tables[i / 3 % 6];
   source.SCRCTL = (i & 3) * 0x100 | (i >> 2 & 1);
   source.CLOFEN = next() & 0x7f;
   Vdp2 expected, saved;
   std::memcpy(&expected, &source, sizeof source);
   std::memcpy(&saved, &Vdp2Lines[line], sizeof source);
   if (visible) expected.TVSTAT &= ~4;
   CellScrollData words;
   for (unsigned j = 0; j < 88; j++) {
      u32 value = scroll(source.VCSTA.all, j);
      cell_scroll_data[line].data[j] = ~value;
      words.data[j] = visible && !skip ? value : ~value;
   }

   yabsys.LineCount = line;
   yabsys.VBlankLineCount = blank;
   yabsys.wait_line_count = -1;
   // The clock is zero immediately after a VDP1 RAM write. HBlank
   // still runs the line 1 cycle calculation and advances this clock.
   vdp1_clock = 0;
   Vdp2External.frame_render_flg = 1;
   int *active = &Vdp2External.perline_alpha_a;
   int *drawing = &Vdp2External.perline_alpha_b;
   if (i & 1) { int *p = active; active = drawing; drawing = p; }
   Vdp2External.perline_alpha = active;
   Vdp2External.perline_alpha_draw = drawing;
   *active = i & 2 ? next() & 0x1ff : 0;
   *drawing = 0x35;
   int wanted = *active;
   if (line && visible) wanted |= flags(Vdp2Lines[0], expected);

   Vdp2HBlankOUT();
   if (std::memcmp(&source, &expected, sizeof source) ||
       std::memcmp(&Vdp2Lines[line], visible ? &expected : &saved, sizeof source))
      fail("line registers", i);
   if (Vdp2External.perline_alpha != active || Vdp2External.perline_alpha_draw != drawing ||
       *active != wanted || *drawing != 0x35) fail("line alpha", i);
   if (std::memcmp(&cell_scroll_data[line], &words, sizeof words))
      fail(skip ? "OpenGL scratch" : "software scroll table", i);
   if (vdp1_clock.load() != 100 || yabsys.wait_line_count != -1 ||
       Vdp2External.frame_render_flg != (line != 1)) fail("line timing", i);

   // All state observable by these paths, excluding pointer addresses
   // and the private scroll table that OpenGL never consults.
   const int side[] = {*active, *drawing, Vdp2External.cpu_cycle_a, Vdp2External.cpu_cycle_b,
                       Vdp2External.frame_render_flg, vdp1_clock.load()};
   record(&source, sizeof source);
   record(&Vdp2Lines[line], sizeof source);
   record(Vdp2External.AC_VRAM, sizeof Vdp2External.AC_VRAM);
   record(side, sizeof side);
   if (VIDCore->id != VIDCORE_OGL)
      record(&cell_scroll_data[line], sizeof words);
}

int main(int argc, char **argv)
{
   if (argc != 2 || (std::strcmp(argv[1], "before") && std::strcmp(argv[1], "after"))) return 2;
   const bool after = std::strcmp(argv[1], "after") == 0;
   static Vdp2 regs;
   static VideoInterface_struct video;
   Vdp2Regs = &regs;
   Vdp2Ram = ram;
   VIDCore = &video;
   fill(ram, sizeof ram);
   // id 9 is the no-picture console test. It must keep the old behavior.
   const int ids[] = {VIDCORE_SOFT, VIDCORE_OGL, 9};
   for (int id : ids) {
      video.id = id;
      for (unsigned i = 0; i < 1080; i++) one(i, after);
   }
   record(ram, sizeof ram);
   return std::fflush(stdout) ? 2 : 0;
}
