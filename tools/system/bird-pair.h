/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Included by save.c. An automatic state names the battery bytes it was
 * made with, in a block ordinary readers skip. Most cores already store
 * those bytes whole, so the block only points at them. Otherwise it carries
 * a copy. Battery files are published
 * first, then the state. A part whose file could not be written names the one
 * still there, so a later launch can tell unfinished publication from newer
 * progress without timestamps. Manual slots keep the original encoder. */
#include <dirent.h>
#include <pthread.h>
#include <signal.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <zlib.h>
#include <dynamic/dylib.h>
#include <lrc_hash.h>
#include "configuration.h"
#include "core_option_manager.h"
#include "bird-kept.h"

struct bird_head
{
   char tag[4];
   uint32_t length;     /* of the block after these eight bytes */
   uint32_t version, parts;
   char writer[72];     /* core name, version and provider */
};

enum { BIRD_FILES = 0x100 }; /* a part type no core uses */
enum { BIRD_HELD = 1 }; /* from a slot the user loaded, not saved since */

struct bird_part
{
   uint32_t type, size, flags;
   uint32_t inside;     /* offset of the bytes in the state, or 0 */
   char old[72];        /* file still on the card, empty once ours is there */
   uint8_t data[];      /* padded to eight bytes, absent when inside */
};

struct bird_tail
{
   uint32_t crc, reserved; /* the whole container up to here */
   uint8_t end[8];
};

typedef char bird_layout[sizeof(struct bird_head) == 88 && sizeof(struct bird_part) == 88 &&
      sizeof(struct bird_tail) == 16 ? 1 : -1];

enum { BIRD_VERSION = 2 };

#define BIRD_PAD(n) (((size_t)(n) + 7) & ~(size_t)7)

/* The hex digest of sha256_hash. Every H700 core has the SHA-2
 * instructions, and the generic code takes milliseconds for 128 KiB. */
#ifdef __aarch64__
#include <arm_neon.h>
__attribute__((target("arch=armv8-a+crypto")))
static void bird_sha256(char *out, const uint8_t *data, size_t size)
{
   static const uint32_t k[64] = {
   0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
   0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
   0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
   0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
   0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
   0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
   0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
   0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
   0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
   0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
   0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
   };
   uint32x4_t a = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a };
   uint32x4_t e = { 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
   uint8_t last[128] = {0};
   size_t whole = size / 64, rest = size % 64, tail = rest < 56 ? 1 : 2, n;
   uint64_t bits = __builtin_bswap64((uint64_t)size * 8);
   uint32_t sum[8];
   unsigned i;
   if (rest)
      memcpy(last, data + whole * 64, rest);
   last[rest] = 0x80;
   memcpy(last + tail * 64 - 8, &bits, 8);
   for (n = 0; n < whole + tail; n++)
   {
      const uint8_t *p = n < whole ? data + n * 64 : last + (n - whole) * 64;
      uint32x4_t w[4], a0 = a, e0 = e;
      for (i = 0; i < 4; i++)
         w[i] = vreinterpretq_u32_u8(vrev32q_u8(vld1q_u8(p + i * 16)));
      for (i = 0; i < 16; i++)
      {
         uint32x4_t t = vaddq_u32(w[i & 3], vld1q_u32(k + i * 4)), old = a;
         a = vsha256hq_u32(a, e, t);
         e = vsha256h2q_u32(e, old, t);
         if (i < 12)
            w[i & 3] = vsha256su1q_u32(vsha256su0q_u32(w[i & 3], w[(i + 1) & 3]),
                  w[(i + 2) & 3], w[(i + 3) & 3]);
      }
      a = vaddq_u32(a, a0);
      e = vaddq_u32(e, e0);
   }
   vst1q_u32(sum, a);
   vst1q_u32(sum + 4, e);
   for (i = 0; i < 8; i++)
      sprintf(out + i * 8, "%08x", (unsigned)sum[i]);
}
#else
#define bird_sha256 sha256_hash
#endif

/* Main thread only. The bytes left by a state the user chose to load.
 * Loading a slot is no reason to replace the battery file. */
struct bird_held_part { void *data; size_t size; };
static struct bird_held_part *bird_held;
static size_t bird_held_count;

static bool bird_ram_held(size_t slot, const void *data, size_t size)
{
   return slot < bird_held_count && bird_held[slot].size == size &&
      !memcmp(bird_held[slot].data, data, size);
}
static struct bird_record *bird_undo_ram;
static bool bird_flushed, bird_blocked, bird_keep_auto, bird_off;
/* This session began at the title screen. The resume point still waits unread. Nothing
 * was done yet but look. */
static bool bird_titled, bird_left_waits, bird_glance;
static struct timespec bird_titled_at;
static bool bird_interval_copy;  /* the claim holds a state saved at an interval */
static uint32_t bird_inside[2]; /* where the resumed state had each type */

static void bird_held_clear(void)
{
   size_t i;
   for (i = 0; i < bird_held_count; i++)
      free(bird_held[i].data);
   free(bird_held);
   bird_held       = NULL;
   bird_held_count = 0;
}

static bool bird_blank(const void *data, size_t size)
{
   const uint8_t *p = (const uint8_t*)data;
   return !size || ((!*p || *p == 0xff) && !memcmp(p, p + 1, size - 1));
}

/* memmem takes 6 to 10 ms on device C for a 128 KiB battery. Try the place
 * the last state had it, then look for a short piece which isn't blank.
 * Giving up is safe, since the caller then keeps a copy. */
static const uint8_t *bird_find(const uint8_t *state, size_t size,
      const uint8_t *data, size_t length, size_t near)
{
   const uint8_t *end = state + size, *p;
   size_t piece = length < 32 ? length : 32, at = 0;
   unsigned tries;
   if (!length || length > size)
      return NULL;
   if (near && near <= size - length && !memcmp(state + near, data, length))
      return state + near;
   if (bird_blank(data, length))
   {
      /* Scan back from the end of each candidate, past any other byte. */
      for (p = state; (size_t)(end - p) >= length; p += at + 1)
      {
         for (at = length; at && p[at - 1] == *data; at--);
         if (!at--)
            return p;
      }
      return NULL;
   }
   while (at + piece < length && bird_blank(data + at, piece))
      at += piece;
   if (at + piece > length)
      at = length - piece;
   for (p = state + at, tries = 0; tries < 64; tries++, p++)
   {
      if ((size_t)(end - p) < length - at ||
            !(p = (const uint8_t*)memmem(p, end - p - (length - at - piece), data + at, piece)))
         return NULL;
      if (!memcmp(p - at, data, length))
         return p - at;
   }
   return NULL;
}

/* A missing or empty file has no progress. False means it exists but
 * cannot be read. */
static bool bird_ram_read(const char *path, void **data, size_t *size)
{
   struct stat st;
   int64_t length = 0;
   *data = NULL;
   *size = 0;
   if (stat(path, &st))
      return bird_absent(path);
   if (!S_ISREG(st.st_mode))
      return false;
   if (!st.st_size)
      return true;
   if (!rzipstream_read_file(path, data, &length) || !*data || length < 0)
   {
      free(*data);
      *data = NULL;
      return false;
   }
   *size = (size_t)length;
   return true;
}

/* Rare path. Nothing is ever deleted or replaced to make room. What can be read
 * gets a copy, so a save is under its own name at every moment. An empty
 * name on success means a copy from an earlier run was already there. */
static bool bird_put_aside(const char *path, char *name, size_t room, bool copy)
{
   struct stat st;
   unsigned i;
   if (lstat(path, &st) || !S_ISREG(st.st_mode))
      return false;
   for (i = 1; i < 1000; i++)
   {
      if ((size_t)snprintf(name, room, "%s.bird-%u", path, i) >= room)
         return false;
      if (!lstat(name, &st))
      {
         if (copy && S_ISREG(st.st_mode) && bird_save_same(path, name))
         {
            int dir = bird_save_parent(name);
            *name = 0;
            return dir >= 0 && bird_save_sync(dir);
         }
         continue;
      }
      if (errno != ENOENT || (copy ? !bird_save_copy(path, name, NULL) : rename(path, name)))
         return false;
      int dir = copy ? -1 : bird_save_parent(name);
      if (!copy && (dir < 0 || !bird_save_sync(dir)))
      {
         rename(name, path);
         return false;
      }
      RARCH_WARN("[SRAM] Kept the previous file as \"%s\".\n", name);
      return true;
   }
   return false;
}

static bool bird_set_aside(const char *path)
{
   char name[PATH_MAX_LENGTH];
   return bird_put_aside(path, name, sizeof(name), false);
}

/* A periodic writer may have renamed successfully but failed to sync
 * the directory. A byte comparison alone cannot retire that failure.
 * Multiple cartridge workers can publish to different directories, so
 * keep checking each unchanged path after a failure for this process. */
