// SPDX-License-Identifier: GPL-2.0+
// QEMU virt, after DRAM and MMC initialization. All offsets below belong
// to the one linked SPL checked by spl-read.py. Never jump to its output.
typedef unsigned long ulong;
typedef unsigned int u32;
typedef unsigned char u8;

static ulong calls;

static void emit(const char *name, ulong value)
{
	volatile u32 *uart = (void *)0x09000000;
	while (*name)
		*uart = *name++;
	*uart = ' ';
	for (int i = 60; i >= 0; i -= 4)
		*uart = "0123456789abcdef"[(value >> i) & 15];
	*uart = '\n';
}

static ulong read_blocks(void *dev, ulong start, ulong count, u8 *dst)
{
	const ulong *fixture = (void *)0x58000000;
	const u8 *fit = (const u8 *)(fixture + 2);

	emit("lba", start);
	emit("blocks", count);
	emit("buffer", (ulong)dst);
	if (++calls == fixture[0] || start != 96 || !count || count > fixture[1])
		return 0;
	for (ulong i = 0; i < count * 512; i++)
		dst[i] = fit[i];
	return count;
}

void probe(void)
{
	static ulong card[512], boot[8] = {1}, image[32];
	int (*load)(void *, void *) = (void *)0x23c14; // spl_mmc_load_image
	ulong *desc = card + 0xd8 / 8;

	// Reuse initialized device 0. blk_desc fields are lba, blksz,
	// log2blksz and block_read. Only the FIT sectors exist.
	desc[3] = 123473920;
	desc[4] = 512;
	desc[5] = 9;
	desc[17] = (ulong)read_blocks;
	*(volatile ulong *)0x4ff80000 = (ulong)card; // spl_mmc.c: mmc
	emit("result", (u32)load(image, boot));
	emit("load", image[2]);
	emit("entry", image[3]);
	emit("dtb", image[4]);
	emit("size", (u32)image[6]);
	emit("allocated", *(u32 *)0x4fc0010c);
}

// As in stream.c, identity map guest RAM and the PL011 at EL1. Back
// the first 2 MiB (SPL at 0x20000) with RAM at 0x52000000. Give gd
// the same 1 MiB simple allocator below CONFIG_SPL_STACK_R_ADDR.
asm(".section .text.entry, \"ax\"\n"
    ".global entry\nentry:\n"
    "mov x1, #0x40100000\n mov sp, x1\n msr ttbr0_el1, x1\n"
    "ldr x2, =0x40000401\n str x2, [x1, #8]\n"
    "add x3, x1, #4096\n orr x2, x3, #3\n str x2, [x1]\n"
    "ldr x2, =0x09000405\n str x2, [x3, #576]\n"
    "ldr x2, =0x52000401\n str x2, [x3]\n"
    "mov x2, #0x44\n msr mair_el1, x2\n"
    "ldr x2, =0x80990019\n msr tcr_el1, x2\n"
    "dsb sy\n tlbi vmalle1\n dsb sy\n isb\n"
    "mrs x2, sctlr_el1\n orr x2, x2, #1\n msr sctlr_el1, x2\n isb\n"
    "mov x18, #0x4fc00000\n mov x2, #0x4fd00000\n str x2, [x18, #0x100]\n"
    "mov x2, #0x100000\n str w2, [x18, #0x108]\n"
    "bl probe\n"
    "movz x0, #0x8400, lsl #16\n movk x0, #8\n hvc #0\n"
    "1: wfe\n b 1b\n .ltorg\n .previous\n");
