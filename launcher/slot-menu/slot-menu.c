/* SPDX-License-Identifier: GPL-3.0-or-later
 * The cartridge shelf as a birdOS menu. An experiment, not part of any build.
 *
 * Freestanding AArch64 Linux: no libc, graphics chip, allocation or thread. It keeps the menu's
 * contract (docs/FRONTENDS.md): first frame, then the ready marker, and the card only later.
 *
 * Drawing follows the beam. A moving picture is drawn into the panel's own buffer right after the
 * vertical blank and every row is finished before the panel reads it, so there is one buffer, no
 * tearing and no frame of delay. Nothing runs while the picture stands still.
 *
 * Cartridge pictures come from one file on the card through the page cache. A picture that is not
 * in memory yet is asked for and shown as its label's colour; no frame ever waits for the card.
 */
#ifdef SLOT_PACE
static void row_done(int y);
#define SLOT_ROW_DONE(y) row_done(y)
#endif
#include <stdint.h>
static void wake_helpers(uint32_t *word);
static void sleep_on(uint32_t *word, uint32_t value);
#define SLOT_WAKE(word) wake_helpers(word)
#define SLOT_SLEEP(word, value) sleep_on(word, value)
#include "slot-scene.h"

typedef uint64_t u64;
typedef int64_t s64;

#ifndef SLOT_ROOT
#define SLOT_ROOT ""
#endif
#ifdef SLOT_EARLY
#define SYSROOT "/sysroot"
#else
#define SYSROOT ""
#endif
#define PACK_FIRST SLOT_ROOT "/opt/bird/slot-first.pack"
#define CARTS_FIRST SLOT_ROOT "/opt/bird/slot-carts.pack"
/* from the state directory, which stays reachable */
#define PACK_CARD "../themes/slot-ui.pack"
#define CARTS_CARD "../themes/slot-carts.pack"
#define STATE_DIR SLOT_ROOT SYSROOT "/storage/bird-data/Bird/state"
#define STATE "slot-menu.bin"
#define BATTERY SLOT_ROOT "/sys/class/power_supply/battery"
#ifndef INPUT_NODE
#define INPUT_NODE "/dev/input/event4"
#endif

enum { O_RDWR = 2, O_WRONLY = 1, O_CREAT = 0100, O_TRUNC = 01000, O_NONBLOCK = 04000, O_CLOEXEC = 02000000 };
enum { POLLIN = 1, EAGAIN = 11 };
struct ts { s64 s, ns; };
struct pfd { int fd; short ev, re; };
struct key_event { s64 s, us; uint16_t type, code; int32_t value; };

