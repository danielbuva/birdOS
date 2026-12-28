/* SPDX-License-Identifier: GPL-2.0-or-later
 * Reads files the way RetroArch reads a position and prints what came of it (check-unpack.py). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <zlib.h>
#include <stdbool.h>
#include <streams/file_stream.h>
#include <streams/rzip_stream.h>

/* How often several threads began, and how often one had to do it again */
static int wide, again;
void *__real_slock_new(void);
void *__wrap_slock_new(void)
{
   wide++;
   return __real_slock_new();
}

int64_t __real_filestream_seek(RFILE *file, int64_t at, int from);
int64_t __wrap_filestream_seek(RFILE *file, int64_t at, int from)
{
   again += at != 0;
   return __real_filestream_seek(file, at, from);
}

static double now(void)
{
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

/* check-unpack STEP FILE... : STEP 0 asks for all of it at once.
 * check-unpack time ROUNDS FILE */
int main(int argc, char **argv)
{
   int rounds = argc == 4 && !strcmp(argv[1], "time") ? atoi(argv[2]) : 0, i;
   int64_t step = rounds ? 0 : atoll(argv[1]);
   for (i = rounds ? 3 : 2; i < argc || rounds > 0;)
   {
      double start       = now();
      wide = again       = 0;
      rzipstream_t *file = rzipstream_open(argv[i], RETRO_VFS_FILE_ACCESS_READ);
      int64_t size       = file ? rzipstream_get_size(file) : -1, done = 0, got = -2;
      uint8_t *data      = size > 0 && size < 1 << 28 ? calloc(1, size + 1) : NULL;
      if (data)
      {
         while (done < size)
         {
            int64_t want = step && step < size - done ? step : size - done;
            if ((got = rzipstream_read(file, data + done, want)) != want)
               break;
            done += got;
         }
         if (data[size])
            return 2; /* past the end */
      }
      if (rounds)
      {
         printf("%.2f\n", now() - start);
         rounds--;
      }
      else
         printf("%d size %lld got %lld at %lld %s end %d sum %08lx | %d %d\n", i - 2, (long long)size, (long long)got, (long long)done,
               data && done == size ? "whole" : "refused", file ? rzipstream_eof(file) : 0, done ? crc32(0, data, done) : 0ul, wide, again);
      free(data);
      if (file)
         rzipstream_close(file);
      if (!rounds)
         i++;
   }
   return 0;
}
