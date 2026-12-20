// SPDX-License-Identifier: GPL-2.0+
// Diskless guest. Script the Sunxi register windows using the same
// extracted driver and retry code as the host controller tests. Only
// release bytes when the driver observes a descriptor or reads the FIFO.
typedef unsigned int uint;
#define EIO 5
#define ETIMEDOUT 110
#define ENOMEDIUM 123
#include "mmc-script.h"

enum scenario { ORDINARY, PAUSE, REGIONS, MBR, FAT, RETRY, REPEAT, EXPIRE, ARCHIVE, BOARD,
		FAIL_ARCHIVE, FAIL_BOARD };
static const u8 *source;
static ulong target, destination, transferred, next_pause, requested, bytes, buffer;
static unsigned trial, waits, attempts, restarts, stops, progress, commands;
static bool engine, active, ready, delayed;
static ulong resume_at, regions;

// Advance a blocked transfer on the polling timer. The extra STATUS
// snapshot in sd_finish must not itself advance the simulated card.
static ulong get_timer(ulong start)
{
	if (active && resume_at > us)
		us += min(resume_at - us, 1000);
	return us / 1000 - start;
}

static void __attribute__((noreturn)) model_failure(int line)
{
	emit("failure", 10000 + line);
	asm volatile("movz x0, #0x8400, lsl #16\n movk x0, #8\n hvc #0" ::: "x0");
	__builtin_unreachable();
}

#define REQUIRE(x) do { if (!(x)) model_failure(__LINE__); } while (0)
#define hang() model_failure(__LINE__)
#define bird_boot_failed() model_failure(__LINE__)
extern void bird_stream_note(u64);
#if TRACE_PHASES
typedef u32 fdt32_t;
struct fdt_reserve_entry { u64 address, size; };
#define cpu_to_fdt32(x) __builtin_bswap32(x)
#define fdt_totalsize(b) __builtin_bswap32(((const u32 *)(b))[1])
#define fdt_off_dt_strings(b) __builtin_bswap32(((const u32 *)(b))[3])
#define fdt_size_dt_strings(b) __builtin_bswap32(((const u32 *)(b))[8])
extern int fdt_setprop_placeholder(void *, int, const char *, int, void **);
extern void *memset(void *, int, ulong);
static ulong timer_get_us(void) { return us; }
#endif
#include "driver.h"

// Keep the command acknowledged while withholding the next data.
// Simulated time advances only on I/O, independently of the guest CPU.
static bool waiting(void)
{
	if (trial == REGIONS) {
		// Exercise the hypothesis, including each short metadata read.
		// Two waits can fall in the same descriptor.
		ulong end = min(bytes, transferred + (engine ? DESC : 128));
		ulong due = 1 + (requested + (end - 1) / 512) / 4096 - requested / 4096;
		if (due > regions) {
			resume_at = us + (due - regions) * 30400;
			waits += due - regions;
			regions = due;
		}
		return us < resume_at;
	}
	if (!active || transferred < next_pause)
		return false;
	if (!delayed) {
		waits++;
		delayed = true;
		resume_at = trial == PAUSE ? us + 246000 : ~0UL;
		if (waits == 1)
			progress = stats[2];
		if (trial == EXPIRE)
			us = (bird_card_start + BIRD_CARD_BUDGET_MS - 1) * 1000;
	}
	return us < resume_at;
}

static u32 io_read(u32 *p)
{
	if (p == &regs.gctrl)
		return *p &= ~SUNXI_MMC_GCTRL_RESET;
	if (p == &regs.dmac)
		return *p &= ~SUNXI_MMC_IDMAC_RESET;
	if (p == &regs.cmd)
		return *p &= ~(u32)SUNXI_MMC_CMD_START;
	if (p == &regs.status) {
		if (active && !engine && transferred < regs.bytecnt) {
			if (waiting())
				return SUNXI_MMC_STATUS_FIFO_EMPTY;
			if (!(transferred % 512))
				us += 22;
			return 32 << 17;
		}
		return SUNXI_MMC_STATUS_FIFO_EMPTY;
	}
	if (p == &regs.fifo) {
		u32 word;
		REQUIRE(active && !engine && transferred + 4 <= regs.bytecnt);
		__builtin_memcpy(&word, source + transferred, 4);
		transferred += 4;
		return word;
	}
	if (p == &regs.rint) {
		if (active && engine && transferred < regs.bytecnt) {
			ready = !waiting();
			if (!ready || transferred + DESC < regs.bytecnt)
				return SUNXI_MMC_RINT_COMMAND_DONE;
		}
		return SUNXI_MMC_RINT_COMMAND_DONE | SUNXI_MMC_RINT_AUTO_COMMAND_DONE |
			SUNXI_MMC_RINT_DATA_OVER;
	}
	if (p == &regs.idst)
		return BIT(1);
	if ((ulong)p >= (ulong)bird_des && (ulong)p < (ulong)(bird_des + BIRD_IDMA_DES)) {
		if (!ready)
			return *p;
		ulong i = transferred / DESC;
		ulong count = min(regs.bytecnt - transferred, DESC);
		ulong dst = (ulong)bird_des[i].buf_addr << 2;
		REQUIRE(active && engine && p == &bird_des[i].config && count);
		REQUIRE(dst == destination + transferred && bird_des[i].buf_size == count % DESC);
		memcpy((void *)dst, source + transferred, count);
		us += 22 * (count / 512);
		transferred += count;
		ready = false;
		return *p &= ~BIRD_DES0_OWN;
	}
	return *p;
}