static bool bird_ram_sync_uncertain;

static bool bird_ram_confirm(const char *path)
{
   char *resolved;
   int dir;
   if (!__atomic_load_n(&bird_ram_sync_uncertain, __ATOMIC_RELAXED))
      return true;
   if (!(resolved = realpath(path, NULL)))
      return false;
   dir = bird_save_parent(resolved);
   free(resolved);
   return dir >= 0 && bird_save_sync(dir);
}

/* ---- Earlier in-game saves (bird-kept.h) ----
 *
 * A write that replaces the file keeps what was in it. After a loaded state, a rewind or a
 * chosen save that copy is `before`, and it is on the card first. In ordinary
 * play it is `was`: the save a session began with, then at most one in ten minutes, since
 * many games write their save memory all the time and nothing tells when the player saved.
 * A session takes two places of each kind at most: its first copy stays, its later ones
 * share the other. So the saves of several sessions are there, however much one of them loads. */
enum { BIRD_WAS_SECONDS = 600, BIRD_ROOM_LEFT = 32 << 20 };
static pthread_mutex_t bird_kept_lock = PTHREAD_MUTEX_INITIALIZER;
static bool bird_replaced;     /* the file still holds what a load took out of the game */
static bool bird_replaced_kept; /* and a copy of it is on the card */
static struct { int first, again; } bird_places[2];   /* this session's: was, before */
static time_t bird_was_at;     /* the last `was`, since power-on */
static bool bird_hurry;        /* a load waits for this write */
static bool bird_ram_wrote;    /* this session changed the file */

static bool bird_place_name(char *name, size_t room, const char *path, int place)
{
   return (size_t)(place > BIRD_BEFORE ? snprintf(name, room, "%s.was-%d", path, place - BIRD_BEFORE) :
         snprintf(name, room, "%s.before-%d", path, place)) < room;
}

/* A copy that only helps leaves the last of the card, and the room for saves (bird-room.h),
 * to what somebody plays. */
static bool bird_room_beside(const char *path, uint64_t size)
{
   char folder[PATH_MAX_LENGTH];
   const char *leaf = strrchr(path, '/');
   struct statvfs fs;
   snprintf(folder, sizeof(folder), "%.*s", leaf ? (int)(leaf - path) + 1 : 1, leaf ? path : ".");
   return !statvfs(folder, &fs) && (uint64_t)fs.f_bavail * fs.f_frsize >= size + BIRD_ROOM_LEFT;
}

/* A routine copy may be lost with a power cut: the write it is made for waits for nothing. */
static bool bird_place_write(const char *name, const void *data, size_t size, bool compress,
      const struct timespec *written, bool sure)
{
   const struct timespec times[2] = { *written, *written };
   struct bird_save *out = bird_save_begin(name, compress);
   bool ok = bird_save_chunk(out, data, size);
   if (sure || !ok || compress)
      ok = bird_save_end(out, ok, NULL);
   else
   {
      ok = !close(out->fd) && !rename(out->stage, out->target);
      if (!ok)
         unlink(out->stage);
      free(out->resolved);
      free(out);
   }
   /* A person picks a save by the time the game wrote it. */
   if (ok)
      utimensat(AT_FDCWD, name, times, 0);
   return ok;
}

static bool bird_keep_save(const char *path, const void *data, size_t size, bool compress,
      const struct timespec *written, bool before)
{
   int first = before ? 1 : BIRD_BEFORE + 1, last = before ? BIRD_BEFORE : BIRD_BEFORE + BIRD_WAS;
   int place, empty = 0, oldest = 0;
   struct timespec oldest_at = {0};
   char name[PATH_MAX_LENGTH];
   for (place = 1; place <= BIRD_BEFORE + BIRD_WAS; place++)
   {
      struct stat st;
      void *held;
      size_t length;
      bool same;
      if (!bird_place_name(name, sizeof(name), path, place))
         return false;
      if (stat(name, &st))
         continue;
      /* The date is enough for a routine copy: a game may be leaving meanwhile, and that
       * reads nothing. One that is needed is compared, and only with its own kind, since
       * the others are pushed out sooner. */
      if (!before)
         same = st.st_mtim.tv_sec == written->tv_sec;
      else if ((same = place <= BIRD_BEFORE))
      {
         same = bird_ram_read(name, &held, &length) && length == size && !memcmp(held, data, size);
         free(held);
      }
      if (same)
         return true;
   }
   place = bird_places[before].again;
   if (!place)
   {
      for (place = first; place <= last; place++)
      {
         struct stat st;
         bird_place_name(name, sizeof(name), path, place);
         if (lstat(name, &st))
         {
            if (!bird_no_such(errno))
               return false;
            if (!empty)
               empty = place;
         }
         else if (place != bird_places[before].first && (!oldest || st.st_mtim.tv_sec < oldest_at.tv_sec ||
               (st.st_mtim.tv_sec == oldest_at.tv_sec && st.st_mtim.tv_nsec < oldest_at.tv_nsec)))
         {
            oldest    = place;
            oldest_at = st.st_mtim;
         }
      }
      place = empty ? empty : oldest;
   }
   if (!bird_place_name(name, sizeof(name), path, place) || (!before && !bird_room_beside(name, size)) ||
         !bird_place_write(name, data, size, compress, written, before))
      return false;
   if (!bird_places[before].first)
      bird_places[before].first = place;
   else
      bird_places[before].again = place;
   RARCH_LOG("[Save] Kept the earlier one as \"%s\".\n", name);
   return true;
}

/* Before the file gets other bytes. False: not now. */
static bool bird_keep_replaced(const char *path, const void *data, size_t size, bool compress)
{
   size_t n = strlen(path);
   struct timespec now;
   struct stat st;
   bool ok = true;
   if ((n > 4 && !strcmp(path + n - 4, ".rtc")) || bird_blank(data, size))
      return true;     /* a clock alone, or an unused cartridge */
   pthread_mutex_lock(&bird_kept_lock);
   clock_gettime(CLOCK_BOOTTIME, &now);
   if (stat(path, &st))
      ok = !bird_replaced;
   else if (bird_replaced)
   {
      if ((ok = bird_keep_save(path, data, size, compress, &st.st_mtim, true)))
         bird_replaced = false;
   }
   else if (!bird_hurry && (!bird_was_at || now.tv_sec - bird_was_at >= BIRD_WAS_SECONDS) &&
         bird_keep_save(path, data, size, compress, &st.st_mtim, false))
      bird_was_at = now.tv_sec;
   pthread_mutex_unlock(&bird_kept_lock);
   return ok;
}

/* Every battery write passes here. Skip identical bytes. Keep a file which
 * can't be read, which holds more than this core would write back, or less:
 * that one was cut, or is of another size, and the core got only this part. */
static bool bird_ram_write(const char *path, const void *data, size_t size,
      bool compress, char *old)
{
   char aside[PATH_MAX_LENGTH];
   void *disk = NULL;
   size_t length = 0;
   bool readable = bird_ram_read(path, &disk, &length);
   bool same = readable && length == size && !memcmp(disk, data, size);
   bool keep = !readable || (length > size &&
         !bird_blank((uint8_t*)disk + size, length - size)) ||
         (length < size && !bird_blank(disk, length));
   if (old && !same && readable)
      bird_sha256(old, (const uint8_t*)(disk ? disk : ""), length);
   /* What `keep` stands for is put aside whole, below. */
   if (!same && !keep && disk && !bird_keep_replaced(path, disk, length, compress))
   {
      free(disk);
      return false;
   }
   free(disk);
   if (same)
      return bird_ram_confirm(path);
   __atomic_store_n(&bird_ram_wrote, true, __ATOMIC_RELAXED);
   if (keep && !bird_put_aside(path, aside, sizeof(aside), readable))
      return false;
   {
      struct bird_save *out = bird_save_begin(path, compress);
      enum bird_publication result = bird_save_publish(out,
            bird_save_chunk(out, data, size), NULL);
      /* No room for the new one. The old one is the save again. */
      if (keep && result == BIRD_UNCHANGED && *aside)
      {
         if (readable)
            unlink(aside);
         else if (bird_absent(path))
            rename(aside, path);
      }
      if (result == BIRD_VISIBLE)
         __atomic_store_n(&bird_ram_sync_uncertain, true, __ATOMIC_RELAXED);
      return result == BIRD_COMMITTED;
   }
}

/* These cores write files of their own and put the same progress in a
 * state, so an older state would replace them. A state names the files it
 * belongs with by hash. The late ones write while they close. FinalBurn
 * Neo also writes .nv, but leaves that out of its states. */
