// SPDX-License-Identifier: GPL-2.0+
// Host fixture for test-uboot-dram-probe.py. All addresses refer to arrays.
#include <assert.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef unsigned long ulong;
enum sunxi_dram_type { SUNXI_DRAM_TYPE_LPDDR4 };
#define BIT(n) (1U << (n))
#include "types.h"

enum stage { PROBE, COLUMNS, ROWS, FINAL };
enum outcome { RETURNED, STOPPED, POLL_LIMIT };
static jmp_buf done;
static unsigned cases;
static const unsigned gate_reg[] = { 0x26c, 0x274, 0x32c, 0x334 };
static unsigned gates[] = { 2, 2, 2, 2 };
static struct {
	struct dram_config device, selected;
	enum stage stage, fault;
	unsigned phase_calls, rank_attempts, failures, bad_rank, polls;
	bool stop, ready, no_signal, touched_failed_ram, priority;
	u32 phy[1024], prcm[2], scratch[2][16];
	ulong size;
} model;

// Simulate only the read calibration status register. Both the LPDDR4
// retry loop and the per-lane preset writes come from the pinned source.
#define SUNXI_DRAM_PHY0_BASE ((uintptr_t)model.phy)
#define SUNXI_PRCM_BASE ((uintptr_t)model.prcm)
#define CCU_PRCM_RES_CAL_CTRL 0
#define CCU_PRCM_OHMS240 4
#define debug(...) ((void)0)
#define panic(...) longjmp(done, STOPPED)
#define dmb() ((void)0)
#define writel(x, a) (*(u32 *)(a) = (x))
#define writel_relaxed(x, a) writel(x, a)
#define clrbits_le32(a, x) (*(u32 *)(a) &= ~(x))
#define clrsetbits_le32(a, x, y) (*(u32 *)(a) = (*(u32 *)(a) & ~(x)) | (y))
#define mctl_phy_write_leveling(...) (abort(), false)
#define mctl_phy_read_training(...) (abort(), false)
#define mctl_phy_write_training(...) (abort(), false)

#define setbits_le32(a, x) set_bits((uintptr_t)(a), x)
static void set_bits(uintptr_t reg, u32 mask)
{
	if (reg == SUNXI_DRAM_PHY0_BASE + 8 && mask == 1 && (model.phy[2] & 0x30) == 0x20)
		model.phase_calls++;
	*(u32 *)reg |= mask;
}

static u32 readl(uintptr_t reg)
{
	if (reg != SUNXI_DRAM_PHY0_BASE + 0x184)
		return *(u32 *)reg;
	if (++model.polls > 1024)
		longjmp(done, POLL_LIMIT); // fixture guard only
	if (model.no_signal)
		return 0;
	unsigned rank = (model.phy[2] & 0x30) == 0x20 ? 1 : 2;
	if (!model.ready || (model.fault == model.stage && rank == model.bad_rank &&
			     model.phase_calls <= model.failures))
		return 0x20;
	return model.device.bus_full_width ? 15 : 3;
}
#include "phy.h"

static bool mctl_core_init(const struct dram_para *p, const struct dram_config *c)
{
	if (model.ready || model.stage != PROBE)
		model.stage++;
	if (model.stage == PROBE) {
		assert(c->cols == 8 && c->rows == 13);
		assert(2U * !c->bus_full_width + 2U - c->ranks == model.rank_attempts);
		model.rank_attempts++;
	} else if (model.stage == COLUMNS) {
		assert(c->cols == 11 && c->rows == 13);
	} else if (model.stage == ROWS) {
		assert(c->cols == 8 && c->rows == 17);
	} else {
		assert(model.stage == FINAL);
		model.selected = *c;
	}
	model.ready = c->ranks == model.device.ranks &&
		      c->bus_full_width == model.device.bus_full_width;
	model.phase_calls = model.polls = 0;
	bool ok = train(p, c);
	assert(ok || model.phase_calls == 5);
	if (!ok && model.stage != PROBE && model.stop)
		longjmp(done, STOPPED); // alternative policy, host only
	if (!ok)
		model.ready = false;
	return ok;
}

static uintptr_t scratch(void)
{
	assert(model.stage == COLUMNS || model.stage == ROWS);
	if (!model.ready)
		model.touched_failed_ram = true;
	return (uintptr_t)model.scratch[model.stage - COLUMNS];
}

