// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * The whole locked part of bird-boot (lock.c, step.c, choice.c) on a PC, once from every
 * situation, for steps.py. Clock chip, watchdog, card and U-Boot are made here, and
 * LOCK_C is lock.c without its few machine instructions. START is really read,
 * checked and called.
 *
 *     lock-host GONE FAILS TREE BAD KEPT WORD
 *                                   GONE: how a selector is gone (0 no file, 1 damaged),
 *                                   or a person's (2 too long, 3 KERNEL and not LINUX). FAILS: which read fails when one
 *                                   does (0 folders, 1 finding, 2 the selector, 3 START, 4 START but the spare's,
 *                                   5 a selector but the spare's).
 *                                   TREE 0: BL31's tree was lost. BAD: how a START is no
 *                                   good (1 a wrong byte, 2 cut short, 3 for a
 *                                   newer locked part, 4 its entry outside, 5 no START).
 *                                   KEPT: spare.conf (0 no file, 1 damaged, 2 a person's; or its
 *                                   START: 3 missing, 4 damaged, 5 whole, 6 says unknown, 7 broken).
 *                                   WORD: do the selectors say bird.start=1 (0 no, 1 yes, 2 nearly)
 */
#define COMPAT_H
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef unsigned long ulong;

#define SUNXI_PIO_BASE		0x0300b000
#define SUNXI_GPIO_OUTPUT	1
#define WATCHDOG		0x030090a0UL
#define WATCHDOG_16S		0xb1
#define WATCHDOG_HALF_S		1
#define LED			(SUNXI_PIO_BASE + 8 * 0x24 + 0x10)

enum { OLD, NEW, GONE, KEPT = 2 };
enum { FINE, NO_START, UNKNOWN, FAILED, NOT_FOR_UBOOT, DAMAGED };	/* as split.blood's */

static jmp_buf over;
static u32 count_word, trial_word;
static bool dead_clock, frozen, count_frozen, late, spare_late, watched, read_fails, uboot_fails;
static int gone, place, bad, word, selector[2], build[3], kept, entered;
static char ended;

static void __attribute__((noreturn)) end(char how)
{
	ended = how;
	longjmp(over, 1);
}

static u32 readl(ulong a)
{
	return dead_clock ? 0 : a == 0x07000118 ? count_word : a == 0x0700011c ? trial_word : 0;
}

static void writel(u32 v, ulong a)
{
	if (a == WATCHDOG + 0x18)
		watched = v & 1;
	if (a == 0x07000118 && !dead_clock && !count_frozen)
		count_word = v;
	if (a == 0x0700011c && !dead_clock && !frozen)
		trial_word = v;
}

static void watchdog(u32 mode)
{
	watched = true;
	late = false;
	if (mode == WATCHDOG_HALF_S)
		end('R');
}

#define setbits_le32(a, s)	((void)0)
#define clrsetbits_le32(a, c, s) \
	do { if ((a) == LED) end('B'); } while (0)

static u64 counter(void)
{
	return 0;
}

static void cache_write(u64 start, u64 end)
{
}

static u32 crc32(u64 at, u64 end)
{
	u32 crc = ~0u, k;

	for (; at < end; at++)
		for (crc ^= *(u8 *)at, k = 0; k < 8; k++)
			crc = crc >> 1 ^ (crc & 1 ? 0xedb88320u : 0);
	return ~crc;
}

#ifndef AT
#define AT(where)	((void)0)	/* kernel/bird-boot/check/chain.c ends a start here */
#endif

#define TWO_PARTS
#include LOCK_C

static const char *const texts[] = {
	"DEFAULT bird\nLABEL bird\n  LINUX /old/KERNEL\n  APPEND quiet%s\n", "DEFAULT bird\nLABEL bird\n  LINUX /new/KERNEL\n  APPEND quiet%s\n",
	"DEFAULT bird\nLABEL bird\n  APPEND quiet%s\n", "DEFAULT bird\nLABEL bird\n  KERNEL /old/KERNEL\n  APPEND quiet%s\n",
	"DEFAULT bird\nLABEL bird\n  LINUX /kept/KERNEL\n  APPEND quiet%s\n",
};

static const char *said(int n)
{
	static char text[3][128];

	sprintf(text[n], texts[n == 2 ? (kept < 3 ? 1 + kept : 4) : selector[n] + (selector[n] == GONE && gone == 3)],
		word == 1 ? " bird.start=1" : word ? " bird.start=10 xbird.start=1" : "");
	return text[n];
}

void card_open(void) { AT(OPENS); }
void card_slowly(bool slowly) { }
u64 card_opened(void) { return 0; }
void files_give(struct start_told *to) { }

int files_open(void)
{
	AT(FOLDERS);
	return read_fails && place == 0 ? BROKEN : OK;
}

/* A file is its number: 0 to 2 the selectors, 3 to 5 the three STARTs. */
int file_find(const char *path, struct file *file)
{
	static const char *const files[] = { SELECTOR, SECOND, SPARE, "/old/START", "/new/START", "/kept/START" };
	int n;

	AT(strstr(path, "/kept/") || !strcmp(path, SPARE) ? FINDS_SPARE : FINDS);
	/* The spare: what came before took some of the 16 s. */
	if (!strcmp(path, SPARE))
		spare_late = late;
	if (read_fails && place == 1)
		return BROKEN;
	for (n = 0; strcmp(path, files[n]); n++)
		;
	if (n == 2 ? !kept : n < 2 ? selector[n] == GONE && !gone : build[n - 3] == NO_START)
		return ODD;
	file->extents = n;
	file->bytes = n > 2 ? START_HEAD + 16 : n < 2 && selector[n] == GONE && gone == 2 ? 5000 : strlen(said(n));
	return OK;
}

static int started(int which)
{
	entered = which;
	late = true;
	if (build[which] == UNKNOWN)
		return ODD;
	if (build[which] == FAILED)
		return BROKEN;
	end('S');
}

static int start_old(const struct start_told *t) { return started(OLD); }
static int start_new(const struct start_told *t) { return started(NEW); }
static int start_kept(const struct start_told *t) { return started(KEPT); }

int file_read(const struct file *file, u64 to, arrived_fn *arrived)
{
	struct start_head *head = (void *)to;
	u8 *jump = (u8 *)to + START_HEAD;
	int n = file->extents;
	u64 at = n == 3 ? (u64)start_old : n == 4 ? (u64)start_new : (u64)start_kept;

	AT(n == 2 || n == 5 ? READS_SPARE : READS);
	late = true;		/* some of the watchdog's 16 s are gone */
	if (read_fails && (place == (n < 3 ? 2 : 3) || place == 4 && n > 2 && n < 5 || place == 5 && n < 2))
		return BROKEN;
	if (n < 3) {
		memcpy((void *)to, said(n), file->bytes);
		return OK;
	}
	n -= 3;
	*head = (struct start_head){ .magic = START_MAGIC, .version = AGREED_VERSION, .bytes = file->bytes, .entry = (u64)jump,
		.flags = build[n] == NOT_FOR_UBOOT ? START_ALONE : 0 };
	memset(jump, 0, 16);
	jump[0] = 0x48;		/* mov $at, %rax; jmp *%rax */
	jump[1] = 0xb8;
	memcpy(jump + 2, &at, 8);
	jump[10] = 0xff;
	jump[11] = 0xe0;
	if (build[n] == DAMAGED && bad == 2)
		head->bytes += 512;
	if (build[n] == DAMAGED && bad == 3)
		head->version++;
	if (build[n] == DAMAGED && bad == 4)
		head->entry = to + file->bytes;
	if (build[n] == DAMAGED && bad == 5)
		head->magic = 0;
	head->sum = crc32(to + 8, to + file->bytes);
	if (build[n] == DAMAGED && bad == 1)
		jump[15] ^= 1;
	return OK;
}

int card_read_slowly(u32 sector, u64 to, u32 sectors)
{
	AT(READS_UBOOT);
	return uboot_fails ? BROKEN : OK;	/* U-Boot is zeros here, and so is the memory */
}

void go(u64 entry, u64 tree, u64 to, u64 from, u64 bytes, u64 icache)
{
	end('U');
}

int main(int argc, char **argv)
{
	static const u32 words[] = { 0, TRIAL_ARMED, TRIAL_TRIED, TRIAL_FAILED, 0, TRIAL_ARMED, TRIAL_TRIED, 0, TRIAL_ARMED };
	u32 trial, count, k;
	bool tree;

	if (argc != 7 || mmap((void *)START_PLACE, START_ROOM, PROT_READ | PROT_WRITE | PROT_EXEC,
	    MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == MAP_FAILED || mmap((void *)UBOOT_COPY, 4096,
	    PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == MAP_FAILED)
		return 1;
	gone = atoi(argv[1]);
	place = atoi(argv[2]);
	tree = atoi(argv[3]);
	bad = atoi(argv[4]);
	kept = atoi(argv[5]);
	word = atoi(argv[6]);
	build[KEPT] = kept == 5 ? FINE : kept == 6 ? UNKNOWN : kept == 7 ? FAILED : kept == 4 ? DAMAGED : NO_START;
	for (selector[0] = 0; selector[0] < 3; selector[0]++)
	for (selector[1] = 0; selector[1] < 3; selector[1]++)
	for (trial = 0; trial < 9; trial++) {
		printf("where %d%d%u", selector[0], selector[1], trial);
		for (build[0] = 0; build[0] < 6; build[0]++)
		for (build[1] = 0; build[1] < 6; build[1]++)
		for (count = 0; count < 6; count++)
		for (k = 0; k < 4; k++) {
			dead_clock = trial == 4;
			frozen = trial == 5 || trial == 6;	/* the word takes no change */
			count_frozen = trial > 6;
			count_word = dead_clock ? 0 : COUNT_MAGIC | count;
			trial_word = words[trial];
			read_fails = k & 1;
			uboot_fails = k & 2;
			watched = true;	/* by the first stage */
			late = false;
			on_trial = false;
			told = (struct start_told){ .version = AGREED_VERSION, .bytes = sizeof(told) };
			if (!setjmp(over))
				boot(0, tree ? 0xedfe0dd0 : 0);
			/* U-Boot needs all of the 16 s. */
			printf(" %c%c%u%u%d%c", ended, ended == 'S' ? "onk"[entered] : '-', count_word & 0xf, count_word >> 4 & 0xf,
			       trial_word == words[3] ? 3 : trial_word == words[2] ? 2 : trial_word == words[1],
			       !watched ? '-' : ended == 'U' && late || entered == KEPT && ended == 'S' && spare_late ? 'l' : 'w');
		}
		printf("\n");
	}
	return 0;
}