static long sc(long n, long a, long b, long c, long d, long e, long f)
{
	register long x0 __asm__("x0") = a, x1 __asm__("x1") = b, x2 __asm__("x2") = c;
	register long x3 __asm__("x3") = d, x4 __asm__("x4") = e, x5 __asm__("x5") = f, x8 __asm__("x8") = n;
	__asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8) : "memory", "cc");
	return x0;
}
void *memcpy(void *restrict d, const void *restrict s, size_t n)
{
	uint8_t *o = d;
	const uint8_t *i = s;
	for (; n >= 64; n -= 64, o += 64, i += 64)
		vst1q_u8_x4(o, vld1q_u8_x4(i));
	for (; n >= 16; n -= 16, o += 16, i += 16)
		vst1q_u8(o, vld1q_u8(i));
	while (n--) { *o++ = *i++; __asm__ volatile(""); }
	return d;
}
void *memset(void *d, int c, size_t n)
{
	uint8_t *o = d;
	uint8x16_t v = vdupq_n_u8((uint8_t)c);
	for (; n >= 16; n -= 16, o += 16)
		vst1q_u8(o, v);
	while (n--) { *o++ = (uint8_t)c; __asm__ volatile(""); }
	return d;
}
static int opn(const char *p, int fl) { return (int)sc(56, -100, (long)p, fl | O_CLOEXEC, 0600, 0, 0); }
static int opn_at(int dir, const char *p, int fl) { return (int)sc(56, dir, (long)p, fl | O_CLOEXEC, 0600, 0, 0); }
static void cls(int fd) { sc(57, fd, 0, 0, 0, 0, 0); }
static long rd(int fd, void *b, size_t n) { return sc(63, fd, (long)b, (long)n, 0, 0, 0); }
static long wr(int fd, const void *b, size_t n) { return sc(64, fd, (long)b, (long)n, 0, 0, 0); }
static long ioctl(int fd, unsigned long r, void *a) { return sc(29, fd, (long)r, (long)a, 0, 0, 0); }
static size_t len(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
static u64 clock_us(int id)
{
	struct ts t = { 0, 0 };
	sc(113, id, (long)&t, 0, 0, 0, 0);
	return (u64)t.s * 1000000 + (u64)t.ns / 1000;
}
#define MONO 1
#define BOOT 7
#define REAL 0

/* ---- log lines bird-bench.py reads ---- */
static char out_buf[1024];
static size_t out_n;
static void say_s(const char *s) { while (*s && out_n < sizeof out_buf) out_buf[out_n++] = *s++; }
static void say_u(u64 v)
{
	char t[21];
	int n = 0;
	do t[n++] = (char)('0' + v % 10); while (v /= 10);
	while (n && out_n < sizeof out_buf) out_buf[out_n++] = t[--n];
}
static void flush_log(void) { if (out_n) wr(1, out_buf, out_n); out_n = 0; }

static struct scene S;
static struct raster R;
static uint8_t *fb;
static int fb_fd = -1, in_fd = -1;
static size_t stride = SW * 4;
/* The early menu lives on after the root moves away under it, so what it still needs later is
 * reached through directories opened while their paths were good. */
static int run_dir = -1, state_dir = -1, battery_dir = -1;

static int there(const char *p)
{
	return sc(48, run_dir, (long)p, 0, 0, 0, 0) == 0;
}
static int create(const char *p, const char *text)
{
	int fd = opn_at(run_dir, p, O_WRONLY | O_CREAT | O_TRUNC);
	long n = 0;
	if (fd < 0)
		return -1;
	if (*text)
		n = wr(fd, text, len(text));
	cls(fd);
	return n < 0 ? -1 : 0;
}
static const uint8_t *map_file(int dir, const char *p, size_t *size, int *keep)
{
	int fd = opn_at(dir, p, 0);
	s64 n;
	long a;
	if (fd < 0)
		return 0;
	n = sc(62, fd, 0, 2, 0, 0, 0);
	a = n > 0 ? sc(222, 0, n, 1, 1, fd, 0) : -1;
	if (keep) *keep = fd;
	else cls(fd);
	if ((unsigned long)a >= -4095UL)
		return 0;
	*size = (size_t)n;
	return (const uint8_t *)a;
}

/* ---- cartridge pictures ---- */
struct cart_file { const uint8_t *p; size_t size; int fd; };
static struct cart_file rest;			/* names, chips, settings */
static struct cart_file from_card;		/* everything */
static struct cart_file from_boot;		/* only the first view */
static struct tex face_tex[MAX_CARTS][3];
static uint8_t face_state[MAX_CARTS][3];	/* 0 unknown, 1 asked for, 2 in memory */
static int faces_wanted, packs_wanted;

static int resident(const uint8_t *p, size_t n)
{
	static uint8_t v[256];
	size_t pages = (n + 4095) / 4096;
	if (sc(232, (long)p, (long)n, (long)v, 0, 0, 0) < 0)
		return 1;
	for (size_t i = 0; i < pages; i++)
		if (!(v[i] & 1))
			return 0;
	return 1;
}
static int face_ask(int c, int kind)
{
	const struct cart_rec *r = &S.carts[c];
	const struct cart_file *f = &from_boot;
	uint32_t at = kind == WANT_FACE ? r->face : kind == WANT_LID ? r->lid : r->guts;
	uint16_t w = r->shell ? 312 : 360, h = r->shell ? 337 : 212;
	size_t n = (size_t)w * h * 4;
	if (face_state[c][kind] == 2)
		return 1;
	if (from_boot.p) {
		const struct cart_rec *b = (const struct cart_rec *)(from_boot.p + 16) + c;
		at = kind == WANT_FACE ? b->face : 0;
	}
	if (!from_boot.p || !at) {
		f = &from_card;
		at = kind == WANT_FACE ? r->face : kind == WANT_LID ? r->lid : r->guts;
	}
	if (!f->p || !at || at + n > f->size)
		return 0;
	if (f == &from_card) {
		if (!face_state[c][kind]) {
			sc(223, f->fd, (long)at, (long)n, 3, 0, 0);	/* start reading, don't wait */
			face_state[c][kind] = 1;
		}
		if (!resident(f->p + at, n))
			return 0;
	}
	face_tex[c][kind] = (struct tex){ .px = f->p + at, .w = w, .h = h };
	cart_core(r, kind, &face_tex[c][kind]);
	face_state[c][kind] = 2;
	return 1;
}
static const struct tex *face_get(void *ctx, int c, int kind)
{
	(void)ctx;
	if (face_ask(c, kind))
		return &face_tex[c][kind];
	/* keep looking only for a picture the card is really bringing */
	if (face_state[c][kind] == 1)
		faces_wanted = 1;
	packs_wanted = 1;
	return 0;
}
/* Read ahead what a next press could show, nearest first and one picture at a time.
 * Until the applications are up the card is theirs: then only the next two on each side, and only
 * once somebody uses the menu. Returns 1 while a picture is on its way. */
static int apps_ready, pressed;
static int look_ahead(void)
{
	const struct shelf *f = &S.shelf[S.at];
	static size_t rest_at;
	static int asked;
	int want[64][2], n = 0, busy = 0;
	if (apps_ready && rest_at < rest.size) {
		/* first everything small, so no name or chip is ever read while a picture is due */
		size_t piece = rest.size - rest_at < 262144 ? rest.size - rest_at : 262144;
		if (!asked) sc(30, 1, 0, 3 << 13, 0, 0, 0), sc(223, rest.fd, (long)rest_at, (long)piece, 3, 0, 0), sc(30, 1, 0, 0, 0, 0, 0), asked = 1;
		if (resident(rest.p + rest_at, piece)) rest_at += piece, asked = 0;
		return 1;
	}
	if (!from_card.p || !f->n || (!apps_ready && !pressed))
		return 0;
	for (int d = 1; d <= (apps_ready ? 6 : 2); d++)
		for (int side = -1; side <= 1; side += 2)
			want[n][0] = cart_at(f, d * side), want[n++][1] = WANT_FACE;
	if (apps_ready) {
		want[n][0] = selected(&S), want[n++][1] = WANT_GUTS;
		want[n][0] = selected(&S), want[n++][1] = WANT_LID;
		for (int i = 0; i < SHELVES; i++)
			for (int d = -1; d <= 1; d++)
				want[n][0] = cart_at(&S.shelf[i], d), want[n++][1] = WANT_FACE;
	}
	sc(30, 1, 0, 3 << 13, 0, 0, 0);		/* ioprio: idle, anyone else goes first */
	for (int i = 0; i < n && !busy; i++)
		if (want[i][0] >= 0 && !face_ask(want[i][0], want[i][1]))
			busy = face_state[want[i][0]][want[i][1]] == 1;
	sc(30, 1, 0, 0, 0, 0, 0);
	return busy;
}

/* ---- helpers ---- */
/* Two more cores for pictures that change a lot. They sleep in the kernel in between. */
static uint8_t stacks[HANDS - 1][16384] __attribute__((aligned(16)));
static void wake_helpers(uint32_t *word) { sc(98, (long)word, 129, HANDS - 1, 0, 0, 0); }
static void sleep_on(uint32_t *word, uint32_t value) { sc(98, (long)word, 128, (long)value, 0, 0, 0); }
__attribute__((noreturn, used)) static void helper(long hand)
{
	uint32_t seen = 0;
	for (;;) {
		uint32_t now = __atomic_load_n(&R.picture, __ATOMIC_ACQUIRE);
		if (now == seen) {
			sleep_on(&R.picture, seen);
			continue;
		}
		seen = now;
		draw_rows(&R, &R.w[hand], now);
	}
}
static void start_helpers(void)
{
	for (long h = 1; h < HANDS; h++) {
		register long x8 __asm__("x8") = 220, x0 __asm__("x0") = 0x50f00;	/* one process, one set of files */
		register long x1 __asm__("x1") = (long)(stacks[h - 1] + sizeof stacks[0]);
		register long x2 __asm__("x2") = 0, x3 __asm__("x3") = 0, x4 __asm__("x4") = 0, x9 __asm__("x9") = h;
		__asm__ volatile("svc 0\n\tcbnz x0, 1f\n\tmov x29, xzr\n\tmov x0, x9\n\tb helper\n1:"
				 : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8), "r"(x9) : "memory", "cc");
		R.helpers += x0 > 0;
	}
}