static const struct bird_files_core
{
   const char *name, *files[5];
   bool late;
   const char *shared;  /* one set for every game, in the system folder */
} bird_files_cores[] = {
   { "DeSmuME",        { ".dsv" }, false },
   { "Flycast",        { ".bin", ".eeprom" }, false, "dc/vmu_save_" },
   { "FinalBurn Neo",  { ".fs", ".hi", ".memcard" }, true },
   { "MAME 2003-Plus", { ".nv", ".hi", ".mem" }, true },
   { "Nestopia",       { ".sav", ".ups", ".ips" }, true },
   { "fake-08",        { ".p8d.txt" }, true },
};

struct bird_files
{
   const struct bird_files_core *core;
   bool owned;          /* the folder belongs to this game alone */
   size_t dir;          /* length of the folder in path */
   const char *system;  /* where the shared ones are, or NULL */
   char *stem, path[];
};

static const struct bird_files_core *bird_files_core(void)
{
   size_t i;
   struct retro_system_info info;
   memset(&info, 0, sizeof(info));
   core_get_system_info(&info);
   for (i = 0; info.library_name && i < ARRAY_SIZE(bird_files_cores); i++)
      if (!strcmp(info.library_name, bird_files_cores[i].name))
         return &bird_files_cores[i];
   return NULL;
}

bool bird_files_late(void)
{
   const struct bird_files_core *core = bird_files_core();
   return core && core->late;
}

static struct bird_files *bird_files_new(const struct bird_files_core *core)
{
   const char *dir = runloop_state_get_ptr()->savefile_dir;
   const char *content = path_get(RARCH_PATH_CONTENT), *dot;
   const char *system = NULL;
   size_t n = strlen(dir), m;
   struct bird_files *files;
   content = content ? path_basename(content) : "";
   m = strlen(content);
   while (n > 1 && dir[n - 1] == '/')
      n--;
   dot = strrchr(content, '.');
   /* Arcade sets are always archives and have no memory cards. */
   if (core->shared && !(dot && (!strcasecmp(dot, ".zip") || !strcasecmp(dot, ".7z"))))
      runloop_environment_cb(RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY, &system);
   if (!n || !m || !(files = (struct bird_files*)calloc(1, sizeof(*files) + n + m + 2 +
         (system ? strlen(system) + 1 : 0))))
      return NULL;
   files->core  = core;
   files->dir   = n;
   files->owned = n > m && dir[n - m - 1] == '/' && !strncmp(dir + n - m, content, m);
   memcpy(files->path, dir, n);
   files->stem  = files->path + n + 1;
   memcpy(files->stem, content, dot && dot > content ? (size_t)(dot - content) : m);
   if (system)
      files->system = strcpy(files->stem + m + 1, system);
   return files;
}

struct bird_file { char hash[72]; char name[]; };

static int bird_file_order(const void *a, const void *b)
{
   return strcmp((*(struct bird_file*const*)a)->name, (*(struct bird_file*const*)b)->name);
}

static bool bird_files_add(const char *path, const char *name, int64_t size,
      struct bird_file ***list, size_t *count)
{
   struct bird_file **grown, *file = NULL;
   void *data = NULL;
   int64_t length = 0;
   if (filestream_read_file(path, &data, &length) && length == size &&
         (file = (struct bird_file*)calloc(1, sizeof(*file) + strlen(name) + 1)))
   {
      strcpy(file->name, name);
      bird_sha256(file->hash, (const uint8_t*)data, (size_t)length);
   }
   free(data);
   if (!file || !(grown = (struct bird_file**)realloc(*list, (*count + 1) * sizeof(**list))))
   {
      free(file);
      return false;
   }
   *list = grown;
   grown[(*count)++] = file;
   return true;
}

/* Memory cards all games share. A state holds whole cards, so loading an
 * older one would also take back what other games saved since. */
static bool bird_files_shared(const struct bird_files *files,
      struct bird_file ***list, size_t *count)
{
   const char *port, *unit;
   for (port = "ABCD"; files->system && *port; port++)
      for (unit = "12"; *unit; unit++)
      {
         struct stat st;
         char path[PATH_MAX_LENGTH];
         size_t n = strlen(files->system) + 1;
         if ((size_t)snprintf(path, sizeof(path), "%s/%s%c%c.bin", files->system,
               files->core->shared, *port, *unit) >= sizeof(path))
            return false;
         if (stat(path, &st))
         {
            if (errno != ENOENT && errno != ENOTDIR)
               return false;
         }
         else if (st.st_size && !bird_files_add(path, path + n, st.st_size, list, count))
            return false;
      }
   return true;
}

static bool bird_files_scan(const struct bird_files *files, const char *sub,
      struct bird_file ***list, size_t *count)
{
   char path[PATH_MAX_LENGTH];
   size_t stem = strlen(files->stem);
   struct dirent *entry;
   bool ok = true;
   DIR *dir;
   if ((size_t)snprintf(path, sizeof(path), "%.*s/%s", (int)files->dir, files->path, sub) >= sizeof(path))
      return false;
   if (!(dir = opendir(path)))
      return errno == ENOENT;
   while (ok && (errno = 0, entry = readdir(dir)))
   {
      struct stat st;
      char name[PATH_MAX_LENGTH];
      size_t i, n = strlen(entry->d_name);
      if (*entry->d_name == '.')
         continue;
      if ((size_t)snprintf(name, sizeof(name), "%s%s", sub, entry->d_name) >= sizeof(name) ||
            (size_t)snprintf(path, sizeof(path), "%.*s/%s", (int)files->dir, files->path, name) >= sizeof(path) ||
            stat(path, &st))
      {
         ok = false;
         break;
      }
      if (S_ISDIR(st.st_mode))
      {
         /* MAME goes deepest, with mame2003-plus/nvram. */
         const char *slash = strchr(sub, '/');
         if (!slash || !slash[1])
         {
            strlcat(name, "/", sizeof(name));
            ok = bird_files_scan(files, name, list, count);
         }
         continue;
      }
      for (i = 0; i < ARRAY_SIZE(files->core->files) && files->core->files[i]; i++)
      {
         size_t m = strlen(files->core->files[i]);
         if (n > m && !strcmp(entry->d_name + n - m, files->core->files[i]))
            break;
      }
      if (i == ARRAY_SIZE(files->core->files) || !files->core->files[i] || !S_ISREG(st.st_mode) ||
            (!files->owned && (strncmp(entry->d_name, files->stem, stem) || entry->d_name[stem] != '.')))
         continue;
      if (!st.st_size)
         continue;
      ok = bird_files_add(path, name, st.st_size, list, count);
   }
   ok = ok && !errno;
   closedir(dir);
   return ok;
}

/* One hash for all of them. Empty when there are none. */
static bool bird_files_hash(const struct bird_files *files, char *hash)
{
   struct bird_file **list = NULL;
   size_t i, count = 0, length = 0;
   char *text = NULL, *p;
   bool ok = files && bird_files_scan(files, "", &list, &count) &&
         bird_files_shared(files, &list, &count);
   *hash = '\0';
   for (i = 0; i < count; i++)
      length += strlen(list[i]->name) + sizeof(list[i]->hash) + 2;
   if (ok && count && (ok = (text = p = (char*)malloc(length)) != NULL))
   {
      qsort(list, count, sizeof(*list), bird_file_order);
      for (i = 0; i < count; i++)
         p += sprintf(p, "%s\n%s\n", list[i]->name, list[i]->hash);
      bird_sha256(hash, (const uint8_t*)text, p - text);
   }
   for (i = 0; i < count; i++)
      free(list[i]);
   free(list);
   free(text);
   return ok;
}

/* Everything the writer needs, owned and immutable. The worker never
 * calls the core or consults live settings. */
struct bird_record
{
   bool keep, diverged; /* preserve a previous writer, or a rewind origin */
   char **paths;        /* one for each part */
   struct bird_files *files; /* hashed into the last part on commit */
   int slot;            /* for bird_state_keep */
   uint32_t near[2];    /* bird_inside when captured */
   bool compress, closing, sealed;
   size_t length;
   uint8_t block[];
};

void bird_record_free(struct bird_record *record)
{
   size_t i;
   if (!record)
      return;
   if (record->paths)
      for (i = 0; i < ((struct bird_head*)record->block)->parts; i++)
         free(record->paths[i]);
   free(record->paths);
   free(record->files);
   free(record);
}

/* These cores used to write the cartridge themselves at close. The same
 * bytes now come from here, so keep the names people already have. */
static const char *bird_ram_extension(void)
{
   struct retro_system_info info;
   memset(&info, 0, sizeof(info));
   core_get_system_info(&info);
   if (info.library_name && !strcmp(info.library_name, "PokeMini"))
      return ".eep";
   if (info.library_name && !strcmp(info.library_name, "Handy"))
      return ".eeprom";
   return ".srm";
}

