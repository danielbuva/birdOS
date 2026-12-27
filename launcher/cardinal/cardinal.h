/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Cardinal: the menu as a flight of big cards standing one behind the other
 * (apps/cardinal/README.md). The chosen card is in front; Down walks past it to
 * the next, Up brings it back, A flies a new set in from far away. A red bird
 * sits on the front card and hops when it changes. Nothing wakes at rest.
 *
 * A card is drawn flat, once, and put on the screen with a little turn, column
 * heights falling to the right; only screen lines that differ from the last
 * frame are written. Built only as a look; part of bird-launcher.c. All drawing
 * is our own; the letters and icons are xmbird's generated tables, the helpers
 * fantail's draw.h. */

#define INK_PAPER 0x221a26U
#define INK_TEXT 0xfbf4ecU
#define INK_SOFT 0xc3b3bfU
#define INK_BACK 0x140f18U
#include "../fantail/draw.h"

#define CW 408               /* a card, flat */
#define CH 264
#define CBAND 46             /* the strip with its name, seen on the cards behind */
#define CFX 290.0f           /* the front card: the middle of its foot */
#define CFY 406.0f
#define CVX 820.0f           /* where the flight goes to */
#define CVY (-84.0f)
#define CDEEP 4              /* cards behind the front one */
#define CSLOTS 8
#define CHORIZON 292
#define CTILT 0.055f         /* how much shorter the right edge is */
#ifndef CMOVE_MS
#define CMOVE_MS 140U        /* 0: every press cuts */
#endif
#ifndef COPEN_MS
#define COPEN_MS 180U
#endif
#define CFRAME_MS 16U
#define CCREAM 0xfffaf0U

struct cd_slot {
    u64 key;
    u32 age;
    u32 px[CW * CH];         /* 0: clear */
};
static struct cd_slot cd_slot[CSLOTS];
static u32 cd_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];      /* the game's picture at its own size */
} cd_scratch;
static u32 cd_frame;
static u32 cd_pictured;      /* the list whose games have shown a picture */

static struct {
    int shown, flip;
    u32 view, page, place, level, chosen, count;
    int off, fade;           /* in 1/256 of a card, and of the set's arrival */
    int from_off, from_fade;
    u64 started, next, foot;
} cd_at;

/* ---- one card, flat ---- */

struct cd_face {
    const char *name, *value, *sub;
    u32 hue, item, number, muted, star, chevrons, front, art, inner, told;
};

/* The ordinary glyphs are drawn at their native mask size. The generic
 * sampler's bilinear coordinates reduce to the exact source pixel. */
static int cd_text(const struct ink_font *font, int x, int y, const char *text, u32 tone, int limit) {
    if (limit <= 0) return x;
    if (ink_coded(text)) return ink_text(font, x, y, text, tone, limit);
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut = ink_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = ink_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        int left = pen + g->left, y0 = top + g->top;
        int from = left < 0 ? -left : 0;
        int to = left + g->width > ink_w ? ink_w - left : g->width;
        int first = y0 < ink_top ? ink_top - y0 : 0;
        int last = y0 + g->height > ink_end ? ink_end - y0 : g->height;
        for (int row = first; row < last; row++) {
            u32 *out = ink_to + (y0 + row) * ink_w;
            const u8 *in = font->bits + g->at + row * g->width;
            for (int col = from; col < to; col++)
                if (in[col]) out[left+col] = ink_mix(out[left+col], tone, in[col]);
        }
        pen += g->advance;
    }
    if (cut) pen = cd_text(font, pen, y, "...", tone, limit);
    return pen;
}

static void cd_round(u32 *px, int r) {
    for (int y = 0; y < CH; y++) {
        int d = y < r ? r - y : CH - 1 - y < r ? y - (CH - 1 - r) : 0;
        int in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        u32 *row = px + y * CW;
        for (int x = 0; x < in; x++) row[x] = 0U;
        for (int x = in; x < CW - in; x++) row[x] |= 0xff000000U;
        for (int x = CW - in; x < CW; x++) row[x] = 0U;
    }
}

/* A letter or two, three times their size: the cover of a game without one. */
static void cd_initials(int cx, int cy, const char *name, u32 tone) {
    const struct xmb_glyph *glyph[2];
    u32 n = 0U;
    int width = 0, start = 1;
    if (ink_coded(name)) {
        ink_icon(cx, cy, XI_GAME, 84, tone);
        return;
    }
    while (*name && n < 2U) {
        const char *at = name;
        u32 code = ink_utf8(&name);
        if (code == ' ' || code == '-' || code == '(') {
            start = 1;
            continue;
        }
        if (start) {
            glyph[n] = ink_next_glyph(&ink_big, &at);
            width += glyph[n++]->advance * 3;
        }
        start = 0;
    }
    int pen = cx - width / 2, top = cy - ink_big.ascent * 3 * 55 / 100 - 6;
    for (u32 i = 0U; i < n; i++) {
        const struct xmb_glyph *g = glyph[i];
        ink_mask(pen + g->left * 3, top + g->top * 3, ink_big.bits + g->at, g->width, g->height,
                 g->width * 3, g->height * 3, tone, 256U);
        pen += g->advance * 3;
    }
}

