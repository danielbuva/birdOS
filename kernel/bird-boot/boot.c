// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * bird-boot: from the end of BL31 to the first instruction of Linux, for the
 * RG34XX-SP only. README.md says why each step is here and what is left out.
 */
#include "boot.h"
#include "uboot.h"		/* where build.sh put U-Boot, and its checksum */
#include <libfdt.h>
#include "bird-panel.h"
#include "pair.h"

#ifndef SELECTOR
#define SELECTOR	"/extlinux/extlinux.conf"
#endif
/*
 * The other selector, in the same form. During an update it names the new build
 * while SELECTOR still names the old one. Otherwise both say the same.
 */
#define SECOND		"/extlinux/trial.conf"

/*
 * Unfinished starts, counted where U-Boot counts them (its safe patch), with
 * the same meaning. A start that this code did not finish is U-Boot's.
 */
#define COUNT		0x07000118UL	/* an RTC word that survives a restart */
#define COUNT_MAGIC	0x42534600u

#define TRIAL		0x0700011cUL	/* boot.h: trial_step() */

#define WATCHDOG	0x030090a0UL
#define WATCHDOG_16S	0xb1
#define WATCHDOG_HALF_S	1

#define LED_PIN		12		/* port I: the green power light */
#define PORT_I		(SUNXI_PIO_BASE + 8 * 0x24)

/* bird-bench.py reads U-Boot's slots. Ours mean the same or happen at once. */
enum { T_ENTRY, T_ENTRY_DONE, T_SETUP, T_MAIN, T_CHOICE, T_KERNEL, T_ARCHIVE, T_TREE, T_FILE4,
       T_BOOTI, T_UNPACKED, T_PLACED, T_LEAVE, T_COUNT };
static u64 ticks[T_COUNT];

/* Where the first stage leaves its own marks, and their count (stage-marks.patch). */
#define SPL_MARKS	0x00020068UL
#define SPL_COUNT	6
#define SPL_COMPLETE	0x31535042u
/* How it fared with the boot ROM's card session (card-session.patch, bird_card_note.h). */
#define CARD_NOTE	0x000200a0UL
#define CARD_WORDS	9		/* the magic, then what Linux is told */
#define CARD_MAGIC	0x31534342u

bool bird_safe;				/* the panel wake asks. Never set: that start is U-Boot's. */
static struct choice choice;
static struct file kernel, archive;
static u32 choice_bytes, tree_bytes;
static bool panel_started;
static bool two_halves;			/* the kernel is pair.py's */
static bool leave_archive;		/* Linux waits for it, not this program */
static bool on_trial;			/* this start is a new build's one try */
static u8 text[4096] NOINIT;

static void watchdog(u32 mode)
{
	writel(1, WATCHDOG + 0x14);	/* resets the whole system */
	writel(mode, WATCHDOG + 0x18);
	writel(0x0a57 << 1 | 1, WATCHDOG + 0x10);
}

#ifdef STRESS
/* Before each round. One start has eight seconds for the card, many have more. */
static void feed_watchdog(void)
{
	watchdog(WATCHDOG_16S);
	card_renew();
}
#endif

static void __attribute__((noreturn)) go(u64 entry, u64 tree, u64 to, u64 from, u64 bytes, u64 icache)
{
	typeof(leave) *there = (void *)LEAVE;
	u64 size = leave_end - (char *)leave;

	memcpy(there, leave, size);
	cache_write(LEAVE, LEAVE + size);
	asm volatile("ic iallu; dsb sy; isb");
	there(entry, tree, to, from, bytes, icache);
	__builtin_unreachable();
}

/*
 * With all: it may try everything, so the count goes. Not before U-Boot is
 * there: a restart in this read must not come back here.
 */
