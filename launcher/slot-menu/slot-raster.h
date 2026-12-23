/* SPDX-License-Identifier: GPL-3.0-or-later
 * Draws a list of pictures and rectangles with the processor alone.
 *
 * A frame is composed one row at a time in a small cached buffer and only the finished row is
 * copied out, so the display memory is never read and each of its pixels is written once.
 * Only what changed since the target buffer was last drawn is touched.
 * Pictures are premultiplied BGRA (0), opaque BGRX (1) or coverage for one ink (2).
 */
#ifndef SLOT_RASTER_H
#define SLOT_RASTER_H
#include <stddef.h>
#include <stdint.h>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif

#define SW 720
#define SH 480
#define MAX_DRAWS 64

struct tex {
	const uint8_t *px;
	uint16_t w, h;
	uint8_t fmt;
	int16_t bear;		/* glyphs: left bearing and advance in 1/256 px */
	uint16_t adv;
	uint16_t core[4];	/* left, top, right, bottom of a part known to be opaque, or zeros */
};

enum { OP_RECT, OP_TEX, OP_TURN };
struct draw {
	const struct tex *tex;
	float x, y, w, h, alpha, turn;
	uint32_t ink;		/* 0xRRGGBB for rectangles and coverage */
	uint32_t op;
	float under;		/* black already below the picture, in its own shape */
	uint32_t serial;	/* changes when the pixels behind tex do */
};
struct list {
	int n;
	struct draw d[MAX_DRAWS];
};

static inline float s_floor(float v) { return __builtin_floorf(v); }
static inline float s_ceil(float v) { return __builtin_ceilf(v); }
static inline float s_round(float v) { return __builtin_roundf(v); }
static inline int imin(int a, int b) { return a < b ? a : b; }
static inline int imax(int a, int b) { return a > b ? a : b; }
static inline float fmin_(float a, float b) { return a < b ? a : b; }
static inline float fmax_(float a, float b) { return a > b ? a : b; }
static inline float clamp01(float v) { return fmin_(fmax_(v, 0.0f), 1.0f); }

/* sin over a turn-sized range, good to about 1e-6 */
static float s_sin(float x)
{
	const float pi = 3.14159265358979f;
	float k = s_round(x / pi), r = x - k * pi, r2 = r * r;
	float s = r * (1 + r2 * (-1.0f / 6 + r2 * (1.0f / 120 + r2 * (-1.0f / 5040 + r2 * (1.0f / 362880)))));
	return ((int)k & 1) ? -s : s;
}
static float s_cos(float x) { return s_sin(x + 1.57079632679490f); }
static float s_exp(float x)
{
	union { float f; int32_t i; } u;
	float k = s_round(x * 1.44269504f), r = x - k * 0.69314718056f;
	if (k < -120)
		return 0;
	u.f = 1 + r * (1 + r * (0.5f + r * (1.0f / 6 + r * (1.0f / 24 + r * (1.0f / 120 + r * (1.0f / 720))))));
	u.i += (int32_t)k << 23;
	return u.f;
}

static inline uint32_t mul255(uint32_t a, uint32_t b)
{
	uint32_t t = a * b + 128;
	return (t + (t >> 8)) >> 8;
}

/* dst = src * alpha over dst. cover is how much of dst the picture hides: alpha, or more when a
 * shadow of the same shape lies between them. */
static void row_over(uint8_t *d, const uint8_t *s, int n, uint32_t al, uint32_t cover)
{
	int i = 0;
#if defined(__aarch64__)
	uint8x8_t va = vdup_n_u8((uint8_t)al), vc = vdup_n_u8((uint8_t)cover);
	for (; i + 8 <= n; i += 8, d += 32, s += 32) {
		uint8x8x4_t p = vld4_u8(s), q;
		uint8x8_t hide = p.val[3];
		if (cover != 255) {
			uint16x8_t t = vmull_u8(hide, vc);
			hide = vraddhn_u16(t, vrshrq_n_u16(t, 8));
		}
		if (al != 255)
			for (int k = 0; k < 4; k++) {
				uint16x8_t t = vmull_u8(p.val[k], va);
				p.val[k] = vraddhn_u16(t, vrshrq_n_u16(t, 8));
			}
		uint64_t a = vget_lane_u64(vreinterpret_u64_u8(hide), 0);
		if (!a)
			continue;
		if (a != ~0ull) {
			uint8x8_t inv = vmvn_u8(hide);
			q = vld4_u8(d);
			for (int k = 0; k < 4; k++) {
				uint16x8_t t = vmull_u8(q.val[k], inv);
				p.val[k] = vqadd_u8(p.val[k], vraddhn_u16(t, vrshrq_n_u16(t, 8)));
			}
		}
		vst4_u8(d, p);
	}
#endif
	for (; i < n; i++, d += 4, s += 4) {
		uint32_t a = mul255(s[3], cover);
		if (!a)
			continue;
		for (int k = 0; k < 4; k++) {
			uint32_t v = mul255(s[k], al) + mul255(d[k], 255 - a);
			d[k] = (uint8_t)(v > 255 ? 255 : v);
		}
	}
}