static void io_write(u32 value, u32 *p)
{
	*p = value;
	if (p != &regs.cmd)
		return;
	if ((value & 63) == MMC_CMD_STOP_TRANSMISSION) {
		active = false;
		stops++;
	}
	if (!(value & SUNXI_MMC_CMD_DATA_EXPIRE))
		return;
	active = true;
	commands++;
	engine = regs.dmac & SUNXI_MMC_IDMAC_ENABLE;
	REQUIRE(regs.arg == requested && regs.bytecnt == bytes && destination == buffer);
	REQUIRE((value & 63) == (bytes == 512 ? MMC_CMD_READ_SINGLE_BLOCK : MMC_CMD_READ_MULTIPLE_BLOCK));
	REQUIRE(!engine || (!bird_safe && !restarts));
	REQUIRE(engine || (regs.gctrl & SUNXI_MMC_GCTRL_ACCESS_BY_AHB));
	ready = delayed = false;
	resume_at = us;
	transferred = 0;
	next_pause = ~0UL;
	if (trial == REGIONS) {
		regions = 0;
		attempts += 1 + (requested + bytes / 512 - 1) / 4096 - requested / 4096;
	} else if (!waits && ((trial == MBR && !requested) || (trial == FAT && requested == P1 + 38))) {
		REQUIRE(!engine);
		next_pause = 0;
		attempts++;
	} else if (target >= destination && target - destination < regs.bytecnt &&
	    (!waits || trial == REPEAT || trial >= FAIL_ARCHIVE)) {
		REQUIRE(engine == (!bird_safe && !restarts));
		next_pause = ALIGN_DOWN(target - destination, DESC);
		attempts++;
	}
}

static int mmc_send_cmd(struct mmc *mmc, struct mmc_cmd *cmd, struct mmc_data *data)
{
	destination = (ulong)data->dest;
	int ret = sunxi_mmc_send_cmd_common(&host, mmc, cmd, data);
	REQUIRE(ret || transferred == data->blocks * 512);
	active = false;
	return ret;
}

static int mmc_init(struct mmc *mmc)
{
	REQUIRE(!mmc->has_init && !mmc->init_in_progress && bird_dma_off && !restarts);
	restarts++;
	mmc->has_init = 1;
	// A retry must replace partial input and abandon every earlier
	// output byte, including a sealed decode during an auxiliary file.
	*(u8 *)destination ^= 1;
	*(u8 *)DST ^= 1;
	if (trial == FAIL_ARCHIVE || trial == FAIL_BOARD)
		target = trial == FAIL_ARCHIVE ? INITRD : TREE;
	return 0;
}
#include "read.h"

static void controller_start(const struct reference *r)
{
	trial = r->scenario;
	target = trial == ORDINARY || trial == MBR || trial == FAT ? 0 :
		 trial == ARCHIVE ? INITRD + r->initrd / 2 :
		 trial == BOARD ? TREE : SRC + 3 * r->frame / 4;
	disk.lba = P1 + SIZE;
	card = (struct mmc){ .dev = &device, .capacity = disk.lba * 512,
		.high_capacity = 1, .read_bl_len = 512, .has_init = 1 };
}

static ulong controller_read(const void *src, ulong start, ulong blocks, void *dst)
{
	source = src;
	requested = start;
	bytes = blocks * 512;
	buffer = (ulong)dst;
	return mmc_bread(&device, start, blocks, dst);
}

static void controller_result(ulong failed)
{
	emit("progress", progress);
	emit("waits", waits);
	emit("restarts", restarts);
	emit("commands", commands);
	emit("script_us", us);
	REQUIRE(commands == calls + restarts);
	REQUIRE(waits == attempts);
	if (trial == REGIONS)
		REQUIRE(waits > calls && us == 22 * sectors + 30400 * waits);
	else
		REQUIRE(waits == (trial == REPEAT || trial >= FAIL_ARCHIVE ? 2 : trial != ORDINARY));
	REQUIRE(restarts == (trial >= MBR && trial != EXPIRE));
	REQUIRE(stops == (trial >= MBR ? waits : 0));
	ulong expected = trial == REPEAT || trial == EXPIRE ? SRC :
		trial == FAIL_ARCHIVE ? INITRD : trial == FAIL_BOARD ? TREE : 0;
	REQUIRE(failed == expected && bird_card_dead == !!failed);
	REQUIRE(!bird_safe || !progress);
	REQUIRE(bird_safe || (trial != PAUSE && trial < RETRY) || progress);
#if TRACE_PHASES
	REQUIRE(sd_total == commands && sd_total <= SD_KEEP);
	unsigned errors = 0;
	for (unsigned i = 0; i < sd_total; i++) {
		u32 flags = sd_rows[i][SD_FLAGS];
		REQUIRE(!!(flags & 2) == !!bird_safe && !!(flags & 4) == !!errors);
		REQUIRE(!(flags & 1) || (!bird_safe && !errors));
		errors += !!(flags & 8);
	}
	REQUIRE(errors == stops);
	if (trial == PAUSE)
		REQUIRE(sd_gap_count == 1 && sd_gaps[0][5] != SD_NONE);
	if (trial == REGIONS) {
		unsigned found = 0;
		REQUIRE(sd_gap_count <= SD_GAPS);
		for (unsigned i = 0; i < sd_gap_count; i++) {
			REQUIRE(sd_gaps[i][5] != SD_NONE);
			found += (sd_gaps[i][3] - sd_gaps[i][2]) / 30400;
		}
		REQUIRE(found == waits);
	}
#endif
}
