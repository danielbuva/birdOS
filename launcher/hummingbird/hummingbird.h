/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Hummingbird: a theme for the menu (apps/hummingbird/README.md). The home
 * tiles are charms on a bracelet; the chosen one is larger and swings on its
 * ring as a small weight does, and comes to rest. Inside a root the list lies
 * on a pale card with the root's charm hanging beside it.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what the d-pad
 * means at the top. A press changes the screen in its first frame; the swing
 * comes after and never delays anything. Only the rectangle the charms are in
 * is drawn while they swing, and nothing runs once they rest. Part of
 * bird-launcher.c. */

#include "assets.generated.h" /* our own charms and the Fredoka letters */

#define HW 720
#define HH 480
#ifndef HB_SWING
#define HB_SWING 1            /* 0 builds one that doesn't move */
#endif
#define HB_FRAME_MS 16U
#define HB_VSYNC 0x40044620UL
#define HB_PIECES 11U         /* 9 tiles, and the charm beside a list */
#define HB_SIDE 10U
#define HB_ROW_STEP 40

#define HB_INK 0x3d2352U      /* words */
#define HB_DIM 0x7d5f92U
#define HB_WHITE 0xffffffU

struct hb_box { int x0, y0, x1, y1; };
static const struct hb_box hb_full = {0, 0, HW, HH};
/* The rectangle a swinging bracelet is in, for the cost count. */
static const struct hb_box hb_swung __attribute__((unused)) = {0, 40, HW, 320};

static u32 hb_back[HW * HH] __attribute__((aligned(4096)));
static u32 hb_large[HB_CHARMS][HB_SIZE * HB_SIZE];                /* premultiplied ARGB */
#define HB_LITTLE 80          /* a charm that isn't chosen */
static u32 hb_little[HB_CHARMS][HB_LITTLE * HB_LITTLE];
static struct hb_box hb_clip;

/* A charm on its ring: where it hangs from, how large, and how it swings. */
static struct hb_piece {
    int x, y, ring;           /* the ring's middle, and the thread below it */
    u8 charm, large, live;
    float angle, speed;       /* radians from straight down, and per second */
    u64 from;                 /* the push arrives at this time */
    float push;
    struct hb_box drawn;      /* where it was last drawn */
} hb_piece[HB_PIECES];

static u64 hb_next_ms, hb_last_ms, hb_began_ms;
static int hb_moving, hb_shown;
static struct { u32 view, page, place, level, chosen, tile; } hb_was;

/* ---- pixels ---- */

static inline u32 hb_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void hb_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    int left = x < hb_clip.x0 ? hb_clip.x0 : x, top = y < hb_clip.y0 ? hb_clip.y0 : y;
    int right = x + w > hb_clip.x1 ? hb_clip.x1 : x + w;
    int bottom = y + h > hb_clip.y1 ? hb_clip.y1 : y + h;
    for (int row = top; row < bottom; row++)
        for (int column = left; column < right; column++)
            hb_back[row * HW + column] =
                share >= 256U ? tone : hb_mix(hb_back[row * HW + column], tone, share);
}

static inline float hb_sqrt(float v) { return __builtin_elementwise_sqrt(v); }

/* A rounded box with a smooth edge, shaded from its top to its foot. */
static void hb_round(int x, int y, int w, int h, int radius, u32 top, u32 foot, u32 share) {
    for (int row = y < hb_clip.y0 ? hb_clip.y0 : y; row < y + h && row < hb_clip.y1; row++) {
        u32 tone = hb_mix(top, foot, (u32)((row - y) * 256 / h));
        u32 *out = hb_back + row * HW;
        int from = row - y, edge = from < radius ? radius - from : from >= h - radius ? from - (h - radius - 1) : 0;
        int inset = 0;
        u32 part = 0U;
        if (edge > 0) {
            float across = (float)radius - hb_sqrt((float)(radius * radius) - ((float)edge - 0.5f) * ((float)edge - 0.5f));
            inset = (int)across;
            part = (u32)((1.0f - (across - (float)inset)) * (float)share);
        }
        int left = x + inset, right = x + w - inset;
        if (edge > 0) {
            if (left >= hb_clip.x0 && left < hb_clip.x1) out[left] = hb_mix(out[left], tone, part);
            left++;
            right--;
            if (right >= hb_clip.x0 && right < hb_clip.x1) out[right] = hb_mix(out[right], tone, part);
        }
        if (left < hb_clip.x0) left = hb_clip.x0;
        if (right > hb_clip.x1) right = hb_clip.x1;
        if (share == 256U) {
            for (int column = left; column < right; column++) out[column] = tone & 0xffffffU;
        } else {
            typedef u32 hb_run4 __attribute__((vector_size(16), aligned(4), may_alias));
            u32 keep = 256U - share, rb = (tone & 0xff00ffU) * share, g = (tone & 0x00ff00U) * share;
            int column = left;
            for (; column + 4 <= right; column += 4) {
                hb_run4 px = *(const hb_run4 *)(out + column);
                *(hb_run4 *)(out + column) = ((((px & 0xff00ffU) * keep + rb) >> 8) & 0xff00ffU) |
                                             ((((px & 0x00ff00U) * keep + g) >> 8) & 0x00ff00U);
            }
            for (; column < right; column++) out[column] = hb_mix(out[column], tone, share);
        }
    }
}

/* A four-pointed sparkle. */
static void hb_twinkle(int cx, int cy, int r, u32 share) {
    for (int d = -r; d <= r; d++) {
        int far = d < 0 ? -d : d;
        u32 s = share * (u32)(r + 1 - far) / (u32)(r + 1);
        int thick = far < r / 4 ? 1 : 0;
        hb_fill(cx + d, cy - thick, 1, 1 + 2 * thick, HB_WHITE, s);
        hb_fill(cx - thick, cy + d, 1 + 2 * thick, 1, HB_WHITE, s);
    }
}

/* Pearl paper: lilac above, blush below, two broad bands of shine and a little
 * glitter that never moves. */
