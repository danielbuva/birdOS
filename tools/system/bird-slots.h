// SPDX-License-Identifier: GPL-3.0-or-later
/* Which numbered place a new save state takes, for RetroArch (command.c) and
 * the small player (play-saves.h). Slot 0 is the bare state path, slot 7 that
 * path with a 7 behind it. With a limit of `keep` states the places are 0 to
 * `keep`, used in a ring with one of them free: the oldest state goes only
 * after the newest is safe. What a player looks at to load is another number
 * and never decides where a new state goes. */
#ifndef BIRD_SLOTS_H
#define BIRD_SLOTS_H
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

enum { BIRD_MAX_KEEP = 999 }; /* the menu's upper bound */

struct bird_slots
{
   int last;       /* the newest state's place. -1: the folder couldn't be read yet */
   int given;      /* the place of the state on its way */
   unsigned keep;  /* the limit both were found with */
};

/* No other number fits the menu, and none is ever asked for. */
static inline unsigned bird_slots_limit(unsigned keep)
{
   return keep > BIRD_MAX_KEEP ? BIRD_MAX_KEEP : keep;
}

/* 1: it is there. 0: it certainly isn't. -1: the card didn't say. */
static inline int bird_slot_look(const char *path, int slot, struct stat *st)
{
   char name[PATH_MAX];
   int n = slot ? snprintf(name, sizeof(name), "%s%d", path, slot) : snprintf(name, sizeof(name), "%s", path);
   if (n < 0 || (size_t)n >= sizeof(name))
      return -1;
   return !lstat(name, st) ? 1 : errno == ENOENT ? 0 : -1;
}

static inline int bird_slot_after(int slot, unsigned keep)
{
   return keep ? ((unsigned)slot >= keep ? 0 : slot + 1) : slot == INT_MAX ? -1 : slot + 1;
}

/* The place of the newest state, or -1 when the folder couldn't be read to its
 * end: a place that only looks free may hold a state. `full`: no place of the
 * ring is free. Only a state's own decimal suffix counts, never a neighbouring
 * game's name or a truncated one. */
static inline int bird_slots_scan(const char *path, unsigned keep, bool *full)
{
   const char *slash = strrchr(path, '/');
   const char *base  = slash ? slash + 1 : path;
   size_t length = strlen(base), prefix = base - path;
   char dir[PATH_MAX];
   uint32_t used[(BIRD_MAX_KEEP + 32) / 32] = {0};
   unsigned slot;
   int highest = 0, newest = 0;
   struct timespec latest = {0};
   struct dirent *entry;
   struct stat st;
   DIR *stream;

   *full = false;
   if (!length || prefix >= sizeof(dir))
      return -1;
   memcpy(dir, path, prefix);
   dir[prefix] = 0;
   if (!(stream = opendir(prefix ? dir : ".")))
      return errno == ENOENT ? (int)keep : -1;
   while ((errno = 0, entry = readdir(stream)))
   {
      const char *p = entry->d_name;
      int index = 0;
      if (strncmp(p, base, length))
         continue;
      p += length;
      if (*p == '0')
         continue;
      for (; *p >= '0' && *p <= '9'; p++)
      {
         int digit = *p - '0';
         if (index > (INT_MAX - digit) / 10)
            break;
         index = index * 10 + digit;
      }
      if (*p || (keep && (unsigned)index > keep))
         continue;
      if (entry->d_type == DT_UNKNOWN)
      {
         if (fstatat(dirfd(stream), entry->d_name, &st, AT_SYMLINK_NOFOLLOW))
         {
            if (errno == ENOENT)
               continue;
            closedir(stream);
            return -1;
         }
         if (!S_ISREG(st.st_mode))
            continue;
      }
      else if (entry->d_type != DT_REG)
         continue;
      if (index > highest)
         highest = index;
      if (keep)
         used[index / 32] |= 1u << index % 32;
   }
   if (errno)
   {
      closedir(stream);
      return -1;
   }
   closedir(stream);
   if (!keep)
      return highest;
   for (slot = 0; slot <= keep; slot++)
      if (!(used[slot / 32] >> slot % 32 & 1))
         return slot ? (int)slot - 1 : (int)keep;

   /* The power went between a state and the end of the oldest one. */
   *full = true;
   for (slot = 0; slot <= keep; slot++)
   {
      if (bird_slot_look(path, slot, &st) < 0)
         return -1;
      if (st.st_mtim.tv_sec > latest.tv_sec ||
            (st.st_mtim.tv_sec == latest.tv_sec && st.st_mtim.tv_nsec >= latest.tv_nsec))
      {
         latest = st.st_mtim;
         newest = slot;
      }
   }
   return newest;
}

/* A game starts. The newest state's place, also the first one to offer for
 * loading. */
static inline int bird_slots_start(struct bird_slots *slots, const char *path, unsigned keep)
{
   bool full;
   keep         = bird_slots_limit(keep);
   slots->keep  = keep;
   slots->given = -1;
   slots->last  = bird_slots_scan(path, keep, &full);
   return slots->last;
}

/* The place for a new state, or -1: none is known to be free, and nothing may
 * be written. One lookup, as long as nobody else put a state there. */
static inline int bird_slots_next(struct bird_slots *slots, const char *path, unsigned keep)
{
   struct stat st;
   int first, slot, tries;
   keep = bird_slots_limit(keep);
   if ((slots->last < 0 || slots->keep != keep) && bird_slots_start(slots, path, keep) < 0)
      return -1;
   first = bird_slot_after(slots->last, keep);
   for (slot = first, tries = 0; slot >= 0 && tries <= BIRD_MAX_KEEP + 1; tries++)
   {
      int there = bird_slot_look(path, slot, &st);
      if (there < 0)
         return -1;
      if (!there)
         return slots->given = slot;
      /* The state before this one is written, and nobody said so yet. */
      if (!tries && slot == slots->given)
      {
         first = slot = bird_slot_after(slot, keep);
         continue;
      }
      slot = bird_slot_after(slot, keep);
      if (keep && slot == first)   /* the ring is full, and this is its oldest state */
         return slots->given = slot;
   }
   return -1;
}

/* The state is safe in `slot`. The place of the oldest one, which can go now,
 * or -1. */
static inline int bird_slots_saved(struct bird_slots *slots, const char *path, unsigned keep, int slot)
{
   bool full;
   int oldest;
   keep        = bird_slots_limit(keep);
   oldest      = bird_slot_after(slot, keep);
   slots->last = slot;
   slots->keep = keep;
   if (!keep || (unsigned)slot > keep || bird_slots_scan(path, keep, &full) < 0 || !full)
      return -1;
   return oldest == slots->given ? -1 : oldest;   /* the next state is on its way there */
}
#endif
