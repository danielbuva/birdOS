/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Fantail: the menu as a fan of paint swatches on one rivet
 * (apps/fantail/README.md). On Home the nine roots are nine colours, spread and
 * always in the same places. Inside one, the rows are strips of its colour: Up
 * and Down swing the fan so that the chosen strip lies flat, and A spreads a new
 * fan from it. Nothing wakes at rest.
 *
 * A strip is drawn flat, once, and turned onto the screen; only the screen lines
 * that differ from the last frame are written. Built only as a look; part of
 * bird-launcher.c. All drawing is our own; the letters and icons are xmbird's
 * generated tables. */

#define INK_PAPER 0x2b2926U
#define INK_TEXT 0xf7f4eeU
#define INK_SOFT 0xa49e93U
#define INK_BACK 0x191816U
#include "draw.h"

#define FRX 34              /* the rivet */
#define FRY 244
#define FLEN 436            /* a strip, from the rivet */
#define FPULL 16            /* further out for the chosen one */
#define FHIGH 46
#define FCHOSEN 58
#define FSTEP 0.1396f       /* between two strips: 8 degrees */
#define FREACH 4            /* strips on each side of the chosen one */
#define FSLOTS 10
#define FSW (FLEN + FPULL + 40)
#define FSH (FCHOSEN + 2)   /* a clear line above and below, for the edges */
#define FBOARD 490
#ifndef FSWING_MS
#define FSWING_MS 110U      /* 0: every press cuts */
#endif
#ifndef FOPEN_MS
#define FOPEN_MS 150U
#endif
#define FFRAME_MS 16U
#define FWHITE 0xfffdf7U

struct ft_slot {
    u64 key;
    u32 age;
    int width, high;                /* of the strip itself */
    u32 px[FSW * FSH];              /* 0xAARRGGBB, clear around the card */
};
static struct ft_slot ft_slot[FSLOTS];
static u32 ft_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
#define FPICTURE 204                /* the widest picture that stands clear of the fan */
/* A sheet and a picture are never drawn in the same frame. */
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];             /* the game's picture at its own size */
} ft_scratch;
/* The list whose games have shown a picture: a row that waits for its own
 * shows an empty card, not the icon for a moment. */
static u32 ft_pictured;
static u32 ft_frame;

static struct {
    int shown, flip;
    u32 view, page, place, level, chosen;
    int spin, open;                 /* in 1/256, as last drawn */
    int from_spin, from_open;
    u64 started, next, foot;
} ft_at;

/* ---- one strip, flat ---- */

/* Clear corners of a flat card. */
static void ft_round(u32 *px, int w, int h, int r) {
    for (int y = 0; y < h; y++) {
        int d = y < r ? r - y : h - 1 - y < r ? y - (h - 1 - r) : 0;
        int in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        for (int x = 0; x < in; x++) px[y * FSW + x] = 0, px[y * FSW + w - 1 - x] = 0;
    }
}

struct ft_row {
    const char *name, *value;
    u32 hue, number, lit, muted, star, chevrons, leads, icon, low;
};

/* The strip for a row: a white end at the rivet with its number, then the
 * colour with its name. Drawn only when what is on it has changed. */
