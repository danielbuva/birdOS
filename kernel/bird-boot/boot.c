// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * bird-boot: from the end of BL31 to the first instruction of Linux, for the
 * RG34XX-SP only. README.md says why each step is here and what is left out.
 */
#include "boot.h"
#include "uboot.h"		/* where build.sh put U-Boot, and its checksum */
#include <libfdt.h>

/*
 * Unfinished starts, counted where U-Boot counts them (its safe patch), with
 * the same meaning. A start that this code did not finish is U-Boot's.
 */
#define COUNT		0x07000118UL	/* an RTC word that survives a restart */
#define COUNT_MAGIC	0x42534600u

#define WATCHDOG	0x030090a0UL
#define WATCHDOG_16S	0xb1
#define WATCHDOG_HALF_S	1

#define LED_PIN		11		/* port I */
#define PORT_I		(SUNXI_PIO_BASE + 8 * 0x24)

/* bird-bench.py reads U-Boot's slots. Ours mean the same or happen at once. */
enum { T_ENTRY, T_ENTRY_DONE, T_SETUP, T_MAIN, T_CHOICE, T_KERNEL, T_ARCHIVE, T_TREE, T_FILE4,
       T_BOOTI, T_UNPACKED, T_PLACED, T_LEAVE, T_COUNT };
static u64 ticks[T_COUNT];

/* Where the first stage leaves its own marks, and their count (stage-marks.patch). */
#define SPL_MARKS	0x00020068UL
#define SPL_COUNT	6
#define SPL_COMPLETE	0x31535042u

bool bird_safe;				/* the panel wake asks. Never set: that start is U-Boot's. */
static struct choice choice;
static struct file kernel, archive;
static u32 choice_bytes, tree_bytes;
static u8 text[4096] __attribute__((aligned(64), section(".noinit")));

static void watchdog(u32 mode)
{
	writel(1, WATCHDOG + 0x14);	/* resets the whole system */
	writel(mode, WATCHDOG + 0x18);
	writel(0x0a57 << 1 | 1, WATCHDOG + 0x10);
}

static void __attribute__((noreturn)) go(u64 entry, u64 tree, u64 to, u64 from, u64 bytes)
{
	typeof(leave) *there = (void *)LEAVE;
	u64 size = leave_end - (char *)leave;

	memcpy(there, leave, size);
	cache_write(LEAVE, LEAVE + size);
	asm volatile("ic iallu; dsb sy; isb");
	there(entry, tree, to, from, bytes);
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
			go(BASE, 0, BASE, UBOOT_COPY, sectors * SECTOR);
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
	if (to_come)
		unpack_behind(to_come);
}

static void arriving(u64 bytes, u64 to_come)
{
	cpu_clock();
	if (to_come)
		unpack(bytes, to_come);
}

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

static u64 archive_at(void)
{
	return (ARCHIVE_END - archive.bytes) & ~0xfffffUL;
}

static int load(void)
{
	void *tree = (void *)TREE;
	struct file file;
	int err, kind;

	card_open();
	if ((err = files_open()) || (err = file_find("/extlinux/extlinux.conf", &file)))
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
	if (!kind)
		return ODD;
	bird_panel_start(tree);

	unpack_begin(STAGED, kernel.bytes, KERNEL, KERNEL_ROOM, kind == 2);
	if ((err = file_read(&kernel, STAGED, arriving)))
		return err;
	ticks[T_KERNEL] = counter();
	if ((err = file_read(&archive, archive_at(), behind)))
		return err;
	ticks[T_ARCHIVE] = ticks[T_TREE] = ticks[T_BOOTI] = counter();
	return OK;
}

/* The whole word, anywhere in the arguments. */
static bool says_it_runs(const char *at)
{
	static const char want[] = "bird.unfinished=1";
	u32 n = sizeof(want) - 1;

	for (;; at++) {
		if (!memcmp(at, want, n) && (at[n] == ' ' || !at[n]))
			return true;
		while (*at && *at != ' ')
			at++;
		if (!*at)
			return false;
	}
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

static int tell_linux(void)
{
	void *tree = (void *)TREE;
	u64 at = archive_at();
	fdt64_t cells[1 + T_COUNT];
	fdt32_t safe[2] = { 0, cpu_to_fdt32(1) };
	int node, i, err;

	if (fdt_path_offset(tree, "/memory") >= 0 || fdt_num_mem_rsv(tree))
		return ODD;		/* our tree has neither */
	node = fdt_add_subnode(tree, 0, "memory");
	if (node < 0)
		return ODD;
	cells[0] = cpu_to_fdt64(0x40000000);
	cells[1] = cpu_to_fdt64(0x80000000);
	err = fdt_setprop_string(tree, node, "device_type", "memory") ||
	      fdt_setprop(tree, node, "reg", cells, 16) ||
	      fdt_add_mem_rsv(tree, at, archive.bytes);
	bird_panel_fdt(tree);
	node = fdt_path_offset(tree, "/chosen");
	if (err || node < 0)
		return ODD;
	ticks[T_LEAVE] = counter();
	err = fdt_setprop_string(tree, node, "bootargs", choice.arguments) ||
	      fdt_setprop_u64(tree, node, "linux,initrd-start", at) ||
	      fdt_setprop_u64(tree, node, "linux,initrd-end", at + archive.bytes) ||
	      fdt_setprop_string(tree, node, "bird,boot-loader", "bird-boot 1") ||
	      fdt_setprop(tree, node, "bird,boot-safe", safe, sizeof(safe)) ||
	      cpu_report(tree, node) || spl_report(tree, node);
	cells[0] = cpu_to_fdt64(24000000);
	for (i = 0; i < T_COUNT; i++)
		cells[1 + i] = cpu_to_fdt64(ticks[i]);
	err = err || fdt_setprop(tree, node, "bird,boot-ticks", cells, sizeof(cells));
	cells[0] = cpu_to_fdt64(choice_bytes);
	cells[1] = cpu_to_fdt64(kernel.bytes);
	cells[2] = cpu_to_fdt64(archive.bytes);
	cells[3] = cpu_to_fdt64(tree_bytes);
	cells[4] = 0;
	err = err || fdt_setprop(tree, node, "bird,boot-file-bytes", cells, 5 * 8) || fdt_pack(tree);
	return err ? ODD : OK;
}

void __attribute__((noreturn)) boot(u64 entered, u32 tree)
{
	u32 count = readl(COUNT);
	int err;

	setbits_le32(PORT_I + 0x10, 1u << LED_PIN);
	clrsetbits_le32(PORT_I + 4, 0xfu << (LED_PIN % 8 * 4), SUNXI_GPIO_OUTPUT << (LED_PIN % 8 * 4));

	if ((count & ~0xffu) == COUNT_MAGIC && count & 0xff)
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
		u64 bytes = unpack_end();

		ticks[T_UNPACKED] = ticks[T_PLACED] = counter();
		err = bytes && placed(bytes) ? tell_linux() : ODD;
	}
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
	if (!says_it_runs(choice.arguments))
		writel(0, COUNT);
	go(KERNEL, TREE, 0, 0, 0);
}
