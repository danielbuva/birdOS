/* Run in a new, empty directory. The full frontend exercises RZIP.
 * Here a stand-in exposes short writes and late compression failures. */
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

typedef FILE rzipstream_t;
#define RETRO_VFS_FILE_ACCESS_WRITE 2
static int short_write, close_error, sync_error;
/* A card with room for `spare` bytes, and for all a moment after the held file (bird-room.h)
 * has gone. Another thread may take it, before it leaves its mark: 1 after this one has seen
 * the file, 2 before. */
static int spare = -1, room, taken, gone;
#define ROOM "held"
static int full(void)
{
   return spare >= 0 && !room;
}

static ssize_t check_write(int fd, const void *data, size_t length)
{
   if (!full())
      return write(fd, data, length);
   if (!spare)
   {
      errno = ENOSPC;
      return -1;
   }
   length = length < (size_t)spare ? length : (size_t)spare;
   spare -= length;
   return write(fd, data, length);
}

static int others(const char *name, int when)
{
   if (taken != when || strcmp(name, ROOM))
      return 0;
   taken = 0;
   gone = 1;
   return unlink(ROOM);
}

static int check_unlink(const char *name)
{
   assert(!others(name, 1));
   if (unlink(name))
      return -1;
   gone = gone || !strcmp(name, ROOM);
   return 0;
}

static int check_lstat(const char *name, struct stat *st)
{
   assert(!others(name, 2));
   return lstat(name, st);
}

static int check_usleep(useconds_t us)
{
   assert(us >= 1000 && us <= 20000);
   room = room || gone;
   gone = 0;
   return 0;
}

static int check_mkstemp(char *name)
{
   if (!full() || spare)
      return mkstemp(name);
   memset(name + strlen(name) - 6, '?', 6);
   errno = ENOSPC;
   return -1;
}

static FILE *rzipstream_open(const char *path, int mode)
{
   int fd;
   assert(mode == RETRO_VFS_FILE_ACCESS_WRITE);
   assert(sscanf(path, "/proc/self/fd/%d", &fd) == 1);
   return fdopen(dup(fd), "wb");
}

static long rzipstream_write(FILE *file, const void *data, size_t length)
{
   return (long)fwrite(data, 1, length - short_write, file);
}

static int rzipstream_close(FILE *file)
{
   return fclose(file) || close_error ? -1 : 0;
}

static int check_sync(int fd)
{
   struct stat st;
   assert(!fstat(fd, &st));
   if (sync_error == (S_ISDIR(st.st_mode) ? 2 : 1))
      return -1;
   return fsync(fd);
}

#define fsync check_sync
#define write check_write
#define mkstemp check_mkstemp
#define unlink check_unlink
#define lstat check_lstat
#define usleep check_usleep
#define BIRD_SAVE_ROOM ROOM
#define BIRD_SAVE_GIVEN "given"
#include "bird-save.h"
#undef fsync
#undef write
#undef mkstemp
#undef unlink
#undef lstat
#undef usleep

static void hold(int bytes)
{
   int fd = open(ROOM, O_WRONLY | O_CREAT | O_EXCL, 0600);
   assert(fd >= 0 && !close(fd) && access("given", F_OK));
   spare = bytes;
   room = 0;
}

static void expect(const char *path, const char *bytes)
{
   char data[32];
   size_t n = strlen(bytes);
   FILE *in = fopen(path, "rb");
   assert(in && fread(data, 1, sizeof(data), in) == n);
   assert(!memcmp(data, bytes, n) && !fclose(in));
}