static struct ft_slot *ft_strip(const struct ft_row *r) {
    struct ft_slot *old = &ft_slot[0];
    u32 facts[9] = {r->hue, r->number, r->lit, r->muted, r->star, r->chevrons, r->leads, r->icon, r->low};
    u64 key = ink_hash(1469598103934665603UL, facts, sizeof(facts));
    int high = r->lit ? FCHOSEN : FHIGH, wide = FLEN + (r->lit ? FPULL : 0);
    u32 tone, ink, shade = r->number % 3U;
    u32 *px;
    int y, x, right;
    key = ink_hash_text(ink_hash_text(key, r->name), r->value) | 1U;
    for (u32 i = 0U; i < FSLOTS; i++) {
        if (ft_slot[i].key == key) {
            ft_slot[i].age = ft_frame;
            return &ft_slot[i];
        }
        if (ft_slot[i].age < old->age) old = &ft_slot[i];
    }
    old->key = key, old->age = ft_frame, old->width = wide, old->high = high;
    px = old->px;
    ink_into(px, FSW, FSH);
    for (int i = 0; i < FSW * FSH; i++) px[i] = 0U;
    px += FSW; /* below the clear line */
    ink_to = px, ink_h = high, ink_end = high;
    tone = r->lit ? r->hue : ink_mix(r->hue, FWHITE, 150U + shade * 24U);
    if (r->muted) tone = ink_mix(tone, 0x9b968cU, 190U);
    ink = r->lit ? FWHITE : r->muted ? 0x5f5b54U : 0x221f1bU;
    ink_fill(0, 0, wide, high, FWHITE, 256U);
    ink_fill(92, 3, wide - 3, high - 3, tone, 256U);
    ink_fill(0, high - 1, wide, high, 0xb9b3a6U, 256U);
    /* Where the neighbours' strips do not cover it. */
    y = r->lit ? high / 2 : r->low ? high - 16 : 15;
    x = r->lit ? 116 : 204;
    right = wide - 14;
    if (r->number) {
        char digits[12];
        u32 n = append_number(digits, 0U, r->number);
        digits[n] = 0;
        (void)ink_text(&ink_small, 84 - ink_width(&ink_small, digits), y, digits, 0x8a8478U, 60);
    }
    if (r->leads) {
        /* It opens another fan. */
        for (int i = 0; i < 7; i++) {
            ink_fill(right - 8 + i, y - 7 + i, right - 5 + i, y - 6 + i, ink, 256U);
            ink_fill(right - 8 + i, y + 6 - i, right - 5 + i, y + 7 - i, ink, 256U);
        }
        right -= 20;
    }
    if (r->value) {
        int width = ink_width(&ink_mid, r->value);
        if (width > 150) width = 150;
        if (r->chevrons) {
            (void)ink_text(&ink_mid, right - 12, y, ">", ink, 16);
            (void)ink_text(&ink_mid, right - 32 - width, y, "<", ink, 16);
            right -= 16;
        }
        (void)ink_text(&ink_mid, right - width, y, r->value, ink, width + 4);
        right -= width + (r->chevrons ? 28 : 14);
    }
    if (r->lit) {
        ink_icon(x + 14, y, r->icon, 30, ink);
        x += 42;
        int end = ink_text(&ink_big, x, y, r->name, ink, right - x - (r->star ? 28 : 0));
        if (r->star) ink_icon(end + 18, y, XI_STAR, 20, 0xffe27aU);
    } else {
        int end = ink_text(&ink_mid, x, y, r->name, ink, right - x - (r->star ? 24 : 0));
        if (r->star) ink_icon(end + 14, y, XI_STAR, 15, ink);
    }
    ft_round(px, wide, high, 9);
    /* What was drawn on the card is solid. */
    typedef u32 ft_quad __attribute__((vector_size(16), aligned(4), may_alias));
    for (int i = 0; i < FSW * high; i += 4) {
        ft_quad v = *(const ft_quad *)(px + i);
        *(ft_quad *)(px + i) = v | ((v != (ft_quad){0, 0, 0, 0}) & 0xff000000U);
    }
    return old;
}

/* ---- turned onto the screen ---- */

static void ft_sincos(float a, float *s, float *c) {
    float q = a * a;
    *s = a * (1.0f - q / 6.0f * (1.0f - q / 20.0f * (1.0f - q / 42.0f)));
    *c = 1.0f - q / 2.0f * (1.0f - q / 12.0f * (1.0f - q / 30.0f * (1.0f - q / 56.0f)));
}

