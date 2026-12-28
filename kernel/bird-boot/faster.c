// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * The card at 1.8 V and 100 or 150 MHz before the kernel is read. Off: only build.sh with
 * CARD18=1 has it, and then only a build whose selector says bird.card18=100 or =150.
 * docs/CARD_1V8.md, "Before Linux". No handheld has run this.
 *
 * A card changes its voltage only right after a reset of its own, so the session that the
 * boot ROM opened ends here and another begins. A card that a restart left at 1.8 V needs only
 * the pins and the clock.
 *
 * The rule of tools/system/card-1v8.patch: the pins move only while the card holds its lines
 * low, or when the card itself has said that it is at 1.8 V already.
 *
 * Every failure after the first step that can't be taken back is a restart. The clock chip then
 * holds a note with this card's number, and nobody asks this card again until the note is
 * cleared. After an unfinished start nothing is asked either. ROM and loader read a card at
 * 1.8 V with pins at 3.3 V, or the handheld needs a real power off.
 */
#include "boot.h"

#define MMC		0x04020000UL
#define R(o)		(MMC + (o))
#define GCTRL		R(0x00)
#define CLOCK		R(0x04)
#define WIDTH		R(0x0c)
#define CMD		R(0x18)
#define ARG		R(0x1c)
#define RESPONSE	R(0x20)
#define RINT		R(0x38)
#define STATUS		R(0x3c)
#define TIMING		R(0x5c)
#define ROOM		R(0x100)	/* a read begins only when a whole block fits */
#define DRIVE		R(0x140)
#define SAMPLE		R(0x144)
#define FIFO		R(0x200)

#define ERRORS		0xbbc2u
#define STARVED		(1u << 10)	/* when reading */
#define BUSY		(1u << 9)	/* D0 is low */
#define D3_HIGH		(1u << 8)

#define ANSWER		0x140u		/* 48 bits with a checksum */
#define NUMBER		0x1c0u		/* 136 bits */
#define NO_SUM		0x040u
#define CLOCKS_FIRST	(1u << 15)
#define READING		0x2340u

#define SOURCE		0x03001830UL
#define KHZ_400		0x8000020eu
#define MHZ_25		0x8100010bu
#define MHZ_50		0x8100000bu
#define MHZ_100		0x81000005u
#define MHZ_150		0x81000003u

#define FED		0x0300b340UL	/* bit 5: port F's pins expect 1.8 V */
#define SELECT		0x0300b350UL	/* bit 0: port F gets 3.3 V, else 1.8 */
#define PORT_F		(1u << 5)

/*
 * What this handheld knows of its card: 0101, two bits of state, 26 bits of the card's number.
 * It outlasts a restart and a power off. Another card has another number and is asked anew.
 */
#define NOTE		0x07000120UL
#define NOTE_IS		0x50000000u
#define TRYING		(1u << 26)
#define NEVER		(2u << 26)	/* it can't, or it failed once */

static u32 seen;			/* RINT of the last command or read */

/* The counter after each step, for Linux to report. A step that was not taken stays zero. */
u64 card_steps[CARD_STEPS];

static void pause(u32 us)
{
	u64 since = counter();

	while (counter() - since < us * TICKS_US)
		bird_panel_poll();
}

static int command(u32 n, u32 arg, u32 flags)
{
	u64 since = counter();

	writel(0xffffffff, RINT);
	writel(arg, ARG);
	writel(1u << 31 | flags | n, CMD);
	while (!((seen = readl(RINT)) & (1u << 2 | ERRORS)))
		if (counter() - since > 20 * TICKS_MS)
			return 0;
	return !(seen & ERRORS);
}

/* D0 is passed over, since the card may hold it low. */
static int clock(bool on)
{
	u64 since = counter();

	writel(1u << 31 | (u32)on << 16, CLOCK);
	writel(1u << 31 | 1u << 21 | 1u << 13, CMD);
	while (readl(CMD) & 1u << 31)
		if (counter() - since > 20 * TICKS_MS)
			return 0;
	writel((u32)on << 16, CLOCK);
	writel(0xffffffff, RINT);
	return 1;
}

static int rate(u32 source)
{
	if (!clock(false))
		return 0;
	writel(source, SOURCE);
	return clock(true);
}

/* 64 bytes of the card's modes. The processor reads them. */
static int modes(u32 arg, u32 *words)
{
	u64 since = counter();
	u32 got = 0;

	setbits_le32(GCTRL, 1u << 31 | 1u << 1);
	while (readl(GCTRL) & 1u << 1)
		if (counter() - since > 20 * TICKS_MS)
			return 0;
	writel(64, R(0x10));
	writel(64, R(0x14));
	if (!command(6, arg, READING))
		return 0;
	while (got < 16 || !(readl(RINT) & 1u << 3)) {
		if (readl(RINT) & (ERRORS | STARVED) || counter() - since > 200 * TICKS_MS)
			return 0;
		if (got < 16 && !(readl(STATUS) & 1u << 2))
			words[got++] = readl(FIFO);
	}
	return 1;
}

/* Bits 2 to 4 of byte 13: a card has these modes only at 1.8 V. */
static u32 fast_modes(const u32 *words)
{
	return words[3] >> 8 & 0x1c;
}

static int pins(void)
{
	/* The supply first, and time to fall: the pins must never expect less than they get. */
	clrbits_le32(SELECT, 1);
	pause(2000);
	if (readl(SELECT) & 1)
		return 0;
	setbits_le32(FED, PORT_F);
	asm volatile("dsb sy");
	return !!(readl(FED) & PORT_F);
}

