// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * The card at 1.8 V and 100 or 150 MHz before the kernel is read. Off: only build.sh with
 * CARD18=1 has it, and then only a build whose selector says bird.card18=100 or =150.
 * docs/CARD_1V8.md, "Before Linux". An experiment.
 *
 * A card changes its voltage only right after a reset of its own, so the session that the
 * boot ROM opened ends here and another begins. A card that a restart left at 1.8 V needs only
 * the pins and the clock.
 *
 * The rule of tools/system/card-1v8.patch: the pins move only while the card holds its lines
 * low, or when the card itself has said that it is at 1.8 V already.
 *
 * A card that isn't heard well at the fast speed gets today's clock at 1.8 V, without a restart. Every
 * other failure after the first step that can't be taken back is a restart. The clock chip then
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
#define MEASURED	0x0300b348UL	/* bit 5: what the chip itself finds there, 1 for 1.8 V */
#define PORT_F		(1u << 5)

/*
 * What this handheld knows of its card: 0101, two bits of state, 26 bits of the card's number.
 * It outlasts a restart and a power off. Another card has another number and is asked anew.
 */
#define NOTE		0x07000120UL
#define NOTE_IS		0x50000000u
#define TRYING		(1u << 26)
#define NEVER		(2u << 26)	/* it can't, or it failed once */
#define RESTARTS	(3u << 26)	/* Linux was about to restart with this card at 1.8 V */
/*
 * How far the switch got, for whoever reads it after a restart: 0101, the step, bits 9 and 8 of the
 * controller's state, and its last 16 bits of news. Gone when the kernel has come whole.
 */
#define REACHED		0x07000124UL

static u32 seen;			/* RINT of the last command or read */

/* The counter after each step, for Linux to report. A step that was not taken stays zero. */
u64 card_steps[CARD_STEPS];
u32 card_again;
u32 card_switch[CARD_SWITCH];	/* us after command 11 was sent: its answer, low lines, no clock, 1.8 V, the clock, high lines */

static u32 step;

static void at(u32 n)
{
	step = n;
	writel(NOTE_IS | n << 20, REACHED);
}

static int broken(void)
{
	writel(NOTE_IS | step << 20 | (readl(STATUS) & (BUSY | D3_HIGH)) << 8 | (readl(RINT) & 0xffff), REACHED);
	return BROKEN;
}

static u32 us_since(u64 from)
{
	return (counter() - from) / TICKS_US;
}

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

/* Four times at most, as Linux asks these two. How often it took is told in bird,card-again. */
static int asked(u32 n, u32 arg, u32 flags)
{
	u32 i;

	for (i = 0; i < 4; i++) {
		if (command(n, arg, flags))
			return 1;
		card_again++;
		pause(200);
	}
	return 0;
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
	if (!clock(true))
		return 0;
	pause(100);
	return 1;
}

/* 64 bytes: the card's modes, or the pattern that shows how well it is heard. The processor reads them. */
static int block(u32 n, u32 arg, u32 *words, u32 ms)
{
	u64 since = counter();
	u32 got = 0;

	setbits_le32(GCTRL, 1u << 31 | 1u << 1);
	while (readl(GCTRL) & 1u << 1)
		if (counter() - since > 20 * TICKS_MS)
			return 0;
	writel(64, R(0x10));
	writel(64, R(0x14));
	if (!command(n, arg, READING))
		return 0;
	while (got < 16 || !(readl(RINT) & 1u << 3)) {
		if (readl(RINT) & (ERRORS | STARVED) || counter() - since > ms * TICKS_MS)
			return 0;
		if (got < 16 && !(readl(STATUS) & 1u << 2))
			words[got++] = readl(FIFO);
	}
	return 1;
}

static int modes(u32 arg, u32 *words)
{
	return block(6, arg, words, 200);
}

/* Bits 2 to 4 of byte 13: a card has these modes only at 1.8 V. */
static u32 fast_modes(const u32 *words)
{
	return words[3] >> 8 & 0x1c;
}

static int pins(void)
{
	u64 since;

	/* The supply first, and time to fall: the pins must never expect less than they get. */
	clrbits_le32(SELECT, 1);
	pause(2000);
	if (readl(SELECT) & 1)
		return 0;
	setbits_le32(FED, PORT_F);
	since = counter();
	while (!(readl(FED) & PORT_F) || !(readl(MEASURED) & PORT_F))
		if (counter() - since > TICKS_MS)
			return 0;
	return 1;
}

/* After command 11 the card holds all lines low. The two bits needn't say it both. */
static int lines_low(void)
{
	return (readl(STATUS) & (BUSY | D3_HIGH)) != D3_HIGH;
}