/* The strip's centre line leaves the rivet at `angle`, downwards if positive.
 * shadow: only the band its shadow shows in, along the lower edge. rough: one
 * sample a pixel, for a frame that is moving. */
/* Intersect a row's exact fixed-point samples with an inclusive-low,
 * exclusive-high source range. An affine coordinate is monotonic, so all
 * samples between valid endpoints are valid too. */
static void ft_range(int value, int delta, int low, int high, int *first, int *last) {
    if (*first >= *last) return;
    long a = (long)value + (long)delta * *first;
    long b = (long)value + (long)delta * (*last - 1);
    if (a >= low && a < high && b >= low && b < high) return;
    if (delta == 0) { *last = *first; return; }
    long from = *first, to = *last;
    if (delta > 0) {
        if (b < low || a >= high) { *last = *first; return; }
        if (a < low) from += (low - a + delta - 1) / delta;
        if (b >= high) to -= (b - high) / delta + 1;
    } else {
        long step = -(long)delta;
        if (b >= high || a < low) { *last = *first; return; }
        if (a >= high) from += (a - high) / step + 1;
        if (b < low) to -= (low - b + step - 1) / step;
    }
    *first = (int)from;
    *last = (int)to;
}

static void ft_turn(u32 *to, const struct ft_slot *slot, float angle, int shadow, int rough) {
    float s, c;
    int w = slot->width, h = slot->high + 2;
    float half = (float)h * 0.5f;
    float ys[4], lo, hi;
    ft_sincos(angle, &s, &c);
    ys[0] = -half * c, ys[1] = half * c, ys[2] = (float)w * s - half * c, ys[3] = (float)w * s + half * c;
    lo = hi = ys[0];
    for (int i = 1; i < 4; i++) {
        if (ys[i] < lo) lo = ys[i];
        if (ys[i] > hi) hi = ys[i];
    }
    int y0 = FRY + (int)lo - 1, y1 = FRY + (int)hi + 2;
    if (shadow) y0 += 5, y1 += 5;
    if (y0 < 0) y0 = 0;
    if (y1 > INK_FOOT) y1 = INK_FOOT;
    int du = (int)(c * 65536.0f), dv = (int)(-s * 65536.0f);
    for (int y = y0; y < y1; y++) {
        float dy = (float)(y - FRY - (shadow ? 5 : 0)) + 0.5f;
        /* The piece of this line that lies on the strip: 0 <= u < w, 0 <= v < h. */
        float from = -40.0f, till = 520.0f;
        float u0 = dy * s, v0 = dy * c + half; /* at dx = 0: u = u0 + dx c, v = v0 - dx s */
        float vmin = shadow ? (float)(h - 8) : 0.0f, vmax = (float)(h - 1);
        if (c > 0.01f) {
            float a = -u0 / c, b = ((float)w - 1.0f - u0) / c;
            if (a > from) from = a;
            if (b < till) till = b;
        }
        if (s > 0.001f || s < -0.001f) {
            float a = (v0 - vmin) / s, b = (v0 - vmax) / s;
            float l = a < b ? a : b, r = a < b ? b : a;
            if (l > from) from = l;
            if (r < till) till = r;
        } else if (v0 < vmin || v0 >= vmax) {
            continue;
        }
        int x0 = FRX + (int)from, x1 = FRX + (int)till + 2;
        if (x0 < 0) x0 = 0;
        if (x1 > INK_SW) x1 = INK_SW;
        if (x0 >= x1) continue;
        float dx = (float)(x0 - FRX) + 0.5f;
        int u = (int)((u0 + dx * c - 0.5f) * 65536.0f), v = (int)((v0 - dx * s - 0.5f) * 65536.0f);
        u32 *out = to + y * INK_SW;
        int first = 0, last = x1 - x0;
        if (shadow) {
            ft_range(u, du, 0, (w - 4) * 65536, &first, &last);
            ft_range(v, dv, (h - 8) * 65536, (h - 2) * 65536, &first, &last);
            for (int x = x0 + first; x < x0 + last; x++)
                out[x] = (out[x] >> 1 & 0x7f7f7fU) + (out[x] >> 2 & 0x3f3f3fU);
            continue;
        }
        int offset = rough ? 32768 : 0;
        ft_range(u + offset, du, 0, (w - !rough) * 65536, &first, &last);
        ft_range(v + offset, dv, 0, (h - !rough) * 65536, &first, &last);
        if (first >= last) continue;
        u += du * first; v += dv * first;
        x1 = x0 + last; x0 += first;
        if (rough) {
            for (int x = x0; x < x1; x++, u += du, v += dv) {
                int iu = (u + 32768) >> 16, iv = (v + 32768) >> 16;
                u32 a = slot->px[iv * FSW + iu];
                if (a) out[x] = a & 0xffffffU;
            }
            continue;
        }
        for (int x = x0; x < x1; x++, u += du, v += dv) {
            int iu = u >> 16, iv = v >> 16;
            const u32 *p = slot->px + iv * FSW + iu;
            u32 a = p[0], b = p[1], d = p[FSW], e = p[FSW + 1];
            /* Inside the card: four alike, no mixing. */
            if (a == b && a == d && a == e) {
                if (a) out[x] = a & 0xffffffU;
                continue;
            }
            u32 fu = (u32)(u >> 8) & 255U, fv = (u32)(v >> 8) & 255U;
            u32 wa = (256U - fu) * (256U - fv) >> 8, wb = fu * (256U - fv) >> 8;
            u32 wd = (256U - fu) * fv >> 8, we = 256U - wa - wb - wd;
            if ((a & b & d & e) >> 24) {
                u32 rb = (a & 0xff00ffU) * wa + (b & 0xff00ffU) * wb +
                         (d & 0xff00ffU) * wd + (e & 0xff00ffU) * we;
                u32 g = (a & 0xff00U) * wa + (b & 0xff00U) * wb +
                        (d & 0xff00U) * wd + (e & 0xff00U) * we;
                out[x] = ((rb >> 8) & 0xff00ffU) | ((g >> 8) & 0xff00U);
                continue;
            }
            u32 wsa = (a >> 24) ? wa : 0U, wsb = (b >> 24) ? wb : 0U;
            u32 wsd = (d >> 24) ? wd : 0U, wse = (e >> 24) ? we : 0U;
            u32 cover = wsa + wsb + wsd + wse;
            if (!cover) continue;
            u32 r = ((a >> 16 & 255U) * wsa + (b >> 16 & 255U) * wsb + (d >> 16 & 255U) * wsd +
                     (e >> 16 & 255U) * wse) / cover;
            u32 g = ((a >> 8 & 255U) * wsa + (b >> 8 & 255U) * wsb + (d >> 8 & 255U) * wsd +
                     (e >> 8 & 255U) * wse) / cover;
            u32 bl = ((a & 255U) * wsa + (b & 255U) * wsb + (d & 255U) * wsd + (e & 255U) * wse) / cover;
            out[x] = ink_mix(out[x], r << 16 | g << 8 | bl, cover);
        }
    }
}

