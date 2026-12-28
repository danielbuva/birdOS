// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Leaves the card as our first stage does (selected, four lines, 50 MHz), then
 * enters bird-boot. Two uses: the emulated board, which has no first stage, and
 * birdjump, where Linux has just switched the card off (check/jump-payload.sh).
 * It never goes on a card. A failure hangs, and the watchdog restarts the unit.
 */
typedef unsigned int u32;
typedef unsigned long u64;
#ifndef ENTRY
#define ENTRY 0x4a000000	/* bird-boot's first instruction */
#endif
#define TEXT2(x) #x
#define TEXT(x) TEXT2(x)
#define REG(a) (*(volatile u32 *)(a))
#define R(o) REG(0x04020000UL + (o))
#define ERRORS 0xbfc2u

/* Its own place for a stack: nothing else uses it before Linux. */
__asm__(".globl begin\nbegin: msr daifset, #15\nldr x0, =0x4c100000\nmov sp, x0\nbl card\n"
	"ldr x0, =" TEXT(ENTRY) "\nic iallu\ndsb sy\nisb\nbr x0\n");

static void wait_us(u32 us)
{
	u64 since, now;

	__asm__ volatile("isb; mrs %0, cntpct_el0" : "=r" (since));
	do
		__asm__ volatile("isb; mrs %0, cntpct_el0" : "=r" (now));
	while (now - since < us * 24ul);
}

static int command(u32 n, u32 arg, u32 flags)
{
	R(0x38) = 0xffffffff;
	R(0x1c) = arg;
	R(0x18) = 0x80000000u | flags | n;
	while (!(R(0x38) & (4 | ERRORS)))
		;
	return R(0x38) & ERRORS ? -1 : 0;
}

static void must(int failed)
{
	while (failed)
		;
}

static void clock(u32 source)
{
	int on;

	for (on = 0; on < 2; on++) {
		if (on) {
			REG(0x03001830UL) = source;
			R(0x5c) |= 1u << 31;	/* new timing */
			R(0x144) = 1u << 7;	/* no added delay */
		}
		R(0x04) = (u32)on << 16;
		R(0x18) = 1u << 31 | 1u << 21 | 1u << 13;
		while (R(0x18) & 1u << 31)
			;
		R(0x38) = 0xffffffff;
	}
}

/* Function group 1 to high speed. 1 when the card says it did. */
static int high_speed(void)
{
	u32 word, got = 0, answer = 0;

	R(0x00) = 1u << 31;
	R(0x10) = 64;
	R(0x14) = 64;
	if (command(6, 0x80fffff1, 0x2340))
		return 0;
	while (got < 16) {
		if (R(0x38) & ERRORS)
			return 0;
		if (R(0x3c) & 4)
			continue;
		word = R(0x200);
		if (got++ == 4)
			answer = word;
	}
	while (!(R(0x38) & 8))
		;
	return (answer & 0xf) == 1;	/* byte 16, low half */
}

void card(void)
{
	u32 rca;

#ifdef TRIAL
	/* The check's trial. Once: the word survives a restart, and this runs again after it. */
	if (!REG(0x0700011cUL))
		REG(0x0700011cUL) = TRIAL;
#endif
	REG(0x0300b0b4UL) = 0x222222;	/* port F: the card's pins */
	REG(0x0300b0c8UL) = 0xaaa;
	REG(0x0300b0d0UL) = 0x1555;
	REG(0x0300184cUL) = 1u << 16 | 1;
	R(0x00) = 7;
	wait_us(1000);
	R(0x78) = 0;
	wait_us(10);
	R(0x78) = 1;
	wait_us(300);
	R(0x100) = 512u << 16 | 5;
	R(0x0c) = 0;
	clock(0x8000020e);		/* 24 MHz / 4 / 15 */
	wait_us(2000);
	command(0, 0, 1u << 15);
	wait_us(2000);
	must(command(8, 0x1aa, 0x140));
	do {
		wait_us(1000);
		must(command(55, 0, 0x140));
		must(command(41, 0x40300000, 0x40));
	} while (!(R(0x20) & 1u << 31));
	must(!(R(0x20) & 1u << 30));	/* block addresses, as every card we use */
	must(command(2, 0, 0x1c0));
	must(command(3, 0, 0x140));
	rca = R(0x20) & 0xffff0000;
#ifdef FROM_MEMORY
	/* The card has a new address now, and the note of the last real start still holds the old one. */
	if (REG(0x000200a0UL) == 0x31534342)
		REG(0x000200acUL) = rca >> 16;
#endif
	must(command(7, rca, 0x140));
	while (R(0x3c) & 1u << 9)
		;
	must(command(55, rca, 0x140));
	must(command(6, 2, 0x140));
	R(0x0c) = 1;
	clock(high_speed() ? 0x8100000b : 0x81000107);	/* 50 or 25 MHz */
}
