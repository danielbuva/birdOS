// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * The whole locked part of bird-boot (lock.c, step.c, choice.c) on a PC, once from every
 * situation, for steps.py. Clock chip, watchdog, card and U-Boot are made here, and
 * LOCK_C is lock.c without its few machine instructions. START is really read,
 * checked and called.
 *
 *     lock-host GONE FAILS TREE BAD GONE: how a selector is gone (0 no file, 1 damaged),
 *                                   or a person's (2 too long, 3 KERNEL and not LINUX). FAILS: which read fails when one
 *                                   does (0 folders, 1 finding, 2 the selector, 3 START).
 *                                   TREE 0: BL31's tree was lost. BAD: how a START is no
 *                                   good (1 a wrong byte, 2 cut short, 3 for a
 *                                   newer locked part, 4 its entry outside, 5 no START)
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

enum { OLD, NEW, GONE };
enum { FINE, NO_START, UNKNOWN, FAILED, NOT_FOR_UBOOT, DAMAGED };	/* as split.blood's */

static jmp_buf over;
static u32 count_word, trial_word;
static bool dead_clock, frozen, count_frozen, late, watched, read_fails, uboot_fails;
static int gone, place, bad, selector[2], build[2], entered;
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

#define TWO_PARTS
#include LOCK_C

static const char *const texts[] = {
	"DEFAULT bird\nLABEL bird\n  LINUX /old/KERNEL\n", "DEFAULT bird\nLABEL bird\n  LINUX /new/KERNEL\n",
	"DEFAULT bird\nLABEL bird\n", "DEFAULT bird\nLABEL bird\n  KERNEL /old/KERNEL\n",
};

void card_open(void) { }
void card_slowly(bool slowly) { }
u64 card_opened(void) { return 0; }
void files_give(struct start_told *to) { }

int files_open(void)
{
	return read_fails && place == 0 ? BROKEN : OK;
}

/* A file is its number: 0 and 1 the selectors, 2 and 3 the two STARTs. */
int file_find(const char *path, struct file *file)
{
	int n = !strcmp(path, SELECTOR) ? 0 : !strcmp(path, SECOND) ? 1 : !strcmp(path, "/old/START") ? 2 : 3;

	if (read_fails && place == 1)
		return BROKEN;
	if (n == 3 && strcmp(path, "/new/START"))
		abort();
	if (n < 2 ? selector[n] == GONE && !gone : build[n - 2] == NO_START)
		return ODD;
	file->extents = n;
	file->bytes = n > 1 ? START_HEAD + 16 : selector[n] == GONE && gone == 2 ? 5000 : strlen(texts[selector[n] + (selector[n] == GONE && gone == 3)]);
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

int file_read(const struct file *file, u64 to, arrived_fn *arrived)
{
	struct start_head *head = (void *)to;
	u8 *jump = (u8 *)to + START_HEAD;
	int n = file->extents - 2;
	u64 at = file->extents == 2 ? (u64)start_old : (u64)start_new;

	late = true;		/* some of the watchdog's 16 s are gone */
	if (read_fails && place == (file->extents < 2 ? 2 : 3))
		return BROKEN;
	if (file->extents < 2) {
		n = file->extents;
		memcpy((void *)to, texts[selector[n] + (selector[n] == GONE && gone == 3)], file->bytes);
		return OK;
	}
	*head = (struct start_head){ .magic = START_MAGIC, .version = AGREED_VERSION, .bytes = file->bytes, .entry = (u64)jump,
		.flags = build[file->extents - 2] == NOT_FOR_UBOOT ? START_ALONE : 0 };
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

	if (argc != 5 || mmap((void *)START_PLACE, START_ROOM, PROT_READ | PROT_WRITE | PROT_EXEC,
	    MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == MAP_FAILED || mmap((void *)UBOOT_COPY, 4096,
	    PROT_READ, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == MAP_FAILED)
		return 1;
	gone = atoi(argv[1]);
	place = atoi(argv[2]);
	tree = atoi(argv[3]);
	bad = atoi(argv[4]);
	for (selector[0] = 0; selector[0] < 3; selector[0]++)
	for (selector[1] = 0; selector[1] < 3; selector[1]++)
	for (trial = 0; trial < 9; trial++) {
		printf("where %d%d%u", selector[0], selector[1], trial);
		for (build[0] = 0; build[0] < 6; build[0]++)
		for (build[1] = 0; build[1] < 6; build[1]++)
		for (count = 0; count < 5; count++)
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
			printf(" %c%c%u%d%c", ended, ended == 'S' ? "on"[entered] : '-', count_word & 0xff,
			       trial_word == words[3] ? 3 : trial_word == words[2] ? 2 : trial_word == words[1],
			       !watched ? '-' : ended == 'U' && late ? 'l' : 'w');
		}
		printf("\n");
	}
	return 0;
}
