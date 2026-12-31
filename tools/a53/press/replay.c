/* SPDX-License-Identifier: GPL-3.0-or-later
 * Run by replay.py. All times except the three percentiles are in ns. */
#include <inttypes.h>
#include "replay.h"

static struct frame frames[65536];
static struct counts controls[2][65536];

int main(int argc, char **argv)
{
	/* A frame can finish early but still have to wait for its gate.
	 * Give the screening tool the time left at double refresh. */
	if (argc == 2 && !strcmp(argv[1], "--gate")) {
		struct bird_pace pace;
		bird_pace_start(&pace, HZ120, 2);
		bird_pace_flip(&pace, HZ120);
		int64_t due = pace.flip + pace.refreshes * pace.period;
		printf("%" PRId64 " %" PRId64 "\n", due - bird_pace_gate(&pace), pace.lead);
		return 0;
	}
	bool cold = argc == 2 && !strcmp(argv[1], "--cold");
	if (!cold && argc != 1)
		return 2;
	int n, hz, ms, phase;
	int64_t budget;
	if (scanf("%d %d %d %d %" SCNd64, &n, &hz, &ms, &phase, &budget) != 5 ||
			n < 1 || n > 65536 || (hz != 60 && hz != 120) ||
			(ms != 64 && ms != 48 && ms != 40) || phase < 0 || phase > 3 ||
			budget < 0 || budget > 100 * MS)
		return 2;
	int64_t span = 0;
	for (int i = 0; i < n; i++) {
		struct frame *f = &frames[i];
		if (scanf("%" SCNd64 " %" SCNd64 " %" SCNd64 " %" SCNd64 " %u",
				&f->cpu, &f->gpu, &f->late, &f->commit, &f->event) != 5 ||
				f->cpu < 0 || f->cpu > 5000 * MS || f->gpu < 0 || f->gpu > 5000 * MS ||
				f->late < 0 || f->late > 5000 * MS || f->commit <= 0 ||
				f->commit > 5000 * MS || f->event > 255)
			return 2;
		span += f->cpu + f->gpu + f->late + f->commit;
	}
	char extra;
	if (span > 7200 * 1000 * MS || scanf(" %c", &extra) != EOF)
		return 2;
	for (int how = TWO; how <= SHRINK_LATE; how++) {
		struct result r = replay_audio(frames, n, hz == 120 ? HZ120 : HZ60, hz / 60,
				how, budget, ms, take_ns(ms) * phase / 4, controls[how == TWO || how == LATE ? TWO : THREE], cold);
		printf("%.6f %.6f %.6f %d %d %d %d %d %" PRId64 " %d %d %" PRId64 " %d %d\n",
				r.p50, r.p99, r.max, r.late, r.held, r.early, r.drops, r.gaps, r.dry,
				r.sleeps, r.stopped, r.peak, r.first_picture, r.first_sound);
	}
	return 0;
}
