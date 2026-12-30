/* Host test of bird-panel.c against a model of the panel's side of the bus. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libfdt.h>
#include "bird-panel.h"
#include "panel-files.h"
#ifdef RG35XXSP
#include "panel-rg35xxsp.h"
#define BOARD "anbernic,rg35xx-sp"
#define PANEL_NAME "anbernic,rg35xx-sp-v2-panel"
#else
#define BOARD "anbernic,rg34xx-sp"
#define PANEL_NAME "anbernic,rg34xx-sp-panel"
#endif

#define MS 1000000ull
#define CHECK(what) do { if (!(what)) { printf("FAIL line %d: %s\n", __LINE__, #what); exit(1); } checks++; } while (0)
static int checks;

struct model {
	unsigned long long now, vdd_at, reset_low_at, reset_high_at, edge_at, sda_at, woke_at, busy;
	int level[16], driven[16], present, wakes;
	unsigned int reset_ms, init_ms;
	/* the frame in progress */
	unsigned int open, bits, value, words, reading, read_bit;
	unsigned char got[4096];
	unsigned int got_n, frames, errors, touched;
};

static void fail(struct model *m, const char *why) { if (!m->errors++) printf("model: %s at %llu ns\n", why, m->now); }

static unsigned int mode(struct model *m)
{
	if (!m->present) return 0;
	return m->woke_at && m->now - m->woke_at >= 5 * MS && m->wakes ? 0x98 : 0x08;
}

static void out(void *io, int pin, int level)
{
	struct model *m = io;
	int was = m->level[pin];

	m->touched++;
	m->driven[pin] = 1;
	m->level[pin] = level;
	if (pin == BIRD_PANEL_VDD && level && !was) {
		if (!m->reset_low_at || !m->level[BIRD_PANEL_CS] || m->level[BIRD_PANEL_SCK])
			fail(m, "supply before reset and bus idle");
		m->vdd_at = m->now;
	}
	if (pin == BIRD_PANEL_RESET) {
		if (!level) m->reset_low_at = m->now;
		else if (!was) {
			if (!m->level[BIRD_PANEL_VDD]) fail(m, "reset released without supply");
			if (m->now - m->vdd_at < m->reset_ms * MS) fail(m, "reset too short after supply");
			if (m->now - m->reset_low_at < m->reset_ms * MS) fail(m, "reset too short");
			m->reset_high_at = m->now;
			m->woke_at = 0;
		}
	}
	if (pin == BIRD_PANEL_SDA && level != was) m->sda_at = m->now;
	if (pin == BIRD_PANEL_CS && was != level) {
		if (!level) {
			m->open = 1;
			if (!m->reset_high_at || m->now - m->reset_high_at < m->init_ms * MS) fail(m, "command too soon after reset");
			if (m->level[BIRD_PANEL_SCK]) fail(m, "clock high at chip select");
			m->bits = m->value = m->words = m->reading = m->read_bit = 0;
			m->got[m->got_n++] = 0; /* length, filled at the end */
		} else if (m->open) {
			m->open = 0;
			if (m->bits && !m->reading) fail(m, "frame ends inside a word");
			m->got[m->got_n - 1 - m->words] = (unsigned char)m->words;
			m->frames++;
		}
	}
	if (pin == BIRD_PANEL_SCK && was != level && m->open) {
		unsigned int answering = m->reading;

		if (m->now - m->edge_at < 160) fail(m, "clock faster than 3.125 MHz");
		m->edge_at = m->now;
		if (level && !m->reading) {
			if (m->now - m->sda_at < 160 && m->sda_at) fail(m, "data changed within 160 ns of the rising edge");
			m->value = m->value << 1 | (unsigned int)m->level[BIRD_PANEL_SDA];
			if (++m->bits == 9) {
				if ((m->value >> 8) != (m->words ? 1u : 0u)) fail(m, "command and parameter flag wrong");
				m->got[m->got_n++] = (unsigned char)m->value;
				m->words++;
				if (m->words == 1 && (m->value & 0xff) == 0x11) { m->woke_at = m->now; }
				/* On the vendor's pages 0x0a is a register. The question comes after the wake. */
				if (m->words == 1 && m->woke_at && (m->value & 0xff) == 0x0a) m->reading = 1;
				m->bits = m->value = 0;
			}
		} else if (!level && m->reading && m->bits) {
			m->read_bit++;
		}
		if (level && answering) m->bits = 1;
	}
}