static int ready(void)
{
	u64 since = counter();

	while (lines_low())
		if (counter() - since > 100 * TICKS_MS)
			return 0;
	return 1;
}

static u32 slow_timing, slow_drive, slow_sample, slow_room;

/* What Linux is told: the clock in MHz and the controller's words for ordinary speed, in the order of its registers. */
void card_words(int mhz, u32 words[5])
{
	words[0] = mhz;
	words[1] = slow_timing;
	words[2] = slow_drive;
	words[3] = slow_sample;
	words[4] = slow_room;
}

/* The point where answers are read. As tools/system/card-1v8.patch does it. The clock is off meanwhile. */
static int point(u32 source, u32 phase, u32 delay)
{
	u32 timing = slow_timing & ~(1u << 31 | 3u << 8 | 3u << 4);

	if (!clock(false))
		return 0;
	writel(source, SOURCE);
	writel((slow_drive & ~(1u << 17)) | 1u << 16, DRIVE);
	writel(timing | phase << 8 | phase << 4, TIMING);
	writel(timing | phase << 8 | phase << 4 | 1u << 31, TIMING);
	writel(1u << 7 | delay, SAMPLE);
	writel(512u << 16 | 1, ROOM);
	return clock(true);
}

/*
 * Is the card heard there? First its own answer for this question, the hardest pattern. Then a part of what this start
 * needs anyway: thousands of clocks on each line, and each 512 bytes have a checksum on each of the four.
 * The card has to be done with it before the point moves.
 */
static int fits(u32 source, u32 phase, u32 delay, int (*part)(u32 side), u32 side)
{
	u32 words[16];

	if (!point(source, phase, delay))
		return 0;
	writel(64u << 16 | 1, ROOM);
	if (!block(19, 0, words, 5))
		return 0;
	writel(512u << 16 | 1, ROOM);
	return part(side) && ready();
}

/* Not at this speed. The card stays at 1.8 V, which it can't leave, and gets today's clock. */
static int slower(void)
{
	u32 words[16];
	u64 since = counter();

	/* The controller may still wait for a block that it could not read. The card finishes what it sends. */
	setbits_le32(GCTRL, 7);
	while (readl(GCTRL) & 7)
		if (counter() - since > 20 * TICKS_MS)
			return 0;
	pause(3000);
	if (!clock(false))
		return 0;
	writel(slow_drive, DRIVE);
	writel(slow_timing & ~(1u << 31), TIMING);
	writel(slow_timing | 1u << 31, TIMING);
	writel(slow_sample, SAMPLE);
	writel(slow_room, ROOM);
	writel(MHZ_25, SOURCE);
	return clock(true) && ready() && modes(0x80fffff1, words) && (words[4] & 15) == 1 && rate(MHZ_50);
}

/*
 * From a card at 1.8 V, selected, four lines, to its fast mode. There is one point for every card, and
 * nothing is searched or remembered: at every start the card has to be heard there and well to both
 * sides of it (nobody has measured how long one of the 64 steps is). Another card, a warmer one or an older
 * one is asked the same. The point itself is proven by the rest of the kernel.
 * Returns the clock, 50 if it doesn't fit, or BROKEN.
 */
static int fast(u32 mhz, int (*part)(u32 side))
{
	u32 words[16], mode = mhz == 150 ? 3 : 2, phase = mhz == 150, source = mhz == 150 ? MHZ_150 : MHZ_100;

	at(13);
	slow_timing = readl(TIMING);
	slow_drive = readl(DRIVE);
	slow_sample = readl(SAMPLE);
	slow_room = readl(ROOM);
	if (modes(0x80fffff0 | mode, words) && (words[4] & 15) == mode && CARD_STAMP(3) && fits(source, phase, 32 - 24, part, 0) &&
	    CARD_STAMP(4) && fits(source, phase, 32 + 24, part, 1) && point(source, phase, 32)) {
		at(15);			/* what fails from here on is a read */
		return mhz;
	}
	at(14);
	return slower() ? 50 : broken();
}

/* At 1.8 V from here on, whatever its speed. A card that doesn't fit isn't asked again. */
static int noted(int mhz, u32 note)
{
	if (mhz == 50)
		writel(note | NEVER, NOTE);
	return mhz;
}

/*
 * RCA: the card's address, and the new one afterwards. PART reads something at the new speed, another part for each side,
 * says whether it came whole, and leaves the card and the controller without a read. Returns the clock in MHz, 0 if all is as it was, or BROKEN.
 */
