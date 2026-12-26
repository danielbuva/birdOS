// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Start after start until one ends: lock.c and step.c, then the U-Boot behind them with
 * its real bird-safe.c, then a Linux that runs or dies early. The clock chip's word
 * stays between them, so this shows what one start alone doesn't: a chain that never
 * ends. Built by kernel/rocknix/tests/test-bird-boot.py, with the card and the builds
 * of tools/loader-model/lock-host.c.
 *
 * Every chain has to end with a system that runs or with the light, after a few starts,
 * and the light leaves all tries to the next switch-on. Two faults that last may end at the
 * light beside a good spare: a U-Boot that hangs at once, or can't be read, and a START that
 * doesn't start its build.
 */
enum { NOWHERE, OPENS, FOLDERS, FINDS, READS, FINDS_SPARE, READS_SPARE, READS_UBOOT,	/* a read that never ends */
       SELECTOR_BAD,			/* extlinux.conf can't be read, all else can */
       UBOOT_EARLY, UBOOT_LATE,		/* U-Boot hangs before its first write, or after */
       NO_KERNEL,			/* U-Boot can't read the kernel */
       DIES, DIES_BY_START, DIES_BY_UBOOT,	/* this build's Linux, early */
       FAULTS };
static void reach(int where);
#define AT(where)	reach(where)
#define main		host_main
#include "lock-host.c"
#undef main

extern bool bird_safe;
void bird_safe_begin(void), bird_safe_done(void), bird_safe_failed(void);
int bird_safe_fdt(void *blob, int chosen);
void uboot_reset(void);

static int fault, times, finds, unfinished_word, spare_dies;
static const char *line;

static bool now(int what)
{
	if (fault != what || !times)
		return false;
	times--;
	return true;
}

static void reach(int where)
{
	if (where == FINDS && !finds++)
		read_fails = now(SELECTOR_BAD), place = 1;
	else
		read_fails = false;
	if (now(where))
		end('C');
}

/* bird-safe.c's */
u32 chain_readl(ulong a)
{
	return readl(a);
}

void chain_writel(u32 v, ulong a)
{
	writel(v, a);
	if (a == WATCHDOG + 0x18 && v == WATCHDOG_HALF_S)
		end('R');
}

char *env_get(const char *name)
{
	return (char *)line;
}

static void linux_runs(bool dies)
{
	/* Whoever starts it clears the count, unless it says that Linux does. */
	if (dies)
		end('C');
	count_word = 0;
	end('L');
}

static void uboot_runs(void)
{
	if (now(UBOOT_EARLY))
		end('C');
	uboot_reset();
	bird_safe_begin();
	if (now(UBOOT_LATE))
		end('C');
	/* It reads extlinux.conf and no other. */
	if (selector[0] == GONE || fault == SELECTOR_BAD && now(SELECTOR_BAD) || build[selector[0]] == NOT_FOR_UBOOT || now(NO_KERNEL)) {
		bird_safe_failed();
		end('b');		/* its own light, without an end */
	}
	line = unfinished_word == 1 ? "quiet bird.unfinished=1 x" : unfinished_word ? "bird.unfinished=10 xbird.unfinished=1" : "quiet";
	bird_safe_fdt(NULL, 0);
	bird_safe_done();
	entered = selector[0];
	linux_runs(now(DIES) || now(DIES_BY_UBOOT));
}

/* Not inline: longjmp() would take the caller's registers back too. */
static int __attribute__((noinline)) chain(void)
{
	volatile int starts = 0;

	do {
		watched = true;
		late = on_trial = read_fails = false;
		finds = 0;
		told = (struct start_told){ .version = AGREED_VERSION, .bytes = sizeof(told) };
		if (!setjmp(over))
			boot(0, 0xedfe0dd0);
		if (ended == 'S' && !setjmp(over)) {
			if (unfinished_word != 1)
				count_word = 0;
			linux_runs(entered == KEPT ? spare_dies : now(DIES) || now(DIES_BY_START));
		}
		if (ended == 'U' && !setjmp(over))
			uboot_runs();
		if (ended == 'C' && !watched)
			ended = 'D';		/* dark */
	} while (++starts < 60 && (ended == 'C' || ended == 'R'));
	return starts;
}