static void in(void *io, int pin) { struct model *m = io; m->driven[pin] = 0; m->touched++; }

static int get(void *io, int pin)
{
	struct model *m = io;

	if (pin != BIRD_PANEL_SDA || m->driven[pin]) { fail(m, "read of a driven pin"); return 0; }
	return m->reading && m->read_bit < 8 ? mode(m) >> (7 - m->read_bit) & 1 : 0;
}

static unsigned long long now_ns(void *io) { return ((struct model *)io)->now; }
static void wait_ns(void *io, unsigned long long ns) { struct model *m = io; m->now += ns; m->busy += ns; }

static void setup(struct bird_panel *p, struct model *m, int present, int wakes)
{
	memset(m, 0, sizeof(*m));
	memset(p, 0, sizeof(*p));
	m->now = 1000 * MS;
	m->present = present;
	m->wakes = wakes;
	p->io = (struct bird_panel_io){ out, in, get, now_ns, wait_ns, m };
}

/* The file's command list as the model records it, plus the wake. */
static unsigned int expected(const unsigned char *file, unsigned int size, unsigned char *to)
{
	unsigned int at = 64 + 32u * file[63], n = size - at;

	memcpy(to, file + at, n);
	to[n++] = 1; to[n++] = 0x11;
	return n;
}

/* The loader calls a step every `gap_us` of its own waiting; 0 = it never does and finishes at the end. */
static void good(const char *name, const unsigned char *file, unsigned int size, unsigned int gap_us)
{
	struct bird_panel p;
	struct model m;
	unsigned char want[4096];
	unsigned int n, steps = 0;
	unsigned long long start, longest = 0, spent = 0;

	setup(&p, &m, 1, 1);
	CHECK(!bird_panel_file(&p, file, size));
	CHECK(m.touched == 0);
	m.reset_ms = p.reset_ms; m.init_ms = p.init_ms;
	start = m.now;
	while (gap_us && p.state < BIRD_PANEL_AWAKE) {
		unsigned long long before = m.now;

		bird_panel_step(&p);
		steps++;
		spent += m.now - before;
		if (m.now - before > longest) longest = m.now - before;
		m.now += gap_us * 1000ull;
	}
	if (!gap_us) spent = m.now;
	CHECK(!bird_panel_finish(&p));
	if (!gap_us) spent = m.now - spent;
	CHECK(p.state == BIRD_PANEL_AWAKE && m.errors == 0);
	n = expected(file, size, want);
#ifdef RG35XXSP
	CHECK(p.reset_ms == 1 && p.init_ms == 120);
	CHECK(m.got_n == n && !memcmp(m.got, want, n) && m.frames == 101);
#else
	/* the last frame is the status question */
	CHECK(m.got_n == n + 2 && !memcmp(m.got, want, n) && m.got[n] == 1 && m.got[n + 1] == 0x0a);
#endif
	CHECK(m.level[BIRD_PANEL_VDD] == 1 && m.level[BIRD_PANEL_RESET] == 1 && m.level[BIRD_PANEL_CS] == 1 && m.level[BIRD_PANEL_SCK] == 0);
	CHECK(p.woke_ns >= m.woke_at && p.woke_ns - m.woke_at < 1000);
	/* Later calls do nothing. */
	n = m.touched;
	CHECK(bird_panel_step(&p) == BIRD_PANEL_AWAKE && !bird_panel_finish(&p) && m.touched == n);
	printf("%s, step every %u us: awake after %.1f ms, %.2f ms of it in %u steps, longest %.0f us\n", name, gap_us,
	       (double)(m.now - start) / 1e6, (double)spent / 1e6, steps, (double)longest / 1e3);
}