static void hb_paper(void) {
    static const struct { short x, y; u8 r; } dust[] = {
        {38, 180, 5}, {690, 150, 6}, {96, 306, 3}, {640, 290, 4}, {300, 36, 4}, {440, 22, 3},
        {200, 232, 3}, {520, 300, 3}, {56, 412, 4}, {676, 404, 5}, {164, 62, 3}, {566, 48, 4},
        {260, 316, 3}, {470, 330, 4}, {118, 148, 2}, {604, 212, 2}, {352, 464, 2}, {704, 330, 3}};
    static const u32 sheen[3] = {0xfff6fbU, 0xd8f4ffU, 0xfff3d6U};
    /* The bands run slantwise: what each slant takes is worked out once. */
    typedef u32 hb_four __attribute__((vector_size(16), aligned(4), may_alias));
    static u32 keep_of[HW + HH], rb_of[HW + HH], g_of[HW + HH];
    static int made;
    if (!made) {
        for (int slant = 0; slant < HW + HH; slant++) {
            u32 shine = 0U, part = 0U;
            for (int band = 0; band < 3; band++) {
                int far = slant - (210 + band * 370);
                if (far < 0) far = -far;
                if (far < 128) shine = sheen[band], part = (u32)(128 - far);
            }
            keep_of[slant] = 256U - part;
            rb_of[slant] = (shine & 0xff00ffU) * part;
            g_of[slant] = (shine & 0x00ff00U) * part;
        }
        made = 1;
    }
    for (int y = hb_clip.y0; y < hb_clip.y1; y++) {
        u32 base = y < 240 ? hb_mix(0xddd0f6U, 0xf7ddf0U, (u32)(y * 256 / 240))
                           : hb_mix(0xf7ddf0U, 0xffdfe2U, (u32)((y - 240) * 256 / 240));
        u32 *out = hb_back + y * HW;
        u32 rb = base & 0xff00ffU, g = base & 0x00ff00U;
        int x = hb_clip.x0;
        for (; x + 4 <= hb_clip.x1; x += 4) {
            hb_four keep = *(const hb_four *)(keep_of + x + y);
            hb_four r = ((rb * keep + *(const hb_four *)(rb_of + x + y)) >> 8) & 0xff00ffU;
            hb_four green = ((g * keep + *(const hb_four *)(g_of + x + y)) >> 8) & 0x00ff00U;
            *(hb_four *)(out + x) = r | green;
        }
        for (; x < hb_clip.x1; x++) {
            u32 keep = keep_of[x + y];
            out[x] = (((rb * keep + rb_of[x + y]) >> 8) & 0xff00ffU) |
                     (((g * keep + g_of[x + y]) >> 8) & 0x00ff00U);
        }
    }
    for (u32 i = 0U; i < sizeof(dust) / sizeof(dust[0]); i++)
        hb_twinkle(dust[i].x, dust[i].y, dust[i].r + 2, 220U);
}

/* ---- the chain and the charms ---- */

/* A charm's two pictures from its indexed one, the first time it is needed:
 * only the charms this card shows cost anything. */
static void hb_unpack(u32 c) {
    static u32 done;
    if (done >> c & 1U) return;
    done |= 1U << c;
    const u32 *colours = hb_palettes + c * 256U;
    const u8 *index = hb_pixels + c * HB_SIZE * HB_SIZE, *alpha = hb_alphas + c * HB_SIZE * HB_SIZE;
    for (u32 i = 0U; i < HB_SIZE * HB_SIZE; i++) {
        u32 a = alpha[i], v = colours[index[i]], w = a + (a >> 7);
        hb_large[c][i] = a << 24 | (((v & 0xff00ffU) * w >> 8) & 0xff00ffU) |
                         (((v & 0x00ff00U) * w >> 8) & 0x00ff00U);
    }
    /* The small one: each of its pixels from 2 by 2 places in the large. */
    for (u32 y = 0U; y < HB_LITTLE; y++) {
        const u32 *upper = hb_large[c] + (y * 4U + 1U) * HB_SIZE / (HB_LITTLE * 4U) * HB_SIZE;
        const u32 *lower = hb_large[c] + (y * 4U + 3U) * HB_SIZE / (HB_LITTLE * 4U) * HB_SIZE;
#if HB_SIZE == 128 && HB_LITTLE == 80
        /* Every five output columns sample the same pattern across eight
         * input columns. Keep the four original sample positions, but
         * shuffle them in groups rather than recomputing each index. */
        typedef u32 hb_four __attribute__((vector_size(16), aligned(4), may_alias));
        u32 *out = hb_little[c] + y * HB_LITTLE;
        for (u32 x = 0, src = 0; x < HB_LITTLE; x += 5, src += 8) {
            hb_four u0 = *(const hb_four *)(upper + src), u1 = *(const hb_four *)(upper + src + 4);
            hb_four l0 = *(const hb_four *)(lower + src), l1 = *(const hb_four *)(lower + src + 4);
            hb_four a = __builtin_shufflevector(u0, u1, 0, 2, 3, 5);
            hb_four b = __builtin_shufflevector(u0, u1, 1, 2, 4, 6);
            hb_four d = __builtin_shufflevector(l0, l1, 0, 2, 3, 5);
            hb_four e = __builtin_shufflevector(l0, l1, 1, 2, 4, 6);
            hb_four rb = (a & 0xff00ffU) + (b & 0xff00ffU) + (d & 0xff00ffU) + (e & 0xff00ffU);
            hb_four ag = (a >> 8 & 0xff00ffU) + (b >> 8 & 0xff00ffU) +
                         (d >> 8 & 0xff00ffU) + (e >> 8 & 0xff00ffU);
            *(hb_four *)(out + x) = ((rb + 0x20002U) >> 2 & 0xff00ffU) |
                                   (((ag + 0x20002U) >> 2 & 0xff00ffU) << 8);
            u32 p = u1[2], q = u1[3], r = l1[2], t = l1[3];
            u32 rb5 = (p & 0xff00ffU) + (q & 0xff00ffU) + (r & 0xff00ffU) + (t & 0xff00ffU);
            u32 ag5 = (p >> 8 & 0xff00ffU) + (q >> 8 & 0xff00ffU) +
                      (r >> 8 & 0xff00ffU) + (t >> 8 & 0xff00ffU);
            out[x + 4] = ((rb5 + 0x20002U) >> 2 & 0xff00ffU) |
                         (((ag5 + 0x20002U) >> 2 & 0xff00ffU) << 8);
        }
#else
        for (u32 x = 0U; x < HB_LITTLE; x++) {
            u32 left = (x * 4U + 1U) * HB_SIZE / (HB_LITTLE * 4U);
            u32 right = (x * 4U + 3U) * HB_SIZE / (HB_LITTLE * 4U);
            u32 a = upper[left], b = upper[right], d = lower[left], e = lower[right];
            u32 rb = (a & 0xff00ffU) + (b & 0xff00ffU) + (d & 0xff00ffU) + (e & 0xff00ffU);
            u32 ag = (a >> 8 & 0xff00ffU) + (b >> 8 & 0xff00ffU) + (d >> 8 & 0xff00ffU) +
                     (e >> 8 & 0xff00ffU);
            hb_little[c][y * HB_LITTLE + x] = ((rb + 0x20002U) >> 2 & 0xff00ffU) |
                                              (((ag + 0x20002U) >> 2 & 0xff00ffU) << 8);
        }
#endif
    }
}

static inline u32 hb_over(u32 under, u32 argb) {
    u32 keep = 255U - (argb >> 24);
    keep += keep >> 7;
    u32 rb = (argb & 0xff00ffU) + (((under & 0xff00ffU) * keep >> 8) & 0xff00ffU);
    u32 g = (argb & 0x00ff00U) + (((under & 0x00ff00U) * keep >> 8) & 0x00ff00U);
    return rb + g;
}

/* One ring of polished metal, smooth at both edges. */
static void hb_link(int cx, int cy, int r, int thick) {
    int inner = r - thick;
    int left = cx - r - 1, right = cx + r + 2;
    if (left < hb_clip.x0) left = hb_clip.x0;
    if (right > hb_clip.x1) right = hb_clip.x1;
    for (int y = cy - r - 1; y <= cy + r + 1; y++) {
        if (y < hb_clip.y0 || y >= hb_clip.y1) continue;
        int dy = y - cy, dy2 = dy * dy;
        u32 tone = y < cy - r / 3 ? 0xfdf6ffU : y > cy + r / 3 ? 0x8a6aa8U : 0xbca8d4U;
        for (int x = left; x < right; x++) {
            float d = hb_sqrt((float)((x - cx) * (x - cx) + dy2));
            float out = (float)r + 0.5f - d, in = d - (float)inner + 0.5f;
            float cover = out < in ? out : in;
            if (cover <= 0.0f) continue;
            if (cover > 1.0f) cover = 1.0f;
            hb_back[y * HW + x] = hb_mix(hb_back[y * HW + x], tone, (u32)(cover * 256.0f));
        }
    }
}

