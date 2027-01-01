// SPDX-License-Identifier: GPL-2.0-or-later
/* Exercise the actual loader-time calculation from the patched driver. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uint32_t u32;
typedef uint64_t u64;
#define NSEC_PER_MSEC 1000000ULL
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
static u64 panel[6], boot[14], cntfrq_el0, cntpct_el0, elapsed;
static int chosen, *of_chosen, fault;
static const char *of_get_property(int *node, const char *name, int *len)
{
	assert(node == &chosen && !strcmp(name, "bird,boot-loader"));
	*len = sizeof("bird-boot 1") + (fault == 5);
	return fault == 6 ? NULL : fault == 7 ? "bird-boot 2" : "bird-boot 1";
}
static int of_property_count_u64_elems(int *node, const char *name)
{
	assert(node == &chosen);
	if (!strcmp(name, "bird,boot-panel"))
		return fault == 1 ? 5 : 6;
	assert(!strcmp(name, "bird,boot-ticks"));
	return fault == 2 ? 15 : 14;
}
static int of_property_read_u64_array(int *node, const char *name, u64 *data, size_t size)
{
	assert(node == &chosen);
	if (!strcmp(name, "bird,boot-panel")) {
		assert(size == ARRAY_SIZE(panel));
		memcpy(data, panel, sizeof(panel));
		return fault == 3;
	}
	assert(!strcmp(name, "bird,boot-ticks") && size == ARRAY_SIZE(boot));
	memcpy(data, boot, sizeof(boot));
	return fault == 4;
}
#define read_sysreg(r) (r)
#define isb() ((void)0)
#define ktime_get_ns() elapsed
typedef int64_t s64;
struct panel_mipi { s64 woke; int early, sleep_delay; };
struct drm_panel { struct panel_mipi *dev; };
static s64 now;
static int wake_ms = -1, early_return, sleeps;
static void delay(unsigned int ms)
{
	assert(ms && ++sleeps <= 2);
	now += ms - early_return;
	early_return = 0;
}
#define wait_ms(ms) delay(ms)
#define msleep(ms) delay(ms)
#define to_panel_mipi(panel) ((panel)->dev)
#define ktime_ms_delta(a,b) ((a) - (b))
#define ktime_get() now
#define trial_ms(p,d) (*(p) < 0 ? (d) : *(p))
#define flush_work(work) ((void)0)
#define panel_mipi_wake(p) (-1)
#define dev_err(...) ((void)0)
#include <stdbool.h>
#include "panel-age.inc"

int main(void)
{
	const u64 mhz = 24000000, per_ms = mhz / 1000;
	u32 old = 6;

	boot[0] = cntfrq_el0 = mhz;
	boot[1] = per_ms;
	boot[2] = boot[3] = boot[4] = 2 * per_ms;
	boot[5] = 3 * per_ms;
	boot[6] = 71 * per_ms;
	boot[7] = boot[8] = boot[10] = 72 * per_ms;
	panel[0] = 6;
	panel[1] = 50 * per_ms;
	panel[2] = 70 * per_ms;
	panel[3] = 76 * per_ms + 12000;
	panel[4] = 100000;
	panel[5] = 20000;
	boot[11] = boot[12] = panel[3] - 40;
	boot[13] = panel[3] + 40;
	elapsed = 41 * NSEC_PER_MSEC;
	cntpct_el0 = 127 * per_ms;
	assert(panel_mipi_loader_age(old) == old);
	of_chosen = &chosen;
	for (fault = 1; fault <= 7; fault++)
		assert(panel_mipi_loader_age(old) == old);
	fault = 0;
	assert(panel_mipi_loader_age(old) == 16);
	assert(panel_mipi_loader_age(old + 1) == old + 1);
	cntfrq_el0--;
	assert(panel_mipi_loader_age(old) == old);
	cntfrq_el0++;
	/* A missing mark never buys any time. */
	u64 *mark[] = {&panel[0], &panel[1], &panel[2], &panel[3], &panel[4], &panel[5],
		       &boot[0], &boot[1], &boot[2], &boot[3], &boot[4], &boot[5],
		       &boot[6], &boot[7], &boot[8], &boot[10], &boot[11], &boot[12], &boot[13]};
	for (size_t i = 0; i < ARRAY_SIZE(mark); i++) {
		u64 saved = *mark[i];
		*mark[i] = 0;
		assert(panel_mipi_loader_age(old) == old);
		*mark[i] = UINT64_MAX;
		assert(panel_mipi_loader_age(old) == old);
		*mark[i] = saved;
	}
	boot[8]--;
	assert(panel_mipi_loader_age(old) == 16);
	boot[8]++;
	boot[9] = boot[8];
	assert(panel_mipi_loader_age(old) == old);
	boot[9] = 0;
	/* Missing agreement, clock discontinuity, late probe, bad ordering. */
	panel[2] += 2 * per_ms;
	assert(panel_mipi_loader_age(4) == 4);
	panel[2] -= 2 * per_ms;
	panel[0] = 5;
	assert(panel_mipi_loader_age(old) == old);
	panel[0] = 6;
	boot[13] += per_ms;
	assert(panel_mipi_loader_age(old) == old);
	boot[13] -= per_ms;
	cntpct_el0 = boot[13] - 1;
	assert(panel_mipi_loader_age(old) == old);
	cntpct_el0 = panel[2] + mhz;
	assert(panel_mipi_loader_age(old) == old);
	cntpct_el0 = 138 * per_ms;
	assert(panel_mipi_loader_age(old) == old);
	/* Sweep every counter tick through several fractional-ms boundaries.
	 * Delaying the monotonic sample only reduces the credit. */
	for (u64 tick = 125 * per_ms; tick <= 130 * per_ms; tick++) {
		cntpct_el0 = tick;
		u32 last = 100;
		for (int us = 0; us <= 12000; us += 250) {
			elapsed = 41 * NSEC_PER_MSEC + us * 1000;
			u32 got = panel_mipi_loader_age(old);
			assert(got >= old && got <= last);
			if (got > old)
				assert((got * NSEC_PER_MSEC + elapsed) * 3 <=
				       (tick - panel[2]) * 125);
			last = got;
		}
	}
	struct panel_mipi mipi = { .woke = -16, .early = 1, .sleep_delay = 120 };
	struct drm_panel display = { .dev = &mipi };
	now = 65;
	early_return = 2;
	assert(!panel_mipi_prepare(&display) && sleeps == 2 && now - mipi.woke == 120);
	mipi.early = 1;
	assert(!panel_mipi_prepare(&display) && sleeps == 2);
	assert(panel_mipi_prepare(&display) < 0 && sleeps == 2);
	puts("panel age: invalid handoff, clock order, rounding and early sleep ok");
	return 0;
}
