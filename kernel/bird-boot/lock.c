// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * The first part of bird-boot: count this start, read the selector, let the rest
 * start Linux, and U-Boot or a restart when that can't. step.c decides, this does it.
 *
 * The rest is boot.c. It is either in this program (today), or with TWO_PARTS a file
 * START of the build itself (agreement.h). Then this part is what the loader keeps for
 * good, so it knows as little about a build as it can: the line that names the kernel.
 */
#include "boot.h"
#include "uboot.h"		/* where build.sh put U-Boot, and its checksum */

#ifndef SELECTOR
#define SELECTOR	"/extlinux/extlinux.conf"
#endif

/*
 * The other selector, in the same form. During an update it names the new build
 * while SELECTOR still names the old one. Otherwise both say the same.
 */
#define SECOND		"/extlinux/trial.conf"
/*
 * Names only a build that has run, and is absent today (step_spare()). trial.conf
 * can't serve: it may name one that was never tried or failed.
 */
#ifndef SPARE
#define SPARE		"/extlinux/spare.conf"
#endif
#define TRIAL		0x0700011cUL	/* trial_step() */

#define LED_PIN		12		/* port I: the green power light */
#define PORT_I		(SUNXI_PIO_BASE + 8 * 0x24)

/* The wake from a deeper sleep and the first stage's own count. Both are over when this runs. */
#define FIRST_STAGE_WORD 0x07000104UL

#define TREE_FOUND	0xedfe0dd0u	/* told.tree: BL31 had its tree behind this program */

static u8 text[4096] NOINIT;	/* the selector */
static char kernel[256 + 6] NOINIT;	/* what it names. START lies beside it */
static bool on_trial;		/* this start is a new build's one try */
static struct start_told told = { .version = AGREED_VERSION, .bytes = sizeof(told) };

/*
 * Above the count: how many starts in a row ended while this part read the card, by
 * an exception or in a loop. The count itself stands still there, so without this a
 * program error in a read would come back for ever. Reads that fail are no such end.
 * One can be a person who switches off. After two the selectors and START are left
 * out, and U-Boot's own read may end three times before the light says it. That
 * clears the word, so the next switch-on has all tries again. U-Boot's first write
 * takes the marks away, so one that ends before that counts here too.
 */
#define ENDED_READING	0x10u
#define ENDED_TWICE	(2 * ENDED_READING)
#define ENDED_FIVE	(5 * ENDED_READING)

static u32 counted(void)
{
	u32 count = readl(COUNT);

	return (count & ~0xffu) == COUNT_MAGIC ? count & 0xff : 0;
}

static u32 unfinished(void)
{
	return counted() % ENDED_READING;
}

/* The clock chip doesn't keep what is written, so nothing may restart by itself. */
static bool uncounted;

static void unwatched(void)
{
	uncounted = true;
	writel(0, WATCHDOG + 0x18);
}

/* All 16 s again: what came before took some of them. */
static void more_time(void)
{
	if (!uncounted)
		watchdog(WATCHDOG_16S);
}

/* This start may end in the read that comes now. */
static void mark(void)
{
	u32 word = COUNT_MAGIC | (counted() + ENDED_READING);

	writel(word, COUNT);
	if (readl(COUNT) != word)
		unwatched();
}

/* Has the clock chip kept it? */
static bool write_count(struct step step)
{
	if (!step.write)
		return true;
	writel(COUNT_MAGIC | step.count, COUNT);
	return readl(COUNT) == (COUNT_MAGIC | step.count);
}

static void __attribute__((noreturn)) restart(void)
{
	watchdog(WATCHDOG_HALF_S);
	for (;;)
		;
}

/*
 * Nothing starts. Only a person helps now, so it blinks. After a minute it switches
 * off, for the battery, and a press of the power button tries everything again. Not
 * if BL31 found no tree: it knows no power chip then.
 */
static void __attribute__((noreturn)) stop(void)
{
	u64 since = counter();

	writel(0, WATCHDOG + 0x18);
	for (;;) {
		clrsetbits_le32(PORT_I + 0x10, 1u << LED_PIN,
				(counter() / (250 * TICKS_MS) & 1) << LED_PIN);
		if (told.tree == TREE_FOUND && counter() - since > 60000 * TICKS_MS)
			power_off();
	}
}

/*
 * The step's count is written when U-Boot is there, not before: a restart in
 * this read must not come back to the kernel that led here.
 */
