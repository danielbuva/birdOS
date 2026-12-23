/* SPDX-License-Identifier: GPL-3.0-or-later
 * The shelf of cartridges: state, motion and what is drawn, with no system calls.
 *
 * Layout, timings and behaviour are those of slot (github.com/slot-cfw/slot, GPL-3.0-or-later,
 * art by Markus), written again in C for a program without libc, graphics chip or allocation.
 * Time comes in from outside, so the same input always gives the same frames.
 */
#ifndef SLOT_SCENE_H
#define SLOT_SCENE_H
#include "slot-pack.h"
#include "slot-raster.h"

enum key { K_UP, K_DOWN, K_LEFT, K_RIGHT, K_A, K_B, K_X, K_Y, K_L1, K_R1, K_L2, K_R2, K_START, K_SELECT, K_MENU, K_POWER, K_COUNT };
enum { MAX_CARTS = 512, SHELVES = 4, MOUTH = 58, BAND = SH - MOUTH };
enum { SHELF_GBA, SHELF_GBC, SHELF_GB, SHELF_FAV };
enum { PH_SHELF, PH_INSERT, PH_EJECT, PH_MENU, PH_ABOUT, PH_OFF };
enum { WANT_FACE, WANT_LID, WANT_GUTS };

struct cart_rec {	/* one line of carts.pack */
	uint8_t platform, shell, clear, seat, initial, colour[3];
	uint32_t face, lid, guts;
	char stem[108];
};

struct shelf {
	uint16_t cart[MAX_CARTS];
	int n, index;
	float scroll, ride, vel;
};

struct scene {
	struct tex ui[P_COUNT];
	const struct cart_rec *carts;
	int ncarts;
	uint8_t hearted[MAX_CARTS], seat[MAX_CARTS];
	/* Gives a cartridge picture if it is in memory; never waits. */
	const struct tex *(*face)(void *ctx, int cart, int kind);
	void *ctx;

	struct shelf shelf[SHELVES];
	int at, phase;
	uint64_t now;
	int hold_key;
	uint64_t hold_due;
	int hold_fired;
	uint64_t a_down;
	/* the name or letter under the row */
	int title, title_pending;
	uint64_t title_at;
	uint64_t refused;	/* 0: no shake running */
	/* going in and out of the slot */
	int cart;
	float t, screen, blank, refused_from;
	int launch;		/* a game start the platform still has to pass on */
	int core_ready;
	/* the opened cartridge */
	int pick, pick_seat, pick_from;
	uint64_t pick_start, pick_close, hop_at, pick_refused;
	float pick_close_from;
	int pick_hopping;
	/* settings */
	int page, row;
	uint8_t tint, recents_show, mode_all;
	int save;		/* something the platform should store */
	int battery, charging, power_choice;
	/* texts made while running: clock, percent, date */
	uint8_t text_px[3][320 * 40];
	struct tex text[3];
	uint32_t text_serial[3];
	int clock_min, shown_pct;
	int compat;		/* follow the original's input timing exactly, for the comparison */
	struct list list;
};

static float ease(float u) { return u * u * u * (u * (u * 6 - 15) + 10); }
static int shelf_empty(const struct scene *s, int i) { return !s->shelf[i].n; }
static struct shelf *cur(struct scene *s) { return &s->shelf[s->at]; }
static int wrap(int i, int n) { i %= n; return i < 0 ? i + n : i; }
static int cart_at(const struct shelf *f, int off)
{
	if (!f->n || (f->n == 1 && off))
		return -1;
	return f->cart[wrap(f->index + off, f->n)];
}
static int selected(const struct scene *s) { return cart_at(&s->shelf[s->at], 0); }
static void cart_size(const struct cart_rec *c, float *w, float *h)
{
	*w = c->shell ? 312 : 360;
	*h = c->shell ? 337 : 212;
}
static float shrink(float off) { return 1 - 0.22f * fmin_(__builtin_fabsf(off), 1); }
static float foot_of(float h)
{
	float y = h > 212 ? (SH - MOUTH - h) / 2 : (SH + 212) / 2.0f - h;
	return s_round(y) + h;
}

/* ---- the row's motion: a critically damped spring, solved exactly for any step ---- */
static float target_of(const struct shelf *f)
{
	float n = (float)f->n, r = (float)f->index - f->ride + n / 2;
	return f->n ? f->ride + (r - s_floor(r / n) * n) - n / 2 : 0;
}
static void shelf_move(struct shelf *f, float dt)
{
	const float W = 16;
	float to = target_of(f), off = f->scroll - to, pull = f->vel + W * off, decay = s_exp(-W * dt);
	f->scroll = to + (off + pull * dt) * decay;
	f->vel = (f->vel - W * pull * dt) * decay;
}
static void shelf_step(struct shelf *f, int by)
{
	if (f->n < 2)
		return;
	f->index = wrap(f->index + by, f->n);
	f->ride += (float)by;
}
static float width_of(const struct scene *s, const struct shelf *f, int slot, int *gba)
{
	int c = cart_at(f, slot);
	*gba = c < 0 || !s->carts[c].shell;
	return *gba ? 360 : 312;
}
static float pitch(const struct scene *s, const struct shelf *f, int a, float u)
{
	int ga, gb;
	float wa = width_of(s, f, a, &ga), wb = width_of(s, f, a + 1, &gb);
	float sa = shrink((float)a - u), sb = shrink((float)(a + 1) - u);
	return wa * sa / 2 + (ga || gb ? 360 : wa) * (1 - (sa + sb) / 2) + wb * sb / 2;
}
static float centre_of(const struct scene *s, const struct shelf *f, int slot)
{
	float u = f->scroll - target_of(f), c;
	int a = (int)s_floor(u);
	c = SW / 2.0f - (u - (float)a) * pitch(s, f, a, u);
	for (int i = a; i < slot; i++) c += pitch(s, f, i, u);
	for (int i = a - 1; i >= slot; i--) c -= pitch(s, f, i, u);
	return c;
}