/* ---- display ---- */
static void show(void)
{
	scene_draw(&S);
#ifdef SLOT_COPY
	/* For emulators whose framebuffer is watched page by page: helpers would wait for the watcher. */
	static uint8_t own[SW * SH * 4] __attribute__((aligned(64)));
	raster_frame(&R, &S.list, 0, own, SW * 4);
	for (int y = 0; y < SH; y++)
		if (R.x0[y] < R.x1[y])
			memcpy(fb + (size_t)y * stride + R.x0[y] * 4, own + y * SW * 4 + R.x0[y] * 4, (size_t)(R.x1[y] - R.x0[y]) * 4);
#else
	raster_frame(&R, &S.list, 0, fb, stride);
#endif
	__asm__ volatile("dsb st" ::: "memory");
}
static u64 blank_us;	/* when the last vertical blank was seen */
static u64 wait_blank(void)
{
	uint32_t crtc = 0;
	u64 before = clock_us(MONO), now;
	long r = ioctl(fb_fd, 0x40044620, &crtc);	/* FBIO_WAITFORVSYNC */
	now = clock_us(MONO);
	if (r < 0 && now - before < 2000) {
		/* no vertical blank here: keep the pace by the clock */
		u64 next = blank_us + 16667;
		if (next > now && next - now < 20000) {
			struct ts t = { 0, (s64)(next - now) * 1000 };
			sc(101, (long)&t, 0, 0, 0, 0, 0);
		}
		now = clock_us(MONO);
	}
	return blank_us = now;
}