/* A piece's picture on the screen, turned about its ring. The source is read
 * between its four nearest pixels; (du, dv) moves the shadow. */
static void hb_hang(const struct hb_piece *p, int du, int dv, int shadow, struct hb_box *bounds) {
    int size = p->large ? HB_SIZE : HB_LITTLE;
    if (!bounds) hb_unpack(p->charm);
    const u32 *art = p->large ? hb_large[p->charm] : hb_little[p->charm];
    float a = p->angle, a2 = a * a;
    float sine = a * (1.0f - a2 / 6.0f), cosine = 1.0f - a2 / 2.0f + a2 * a2 / 24.0f;
    /* In the picture the ring's top is at (size/2, size/32). */
    float px = (float)size * 0.5f, py = (float)size / 32.0f - (float)p->ring;
    float ox = (float)(p->x + du), oy = (float)(p->y + dv);
    float cx[4], cy[4], lx = 1e9f, ly = 1e9f, hx = -1e9f, hy = -1e9f;
    for (int i = 0; i < 4; i++) {
        float u = (i & 1 ? (float)size : 0.0f) - px, v = (i & 2 ? (float)size : 0.0f) - py;
        cx[i] = ox + u * cosine - v * sine;
        cy[i] = oy + u * sine + v * cosine;
        if (cx[i] < lx) lx = cx[i];
        if (cx[i] > hx) hx = cx[i];
        if (cy[i] < ly) ly = cy[i];
        if (cy[i] > hy) hy = cy[i];
    }
    int x0 = (int)lx - 1, y0 = (int)ly - 1, x1 = (int)hx + 2, y1 = (int)hy + 2;
    if (bounds) {
        if (x0 < bounds->x0) bounds->x0 = x0;
        if (y0 < bounds->y0) bounds->y0 = y0;
        if (x1 > bounds->x1) bounds->x1 = x1;
        if (y1 > bounds->y1) bounds->y1 = y1;
        return;
    }
    if (x0 < hb_clip.x0) x0 = hb_clip.x0;
    if (y0 < hb_clip.y0) y0 = hb_clip.y0;
    if (x1 > hb_clip.x1) x1 = hb_clip.x1;
    if (y1 > hb_clip.y1) y1 = hb_clip.y1;
    /* At rest the source columns are integral, and each row has a fixed
     * vertical fraction (the small charm hangs half a pixel lower). The
     * same source-pixel bounds apply as for the rotated sampler. */
    if (a == 0.0f) {
        int left = p->x + du - size / 2;
        int top = p->y + dv + p->ring - size / 32;
        if (x0 < left) x0 = left;
        if (y0 < top) y0 = top;
        if (x1 > left + size - 1) x1 = left + size - 1;
        if (y1 > top + size - 1) y1 = top + size - 1;
        if (x0 >= x1 || y0 >= y1) return;
        u32 fv = (u32)(size % 32) * 8U;
        for (int y = y0; y < y1; y++) {
            const u32 *at = art + (y - top) * size + (x0 - left);
            u32 *out = hb_back + y * HW + x0;
            int n = x1 - x0;
            typedef u32 hb_four __attribute__((vector_size(16), aligned(4), may_alias));
            /* The resting sampler has integral columns. Process four
             * adjacent texels at a time, with the same packed arithmetic
             * and transparent-pixel selection as the scalar tail. */
            if (!shadow) {
                for (; n >= 4; n -= 4, at += 4, out += 4) {
                    hb_four pixel = *(const hb_four *)at;
                    if (fv) {
                        hb_four lower = *(const hb_four *)(at + size);
                        hb_four rb = (pixel & 0xff00ffU) * (256U - fv) + (lower & 0xff00ffU) * fv;
                        hb_four ag = (pixel >> 8 & 0xff00ffU) * (256U - fv) + (lower >> 8 & 0xff00ffU) * fv;
                        pixel = (rb >> 8 & 0xff00ffU) | (ag & 0xff00ff00U);
                    }
                    hb_four under = *(const hb_four *)out;
                    hb_four keep = 255U - (pixel >> 24);
                    keep += keep >> 7;
                    hb_four rb = (pixel & 0xff00ffU) + ((under & 0xff00ffU) * keep >> 8 & 0xff00ffU);
                    hb_four g = (pixel & 0x00ff00U) + ((under & 0x00ff00U) * keep >> 8 & 0x00ff00U);
                    hb_four covered = (hb_four)((pixel >> 24) != 0U);
                    *(hb_four *)out = ((rb + g) & covered) | (under & ~covered);
                }
            }
            if (shadow) {
                for (; n >= 4; n -= 4, at += 4, out += 4) {
                    hb_four pixel = *(const hb_four *)at;
                    hb_four neighbors = pixel | *(const hb_four *)(at + 1) |
                        *(const hb_four *)(at + size) | *(const hb_four *)(at + size + 1);
                    hb_four under = *(const hb_four *)out;
                    hb_four share = (pixel >> 24) * 56U >> 8, keep = 256U - share;
                    hb_four rb = ((under & 0xff00ffU) * keep + (0x6b3f86U & 0xff00ffU) * share) >> 8 & 0xff00ffU;
                    hb_four g = ((under & 0x00ff00U) * keep + (0x6b3f86U & 0x00ff00U) * share) >> 8 & 0x00ff00U;
                    hb_four covered = (hb_four)((neighbors >> 24) != 0U);
                    *(hb_four *)out = ((rb | g) & covered) | (under & ~covered);
                }
                for (; n; n--, at++, out++) {
                    u32 alpha = at[0] >> 24;
                    if (alpha) *out = hb_mix(*out, 0x6b3f86U, alpha * 56U >> 8);
                    else if ((at[1] | at[size] | at[size + 1]) >> 24) *out &= 0xffffffU;
                }
            } else if (!fv) {
                for (; n; n--, at++, out++)
                    if (at[0] >> 24) *out = hb_over(*out, at[0]);
            } else {
                for (; n; n--, at++, out++) {
                    u32 rb = (at[0] & 0xff00ffU) * (256U - fv) + (at[size] & 0xff00ffU) * fv;
                    u32 ag = (at[0] >> 8 & 0xff00ffU) * (256U - fv) + (at[size] >> 8 & 0xff00ffU) * fv;
                    u32 pixel = (rb >> 8 & 0xff00ffU) | (ag & 0xff00ff00U);
                    if (pixel >> 24) *out = hb_over(*out, pixel);
                }
            }
        }
        return;
    }
    int stepu = (int)(cosine * 65536.0f), stepv = (int)(-sine * 65536.0f);
    for (int y = y0; y < y1; y++) {
        float dx = (float)x0 - ox, dy = (float)y - oy;
        int u = (int)((dx * cosine + dy * sine + px) * 65536.0f);
        int v = (int)((-dx * sine + dy * cosine + py) * 65536.0f);
        u32 *out = hb_back + y * HW + x0;
        for (int x = x0; x < x1; x++, out++, u += stepu, v += stepv) {
            int iu = u >> 16, iv = v >> 16;
            if ((u32)iu >= (u32)(size - 1) || (u32)iv >= (u32)(size - 1)) continue;
            const u32 *at = art + iv * size + iu;
            if (shadow && (at[0] >> 24)) {
                *out = hb_mix(*out, 0x6b3f86U, (at[0] >> 24) * 56U >> 8);
                continue;
            }
            if (!((at[0] | at[1] | at[size] | at[size + 1]) >> 24)) continue;
            if (shadow) {
                *out = hb_mix(*out, 0x6b3f86U, 0U);
                continue;
            }
            u32 fu = (u32)u >> 8 & 255U, fv = (u32)v >> 8 & 255U;
            u32 pixel = at[0];
            if (fu | fv) {
                u32 w11 = fu * fv >> 8, w10 = fu - w11, w01 = fv - w11, w00 = 256U - fu - fv + w11;
                u32 rb = (at[0] & 0xff00ffU) * w00 + (at[1] & 0xff00ffU) * w10 +
                         (at[size] & 0xff00ffU) * w01 + (at[size + 1] & 0xff00ffU) * w11;
                u32 ag = (at[0] >> 8 & 0xff00ffU) * w00 + (at[1] >> 8 & 0xff00ffU) * w10 +
                         (at[size] >> 8 & 0xff00ffU) * w01 + (at[size + 1] >> 8 & 0xff00ffU) * w11;
                pixel = (rb >> 8 & 0xff00ffU) | (ag & 0xff00ff00U);
            }
            if (pixel >> 24) *out = hb_over(*out, pixel);
        }
    }
}