/* ---- drawing ---- */
static struct draw *put(struct scene *s, const struct tex *t, float x, float y, float w, float h, float alpha)
{
	static struct draw spare;
	struct draw *d = s->list.n < MAX_DRAWS ? &s->list.d[s->list.n++] : &spare;
	*d = (struct draw){ .tex = t, .x = x, .y = y, .w = w, .h = h, .alpha = alpha, .op = OP_TEX, .ink = 0xffffff };
	return d;
}
static struct draw *pic(struct scene *s, int p, float x, float y, float alpha)
{
	const struct tex *t = &s->ui[p];
	return t->px ? put(s, t, x, y, t->w, t->h, alpha) : 0;
}
static void inked(struct draw *d, uint32_t ink) { if (d) d->ink = ink; }
static void rect(struct scene *s, float x, float y, float w, float h, uint32_t rgb, float alpha)
{
	struct draw *d = put(s, 0, x, y, w, h, alpha);
	d->op = OP_RECT;
	d->ink = rgb;
}
static void black(struct scene *s, float alpha) { rect(s, 0, 0, SW, SH, 0, alpha); }
static const float tints[4] = { 0, 0.25f, 0.45f, 0.65f };
static void ground(struct scene *s)
{
	if (!pic(s, P_GROUND, 0, 0, 1))
		rect(s, 0, 0, SW, SH, 0x2a1b14, 1);
	if (s->tint)
		black(s, tints[s->tint]);
}
/* Where a cartridge's front and its lid are opaque, checked against every baked picture. */
static void cart_core(const struct cart_rec *c, int kind, struct tex *t)
{
	static const uint16_t solid[3][4] = { { 16, 0, 344, 212 }, { 12, 16, 299, 333 }, { 13, 12, 299, 337 } };
	static const uint16_t paper[4] = { 48, 52, 312, 184 };	/* a clear shell hides only behind its label */
	const uint16_t *k = c->clear ? paper : solid[c->shell];
	if (kind == WANT_GUTS || (c->clear && c->shell))
		return;
	for (int i = 0; i < 4; i++) t->core[i] = k[i];
}
static void cart_picture(struct scene *s, int c, int kind, float x, float y, float w, float h, float alpha)
{
	const struct tex *t = s->face(s->ctx, c, kind);
	const uint8_t *k = s->carts[c].colour;
	if (t)
		put(s, t, x, y, w, h, alpha);
	else if (kind == WANT_FACE && s->ui[P_SHADOW_GBA + s->carts[c].shell].px) {
		/* not in memory yet: a plain cartridge with a paper label in its colour */
		static const float paper[3][4] = { { 48, 50, 264, 137 }, { 45, 95, 222, 190 }, { 44, 110, 224, 180 } };
		static const uint32_t body[3] = { 0x39393f, 0x8f8d88, 0x6d6a78 };
		const float *l = paper[s->carts[c].shell], u = w / (s->carts[c].shell ? 312 : 360);
		inked(put(s, &s->ui[P_SHADOW_GBA + s->carts[c].shell], x, y, w, h, alpha), body[s->carts[c].shell]);
		rect(s, x + l[0] * u, y + l[1] * u, l[2] * u, l[3] * u, (uint32_t)(k[2] << 16 | k[1] << 8 | k[0]), alpha);
	} else
		rect(s, x, y, w, h, (uint32_t)(k[2] << 16 | k[1] << 8 | k[0]), alpha);
}

/* the paper label: right edge and top, as parts of the cartridge */
static const float label_at[3][2] = { { 312 / 360.0f, 50 / 212.0f }, { 267 / 312.0f, 95 / 337.0f }, { 268 / 312.0f, 110 / 337.0f } };
static void row_draw(struct scene *s, int hidden, float shake, float recede, float dim)
{
	const struct shelf *f = &s->shelf[s->at];
	float to = target_of(f);
	for (int slot = -3; slot <= 3; slot++) {
		int c = cart_at(f, slot);
		float cw, ch, off, k, alpha = 1 - recede, w, h, x, y;
		if (c < 0 || c == hidden)
			continue;
		cart_size(&s->carts[c], &cw, &ch);
		off = to + (float)slot - f->scroll;
		k = shrink(off), w = cw * k, h = ch * k;
		x = centre_of(s, f, slot) - w / 2 + (off < 0 ? -1.0f : 1.0f) * (1 + __builtin_fabsf(off)) * 130 * recede;
		if (x + w <= 0 || x >= SW || alpha <= 0)
			continue;
		x += shake;
		y = foot_of(ch) - h;
		if (alpha < 1 && s->carts[c].clear)
			inked(put(s, &s->ui[P_SHADOW_GBA + s->carts[c].shell], x, y, w, h, alpha), 0);
		cart_picture(s, c, WANT_FACE, x, y, w, h, alpha * dim);
		if (alpha < 1 && !s->carts[c].clear)
			s->list.d[s->list.n - 1].under = alpha;	/* its shadow, in the same pass */
		if (s->hearted[c] && s->ui[P_HEART].px) {
			/* top right corner of the paper label */
			const float *r = label_at[s->carts[c].shell];
			pic(s, P_HEART, s_round(x + r[0] * w - s->ui[P_HEART].w - 5), s_round(y + r[1] * h + 5), alpha * dim);
		}
	}
}
static void empty_slot(struct scene *s) { pic(s, P_SLOT_EMPTY, 0, BAND, 1); }
static void plugged(struct scene *s, float a) { if (a > 0) pic(s, P_PLUGGED, 0, BAND, a); }