static void bird_writer(char *out)
{
   char text[512];
   struct retro_system_info info;
   const char *provider = getenv("BIRD_PROVIDER_ID");
   int n;
   memset(&info, 0, sizeof(info));
   core_get_system_info(&info);
   n = snprintf(text, sizeof(text), "%s\n%s\n%s", provider ? provider : "",
         info.library_name ? info.library_name : "",
         info.library_version ? info.library_version : "");
   if (n >= (int)sizeof(text))
      n = sizeof(text) - 1;
   bird_sha256(out, (const uint8_t*)text, n > 0 ? n : 0);
}

struct bird_record *bird_record_capture(void)
{
   struct bird_record *record;
   struct bird_head *head;
   uint8_t *p;
   size_t count = task_save_files ? task_save_files->size : 0;
   const struct bird_files_core *core = bird_files_core();
   size_t i, length = sizeof(*head) + sizeof(struct bird_tail);

   if (core)
      length += sizeof(struct bird_part) + sizeof(((struct bird_part*)0)->old);
   if (bird_blocked)
      return NULL;
   if (!(runloop_state_get_ptr()->flags & RUNLOOP_FLAG_USE_SRAM))
      count = 0;
   for (i = 0; i < count; i++)
   {
      struct ram_type ram;
      retro_ctx_memory_info_t mem;
      if (!content_get_memory(&mem, &ram, i) || !ram.path || !*ram.path)
         continue;
      if (mem.size > INT32_MAX / 2 || length > INT32_MAX / 2)
         return NULL;
      length += sizeof(struct bird_part) + BIRD_PAD(mem.size);
   }
   if (!(record = (struct bird_record*)calloc(1, sizeof(*record) + length)))
      return NULL;
   record->length = length;
   record->keep = bird_keep_auto || bird_left_waits;
   if (record->keep)
      record->slot = bird_left_waits ? BIRD_SLOT_LEFT : bird_keep_slot();
   memcpy(record->near, bird_inside, sizeof(record->near));
   record->compress = config_get_ptr()->bools.save_file_compression;
   head = (struct bird_head*)record->block;
   if (!(record->paths = (char**)calloc(count + 1, sizeof(char*))))
      goto error;
   memcpy(head->tag, "BIRD", 4);
   head->length  = (uint32_t)(length - 8 - 8);
   head->version = BIRD_VERSION;
   bird_writer(head->writer);
   p = (uint8_t*)(head + 1);
   for (i = 0; i < count; i++)
   {
      struct ram_type ram;
      retro_ctx_memory_info_t mem;
      struct bird_part *part = (struct bird_part*)p;
      size_t room = record->block + length - sizeof(struct bird_tail) - p;
      if (!content_get_memory(&mem, &ram, i) || !ram.path || !*ram.path)
         continue;
      if (room < sizeof(*part) || mem.size > INT32_MAX / 2 ||
            room - sizeof(*part) < BIRD_PAD(mem.size))
         goto error;
      part->type = ram.type;
      part->size = (uint32_t)mem.size;
      memcpy(part->data, mem.data, mem.size);
      if (bird_ram_held(i, mem.data, mem.size))
         part->flags = BIRD_HELD;
      if (!(record->paths[head->parts] = strdup(ram.path)))
         goto error;
      head->parts++;
      p += sizeof(*part) + BIRD_PAD(mem.size);
   }
   if (core)
   {
      struct bird_part *part = (struct bird_part*)p;
      if ((size_t)(record->block + length - sizeof(struct bird_tail) - p) <
            sizeof(*part) + sizeof(part->old))
         goto error;
      part->type = BIRD_FILES;
      part->size = sizeof(part->old);
      head->parts++;
      p += sizeof(*part) + part->size;
      if (!(record->files = bird_files_new(core)))
         goto error;
   }
   if (p != record->block + length - sizeof(struct bird_tail))
      goto error;
   return record;
error:
   bird_record_free(record);
   return NULL;
}

/* Claim before play and release only after all exit writers join. */
#include "bird-close.h"

/* A failed battery write is not fatal to the state. It names the file
 * still on the card, so the next launch finishes the job. */
bool bird_record_publish(struct bird_record *record, bool closing)
{
   struct bird_head *head = (struct bird_head*)record->block;
   uint8_t *p = (uint8_t*)(head + 1);
   bool ok = true;
   uint32_t i;
   record->closing = closing;
   for (i = 0; i < head->parts; i++)
   {
      struct bird_part *part = (struct bird_part*)p;
      const char *path = record->paths[i];
      if (!path)
         continue; /* the core's own files, always last */
      if (part->flags & BIRD_HELD)
      {
         void *disk;
         size_t size;
         if (!bird_ram_read(path, &disk, &size))
            ok = false;
         else if (size != part->size || memcmp(disk, part->data, size))
            bird_sha256(part->old, (const uint8_t*)(disk ? disk : ""), size);
         free(disk);
      }
      else if (!bird_ram_write(path, part->data, part->size, record->compress, part->old))
      {
         RARCH_ERR("[SRAM] %s \"%s\".\n", msg_hash_to_str(MSG_FAILED_TO_SAVE_SRAM), path);
         /* A recovery copy is useful, but a load must not proceed until
          * the game's own battery file is current. */
         if (!closing || !bird_rescue(i + 1, path, part->data, part->size, NULL, 0, record->compress))
            dump_to_file_desperate(part->data, part->size, part->type);
         ok = false;
      }
      else
      {
         RARCH_LOG("[SRAM] %s \"%s\"%s.\n", msg_hash_to_str(MSG_SAVED_SUCCESSFULLY_TO), path,
               *part->old ? "" : " (unchanged, skipping write)");
         /* It is on the card. Should the older file stand there again, a
          * person has put it back, and this state is not to undo that. */
         memset(part->old, 0, sizeof(part->old));
      }
      p += sizeof(*part) + BIRD_PAD(part->size);
   }
   return ok;
}

/* NAME.state.left, the one place that is used again each time. */
static int bird_state_left(const char *path, const char *from, bool copy, const char *note)
{
   char name[PATH_MAX_LENGTH], image[PATH_MAX_LENGTH + 4], beside[PATH_MAX_LENGTH + 4];
   int dir;
   if (!bird_beside_auto(name, sizeof(name), path, "left"))
      return -1;
   if (copy ? !bird_save_same(from, name) && !bird_save_copy(from, name, note) : rename(from, name) != 0)
      return -1;
   snprintf(image, sizeof(image), "%s.png", name);
   snprintf(beside, sizeof(beside), "%s.png", path);
   if (from != path || rename(beside, image))
      unlink(image);
   dir = bird_save_parent(name);
   return dir >= 0 && bird_save_sync(dir) ? BIRD_SLOT_LEFT : -1;
}

/* The menu and --entryslot can recover 1..999. A positive bound
 * searches up from that slot. A negative bound searches down from 999
 * without entering the player's rotation. Zero means no safe range. */
static int bird_state_slot(const char *path, const char *from, int bound, bool copy,
      const char *note)
{
   char name[PATH_MAX_LENGTH + 4], image[sizeof(name) + 4];
   size_t n = strlen(path);
   struct stat st;
   int slot;
   if (bound == BIRD_SLOT_LEFT)
      return bird_state_left(path, from, copy, note);
   if (!bound || bound < -999 || n < 6 || n >= PATH_MAX_LENGTH ||
         strcmp(path + n - 5, ".auto") || lstat(from, &st) || !S_ISREG(st.st_mode))
      return -1;
   for (slot = bound < 0 ? 999 : bound; slot <= 999 && slot >= -bound;
         slot += bound < 0 ? -1 : 1)
   {
      snprintf(name, sizeof(name), "%.*s%d", (int)(n - 5), path, slot);
      snprintf(image, sizeof(image), "%s.png", name);
      if (!lstat(name, &st))
      {
         /* Copied by a run that was cut: this slot, not one more. */
         if (!copy || !bird_save_same(from, name))
            continue;
      }
      else
      {
         if (errno != ENOENT)
            return -1;
         if (!lstat(image, &st))
            continue;
         if (errno != ENOENT || (copy ? !bird_save_copy(from, name, note) : rename(from, name)))
            return -1;
      }
      snprintf(name, sizeof(name), "%s.png", path);
      if (from == path && !lstat(name, &st) && S_ISREG(st.st_mode))
         rename(name, image);
      int dir = bird_save_parent(name);
      if (dir < 0 || !bird_save_sync(dir))
         return -1;
      return slot;
   }
   return -1;
}

/* Moves the automatic state to a slot without writing it again. */
int bird_state_keep(const char *path, int bound)
{
   return bird_state_slot(path, path, bound, false, NULL);
}

/* For the writer behind the menu, which can wait: the state stays where it is
 * until the next one replaces it, and the slot gets a copy. */
int bird_state_keep_copy(const char *path, int bound, const char *note)
{
   return bird_state_slot(path, path, bound, true, note);
}

