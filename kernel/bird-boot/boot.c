// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * bird-boot: from the end of BL31 to the first instruction of Linux, for the
 * RG34XX-SP only. README.md says why each step is here and what is left out.
 * lock.c comes first and decides. This is the part that knows a build: what its
 * selector says, how its kernel is packed and what its Linux is told.
 */
#include "boot.h"
#include <libfdt.h>
#include "bird-panel.h"
#include "pair.h"
#include "middle.h"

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
#define CARD_TAKEN	7		/* the outcome: the first stage went on with it */
#define CARD_BLOCKS	0xc0000000u	/* the card is ready, and counts in sectors */

bool bird_safe;				/* the panel wake asks. Never set: that start is U-Boot's. */
static struct choice choice;
static struct file kernel, archive;
static u32 choice_bytes, tree_bytes;
static bool panel_started;
static enum { UNSEEN, KNOWN, FOREIGN } kernel_kind;
static bool two_halves;			/* the kernel is pair.py's */
static bool leave_archive;		/* Linux waits for it, not this program */

#ifdef STRESS
/* Before each round. One start has eight seconds for the card, many have more. */
static void feed_watchdog(void)
{
	watchdog(WATCHDOG_16S);
	card_renew();
}
#endif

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

/*
 * All of it, or what comes before the end that Linux reads itself: code that hardly any start uses
 * (docs/KERNEL_SPLIT.md). Linux needs a card that counts in sectors for that, and one that it can take over.
 */
static u64 archive_sent;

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

#ifdef CARD18
static int card_mhz;			/* its clock at 1.8 V, or 0 */
static u32 card_address;		/* the new one, or 0 */
#endif

/* The boot ROM's card, as the first stage's note tells. Linux asks for the same. */
static bool card_kept(void)
{
#ifdef CARD18
	/* At 1.8 V Linux goes on only with a card at a fast speed (card-1v8-start.patch). */
	if (card_mhz)
		return card_mhz > 50;
#endif
	return readl(CARD_NOTE) == CARD_MAGIC && readl(CARD_NOTE + 4) == CARD_TAKEN &&
	       (readl(CARD_NOTE + 8) & CARD_BLOCKS) == CARD_BLOCKS && readl(CARD_NOTE + 12) & 0xffff;
}

#ifdef CARD18
u64 arriving_ticks = 1041;

/*
 * Between the tree and the kernel. Only with the loader's word for the card's address, and never after
 * a start that didn't end. The controller is as card_read() leaves it, before and after.
 */
static int card_ahead(const struct start_told *from)
{
	u32 mhz = says("bird.card18=100") ? 100 : says("bird.card18=150") ? 150 : 0, rca;

	if (!mhz || from->unfinished || !card_kept())
		return OK;
	rca = readl(CARD_NOTE + 12) & 0xffff;
	card_mhz = card_faster(mhz, &rca);
	if (card_mhz < 0)
		return BROKEN;
	card_steps[CARD_AT_SPEED] = counter();
	card_address = rca;
	if (card_mhz)
		arriving_ticks = card_mhz == 100 ? 521 : card_mhz == 150 ? 347 : 1041;
	return OK;
}
#endif

/* About 0.5 ms on the power chip's own bus, while the card sends the tree for 2. */
static void tree_arriving(u64 bytes, u64 to_come)
{
	(void)to_come;
	if (!bytes)
		cpu_voltage();
}