static void gauge(struct scene *s, float x, float y, uint32_t ink)
{
	const float W = 26.4f, H = 13.2f, T = 1.8f;
	float gx = x + 19;
	if (s->battery < 0)
		return;
	rect(s, gx, y, W, T, ink, 1);
	rect(s, gx, y + H - T, W, T, ink, 1);
	rect(s, gx, y, T, H, ink, 1);
	rect(s, gx + W - T, y, T, H, ink, 1);
	rect(s, gx + W, y + (H - 4.8f) / 2, 3, 4.8f, ink, 1);
	rect(s, gx + 3.6f, y + 3.6f, (W - 7.2f) * clamp01((float)s->battery / 100), H - 7.2f, ink, 1);
	if (s->charging)
		inked(put(s, &s->ui[P_BOLT], x, y + (H - 14) / 2, 14, 14, 1), ink);
}
static void status(struct scene *s, float margin, float gy, float ty, uint32_t ink)
{
	gauge(s, margin, gy, ink);
	if (s->battery >= 0) {
		struct draw *d = put(s, &s->text[1], margin + 19 + 26.4f + 3 + 7, gy + (13.2f - 24) / 2, s->text[1].w, 24, 1);
		d->serial = s->text_serial[1], d->ink = 0xffffff;
	}
	if (s->text[0].w) {
		struct draw *d = put(s, &s->text[0], SW - margin - s->text[0].w, ty, s->text[0].w, 24, 1);
		d->serial = s->text_serial[0], d->ink = 0xffffff;
	}
}
static void footer(struct scene *s, float dy) { status(s, 24, 444.4f + dy, 439 + dy, 0xffffff); }

/* the legends stand flush with both edges, the rest evenly between them */
static float seen(const struct tex *t) { return (float)(t->w - 2); }

static float lift_of(float p) { return ease(clamp01((p - 160 / 420.0f) / (1 - 160 / 420.0f))); }
static float slide_of(float p) { return ease(clamp01(p / (160 / 420.0f))); }
static float openness(const struct scene *s)
{
	if (s->pick_close)
		return fmax_(s->pick_close_from - (float)(s->now - s->pick_close) / 320, 0);
	return fmin_((float)(s->now - s->pick_start) / 420, 1);
}
static float shake_of(uint64_t from, uint64_t now)
{
	float age = (float)(now - from);
	if (!from || age >= 300)
		return 0;
	return s_cos(age / 1000 * 14 * 6.28318530718f) * 6 * (1 - age / 300);
}
struct box { float x, y, w, h; };
static struct box blend(struct box a, struct box b, float t)
{
	return (struct box){ a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.w + (b.w - a.w) * t, a.h + (b.h - a.h) * t };
}
static void legends(struct scene *s, const int *p, int n, float alpha);

static void picker_draw(struct scene *s)
{
	int c = selected(s), gb = s->carts[c].shell != 0;
	const struct shelf *f = &s->shelf[s->at];
	float p = openness(s), lift = lift_of(p), k = shrink(target_of(f) - f->scroll), cw, ch;
	struct box at, board, lid, slid, rest;
	float bw = gb ? 312 : 360, zoom;
	const float unit = 360 / 240.0f;
	cart_size(&s->carts[c], &cw, &ch);
	at = (struct box){ centre_of(s, f, 0) - cw * k / 2, foot_of(ch) - ch * k, cw * k, ch * k };
	if (gb) {
		float w = 284.0f * 312 / 337, lw = 92.0f * 312 / 337;
		board = (struct box){ (SW - w) / 2, 128, w, 284 };
		rest = (struct box){ (SW - lw) / 2, 56 - 46, lw, 92 };
	} else {
		float lh = 144.0f * 212 / 360;
		board = (struct box){ 180, 150, 360, 212 };
		rest = (struct box){ (SW - 144) / 2.0f, 70.5f - lh / 2, 144, lh };
	}
	board = blend(at, board, lift);
	slid = at;
	slid.y -= (gb ? 36 : 212 / 3.0f) * slide_of(p);
	lid = blend(slid, rest, lift);
	cart_picture(s, c, WANT_GUTS, board.x, board.y, board.w, board.h, 1);
	zoom = board.w / bw;
	{
		/* two sockets and the chip that hops between them */
		const float gu[2] = { 70 / unit, 189 / unit }, gv = 169 / unit;
		const float su[2] = { gb ? gu[0] : 99.5f, gb ? gu[1] : 171.5f }, sv = gb ? gv : 59.1f;
		const float cu[2] = { gb ? gu[0] : 101, gb ? gu[1] : 173 }, cv = gb ? gv : 60.6f;
		float uw = gb ? 312 / unit : 240, uh = gb ? 337 / unit : 135;
		int sock = gb ? P_GB_SOCKET_MGBA : P_SOCKET_MGBA;
		float across = (float)s->pick_seat, up = 0, tip = 0, u;
		int chip = sock + 1 + 2 * s->pick_seat;
		struct box b;
		if (s->pick_hopping && s->now - s->hop_at < 180) {
			float q = (float)(s->now - s->hop_at) / 180, lean = s->pick_from ? -1 : 1;
			across = s->pick_from ? 1 - ease(q) : ease(q);
			up = s_sin(3.14159265f * q);
			tip = lean * 4 * 3.14159265f / 180 * up;
			chip = gb ? P_GB_CHIP_BLANK : P_CHIP_BLANK;
		}
		for (int i = 0; i < 2; i++)
			put(s, &s->ui[sock + 2 * i], s_round(board.x + su[i] * board.w / uw), s_round(board.y + sv * board.h / uh),
			    s->ui[sock].w * zoom, s->ui[sock].h * zoom, 1);
		u = cu[0] + (cu[1] - cu[0]) * across;
		if (up > 0) {
			float du = gb ? s->ui[chip].w / 2.0f / unit : 19, dv = gb ? s->ui[sock].h / unit + 2 : 29.4f;
			put(s, &s->ui[P_CHIP_SHADOW], board.x + (u + du) * board.w / uw - 33 * zoom,
			    board.y + (cv + dv) * board.h / uh - 6 * zoom, 66 * zoom, 12 * zoom, 0.6f * up * lift);
		}
		{
			/* the chip's picture has two clear pixels around it */
			const struct tex *t = &s->ui[chip];
			b = (struct box){ board.x + u * board.w / uw + shake_of(s->pick_refused, s->now), board.y + (cv - 10 * up) * board.h / uh, 0, 0 };
			struct draw *d = put(s, t, s_round(b.x - 2 * zoom), s_round(b.y - 2 * zoom), t->w * zoom, t->h * zoom, 1);
			d->op = OP_TURN;
			d->turn = tip;
		}
	}
	{
		float z = lid.w / 144;
		put(s, &s->ui[P_CHIP_SHADOW], lid.x + (lid.w - 168 * z) / 2, lid.y + lid.h + 27.1f * z - 9 * z, 168 * z, 18 * z, 0.8f * lift);
	}
	cart_picture(s, c, WANT_LID, lid.x, lid.y, lid.w, lid.h, 1);
	if (s->list.d[s->list.n - 1].op == OP_TEX) {
		s->list.d[s->list.n - 1].op = OP_TURN;
		s->list.d[s->list.n - 1].turn = -5 * 3.14159265f / 180 * lift;
	}
	{
		static const int l[3] = { P_CORE_LEGEND_0, P_CORE_LEGEND_1, P_CORE_LEGEND_2 };
		legends(s, l, 3, lift);
	}
}

