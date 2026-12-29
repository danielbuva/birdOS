// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Reading the card. The first stage has set the controller and the card up
 * (four lines, 50 MHz, selected) and has just read this program with them, so
 * there is nothing to set up again: the first command here is a read.
 *
 * The controller's own DMA fills RAM while the CPU unpacks. A failure is
 * never repeated here. boot.c restarts the unit instead. Only after failed starts
 * lock.c reads on, and card_open() then brings the controller and the card to rest.
 */
#include "boot.h"

#define MMC		0x04020000UL
#define GCTRL		(MMC + 0x00)
#define BLKSZ		(MMC + 0x10)
#define BYTECNT		(MMC + 0x14)
#define CMD		(MMC + 0x18)
#define ARG		(MMC + 0x1c)
#define RINT		(MMC + 0x38)
#define RESPONSE	(MMC + 0x20)
#define STATUS		(MMC + 0x3c)
#define STATUS_BUSY	(1u << 9)
#define DMAC		(MMC + 0x80)
#define DLBA		(MMC + 0x84)
#define IDST		(MMC + 0x88)
#define IDIE		(MMC + 0x8c)
#define FIFO		(MMC + 0x200)

#define GCTRL_RESET		(1u << 0)
#define GCTRL_FIFO_RESET	(1u << 1)
#define GCTRL_DMA_RESET		(1u << 2)
#define GCTRL_DMA		(1u << 5)
#define GCTRL_CPU		(1u << 31)

#define RINT_COMMAND		(1u << 2)
#define RINT_DATA		(1u << 3)
#define RINT_STOPPED		(1u << 14)
#define RINT_ERRORS		0xbfc2u

/* start, response, its CRC, data, wait for the last one; 18 also stops by itself */
#define READ_ONE		(0x80002340u | 17)
#define READ_MANY		(0x80003340u | 18)
#define STOP_NOW		(0x80004140u | 12)	/* in the middle of a read */
#define NEW_CLOCK		0x80202000u		/* no command: the reset has to learn the clock again */

/* What the card itself calls an error, as U-Boot's MMC_STATUS_MASK has it. */
#define CARD_ERRORS		(~0x0206bf7fu)

#define IDST_ERRORS		(1u << 2 | 1u << 4 | 1u << 5 | 1u << 9)

struct descriptor { u32 config, bytes, to, next; };
/* Small pieces, because a decoder may use a piece only when it is whole. 0.7 ms each. */
#define PIECE		0x4000UL
#define PIECES		4096		/* 64 MiB */
#define D_QUIET		(1u << 1)
#define D_LAST		(1u << 2)
#define D_FIRST		(1u << 3)
#define D_CHAIN		(1u << 4)
#define D_END		(1u << 5)
#define D_ERROR		(1u << 30)
#define D_OWN		(1u << 31)
/*
 * The controller can say it is done although the data never reached RAM. So the
 * last word of every piece holds this before the read, as in the first stage.
 * Nothing else would notice a FAT, a selector, a tree or an archive of the last
 * start that is still there.
 */
#define MARK		0xdeadb12d
static struct descriptor list[PIECES] NOINIT;

/* Cards pause for about 250 ms at times. Both limits end well before the watchdog. */
#define STALL		(1500 * TICKS_MS)
#define BUDGET		(8000 * TICKS_MS)
static u64 opened;

/*
 * A read failed. The card may still send it, and a PIO read finds the end of that one
 * in front of its own. As the first stage does: stop the card, then reset the
 * controller. Speed and width stay. What doesn't answer shows in the next read.
 */
static bool failed;

static int broken(void)
{
	failed = true;
	return BROKEN;
}

static void until(u64 address, u32 bits, bool set, u64 ms)
{
	u64 since = counter();

	while (!(readl(address) & bits) == set && counter() - since < ms * TICKS_MS)
		;
}

