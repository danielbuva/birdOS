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
#define P1 32768UL
#define SIZE 262144UL
#define REFERENCE 0x56000000UL
#define DESC 65536UL
#define CHECK(exp) do { if (!(exp)) { emit("failure", __LINE__); return 1; } } while (0)

extern void mem_malloc_init(ulong, ulong);
extern void bird_stream_begin(ulong, ulong, ulong);
extern void bird_stream_abort(int);
extern void bird_mmc_dma_progress(ulong, ulong, ulong, ulong);
#if INSTALLED
// The installed loader, without stream-size.patch: booti asks whether the
// overlapped decode of this frame finished, and decodes it itself if not.
extern void bird_stream_end(ulong);
extern _Bool bird_stream_ready(ulong, ulong, ulong *);
static _Bool installed_end(ulong size)
{
	bird_stream_end(size);
	return size;
}
static int installed_take(ulong src, ulong dst, ulong *input, ulong *len)
{
	static int asked;
	ulong end = 0;

	(void)input;
	if (asked++)
		return -1;
	if (!bird_stream_ready(src, dst, &end) || end > 0x3e00000)
		return 0;
	*len = end;
	return 1;
}
#define bird_stream_end installed_end
#define bird_stream_expect(size) 1
#define bird_stream_take installed_take
#else
extern _Bool bird_stream_end(ulong);
extern _Bool bird_stream_expect(ulong);
extern int bird_stream_take(ulong, ulong, ulong *, ulong *);
#endif
extern int image_decomp_type(const u8 *, ulong);
extern int image_decomp(int, ulong, ulong, int, void *, void *, ulong, u32, ulong *);
extern int booti_setup(ulong, ulong *, ulong *, int);
extern ulong stats[], mem_malloc_brk;
extern u8 bird_safe;
extern void bird_safe_begin(void);
extern void bird_safe_done(void);
extern int bird_safe_fdt(void *, int);
extern const void *fdt_getprop(const void *, int, const char *, int *);
extern u8 __bss_start[], __bss_end[];
extern void part_init(void *);
extern int part_get_info(void *, int, void *);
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
	union { ulong bad_sector, scenario; };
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

static ulong desc[32], dev[32], driver[32], ops[8], partition[32];
static ulong calls, sectors, mbr_reads, failed_reads;
// One 128 MiB FAT32 partition at 16 MiB. Only the partition needs backing RAM.
static const u8 mbr[512] = {
	[450] = 0x0c, [455] = 0x80, [460] = 4, [510] = 0x55, [511] = 0xaa,
};

#if REPLAY_CARD
#include "stream-mmc.h"
#endif

static ulong read_blocks(void *device, ulong start, ulong blocks, void *dst)
{
	const void *src;

	if (!start && blocks == 1) {
		src = mbr;
		mbr_reads++;
	} else if (blocks && start >= P1 && start < P1 + SIZE && blocks <= P1 + SIZE - start) {
		src = (void *)(DISK + (start - P1) * 512);
	} else {
		return 0;
	}
	calls++;
	sectors += blocks;
#if REPLAY_CARD
	ulong read = controller_read(src, start, blocks, dst);
	failed_reads += read != blocks;
	return read;
#else
	const struct reference *r = (void *)REFERENCE;
	ulong bytes = blocks * 512, seen = 0;
	int dma = !bird_safe && blocks >= 8 && blocks <= 65536 && !((ulong)dst & 63);
	// A final read failure at the block layer, after any controller retry.
	if (r->bad_sector && start <= P1 + r->bad_sector && P1 + r->bad_sector < start + blocks) {
		failed_reads++;
		return 0;
	}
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
#endif
}

