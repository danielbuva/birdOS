/* SPDX-License-Identifier: GPL-2.0-or-later
 * Swarm. Follow a group of gold seeds and lead the red ones away.
 * After a hit, wait for the four lights around the glider to go out
 * before catching another seed. */
enum { SEEDS = 64, UNIT = 256 };

/* Keep the visible positions in whole pixels for the player in view.c.
 * Positions here, velocities in struct point and forces use eight
 * fractional bits. The two arrays live in the console's work RAM. */
struct motion { int x, y, ax, ay; };
static struct motion *const move = (void *)0x06020000;

static void place(struct point *p, uint i, int x, int y, int vx, int vy)
{
   p[i].x = x;
   p[i].y = y;
   p[i].vx = vx;
   p[i].vy = vy;
   move[i].x = x * UNIT;
   move[i].y = y * UNIT;
   move[i].ax = move[i].ay = 0;
}

static void release(struct point *p, uint *seed)
{
   /* Stagger the rows so all colors have room to move. */
   for (uint i = 0; i < SEEDS; ++i) {
      uint s = *seed = *seed * 1664525 + 1013904223;
      int col = (i + 3 * (i >> 3)) & 7;
      int row = ((i >> 3) + 3 * col) & 7;
      int x = 8 + 40 * col + (s & 7);
      int y = 20 + 24 * row + ((s >> 3) & 7);
      place(p, i, x, y, (int)((s >> 6) & 1023) - 512, (int)(s >> 22) - 512);
   }
   /* The nearest gold seed drifts across the glider's starting path. */
   place(p, 22, 168, 176, -384, 0);
}

/* Each pair feels equal and opposite forces. Nearby seeds of the same
 * color turn together. Different colors avoid each other. Within one
 * sprite width a stronger push separates them, whatever their color. */
static void flock(struct point *p)
{
   for (uint i = 0; i < SEEDS; ++i) {
      const struct point *a = p + i;
      int ax = 0, ay = 0;
      for (uint j = i + 1; j < SEEDS; ++j) {
         const struct point *b = p + j;
         int dx = b->x - a->x, dy = b->y - a->y;
         int d = dx * dx + dy * dy;
         if (d >= 72 * 72) continue;
         int fx, fy;
         if (d < 16 * 16) {
            if (!d) dx = 1;
            fx = dx * (d - 256) >> 3;
            fy = dy * (d - 256) >> 3;
         } else if (((i & 3) == 3) == ((j & 3) == 3)) {
            fx = (dx >> 2) + ((b->vx - a->vx) >> 5);
            fy = (dy >> 2) + ((b->vy - a->vy) >> 5);
         } else {
            fx = -dx >> 2;
            fy = -dy >> 2;
         }
         ax += fx;
         ay += fy;
         move[j].ax -= fx;
         move[j].ay -= fy;
      }
      move[i].ax += ax;
      move[i].ay += ay;
   }
}

static int advance(int *position, int *velocity, int force, int lo, int hi)
{
   int v = *velocity;
   v = clamp(v + force - (v >> 5) + 3 * UNIT, 6 * UNIT) - 3 * UNIT;
   int q = *position + v;
   if (q < lo * UNIT) { q = 2 * lo * UNIT - q; v = -v; }
   if (q > hi * UNIT) { q = 2 * hi * UNIT - q; v = -v; }
   *velocity = v;
   *position = q;
   return q >> 8;
}

static void scatter(struct point *p, int x, int y)
{
   flock(p);
   for (uint i = 0; i < SEEDS; ++i) {
      struct motion *m = &move[i];
      if ((i & 3) == 3) {
         /* Red seeds chase the glider. Gold seeds ride a crosswind. */
         m->ax += (x - p[i].x) >> 2;
         m->ay += (y - p[i].y) >> 2;
      } else {
         m->ax += (114 - p[i].y) >> 3;
         m->ay += (p[i].x - 152) >> 3;
      }
      p[i].x = advance(&m->x, &p[i].vx, m->ax, 0, 304);
      p[i].y = advance(&m->y, &p[i].vy, m->ay, 20, 208);
      m->ax = m->ay = 0;
   }
}

static uint catch_seeds(struct point *p, int x, int y, uint frame,
                        uint *seed, int *score, int *shield)
{
   uint n = 2;
   if (*shield) --*shield;
   for (uint i = 0; i < SEEDS; ++i) {
      int bad = (i & 3) == 3;
      int dx = p[i].x - x, dy = p[i].y - y;
      if (!*shield && dx * dx + dy * dy <= 12 * 12) {
         *score = clamp(*score + (bad ? -1 : 1), 19);
         *shield = 28;
         REG(word, 0x25b00010) = 0x7800 | (*score << 5);
         uint s = *seed = *seed * 1664525 + 1013904223;
         /* A replacement flies in from the far side. */
         place(p, i, x < 152 ? 304 : 0, 24 + ((s >> 16) * 180 >> 16),
               x < 152 ? -2 * UNIT : 2 * UNIT, (int)(s & 511) - UNIT);
      }
      uint id = 4 + ((i * 3 + (frame >> 2)) & 31) * 2 + bad;
      n = sprite(n, p[i].x, p[i].y, id, p[i].vx < 0);
   }
   if (*shield) {
      int r = 8 + (*shield >> 1);
      n = sprite(n, x - r, y, 2, 0);
      n = sprite(n, x + r, y, 2, 0);
      n = sprite(n, x, y - r, 2, 0);
      n = sprite(n, x, y + r, 2, 0);
   }
   return n;
}
