// SPDX-License-Identifier: GPL-3.0-or-later
// Host check for tools/system/bird-pace.h: when RetroArch reads the pad.
//
// Without arguments check steady timing. "table" prints those times,
// "cold" opens a 64 ms stream empty, "stress" tries every sound phase.
#include "../../../tools/a53/press/replay.h"

static unsigned long long seed;
static double rnd(void) {
	seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
	return (double)(seed >> 11) / 9007199254740992.0;
}

enum { FRAMES = 36000 };
static struct frame trace[FRAMES];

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
		trace[i].event = 0;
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

/* Bounds in ms for work including wakeup error, decided before the run.
 * A control that needs more than two frames cannot spare any time. */
static const struct { const char *name; void (*make)(void); double cost; } traces[] = {
	{ "Light", light, 5.5 },
	{ "Middle", middle, 11.5 },
	{ "Heavy", heavy, 15.5 },
	{ "Full", full, 17 },
	{ "CPU plus GPU over a frame", over, 19.5 },
	{ "Alternate", every_other, 10.5 },
	{ "Regular spike", spikes_regular, 12 },
	{ "Rare spike", spikes_rare, 15 },
	{ "Sparse spike", spikes_sparse, 13 },
	{ "New scene", scenes, 12.5 },
	{ "Thermal ramp", creep, 13.5 },
	{ "Late timers", wakeups, 9.5 },
	{ "Late worker", slow_worker, 7 },
	{ "Busy burst", burst, 26 },
	{ "Card stall", stalls, 62 },
	{ "Regular slow", slow_regular, 22.5 },
	{ "Two slow in a row", slow_pairs, 20.5 },
	{ "Rare slow", slow_rare, 30.5 },
	{ "Slow scene", slow_scenes, 20.5 },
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
	bird_pace_start(&p, HZ60, 1);
	CHECK(!bird_pace_read(&p, t, 0, -1, HALF));
	CHECK(bird_pace_matches(&p, 60) && !bird_pace_matches(&p, 50));
	CHECK(!bird_pace_matches(&p, 0));
	int64_t before = 0;
	for (int i = 0; i < 1000; i++) {
		if (i == 250)
			p.budget = 4 * MS;
		next(&p, t);
		int64_t until = bird_pace_read(&p, t + WAKE, 0, -1, HALF);
		if (i < 250)
			CHECK(!until);
		CHECK(p.delay - before <= BIRD_PACE_SLEW);
		CHECK(p.delay + 4 * MS + p.lead <= HZ60);
		before = p.delay;
		t += HZ60;
		int64_t read = p.read;
		next(&p, t);
		bird_pace_shown(&p, read + 4 * MS);
		/* No new event before the next read. */
		t += HZ60;
	}
	CHECK(p.delay == HZ60 - 4 * MS - BIRD_PACE_LEAD && !p.late);
	next(&p, t);
	CHECK(bird_pace_read(&p, t + WAKE, 0, 5 * MS, HALF) == t + 5 * MS);
	CHECK(!bird_pace_read(&p, t + 2 * WAKE, 0, -1, HALF) && !p.delay && !p.read);
	t += HZ60;
	next(&p, t);
	CHECK(!bird_pace_read(&p, t + 1000 * MS, 0, -1, HALF) && !p.read);
	bird_pace_read(&p, t + WAKE, 0, -1, HALF);
	bird_pace_sent(&p);
	bird_pace_idle(&p);
	CHECK(!p.sent && !p.sent_read && !p.warm);
	CHECK(p.ahead == 1);
	bird_pace_flip(&p, t + HZ60);
	p.checked = true;
	p.delay = 4 * MS;
	p.warm = 120;
	bird_pace_sent(&p);
	bird_pace_flip(&p, t + HZ60 * 2);
	bird_pace_sent(&p);
	CHECK(!p.delay && !p.warm && !p.sent_read);
	bird_pace_flip(&p, t + HZ60 * 3);
	CHECK(!p.ahead);
	bird_pace_start(&p, HZ120, 2);
	bird_pace_flip(&p, t);
	CHECK(bird_pace_matches(&p, 59.94));
	CHECK(bird_pace_gate(&p) == t + HZ120 + BIRD_PACE_GUARD);
	bird_pace_repeat(&p);
	bird_pace_idle(&p);
	CHECK(p.repeats == 1);
	bird_pace_interval(&p, 0);
	CHECK(!p.repeats && !bird_pace_gate(&p));
	bird_pace_interval(&p, 2);
	CHECK(!bird_pace_read(&p, t, 0, -1, HALF));
	bird_pace_flip(&p, t - 1);
	CHECK(p.stopped);
}