/* The thread from the chain down to a charm, turned with it. */
static void hb_thread(const struct hb_piece *p) {
    float a = p->angle, sine = a * (1.0f - a * a / 6.0f);
    for (int d = 8; d <= p->ring; d += 8) {
        int x = p->x - (int)(sine * (float)d);
        hb_link(x, p->y + d - 2, 5, 2);
    }
}

/* All the screen a piece covers as it hangs now. */
static struct hb_box hb_bounds(const struct hb_piece *p) {
    struct hb_box box = {HW, HH, 0, 0};
    float a = p->angle, sine = a * (1.0f - a * a / 6.0f);
    int sway = (int)(sine * (float)p->ring);
    if (sway < 0) sway = -sway;
    hb_hang(p, 0, 0, 0, &box);
    hb_hang(p, 7, 10, 0, &box);
    if (p->x - 14 - sway < box.x0) box.x0 = p->x - 14 - sway;
    if (p->y - 12 < box.y0) box.y0 = p->y - 12;
    if (p->x + 14 + sway > box.x1) box.x1 = p->x + 14 + sway;
    if (p->y + p->ring + 8 > box.y1) box.y1 = p->y + p->ring + 8;
    return box;
}

static void hb_piece_draw(struct hb_piece *p) {
    if (!p->live) return;
    hb_hang(p, 7, 10, 1, 0);
    hb_thread(p);
    hb_link(p->x, p->y, 8, 3);
    hb_hang(p, 0, 0, 0, 0);
    p->drawn = hb_bounds(p);
}

/* ---- words ---- */

struct dp_font {
    const struct hb_glyph *glyphs;
    const u8 *bits;
    int ascent;
};

static const struct dp_font hb_big = {hb_big_glyphs, hb_big_bits, HB_BIG_ASCENT};
static const struct dp_font hb_head = {hb_head_glyphs, hb_head_bits, HB_HEAD_ASCENT};
static const struct dp_font hb_mid = {hb_mid_glyphs, hb_mid_bits, HB_MID_ASCENT};
static const struct dp_font hb_small = {hb_small_glyphs, hb_small_bits, HB_SMALL_ASCENT};

static const struct hb_glyph *hb_glyph_of(const struct dp_font *font, char c) {
    u32 code = (u8)c;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U : (u32)('?' - 32)];
}

static int hb_coded(const char *text) {
    if (look_marked(text)) return 1;
    for (; *text; text++)
        if (language_byte(*text) || (u8)*text >= 0x7fU) return 1;
    return 0;
}

static int hb_width(const struct dp_font *font, const char *text) {
    int width = 0;
    if (hb_coded(text)) return (int)string_length(text) * 12;
    while (*text) width += hb_glyph_of(font, *text++)->advance;
    return width;
}

/* Words with their middle at y, cut with dots at limit. Returns where they end. */
static int hb_text(const struct dp_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int top = y - font->ascent * 62 / 100, end = x + limit, cut;
    if (hb_coded(text)) {
        /* A language's own letters, which only the menu's font knows. */
        if (x >= hb_clip.x0 && x < hb_clip.x1 && y >= hb_clip.y0 && y < hb_clip.y1)
            draw_text_limited(x, y - 7, text, 2, hb_mix(HB_WHITE, tone, alpha), (u32)(limit / 12));
        return x + hb_width(font, text);
    }
    cut = hb_width(font, text) > limit;
    if (cut) end -= 3 * hb_glyph_of(font, '.')->advance;
    while (*text) {
        const struct hb_glyph *g = hb_glyph_of(font, *text++);
        const u8 *mask = font->bits + g->at;
        if (x + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int at = top + g->top + row;
            if (at < hb_clip.y0 || at >= hb_clip.y1) continue;
            for (int column = 0; column < g->width; column++) {
                u32 a = mask[row * g->width + column];
                int px = x + g->left + column;
                if (a && px >= hb_clip.x0 && px < hb_clip.x1)
                    hb_back[at * HW + px] = hb_mix(hb_back[at * HW + px], tone, (a + (a >> 7)) * alpha >> 8);
            }
        }
        x += g->advance;
    }
    if (cut) x = hb_text(font, x, y, "...", tone, alpha, limit);
    return x;
}

static void hb_centred(const struct dp_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = hb_width(font, text);
    if (width > limit) width = limit;
    (void)hb_text(font, x - width / 2, y, text, tone, alpha, limit);
}

/* The menu's words are capitals; here they are written as titles. */
static const char *hb_title(const char *label, char *out, u32 size) {
    u32 length = 0U;
    int first = 1;
    if (hb_coded(label)) return label;
    for (; label[length] && length + 1U < size; length++) {
        char c = label[length];
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = c == ' ' || c == '&' || c == '/' || c == '-';
        out[length] = c;
    }
    out[length] = 0;
    return out;
}

/* A node's name is a title, as is a system's: "Game Boy" is words and "SNES"
 * is not. A game's or a file's is its own. */
static const char *hb_item_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        const char *at = name;
        while (*at && *at != ' ') at++;
        return *at ? hb_title(name, out, size) : name;
    }
    return item >= ITEM_NODE && item < ITEM_SYSTEM ? hb_title(name, out, size) : name;
}

static const struct hb_root {
    const char *key;
    u32 tone;                 /* dark enough for white words on it */
    u8 charm;
} hb_roots[] = {
    {"menu-play", 0xd02f78U, HB_CHARM_PLAY},       {"menu-listen", 0x7a4fd0U, HB_CHARM_LISTEN},
    {"menu-read", 0xa8479eU, HB_CHARM_READ},       {"menu-watch", 0x0f7f98U, HB_CHARM_WATCH},
    {"menu-create", 0xc04a62U, HB_CHARM_CREATE},   {"menu-tools", 0x6d52c4U, HB_CHARM_TOOLS},
    {"menu-recent", 0x4a68c8U, HB_CHARM_RECENT},   {"menu-manage", 0x17825aU, HB_CHARM_MANAGE},
    {"menu-quit", 0x3f6cc0U, HB_CHARM_QUIT},       {"menu-favorites", 0xa86a00U, HB_CHARM_FAVORITES},
    {"menu-collections", 0xb8408cU, HB_CHARM_COLLECTIONS},
};