int bird_keep_slot(void)
{
   settings_t *settings = config_get_ptr();
   unsigned keep = settings->uints.savestate_max_keep;
   int current = settings->ints.state_slot;
   if (!settings->bools.savestate_auto_index)
      return -1;
   if (keep)
      return keep < 999 ? -(int)(keep + 1) : 0;
   return current >= 999 ? 0 : (current > 0 ? current + 1 : 1);
}

/* Drop the copies the state already has. */
static void bird_record_shrink(struct bird_record *record, const uint8_t *state, size_t size)
{
   struct bird_head *head = (struct bird_head*)record->block;
   uint8_t *from = (uint8_t*)(head + 1), *to = from;
   uint32_t i;
   for (i = 0; i < head->parts; i++)
   {
      struct bird_part *part = (struct bird_part*)from;
      size_t length = sizeof(*part) + BIRD_PAD(part->size), keep = length;
      const uint8_t *found = part->type == BIRD_FILES || size > UINT32_MAX ? NULL :
            bird_find(state, size, part->data, part->size,
                  part->type < ARRAY_SIZE(record->near) ? record->near[part->type] : 0);
      if (found)
      {
         part->inside = (uint32_t)(found - state);
         keep = sizeof(*part);
      }
      memmove(to, from, keep);
      from += length;
      to   += keep;
   }
   record->length = to - record->block + sizeof(struct bird_tail);
   head->length   = (uint32_t)(record->length - 8 - 8);
   memset(to, 0, sizeof(struct bird_tail));
}

/* What was done with a closing game's state while its core still closed
 * (bird-handover.h): the checksum of its first `size` bytes, and a file
 * without a name that holds them. */
static struct
{
   const void *state;
   size_t size;
   uLong crc;
   int fd;
} bird_early = { NULL, 0, 0, -1 };

/* Used once. Later the same address may hold another state. */
static void bird_early_drop(void)
{
   if (bird_early.fd >= 0)
      close(bird_early.fd);
   bird_early.fd    = -1;
   bird_early.state = NULL;
}

/* Make the record final. A second call only repeats the size. */
static bool bird_record_seal(const void *state, size_t *length, struct bird_record *record)
{
   struct bird_tail *tail;
   size_t size = *length;
   uLong crc;
   if (!state || size < 24 || (size & 7) || memcmp(state, "RASTATE\1", 8) ||
         memcmp((const uint8_t*)state + size - 8, "END \0\0\0", 8))
      return false;
   *length = size -= 8;
   if (record->sealed)
      return true;
   bird_record_shrink(record, (const uint8_t*)state, size);
   tail = (struct bird_tail*)(record->block + record->length - sizeof(*tail));
   /* An unreadable file leaves a hash nothing can match. */
   if (record->files)
   {
      char *hash = (char*)tail - sizeof(((struct bird_part*)0)->old);
      if (!bird_files_hash(record->files, hash))
         strcpy(hash, "unknown");
   }
   crc = bird_early.state == state && bird_early.size == size ? bird_early.crc :
         crc32_z(0, (const Bytef*)state, size);
   crc = crc32_z(crc, record->block, record->length - sizeof(*tail));
   tail->crc = (uint32_t)crc;
   memcpy(tail->end, "END \0\0\0", 8);
   return record->sealed = true;
}

bool bird_state_held(const char *path);

bool bird_record_commit(const char *path, const void *state, size_t size,
      struct bird_record *record, bool compress, bool worker)
{
   struct bird_save *save;
   struct stat st;
   char copy[96] = "";
   bool ok;
   if (!bird_record_seal(state, &size, record))
      return false;
   if (record->keep)
   {
      /* Without a state on the card there is nothing to keep. */
      if (!lstat(path, &st) || errno != ENOENT)
      {
         int slot = bird_state_keep(path, record->slot);
         if (slot < 0)
            goto failed;
         RARCH_LOG("[State] Kept the earlier automatic state in slot %d.\n", slot);
      }
      /* A failed move must keep blocking replacement on the next
       * interval. The exit worker never changes a live session. */
      if (!worker)
         bird_keep_auto = bird_left_waits = false;
   }
   /* An older state that the card would not take still waits in RAM. A kill
    * between publishing this one and marking that one would let it win, so
    * this one waits there too, newer, until both are done. One saved at an
    * interval makes room for the next. A closing one never does. */
   if (*bird_pending && bird_state_held(path))
   {
      bool there;
      snprintf(copy, sizeof(copy), "%s/0.path", bird_pending);
      there = !access(copy, F_OK);
      if (there && !bird_interval_copy)
         *copy = 0;
      else if (bird_rescue_write(0, path, state, size,
               record->block, record->length, compress))
         bird_interval_copy = !record->closing;
      else
      {
         /* The one before it in this session is still whole. */
         if (!there)
            unlink(copy);
         *copy = 0;
      }
   }
   save = bird_save_begin(path, compress);
   ok = bird_save_chunk(save, state, size) &&
         bird_save_chunk(save, record->block, record->length);
   if (bird_save_end(save, ok, NULL))
   {
      if (bird_claim_supersede(path, NULL, *copy ? bird_pending : NULL) && *copy)
      {
         unlink(copy);
         snprintf(copy, sizeof(copy), "%s/0.data", bird_pending);
         unlink(copy);
         bird_interval_copy = false;
      }
      return true;
   }
failed:
   if (!*copy && record->closing && *bird_pending &&
         !bird_rescue(0, path, state, size, record->block, record->length, compress))
      RARCH_ERR("[State] Failed to retain a RAM recovery copy.\n");
   return false;
}

/* Only one writer at a time. The caller publishes the current bytes. */
void bird_autosave_pause(void)
{
#ifdef HAVE_THREADS
   autosave_stop(false);
#endif
}

/* Only the game thread reads this while starting the writers. A refused
 * write must survive their restart, even if the game never changes the
 * bytes again. A part still held from an older slot stays off the card. */
static bool bird_recheck_ram;

static bool bird_ram_retry(size_t slot, const void *data, size_t size)
{
   return bird_recheck_ram && !bird_ram_held(slot, data, size);
}

static void bird_autosave_restart(bool recheck)
{
#ifdef HAVE_THREADS
   /* An entry slot may already have started the writer. */
   if (!bird_blocked && !bird_flushed && !autosave_state.list &&
         (runloop_state_get_ptr()->flags & RUNLOOP_FLAG_USE_SRAM))
   {
      bird_recheck_ram = recheck;
      command_event(CMD_EVENT_AUTOSAVE_INIT, NULL);
      bird_recheck_ram = false;
   }
#else
   (void)recheck;
#endif
}

void bird_autosave_resume(void)
{
   bird_autosave_restart(false);
}

/* Final exit. The job has its own copy, so stop the periodic writer
 * without another pass over the same file. */
void bird_exit_owns_ram(void)
{
   bird_autosave_pause();
   bird_flushed = true;
}

/* A resume in progress. The main thread names the files. The worker that
 * reads the state also compares them, overlapped with core startup. */
struct bird_pair
{
   enum bird_pair_result result;
   const void *state;            /* as loaded */
   const struct bird_head *head; /* inside it */
   uint32_t inside[2];           /* for bird_inside */
   char writer[72];
   struct bird_files *files;
   size_t count;
   struct { int type; bool held; char *path; } file[];
};

void bird_pair_free(struct bird_pair *pair)
{
   size_t i;
   if (!pair)
      return;
   for (i = 0; i < pair->count; i++)
      free(pair->file[i].path);
   free(pair->files);
   free(pair);
}

struct bird_pair *bird_pair_new(void)
{
   size_t i, count = task_save_files ? task_save_files->size : 0;
   struct bird_pair *pair = (struct bird_pair*)calloc(1, sizeof(*pair) +
         count * sizeof(pair->file[0]));
   if (!pair)
      return NULL;
   pair->count = count;
   bird_writer(pair->writer);
   if (bird_files_core() && !(pair->files = bird_files_new(bird_files_core())))
   {
      bird_pair_free(pair);
      return NULL;
   }
   for (i = 0; i < count; i++)
   {
      pair->file[i].type = task_save_files->elems[i].attr.i;
      if (!(pair->file[i].path = strdup(task_save_files->elems[i].data)))
      {
         bird_pair_free(pair);
         return NULL;
      }
   }
   return pair;
}

static const struct bird_part *bird_part_next(const struct bird_part *part)
{
   return (const struct bird_part*)(part->data + (part->inside ? 0 : BIRD_PAD(part->size)));
}

static const uint8_t *bird_part_data(const struct bird_part *part, const void *state)
{
   return part->inside ? (const uint8_t*)state + part->inside : part->data;
}

/* Older readers skip extensions. Recognize our terminal extension even
 * with a damaged tag by its position and the writer digest in the header.
 * Leave unrelated extensions alone. */
static bool bird_writer_block(const uint8_t *p, size_t left)
{
   const struct bird_head *head = (const struct bird_head*)p;
   return left >= sizeof(*head) + sizeof(struct bird_tail) &&
         head->length == left - 16 && !head->writer[64] &&
         strspn(head->writer, "0123456789abcdefABCDEF") == 64;
}

