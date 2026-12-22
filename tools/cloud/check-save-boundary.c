/* Raw bird-save publisher boundary fixture. Run only on a disposable
 * guest filesystem. The host can kill QEMU when SAVE_CUT is printed.
 * This does not simulate RetroArch/RZIP or a physical SD controller. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>

static bool tracing;
static long stop = -1, step;

static void boundary(const char *what, const char *phase)
{
   if (!tracing)
      return;
   const int saved_errno = errno;
   printf("SAVE_STEP %ld %s %s\n", step, what, phase);
   fflush(stdout);
   if (step++ == stop)
   {
      puts("SAVE_CUT");
      fflush(stdout);
      for (;;)
         pause();
   }
   errno = saved_errno;
}

/* Wrap only the actual publisher calls in this test translation unit.
 * A successful operation is not itself a durability promise. */
#define BEFORE(name) boundary(#name, "before")
#define AFTER(name) boundary(#name, "after")
static int traced_mkstemp(char *path)
{
   BEFORE(mkstemp); int result = mkstemp(path); AFTER(mkstemp); return result;
}
static ssize_t traced_write(int fd, const void *buf, size_t length)
{
   BEFORE(write); ssize_t result = write(fd, buf, length); AFTER(write); return result;
}
static int traced_fsync(int fd)
{
   struct stat st;
   assert(!fstat(fd, &st));
   const char *kind = S_ISDIR(st.st_mode) ? "directory-fsync" : "file-fsync";
   boundary(kind, "before"); int result = fsync(fd); boundary(kind, "after"); return result;
}
static int traced_close(int fd)
{
   BEFORE(close); int result = close(fd); AFTER(close); return result;
}
static int traced_rename(const char *from, const char *to)
{
   BEFORE(rename); int result = rename(from, to); AFTER(rename); return result;
}
static int traced_unlink(const char *path)
{
   BEFORE(unlink); int result = unlink(path); AFTER(unlink); return result;
}
static int traced_fchmod(int fd, mode_t mode)
{
   BEFORE(fchmod); int result = fchmod(fd, mode); AFTER(fchmod); return result;
}
static int traced_fchown(int fd, uid_t uid, gid_t gid)
{
   BEFORE(fchown); int result = fchown(fd, uid, gid); AFTER(fchown); return result;
}
#define BIRD_SAVE_RAW 1
#define mkstemp traced_mkstemp
#define write traced_write
#define fsync traced_fsync
#define close traced_close
#define rename traced_rename
#define unlink traced_unlink
#define fchmod traced_fchmod
#define fchown traced_fchown
#include "../system/bird-save.h"
#undef mkstemp
#undef write
#undef fsync
#undef close
#undef rename
#undef unlink
#undef fchmod
#undef fchown

#define FIXTURE "bird-save-boundary-fixture"
#define BATTERY "fixture.srm"
#define STATE "fixture.state.auto"
static const char magic[] = "birdOS disposable raw save boundary fixture\n";
static unsigned char bytes[65536];

static void pattern(unsigned seed, size_t n)
{
   for (size_t i = 0; i < n; i++)
      bytes[i] = (unsigned char)(seed * 37u + i * 19u + (i >> 8));
}

static void publish(const char *file, unsigned seed, size_t n)
{
   pattern(seed, n);
   struct bird_save *out = bird_save_begin(file, false);
   assert(out);
   bool complete = bird_save_chunk(out, bytes, n / 2) &&
                   bird_save_chunk(out, bytes + n / 2, n - n / 2);
   assert(bird_save_publish(out, complete, NULL) == BIRD_COMMITTED);
}

static unsigned generation(const char *file, unsigned old, unsigned newer, size_t n)
{
   unsigned char found[sizeof(bytes)];
   FILE *in = fopen(file, "rb");
   assert(in && fread(found, 1, n, in) == n && fgetc(in) == EOF &&
          !ferror(in) && !fclose(in));
   pattern(old, n);
   if (!memcmp(found, bytes, n))
      return 0;
   pattern(newer, n);
   assert(!memcmp(found, bytes, n));
   return 1;
}

int main(int argc, char **argv)
{
   assert(argc >= 3 && argc <= 5 && !chdir(argv[1]));
   if (!strcmp(argv[2], "seed"))
   {
      assert(argc == 3 && !mkdir(FIXTURE, 0700) && !chdir(FIXTURE));
      int marker = open("fixture.marker", O_WRONLY | O_CREAT | O_EXCL, 0600);
      assert(marker >= 0 && write(marker, magic, sizeof(magic)) == (ssize_t)sizeof(magic) &&
             !fsync(marker) && !close(marker));
      publish(BATTERY, 1, 8192);
      publish(STATE, 2, sizeof(bytes));
      sync();
      puts("SAVE_SEEDED");
      return 0;
   }
   /* Refuse a directory not explicitly created by this fixture. */
   assert(!chdir(FIXTURE));
   char marker[sizeof(magic)];
   FILE *in = fopen("fixture.marker", "rb");
   assert(in && fread(marker, 1, sizeof(marker), in) == sizeof(marker) &&
          fgetc(in) == EOF && !fclose(in) && !memcmp(marker, magic, sizeof(marker)));
   if (!strcmp(argv[2], "publish"))
   {
      assert(argc <= 4);
      if (argc == 4)
      {
         char *end;
         stop = strtol(argv[3], &end, 10);
         assert(!*end && stop >= 0);
      }
      tracing = true;
      publish(BATTERY, 3, 8192);
      puts("SAVE_BATTERY_COMMITTED"); fflush(stdout);
      publish(STATE, 4, sizeof(bytes));
      puts("SAVE_STATE_COMMITTED"); fflush(stdout);
      if (argc == 4)
         return 1;  /* The requested boundary was not observed. */
      return 0;
   }
   assert(!strcmp(argv[2], "verify") && argc == 5);
   unsigned battery = generation(BATTERY, 1, 3, 8192);
   unsigned state = generation(STATE, 2, 4, sizeof(bytes));
   assert((!strcmp(argv[3], "0") || !strcmp(argv[3], "1")) &&
          (!strcmp(argv[4], "0") || !strcmp(argv[4], "1")));
   unsigned min_battery = (unsigned)atoi(argv[3]), min_state = (unsigned)atoi(argv[4]);
   assert(battery >= min_battery &&
          state >= min_state && state <= battery);
   printf("SAVE_VERIFIED battery=%u state=%u\n", battery, state);
}
