// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * What the loader does next, from the count of unfinished starts and from what
 * could be read. No register and no memory, so a test can ask it everything
 * (kernel/rocknix/tests/test-bird-boot.py) and compare with tools/loader-model/split.blood.
 */
#include "boot.h"

/*
 * The one rule: every start raises the count before anything of a build runs, and only
 * a system that runs clears it. The last starts of a chain, and what each may do:
 *
 *   0       START
 *   1, 2    START without DMA to see what is there, then U-Boot, which counts too
 *   3       the spare build, which counts as 4. If there is none, U-Boot
 *   4       U-Boot once more
 *   5       the light, and all tries again for the next switch-on
 *
 * U-Boot leaves the count to a build that says when it runs (count.patch), so a
 * Linux that dies early under either ends here as well.
 */
#define LAST 3		/* starts in a row that may fail before the build itself is given up */
#define SPARED 4	/* the spare build has started, and that did not finish. U-Boot makes it 5 */

static struct step count(enum next next, u32 count)
{
	return (struct step){ next, true, count };
}

static struct step keep(enum next next)
{
	return (struct step){ next, false, 0 };
}

/*
 * Moves the trial's word on for this start. TRIAL_NEW: this is the new build's
 * try. TRIAL_AFTER: the start right after it, so a count of an unfinished start
 * that still stands is the try's and says nothing about the old build. Both
 * start as if every start before them had finished.
 */
int trial_step(u32 *word)
{
	if (*word == TRIAL_ARMED) {
		*word = TRIAL_TRIED;
		return TRIAL_NEW;
	}
	if (*word == TRIAL_TRIED) {
		*word = TRIAL_FAILED;
		return TRIAL_AFTER;
	}
	return TRIAL_NONE;
}

/* Before anything is read. */
struct step step_begin(u32 unfinished)
{
	if (!unfinished)
		return count(NEXT_START, 1);
	if (unfinished < LAST)
		return keep(NEXT_LOOK);
	if (unfinished == LAST)
		return keep(NEXT_SPARE);
	/* The next switch-on begins anew, so the count goes before the stop. */
	return unfinished == SPARED ? keep(NEXT_UBOOT) : count(NEXT_STOP, 0);
}

/* The selector and START have been read, or not. alone: START says that U-Boot can't start its kernel. */
struct step step_read(u32 unfinished, int read, bool alone)
{
	if (!unfinished)
		return read == OK ? keep(NEXT_START) : step_back(read, false);
	return read == OK && alone ? count(NEXT_START, unfinished + 1) : keep(NEXT_UBOOT);
}

/*
 * Does the other selector say what to start? If this one is gone or knows of no
 * kernel. One that can't be read may be read next time, or by U-Boot. Not after two
 * failed starts: U-Boot reads this one only, and has failed with it.
 */
bool step_other(u32 unfinished, int read)
{
	return read == ODD || (read == BROKEN && unfinished >= LAST - 1);
}

/*
 * Look for the spare build before the count leads there? Only if this build's START is
 * proven bad. due: the selector says that its build has one, or none names a kernel. A
 * build from before the split is never missing one. Never because of an unfinished
 * start: a person who switches off says nothing about the build.
 */
bool step_spare(int read, bool due)
{
	return due && read == ODD;
}

struct step step_count_spare(void)
{
	return count(NEXT_START, SPARED);
}

/* The spare's START came back. The count stays, so there is no second turn. */
struct step step_back_spare(int said)
{
	return keep(said == ODD ? NEXT_UBOOT : NEXT_RESTART);
}

/*
 * All tries are used up and there is no spare. It may have been a person who switched
 * off early each time, so U-Boot has two more turns before the light.
 */
struct step step_no_spare(void)
{
	return keep(NEXT_UBOOT);
}

/* The clock chip keeps no count, so nobody could stop a loop: from here on without the watchdog. */
struct step step_uncounted(int read, bool alone)
{
	return keep(read == OK && alone ? NEXT_START : NEXT_UBOOT);
}

/* START came back. The count goes only for a U-Boot that may try everything. */
struct step step_back(int said, bool alone)
{
	return said == ODD && !alone ? count(NEXT_UBOOT, 0) : keep(NEXT_RESTART);
}

/*
 * A new build's one try never goes to U-Boot, which would start the old build
 * without its START. The trial's word has moved on, so a restart does it.
 */
struct step step_try(struct step step)
{
	return step.next == NEXT_UBOOT ? keep(NEXT_RESTART) : step;
}

/* Neither this build nor U-Boot came to an end, five times. The spare has its turn, or had it. */
struct step step_no_way(u32 unfinished)
{
	return unfinished < LAST ? count(NEXT_RESTART, LAST) : count(NEXT_STOP, 0);
}

/* U-Boot can't be read. The next switch-on begins anew, so the count goes before the stop. */
struct step step_no_uboot(u32 unfinished)
{
	return unfinished && unfinished < LAST ? count(NEXT_RESTART, unfinished + 1) : count(NEXT_STOP, 0);
}