static void __attribute__((noreturn)) uboot(struct step step)
{
	u32 crc = ~0u, sectors = (UBOOT_BYTES + SECTOR - 1) / SECTOR, i, k;
	const u8 *at = (const u8 *)UBOOT_COPY;
	u32 marks;

	if (counted() >= ENDED_FIVE) {
		step = step_no_way(unfinished());
		if (write_count(step) && step.next == NEXT_RESTART)
			restart();
		stop();
	}
	more_time();
	mark();
	card_open();		/* a time limit of its own */
	if (!card_read_slowly(UBOOT_SECTOR, UBOOT_COPY, sectors)) {
		for (i = 0; i < UBOOT_BYTES; i++)
			for (crc ^= at[i], k = 0; k < 8; k++)
				crc = crc >> 1 ^ (crc & 1 ? 0xedb88320u : 0);
		if (~crc == UBOOT_CRC) {
			marks = counted() - unfinished();
			if (step.write)
				writel(COUNT_MAGIC | marks | step.count, COUNT);
			go(BASE, 0, BASE, UBOOT_COPY, sectors * SECTOR, 0);
		}
	}
	step = step_no_uboot(unfinished());
	if (write_count(step) && step.next == NEXT_RESTART)
		restart();
	stop();
}

#define EDITED	1	/* a person's, in a form that U-Boot may read and this does not */

static bool start_due;		/* step_spare() */
static const char *const names[] = { SELECTOR, SECOND, SPARE };	/* by told.which */

/* One selector, and the kernel that it names. */
static int selector_take(const char *name)
{
	struct file file;
	int err = file_find(name, &file);

	if (err)
		return err;
	if (file.bytes > sizeof(text))
		return EDITED;
	if ((err = file_read(&file, (u64)text, NULL)))
		return err;
	told.selector_bytes = file.bytes;
	start_due = choice_word((char *)text, file.bytes, "bird.start=1");
	if (choice_kernel((char *)text, file.bytes, kernel))
		return choice_edited((char *)text, file.bytes) ? EDITED : ODD;
	return OK;
}

/*
 * spare: the build in SPARE, not the one that this start should read.
 * What was read of the folders goes along.
 */
static int selector_read(bool spare)
{
	int err;

	card_open();
	if ((err = files_open()))
		return err;
	/* One that is gone, empty or knows of no kernel, as a cut can leave it: the other one says what to start. */
	start_due = false;
	told.which = spare ? 2 : on_trial;
	err = selector_take(names[told.which]);
	if (!spare && step_other(told.unfinished, err)) {
		if (err == BROKEN) {
			more_time();
			card_open();
		}
		told.which = !told.which;
		err = selector_take(names[told.which]);
	}
	if (err) {
		start_due = err == ODD;
		return err;
	}
	told.opened = card_opened();
	told.selector = (u64)text;
	told.chosen = counter();
	files_give(&told);
	return OK;
}

#ifdef TWO_PARTS
/* card.c asks while it waits. START wakes the panel, not this part. */
void bird_panel_poll(void)
{
}

static u32 crc32(u64 at, u64 end)
{
	u32 crc = ~0u;

	for (; at + 8 <= end; at += 8)
		asm("crc32x %w0, %w0, %1" : "+r" (crc) : "r" (*(const u64 *)at));
	for (; at < end; at++)
		asm("crc32b %w0, %w0, %w1" : "+r" (crc) : "r" (*(const u8 *)at));
	return ~crc;
}

/* START lies beside the kernel. */
static int start_read(bool spare)
{
	const struct start_head *head = (const void *)START_PLACE;
	char *name = kernel, *at;
	struct file file;
	int err;

	if ((err = selector_read(spare)))
		return err;
	for (at = kernel; *at; at++)
		if (*at == '/')
			name = at + 1;
	memcpy(name, "START", 6);
	if ((err = file_find(kernel, &file)))
		return err;
	if (file.bytes < START_HEAD || file.bytes > START_ROOM)
		return ODD;
	if ((err = file_read(&file, START_PLACE, NULL)))
		return err;
	if (head->magic != START_MAGIC || head->bytes != file.bytes || head->version > AGREED_VERSION ||
	    head->entry < START_PLACE + START_HEAD || head->entry >= START_PLACE + file.bytes || head->entry & 3 ||
	    crc32(START_PLACE + 8, START_PLACE + file.bytes) != head->sum)
		return ODD;
	/* The slow way leaves it in the cache. */
	cache_write(START_PLACE, START_PLACE + file.bytes);
	asm volatile("ic iallu; dsb sy; isb");
	files_give(&told);
	return OK;
}

static bool head_alone(void)
{
	return ((const struct start_head *)START_PLACE)->flags & START_ALONE;
}