static struct hb_root hb_root_of(u32 node) {
    struct hb_root look = {"", 0x7a4fd0U, HB_CHARM_OTHER};
    const char *key = menu_node[node].key;
    for (u32 i = 0U; key && i < sizeof(hb_roots) / sizeof(hb_roots[0]); i++)
        if (string_starts_with(key, hb_roots[i].key)) return hb_roots[i];
    return look;
}

/* ---- where we are ---- */

#define HB_TILES 9U

static u32 hb_tiles(u8 *row, u32 *muted) { return home_page_rows(row, muted); }

/* Which root this is and how far down. Returns the root's tile. */
static u32 hb_where(u32 *root, u32 *level) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = hb_tiles(row, &muted);
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U;
    if (view == VIEW_MENU && !menu_page) {
        u32 at = selection < count ? selection : 0U;
        *root = count ? row[at] : 0U;
        *level = 0U;
        return at < HB_TILES ? at : HB_TILES - 1U;
    }
    while (node && menu_parent(node)) node = menu_parent(node), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = node;
    *level = depth + 1U;
    for (u32 i = 0U; i < count && i < HB_TILES; i++)
        if (row[i] == node) return i;
    return HB_TILES;
}

static const char *hb_row_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ') text++;
    *name = label;
    return text;
}

static const char *hb_place(u32 root) {
    if (view == VIEW_MENU) return menu_node[menu_page].label;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) return catalog_media_category_name(active_media_category);
    if (view == VIEW_COLLECTION) return open_name;
    if (view == VIEW_SEARCH) return menu_node[menu_list_node[MENU_LIST_SEARCH]].label;
    return menu_node[view_node() ? view_node() : root].label;
}


/* ---- what is written ---- */

static void hb_dot(int x, int y, int w, int h, u32 tone) { hb_round(x, y, w, h, 0, tone, tone, 256U); }
/* A button and what it does; returns where the next one starts. */
static int hb_hint(int x, int y, const char *button, u32 tone, const char *word) {
    char title[48];
    tone = bird_key_fill(button, tone);
    const char *name = hb_title(word, title, sizeof(title));
    hb_round(x, y - 10, 20, 20, 10, hb_mix(tone, HB_WHITE, 60U), tone, 256U);
    hb_centred(&hb_small, x + 10, y, bird_key_mark(button), bird_key_ink(button, HB_WHITE), 256U, 20);
    bird_key_over(button, x + 10, y, 20, bird_key_ink(button, HB_WHITE), hb_dot);
    return hb_text(&hb_small, x + 26, y, name, HB_INK, 256U, 130) + 20;
}

/* The hints in a row from x, and no further than end. 0 as ink: only measure. */
static void hb_hints(int x, int y, int end, int level) {
    const char *action = selected_action();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = hb_hint(x, y, "A", 0x17825aU, menu_word[WORD_REPLACE]);
        (void)hb_hint(x, y, "B", 0xd02f78U, menu_word[WORD_KEEP]);
        return;
    }
    if (action) x = hb_hint(x, y, "A", 0x17825aU, action);
    if (level) x = hb_hint(x, y, "B", 0xd02f78U, menu_word[WORD_BACK]);
    if (selected_can_be_favorite() && x + 100 <= end)
        x = hb_hint(x, y, "Y", 0xa86a00U,
                    menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE && x + 100 <= end)
        (void)hb_hint(x, y, "X", 0x4a68c8U, menu_word[WORD_RANDOM]);
}

/* A launch that waits for the card, or asks to replace one. */
static void hb_waiting(int x, int y, int limit) {
    char title[48];
    const char *head;
    int end;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return;
    head = hb_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                : WORD_QUEUED],
                    title, sizeof(title));
    end = hb_text(&hb_small, x, y, head, 0xd02f78U, 256U, 110);
    (void)hb_text(&hb_small, end + 8, y, pending_launch_name(&pending_launch), HB_INK, 256U,
                  x + limit - end - 8);
}

/* ---- the bracelet ---- */

/* The chain's height: it droops between the two top corners. */
static int hb_chain_y(int x) { return 150 - (x - 360) * (x - 360) * 86 / (370 * 370); }

static void hb_chain(void) {
    for (int x = -2, n = 0; x < HW + 6; x += 11, n++)
        hb_link(x, hb_chain_y(x), n & 1 ? 5 : 7, n & 1 ? 3 : 2);
}

static void hb_home(void) {
    u8 row[MENU_ROWS_MAX], inner[MENU_ROWS_MAX];
    u32 muted, count = hb_tiles(row, &muted), root, level, tile = hb_where(&root, &level);
    char title[64];
    if (count > HB_TILES) count = HB_TILES;
    hb_chain();
    for (u32 i = 0U; i < count; i++)
        if (i != tile) hb_piece_draw(&hb_piece[i]);
    if (tile < count) hb_piece_draw(&hb_piece[tile]); /* the chosen one in front */
    if (hb_began_ms && tile < count) {
        u64 age = hb_last_ms - hb_began_ms;
        if (age < 420U) {
            u32 share = 256U - (u32)age * 256U / 420U;
            const struct hb_piece *p = &hb_piece[tile];
            hb_twinkle(p->x + 40, p->y + p->ring + 30, 6 + (int)(age / 40U), share);
            hb_twinkle(p->x - 44, p->y + p->ring + 86, 3 + (int)(age / 70U), share);
        }
    }
    if (!count) return;
    {
        struct hb_root look = hb_root_of(root);
        const char *name = hb_title(menu_node[root].label, title, sizeof(title));
        u32 inside = menu_node[root].kind == MENU_KIND_PAGE ? menu_page_rows(root, inner, &muted) : 0U;
        static const signed char round[8][2] = {{-2, 0}, {2, 0}, {0, -2}, {0, 2}, {-1, -1}, {1, -1}, {-1, 1}, {1, 1}};
        for (u32 n = 0U; n < 8U; n++) /* a white edge, like enamel on metal */
            hb_centred(&hb_big, 360 + round[n][0], 336 + round[n][1], name, HB_WHITE, 256U, 640);
        hb_centred(&hb_big, 360, 336, name, muted >> tile & 1U && !inside ? HB_DIM : look.tone, 256U, 640);
        /* The first rows of a page, so that a root says what it holds. */
        if (inside) {
            int width = 0;
            u32 shown = 0U;
            while (shown < inside) {
                int w = hb_width(&hb_mid, hb_title(menu_node[inner[shown]].label, title, sizeof(title)));
                if (width + w + (shown ? 28 : 0) > 620) break;
                width += w + (shown ? 28 : 0);
                shown++;
            }
            int x = 360 - width / 2;
            for (u32 i = 0U; i < shown; i++) {
                if (i) {
                    hb_round(x + 10, 379, 8, 8, 4, look.tone, look.tone, 130U);
                    x += 28;
                }
                x = hb_text(&hb_mid, x, 382, hb_title(menu_node[inner[i]].label, title, sizeof(title)),
                            HB_INK, 220U, 620);
            }
        }
    }
    hb_waiting(200, 414, 360);
}

/* ---- a root's screen ---- */

