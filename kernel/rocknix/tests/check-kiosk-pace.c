// Host check for bird-kiosk-pace.h: when the kiosk commits a frame.
//
// Besides the arithmetic it replays the two commit policies on a model panel
// and asserts the claim in docs/FRAME_LATENCY.md: a client buffer that is
// ready before the deadline reaches the panel one refresh sooner, and no
// buffer reaches it later than under the old commit-at-once kiosk.
// Model times, not device latency.

#include <stdio.h>
#include <stdlib.h>

#include "../stock-root/bird-kiosk-pace.h"

static int failures;

#define CHECK(cond) do { if (!(cond)) { \
	fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
	failures++; } } while (0)

#define MS 1000000LL

/* The panel's 60 Hz mode: 26 MHz over 813 x 533. */
static const int64_t period = 1000000000LL * 813 * 533 / 26000000;
/* Frame event after the flip, and the latest commit the hardware still
 * takes for the coming refresh. The first is a guess. On B a picture handed
 * over 1.6 ms before the refresh sometimes made it and sometimes not. */
static const int64_t wake = MS / 3, latch = 3 * MS / 2;

/* The refresh (index) at which a buffer submitted `submit` ns after refresh
 * 0 reaches the panel. The frame event for refresh 0 sent frame-done. */
static int shown_old(int64_t submit) {
	/* Commit at once after each flip, so the buffer waits for the next one. */
	int64_t frame = wake;
	while (frame < submit)
		frame += period;
	return (int)(frame / period) + 1;
}

static int shown_new(int64_t submit, int lead) {
	int delay = kiosk_commit_delay_ms(wake, 0 + 1, period, lead);
	/* last_present_ns 1 stands for refresh 0; the offset is below 1 ms. */
	int64_t commit = wake + delay * MS;
	if (delay > 0 && submit <= commit)
		return 1;
	/* Missed: the buffer's own commit schedules a frame at once. */
	int64_t vblank = period;
	while (submit > vblank - latch)
		vblank += period;
	return (int)(vblank / period);
}

/* A whole session on the model panel, through the same functions the kiosk
 * calls. The client draws for work ns after each frame-done, plus up to
 * jitter now and then, and hands over. Mode 0 commits at once, 1 always
 * waits, 2 is the kiosk. */
struct run { int repeats, drops, shown; int64_t delay; };

static uint32_t seed;
static uint32_t roll(void) {
	seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
	return seed;
}

static int64_t draw(int64_t from, int64_t work, int64_t jitter, int odds) {
	return from + MS / 10 + work +
		(roll() % 1000 < (uint32_t)odds ? jitter : 0);
}

static struct run play(int mode, int64_t work, int64_t jitter, int odds,
		int refreshes) {
	struct run run = {0};
	struct kiosk_pace pace = {.needed = KIOSK_PACE_FIRST};
	int64_t queued = 0;	/* handed over, not committed: when */
	int64_t arrives = 0;	/* the buffer being drawn: when it is handed over */
	int64_t flying = 0;	/* committed: when it was handed over */
	int lands = 0;		/* and the refresh that shows it */
	seed = 12345;
	for (int i = 1; i <= refreshes; i++) {
		int64_t start = i * period, now = start + wake, end = start + period;
		if (arrives && arrives <= now) {
			run.drops += queued != 0;
			queued = arrives;
			arrives = 0;
		}
		if (i > 20 && !(flying && lands == i))
			run.repeats++;
		/* No flip has ended, so the kiosk hears nothing. */
		if (flying && lands != i)
			continue;
		if (flying) {
			if (mode == 2)
				kiosk_pace_shown(&pace, start, period);
			run.shown++;
			run.delay += start - flying;
			flying = 0;
		}
		bool waits = mode == 1 || (mode == 2 && pace.waits);
		int64_t deadline = now +
			kiosk_commit_delay_ms(now, start, period, 3) * MS;
		if (!waits && queued) {
			flying = queued;
			lands = i + 1;
			queued = 0;
			if (mode == 2 && kiosk_pace_start(&pace))
				continue;
		}
		if (!arrives)
			arrives = draw(now, work, jitter, odds);
		if (arrives <= deadline) {
			run.drops += queued != 0;
			queued = arrives;
			arrives = 0;
		}
		if (mode == 2 && waits)
			pace.target_ns = end;
		else if (mode == 2)
			kiosk_pace_note(&pace, queued != 0);
		if (waits && queued) {
			flying = queued;
			lands = i + 1;
			queued = 0;
		}
		/* Late, and nothing in flight: committed when it arrives, and the
		 * client draws on. */
		if (!flying && arrives && arrives <= end) {
			flying = arrives;
			lands = i + (arrives <= end - latch ? 1 : 2);
			arrives = draw(arrives, work, jitter, odds);
		}
	}
	return run;
}

static void check_sessions(void) {
	const int length = 60 * 60;
	/* A steady client: one refresh sooner, nothing repeated or dropped. */
	for (int64_t work = 0; work <= 12 * MS; work += 3 * MS) {
		struct run old = play(0, work, 0, 0, length);
		struct run now = play(2, work, 0, 0, length);
		CHECK(old.repeats == 0 && old.drops == 0);
		CHECK(now.repeats == 0 && now.drops == 0);
		CHECK(old.delay / old.shown - now.delay / now.shown > 15 * MS);
	}
	/* A client that always needs longer keeps the steady timing. */
	struct run old = play(0, 14 * MS, 0, 0, length);
	struct run now = play(2, 14 * MS, 0, 0, length);
	CHECK(now.repeats == old.repeats && now.drops == old.drops);
	CHECK(now.delay == old.delay);
	/* One picture in fifty is late, but not for the steady timing: a fixed
	 * wait repeats every one of them. The kiosk gives up and tries ever less
	 * often. */
	old = play(0, 12 * MS, 7 * MS / 2, 20, length);
	struct run fixed = play(1, 12 * MS, 7 * MS / 2, 20, length);
	now = play(2, 12 * MS, 7 * MS / 2, 20, length);
	printf("late 1 in 50, one minute, repeats and drops: "
		"at once %d %d, always waiting %d %d, kiosk %d %d\n", old.repeats,
		old.drops, fixed.repeats, fixed.drops, now.repeats, now.drops);
	CHECK(old.repeats + old.drops == 0);
	CHECK(fixed.repeats + fixed.drops > 40);
	CHECK(now.repeats + now.drops <= 8);
}

