// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * birdOS: wake the panel while the kernel is read. bird-panel.c has the
 * sequence, this file the pins, the clock and the three calls:
 *
 *   bird_panel_start()  once the device tree is in RAM, before the kernel.
 *                       It names the panel. Without it nothing happens.
 *   bird_panel_poll()   in the card driver's wait for its own transfer.
 *   bird_panel_fdt()    before the jump. U-Boot marks the tree on a successful wake.
 *   bird_panel_result() the same without the tree, for bird-boot, which has
 *                       the places ready before the panel answers.
 */
#include <bird_panel_hook.h>
#include <bird_safe.h>
#include <asm/io.h>
#include <asm/system.h>
#include <linux/libfdt.h>
#include <sunxi_gpio.h>
#include "bird-panel.h"
#ifdef RG35XXSP
#include "panel-rg35xxsp.h"
#else
#include "panel-files.h"
#endif

/* Off in the same binary for the bench: last digit 0. */
static volatile const char mode[] = "bird-panel-wake=1";

static struct bird_panel panel __section(".data");
/* counter at start, at the wake and at the mark; ticks spent; calls */
static u64 stats[5] __section(".data");

static u64 counter(void)
{
	u64 v;

	isb();
	asm volatile("mrs %0, cntpct_el0" : "=r" (v));
	return v;
}

/* 24 MHz: 125/3 ns. Splitting keeps 2^64 far away. */
static unsigned long long now_ns(void *io)
{
	u64 v = counter();

	return v / 3 * 125 + v % 3 * 125 / 3;
}

static void wait_ns(void *io, unsigned long long ns)
{
	u64 start = counter(), ticks = ns * 3 / 125 + 1;

	while (counter() - start < ticks)
		;
}

/* Eight pins to a configuration word, then the levels. */
#define PORT_I_CFG(pin)	((void *)(ulong)(SUNXI_PIO_BASE + 8 * 0x24 + (pin) / 8 * 4))
#define PORT_I_DATA	((void *)(ulong)(SUNXI_PIO_BASE + 8 * 0x24 + 0x10))

/* Pins that are ours to drive already. 2,600 bits with three levels each: a second register doubles the time. */
static u32 driven __section(".data");

/* The level's own read waits until the level before it has reached the pin, so a wait between two holds there too. */
static void out(void *io, int pin, int level)
{
	clrsetbits_le32(PORT_I_DATA, 1u << pin, (u32)level << pin);
	if (driven & 1u << pin)
		return;
	clrsetbits_le32(PORT_I_CFG(pin), 0xfu << (pin % 8 * 4),
			SUNXI_GPIO_OUTPUT << (pin % 8 * 4));
	driven |= 1u << pin;
}

static void in(void *io, int pin)
{
	driven &= ~(1u << pin);
	clrsetbits_le32(PORT_I_CFG(pin), 0xfu << (pin % 8 * 4),
			SUNXI_GPIO_INPUT << (pin % 8 * 4));
}

static int get(void *io, int pin)
{
	return readl(PORT_I_DATA) >> pin & 1;
}

/* WHICH: as bird_panel_which(). */
bool bird_panel_begin(int which)
{
	if (bird_safe || mode[sizeof(mode) - 2] != '1' || which < 0)
		return false;
	panel.io = (struct bird_panel_io){ out, in, get, now_ns, wait_ns, NULL };
#ifdef RG35XXSP
	if (which != BIRD_PANEL_RG35XXSP ||
	    bird_panel_file(&panel, bird_panel_rg35xxsp, sizeof(bird_panel_rg35xxsp)))
#else
	if (which ? bird_panel_file(&panel, bird_panel_revised, sizeof(bird_panel_revised)) :
		    bird_panel_file(&panel, bird_panel_original, sizeof(bird_panel_original)))
#endif
		return false;
	stats[0] = counter();
	bird_panel_poll();
	return true;
}

bool bird_panel_start(const void *fdt)
{
	return !fdt_check_header(fdt) && bird_panel_begin(bird_panel_which(fdt));
}

void bird_panel_poll(void)
{
	u64 start;

	if (panel.state == BIRD_PANEL_OFF || panel.state >= BIRD_PANEL_AWAKE)
		return;
	start = counter();
	if (bird_panel_step(&panel) == BIRD_PANEL_AFTER_WAKE && !stats[1])
		stats[1] = counter();
	stats[3] += counter() - start;
	stats[4]++;
}

#ifdef RG35XXSP
/* The SP tree can put this property on a four-byte boundary. */
static void report(void *cells)
{
	int i;

	fdt64_st(cells, panel.state);
	for (i = 0; i < 5; i++)
		fdt64_st((unsigned char *)cells + (i + 1) * sizeof(fdt64_t), stats[i]);
}
#else
static void report(fdt64_t *cells)
{
	int i;

	cells[0] = cpu_to_fdt64(panel.state);
	for (i = 0; i < 5; i++)
		cells[i + 1] = cpu_to_fdt64(stats[i]);
}
#endif

/* Milliseconds since the wake, or -1 for a panel that is Linux's to start. */
int bird_panel_result(void *cells)
{
#ifdef RG35XXSP
	/* One last chance to release reset or send the whole list. Never wait for either. */
	bird_panel_poll();
#else
	/* At most the 5 ms before the panel may be asked. Anything earlier is Linux's. */
	if (panel.state == BIRD_PANEL_WOKEN)
		bird_panel_finish(&panel);
#endif
	stats[2] = counter();
	report(cells);
	return panel.state == BIRD_PANEL_AWAKE ? (int)((now_ns(NULL) - panel.woke_ns) / 1000000) : -1;
}

#ifdef RG35XXSP
/* Nothing moves in the packed tree. Until reset is released Linux must
 * start afresh. After release a kernel without reset-ms also starts afresh.
 */
int bird_panel_handoff(void *tree, int node, int supply, void *cells)
{
	int awake = bird_panel_result(cells);
	bool reset = node >= 0 && fdt_getprop(tree, node, "bird,reset-ms", NULL);

	if (reset && supply >= 0 && panel.state == BIRD_PANEL_STARTING) {
		u32 age = (now_ns(NULL) - panel.since_ns) / 1000000;

		return fdt_setprop_inplace_u32(tree, node, "bird,reset-ms", age) ||
		       fdt_nop_property(tree, node, "bird,awake-ms");
	}
	if (reset && fdt_nop_property(tree, node, "bird,reset-ms"))
		return -1;
	if (node >= 0 && supply >= 0 && awake >= 0)
		return fdt_setprop_inplace_u32(tree, node, "bird,awake-ms", awake);
	if (awake >= 0)
		fdt64_st(cells, BIRD_PANEL_FAILED);
	return (node >= 0 && fdt_nop_property(tree, node, "bird,awake-ms")) ||
	       (supply >= 0 && fdt_nop_property(tree, supply, "regulator-boot-on"));
}
#endif

void bird_panel_fdt(void *blob)
{
	fdt64_t cells[6];
	int i;

	if (!stats[0])
		return;
	i = bird_panel_result(cells);
	if (i >= 0 && bird_panel_mark(blob, i)) {
		panel.state = BIRD_PANEL_FAILED;
		report(cells);
	}
	/* Looked up after the mark, which moves nodes. */
	i = fdt_path_offset(blob, "/chosen");
	if (i >= 0)
		fdt_setprop(blob, i, "bird,boot-panel", cells, sizeof(cells));
}
