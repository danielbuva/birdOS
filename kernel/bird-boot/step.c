// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * What the loader does next, from the count of unfinished starts and from what
 * could be read. No register and no memory, so a test can ask it everything
 * (kernel/rocknix/tests/test-bird-boot.py) and compare with tools/loader-model/split.blood.
 */
#include "boot.h"

#define LAST 3		/* starts in a row that may fail before it stops and shows it */
#define SPARED 4	/* the spare build has started, and that did not finish. U-Boot makes it 3 */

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

/* Before anything is read. NEXT_UBOOT: read START the slow way first, if there are two parts. */
struct step step_begin(u32 unfinished)
{
	return unfinished ? keep(NEXT_UBOOT) : count(NEXT_START, 1);
}

/* The selector and START have been read, or not. alone: START says that U-Boot can't start its kernel. */
struct step step_read(u32 unfinished, int read, bool alone)
{
	if (!unfinished)
		return read == OK ? keep(NEXT_START) : step_back(read, false);
	/*
	 * Nobody knows then if U-Boot can start this build. It would run without its
	 * watchdog and leave a count that stops the next start as well. Look once more.
	 */
	if (read == BROKEN && unfinished == LAST - 1)
		return count(NEXT_RESTART, LAST);
	if (read != OK || !alone)
		return keep(NEXT_UBOOT);
	return unfinished < LAST ? count(NEXT_START, unfinished + 1) : count(NEXT_STOP, 0);
}

/*
 * Look for the spare build? due: the selector says that its build has a START,
 * or none names a kernel. A build from before the split is never missing one.
 * Never because of an unfinished start alone: a person who switches off says
 * nothing about the build. Only if that START is proven bad, before U-Boot. Or
 * if all tries are used up, before the last one: it can't be read, or U-Boot
 * can't start its kernel. At LAST too a START that is proven bad leads to
 * the spare: its last start may have been switched off, and U-Boot makes a SPARED
 * a LAST. That can't loop, as U-Boot runs without its watchdog and then stops
 * with the light. Only a person's next start comes back here.
 */
bool step_spare(u32 unfinished, int read, bool alone, bool due)
{
	if (read == ODD)
		return due && unfinished < SPARED;
	return due && unfinished == LAST && (read == BROKEN || alone);
}

struct step step_count_spare(void)
{
	return count(NEXT_START, SPARED);
}

/* The spare's START came back. On to what would have come without it. The count stays: no second turn. */
struct step step_back_spare(int said, struct step without)
{
	if (said != ODD)
		return keep(NEXT_RESTART);
	return without.next == NEXT_UBOOT ? keep(NEXT_UBOOT) : without;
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

/* U-Boot can't be read. The next switch-on begins anew, so the count goes before the stop. */
struct step step_no_uboot(u32 unfinished)
{
	return unfinished && unfinished < LAST ? count(NEXT_RESTART, unfinished + 1) : count(NEXT_STOP, 0);
}
