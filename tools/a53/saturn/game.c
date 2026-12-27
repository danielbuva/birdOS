/* SPDX-License-Identifier: GPL-2.0-or-later
 * Catch the gold seeds and dodge the red ones. The four direction bits
 * steer. A hit costs a point. The marks at the top show the score.
 * The test port at 06001000 lets us record and replay one input per frame.
 * The courses use a tiled forest, a bitmap at sea and a winding river. */
typedef unsigned char byte;
typedef unsigned short word;
typedef unsigned int uint;
#define REG(t, addr) (*(volatile t *)(addr))
#define BG(reg) REG(word, 0x25f80000 + (reg))
#define FG(reg) REG(word, 0x25d00000 + (reg))
#define TICK REG(uint, 0x0600100c)

static void setup(void)
{
   /* Same write and copy list as the sound test. */
   const uint *p = (const uint *)0x8000;
   for (; p[0]; p += 4) {
      uint a = p[1], v = p[2], n = p[3];
      switch (p[0]) {
      case 1: REG(byte, a) = v; break;
      case 2: REG(word, a) = v; break;
      case 3: REG(uint, a) = v; break;
      case 7: while (n--) __asm__ volatile("nop"); break;
      case 9:
         for (; n; --n, a += 4, v += 4) REG(uint, a) = REG(uint, v);
         break;
      }
   }
}

struct point { int x, y, vx, vy; };
struct command { word field[16]; };
static volatile struct command *const list = (void *)0x06040000;

static uint sprite(uint index, int x, int y, uint id, uint flip)
{
   volatile word *c = list[index].field;
   c[0] = flip << 4;
   c[2] = (id & 3) == 0 ? 5 << 3 : (id & 3) == 1 ? 4 << 3 : 0;
   c[3] = (id & 3) == 1 ? 0x100 : 0;
   c[4] = (0x4000 + (id << 9)) >> 3;
   c[5] = 0x210;
   c[6] = x;
   c[7] = y;
   return index + 1;
}

static int clamp(int p, int limit)
{
   return p < 0 ? 0 : p > limit ? limit : p;
}

#ifdef SWARM
#include "swarm.h"
#elif defined(RIVER)
#include "river.h"
#endif

void game(void)
{
   const uint sea = REG(uint, 0x3ffc);
#ifdef SWARM
   int shield = 0;
#elif !defined(RIVER)
   const uint count = sea ? 24 : 73;
#endif
   struct point *drop = (void *)0x00210000;
   uint seed = REG(uint, 0x3ff8);
   int x = 152, y = 170, score = 0;
   uint frame = 0;
#ifdef SWARM
   release(drop, &seed);
#elif !defined(RIVER)
   for (uint i = 0; i < count; ++i) {
      seed = seed * 1664525 + 1013904223;
      drop[i].x = ((seed >> 16) * 305) >> 16;
      drop[i].y = ((seed >> 8) & 255) - 24;
      drop[i].vx = (seed & 2) - 1;
      drop[i].vy = ((seed >> 2) & 3) + 1;
   }
#endif
   setup();
   for (uint i = 0x10; i <= 0x1e; i += 2) BG(i) = 0x0426;
   BG(0x20) = sea ? 0x101 : 0x105;
   BG(0x28) = sea ? 0x12 : 0;
   BG(0x30) = BG(0x34) = 0x8000;
   BG(0x48) = BG(0x4a) = 0x0101;
   BG(0x78) = BG(0x7c) = 1;
   BG(0xe0) = 0x20;
   BG(0xf0) = BG(0xf2) = BG(0xf4) = BG(0xf6) = 0x0606;
   BG(0xf8) = 1;
   BG(0xfa) = 2;
   list[0].field[0] = 9;
   list[0].field[10] = 319;
   list[0].field[11] = 223;
   list[1].field[0] = 10;
   FG(0xa) = 0;
   FG(0xc) = (40 << 9) | 223;
   FG(4) = 2;
#ifdef RIVER
   river_start(drop, &seed);
#else
   BG(0) = 0x8000;
   REG(uint, 0x25fe00a0) = 0xbffe;
#endif
   __asm__ volatile("ldc %0,sr" :: "r"(0) : "memory");
   for (;;) {
      uint then = TICK;
      while (TICK == then) {}
      uint key = REG(word, 0x06001000);
      REG(uint, 0x06001010) = key;
      ++frame;
      x = clamp(x + (key & 2 ? 5 : 0) - (key & 1 ? 5 : 0), 304);
      y = clamp(y + (key & 8 ? 4 : 0) - (key & 4 ? 4 : 0), 208);
#ifdef SWARM
      uint n = catch_seeds(drop, x, y, frame, &seed, &score, &shield);
#elif defined(RIVER)
      uint n = paddle(drop, &x, y, frame, &seed, &score);
#else
      uint n = 2;
      for (uint i = 0; i < count; ++i) {
         struct point *p = &drop[i];
         int bad = (i & 3) == 3;
         p->x += p->vx;
         p->y += p->vy;
         if (p->x < 0 || p->x > 304) p->vx = -p->vx;
         if ((uint)(x - p->x + 10) <= 20 && (uint)(y - p->y + 10) <= 20) {
            score = clamp(score + (bad ? -1 : 1), 19);
            REG(word, 0x25b00010) = 0x7800 | (score << 5);
            p->y = 224;
         }
         if (p->y >= 224) {
            seed = seed * 1664525 + 1013904223;
            p->y = -16;
            p->x = ((seed >> 16) * 305) >> 16;
         }
         n = sprite(n, p->x, p->y, 4 + ((i * 3 + (frame >> 2)) & 31) * 2 + bad, p->vx < 0);
      }
#endif
      for (int i = 0; i < score; ++i) n = sprite(n, 6 + i * 16, 4, 2, 0);
      n = sprite(n, x, y, 0, key & 1);
      list[n].field[0] = 0x8000;
      volatile uint *dma = (void *)0x25fe0000;
      dma[0] = (uint)list;
      dma[1] = 0x05c00000;
      dma[2] = (n + 1) * sizeof *list;
      dma[3] = 0x101;
      dma[5] = 7;
      dma[4] = 0x101;
#ifndef RIVER
      BG(0x70) = x >> 3;
      BG(0x74) = 256 - (frame & 255);
      BG(0x90) = x >> 1;
      BG(0x92) = 512 - ((frame << 1) & 511);
#endif
      REG(uint, 0x06001004) = frame;
      REG(uint, 0x06001008) = (score << 24) | (x << 8) | y;
#ifdef SWARM
      /* The glider and score are visible now. Move the flock for the next turn. */
      scatter(drop, x, y);
#endif
   }
}