static void rest(void)
{
	writel(0, DMAC);
	setbits_le32(GCTRL, GCTRL_FIFO_RESET);
	writel(0xffffffff, RINT);
	writel(0, ARG);
	writel(STOP_NOW, CMD);
	until(RINT, RINT_COMMAND | RINT_ERRORS, true, 100);
	until(STATUS, STATUS_BUSY, false, 600);
	clrsetbits_le32(GCTRL, GCTRL_DMA, GCTRL_RESET | GCTRL_FIFO_RESET | GCTRL_DMA_RESET);
	until(GCTRL, GCTRL_RESET | GCTRL_FIFO_RESET | GCTRL_DMA_RESET, false, 10);
	writel(NEW_CLOCK, CMD);
	until(CMD, 1u << 31, false, 10);
	failed = false;
}

void card_open(void)
{
	if (failed)
		rest();
	opened = counter();
	writel(0xffffffff, RINT);
}

u64 card_opened(void)
{
	return opened;
}

void card_resume(u64 at)
{
	opened = at;
}

static void (*meanwhile)(void);

/* What this core does while a read that tells nobody of its pieces is on its way. */
void card_meanwhile(void (*work)(void))
{
	meanwhile = work;
}

static bool slow;

void card_slowly(bool slowly)
{
	slow = slowly;
}

static int late(u64 since)
{
	u64 now = counter();

	return now - since > STALL || now - opened > BUDGET;
}

static void command(u32 sector, u32 sectors)
{
	writel(SECTOR, BLKSZ);
	writel(sectors * SECTOR, BYTECNT);
	writel(sector, ARG);
	writel(sectors > 1 ? READ_MANY : READ_ONE, CMD);
}

/* What Linux reads too, when it takes a transfer over: tools/system/late-archive.patch. */
_Static_assert(sizeof(struct descriptor) == LIST_ENTRY, "one list for both");

static u32 *last_word(u64 to, u64 bytes, u32 piece, u64 size)
{
	u64 end = (piece + 1) * size;

	return (u32 *)(to + (end < bytes ? end : bytes)) - 1;
}

static void begin(struct descriptor *list, u32 sector, u64 to, u32 sectors, u64 size)
{
	u64 bytes = sectors * SECTOR;
	u32 pieces = (bytes + size - 1) / size, i;

	for (i = 0; i < pieces; i++) {
		u32 *last = last_word(to, bytes, i, size);
		u64 left = bytes - i * size;

		list[i].config = D_CHAIN | D_OWN | (i ? 0 : D_FIRST) |
				 (i == pieces - 1 ? D_LAST | D_END : D_QUIET);
		list[i].bytes = (left < size ? left : size) & 0xffff;	/* 0 is 64 KiB */
		list[i].to = (to + i * size) >> 2;
		list[i].next = i == pieces - 1 ? 0 : (u64)&list[i + 1] >> 2;
		*last = MARK;
		cache_write((u64)last, (u64)last + 4);
	}
	cache_write((u64)list, (u64)&list[pieces]);
	cache_drop(to, to + bytes);

	clrbits_le32(GCTRL, GCTRL_CPU);
	setbits_le32(GCTRL, GCTRL_DMA);
	setbits_le32(GCTRL, GCTRL_DMA_RESET);
	writel(1, DMAC);
	writel(0, IDIE);
	writel(readl(IDST), IDST);
	writel((u64)list >> 2, DLBA);
	writel(1u << 1 | 1u << 7, DMAC);
	command(sector, sectors);
}

/*
 * Start a read that Linux finishes. The controller needs nobody until its list
 * ends. The list lies in memory that the device tree reserves. Nothing here may
 * touch either from now on.
 */
int card_leave(u32 sector, u64 to, u32 sectors, u64 at)
{
	u64 since = counter();

	if (sectors < 2 || (to | at) & (LINE - 1))
		return ODD;
	begin((struct descriptor *)at, sector, to, sectors, LIST_PIECE);
	while (!(readl(RINT) & (RINT_COMMAND | RINT_ERRORS)))
		if (late(since))
			return BROKEN;
	return readl(RESPONSE) & CARD_ERRORS ? BROKEN : card_going();
}

int card_going(void)
{
	return readl(RINT) & RINT_ERRORS || readl(IDST) & IDST_ERRORS ? BROKEN : OK;
}

