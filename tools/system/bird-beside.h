/* SPDX-License-Identifier: GPL-2.0-or-later */
/* For a core that writes its own saves, one file each (ScummVM, EasyRPG).
 * The new save is written beside the old one, as fast as before. A thread then
 * waits for the card and puts it in the old one's place, not the game.
 * A full card, a kill or a power cut leaves the old save whole.
 *
 * Whoever lists or reads saves calls bird_beside_wait first, and so does the
 * end of the game. A save still open then never counts.
 */
#ifndef BIRD_BESIDE_H
#define BIRD_BESIDE_H
#include <pthread.h>
#define BIRD_SAVE_RAW
#define BIRD_SAVE_EMPTY
#include "bird-save.h"

struct bird_beside {
   struct bird_beside *next;
   struct bird_save *out;
   bool written;     /* and closed: the thread's */
   char path[];
};

static struct {
   pthread_mutex_t lock;
   pthread_cond_t change;
   pthread_t thread;
   struct bird_beside *files;    /* oldest first */
   bool started, working, failed;
} bird_beside_state = { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0, NULL, false, false, false };

static struct bird_beside *bird_beside_find(const char *path, bool written)
{
   struct bird_beside *f = bird_beside_state.files;
   while (f && ((path && strcmp(f->path, path)) || (written && !f->written)))
      f = f->next;
   return f;
}

static void bird_beside_take(struct bird_beside *file)
{
   struct bird_beside **f = &bird_beside_state.files;
   while (*f != file)
      f = &(*f)->next;
   *f = file->next;
}

/* Any save on its way, or this one? Also while it is still open. */
static inline bool bird_beside_busy(const char *path)
{
   pthread_mutex_lock(&bird_beside_state.lock);
   bool busy = bird_beside_find(path, false);
   pthread_mutex_unlock(&bird_beside_state.lock);
   return busy;
}

/* Until this save, or every one, is in its place. */
static inline void bird_beside_wait(const char *path)
{
   pthread_mutex_lock(&bird_beside_state.lock);
   while (bird_beside_find(path, true))
      pthread_cond_wait(&bird_beside_state.change, &bird_beside_state.lock);
   if (!path && bird_beside_state.started)
   {
      /* Its code can be gone after this. */
      bird_beside_state.started = false;
      pthread_t thread = bird_beside_state.thread;
      pthread_mutex_unlock(&bird_beside_state.lock);
      pthread_join(thread, NULL);
      return;
   }
   pthread_mutex_unlock(&bird_beside_state.lock);
}

/* Did one not reach the card? Says so once. */
static inline bool bird_beside_failed(void)
{
   return __atomic_load_n(&bird_beside_state.failed, __ATOMIC_RELAXED) &&
         __atomic_exchange_n(&bird_beside_state.failed, false, __ATOMIC_RELAXED);
}

static void *bird_beside_work(void *unused)
{
   struct bird_beside *file;
   (void)unused;
   pthread_mutex_lock(&bird_beside_state.lock);
   while ((file = bird_beside_find(NULL, true)))
   {
      pthread_mutex_unlock(&bird_beside_state.lock);
      bool ok = bird_save_end(file->out, true, NULL);
      pthread_mutex_lock(&bird_beside_state.lock);
      if (!ok)
         __atomic_store_n(&bird_beside_state.failed, true, __ATOMIC_RELAXED);
      bird_beside_take(file);
      free(file);
      pthread_cond_broadcast(&bird_beside_state.change);
   }
   bird_beside_state.working = false;
   pthread_mutex_unlock(&bird_beside_state.lock);
   return NULL;
}

/* An empty file to write to: file->out->stage is its name, file->out->fd is open. */
static inline struct bird_beside *bird_beside_open(const char *path)
{
   struct bird_beside *file = (struct bird_beside*)malloc(sizeof(*file) + strlen(path) + 1);
   if (!file)
      return NULL;
   strcpy(file->path, path);
   file->next = NULL;
   file->written = false;
   bird_beside_wait(path);    /* the newest goes on top of the one before it */
   file->out = bird_save_begin(file->path, false);
   if (file->out)
      file->out->allow_empty = true;
   /* One that was never closed keeps its name, and this a name of its own. */
   if (!file->out || (!bird_beside_busy(path) && !bird_save_one_stage(file->out)))
   {
      if (file->out)
         bird_save_end(file->out, false, NULL);
      free(file);
      return NULL;
   }
   pthread_mutex_lock(&bird_beside_state.lock);
   struct bird_beside **f = &bird_beside_state.files;
   while (*f)
      f = &(*f)->next;
   *f = file;
   pthread_mutex_unlock(&bird_beside_state.lock);
   return file;
}

/* All of it is written, or it failed and the old one stays. */
static inline void bird_beside_close(struct bird_beside *file, bool complete)
{
   pthread_mutex_lock(&bird_beside_state.lock);
   if (!complete)
   {
      __atomic_store_n(&bird_beside_state.failed, true, __ATOMIC_RELAXED);
      bird_beside_take(file);
      pthread_mutex_unlock(&bird_beside_state.lock);
      bird_save_end(file->out, false, NULL);
      free(file);
      return;
   }
   file->written = true;
   if (!bird_beside_state.working)
   {
      if (bird_beside_state.started)
         pthread_join(bird_beside_state.thread, NULL);   /* it has nothing left to do */
      bird_beside_state.started = bird_beside_state.working =
            !pthread_create(&bird_beside_state.thread, NULL, bird_beside_work, NULL);
   }
   bool here = !bird_beside_state.working;
   pthread_mutex_unlock(&bird_beside_state.lock);
   if (here)
      bird_beside_work(NULL);
}
#endif