static void hb_search_keys(int left, u32 tone) {
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = left + (int)search_key_column(key) * 56;
        int y = 268 + (int)search_key_row(key) * 34;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0}, title[24];
        const char *label = !wide ? letter
            : hb_title(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE], title, sizeof(title));
        if (lit) hb_round(x + 5, y - 15, width - 10, 30, 14, hb_mix(tone, HB_WHITE, 60U), tone, 256U);
        hb_centred(&hb_mid, x + width / 2, y, label, lit ? HB_WHITE : HB_INK, 256U, width);
    }
}

/* A picture in a frame of polished metal. */
static void hb_picture(int cx, int cy) {
    u32 px = (u32)cx - picture_width / 2U, py = (u32)cy - picture_height / 2U;
    hb_round((int)px - 7, (int)py - 7, (int)picture_width + 14, (int)picture_height + 14, 12,
             0xffffffU, 0x9d7fbcU, 256U);
    hb_round((int)px - 3, (int)py - 3, (int)picture_width + 6, (int)picture_height + 6, 7,
             0x6b4a8aU, 0x6b4a8aU, 256U);
    if ((int)px < hb_clip.x1 && (int)(px + picture_width) > hb_clip.x0 &&
        (int)py < hb_clip.y1 && (int)(py + picture_height) > hb_clip.y0)
        art_draw(hb_back + py * HW + px, HW, picture_blocks, picture_width, picture_height);
}

static int hb_pictured(void) {
    return view_takes_pictures() && picture_width && picture_item == selected_game() &&
           picture_width <= 216U && picture_height <= 232U;
}

static void hb_list(u32 root, int level) {
    struct hb_root look = hb_root_of(root);
    u32 tone = look.tone, count = current_count(), chosen = selection, first;
    u32 shown = view == VIEW_SEARCH ? 4U : 7U;
    int search = view == VIEW_SEARCH;
    int x = 36, width = search ? 648 : 432, top = 102;
    int cut = 0;
    char words[96], title[96];
    const char *chosen_name = 0;
    const char *place = view == VIEW_CHOICES ? item_name(choices.item)
                        : view == VIEW_ADD ? item_name(add_item) : hb_place(root);
    const char *note;
    if (view == VIEW_CHOICES) count = current_count();
    if (view == VIEW_ADD) count = add_rows();
    if (search) {
        count = search_count;
        if (chosen == SEARCH_KEYS) chosen = 99999U;
        u32 length = 0U;
        while (length < search_length) words[length] = search_query[length], length++;
        words[length] = 0;
        place = length ? words : menu_word[WORD_SEARCH_HINT];
    }
    hb_round(18, 16, search ? 684 : 468, search ? 418 : 402, 28, HB_WHITE, 0xb89ad8U, 256U);
    hb_round(20, 18, search ? 680 : 464, search ? 414 : 398, 26, 0xfffafdU, 0xfdeef8U, 256U);
    if (view == VIEW_MENU || (view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD &&
                              view != VIEW_GAMES))
        place = hb_title(place, title, sizeof(title));
    else if (view == VIEW_GAMES)
        place = hb_item_title(ITEM_SYSTEM | active_system, place, title, sizeof(title));
    (void)hb_text(&hb_head, x + 4, 50, place, tone, 256U, width - 8);
    for (int d = 0; d < width; d += 12) hb_round(x + d, 74, 4, 4, 2, tone, tone, 110U);
    if (!count && !search)
        (void)hb_text(&hb_mid, x + 12, top + 40, menu_word[WORD_LOADING], HB_DIM, 256U, 300);
    first = chosen < count && chosen >= shown ? chosen - shown / 2U : 0U;
    if (first + shown > count) first = count > shown ? count - shown : 0U;
    for (u32 i = first; i < count && i < first + shown; i++) {
        int y = top + (int)(i - first) * (search ? 34 : HB_ROW_STEP);
        u32 item = ITEM_NONE, lit = i == chosen, alpha = 256U;
        const char *name, *value;
        char row_title[96], value_title[64];
        if (view == VIEW_CHOICES) {
            name = menu_word[i ? WORD_POWER : WORD_EMULATOR];
            name = hb_title(name, row_title, sizeof(row_title));
            value = i ? choices_power_text() : choices_core_text();
        } else {
            item = item_on_row(i);
            name = item_name(item);
            if (!name) continue;
            value = hb_row_value(item, &name);
            if (!value && view == VIEW_ADD && add_row_is_member(i)) value = "*";
            name = hb_item_title(item, name, row_title, sizeof(row_title));
        }
        if (view == VIEW_MENU && row_is_muted(i)) alpha = 110U;
        if (lit) {
            look_chosen(y - 18, y + 19);
            hb_round(x - 4, y - 18, width + 8, 37, 18, hb_mix(tone, HB_WHITE, 70U), tone, 256U);
            hb_round(x + 12, y - 16, width - 24, 11, 5, HB_WHITE, HB_WHITE, 46U);
        }
        int room = width - 28;
        if (value) {
            const char *shown_value = hb_title(value, value_title, sizeof(value_title));
            int w = hb_width(&hb_mid, shown_value);
            if (w > 170) w = 170;
            (void)hb_text(&hb_mid, x + width - 24 - w, y, shown_value, lit ? HB_WHITE : tone, alpha, 170);
            if (lit && (view == VIEW_CHOICES ||
                        (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING))) {
                (void)hb_text(&hb_mid, x + width - 24 - w - 18, y, "<", HB_WHITE, 256U, 20);
                (void)hb_text(&hb_mid, x + width - 16, y, ">", HB_WHITE, 256U, 20);
            }
            room -= w + 44;
        }
        if (lit && hb_width(&hb_mid, name) > room) cut = 1, chosen_name = name;
        (void)hb_text(&hb_mid, x + 14, y, name, lit ? HB_WHITE : HB_INK, alpha, room);
    }
    if (search) {
        if (search_length && !search_count)
            (void)hb_text(&hb_mid, x + 14, top, menu_word[WORD_NO_MATCH], HB_DIM, 256U, 500);
        hb_search_keys(80, tone);
    } else if (count > shown) {
        int room = (int)shown * HB_ROW_STEP - 8, size = room * (int)shown / (int)count;
        if (size < 12) size = 12;
        hb_round(x + width + 6, top - 16, 6, room, 3, tone, tone, 50U);
        hb_round(x + width + 6, top - 16 + (room - size) * (int)first / (int)(count - shown), 6, size, 3,
                 tone, tone, 256U);
    }
    note = view == VIEW_CHOICES ? choices_note() : search ? 0 : selected_note();
    {
        u32 item = view == VIEW_CHOICES || view == VIEW_ADD || chosen >= count ? ITEM_NONE
                                                                               : item_on_row(chosen);
        if (!note && item < ITEM_MEDIA && view != VIEW_GAMES && !search)
            note = catalog_system_name(catalog_entry_system(item));
    }
    if (!search) {
        int number = 0;
        if (chosen < count) {
            char at[24];
            u32 length = append_number(at, 0U, chosen + 1U);
            at[length++] = '/';
            length = append_number(at, length, count);
            at[length] = 0;
            number = hb_width(&hb_small, at);
            (void)hb_text(&hb_small, x + width - number, 392, at, HB_DIM, 256U, 100);
        }
        if (pending_launch.kind != PENDING_LAUNCH_NONE) hb_waiting(x + 4, 392, width - number - 20);
        else if (cut) /* a long name in full, so far as two small lines go */
            {
                char line[96];
                u32 length = 0U, fit = 0U;
                int w = 0, limit = width - number - 24;
                while (chosen_name[length] && length + 1U < sizeof(line) && !hb_coded(chosen_name)) {
                    w += hb_glyph_of(&hb_small, chosen_name[length])->advance;
                    if (w > limit) break;
                    line[length] = chosen_name[length];
                    length++;
                    if (chosen_name[length] == ' ') fit = length;
                }
                if (!chosen_name[length] || !fit) fit = length;
                line[fit] = 0;
                (void)hb_text(&hb_small, x + 4, chosen_name[fit] ? 382 : 392, line, HB_INK, 256U, limit + 8);
                if (chosen_name[fit])
                    (void)hb_text(&hb_small, x + 4, 402, chosen_name + fit + (chosen_name[fit] == ' '),
                                  HB_INK, 256U, limit);
            }
        else if (note) (void)hb_text(&hb_small, x + 4, 392, note, HB_DIM, 256U, width - number - 20);
    }
    hb_hints(x, 450, search ? 690 : 700, level);
    if (search) return;
    /* Beside the card: the root's charm, and the game's picture or the root's name. */
    hb_link(602, 4, 8, 3);
    hb_piece_draw(&hb_piece[HB_SIDE]);
    struct look_lines told;
    if (view == VIEW_ADD || !look_lines(&told, in_small)) told.who[0] = told.what[0] = 0;
    int cy = told.who[0] ? 278 : 302, at = 318;
    if (hb_pictured()) {
        hb_picture(602, cy);
        at = cy + (int)picture_height / 2 + 26;
    } else {
        char name[48];
        hb_centred(&hb_head, 602, 214, hb_title(menu_node[root].label, name, sizeof(name)), tone,
                   256U, 200);
    }
    if (told.who[0]) hb_centred(&hb_small, 602, at, told.who, HB_INK, 256U, 210);
    if (told.what[0]) hb_centred(&hb_small, 602, at + 22, told.what, HB_DIM, 256U, 210);
}