int card_read(u32 sector, u64 to, u32 sectors, arrived_fn *arrived)
{
	u64 bytes = sectors * SECTOR, seen = 0, since;
	u32 pieces = (bytes + PIECE - 1) / PIECE, closed = 0, whole = 0, i, rint, idst;
	u32 end = sectors > 1 ? RINT_STOPPED : RINT_DATA;

	if (!sectors || pieces > PIECES || to & (LINE - 1))
		return ODD;
	if (slow && !arrived)
		return card_read_slowly(sector, to, sectors);
	begin(list, sector, to, sectors, PIECE);
	if (arrived)
		arrived(0, bytes);

	since = counter();
	for (;;) {
		rint = readl(RINT);
		if (rint & RINT_ERRORS)
			return broken();
		while (closed < pieces) {
			u64 at = (u64)&list[closed];

			cache_drop(at, at + 1);
			if (readl(at) & D_ERROR)
				return broken();
			if (readl(at) & D_OWN)
				break;
			closed++;
			since = counter();
		}
		if (closed == pieces && (rint & end) && (rint & RINT_COMMAND))
			break;
		bird_panel_poll();
		if (meanwhile && !arrived)
			meanwhile();
		/*
		 * A closed piece whose mark is gone is in RAM. The last one waits
		 * for the end of the read, so that no error comes after it.
		 */
		for (; arrived && whole < closed && whole < pieces - 1; whole++) {
			u32 *last = last_word(to, bytes, whole, PIECE);

			cache_drop((u64)last, (u64)last + 4);
			if (*(volatile u32 *)last == MARK)
				break;
		}
		if (whole * PIECE > seen) {
			u64 now = whole * PIECE, there = closed * PIECE;

			cache_drop(to + seen, to + now);
			seen = now;
			arrived(seen, bytes - (there < bytes ? there : bytes));
		}
		if (late(since))
			return broken();
	}
	if (readl(IDST) & IDST_ERRORS || readl(RESPONSE) & CARD_ERRORS)
		return broken();
	writel(0, DMAC);
	setbits_le32(GCTRL, GCTRL_DMA_RESET);
	while (readl(GCTRL) & GCTRL_DMA_RESET)
		if (late(since))
			return broken();
	clrbits_le32(GCTRL, GCTRL_DMA);
	/* Only now nothing can go wrong any more. */
	rint = readl(RINT);
	idst = readl(IDST);
	if (rint & RINT_ERRORS || idst & IDST_ERRORS)
		return broken();
	writel(idst, IDST);
	writel(rint, RINT);
	/* The CPU may have fetched lines ahead of the controller. */
	cache_drop(to + seen, to + bytes);
	for (i = 0; i < pieces; i++)
		if (*last_word(to, bytes, i, PIECE) == MARK)
			return broken();
	if (arrived)
		arrived(bytes, 0);
	return OK;
}

/* The way the first stage reads. U-Boot comes in like this. */
int card_read_slowly(u32 sector, u64 to, u32 sectors)
{
	u32 *word = (u32 *)to, *last = word + sectors * SECTOR / 4;
	u32 end = sectors > 1 ? RINT_STOPPED : RINT_DATA, rint;
	u64 since;

	writel(0xffffffff, RINT);
	setbits_le32(GCTRL, GCTRL_FIFO_RESET);
	setbits_le32(GCTRL, GCTRL_CPU);
	command(sector, sectors);
	since = counter();
	while (word < last) {
		u32 status = readl(STATUS), waiting = status >> 17 & 0x3fff;

		if (readl(RINT) & RINT_ERRORS || late(since))
			return broken();
		if (status & 1u << 2)		/* empty */
			continue;
		if (!waiting && status & 1u << 3)	/* full */
			waiting = 32;
		for (; waiting && word < last; waiting--)
			*word++ = readl(FIFO);
		since = counter();
	}
	do {
		rint = readl(RINT);
		if (rint & RINT_ERRORS || late(since))
			return broken();
	} while (!(rint & end) || !(rint & RINT_COMMAND));
	if (readl(RESPONSE) & CARD_ERRORS)
		return broken();
	writel(0xffffffff, RINT);
	return OK;
}

#ifdef STRESS
void card_renew(void)
{
	opened = counter();
}
#endif