/* ---- the fan ---- */

static int ft_leads(u32 item) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 kind = menu_node[item & ITEM_INDEX].kind;
        return kind == MENU_KIND_PAGE || kind == MENU_KIND_LIST;
    }
    return item >= ITEM_SYSTEM;
}

/* The strip of a row of the view, `lit` or not, below the chosen one or not. */
static struct ft_slot *ft_row_strip(u32 row, u32 hue, int lit, int low, int home) {
    char small[96], value_words[64];
    struct ft_row r = {0};
    u32 item = item_on_row(row);
    const char *name = item_name(item), *value = 0;
    if (!name) return 0;
    r.muted = view == VIEW_MENU && row_is_muted(row);
    value = ink_row_value(item, &name);
    r.star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, small, sizeof(small));
    else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, small, sizeof(small));
    else name = ink_system(name, small, sizeof(small));
    r.name = name;
    r.value = value ? ink_title(value, value_words, sizeof(value_words)) : 0;
    r.hue = home ? ink_hue(item & ITEM_INDEX) : hue;
    r.number = home ? 0U : row + 1U;
    r.lit = (u32)lit, r.low = (u32)low;
    r.chevrons = lit && value && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
    r.leads = !home && ft_leads(item);
    r.icon = ink_item_icon(item);
    return ft_strip(&r);
}