static int load(const struct start_told *from)
{
	void *tree = (void *)TREE;
	struct file file;
	int err;

	card_resume(from->opened);
	if ((err = files_take(from)) ||
	    (err = choice_parse((const char *)from->selector, from->selector_bytes, &choice)))
		return err;
	choice_bytes = from->selector_bytes;
	ticks[T_CHOICE] = from->chosen;

	/* The tree first. It names the panel. */
	if ((err = file_find(choice.tree, &file)))
		return err;
	if (file.bytes > TREE_ROOM / 2)
		return ODD;
	if ((err = file_read(&file, TREE, tree_arriving)))
		return err;
	tree_bytes = file.bytes;
	if (fdt_check_header(tree) || fdt_totalsize(tree) > file.bytes ||
	    fdt_open_into(tree, tree, TREE_ROOM))
		return ODD;
#ifdef HALVES_ONLY
	/* Never a kernel for U-Boot, so nothing to look at first. Its reset pause passes while the kernel is found. */
	panel_started = bird_panel_start(tree);
#endif
#ifdef CARD18
	if ((err = card_ahead(from)))
		return err;
#endif
	if ((err = files_ahead(choice.kernel)) || (err = file_find(choice.kernel, &kernel)))
		return err;
#ifdef CARD18
	(void)CARD_STAMP(7);
#endif
	if ((err = files_ahead(choice.archive)) || (err = file_find(choice.archive, &archive)))
		return err;
#ifdef CARD18
	(void)CARD_STAMP(8);
#endif
	if (kernel.bytes > STAGED_ROOM - SECTOR || archive.bytes > ARCHIVE_MAX)
		return ODD;
	/*
	 * A failure after the jump leads to U-Boot only through the count, so the
	 * build must clear it itself. A file in pieces needs somebody for the next.
	 */
	leave_archive = says("bird.unfinished=1") && says("bird.archive=late") && archive.extents == 1;
	if ((err = file_read(&kernel, STAGED, arriving)))
		return err;
	if (kernel_kind != KNOWN)
		return ODD;
	ticks[T_KERNEL] = counter();
#ifdef CARD18
	if (card_mhz || card_address)
		card_proven();
#endif
#ifdef MIDDLE
	if (leave_archive && pair_middle())
		pair_middle_marks(archive_at());
#endif
	if (leave_archive)
		err = card_leave(archive.at[0].sector, archive_at(), archive_sent / SECTOR,
				 archive_at() + archive_whole());
	else
		err = file_read(&archive, archive_at(), behind);
	if (err)
		return err;
#ifdef MIDDLE
	pair_middle_begin(archive_at());
#endif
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
#ifdef CARD18
	if (card_address) {
		fdt64_t steps[CARD_STEPS];
		fdt32_t parts[CARD_SWITCH];

		cells[2] = cpu_to_fdt32(card_address);
		for (i = 0; i < CARD_STEPS; i++)
			steps[i] = cpu_to_fdt64(card_steps[i]);
		if (fdt_setprop(tree, node, "bird,card-ticks", steps, sizeof(steps)) ||
		    fdt_setprop_u32(tree, node, "bird,card-again", card_again))
			return ODD;
		for (i = 0; i < CARD_SWITCH; i++)
			parts[i] = cpu_to_fdt32(card_switch[i]);
		if (fdt_setprop(tree, node, "bird,card-switch", parts, sizeof(parts)))
			return ODD;
	}
	if (card_mhz) {
		u32 words[5];
		fdt32_t told[5];

		if (card_mhz == 50)
			cells[0] = 0;	/* Linux begins with a reset of the card */
		card_words(card_mhz, words);
		for (i = 0; i < 5; i++)
			told[i] = cpu_to_fdt32(words[i]);
		if (fdt_setprop(tree, node, "bird,card-mhz", told, card_mhz == 50 ? 4 : sizeof(told)))
			return ODD;
	}
#endif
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
	cells[0] = cpu_to_fdt64(archive_sent);
	if (leave_archive && fdt_setprop(tree, node, "bird,late-archive", cells, 8))
		return ODD;
	if (pair_second_on()) {
		/* Linux takes the second core from the page it waits in: held-core.patch. */
		cells[0] = cpu_to_fdt64(1);
		cells[1] = cpu_to_fdt64(PEN);
		if (fdt_add_mem_rsv(tree, PEN, PEN_ROOM) || fdt_setprop(tree, node, "bird,held-core", cells, 16))
			return ODD;
	}
#ifdef MIDDLE
	if (pair_middle()) {
		extern char stack_end[];
		u64 ours = ((u64)stack_end + 4095) & ~4095UL;

		/* Where the second core says how far it is, and what it still uses. Linux gives that back later. */
		cells[0] = cpu_to_fdt64(PEN + MIDDLE_TOLD);
		cells[1] = cpu_to_fdt64(BASE);
		cells[2] = cpu_to_fdt64(ours - BASE);
		cells[3] = cpu_to_fdt64(PAIR_MEMORY + PAIR_MEMORY_EACH);
		cells[4] = cpu_to_fdt64(MIDDLE_ROOM);
		/* Without a second core this one brought the middle part, and says so in that page too. */
		if ((!pair_second_on() && fdt_add_mem_rsv(tree, PEN, PEN_ROOM)) ||
		    fdt_add_mem_rsv(tree, BASE, ours - BASE) ||
		    fdt_add_mem_rsv(tree, PAIR_MEMORY + PAIR_MEMORY_EACH, MIDDLE_ROOM) ||
		    fdt_setprop(tree, node, "bird,middle", cells, 5 * 8))
			return ODD;
	}
#endif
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

/* Today's LZ4 kernels are U-Boot's. Look before the panel is touched. */
static bool begin_kernel(void)
{
	int kind = unpack_kind((void *)STAGED);

	two_halves = pair_known((void *)STAGED);
	archive_sent = archive_whole();
	if (two_halves && leave_archive && card_kept()) {
		u64 rest = pair_rest((const struct pair_head *)STAGED);

		if (rest < archive.bytes)
			archive_sent = (archive.bytes - rest + SECTOR - 1) & ~(SECTOR - 1);
	}
	if (two_halves)
		return pair_begin((const struct pair_head *)STAGED, STAGED, kernel.bytes, KERNEL_ROOM);
	if (kind)
		unpack_begin(STAGED, kernel.bytes, KERNEL, KERNEL_ROOM, kind == 2);
	return kind;
}

/* Its first piece says what it is. A read of its own for that would cost more than the wait for the piece. */
static void arriving(u64 bytes, u64 to_come)
{
	cpu_clock();
	if (!bytes)
		return;
	if (kernel_kind == UNSEEN) {
#ifdef CARD18
		(void)CARD_STAMP(9);
#endif
		kernel_kind = begin_kernel() ? KNOWN : FOREIGN;
		if (kernel_kind == KNOWN) {
#ifndef HALVES_ONLY
			panel_started = bird_panel_start((void *)TREE);
#endif
			told.err = tell_linux();
		}
	}
	if (!to_come || kernel_kind != KNOWN)
		return;
	if (two_halves)
		pair_unpack(bytes, to_come);
	else
		unpack(bytes, to_come);
}

/* For trials only, off in every build: the clock's words that Linux's own trail uses (tools/system/kernel-split.patch) say that START is done. */
static void say_end(int err)
{
#ifdef WHY
	writel(0x42530000 | (err & 0xff), 0x07000130UL);
	writel((u32)kernel_kind | (u32)two_halves << 8 | (u32)leave_archive << 9 | (u32)(told.err & 0xff) << 16, 0x07000134UL);
	writel(readl(0x04020038UL) /* what the card's controller reports */, 0x07000138UL);
	writel((u32)(counter() / TICKS_US), 0x0700013cUL);
#else
	(void)err;
#endif
}

int start_linux(const struct start_told *from)
{
	u64 bytes;
	int err;

	ticks[T_ENTRY] = from->entered;
	ticks[T_ENTRY_DONE] = ticks[T_SETUP] = ticks[T_MAIN] = from->opened;
	err = two_gigabytes() ? load(from) : ODD;
	if (!err) {
		bytes = two_halves ? pair_end() : unpack_end();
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
	say_end(err);
	if (err)
		return err;
	/*
	 * The watchdog runs on until Linux's driver takes it. A Linux that hangs
	 * before it says it runs leaves the count, and U-Boot starts next. Builds
	 * that can't say so don't have the word, and would end there every time.
	 * A build with a START of its own always has it.
	 */
#ifndef TWO_PARTS
	if (!says("bird.unfinished=1"))
		writel(0, COUNT);
#endif
	go(KERNEL, TREE, 0, 0, 0, 1);
}
