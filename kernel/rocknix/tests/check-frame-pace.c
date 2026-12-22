// Host check for tools/system/bird-pace.h: when RetroArch reads the pad.
//
// Replays frame costs, spikes and late wakeups on a model panel, once as
// today (read right after the flip) and once with the pacer, from the same
// random numbers. It asserts what docs/FRAME_LATENCY.md claims: a press never
// waits longer at the median or the 99th percentile, and the only extra late
// flips are the ones a spike nobody had seen before can cause.
// Model times, not device latency.
//
//   check-frame-pace          the assertions
//   check-frame-pace table    the assertions and the table in FRAME_LATENCY.md

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../../../tools/system/bird-pace.h"

#define MS 1000000LL
#define US 1000LL

/* The panel: 26 and 52 MHz over 813 x 533. */
#define HZ60 (1000000LL * 813 * 533 / 26000)
#define HZ120 (1000000LL * 813 * 533 / 52000)

/* The kernel's part of a flip, guesses for the model: the worker programs the
 * plane this long after the picture is finished, and the hardware takes what
 * is programmed at the blank. The event reaches RetroArch a little later. */
#define COMMIT (300 * US)
#define WAKE (80 * US)

static unsigned long long seed;
static double rnd(void) {
	seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
	return (double)(seed >> 11) / 9007199254740992.0;
}

/* One frame: CPU time from the read to the hand-over, GPU time after it, how
 * late a timer wakes and how long the kernel needs. */
struct frame { int64_t cpu, gpu, late, commit; };

enum { FRAMES = 36000 };	/* ten minutes */
static struct frame trace[FRAMES];

struct result { double p50, p99, max; int late, early; };

static int compare(const void *a, const void *b) {
	int64_t x = *(const int64_t *)a, y = *(const int64_t *)b;
	return x < y ? -1 : x > y;
}

/* refreshes: how often each picture is shown. One press every 7.3 ms. */
static struct result play(int64_t period, unsigned refreshes, bool paced, int64_t cap) {
	static int64_t wait[200000];
	struct bird_pace pace;
	struct result r = {0};
	int64_t flip = period, frame = refreshes * period, press = 0;
	int n = 0;

	bird_pace_start(&pace, period, refreshes);
	bird_pace_flip(&pace, flip);
	for (int i = 0; i < FRAMES; i++) {
		const struct frame *f = &trace[i];
		int64_t now = flip + WAKE, read = now, until = 0;
		if (paced && (until = bird_pace_read(&pace, now, cap)) != 0) {
			read = until + f->late;
			if (read < now)
				read = now;
		}
		int64_t handed = read + f->cpu;
		int64_t gate = bird_pace_gate(&pace);
		if (handed < gate)
			handed = gate;
		int64_t ready = read + f->cpu + f->gpu;
		if (ready < handed)
			ready = handed;
		/* The refresh that takes it. */
		int64_t shown = flip + period;
		while (ready + f->commit > shown)
			shown += period;
		int64_t want = flip + frame;
		if (shown > want)
			r.late++;
		if (shown < want)
			r.early++;	/* the picture before it lost a refresh */
		while (press <= read && n < (int)(sizeof(wait) / sizeof(*wait))) {
			if (press > read - 40 * MS && i > 600)
				wait[n++] = shown - press;
			press += 7300 * US;
		}
		flip = shown;
		bird_pace_flip(&pace, flip);
		bird_pace_shown(&pace, ready);
	}
	qsort(wait, n, sizeof(*wait), compare);
	r.p50 = wait[n / 2] / 1e6;
	r.p99 = wait[n * 99 / 100] / 1e6;
	r.max = wait[n - 1] / 1e6;
	return r;
}

