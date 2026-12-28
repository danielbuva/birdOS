/* SPDX-License-Identifier: GPL-2.0-or-later
 * Paddle between the banks. Collect the gold buoys and dodge the red rocks.
 * NBG0 takes horizontal offsets from video RAM. NBG2 has no line table,
 * so the HBlank handler sets both coordinates for the near bank. */
#define BENDS 0x06020000
#define NEXT_ROW REG(uint, 0x06001014)

static void __attribute__((interrupt_handler)) bank(void)
{
   uint row = NEXT_ROW;
   REG(uint, 0x25f80090) = REG(uint, row);
   NEXT_ROW = row + 4;
}

static int middle(uint row)
{
   /* The river runs down column 256. Sprites start eight pixels left of center. */
   return 248 - (int)(REG(uint, BENDS + 4 * (row & 511)) >> 16);
}

static int lane(uint *seed)
{
   *seed = *seed * 1664525 + 1013904223;
   return (int)(((*seed >> 16) * 129) >> 16) - 64;
}

static void river_start(struct point *drop, uint *seed)
{
   for (int i = 0; i < 24; ++i) {
      /* Leave a stretch of open water between runs of buoys. The first
       * buoy marks the middle of the channel. vx holds the lane offset. */
      drop[i].y = 16 * i + 6;
      drop[i].vx = i == 10 ? 0 : i == 9 ? 14 : lane(seed);
      drop[i].x = middle(drop[i].y + 8) + drop[i].vx;
   }
   BG(0x9a) = 2;
   BG(0xa2) = 0x4000;
   /* Keep the boot ROM's VBlank handler and add HBlank in a RAM vector table. */
   volatile uint *vectors = (void *)0x06002000;
   vectors[0x40] = REG(uint, 0x100);
   vectors[0x42] = (uint)bank;
   NEXT_ROW = BENDS;
   __asm__ volatile("ldc %0,vbr" :: "r"(vectors) : "memory");
   BG(0) = 0x8000;
   REG(uint, 0x25fe00a0) = 0xbffa;
}

static uint paddle(struct point *drop, int *x, int y, uint frame, uint *seed, int *score)
{
   uint top = (0u - 2 * frame) & 511;
   BG(0x74) = top;
   BG(0xa2) = 0x4000 + top * 2;
   NEXT_ROW = BENDS + top * 4;
   int left = middle(top + y + 8) - 76;
   *x = left + clamp(*x - left, 152);
   uint n = 2;
   for (uint i = 0; i < 24; ++i) {
      struct point *p = &drop[i];
      int bad = (i & 3) == 3;
      p->y += 2;
      if ((uint)(*x - p->x + 10) <= 20 && (uint)(y - p->y + 10) <= 20) {
         *score = clamp(*score + (bad ? -1 : 1), 19);
         REG(word, 0x25b00010) = 0x7800 | (*score << 5);
      } else if (p->y < 224) {
         if (p->y > -16)
            n = sprite(n, p->x, p->y, 4 + ((i >> 1) & 2) + bad, p->vx < 0);
         continue;
      }
      p->y -= 512;
      p->vx = lane(seed);
      p->x = middle(top + p->y + 8) + p->vx;
   }
   return n;
}