static void __attribute__((noreturn)) uboot(bool all)
{
	u32 crc = ~0u, sectors = (UBOOT_BYTES + SECTOR - 1) / SECTOR, i, k;
	const u8 *at = (const u8 *)UBOOT_COPY;

	card_open();		/* a time limit of its own */
	if (!card_read_slowly(UBOOT_SECTOR, UBOOT_COPY, sectors)) {
		for (i = 0; i < UBOOT_BYTES; i++)
			for (crc ^= at[i], k = 0; k < 8; k++)
				crc = crc >> 1 ^ (crc & 1 ? 0xedb88320u : 0);
		if (~crc == UBOOT_CRC) {
			if (all)
				writel(COUNT_MAGIC, COUNT);
			go(BASE, 0, BASE, UBOOT_COPY, sectors * SECTOR, 0);
		}
	}
	/* Nothing can be read. After the second try stop, and blink to show it. */
	if ((readl(COUNT) & ~0xffu) == COUNT_MAGIC && (readl(COUNT) & 0xff) < 3) {
		writel(readl(COUNT) + 1, COUNT);
		watchdog(WATCHDOG_HALF_S);
		for (;;)
			;
	}
	writel(0, WATCHDOG + 0x18);
	for (;;)
		clrsetbits_le32(PORT_I + 0x10, 1u << LED_PIN,
				(counter() / (250 * TICKS_MS) & 1) << LED_PIN);
}

/*
 * With nothing more to come the card would stand still while we unpack. The
 * next read starts first, and unpack_end() does whatever is left after the last.
 */
static void behind(u64 bytes, u64 to_come)
{
	(void)bytes;
	cpu_clock();
	if (!to_come)
		return;
	if (two_halves)
		pair_unpack(~0UL, to_come);
	else
		unpack_behind(to_come);
}

static void arriving(u64 bytes, u64 to_come);

/* A unit with 2 GiB has different memory 1 GiB up. */
static int two_gigabytes(void)
{
	volatile u32 *low = (u32 *)0x4f000000, *high = (u32 *)0x8f000000;

	*low = 0x42495244;
	asm volatile("dc civac, %0; dsb sy" : : "r" (low));
	*high = 0x424f4f54;
	asm volatile("dc civac, %0; dsb sy" : : "r" (high));
	return *low == 0x42495244 && *high == 0x424f4f54;
}

/* What the card sends, and the controller's list behind it. */
static u64 archive_whole(void)
{
	return (archive.bytes + SECTOR - 1) & ~(SECTOR - 1);
}

static u64 archive_list(void)
{
	return leave_archive ? (archive_whole() + LIST_PIECE - 1) / LIST_PIECE * LIST_ENTRY : 0;
}

/* Up to a whole page: nothing of Linux's may share a cache line with the list. */
static u64 archive_room(void)
{
	return leave_archive ? (archive_whole() + archive_list() + 4095) & ~4095UL : archive.bytes;
}

static u64 archive_at(void)
{
	return (ARCHIVE_END - archive_room()) & ~0xfffffUL;
}

/* The whole word, anywhere in the arguments. */
static bool says(const char *want)
{
	const char *at = choice.arguments;
	u32 n = strlen(want);

	for (;; at++) {
		if (!memcmp(at, want, n) && (at[n] == ' ' || !at[n]))
			return true;
		while (*at && *at != ' ')
			at++;
		if (!*at)
			return false;
	}
}