static void row_fill(uint8_t *d, int n, uint32_t rgb, uint32_t a)
{
	uint8_t c[4] = { (uint8_t)mul255(rgb & 255, a), (uint8_t)mul255(rgb >> 8 & 255, a),
			 (uint8_t)mul255(rgb >> 16 & 255, a), (uint8_t)a };
	int i = 0;
#if defined(__aarch64__)
	uint32_t w;
	__builtin_memcpy(&w, c, 4);
	uint8x16_t add = vreinterpretq_u8_u32(vdupq_n_u32(w));
	uint8x8_t inv = vdup_n_u8((uint8_t)(255 - a));
	for (; i + 4 <= n; i += 4, d += 16) {
		uint8x16_t p = vld1q_u8(d);
		uint16x8_t lo = vmull_u8(vget_low_u8(p), inv), hi = vmull_u8(vget_high_u8(p), inv);
		p = vcombine_u8(vraddhn_u16(lo, vrshrq_n_u16(lo, 8)), vraddhn_u16(hi, vrshrq_n_u16(hi, 8)));
		vst1q_u8(d, vqaddq_u8(p, add));
	}
#endif
	for (; i < n; i++, d += 4)
		for (int k = 0; k < 4; k++)
			d[k] = (uint8_t)(mul255(d[k], 255 - a) + c[k]);
}

/* d = a * (128-f)/128 + b * f/128 over n bytes */
static void row_mix(uint8_t *d, const uint8_t *a, const uint8_t *b, int n, uint32_t f)
{
	int i = 0;
#if defined(__aarch64__)
	uint8x16_t wa = vdupq_n_u8((uint8_t)(128 - f)), wb = vdupq_n_u8((uint8_t)f);
	for (; i + 16 <= n; i += 16) {
		uint8x16_t p = vld1q_u8(a + i), q = vld1q_u8(b + i);
		uint16x8_t lo = vmlal_u8(vmull_u8(vget_low_u8(p), vget_low_u8(wa)), vget_low_u8(q), vget_low_u8(wb));
		uint16x8_t hi = vmlal_high_u8(vmull_high_u8(p, wa), q, wb);
		vst1q_u8(d + i, vrshrn_high_n_u16(vrshrn_n_u16(lo, 7), hi, 7));
	}
#endif
	for (; i < n; i++)
		d[i] = (uint8_t)((a[i] * (128 - f) + b[i] * f + 64) >> 7);
}

/* Horizontal position of every output pixel: the left source pixel and the two weights. */
struct hmap {
	uint16_t at[SW];
	uint8_t wt[SW][8];
};

static void row_scale(uint8_t *d, const uint8_t *s, const struct hmap *m, int from, int n)
{
	int i = from, e = from + n;
#if defined(__aarch64__)
	for (; i + 2 <= e; i += 2, d += 8) {
		uint16x8_t p = vmull_u8(vld1_u8(s + m->at[i] * 4), vld1_u8(m->wt[i]));
		uint16x8_t q = vmull_u8(vld1_u8(s + m->at[i + 1] * 4), vld1_u8(m->wt[i + 1]));
		uint64x2_t pp = vreinterpretq_u64_u16(p), qq = vreinterpretq_u64_u16(q);
		uint16x8_t t = vaddq_u16(vreinterpretq_u16_u64(vzip1q_u64(pp, qq)),
					 vreinterpretq_u16_u64(vzip2q_u64(pp, qq)));
		vst1_u8(d, vrshrn_n_u16(t, 7));
	}
#endif
	for (; i < e; i++, d += 4) {
		const uint8_t *p = s + m->at[i] * 4, *w = m->wt[i];
		for (int k = 0; k < 4; k++)
			d[k] = (uint8_t)((p[k] * w[k] + p[k + 4] * w[k + 4] + 64) >> 7);
	}
}