/* how far down the cartridge is: falls to the lip, catches, then is pushed home */
static float travel(float seat, float c)
{
	if (seat < 0.42f)
		return c * ease(seat / 0.42f);
	if (seat < 0.62f)
		return c + 0.03f * (seat - 0.42f) / 0.2f;
	return c + 0.03f + (1 - c - 0.03f) * ease((seat - 0.62f) / 0.38f);
}
static float seat_of(const struct scene *s)
{
	return s->phase == PH_INSERT ? clamp01(s->t / 0.45f) : s->phase == PH_EJECT ? 1 - clamp01(s->t / 0.45f) : 0;
}
static void game_draw(struct scene *s)
{
	/* the picture opens from a bright line, as a tube does */
	const struct cart_rec *c = &s->carts[s->cart];
	float left = 1 - clamp01(s->screen), l2 = 1 - fmin_(clamp01(s->screen) / 0.12f, 1);
	float w = SW * (1 - (1 - 2.0f / SW) * l2), h = SH * (1 - (1 - 2.0f / SH) * left * left), b = 1 + 0.6f * left * left;
	float x = (SW - w) / 2, y = (SH - h) / 2, k = fmin_(s->blank / 1.5f, 1), level = 0.1f + 0.9f * (1 - (1 - k) * (1 - k));
	const uint8_t lit[2][3] = { { 0xe6, 0xe4, 0xda }, { 0x9b, 0xa5, 0x82 } };
	uint32_t rgb = 0;
	for (int i = 0; i < 3; i++)
		rgb = rgb << 8 | (uint32_t)fmin_((float)(int)((float)lit[c->platform == 2][i] * level) * b, 255);
	if (!c->platform) {
		rect(s, x, y, w, h, rgb, 1);
		return;
	}
	/* a little larger than the frame's opening, so no gap shows while it is small */
	rect(s, x + w * 122 / SW, y + h * 28 / SH, w * 476 / SW, h * 428 / SH, rgb, 1);
	{
		const struct tex *t = &s->ui[c->platform == 2 ? P_BEZEL_GB : P_BEZEL_GBC];
		if (t->px)
			put(s, t, x, y, w, h, 1);
	}
}
static void chrome(struct scene *s)
{
	const struct shelf *f = &s->shelf[s->at];
	const struct cart_rec *c = &s->carts[s->cart];
	float cw, ch, k = shrink(target_of(f) - f->scroll), w0, h0, sw = 240, sh = c->shell ? 259 : 141;
	float foot, seated = BAND + 2 + sh, lip, tr, m, w, h, mid, x, y;
	cart_size(c, &cw, &ch);
	pic(s, P_SLOT_BACK, 0, BAND, 1);
	w0 = cw * k, h0 = ch * k, foot = foot_of(ch);
	lip = (BAND - foot) / (seated - foot);
	tr = travel(seat_of(s), lip);
	m = fmin_(tr / lip, 1);
	w = w0 + (sw - w0) * m, h = h0 + (sh - h0) * m;
	mid = centre_of(s, f, 0);
	x = mid + (SW / 2.0f - mid) * m - w / 2;
	y = foot + (seated - foot) * tr - h;
	cart_picture(s, s->cart, WANT_FACE, x, y, w, h, 1);
	if (s->phase == PH_EJECT && s->refused_from >= 0) {
		float u = clamp01((s->t - s->refused_from) / (0.45f - s->refused_from)), a = clamp01((0.9f - u) / 0.45f);
		const struct tex *t = &s->ui[P_ALERT];
		if (a > 0)
			put(s, t, x + (w - t->w) / 2, y + (h - t->h) / 2, t->w, t->h, a);
	}
	pic(s, P_SLOT_FRONT, 0, BAND, 1);
	if (s->screen > 0 && s->phase == PH_INSERT)
		game_draw(s);
}

/* ---- settings ---- */
enum { PG_MAIN, PG_GENERAL, PG_CONTROLS, PG_KEYS, PG_SHORTCUTS, PAGES };
struct item { uint16_t label; int16_t child, value; };
#define ROW_KEY(r, v) { P_L_##r, -1, P_V_##v },
static const struct item keys_rows[] = { SLOT_BOUND(ROW_KEY) };
static const struct item main_rows[] = { { P_L_GENERAL, PG_GENERAL, -1 }, { P_L_CONTROLS, PG_CONTROLS, -1 }, { P_L_ABOUT, -2, -1 } };
static const struct item general_rows[] = { { P_L_THEME, -1, -2 }, { P_L_WALLPAPER, -1, -3 }, { P_L_WALLPAPERTINT, -1, -4 },
	{ P_L_SHELFMODE, -1, -5 }, { P_L_RECENTS, -1, -6 }, { P_L_DATETIME, -1, -7 } };
