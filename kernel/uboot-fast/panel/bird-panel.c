/* See bird-panel.h. Plain C, no library: built into U-Boot proper and into the host test. */
#include "bird-panel.h"

#define MS 1000000ull
/* spi-max-frequency is 3.125 MHz: 160 ns for each half of a clock. */
#define HALF_NS 160ull
/* Chip select before the first and after the last clock. */
#define EDGE_NS 160ull
/* MIPI DCS */
#define EXIT_SLEEP_MODE 0x11
#define GET_POWER_MODE 0x0a
#define POWER_MODE_AWAKE 0x10
/* The controller takes the next command 5 ms after the wake (MIPI DCS). */
#define AWAKE_MS 5

static unsigned int be16(const unsigned char *p) { return (unsigned int)p[0] << 8 | p[1]; }

int bird_panel_file(struct bird_panel *panel, const unsigned char *file, unsigned int size)
{
	static const unsigned char magic[16] = {
		'P', 'A', 'N', 'E', 'L', '-', 'F', 'I', 'R', 'M', 'W', 'A', 'R', 'E', 0, 1
	};
	unsigned int i, at;

	panel->state = BIRD_PANEL_OFF;
	if (!file || size < 64)
		return -1;
	for (i = 0; i < sizeof(magic); i++)
		if (file[i] != magic[i])
			return -1;
	/* header 16, config 48 (delays at 16..23, timing count last), 32 per timing */
	at = 64 + 32u * file[63];
	if (at >= size)
		return -1;
	panel->reset_ms = be16(file + 32);
	panel->init_ms = be16(file + 34);
	panel->commands = file + at;
	panel->size = size - at;
	/* Every record must end inside the file, and delays inside the list are not ours to schedule. */
	for (i = 0; i < panel->size; i += 1 + (panel->commands[i] & 0x7f))
		if (!(panel->commands[i] & 0x7f) || (panel->commands[i] & 0x80))
			return -1;
	if (i != panel->size || panel->reset_ms > 100 || panel->init_ms > 500)
		return -1;
	panel->sent = 0;
	panel->state = BIRD_PANEL_READY;
	return 0;
}

/* One 9-bit word, most significant bit first: 0 for a command, 1 for a parameter. Data changes while the clock is low. */
static void word(const struct bird_panel_io *io, unsigned int value)
{
	int bit;

	for (bit = 8; bit >= 0; bit--) {
		io->out(io->io, BIRD_PANEL_SDA, value >> bit & 1);
		io->wait_ns(io->io, HALF_NS);
		io->out(io->io, BIRD_PANEL_SCK, 1);
		io->wait_ns(io->io, HALF_NS);
		io->out(io->io, BIRD_PANEL_SCK, 0);
	}
}

static void command(const struct bird_panel_io *io, const unsigned char *bytes, unsigned int count)
{
	unsigned int i;

	io->out(io->io, BIRD_PANEL_CS, 0);
	io->wait_ns(io->io, EDGE_NS);
	word(io, bytes[0]);
	for (i = 1; i < count; i++)
		word(io, 0x100 | bytes[i]);
	io->wait_ns(io->io, EDGE_NS);
	io->out(io->io, BIRD_PANEL_CS, 1);
	io->wait_ns(io->io, EDGE_NS);
}

#ifndef RG35XXSP
/* A command, then eight bits back on the same line, which the panel drives on falling edges. */
static unsigned int ask(const struct bird_panel_io *io, unsigned int what)
{
	unsigned int value = 0;
	int bit;

	io->out(io->io, BIRD_PANEL_CS, 0);
	io->wait_ns(io->io, EDGE_NS);
	word(io, what);
	io->in(io->io, BIRD_PANEL_SDA);
	for (bit = 0; bit < 8; bit++) {
		/* Reads are slower than writes on these controllers: 1 MHz. */
		io->wait_ns(io->io, 500);
		value = value << 1 | (io->get(io->io, BIRD_PANEL_SDA) & 1);
		io->out(io->io, BIRD_PANEL_SCK, 1);
		io->wait_ns(io->io, 500);
		io->out(io->io, BIRD_PANEL_SCK, 0);
	}
	io->wait_ns(io->io, EDGE_NS);
	io->out(io->io, BIRD_PANEL_CS, 1);
	io->out(io->io, BIRD_PANEL_SDA, 0);
	return value;
}
#endif

/* What has to pass before the next thing is due. */
static unsigned long long left(const struct bird_panel *panel)
{
	unsigned long long wait, passed = panel->io.now_ns(panel->io.io) - panel->since_ns;

	switch (panel->state) {
	case BIRD_PANEL_RESETTING:
		wait = panel->reset_ms * MS;
		break;
	case BIRD_PANEL_STARTING:
		wait = panel->init_ms * MS;
		break;
	case BIRD_PANEL_WOKEN:
		wait = AWAKE_MS * MS;
		break;
	default:
		return 0;
	}
	return passed < wait ? wait - passed : 0;
}

