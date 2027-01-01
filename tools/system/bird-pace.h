// SPDX-License-Identifier: GPL-3.0-or-later
/* RetroArch on KMS. All times are CLOCK_MONOTONIC in ns.
 *
 * Delay is relative to the flip before the one we want. A third image lets
 * us start up to one game frame before that flip. With two images the
 * earliest start is the flip itself. The run loop may sleep only out of
 * the time left over after allowing for both the picture and the sound.
 *
 * docs/FRAME_LATENCY.md, kernel/rocknix/tests/check-frame-pace.c */
#ifndef BIRD_PACE_H
#define BIRD_PACE_H

#include <stdbool.h>
#include <stdint.h>

#define BIRD_PACE_US 1000LL
/* Time for the worker that programs the plane after the GPU is done. */
#define BIRD_PACE_LEAD (1500 * BIRD_PACE_US)
/* Sound's rate control can make up 0.5% per frame. */
#define BIRD_PACE_SLEW (80 * BIRD_PACE_US)
#define BIRD_PACE_MIN (500 * BIRD_PACE_US)
/* Do not trade a nearly full frame's last margin for a small gain. */
#define BIRD_PACE_GAIN (3000 * BIRD_PACE_US)
/* A flip queued sooner after a refresh could still catch it. */
#define BIRD_PACE_GUARD (500 * BIRD_PACE_US)
#define BIRD_PACE_WARMUP 120

#ifdef BIRD_PACE_FIXED
/* The standard frontend only needs refresh cadence and repeated frames. */
struct bird_pace
{
   int64_t period, flip;
   unsigned refreshes, repeats;
};

static inline void bird_pace_start(struct bird_pace *p, int64_t period, unsigned refreshes)
{
   *p = (struct bird_pace){.period = period, .refreshes = refreshes};
}

static inline void bird_pace_interval(struct bird_pace *p, unsigned refreshes)
{
   if (p->refreshes != refreshes)
      p->repeats = 0;
   p->refreshes = refreshes;
}

static inline void bird_pace_flip(struct bird_pace *p, int64_t flip)
{
   p->flip = flip;
}
#else
struct bird_pace
{
   int64_t period;       /* one refresh of the lit mode */
   int64_t flip, before; /* last two flip times */
   int64_t read, due;    /* planned start and target flip of the next picture */
   int64_t delay, floor; /* earliest delay is zero or minus the usable lead */
   int64_t sent_read, sent_due, sent_delay; /* of the picture queued last */
   int64_t lead;
   int64_t budget;       /* peak work from a control run, zero for observation */
   int64_t peak;         /* peak here, including a late wake or unfinished work */
   unsigned refreshes;   /* how many per picture, zero when not waiting */
   unsigned seen, warm;
   unsigned late;        /* missed targets while delaying */
   unsigned repeats;     /* runs without a picture since the last one queued */
   unsigned ahead;       /* one picture queued but not yet shown, or none */
   bool checked;         /* panel and budget checked once in this mode */
   int64_t wake, sound, sent_wake, sent_sound; /* only used by the recorder */
   bool sent;            /* a picture queued since the last read */
   bool blind;           /* no GPU time */
   bool stopped;         /* lost a deadline or the display changed */
};

/* Optional observer in a test process. */
extern void bird_pace_measure(const struct bird_pace *, int64_t, int64_t) __attribute__((weak));

/* Keep the core within 1% of the display rate. A 50 Hz game on a 60 Hz
 * mode can legitimately show a picture for two refreshes. */
static inline bool bird_pace_matches(const struct bird_pace *p, double fps)
{
   double ratio = (double)p->period * p->refreshes * fps;
   return p->refreshes <= 2 && ratio >= 990000000.0 && ratio <= 1010000000.0;
}

static inline void bird_pace_start(struct bird_pace *p, int64_t period, unsigned refreshes)
{
   *p = (struct bird_pace){
      .period = period, .refreshes = refreshes, .lead = BIRD_PACE_LEAD
   };
}

/* Discard timing across a break, including any measurement in flight.
 * Only the flip handler can retire a queued image. Only a new picture
 * or a change of interval can cancel the refreshes owed to repeats. */
static inline void bird_pace_idle(struct bird_pace *p)
{
   p->read = p->sent_read = 0;
   p->sent = false;
   p->warm = 0;
   p->delay = p->floor;
}

/* At double rate the gate holds a submission until the last refresh of
 * the previous image. Only that refresh can overlap work on the next one. */
static inline int64_t bird_pace_floor(const struct bird_pace *p)
{
   return p->refreshes ? -p->period + (p->refreshes > 1 ? BIRD_PACE_GUARD : 0) : 0;
}

static inline void bird_pace_interval(struct bird_pace *p, unsigned refreshes)
{
   if (p->refreshes != refreshes)
   {
      p->refreshes = refreshes;
      p->repeats = 0;
      /* Remember the spare through a nonblocking interval. */
      if (refreshes && p->floor < 0)
         p->floor = bird_pace_floor(p);
      bird_pace_idle(p);
   }
}

static inline bool bird_pace_ahead(const struct bird_pace *p)
{
   return p->delay < 0 || p->stopped || p->blind;
}

#endif

/* The earliest time to queue a flip so that the picture before it stays
 * for all its refreshes, including those of repeats. */
static inline int64_t bird_pace_gate(const struct bird_pace *p)
{
   int64_t shown = (int64_t)p->refreshes * (1LL + p->repeats);
   if (!p->period || shown < 2 || !p->flip)
      return 0;
   return p->flip + (shown - 1) * p->period + BIRD_PACE_GUARD;
}