/* The hummingbird, and the battery beside a little heart. */
BAR_PUT(hummingbird_mark_put, hb_fill(x, y, 1, 1, colour, share))

static void hb_status(void) {
    char text[8];
    u32 length, tone = charging_state == 1 ? 0x17825aU : HB_INK;
    struct hb_piece bird = {360, 6, 0, HB_CHARM_BIRD, 0, 1, 0.0f, 0.0f, 0U, 0.0f, {0, 0, 0, 0}};
    hb_hang(&bird, 0, 0, 0, 0);
    int x = 700;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        x -= hb_width(&hb_small, text);
        (void)hb_text(&hb_small, x, 24, text, tone, 256U, 60);
        x -= 8;
    }
    (void)draw_bar_smooth(hummingbird_mark_put, x, 15, HB_INK, BAR_REGULAR);
}

/* ---- the frame ---- */

static void hb_show(struct hb_box box) {
    u32 none = 0U;
    box.x0 &= ~3, box.x1 = (box.x1 + 3) & ~3;
    (void)sys_ioctl(fb_fd, HB_VSYNC, &none);
    BIRD_PROFILE_RECTANGLE(box.x0, box.y0, box.x1 - box.x0, box.y1 - box.y0);
    for (int y = box.y0; y < box.y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(const void *)(hb_back + y * HW + box.x0);
        volatile xrgb_quad *to =
            (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE + (u64)(u32)box.x0 * 4U);
        int n = (box.x1 - box.x0) / 4;
        /* The back buffer is separate. Keep the same ordered volatile
         * four-pixel stores, without a branch for each one. */
        for (; n >= 4; n -= 4, from += 4, to += 4) {
            xrgb_quad a = from[0], b = from[1], c = from[2], d = from[3];
            to[0] = a; to[1] = b; to[2] = c; to[3] = d;
        }
        for (; n; n--) *to++ = *from++;
    }
    framebuffer_barrier();
}

/* The whole scene, as far as it is inside box. */
static void hb_compose(struct hb_box box) {
    volatile u8 *display = fb;
    u32 root, level;
    (void)hb_where(&root, &level);
#ifdef HB_WHOLE
    box = hb_full; /* the check of the rectangles: the same film (test-hummingbird.sh) */
#endif
    box.x0 &= ~3, box.x1 = (box.x1 + 3) & ~3;
    hb_clip = box;
    hb_paper();
    fb = (volatile u8 *)hb_back;
    if (!level) {
        hb_home();
        hb_status();
        hb_hints(322, 450, 700, 0);
    } else {
        hb_list(root, (int)level);
    }
    fb = display;
    hb_show(box);
}

/* ---- movement ---- */

static void hb_grow(struct hb_box *box, struct hb_box add) {
    if (add.x0 < box->x0) box->x0 = add.x0 < 0 ? 0 : add.x0;
    if (add.y0 < box->y0) box->y0 = add.y0 < 0 ? 0 : add.y0;
    if (add.x1 > box->x1) box->x1 = add.x1 > HW ? HW : add.x1;
    if (add.y1 > box->y1) box->y1 = add.y1 > HH ? HH : add.y1;
}

/* A push that reaches a charm after delay ms. */
static void hb_push(struct hb_piece *p, float speed, u32 delay, u64 now) {
    p->push = speed;
    p->from = now + delay;
}

static void hb_rest(void) {
    for (u32 i = 0U; i < HB_PIECES; i++) hb_piece[i].angle = hb_piece[i].speed = hb_piece[i].push = 0.0f;
    hb_moving = 0;
    hb_began_ms = 0U;
}

/* Each charm is a weight on a thread: pulled back by its angle, slowed by the
 * air, and set at rest once it can no longer be seen to move. */
static void hb_swing(u64 now) {
    u32 passed = (u32)(now - hb_last_ms);
    int moving = 0;
    if (passed > 48U) passed = 48U;
    hb_last_ms = now;
    for (u32 i = 0U; i < HB_PIECES; i++) {
        struct hb_piece *p = &hb_piece[i];
        float rate = p->large ? 7.6f : 9.8f;
        if (p->push != 0.0f && now >= p->from) {
            p->speed += p->push;
            p->push = 0.0f;
            if (p->speed > 3.2f) p->speed = 3.2f;
            if (p->speed < -3.2f) p->speed = -3.2f;
        }
        for (u32 left = passed; left;) {
            u32 step = left < 4U ? left : 4U;
            float dt = (float)step * 0.001f;
            p->speed -= (rate * rate * p->angle + 0.32f * rate * p->speed) * dt;
            p->angle += p->speed * dt;
            left -= step;
        }
        if (p->angle < 0.007f && p->angle > -0.007f && p->speed < 0.07f && p->speed > -0.07f)
            p->angle = p->speed = 0.0f;
        if (p->angle != 0.0f || p->speed != 0.0f || p->push != 0.0f) moving = 1;
    }
    hb_moving = moving;
    if (!moving) hb_began_ms = 0U;
}