/* Rows of one picture may be drawn by several cores. Each has its own scratch lines. */
#define HANDS 3
struct scratch { uint8_t line[SW * 4 + 64], a[SW * 4 + 64], b[SW * 4 + 64], c[SW * 4 + 64]; };
struct raster {
	/* what each of the display's buffers holds, to redraw only the difference */
	struct list had[3];
	uint8_t valid[3];
	int16_t x0[SH], x1[SH];
	struct scratch w[HANDS];
	struct hmap map[MAX_DRAWS];
	uint32_t pixels;	/* written by the last frame */
	/* the picture being drawn, for the helpers */
	int helpers;
	uint32_t picture;	/* its number, which wakes them */
	uint32_t claim;		/* number << 16 | next row nobody has taken */
	uint32_t done;		/* rows finished */
	uint32_t waiting;	/* the last helper has to say so */
	const struct list *list;
	uint8_t *out;
	size_t stride;
	int box[MAX_DRAWS][4], core[8][5], cores;
};

static void ink_row(uint8_t *d, const uint8_t *cov, int n, uint32_t rgb)
{
	uint32_t b = rgb & 255, g = rgb >> 8 & 255, r = rgb >> 16 & 255;
	for (int i = 0; i < n; i++, d += 4) {
		uint32_t a = cov[i];
		d[0] = (uint8_t)mul255(b, a);
		d[1] = (uint8_t)mul255(g, a);
		d[2] = (uint8_t)mul255(r, a);
		d[3] = (uint8_t)a;
	}
}

static const uint8_t *tex_row(const struct draw *d, uint8_t *tmp, int row)
{
	const struct tex *t = d->tex;
	if (t->fmt != 2)
		return t->px + (size_t)row * t->w * 4;
	ink_row(tmp, t->px + (size_t)row * t->w, t->w, d->ink);
	return tmp;
}

/* Pixels whose centre lies inside, as the display chip's reference does it. */
static void draw_box(const struct draw *d, int *x0, int *y0, int *x1, int *y1)
{
	float x = d->x, y = d->y, X = d->x + d->w, Y = d->y + d->h;
	if (d->op == OP_TURN) {
		float g = (d->w + d->h) * 0.06f + 2;	/* turns stay within five degrees */
		x -= g, y -= g, X += g, Y += g;
	}
	*x0 = imax(0, (int)s_ceil(fmax_(x, -1) - 0.5f));
	*y0 = imax(0, (int)s_ceil(fmax_(y, -1) - 0.5f));
	*x1 = imin(SW, (int)s_ceil(fmin_(X, SW + 1) - 0.5f));
	*y1 = imin(SH, (int)s_ceil(fmin_(Y, SH + 1) - 0.5f));
}

static int straight(const struct draw *d)
{
	return d->w == d->tex->w && d->h == d->tex->h && d->x == s_floor(d->x) && d->y == s_floor(d->y);
}

static void map_row(struct hmap *m, const struct draw *d, int x0, int x1)
{
	int w = d->tex->w;
	float k = (float)w / d->w;
	for (int x = x0; x < x1; x++) {
		float u = ((float)x + 0.5f - d->x) * k - 0.5f;
		int f = (int)(fmax_(u, 0) * 128 + 0.5f), i = f >> 7;
		f &= 127;
		if (i >= w - 1)
			i = w - 2, f = 128;
		m->at[x] = (uint16_t)i;
		for (int j = 0; j < 4; j++)
			m->wt[x][j] = (uint8_t)(128 - f), m->wt[x][j + 4] = (uint8_t)f;
	}
}

