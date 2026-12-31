/* SPDX-License-Identifier: GPL-3.0-or-later
 * A model of the KMS swap loop and a sound ring. Time is in ns. The same
 * sequence drives every policy. The controller sees only finished pictures,
 * the sound already queued and transitions announced by the run loop. */
#ifndef BIRD_PRESS_REPLAY_H
#define BIRD_PRESS_REPLAY_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../system/bird-pace.h"

#define MS 1000000LL
#define US 1000LL
#define HZ60 (1000000LL * 813 * 533 / 26000)
#define HZ120 (1000000LL * 813 * 533 / 52000)
#define COMMIT (300 * US)
#define WAKE (80 * US)

enum how { TWO, THREE, LATE, SHRINK, SHRINK_LATE };
enum event {
	DUP = 1,          /* intentional repeat, no new buffer */
	BREAK = 2,        /* menu, state command, slow motion or rewind */
	FAST = 4,         /* nonblocking swaps */
	DISPLAY = 8,      /* another display may be lit */
	FENCE = 16,       /* no valid finish time */
	QUIET = 32,       /* no samples by the end of this run */
	RESTORE = 64,     /* restart using the chosen initial fill */
	AFTER = 128,      /* the core sends audio after the video callback */
};

struct frame {
	int64_t cpu, gpu, late, commit;
	unsigned event;
};

struct result {
	double p50, p99, max;
	int late, early, held, drops, gaps, sleeps, stopped;
	int64_t dry, peak;
	int first_picture, first_sound;
};

/* Check after each run, even on a repeat, fast forward or a drop.
 * A later recovery must not hide a loss. The two controls have distinct
 * queue depths. Each trial uses exactly the same runs as its control. */
struct counts {
	int late, early, held, drops, gaps;
	int64_t dry;
};

static void checkpoint(struct counts *control, enum how how, int run, struct result *r)
{
	if (!control || !run)
		return;
	struct counts *b = control + run - 1;
	if (how == TWO || how == THREE) {
		*b = (struct counts){r->late, r->early, r->held, r->drops, r->gaps, r->dry};
		return;
	}
	if (!r->first_picture && (r->late > b->late || r->early > b->early ||
			r->held > b->held || r->drops > b->drops))
		r->first_picture = run;
	if (!r->first_sound && (r->gaps > b->gaps || r->dry > b->dry))
		r->first_sound = run;
}

static int compare(const void *a, const void *b)
{
	int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
	return x < y ? -1 : x > y;
}

/* Model a 48 kHz stream with the ring sizes in pwire_sizes().
 * The callback can run immediately after the available time was read.
 * Count each short pull and the time missing in it, even during warmup. */
#define TAKE (512LL * 1000000000 / 48000)
#define HALF (32 * MS)
struct stream { int64_t buffered, next, take, half, room; };

static int64_t take_ns(int ms)
{
	int samples = ms == 64 ? 512 : ms == 48 ? 256 : 128;
	return samples * 1000000000LL / 48000;
}

static struct stream start_audio(int ms, int64_t first, bool cold)
{
	int64_t half = ms * MS / 2;
	int64_t request = half - 1000000000LL / 60;
	if (request < 128 * 1000000000LL / 48000)
		request = 128 * 1000000000LL / 48000;
	int64_t room = ms < 64 ? half + 20 * MS + request : ms * MS;
	/* pwire_open primes the ring only if it has extra space above
	 * the rate control size. The 64 ms stream starts empty. */
	int64_t fill = cold && room == 2 * half ? 0 : half;
	return (struct stream){fill, first, take_ns(ms), half, room};
}

static void consume(struct stream *s, int64_t now, struct result *r)
{
	while (s->next <= now) {
		if (s->buffered < s->take) {
			r->gaps++;
			r->dry += s->take - s->buffered;
			s->buffered = 0;
		} else
			s->buffered -= s->take;
		s->next += s->take;
	}
}

static int64_t produce(struct stream *s, int64_t now, int64_t frame, struct result *r)
{
	consume(s, now, r);
	/* The proportional correction in audio_driver_compute_rate_adjust,
	 * here once per run, at equal input and output rates. */
	int64_t amount = frame + frame * (s->half - s->buffered) / s->half / 200;
	while (s->buffered + amount > s->room) {
		now = s->next;
		consume(s, now, r);
	}
	s->buffered += amount;
	return now;
}

/* A press every 7.3 ms. Each is paired to the first new picture whose read
 * follows it. A repeated picture cannot answer one. Lost refreshes count
 * individually as well as by the number of late pictures. */
static struct result replay_audio(const struct frame *trace, int frames, int64_t period,
		unsigned refreshes, enum how how, int64_t budget, int latency, int64_t phase,
		struct counts *control, bool cold)
{
	struct bird_pace pace;
	struct result r = {0};
	int64_t frame = refreshes * period, last = period, now = last + WAKE, press = now;
	int64_t gpu = 0, pending = 0, pending_ready = 0;
	int64_t *wait = NULL;
	size_t n = 0, room = 0;
	struct stream audio = start_audio(latency, now + phase, cold);
	bool paced = how >= LATE, spare = how >= SHRINK;
	bool fast = false;
	int gaps = 0;