#ifdef SLOT_PACE
/* Measuring build: one line per movement in /run/bird/slot-pace. "behind" is how far the worst row
 * was after the beam's own pace of 32 us a row; under the time from the blank to the first visible
 * row nothing can tear. "answer" is from the button's event to its picture being drawn. */
static struct { u64 begin, n, missed, sum, worst, gap, last, press, presses, answer, slowest; s64 behind; } pace;
static u64 ticks_us(void)
{
	u64 t, f;
	__asm__ volatile("isb; mrs %0, cntvct_el0; mrs %1, cntfrq_el0" : "=r"(t), "=r"(f));
	return t * 1000 / (f / 1000);
}
static void row_done(int y)
{
	s64 late = (s64)(ticks_us() - pace.begin) - y * 32;
	if (late > pace.behind) pace.behind = late;
}
static void pace_frame(u64 blank)
{
	u64 took = ticks_us() - pace.begin;
	if (pace.last) {
		u64 gap = blank - pace.last;
		if (gap > pace.gap) pace.gap = gap;
		if (gap > 25000) pace.missed += (gap + 8333) / 16667 - 1;
	}
	pace.last = blank, pace.n++, pace.sum += took;
	if (took > pace.worst) pace.worst = took;
	if (pace.press) {
		u64 a = clock_us(REAL) - pace.press;
		pace.presses++, pace.answer += a, pace.press = 0;
		if (a > pace.slowest) pace.slowest = a;
	}
}
static void pace_say(void)
{
	int fd;
	if (!pace.n)
		return;
	say_s("frames="), say_u(pace.n), say_s(" missed="), say_u(pace.missed), say_s(" longest_gap_us="), say_u(pace.gap);
	say_s(" draw_mean_us="), say_u(pace.sum / pace.n), say_s(" draw_worst_us="), say_u(pace.worst);
	say_s(" behind_us="), say_u(pace.behind > 0 ? (u64)pace.behind : 0), say_s(" presses="), say_u(pace.presses);
	say_s(" answer_mean_us="), say_u(pace.presses ? pace.answer / pace.presses : 0), say_s(" answer_worst_us="), say_u(pace.slowest);
	say_s("\n");
	fd = opn_at(run_dir, "slot-pace", O_WRONLY | O_CREAT | 02000);
	if (fd >= 0) wr(fd, out_buf, out_n), cls(fd);
	out_n = 0;
	__builtin_memset(&pace, 0, sizeof pace);
}
#endif