int card_faster(u32 mhz, u32 *rca, int (*part)(u32 side))
{
	u32 words[16], answer = 0, note, i;
	u64 since;

	card_steps[0] = counter();
	at(1);
	/* Who is it? Its number is asked only while it isn't selected. */
	if (!command(7, 0, 0) || !command(10, *rca << 16, NUMBER))
		return broken();
	note = readl(RESPONSE) ^ readl(RESPONSE + 4) ^ readl(RESPONSE + 8) ^ readl(RESPONSE + 12);
	note = NOTE_IS | ((note ^ note >> 26) & 0x03ffffff);
	if (!command(7, *rca << 16, ANSWER) || !ready())
		return broken();
	if (readl(NOTE) == (note | NEVER))
		return 0;
	if (readl(NOTE) == (note | TRYING)) {
		writel(note | NEVER, NOTE);
		return 0;
	}
	at(2);
	if (!modes(0x00ffffff, words))
		return broken();
	/*
	 * It is back at 3.3 V, so its power was off since then. Nobody switches off in the middle of a restart
	 * but from a dark screen: the ROM can't read this card at 1.8 V.
	 */
	if (readl(NOTE) == (note | RESTARTS) && !fast_modes(words)) {
		writel(note | NEVER, NOTE);
		return 0;
	}
	writel(note | TRYING, NOTE);
	if (readl(NOTE) != (note | TRYING))
		return 0;
	if (fast_modes(words)) {		/* a restart left it at 1.8 V */
		at(3);
		(void)CARD_STAMP(1);
		if (!clock(false) || !pins())
			return broken();
		pause(100);
		(void)CARD_STAMP(2);
		return clock(true) && ready() ? noted(fast(mhz, part), note) : broken();
	}

	/* From here on the card begins anew. Linux gives it 1 ms after command 0. Here command 8 is asked again until then. */
	card_steps[1] = counter();
	at(4);
	if (!rate(KHZ_400))
		return broken();
	command(0, 0, CLOCKS_FIRST);
	at(5);
	if (!asked(8, 0x1aa, ANSWER) || (readl(RESPONSE) & 0xfff) != 0x1aa)
		return broken();
	since = card_steps[2] = counter();
	at(6);
	while (!(answer & 1u << 31)) {
		if (counter() - since > 1000 * TICKS_MS)
			return broken();
		/* It may miss one while it wakes up. */
		if (command(55, 0, ANSWER) && command(41, 0x41300000, NO_SUM))
			answer = readl(RESPONSE);
		bird_panel_poll();
	}
	card_steps[3] = counter();
	if (!(answer & 1u << 30))
		return broken();
	if (answer & 1u << 24) {
		u64 from = counter(), off;

		at(7);
		if (!command(11, 0, ANSWER) || readl(RESPONSE) & (1u << 22 | 1u << 19))
			return broken();
		card_switch[0] = us_since(from);
		at(8);
		since = counter();
		while (!lines_low())
			if (counter() - since > 5 * TICKS_MS)
				return broken();	/* it said yes and does nothing: the pins stay */
		card_switch[1] = us_since(from);
		at(9);
		if (!clock(false))
			return broken();
		off = counter();
		card_switch[2] = us_since(from);
		if (!pins())
			return broken();
		card_switch[3] = us_since(from);
		while (counter() - off < 5100 * TICKS_US)	/* 5 ms at least, whatever the pins took of it */
			bird_panel_poll();
		at(10);
		if (!clock(true))
			return broken();
		card_switch[4] = us_since(from);
		pause(1000);			/* it lets go of the lines within 1 ms, and may not listen before */
		if (!ready())
			return broken();
		card_switch[5] = us_since(from);
	} else {				/* it can't. Never asked again, and today's speed */
		mhz = 0;
		writel(note | NEVER, NOTE);
	}
	card_steps[4] = counter();
	at(11);
	if (!asked(2, 0, NUMBER))
		return broken();
	at(16);
	if (!asked(3, 0, ANSWER))
		return broken();
	*rca = readl(RESPONSE) >> 16;
	at(12);
	if (!rate(MHZ_25) || !command(7, *rca << 16, ANSWER) || !ready() ||
	    !command(55, *rca << 16, ANSWER) || !command(6, 2, ANSWER))
		return broken();
	writel(1, WIDTH);
	card_steps[5] = counter();
	if (mhz)
		return noted(fast(mhz, part), note);
	for (i = 0; i < 16; i++)
		words[i] = 0;
	return modes(0x80fffff1, words) && (words[4] & 15) == 1 && rate(MHZ_50) ? 0 : broken();
}

/* The kernel has come whole at the new speed. */
void card_proven(void)
{
	if ((readl(NOTE) & (0xf0000000 | TRYING | NEVER)) == (NOTE_IS | TRYING))
		writel(0, NOTE);
	writel(0, REACHED);
}
