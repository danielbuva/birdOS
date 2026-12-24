// SPDX-License-Identifier: GPL-2.0-or-later
// When bird-kiosk commits a frame. Plain arithmetic, so the host tests can
// check it without wlroots.
//
// Committing as soon as the previous page flip ends is steady but slow: a
// buffer a client sends right after that waits for the next flip to end, and
// reaches the panel one refresh after that.
//
// Waiting until LEAD ms before the next predicted refresh shows a buffer that
// arrives by then one refresh sooner. But a client that is sometimes in time
// and sometimes not then alternates between the two, which repeats or drops a
// picture each time. So the kiosk only waits while pictures make the refresh
// it waits for: one that is a refresh late goes back to committing at once,
// and it takes a run of early pictures to try again, longer after each
// failure.
// See docs/FRAME_LATENCY.md.

#ifndef BIRD_KIOSK_PACE_H
#define BIRD_KIOSK_PACE_H

#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>

/* How long before the predicted refresh the commit starts. 0 never waits: the
 * build's setting until a game shows a clear gain (docs/FRAME_LATENCY.md).
 * Trials set 3, which covers the timer's millisecond rounding, waking the
 * kiosk, a GPU composite when the OSD is up and the atomic commit. */
#define KIOSK_COMMIT_LEAD_MS 0
#define KIOSK_COMMIT_LEAD_MAX_MS 15

/* Pictures in a row that must be in time before the kiosk waits for them: at
 * first, and at most after repeated failures. A wait that lasted CLEAN
 * pictures forgets the failures before it. */
#define KIOSK_PACE_FIRST 60
#define KIOSK_PACE_LAST 960
#define KIOSK_PACE_CLEAN 1800

struct kiosk_pace {
	bool waits;		/* commit at the deadline, not after the flip */
	int in_time;		/* pictures in a row that met the deadline */
	int needed;		/* how many it takes to wait again */
	int64_t target_ns;	/* the refresh waited for, 0 when committing at once */
};

static inline int64_t kiosk_pace_ns(const struct timespec *t) {
	return (int64_t)t->tv_sec * 1000000000 + t->tv_nsec;
}

/* Milliseconds to wait before committing, or 0 to commit now. last_present_ns
 * is when the last frame reached the panel and refresh_ns the period after
 * it, both 0 when unknown. A lead of 0 restores the old commit-at-once. */
static inline int kiosk_commit_delay_ms(int64_t now_ns, int64_t last_present_ns,
		int64_t refresh_ns, int lead_ms) {
	if (lead_ms <= 0 || refresh_ns <= 0 || last_present_ns <= 0)
		return 0;
	int64_t until = last_present_ns + refresh_ns - now_ns;
	/* Past the predicted refresh (idle, or a missed one): commit now. */
	if (until <= 0 || until > refresh_ns)
		return 0;
	int64_t delay = until / 1000000 - lead_ms;
	return delay < 1 ? 0 : (int)delay;
}

/* Was the picture for this refresh in time? */
static inline void kiosk_pace_note(struct kiosk_pace *pace, bool in_time) {
	if (in_time) {
		if (pace->in_time < KIOSK_PACE_CLEAN)
			pace->in_time++;
		return;
	}
	if (pace->waits) {
		pace->waits = false;
		pace->needed = pace->in_time >= KIOSK_PACE_CLEAN ?
			KIOSK_PACE_FIRST : pace->needed * 2;
		if (pace->needed > KIOSK_PACE_LAST)
			pace->needed = KIOSK_PACE_LAST;
	}
	pace->in_time = 0;
}

/* After a flip, with a picture just committed: start waiting from the next
 * flip on? If so the caller holds frame-done back until then, once. The
 * client's queue is one picture shorter after that, and none is dropped. */
static inline bool kiosk_pace_start(struct kiosk_pace *pace) {
	if (pace->waits || pace->in_time < pace->needed)
		return false;
	pace->waits = true;
	pace->in_time = 0;
	return true;
}

/* A picture reached the panel at when_ns. One refresh after the one waited
 * for is late: the client, the GPU or the kiosk needed too long. More than
 * that is a stall or a pause, and says nothing about the deadline. */
static inline void kiosk_pace_shown(struct kiosk_pace *pace, int64_t when_ns,
		int64_t refresh_ns) {
	if (!pace->target_ns)
		return;
	int64_t late = when_ns - pace->target_ns;
	pace->target_ns = 0;
	if (late <= refresh_ns / 2)
		kiosk_pace_note(pace, true);
	else if (late <= refresh_ns + refresh_ns / 2)
		kiosk_pace_note(pace, false);
}

/* Lab trials only: BIRD_KIOSK_COMMIT_LEAD_MS. The launch path never sets it.
 * Anything but a whole number from 0 to KIOSK_COMMIT_LEAD_MAX_MS keeps the
 * build default. */
static inline int kiosk_commit_lead_ms(const char *value) {
	if (!value || !*value)
		return KIOSK_COMMIT_LEAD_MS;
	char *end = NULL;
	long lead = strtol(value, &end, 10);
	if (*end || lead < 0 || lead > KIOSK_COMMIT_LEAD_MAX_MS)
		return KIOSK_COMMIT_LEAD_MS;
	return (int)lead;
}

#endif