	bird_pace_start(&pace, period, refreshes);
	pace.floor = pace.delay = spare ? bird_pace_floor(&pace) : 0;
	pace.budget = budget;
	bird_pace_sent(&pace);
	bird_pace_flip(&pace, last);
	for (int i = 0; i < frames; i++) {
		checkpoint(control, how, i, &r);
		const struct frame *f = &trace[i];
		bool nonblock = (f->event & FAST) != 0;
		if (nonblock != fast) {
			bird_pace_interval(&pace, nonblock ? 0 : refreshes);
			if (!nonblock) {
				audio = start_audio(latency, now + phase, cold);
				press = now;
			}
			fast = nonblock;
		}
		if (f->event & RESTORE)
			audio = start_audio(latency, now + phase, cold);
		if (!fast)
			consume(&audio, now, &r);
		if (f->event & DISPLAY)
			pace.stopped = true;
		int64_t read = now;
		if (fast || (f->event & BREAK))
			bird_pace_idle(&pace);
		else if (paced) {
			int64_t sound = r.gaps > gaps ? -1 : audio.buffered - audio.take;
			if (sound < 0 && r.gaps == gaps)
				sound = 0;
			gaps = r.gaps;
			int64_t until = bird_pace_read(&pace, now, spare ? -1 : 0,
					how == SHRINK ? 0 : -1, sound);
			if (until) {
				read = until + f->late;
				r.sleeps++;
			}
		}
		int64_t handed = read + f->cpu;
		bool writes = !fast && !(f->event & QUIET);
		bool after = (f->event & AFTER) && !(f->event & DUP);
		if (writes && !after)
			handed = produce(&audio, handed, frame, &r);
		if (f->event & DUP) {
			now = handed;
			if (pending && pending + WAKE <= now) {
				bird_pace_flip(&pace, pending);
				bird_pace_shown(&pace, pending_ready);
				pending = 0;
			}
			if (!fast) {
				int64_t until = bird_pace_repeat(&pace);
				if (until > now)
					now = until + f->late;
			}
			continue;
		}
		gpu = (gpu > handed ? gpu : handed) + f->gpu;
		int64_t queued = handed;
		if (pending) {
			if (fast && queued < pending + WAKE) {
				r.drops++;
				now = queued;
				continue;
			}
			if (queued < pending + WAKE)
				queued = pending + WAKE;
			bird_pace_flip(&pace, pending);
			bird_pace_shown(&pace, pending_ready);
			pending = 0;
		}
		int64_t gate = bird_pace_gate(&pace);
		if (queued < gate)
			queued = gate + f->late;
		int64_t ready = (gpu > queued ? gpu : queued) + f->commit;
		int64_t shown = last + period;
		if (ready > shown)
			shown += ((ready - shown + period - 1) / period) * period;
		int64_t due = last + frame * (1LL + pace.repeats);
		if (!fast) {
			if (shown > due) {
				r.late++;
				r.held += (int)((shown - due) / period);
			}
			if (shown < due)
				r.early++;
			while (press <= read) {
				if (n == room) {
					room = room ? room * 2 : 1024;
					int64_t *more = realloc(wait, room * sizeof(*wait));
					if (!more)
						abort();
					wait = more;
				}
				wait[n++] = shown - press;
				press += 7300 * US;
			}
		}
		last = shown;
		if (f->event & FENCE)
			pace.blind = true;
		bird_pace_sent(&pace);
		if (how == THREE || spare) {
			pending = shown;
			pending_ready = gpu;
			now = queued;
		} else {
			bird_pace_flip(&pace, shown);
			bird_pace_shown(&pace, gpu);
			now = shown + WAKE;
		}
		if (writes && after)
			now = produce(&audio, now, frame, &r);
	}
	if (pending) {
		bird_pace_flip(&pace, pending);
		bird_pace_shown(&pace, pending_ready);
	}
	if (!fast)
		consume(&audio, last, &r);
	checkpoint(control, how, frames, &r);
	if (n) {
		qsort(wait, n, sizeof(*wait), compare);
		r.p50 = wait[n / 2] / 1e6;
		r.p99 = wait[n * 99 / 100] / 1e6;
		r.max = wait[n - 1] / 1e6;
	}
	free(wait);
	r.stopped = pace.stopped || pace.blind;
	r.peak = pace.peak;
	return r;
}
static inline struct result replay(const struct frame *trace, int frames, int64_t period,
		unsigned refreshes, enum how how, int64_t budget, int64_t phase)
{
	return replay_audio(trace, frames, period, refreshes, how, budget, 64, phase, NULL, false);
}
#endif