static int load(const char *name, ulong dst, ulong len)
{
	ulong n = 0;
	// Every open re-enters part_init. In safe mode it drops the block cache.
	part_init(desc);
	return part_get_info(desc, 1, partition) ||
		partition[0] != P1 || partition[1] != SIZE || partition[2] != 512 ||
		fat_set_blk_dev(desc, partition) ||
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

#if TRACE_PHASES
enum { gap_fields = TRACE_PHASES == 1 ? 5 : 7 };
extern u32 sd_total, sd_gap_count, sd_rows[64][20], sd_gaps[64][gap_fields];
extern int bird_ticks_fdt(void *);
extern void bird_sd_fdt(void *, int);
extern int fdt_initrd(void *, ulong, ulong);
extern int fdt_shrink_to_minimum(void *, u32);

// Check the recorded commands or a maximum-size synthetic trace on a
// scratch copy of the real board tree.
static int trace_room(const struct reference *r, int tight)
{
	void *copy = (void *)0x4d000000;
	int room = r->dtb + 0x3000, len, chosen;
	const u32 *trace;

	CHECK(!fdt_open_into((void *)TREE, copy, room));
	CHECK(!bird_ticks_fdt(copy));
	CHECK(!fdt_initrd(copy, INITRD, INITRD + r->initrd));
	chosen = fdt_path_offset(copy, "/chosen");
	CHECK(chosen >= 0);
	if (tight) {
		room = fdt_shrink_to_minimum(copy, 0);
		CHECK(room > 0);
	}
#if !REPLAY_CARD
	sd_total = sd_gap_count = 64;
	sd_rows[63][19] = 0x155;
	sd_gaps[63][gap_fields - 1] = 0x355;
#endif
	bird_sd_fdt(copy, chosen);
	trace = fdt_getprop(copy, chosen, "bird,boot-sd", &len);
	if (tight) {
		CHECK(!trace);
	} else {
		CHECK(sd_total <= 64 && sd_gap_count <= 64);
		u32 header[] = { TRACE_PHASES, 20, sd_total, sd_total, 10000, sd_gap_count, sd_gap_count };
		CHECK(trace && len == sizeof(header) + sd_total * sizeof(sd_rows[0]) +
		      sd_gap_count * sizeof(sd_gaps[0]));
		for (int j = 0; j < 7; j++)
			CHECK(__builtin_bswap32(*trace++) == header[j]);
		for (u32 i = 0; i < sd_total; i++)
			for (int j = 0; j < 20; j++)
				CHECK(__builtin_bswap32(*trace++) == sd_rows[i][j]);
		for (u32 i = 0; i < sd_gap_count; i++)
			for (int j = 0; j < gap_fields; j++)
				CHECK(__builtin_bswap32(*trace++) == sd_gaps[i][j]);
	}
	len = fdt_shrink_to_minimum(copy, 0);
	CHECK(len > 0 && len <= room);
	CHECK(fdt_getprop(copy, chosen, "bird,boot-safe", &len) && len == 8);
	CHECK(fdt_getprop(copy, chosen, "bird,boot-jump", &len) && len == 16);
	CHECK(fdt_getprop(copy, chosen, "linux,initrd-start", &len) && len == 8);
	CHECK(fdt_getprop(copy, chosen, "linux,initrd-end", &len) && len == 8);
	return 0;
}
#endif

int place(void *virt)
{
	const struct reference *r = (void *)REFERENCE;
	const u8 *p = r->data;
	// These are RAM aliases of the guest's two register windows below.
	volatile u32 *word = (void *)0x4c000118, *watchdog = (void *)0x4c2090b0;
	u32 prior = r->mode == 3 ? 2 : r->mode == 1;
	u32 timer = prior < 2 ? 0xb1 : 0;
	ulong input = CAP, n = 0, addr = 0, image = 0;
	void *fdt = (void *)TREE;
	ulong base = __builtin_bswap64(INITRD);
	ulong end = __builtin_bswap64(INITRD + r->initrd + r->extra);

	for (u8 *b = __bss_start; b < __bss_end; b++)
		*b = 0;
	mem_malloc_init(0x4b000000, 0x1000000);
	// blk_desc.lba, blksz, bdev, udevice.driver, uclass_plat, driver.ops.
	desc[3] = P1 + SIZE;
	desc[4] = 512;
	desc[17] = (ulong)dev;
	dev[0] = (ulong)driver;
	dev[4] = (ulong)desc;
	driver[13] = (ulong)ops;
	ops[0] = (ulong)read_blocks;
	*word = prior ? 0x42534600 | prior : 0;
	watchdog[2] = 0xffffffff;
	bird_safe_begin();
	CHECK(bird_safe == !!prior && *word == 0x42534601 + prior);
	CHECK(watchdog[2] == timer);
	CHECK(timer ? watchdog[1] == 1 && watchdog[0] == 0x14af : !watchdog[0]);
#if REPLAY_CARD
	controller_start(r);
#endif
	part_init(desc); // The initial MMC probe precedes the selector open.
	CHECK(!load("MENU.CFG", CFG, r->cfg));
	bird_stream_begin(SRC, DST, CAP);
	if (load("KERNEL", SRC, r->frame)) {
		CHECK(r->bad_sector && failed_reads);
		CHECK(!bird_stream_end(0));
		CHECK(bird_stream_take(SRC, DST, &input, &n) < 0);
		CHECK(*word == 0x42534601 + prior && watchdog[2] == timer);
#if REPLAY_CARD
		controller_result(SRC);
#endif
		emit("read_error", r->bad_sector);
		return 2;
	}
	CHECK(!failed_reads);
	CHECK(bird_stream_end(r->frame));
	ulong failed = load("INITRD.GZ", INITRD, r->initrd) ? INITRD :
		load("BOARD.DTB", TREE, r->dtb) ? TREE : 0;
#if REPLAY_CARD
	controller_result(failed);
	if (failed) {
		CHECK(failed_reads && !bird_stream_end(0));
		CHECK(*word == 0x42534601 + prior && watchdog[2] == timer);
		emit("read_error", r->scenario);
		return 2;
	}
#endif
	CHECK(!failed);
	CHECK(!failed_reads);
	int type = image_decomp_type((const u8 *)SRC, 2);
	CHECK(type == 5 || type == 6);
	int streamed = !bird_safe;
#if REPLAY_CARD
	// The first MBR read precedes stream_begin. That retry turns off
	// DMA, but there is no decode to abort yet.
	streamed = streamed && (!restarts || trial == MBR);
#endif
	CHECK(decode(type, input, &n) == streamed);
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
	emit("mbr", mbr_reads);
	CHECK(mbr_reads == (bird_safe ? 5 : 1));
	emit("reads", calls);
	emit("sectors", sectors);
	emit("during", stats[2]);
	emit("after", stats[3]);
	CHECK(bird_stream_take(SRC, DST, &input, &n) < 0);
	if (r->mode == 2)
		return faults(type, r);
#if TRACE_PHASES
	CHECK(!trace_room(r, 0));
#if !REPLAY_CARD
	CHECK(!trace_room(r, 1));
#endif
#endif

	// Keep QEMU's hardware description after checking the real DTB. Only
	// the test files following the archive come from a separate loader.
	CHECK(!fdt_open_into(virt, fdt, 0x200000));
	int chosen = fdt_path_offset(fdt, "/chosen");
	CHECK(chosen >= 0);
	CHECK(!fdt_setprop(fdt, chosen, "linux,initrd-start", &base, 8));
	CHECK(!fdt_setprop(fdt, chosen, "linux,initrd-end", &end, 8));
	CHECK(!bird_stream_fdt(fdt, chosen));
	CHECK(!bird_safe_fdt(fdt, chosen));
	int bytes;
	const u32 *state = fdt_getprop(fdt, chosen, "bird,boot-safe", &bytes);
	CHECK(state && bytes == 8 && __builtin_bswap32(state[0]) == prior &&
	      __builtin_bswap32(state[1]) == !!timer);
	bird_safe_done();
	CHECK(!*word && watchdog[2] == timer);
	emit("handoff", n);
	return 0;
}

// As in test-direct.c. EL1 identity maps normal guest RAM and a Device
// UART. A second-level table backs RTC and watchdog windows with ordinary
// RAM after malloc. These record register writes, with no timer side effects.
// x18 points at gd with full malloc and silent console flags.
asm(".section .text.entry, \"ax\"\n"
    ".global entry\nentry:\n"
    "mov x1, #0x40100000\n mov sp, x1\n msr ttbr0_el1, x1\n"
    "ldr x2, =0x40000401\n str x2, [x1, #8]\n"
    "add x3, x1, #4096\n orr x2, x3, #3\n str x2, [x1]\n"
    "ldr x2, =0x09000405\n str x2, [x3, #576]\n" // virt PL011
    "ldr x2, =0x4c000401\n str x2, [x3, #448]\n" // 0x07000000
    "ldr x2, =0x4c200401\n str x2, [x3, #192]\n" // 0x03000000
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
