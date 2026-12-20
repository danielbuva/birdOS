// SPDX-License-Identifier: GPL-2.0+
// Diskless QEMU virt. Run the linked FAT reader and decoder with a memory
// block device. The addresses and ABI below are tied to stream.py's hashes.
typedef unsigned long ulong;
typedef unsigned int u32;
typedef unsigned char u8;
#define SRC 0x44000000UL
#define DST 0x40200000UL
#define CAP (SRC - DST)
#define INITRD 0x4ff00000UL
#define TREE 0x4fa00000UL
#define CFG 0x4fe00000UL
#define DISK 0x58000000UL
#define REFERENCE 0x56000000UL
#define DESC 65536UL
#define CHECK(exp) do { if (!(exp)) { emit("failure", __LINE__); return 1; } } while (0)

extern void mem_malloc_init(ulong, ulong);
extern void bird_stream_begin(ulong, ulong, ulong);
extern void bird_stream_abort(int);
extern void bird_mmc_dma_progress(ulong, ulong, ulong, ulong);
extern _Bool bird_stream_end(ulong);
extern _Bool bird_stream_expect(ulong);
extern int bird_stream_take(ulong, ulong, ulong *, ulong *);
extern int image_decomp_type(const u8 *, ulong);
extern int image_decomp(int, ulong, ulong, int, void *, void *, ulong, u32, ulong *);
extern int booti_setup(ulong, ulong *, ulong *, int);
extern ulong stats[], mem_malloc_brk;
extern u8 bird_safe;
extern u8 __bss_start[], __bss_end[];
extern int fat_set_blk_dev(void *, void *);
extern int fat_read_file(const char *, void *, ulong, ulong, ulong *);
extern void *memcpy(void *, const void *, ulong);
extern int memcmp(const void *, const void *, ulong);
extern int fdt_open_into(const void *, void *, int);
extern int fdt_setprop(void *, int, const char *, const void *, int);
extern int fdt_path_offset(const void *, const char *);
extern int bird_stream_fdt(void *, int);

struct reference {
	ulong frame, image, cfg, initrd, dtb, mode, extra;
	u8 data[];
};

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

static ulong desc[32], dev[32], driver[32], ops[8], partition[16];
static ulong calls, sectors;

static ulong read_blocks(void *device, ulong start, ulong blocks, void *dst)
{
	const void *src = (void *)(DISK + start * 512);
	ulong bytes = blocks * 512, seen = 0;
	int dma = !bird_safe && blocks >= 8 && blocks <= 65536 && !((ulong)dst & 63);

	if (!blocks || start >= 262144 || blocks > 262144 - start)
		return 0;
	calls++;
	sectors += blocks;
	// Expose only the reported prefix. The real engine may already have
	// written more. No time, bus rate or controller behavior is simulated.
	if (dma) {
		bird_mmc_dma_progress((ulong)dst, 0, 0, bytes);
		for (ulong closed = 2 * DESC; closed < bytes; closed += DESC) {
			memcpy(dst + seen, src + seen, DESC);
			seen += DESC;
			bird_mmc_dma_progress((ulong)dst, seen, closed, bytes);
		}
	}
	memcpy(dst + seen, src + seen, bytes - seen);
	if (dma)
		bird_mmc_dma_progress((ulong)dst, bytes, bytes, bytes);
	return blocks;
}

static int load(const char *name, ulong dst, ulong len)
{
	ulong n = 0;
	return fat_set_blk_dev(desc, partition) ||
		fat_read_file(name, (void *)dst, 0, 0, &n) || n != len;
}

static int decode(int type, ulong input, ulong *len)
{
	int use = bird_stream_take(SRC, DST, &input, len);
	if (use)
		return use;
	// The same fallback as cmd/booti.c, including the narrowed length.
	if (image_decomp(type, 0, SRC, 2, (void *)DST, (void *)SRC, input, CAP, len))
		return -1;
	return 0;
}

// Keep intact bytes beyond the declared EOF. Accidentally decoding a stale
// suffix must fail this test even when it produces the right Image.
static int faults(int type, const struct reference *r)
{
	ulong input = CAP, len = 0, heap = 0;
	bird_stream_begin(SRC, DST, CAP);
	u32 first = *(volatile u32 *)SRC;
	CHECK(!bird_stream_expect(0) && !bird_stream_expect(3));
	CHECK(!fat_set_blk_dev(desc, partition));
	CHECK(fat_read_file("WIDE.BAD", (void *)SRC, 0, 0, &len) < 0);
	CHECK(*(volatile u32 *)SRC == first && !bird_stream_end(0));
	CHECK(bird_stream_take(SRC, DST, &input, &len) < 0);

	bird_stream_begin(SRC, DST, CAP);
	CHECK(!fat_read_file("KERNEL", (void *)SRC, 0, 512, &len) && len == 512);
	CHECK(!bird_stream_expect(r->frame));
	CHECK(!bird_stream_end(len));
	CHECK(bird_stream_take(SRC, DST, &input, &len) < 0);

	bird_stream_begin(SRC, DST, CAP);
	CHECK(bird_stream_expect(r->frame) && bird_stream_end(r->frame));
	CHECK(bird_stream_take(SRC, DST + 16, &input, &len) < 0);
	CHECK(bird_stream_take(SRC, DST, &input, &len) < 0);
	for (int safe = 0; safe < 2; safe++) {
		bird_safe = safe;
		for (int delta = -1; delta <= 1; delta += 2) {
			ulong size = r->frame + delta;
			bird_stream_begin(SRC, DST, CAP);
			CHECK(!load(delta < 0 ? "SHORT.BAD" : "LONG.BAD", SRC, size));
			CHECK(bird_safe || stats[2]);
			CHECK(bird_stream_end(size));
			CHECK(decode(type, CAP, &len) < 0);
		}
	}
	bird_safe = 0;
	for (int i = 0; i < 5; i++) {
		bird_stream_begin(SRC, DST, CAP);
		CHECK(bird_stream_expect(r->frame));
		if (i < 3) {
			// Publish a proper prefix and then lose the transfer, or
			// fail a later one after the kernel read was sealed.
			bird_mmc_dma_progress(SRC, r->frame - DESC, r->frame,
					      r->frame + 1048576);
			CHECK(stats[2]);
		}
		if (i == 0)
			bird_stream_abort(-5);
		CHECK(bird_stream_end(r->frame));
		if (i == 1)
			bird_stream_abort(-5);
		if (i == 2)
			CHECK(!bird_stream_end(0));
		*(volatile u8 *)DST ^= 1;
		CHECK(decode(type, CAP, &len) == (i >= 3));
		CHECK(len == r->image && !memcmp((void *)DST, r->data, len));
		if (i == 3)
			heap = mem_malloc_brk;
		if (i == 4)
			CHECK(heap == mem_malloc_brk);
	}
	emit("faults", r->frame);
	return 2;
}