/* The picture the launcher has read, shrunk into the card's art window. */
static void cd_picture(int x, int y, int w, int h) {
    int wide = (int)picture_width, high = (int)picture_height;
    art_draw(cd_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
    if (wide > w) high = high * w / wide, wide = w;
    if (high > h) wide = wide * h / high, high = h;
    if (wide < 1 || high < 1) return;
    int px = x + (w - wide) / 2, py = y + (h - high) / 2;
    u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
    for (int row = 0; row < high; row++) {
        u32 up = (u32)row * sy >> 16, down = up + (up + 1U < picture_height);
        for (int at = 0; at < wide; at++) {
            u32 u = (u32)at * sx >> 16, next = u + (u + 1U < picture_width);
            const u32 *a = cd_scratch.art + up * picture_width, *b = cd_scratch.art + down * picture_width;
            ink_to[(py + row) * ink_w + px + at] =
                ink_mix(ink_mix(a[u], a[next], 128U), ink_mix(b[u], b[next], 128U), 128U);
        }
    }
}

/* What opens from a page or a list, on the right of its card. */
static void cd_inside(const struct cd_face *f, int x, int w) {
    u32 item = f->item;
    char words[96], small[32];
    u32 count = 0U, muted = 0U;
    u8 behind[MENU_ROWS_MAX];
    const struct menu_node *node = 0;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
    if (node && node->kind == MENU_KIND_PAGE) {
        count = menu_page_rows(item & ITEM_INDEX, behind, &muted);
        for (u32 i = 0U; i < count && i < 5U; i++) {
            int y = CBAND + 32 + (int)i * 36;
            ink_disc((float)x + 6.0f, (float)y, 4.0f, f->hue);
            (void)cd_text(&ink_mid, x + 20, y,
                           ink_title(menu_node[behind[i]].label, words, sizeof(words)), 0x3a2c36U, w - 20);
        }
    } else if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
               list_known(node->target)) {
        u32 n = append_number(small, 0U, list_count(node->target));
        small[n] = 0;
        ink_disc((float)(x + w / 2), (float)(CBAND + 108), 34.0f, ink_mix(CCREAM, f->hue, 60U));
        (void)cd_text(&ink_big, x + (w - ink_width(&ink_big, small)) / 2, CBAND + 108, small,
                       0x3a2c36U, w);
    } else if (item < ITEM_MEDIA) {
        const char *system = ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                        sizeof(words));
        (void)cd_text(ink_width(&ink_mid, system) > w ? &ink_small : &ink_mid, x, CBAND + 44, system,
                       0x3a2c36U, w);
        struct look_lines details;
        if (f->told && ink_details(&details)) {
            (void)cd_text(&ink_small, x, CBAND + 166, details.who, 0x3a2c36U, w);
            (void)cd_text(&ink_small, x, CBAND + 188, details.what, 0x6e5c68U, w);
        }
        /* The whole name, on two lines if it takes them. */
        const char *at = f->name;
        if (ink_width(&ink_big, f->name) <= CW - 60) at = "";
        for (int line = 0; line < 3 && *at; line++) {
            char part[64];
            u32 n = 0U, cut = 0U;
            while (at[n] && n + 1U < sizeof(part)) {
                part[n] = at[n], n++, part[n] = 0;
                if (ink_width(&ink_small, part) > w) break;
                if (at[n] == ' ') cut = n;
            }
            if (at[n] && cut && line < 2) n = cut;
            part[n] = 0;
            (void)cd_text(&ink_small, x, CBAND + 86 + line * 24, part, 0x6e5c68U, w);
            at += n;
            while (*at == ' ') at++;
        }
    } else if (node && node->kind == MENU_KIND_INFO && f->value) {
        (void)cd_text(&ink_mid, x, CBAND + 110, f->value, 0x3a2c36U, w);
    }
}

/* The feather bars all run 60 pixels right and at least 80 up, with
 * radius 9. A pixel within 9.5 of the segment also lies within 20
 * columns of the clamped x at its row. Keep the original distance test. */
static void cd_feather(float ax, float ay, float bx, float by, u32 tone) {
    float dx = bx - ax, dy = by - ay, len = dx * dx + dy * dy;
    float inv = 1.0f / len;
    int x0 = (int)(ax - 10.0f), x1 = (int)(bx + 11.0f);
    int y0 = (int)(by - 10.0f), y1 = (int)(ay + 11.0f);
    if (x0 < 0) x0 = 0;
    if (y0 < ink_top) y0 = ink_top;
    if (x1 > ink_w) x1 = ink_w;
    if (y1 > ink_end) y1 = ink_end;
    for (int y = y0; y < y1; y++) {
        u32 *row = ink_to + y * ink_w;
        float py = (float)y + 0.5f - ay;
        float t0 = py / dy;
        t0 = t0 < 0.0f ? 0.0f : t0 > 1.0f ? 1.0f : t0;
        int mid = (int)(ax + t0 * dx);
        int left = mid - 20 > x0 ? mid - 20 : x0;
        int right = mid + 21 < x1 ? mid + 21 : x1;
        for (int x = left; x < right; x++) {
            float px = (float)x + 0.5f - ax;
            float t = (px * dx + py * dy) * inv;
            t = t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t;
            float ex = px - t * dx, ey = py - t * dy;
            float d = ex * ex + ey * ey;
            if (d >= 90.25f) continue;
            if (d <= 72.25f) row[x] = tone;
            else row[x] = ink_mix(row[x], tone, (u32)((9.5f - ink_sqrt(d)) * 256.0f));
        }
    }
}