static u32 probe_word(u32 *word, ulong offset)
{
	unsigned n = model.stage == COLUMNS ? model.device.cols + 1 : model.device.rows + 12;
	return offset == (1UL << (n + model.device.bus_full_width)) ? *word : ~*word;
}

#define CFG_SYS_SDRAM_BASE scratch()
static void mctl_set_master_priority(void) { model.priority = true; }
#include "probe.h"

static int run(bool stop, struct dram_config hw, enum stage fault, unsigned retries, unsigned rank)
{
	cases++;
	memset(&model, 0, sizeof(model));
	model.device = hw;
	model.stop = stop;
	model.fault = fault;
	model.failures = retries;
	model.bad_rank = rank;
	model.no_signal = !rank;
	for (int lane = 0; lane < 4; lane++)
		model.phy[gate_reg[lane] / 4] = gates[lane];
	u32 initial[2][16];
	for (int i = 0; i < 16; i++) {
		initial[0][i] = 0x12340000 + i;
		initial[1][i] = 0x76540000 + i;
	}
	memcpy(model.scratch, initial, sizeof(initial));
	int reason;
	switch (setjmp(done)) {
	case 0:
		model.size = sunxi_dram_init();
		reason = RETURNED;
		break;
	case STOPPED:
		reason = STOPPED;
		break;
	case POLL_LIMIT:
		reason = POLL_LIMIT;
		break;
	default:
		abort();
	}
	assert(!memcmp(model.scratch, initial, sizeof(initial)));
	return reason;
}

static void check_delays(unsigned expected)
{
	const unsigned base[] = { 0x480, 0x4d4, 0x600, 0x654 };

	assert((model.phy[0x38 / 4] & 7) == expected);
	for (int lane = 0; lane < 4; lane++) {
		for (int bit = 0; bit < 9; bit++) {
			const u32 *dq = &model.phy[base[lane] / 4 + bit * 2];
			assert(dq[0] == ((para.tpr12 >> (8 * lane)) & 63));
			assert(dq[1] == ((para.tpr11 >> (8 * lane)) & 63));
		}
	}
}

int main(void)
{
	assert(para.clk == 672 && (para.tpr10 & 0xf00000) == TPR10_READ_CALIBRATION);
	for (int policy = 0; policy <= 1; policy++) {
		for (unsigned i = 0; i < 4; i++) {
			struct dram_config hw = { 10, 15, 2 - (i & 1), i < 2 };
			ulong expected = (1UL << 28) * (hw.bus_full_width ? 4 : 2) * hw.ranks;
			assert(run(policy, hw, PROBE, 0, 1) == RETURNED);
			assert(model.rank_attempts == i + 1 && model.size == expected && model.priority);
			assert(!memcmp(&model.selected, &hw, sizeof(hw)) && !model.touched_failed_ram);
			check_delays(4);
			for (unsigned rank = 1; rank <= hw.ranks; rank++) {
				assert(run(policy, hw, FINAL, 4, rank) == RETURNED);
				assert(model.size == expected && model.phase_calls == 5);
				for (enum stage stage = COLUMNS; stage <= FINAL; stage++) {
					int result = run(policy, hw, stage, 5, rank);
					if (policy) {
						assert(result == STOPPED && !model.priority && !model.touched_failed_ram);
					} else {
						assert(result == RETURNED && model.priority && model.size == expected);
						assert(model.touched_failed_ram == (stage != FINAL));
					}
				}
			}
		}
		struct dram_config hw = { 10, 15, 2, 1 };
		assert(run(policy, hw, PROBE, 0, 0) == POLL_LIMIT);
		// Neither sizing loop observed an alias. Both settle on their
		// upper bound even though the product exceeds the board limit.
		hw.cols = 11;
		hw.rows = 17;
		assert(run(policy, hw, PROBE, 0, 1) == RETURNED);
		assert(model.size == (16ULL << 30) && model.size > CONFIG_SUNXI_DRAM_MAX_SIZE);
		hw.ranks = 0;
		assert(run(policy, hw, PROBE, 0, 1) == STOPPED && model.rank_attempts == 4);
	}
	// Vary one calibration tap. Both sets of DQ delays still use presets.
	struct dram_config hw = { 10, 15, 2, 1 };
	gates[3] = 4;
	assert(run(true, hw, PROBE, 0, 1) == RETURNED);
	check_delays(6);
	printf("%u scripted geometry and calibration cases passed\n", cases);
}