/* spin: how far the fan still is from its place, in 1/256 of a strip.
 * open: how far it is spread, 256: all the way. */
static void ft_fan(u32 *to, u32 hue, int home, int spin, int open) {
    /* While it moves, the edges are rough; where it stops, they are smooth. */
    int rough = spin != 0 || open != 256;
    u32 count = current_count();
    float spread = FSTEP * (float)open / 256.0f;
    int rows[FSLOTS + 1], n = 0, chosen = (int)selection;
    if (!count) return;
    if (home && count > 9U) count = 9U;
    /* From the furthest to the chosen one, which lies on top. */
    for (int off = home ? 8 : FREACH; off > 0; off--) {
        if (chosen - off >= 0 && n < FSLOTS - 1) rows[n++] = chosen - off;
        if (chosen + off < (int)count && n < FSLOTS - 1) rows[n++] = chosen + off;
    }
    rows[n++] = chosen;
    for (int i = 0; i < n; i++) {
        int row = rows[i], lit = row == chosen, low = row > chosen;
        float angle;
        struct ft_slot *slot;
        /* On Home every colour keeps its place; a list swings. */
        if (home) angle = (float)(row - (int)(count - 1U) / 2) * spread;
        else angle = ((float)(row - chosen) + (float)spin / 256.0f) * spread;
        slot = ft_row_strip((u32)row, hue, lit, home ? row > chosen : low, home);
        if (!slot) continue;
        ft_turn(to, slot, angle, 1, 0);
        ft_turn(to, slot, angle, 0, rough || angle == 0.0f);
    }
}

static void ft_rivet(u32 hue) {
    ink_disc(FRX + 12, FRY, 17.0f, 0x6d685fU);
    ink_disc(FRX + 12, FRY, 15.0f, 0xd9d4c8U);
    ink_disc(FRX + 12, FRY, 7.0f, hue);
    ink_disc(FRX + 9, FRY - 4, 3.0f, FWHITE);
}

