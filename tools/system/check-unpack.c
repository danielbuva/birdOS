/* SPDX-License-Identifier: GPL-2.0-or-later
 * Reads and writes files the way RetroArch does with a position, and says what came of it (check-unpack.py). */
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <zlib.h>
#include <rthreads/rthreads.h>
#include <streams/file_stream.h>
#include <streams/rzip_stream.h>

/* How often several threads began, and how often one had to do it again */
static int wide, again;
slock_t *counted_slock_new(void)
{
   wide++;
   return slock_new();
}

int64_t counted_filestream_seek(RFILE *file, int64_t at, int from)
{
   again += at != 0;
   return filestream_seek(file, at, from);
}

#ifdef BIRD_LIBDEFLATE
#include <libdeflate.h>
#include <stdatomic.h>
static atomic_bool decoded;
static atomic_uint allocs;
struct libdeflate_compressor *test_compressor(int level)
{
   const char *mode = getenv("BIRD_TEST_ENCODER");
   unsigned n = atomic_fetch_add(&allocs, 1);
   if (mode && (!strcmp(mode, "none") || (n && !strcmp(mode, "owner"))))
      return NULL;
   return libdeflate_alloc_compressor(level);
}
enum libdeflate_result counted_decode(struct libdeflate_decompressor *d,
      const void *in, size_t size, void *out, size_t room, size_t *used, size_t *put)
{
   atomic_store(&decoded, true);
   return libdeflate_zlib_decompress_ex(d, in, size, out, room, used, put);
}
#endif

static double now(void)
{
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

/* Packs a file of bytes, as a position is written. LIMIT is where the card is full. */
static int pack(const char *from, const char *to, int64_t step, long limit)
{
   FILE *file    = fopen(from, "rb");
   uint8_t *data = malloc(1 << 28);
   int64_t size  = fread(data, 1, 1 << 28, file), done = 0, got = 0;
   struct rlimit most = {limit, limit};
   double start  = now();
   rzipstream_t *out;
   fclose(file);
   signal(SIGXFSZ, SIG_IGN);
   if (limit >= 0 && setrlimit(RLIMIT_FSIZE, &most))
   {
      free(data);
      perror("setrlimit");
      return 1;
   }
   if (!(out = rzipstream_open(to, RETRO_VFS_FILE_ACCESS_WRITE)))
      return printf("not opened\n"), 0;
   while (done < size)
   {
      int64_t want = step && step < size - done ? step : size - done;
      if ((got = rzipstream_write(out, data + done, want)) != want)
         break;
      done += got;
   }
   got = rzipstream_close(out);
   if (done == size && !got)
      printf("written | %d %.2f\n", wide, now() - start);
   else
      printf("failed | %d 0\n", wide);
   free(data);
   return 0;
}

/* check-unpack STEP FILE... : STEP 0 asks for all of it at once.
 * check-unpack time ROUNDS FILE
 * check-unpack pack FROM TO STEP LIMIT : LIMIT -1 for none */
int main(int argc, char **argv)
{
   if (argc == 6 && !strcmp(argv[1], "pack"))
      return pack(argv[2], argv[3], atoll(argv[4]), atol(argv[5]));
   int rounds = argc == 4 && !strcmp(argv[1], "time") ? atoi(argv[2]) : 0, i;
   int64_t step = rounds ? 0 : atoll(argv[1]);
   for (i = rounds ? 3 : 2; i < argc || rounds > 0;)
   {
      double start       = now();
      wide = again       = 0;
#ifdef BIRD_LIBDEFLATE
      atomic_store(&decoded, false);
#endif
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
#ifdef BIRD_LIBDEFLATE
         if (wide && !again && done == size && !atomic_load(&decoded))
            return fprintf(stderr, "Parallel read missed libdeflate\n"), 3;
#endif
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
