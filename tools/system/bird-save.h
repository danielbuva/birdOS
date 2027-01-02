/* Commit in the save's directory on Linux. A failed command leaves
 * the old file usable until rename. A failed directory sync leaves
 * the new name visible but its durability unknown. Unjournaled media
 * cannot guarantee power-loss recovery. Both ABIs use upstream RZIP. */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__    /* host checks on a Mac */
#define st_atim st_atimespec
#define st_mtim st_mtimespec
#define CLOCK_BOOTTIME CLOCK_MONOTONIC
#endif

/* A continuous update can revisit the same part of a save indefinitely.
 * A slow one can still be filling new sectors after eight looks. Once a
 * change has lasted six looks, remember which areas change. On a 128 KiB
 * card each bit stands for one 128-byte sector. Allow a busy save through
 * from the eighth look on, once it covers only areas we have seen before.
 * This is a guide. Cores provide no general end-of-save signal. */
struct bird_ram_watch { uint64_t area[16]; };

static inline bool bird_ram_repeats(const void *previous, const void *current,
      size_t size, unsigned looks, struct bird_ram_watch *watch)
{
   const uint8_t *a = (const uint8_t*)previous;
   const uint8_t *b = (const uint8_t*)current;
   size_t at, group, step;
   bool repeated = looks >= 8;
   if (looks < 6)
      return false;
   if (looks == 6)
      memset(watch, 0, sizeof(*watch));
   step = size / 1024 + (size % 1024 != 0);
   for (at = group = 0; at < size; group++)
   {
      size_t span = size - at < 64 * step ? size - at : 64 * step;
      uint64_t changed = 0;
      size_t pos, index;
      if (watch->area[group] != UINT64_MAX && memcmp(a + at, b + at, span))
      {
         for (pos = index = 0; pos < span; pos += step, index++)
         {
            size_t n = span - pos < step ? span - pos : step;
            if (memcmp(a + at + pos, b + at + pos, n))
               changed |= UINT64_C(1) << index;
         }
         if (changed & ~watch->area[group])
            repeated = false;
         watch->area[group] |= changed;
      }
      at += span;
   }
   return repeated;
}

/* Is there surely no file of this name? Only the card's own "no such file" says
 * so, or a path that no file can have. After any other error it may be there, and
 * nothing may be put in its place. */
static inline bool bird_no_such(int error)
{
   return error == ENOENT || error == ENOTDIR || error == ENAMETOOLONG;
}

static inline bool bird_absent(const char *path)
{
   struct stat info;
   return lstat(path, &info) && bird_no_such(errno);
}

/* The next name in a folder. A folder that can't be read to its end is not one
 * without the rest: `failed` is set then, and nothing may be called missing. */
static inline struct dirent *bird_next(DIR *dir, bool *failed)
{
   struct dirent *entry;
   errno = 0;
   entry = readdir(dir);
   if (!entry && errno)
      *failed = true;
   return entry;
}

/* An older save kept beside its successor: NAME.bird-N, and nothing after it. */
static inline bool bird_kept(const char *name)
{
   const char *dot = strrchr(name, '.');
   return dot && !strncmp(dot, ".bird-", 6) && dot[6] &&
         strspn(dot + 6, "0123456789") == strlen(dot + 6);
}

struct bird_previous {
   int fd;
   off_t length;
};

struct bird_save {
   int fd;
#ifndef BIRD_SAVE_RAW
   rzipstream_t *zip;
#endif
   const char *target;
   char *resolved;
   dev_t device;
   ino_t inode;
#ifdef BIRD_SAVE_EMPTY
   bool allow_empty;
#endif
   char stage[];
};

/* Keep the directory open from before rename until the new entry is
 * synced. Use the resolved target's directory for explicit save links. */
