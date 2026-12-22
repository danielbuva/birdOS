// SPDX-License-Identifier: GPL-2.0+
// QEMU virt, after DRAM initialization. All offsets below belong
// to the one linked SPL checked by spl-read.py. Never jump to its output.
typedef unsigned long ulong;
typedef unsigned int u32;
typedef unsigned char u8;

static const struct fixture {
	ulong fail, blocks;
	u32 setup, caps, busy, length_errors;
	u8 fit[];
} *const disk = (void *)0x58000000;
enum { WIDE = 1, HIGH_SPEED = 2, REFUSE_SPEED = 4, REFUSE_WIDTH = 8 };
static u32 calls, polls, lengths, app, width, hz;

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
	emit("lba", start);
	emit("blocks", count);
	emit("buffer", (ulong)dst);
	if (++calls == disk->fail || start < 96 || !count ||
	    start - 96 + count > disk->blocks)
		return 0;
	for (ulong i = 0; i < count * 512; i++)
		dst[i] = disk->fit[(start - 96) * 512 + i];
	return count;
}

// Legacy interface in U-Boot v2026.01 include/mmc.h. Script the host
// callbacks, leaving card discovery, mode selection and mmc_bread in SPL.
struct cmd { u32 idx, type, arg, response[4]; };
struct data { u8 *dest; u32 flags, blocks, size; };
struct mmc_prefix { u32 unused[13], width, clock; };
struct ops {
	int (*send)(void *, struct cmd *, struct data *);
	int (*set_ios)(void *), (*init)(void *), (*getcd)(void *);
	ulong unused[4];
};
struct config {
	const char *name;
	const struct ops *ops;
	u32 caps, volts, min, max, blocks;
	u8 part;
};

static int send(void *card, struct cmd *cmd, struct data *data)
{
	// Synthetic SDHC, with the sector count of the B fixture. SCR and
	// switch data are byte arrays in bus order.
	u32 csize = 123473920 / 1024 - 1;
	u32 *r = cmd->response;
	u8 *buf = data ? data->dest : 0;

	// ACMD41, ACMD51 and the bus-width form of ACMD6 require CMD55.
	if (app != (cmd->idx == 41 || cmd->idx == 51 || (cmd->idx == 6 && !data))) {
		emit("app_mismatch", cmd->idx);
		return -5;
	}
	app = cmd->idx == 55;
	for (int i = 0; i < 4; i++)
		r[i] = 0;
	if (data && (data->flags != 1 || !data->blocks))
		return -5;
	switch (cmd->idx) {
	case 0: case 2: case 7: case 12:
		return 0;
	case 3:
		r[0] = 1 << 16;
		return 0;
	case 8:
		r[0] = cmd->arg;
		return 0;
	case 55:
		r[0] = 0x120;
		return 0;
	case 41:
		if (!polls) {
			emit("identify_width", width);
			emit("identify_clock", hz);
		}
		r[0] = 0x00ff8000 | (polls++ >= disk->busy ? 0xc0000000 : 0);
		return 0;
	case 9:
		r[0] = 0x400e0032;
		r[1] = 0x5b590000 | (csize >> 16);
		r[2] = csize << 16;
		r[3] = 0x02400001;
		return 0;
	case 51:
		if (!buf || data->size != 8)
			return -5;
		for (int i = 0; i < 8; i++)
			buf[i] = 0;
		buf[0] = 2;
		buf[1] = disk->caps & WIDE ? 5 : 1;
		buf[2] = 0x80;
		return 0;
	case 6:
		if (!data) { // ACMD6 sets the card's bus width
			if (!cmd->arg)
				return 0;
			if (cmd->arg != 2 || !(disk->caps & WIDE))
				return -5;
			if (disk->caps & REFUSE_WIDTH) {
				emit("refused_width", 4);
				return -5;
			}
			return 0;
		}
		if (data->size != 64)
			return -5;
		for (int i = 0; i < 64; i++)
			buf[i] = 0;
		buf[13] = 1 | (disk->caps & HIGH_SPEED);
		if (cmd->arg >> 31 && (cmd->arg & 15) == 1) {
			if (disk->caps & REFUSE_SPEED)
				emit("refused_speed_at_width", width);
			else if (disk->caps & HIGH_SPEED)
				buf[16] = 1;
		}
		return 0;
	case 16:
		emit("length", cmd->arg);
		return ++lengths <= disk->length_errors ? -5 : 0;
	case 17: case 18:
		emit("cmd", cmd->idx);
		if (!data || data->size != 512)
			return -5;
		return read_blocks(card, cmd->arg, data->blocks, buf) ? 0 : -5;
	default:
		emit("unexpected", cmd->idx);
		return -5;
	}
}

static int ok(void *card) { return 0; }
static int present(void *card) { return 1; }
static int set_ios(void *card)
{
	const struct mmc_prefix *mmc = card;

	width = mmc->width;
	hz = mmc->clock;
	return 0;
}

static void *negotiate(void)
{
	// MMC0 host limits from drivers/mmc/sunxi_mmc.c.
	static const struct ops ops = { send, set_ios, ok, present };
	static const struct config cfg = { "SD", &ops, 0x2000000e, 0x00300000,
					   400000, 52000000, 65535 };
	void (*list_init)(void) = (void *)0x27938;
	void *(*create)(const struct config *, void *) = (void *)0x27970;
	int (*init)(void *) = (void *)0x26e1c;

	list_init();
	void *card = create(&cfg, 0);
	if (!card)
		return 0;
	int err = init(card);
	emit("polls", polls);
	emit("init", (u32)err);
	if (err)
		return 0;
	emit("width", width);
	emit("clock", hz);
	return card;
}

void probe(void)
{
	static ulong card[512], boot[8] = {1}, image[32];
	int (*load)(void *, void *) = (void *)0x23e48; // spl_mmc_load_image
	ulong *desc = card + 0xd8 / 8;

	void *dev = card;
	if (disk->setup) {
		dev = negotiate();
		if (!dev)
			return;
	} else {
		// Control after initialization. blk_desc fields are lba, blksz,
		// log2blksz and block_read.
		desc[3] = 123473920;
		desc[4] = 512;
		desc[5] = 9;
		desc[17] = (ulong)read_blocks;
	}
	*(volatile ulong *)0x4ff80000 = (ulong)dev; // spl_mmc.c: mmc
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