static struct cd_slot *cd_card(const struct cd_face *f) {
    struct cd_slot *old = &cd_slot[0];
    u32 facts[10] = {f->hue, f->item, f->number, f->muted, f->star, f->chevrons, f->front, f->art, f->inner,
                     f->told};
    u64 key = ink_hash(1469598103934665603UL, facts, sizeof(facts));
    key = ink_hash_text(ink_hash_text(ink_hash_text(key, f->name), f->value), f->sub) | 1U;
    for (u32 i = 0U; i < CSLOTS; i++) {
        if (cd_slot[i].key == key) {
            cd_slot[i].age = cd_frame;
            return &cd_slot[i];
        }
        if (cd_slot[i].age < old->age) old = &cd_slot[i];
    }
    old->key = key, old->age = cd_frame;
    u32 hue = f->muted ? ink_mix(f->hue, 0x8a8088U, 190U) : f->hue;
    ink_into(old->px, CW, CH);
    /* Cream paper under a band of its colour. */
    for (int y = 0; y < CH; y++)
        ink_fill(0, y, CW, y + 1, y < CBAND ? ink_mix(hue, 0xffffffU, (u32)(CBAND - y) * 46U / CBAND)
                                            : ink_mix(CCREAM, hue, (u32)(y - CBAND) * 40U / (CH - CBAND)),
                 256U);
    ink_fill(0, CBAND, CW, CBAND + 3, ink_mix(hue, 0U, 60U), 256U);
    /* The band: number, name, and what it is set to. */
    int x = 16, right = CW - 14;
    if (f->value) {
        int width = ink_width(&ink_mid, f->value);
        if (width > 160) width = 160;
        if (f->chevrons) {
            (void)cd_text(&ink_mid, right - 14, CBAND / 2, ">", CCREAM, 16);
            (void)cd_text(&ink_mid, right - 34 - width, CBAND / 2, "<", CCREAM, 16);
            right -= 20;
        }
        (void)cd_text(&ink_mid, right - width, CBAND / 2, f->value, CCREAM, width + 4);
        right -= width + (f->chevrons ? 24 : 14);
    }
    int end = cd_text(&ink_big, x, CBAND / 2, f->name, CCREAM, right - x - (f->star ? 28 : 0));
    if (f->star) ink_icon(end + 18, CBAND / 2, XI_STAR, 22, 0xffe27aU);
    /* The window on the left: a picture, a made cover, or a sign. */
    int wx = 14, wy = CBAND + 16, ww = 188, wh = CH - CBAND - 30;
    u32 seed = 0U;
    for (const char *at = f->name; *at; at++) seed = seed * 31U + (u8)*at;
    int game = f->item < ITEM_MEDIA;
    if (f->art == 1U) {
        ink_box(wx, wy, wx + ww, wy + wh, 12, ink_mix(hue, 0U, 150U));
        cd_picture(wx + 4, wy + 4, ww - 8, wh - 8);
    } else if (f->art == 2U) { /* its picture is on the way */
        ink_box(wx, wy, wx + ww, wy + wh, 12, ink_mix(CCREAM, hue, 50U));
    } else {
        u32 ground = game ? ink_mix(hue, (seed & 1U) ? 0x2a1630U : 0xffd9a0U, 50U + (seed >> 3) % 90U) : hue;
        ink_box(wx, wy, wx + ww, wy + wh, 12, ground);
        /* Feathers: slanted bars, placed by the name. */
        ink_top = wy, ink_end = wy + wh;
        for (int i = 0; i < 3; i++) {
            float at = (float)(wx + 30 + (int)((seed >> (i * 5)) % 130U));
            cd_feather(at, (float)(wy + wh + 10), at + 60.0f, (float)(wy + wh - 70 - i * 34),
                       ink_mix(ground, CCREAM, 34U + (u32)i * 16U));
        }
        ink_top = 0, ink_end = CH;
        if (game) cd_initials(wx + ww / 2, wy + wh / 2, f->name, CCREAM);
        else ink_icon(wx + ww / 2, wy + wh / 2, ink_item_icon(f->item), 96, CCREAM);
    }
    cd_inside(f, wx + ww + 18, CW - wx - ww - 30);
    cd_round(old->px, 18);
    return old;
}

/* ---- the card of a row ---- */

static struct cd_slot *cd_row(u32 row, u32 hue, int front, int home) {
    char small[96], value_words[64];
    struct cd_face f = {0};
    u32 item = item_on_row(row);
    const char *name = item_name(item), *value = 0;
    if (!name) return 0;
    f.muted = view == VIEW_MENU && row_is_muted(row);
    value = ink_row_value(item, &name);
    f.star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, small, sizeof(small));
    else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, small, sizeof(small));
    else name = ink_system(name, small, sizeof(small));
    f.name = name;
    f.value = value ? ink_title(value, value_words, sizeof(value_words)) : 0;
    f.hue = home ? ink_hue(item & ITEM_INDEX) : hue;
    f.item = item;
    f.front = (u32)front;
    f.chevrons = front && value && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
    if (front && item < ITEM_MEDIA && view_takes_pictures()) {
        u32 list = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
        if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U)
            f.art = 1U, cd_pictured = list, f.number = (u32)picture_item + 1U;
        else if (picture_item != item && cd_pictured == list)
            f.art = 2U;
    }
    struct look_lines details;
    if (front && item < ITEM_MEDIA && ink_details(&details)) f.told = 1U;
    /* What the card shows of the place behind it can change under the same name. */
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_PAGE) {
            u8 behind[MENU_ROWS_MAX];
            u32 muted = 0U, n = menu_page_rows(item & ITEM_INDEX, behind, &muted);
            f.inner = (u32)ink_hash(n, behind, n) | 1U;
        } else if (node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
                   list_known(node->target)) {
            f.inner = list_count(node->target) + 1U;
        }
    }
    return cd_card(&f);
}

/* ---- the room ---- */

/* The room the person chose (Settings > Appearance > Theme): 0 night, 1 snow,
 * 2 a warm wooden cabin. Each is the sky at the top, at the horizon, the
 * floor, the light on its boards, and the words written on the sky. */