static void turn_row(struct scratch *w0, const struct draw *d, int y, int x0, int x1, uint32_t al)
{
	const struct tex *t = d->tex;
	float s = s_sin(d->turn), c = s_cos(d->turn), kx = t->w / d->w, ky = t->h / d->h;
	float dx = (float)x0 + 0.5f - (d->x + d->w / 2), dy = (float)y + 0.5f - (d->y + d->h / 2);
	int32_t u = (int32_t)(((dx * c + dy * s + d->w / 2) * kx - 0.5f) * 65536);
	int32_t v = (int32_t)(((-dx * s + dy * c + d->h / 2) * ky - 0.5f) * 65536);
	int32_t du = (int32_t)(c * kx * 65536), dv = (int32_t)(-s * ky * 65536);
	uint8_t *o = w0->a;
	int first = x1, last = x0;
	for (int x = x0; x < x1; x++, u += du, v += dv, o += 4) {
		int i = u >> 16, j = v >> 16;
		uint32_t f = (uint32_t)u >> 9 & 127, g = (uint32_t)v >> 9 & 127, q[4] = { 0, 0, 0, 0 };
		if (i < -1 || j < -1 || i >= t->w || j >= t->h) {
			__builtin_memset(o, 0, 4);
			continue;
		}
		first = imin(first, x), last = x + 1;
		if (i >= 0 && j >= 0 && i < t->w - 1 && j < t->h - 1) {
			const uint8_t *p = t->px + ((size_t)j * t->w + (size_t)i) * 4, *p2 = p + t->w * 4;
#if defined(__aarch64__)
			uint8x8_t up = vld1_u8(p), dn = vld1_u8(p2);
			uint8x8_t m = vrshrn_n_u16(vmlal_u8(vmull_u8(up, vdup_n_u8((uint8_t)(128 - g))), dn, vdup_n_u8((uint8_t)g)), 7);
			uint16x8_t z = vmull_u8(m, vreinterpret_u8_u32(vset_lane_u32(f * 0x01010101u, vdup_n_u32((128 - f) * 0x01010101u), 1)));
			uint16x4_t e = vadd_u16(vget_low_u16(z), vget_high_u16(z));
			uint32_t w = vget_lane_u32(vreinterpret_u32_u8(vrshrn_n_u16(vcombine_u16(e, e), 7)), 0);
			__builtin_memcpy(o, &w, 4);
#else
			for (int k = 0; k < 4; k++) {
				uint32_t m0 = (p[k] * (128 - g) + p2[k] * g + 64) >> 7;
				uint32_t m1 = (p[k + 4] * (128 - g) + p2[k + 4] * g + 64) >> 7;
				o[k] = (uint8_t)((m0 * (128 - f) + m1 * f + 64) >> 7);
			}
#endif
			continue;
		}
		for (int b = 0; b < 4; b++) {	/* outside is clear, which smooths the edge */
			int xx = i + (b & 1), yy = j + (b >> 1);
			uint32_t w = ((b & 1) ? f : 128 - f) * ((b >> 1) ? g : 128 - g);
			if (xx < 0 || yy < 0 || xx >= t->w || yy >= t->h)
				continue;
			const uint8_t *p = t->px + ((size_t)yy * t->w + (size_t)xx) * 4;
			for (int k = 0; k < 4; k++)
				q[k] += p[k] * w;
		}
		for (int k = 0; k < 4; k++)
			o[k] = (uint8_t)((q[k] + 8192) >> 14);
	}
	if (first < last)
		row_over(w0->line + first * 4, w0->a + (first - x0) * 4, last - first, al, al);
}

static int same_draw(const struct draw *a, const struct draw *b)
{
	return a->tex == b->tex && a->x == b->x && a->y == b->y && a->w == b->w && a->h == b->h &&
	       a->alpha == b->alpha && a->turn == b->turn && a->ink == b->ink && a->op == b->op &&
	       a->serial == b->serial && a->under == b->under;
}

static void mark(struct raster *r, const struct draw *d)
{
	int x0, y0, x1, y1;
	draw_box(d, &x0, &y0, &x1, &y1);
	if (x0 >= x1)
		return;
	for (int y = y0; y < y1; y++) {
		if (x0 < r->x0[y]) r->x0[y] = (int16_t)x0;
		if (x1 > r->x1[y]) r->x1[y] = (int16_t)x1;
	}
}

/* Draws the list into buffer `which`, whose earlier contents this raster drew itself.
 * Returns the number of rows written; 0 means the buffer already shows this list. */
