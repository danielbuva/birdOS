// SPDX-License-Identifier: GPL-2.0+
// The generated headers contain real U-Boot code, without its platform headers.
// Script only the register interface and surrounding card services.
#include <assert.h>
#include <errno.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>

typedef unsigned long ulong, lbaint_t;
typedef uint32_t u32;
typedef uint64_t u64;
#ifndef ENOMEDIUM
#define ENOMEDIUM ENODEV
#endif
#define CONFIG_ARCH_SUNXI 1
#define CONFIG_SUN50I_GEN_H6 1
#define CONFIG_SUNXI_GEN_NCAT2 0
#define CONFIG_IS_ENABLED(x) ENABLE_##x
#define ENABLE_BLK 1
#define ENABLE_MMC_TINY 0
#define IS_ENABLED(x) (x)
#define __aligned(x) __attribute__((aligned(x)))
#define ARCH_DMA_MINALIGN 64
#define DIV_ROUND_UP(x,d) (((x) + (d) - 1) / (d))
#define ALIGN_DOWN(x,a) ((x) & ~((a) - 1UL))
#define ALIGN(x,a) ALIGN_DOWN((x) + (a) - 1, a)
#define min(x,y) ((x) < (y) ? (x) : (y))
#define BIT(n) (1UL << (n))
#define MMC_CMD_STOP_TRANSMISSION 12
#define MMC_CMD_READ_SINGLE_BLOCK 17
#define MMC_CMD_READ_MULTIPLE_BLOCK 18
#define MMC_DATA_READ 1
#define MMC_DATA_WRITE 2
#define MMC_RSP_PRESENT 1
#define MMC_RSP_BUSY 2
#define MMC_RSP_136 4
#define MMC_RSP_CRC 8
#define MMC_RSP_R1 (MMC_RSP_PRESENT | MMC_RSP_CRC)
#define pr_debug(...)
#define debug(...) ((void)0)
#define log_err(...)
#include "registers.h"

struct sunxi_mmc_priv { unsigned fatal_err; struct sunxi_mmc *reg; };
struct blk_desc { int devnum, hwpart; ulong lba; };
struct udevice { struct sunxi_mmc_priv *priv; struct blk_desc *blk; };
struct mmc {
	struct udevice *dev;
	u32 cid[4], high_capacity, read_bl_len, has_init, init_in_progress;
	u64 capacity;
};
struct mmc_cmd { u32 cmdidx, resp_type, cmdarg, response[4]; };
struct mmc_data { union { void *src, *dest; }; u32 blocks, blocksize, flags; };
static struct sunxi_mmc regs;
static struct sunxi_mmc_priv host = { 0, &regs };
static struct blk_desc disk = { 0, 0, 131072 };
static struct udevice device = { &host, &disk };
static struct mmc card;
static bool bird_safe, bird_card_dead;
static jmp_buf escape;
enum { TIMED_OUT = 1, HALTED };
static unsigned long us;
static int final, part, aborts, restarts, failures;
static u32 io_read(u32 *p);
static void io_write(u32 v, u32 *p);

#define dev_get_priv(d) ((d)->priv)
#define dev_get_uclass_plat(d) ((d)->blk)
#define readl(p) io_read((u32 *)(p))
#define readl_relaxed(p) readl(p)
#define writel(v,p) io_write((u32)(v), (u32 *)(p))
#define setbits_le32(p,v) writel(readl(p) | (v), p)
#define clrbits_le32(p,v) writel(readl(p) & ~(v), p)
#define dmb() ((void)0)
#define flush_dcache_range(a,b) ((void)0)
#define invalidate_dcache_range(a,b) ((void)(a), (void)(b))
#define bird_stream_abort(e) (aborts++)
#define bird_stream_note(x) ((void)0)
#define bird_boot_failed() (failures++)
#define hang() longjmp(escape, HALTED)
static void udelay(ulong delta) { us += delta; }
static ulong get_timer(ulong start) { return us / 1000 - start; }
static void bird_mmc_dma_progress(ulong buf, ulong seen, ulong closed, ulong bytes)
{
	assert(seen <= closed && closed <= bytes);
	if (seen == bytes)
		final++;
	else if (seen)
		part++;
}
#include "driver.h"

