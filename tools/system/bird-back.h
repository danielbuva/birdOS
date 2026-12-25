// SPDX-License-Identifier: GPL-3.0-or-later
/* Go back to any second (docs/GO_BACK.md): the buttons of every frame, and the
 * whole machine every few seconds. Any moment between is played again from the
 * state before it. This half knows no RetroArch. bird-go-back.h connects the
 * two, and check-back.c runs it with a core of its own and with real ones.
 *
 * A moment that comes back wrong is worse than none. So each stretch that is
 * played again goes on to the next state that was taken, and must reach exactly
 * that one: nothing else is offered.
 *
 * In play the main thread adds a comparison to a read of the pad, and takes a
 * state only in time the frame has left over. A thread of the lowest class packs
 * it. Nothing here touches the card.
 *
 * The idea is old: states every few seconds with the input between them are in
 * BizHawk's TAStudio, Mesen's history viewer and RetroArch's replays. */
#ifndef BIRD_BACK_H
#define BIRD_BACK_H
#include <pthread.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <zlib.h>
#include "libretro.h"

#ifndef BACK_ROOM
#define BACK_ROOM  (16u << 20)   /* packed states, with the buttons */
#endif
#ifndef BACK_VIEW
#define BACK_VIEW  (16u << 20)   /* moments kept ready, only while one is chosen */
#endif
#define BACK_EVERY 5             /* seconds from one state to the next */
#define BACK_GROUP 12            /* states that are packed as the difference to their first */
#define BACK_PADS  2
#define BACK_BATTERY 0x10000     /* the largest of a console whose size changes in play */
#define BACK_NONE  UINT32_MAX

struct back_core
{
   void (*run)(void);
   bool (*save)(void *data, size_t size);
   bool (*load)(const void *data, size_t size);
   void *(*memory)(unsigned id, size_t *size); /* battery and clock of the cartridge */
};

/* From this frame on. Frame n is the one that is run when n were run before. */
struct back_press { uint32_t frame; uint16_t pad[BACK_PADS]; };
struct back_clock { uint32_t frame; int64_t seconds; };

struct back_state
{
   uint32_t frame;     /* that many were run before it */
   uint32_t until;     /* and this one is the last recorded one after it */
   uint32_t key;       /* the state this one is the difference to, or itself */
   uint32_t size;
   uint64_t sum;       /* of the bytes, which stays when the bytes go */
   uint8_t *pack;
   bool start;         /* the frames before it don't lead here */
   bool bad;           /* the frames after it lead elsewhere when they are played again */
};

struct back_moment
{
   uint32_t frame;
   uint8_t *state, *picture;    /* rows without gaps */
   unsigned w, h;
   struct retro_game_geometry shape;
   bool proven;
   bool still;                  /* the core draws nothing new here: there is no picture */
   bool counts;                 /* nothing may be played on from here (back.avoid) */
};

struct back
{
   struct back_core core;
   unsigned second;             /* frames in one */
   uint32_t now;                /* frames run since the game started */
   uint32_t due;                /* the next state */
   size_t state, battery[2], whole; /* bytes of the core's state, of room for each battery, of all */
   bool on, gap;                /* gap: nothing is recorded until the next state */

   struct back_press *press;
   struct back_clock *clock;
   struct back_state *states;
   uint32_t presses, clocks, count, press_room, clock_room, state_room;
   uint16_t pad[BACK_PADS];     /* this frame's */
   uint16_t avoid;              /* buttons a core counts for itself, such as rapid fire: a
                                 * state lacks the count, so none is taken while they're held */
   unsigned read;               /* one bit for each pad the core asked for */
   bool timed;
   int64_t seconds;
   size_t held;                 /* bytes of all packs */

   /* The thread owns these while busy. */
   pthread_t thread;
   pthread_mutex_t lock;
   pthread_cond_t wake, idle;
   bool threaded, busy, done, leave;
   uint8_t *raw, *key;
   struct { uint32_t index, key; uint64_t sum; uint8_t *pack; uint32_t size; } job;