/* Where every charm hangs, from what the menu shows now. */
static void hb_arrange(u32 root, u32 level, u32 tile) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = hb_tiles(row, &muted);
    if (count > HB_TILES) count = HB_TILES;
    /* Fewer charms hang further apart. */
    int step = count > 1U ? 540 / (int)(count - 1U) : 0, room = 0;
    if (step > 88) step = 88;
    room = step + 80 > 158 ? 158 : step + 80;
    if (count == HB_TILES) step = 70, room = 148;
    int x = count ? 360 - (step * (int)(count - 1U) + room) / 2 : 0;
    for (u32 i = 0U; i < HB_TILES; i++) {
        struct hb_piece *p = &hb_piece[i];
        int large = i == tile;
        p->live = !level && i < count;
        if (i >= count) continue;
        p->large = (u8)large;
        p->charm = hb_root_of(row[i]).charm;
        p->x = x + (large ? room : step) / 2;
        p->y = hb_chain_y(p->x);
        p->ring = large ? 20 : i & 1U ? 34 : 10;
        x += large ? room : step;
    }
    struct hb_piece *side = &hb_piece[HB_SIDE];
    side->live = level && view != VIEW_SEARCH;
    side->large = 1;
    side->charm = hb_root_of(root).charm;
    side->x = 602, side->y = 4, side->ring = 40;
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u32 root, level;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    u32 tile = hb_where(&root, &level);
    u32 place = view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : menu_page;
    int may = HB_SWING && hb_shown && look_may_animate() && !saver && !menu_dim_level;
    int moved = hb_shown && (view != hb_was.view || place != hb_was.place || level != hb_was.level ||
                             (level ? selection != hb_was.chosen : tile != hb_was.tile));
    hb_arrange(root, level, tile);
    if (!may) hb_rest();
    else if (moved) {
        if (!hb_moving) hb_last_ms = now;
        if (!level && !hb_was.level) {
            /* Along the bracelet: the charms lag behind, one after another. */
            u8 row[MENU_ROWS_MAX];
            u32 muted, count = hb_tiles(row, &muted);
            int way = tile > hb_was.tile ? 1 : -1;
            if (tile + 1U == count && hb_was.tile == 0U) way = -1;
            if (tile == 0U && hb_was.tile + 1U == count) way = 1;
            for (u32 i = 0U; i < count && i < HB_TILES; i++) {
                u32 far = i > tile ? i - tile : tile - i;
                float speed = i == tile ? 2.6f : i == hb_was.tile ? 1.8f : far < 5U ? 1.5f / (float)far : 0.0f;
                if (speed != 0.0f) hb_push(&hb_piece[i], (float)way * speed, far * 34U, now);
            }
            /* The first frame already shows it leaning. */
            if (tile < HB_TILES) hb_piece[tile].angle = (float)way * 0.08f;
            hb_began_ms = now;
        } else if (!level) {
            u32 at = tile < HB_TILES ? tile : 0U;
            hb_push(&hb_piece[at], 1.8f, 0U, now);
        } else {
            int down = level != hb_was.level ? level > hb_was.level : selection > hb_was.chosen;
            float speed = level != hb_was.level ? 2.2f : 0.9f;
            hb_push(&hb_piece[HB_SIDE], down ? speed : -speed, 0U, now);
        }
        hb_moving = 1;
    }
    if (hb_moving) hb_swing(now);
    hb_was.view = view, hb_was.page = menu_page, hb_was.place = place, hb_was.level = level;
    hb_was.chosen = selection, hb_was.tile = tile;
    hb_compose(hb_full);
    hb_shown = 1;
    hb_next_ms = boot_ms() + HB_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the pearl paper. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd < 0) {
        hb_clip = hb_full;
        hb_paper();
        hb_show(hb_full);
    }
    pending_render_invalid = 0U;
    return 1;
}

/* Nothing waits for a swing to end: every press acts at once and pushes the
 * charms from wherever they are. */
static void look_input(void) {}

/* The d-pad at the top: along the bracelet, and round at its ends. */
static int look_press(u32 code, int *redraw) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, next;
    int way = code == BTN_DPAD_LEFT || code == BTN_DPAD_UP ? -1
              : code == BTN_DPAD_RIGHT || code == BTN_DPAD_DOWN ? 1 : 0;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !way) return 0;
    count = hb_tiles(row, &muted);
    if (count > HB_TILES) count = HB_TILES;
    if (selection >= count || count < 2U) return 1;
    next = (selection + count + (u32)way) % count;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[next]);
    *redraw = 1;
    chime('1');
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!hb_moving) return timeout_ms;
    wait = hb_next_ms > now ? hb_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame of the swing, when it is due: only where the charms were and are. */
static void look_service(void) {
    u64 now = boot_ms();
    struct hb_box box = {HW, HH, 0, 0};
    (void)look_hold_over(now); /* nothing moves by itself: nothing to draw */
    if (!hb_moving || now < hb_next_ms) return;
    hb_next_ms = now + HB_FRAME_MS;
    if (saver || menu_dim_level) hb_rest();
    float was[HB_PIECES];
    for (u32 i = 0U; i < HB_PIECES; i++) was[i] = hb_piece[i].angle;
    int sparkle = hb_began_ms != 0U;
    if (hb_moving) hb_swing(now);
    for (u32 i = 0U; i < HB_PIECES; i++) {
        struct hb_piece *p = &hb_piece[i];
        if (!p->live || (p->angle == was[i] && !(sparkle && i == hb_was.tile))) continue;
        hb_grow(&box, p->drawn);
        hb_grow(&box, hb_bounds(p));
    }
    if (box.x1 > box.x0 && box.y1 > box.y0) hb_compose(box);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void hb_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        hb_fill(x0 + in, y, x1 - x0 - 2 * in, 1, tone, 256U);
    }
}

/* A chain down the side with a charm for each line; the chosen charm is gold. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 24;
    hb_clip = (struct hb_box){0, 0, HW, HH};
    hb_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0xc9a0e0U);
    hb_slab(x0, top, x1, bottom, r, 0xfbeaf7U);
    for (int y = top + 62; y < top + 82 + (v->count - 1) * 46; y += 9)
        hb_slab(x0 + 23, y, x0 + 29, y + 7, 3, 0xb9a0c8U);
    (void)hb_text(&hb_big, x0 + 26, top + 30, v->title, HB_INK, 256U, 220);
    if (v->battery[0])
        (void)hb_text(&hb_small, x1 - 26 - hb_width(&hb_small, v->battery), top + 30, v->battery, HB_DIM, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? HB_WHITE : HB_INK;
        if (lit) hb_slab(x0 + 36, mid - 21, x1 - 18, mid + 21, 20, 0xc2407fU);
        hb_slab(x0 + 17, mid - 9, x0 + 35, mid + 9, 9, lit ? 0xf2b53cU : 0x8a6aa8U);
        hb_slab(x0 + 22, mid - 4, x0 + 30, mid + 4, 4, 0xfbeaf7U);
        if (row == v->light) {
            (void)hb_text(&hb_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= hb_width(&hb_mid, v->value);
            (void)hb_text(&hb_mid, end, mid, v->value, tone, 256U, 90);
            (void)hb_text(&hb_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)hb_text(&hb_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = hb_text(&hb_small, x, y, "A ", 0xc2407fU, 256U, 40) + 8;
    x = hb_text(&hb_small, x, y, v->open, HB_DIM, 256U, 130) + 24;
    x = hb_text(&hb_small, x, y, "B ", 0xc2407fU, 256U, 40) + 8;
    (void)hb_text(&hb_small, x, y, v->back, HB_DIM, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(hb_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(hb_back);
    hb_centred(&hb_big, 360, 250, goodbye_title(), HB_INK, 256U, 600);
    goodbye_give(hb_back);
}
#endif
