// SPDX-License-Identifier: GPL-3.0-or-later
/* When RetroArch reads the pad (docs/FRAME_LATENCY.md, "Late reading").
 *
 * With two images the loop waits for each page flip and used to read the pad
 * right after it, a whole refresh before the picture could show. This sleeps
 * first, until the slowest recent frame would still be ready for the next
 * flip. Every time is CLOCK_MONOTONIC in nanoseconds: the page flip events,
 * the GPU fence and the sleep all use that clock.
 *
 * A spare picture ("The queue that shrinks"): a third image lets the loop work
 * one refresh ahead, so that a slow frame isn't seen, and costs that refresh on
 * every press. Here that is the same delay below zero, down to minus one
 * refresh. It grows by the same small steps while the slowest recent frame
 * allows it, and falls back at once after a late picture.
 *
 * bird-pace.patch calls it from the KMS context and the end of the runloop.
 * kernel/rocknix/tests/check-frame-pace.c replays it on a model panel. */
#ifndef BIRD_PACE_H
#define BIRD_PACE_H

#include <stdbool.h>
#include <stdint.h>

#define BIRD_PACE_US 1000LL
/* From "the picture is ready" to the vertical blank: the kernel's worker
 * wakes on the GPU fence and programs the plane. Provisional until B's trial.
 * A commit that comes too late although the frame was on time raises it. */
#define BIRD_PACE_LEAD      (1500 * BIRD_PACE_US)
#define BIRD_PACE_LEAD_STEP (500 * BIRD_PACE_US)
#define BIRD_PACE_LEAD_MAX  (4000 * BIRD_PACE_US)
/* The read moves later by at most this much per frame, 0.5% of it, which
 * sound's rate control (0.5%) can follow. It moves earlier at once. */
#define BIRD_PACE_SLEW      (80 * BIRD_PACE_US)
/* Too little to be worth a timer. */
#define BIRD_PACE_MIN       (500 * BIRD_PACE_US)
/* A flip queued before this much after a refresh could still catch it. */
#define BIRD_PACE_GUARD     (500 * BIRD_PACE_US)
/* Frames seen before the first delay, and the memory for the slowest one:
 * 16 blocks of 64 frames, 17 s at 60 a second. */
#define BIRD_PACE_WARMUP    120
#define BIRD_PACE_FRAMES    64
#define BIRD_PACE_BLOCKS    16
/* After a flip missed because of the delay there is none for a second, so
 * that a busy spell costs one late picture and not a climb of them. Its
 * slowest frame is then remembered for this long, twice as long each time, up
 * to 64 times (34 min). */
#define BIRD_PACE_REST      (1000000LL * BIRD_PACE_US)
#define BIRD_PACE_HOLD      (32000000LL * BIRD_PACE_US)
#define BIRD_PACE_HOLD_MAX  (64 * BIRD_PACE_HOLD)

struct bird_pace
{
   int64_t period;      /* one refresh of the lit mode; 0: no paced display */
   int64_t flip;        /* the last page flip */
   int64_t read;        /* when the frame being made was to be started; 0: none */
   int64_t due;         /* the flip it aims for */
   int64_t delay;       /* from the flip before that one to the read; below 0
                         * the loop is ahead and doesn't wait for its flip */
   int64_t floor;       /* the least delay: 0, or minus a refresh with a spare picture */
   int64_t sent_read, sent_due, sent_delay; /* the same of the picture queued last */
   int64_t before;      /* the flip before the last one */
   int64_t lead;
   int64_t slowest[BIRD_PACE_BLOCKS];
   int64_t held, held_until, hold, rest_until;
   unsigned refreshes;  /* each picture is shown this often; 0: not waiting */
   unsigned block, frames, seen;
   unsigned late;       /* flips missed because of the delay */
   unsigned repeats;    /* runs without a new picture since the last one queued */
   unsigned ahead;      /* pictures queued and not shown yet */
   bool over;           /* the last frame took longer than any queue hides */
   bool sent;           /* a picture queued since the last read */
   bool blind;          /* the kernel gives no GPU finish time: never delay */
};

static inline void bird_pace_start(struct bird_pace *p, int64_t period, unsigned refreshes)
{
   *p = (struct bird_pace){
      .period = period, .refreshes = refreshes,
      .lead = BIRD_PACE_LEAD, .hold = BIRD_PACE_HOLD
   };
}

/* Not in play (menu, pause, fast forward): the frame in flight teaches
 * nothing, and the loop reads at once as it always did. */
static inline void bird_pace_idle(struct bird_pace *p)
{
   p->read  = 0;
   p->delay = p->floor;
}

/* Whether the loop goes on before its picture is shown. */
static inline bool bird_pace_ahead(const struct bird_pace *p)
{
   return p->delay < 0;
}

/* The earliest time to queue a flip, so that the picture before it stays for
 * all its refreshes, those of its repeats included. 0: at once. */
static inline int64_t bird_pace_gate(const struct bird_pace *p)
{
   int64_t shown = (int64_t)p->refreshes * (1 + p->repeats);
   if (!p->period || shown < 2 || !p->flip)
      return 0;
   return p->flip + (shown - 1) * p->period + BIRD_PACE_GUARD;
}