static int load(void)
{
	void *tree = (void *)TREE;
	struct file file;
	int err, kind;

	card_open();
	if ((err = files_open()))
		return err;
	/* A selector that is gone or empty, as a cut can leave it: the other one says what to start. */
	if ((err = file_find(on_trial ? SECOND : SELECTOR, &file)) == ODD)
		err = file_find(on_trial ? SELECTOR : SECOND, &file);
	if (err)
		return err;
	if (file.bytes > sizeof(text))
		return ODD;
	if ((err = file_read(&file, (u64)text, NULL)) ||
	    (err = choice_parse((char *)text, file.bytes, &choice)))
		return err;
	choice_bytes = file.bytes;
	ticks[T_CHOICE] = counter();
	cpu_clock();

	/* The tree first. It names the panel. */
	if ((err = file_find(choice.tree, &file)))
		return err;
	if (file.bytes > TREE_ROOM / 2)
		return ODD;
	if ((err = file_read(&file, TREE, NULL)))
		return err;
	tree_bytes = file.bytes;
	if (fdt_check_header(tree) || fdt_totalsize(tree) > file.bytes ||
	    fdt_open_into(tree, tree, TREE_ROOM))
		return ODD;
	if ((err = file_find(choice.kernel, &kernel)) || (err = file_find(choice.archive, &archive)))
		return err;
	if (kernel.bytes > STAGED_ROOM - SECTOR || archive.bytes > ARCHIVE_MAX)
		return ODD;
	/* Today's LZ4 kernels are U-Boot's. Look before the panel is touched. */
	if ((err = card_read(kernel.at[0].sector, (u64)text, 1, NULL)))
		return err;
	kind = unpack_kind(text);
	two_halves = pair_known(text);
	if (!kind && !two_halves)
		return ODD;
	/*
	 * A failure after the jump leads to U-Boot only through the count, so the
	 * build must clear it itself. A file in pieces needs somebody for the next.
	 */
	leave_archive = says("bird.unfinished=1") && says("bird.archive=late") && archive.extents == 1;
	if (!two_halves)
		unpack_begin(STAGED, kernel.bytes, KERNEL, KERNEL_ROOM, kind == 2);
	else if (!pair_begin((const struct pair_head *)text, STAGED, kernel.bytes, KERNEL_ROOM))
		return ODD;
	if ((err = file_read(&kernel, STAGED, arriving)))
		return err;
	ticks[T_KERNEL] = counter();
	if (leave_archive)
		err = card_leave(archive.at[0].sector, archive_at(), archive.at[0].sectors,
				 archive_at() + archive_whole());
	else
		err = file_read(&archive, archive_at(), behind);
	if (err)
		return err;
	ticks[T_ARCHIVE] = ticks[T_TREE] = ticks[T_BOOTI] = counter();
	return OK;
}

/* An access that no device answered is reported late, by an interrupt of its own (SError). */
static bool bus_error(void)
{
	u64 pending;

	asm volatile("dsb sy; isb; mrs %0, isr_el1" : "=r" (pending));
	return pending >> 8 & 1;
}

static int placed(u64 bytes)
{
	const u8 *image = (const u8 *)KERNEL;
	u64 offset = *(const u64 *)(image + 8), size = *(const u64 *)(image + 16);

	/* "ARM\x64", little endian, 4 KiB pages, and room for its own memory. */
	return bytes > 64 && *(const u32 *)(image + 56) == 0x644d5241 && !offset &&
	       (*(const u64 *)(image + 24) & 7) == 2 && size >= bytes && size <= BASE - KERNEL;
}

/* Only a whole record in order, as U-Boot does. After birdjump it is the first start's. */
static int spl_report(void *tree, int node)
{
	fdt64_t cells[SPL_COUNT];
	u64 last = 0, now;
	int i;

	if (readl(SPL_MARKS + 8 * SPL_COUNT) != SPL_COMPLETE)
		return 0;
	for (i = 0; i < SPL_COUNT; i++, last = now) {
		now = readl(SPL_MARKS + 8 * i) | (u64)readl(SPL_MARKS + 8 * i + 4) << 32;
		if (now <= last || now >= ticks[T_ENTRY])
			return 0;
		cells[i] = cpu_to_fdt64(now);
	}
	return fdt_setprop(tree, node, "bird,spl-ticks", cells, sizeof(cells));
}

/* A first stage without the session leaves zeros here, and the tree stays as it was. */
static int card_report(void *tree, int node)
{
	fdt32_t cells[CARD_WORDS - 1];
	int i;

	if (readl(CARD_NOTE) != CARD_MAGIC)
		return 0;
	for (i = 1; i < CARD_WORDS; i++)
		cells[i - 1] = cpu_to_fdt32(readl(CARD_NOTE + 4 * i));
	return fdt_setprop(tree, node, "bird,spl-card", cells, sizeof(cells));
}

/*
 * What Linux is told, in two parts. Searching and editing the tree takes
 * several million instructions, so all of it happens while the card reads the
 * kernel, with room for what is not known yet. The end only fills that in.
 */
static struct {
	int err;
	int panel, supply;		/* nodes, or negative: the panel is Linux's */
	void *awake, *report, *ticks, *cpu;
} told;

static void *room_for(void *tree, int node, const char *name)
{
	return fdt_getprop_w(tree, node, name, NULL);
}