struct cd_look { u32 top, low, floor, line, text, soft, slip; u16 top_hue, low_hue, floor_hue; };
static const struct cd_look cd_looks[] = {
    {0x17101fU, 0x2b1c33U, 0x100b14U, CCREAM, INK_TEXT, INK_SOFT, INK_BACK, 36, 120, 26},
    {0xc9d8efU, 0xf4f2faU, 0xfdfdffU, 0x6c7c9cU, 0x1d2233U, 0x545c74U, 0xdfe6f4U, 26, 44, 12},
    {0x1c0f08U, 0x8a5428U, 0x35200fU, 0xffd9a0U, 0xfff0d8U, 0xe0c29cU, 0x24150bU, 16, 48, 14},
};
#define CD_LOOK (cd_looks[look_theme < 3U ? look_theme : 0U])
#define CD_HAZE(hue) ink_mix(CD_LOOK.low, hue, CD_LOOK.low_hue)

static void cd_room(u32 hue) {
    u32 sky_top = ink_mix(CD_LOOK.top, hue, CD_LOOK.top_hue), sky_low = CD_HAZE(hue);
    u32 floor = ink_mix(CD_LOOK.floor, hue, CD_LOOK.floor_hue);
    for (int y = 0; y < INK_FOOT; y++) {
        u32 tone = y < CHORIZON ? ink_mix(sky_top, sky_low, (u32)y * 256U / CHORIZON)
                                : ink_mix(sky_low, floor, y < CHORIZON + 40 ? (u32)(y - CHORIZON) * 256U / 40U : 256U);
        u64 two = (u64)tone << 32 | tone;
        u64 *out = (u64 *)(ink_to + y * INK_SW);
        for (int i = 0; i < INK_SW / 2; i++) out[i] = two;
    }
    /* Boards of the floor, running to the far end. */
    u32 line = ink_mix(floor, CD_LOOK.line, 20U);
    for (int y = CHORIZON + 8; y < INK_FOOT; y++) {
        int depth = y - CHORIZON;
        u32 share = depth < 60 ? (u32)depth * 256U / 60U : 256U;
        for (int i = -8; i <= 8; i++) {
            int x = 560 + i * depth * 9 / 10;
            if (x >= 0 && x < INK_SW - 1)
                ink_to[y * INK_SW + x] = ink_mix(ink_to[y * INK_SW + x], line, share);
        }
    }
}

/* A card on the screen: `s` its size, its foot's middle at (cx, foot), `dim`
 * of the way into the haze and `see` of 256 see-through. rough: one sample a pixel, for a moving frame.
 * mirror: the few lines under it in the floor. */
struct cd_hole { int x0, x1, y0, y1; }; /* what a nearer card will cover */

/* The visible part of a row. Separate the fixed nearest-sample path
 * from the narrow band that may require four samples. */