/* With no new picture, stay at most two runs ahead even without sound. */
static inline int64_t bird_pace_repeat(struct bird_pace *p)
{
   p->repeats++;
   if (!p->period || !p->refreshes || !p->flip || p->repeats < 3)
      return 0;
   return p->flip + (int64_t)(p->repeats - 2) * p->refreshes * p->period;
}

#ifndef BIRD_PACE_FIXED
/* Called after queueing. least is zero with two images and -1 with a spare.
 * most caps late reading after the flip (negative for no cap). sound is
 * time in the ring left after the next take. Zero means no safe wait.
 * A negative value means the callback already ran short. */
static inline int64_t bird_pace_read(struct bird_pace *p, int64_t now,
      int least, int64_t most, int64_t sound)
{
   int64_t frame = p->refreshes * p->period, delay, until;
   int64_t cost = p->peak > p->budget ? p->peak : p->budget;
   bool sent = p->sent;
   p->sent = false;
   if (p->floor != (least < 0 ? bird_pace_floor(p) : 0))
   {
      p->floor = least < 0 ? bird_pace_floor(p) : 0;
      bird_pace_idle(p);
   }
   if (sound < 0)
   {
      if (p->delay > p->floor)
         p->stopped = true;
      bird_pace_idle(p);
      return 0;
   }
   if (!frame || !sent || !p->flip || p->blind || p->stopped ||
         now < p->flip || now - p->flip > (2 + p->ahead) * frame)
   {
      bird_pace_idle(p);
      return 0;
   }
   delay = frame - cost - p->lead;
   if (delay > 0 && delay < BIRD_PACE_GAIN)
      delay = 0;
   /* A burst of fast forward can follow this picture immediately.
    * If work spills past the previous flip, the first nonblocking
    * draws can stack up behind it. Returning late from video can also
    * delay the next sound write. Leave the observed peak plus a guard
    * before the flip, or before its second refresh at double rate. */
   if (least < 0)
   {
      int64_t latest = p->peak
         ? frame - p->period - p->peak - BIRD_PACE_GUARD : p->floor;
      if (delay > latest)
         delay = latest;
   }
   if (delay - p->floor < BIRD_PACE_GAIN)
      delay = p->floor;
   if (most >= 0 && delay > most)
      delay = most;
   if (delay > p->delay + BIRD_PACE_SLEW)
      delay = p->delay + BIRD_PACE_SLEW;
   if (!p->budget || p->warm < BIRD_PACE_WARMUP || delay < p->floor)
      delay = p->floor;

   p->due = p->flip + (p->ahead + 1) * frame;
   /* Shorten the wait as the sound drains. Reverting to a full spare
    * on every small dip would make the writer race ahead, block on a
    * full ring and mistake that block for a slow core.
    * With no pending flip and less than half a frame in reserve,
    * reading now may still leave too little for the next run. If the
    * work may take longer than the reserve, let the writer use the
    * spare again before the ring runs dry. */
   if (sound <= 0 || (!p->ahead && p->floor < 0 && sound < cost && sound < frame / 2))
   {
      delay = p->floor;
      p->warm = 0;
   }
   else
   {
      int64_t safe = now + (sound > cost ? sound - cost : 0) - (p->due - frame);
      if (delay > safe)
         delay = safe > p->floor ? safe : p->floor;
   }
   until = p->due - frame + delay;
   /* Wait out a pending flip even at zero delay. Otherwise the last
    * early read and the first late one could be two frames apart. */
   p->delay = delay;
   if (until <= now || (!p->ahead && delay < BIRD_PACE_MIN))
   {
      /* On the first run after giving the spare back we cannot have
       * started before the flip we just waited for. */
      p->read = now;
      return 0;
   }
   p->read = until;
   return until;
}

static inline void bird_pace_sent(struct bird_pace *p)
{
   /* A change of geometry can draw twice in one run. The second
    * submission had no pad read of its own. Observe again from here. */
   if (p->sent && p->checked)
      bird_pace_idle(p);
   p->sent = true;
   p->sent_read = p->read;
   p->sent_due = p->due;
   p->sent_delay = p->delay;
   p->sent_wake = p->wake;
   p->sent_sound = p->sound;
   p->read = 0;
   p->repeats = 0;
   p->ahead++;
}

static inline void bird_pace_flip(struct bird_pace *p, int64_t flip)
{
   if (p->flip && flip <= p->flip)
   {
      bird_pace_idle(p);
      p->stopped = true;
   }
   p->before = p->flip;
   p->flip = flip;
   p->ahead = 0;
}

/* The GPU and the core have both finished, and the flip event has arrived.
 * Keep the peak for this mode. A long gap between spikes is no reason to
 * forget one. If even that allowance was too small, end the trial. */
static inline void bird_pace_shown(struct bird_pace *p, int64_t ready)
{
   int64_t frame = p->refreshes * p->period;
   int64_t due = p->sent_due;
   int64_t cost = ready - p->sent_read;
   if (!p->sent_read || !frame)
      return;
   p->sent_read = 0;
   if (cost <= 0 || ready > p->flip + BIRD_PACE_GUARD)
   {
      p->blind = true;
      return;
   }
   if (due < p->before + frame)
      due = p->before + frame;
   /* The initial fill can block the writer before the first two
    * buffers are consumed. Keep the control bound throughout startup. */
   if (p->seen >= 30 && cost > p->peak)
      p->peak = cost;
   p->seen++;
   if (p->warm < BIRD_PACE_WARMUP)
      p->warm++;
   if (p->flip > due + p->period / 2 && p->sent_delay > p->floor)
   {
      p->late++;
      p->stopped = true;
   }
}

#endif
#endif