static void next(struct bird_panel *panel, enum bird_panel_state state)
{
	panel->state = state;
	panel->since_ns = panel->io.now_ns(panel->io.io);
}

enum bird_panel_state bird_panel_step(struct bird_panel *panel)
{
	static const unsigned char wake[1] = { EXIT_SLEEP_MODE };
	const struct bird_panel_io *io = &panel->io;

	if (left(panel))
		return panel->state;
	switch (panel->state) {
	case BIRD_PANEL_READY:
		/* Bus idle before the supply, as Linux's GPIO bus leaves it: clock low, chip select high. */
		io->out(io->io, BIRD_PANEL_SCK, 0);
		io->out(io->io, BIRD_PANEL_CS, 1);
		io->out(io->io, BIRD_PANEL_SDA, 0);
		/* reset-gpios is active low. */
		io->out(io->io, BIRD_PANEL_RESET, 0);
		io->out(io->io, BIRD_PANEL_VDD, 1);
		next(panel, BIRD_PANEL_RESETTING);
		break;
	case BIRD_PANEL_RESETTING:
		io->out(io->io, BIRD_PANEL_RESET, 1);
		next(panel, BIRD_PANEL_STARTING);
		break;
	case BIRD_PANEL_STARTING:
		panel->state = BIRD_PANEL_SENDING;
		/* fall through */
	case BIRD_PANEL_SENDING:
		/* In one go. One at each call put the wake 27 ms later: a caller that unpacks calls every 0.2 ms. */
		while (panel->sent < panel->size) {
			command(io, panel->commands + panel->sent + 1, panel->commands[panel->sent]);
			panel->sent += 1 + panel->commands[panel->sent];
		}
		command(io, wake, 1);
		next(panel, BIRD_PANEL_AFTER_WAKE);
		panel->woke_ns = panel->since_ns;
		break;
#ifndef RG35XXSP
	case BIRD_PANEL_WOKEN:
		panel->state = ask(io, GET_POWER_MODE) & POWER_MODE_AWAKE ? BIRD_PANEL_AWAKE : BIRD_PANEL_FAILED;
		break;
#endif
	default:
		break;
	}
	return panel->state;
}

int bird_panel_finish(struct bird_panel *panel)
{
	while (panel->state > BIRD_PANEL_OFF && panel->state < BIRD_PANEL_AWAKE) {
		unsigned long long wait = left(panel);

		if (wait)
			panel->io.wait_ns(panel->io.io, wait);
		bird_panel_step(panel);
	}
	return panel->state == BIRD_PANEL_AWAKE ? 0 : -1;
}

#ifdef BIRD_PANEL_FDT
#ifdef __UBOOT__
#include <linux/libfdt.h>
#else
#include <libfdt.h>
#endif

static int panel_node(const void *fdt)
{
	return fdt_node_offset_by_compatible(fdt, -1, "panel-mipi-dpi-spi");
}

int bird_panel_which(const void *fdt)
{
	int node = panel_node(fdt);

	if (node < 0 || fdt_node_offset_by_compatible(fdt, node, "panel-mipi-dpi-spi") >= 0)
		return -1;
#ifdef RG35XXSP
	if (!fdt_node_check_compatible(fdt, 0, "anbernic,rg35xx-sp") &&
	    !fdt_node_check_compatible(fdt, node, "anbernic,rg35xx-sp-v2-panel"))
		return BIRD_PANEL_RG35XXSP;
#else
	if (!fdt_node_check_compatible(fdt, node, "anbernic,rg34xx-sp-panel"))
		return 0;
	if (!fdt_node_check_compatible(fdt, node, "anbernic,rg34xx-sp-v2-panel"))
		return 1;
#endif
	return -1;
}

int bird_panel_mark(void *fdt, unsigned int awake_ms)
{
	const fdt32_t *supply;
	int node = panel_node(fdt), regulator, length, err;

	if (node < 0)
		return -1;
	supply = fdt_getprop(fdt, node, "power-supply", &length);
	if (!supply || length != 4)
		return -1;
	regulator = fdt_node_offset_by_phandle(fdt, fdt32_to_cpu(*supply));
	if (regulator < 0 || fdt_node_check_compatible(fdt, regulator, "regulator-fixed"))
		return -1;
	/* The supply first: a tree that says "awake" must never let Linux switch the supply off at bind. */
	err = fdt_setprop(fdt, regulator, "regulator-boot-on", "", 0);
	if (err)
		return err;
	node = panel_node(fdt);
	return node < 0 ? -1 : fdt_setprop_u32(fdt, node, "bird,awake-ms", awake_ms);
}
#endif