static void tell_panel(void *tree)
{
	const fdt32_t *supply;
	fdt64_t cells[6] = { 0 };
	int node = fdt_path_offset(tree, "/chosen");

	told.panel = told.supply = -1;
	if (node < 0 || fdt_setprop(tree, node, "bird,boot-panel", cells, sizeof(cells)) ||
	    bird_panel_mark(tree, 0))
		return;
	/* bird_panel_mark() has checked both, and nothing moves from here on. */
	told.panel = fdt_node_offset_by_compatible(tree, -1, "panel-mipi-dpi-spi");
	supply = fdt_getprop(tree, told.panel, "power-supply", NULL);
	told.supply = supply ? fdt_node_offset_by_phandle(tree, fdt32_to_cpu(*supply)) : -1;
}

static int tell_linux(void)
{
	void *tree = (void *)TREE;
	u64 at = archive_at();
	fdt64_t cells[1 + T_COUNT] = { 0 };
	fdt32_t safe[2] = { 0, cpu_to_fdt32(1) };
	int node, err;

	if (fdt_path_offset(tree, "/memory") >= 0 || fdt_num_mem_rsv(tree))
		return ODD;		/* our tree has neither */
	node = fdt_add_subnode(tree, 0, "memory");
	if (node < 0)
		return ODD;
	cells[0] = cpu_to_fdt64(0x40000000);
	cells[1] = cpu_to_fdt64(0x80000000);
	err = fdt_setprop_string(tree, node, "device_type", "memory") ||
	      fdt_setprop(tree, node, "reg", cells, 16) ||
	      fdt_add_mem_rsv(tree, at, archive_room());
	node = fdt_path_offset(tree, "/chosen");
	if (err || node < 0)
		return ODD;
	err = fdt_setprop_string(tree, node, "bootargs", choice.arguments) ||
	      fdt_setprop_u64(tree, node, "linux,initrd-start", at) ||
	      fdt_setprop_u64(tree, node, "linux,initrd-end", at + archive.bytes) ||
	      fdt_setprop_string(tree, node, "bird,boot-loader", "bird-boot 1") ||
	      fdt_setprop(tree, node, "bird,boot-safe", safe, sizeof(safe)) ||
	      fdt_setprop(tree, node, "bird,boot-cpu", cells, CPU_REPORT) ||
	      fdt_setprop(tree, node, "bird,boot-ticks", cells, sizeof(cells)) ||
	      spl_report(tree, node) || card_report(tree, node);
	cells[0] = cpu_to_fdt64(choice_bytes);
	cells[1] = cpu_to_fdt64(kernel.bytes);
	cells[2] = cpu_to_fdt64(archive.bytes);
	cells[3] = cpu_to_fdt64(tree_bytes);
	cells[4] = 0;
	if (err || fdt_setprop(tree, node, "bird,boot-file-bytes", cells, 5 * 8))
		return ODD;
	cells[0] = cpu_to_fdt64(archive_whole());
	if (leave_archive && fdt_setprop(tree, node, "bird,late-archive", cells, 8))
		return ODD;
	if (pair_second_on()) {
		/* Linux takes the second core from the page it waits in: held-core.patch. */
		cells[0] = cpu_to_fdt64(1);
		cells[1] = cpu_to_fdt64(PEN);
		if (fdt_add_mem_rsv(tree, PEN, PEN_ROOM) || fdt_setprop(tree, node, "bird,held-core", cells, 16))
			return ODD;
	}
#ifdef STRESS
	if (fdt_setprop(tree, node, "bird,two-cores", cells, 64))
		return ODD;
#endif
	if (panel_started)
		tell_panel(tree);
	if (fdt_pack(tree))
		return ODD;
	node = fdt_path_offset(tree, "/chosen");
	told.report = room_for(tree, node, "bird,boot-panel");
	told.ticks = room_for(tree, node, "bird,boot-ticks");
	told.cpu = room_for(tree, node, "bird,boot-cpu");
	told.awake = room_for(tree, told.panel, "bird,awake-ms");
	return told.ticks && told.cpu ? OK : ODD;
}