enum fault {
	OK, NO_RX, DMA_PART, DMA_EMPTY, DMA_LATE, DMA_BAD, DMA_TAIL, DMA_SHORT, DMA_WAIT, DMA_WEDGED,
	DMA_SETUP, SOFT_SETUP, LATE_CMD, PIO_ZERO, PIO_EMPTY, PIO_OVER,
	PIO_LATE, PIO_SLOW, BUSY, CMD, CLOCK, CARD_RESET, NEW_CID,
	NEW_CAPACITY, NEW_WIDTH, NEW_ADDR, BAD_INIT, BOTH, RECOVER, STOP
};
static enum fault fault;
static unsigned dma, pio, stops, misordered, fifo, polls, resets;
static bool active, stopping;
static ulong issue, reset_at;
static u32 buffer[65543 * 128] __aligned(64);

static u32 io_read(u32 *p)
{
	if (++polls > 200000)
		longjmp(escape, TIMED_OUT);
	if (p == &regs.fifo) {
		fifo++;
		return 0xabcdef;
	}
	if (p == &regs.gctrl) {
		us += 10;
		if (fault == DMA_SHORT && us - reset_at < 4000)
			return *p;
		if ((fault == DMA_WEDGED && dma) || (fault == DMA_SETUP && !dma) ||
		    (fault == CARD_RESET && resets))
			return *p;
		return *p &= ~SUNXI_MMC_GCTRL_RESET;
	}
	if (p == &regs.dmac) {
		us += 10;
		if (fault != SOFT_SETUP)
			*p &= ~SUNXI_MMC_IDMAC_RESET;
		return *p;
	}
	if (p == &regs.cmd) {
		us += 1000;
		if (fault != CLOCK)
			*p &= ~(u32)SUNXI_MMC_CMD_START;
		return *p;
	}
	if (p == &regs.status) {
		us += 1000;
		if (stopping)
			return fault == STOP ? SUNXI_MMC_STATUS_CARD_DATA_BUSY : 0;
		if (fault == BUSY)
			return SUNXI_MMC_STATUS_CARD_DATA_BUSY;
		if (fault == PIO_ZERO)
			return 0;
		if (fault == PIO_EMPTY || fault == BOTH)
			return SUNXI_MMC_STATUS_FIFO_EMPTY;
		if (fault == PIO_OVER)
			return 33 << 17;
		if (fault == PIO_SLOW)
			us += 30000;
		return 32 << 17;
	}
	if (p == &regs.rint) {
		us += 1000;
		if (stopping)
			return fault == STOP ? 0 : SUNXI_MMC_RINT_COMMAND_DONE;
		if (fault == CMD || fault == CLOCK)
			return 0;
		if (active && fault >= CARD_RESET)
			return SUNXI_MMC_RINT_DATA_CRC_ERROR;
		if (active && (fault == DMA_PART || fault == DMA_EMPTY))
			return SUNXI_MMC_RINT_COMMAND_DONE;
		if (active && fault == DMA_WAIT && (us - issue) < 246000)
			return SUNXI_MMC_RINT_COMMAND_DONE;
		if (active && fault == DMA_LATE)
			us += 50000;
		return (active && fault == LATE_CMD ? 0 : SUNXI_MMC_RINT_COMMAND_DONE) |
			SUNXI_MMC_RINT_AUTO_COMMAND_DONE | SUNXI_MMC_RINT_DATA_OVER;
	}
	if (p == &regs.idst && active && fault == DMA_TAIL && !regs.dmac)
		return BIT(2);
	if (p == &regs.idst && active)
		return fault == DMA_BAD ? BIT(2) : fault == NO_RX ? 0 : BIT(1);
	if ((uintptr_t)p >= (uintptr_t)bird_des &&
	    (uintptr_t)p < (uintptr_t)(bird_des + BIRD_IDMA_DES)) {
		if (fault == DMA_EMPTY || (fault == DMA_WAIT && us - issue < 246000) ||
		    (fault == DMA_PART && (uintptr_t)p >= (uintptr_t)&bird_des[2].config))
			return *p;
		return *p &= ~BIRD_DES0_OWN;
	}
	return *p;
}