static inline __attribute__((always_inline)) void cd_stand_span(
        const struct cd_slot *slot, u32 *out, int from, int till, int y16,
        const int *top16, const int *step, const int *column, const int *nearest_column,
        u32 dim, u32 haze, u32 share, int nearest, int full_row) {
    u32 keep = 256U - dim, rb = (haze & 0xff00ffU) * dim, g = (haze & 0x00ff00U) * dim;
    for (int x = from; x < till; x++) {
        int d = y16 - top16[x];
        if (!full_row && d < 0) continue;
        u32 v = (u32)(((u64)(u32)d * (u32)step[x]) >> 16);
        if (!full_row && v >= (u32)CH << 16) continue;
        u32 p;
        if (nearest || v >= (u32)CBAND << 16) {
            p = slot->px[(v >> 16) * CW + (u32)nearest_column[x]];
            if (!p) continue;
        } else {
            u32 u = (u32)column[x];
            u32 iv = v >> 16, iu = u >> 16;
            const u32 *a = slot->px + iv * CW + iu;
            u32 right = iu + 1U < CW, down = iv + 1U < CH ? CW : 0U;
            u32 fu = (u >> 8) & 255U, fv = (v >> 8) & 255U;
            if (!a[0] || !a[right] || !a[down] || !a[down + right]) {
                p = a[0];
                if (!p) continue;
            } else {
                p = ink_mix(ink_mix(a[0] & 0xffffffU, a[right] & 0xffffffU, fu),
                            ink_mix(a[down] & 0xffffffU, a[down + right] & 0xffffffU, fu), fv);
            }
        }
        p &= 0xffffffU;
        if (dim) p = (((p & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU) |
                     (((p & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U);
        out[x] = share >= 256U ? p : ink_mix(out[x], p, share);
    }
}

static void cd_stand(const struct cd_slot *slot, float cx, float foot, float s, u32 dim, u32 haze,
                     u32 see, int rough, int mirror, const struct cd_hole *hole) {
    float wide = (float)CW * s * 0.965f;
    float left = cx - wide * 0.5f;
    float tall = (float)CH * s;
    int x0 = (int)left, x1 = (int)(left + wide);
    static int top16[INK_SW], step[INK_SW], column[INK_SW];
    int nearest_column[INK_SW];
    int from = x0 < 0 ? 0 : x0, till = x1 > INK_SW ? INK_SW : x1;
    if (from >= till || tall < 2.0f) return;
    float inv = 1.0f / wide;
    int latest_top = -2147483647, earliest_end = 2147483647, latest_band = -2147483647;
    for (int x = from; x < till; x++) {
        float t = ((float)x + 0.5f - left) * inv; /* 0..1 across the screen */
        if (t < 0.0f) t = 0.0f;
        if (t > 1.0f) t = 1.0f;
        float near = 1.0f - CTILT * t;            /* the height there, against the left edge */
        float u = t * (1.0f - CTILT) / near;      /* and the card's own place, in perspective */
        float high = tall * near;
        float middle = foot - tall * 0.5f;
        column[x] = (int)(u * (float)(CW - 1) * 65536.0f);
        nearest_column[x] = (int)(((u32)column[x] + 32768U) >> 16);
        top16[x] = (int)((middle - high * 0.5f) * 65536.0f);
        step[x] = (int)((float)CH / high * 65536.0f);
        if (top16[x] > latest_top) latest_top = top16[x];
        if (step[x] > 0) {
            /* Strict v < CH<<16 implies d*step < CH<<32. */
            u64 limit = ((u64)CH << 32) / (u32)step[x];
            long end = (long)top16[x] + (long)limit;
            if (end < earliest_end) earliest_end = (int)end;
            u64 next_band = (((u64)CBAND << 32) + (u32)step[x] - 1U) / (u32)step[x];
            long band = (long)top16[x] + (long)next_band;
            if (band > latest_band) latest_band = band < 2147483647L ? (int)band : 2147483647;
        } else { earliest_end = -2147483647; latest_band = 2147483647; }
    }
    int y0 = (int)(foot - tall) - 1, y1 = (int)foot + 1;
    if (mirror) y0 = (int)foot + 3, y1 = y0 + 34;
    if (y0 < 0) y0 = 0;
    if (y1 > INK_FOOT) y1 = INK_FOOT;
    for (int y = y0; y < y1; y++) {
        int at = y;
        u32 share = 256U - see;
        if (mirror) {
            int down = y - ((int)foot + 3);
            at = (int)foot - 6 - down;
            share = share * (u32)(34 - down) / 110U;
        }
        int y16 = (at << 16) + 32768;
        u32 *out = ink_to + y * INK_SW;
        /* Clip the covered middle once, not at every visible pixel. */
        int left_end = till, right_start = till;
        if (hole && hole->x0 < hole->x1 && y >= hole->y0 && y < hole->y1) {
            left_end = hole->x0 < till ? hole->x0 : till;
            if (left_end < from) left_end = from;
            right_start = hole->x1 > from ? hole->x1 : from;
        }
        int nearest = rough || mirror || s == 1.0f || y16 >= latest_band;
        /* The steady scene has fully opaque cards. Specialize the common
         * solid path so the per-pixel loop need not test dim or share. */
#define CD_SPANS_MODE(DIM, SHARE, NEAREST, FULL) do { \
    cd_stand_span(slot, out, from, left_end, y16, top16, step, column, nearest_column, DIM, haze, SHARE, NEAREST, FULL); \
    cd_stand_span(slot, out, right_start, till, y16, top16, step, column, nearest_column, DIM, haze, SHARE, NEAREST, FULL); \
} while (0)
#define CD_SPANS(DIM, SHARE, NEAREST) do { \
    if (y16 >= latest_top && y16 < earliest_end) CD_SPANS_MODE(DIM, SHARE, NEAREST, 1); \
    else CD_SPANS_MODE(DIM, SHARE, NEAREST, 0); \
} while (0)
        if (share >= 256U) {
            if (nearest) {
                if (!dim) CD_SPANS(0U, 256U, 1);
                else CD_SPANS(dim, 256U, 1);
            } else CD_SPANS(dim, 256U, 0);
        } else if (nearest) CD_SPANS(dim, share, 1);
        else CD_SPANS(dim, share, 0);
#undef CD_SPANS
#undef CD_SPANS_MODE
    }
}

/* Where a card at depth d stands: 0 the front, 1 the one behind it, below 0 on
 * its way past the person. */
static void cd_place(float d, float *cx, float *foot, float *s, u32 *dim, u32 *see) {
    if (d < 0.0f) {
        float t = -d;
        *s = 1.0f + 0.34f * t;
        *cx = CFX - 330.0f * t;
        *foot = CFY + 96.0f * t;
        *dim = 0U;
        *see = (u32)(256.0f * t);
        return;
    }
    float k = 1.0f / (1.0f + 0.215f * d);
    *s = k;
    *cx = CVX + (CFX - CVX) * k;
    *foot = CVY + (CFY - CVY) * k;
    float f = d * 34.0f;
    *dim = f >= 200.0f ? 200U : (u32)f;
    *see = 0U;
}

/* The bird: a red cardinal, standing at (x, y). lift: its hop. */
static void cd_bird(float x, float y, int lift) {
    y -= (float)lift;
    ink_segment(x - 4.0f, y - 2.0f, x - 4.0f, y + (float)lift * 0.0f + 2.0f, 1.2f, 0xe39a52U);
    ink_segment(x + 4.0f, y - 2.0f, x + 4.0f, y + 2.0f, 1.2f, 0xe39a52U);
    ink_segment(x + 8.0f, y - 10.0f, x + 24.0f, y - 2.0f, 4.0f, 0xa81f2aU); /* tail */
    ink_segment(x - 2.0f, y - 14.0f, x + 7.0f, y - 11.0f, 11.0f, 0xd7303aU);
    ink_disc(x - 8.0f, y - 25.0f, 9.0f, 0xe23a40U);
    ink_segment(x - 8.0f, y - 33.0f, x + 1.0f, y - 40.0f, 2.6f, 0xe23a40U); /* crest */
    ink_segment(x - 5.0f, y - 31.0f, x + 1.0f, y - 40.0f, 1.8f, 0xe23a40U);
    ink_segment(x - 14.0f, y - 24.0f, x - 10.0f, y - 22.0f, 4.0f, 0x2a1418U); /* mask */
    ink_segment(x - 18.0f, y - 23.0f, x - 15.0f, y - 22.0f, 2.4f, 0xf2a23aU); /* beak */
    ink_disc(x - 10.0f, y - 27.0f, 1.8f, 0xfff4e8U);
    ink_segment(x + 1.0f, y - 14.0f, x + 10.0f, y - 8.0f, 4.0f, 0xb8252fU); /* wing */
}

/* off: how far the flight still is from its place, in 1/256 of a card.
 * arrive: how much of a new set has arrived, 256: all. */
static void cd_flight(u32 hue, int home, int off, int arrive) {
    u32 count = current_count();
    u32 haze = CD_HAZE(hue); /* the sky's colour low down */
    int rough = off != 0 || arrive != 256;
    if (!count) return;
    int deep = count > (u32)CDEEP ? CDEEP : (int)count - 1;
    /* From the furthest to the nearest. */
    for (int k = deep + 1; k >= -1; k--) {
        float d = (float)k + (float)off / 256.0f;
        float cx, foot, s;
        u32 dim, see, row;
        if (d <= -0.999f || d >= (float)deep + 0.999f) continue;
        if (count == 1U && k) continue;
        row = (selection + count * 2U + (u32)(int)k) % count;
        u32 *screen = ink_to;
        struct cd_slot *slot = cd_row(row, hue, k == 0, home);
        ink_into(screen, INK_SW, INK_FOOT); /* a card drawn anew leaves the helpers on it */
        if (!slot) continue;
        cd_place(d, &cx, &foot, &s, &dim, &see);
        /* The far end of the line fades in and out. */
        if (d > (float)deep) {
            u32 more = (u32)((d - (float)deep) * 256.0f);
            see = more > 256U ? 256U : more;
        }
        see += (256U - see) * (u32)(256 - arrive) / 256U;
        if (see >= 250U) continue;
        /* The card one nearer, if it is solid, hides most of this one. */
        struct cd_hole hole, *hidden = 0;
        float near = (float)(k - 1) + (float)off / 256.0f;
        if (arrive == 256 && near >= 0.0f && (count > 1U || k == 1)) {
            float nx, nf, ns;
            u32 nd, nsee;
            cd_place(near, &nx, &nf, &ns, &nd, &nsee);
            float half = (float)CW * ns * 0.965f * 0.5f, tall = (float)CH * ns;
            float edge = 20.0f * ns, tilt = tall * CTILT * 0.5f + 1.0f;
            hole.x0 = (int)(nx - half + edge) + 1, hole.x1 = (int)(nx + half - edge);
            hole.y0 = (int)(nf - tall + tilt) + 1, hole.y1 = (int)(nf - tilt);
            if (hole.x0 < 0) hole.x0 = 0;
            hidden = &hole;
        }
        if (k == 0 && !off && arrive == 256) cd_stand(slot, cx, foot, s, dim, haze, see, 0, 1, 0);
        cd_stand(slot, cx, foot, s, dim, haze, see, rough, 0, hidden);
    }
}

/* The other view, on Select: the names down the left, each on a slip of card,
 * and the chosen one's card standing still beside them. */
#define CLIST 8U
static void cd_list(u32 hue, int home) {
    u32 count = current_count(), first = selection > CLIST / 2U ? selection - CLIST / 2U : 0U;
    if (!count) return;
    if (count > CLIST && first > count - CLIST) first = count - CLIST;
    if (count <= CLIST) first = 0U;
    for (u32 i = 0U; i < CLIST && first + i < count; i++) {
        char small[96];
        u32 item = item_on_row(first + i);
        const char *name = item_name(item);
        int y = 92 + (int)i * 40, lit = first + i == selection;
        u32 band = home ? ink_hue(item & ITEM_INDEX) : hue;
        if (!name) continue;
        (void)ink_row_value(item, &name);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, small, sizeof(small));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, small, sizeof(small));
        else name = ink_system(name, small, sizeof(small));
        ink_box(18, y, lit ? 372 : 356, y + 36, 9,
                lit ? (look_theme == 1U ? 0xffffffU : CCREAM) : CD_LOOK.slip);
        ink_box(18, y, 30, y + 36, 5, band);
        (void)cd_text(&ink_mid, 42, y + 18, name, lit ? 0x201820U : CD_LOOK.text, 302);
    }
    u32 *screen = ink_to;
    struct cd_slot *slot = cd_row(selection, hue, 1, home);
    ink_into(screen, INK_SW, INK_FOOT);
    if (!slot) return;
    u32 haze = CD_HAZE(hue);
    cd_stand(slot, 546.0f, 340.0f, 0.74f, 0U, haze, 0U, 0, 1, 0); /* its reflection */
    cd_stand(slot, 546.0f, 340.0f, 0.74f, 0U, haze, 0U, 0, 0, 0);
}

