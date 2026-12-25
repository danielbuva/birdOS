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
#define TRIAL		0x0700011cUL	/* trial_step() */

#define LED_PIN		12		/* port I: the green power light */
#define PORT_I		(SUNXI_PIO_BASE + 8 * 0x24)

/* The wake from a deeper sleep and the first stage's own count. Both are over when this runs. */
#define FIRST_STAGE_WORD 0x07000104UL

static u8 text[4096] NOINIT;	/* the selector */
static char kernel[256 + 6] NOINIT;	/* what it names. START lies beside it */
static bool on_trial;		/* this start is a new build's one try */
static struct start_told told = { .version = AGREED_VERSION, .bytes = sizeof(told) };

static u32 unfinished(void)
{
	u32 count = readl(COUNT);

	return (count & ~0xffu) == COUNT_MAGIC ? count & 0xff : 0;
}

static void write_count(struct step step)
{
	if (step.write)
		writel(COUNT_MAGIC | step.count, COUNT);
}

static void __attribute__((noreturn)) restart(void)
{
	watchdog(WATCHDOG_HALF_S);
	for (;;)
		;
}

/* Nothing starts. Only a person helps now, so it blinks. */
static void __attribute__((noreturn)) stop(void)
{
	writel(0, WATCHDOG + 0x18);
	for (;;)
		clrsetbits_le32(PORT_I + 0x10, 1u << LED_PIN,
				(counter() / (250 * TICKS_MS) & 1) << LED_PIN);
}

/*
 * The step's count is written when U-Boot is there, not before: a restart in
 * this read must not come back to the kernel that led here.
 */
static void __attribute__((noreturn)) uboot(struct step step)
{
	u32 crc = ~0u, sectors = (UBOOT_BYTES + SECTOR - 1) / SECTOR, i, k;
	const u8 *at = (const u8 *)UBOOT_COPY;

	card_open();		/* a time limit of its own */
	if (!card_read_slowly(UBOOT_SECTOR, UBOOT_COPY, sectors)) {
		for (i = 0; i < UBOOT_BYTES; i++)
			for (crc ^= at[i], k = 0; k < 8; k++)
				crc = crc >> 1 ^ (crc & 1 ? 0xedb88320u : 0);
		if (~crc == UBOOT_CRC) {
			write_count(step);
			go(BASE, 0, BASE, UBOOT_COPY, sectors * SECTOR, 0);
		}
	}
	step = step_no_uboot(unfinished());
	write_count(step);
	if (step.next == NEXT_RESTART)
		restart();
	stop();
}

/* One selector, and the kernel that it names. */
static int selector_take(const char *name)
{
	struct file file;
	int err = file_find(name, &file);

	if (err)
		return err;
	if (file.bytes > sizeof(text))
		return ODD;
	if ((err = file_read(&file, (u64)text, NULL)))
		return err;
	told.selector_bytes = file.bytes;
	return choice_kernel((char *)text, file.bytes, kernel);
}

/* What was read of the folders goes along. */
static int selector_read(void)
{
	int err;

	card_open();
	told.opened = card_opened();
	if ((err = files_open()))
		return err;
	/* One that is gone, empty or names no kernel, as a cut can leave it: the other one says what to start. */
	told.which = on_trial;
	if ((err = selector_take(on_trial ? SECOND : SELECTOR)) == ODD) {
		told.which = !on_trial;
		err = selector_take(on_trial ? SELECTOR : SECOND);
	}
	if (err)
		return err;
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
static int start_read(void)
{
	const struct start_head *head = (const void *)START_PLACE;
	char *name = kernel, *at;
	struct file file;
	int err;

	if ((err = selector_read()))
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
#define start_read	selector_read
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

void __attribute__((noreturn)) boot(u64 entered, u32 tree)
{
	int which = which_build(), err;
	/* A count from before neither uses up a try nor sends the start after a failed one to U-Boot. */
	u32 count = which == TRIAL_NONE ? unfinished() : 0;
	struct step step = step_begin(count);
	bool alone;

	setbits_le32(PORT_I + 0x10, 1u << LED_PIN);
	clrsetbits_le32(PORT_I + 4, 0xfu << (LED_PIN % 8 * 4), SUNXI_GPIO_OUTPUT << (LED_PIN % 8 * 4));
	writel(0, FIRST_STAGE_WORD);
	on_trial = which == TRIAL_NEW;
#ifndef TWO_PARTS
	if (step.next == NEXT_UBOOT) {
		watchdog(WATCHDOG_16S);
		uboot(step);
	}
#endif
	told.entered = entered;
	told.tree = tree;
	told.unfinished = count;
	write_count(step);
	if (step.write && readl(COUNT) != (COUNT_MAGIC | step.count)) {
		/* Without a count that works a restart could loop for ever. */
		writel(0, WATCHDOG + 0x18);
		card_slowly(true);
		err = start_read();
		card_slowly(false);
		step = step_uncounted(err, err == OK && start_alone());
		if (step.next == NEXT_START)
			start();
		uboot(step);
	}
	watchdog(WATCHDOG_16S);

	/*
	 * Without the tree behind this program BL31 found no power chip, and the
	 * unit could not be switched off. The read that lost it may work next time.
	 */
	card_slowly(count);
	err = tree == 0xedfe0dd0 || count ? start_read() : BROKEN;
	card_slowly(false);
	alone = err == OK && start_alone();
	step = step_read(count, err, alone);
	if (step.next == NEXT_START) {
		write_count(step);
		step = step_back(start(), alone);
	}
	if (step.next == NEXT_UBOOT) {
		watchdog(WATCHDOG_16S);		/* what came before took some of it */
		uboot(step);
	}
	write_count(step);
	if (step.next == NEXT_STOP)
		stop();
	restart();
}