/* The traces. Costs are at the lowest clock a mode uses, so generous. */
static void calm(double cpu, double gpu, double spread) {
	seed = 88172645463325252ULL;
	for (int i = 0; i < FRAMES; i++) {
		trace[i].cpu = (int64_t)((cpu + spread * rnd() * rnd()) * MS);
		trace[i].gpu = (int64_t)((gpu + 0.3 * rnd()) * MS);
		trace[i].late = (int64_t)(60 * US + 80 * US * rnd());
		trace[i].commit = COMMIT + (int64_t)(200 * US * rnd());
	}
}
static void light(void) { calm(2.5, 1.5, 1.0); }
static void middle(void) { calm(6.5, 1.8, 2.5); }
static void heavy(void) { calm(10.5, 2.0, 2.5); }
static void full(void) { calm(13.0, 2.0, 1.5); }
static void over(void) { calm(15.0, 2.0, 2.0); }
static void every_other(void) {
	light();
	for (int i = 0; i < FRAMES; i += 2)
		trace[i].cpu += 5 * MS;
}
static void spikes_regular(void) {	/* a slow frame every five seconds */
	light();
	for (int i = 150; i < FRAMES; i += 300)
		trace[i].cpu = 10 * MS;
}
static void spikes_rare(void) {	/* about one a minute, any size that fits */
	light();
	for (int i = 0; i < FRAMES; i++)
		if (rnd() < 1.0 / 3600)
			trace[i].cpu = (int64_t)((5 + 8 * rnd()) * MS);
}
static void spikes_sparse(void) {	/* longer apart than the window */
	light();
	for (int i = 700; i < FRAMES; i += 1500)
		trace[i].cpu = 11 * MS;
}
static void scenes(void) {	/* 20 s light, 20 s heavy */
	light();
	for (int i = 0; i < FRAMES; i++)
		if (i / 1200 % 2)
			trace[i].cpu += 7 * MS;
}
static void creep(void) {	/* slowly heavier over ten minutes */
	light();
	for (int i = 0; i < FRAMES; i++)
		trace[i].cpu += (int64_t)(8.0 * i / FRAMES * MS);
}
static void wakeups(void) {	/* one timer in a hundred is 1 to 4 ms late */
	light();
	for (int i = 0; i < FRAMES; i++)
		if (rnd() < 0.01)
			trace[i].late += (int64_t)((1 + 3 * rnd()) * MS);
}
static void slow_worker(void) {	/* the kernel's part sometimes takes 2.5 ms */
	light();
	for (int i = 0; i < FRAMES; i++)
		if (rnd() < 0.01)
			trace[i].commit = 2500 * US;
}
static void burst(void) {	/* 0.7 s of eight busy processes, each 30 s */
	light();
	for (int i = 0; i < FRAMES; i++)
		if (i % 1800 > 1700 && i % 1800 <= 1742) {
			trace[i].cpu = (int64_t)(trace[i].cpu * (1.5 + 3.5 * rnd()));
			trace[i].late += (int64_t)(4 * rnd() * MS);
		}
}
static void stalls(void) {	/* a 60 ms card read every 40 s */
	light();
	for (int i = 1200; i < FRAMES; i += 2400)
		trace[i].cpu = 60 * MS;
}

/* extra: late flips the pacer may add in the ten minutes. Each is the first
 * meeting with something slower than anything in its memory. */
static const struct { const char *name; void (*make)(void); int extra; double gain; } traces[] = {
	{ "Light core, steady", light, 0, 9 },
	{ "Middling core, steady", middle, 0, 4 },
	{ "Heavy core, steady", heavy, 0, 0 },
	{ "Fills the frame", full, 0, 0 },
	{ "Too slow for 60 Hz", over, 0, 0 },
	{ "Every other frame heavier", every_other, 0, 4 },
	{ "A 10 ms frame every 5 s", spikes_regular, 0, 3 },
	{ "A 5 to 13 ms frame about once a minute", spikes_rare, 6, 5 },
	{ "An 11 ms frame every 25 s", spikes_sparse, 5, 2 },
	{ "20 s light, 20 s heavy, in turn", scenes, 5, 2 },
	{ "Slowly heavier", creep, 0, 5 },
	{ "1% of timers 1 to 4 ms late", wakeups, 0, 6 },
	{ "1% of kernel flips take 2.5 ms", slow_worker, 3, 8 },
	{ "A 0.7 s busy burst every 30 s", burst, 5, 0 },
	{ "A 60 ms stall every 40 s", stalls, 0, 4 },
};

static int failures;
#define CHECK(cond) do { if (!(cond)) { \
	fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
	failures++; } } while (0)