static void io_write(u32 v, u32 *p)
{
	*p = v;
	if (p == &regs.gctrl && (v & SUNXI_MMC_GCTRL_DMA_RESET))
		reset_at = us;
	if (p == &regs.gctrl && (v & SUNXI_MMC_GCTRL_SOFT_RESET))
		resets++;
	if (p != &regs.cmd)
		return;
	stopping = (v & 63) == MMC_CMD_STOP_TRANSMISSION;
	if (stopping)
		stops++;
	if (!(v & SUNXI_MMC_CMD_DATA_EXPIRE))
		return;
	active = regs.dmac & SUNXI_MMC_IDMAC_ENABLE;
	issue = us;
	if (active) {
		unsigned n = DIV_ROUND_UP(regs.bytecnt, BIRD_IDMA_LEN);

		assert(n && n <= BIRD_IDMA_DES);
		assert(bird_des[0].config & BIRD_DES0_FD);
		assert(bird_des[n - 1].config & BIRD_DES0_LD);
		assert(bird_des[n - 1].buf_size == regs.bytecnt % BIRD_IDMA_LEN);
		assert(!bird_des[n - 1].next && !(bird_des[n - 1].config & BIRD_DES0_DIC));
		for (unsigned i = 0; i < n; i++) {
			assert(bird_des[i].config & BIRD_DES0_OWN);
			assert(bird_des[i].buf_addr == (0x41000000 + i * BIRD_IDMA_LEN) >> 2);
		}
		dma++;
	} else {
		pio++;
		misordered += !(regs.gctrl & SUNXI_MMC_GCTRL_ACCESS_BY_AHB);
	}
}

#define find_mmc_device(n) ((n) == 0 ? &card : NULL)
#define mmc_get_b_max(m,d,b) 65535
#define mmc_switch_part(m,p) 0
#define blk_dselect_hwpart(d,p) 0
#define mmc_set_blocklen(m,n) 0
#define mmc_send_stop_transmission(m,b) 0
#define bird_read_begin() ((void)0)
#define bird_read_end(n) ((void)0)
static int mmc_send_cmd(struct mmc *mmc, struct mmc_cmd *cmd, struct mmc_data *data)
{
	/* Only the DMA engine needs an address below 4 GiB on this host. */
	if (!bird_safe && !bird_dma_off && data->blocks >= 8)
		data->dest = (void *)0x41000000UL;
	return sunxi_mmc_send_cmd_common(&host, mmc, cmd, data);
}
static int mmc_init(struct mmc *mmc)
{
	restarts++;
	assert(!mmc->has_init && !mmc->init_in_progress);
	if (fault == NEW_CID) mmc->cid[2]++;
	if (fault == NEW_CAPACITY) mmc->capacity++;
	if (fault == NEW_WIDTH) mmc->read_bl_len = 1024;
	if (fault == NEW_ADDR) mmc->high_capacity = false;
	return fault == BAD_INIT ? -EIO : 0;
}
#include "read.h"

static unsigned tests;
static int test(enum fault f, bool safe, ulong elapsed, unsigned blocks)
{
	int err;
	tests++;
	memset(&regs, 0, sizeof(regs));
	buffer[128] = 0;
	host.fatal_err = 0;
	card = (struct mmc){ .dev = &device, .capacity = 0x100000000ULL,
		.high_capacity = 1, .read_bl_len = 512, .has_init = 1 };
	bird_card_started = true;
	bird_card_start = 0;
	bird_safe = safe;
	bird_stopped = bird_recovered = bird_dma_off = bird_card_dead = false;
	dma = pio = stops = misordered = fifo = polls = resets = 0;
	final = part = aborts = restarts = failures = 0;
	active = stopping = false;
	us = elapsed * 1000;
	fault = f;
	err = setjmp(escape);
	if (err)
		return -err;
	if (f == CMD || f == BUSY || f == CLOCK) {
		struct mmc_cmd cmd = { .cmdidx = 13, .resp_type = MMC_RSP_BUSY };
		return !sunxi_mmc_send_cmd_common(&host, &card, &cmd, NULL);
	}
	return mmc_bread(&device, 1024, blocks, buffer) == blocks;
}