int main(int argc, char **argv)
{
	static const u32 words[] = { 0, TRIAL_ARMED, TRIAL_TRIED };
	static const int selectors[][2] = { { OLD, OLD }, { OLD, NEW }, { GONE, OLD } };
	int row, trial, count, starts, most = 0, runs = 0, wrong = 0, often, frozen_count, no_uboot;

	mmap((void *)START_PLACE, START_ROOM, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
	mmap((void *)UBOOT_COPY, 4096, PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
	bad = 1;
	often = argc > 1 ? atoi(argv[1]) : 1;		/* once, twice, or at every start */
	for (fault = NOWHERE; fault < FAULTS; fault++)
	for (unfinished_word = 0; unfinished_word < 3; unfinished_word++)
	for (word = 0; word < 2; word++)
	for (kept = 0; kept < 8; kept++)
	for (spare_dies = 0; spare_dies < 2; spare_dies++)
	for (no_uboot = 0; no_uboot < 2; no_uboot++)
	for (row = 0; row < 3; row++)
	for (build[0] = 0; build[0] < 6; build[0]++)
	for (build[1] = 0; build[1] < 6; build[1]++)
	for (trial = 0; trial < 3; trial++)
	for (frozen_count = 0; frozen_count < 2; frozen_count++)
	for (count = 0; count < 6; count += frozen_count ? 1 : 3) {
		bool fine, dying = fault >= DIES && often == 3 || spare_dies;
		bool sound = build[0] == FINE && (row < 2 || build[1] == FINE) && (row != 1 || build[1] == FINE);
		const char *why = NULL;

		/* What makes no difference once is enough. */
		if (row != 1 && trial || !row && build[1] || often < 3 && (frozen_count || no_uboot || unfinished_word == 2) || kept && kept < 4 && (often < 3 || spare_dies))
			continue;
		uboot_fails = no_uboot;
		selector[0] = selectors[row][0];
		selector[1] = selectors[row][1];
		build[KEPT] = kept == 5 ? FINE : kept == 6 ? UNKNOWN : kept == 7 ? FAILED : kept == 4 ? DAMAGED : NO_START;
		count_frozen = frozen_count;
		count_word = COUNT_MAGIC | count;
		trial_word = words[trial];
		times = often < 3 ? often : 1000;
		/* A Linux that nobody counts can start over for ever: no clock chip, or a build from before the word. */
		if (dying && (count_frozen || unfinished_word != 1))
			continue;
		starts = chain();
		runs++;
		if (starts > most)
			most = starts;
		if (ended == 'C' || ended == 'R')
			why = "never ends";
		else if (count_frozen)
			;	/* it ends, and more nobody can say */
		else if (ended == 'D' || ended == 'b')
			why = "stays dark, or in U-Boot's light";
		else if (ended == 'B' && count_word != COUNT_MAGIC)
			why = "leaves a count behind the light";
		else if (count)
			;	/* some tries were used up before */
		else if (ended != 'L' && sound && !uboot_fails && often < 3)
			why = "gives a good build up after one or two faults";
		else if (ended != 'L' && kept == 5 && !spare_dies && word && fault != FINDS_SPARE && fault != READS_SPARE &&
			 (fault > READS || fault == NOWHERE) && fault != READS_UBOOT && fault != UBOOT_EARLY && !uboot_fails)
			why = "never comes to a good spare";
		else if (ended != 'L' && fault == SELECTOR_BAD && sound)
			why = "stops at a selector that can't be read, beside a whole one";
		if (why && wrong++ < 12)
			printf("%s: fault %d, %d times, words %d %d, spare %d dies %d, U-Boot bad %d, selectors %d, builds %d %d, trial %d, count %d frozen %d: %c after %d starts, count %x\n",
			       why, fault, often, unfinished_word, word, kept, spare_dies, uboot_fails, row, build[0], build[1], trial, count, frozen_count,
			       ended, starts, count_word & 0xff);
	}
	printf("%d chains, at most %d starts each, %d wrong\n", runs, most, wrong);
	return wrong != 0;
}
