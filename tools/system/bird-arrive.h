/* SPDX-License-Identifier: GPL-3.0-or-later
 *
 * A game starts while its file still comes in.
 *
 * Reading 16 MB from the card takes 0.7 s, unzipping and summing it more, and a
 * core needs a fraction of it for its first pictures. bird_arrive() returns the
 * game's place in memory at once and fills it on a thread, from the front, from a
 * plain file or a member of a zip. What isn't there yet can't be touched: a read
 * of it faults, and the handler waits for that piece. The core sees no difference.
 *
 * Only for a core that keeps the data where it is and says so (persistent_data in
 * its content override). One that copies all of it first would only wait. Such a
 * core must not hand unread parts to the kernel, which would fail and not wait.
 *
 * A GBA cartridge's whole space of 32 MiB follows the game's first byte, zero past its
 * end and writable, for a core that reads and repeats the cartridge there.
 *
 * A card that can't be read or a damaged zip ends the program at once, before the
 * game can save anything made from half a cartridge. */
#ifndef BIRD_ARRIVE_H
#define BIRD_ARRIVE_H
#include <errno.h>
#include <fcntl.h>
#include <linux/futex.h>
#include <pthread.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <zlib.h>

#define BIRD_ARRIVE_PIECE (128u * 1024)
#define BIRD_ARRIVE_MAX   (256u << 20)
#define BIRD_ARRIVE_GBA   (32u << 20)

static struct
{
   uint8_t *base;          /* what the core gets */
   uint8_t *fill;          /* where a piece is made, then moved to base */
   uint32_t size, room;    /* bytes, and rounded up to pages */
   uint32_t reserved;      /* the addresses that are ours from base */
   uint32_t there;         /* so many bytes have arrived */
   uint32_t crc;           /* what a zip says, else 0 */
   uint32_t packed;        /* bytes of a zip member still to read */
   uint64_t at;            /* where the data starts, or goes on */
   int fd;
   bool zip, stop;
   pthread_t thread;
   struct sigaction before;
} bird_arrival = { .fd = -1 };

static bool bird_arrive_read(uint64_t at, void *to, size_t size)
{
   size_t done = 0;
   while (done < size)
   {
      ssize_t got = pread(bird_arrival.fd, (uint8_t*)to + done, size - done, at + done);
      if (got < 0 && errno == EINTR)
         continue;
      if (got <= 0)
         return false;
      done += got;
   }
   return true;
}

static void bird_arrive_fault(int number, siginfo_t *info, void *context)
{
   static int late;
   uintptr_t at = (uintptr_t)info->si_addr - (uintptr_t)bird_arrival.base;
   int error    = errno;
   (void)number;
   (void)context;
   if (bird_arrival.base && info->si_code == SEGV_ACCERR && at < bird_arrival.room)
   {
      uint32_t there = __atomic_load_n(&bird_arrival.there, __ATOMIC_ACQUIRE);
      /* It can arrive between the fault and this line, but not again and again. */
      if (there <= at || __atomic_add_fetch(&late, 1, __ATOMIC_RELAXED) < 1000)
      {
         while (there <= at)
         {
            syscall(SYS_futex, &bird_arrival.there, FUTEX_WAIT_PRIVATE, there, NULL, NULL, 0);
            there = __atomic_load_n(&bird_arrival.there, __ATOMIC_ACQUIRE);
         }
         errno = error;
         return;
      }
   }
   /* A real one: let it happen again without us. */
   sigaction(SIGSEGV, &bird_arrival.before, NULL);
   errno = error;
}

static bool bird_arrive_fill(z_stream *z, uint8_t *in, size_t in_size, uint8_t *to, uint32_t at, uint32_t size)
{
   if (!bird_arrival.zip)
      return bird_arrive_read(bird_arrival.at + at, to, size);
   z->next_out  = to;
   z->avail_out = size;
   while (z->avail_out)
   {
      int result;
      if (!z->avail_in)
      {
         uint32_t part = bird_arrival.packed < in_size ? bird_arrival.packed : in_size;
         if (!part || !bird_arrive_read(bird_arrival.at, in, part))
            return false;
         bird_arrival.at     += part;
         bird_arrival.packed -= part;
         z->next_in           = in;
         z->avail_in          = part;
      }
      result = inflate(z, Z_NO_FLUSH);
      if (result != Z_OK && (result != Z_STREAM_END || z->avail_out))
         return false;
   }
   return true;
}

