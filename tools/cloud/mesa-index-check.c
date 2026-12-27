/* SPDX-License-Identifier: MIT
 * Draws, new indices and what the driver remembers of them, at random: built by check-mesa-index.py with
 * Mesa's own functions, before and after mesa-index.patch. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include "mesa.h"

static void
truth(unsigned size, int restart, unsigned token, unsigned count, const uint8_t *at, unsigned *min, unsigned *max)
{
   *min = size == 4 ? ~0u : (1u << (8 * size)) - 1;
   *max = 0;
   for (unsigned i = 0; i < count; i++) {
      unsigned v = 0;
      memcpy(&v, at + i * size, size);
      if (restart && v == token)
         continue;
      *min = MIN2(*min, v);
      *max = MAX2(*max, v);
   }
}

enum { PAGE = 4096 };

int
main(int argc, char **argv)
{
   long runs = argc > 1 ? atol(argv[1]) : 1000000, scans = 0, remembered = 0, chip = 0;
   /* A page of indices between two that can't be read. */
   uint8_t *m = mmap(NULL, 3 * PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
   munmap(m, PAGE);
   munmap(m + 2 * PAGE, PAGE);
   m += PAGE;

   srand(7);
   for (long n = 0; n < runs; n++) {
      unsigned size = 1u << rand() % 3, room = PAGE / size;
      unsigned count = 1 + rand() % (rand() % 4 ? 40 : 700);
      unsigned at = rand() % 3 == 0 ? room - count : rand() % 3 ? 0 : rand() % (room - count + 1);
      unsigned kind = rand() % 5, token = rand() % 4 == 0 ? rand() % 5 : rand() % 3 ? ~0u : 0xffff;
      for (unsigned i = 0; i < count; i++) {
         unsigned v = kind == 0 ? token : kind == 1 ? rand() % 5 : kind == 2 ? (rand() % 3 ? rand() : token)
                    : kind == 3 ? rand() * 3u : rand() % 1000;
         memcpy(m + (at + i) * size, &v, size);
      }
      struct pipe_draw_info info = {.index_size = size, .primitive_restart = rand() & 1, .restart_index = token};
      unsigned min, max, wmin, wmax;
      u_vbuf_get_minmax_index_mapped(&info, count, m + at * size, &min, &max);
      truth(size, info.primitive_restart, token, count, m + at * size, &wmin, &wmax);
      scans += min != wmin || max != wmax;
   }

   /* One buffer: a few places are drawn again and again, some bytes change in between. */
   struct panfrost_minmax_cache cache = {0};
   struct panfrost_resource buffer = {.index_cache = &cache, .bytes = m};
   struct panfrost_context context = {0};
   struct panfrost_batch batch = {.ctx = &context};
   for (long n = 0; n < 2 * runs; n++) {
      if (n == runs) {   /* From here the graphics chip writes: nobody tells the memory of ranges. */
#ifdef GPU_WRITES
         cache.gpu_writes = true;
#endif
      }
      if (rand() % 3 == 0) {
         struct pipe_transfer t = {.usage = PIPE_MAP_WRITE};
         t.box.width = 1 + rand() % 64;
         t.box.x = rand() % (1024 - t.box.width);
         for (int i = 0; i < t.box.width; i++)
            m[t.box.x + i] = rand();
         if (n < runs)
            panfrost_minmax_cache_invalidate(&cache, &t);
      }
      if (rand() % 50 == 0)
         context.size = 1u << rand() % 3, context.restart = rand() & 1, context.token = rand() % 2 ? 0xff : 0xffff;
      if (!context.size)
         continue;
      struct pipe_draw_info info = {.index_size = context.size, .primitive_restart = context.restart, .restart_index = context.token};
      info.index.resource = &buffer;
      struct pipe_draw_start_count_bias draw = {.start = rand() % 8 * 16, .count = 24};
      unsigned min, max, wmin, wmax;
      panfrost_get_index_buffer_bounded(&batch, &info, &draw, &min, &max);
      truth(context.size, context.restart, context.token, draw.count, m + draw.start * context.size, &wmin, &wmax);
      *(n < runs ? &remembered : &chip) += min != wmin || max != wmax;
   }
   printf("%ld lists wrong, %ld draws from a buffer that the processor changes, %ld that the graphics chip changes, of %ld each\n",
          scans, remembered, chip, runs);
   return (scans != 0) | (remembered != 0) << 1 | (chip != 0) << 2;
}
