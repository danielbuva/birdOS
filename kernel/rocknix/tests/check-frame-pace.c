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

/* What decides when the loop goes on: RetroArch with two or three images, late
 * reading, and the queue that shrinks without and with late reading. */
enum how { TWO, THREE, LATE, SHRINK, SHRINK_LATE };

/* refreshes: how often each picture is shown. One press every 7.3 ms. The
 * loop, the GPU and the panel overlap, as they do with three images. */
static struct result play(int64_t period, unsigned refreshes, enum how how) {
	static int64_t wait[200000];
	struct bird_pace pace;
	struct result r = {0};
	int64_t frame = refreshes * period, press = 0, last = period, now = last + WAKE;
	int64_t gpu = 0, pending = 0, pending_ready = 0;	/* the picture queued and not shown */
	bool paced = how >= LATE;
	int n = 0;

	bird_pace_start(&pace, period, refreshes);
	bird_pace_flip(&pace, last);
	bird_pace_sent(&pace);
	pace.ahead = 0;
	for (int i = 0; i < FRAMES; i++) {
		const struct frame *f = &trace[i];
		int64_t read = now, until = 0;
		if (paced && (until = bird_pace_read(&pace, now, how >= SHRINK ? -1 : 0, how == SHRINK ? 0 : -1)) != 0) {
			read = until + f->late;
			if (read < now)
				read = now;
		}
		int64_t handed = read + f->cpu;
		gpu = (gpu > handed ? gpu : handed) + f->gpu;
		int64_t done = gpu, queued = handed;
		if (pending) {	/* one flip at a time */
			if (queued < pending + WAKE)
				queued = pending + WAKE;
			bird_pace_flip(&pace, pending);
			bird_pace_shown(&pace, pending_ready);
			pending = 0;
		}
		int64_t gate = bird_pace_gate(&pace);
		if (queued < gate)
			queued = gate;
		/* The refresh that takes it. */
		int64_t ready = done > queued ? done : queued, shown = last + period;
		while (ready + f->commit > shown)
			shown += period;
		if (shown > last + frame && i > 600)
			r.late++;
		if (shown < last + frame)
			r.early++;	/* the picture before it lost a refresh */
		while (press <= read && n < (int)(sizeof(wait) / sizeof(*wait))) {
			if (i > 600)
				wait[n++] = shown - press;
			press += 7300 * US;
		}
		last = shown;
		bird_pace_sent(&pace);
		if (how == THREE || (how >= SHRINK && bird_pace_ahead(&pace))) {
			pending = shown;
			pending_ready = done;
			now = queued;
		} else {
			bird_pace_flip(&pace, shown);
			bird_pace_shown(&pace, done);
			now = shown + WAKE;
		}
	}
	qsort(wait, n, sizeof(*wait), compare);
	r.p50 = wait[n / 2] / 1e6;
	r.p99 = wait[n * 99 / 100] / 1e6;
	r.max = wait[n - 1] / 1e6;
	return r;
}

/* A core that draws every `each` runs and sends no picture for the others,
 * with three images, so that the loop goes on after queueing. Sound holds the
 * loop at most three runs ahead of what has played, if there is sound. Counts
 * how many refreshes each picture stays, 1 to 7, and says how many runs fit
 * into a refresh on average. */