/* ---- card and state ---- */
struct saved { uint32_t magic, count, at, index[SHELVES]; uint8_t tint, recents, all, pad; uint8_t hearted[MAX_CARTS / 8], seat[MAX_CARTS / 8]; };
static int place_sum(void)
{
	int v = S.at;
	for (int i = 0; i < SHELVES; i++) v = v * 1021 + S.shelf[i].index;
	return v;
}
static int saved_place;
static void save_state(void)
{
	struct saved v = { .magic = 0x31534c53 };
	int fd = opn_at(state_dir, STATE, O_WRONLY | O_CREAT);
	if (fd < 0)
		return;
	saved_place = place_sum();
	v.count = (uint32_t)S.ncarts, v.at = (uint32_t)S.at, v.tint = S.tint, v.recents = S.recents_show, v.all = S.mode_all;
	for (int i = 0; i < SHELVES; i++) v.index[i] = (uint32_t)S.shelf[i].index;
	for (int i = 0; i < S.ncarts; i++) {
		if (S.hearted[i]) v.hearted[i / 8] |= (uint8_t)(1 << i % 8);
		if (S.seat[i]) v.seat[i / 8] |= (uint8_t)(1 << i % 8);
	}
	wr(fd, &v, sizeof v);
	cls(fd);
}
static void load_state(void)
{
	struct saved v;
	int fd = opn_at(state_dir, STATE, 0);
	long n;
	if (fd < 0)
		return;
	n = rd(fd, &v, sizeof v);
	cls(fd);
	if (n != sizeof v || v.magic != 0x31534c53 || v.count != (uint32_t)S.ncarts)
		return;
	for (int i = 0; i < S.ncarts; i++) {
		S.hearted[i] = v.hearted[i / 8] >> i % 8 & 1;
		S.seat[i] = v.seat[i / 8] >> i % 8 & 1;
	}
	fav_fill(&S);
	S.tint = v.tint & 3, S.recents_show = v.recents & 1, S.mode_all = v.all & 1;
#ifndef SLOT_EARLY
	/* Only after a game: at power-on the shelf stays where its first pictures are, because fetching
	 * others now would take the card from the applications. */
	for (int i = 0; i < SHELVES; i++) {
		struct shelf *f = &S.shelf[i];
		if (!f->index && v.index[i] < (uint32_t)f->n)
			f->index = (int)v.index[i], f->scroll = f->ride = (float)f->index;
	}
	if (v.at < SHELVES && !shelf_empty(&S, (int)v.at) && S.at == 0 && S.phase == PH_SHELF && !S.pick)
		S.at = (int)v.at;
#endif
	saved_place = place_sum();
}
/* The rest of the pictures. Opened when one is needed or when the applications are up. */
static void open_packs(void)
{
	size_t n;
	const uint8_t *p = map_file(state_dir, PACK_CARD, &n, &rest.fd);
	if (p) {
		rest.p = p, rest.size = n;
		/* The first pictures stay where they are, the rest join them. */
		static struct tex had[P_COUNT];
		memcpy(had, S.ui, sizeof had);
		if (!pack_open(&S, p, n))
			for (int i = 0; i < P_COUNT; i++)
				if (had[i].px) S.ui[i] = had[i];
	}
	p = map_file(state_dir, CARTS_CARD, &n, &from_card.fd);
	if (p && *(const uint32_t *)p == 0x31434c53) {
		from_card.p = p, from_card.size = n;
		sc(223, from_card.fd, 0, 0, 1, 0, 0);	/* no read-ahead beyond what is asked */
		if (!S.carts) {
			scene_carts(&S, (const struct cart_rec *)(p + 16), *(const int *)(p + 4));
			for (int i = 0; i < S.ncarts; i++) S.seat[i] = S.carts[i].seat;
		} else if (*(const int *)(p + 4) == S.ncarts) {
			S.carts = (const struct cart_rec *)(p + 16);
		}
	}
}