static void cd_header(u32 root, u32 level, u32 hue) {
    char words[96], crumb[64];
    u32 count = current_count(), length;
    (void)ink_status(INK_SW - 16, 24, CD_LOOK.text);
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) return;
    if (!level) {
        (void)cd_text(&ink_big, 18, 30, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)), CD_LOOK.text, 200);
    } else {
        if (level > 1U) {
            const char *s = ink_title(menu_node[root].label, crumb, sizeof(crumb));
            ink_box(18, 8, 30, 20, 3, hue);
            (void)cd_text(&ink_small, 38, 14, s, CD_LOOK.soft, 220);
        }
        (void)cd_text(&ink_big, 18, level > 1U ? 42 : 30, ink_place(root, words, sizeof(words)),
                       CD_LOOK.text, 260);
    }
    if (count > 1U) {
        length = append_number(words, 0U, selection + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, count);
        words[length] = 0;
        (void)cd_text(&ink_small, 18, level > 1U ? 74 : 62, words, CD_LOOK.soft, 120);
    }
}

/* The screen above the hints, into the buffer the screen does not hold. */
static void cd_compose(int off, int arrive) {
    u32 *to = cd_back[!cd_at.flip];
    u32 root, level, hue;
    ink_where(&root, &level);
    hue = !level && current_count() ? ink_hue(item_on_row(selection) & ITEM_INDEX)
          : root ? ink_hue(root) : 0xd7303aU;
    cd_frame++;
    ink_into(to, INK_SW, INK_FOOT);
    cd_room(hue);
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) {
        ink_sheet(cd_scratch.sheet, 384, hue);
        ink_into(to, INK_SW, INK_FOOT);
        ink_box((INK_SW - INK_W) / 2 - 4, 44, (INK_SW + INK_W) / 2 + 4, INK_FOOT, 10, hue);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(52 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = cd_scratch.sheet[y * INK_W + x];
    } else if (look_view) {
        cd_list(hue, !level);
    } else {
        cd_flight(hue, !level, off, arrive);
        ink_into(to, INK_SW, INK_FOOT);
        if (current_count() && arrive == 256) {
            /* On the front card's far corner: up and down as it changes. */
            int t = off < 0 ? -off : off;
            if (t > 256) t = 256;
            cd_bird(CFX + 172.0f, CFY - (float)CH + CH * CTILT * 0.5f * 0.92f + 1.0f,
                    t * (256 - t) / 640);
        }
        if (!current_count() && view != VIEW_MENU) {
            char words[48];
            (void)cd_text(&ink_mid, 120, 240, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                           CD_LOOK.soft, 300);
        }
        const char *note = selected_note();
        if (note) {
            char words[96];
            const char *shown = ink_note(note, words, sizeof(words));
            int width = ink_width(&ink_small, shown);
            if (width > 320) width = 320;
            ink_box(INK_SW - width - 30, INK_FOOT - 34, INK_SW - 8, INK_FOOT - 6, 9, INK_BACK);
            (void)cd_text(&ink_small, INK_SW - width - 19, INK_FOOT - 20, shown, INK_TEXT, 320);
        }
    }
    cd_header(root, level, hue);
}