static double repeats(unsigned refreshes, unsigned each, double cpu, double gpu, double jitter,
		bool sound, int count[8]) {
	int64_t period = refreshes > 1 ? HZ120 : HZ60, run = refreshes * period;
	int64_t now = period, shown = period, free = 0, begin = 0;
	struct bird_pace pace;
	bool waiting = false;
	enum { RUNS = 20000, SETTLE = 400 };

	seed = 88172645463325252ULL;
	memset(count, 0, 8 * sizeof(*count));
	bird_pace_start(&pace, period, refreshes);
	bird_pace_flip(&pace, shown);
	for (int i = 0; i < RUNS; i++) {
		if (i == SETTLE)
			begin = now;
		now += (int64_t)((cpu + jitter * rnd()) * MS);
		if (sound && now < period + (i - 3) * run)
			now = period + (i - 3) * run + (int64_t)(jitter * rnd() * MS);
		if (i % each) {
			if (waiting && now >= shown + WAKE) {
				bird_pace_flip(&pace, shown);
				waiting = false;
			}
			int64_t until = bird_pace_repeat(&pace);
			if (until > now)
				now = until + 60 * US;
			continue;
		}
		int64_t ready = (free > now ? free : now) + (int64_t)(gpu * MS);
		free = ready;
		if (waiting) {
			if (now < shown + WAKE)
				now = shown + WAKE;
			bird_pace_flip(&pace, shown);
		}
		int64_t gate = bird_pace_gate(&pace);
		if (now < gate)
			now = gate + 60 * US;
		bird_pace_sent(&pace);
		int64_t next = shown + period;
		while ((ready > now ? ready : now) + COMMIT > next)
			next += period;
		if (i >= SETTLE) {
			int64_t stay = (next - shown) / period;
			count[stay < 7 ? stay : 7]++;
		}
		shown = next;
		waiting = true;
	}
	return (double)(RUNS - SETTLE) * period / (now - begin);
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

/* What a queue of three hides and a queue of two shows. */
static void slow_regular(void) {	/* a 20 ms frame every five seconds */
	middle();
	for (int i = 150; i < FRAMES; i += 300)
		trace[i].cpu = 20 * MS;
}
static void slow_rare(void) {	/* 15 to 28 ms about once a minute */
	middle();
	for (int i = 0; i < FRAMES; i++)
		if (rnd() < 1.0 / 3600)
			trace[i].cpu = (int64_t)((15 + 13 * rnd()) * MS);
}
static void slow_pairs(void) {	/* two frames of 18 ms in a row, each 2 s */
	middle();
	for (int i = 100; i < FRAMES; i += 120)
		trace[i].cpu = trace[i + 1].cpu = 17 * MS;
}
static void slow_scenes(void) {	/* 30 s light, 30 s with a 19 ms frame in 20 */
	middle();
	for (int i = 0; i < FRAMES; i++)
		if (i / 1800 % 2 && i % 20 == 0)
			trace[i].cpu = 18 * MS;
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

/* The queue that shrinks, on all of those and on what a queue of three hides.
 * extra: late flips more than with three images. */
static const struct { const char *name; void (*make)(void); int extra; } queues[] = {
	{ "Light core, 4 to 5 ms a frame", light, 0 },
	{ "Middling core, 8 to 11 ms", middle, 0 },
	{ "Heavy core, 12.5 to 15 ms", heavy, 0 },
	{ "Fills the frame", full, 0 },
	{ "Longer than a frame, CPU and GPU together", over, 0 },
	{ "A 20 ms frame every 5 s", slow_regular, 0 },
	{ "Two frames of 18 ms in a row every 2 s", slow_pairs, 0 },
	{ "A 15 to 28 ms frame about once a minute", slow_rare, 6 },
	{ "30 s light, 30 s with every 20th frame 20 ms", slow_scenes, 4 },
	{ "A 0.7 s busy burst every 30 s", burst, 5 },
	{ "A 60 ms stall every 40 s", stalls, 0 },
	{ "Slowly heavier", creep, 0 },
	{ "1% of timers 1 to 4 ms late", wakeups, 0 },
};

static int failures;
#define CHECK(cond) do { if (!(cond)) { \
	fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
	failures++; } } while (0)

/* A picture queued, and its flip. */
static void next(struct bird_pace *p, int64_t t) {
	bird_pace_sent(p);
	bird_pace_flip(p, t);
}

static void arithmetic(void) {
	struct bird_pace p;
	int64_t t = 1000 * MS;

	/* Nothing before the warmup, then a slow climb to the limit. */
	bird_pace_start(&p, HZ60, 1);
	CHECK(bird_pace_read(&p, t, 0, -1) == 0);	/* no flip yet */
	int64_t before = 0;
	for (int i = 0; i < 1000; i++) {
		next(&p, t);
		CHECK(bird_pace_gate(&p) == 0);
		int64_t until = bird_pace_read(&p, t + WAKE, 0, -1);
		if (i < BIRD_PACE_WARMUP)
			CHECK(until == 0);
		CHECK(p.delay - before <= BIRD_PACE_SLEW);
		CHECK(p.delay + 4 * MS + p.lead <= HZ60);
		before = p.delay;
		t += HZ60;
		int64_t read = p.read;
		next(&p, t);
		bird_pace_shown(&p, read + 4 * MS);
	}
	CHECK(p.delay > HZ60 - 4 * MS - BIRD_PACE_LEAD - US && p.late == 0);
	/* A limit holds at once. */
	next(&p, t);
	CHECK(bird_pace_read(&p, t + WAKE, 0, 5 * MS) == t + 5 * MS);
	/* A core that drew nothing, a menu or a long absence starts again from
	 * no delay. */
	CHECK(bird_pace_read(&p, t + 2 * WAKE, 0, -1) == 0 && p.delay == 0 && p.read == 0);
	next(&p, t);
	CHECK(bird_pace_read(&p, t + 1000 * MS, 0, -1) == 0 && p.read == 0);
	next(&p, t);
	bird_pace_read(&p, t + WAKE, 0, -1);
	CHECK(p.read && p.delay <= BIRD_PACE_SLEW);
	bird_pace_idle(&p);
	unsigned frames = p.frames;
	next(&p, t);
	bird_pace_shown(&p, t + 5 * MS);
	CHECK(p.frames == frames);	/* and learns nothing */
	/* No GPU time from the kernel: never a delay. */
	p.blind = true;
	for (int i = 0; i < 300; i++) {
		next(&p, t);
		CHECK(bird_pace_read(&p, t + WAKE, 0, -1) == 0);
		t += HZ60;
	}
	/* Twice the rate: a flip waits out the picture before it. */
	bird_pace_start(&p, HZ120, 2);
	CHECK(bird_pace_gate(&p) == 0);
	bird_pace_flip(&p, t);
	CHECK(bird_pace_gate(&p) == t + HZ120 + BIRD_PACE_GUARD);
	/* Fast forward and a closed display do nothing. */
	p.refreshes = 0;
	CHECK(bird_pace_gate(&p) == 0 && bird_pace_read(&p, t + WAKE, 0, -1) == 0);
	bird_pace_start(&p, 0, 1);
	bird_pace_flip(&p, t);
	CHECK(bird_pace_gate(&p) == 0 && bird_pace_read(&p, t + WAKE, 0, -1) == 0);
}