static int ready(void)
{
	u64 since = counter();

	while ((readl(STATUS) & (BUSY | D3_HIGH)) != D3_HIGH)
		if (counter() - since > 100 * TICKS_MS)
			return 0;
	return 1;
}

/* As tools/system/card-1v8.patch does it. The clock is off meanwhile. */
static int point(u32 source, u32 phase, u32 delay)
{
	u32 timing = readl(TIMING) & ~(1u << 31 | 3u << 8 | 3u << 4);

	if (!clock(false))
		return 0;
	writel(source, SOURCE);
	clrsetbits_le32(DRIVE, 1u << 17, 1u << 16);
	writel(timing | phase << 8 | phase << 4, TIMING);
	writel(timing | phase << 8 | phase << 4 | 1u << 31, TIMING);
	writel(1u << 7 | delay, SAMPLE);
	writel(512u << 16 | 1, ROOM);
	return clock(true);
}

/* From a card at 1.8 V, selected, four lines, to its fast mode. */
static int fast(u32 mhz)
{
	u32 words[16], mode = mhz == 150 ? 3 : 2;

	if (!modes(0x80fffff0 | mode, words) || (words[4] & 15) != mode)
		return 0;
	/* One point for every card: the middle of what the standard promises. A read says if it is right. */
	return mode == 3 ? point(MHZ_150, 1, 32) : point(MHZ_100, 0, 32);
}

/* RCA: the card's address, and the new one afterwards. Returns the clock in MHz, 0 if all is as it was, or BROKEN. */
int card_faster(u32 mhz, u32 *rca)
{
	u32 words[16], answer = 0, note, i;
	u64 since;

	card_steps[0] = counter();
	/* Who is it? Its number is asked only while it isn't selected. */
	if (!command(7, 0, 0) || !command(10, *rca << 16, NUMBER))
		return BROKEN;
	note = readl(RESPONSE) ^ readl(RESPONSE + 4) ^ readl(RESPONSE + 8) ^ readl(RESPONSE + 12);
	note = NOTE_IS | ((note ^ note >> 26) & 0x03ffffff);
	if (!command(7, *rca << 16, ANSWER) || !ready())
		return BROKEN;
	if (readl(NOTE) == (note | NEVER))
		return 0;
	if (readl(NOTE) == (note | TRYING)) {
		writel(note | NEVER, NOTE);
		return 0;
	}
	if (!modes(0x00ffffff, words))
		return BROKEN;
	writel(note | TRYING, NOTE);
	if (readl(NOTE) != (note | TRYING))
		return 0;
	if (fast_modes(words)) {		/* a restart left it at 1.8 V */
		if (!clock(false) || !pins())
			return BROKEN;
		pause(100);
		return clock(true) && ready() && fast(mhz) ? (int)mhz : BROKEN;
	}

	/* From here on the card begins anew. */
	card_steps[1] = counter();
	if (!rate(KHZ_400))
		return BROKEN;
	command(0, 0, CLOCKS_FIRST);
	pause(50);
	if (!command(8, 0x1aa, ANSWER) || (readl(RESPONSE) & 0xfff) != 0x1aa)
		return BROKEN;
	since = card_steps[2] = counter();
	while (!(answer & 1u << 31)) {
		if (counter() - since > 1000 * TICKS_MS)
			return BROKEN;
		if (!command(55, 0, ANSWER) || !command(41, 0x41300000, NO_SUM))
			return BROKEN;
		answer = readl(RESPONSE);
	}
	card_steps[3] = counter();
	if (!(answer & 1u << 30))
		return BROKEN;
	if (answer & 1u << 24) {
		if (!command(11, 0, ANSWER) || readl(RESPONSE) & (1u << 22 | 1u << 19))
			return BROKEN;
		since = counter();
		while (!(readl(STATUS) & BUSY))
			if (counter() - since > 5 * TICKS_MS)
				return BROKEN;		/* it said yes and does nothing: the pins stay */
		if (!clock(false) || !pins())
			return BROKEN;
		pause(3100);			/* 5 ms at least, with the two in pins() */
		if (!clock(true) || !ready())
			return BROKEN;
	} else {				/* it can't. Never asked again, and today's speed */
		mhz = 0;
		writel(note | NEVER, NOTE);
	}
	card_steps[4] = counter();
	if (!command(2, 0, NUMBER) || !command(3, 0, ANSWER))
		return BROKEN;
	*rca = readl(RESPONSE) >> 16;
	if (!rate(MHZ_25) || !command(7, *rca << 16, ANSWER) || !ready() ||
	    !command(55, *rca << 16, ANSWER) || !command(6, 2, ANSWER))
		return BROKEN;
	writel(1, WIDTH);
	card_steps[5] = counter();
	if (mhz)
		return fast(mhz) ? (int)mhz : BROKEN;
	for (i = 0; i < 16; i++)
		words[i] = 0;
	return modes(0x80fffff1, words) && (words[4] & 15) == 1 && rate(MHZ_50) ? 0 : BROKEN;
}

/* The kernel has come whole at the new speed. */
void card_proven(void)
{
	if ((readl(NOTE) & (0xf0000000 | TRYING | NEVER)) == (NOTE_IS | TRYING))
		writel(0, NOTE);
}