static void *bird_arrive_main(void *unused)
{
   z_stream z      = {0};
   size_t in_size  = 64 * 1024;
   uint8_t *in     = bird_arrival.zip ? (uint8_t*)malloc(in_size) : NULL;
   bool good       = !bird_arrival.zip || (in && inflateInit2(&z, -MAX_WBITS) == Z_OK);
   uint32_t sum    = 0;
   uint32_t at;

   for (at = 0; good && at < bird_arrival.size && !__atomic_load_n(&bird_arrival.stop, __ATOMIC_RELAXED); at += BIRD_ARRIVE_PIECE)
   {
      uint32_t left  = bird_arrival.size - at;
      uint32_t size  = left < BIRD_ARRIVE_PIECE ? left : BIRD_ARRIVE_PIECE;
      uint32_t whole = bird_arrival.room - at < BIRD_ARRIVE_PIECE ? bird_arrival.room - at : BIRD_ARRIVE_PIECE;
      uint8_t *piece = bird_arrival.fill + at;

      if (!(good = bird_arrive_fill(&z, in, in_size, piece, at, size)))
         break;
      if (bird_arrival.zip)
      {
         sum = crc32(sum, piece, size);
         /* The last piece is held back until the sum is right. */
         if (left <= BIRD_ARRIVE_PIECE && !(good = sum == bird_arrival.crc))
            break;
      }
      if (!(good = mremap(piece, whole, whole, MREMAP_MAYMOVE | MREMAP_FIXED, bird_arrival.base + at) != MAP_FAILED))
         break;
      __atomic_store_n(&bird_arrival.there, at + whole, __ATOMIC_RELEASE);
      syscall(SYS_futex, &bird_arrival.there, FUTEX_WAKE_PRIVATE, INT32_MAX, NULL, NULL, 0);
   }
   if (!good)
   {
      static const char text[] = "bird-arrive: the game's file could not be read to its end\n";
      if (write(STDERR_FILENO, text, sizeof(text) - 1)) { }
      _exit(EXIT_FAILURE);
   }
   if (bird_arrival.zip)
      inflateEnd(&z);
   free(in);
   return unused;
}

static uint32_t bird_arrive_number(const uint8_t *from, unsigned bytes)
{
   uint32_t number = 0;
   while (bytes--)
      number = number << 8 | from[bytes];
   return number;
}

/* Finds a member the common way: one volume, sizes below 4 GB, no password. */
static bool bird_arrive_member(uint64_t length, const char *member)
{
   uint8_t end[1024], head[30];
   uint8_t *list    = NULL;
   ssize_t part     = length < sizeof(end) ? length : sizeof(end);
   size_t name_size = strlen(member);
   uint32_t size, from, at;
   ssize_t i;
   bool found       = false;

   if (part < 22 || !bird_arrive_read(length - part, end, part))
      return false;
   for (i = part - 22; i >= 0; i--)
      if (!memcmp(end + i, "PK\5\6", 4) && i + 22 + bird_arrive_number(end + i + 20, 2) == part)
         break;
   if (i < 0)
      return false;
   size = bird_arrive_number(end + i + 12, 4);
   from = bird_arrive_number(end + i + 16, 4);
   if ((uint64_t)from + size > length || !(list = (uint8_t*)malloc(size ? size : 1)) || !bird_arrive_read(from, list, size))
      goto done;
   for (at = 0; !found && size - at >= 46 && !memcmp(list + at, "PK\1\2", 4); )
   {
      const uint8_t *entry = list + at;
      uint32_t name        = bird_arrive_number(entry + 28, 2);
      uint32_t next        = 46 + name + bird_arrive_number(entry + 30, 2) + bird_arrive_number(entry + 32, 2);
      if (next > size - at)
         break;
      if (name == name_size && !memcmp(entry + 46, member, name))
      {
         uint32_t offset     = bird_arrive_number(entry + 42, 4);
         bird_arrival.crc    = bird_arrive_number(entry + 16, 4);
         bird_arrival.packed = bird_arrive_number(entry + 20, 4);
         bird_arrival.size   = bird_arrive_number(entry + 24, 4);
         if (   (entry[8] & 1) || bird_arrive_number(entry + 10, 2) != 8
             || !bird_arrive_read(offset, head, sizeof(head)) || memcmp(head, "PK\3\4", 4))
            break;
         bird_arrival.at = (uint64_t)offset + 30 + bird_arrive_number(head + 26, 2) + bird_arrive_number(head + 28, 2);
         found           = bird_arrival.at + bird_arrival.packed <= length;
      }
      at += next;
   }
done:
   free(list);
   return found;
}