static const char DTS[] =
	"/dts-v1/; / { compatible = \"" BOARD "\", \"allwinner,sun50i-h700\";"
	" vdd: regulator-gpio-lcd-vdd { compatible = \"regulator-fixed\"; phandle = <0x50>; };"
	" other: regulator-other { compatible = \"regulator-fixed\"; phandle = <0x51>; };"
	" spi { panel@0 { compatible = \"%s\", \"panel-mipi-dpi-spi\"; power-supply = <0x50>; }; %s }; };";

static void *tree(const char *panel, const char *extra)
{
	static _Alignas(8) char blob[8192];
	char command[1024], dts[768];
	FILE *f;

	snprintf(dts, sizeof(dts), DTS, panel, extra);
	snprintf(command, sizeof(command), "dtc -q -I dts -O dtb -p 512 -o %s/tree.dtb -", getenv("BIRD_PANEL_TMP"));
	f = popen(command, "w");
	fputs(dts, f);
	if (pclose(f)) { printf("FAIL: dtc\n"); exit(1); }
	snprintf(command, sizeof(command), "%s/tree.dtb", getenv("BIRD_PANEL_TMP"));
	f = fopen(command, "rb");
	if (!f || !fread(blob, 1, sizeof(blob), f)) exit(1);
	fclose(f);
	return blob;
}

/* The hook as U-Boot builds it, with its registers and counter in the model. */
#define __BIRD_PANEL_HOOK_H
#define __BIRD_SAFE_H
typedef unsigned int u32;
typedef unsigned long long u64;
typedef unsigned long ulong;
static int bird_safe;
static struct model *chip;
#define SUNXI_PIO_BASE 0x300b000
#define SUNXI_GPIO_INPUT 0
#define SUNXI_GPIO_OUTPUT 1
static u32 config[2], data;
static u32 *reg(void *address)
{
	ulong at = (ulong)address - SUNXI_PIO_BASE - 8 * 0x24;

	CHECK(at == 4 || at == 0x10);	/* PI8..15 and the levels: no other register */
	return at == 4 ? &config[1] : &data;
}
static u32 readl(void *address)
{
	CHECK(reg(address) == &data);
	return get(chip, BIRD_PANEL_SDA) ? 1u << BIRD_PANEL_SDA : 0;
}
static void clrsetbits_le32(void *address, u32 clear, u32 set)
{
	u32 *r = reg(address);
	int pin;

	*r = (*r & ~clear) | set;
	for (pin = 8; pin < 16; pin++) {
		if (((config[1] >> (pin - 8) * 4) & 15) == SUNXI_GPIO_OUTPUT) {
			if (!chip->driven[pin] || chip->level[pin] != (int)(data >> pin & 1))
				out(chip, pin, data >> pin & 1);
		} else if (chip->driven[pin]) {
			in(chip, pin);
		}
	}
}
static u64 fake_counter(void) { chip->now += 42; return chip->now * 3 / 125; }
#define isb() ((void)0)
#define asm
#define volatile(...) (v = fake_counter())
#define __section(name)
#define mode hook_mode
#define now_ns hook_now_ns
#define wait_ns hook_wait_ns
#define out hook_out
#define in hook_in
#define get hook_get
void bird_panel_poll(void);
#include "hook-under-test.h"
#undef mode
#undef now_ns
#undef wait_ns
#undef out
#undef in
#undef get
#undef asm
#undef volatile

