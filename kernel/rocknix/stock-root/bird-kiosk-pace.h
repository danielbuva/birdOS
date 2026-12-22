// SPDX-License-Identifier: GPL-2.0-or-later
// When bird-kiosk commits a frame. Plain arithmetic, so the host tests can
// check it without wlroots.
//
// The old kiosk committed the scene as soon as the previous page flip ended
// and then told clients to draw. A buffer a client sent right after that
// waited for the next flip to end before anyone committed it, and reached
// the panel one refresh after that: two refreshes from submit to scanout.
//
// Now the flip only sends frame-done. The commit waits until LEAD ms before
// the next predicted refresh, so a buffer that arrives in time is shown at
// that refresh: one refresh sooner. A client that misses the deadline is
// committed as soon as its buffer arrives, so slow clients are no worse off.
// See docs/FRAME_LATENCY.md.

#ifndef BIRD_KIOSK_PACE_H
#define BIRD_KIOSK_PACE_H

#include <stdint.h>
#include <stdlib.h>
#include <time.h>

/* How long before the predicted refresh the commit starts. It covers the
 * timer's millisecond rounding, waking the kiosk, a GPU composite when the
 * OSD is up and the atomic commit. Provisional until measured on a unit. */
#define KIOSK_COMMIT_LEAD_MS 3
#define KIOSK_COMMIT_LEAD_MAX_MS 15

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