/* Check the entire envelope before handing even its first block to a
 * core. A legacy state can lack a BIRD block. A damaged one cannot opt
 * out of validation by changing the block's tag or version. */
static const struct bird_head *bird_head_find(const void *state, size_t size, bool *bad)
{
   const uint8_t *p = (const uint8_t*)state, *end = p + size;
   const struct bird_head *head;
   const struct bird_tail *tail;
   const struct bird_part *part;
   bool machine = false;
   size_t prefix;
   uint32_t i;
   *bad = false;
   if (size < 8 || memcmp(p, "RASTATE\1", 8))
   {
      if ((size >= 7 && !memcmp(p, "RASTATE", 7)) ||
            (size >= 24 && !memcmp(p + 8, "MEM ", 4) && !memcmp(end - 8, "END \0\0\0", 8)))
         goto bad;
      return NULL;
   }
   for (p += 8;;)
   {
      uint32_t n;
      if (end - p < 8)
         goto bad;
      memcpy(&n, p + 4, 4);
      if (!memcmp(p, "END ", 4))
      {
         if (!machine || n || end - p != 8)
            goto bad;
         return NULL;
      }
      if (!memcmp(p, "BIRD", 4))
         break;
      if (!memcmp(p, "MEM ", 4))
      {
         if (machine || !n)
            goto bad;
         machine = true;
      }
      else if (machine && bird_writer_block(p, end - p))
         goto bad;
      p += 8;
      if (n > (size_t)(end - p) || BIRD_PAD(n) > (size_t)(end - p))
         goto bad;
      p += BIRD_PAD(n);
   }
   head = (const struct bird_head*)p;
   if (!machine || (size_t)(end - p) < sizeof(*head) + sizeof(*tail))
      goto bad;
   if (head->version != 1 && head->version != BIRD_VERSION)
      goto bad;
   prefix = p - (const uint8_t*)state;
   tail = (const struct bird_tail*)(end - sizeof(*tail));
   if (!bird_writer_block(p, end - p) || tail->reserved || memcmp(tail->end, "END \0\0\0", 8) ||
         (uint32_t)crc32_z(0, (const Bytef*)state, (const uint8_t*)tail - (const uint8_t*)state) != tail->crc)
      goto bad;
   part = (const struct bird_part*)(head + 1);
   for (i = 0; i < head->parts; i++)
   {
      size_t room = (const uint8_t*)tail - (const uint8_t*)part;
      if (room < sizeof(*part) || !part->size || part->old[sizeof(part->old) - 1] ||
            (part->flags & ~BIRD_HELD) ||
            (part->inside ? (head->version == 1 || part->inside > prefix ||
               part->size > prefix - part->inside) :
             (part->size > room - sizeof(*part) || BIRD_PAD(part->size) > room - sizeof(*part))))
         goto bad;
      part = bird_part_next(part);
   }
   if ((const uint8_t*)part == (const uint8_t*)tail)
      return head;
bad:
   *bad = true;
   return NULL;
}

static const struct bird_part *bird_part_find(const struct bird_head *head, uint32_t type)
{
   const struct bird_part *part;
   uint32_t k;
   if (!head)
      return NULL;
   part = (const struct bird_part*)(head + 1);
   for (k = head->parts; k; k--, part = bird_part_next(part))
      if (part->type == type)
         return part;
   return NULL;
}

/* Nothing on the card means nothing to lose. Without a hash there is no
 * telling which is newer, so the files win. */
static bool bird_files_match(const struct bird_pair *pair)
{
   char now[72];
   const struct bird_part *part = bird_part_find(pair->head, BIRD_FILES);
   if (!bird_files_hash(pair->files, now))
      return false;
   return !*now || (part && !part->inside && part->size == sizeof(now) && !part->data[sizeof(now) - 1] &&
         !strcmp(now, (const char*)part->data));
}

void bird_pair_check(struct bird_pair *pair, const void *state, size_t size)
{
   bool bad;
   size_t i;
   pair->state  = state;
   pair->head   = bird_head_find(state, size, &bad);
   for (i = 0; i < ARRAY_SIZE(pair->inside); i++)
   {
      const struct bird_part *part = bird_part_find(pair->head, (uint32_t)i);
      pair->inside[i] = part ? part->inside : 0;
   }
   pair->result = BIRD_PAIR_DAMAGED;
   if (bad)
      return;
   pair->result = pair->head && pair->head->version == BIRD_VERSION &&
         !strcmp(pair->head->writer, pair->writer) ?
         BIRD_PAIR_MATCH : BIRD_PAIR_OTHER_WRITER;
   for (i = 0; i < pair->count; i++)
   {
      const struct bird_part *part = bird_part_find(pair->head, pair->file[i].type);
      void *disk;
      size_t length;
      bool ok;
      if (!bird_ram_read(pair->file[i].path, &disk, &length))
         ok = false;
      else if (part && length == part->size && !memcmp(disk, bird_part_data(part, state), length))
         ok = true;
      else if (part && (part->flags & BIRD_HELD))
      {
         /* The user went back to a slot and hasn't saved since. The
          * newer battery file stays untouched until the game writes. */
         char now[72];
         bird_sha256(now, (const uint8_t*)(disk ? disk : ""), length);
         ok = pair->file[i].held = !strcmp(now, part->old);
      }
      else if (bird_blank(disk, length))
         ok = true;  /* no progress in the file */
      else if (part)
      {
         /* The state names the very file it could not replace, so it is
          * newer. */
         char now[72];
         bird_sha256(now, (const uint8_t*)disk, length);
         ok = !strcmp(now, part->old);
      }
      else if (pair->head)
         ok = false;
      else
         /* Older states carry no copy. Most cores store the cartridge
          * RAM whole, which proves the match. An RTC base isn't progress. */
         ok = pair->file[i].type != RETRO_MEMORY_SAVE_RAM ||
               memmem(state, size, disk, length) != NULL;
      free(disk);
      if (!ok)
      {
         pair->result = BIRD_PAIR_BATTERY_NEWER;
         return;
      }
   }
   if (pair->files && !bird_files_match(pair))
      pair->result = BIRD_PAIR_BATTERY_NEWER;
}

enum bird_pair_result bird_pair_result(const struct bird_pair *pair)
{
   return pair->result;
}

static void bird_parts_load(const struct bird_head *head, const void *state)
{
   const struct bird_part *part = (const struct bird_part*)(head + 1);
   uint32_t i;
   for (i = 0; i < head->parts; i++, part = bird_part_next(part))
   {
      retro_ctx_memory_info_t mem;
      if (part->type == BIRD_FILES)
         continue;
      mem.id = part->type;
      core_get_memory(&mem);
      if (mem.data && mem.size >= part->size)
         memcpy(mem.data, bird_part_data(part, state), part->size);
   }
}

/* Once, just before the last battery snapshot. Some games only save when
 * the console is switched off. The state was taken first, so it resumes
 * the session. Don't let switching off a slot the user chose replace the
 * newer battery while that state can still resume it. */
void bird_power_off(bool state_saved)
{
#ifdef HAVE_DYNAMIC
   size_t i;
   void (*off)(void);
   if (bird_off)
      return;
   bird_off = true;
   for (i = 0; state_saved && i < bird_held_count; i++)
   {
      struct ram_type ram;
      retro_ctx_memory_info_t mem;
      if (bird_held[i].size && content_get_memory(&mem, &ram, i) &&
            mem.size == bird_held[i].size && !memcmp(mem.data, bird_held[i].data, mem.size))
         return;
   }
   off = (void(*)(void))dylib_proc(runloop_state_get_ptr()->lib_handle, "retro_bird_power_off");
   if (off)
      off();
#endif
}

/* A core which keeps its own save file can export this flag. It then
 * refuses an automatic state older than that file. */
void bird_resume_core(bool loading)
{
#ifdef HAVE_DYNAMIC
   int *flag = (int*)dylib_proc(runloop_state_get_ptr()->lib_handle, "retro_bird_resume");
   if (flag)
      *flag = loading;
#endif
}

/* Put the matching battery in the core before the state. */
void bird_pair_load(const struct bird_pair *pair)
{
   if (pair->head)
      bird_parts_load(pair->head, pair->state);
}

void bird_record_restore(const struct bird_record *record)
{
   if (record)
      bird_parts_load((const struct bird_head*)record->block, NULL);
}

/* Do not drop the old protection on allocation failure. Continuous
 * rewind normally has the same layout and can reuse the live buffers. */