/* Once, with everything read and unpacked. Nothing in the tree moves. */
static int tell_rest(void)
{
	void *tree = (void *)TREE;
	fdt64_t cells[1 + T_COUNT];
	int i, awake;

	if (told.report) {
		awake = bird_panel_result(told.report);
		if (told.supply >= 0 && told.awake && awake >= 0) {
			*(fdt32_t *)told.awake = cpu_to_fdt32(awake);
		/* Linux may believe neither word about a panel that is not awake. */
		} else if ((told.panel >= 0 && fdt_nop_property(tree, told.panel, "bird,awake-ms")) ||
			   (told.supply >= 0 && fdt_nop_property(tree, told.supply, "regulator-boot-on"))) {
			return ODD;
		} else if (awake >= 0) {
			*(fdt64_t *)told.report = cpu_to_fdt64(BIRD_PANEL_FAILED);
		}
	}
	cpu_report(told.cpu);
	ticks[T_LEAVE] = counter();
	cells[0] = cpu_to_fdt64(24000000);
	for (i = 0; i < T_COUNT; i++)
		cells[1 + i] = cpu_to_fdt64(ticks[i]);
	memcpy(told.ticks, cells, sizeof(cells));
	return OK;
}

/* The kernel's first piece takes the card about 5 ms. */
static void arriving(u64 bytes, u64 to_come)
{
	cpu_clock();
	if (!bytes) {
		panel_started = bird_panel_start((void *)TREE);
		told.err = tell_linux();
	}
	if (!to_come)
		return;
	if (two_halves)
		pair_unpack(bytes, to_come);
	else
		unpack(bytes, to_come);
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
	u32 count = readl(COUNT);
	int which, err;

	setbits_le32(PORT_I + 0x10, 1u << LED_PIN);
	clrsetbits_le32(PORT_I + 4, 0xfu << (LED_PIN % 8 * 4), SUNXI_GPIO_OUTPUT << (LED_PIN % 8 * 4));

	which = which_build();
	on_trial = which == TRIAL_NEW;
	/* A count from before neither uses up a try nor sends the start after a failed one to U-Boot. */
	if (which == TRIAL_NONE && (count & ~0xffu) == COUNT_MAGIC && count & 0xff)
		uboot(false);
	writel(COUNT_MAGIC | 1, COUNT);
	if (readl(COUNT) != (COUNT_MAGIC | 1)) {
		/* Without a count that works a restart could loop for ever. */
		writel(0, WATCHDOG + 0x18);
		uboot(false);
	}
	watchdog(WATCHDOG_16S);
	ticks[T_ENTRY] = entered;
	ticks[T_ENTRY_DONE] = ticks[T_SETUP] = ticks[T_MAIN] = counter();
	cpu_voltage();

	/*
	 * Without the tree behind this program BL31 found no power chip, and the
	 * unit could not be switched off. The read that lost it may work next time.
	 */
	if (tree != 0xedfe0dd0)
		err = BROKEN;
	else
		err = two_gigabytes() ? load() : ODD;
	if (!err) {
		u64 bytes = two_halves ? pair_end() : unpack_end();

#ifdef STRESS
		if (two_halves && bytes && !pair_stress(&kernel, fdt_getprop_w((void *)TREE, fdt_path_offset((void *)TREE, "/chosen"),
									       "bird,two-cores", NULL), feed_watchdog))
			bytes = 0;
#endif

		ticks[T_UNPACKED] = ticks[T_PLACED] = counter();
		err = !bytes || !placed(bytes) ? ODD : told.err ? told.err : tell_rest();
		/*
		 * The archive is still arriving, so U-Boot can't be read now. Start again:
		 * the count then leads to U-Boot with a card that is free.
		 */
		if (err && leave_archive)
			err = BROKEN;
	}
	if (!err && leave_archive)
		err = card_going();
	/* Masked here, as Linux wants it. Linux would die of it without a word. */
	if (!err && bus_error())
		err = BROKEN;
	/* U-Boot's Linux could not switch on a core that is already on. */
	if (err == ODD && pair_second_on())
		err = BROKEN;
	if (err == BROKEN) {
		watchdog(WATCHDOG_HALF_S);
		for (;;)
			;
	}
	if (err) {
		watchdog(WATCHDOG_16S);		/* what came before took some of it */
		uboot(true);
	}
	/*
	 * The watchdog runs on until Linux's driver takes it. A Linux that hangs
	 * before it says it runs leaves the count, and U-Boot starts next. Builds
	 * that can't say so don't have the word, and would end there every time.
	 */
	if (!says("bird.unfinished=1"))
		writel(0, COUNT);
	go(KERNEL, TREE, 0, 0, 0, 1);
}