static int read_small(int dir, const char *p, char *b, size_t n)
{
	int fd = opn_at(dir, p, 0);
	long r;
	if (fd < 0)
		return -1;
	r = rd(fd, b, n - 1);
	cls(fd);
	b[r > 0 ? r : 0] = 0;
	return r > 0 ? 0 : -1;
}
static void read_status(void)
{
	char b[32];
	int pct = -1, charging = 0;
	if (battery_dir < 0)	/* its driver may load after the first picture */
		battery_dir = opn(BATTERY, 0);
	if (!read_small(battery_dir, "capacity", b, sizeof b)) {
		pct = 0;
		for (char *p = b; *p >= '0' && *p <= '9'; p++) pct = pct * 10 + *p - '0';
	}
	if (!read_small(battery_dir, "status", b, sizeof b))
		charging = b[0] == 'C';
	scene_status(&S, (s64)(clock_us(REAL) / 1000000), pct > 100 ? 100 : pct, charging);
}

static int key_of(int code)
{
	switch (code) {
	case 544: return K_UP; case 545: return K_DOWN; case 546: return K_LEFT; case 547: return K_RIGHT;
	case 304: return K_B; case 305: return K_A; case 307: return K_X; case 308: return K_Y;
	case 310: return K_L1; case 311: return K_R1; case 312: return K_L2; case 313: return K_R2;
	case 314: return K_SELECT; case 315: return K_START; case 316: return K_MENU;
	}
	return -1;
}
/* Returns 1 if anything was pressed or released. */
static int read_keys(void)
{
	static struct key_event e[32];
	int any = 0;
	long n;
	while ((n = rd(in_fd, e, sizeof e)) > 0)
		for (long i = 0; i < n / (long)sizeof *e; i++) {
			int k = e[i].type == 1 ? key_of(e[i].code) : -1;
			if (k < 0 || e[i].value == 2)
				continue;
#ifdef SLOT_PACE
			if (e[i].value && !pace.press) pace.press = (u64)e[i].s * 1000000 + (u64)e[i].us;
#endif
			scene_key(&S, k, e[i].value);
			pressed = packs_wanted = 1;
			any = 1;
		}
	return any;
}

static u64 clock_ms_scene, last_us;
static void step_to(u64 us)
{
	u64 ms = us / 1000;
	float dt = (float)(us - last_us) / 1e6f;
	/* after standing still the first step is one refresh long */
	if (dt > 0.034f || !last_us) dt = 0.0167f;
	last_us = us;
	clock_ms_scene = ms;
	scene_step(&S, ms, dt);
}

static void launch(void)
{
	/* The game starts loading now. A child finishes the picture of the cartridge going in. */
	const struct cart_rec *c = &S.carts[S.cart];
	static const char *const dir[3] = { "gba", "gbc", "gb" };
	int fd;
	S.launch = 0;
	fd = opn_at(run_dir, "bird-launch-request", O_WRONLY | O_CREAT | O_TRUNC);
	if (fd < 0) {
		scene_eject(&S, 1);
		return;
	}
	out_n = 0;
	say_s("0\n"), say_s(c->platform ? "gambatte_libretro.so" : "mgba_libretro.so"), say_s("\n"), say_s(c->stem);
	say_s("\n/storage/roms/"), say_s(dir[c->platform]), say_s("/"), say_s(c->stem), say_s("."), say_s(dir[c->platform]), say_s("\n");
	wr(fd, out_buf, out_n);
	out_n = 0;
	cls(fd);
	save_state();
#ifdef SLOT_EARLY
	create("bird-launch-action.tmp", "10\n");
	sc(38, run_dir, (long)"bird-launch-action.tmp", run_dir, (long)"bird-launch-action", 0, 0);
#endif
#ifndef SLOT_NO_EXIT
	if (sc(220, 17, 0, 0, 0, 0, 0) > 0)
		sc(94, 10, 0, 0, 0, 0, 0);
	/* the child: display only, and alone, because helpers do not follow a fork */
	R.helpers = 0;
	cls(in_fd);
	while (S.phase == PH_INSERT && S.screen < 1) {
		step_to(wait_blank());
		show();
	}
	sc(94, 0, 0, 0, 0, 0, 0);
#endif
}

