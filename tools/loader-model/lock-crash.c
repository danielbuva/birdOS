// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * One read of the locked part ends every start: an exception, or a loop until the
 * watchdog. lock-host.c's card and clock chip, but start after start, as the words
 * stay. Each has to come to a build or U-Boot, or to the light after a few starts,
 * and a stop has to leave all tries to the next switch-on. Built by
 * kernel/rocknix/tests/test-bird-boot.py.
 */

/* Where it ends. The two card_open() are one place, as both run the same code. */
enum { NOWHERE, OPENS, FOLDERS, FINDS, READS, FINDS_SPARE, READS_SPARE, READS_UBOOT, PLACES };
static void crashes(int where);
#define AT(where)	crashes(where)
#define main		host_main
#include "lock-host.c"
#undef main

static int crash, cuts, seen, uboots;

static void crashes(int where)
{
	if (where == READS_UBOOT)
		uboots++;
	if (where != crash)
		return;
	seen++;
	if (cuts && !--cuts)
		crash = NOWHERE;
	end('C');
}

/* Starts until one ends elsewhere than in a crash or a restart. */
static int until(void)
{
	int starts = 0;

	do {
		watched = true;
		late = on_trial = false;
		told = (struct start_told){ .version = AGREED_VERSION, .bytes = sizeof(told) };
		if (!setjmp(over))
			boot(0, 0xedfe0dd0);
		if (ended == 'C' && !watched)
			ended = 'D';
	} while (++starts < 40 && (ended == 'C' || ended == 'R'));
	return starts;
}

int main(void)
{
	static const u32 words[] = { 0, TRIAL_ARMED, TRIAL_TRIED, TRIAL_FAILED };
	int where, trial, count, starts, most = 0, runs = 0, wrong = 0, once;
	int most_uboot = 0;

	mmap((void *)START_PLACE, START_ROOM, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
	mmap((void *)UBOOT_COPY, 4096, PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
	bad = word = 1;
	for (once = 0; once < 3; once++)	/* at every start, or only once or twice */
	for (where = OPENS; where < PLACES; where++)
	for (kept = 0; kept < 8; kept++)
	for (selector[0] = 0; selector[0] < 3; selector[0]++)
	for (selector[1] = 0; selector[1] < 3; selector[1]++)
	for (build[0] = 0; build[0] < 6; build[0]++)
	for (build[1] = 0; build[1] < 6; build[1]++)
	for (trial = 0; trial < 4; trial++)
	for (count = 0; count < 5; count++)
	for (uboot_fails = 0; ; uboot_fails = 1) {
		bool fine;
		char calm;

		build[KEPT] = kept == 5 ? FINE : kept == 6 ? UNKNOWN : kept == 7 ? FAILED : kept == 4 ? DAMAGED : NO_START;
		/* What comes without a crash. */
		crash = NOWHERE;
		count_word = COUNT_MAGIC | count;
		trial_word = words[trial];
		until();
		calm = ended;
		crash = where;
		cuts = once;
		seen = uboots = 0;
		count_word = COUNT_MAGIC | count;
		trial_word = words[trial];
		starts = until();
		runs++;
		/* A stop leaves a 0, the others no mark. U-Boot's own read has at least three tries. */
		fine = ended == 'B' ? count_word == COUNT_MAGIC : (ended == 'S' || ended == 'U') && (count_word & 0xff) < 5;
		/* One or two crashes don't make a stop of a start that was none. */
		if (once && !uboot_fails && ended == 'B' && calm != 'B')
			fine = false;
		if (!once && ended == 'B' && where == READS_UBOOT && uboots && uboots < 3)
			fine = false;
		if (starts > most)
			most = starts;
		if (!fine && wrong++ < 10)
			printf("ends in %d, %d times: selectors %d %d, builds %d %d, spare %d, trial %d, count %d, U-Boot bad %d: %c after %d starts, count %x\n",
			       where, once, selector[0], selector[1], build[0], build[1], kept, trial, count, uboot_fails, ended, starts, count_word & 0xff);
		if (uboot_fails)
			break;
	}
	printf("%d rows of starts, at most %d starts each, %d wrong\n", runs, most, wrong);
	return wrong != 0;
}