/* What stands beside the fan: the picture, or what opens from here. */
static void ft_board(u32 hue) {
    u32 count = current_count(), item = count ? item_on_row(selection) : ITEM_NONE;
    int x = FBOARD, w = INK_SW - FBOARD - 8;
    char words[96], small[48];
    if (item == ITEM_NONE || !item_name(item)) return;
    struct look_lines details;
    if (ink_details(&details))
        ink_details_centred(&details, &ink_small, x + w / 2, FRY + 150, w, INK_TEXT, INK_SOFT);
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) {
        int wide = (int)picture_width, high = (int)picture_height;
        art_draw(ft_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
        if (wide > FPICTURE) high = high * FPICTURE / wide, wide = FPICTURE;
        int px = x + (w - wide) / 2, py = FRY - high / 2 - 10;
        ink_box(px - 8, py - 8, px + wide + 8, py + high + 30, 6, FWHITE);
        /* Shrunk by taking the nearest four and halving twice. */
        u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
        for (int y = 0; y < high; y++) {
            u32 v = (u32)y * sy;
            u32 up = v >> 16, down = up + (wide < (int)picture_width && up + 1U < picture_height);
            for (int at = 0; at < wide; at++) {
                u32 u = (u32)at * sx >> 16;
                u32 next = u + (wide < (int)picture_width && u + 1U < picture_width);
                ink_to[(py + y) * ink_w + px + at] =
                    ink_mix(ink_mix(ft_scratch.art[up * picture_width + u], ft_scratch.art[up * picture_width + next], 128U),
                            ink_mix(ft_scratch.art[down * picture_width + u], ft_scratch.art[down * picture_width + next], 128U),
                            128U);
            }
        }
        ink_fill(px, py + high + 12, px + 40, py + high + 20, hue, 256U);
        ft_pictured = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
    } else if (item < ITEM_MEDIA && view_takes_pictures() && picture_item != item &&
               ft_pictured == (view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U))) {
        ink_box(x + 10, FRY - 122, x + w - 10, FRY + 122, 6, FWHITE);
        ink_fill(x + 18, FRY - 114, x + w - 18, FRY + 94, 0xe9e5daU, 256U);
        ink_fill(x + 18, FRY + 104, x + 58, FRY + 112, hue, 256U);
    } else {
        const struct menu_node *node = 0;
        u32 behind_count = 0U, muted = 0U;
        u8 behind[MENU_ROWS_MAX];
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
        if (node && node->kind == MENU_KIND_PAGE)
            behind_count = menu_page_rows(item & ITEM_INDEX, behind, &muted);
        else if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
                 list_known(node->target))
            behind_count = list_count(node->target);
        if (node && node->kind == MENU_KIND_PAGE && behind_count) {
            /* Its strips, still closed, before you open them. */
            int n = behind_count > 9U ? 9 : (int)behind_count, y = FRY - n * 17;
            for (int i = 0; i < n; i++, y += 34) {
                ink_box(x + 8, y + 2, x + w - 8, y + 32, 7, FWHITE);
                ink_fill(x + 12, y + 6, x + 34, y + 28,
                         ink_mix(hue, FWHITE, 40U + (u32)(i % 3) * 50U), 256U);
                (void)ink_text(&ink_small, x + 44, y + 17,
                               ink_title(menu_node[behind[i]].label, words, sizeof(words)), 0x221f1bU,
                               w - 58);
            }
        } else {
            ink_box(x + 24, FRY - 112, x + w - 24, FRY + 112, 12, FWHITE);
            ink_box(x + 34, FRY - 102, x + w - 34, FRY + 44, 8, hue);
            ink_icon(x + w / 2, FRY - 29, ink_item_icon(item), 80, FWHITE);
            if (behind_count) {
                u32 n = append_number(small, 0U, behind_count);
                small[n] = 0;
                (void)ink_text(&ink_big, x + (w - ink_width(&ink_big, small)) / 2, FRY + 76, small,
                               0x221f1bU, w);
            } else if (item < ITEM_MEDIA) {
                const char *system = ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                                sizeof(words));
                const struct ink_font *font = ink_width(&ink_mid, system) > w - 60 ? &ink_small : &ink_mid;
                int width = ink_width(font, system);
                if (width > w - 56) width = w - 56;
                (void)ink_text(font, x + (w - width) / 2, FRY + 76, system, 0x221f1bU, width + 4);
            }
        }
    }
}

static void ft_header(u32 root, u32 level, u32 hue) {
    char words[96], crumb[64];
    u32 count = current_count(), length;
    int status = ink_status(INK_SW - 16, 24, INK_TEXT);
    (void)status;
    /* A sheet has its own heading. */
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) return;
    if (!level) {
        (void)ink_text(&ink_big, 18, 30, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)), INK_TEXT, 200);
        return;
    }
    if (level > 1U) {
        const char *s = ink_title(menu_node[root].label, crumb, sizeof(crumb));
        ink_box(18, 8, 30, 20, 3, hue);
        (void)ink_text(&ink_small, 38, 14, s, INK_SOFT, 260);
    }
    (void)ink_text(&ink_big, 18, level > 1U ? 42 : 30, ink_place(root, words, sizeof(words)),
                   INK_TEXT, 330);
    if (count > 1U + 2U * FREACH && view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD) {
        length = append_number(words, 0U, selection + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, count);
        words[length] = 0;
        (void)ink_text(&ink_small, INK_SW - 16 - ink_width(&ink_small, words), 52, words, INK_SOFT, 120);
    }
}