int main(void) {
	CHECK(period > 16666 * 1000 && period < 16667 * 1000);

	/* Arithmetic. */
	CHECK(kiosk_commit_delay_ms(MS, 1, period, 0) == 0);
	CHECK(kiosk_commit_delay_ms(MS, 0, period, 3) == 0);
	CHECK(kiosk_commit_delay_ms(MS, 1, 0, 3) == 0);
	CHECK(kiosk_commit_delay_ms(wake, 0 + 1, period, 3) == 13);
	CHECK(kiosk_commit_delay_ms(14 * MS, 1, period, 3) == 0);
	CHECK(kiosk_commit_delay_ms(17 * MS, 1, period, 3) == 0);
	CHECK(kiosk_commit_delay_ms(100 * MS, 99 * MS + 1, period, 3) == 12);
	/* A presentation time ahead of now is not trusted. */
	CHECK(kiosk_commit_delay_ms(MS, 2 * MS, period, 3) == 0);
	CHECK(kiosk_commit_delay_ms(wake, 1, period, 15) == 1);

	CHECK(kiosk_commit_lead_ms(NULL) == KIOSK_COMMIT_LEAD_MS);
	CHECK(kiosk_commit_lead_ms("") == KIOSK_COMMIT_LEAD_MS);
	CHECK(kiosk_commit_lead_ms("0") == 0);
	CHECK(kiosk_commit_lead_ms("5") == 5);
	CHECK(kiosk_commit_lead_ms("15") == 15);
	CHECK(kiosk_commit_lead_ms("16") == KIOSK_COMMIT_LEAD_MS);
	CHECK(kiosk_commit_lead_ms("-1") == KIOSK_COMMIT_LEAD_MS);
	CHECK(kiosk_commit_lead_ms("4x") == KIOSK_COMMIT_LEAD_MS);
	CHECK(kiosk_commit_lead_ms("x") == KIOSK_COMMIT_LEAD_MS);

	/* Policy on the model panel, every 0.1 ms over two refreshes. */
	int sooner = 0;
	for (int lead = 1; lead <= KIOSK_COMMIT_LEAD_MAX_MS; lead++) {
		for (int64_t submit = wake + MS / 10; submit < 2 * period;
				submit += MS / 10) {
			int before = shown_old(submit), after = shown_new(submit, lead);
			CHECK(after <= before);
			int64_t deadline = wake + kiosk_commit_delay_ms(wake, 1,
				period, lead) * MS;
			if (submit <= deadline) {
				CHECK(after == before - 1);
				sooner++;
			}
		}
	}
	CHECK(sooner > 0);
	/* When to wait. */
	struct kiosk_pace pace = {.needed = KIOSK_PACE_FIRST};
	for (int i = 0; i < KIOSK_PACE_FIRST; i++) {
		CHECK(!kiosk_pace_start(&pace));
		kiosk_pace_note(&pace, true);
	}
	CHECK(kiosk_pace_start(&pace) && pace.waits && !kiosk_pace_start(&pace));
	kiosk_pace_note(&pace, false);
	CHECK(!pace.waits && pace.needed == 2 * KIOSK_PACE_FIRST);
	/* While it commits at once a late picture only restarts the count. */
	kiosk_pace_note(&pace, true);
	kiosk_pace_note(&pace, false);
	CHECK(pace.in_time == 0 && pace.needed == 2 * KIOSK_PACE_FIRST);
	for (int i = 0; i < 10; i++) {
		pace.waits = true;
		kiosk_pace_note(&pace, false);
	}
	CHECK(pace.needed == KIOSK_PACE_LAST);
	pace.waits = true;
	pace.in_time = KIOSK_PACE_CLEAN;
	kiosk_pace_note(&pace, false);
	CHECK(pace.needed == KIOSK_PACE_FIRST);
	/* On the panel in time, not waited for, stalled, one refresh late. */
	pace.waits = true;
	pace.target_ns = 10 * period;
	kiosk_pace_shown(&pace, 10 * period + MS / 10, period);
	CHECK(pace.waits && !pace.target_ns && pace.in_time == 1);
	kiosk_pace_shown(&pace, 12 * period, period);
	CHECK(pace.waits && pace.in_time == 1);
	pace.target_ns = 13 * period;
	kiosk_pace_shown(&pace, 16 * period, period);
	CHECK(pace.waits && pace.in_time == 1);
	pace.target_ns = 17 * period;
	kiosk_pace_shown(&pace, 18 * period, period);
	CHECK(!pace.waits);
	check_sessions();

	/* With the trial's lead a client has at least 12 ms after frame-done. The
	 * build itself does not wait. */
	CHECK(kiosk_commit_delay_ms(wake, 1, period, 3) >= 12);
	CHECK(kiosk_commit_delay_ms(wake, 1, period, KIOSK_COMMIT_LEAD_MS) == 0);

	if (failures)
		return 1;
	printf("kiosk pace: PASS (%d sooner cases)\n", sooner);
	return 0;
}