/* The part of a draw that hides everything below it, if it has a sizeable one. */
static int core_of(const struct draw *d, const int *box, int *k, int index)
{
	if (d->alpha < 1)
		return 0;
	k[4] = index;
	if (d->op == OP_RECT || d->tex->fmt == 1) {
		for (int i = 0; i < 4; i++) k[i] = box[i];
	} else {
		const uint16_t *c = d->tex->core;
		float kx = d->w / d->tex->w, ky = d->h / d->tex->h, t = __builtin_fabsf(d->turn), mx = 2, my = 2;
		if (!c[2])
			return 0;
		if (d->op == OP_TURN)
			mx += t * d->h, my += t * d->w;
		k[0] = imax(0, (int)s_ceil(d->x + c[0] * kx + mx)), k[1] = imax(0, (int)s_ceil(d->y + c[1] * ky + my));
		k[2] = imin(SW, (int)s_floor(d->x + c[2] * kx - mx)), k[3] = imin(SH, (int)s_floor(d->y + c[3] * ky - my));
	}
	return k[2] - k[0] >= 48 && k[3] - k[1] >= 16;
}

static void draw_span(struct raster *r, struct scratch *w, const struct list *l, int (*box)[4], int y, int X0, int X1, int first)
{
	for (int i = first; i < l->n; i++) {
		const struct draw *d = &l->d[i];
		int x0 = imax(X0, box[i][0]), x1 = imin(X1, box[i][2]), n = x1 - x0;
		uint32_t al = (uint32_t)(clamp01(d->alpha) * 255 + 0.5f);
		uint32_t cover = d->under > 0 ? (uint32_t)((1 - (1 - clamp01(d->alpha)) * (1 - clamp01(d->under))) * 255 + 0.5f) : al;
		uint8_t *o = w->line + x0 * 4;
		if (y < box[i][1] || y >= box[i][3] || n <= 0 || !cover)
			continue;
		if (d->op == OP_RECT) {
			row_fill(o, n, d->ink, al);
			continue;
		}
		if (d->op == OP_TURN) {
			turn_row(w, d, y, x0, x1, al);
			continue;
		}
		const struct tex *t = d->tex;
		const uint8_t *s;
		if (straight(d)) {
			int sx = x0 - (int)d->x, sy = y - (int)d->y;
			if (t->fmt == 2) {
				ink_row(w->a, t->px + (size_t)sy * t->w + sx, n, d->ink);
				s = w->a;
			} else {
				s = t->px + ((size_t)sy * t->w + (size_t)sx) * 4;
			}
		} else {
			float v = ((float)y + 0.5f - d->y) * (t->h / d->h) - 0.5f;
			int f = (int)(fmax_(v, 0) * 128 + 0.5f), j = f >> 7;
			f &= 127;
			if (j >= t->h - 1)
				j = t->h - 1, f = 0;
			s = tex_row(d, w->a, j);
			if (t->w > 1) {
				const struct hmap *m = &r->map[i];
				int s0 = m->at[x0], s1 = m->at[x1 - 1] + 2;
				if (f) {
					row_mix(w->c, s + s0 * 4, tex_row(d, w->b, j + 1) + s0 * 4, (s1 - s0) * 4, (uint32_t)f);
					s = w->c - s0 * 4;
				}
				row_scale(t->fmt == 1 && al == 255 ? o : w->b, s, m, x0, n);
				s = w->b;
			}
		}
		if (t->fmt == 1 && al == 255) {
			if (s != w->b)
				__builtin_memcpy(o, s, (size_t)n * 4);
		} else {
			row_over(o, s, n, al, cover);
		}
	}
}

#ifndef SLOT_ROW_DONE
#define SLOT_ROW_DONE(y) ((void)0)
#endif
#ifndef SLOT_WAKE
#define SLOT_WAKE(word) ((void)(word))
#define SLOT_SLEEP(word, value) ((void)(word), (void)(value))
#endif
static void draw_row(struct raster *r, struct scratch *w, int y)
{
	int X0 = r->x0[y], X1 = r->x1[y];
	/* what lies under an opaque part is not drawn */
	for (int x = X0, end; x < X1; x = end) {
		int first = 0;
		end = X1;
		for (int c = 0; c < r->cores; c++) {	/* in drawing order: the last one is on top */
			const int *k = r->core[c];
			if (y < k[1] || y >= k[3] || k[2] <= x)
				continue;
			if (k[0] <= x)
				first = k[4], end = imin(X1, k[2]);
			else
				end = imin(end, k[0]);
		}
		draw_span(r, w, r->list, r->box, y, x, end, first);
	}
	__builtin_memcpy(r->out + (size_t)y * r->stride + X0 * 4, w->line + X0 * 4, (size_t)(X1 - X0) * 4);
	SLOT_ROW_DONE(y);
}