static void shrinking(void) {
	struct bird_pace p;
	int64_t t = 1000 * MS;
	bird_pace_start(&p, HZ60, 1);
	p.budget = 4 * MS;
	p.floor = p.delay = -HZ60;
	next(&p, t);
	CHECK(!bird_pace_read(&p, t + WAKE, -1, 0, HALF));
	CHECK(p.read == t + WAKE && p.delay == -HZ60);
	p.warm = BIRD_PACE_WARMUP;
	p.peak = 4 * MS;
	p.delay = 0;
	bird_pace_sent(&p);
	/* At one refresh per picture, leave time for all observed work. */
	CHECK(bird_pace_read(&p, t + 4 * MS, -1, -1, HALF) == t + HZ60 - 4 * MS - BIRD_PACE_GUARD);
	CHECK(bird_pace_ahead(&p) && p.due == t + 2 * HZ60);
	/* At double rate the final refresh of the old picture is still
	 * to come. Exactly at zero, do not read a whole frame early. */
	bird_pace_start(&p, HZ120, 2);
	p.budget = p.peak = 4 * MS;
	p.floor = bird_pace_floor(&p);
	p.delay = -BIRD_PACE_SLEW;
	p.warm = BIRD_PACE_WARMUP;
	bird_pace_flip(&p, t);
	bird_pace_sent(&p);
	CHECK(bird_pace_read(&p, t + 4 * MS, -1, 0, HALF) == t + 2 * HZ120);
	CHECK(!bird_pace_ahead(&p) && p.due == t + 4 * HZ120);
	bird_pace_flip(&p, t + 2 * HZ120);
	bird_pace_shown(&p, t + 4 * MS);
	t += 4 * HZ120;
	next(&p, t);
	bird_pace_shown(&p, t - 2 * HZ120 + 4 * MS);
	/* A missed write can leave a few ms in the ring. There is no
	 * sleep left to cancel. Give the writer back a whole run. */
	p.budget = 10 * MS;
	CHECK(!bird_pace_read(&p, t + WAKE, -1, 0, 9 * MS));
	CHECK(!bird_pace_ahead(&p) && p.warm);
	t += HZ60;
	next(&p, t);
	CHECK(!bird_pace_read(&p, t + WAKE, -1, 0, 4 * MS));
	CHECK(bird_pace_ahead(&p) && !p.warm && !p.stopped);
	t += HZ60;
	next(&p, t);
	CHECK(!bird_pace_read(&p, t + WAKE, -1, -1, 0));
	CHECK(bird_pace_ahead(&p) && !p.warm);
	p.blind = true;
	bird_pace_sent(&p);
	CHECK(!bird_pace_read(&p, t + WAKE, -1, -1, HALF) && !p.read);
	CHECK(p.delay == bird_pace_floor(&p));
	bird_pace_interval(&p, 0);
	bird_pace_interval(&p, 1);
	CHECK(p.floor == -HZ120 && bird_pace_ahead(&p));
	bird_pace_interval(&p, 2);
	CHECK(p.floor == -HZ120 + BIRD_PACE_GUARD);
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

static void compare_run(struct result old, struct result r) {
	CHECK(!r.early && r.late <= old.late && r.held <= old.held);
	CHECK(r.drops <= old.drops && r.gaps <= old.gaps && r.dry <= old.dry);
	CHECK(r.p50 <= old.p50 + .1 && r.p99 <= old.p99 + .1);
}

static void transitions(void) {
	for (int d = 1; d <= 2; d++) {
		int64_t period = d == 2 ? HZ120 : HZ60;
		for (int event = 1; event <= RESTORE; event *= 2) {
			light();
			for (int i = 3000; i < FRAMES; i += 3000) {
				trace[i].event = event;
				if (event == FAST || event == DUP)
					for (int k = 1; k <= 10; k++)
						trace[i + k].event = event;
				if (event == BREAK)
					trace[i].cpu += 7 * MS;
			}
			for (int phase = 0; phase < 3; phase++) {
				struct result r[5];
				for (int j = 0; j < 5; j++)
					r[j] = replay(trace, FRAMES, period, d, j, 6 * MS, phase * TAKE / 3);
				if (event == BREAK && d == 1 && !phase) CHECK(r[SHRINK].sleeps > 1000);
				compare_run(r[TWO], r[LATE]);
				compare_run(r[THREE], r[SHRINK]);
				compare_run(r[THREE], r[SHRINK_LATE]);
				if (event == DISPLAY || event == FENCE)
					CHECK(r[LATE].stopped && r[SHRINK].stopped && r[SHRINK_LATE].stopped);
			}
		}
	}
	/* Little to gain after shrinking. A harder scene, beyond the
	 * calibration window, still fits when we decline the last 2 ms. */
	light();
	trace[7664].cpu = 13 * MS;
	struct result late = replay(trace, FRAMES, HZ60, 1, LATE, 12900 * US, 0);
	struct result both = replay(trace, FRAMES, HZ60, 1, SHRINK_LATE, 12900 * US, 0);
	CHECK(!late.sleeps && !late.late && !late.stopped);
	/* The 13 ms run fits. Its GPU tail now takes the rest of the
	 * spare, so even a long quiet spell cannot restart the wait. */
	CHECK(!both.late && !both.stopped && both.sleeps == 7664 - BIRD_PACE_WARMUP);
	/* The observed peak covers a 19 ms run even when the control
	 * understated it. A bigger surprise still has to fail the test
	 * on its first miss and stay at the full queue. */
	slow_scenes();
	struct result saved = replay(trace, FRAMES, HZ60, 1, SHRINK, 12 * MS, 0);
	CHECK(saved.sleeps && !saved.late && !saved.stopped);
	trace[1800].cpu = 29 * MS;
	struct result bad = replay(trace, FRAMES, HZ60, 1, SHRINK, 12 * MS, 0);
	CHECK(bad.late == 1 && bad.held == 1 && bad.stopped);
}

/* The trial can lose an image first and the control can catch up.
 * Keep the first loss even if every final count is equal. */
static void checkpoints(void)
{
	struct counts baseline[2];
	struct result control = {0}, trial = {0};
	checkpoint(baseline, THREE, 1, &control);
	trial.held = trial.late = trial.gaps = 1;
	trial.dry = MS;
	checkpoint(baseline, SHRINK, 1, &trial);
	control.held = control.late = control.gaps = 1;
	control.dry = MS;
	checkpoint(baseline, THREE, 2, &control);
	checkpoint(baseline, SHRINK, 2, &trial);
	CHECK(trial.first_picture == 1 && trial.first_sound == 1);
}

static void stress(void) {
	static struct counts controls[2][FRAMES];
	static const struct { int ms; bool cold; } rings[] = {
		{40, true}, {48, true}, {64, true}, {64, false}
	};
	unsigned runs = 0, active = 0;
	for (unsigned t = 0; t < sizeof(traces) / sizeof(*traces); t++) {
		traces[t].make();
		for (int d = 1; d <= 2; d++)
			for (unsigned k = 0; k < sizeof(rings) / sizeof(*rings); k++)
				for (int phase = 0; phase < 4; phase++) {
					struct result r[5];
					for (int j = 0; j < 5; j++)
						r[j] = replay_audio(trace, FRAMES, d == 2 ? HZ120 : HZ60,
							d, j, (int64_t)(traces[t].cost * MS), rings[k].ms, phase * take_ns(rings[k].ms) / 4,
							controls[j == TWO || j == LATE ? TWO : THREE], rings[k].cold);
					for (int j = LATE; j <= SHRINK_LATE; j++) {
						struct result b = r[j == LATE ? TWO : THREE], a = r[j];
						runs++;
						active += a.sleeps > 0;
						if (a.early > b.early || a.late > b.late || a.held > b.held ||
								a.drops > b.drops || a.gaps > b.gaps || a.dry > b.dry || a.stopped ||
								a.first_picture || a.first_sound) {
							fprintf(stderr, "failed %s %d Hz %d ms %s phase %d policy %d picture %d sound %d\n",
								traces[t].name, d * 60, rings[k].ms, rings[k].cold ? "start" : "steady",
								phase, j, a.first_picture, a.first_sound);
							failures++;
						}
					}
				}
	}
	printf("%u comparisons, %u with a delay, %d failures\n", runs, active, failures);
}

int main(int argc, char **argv) {
	if (argc > 1 && !strcmp(argv[1], "stress")) {
		stress();
		return failures != 0;
	}
	bool cold = argc > 1 && !strcmp(argv[1], "cold");
	bool table = cold || (argc > 1 && !strcmp(argv[1], "table"));
	arithmetic();
	checkpoints();
	shrinking();
	repeated();
	transitions();
	if (table)
		puts("Workload | Hz | Two | Three | Late | Shrink | Both (median/p99, late/extra refreshes/short pulls)");
	for (unsigned t = 0; t < sizeof(traces) / sizeof(*traces); t++) {
		traces[t].make();
		for (int d = 1; d <= 2; d++) {
			struct result r[5];
			if (table)
				printf("%s | %d", traces[t].name, 60 * d);
			for (int j = 0; j < 5; j++) {
				r[j] = replay_audio(trace, FRAMES, d == 2 ? HZ120 : HZ60, d, j,
						(int64_t)(traces[t].cost * MS), 64, TAKE / 2, NULL, cold);
				if (table)
					printf(" | %.1f/%.1f %d/%d/%d", r[j].p50, r[j].p99,
							r[j].late, r[j].held, r[j].gaps);
				CHECK(!r[j].stopped);
			}
			if (table)
				puts("");
			compare_run(r[TWO], r[LATE]);
			compare_run(r[THREE], r[SHRINK]);
			compare_run(r[THREE], r[SHRINK_LATE]);
			if (d == 1)
				CHECK(r[SHRINK_LATE].p50 == r[SHRINK].p50);
			if (traces[t].make == light) {
				CHECK(r[LATE].p50 <= r[TWO].p50 - 9);
				double gain = d == 1 ? (cold ? 10 : 9) : 7;
				CHECK(r[SHRINK].p50 <= r[THREE].p50 - gain);
				if (d == 2)
					CHECK(r[SHRINK_LATE].p50 <= r[SHRINK].p50 - 2);
			}
			if (d == 1 && traces[t].make == middle)
				CHECK(r[SHRINK].p50 <= r[THREE].p50 - 4.5);
			if (d == 1 && traces[t].make == creep)
				CHECK(r[SHRINK].p50 <= r[THREE].p50 - 6);
			if (d == 1 && traces[t].make == slow_regular)
				CHECK(r[SHRINK].sleeps > 0 && r[SHRINK].sleeps <= 150 - BIRD_PACE_WARMUP);
		}
	}
	if (failures)
		return 1;
	if (!table)
		puts("frame pace: PASS");
	return 0;
}