/* The spare picture: kept at first, given back in steps, taken again at once. */
static void shrinking(void) {
	struct bird_pace p;
	int64_t t = 1000 * MS, before = -HZ60;
	int steps = 0;
	bool back = false;

	bird_pace_start(&p, HZ60, 1);
	next(&p, t);
	for (int i = 0; i < 600; i++) {
		CHECK(p.ahead == 0);
		int64_t until = bird_pace_read(&p, t + WAKE, -1, 0);
		CHECK(p.delay >= -HZ60 && p.delay <= 0 && p.delay - before <= BIRD_PACE_SLEW);
		CHECK(until == 0 || until == t + p.delay + p.ahead * HZ60);
		if (i < BIRD_PACE_WARMUP)
			CHECK(p.delay == -HZ60 && bird_pace_ahead(&p));
		steps += p.delay > before;
		before = p.delay;
		int64_t read = p.read;
		t += HZ60;
		next(&p, t);
		bird_pace_shown(&p, read + 4 * MS);
	}
	CHECK(p.delay == 0 && !bird_pace_ahead(&p) && steps == (HZ60 + BIRD_PACE_SLEW - 1) / BIRD_PACE_SLEW);
	/* One picture late although a spare one would have hidden it. */
	bird_pace_read(&p, t + WAKE, -1, 0);
	int64_t read = p.read;
	t += 2 * HZ60;
	next(&p, t);
	bird_pace_shown(&p, read + 22 * MS);
	bird_pace_read(&p, t + WAKE, -1, 0);
	CHECK(p.late == 1 && p.delay == HZ60 - 22 * MS - p.lead);
	/* With the spare picture the frame after next is planned from the flip
	 * before the queued one. */
	bird_pace_sent(&p);
	CHECK(p.ahead == 1 && bird_pace_read(&p, t + 2 * WAKE, -1, 0) == t + HZ60 + p.delay && p.due == t + 2 * HZ60);
	/* Back only after its time. */
	for (int i = 0; i < 6000 && !back; i++) {
		int64_t start = p.read;
		t += HZ60;
		next(&p, t);
		bird_pace_shown(&p, start + 4 * MS);
		bird_pace_read(&p, t + WAKE, -1, 0);
		back = p.delay == 0;
		if (back)
			CHECK(i * HZ60 > BIRD_PACE_HOLD && i * HZ60 < BIRD_PACE_HOLD + 6000 * MS);
	}
	CHECK(back);
	/* A stall that no queue hides changes nothing. */
	read = p.read;
	t += 4 * HZ60;
	next(&p, t);
	bird_pace_shown(&p, read + 60 * MS);
	bird_pace_read(&p, t + WAKE, -1, 0);
	CHECK(p.delay == 0);
	/* The menu, pause and fast forward keep the spare picture. */
	bird_pace_idle(&p);
	CHECK(p.delay == -HZ60);
}