int place(void *virt)
{
	const struct reference *r = (void *)REFERENCE;
	const u8 *p = r->data;
	ulong input = CAP, n = 0, addr = 0, image = 0;
	void *fdt = (void *)TREE;
	ulong base = __builtin_bswap64(INITRD);
	ulong end = __builtin_bswap64(INITRD + r->initrd + r->extra);

	for (u8 *b = __bss_start; b < __bss_end; b++)
		*b = 0;
	mem_malloc_init(0x4b000000, 0x1000000);
	// blk_desc.blksz, bdev, udevice.driver, uclass_plat, driver.ops.
	desc[4] = 512;
	desc[17] = (ulong)dev;
	dev[0] = (ulong)driver;
	dev[4] = (ulong)desc;
	driver[13] = (ulong)ops;
	ops[0] = (ulong)read_blocks;
	partition[1] = 262144;
	partition[2] = 512;
	bird_safe = r->mode == 1;
	CHECK(!load("MENU.CFG", CFG, r->cfg));
	bird_stream_begin(SRC, DST, CAP);
	CHECK(!load("KERNEL", SRC, r->frame));
	CHECK(bird_stream_end(r->frame));
	CHECK(!load("INITRD.GZ", INITRD, r->initrd));
	CHECK(!load("BOARD.DTB", TREE, r->dtb));
	int type = image_decomp_type((const u8 *)SRC, 2);
	CHECK(type == 5 || type == 6);
	CHECK(decode(type, input, &n) == !bird_safe);
	CHECK(n == r->image);
	CHECK(!booti_setup(DST, &addr, &image, 0) &&
	      addr == DST && image >= n && image <= CAP);
	CHECK(!memcmp((void *)DST, p, n));
	p += n;
	CHECK(!memcmp((void *)CFG, p, r->cfg));
	p += r->cfg;
	CHECK(!memcmp((void *)INITRD, p, r->initrd));
	p += r->initrd;
	CHECK(!memcmp((void *)TREE, p, r->dtb));
	emit("reads", calls);
	emit("sectors", sectors);
	emit("during", stats[2]);
	emit("after", stats[3]);
	CHECK(bird_stream_take(SRC, DST, &input, &n) < 0);
	if (r->mode == 2)
		return faults(type, r);

	// Keep QEMU's hardware description after checking the real DTB. Only
	// the test files following the archive come from a separate loader.
	CHECK(!fdt_open_into(virt, fdt, 0x200000));
	int chosen = fdt_path_offset(fdt, "/chosen");
	CHECK(chosen >= 0);
	CHECK(!fdt_setprop(fdt, chosen, "linux,initrd-start", &base, 8));
	CHECK(!fdt_setprop(fdt, chosen, "linux,initrd-end", &end, 8));
	CHECK(!bird_stream_fdt(fdt, chosen));
	emit("handoff", n);
	return 0;
}

// As in test-direct.c. EL1 identity maps normal guest RAM and a Device
// UART. x18 points at gd with full malloc and silent console flags.
asm(".section .text.entry, \"ax\"\n"
    ".global entry\nentry:\n"
    "mov x1, #0x40100000\n mov sp, x1\n msr ttbr0_el1, x1\n"
    "ldr x2, =0x40000401\n str x2, [x1, #8]\n"
    "mov x2, #0x405\n str x2, [x1]\n"
    "mov x2, #0x44\n msr mair_el1, x2\n"
    "ldr x2, =0x80990019\n msr tcr_el1, x2\n"
    "dsb sy\n tlbi vmalle1\n dsb sy\n isb\n"
    "mrs x20, sctlr_el1\n orr x2, x20, #1\n msr sctlr_el1, x2\n isb\n"
    "mov x18, #0x48e00000\n mov x2, #0x244\n str x2, [x18, #64]\n"
    "bl place\n"
    "cbnz w0, 1f\n"
    "dsb sy\n msr sctlr_el1, x20\n isb\n ic iallu\n dsb sy\n isb\n"
    "mov x0, #0x4fa00000\n mov x1, xzr\n mov x2, xzr\n mov x3, xzr\n"
    "mov x4, #0x40200000\n br x4\n"
    "1: movz x0, #0x8400, lsl #16\n movk x0, #8\n hvc #0\n"
    "2: wfe\n b 2b\n .ltorg\n .previous\n");