/* Cardinal composes full-width rows. A changed run is contiguous in both
 * buffers; the narrower looks still use the stride-aware shared presenter. */
static void cd_present(const u32 *to, const u32 *was, int shown) {
    if (INK_SX != 0 || INK_SW * 4 != RG34XX_FB_STRIDE || INK_SW % 8 != 0) {
        ink_present(to, was, shown);
        return;
    }
    int y = 0;
    while (y < INK_FOOT) {
        int from = y;
        while (y < INK_FOOT) {
            const u64 *a = (const u64 *)(to + y * INK_SW);
            const u64 *b = (const u64 *)(was + y * INK_SW);
            if (shown) {
                /* Only whole-row equality matters, not which pair differs.
                 * The full-width path guarantees four pairs per group. */
                int i = 0;
                for (; i < INK_SW / 2; i += 4) {
                    u64 different = (a[i] ^ b[i]) | (a[i + 1] ^ b[i + 1]) |
                                    (a[i + 2] ^ b[i + 2]) | (a[i + 3] ^ b[i + 3]);
                    if (different) break;
                }
                if (i == INK_SW / 2) break;
            }
            y++;
        }
        if (y > from) {
            const u64 *in = (const u64 *)(to + from * INK_SW);
            volatile u64 *out = (volatile u64 *)(fb + (u64)from * RG34XX_FB_STRIDE);
            int pairs = (y - from) * INK_SW / 2;
            for (int i = 0; i < pairs; i += 4) {
                out[i] = in[i];
                out[i + 1] = in[i + 1];
                out[i + 2] = in[i + 2];
                out[i + 3] = in[i + 3];
            }
            BIRD_PROFILE_RECTANGLE(INK_SX, from, INK_SW, y - from);
        } else y++;
    }
    framebuffer_barrier();
}

static void cd_frame_at(u64 now) {
    int shown = cd_at.shown, off = 0, arrive = 256;
#ifdef CARDINAL_ALWAYS_WHOLE /* for the test: the same pictures, drawn anew */
    for (u32 i = 0U; i < CSLOTS; i++) cd_slot[i].key = 0U;
    shown = 0;
#endif
    u32 ms = cd_at.from_fade < 256 ? COPEN_MS : CMOVE_MS;
    if (cd_at.started && now < cd_at.started + ms) {
        u32 t = (u32)(now - cd_at.started);
        off = ink_ease(cd_at.from_off, 0, t, ms);
        arrive = ink_ease(cd_at.from_fade, 256, t, ms);
    } else {
        cd_at.started = 0U;
    }
    cd_at.off = off, cd_at.fade = arrive;
    cd_compose(off, arrive);
    cd_present(cd_back[!cd_at.flip], cd_back[cd_at.flip], shown);
    cd_at.flip = !cd_at.flip;
}