static int bird_save_parent(char *name)
{
   char *leaf = strrchr(name, '/');
   int fd;
   if (!leaf)
      return open(".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
   leaf++;
   char saved = *leaf;
   *leaf = 0;
   fd = open(name, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
   *leaf = saved;
   return fd;
}

static bool bird_save_sync(int dir)
{
   int result;
   do
      result = fsync(dir);
   while (result && errno == EINTR);
   return !close(dir) && !result;
}

enum bird_publication { BIRD_UNCHANGED, BIRD_VISIBLE, BIRD_COMMITTED };

/* Closing the encoder can write the final bytes. A dated copy finishes
 * the stream before setting its time, while the staging file is open. */
static inline bool bird_save_finish_stream(struct bird_save *out)
{
#ifndef BIRD_SAVE_RAW
   if (out->zip)
   {
      rzipstream_t *zip = out->zip;
      out->zip = NULL;
      return rzipstream_close(zip) == 0;
   }
#else
   (void)out;
#endif
   return true;
}

/* undo gets the file that was replaced, also when only BIRD_VISIBLE came of it. */
static enum bird_publication bird_save_publish(struct bird_save *out, bool complete,
      struct bird_previous *undo)
{
   struct stat file, entry;
   struct bird_previous prior = {-1, 0};
   bool own, valid_size, renamed = false;
   bool ok = false;
   if (!out)
      return BIRD_UNCHANGED;
   if (!bird_save_finish_stream(out))
      complete = false;
   own = !fstat(out->fd, &file) && !lstat(out->stage, &entry) &&
         file.st_dev == entry.st_dev && file.st_ino == entry.st_ino;
   valid_size = own && file.st_size > 0;
#ifdef BIRD_SAVE_EMPTY
   /* An empty OpenBOR device list is a complete record. Never treat
    * an empty emulator state or battery as a successful save. */
   valid_size |= out->allow_empty;
#endif
   if (own && complete && valid_size && !fsync(out->fd))
   {
      /* Don't overwrite a different save published during the write. */
      if (lstat(out->target, &entry) == 0)
      {
         ok = out->inode && out->inode == entry.st_ino && out->device == entry.st_dev;
         if (ok && undo && entry.st_size > 0)
         {
            /* The old inode survives rename until Undo or the next
             * replacement. Keep the exact encoded bytes without reading
             * and expanding an entire state on every manual save. */
            prior.fd = open(out->target, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
            ok = prior.fd >= 0 && !fstat(prior.fd, &file) &&
                  file.st_dev == entry.st_dev && file.st_ino == entry.st_ino;
            prior.length = entry.st_size;
         }
      }
      else
         ok = !out->inode && errno == ENOENT;
   }
   if (close(out->fd))
      ok = false;
   if (ok)
   {
      int dir = bird_save_parent(out->stage);
      if (dir < 0)
         ok = false;
      else if (rename(out->stage, out->target))
      {
         close(dir);
         ok = false;
      }
      else
      {
         renamed = true;
         ok = bird_save_sync(dir);
      }
   }
   if (renamed && undo)
      *undo = prior;
   else if (prior.fd >= 0)
      close(prior.fd);
   if (own && !renamed)
      unlink(out->stage);
   free(out->resolved);
   free(out);
   return ok ? BIRD_COMMITTED : renamed ? BIRD_VISIBLE : BIRD_UNCHANGED;
}

static bool bird_save_end(struct bird_save *out, bool complete,
      struct bird_previous *undo)
{
   return bird_save_publish(out, complete, undo) == BIRD_COMMITTED;
}

/* A card filled to the last byte, for example over Wi-Fi during a game: 64 MB are held back
 * for saves (bird-room.h). A save on that card that finds no room takes them and tries once
 * more. The menu tells the person later. */
#ifndef BIRD_SAVE_ROOM
#define BIRD_SAVE_ROOM "/storage/bird-data/Bird/room-for-saves"
#endif
#ifndef BIRD_SAVE_GIVEN
#define BIRD_SAVE_GIVEN "/run/bird/room-given"
#endif
static bool bird_save_room(int beside)
{
   struct stat room, save;
   if (!lstat(BIRD_SAVE_ROOM, &room))
   {
      if (!S_ISREG(room.st_mode) || fstat(beside, &save) || room.st_dev != save.st_dev)
         return false;
      if (!unlink(BIRD_SAVE_ROOM))
      {
         int fd = open(BIRD_SAVE_GIVEN, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
         if (fd >= 0)
            close(fd);
         errno = ENOENT;
      }
   }
   /* Gone: this save took it, or another one at this very moment, as a battery save and a
    * state often come together. Its room is free a little after its name has gone. */
   if (errno != ENOENT)
      return false;
   usleep(10000);
   return true;
}

static struct bird_save *bird_save_begin(const char *path, bool compress)
{
   const char suffix[] = ".bird-save-XXXXXX";
   struct stat info;
   struct bird_save *out;
   const char *leaf;
   size_t prefix;
   char *resolved = NULL;
   bool found;

   if (!path || !*path)
      return NULL;
#ifdef BIRD_SAVE_RAW
   if (compress)
      return NULL;
#endif
   found = !lstat(path, &info);
   if (found && S_ISLNK(info.st_mode))
   {
      /* Retain explicit save links. Never replace a dangling link. */
      resolved = realpath(path, NULL);
      if (!resolved || lstat(resolved, &info))
         goto error;
      path = resolved;
   }
   if (found ? (!S_ISREG(info.st_mode) || info.st_nlink != 1 ||
                !(info.st_mode & 0222)) : errno != ENOENT)
      goto error;
   leaf = strrchr(path, '/');
   prefix = leaf ? (size_t)(leaf - path) + 1 : 0;
   out = (struct bird_save*)malloc(sizeof(*out) + prefix + sizeof(suffix));
   if (!out)
      goto error;
   memcpy(out->stage, path, prefix);
   memcpy(out->stage + prefix, suffix, sizeof(suffix));
   out->target = path;
   out->resolved = resolved;
   out->device = found ? info.st_dev : 0;
   out->inode = found ? info.st_ino : 0;
#ifdef BIRD_SAVE_EMPTY
   out->allow_empty = false;
#endif
#ifndef BIRD_SAVE_RAW
   out->zip = NULL;
#endif
   out->fd = mkstemp(out->stage);
   if (out->fd < 0 && errno == ENOSPC)
   {
      int dir = bird_save_parent(out->stage);
      memcpy(out->stage + prefix, suffix, sizeof(suffix));
      if (dir >= 0 && bird_save_room(dir))
         out->fd = mkstemp(out->stage);
      if (dir >= 0)
         close(dir);
   }
   if (out->fd < 0)
   {
      free(out);
      goto error;
   }
   if (fcntl(out->fd, F_SETFD, FD_CLOEXEC))
      goto abort;
   if (found)
   {
      struct stat created;
      if (fstat(out->fd, &created) ||
          ((created.st_uid != info.st_uid || created.st_gid != info.st_gid) &&
           fchown(out->fd, info.st_uid, info.st_gid)) ||
          ((created.st_mode & 0777) != (info.st_mode & 0777) &&
           fchmod(out->fd, info.st_mode & 0777)))
         goto abort;
   }
#ifndef BIRD_SAVE_RAW
   if (compress)
   {
      /* Open the descriptor we created, never a second name lookup
       * for a writable file on a user-accessible partition. */
      char proc[48];
      struct statvfs left;
      /* It can't try again in the middle. */
      if (!fstatvfs(out->fd, &left) && (uint64_t)left.f_bavail * left.f_frsize < 32u << 20)
         bird_save_room(out->fd);
      snprintf(proc, sizeof(proc), "/proc/self/fd/%d", out->fd);
      out->zip = rzipstream_open(proc, RETRO_VFS_FILE_ACCESS_WRITE);
      if (!out->zip)
         goto abort;
   }
#endif
   return out;
abort:
   bird_save_end(out, false, NULL);
   return NULL;
error:
   free(resolved);
   return NULL;
}

/* The six letters of an unfinished file that belongs to one save. */
static inline void bird_save_letters(const char *path, char *to)
{
   const char *leaf = strrchr(path, '/');
   uint32_t sum = 2166136261u;
   int i;
   for (leaf = leaf ? leaf + 1 : path; *leaf; leaf++)
      sum = (sum ^ (unsigned char)*leaf) * 16777619u;
   for (i = 0; i < 6; i++, sum >>= 5)
      to[i] = "abcdefghijklmnopqrstuvwxyz234567"[sum & 31];
}

/* Always the same name for the unfinished file of one save: what a kill leaves
 * is replaced by the next one. Only where one thread writes it. */
static inline bool bird_save_one_stage(struct bird_save *out)
{
   size_t length = strlen(out->stage);
   char *from = strdup(out->stage);
   bool ok;
   bird_save_letters(out->target, out->stage + length - 6);
   ok = from && !rename(from, out->stage);
   if (!ok && from)
      memcpy(out->stage, from, length);
   free(from);
   return ok;
}

/* Name the unfinished file for whoever cleans up after a kill. */
static inline void bird_save_note(const struct bird_save *out, const char *note)
{
   int fd = out ? open(note, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600) : -1;
   ssize_t n = fd < 0 ? 0 : write(fd, out->stage, strlen(out->stage));
   (void)n;
   if (fd >= 0)
      close(fd);
}

static bool bird_save_chunk(struct bird_save *out, const void *data, size_t length)
{
   const unsigned char *p = (const unsigned char*)data;
   bool again = false;
   if (!out || !p || !length || (uint64_t)length > INT64_MAX)
      return false;
#ifndef BIRD_SAVE_RAW
   if (out->zip)
      return rzipstream_write(out->zip, p, length) == (int64_t)length;
#endif
   do
   {
      ssize_t n = write(out->fd, p, length);
      if (n < 0 && errno == EINTR)
         continue;
      if (n < 0 && errno == ENOSPC && !again && bird_save_room(out->fd))
      {
         again = true;
         continue;
      }
      if (n <= 0)
         return false;
      p += n;
      length -= n;
   } while (length);
   return true;
}

/* A whole copy under another name, on the card with its folder when it says
 * so. exFAT can lose a file that is renamed to a new name (tools/save-model),
 * while a copy has blocks of its own: a cut leaves the old file as it was. */
static inline bool bird_save_copy(const char *from, const char *to,
      const char *note)
{
   char data[16384];
   struct stat st;
   struct bird_save *out = NULL;
   ssize_t n = -1;
   bool ok;
   int fd = open(from, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
   ok = fd >= 0 && !fstat(fd, &st) && (out = bird_save_begin(to, false));
   if (ok && note)    /* before any byte, for a kill during the copy */
      bird_save_note(out, note);
   while (ok && (n = read(fd, data, sizeof(data))) > 0)
      ok = bird_save_chunk(out, data, n);
   if (ok && !n)    /* a list shows the date */
   {
      const struct timespec times[2] = { st.st_atim, st.st_mtim };
      ok = !futimens(out->fd, times);
   }
   else
      ok = false;
   if (fd >= 0)
      close(fd);
   return out && bird_save_end(out, ok, NULL);
}

/* `to` is the whole copy of `from` already: a run that was cut after the copy
 * and before its note. Same size, date and bytes. exFAT rounds a date down to
 * 10 ms, and `from` can be in RAM, which does not. */
static inline bool bird_save_same(const char *from, const char *to)
{
   char a[4096], b[4096];
   struct stat x, y;
   ssize_t n = -1;
   int f = open(from, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
   int t = open(to, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
   bool same = f >= 0 && t >= 0 && !fstat(f, &x) && !fstat(t, &y) &&
         S_ISREG(y.st_mode) && x.st_size == y.st_size &&
         x.st_mtim.tv_sec == y.st_mtim.tv_sec &&
         x.st_mtim.tv_nsec / 10000000 == y.st_mtim.tv_nsec / 10000000;
   while (same && (n = read(f, a, sizeof(a))) > 0)
      same = read(t, b, n) == n && !memcmp(a, b, n);
   if (f >= 0)
      close(f);
   if (t >= 0)
      close(t);
   return same && !n;
}

/* A claim in RAM is as old as its 0.path. That file gets the time since power-on,
 * which nobody can set back: by the wall clock an older state could pass for the
 * newer one. No claim outlives a restart. Every comparison uses this date. */
static inline bool bird_claim_date(const char *path_file)
{
   struct timespec now[2];
   if (clock_gettime(CLOCK_BOOTTIME, &now[0]))
      return false;
   now[1] = now[0];
   return !utimensat(AT_FDCWD, path_file, now, AT_SYMLINK_NOFOLLOW);
}

static inline bool bird_save_buffer(const char *path, const void *data, size_t length,
      bool compress)
{
   struct bird_save *out;
   if (!data || !length)
      return false;
   out = bird_save_begin(path, compress);
   return bird_save_end(out, bird_save_chunk(out, data, length), NULL);
}
