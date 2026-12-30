/*
 * Wake the panel from the loader, so the time its controller needs
 * after waking passes while the kernel is read (docs/BOOT_STAGES.md).
 *
 * The loader does exactly what Linux's panel-mipi driver does up to the wake:
 * supply on, reset, the panel file's commands, EXIT_SLEEP_MODE. On RG34XX-SP
 * the panel must then answer "awake". The RG35XX SP v2 reads back zero, so
 * its START goes by completion of the write, as Linux does. On success Linux skips its
 * own reset and set-up. In every other case nothing is marked and Linux does
 * the whole sequence as today.
 *
 * bird_panel_step() does the next thing that is due and never waits for a
 * delay. All commands go out in one step of 1 to 4 ms. The caller calls it where
 * it would otherwise spin waiting for the card. The card's controller goes on
 * by itself for so long, so the kernel read does not get longer.
 */
#ifndef BIRD_PANEL_H
#define BIRD_PANEL_H

/* Both boards' spi-gpio, panel reset and fixed LCD regulator are on port I. */
enum { BIRD_PANEL_CS = 8, BIRD_PANEL_SCK = 9, BIRD_PANEL_SDA = 10, BIRD_PANEL_RESET = 14, BIRD_PANEL_VDD = 15 };

/* What the loader or a test supplies. */
struct bird_panel_io {
	void (*out)(void *io, int pin, int level);	/* drive a pin */
	void (*in)(void *io, int pin);			/* release a pin to input */
	int (*get)(void *io, int pin);
	unsigned long long (*now_ns)(void *io);
	void (*wait_ns)(void *io, unsigned long long ns);
	void *io;
};

enum bird_panel_state {
	BIRD_PANEL_OFF,		/* no accepted file: every step does nothing */
	BIRD_PANEL_READY,	/* file accepted, no pin touched */
	BIRD_PANEL_RESETTING,
	BIRD_PANEL_STARTING,	/* reset released, the controller's own start */
	BIRD_PANEL_SENDING,	/* only inside a step */
	BIRD_PANEL_WOKEN,	/* EXIT_SLEEP_MODE sent */
	BIRD_PANEL_AWAKE,	/* ready for Linux to take over */
	BIRD_PANEL_FAILED,
};

/* State at the end of the EXIT_SLEEP_MODE transfer. */
#ifdef RG35XXSP
#define BIRD_PANEL_AFTER_WAKE BIRD_PANEL_AWAKE
#define BIRD_PANEL_RG35XXSP 2
#else
#define BIRD_PANEL_AFTER_WAKE BIRD_PANEL_WOKEN
#endif

struct bird_panel {
	struct bird_panel_io io;
	const unsigned char *commands;
	unsigned int size, sent, reset_ms, init_ms;
	unsigned long long since_ns, woke_ns;
	enum bird_panel_state state;
};

/* 0, or a negative value for a file this code does not accept. Touches no pin. */
int bird_panel_file(struct bird_panel *panel, const unsigned char *file, unsigned int size);
/* Do what is due now. Never waits for a delay. */
enum bird_panel_state bird_panel_step(struct bird_panel *panel);
/* Bring it to an end, waiting only for what is left. 0 on success. */
int bird_panel_finish(struct bird_panel *panel);
#ifdef RG35XXSP
/* START reserved both ages before packing. Keep only the one Linux can use. */
int bird_panel_handoff(void *tree, int node, int supply, void *cells);
#endif

#ifdef BIRD_PANEL_FDT
/*
 * The panel file for this device tree: 0 for the original panel, 1 for the
 * revised one. RG35XXSP accepts only its own v2 (2). Negative for no match.
 */
int bird_panel_which(const void *fdt);
/*
 * After a successful wake: tell Linux that the panel is awake, for how many
 * milliseconds it has been, and that its supply must stay on.
 */
int bird_panel_mark(void *fdt, unsigned int awake_ms);
#endif

#endif