static int look_frame(void) {
    u32 root, level, place, count;
    u64 now = boot_ms();
    int may, same;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    count = current_count();
    may = cd_at.shown && look_may_animate() && !saver && !menu_dim_level && !look_view;
    same = cd_at.shown && view == cd_at.view && menu_page == cd_at.page && place == cd_at.place &&
           count == cd_at.count;
    if (same) {
        int by = (int)selection - (int)cd_at.chosen;
        /* The short way round: from the last to the first is one step on. */
        if (count > 2U && by > (int)count / 2) by -= (int)count;
        if (count > 2U && by < -(int)count / 2) by += (int)count;
        if (by) {
            if (may && by <= 8 && by >= -8) {
                by = by > 0 ? 1 : -1;
                cd_at.from_off = cd_at.off + by * 256;
                if (cd_at.from_off > 256) cd_at.from_off = 256;
                if (cd_at.from_off < -256) cd_at.from_off = -256;
                cd_at.from_fade = 256;
                /* One step already, so the first frame shows the press. */
                cd_at.started = now - CFRAME_MS;
            } else {
                cd_at.started = 0U;
            }
        }
    } else {
        int sheet = view == VIEW_ADD || cd_at.view == VIEW_ADD || view == VIEW_CHOICES ||
                    cd_at.view == VIEW_CHOICES || view == VIEW_SEARCH;
        /* Deeper: the set comes from far off. Back: from beside the person. */
        cd_at.from_off = level >= cd_at.level ? 384 : -200;
        cd_at.from_fade = 64;
        cd_at.started = may && !sheet ? now - CFRAME_MS : 0U;
    }
    cd_at.view = view, cd_at.page = menu_page, cd_at.place = place, cd_at.level = level;
    cd_at.chosen = selection, cd_at.count = count;
    cd_frame_at(now);
    ink_show_foot(&cd_at.foot, cd_at.shown, level);
    cd_at.shown = 1;
    cd_at.next = now + CFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the room and one bare card. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(cd_back[1], INK_SW, INK_FOOT);
    cd_room(ink_hue(MENU_NODE_PLAY));
    ink_box((int)CFX - 197, (int)CFY - CH, (int)CFX + 197, (int)CFY, 18, CCREAM);
    ink_box((int)CFX - 197, (int)CFY - CH, (int)CFX + 197, (int)CFY - CH + CBAND, 18,
            ink_hue(MENU_NODE_PLAY));
    cd_bird(CFX + 172.0f, CFY - (float)CH + 7.0f, 0);
    ink_show(cd_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* Select changes between the flight of cards and the names with one card. With
 * the four shoulders it is the menu's lock instead. */
static int look_press(u32 code, int *redraw) {
    u64 held[12] = {0};
    *redraw = 0;
    if (code != BTN_SELECT || !look_screen() || view == VIEW_ADD || view == VIEW_CHOICES ||
        view == VIEW_SEARCH || code_state)
        return 0;
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 &&
        held[H700_BTN_TL / 64] & 15UL << (H700_BTN_TL % 64))
        return 0;
    look_choose_view(look_view ^ 1U);
    cd_at.view = ~0U;
    *redraw = 1;
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!cd_at.started || saver || menu_dim_level) return timeout_ms;
    wait = cd_at.next > now ? cd_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!cd_at.started || saver || menu_dim_level || now < cd_at.next) return;
    cd_at.next = now + CFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    cd_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A card in front of the flight: two more peek out behind it, and the chosen
 * line is a name strip like a card's own. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 red = 0xd7263dU;
    char text[64];
    int h = 118 + v->count * 46, x0 = 176, x1 = 536, top = (INK_SH - h) / 2 + 12, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0 + 48, top - 26, x1 + 48, bottom - 30, 18, ink_mix(red, INK_BACK, 120U));
    ink_box(x0 + 24, top - 13, x1 + 24, bottom - 15, 18, ink_mix(red, INK_BACK, 60U));
    ink_box(x0 - 2, top - 2, x1 + 2, bottom + 2, 20, INK_BACK);
    ink_box(x0, top, x1, bottom, 18, CCREAM);
    ink_box(x0, top, x1, top + 58, 18, red);
    ink_fill(x0, top + 40, x1, top + 58, red, 256U);
    cd_text(&ink_big, x0 + 24, top + 29, v->title, CCREAM, 220);
    if (v->battery[0])
        cd_text(&ink_small, x1 - 22 - ink_width(&ink_small, v->battery), top + 29, v->battery, CCREAM, 80);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 88 + row * 46, lit = row == v->at;
        u32 tone = lit ? CCREAM : INK_BACK;
        if (lit) ink_box(x0 + 10, mid - 21, x1 - 10, mid + 21, 10, red);
        else ink_fill(x0 + 24, mid + 22, x1 - 24, mid + 23, 0xd8ccc0U, 256U);
        cd_text(&ink_mid, x0 + 28, mid, ink_title(v->label[row], text, sizeof(text)), tone, 200);
        if (row == v->light) {
            int at = x1 - 20 - 16 - ink_width(&ink_small, v->value);
            cd_text(&ink_small, at, mid, v->value, tone, 80);
            cd_text(&ink_small, at - 16, mid, "<", tone, 20);
            cd_text(&ink_small, x1 - 20 - 10, mid, ">", tone, 20);
        }
    }
    int x = x0 + 24, y = bottom - 24;
    x = cd_text(&ink_small, x, y, "A  ", red, 40);
    x = cd_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), 0x6a5a64U, 130) + 24;
    x = cd_text(&ink_small, x, y, "B  ", red, 40);
    cd_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), 0x6a5a64U, 130);
    return (struct quick_rect){x0 - 2, top - 26, x1 + 48, bottom + 2};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(cd_back[1], INK_SW, INK_FOOT);
    (void)cd_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 250, goodbye_title(), 0x1c2a22U, 640);
    ink_show(cd_back[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