static const struct item control_rows[] = { { P_L_CONTROLSINGAME, PG_KEYS, -1 }, { P_L_SHORTCUTS, PG_SHORTCUTS, -1 } };
static const struct { const struct item *r; int8_t n, centred, parent, parent_row; } pages[PAGES] = {
	{ main_rows, 3, 1, -1, 0 }, { general_rows, 6, 0, PG_MAIN, 0 }, { control_rows, 2, 1, PG_MAIN, 1 },
	{ keys_rows, 12, 0, PG_CONTROLS, 0 }, { keys_rows + 12, 17, 0, PG_CONTROLS, 1 },
};
static int binds(int page) { return page == PG_KEYS || page == PG_SHORTCUTS; }
static int value_of(const struct scene *s, int v)
{
	static const int tint[4] = { P_V_OFF, P_V_LOW, P_V_MEDIUM, P_V_HIGH };
	switch (v) {
	case -2: return P_V_DARK;
	case -3: return P_V_SLOT;
	case -4: return tint[s->tint];
	case -5: return s->mode_all ? P_V_ALL : P_V_COLLECTIONS;
	case -6: return s->recents_show ? P_V_SHOW : P_V_HIDE;
	}
	return v;
}
static void legends(struct scene *s, const int *p, int n, float alpha)
{
	float room = SW, gap, x = 0;
	for (int i = 0; i < n; i++)
		room -= seen(&s->ui[p[i]]);
	gap = room / (float)(n - 1);
	for (int i = 0; i < n; i++) {
		if (alpha > 0)
			pic(s, p[i], s_round(x), BAND, alpha);
		x += seen(&s->ui[p[i]]) + gap;
	}
}
static void side_legends(struct scene *s, int left, int right)
{
	pic(s, left, 0, BAND, 1);
	pic(s, right, s_round(SW - seen(&s->ui[right])), BAND, 1);
}
static void menu_draw(struct scene *s)
{
	const struct item *r = pages[s->page].r;
	int n = pages[s->page].n, len = imin(n, 6), start = 0, main_w = 0;
	float top;
	pic(s, P_GROUND, 0, 0, 1);
	if (s->tint)
		black(s, tints[s->tint]);
	black(s, 0.65f);
	if (n > len)
		start = imin(imax(s->row - 3, 0), n - len);
	for (int i = 0; i < n; i++)
		main_w = imax(main_w, s->ui[r[i].label].w);
	top = (427 - 52.0f * (float)len) / 2;
	for (int i = start; i < start + len; i++) {
		int lit = i == s->row;
		uint32_t ink = lit ? 0xf6f4ef : 0x9a9aa4;
		const struct tex *l = &s->ui[r[i].label], *v = 0;
		uint32_t serial = 0;
		float y = top + 52.0f * (float)(i - start) + 4, x = pages[s->page].centred ? (SW - (float)main_w) / 2 : 53 - 18, end = x + l->w - 18;
		inked(put(s, l, s_round(x), s_round(y), l->w, l->h, 1), ink);
		if (lit) {
			const struct tex *p = &s->ui[P_POINTER];
			inked(put(s, p, s_round(x + 18 - 17 - p->w), s_round(y - 4), p->w, p->h, 1), 0xf6f4ef);
		}
		if (r[i].value == -7)
			v = &s->text[2], serial = s->text_serial[2];
		else if (r[i].value != -1)
			v = &s->ui[value_of(s, r[i].value)];
		if (v) {
			float room = SW - 32 - end - 24, k = fmin_(fmax_(room / (v->w - 36.0f), 0.6f), 1);
			struct draw *d = put(s, v, s_round(SW - 32 - (v->w - 18.0f) * k), s_round(y + (v->h - v->h * k) / 2), v->w * k, v->h * k, 1);
			d->ink = ink, d->serial = serial;
		}
	}
	if (n > len) {
		float h = 52.0f * (float)len, th = h / (float)n;
		rect(s, SW - 16, top, 4, h, 0x9a9aa4, 0.3f);
		rect(s, SW - 16, top + (h - th) * (float)s->row / (float)(n - 1), 4, th, 0xf5f2ef, 1);
	}
	if (binds(s->page)) {
		const struct tex *t = &s->ui[P_DESC_0 + (s->page == PG_SHORTCUTS)];
		inked(put(s, t, s_round((SW - (float)t->w) / 2), s_round(SH - MOUTH - (float)t->h - 8), t->w, t->h, 1), 0x9a9aa4);
	}
	status(s, 16, 13.4f, 8, 0xf5f2ef);
	if (binds(s->page)) {
		static const int l[3] = { P_LEGEND_0, P_LEGEND_6, P_LEGEND_5 };
		plugged(s, 1);
		legends(s, l, 3, 1);
	} else {
		empty_slot(s);
		side_legends(s, P_LEGEND_0, r[s->row].child != -1 ? P_LEGEND_2 : P_LEGEND_1);
	}
}

static float title_alpha(const struct scene *s)
{
	float t = (float)(s->now - s->title_at), l;
	if (!s->title_at || s->title < 0)
		return 0;
	l = t < 200 ? t / 200 : t < 1400 ? 1 : 1 - fmin_((t - 1400) / 800, 1);
	return ease(l);
}

