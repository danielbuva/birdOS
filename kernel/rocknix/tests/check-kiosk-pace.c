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
 * takes for the coming refresh. Both are guesses for the model. */
static const int64_t wake = MS / 3, latch = MS / 2;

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
	/* With the default lead a client has at least 12 ms after frame-done. */
	CHECK(kiosk_commit_delay_ms(wake, 1, period, KIOSK_COMMIT_LEAD_MS) >= 12);

	if (failures)
		return 1;
	printf("kiosk pace: PASS (%d sooner cases)\n", sooner);
	return 0;
}