/* The screen above the hints, into the buffer the screen does not hold. */
static void ft_compose(int spin, int open) {
    u32 *to = ft_back[!ft_at.flip];
    u32 root, level, hue;
    ink_where(&root, &level);
    hue = root ? ink_hue(root) : INK_TEXT;
    ft_frame++;
    ink_into(to, INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) {
        ink_sheet(ft_scratch.sheet, 384, hue);
        ink_into(to, INK_SW, INK_FOOT);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(52 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = ft_scratch.sheet[y * INK_W + x];
        ink_fill((INK_SW - INK_W) / 2, 48, (INK_SW + INK_W) / 2, 52, hue, 256U);
    } else {
        ft_fan(to, hue, !level, spin, open);
        ink_into(to, INK_SW, INK_FOOT);
        ft_rivet(hue);
        ft_board(hue);
        if (!current_count() && view != VIEW_MENU) {
            char words[48];
            (void)ink_text(&ink_mid, 120, FRY, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                           INK_SOFT, 300);
        }
        {
            const char *note = selected_note();
            if (note) {
                char words[96];
                const char *shown = ink_note(note, words, sizeof(words));
                int width = ink_width(&ink_small, shown);
                if (width > 320) width = 320;
                ink_box(INK_SW - width - 30, INK_FOOT - 34, INK_SW - 8, INK_FOOT - 6, 9, INK_BACK);
                (void)ink_text(&ink_small, INK_SW - width - 19, INK_FOOT - 20, shown, INK_TEXT, 320);
            }
        }
    }
    ft_header(root, level, hue);
}

static void ft_frame_at(u64 now) {
    int shown = ft_at.shown;
#ifdef FANTAIL_ALWAYS_WHOLE /* for the test: the same pictures, drawn anew */
    for (u32 i = 0U; i < FSLOTS; i++) ft_slot[i].key = 0U;
    shown = 0;
#endif
    int spin = 0, open = 256;
    u32 ms = ft_at.from_open < 256 ? FOPEN_MS : FSWING_MS;
    if (ft_at.started && now < ft_at.started + ms) {
        u32 t = (u32)(now - ft_at.started);
        spin = ink_ease(ft_at.from_spin, 0, t, ms);
        open = ink_ease(ft_at.from_open, 256, t, ms);
    } else {
        ft_at.started = 0U;
    }
    ft_at.spin = spin, ft_at.open = open;
    ft_compose(spin, open);
    ink_present(ft_back[!ft_at.flip], ft_back[ft_at.flip], shown);
    ft_at.flip = !ft_at.flip;
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = ft_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = ft_at.shown && view == ft_at.view && menu_page == ft_at.page && place == ft_at.place;
    if (same) {
        int by = (int)selection - (int)ft_at.chosen;
        /* A step or a page swings. A wrap or a letter jump cuts. */
        if (by && level) {
            if (may && by <= 8 && by >= -8) {
                if (by > 2) by = 2;
                if (by < -2) by = -2;
                ft_at.from_spin = ft_at.spin + by * 256;
                if (ft_at.from_spin > 512) ft_at.from_spin = 512;
                if (ft_at.from_spin < -512) ft_at.from_spin = -512;
                ft_at.from_open = 256;
                /* One step already, so the first frame shows the press. */
                ft_at.started = now - FFRAME_MS;
            } else {
                ft_at.started = 0U;
            }
        }
    } else {
        int sheet = view == VIEW_ADD || ft_at.view == VIEW_ADD || view == VIEW_CHOICES ||
                    ft_at.view == VIEW_CHOICES || view == VIEW_SEARCH;
        ft_at.from_spin = 0;
        ft_at.from_open = 48;
        ft_at.started = may && !sheet ? now - FFRAME_MS : 0U;
    }
    ft_at.view = view, ft_at.page = menu_page, ft_at.place = place, ft_at.level = level;
    ft_at.chosen = selection;
    ft_frame_at(now);
    ink_show_foot(&ft_at.foot, ft_at.shown, level);
    ft_at.shown = 1;
    ft_at.next = now + FFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the deck, closed. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(ft_back[1], INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    ink_box(FRX, FRY - 30, FRX + FLEN, FRY + 30, 10, FWHITE);
    ink_box(FRX + 92, FRY - 26, FRX + FLEN - 4, FRY + 26, 7, ink_hue(MENU_NODE_PLAY));
    ft_rivet(ink_hue(MENU_NODE_PLAY));
    ink_show(ft_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!ft_at.started || saver || menu_dim_level) return timeout_ms;
    wait = ft_at.next > now ? ft_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!ft_at.started || saver || menu_dim_level || now < ft_at.next) return;
    ft_at.next = now + FFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    ft_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* Paint swatches pinned by one rivet: each thing is a strip with a white end,
 * and the chosen one is pulled out further in its full colour. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0xc4483aU, 0x2d7f6eU, 0xb57a14U, 0x35639eU, 0x77498aU, 0x4f6d7aU};
    char text[64], digit[2];
    int h = 110 + v->count * 50, x0 = 150, x1 = 570, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0, top, x1, bottom, 20, 0x6d685fU);
    ink_box(x0 + 2, top + 2, x1 - 2, bottom - 2, 18, INK_PAPER);
    ink_text(&ink_big, x0 + 30, top + 32, v->title, INK_TEXT, 220);
    if (v->battery[0])
        ink_text(&ink_small, x1 - 28 - ink_width(&ink_small, v->battery), top + 32, v->battery, INK_SOFT, 80);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 50, lit = row == v->at, right = lit ? x1 - 14 : x1 - 46;
        u32 tone = lit ? hue[row] : ink_mix(hue[row], FWHITE, 160U);
        u32 ink = lit ? FWHITE : INK_BACK;
        ink_box(x0 + 26, mid - 22, right, mid + 22, 9, FWHITE);
        ink_box(x0 + 92, mid - 19, right - 3, mid + 19, 7, tone);
        digit[0] = (char)('1' + row), digit[1] = 0;
        ink_text(&ink_small, x0 + 68, mid, digit, 0x8a8478U, 20);
        ink_disc((float)(x0 + 46), (float)mid, lit ? 9.0f : 6.0f, 0x6d685fU);
        ink_disc((float)(x0 + 46), (float)mid, lit ? 7.0f : 4.0f, 0xd9d4c8U);
        ink_text(&ink_mid, x0 + 108, mid, ink_title(v->label[row], text, sizeof(text)), ink, 180);
        if (row == v->light) {
            int at = right - 6 - 16 - ink_width(&ink_small, v->value);
            ink_text(&ink_small, at, mid, v->value, ink, 80);
            ink_text(&ink_small, at - 16, mid, "<", ink, 20);
            ink_text(&ink_small, right - 6 - 10, mid, ">", ink, 20);
        }
    }
    int x = x0 + 30, y = bottom - 24;
    x = ink_text(&ink_small, x, y, "A  ", FWHITE, 40);
    x = ink_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 130) + 24;
    x = ink_text(&ink_small, x, y, "B  ", FWHITE, 40);
    ink_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 130);
    return (struct quick_rect){x0, top, x1, bottom};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(ft_back[1], INK_SW, INK_FOOT);
    (void)ink_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 170, goodbye_title(), INK_TEXT, 640);
    ink_show(ft_back[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