static int start(void)
{
	return ((start_fn *)((const struct start_head *)START_PLACE)->entry)(&told);
}
#else
#define start_read(spare)	selector_read(spare)
#define head_alone()	false
#define start()		start_linux(&told)
#endif

/* Can U-Boot not start this build? It reads SELECTOR only, which during a try names the old one. */
static bool start_alone(void)
{
	return head_alone() || (told.which && !on_trial);
}

/*
 * Which selector does this start read? Moves the trial's word on before anything
 * of the new build runs. A word that does not take the change is no trial:
 * it would be tried at every start.
 */
static int which_build(void)
{
	u32 word = readl(TRIAL), next = word;
	int which = trial_step(&next);

	if (which == TRIAL_NONE)
		return which;
	writel(next, TRIAL);
	return readl(TRIAL) == next ? which : TRIAL_NONE;
}

/*
 * Is there a spare build with a whole START, and does the count now say that it
 * was used? If not, all goes on as without one: no wait, no restart.
 */
static bool spare_take(void)
{
#ifdef TWO_PARTS
	int err;

	more_time();
	card_slowly(true);
	err = start_read(true);
	card_slowly(false);
	return err == OK && write_count(step_count_spare());
#else
	return false;
#endif
}

/* The build that this start is for. It comes back with what to do instead. */
static struct step build_take(u32 count, u32 tree)
{
	struct step step;
	bool alone;
	int err;

#ifndef TWO_PARTS
	if (count)
		return step_read(count, ODD, false);
#endif
	/*
	 * Without the tree behind this program BL31 found no power chip, and the
	 * unit could not be switched off. The read that lost it may work next time.
	 */
	card_slowly(count);
	err = tree == TREE_FOUND || count ? start_read(false) : BROKEN;
	card_slowly(false);
	on_trial = on_trial && told.which;	/* without a selector of its own the old build starts */
	alone = err == OK && start_alone();
	step = step_read(count, err == EDITED ? ODD : err, alone);
	if (on_trial)
		step = step_try(step);
	else if (step_spare(err, start_due) && spare_take())
		return step_back_spare(start());
	if (step.next != NEXT_START)
		return step;
	if (!write_count(step))
		stop();
	step = step_back(start(), alone);
	return on_trial ? step_try(step) : step;
}

void __attribute__((noreturn)) boot(u64 entered, u32 tree)
{
	int which = which_build(), err;
	/* A count from before neither uses up a try nor sends the start after a failed one to U-Boot. */
	u32 word = which == TRIAL_NONE ? counted() : 0, count = word % ENDED_READING;
	struct step step;

	setbits_le32(PORT_I + 0x10, 1u << LED_PIN);
	clrsetbits_le32(PORT_I + 4, 0xfu << (LED_PIN % 8 * 4), SUNXI_GPIO_OUTPUT << (LED_PIN % 8 * 4));
	uncounted = false;
	/* U-Boot began with a count of 0 and ended before it wrote its own. */
	if (word && !count) {
		count = 1;
		writel(COUNT_MAGIC | ++word, COUNT);
	}
	on_trial = which == TRIAL_NEW;
	told.entered = entered;
	told.tree = tree;
	told.unfinished = count;
	step = step_begin(count);
	if (!write_count(step)) {
		/* A try has to end by itself. Its own word did take the change, so this happens once. */
		if (on_trial)
			restart();
		/* Without a count that works a restart could loop for ever. */
		unwatched();
		writel(0, FIRST_STAGE_WORD);
		card_slowly(true);
		err = start_read(false);
		card_slowly(false);
		step = step_uncounted(err, err == OK && start_alone());
		/* The card is quiet only after ODD. */
		if (step.next == NEXT_START && start() != ODD)
			stop();
		uboot(step);
	}
	more_time();
	if ((step.next == NEXT_LOOK || step.next == NEXT_SPARE) && word < ENDED_TWICE)
		mark();
	/* From here on this part counts. Until here the first stage does, and checks what it reads the next time. */
	writel(0, FIRST_STAGE_WORD);
	if (step.next == NEXT_STOP)
		stop();
	if (step.next == NEXT_UBOOT || word >= ENDED_TWICE)
		uboot(step);
	if (step.next != NEXT_SPARE)
		step = build_take(count, tree);
	else if (spare_take())
		step = step_back_spare(start());
	else
		step = step_no_spare();
	if (step.next == NEXT_UBOOT)
		uboot(step);
	if (!write_count(step) || step.next == NEXT_STOP)
		stop();
	restart();
}