#ifdef RG35XXSP
/* START reserves the properties during the read and fills in the age at the jump. */
static void hook(void)
{
	struct bird_panel unused;
	struct model m;
	unsigned char want[4096];
	unsigned int n = expected(bird_panel_rg35xxsp, sizeof(bird_panel_rg35xxsp), want);
	void *fdt;

	CHECK(BIRD_PANEL_CS == 8 && BIRD_PANEL_SCK == 9 && BIRD_PANEL_SDA == 10);
	CHECK(BIRD_PANEL_RESET == 14 && BIRD_PANEL_VDD == 15);
	CHECK(fdt16_ld((const fdt16_t *)(bird_panel_rg35xxsp + 36)) == 120);
	CHECK(fdt16_ld((const fdt16_t *)(bird_panel_rg35xxsp + 38)) == 120);
	setup(&unused, &m, 0, 0);	/* power mode would be 00 */
	chip = &m;
	fdt = tree(PANEL_NAME, "");
	bird_safe = 1;
	CHECK(!bird_panel_start(fdt));
	bird_safe = 0;
	CHECK(!bird_panel_begin(0) && !bird_panel_begin(1) && !bird_panel_begin(3));
	CHECK(!fdt_setprop_string(fdt, 0, "compatible", "anbernic,rg34xx-sp"));
	CHECK(!bird_panel_start(fdt) && !m.touched);

	/* Age at the last poll, in us. Negative means reset is still asserted. */
	static const int ages[] = { -1, 0, 30500, 119900, 120000, 120000, 30000 };

	for (unsigned int run = 0; run < sizeof(ages) / sizeof(*ages); run++) {
		fdt64_t cells[6];
		_Alignas(8) unsigned char raw[4 + sizeof(cells)];
		const fdt32_t *awake, *reset;
		int node, supply, us = ages[run];
		bool room = run != 6;
		u64 before;

		setup(&unused, &m, 0, 0);
		m.reset_ms = 1; m.init_ms = 120;
		config[0] = config[1] = data = driven = 0;
		memset(&panel, 0, sizeof(panel)); memset(stats, 0, sizeof(stats));
		fdt = tree(PANEL_NAME, "");
		CHECK(bird_panel_start(fdt));
		CHECK(!bird_panel_mark(fdt, 0));
		node = fdt_path_offset(fdt, "/spi/panel@0");
		if (room)
			CHECK(!fdt_setprop_u32(fdt, node, "bird,reset-ms", 0));
		supply = fdt_node_offset_by_phandle(fdt, 0x50);
		CHECK(!fdt_pack(fdt));
		if (us >= 0) {
			m.now += MS;
			/* In the zero case the final poll releases reset itself. */
			if (us)
				bird_panel_poll();
			m.now += us * 1000ull;
		}
		if (run == 5) {
			bird_panel_poll();
			CHECK(m.frames == 101);
			m.now += 137 * MS + MS / 2;
		}
		before = m.now;
		CHECK(!bird_panel_handoff(fdt, node, supply, raw + 4));
		memcpy(cells, raw + 4, sizeof(cells));
		awake = fdt_getprop(fdt, node, "bird,awake-ms", NULL);
		reset = fdt_getprop(fdt, node, "bird,reset-ms", NULL);
		CHECK(!!fdt_getprop(fdt, supply, "regulator-boot-on", NULL) == (us >= 0 && room));
		CHECK(!m.errors && m.level[BIRD_PANEL_VDD] && m.level[BIRD_PANEL_RESET] == (us >= 0));
		if (us < 120000) {
			CHECK(m.now - before < 10000 && !m.frames && !awake && !cells[2]);
			CHECK(fdt64_to_cpu(cells[0]) == (us < 0 ? BIRD_PANEL_RESETTING : BIRD_PANEL_STARTING));
			CHECK(!!reset == (us >= 0 && room));
			if (reset)
				CHECK(fdt32_to_cpu(*reset) == (unsigned int)us / 1000);
		} else {
			CHECK(!reset && awake && fdt32_to_cpu(*awake) == (run == 5 ? 137 : 0));
			CHECK(fdt64_to_cpu(cells[0]) == BIRD_PANEL_AWAKE);
			CHECK(fdt64_to_cpu(cells[2]) > fdt64_to_cpu(cells[1]) && fdt64_to_cpu(cells[3]) >= fdt64_to_cpu(cells[2]));
			CHECK(m.frames == 101 && m.got_n == n && !memcmp(m.got, want, n));
			CHECK(m.woke_at - m.vdd_at >= 121 * MS && m.woke_at - m.vdd_at < 126 * MS);
		}
		printf("RG35XX SP: %d us since reset release, %u frames, %.3f ms at handoff\n",
		       us, m.frames, (double)(m.now - before) / MS);
	}
}
#else
static void hook(void)
{
	struct bird_panel unused;
	struct model m;
	const fdt32_t *awake;
	const fdt64_t *report;
	void *fdt;
	int run, length;

	for (run = 0; run < 7; run++) {
		static const char *const what[7] = { "wakes", "revised wakes", "silent panel", "transfer too short",
						     "safe mode", "another panel", "no device tree" };
		int polls = run == 3 ? 5 : 40000, i;

		setup(&unused, &m, run != 2, 1);
		chip = &m;
		config[0] = config[1] = data = driven = 0;
		m.reset_ms = run == 1 ? 10 : 1; m.init_ms = run == 1 ? 50 : 10;
		memset(&panel, 0, sizeof(panel)); memset(stats, 0, sizeof(stats));
		bird_safe = run == 4;
		fdt = tree(run == 1 ? "anbernic,rg34xx-sp-v2-panel" : run == 5 ? "anbernic,rg35xx-plus-panel" :
			   "anbernic,rg34xx-sp-panel", "chosen { };");
		fdt_add_subnode(fdt, 0, "chosen");
		bird_panel_start(run == 6 ? "not a tree, not a tree, not a tree, not a tree" : fdt);
		for (i = 0; i < polls; i++) { bird_panel_poll(); m.now += 5000; }
		length = (int)m.touched;
		bird_panel_fdt(fdt);
		awake = fdt_getprop(fdt, fdt_path_offset(fdt, "/spi/panel@0"), "bird,awake-ms", 0);
		report = fdt_getprop(fdt, fdt_path_offset(fdt, "/chosen"), "bird,boot-panel", 0);
		CHECK(!awake == (run > 1));
		CHECK(!report == (run > 3));
		if (run < 2) {
			CHECK(m.errors == 0 && fdt32_to_cpu(*awake) > 100 && fdt32_to_cpu(*awake) < 250);
			CHECK(fdt64_to_cpu(report[0]) == BIRD_PANEL_AWAKE);
			printf("hook, %s: awake for %u ms at the jump, %.2f ms spent in %llu calls\n", what[run], fdt32_to_cpu(*awake),
			       (double)fdt64_to_cpu(report[4]) / 24e3, (unsigned long long)fdt64_to_cpu(report[5]));
		}
		if (run == 3) CHECK((int)m.touched == length);	/* it does not wait at the end */
		if (run > 3) CHECK(!m.touched);
	}
}
#endif