static bool bird_held_take(const struct bird_pair *pair)
{
   size_t i, count = task_save_files ? task_save_files->size : 0;
   struct bird_held_part *copy;
   if (pair)
   {
      for (i = 0; i < pair->count && !pair->file[i].held; i++) {}
      if (i == pair->count)
         count = 0;
   }
   if (!count)
   {
      bird_held_clear();
      return true;
   }
   if (!pair && count == bird_held_count)
   {
      for (i = 0; i < count; i++)
      {
         struct ram_type ram;
         retro_ctx_memory_info_t mem;
         if ((content_get_memory(&mem, &ram, i) ? mem.size : 0) != bird_held[i].size)
            break;
      }
      if (i == count)
      {
         for (i = 0; i < count; i++)
         {
            struct ram_type ram;
            retro_ctx_memory_info_t mem;
            if (bird_held[i].size && content_get_memory(&mem, &ram, i) &&
                  mem.size == bird_held[i].size)
               memcpy(bird_held[i].data, mem.data, mem.size);
         }
         return true;
      }
   }
   if (!(copy = (struct bird_held_part*)calloc(count, sizeof(*copy))))
      return false;
   for (i = 0; i < count; i++)
   {
      struct ram_type ram;
      retro_ctx_memory_info_t mem;
      if (pair && (i >= pair->count || !pair->file[i].held))
         continue;
      if (!content_get_memory(&mem, &ram, i))
      {
         if (pair)
            goto error;
         continue;
      }
      if (!(copy[i].data = malloc(mem.size)))
         goto error;
      memcpy(copy[i].data, mem.data, mem.size);
      copy[i].size = mem.size;
   }
   bird_held_clear();
   bird_held = copy;
   bird_held_count = count;
   return true;
error:
   while (i)
      free(copy[--i].data);
   free(copy);
   return false;
}

/* The game holds another in-game save than the file now. A copy of the file's goes on the
 * card in the background. */
static void bird_keeper_start(void);
static void bird_replaces(void)
{
   pthread_mutex_lock(&bird_kept_lock);
   if (!bird_replaced)
      bird_replaced_kept = false;
   bird_replaced = true;
   pthread_mutex_unlock(&bird_kept_lock);
   bird_keeper_start();
}

bool bird_pair_loaded(const struct bird_pair *pair)
{
   /* The state itself is gone by now. */
   size_t i;
   if (!bird_held_take(pair))
      return false;
   for (i = 0; i < pair->count; i++)
      if (pair->file[i].held)
         bird_replaces();
   memcpy(bird_inside, pair->inside, sizeof(bird_inside));
   bird_keep_auto = pair->result == BIRD_PAIR_OTHER_WRITER;
   return true;
}

bool bird_slot_hold(void)
{
   return bird_held_take(NULL);
}

/* Publish the old cartridge once, and only if going back would change
 * it. Many rewind sequences never touch a single battery byte. */
bool bird_rewind_accept(struct bird_record *before)
{
   const struct bird_head *head = (const struct bird_head*)before->block;
   const struct bird_part *part = (const struct bird_part*)(head + 1);
   unsigned i;
   if (config_get_ptr()->bools.block_sram_overwrite)
   {
      bird_record_restore(before);
      return true;
   }
   if (!before->diverged)
   {
      for (i = 0; i < head->parts; i++, part = bird_part_next(part))
      {
         retro_ctx_memory_info_t mem;
         if (part->type == BIRD_FILES)
            continue;
         mem.id = part->type;
         core_get_memory(&mem);
         if (!mem.data || mem.size != part->size || memcmp(mem.data, part->data, mem.size))
            break;
      }
      if (i == head->parts)
         return true;
      if (!bird_record_publish(before, false))
         return false;
      before->diverged = true;
      bird_replaces();
   }
   return bird_held_take(NULL);
}

void bird_rewind_rollback(struct bird_record *before)
{
   bird_record_restore(before);
   if (before->diverged && !bird_held_take(NULL))
      bird_blocked = true;
}

/* The user picked a state. Publish what the game has saved so far before
 * it can be replaced, and refuse the load if that fails. */
struct bird_record *bird_slot_begin(void)
{
   struct bird_record *before = bird_record_capture();
   bool ok;
   if (before)
      bird_autosave_pause();
   bird_hurry = true;
   ok         = before && bird_record_publish(before, false);
   bird_hurry = false;
   if (ok)
      return before;
   bird_autosave_restart(before != NULL);
   bird_record_free(before);
   return NULL;
}

/* A kept automatic state restores its own battery too, since some cores
 * leave that out of a state. Call after the undo copy was taken. */
bool bird_slot_battery(const void *state, size_t size)
{
   bool bad;
   const struct bird_head *head = bird_head_find(state, size, &bad);
   if (head && !config_get_ptr()->bools.block_sram_overwrite)
      bird_parts_load(head, state);
   return !bad;
}

void bird_slot_undo_battery(void)
{
   bird_record_restore(bird_undo_ram);
}

/* Has the save in the core changed since `before`? */
static bool bird_save_differs(const struct bird_record *before)
{
   const struct bird_part *part = bird_part_find((const struct bird_head*)before->block, RETRO_MEMORY_SAVE_RAM);
   retro_ctx_memory_info_t mem;
   mem.id = RETRO_MEMORY_SAVE_RAM;
   core_get_memory(&mem);
   return part && mem.data && (mem.size != part->size || memcmp(mem.data, part->data, part->size));
}

void bird_slot_end(struct bird_record *before, bool loaded)
{
   if (loaded)
   {
      bird_glance = false;
      if (bird_save_differs(before))
         bird_replaces();
      bird_record_free(bird_undo_ram);
      bird_undo_ram = before;
   }
   else
   {
      bird_record_restore(before);
      bird_record_free(before);
   }
   bird_autosave_resume();
}

/* ---- The background: copies and Undo load ----
 *
 * One thread, only while there is something to write. It borrows the state that Undo load
 * has in memory anyway, so a load copies nothing but the in-game save and waits for
 * nothing. Of several loads in a row the newest is written. */
struct bird_unload
{
   void *state;
   size_t size;
   struct bird_record *record;
   bool compress, orphan;        /* free the state when it is done */
   char path[PATH_MAX_LENGTH];
};
static struct
{
   pthread_mutex_t lock;
   pthread_t thread;
   bool made, runs;              /* to be joined; still looking for work */
   bool copy, compress;
   char save[PATH_MAX_LENGTH];
   struct bird_unload now, next;
} bird_keeper = { .lock = PTHREAD_MUTEX_INITIALIZER };

/* The file that a loaded state holds back. */
static void bird_keeper_copy(const char *path, bool compress)
{
   struct stat st;
   void *data;
   size_t size;
   pthread_mutex_lock(&bird_kept_lock);
   if (bird_replaced && !bird_replaced_kept && !stat(path, &st) && bird_ram_read(path, &data, &size))
   {
      bird_replaced_kept = bird_blank(data, size) ||
            bird_keep_save(path, data, size, compress, &st.st_mtim, true);
      free(data);
   }
   pthread_mutex_unlock(&bird_kept_lock);
}

static void bird_keeper_unload(struct bird_unload *job)
{
   size_t size           = job->size;
   struct bird_save *out = bird_room_beside(job->path, size) && bird_record_seal(job->state, &size, job->record) ?
         bird_save_begin(job->path, job->compress) : NULL;
   bool ok = bird_save_chunk(out, job->state, size) &&
         bird_save_chunk(out, job->record->block, job->record->length);
   /* One from an earlier load would lead further back than the person asks for. */
   if (!bird_save_end(out, ok, NULL))
   {
      RARCH_WARN("[State] Undo load is not on the card.\n");
      unlink(job->path);
   }
   bird_record_free(job->record);
}

static void *bird_keeper_work(void *unused)
{
   (void)unused;
   setpriority(PRIO_PROCESS, (id_t)syscall(SYS_gettid), 10);
   pthread_mutex_lock(&bird_keeper.lock);
   while (bird_keeper.copy || bird_keeper.next.state)
   {
      if (bird_keeper.copy)
      {
         char path[PATH_MAX_LENGTH];
         bool compress = bird_keeper.compress;
         strcpy(path, bird_keeper.save);
         bird_keeper.copy = false;
         pthread_mutex_unlock(&bird_keeper.lock);
         bird_keeper_copy(path, compress);
         pthread_mutex_lock(&bird_keeper.lock);
         continue;
      }
      bird_keeper.now        = bird_keeper.next;
      bird_keeper.next.state = NULL;
      pthread_mutex_unlock(&bird_keeper.lock);
      bird_keeper_unload(&bird_keeper.now);
      pthread_mutex_lock(&bird_keeper.lock);
      if (bird_keeper.now.orphan)
         free(bird_keeper.now.state);
      bird_keeper.now.state = NULL;
   }
   bird_keeper.runs = false;
   pthread_mutex_unlock(&bird_keeper.lock);
   return NULL;
}

/* With the lock held. */
static void bird_unload_forget(void)
{
   bird_record_free(bird_keeper.next.record);
   if (bird_keeper.next.orphan)
      free(bird_keeper.next.state);
   bird_keeper.next.state = NULL;
}