static void scene_draw(struct scene *s)
{
	s->list.n = 0;
	switch (s->phase) {
	case PH_OFF: {
		const struct tex *t = &s->ui[s->power_choice];
		rect(s, 0, 0, SW, SH, 0, 1);
		inked(put(s, t, s_floor((SW - (float)t->w) / 2), (float)((SH - t->h) / 2), t->w, t->h, 1), 0xf6f4ef);
		return;
	}
	case PH_MENU:
		menu_draw(s);
		return;
	case PH_ABOUT: {
		const struct tex *t = &s->ui[P_STICKER];
		pic(s, P_GROUND, 0, 0, 1);
		if (s->tint)
			black(s, tints[s->tint]);
		black(s, 0.65f);
		if (t->px) {
			float k = fmin_((SW - 32.0f) / t->w, 1), w, h;
			w = s_round(t->w * k), h = s_round(t->h * k);
			put(s, t, s_round((SW - w) / 2), s_round((SH - h) / 2), w, h, 1);
		}
		empty_slot(s);
		side_legends(s, P_LEGEND_0, P_LEGEND_4);
		return;
	}
	case PH_SHELF:
		ground(s);
		if (s->pick) {
			float open = ease(openness(s)), lift = lift_of(openness(s));
			row_draw(s, selected(s), 0, 0.26f * open, 1 + (0.25f / 0.74f - 1) * open);
			if (lift < 1) {
				empty_slot(s);
				footer(s, 0);
			}
			plugged(s, lift);
			picker_draw(s);
			return;
		}
		row_draw(s, -1, shake_of(s->refused, s->now), 0, 1);
		empty_slot(s);
		{
			float a = title_alpha(s);
			if (a > 0) {
				const struct tex *t = &s->ui[s->title];
				if (t->px)
					put(s, t, (SW - (float)t->w) / 2, 416 - (float)t->h, t->w, t->h, a);
			}
		}
		footer(s, 0);
		return;
	case PH_INSERT:
	case PH_EJECT:
		if (s->screen < 1) {
			ground(s);
			if (!(s->phase == PH_INSERT && s->t >= 0.73f))
				row_draw(s, s->cart, 0, seat_of(s), 1);
			chrome(s);
		} else {
			rect(s, 0, 0, SW, SH, 0, 1);
			game_draw(s);
		}
		if (s->phase == PH_EJECT)
			footer(s, 0);
		return;
	}
}

/* ---- text ---- */
static const struct tex *glyph(const struct scene *s, int font, int ch)
{
	if (font) {
		static const char have[] = " 0123456789:ABCDEFGJLMNOPRSTUVY";
		for (int i = 0; have[i]; i++)
			if (have[i] == ch)
				return &s->ui[P_G30_20 + i];
		return 0;
	}
	return ch >= '0' && ch <= '9' ? &s->ui[P_G16_30 + ch - '0'] : ch == ':' ? &s->ui[P_G16_3A] : ch == '%' ? &s->ui[P_G16_25] : 0;
}
static void say(struct scene *s, int slot, const char *text, int font)
{
	int pad = font ? 18 : 0, h = font ? 40 : 24, track = font ? 3 : 2, n = 0, w;
	float width = 0, pen;
	uint8_t *o = s->text_px[slot];
	for (const char *p = text; *p; p++) {
		const struct tex *g = glyph(s, font, *p);
		if (g)
			width += g->adv / 256.0f, n++;
	}
	width += (float)(track * imax(n - 1, 0));
	w = imin((int)s_ceil(width) + 2 * pad, 320);
	__builtin_memset(o, 0, (size_t)(w * h));
	pen = ((float)w - width) / 2;
	for (const char *p = text; *p; p++) {
		const struct tex *g = glyph(s, font, *p);
		int x0;
		if (!g || !g->px)
			continue;
		x0 = (int)s_round(pen + g->bear);
		for (int y = 0; y < h; y++)
			for (int x = imax(0, -x0); x < g->w && x0 + x < w; x++)
				o[y * w + x0 + x] = (uint8_t)imax(o[y * w + x0 + x], g->px[y * g->w + x]);
		pen += g->adv / 256.0f + (float)track;
	}
	s->text[slot] = (struct tex){ .px = o, .w = (uint16_t)w, .h = (uint16_t)h, .fmt = 2 };
	s->text_serial[slot]++;
}
static char *num(char *p, int v, int width)
{
	char t[12];
	int n = 0;
	do t[n++] = (char)('0' + v % 10); while ((v /= 10) || n < width);
	while (n) *p++ = t[--n];
	return p;
}
/* wall: seconds since 1970 in local time */
static void scene_status(struct scene *s, int64_t wall, int battery, int charging)
{
	int min = (int)(wall / 60);
	char b[24], *p = b;
	if (min != s->clock_min) {
		static const char mon[] = "JANFEBMARAPRMAYJUNJULAUGSEPOCTNOVDEC";
		int z = min / 1440 + 719468, era = z / 146097, doe = z - era * 146097;
		int yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365, doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
		int mp = (5 * doy + 2) / 153, day = doy - (153 * mp + 2) / 5 + 1, m = mp < 10 ? mp + 2 : mp - 10;
		s->clock_min = min;
		p = num(p, min / 60 % 24, 2), *p++ = ':', p = num(p, min % 60, 2), *p = 0;
		say(s, 0, b, 0);
		p = b;
		for (int i = 0; i < 3; i++) *p++ = mon[m * 3 + i];
		*p++ = ' ', p = num(p, day, 1), *p++ = ' ';
		p = num(p, min / 60 % 24, 2), *p++ = ':', p = num(p, min % 60, 2), *p = 0;
		say(s, 2, b, 1);
	}
	if (battery != s->shown_pct && battery >= 0) {
		p = num(b, battery, 1), *p++ = '%', *p = 0;
		say(s, 1, b, 0);
		s->shown_pct = battery;
	}
	s->battery = battery;
	s->charging = charging;
}