static void arithmetic(void) {
	struct bird_pace p;
	int64_t t = 1000 * MS;

	/* Nothing before the warmup, then a slow climb to the limit. */
	bird_pace_start(&p, HZ60, 1);
	CHECK(bird_pace_read(&p, t, 0) == 0);	/* no flip yet */
	int64_t before = 0;
	for (int i = 0; i < 1000; i++) {
		bird_pace_flip(&p, t);
		CHECK(bird_pace_gate(&p) == 0);
		int64_t until = bird_pace_read(&p, t + WAKE, 0);
		if (i < BIRD_PACE_WARMUP)
			CHECK(until == 0);
		CHECK(p.delay - before <= BIRD_PACE_SLEW);
		CHECK(p.delay + 4 * MS + p.lead <= HZ60);
		before = p.delay;
		t += HZ60;
		bird_pace_flip(&p, t);
		bird_pace_shown(&p, p.read + 4 * MS);
	}
	CHECK(p.delay > HZ60 - 4 * MS - BIRD_PACE_LEAD - US && p.late == 0);
	/* A limit holds at once. */
	bird_pace_flip(&p, t);
	CHECK(bird_pace_read(&p, t + WAKE, 5 * MS) == t + 5 * MS);
	/* A core that drew nothing, a menu or a long absence starts again from
	 * no delay. */
	CHECK(bird_pace_read(&p, t + 2 * WAKE, 0) == 0 && p.delay == 0 && p.read == 0);
	bird_pace_flip(&p, t);
	CHECK(bird_pace_read(&p, t + 1000 * MS, 0) == 0 && p.read == 0);
	bird_pace_flip(&p, t);
	bird_pace_read(&p, t + WAKE, 0);
	CHECK(p.read && p.delay <= BIRD_PACE_SLEW);
	bird_pace_idle(&p);
	unsigned frames = p.frames;
	bird_pace_shown(&p, t + 5 * MS);
	CHECK(p.frames == frames);	/* and learns nothing */
	/* No GPU time from the kernel: never a delay. */
	p.blind = true;
	for (int i = 0; i < 300; i++) {
		bird_pace_flip(&p, t);
		CHECK(bird_pace_read(&p, t + WAKE, 0) == 0);
		t += HZ60;
	}
	/* Twice the rate: a flip waits out the picture before it. */
	bird_pace_start(&p, HZ120, 2);
	CHECK(bird_pace_gate(&p) == 0);
	bird_pace_flip(&p, t);
	CHECK(bird_pace_gate(&p) == t + HZ120 + BIRD_PACE_GUARD);
	/* Fast forward and a closed display do nothing. */
	p.refreshes = 0;
	CHECK(bird_pace_gate(&p) == 0 && bird_pace_read(&p, t + WAKE, 0) == 0);
	bird_pace_start(&p, 0, 1);
	bird_pace_flip(&p, t);
	CHECK(bird_pace_gate(&p) == 0 && bird_pace_read(&p, t + WAKE, 0) == 0);
}

int main(int argc, char **argv) {
	bool table = argc > 1 && !strcmp(argv[1], "table");

	arithmetic();
	if (table)
		printf("| Ten minutes of | 60 Hz: median, p99, late flips | Late reading | 120 Hz, each picture twice | Late reading |\n| --- | --- | --- | --- | --- |\n");
	for (unsigned t = 0; t < sizeof(traces) / sizeof(*traces); t++) {
		if (table)
			printf("| %s |", traces[t].name);
		traces[t].make();
		for (int doubled = 0; doubled < 2; doubled++) {
			int64_t period = doubled ? HZ120 : HZ60;
			struct result old = play(period, 1 + doubled, false, 0);
			struct result new = play(period, 1 + doubled, true, 0);
			/* A press never waits longer, except for the frames
			 * counted below. */
			CHECK(new.p50 <= old.p50 - traces[t].gain);
			CHECK(new.p99 <= old.p99);
			CHECK(new.late <= old.late + traces[t].extra);
			/* No picture is cut short, at either rate. */
			CHECK(!old.early && !new.early);
			if (table)
				printf(" %.1f, %.1f, %d | %.1f, %.1f, %d |", old.p50, old.p99, old.late,
					new.p50, new.p99, new.late);
		}
		if (table)
			printf("\n");
	}
	if (failures)
		return 1;
	if (!table)
		puts("frame pace: PASS");
	return 0;
}