/* With the lock held. */
static void bird_keeper_go(void)
{
   sigset_t all, before;
   if (bird_keeper.runs)
      return;
   if (bird_keeper.made)
      pthread_join(bird_keeper.thread, NULL);   /* it has let go of the lock for good */
   sigfillset(&all);
   pthread_sigmask(SIG_SETMASK, &all, &before);
   bird_keeper.made = bird_keeper.runs =
         !pthread_create(&bird_keeper.thread, NULL, bird_keeper_work, NULL);
   pthread_sigmask(SIG_SETMASK, &before, NULL);
   if (bird_keeper.runs)
      return;
   /* The write that replaces the save makes the copy then. */
   bird_keeper.copy = false;
   if (bird_keeper.next.state)
   {
      unlink(bird_keeper.next.path);
      bird_unload_forget();
   }
}

static const char *bird_save_path(void)
{
   size_t i;
   for (i = 0; task_save_files && i < task_save_files->size; i++)
      if (task_save_files->elems[i].attr.i == RETRO_MEMORY_SAVE_RAM)
         return task_save_files->elems[i].data;
   return NULL;
}

static void bird_keeper_start(void)
{
   const char *path = bird_save_path();
   if (!path || strlen(path) >= sizeof(bird_keeper.save))
      return;
   pthread_mutex_lock(&bird_keeper.lock);
   strcpy(bird_keeper.save, path);
   bird_keeper.compress = config_get_ptr()->bools.save_file_compression;
   bird_keeper.copy     = true;
   bird_keeper_go();
   pthread_mutex_unlock(&bird_keeper.lock);
}

void bird_unload_keep(const char *automatic, const void *state, size_t size,
      const struct bird_record *before)
{
   struct bird_unload *next = &bird_keeper.next;
   struct bird_record *record = NULL;
   char path[PATH_MAX_LENGTH];
   if (!bird_beside_auto(path, sizeof(path), automatic, "unload"))
      return;
   if (state && (record = (struct bird_record*)malloc(sizeof(*record) + before->length)))
   {
      memcpy(record, before, sizeof(*record) + before->length);
      record->paths  = NULL;
      record->files  = NULL;
   }
   pthread_mutex_lock(&bird_keeper.lock);
   if (next->state)
      bird_unload_forget();
   if (record)
   {
      next->state    = (void*)state;
      next->orphan   = false;
      next->size     = size;
      next->record   = record;
      next->compress = config_get_ptr()->bools.savestate_file_compression;
      strcpy(next->path, path);
      bird_keeper_go();
   }
   else
      unlink(path);
   pthread_mutex_unlock(&bird_keeper.lock);
}

bool bird_unload_busy(const void *state)
{
   bool busy;
   pthread_mutex_lock(&bird_keeper.lock);
   busy = state && (bird_keeper.now.state == state || bird_keeper.next.state == state);
   pthread_mutex_unlock(&bird_keeper.lock);
   return busy;
}

void bird_unload_free(void *state)
{
   pthread_mutex_lock(&bird_keeper.lock);
   if (state && bird_keeper.now.state == state)
   {
      bird_keeper.now.orphan = true;
      state = NULL;
   }
   else if (state && bird_keeper.next.state == state)
   {
      bird_keeper.next.orphan = true;
      state = NULL;
   }
   pthread_mutex_unlock(&bird_keeper.lock);
   free(state);
}

void bird_unload_wait(void)
{
   if (bird_keeper.made)
      pthread_join(bird_keeper.thread, NULL);
   bird_keeper.made = false;
}

/* The person went back on purpose, so the save goes on the card with them. The one it
 * replaces is kept like any other. */
bool bird_slot_restored(void)
{
   struct bird_record *now;
   bool ok;
   bird_autosave_pause();
   bird_held_clear();
   now = bird_record_capture();
   ok  = now && bird_record_publish(now, false);
   bird_record_free(now);
   if (ok)
   {
      /* Also when the file had these bytes already. */
      pthread_mutex_lock(&bird_kept_lock);
      bird_replaced = false;
      pthread_mutex_unlock(&bird_kept_lock);
   }
   bird_autosave_restart(!ok);
   return ok;
}

bool bird_slot_was_held(const void *state, size_t size)
{
   bool bad;
   const struct bird_part *part = bird_part_find(state ? bird_head_find(state, size, &bad) :
         bird_undo_ram ? (const struct bird_head*)bird_undo_ram->block : NULL, RETRO_MEMORY_SAVE_RAM);
   return part && (part->flags & BIRD_HELD);
}

int bird_game_saves(struct bird_game_save list[BIRD_GAME_SAVES])
{
   const char *path = bird_save_path();
   int place, n = 0;
   for (place = 0; path && place <= BIRD_BEFORE + BIRD_WAS; place++)
   {
      char name[PATH_MAX_LENGTH];
      struct stat st;
      int at;
      if (!place && (!bird_replaced || bird_replaced_kept))
         continue;
      if (place ? !bird_place_name(name, sizeof(name), path, place) :
            strlcpy(name, path, sizeof(name)) >= sizeof(name))
         continue;
      if (stat(name, &st) || !S_ISREG(st.st_mode) || !st.st_size)
         continue;
      for (at = n++; at && list[at - 1].written < st.st_mtime; at--)
         list[at] = list[at - 1];
      list[at].written = st.st_mtime;
      list[at].place   = place;
   }
   return n;
}

bool bird_game_save_apply(int place)
{
   const char *path = bird_save_path();
   char name[PATH_MAX_LENGTH];
   retro_ctx_memory_info_t mem;
   void *data  = NULL;
   size_t size = 0, common;
   bool ok;
   mem.id = RETRO_MEMORY_SAVE_RAM;
   core_get_memory(&mem);
   ok = path && mem.data && (place ? bird_place_name(name, sizeof(name), path, place) :
         strlcpy(name, path, sizeof(name)) < sizeof(name)) && bird_ram_read(name, &data, &size) && data;
   common = size < mem.size ? size : mem.size;
   /* Another length only where the rest is unused. */
   ok = ok && bird_blank((uint8_t*)data + common, size - common) &&
         bird_blank((uint8_t*)mem.data + common, mem.size - common);
   if (ok)
   {
      memcpy(mem.data, data, common);
      core_reset();
      /* Not every core leaves its save memory alone then. */
      core_get_memory(&mem);
      if (mem.data && mem.size >= common)
         memcpy(mem.data, data, common);
   }
   free(data);
   return ok;
}

/* ---- Starting at the title screen ---- */

void bird_title_start(void)
{
   bird_titled = bird_left_waits = bird_glance = true;
   clock_gettime(CLOCK_BOOTTIME, &bird_titled_at);
}

bool bird_state_none(const char *path);

bool bird_title_left(char *path, size_t room, const char *automatic)
{
   if (!bird_titled)
      return false;
   if (bird_left_waits && !bird_state_none(automatic))
      return strlcpy(path, automatic, room) < room;
   return bird_beside_auto(path, room, automatic, "left") && !access(path, F_OK);
}

/* Under a minute, no state loaded and nothing saved in the game. Two starts in a row would
 * otherwise leave nothing but title screens. */
bool bird_title_glance(void)
{
   struct timespec now;
   size_t i;
   clock_gettime(CLOCK_BOOTTIME, &now);
   if (!bird_left_waits || !bird_glance || now.tv_sec - bird_titled_at.tv_sec >= 60 ||
         __atomic_load_n(&bird_ram_wrote, __ATOMIC_RELAXED))
      return false;
   for (i = 0; task_save_files && i < task_save_files->size; i++)
   {
      struct ram_type ram;
      retro_ctx_memory_info_t mem;
      void *disk;
      size_t size;
      bool same;
      if (!content_get_memory(&mem, &ram, i) || ram.type != RETRO_MEMORY_SAVE_RAM)
         continue;
      same = bird_ram_read(ram.path, &disk, &size) &&
            (size ? size == mem.size && !memcmp(disk, mem.data, size) : bird_blank(mem.data, mem.size));
      free(disk);
      if (!same)
         return false;
   }
   return true;
}

/* New content. Nothing carries over from the last session. */
static void bird_pair_reset(void)
{
   bird_held_clear();
   bird_record_free(bird_undo_ram);
   bird_undo_ram = NULL;
   memset(bird_inside, 0, sizeof(bird_inside));
   bird_flushed = bird_blocked = bird_keep_auto = bird_off = false;
   bird_interval_copy = false;   /* one left by the last game has to stay */
   bird_unload_wait();
   bird_replaced = bird_replaced_kept = bird_ram_wrote = false;
   memset(bird_places, 0, sizeof(bird_places));
   bird_was_at = 0;
   bird_titled = bird_left_waits = bird_glance = false;
}

bool bird_ram_blocked(void)
{
   return bird_blocked;
}