int main(void)
{
	struct bird_panel p;
	struct model m;
	unsigned char bad[sizeof(bird_panel_original)];
	unsigned int i;
	void *fdt;

	for (i = 0; i < 4; i++) {
		static const unsigned int gap[4] = { 0, 1, 40, 1000 };

#ifdef RG35XXSP
		good("RG35XX SP v2", bird_panel_rg35xxsp, sizeof(bird_panel_rg35xxsp), gap[i]);
#else
		good("original panel", bird_panel_original, sizeof(bird_panel_original), gap[i]);
		good("revised panel", bird_panel_revised, sizeof(bird_panel_revised), gap[i]);
#endif
	}

#ifndef RG35XXSP
	/* No panel, or one that does not wake, is a failure and stays one. */
	for (i = 0; i < 2; i++) {
		setup(&p, &m, (int)i, 0);
		CHECK(!bird_panel_file(&p, bird_panel_original, sizeof(bird_panel_original)));
		CHECK(bird_panel_finish(&p) < 0 && p.state == BIRD_PANEL_FAILED);
		CHECK(bird_panel_finish(&p) < 0 && bird_panel_step(&p) == BIRD_PANEL_FAILED);
	}
#endif

	/* Without an accepted file nothing moves. */
	setup(&p, &m, 1, 1);
	CHECK(bird_panel_step(&p) == BIRD_PANEL_OFF && bird_panel_finish(&p) < 0 && !m.touched);

	/* Damaged files are refused before any pin moves: every cut, and every byte of the header and counts. */
	for (i = 0; i < sizeof(bad); i++) {
		setup(&p, &m, 1, 1);
		if (i > 64 + 64 && bird_panel_file(&p, bird_panel_original, i) == 0) {
			/* A cut that ends exactly between two commands is a shorter valid list. */
			unsigned int at = 128, ok = 0;
			while (at < i) at += 1 + bird_panel_original[at];
			ok = at == i;
			CHECK(ok);
		}
		CHECK(!m.touched);
	}
	for (i = 0; i < 16; i++) {
		memcpy(bad, bird_panel_original, sizeof(bad));
		bad[i] ^= 0x20;
		setup(&p, &m, 1, 1);
		CHECK(bird_panel_file(&p, bad, sizeof(bad)) < 0 && !m.touched);
	}
	memcpy(bad, bird_panel_original, sizeof(bad));
	bad[63] = 200;	/* timing count past the end */
	CHECK(bird_panel_file(&p, bad, sizeof(bad)) < 0);
	memcpy(bad, bird_panel_original, sizeof(bad));
	bad[128] = 0;	/* a delay inside the list */
	CHECK(bird_panel_file(&p, bad, sizeof(bad)) < 0);
	memcpy(bad, bird_panel_original, sizeof(bad));
	bad[sizeof(bad) - 2] = 5;	/* the last record runs past the end */
	CHECK(bird_panel_file(&p, bad, sizeof(bad)) < 0);
	CHECK(bird_panel_file(&p, 0, 0) < 0);

	/* The device tree picks the file, and is marked only as a whole. */
#ifdef RG35XXSP
	CHECK(bird_panel_which(tree("anbernic,rg34xx-sp-panel", "")) < 0);
	CHECK(bird_panel_which(tree("anbernic,rg34xx-sp-v2-panel", "")) < 0);
	fdt = tree(PANEL_NAME, "");
	CHECK(bird_panel_which(fdt) == BIRD_PANEL_RG35XXSP);
#else
	CHECK(bird_panel_which(tree("anbernic,rg35xx-sp-v2-panel", "")) < 0);
	CHECK(bird_panel_which(tree("anbernic,rg34xx-sp-v2-panel", "")) == 1);
	fdt = tree(PANEL_NAME, "");
	CHECK(bird_panel_which(fdt) == 0);
#endif
	CHECK(!bird_panel_mark(fdt, 230));
	CHECK(fdt_getprop(fdt, fdt_path_offset(fdt, "/spi/panel@0"), "bird,awake-ms", 0));
	CHECK(fdt_getprop(fdt, fdt_path_offset(fdt, "/regulator-gpio-lcd-vdd"), "regulator-boot-on", 0));
	CHECK(!fdt_getprop(fdt, fdt_path_offset(fdt, "/regulator-other"), "regulator-boot-on", 0));
	CHECK(bird_panel_which(tree("anbernic,rg35xx-plus-panel", "")) < 0);
	CHECK(bird_panel_which(tree(PANEL_NAME, "second@1 { compatible = \"x\", \"panel-mipi-dpi-spi\"; };")) < 0);
	fdt = tree(PANEL_NAME, "");
	fdt_delprop(fdt, fdt_path_offset(fdt, "/spi/panel@0"), "power-supply");
	CHECK(bird_panel_mark(fdt, 230) < 0);
	CHECK(!fdt_getprop(fdt, fdt_path_offset(fdt, "/spi/panel@0"), "bird,awake-ms", 0));
	/* No room for the second property: the supply is marked, "awake" is not. */
	fdt = tree(PANEL_NAME, "");
	fdt_set_totalsize(fdt, fdt_off_dt_strings(fdt) + fdt_size_dt_strings(fdt) + 24);
	CHECK(bird_panel_mark(fdt, 230) < 0);
	CHECK(!fdt_getprop(fdt, fdt_path_offset(fdt, "/spi/panel@0"), "bird,awake-ms", 0));

	hook();
	printf("PASS: %d checks\n", checks);
	return 0;
}