/* ---- input ---- */
static void name_row(struct scene *s, int title)
{
	s->title = title;
	s->title_at = 0;
	s->title_pending = 1;
}
static const int rack_title[SHELVES] = { P_T_GAME_BOY_ADVANCE, P_T_GAME_BOY_COLOR, P_T_GAME_BOY, P_T_FAVORITES };
static void fav_fill(struct scene *s)
{
	struct shelf *f = &s->shelf[SHELF_FAV];
	int keep = f->n ? f->cart[f->index] : -1;
	f->n = f->index = 0;
	for (int i = 0; i < s->ncarts; i++)
		if (s->hearted[i]) {
			if (i == keep)
				f->index = f->n;
			f->cart[f->n++] = (uint16_t)i;
		}
	f->scroll = f->ride = (float)f->index;
	f->vel = 0;
}
static void turn_shelf(struct scene *s, int by)
{
	for (int i = 1; i <= SHELVES; i++) {
		int to = wrap(s->at + by * i, SHELVES);
		if (to != s->at && !shelf_empty(s, to)) {
			s->at = to;
			s->hold_key = -1;
			name_row(s, rack_title[to]);
			return;
		}
	}
}
static int initial(const struct scene *s, int i) { const struct shelf *f = &s->shelf[s->at]; return s->carts[f->cart[wrap(i, f->n)]].initial; }
static int letter_start(const struct scene *s, int i)
{
	int n = s->shelf[s->at].n, l = initial(s, i);
	for (int k = 0; k < n && initial(s, i - 1) == l; k++) i--;
	return wrap(i, n);
}
static void jump(struct scene *s, int dir)
{
	struct shelf *f = cur(s);
	int here, to = f->index, ahead, k, l;
	if (f->n < 2)
		return;
	here = initial(s, to);
	for (k = 1; k < f->n && initial(s, to + k) == here; k++) {}
	if (k == f->n)
		return;
	if (dir > 0) {
		to = wrap(to + k, f->n);
	} else {
		int st = letter_start(s, to);
		to = st == to ? letter_start(s, wrap(st - 1, f->n)) : st;
	}
	ahead = wrap(to - f->index, f->n);
	f->index = to;
	f->ride += (float)(dir > 0 ? ahead : ahead - f->n);
	{
		float t = target_of(f), d = t - f->scroll;
		f->scroll = t - (d < -1 ? -1 : d > 1 ? 1 : d);
	}
	l = initial(s, to);
	name_row(s, l == '#' ? P_T_CH23 : P_T_CH41 + l - 'A');
}
static void hold(struct scene *s, int key) { s->hold_key = key, s->hold_due = s->now + 400, s->hold_fired = 0; }
static void close_pick(struct scene *s)
{
	if (!s->pick_close)
		s->pick_close_from = openness(s), s->pick_close = s->now ? s->now : 1;
}
static void pick_press(struct scene *s, int to)
{
	if (s->pick_close)
		return;
	if (s->pick_hopping && s->now - s->hop_at < 180) {
		if (to == s->pick_seat)
			return;
		/* turn round in mid-air */
		s->hop_at = s->now - (180 - (s->now - s->hop_at));
		s->pick_from = s->pick_seat, s->pick_seat = to;
		return;
	}
	if (to == s->pick_seat) {
		s->pick_refused = s->now;
		return;
	}
	s->pick_from = s->pick_seat, s->pick_seat = to, s->pick_hopping = 1, s->hop_at = s->now, s->pick_refused = 0;
}
static void insert(struct scene *s)
{
	if (selected(s) < 0)
		return;
	s->cart = selected(s);
	s->phase = PH_INSERT;
	s->t = 0, s->blank = 0, s->core_ready = 0;
	s->refused = 0, s->a_down = 0, s->hold_key = -1;
	s->launch = 1;
}
/* A game is over, or its start failed: the cartridge comes back out. */
static void scene_eject(struct scene *s, int failed)
{
	float seat = seat_of(s);
	s->refused_from = -1;
	s->t = 0;
	if (failed)
		s->t = s->refused_from = (1 - seat) * 0.45f;
	s->phase = PH_EJECT;
}

static void menu_key(struct scene *s, int k)
{
	const struct item *it = &pages[s->page].r[s->row];
	int n = pages[s->page].n;
	switch (k) {
	case K_UP: case K_DOWN:
		s->row = wrap(s->row + (k == K_DOWN ? 1 : -1), n);
		if (s->hold_key != k)
			hold(s, k);
		break;
	case K_LEFT: case K_RIGHT: {
		int by = k == K_RIGHT ? 1 : -1;
		if (it->value == -4) s->tint = (uint8_t)wrap(s->tint + by, 4), s->save = 1;
		if (it->value == -5) s->mode_all ^= 1, s->save = 1;
		if (it->value == -6) s->recents_show ^= 1, s->save = 1;
		break;
	}
	case K_A:
		if (it->child >= 0)
			s->page = it->child, s->row = 0;
		else if (it->child == -2)
			s->phase = PH_ABOUT;
		break;
	case K_B: case K_MENU:
		if (pages[s->page].parent < 0) {
			s->phase = PH_SHELF;
		} else {
			s->row = pages[s->page].parent_row;
			s->page = pages[s->page].parent;
		}
		break;
	}
}
static void shelf_key(struct scene *s, int k)
{
	struct shelf *f = cur(s);
	int c = selected(s);
	if (s->pick) {
		if (k == K_LEFT) pick_press(s, 0);
		if (k == K_RIGHT) pick_press(s, 1);
		if (k == K_A && !s->pick_close) s->seat[c] = (uint8_t)s->pick_seat, s->save = 1;
		if (k == K_A || k == K_B) close_pick(s);
		return;
	}
	switch (k) {
	case K_LEFT: case K_RIGHT:
		shelf_step(f, k == K_RIGHT ? 1 : -1);
		hold(s, k);
		break;
	case K_UP: case K_DOWN:
		jump(s, k == K_DOWN ? 1 : -1);
		if (s->hold_key != k)
			hold(s, k);
		break;
	case K_L1: turn_shelf(s, -1); break;
	case K_R1: turn_shelf(s, 1); break;
	case K_Y:
		if (c < 0) break;
		s->hearted[c] ^= 1;
		if (s->at != SHELF_FAV) {
			fav_fill(s);
		} else {
			fav_fill(s);
			if (shelf_empty(s, SHELF_FAV)) turn_shelf(s, 1);
		}
		s->save = 1;
		break;
	case K_START:
		if (c < 0) break;
		s->pick = 1, s->pick_seat = s->seat[c], s->pick_hopping = 0, s->pick_refused = 0;
		s->pick_start = s->now, s->pick_close = 0, s->hold_key = -1, s->a_down = 0;
		break;
	case K_MENU:
		s->phase = PH_MENU, s->page = PG_MAIN, s->row = 0;
		break;
	case K_A:
		/* The original waits for the release, to tell a tap from a hold; here the press counts. */
		if (s->compat) s->a_down = 1;
		else insert(s);
		break;
	}
}
static void scene_key(struct scene *s, int k, int down)
{
	if (!down) {
		if (s->hold_key == k)
			s->hold_key = -1;
		if (k == K_A && s->a_down && s->phase == PH_SHELF && !s->pick)
			insert(s);
		return;
	}
	switch (s->phase) {
	case PH_SHELF: shelf_key(s, k); break;
	case PH_MENU: menu_key(s, k); break;
	case PH_ABOUT:
		if (k == K_B || k == K_MENU) s->phase = PH_MENU;
		break;
	case PH_EJECT:
		/* the cartridge need not land first: any press acts at once */
		if (!s->compat) {
			s->phase = PH_SHELF, s->screen = 0;
			shelf_key(s, k);
		}
		break;
	case PH_INSERT:
		if (k == K_B && !s->compat && s->t < 0.45f) {
			s->launch = -1;
			scene_eject(s, 1);
			s->refused_from = -1;
		}
		break;
	}
}