/* Frees what bird_arrive() gave. False if this is something else. */
static bool bird_arrive_free(const void *data)
{
   if (!data || data != bird_arrival.base)
      return false;
   __atomic_store_n(&bird_arrival.stop, true, __ATOMIC_RELAXED);
   pthread_join(bird_arrival.thread, NULL);
   sigaction(SIGSEGV, &bird_arrival.before, NULL);
   munmap(bird_arrival.base, bird_arrival.reserved);
   /* What was moved from here may long be someone else's. */
   if (bird_arrival.there < bird_arrival.room)
      munmap(bird_arrival.fill + bird_arrival.there, bird_arrival.room - bird_arrival.there);
   close(bird_arrival.fd);
   memset(&bird_arrival, 0, sizeof(bird_arrival));
   bird_arrival.fd = -1;
   return true;
}

/* Goes to the core with the game: nobody else reads the data once the core runs, so it
 * may write there, and the sum that a zip says, so that it needn't wait for the end to
 * make its own. */
static char *bird_arrive_meta(const void *data)
{
   char text[40];
   if (!data || data != bird_arrival.base)
      return NULL;
   /* The words are read by mgba-arrive.patch and arqgba-arrive.patch. */
   if (bird_arrival.zip)
      snprintf(text, sizeof(text), "bird-arrive crc32=%08x", bird_arrival.crc);
   else
      strcpy(text, "bird-arrive");
   if (bird_arrival.reserved >= BIRD_ARRIVE_GBA)
      strcat(text, " whole");
   return strdup(text);
}

/* path is a file, or zip#member. NULL if it has to be loaded the usual way. */
static uint8_t *bird_arrive(const char *path, bool zip, int64_t *size, uint32_t *crc)
{
   struct sigaction action;
   struct stat file;
   const char *member = zip ? strrchr(path, '#') : NULL;
   char *whole;
   long page          = sysconf(_SC_PAGESIZE);

   if (bird_arrival.base || (zip && (!member || member - path < 4 || strncasecmp(member - 4, ".zip", 4))))
      return NULL;
   if (!(whole = strdup(path)))
      return NULL;
   if (zip)
      whole[member - path] = '\0';
   bird_arrival.fd = open(whole, O_RDONLY | O_CLOEXEC);
   free(whole);
   if (bird_arrival.fd < 0)
      return NULL;
   bird_arrival.zip = zip;
   if (fstat(bird_arrival.fd, &file) || !S_ISREG(file.st_mode) || file.st_size > BIRD_ARRIVE_MAX)
      goto usual;
   bird_arrival.size = file.st_size;
   if (zip && !bird_arrive_member(file.st_size, member + 1))
      goto usual;
   if (bird_arrival.size <= BIRD_ARRIVE_PIECE || bird_arrival.size > BIRD_ARRIVE_MAX)
      goto usual;
   posix_fadvise(bird_arrival.fd, 0, 0, POSIX_FADV_SEQUENTIAL);
   bird_arrival.room = (bird_arrival.size + page - 1) & -page;
   bird_arrival.fill = (uint8_t*)mmap(NULL, bird_arrival.room, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
   bird_arrival.reserved = bird_arrival.room;
   {
      const char *name = zip ? member : path, *dot = strrchr(name, '.');
      if (dot && !strcasecmp(dot, ".gba") && bird_arrival.room < BIRD_ARRIVE_GBA)
         bird_arrival.reserved = BIRD_ARRIVE_GBA;
   }
   bird_arrival.base = (uint8_t*)mmap(NULL, bird_arrival.reserved, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
   if (bird_arrival.fill == MAP_FAILED || bird_arrival.base == MAP_FAILED)
      goto unmap;
   if (bird_arrival.reserved > bird_arrival.room
       && mprotect(bird_arrival.base + bird_arrival.room, bird_arrival.reserved - bird_arrival.room, PROT_READ | PROT_WRITE))
      goto unmap;
   memset(&action, 0, sizeof(action));
   action.sa_sigaction = bird_arrive_fault;
   action.sa_flags     = SA_SIGINFO | SA_RESTART | SA_ONSTACK;
   sigemptyset(&action.sa_mask);
   if (sigaction(SIGSEGV, &action, &bird_arrival.before))
      goto unmap;
   if (pthread_create(&bird_arrival.thread, NULL, bird_arrive_main, NULL))
   {
      sigaction(SIGSEGV, &bird_arrival.before, NULL);
      goto unmap;
   }
   *size = bird_arrival.size;
   *crc  = bird_arrival.crc;
   return bird_arrival.base;
unmap:
   if (bird_arrival.fill != MAP_FAILED)
      munmap(bird_arrival.fill, bird_arrival.room);
   if (bird_arrival.base != MAP_FAILED)
      munmap(bird_arrival.base, bird_arrival.reserved);
usual:
   close(bird_arrival.fd);
   memset(&bird_arrival, 0, sizeof(bird_arrival));
   bird_arrival.fd = -1;
   return NULL;
}
#endif