int main(void)
{
   const char *name = "title & space.auto";
   struct bird_save *a, *b;
   struct bird_previous undo = {-1, 0};
   char buf[16];
   struct dirent *entry;
   DIR *dir;
   assert(!access(".", W_OK) && access(name, F_OK) && errno == ENOENT);
   assert(!bird_save_buffer("missing/path", "a", 1, false));
   assert(!bird_save_buffer(".", "a", 1, false));
   assert(bird_save_buffer(name, "good", 4, false));
   sync_error = 2;
   assert(!bird_save_buffer(name, "visible", 7, false));
   expect(name, "visible");
   sync_error = 0;
   assert(bird_save_buffer(name, "good", 4, false));
   /* The name changed, so what it replaced is still there to go back to. */
   a = bird_save_begin(name, false);
   assert(a && bird_save_chunk(a, "maybe", 5));
   sync_error = 2;
   assert(!bird_save_end(a, true, &undo));
   sync_error = 0;
   expect(name, "maybe");
   assert(undo.length == 4 && pread(undo.fd, buf, sizeof(buf), 0) == 4 && !memcmp(buf, "good", 4));
   assert(!close(undo.fd) && bird_save_buffer(name, "good", 4, false));
   undo.fd = -1;
   a = bird_save_begin(name, true);
   assert(a && bird_save_chunk(a, "old", 3));
   expect(name, "good");
   assert(!bird_save_end(a, false, &undo) && undo.fd < 0);
   short_write = 1;
   assert(!bird_save_buffer(name, "bad", 3, true));
   short_write = 0;
   close_error = 1;
   assert(!bird_save_buffer(name, "bad", 3, true));
   close_error = 0;
   sync_error = 1;
   assert(!bird_save_buffer(name, "bad", 3, false));
   sync_error = 0;
   expect(name, "good");
   a = bird_save_begin(name, true);
   b = bird_save_begin(name, false);
   assert(a && b && bird_save_chunk(a, "ne", 2) && bird_save_chunk(a, "w", 1));
   assert(bird_save_chunk(b, "late", 4));
   assert(bird_save_end(a, true, &undo));
   assert(!bird_save_end(b, true, NULL));
   expect(name, "new");
   assert(undo.fd >= 0 && undo.length == 4);
   assert(pread(undo.fd, buf, sizeof(buf), 0) == 4 && !memcmp(buf, "good", 4));
   assert(bird_save_buffer(name, buf, 4, false) && !close(undo.fd));
   expect(name, "good");
   if (!symlink(name, "link"))
   {
      struct stat info;
      assert(bird_save_buffer("link", "linked", 6, false));
      assert(!lstat("link", &info) && S_ISLNK(info.st_mode));
      expect(name, "linked");
      assert(!unlink("link"));
      assert(!symlink("absent", "link"));
      assert(!bird_save_buffer("link", "bad", 3, false));
      assert(!unlink("link"));
   }
   else
      assert(errno == EOPNOTSUPP || errno == EPERM || errno == ENOSYS);
   /* A full card. The room that is held goes to the save, and only then: at its first
    * byte, in the middle, before the file exists. */
   for (int bytes = -1; bytes < 4; bytes++)
   {
      hold(bytes < 0 ? 8 : bytes);
      assert(bird_save_buffer(name, bytes & 1 ? "odd" : "even", bytes & 1 ? 3 : 4, false));
      expect(name, bytes & 1 ? "odd" : "even");
      assert(access(ROOM, F_OK) == (bytes < 0 || bytes == 3 ? 0 : -1));
      assert(access(ROOM, F_OK) ? !unlink("given") : !unlink(ROOM) && access("given", F_OK));
   }
   /* A battery save and a state at once: the other one takes it, and both are saved. */
   for (int when = 1; when < 3; when++)
      for (int bytes = 0; bytes < 4; bytes++)
      {
         hold(bytes);
         taken = when;
         assert(bird_save_buffer(name, "both", 4, false) && !taken);
         assert(access("given", F_OK) && access(ROOM, F_OK));
         expect(name, "both");
      }
   /* There is none, or something else has its name: the save fails as ever. */
   spare = 2;
   room = 0;
   assert(bird_save_buffer(name, "ok", 2, false));
   spare = 2;
   assert(!bird_save_buffer(name, "lost", 4, false));
   spare = 0;
   assert(!bird_save_buffer(name, "lost", 4, false));
   assert(!symlink("/dev/null", ROOM));
   assert(!bird_save_buffer(name, "lost", 4, false));
   assert(!unlink(ROOM) && access("given", F_OK));
   expect(name, "ok");
   spare = -1;
   assert(!unlink(name));
   dir = opendir(".");
   assert(dir);
   while ((entry = readdir(dir)))
      assert(!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, ".."));
   closedir(dir);
   puts("PASS checked save, conflict, cancellation, close failure, undo and cleanup");
}