static void repeated(void) {
	static const struct { unsigned refreshes, each; double cpu, gpu, jitter; bool sound; } cases[] = {
		{ 1, 2, 5, 28, 0.5, true },	/* Super Mario 64: 30 pictures a second */
		{ 1, 2, 5, 5, 0.5, true },
		{ 1, 2, 3, 28, 6, true },	/* sound wakes the loop unevenly */
		{ 1, 2, 3, 5, 6, true },
		{ 1, 2, 5, 28, 0.5, false },	/* and with nothing but the flips */
		{ 1, 2, 2, 5, 0.5, false },
		{ 1, 3, 5, 28, 0.5, true },
		{ 1, 6, 5, 5, 0.5, true },	/* long runs of repeats */
		{ 1, 6, 2, 5, 0.5, false },
		{ 2, 2, 5, 28, 0.5, true },	/* the panel at 120 Hz */
		{ 2, 2, 5, 5, 6, false },
	};
	for (unsigned c = 0; c < sizeof(cases) / sizeof(*cases); c++) {
		int count[8];
		unsigned stay = cases[c].refreshes * cases[c].each;
		double speed = repeats(cases[c].refreshes, cases[c].each, cases[c].cpu, cases[c].gpu,
				cases[c].jitter, cases[c].sound, count);
		int all = 0;
		for (int i = 0; i < 8; i++)
			all += count[i];
		if (count[stay < 7 ? stay : 7] != all || speed < 0.999 / cases[c].refreshes ||
				speed > 1.001 / cases[c].refreshes)
			fprintf(stderr, "repeats case %u: %.3f runs a refresh, stays 1:%d 2:%d 3:%d 4:%d 5:%d 6:%d more:%d\n",
				c, speed, count[1], count[2], count[3], count[4], count[5], count[6], count[7]);
		CHECK(count[stay < 7 ? stay : 7] == all);
		CHECK(speed > 0.999 / cases[c].refreshes && speed < 1.001 / cases[c].refreshes);
	}
	/* A core that never draws again still runs at its speed, sound or not. */
	struct bird_pace p;
	int64_t t = 1000 * MS, now = t;
	bird_pace_start(&p, HZ60, 1);
	CHECK(bird_pace_repeat(&p) == 0);	/* no flip yet */
	bird_pace_sent(&p);
	bird_pace_flip(&p, t);
	CHECK(bird_pace_gate(&p) == 0);	/* nothing changes without repeats */
	for (int i = 1; i <= 600; i++) {
		int64_t until = bird_pace_repeat(&p);
		if (until > now)
			now = until;
		CHECK(bird_pace_gate(&p) == t + i * HZ60 + BIRD_PACE_GUARD);
	}
	CHECK(now == t + 598 * HZ60);
	bird_pace_sent(&p);
	CHECK(bird_pace_gate(&p) == 0);
}

int main(int argc, char **argv) {
	bool table = argc > 1 && !strcmp(argv[1], "table");

	arithmetic();
	shrinking();
	repeated();
	if (table)
		printf("| Ten minutes of | 60 Hz: median, p99, late flips | Late reading | 120 Hz, each picture twice | Late reading |\n| --- | --- | --- | --- | --- |\n");
	for (unsigned t = 0; t < sizeof(traces) / sizeof(*traces); t++) {
		if (table)
			printf("| %s |", traces[t].name);
		traces[t].make();
		for (int doubled = 0; doubled < 2; doubled++) {
			int64_t period = doubled ? HZ120 : HZ60;
			struct result old = play(period, 1 + doubled, TWO);
			struct result new = play(period, 1 + doubled, LATE);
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
	if (table)
		printf("\n| Ten minutes of | Three images: median, p99, late flips | Two images | The queue that shrinks | With late reading |\n| --- | --- | --- | --- | --- |\n");
	for (unsigned t = 0; t < sizeof(queues) / sizeof(*queues); t++) {
		queues[t].make();
		struct result three = play(HZ60, 1, THREE), two = play(HZ60, 1, TWO);
		struct result shrink = play(HZ60, 1, SHRINK), both = play(HZ60, 1, SHRINK_LATE);
		/* Always well under three images, and never more late than two. */
		CHECK(shrink.p50 <= three.p50 - 9 && shrink.p99 <= three.p99 - 6);
		CHECK(shrink.late <= three.late + queues[t].extra && shrink.late <= two.late);
		CHECK(both.p50 <= shrink.p50 + 0.5 && both.p99 <= shrink.p99 + 1);
		CHECK(both.late <= three.late + 6);
		CHECK(!three.early && !two.early && !shrink.early && !both.early);
		if (table)
			printf("| %s | %.1f, %.1f, %d | %.1f, %.1f, %d | %.1f, %.1f, %d | %.1f, %.1f, %d |\n", queues[t].name,
				three.p50, three.p99, three.late, two.p50, two.p99, two.late,
				shrink.p50, shrink.p99, shrink.late, both.p50, both.p99, both.late);
	}
	if (failures)
		return 1;
	if (!table)
		puts("frame pace: PASS");
	return 0;
}