   /* Playing it again. */
   bool replaying, strange, blank;
   uint32_t at, press_at, clock_at, base, check, wanted, present;
   int toward;
   struct back_moment *moments;
   unsigned moment_count, moment_room;
   uint8_t *hand, *spare;       /* one state each */
   struct back_moment now_state; /* what was there before anybody looked back */
   const void *seen;
   unsigned seen_w, seen_h, pixel;
   size_t seen_pitch;
   struct retro_game_geometry shape;
};

static int64_t back_ns(void)
{
   struct timespec t;
   clock_gettime(CLOCK_MONOTONIC, &t);
   return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static uint64_t back_sum(const uint8_t *p, size_t n)
{
   /* Four lanes, so that the cores that take two instructions at once do. */
   uint64_t h[4] = { 1, 2, 3, 4 }, x;
   unsigned i;
   for (; n >= 32; n -= 32, p += 32)
      for (i = 0; i < 4; i++)
      {
         memcpy(&x, p + i * 8, 8);
         h[i] = (h[i] ^ x) * 0x9E3779B97F4A7C15ULL;
         h[i] ^= h[i] >> 29;
      }
   while (n--)
      h[0] = (h[0] ^ *p++) * 0x100000001B3ULL;
   for (i = 1; i < 4; i++)
      h[0] = ((h[0] ^ h[i]) * 0x9E3779B97F4A7C15ULL) ^ (h[0] >> 31);
   return h[0];
}

static void back_xor(uint8_t *to, const uint8_t *from, size_t n)
{
   size_t i;
   for (i = 0; i < n; i++)
      to[i] ^= from[i];
}

/* The state, and behind it the cartridge's own memory: some cores leave that out. */
static bool back_take(struct back *b, uint8_t *to)
{
   unsigned i;
   uint8_t *p = to + b->state;
   /* Bytes a core skips must not differ from one time to the next. */
   memset(to, 0, b->state);
   if (!b->core.save(to, b->state))
      return false;
   for (i = 0; i < 2; p += b->battery[i++])
   {
      size_t size   = 0;
      const void *m = b->core.memory(i, &size);
      uint32_t n    = m ? size : 0;
      if (!b->battery[i] && !n)
         continue;
      if (size > UINT32_MAX || n + sizeof(n) > b->battery[i])
         return false;
      memcpy(p, &n, sizeof(n));
      if (n)
         memcpy(p + sizeof(n), m, n);
      memset(p + sizeof(n) + n, 0, b->battery[i] - sizeof(n) - n);
   }
   return true;
}

static void back_battery(const struct back *b, const uint8_t *from)
{
   unsigned i;
   const uint8_t *p = from + b->state;
   for (i = 0; i < 2; p += b->battery[i++])
   {
      size_t size = 0;
      uint8_t *m  = (uint8_t*)b->core.memory(i, &size);
      uint32_t n;
      if (!m || !b->battery[i])
         continue;
      memcpy(&n, p, sizeof(n));
      memcpy(m, p + sizeof(n), n);
      /* Genesis Plus GX counts only up to the last byte that isn't blank. */
      if (size > n)
         memset(m + n, 0xff, size - n);
   }
}

static bool back_put(struct back *b, const uint8_t *from)
{
   if (!b->core.load(from, b->state))
      return false;
   back_battery(b, from);
   return true;
}

static bool back_grow(void **list, uint32_t count, uint32_t *room, size_t each)
{
   void *more;
   uint32_t n = *room ? *room * 2 : 256;
   if (count < *room)
      return true;
   if (!(more = realloc(*list, n * each)))
      return false;
   *list = more;
   *room = n;
   return true;
}

/* ------------------------------------------------------------ the thread */

static void *back_worker(void *arg)
{
   struct back *b = (struct back*)arg;
   struct sched_param none = { 0 };
   /* Only when nothing else wants to run. */
   sched_setscheduler(0, SCHED_IDLE, &none);
   pthread_mutex_lock(&b->lock);
   for (;;)
   {
      uint8_t *pack;
      uLongf size;
      bool first;
      while (!b->busy && !b->leave)
         pthread_cond_wait(&b->wake, &b->lock);
      if (b->leave)
         break;
      pthread_mutex_unlock(&b->lock);
      size       = compressBound(b->whole);
      pack       = (uint8_t*)malloc(size);
      first      = b->job.key == b->job.index;
      b->job.sum = back_sum(b->raw, b->whole);
      if (!first)
         back_xor(b->raw, b->key, b->whole);
      if (pack && compress2(pack, &size, b->raw, b->whole, 1) == Z_OK)
      {
         uint8_t *less = (uint8_t*)realloc(pack, size);
         pack = less ? less : pack;
      }
      else
      {
         free(pack);
         pack = NULL;
      }
      if (first)
      {
         uint8_t *swap = b->raw;
         b->raw = b->key;
         b->key = swap;
      }
      b->job.pack = pack;
      b->job.size = pack ? (uint32_t)size : 0;
      pthread_mutex_lock(&b->lock);
      b->busy = false;
      b->done = true;
      pthread_cond_signal(&b->idle);
   }
   pthread_mutex_unlock(&b->lock);
   return NULL;
}

/* Room is short: states in the older part go first, every second one, then all
 * but one in 30 seconds, then all but one in a minute. Their sums stay, so what
 * is played again over a longer stretch is still compared every few seconds.
 * After that the beginning goes. */
static void back_thin(struct back *b)
{
   static const unsigned keep[] = { 2, 6, BACK_GROUP };
   unsigned level;
   uint32_t i;
   for (level = 0; level < 3; level++)
      for (i = 0; i + 2 * BACK_GROUP < b->count; i++)
      {
         struct back_state *s = b->states + i;
         if (b->held + b->presses * sizeof(*b->press) <= BACK_ROOM)
            return;
         if (s->pack && s->key != i && (i - s->key) % keep[level])
         {
            b->held -= s->size;
            free(s->pack);
            s->pack = NULL;
         }
      }
   for (i = 0; i + 2 * BACK_GROUP < b->count; i++)
   {
      struct back_state *s = b->states + i;
      if (b->held + b->presses * sizeof(*b->press) <= BACK_ROOM)
         return;
      if (s->pack)
      {
         b->held -= s->size;
         free(s->pack);
         s->pack = NULL;
      }
   }
}

/* What the thread has finished. False: it is still at it. */
static bool back_collect(struct back *b, bool wait)
{
   struct back_state *s;
   if (!b->threaded)
      return true;
   if (wait)
      pthread_mutex_lock(&b->lock);
   else if (pthread_mutex_trylock(&b->lock))
      return false;
   while (wait && b->busy)
      pthread_cond_wait(&b->idle, &b->lock);
   if (b->busy)
   {
      pthread_mutex_unlock(&b->lock);
      return false;
   }
   if (b->done)
   {
      b->done = false;
      s       = b->states + b->job.index;
      s->pack = b->job.pack;
      s->size = b->job.size;
      s->sum  = b->job.sum;
      s->key  = b->job.key;
      b->held += s->size;
      back_thin(b);
   }
   pthread_mutex_unlock(&b->lock);
   return true;
}

/* ------------------------------------------------------------ in play */

/* Forget everything. The thread is gone afterwards. */
static void back_stop(struct back *b)
{
   uint32_t i;
   if (b->threaded)
   {
      back_collect(b, true);
      pthread_mutex_lock(&b->lock);
      b->leave = true;
      pthread_cond_signal(&b->wake);
      pthread_mutex_unlock(&b->lock);
      pthread_join(b->thread, NULL);
      pthread_mutex_destroy(&b->lock);
      pthread_cond_destroy(&b->wake);
      pthread_cond_destroy(&b->idle);
   }
   for (i = 0; i < b->count; i++)
      free(b->states[i].pack);
   free(b->states);
   free(b->press);
   free(b->clock);
   free(b->raw);
   free(b->key);
   memset(b, 0, sizeof(*b));
}

/* size is what the core says a state takes. False: this game can't be done. */
static bool back_start(struct back *b, const struct back_core *core, size_t size, double fps)
{
   unsigned i;
   memset(b, 0, sizeof(*b));
   b->core   = *core;
   b->second = fps > 1 && fps < 1000 ? (unsigned)(fps + 0.5) : 60;
   b->state  = size;
   for (i = 0, b->whole = size; i < 2; b->whole += b->battery[i++])
   {
      size_t n = 0;
      if (!core->memory(i, &n))
         continue;
      /* A battery can grow while the game writes it. */
      if (!i && n < BACK_BATTERY)
         n = BACK_BATTERY;
      b->battery[i] = n + sizeof(uint32_t);
   }
   if (!size || b->whole > BACK_ROOM / 4)
      return false;
   b->raw = (uint8_t*)malloc(b->whole);
   b->key = (uint8_t*)malloc(b->whole);
   if (!b->raw || !b->key)
      goto error;
   pthread_mutex_init(&b->lock, NULL);
   pthread_cond_init(&b->wake, NULL);
   pthread_cond_init(&b->idle, NULL);
   if (pthread_create(&b->thread, NULL, back_worker, b))
      goto error;
   b->threaded = b->on = b->gap = true;
   return true;
error:
   free(b->raw);
   free(b->key);
   memset(b, 0, sizeof(*b));
   return false;
}

/* The next frame doesn't follow from the ones before: a state was loaded, the
 * game was reset, an option changed, something else than a pad was moved. */
static void back_break(struct back *b)
{
   if (!b->on || b->gap || b->replaying)
      return;
   if (b->count)
      b->states[b->count - 1].until = b->now;
   b->gap = true;
   b->due = b->now;
}

static void back_press_note(struct back *b)
{
   struct back_press *p = b->presses ? b->press + b->presses - 1 : NULL;
   if (b->gap || (p && !memcmp(p->pad, b->pad, sizeof(p->pad))))
      return;
   if (!p || p->frame != b->now)
   {
      if (!back_grow((void**)&b->press, b->presses, &b->press_room, sizeof(*b->press)))
      {
         back_break(b);
         return;
      }
      p = b->press + b->presses++;
      p->frame = b->now;
   }
   memcpy(p->pad, b->pad, sizeof(p->pad));
}

/* What the core gets when it asks for a pad. The first answer of a frame holds
 * for all of it, so that the record is what the core read and nothing else. */
static uint16_t back_pad(struct back *b, unsigned port, uint16_t (*real)(unsigned port))
{
   if (b->replaying)
   {
      while (b->press_at + 1 < b->presses && b->press[b->press_at + 1].frame <= b->at)
         b->press_at++;
      return b->presses ? b->press[b->press_at].pad[port] : 0;
   }
   if (!(b->read & 1u << port))
   {
      b->read |= 1u << port;
      b->pad[port] = real(port);
      back_press_note(b);
   }
   return b->pad[port];
}

/* The clock on the wall, for cartridges that have one. */
static int64_t back_time(struct back *b, int64_t real)
{
   if (b->replaying)
   {
      while (b->clock_at + 1 < b->clocks && b->clock[b->clock_at + 1].frame <= b->at)
         b->clock_at++;
      return b->clocks ? b->clock[b->clock_at].seconds : real;
   }
   if (!b->timed)
   {
      b->timed = true;
      if (!b->gap && (!b->clocks || b->clock[b->clocks - 1].seconds != real))
      {
         if (back_grow((void**)&b->clock, b->clocks, &b->clock_room, sizeof(*b->clock)))
         {
            b->clock[b->clocks].frame     = b->now;
            b->clock[b->clocks++].seconds = real;
         }
         else
            back_break(b);
      }
      b->seconds = real;
   }
   return b->seconds;
}

/* The core has run one frame. */
static void back_frame(struct back *b)
{
   b->now++;
   b->read  = 0;
   b->timed = false;
}

static bool back_counts(const struct back *b, const uint16_t *pad)
{
   unsigned i;
   uint16_t held = 0;
   for (i = 0; i < BACK_PADS; i++)
      held |= pad[i];
   return (held & b->avoid) != 0;
}

static bool back_due(const struct back *b)
{
   return b->on && b->now >= b->due && !back_counts(b, b->pad);
}

static bool back_add(struct back *b)
{
   struct back_state *s;
   if (!back_grow((void**)&b->states, b->count, &b->state_room, sizeof(*b->states)))
      return false;
   s = b->states + b->count;
   memset(s, 0, sizeof(*s));
   s->frame = s->until = b->now;
   s->start = b->gap;
   s->key   = b->count;
   if (!s->start)
   {
      struct back_state *last = s - 1;
      last->until = b->now;
      if (b->count - last->key < BACK_GROUP)
         s->key = last->key;
   }
   b->count++;
   b->gap = false;
   b->due = b->now + BACK_EVERY * b->second;
   if (s->start)
   {
      /* What the pads and the clock were before is of no use here. */
      b->read = 0;
      back_press_note(b);
   }
   return true;
}

/* The last state is in raw. The thread does the rest. */
static void back_pack(struct back *b)
{
   b->job.index = b->count - 1;
   b->job.key   = b->states[b->count - 1].key;
   pthread_mutex_lock(&b->lock);
   b->busy = true;
   pthread_cond_signal(&b->wake);
   pthread_mutex_unlock(&b->lock);
}

/* Between two frames, with time to spare. False: the last one isn't packed yet,
 * or the core refused. */
static bool back_state(struct back *b)
{
   if (!back_collect(b, false))
      return false;
   if (!back_take(b, b->raw))
   {
      back_break(b);
      b->due = b->now + BACK_EVERY * b->second;
      return false;
   }
   if (!back_add(b))
      return false;
   back_pack(b);
   return true;
}

/* ------------------------------------------------------------ looking back */

static bool back_unpack_one(const struct back *b, const struct back_state *s, uint8_t *to)
{
   uLongf size = b->whole;
   return s->pack && uncompress(to, &size, s->pack, s->size) == Z_OK && size == b->whole;
}

/* other is as big and is lost. */
static bool back_unpack(const struct back *b, uint32_t i, uint8_t *to, uint8_t *other)
{
   const struct back_state *s = b->states + i;
   if (!back_unpack_one(b, s, to))
      return false;
   if (s->key != i)
   {
      if (!back_unpack_one(b, b->states + s->key, other))
         return false;
      back_xor(to, other, b->whole);
   }
   return back_sum(to, b->whole) == s->sum;
}

/* The last state at or before this frame. */
static uint32_t back_at(const struct back *b, uint32_t frame)
{
   uint32_t low = 0, high = b->count;
   while (low < high)
   {
      uint32_t middle = (low + high) / 2;
      if (b->states[middle].frame <= frame)
         low = middle + 1;
      else
         high = middle;
   }
   return low ? low - 1 : BACK_NONE;
}

/* The state to start from, to reach the stretch after state i. */
static uint32_t back_base(const struct back *b, uint32_t i)
{
   while (!b->states[i].pack || !b->states[b->states[i].key].pack)
   {
      if (!i || b->states[i].start || b->states[i - 1].bad)
         return BACK_NONE;
      i--;
   }
   return i;
}

/* Whether the frames after state i can be played again. */
static bool back_leads(const struct back *b, uint32_t i)
{
   return i + 1 < b->count && !b->states[i].bad && !b->states[i + 1].start &&
      back_base(b, i) != BACK_NONE;
}

/* The last moment from state i on that can be proven. The state itself may be the
 * end of the stretch before it. */
static uint32_t back_last(const struct back *b, uint32_t i)
{
   if (back_leads(b, i))
      return b->states[i].until;
   return i && back_leads(b, i - 1) ? b->states[i].frame : BACK_NONE;
}

/* The moment that can be offered at this frame, or the next one in that direction. */
static uint32_t back_near(const struct back *b, uint32_t frame, int toward)
{
   uint32_t i = back_at(b, frame), last;
   if (i != BACK_NONE && (last = back_last(b, i)) != BACK_NONE)
   {
      if (frame <= last)
         return frame;
      if (toward < 0)
         return last;
   }
   if (toward < 0)
   {
      while (i != BACK_NONE && i-- > 0)
         if ((last = back_last(b, i)) != BACK_NONE)
            return last;
   }
   else
      while (++i < b->count)
         if (back_last(b, i) != BACK_NONE)
            return b->states[i].frame;
   return BACK_NONE;
}

/* The state whose stretch holds this frame. */
static uint32_t back_stretch(const struct back *b, uint32_t frame)
{
   uint32_t i = back_at(b, frame);
   return i && i != BACK_NONE && b->states[i].frame == frame && !back_leads(b, i) ? i - 1 : i;
}

static struct back_moment *back_moment(const struct back *b, uint32_t frame)
{
   unsigned i;
   for (i = 0; i < b->moment_count; i++)
      if (b->moments[i].frame == frame)
         return b->moments + i;
   return NULL;
}

static void back_drop(struct back *b, struct back_moment *m)
{
   free(m->state);
   free(m->picture);
   *m = b->moments[--b->moment_count];
}

static bool back_picture(struct back *b, struct back_moment *m)
{
   unsigned y;
   size_t row = (size_t)b->seen_w * b->pixel;
   if (!b->seen || !(m->picture = (uint8_t*)malloc(row * b->seen_h)))
      return false;
   for (y = 0; y < b->seen_h; y++)
      memcpy(m->picture + y * row, (const uint8_t*)b->seen + y * b->seen_pitch, row);
   m->w     = b->seen_w;
   m->h     = b->seen_h;
   m->shape = b->shape;
   return true;
}

/* The core's picture while it plays again. A core that repeats one gives none. */
static void back_see(struct back *b, const void *data, unsigned w, unsigned h, size_t pitch)
{
   if (!data)
      return;
   b->seen       = data;
   b->seen_w     = w;
   b->seen_h     = h;
   b->seen_pitch = pitch;
}

/* Keep the machine as it is now. A full shelf gives up what is farthest away. */
static struct back_moment *back_keep(struct back *b)
{
   struct back_moment *m, *far = NULL;
   unsigned i;
   if (b->moment_count == b->moment_room)
   {
      for (i = 0; i < b->moment_count; i++)
      {
         uint32_t f = b->moments[i].frame, d = f > b->wanted ? f - b->wanted : b->wanted - f;
         uint32_t e = !far ? 0 : far->frame > b->wanted ? far->frame - b->wanted : b->wanted - far->frame;
         if (!far || d > e)
            far = b->moments + i;
      }
      back_drop(b, far);
   }
   m = b->moments + b->moment_count;
   memset(m, 0, sizeof(*m));
   m->frame  = b->at;
   m->counts = b->presses && back_counts(b, b->press[b->press_at].pad);
   if (!(m->state = (uint8_t*)malloc(b->whole)))
      return NULL;
   if (!back_take(b, m->state))
   {
      free(m->state);
      return NULL;
   }
   b->moment_count++;
   return m;
}

static void back_end(struct back *b)
{
   while (b->moment_count)
      back_drop(b, b->moments);
   free(b->moments);
   free(b->hand);
   free(b->spare);
   free(b->now_state.state);
   free(b->now_state.picture);
   memset(&b->now_state, 0, sizeof(b->now_state));
   b->moments   = NULL;
   b->hand      = b->spare = NULL;
   b->replaying = false;
}

/* Hold play here. The present is the last state of the record from now on, so
 * the way to it can be proven like any other. The caller keeps the core's
 * callbacks away from the screen and the speaker until back_leave or back_go. */
static bool back_open(struct back *b, unsigned pixel, const struct retro_game_geometry *shape)
{
   if (!b->on || b->gap || !b->count)
      return false;
   back_collect(b, true);
   b->pixel       = pixel;
   b->shape       = *shape;
   b->moment_room = BACK_VIEW / (b->whole + 256 * 224 * pixel);
   if (b->moment_room > 64)
      b->moment_room = 64;
   if (b->moment_room < 2 * BACK_EVERY + 4)
      b->moment_room = 2 * BACK_EVERY + 4;
   b->moments         = (struct back_moment*)calloc(b->moment_room, sizeof(*b->moments));
   b->hand            = (uint8_t*)malloc(b->whole);
   b->spare           = (uint8_t*)malloc(b->whole);
   b->now_state.state = (uint8_t*)malloc(b->whole);
   if (!b->moments || !b->hand || !b->spare || !b->now_state.state || !back_take(b, b->now_state.state))
      goto error;
   if (b->states[b->count - 1].frame != b->now)
   {
      if (!back_add(b))
         goto error;
      memcpy(b->raw, b->now_state.state, b->whole);
      back_pack(b);
   }
   b->now_state.frame = b->present = b->wanted = b->now;
   b->base      = BACK_NONE;
   b->toward    = -1;
   b->seen      = NULL;
   b->strange   = false;
   b->replaying = true;
   return true;
error:
   back_end(b);
   return false;
}

/* Another moment, so many seconds from the one that was wanted. */
static void back_step(struct back *b, int seconds)
{
   int64_t frame = (int64_t)b->wanted + (int64_t)seconds * b->second;
   uint32_t near;
   if (!seconds)
      return;
   b->toward = seconds < 0 ? -1 : 1;
   /* Whole seconds before the present, also after a stretch without any. */
   if (frame < b->present)
      frame = b->present - ((b->present - frame + (seconds > 0 ? 0 : b->second - 1)) / b->second) * b->second;
   if (frame < 0)
      frame = 0;
   if (frame >= b->present)
   {
      b->wanted = b->present;
      return;
   }
   near = back_near(b, (uint32_t)frame, b->toward);
   if (near == BACK_NONE && b->toward > 0)
      near = b->present;
   if (near == BACK_NONE || (b->toward < 0 && near >= b->wanted))
      near = back_near(b, 0, 1);         /* the first one there is */
   if (near != BACK_NONE)
      b->wanted = near;
}

static bool back_whole(const struct back_moment *m)
{
   return m && m->proven && (m->picture || m->still);
}

/* The moment that is wanted, when it is there and proven. Without a picture the menu
 * keeps the one it shows. */
static struct back_moment *back_ready(const struct back *b)
{
   struct back_moment *m = back_moment(b, b->wanted);
   return back_whole(m) ? m : NULL;
}

/* Play from the nearest place there is. */
static bool back_begin(struct back *b, uint32_t frame)
{
   uint32_t i = back_stretch(b, frame), base;
   const uint8_t *from;
   struct back_moment *best = NULL;
   unsigned n;
   /* What a run that was given up left behind. */
   for (n = 0; n < b->moment_count; )
      if (back_whole(b->moments + n))
         n++;
      else
         back_drop(b, b->moments + n);
   if (i == BACK_NONE || (base = back_base(b, i)) == BACK_NONE)
      return false;
   for (n = 0; n < b->moment_count; n++)
   {
      struct back_moment *m = b->moments + n;
      if (m->proven && !m->counts && m->frame < frame && m->frame > b->states[base].frame && (!best || m->frame > best->frame))
         best = m;
   }
   if (best)
   {
      from    = best->state;
      b->at   = best->frame;
      b->base = back_at(b, best->frame);
   }
   else
   {
      if (!back_unpack(b, base, b->hand, b->spare))
      {
         /* Never seen. Without it the stretch can't be offered. */
         b->held -= b->states[base].size;
         free(b->states[base].pack);
         b->states[base].pack = NULL;
         return false;
      }
      from    = b->hand;
      b->at   = b->states[base].frame;
      b->base = base;
   }
   b->check    = b->base + 1;
   b->press_at = b->clock_at = 0;
   b->seen     = NULL;
   /* A binary search is not worth it: this runs once for hundreds of frames. */
   while (b->press_at + 1 < b->presses && b->press[b->press_at + 1].frame <= b->at)
      b->press_at++;
   while (b->clock_at + 1 < b->clocks && b->clock[b->clock_at + 1].frame <= b->at)
      b->clock_at++;
   if (!back_put(b, from))
   {
      b->base = BACK_NONE;
      return false;
   }
   b->blank = !best && !back_moment(b, b->at) && back_keep(b);
   return true;
}

/* The state that was reached against the one that was taken. */
static void back_prove(struct back *b)
{
   struct back_state *s = b->states + b->check;
   uint32_t from = s[-1].frame;
   unsigned i;
   bool same, last = b->check + 1 >= b->count || s[1].start;
   back_collect(b, true);               /* the present may still be with the thread */
   same = !b->strange && back_take(b, b->hand) && back_sum(b->hand, b->whole) == s->sum;
   for (i = 0; i < b->moment_count; )
   {
      struct back_moment *m = b->moments + i;
      if (m->frame >= from && m->frame <= s->frame && !m->proven)
      {
         if (!same)
         {
            back_drop(b, m);
            continue;
         }
         m->proven = true;
         /* A picture that hasn't come by now would never come, however often it is
          * played again. At the state itself it can still be the next one. */
         m->still  = !m->picture && (m->frame < s->frame || last);
      }
      i++;
   }
   b->strange = false;
   if (same)
      b->check++;
   else
   {
      s[-1].bad = true;
      b->base   = BACK_NONE;
      if (b->wanted >= from && b->wanted <= s->frame &&
            (b->wanted = back_near(b, b->wanted, -1)) == BACK_NONE)
         b->wanted = b->present;
   }
}

/* Whether the run that is under way comes past this frame. */
static bool back_passes(const struct back *b, uint32_t frame)
{
   const struct back_moment *m = back_moment(b, frame);
   if (b->base == BACK_NONE || (frame < b->at && !m) || frame + 60 * b->second < b->at)
      return false;
   return frame <= b->at || back_base(b, back_stretch(b, frame)) <= b->base;
}

/* Up to ns of work. True: there is more to do. */
static bool back_work(struct back *b, int64_t ns)
{
   int64_t end = back_ns() + ns;
   do
   {
      uint32_t want = b->wanted;
      struct back_moment *m;
      bool grid;
      if (want == b->present || back_ready(b))
      {
         /* It is there. The seconds before it are the likely next ones. */
         uint32_t next = want;
         unsigned n;
         want = BACK_NONE;
         for (n = 0; n < BACK_EVERY && next != BACK_NONE; n++)
         {
            uint32_t before = next;
            if (b->toward > 0 ? next + b->second >= b->present : next < b->second)
               break;
            next = back_near(b, b->toward > 0 ? next + b->second : next - b->second, b->toward);
            if (next == before || next == BACK_NONE)
               break;
            m = back_moment(b, next);
            if (!back_whole(m))
            {
               want = next;
               break;
            }
         }
         if (want == BACK_NONE)
            return false;
      }
      if (!back_passes(b, want) && !back_begin(b, want))
      {
         if (want != b->wanted)
            return false;
         want = back_near(b, want, -1);
         b->wanted = want == BACK_NONE || want == b->wanted ? b->present : want;
         continue;
      }
      if (b->at == b->states[b->check - 1].frame && b->check >= b->count)
      {
         b->base = BACK_NONE;          /* the end of the record */
         continue;
      }
      b->core.run();
      b->at++;
      /* A state has no picture: the next one the core draws is the one to show. */
      if (b->blank && b->seen)
      {
         unsigned n;
         for (n = 0; n < b->moment_count; n++)
            /* One that comes much later is of another moment. */
            if (b->at - b->moments[n].frame > 12)
               b->moments[n].still = !b->moments[n].picture;
            else if (!b->moments[n].picture)
               back_picture(b, b->moments + n);
         b->blank = false;
      }
      grid = b->at == want || b->at == b->wanted ||
         ((b->present - b->at) % b->second == 0 && b->at + 2 * BACK_EVERY * b->second > want);
      if (grid && b->at < b->present && !back_moment(b, b->at) && (m = back_keep(b))
            && !back_picture(b, m))
         b->blank = true;
      if (b->at == b->states[b->check].frame)
      {
         back_prove(b);
         if (b->base != BACK_NONE && (b->check >= b->count || b->states[b->check].start))
            b->base = BACK_NONE;
      }
   } while (back_ns() < end);
   return true;
}

/* Back to where play was held. */
static bool back_leave(struct back *b)
{
   bool ok = !b->replaying || back_put(b, b->now_state.state);
   back_end(b);
   b->read  = 0;
   b->timed = false;
   if (!ok || back_counts(b, b->pad))
      back_break(b);
   return ok;
}

/* The core stands at another moment now, for good. The record goes on from
 * there, behind everything that was played: nothing that was is lost. */
static void back_went(struct back *b)
{
   back_break(b);
   b->now++;   /* two moments, two numbers */
}
#endif