/* Take rows from the top until none are left, so the whole picture stays ahead of the beam.
 * A helper that wakes late finds another number, or no rows, and goes back to sleep. */
static void draw_rows(struct raster *r, struct scratch *w, uint32_t picture)
{
	for (;;) {
		uint32_t c = __atomic_load_n(&r->claim, __ATOMIC_ACQUIRE), n = 4;
		if (c >> 16 != (picture & 65535) || (c & 65535) >= SH)
			return;
		if (!__atomic_compare_exchange_n(&r->claim, &c, c + n, 0, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED))
			continue;
		for (uint32_t y = c & 65535; y < (c & 65535) + n; y++)
			if (r->x0[y] < r->x1[y])
				draw_row(r, w, (int)y);
		if (__atomic_add_fetch(&r->done, n, __ATOMIC_SEQ_CST) == SH && __atomic_load_n(&r->waiting, __ATOMIC_SEQ_CST))
			SLOT_WAKE(&r->done);
	}
}

static int raster_frame(struct raster *r, const struct list *l, int which, uint8_t *out, size_t stride)
{
	int rows = 0;
	uint32_t pixels = 0, picture;
	const struct list *old = &r->had[which];
	for (int y = 0; y < SH; y++)
		r->x0[y] = r->valid[which] ? SW : 0, r->x1[y] = r->valid[which] ? 0 : SW;
	if (r->valid[which]) {
		/* Lists differ in the middle: keep the common start and end. */
		int a = 0, b = 0, m = imin(old->n, l->n);
		while (a < m && same_draw(&old->d[a], &l->d[a])) a++;
		while (b < m - a && same_draw(&old->d[old->n - 1 - b], &l->d[l->n - 1 - b])) b++;
		if (old->n == l->n) {
			for (int i = a; i < l->n - b; i++)
				if (!same_draw(&old->d[i], &l->d[i]))
					mark(r, &old->d[i]), mark(r, &l->d[i]);
		} else {
			for (int i = a; i < old->n - b; i++) mark(r, &old->d[i]);
			for (int i = a; i < l->n - b; i++) mark(r, &l->d[i]);
		}
	}
	r->cores = 0;
	for (int i = 0; i < l->n; i++) {
		const struct draw *d = &l->d[i];
		draw_box(d, &r->box[i][0], &r->box[i][1], &r->box[i][2], &r->box[i][3]);
		r->cores += r->cores < 8 && core_of(d, r->box[i], r->core[r->cores], i);
		if (d->op == OP_TEX && d->tex->w > 1 && d->w != 0 && !straight(d))
			map_row(&r->map[i], d, r->box[i][0], r->box[i][2]);
	}
	for (int y = 0; y < SH; y++)
		if (r->x0[y] < r->x1[y])
			pixels += (uint32_t)(r->x1[y] - r->x0[y]), rows++;
	r->pixels = pixels, r->list = l, r->out = out, r->stride = stride, r->done = 0;
	picture = r->picture + 1;
	__atomic_store_n(&r->claim, picture << 16, __ATOMIC_RELEASE);
	__atomic_store_n(&r->picture, picture, __ATOMIC_RELEASE);
	if (r->helpers && pixels > 120000)
		SLOT_WAKE(&r->picture);
	draw_rows(r, &r->w[0], picture);
	/* A helper may still be in its last rows. That is a few microseconds, unless something keeps it from
	 * running, so look for a moment and then sleep: a spinning core could be the one it waits for. */
	for (int i = 0; i < 2000 && __atomic_load_n(&r->done, __ATOMIC_SEQ_CST) < SH; i++)
		__asm__ volatile("" ::: "memory");
	__atomic_store_n(&r->waiting, 1, __ATOMIC_SEQ_CST);
	for (uint32_t d; (d = __atomic_load_n(&r->done, __ATOMIC_SEQ_CST)) < SH;)
		SLOT_SLEEP(&r->done, d);
	__atomic_store_n(&r->waiting, 0, __ATOMIC_SEQ_CST);
	r->had[which] = *l;
	r->valid[which] = 1;
	return rows;
}
#endif