/* Moves everything on to `now`; dt is the step in seconds. */
static void scene_step(struct scene *s, uint64_t now, float dt)
{
	static const uint8_t gaps[4] = { 110, 85, 65, 50 };
	s->now = now;
	if (s->title_pending)
		s->title_pending = 0, s->title_at = now ? now : 1;
	if (s->pick && s->pick_close && openness(s) <= 0)
		s->pick = 0;
	if (s->hold_key >= 0 && now >= s->hold_due) {
		int k = s->hold_key, gap = gaps[imin(s->hold_fired, 3)];
		if (s->phase == PH_SHELF && !s->pick && (k == K_LEFT || k == K_RIGHT))
			shelf_step(cur(s), k == K_RIGHT ? 1 : -1);
		else if (s->phase == PH_SHELF && !s->pick)
			jump(s, k == K_DOWN ? 1 : -1);
		else if (s->phase == PH_MENU && (k == K_UP || k == K_DOWN))
			menu_key(s, k);
		s->hold_due = now + gap;
		s->hold_fired++;
	}
	if (s->phase == PH_SHELF && cur(s)->n)
		shelf_move(cur(s), dt);
	if (s->phase == PH_INSERT) {
		s->t += dt;
	} else if (s->phase == PH_EJECT) {
		if (s->screen <= 0)
			s->t += dt;
		if (s->t >= 0.45f)
			s->phase = PH_SHELF, s->refused_from = -1;
	}
	{
		int lit = s->phase == PH_INSERT && s->t >= 0.73f;
		s->screen = clamp01(s->screen + (lit ? dt / 0.22f : -dt / 0.16f));
		s->blank = lit ? s->blank + dt : 0;
	}
}

/* Whether the next frame can differ without input; if not the program sleeps. */
/* A name stands still between fading in and out: how long until it moves again, in ms. */
static int scene_hold(const struct scene *s)
{
	uint64_t t = s->now - s->title_at;
	return s->title_at && t >= 200 && t < 1400 ? (int)(1400 - t) : 0;
}
static int scene_moving(const struct scene *s)
{
	const struct shelf *f = &s->shelf[s->at];
	if (s->phase == PH_INSERT || s->phase == PH_EJECT || s->hold_key >= 0 || s->title_pending || s->screen > 0)
		return 1;
	if (s->phase != PH_SHELF)
		return 0;
	if (s->pick)
		return s->pick_close || openness(s) < 1 || (s->pick_hopping && s->now - s->hop_at < 200) || shake_of(s->pick_refused, s->now) != 0;
	return __builtin_fabsf(f->scroll - target_of(f)) > 0.0005f || __builtin_fabsf(f->vel) > 0.005f ||
	       (s->title_at && !scene_hold(s) && s->now - s->title_at < 2200) || shake_of(s->refused, s->now) != 0;
}

/* ---- set-up ---- */
static int pack_open(struct scene *s, const uint8_t *p, size_t size)
{
	const uint32_t *h = (const uint32_t *)p;
	if (size < 16 + 16 * P_COUNT || h[0] != 0x31554c53 || h[1] != P_COUNT)
		return -1;
	for (int i = 0; i < P_COUNT; i++) {
		const uint32_t *e = h + 4 + 4 * i;
		if (e[0] == 0xffffffff)
			continue;	/* not in this piece */
		s->ui[i] = (struct tex){ .px = p + 16 + 16 * P_COUNT + e[0], .w = (uint16_t)e[1], .h = (uint16_t)(e[1] >> 16),
			.fmt = (uint8_t)e[2], .bear = (int16_t)e[3], .adv = (uint16_t)(e[3] >> 16) };
	}
	return 0;
}
static void scene_carts(struct scene *s, const struct cart_rec *c, int n)
{
	static const uint8_t to[3] = { SHELF_GBA, SHELF_GBC, SHELF_GB };
	s->carts = c;
	s->ncarts = imin(n, MAX_CARTS);
	for (int i = 0; i < s->ncarts; i++) {
		struct shelf *f = &s->shelf[to[c[i].platform]];
		f->cart[f->n++] = (uint16_t)i;
	}
	s->at = 0;
	for (int i = 0; i < SHELVES && shelf_empty(s, s->at); i++)
		s->at = i;
	fav_fill(s);
}
static void scene_init(struct scene *s)
{
	s->hold_key = -1;
	s->refused_from = -1;
	s->mode_all = 1;
	s->battery = s->shown_pct = -1;
	s->clock_min = -1;
	s->title = -1;
}
#endif
