/* check-mesa-upload.py: every size, place and format through the driver's own function, against the order in memory as
 * docs/drivers/panfrost.rst gives it, pixel by pixel. A format is its bits a block, with 4x4 pixels a block above 1000. */
#include "pan_tiling.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
static unsigned next(void) { static unsigned long long s = 88172645463325252ull; s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s >> 20; }
static unsigned order(unsigned x, unsigned y, unsigned bits)
{ unsigned o = 0; for (unsigned i = 0; i < bits; i++) o |= ((x >> i ^ y >> i) & 1) << i * 2 | (y >> i & 1) << (i * 2 + 1); return o; }
int main(int argc, char **argv)
{
   const int runs = argc > 1 ? atoi(argv[1]) : 20000;
   static const unsigned formats[] = {8, 16, 32, 8, 16, 32, 32, 64, 128, 24, 48, 96, 1064, 1128};
   enum { ROOM = 2 << 20 };
   uint8_t *a = malloc(ROOM), *b = malloc(ROOM);
   uint8_t *src = mmap(NULL, ROOM + 65536, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
   mprotect(src + ROOM, 65536, PROT_NONE);      // a byte read behind the picture stops the check
   for (int i = 0; i < ROOM; i++) src[i] = next();
   for (int run = 0; run < runs; run++) {
      const unsigned f = formats[next() % 14], unit = f > 1000 ? 4 : 1, tile = 16 / unit, bytes = f % 1000 / 8, bits = unit == 4 ? 2 : 4;
      const unsigned wide = (1 + next() % 6) * tile, high = (1 + next() % 5) * tile;      // the picture, in blocks
      unsigned x = next() % wide, y = next() % high, w = next() % (wide - x + 1), h = next() % (high - y + 1);
      if (next() % 3 == 0) { x &= -tile; y &= -tile; w = (wide - x) & -(next() % 2 ? tile : 1); h = (high - y) & -(next() % 2 ? tile : 1); }
      const unsigned stride = w * bytes + (next() % 3) * bytes * (next() % 40), row = wide * tile * bytes;
      const uint8_t *from = w && h && next() % 2 ? src + ROOM - (h - 1) * stride - w * bytes : src + next() % 64 * (next() % 2 ? 1 : bytes);
      const uint8_t fill = next();
      memset(a, fill, row * high / tile + 64); memset(b, fill, row * high / tile + 64);
      panfrost_store_tiled_image(a, from, x * unit, y * unit, w * unit, h * unit, row, stride, (enum pipe_format)f);
      for (unsigned j = 0; j < h; j++) for (unsigned i = 0; i < w; i++)
         memcpy(b + (y + j) / tile * row + ((x + i) / tile * tile * tile + order((x + i) % tile, (y + j) % tile, bits)) * bytes, from + j * stride + i * bytes, bytes);
      if (memcmp(a, b, row * high / tile + 64)) { printf("differs: %u bits, %ux%u at %u,%u of %ux%u, stride %u\n", f % 1000, w, h, x, y, wide, high, stride); return 1; }
   }
   printf("%d pictures stored, every byte as it should be\n", runs);
}