int main(void)
{
	assert(test(OK, false, 0, 384) == 1 && dma == 1 && final == 1 && !pio);
	assert(test(OK, false, 0, 65535) == 1 && dma == 1 && final == 1 && !pio);
	assert(test(OK, false, 0, 65543) == 1 && dma == 2 && final == 2 && !pio);
	assert(test(DMA_WAIT, false, 0, 384) == 1 && !pio && final && us >= 246000);
	assert(test(DMA_SHORT, false, 0, 384) == 1 && !pio && final);
	assert((issue >= 4000) == !REFERENCE);
	assert(test(DMA_TAIL, false, 0, 8) == 1 && aborts == !REFERENCE && final == REFERENCE);
	assert(test(NO_RX, false, 0, 8) == 1 && final == 1);
	assert(test(OK, true, 0, 8) == 1 && !dma && pio == 1 && fifo == 1024);
	assert(misordered == REFERENCE);
	assert(test(OK, false, 0, 1) == 1 && !dma && pio == 1 && fifo == 128);
	assert(test(RECOVER, false, 0, 8) == 1 && stops == 1 && !final &&
	       restarts == 1 && aborts == 1 && pio == 1 && dma == 1);
	assert(test(DMA_BAD, false, 0, 8) == 1 && aborts == 1 && !final);
	assert(test(DMA_PART, false, 0, 384) == 1 && part && !final && pio == 1);
	assert(test(DMA_EMPTY, false, 0, 8) == 1 && !part && !final && pio == 1);
	assert(test(LATE_CMD, false, 0, 8) == 1 && aborts && final == REFERENCE);
	assert(test(BOTH, false, 0, 8) == 0 && restarts == 1 && bird_card_dead);
	assert(!mmc_bread(&device, 1024, 8, buffer) && restarts == 1 && dma == 1 && pio == 1);
	for (int f = NEW_CID; f <= BAD_INIT; f++) {
		bool changed = f == NEW_WIDTH || f == NEW_ADDR;
		assert(test(f, false, 0, 8) == (REFERENCE && changed) && restarts == 1);
		assert(pio == (REFERENCE && changed));
	}
	assert(test(PIO_EMPTY, true, 0, 8) == 0 && restarts == 1);
	assert(test(PIO_ZERO, true, 0, 8) == (REFERENCE ? -TIMED_OUT : 0));
	assert(test(PIO_OVER, true, 0, 1) == REFERENCE && (buffer[128] != 0) == REFERENCE);
	assert(test(PIO_SLOW, true, 0, 128) == REFERENCE);
	assert(REFERENCE ? us > 15000000 : us < 10200000);
	assert(test(PIO_LATE, true, 9990, 8) == REFERENCE);
	assert(test(DMA_LATE, false, 9990, 8) == REFERENCE && final == REFERENCE);
	assert(test(OK, false, 10000, 8) == REFERENCE && dma == REFERENCE);
	for (int f = BUSY; f <= CLOCK; f++) {
		assert(!test(f, false, 9990, 8));
		assert((get_timer(0) > 10010) == REFERENCE);
	}
	assert(test(STOP, false, 9990, 8) == 0);
	assert((get_timer(0) > 10010) == REFERENCE && restarts == REFERENCE);
	assert(test(CARD_RESET, false, 0, 8) == REFERENCE && restarts == REFERENCE);
	assert(test(DMA_SETUP, false, 0, 8) == REFERENCE && dma == REFERENCE);
	assert(test(SOFT_SETUP, false, 0, 8) == REFERENCE && dma == REFERENCE);
	assert(test(DMA_WEDGED, false, 0, 8) == (REFERENCE ? 1 : -HALTED));
	assert(final == REFERENCE && !restarts && failures == !REFERENCE);
	printf("%s: %u scripted controller and read cases\n",
	       REFERENCE ? "reference behavior reproduced" : "bounded candidate passed", tests);
}