static int application(void)
{
	struct { uint32_t v[40]; } var;
#ifdef SLOT_EARLY
	size_t n;
	const uint8_t *p;
#endif
	int card_fd = -1, watch_fd, packs = 0, ahead = 0, waited;
	u64 start = clock_us(BOOT) / 1000, ready;

	scene_init(&S);
	S.face = face_get;
	run_dir = opn(SLOT_ROOT "/run/bird", 0);
#ifdef SLOT_EARLY
	p = map_file(-100, PACK_FIRST, &n, 0);
	if (!p || pack_open(&S, p, n))
		return 2;
	p = map_file(-100, CARTS_FIRST, &n, 0);
	if (p && *(const uint32_t *)p == 0x31434c53) {
		from_boot.p = p, from_boot.size = n;
		scene_carts(&S, (const struct cart_rec *)(p + 16), *(const int *)(p + 4));
		for (int i = 0; i < S.ncarts; i++) S.seat[i] = S.carts[i].seat;
	}
#else
	state_dir = opn(STATE_DIR, 0);
	open_packs();
	load_state();
	packs = 1;
	if (!S.ui[P_GROUND].px)
		return 2;
#endif
	for (waited = 0; (fb_fd = opn("/dev/fb0", O_RDWR)) < 0 && waited < 20000; waited++) {
		struct ts t = { 0, 1000000 };
		sc(101, (long)&t, 0, 0, 0, 0, 0);
	}
	if (fb_fd < 0 || ioctl(fb_fd, 0x4600, &var) < 0 || var.v[0] != SW || var.v[1] != SH || var.v[6] != 32)
		return 3;
	{
		struct { char id[16]; u64 at; uint32_t size, type, aux, visual; uint16_t step[3], pad; uint32_t line; uint8_t rest[64]; } fix;
		long a;
		if (ioctl(fb_fd, 0x4602, &fix) < 0)
			return 4;
		stride = fix.line;
		a = sc(222, 0, fix.size, 3, 1, fb_fd, 0);
		if ((unsigned long)a >= -4095UL)
			return 5;
		fb = (uint8_t *)a;
	}
#ifndef SLOT_EARLY
	{
		/* Coming back from a game: its cartridge slides out while every button already works. */
		char b[4];
		if (!read_small(run_dir, "slot-menu.return", b, sizeof b) && selected(&S) >= 0)
			S.cart = selected(&S), S.phase = PH_EJECT, S.t = 0;
	}
#endif
	read_status();
	start_helpers();
	show();
	for (waited = 0; (in_fd = opn(INPUT_NODE, O_NONBLOCK)) < 0 && waited < 20000; waited++) {
		struct ts t = { 0, 1000000 };
		sc(101, (long)&t, 0, 0, 0, 0, 0);
	}
	if (in_fd < 0)
		return 6;
	ready = clock_us(BOOT) / 1000;
	create("bird-first-frame-ready", "");
	say_s("direct launcher start boot_ms="), say_u(start);
	say_s("\ninput " INPUT_NODE " name=H700 Gamepad map=slot ready_boot_ms="), say_u(ready);
	say_s("\nfirst_frame_visible boot_ms="), say_u(ready), say_s(" input_ready=1 menu=slot\n");
	flush_log();
#ifdef SLOT_EARLY
	card_fd = opn_at(run_dir, "bird-storage-ready", O_RDWR | O_NONBLOCK);
#endif
	name_row(&S, rack_title[S.at]);

	watch_fd = (int)sc(26, 02004000, 0, 0, 0, 0, 0);		/* inotify: when are the applications up? */
	sc(27, watch_fd, (long)(SLOT_ROOT "/run/bird"), 0x180, 0, 0, 0);
	apps_ready = there("application-contract-ready");

	for (;;) {
		struct pfd q[3] = { { in_fd, POLLIN, 0 }, { card_fd, POLLIN, 0 }, { watch_fd, POLLIN, 0 } };
		if (!scene_moving(&S) && !faces_wanted && !(packs_wanted && !packs && state_dir >= 0)) {
			/* asleep until a button, the card, the applications, or the next minute */
			u64 ms = 60000 - clock_us(REAL) / 1000 % 60000 + 20;
			int hold = scene_hold(&S), why = 0, serial = (int)S.text_serial[0];
			struct ts t;
			long r;
			if (hold) hold -= (int)(clock_us(MONO) / 1000 - clock_ms_scene);
			if (scene_hold(&S) && hold < 1) hold = 1;
			if (hold && (u64)hold < ms) ms = (u64)hold, why = 1;
			if (ahead && ms > 15) ms = 15, why = 2;
			else if ((S.save || (pressed && saved_place != place_sum())) && state_dir >= 0 && ms > 100) ms = 100, why = 3;	/* writing may block, so not between pictures */
#ifdef SLOT_PACE
			if (!hold) pace_say();
			else pace.last = 0;
#endif
			t = (struct ts){ (s64)(ms / 1000), (s64)(ms % 1000) * 1000000 };
			r = sc(73, (long)q, 3, (long)&t, 0, 0, 0);
			if (r < 0)
				continue;
			if (r == 0 && why == 3) {
				S.save = 0, save_state();
				continue;
			}
			if (r == 0 && why == 2) {
				ahead = look_ahead();
				continue;
			}
			if (r == 0 && why == 0) {
				read_status();
				if (serial != (int)S.text_serial[0]) {
					wait_blank();
#ifdef SLOT_PACE
					pace.begin = ticks_us();
#endif
					show();
				}
				continue;
			}
			last_us = 0;
		} else if (card_fd >= 0) {
			/* moving: still answer the card at once, not at the next picture */
			s64 left = (s64)(blank_us + 13000) - (s64)clock_us(MONO);
			struct ts t = { 0, left > 0 && left < 13000 ? left * 1000 : 0 };
			sc(73, (long)(q + 1), 1, (long)&t, 0, 0, 0);
		}
		{
			static char b[1024] __attribute__((aligned(8)));
			if (card_fd >= 0 && rd(card_fd, b, sizeof b) > 0) {
				/* The start waits for this answer, so nothing else comes before it. */
				u64 at = clock_us(BOOT) / 1000;
				state_dir = opn(STATE_DIR, 0);
				if (battery_dir < 0) battery_dir = opn(BATTERY, 0);
				create("bird-storage-anchor-ready", "ready\n");
				cls(card_fd), card_fd = -1;
				say_s("storage_anchor_ready boot_ms="), say_u(at), say_s("\nstorage_ready boot_ms="), say_u(at), say_s("\n");
				flush_log();
				read_status();
				load_state();
			}
			if (watch_fd >= 0) {
				while (rd(watch_fd, b, sizeof b) > 0) apps_ready |= there("application-contract-ready");
				if (apps_ready) cls(watch_fd), watch_fd = -1;
			}
			if (!packs && state_dir >= 0 && (packs_wanted || apps_ready))
				open_packs(), packs = 1;
		}
		{
			/* Buttons are read right after the blank, so a press shows in the refresh that starts now. */
			u64 at = wait_blank();
#ifdef SLOT_PACE
			pace.begin = ticks_us();
#endif
			/* a press after a pause starts its movement and its hold now, not when the last picture was drawn */
			if (at / 1000 > S.now) S.now = at / 1000;
			read_keys();
			step_to(at);
			faces_wanted = 0;
			show();
#ifdef SLOT_PACE
			pace_frame(at);
#endif
			if (S.launch > 0)
				launch();
			ahead = packs && look_ahead();
		}
	}
}

__attribute__((noreturn, visibility("default"))) void _start(void)
{
	static const int priority = 1;
	sc(119, 0, 1, (long)&priority, 0, 0, 0);
	sc(94, application(), 0, 0, 0, 0, 0);
	__builtin_unreachable();
}