/* The core ran and its picture is still the one before: nothing is drawn or
 * queued, the gate keeps that picture lit instead. Returns when to go on, so
 * that a loop that sound doesn't hold stays at most two pictures ahead. 0: at
 * once. */
static inline int64_t bird_pace_repeat(struct bird_pace *p)
{
   p->repeats++;
   if (!p->period || !p->refreshes || !p->flip || p->repeats < 3)
      return 0;
   return p->flip + (int64_t)(p->repeats - 2) * p->refreshes * p->period;
}

/* How long the slowest frame in memory took, from its read to a finished
 * picture. */
static inline int64_t bird_pace_slowest(const struct bird_pace *p, int64_t now)
{
   int64_t cost = now < p->held_until ? p->held : 0;
   unsigned i;
   for (i = 0; i < BIRD_PACE_BLOCKS; i++)
      if (cost < p->slowest[i])
         cost = p->slowest[i];
   return cost;
}

/* The end of a loop, after the picture was queued. Returns when to go on and
 * read the pad, 0 for at once. least is 0, or -1 with a spare picture. most
 * limits the delay; 0: no delay after the flip, below 0: no limit. */
static inline int64_t bird_pace_read(struct bird_pace *p, int64_t now, int least, int64_t most)
{
   int64_t frame = p->refreshes * p->period, delay, until;
   bool sent     = p->sent;
   p->sent  = false;
   p->floor = least < 0 ? -frame : 0;
   if (p->delay < p->floor)
      p->delay = p->floor;
   /* No picture since the last read (a core that drew nothing), or the game
    * was away: there is no refresh to aim for. */
   if (!frame || !sent || !p->flip || now < p->flip || now - p->flip > (2 + p->ahead) * frame)
   {
      bird_pace_idle(p);
      return 0;
   }
   delay = frame - bird_pace_slowest(p, now) - p->lead;
   if (most >= 0 && delay > most)
      delay = most;
   if (delay > p->delay + BIRD_PACE_SLEW)
      delay = p->delay + BIRD_PACE_SLEW;
   if (now < p->rest_until && delay > 0)
      delay = 0;
   if (p->blind || p->seen < BIRD_PACE_WARMUP || delay < p->floor)
      delay = p->floor;
   p->delay = delay;
   p->due   = p->flip + (p->ahead + 1) * frame;
   until    = p->due - frame + delay;
   /* The start that was planned, not the one that happened: a loop that is
    * behind owes that to the frames before. */
   p->read  = until;
   if ((delay >= 0 && delay < BIRD_PACE_MIN) || until <= now)
   {
      if (!p->ahead && p->floor == 0)
         p->read = now;
      return 0;
   }
   return until;
}

/* A picture was handed to the kernel. */
static inline void bird_pace_sent(struct bird_pace *p)
{
   p->sent       = true;
   p->sent_read  = p->read;
   p->sent_due   = p->due;
   p->sent_delay = p->delay;
   p->read       = 0;
   p->repeats    = 0;
   p->ahead++;
}

/* A page flip event. */
static inline void bird_pace_flip(struct bird_pace *p, int64_t flip)
{
   p->before = p->flip;
   p->flip   = flip;
   p->ahead  = 0;
}

/* The flip of the picture sent last is over. ready is when that picture was
 * finished by the core and the GPU, whichever came last. */
static inline void bird_pace_shown(struct bird_pace *p, int64_t ready)
{
   int64_t frame = p->refreshes * p->period, cost = ready - p->sent_read;
   int64_t due   = p->sent_due, most = frame - p->floor;
   bool alone    = !p->over;
   if (!p->sent_read || !frame)
      return;
   /* The picture before was late, so this one had that much longer. */
   if (due < p->before + frame)
   {
      cost -= p->before + frame - due;
      due   = p->before + frame;
   }
   /* Longer than that is late whatever we do. One such stall says nothing
    * about the frames to come, several do. */
   p->over = p->floor && cost > most;
   if (cost > 0 && !(p->over && alone))
   {
      int64_t kept = cost < most ? cost : most;
      if (++p->frames >= BIRD_PACE_FRAMES)
      {
         p->frames = 0;
         p->block  = (p->block + 1) % BIRD_PACE_BLOCKS;
         p->slowest[p->block] = 0;
      }
      if (p->slowest[p->block] < kept)
         p->slowest[p->block] = kept;
      if (p->seen < BIRD_PACE_WARMUP)
         p->seen++;
      if (p->sent_delay >= p->floor + BIRD_PACE_MIN && p->flip > due + p->period / 2 && cost <= most)
      {
         /* In time without the delay. Either the kernel needed longer than
          * the lead, or the frame was slower than any in memory. */
         if (ready + p->lead <= due)
         {
            if (p->lead < BIRD_PACE_LEAD_MAX)
               p->lead += BIRD_PACE_LEAD_STEP;
         }
         else
         {
            if (p->flip >= p->held_until)
               p->held = 0;
            p->held_until = p->flip + p->hold;
            if (p->hold < BIRD_PACE_HOLD_MAX)
               p->hold *= 2;
            p->rest_until = p->flip + BIRD_PACE_REST;
         }
         p->late++;
      }
      if (p->flip <= p->rest_until && p->held < kept)
         p->held = kept;
   }
   p->sent_read = 0;
}

#endif
