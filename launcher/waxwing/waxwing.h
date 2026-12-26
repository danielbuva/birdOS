/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Waxwing: the menu inside a lava lamp (apps/waxwing/README.md). The rows stand
 * on the left, and the chosen one lies on a bar of wax that leaves a drip behind
 * as it moves. On the right the wax rises and sinks one step with each press and
 * settles. A game's picture hangs there; a row without one gets a big drop of
 * wax with its sign. Each root pours its own two colours.
 *
 * The wax is a field of soft drops, read every fourth pixel and coloured through
 * a table. Only screen lines that differ from the last frame are written, and
 * nothing wakes at rest. Built only as a look; part of bird-launcher.c. All
 * drawing is our own; the letters and icons are xmbird's generated tables, and
 * the helpers are fantail's (draw.h). */

#define INK_PAPER 0x2a1020U
#define INK_TEXT 0xfff1ddU
#define INK_SOFT 0xc9a9a0U
#define INK_BACK 0x14080fU
#include "../fantail/draw.h"

#define WX_CELL 4
#define WX_GX (INK_SW / WX_CELL + 1)
#define WX_GY (INK_FOOT / WX_CELL + 1)
#define WX_BALLS 16
#define WX_BANDS (INK_FOOT / 8)
#define WX_SHADES 320           /* the field times 128, up to 2.5 */
#define WX_ROW0 72
#define WX_STEP 40
#define WX_ROWS 9
#define WX_LIST 436             /* the rows end here */
#define WX_HEROX 582
#define WX_HEROY 226
#ifndef WX_MS
#define WX_MS 420U              /* 0: every press cuts */
#endif
#define WX_FRAME_MS 33U
#define WX_DARK 0x2a0c14U

static u32 wx_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static float wx_grid[WX_GY][WX_GX];
static u32 wx_lut[WX_BANDS][WX_SHADES];
static u32 wx_sheet[INK_W * 384];
static u32 wx_art[288 * 272];
static u32 wx_pictured;

struct wx_ball { float x, y, r, stretch; };    /* stretch: the length of a bar */

static struct {
    int shown, flip;
    u32 view, page, place, chosen, lut_key;
    int wax, wax_from, wax_to;      /* steps the wax has made, in 1/256 */
    int drip, drip_from;            /* where the drip is, a line of the screen */
    u64 started, next, foot;
} wx_at = {.lut_key = ~0U};

/* ---- the colours ---- */

struct wx_pour { u8 node; u32 wax_top, wax_low, deep_top, deep_low; };
static const struct wx_pour wx_pours[] = {
    {MENU_NODE_PLAY,      0xffc24aU, 0xff5f45U, 0x24092cU, 0x55102aU},
    {MENU_NODE_LISTEN,    0xff8fd0U, 0xf4468cU, 0x170a33U, 0x3d1058U},
    {MENU_NODE_READ,      0xffe08aU, 0xf59a2fU, 0x1e0f0aU, 0x4a220eU},
    {MENU_NODE_WATCH,     0x8ff0ffU, 0x38a6f5U, 0x070c2cU, 0x10285aU},
    {MENU_NODE_CREATE,    0xd9ff7aU, 0x3fd68aU, 0x05201fU, 0x0b3f3aU},
    {MENU_NODE_TOOLS,     0xa8ffe0U, 0x2fc4c9U, 0x0a1626U, 0x123247U},
    {MENU_NODE_MANAGE,    0xd9b8ffU, 0x9a6cf5U, 0x120a2aU, 0x271050U},
    {MENU_NODE_QUIT,      0xffd0c0U, 0xe8847cU, 0x10141fU, 0x262c40U},
    {MENU_NODE_FAVORITES, 0xfff0a0U, 0xffb62eU, 0x2a0818U, 0x5c0f2aU},
    {0U,                  0xffb08aU, 0xff5a5aU, 0x0c0f2aU, 0x2c1446U}, /* Recent, and any other */
};
static const struct wx_pour *wx_pour_of(u32 root) {
    u32 i = 0U;
    while (i + 1U < sizeof(wx_pours) / sizeof(wx_pours[0]) && wx_pours[i].node != root) i++;
    return &wx_pours[i];
}

/* From the field's strength to a colour, for each height: liquid, glow, the
 * bright rim, then the body. */
static void wx_colours(const struct wx_pour *p) {
    for (int band = 0; band < WX_BANDS; band++) {
        u32 t = (u32)band * 256U / (WX_BANDS - 1);
        u32 deep = ink_mix(p->deep_top, p->deep_low, t);
        u32 wax = ink_mix(p->wax_top, p->wax_low, t);
        u32 rim = ink_mix(wax, 0xffffffU, 90U);
        u32 *out = wx_lut[band];
        for (int f = 0; f < WX_SHADES; f++) {
            u32 glow = f < 40 ? 0U : (u32)(f - 40) * (u32)(f - 40) * 72U / (80U * 80U);
            if (f < 120) out[f] = ink_mix(deep, wax, glow);
            else if (f < 136) out[f] = ink_mix(ink_mix(deep, wax, 72U), rim, (u32)(f - 120) * 16U);
            else if (f < 168) out[f] = rim;
            else if (f < 232) out[f] = ink_mix(rim, wax, (u32)(f - 168) * 4U);
            else out[f] = wax;
        }
    }
}

/* ---- the wax ---- */

/* A sine by two parabolas: a turn is 1.0. Close enough for wax. */
static float wx_wave(float turns) {
    turns -= (float)(int)turns;
    if (turns < 0.0f) turns += 1.0f;
    float u = turns * 2.0f - 1.0f;                  /* -1 .. 1 */
    float a = u < 0.0f ? -u : u;
    return -4.0f * u * (1.0f - a);
}

/* The drops that drift: where each rests, how far a step carries it. */
static const struct { float x, y, r, ax, ay, rate, phase; } wx_drift[] = {
    /* the pool along the bottom and the cap above */
    {470.0f, 476.0f, 46.0f, 22.0f, 6.0f, 0.11f, 0.10f},
    {570.0f, 492.0f, 76.0f, 12.0f, 10.0f, 0.07f, 0.55f},
    {690.0f, 462.0f, 56.0f, 14.0f, 12.0f, 0.09f, 0.80f},
    {440.0f, -30.0f, 50.0f, 16.0f, 7.0f, 0.08f, 0.35f},
    /* the ones that rise and sink */
    {490.0f, 130.0f, 19.0f, 14.0f, 92.0f, 0.094f, 0.00f},
    {684.0f, 250.0f, 27.0f, 16.0f, 140.0f, 0.071f, 0.30f},
    {548.0f, 300.0f, 24.0f, 30.0f, 120.0f, 0.083f, 0.62f},
    {668.0f, 90.0f, 17.0f, 20.0f, 70.0f, 0.127f, 0.45f},
    {476.0f, 340.0f, 13.0f, 12.0f, 80.0f, 0.151f, 0.15f},
};
#define WX_DRIFT (sizeof(wx_drift) / sizeof(wx_drift[0]))

/* The field: each drop adds (r*r / distance*distance) squared, so its surface is
 * at r and two that come close run together. */
static void wx_field(const struct wx_ball *ball, int count) {
    /* Horizontal distance is the same for every row. Keep the subtraction
     * separate from the original denominator arithmetic. */
    float dx_of[WX_BALLS][WX_GX];
    for (int b = 0; b < count; b++) {
        float from = ball[b].x, till = from + ball[b].stretch;
        for (int i = 0; i < WX_GX; i++) {
            float x = (float)(i * WX_CELL);
            float near = x < from ? from : x > till ? till : x;
            dx_of[b][i] = x - near;
        }
    }
    for (int j = 0; j < WX_GY; j++) {
        float y = (float)(j * WX_CELL);
        float *line = wx_grid[j];
        for (int i = 0; i < WX_GX; i++) line[i] = 0.0f;
        for (int b = 0; b < count; b++) {
            float r2 = ball[b].r * ball[b].r, dy = y - ball[b].y, dy2 = dy * dy;
            for (int i = 0; i < WX_GX; i++) {
                float dx = dx_of[b][i];
                float q = r2 / (dx * dx + dy2 + 1.0f);
                q = q > 1.6f ? 1.6f : q;
                line[i] += q * q;
            }
        }
    }
}

static void wx_paint(u32 *to) {
    for (int j = 0; j < WX_GY - 1; j++) {
        for (int k = 0; k < WX_CELL; k++) {
            int y = j * WX_CELL + k;
            const u32 *lut = wx_lut[y >> 3];
            u32 *out = to + y * INK_SW;
            float t = (float)k * 0.25f;
            const float *a = wx_grid[j], *b = wx_grid[j + 1];
            /* Interpolate each grid column once with the same arithmetic,
             * four at a time. The cell painter then works in integers. */
            typedef float wx_float4 __attribute__((vector_size(16), aligned(4), may_alias));
            typedef int wx_int4 __attribute__((vector_size(16), aligned(4), may_alias));
            int field[WX_GX], at = 0;
            for (; at + 4 <= WX_GX; at += 4) {
                wx_float4 aa = *(const wx_float4 *)(a + at), bb = *(const wx_float4 *)(b + at);
                *(wx_int4 *)(field + at) = __builtin_convertvector((aa + (bb - aa) * t) * 32768.0f, wx_int4);
            }
            for (; at < WX_GX; at++) field[at] = (int)((a[at] + (b[at] - a[at]) * t) * 32768.0f);
            int left = field[0];
            for (int i = 1; i < WX_GX; i++) {
                int right = field[i];
                if ((left < 40 * 256 && right < 40 * 256) ||
                    (left >= 232 * 256 + 3 && right >= 232 * 256 + 3)) {
                    int low = left < 40 * 256, end = i + 1;
                    if (low) {
                        while (end < WX_GX && field[end] < 40 * 256) end++;
                    } else {
                        while (end < WX_GX && field[end] >= 232 * 256 + 3) end++;
                    }
                    typedef u32 wx_quad __attribute__((vector_size(16), aligned(4), may_alias));
                    u32 c = lut[low ? 0 : 232];
                    wx_quad colour = {c, c, c, c};
                    for (; i + 2 <= end; i += 2, out += 8) {
                        *(wx_quad *)out = colour;
                        *(wx_quad *)(out + 4) = colour;
                    }
                    if (i < end) { *(wx_quad *)out = colour; out += 4; }
                    i = end - 1;
                    left = field[i];
                    continue;
                }
                int v = left, step = (right - left) >> 2;
                int f0 = v >> 8, f3 = (v + 3 * step) >> 8;
                int lo = f0 < f3 ? f0 : f3, hi = f0 > f3 ? f0 : f3;
                /* The four samples are monotone. These LUT ranges have
                 * exactly one colour, including the clamped end ranges. */
                if (hi < 40 || lo >= 232 || (lo >= 136 && hi < 168)) {
                    u32 colour = lut[hi < 40 ? 0 : lo >= 232 ? 232 : 136];
                    out[0] = out[1] = out[2] = out[3] = colour;
                    out += WX_CELL;
                } else if (lo >= 0 && hi < WX_SHADES) {
                    /* The end samples are in the LUT's middle and imply
                     * the two interior samples are too. */
                    out[0] = lut[f0];
                    out[1] = lut[(v + step) >> 8];
                    out[2] = lut[(v + 2 * step) >> 8];
                    out[3] = lut[f3];
                    out += WX_CELL;
                } else {
                    for (int n = 0; n < WX_CELL; n++, v += step) {
                        int f = v >> 8;
                        *out++ = lut[f < 0 ? 0 : f >= WX_SHADES ? WX_SHADES - 1 : f];
                    }
                }
                left = right;
            }
        }
    }
}

/* Waxwing's icons always use the common half-size masks at full alpha.
 * Keep the vertical weighted values at full precision, then scale across. */
static void wx_icon(int cx, int cy, u32 icon, int size, u32 tone) {
    enum { W = XMB_ICON_SIZE / 2 };
    int x = cx - size / 2, y = cy - size / 2;
    int from = x < 0 ? -x : 0, to = x + size > ink_w ? ink_w - x : size;
    if (size <= 0 || from >= to) return;
    const u8 *mask = xmb_icons_half + icon * W * W;
    u32 step = ((u32)W << 16) / (u32)size;
    for (int row = y < ink_top ? ink_top - y : 0; row < size && y + row < ink_end; row++) {
        u32 v = (u32)row * step, fy = v >> 8 & 255U;
        const u8 *upper = mask + (v >> 16) * W;
        const u8 *lower = (v >> 16) + 1U < W ? upper + W : upper;
        u16 vertical[W + 1];
        for (int i = 0; i < W; i++)
            vertical[i] = (u16)(upper[i] * (256U - fy) + lower[i] * fy);
        vertical[W] = vertical[W - 1];
        u32 *out = ink_to + (y + row) * ink_w;
        u32 u = (u32)from * step;
        for (int col = from; col < to; col++, u += step) {
            u32 at = u >> 16, fx = u >> 8 & 255U;
            u32 a = (vertical[at] * (256U - fx) + vertical[at + 1U] * fx) >> 16;
            if (a) out[x + col] = ink_mix(out[x + col], tone, a);
        }
    }
}

/* ---- what stands on the wax ---- */

static u32 wx_first_row(u32 count) {
    u32 first = selection > WX_ROWS / 2 ? selection - WX_ROWS / 2 : 0U;
    if (count <= WX_ROWS) return 0U;
    return first + WX_ROWS > count ? count - WX_ROWS : first;
}

static int wx_line_of(u32 row, u32 count) { return WX_ROW0 + (int)(row - wx_first_row(count)) * WX_STEP; }

static int wx_leads(u32 item) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 kind = menu_node[item & ITEM_INDEX].kind;
        return kind == MENU_KIND_PAGE || kind == MENU_KIND_LIST;
    }
    return item >= ITEM_SYSTEM;
}

static void wx_rows(const struct wx_pour *p, int home) {
    u32 count = current_count(), first = wx_first_row(count);
    for (u32 row = first; row < count && row < first + WX_ROWS; row++) {
        char small[96], words[64];
        u32 item = item_on_row(row);
        const char *name = item_name(item), *value;
        int y = WX_ROW0 + (int)(row - first) * WX_STEP, lit = row == selection;
        int muted = view == VIEW_MENU && row_is_muted(row);
        int star, x = 34, right = WX_LIST - 24;
        u32 ink = lit ? WX_DARK : muted ? ink_mix(p->deep_low, INK_TEXT, 120U) : INK_TEXT;
        if (!name) continue;
        if (lit) look_chosen(y - WX_STEP / 2, y + WX_STEP / 2);
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, small, sizeof(small));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, small, sizeof(small));
        else name = ink_system(name, small, sizeof(small));
        if (home || item >= ITEM_NODE) {
            wx_icon(x + 8, y, ink_item_icon(item), 24,
                     lit ? WX_DARK : ink_mix(p->wax_top, INK_TEXT, 60U));
            x += 34;
        }
        if (value) {
            const char *shown = ink_title(value, words, sizeof(words));
            int width = ink_width(&ink_mid, shown);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 150) width = 150;
            if (chevrons) {
                (void)ink_text(&ink_mid, right - 10, y, ">", ink, 16);
                (void)ink_text(&ink_mid, right - 30 - width, y, "<", ink, 16);
                right -= 14;
            }
            (void)ink_text(&ink_mid, right - width, y, shown, ink, width + 4);
            right -= width + (chevrons ? 28 : 14);
        } else if (!home && wx_leads(item)) {
            (void)ink_text(&ink_mid, right - 10, y, ">", ink, 16);
            right -= 22;
        }
        {
            const struct ink_font *font = lit ? &ink_big : &ink_mid;
            /* A long name keeps the smaller letters and shows more of itself. */
            if (lit && ink_width(font, name) > right - x - (star ? 28 : 0)) font = &ink_mid;
            int end = ink_text(font, x, y, name, ink, right - x - (star ? 28 : 0));
            if (star) wx_icon(end + 16, y, XI_STAR, 16, lit ? WX_DARK : p->wax_top);
        }
    }
    if (count > WX_ROWS) {
        /* How far down a long list, beside the rows. */
        int high = 344, size = high * WX_ROWS / (int)count, at;
        if (size < 14) size = 14;
        at = (int)((u64)first * (u64)(high - size) / (count - WX_ROWS));
        ink_fill(6, WX_ROW0 - 16, 9, WX_ROW0 - 16 + high, INK_TEXT, 40U);
        ink_fill(6, WX_ROW0 - 16 + at, 9, WX_ROW0 - 16 + at + size, p->wax_top, 256U);
    }
}

/* Whether the right side holds a picture, or a place for one. */
static int wx_has_picture(u32 item) {
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) return 1;
    /* Not read yet, in a list that has shown one: hold the place. A game known
     * to have none gets the wax. */
    return item < ITEM_MEDIA && view_takes_pictures() && picture_item != item &&
           wx_pictured == (view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U));
}

static void wx_picture(const struct wx_pour *p) {
    int w = 200, h = 200, x, y, shown = ink_picture_shown() && picture_width <= 288U &&
                                        picture_height <= 272U;
    if (shown) {
        w = (int)picture_width, h = (int)picture_height;
        if (w > 216) h = h * 216 / w, w = 216;
        if (h > 250) w = w * 250 / h, h = 250;
    }
    x = WX_HEROX - w / 2, y = WX_HEROY - h / 2;
    ink_box(x - 8, y - 8, x + w + 8, y + h + 8, 14, INK_TEXT);
    if (!shown) {
        ink_box(x, y, x + w, y + h, 8, p->deep_low);
        return;
    }
    art_draw(wx_art, picture_width, picture_blocks, picture_width, picture_height);
    {
        /* Shrunk by taking the nearest four and halving twice. */
        u32 sx = (picture_width << 16) / (u32)w, sy = (picture_height << 16) / (u32)h;
        for (int row = 0; row < h; row++) {
            u32 up = (u32)row * sy >> 16;
            u32 down = up + (w < (int)picture_width && up + 1U < picture_height);
            for (int column = 0; column < w; column++) {
                u32 u = (u32)column * sx >> 16;
                u32 next = u + (w < (int)picture_width && u + 1U < picture_width);
                ink_to[(y + row) * ink_w + x + column] =
                    ink_mix(ink_mix(wx_art[up * picture_width + u], wx_art[up * picture_width + next], 128U),
                            ink_mix(wx_art[down * picture_width + u], wx_art[down * picture_width + next], 128U),
                            128U);
            }
        }
    }
    wx_pictured = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
}

/* A game's details on a dark pill under its drop, like the status. */
static void wx_details(void) {
    struct look_lines details;
    if (!ink_details(&details)) return;
    int high = details.what[0] ? 48 : 28;
    ink_box(WX_HEROX - 124, 368, WX_HEROX + 124, 368 + high, 14, INK_BACK);
    ink_details_centred(&details, &ink_small, WX_HEROX, 382, 232, INK_TEXT, INK_SOFT);
}

static void wx_centred(int y, const struct ink_font *font, const char *text, u32 tone, int limit) {
    int width;
    if (font == &ink_mid && ink_width(font, text) > limit) font = &ink_small;
    width = ink_width(font, text);
    if (width > limit) width = limit;
    (void)ink_text(font, WX_HEROX - width / 2, y, text, tone, width + 4);
}

/* Words for the big drop of wax: what the chosen row is. */
static void wx_hero(u32 item) {
    char words[96], small[48];
    u32 behind = 0U, muted = 0U;
    const struct menu_node *node = 0;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
    if (node && node->kind == MENU_KIND_PAGE) {
        u8 rows[MENU_ROWS_MAX];
        behind = menu_page_rows(item & ITEM_INDEX, rows, &muted);
    } else if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
               list_known(node->target)) {
        behind = list_count(node->target);
    }
    wx_icon(WX_HEROX, WX_HEROY - (behind || item < ITEM_MEDIA ? 20 : 0), ink_item_icon(item), 76,
             WX_DARK);
    if (behind) {
        u32 n = append_number(small, 0U, behind);
        small[n] = 0;
        wx_centred(WX_HEROY + 40, &ink_big, small, WX_DARK, 120);
    } else if (item < ITEM_MEDIA) {
        wx_centred(WX_HEROY + 40, &ink_mid,
                   ink_system(catalog_system_name(catalog_entry_system(item)), words, sizeof(words)),
                   WX_DARK, 150);
    }
}

/* The time and the battery on their own dark pill: wax passes behind. */
static void wx_status(void) {
    ink_box(INK_SW - 160, 10, INK_SW - 8, 38, 14, INK_BACK);
    (void)ink_status(INK_SW - 18, 24, INK_TEXT);
}

static void wx_header(const struct wx_pour *p, u32 root, u32 level) {
    char words[96];
    u32 count = current_count(), length;
    wx_status();
    if (!level) {
#ifdef BIRD_GOODBYE
        (void)ink_text(&ink_big, 22, 30, LOOK_SAYS("Home"), p->wax_top, 200);
#else
        (void)ink_text(&ink_big, 22, 30, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)), p->wax_top, 200);
#endif
        return;
    }
    (void)ink_text(&ink_big, 22, 30, ink_place(root, words, sizeof(words)), p->wax_top, 300);
    if (count > WX_ROWS) {
        int end;
        length = append_number(words, 0U, selection + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, count);
        words[length] = 0;
        end = WX_LIST - 24;
        (void)ink_text(&ink_small, end - ink_width(&ink_small, words), 30, words, INK_SOFT, 120);
    }
}

/* The screen above the hints, into the buffer the screen does not hold. */
static void wx_compose(int unused) { /* for the film's cost count */
    u32 *to = wx_back[!wx_at.flip];
    struct wx_ball ball[WX_BALLS];
    u32 root, level, item, count = current_count();
    const struct wx_pour *p;
    int n = 0, sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    int picture = 0;
    float steps = (float)wx_at.wax / 256.0f;
    ink_where(&root, &level);
    p = wx_pour_of(root);
    if (wx_at.lut_key != root) wx_at.lut_key = root, wx_colours(p);
    item = count ? item_on_row(selection) : ITEM_NONE;
    (void)unused;
    for (u32 i = 0U; i < WX_DRIFT; i++) {
        float turn = steps * wx_drift[i].rate + wx_drift[i].phase;
        ball[n].x = wx_drift[i].x + wx_drift[i].ax * wx_wave(turn * 1.7f + 0.2f);
        ball[n].y = wx_drift[i].y + wx_drift[i].ay * wx_wave(turn);
        ball[n].r = wx_drift[i].r, ball[n].stretch = 0.0f;
        n++;
    }
    if (!sheet && count && item != ITEM_NONE && item_name(item)) {
        int line = wx_line_of(selection, count);
        picture = wx_has_picture(item);
        /* The bar under the chosen row, and the drip that follows it. */
        ball[n++] = (struct wx_ball){36.0f, (float)line, 19.0f, (float)(WX_LIST - 72)};
        if (wx_at.drip != line) {
            ball[n++] = (struct wx_ball){96.0f, (float)wx_at.drip, 15.0f, 0.0f};
            ball[n++] = (struct wx_ball){96.0f, (float)(wx_at.drip + line) * 0.5f, 8.0f, 0.0f};
            ball[n++] = (struct wx_ball){336.0f, (float)(wx_at.drip * 2 + line) / 3.0f, 9.0f, 0.0f};
        }
        if (!picture)
            ball[n++] = (struct wx_ball){(float)WX_HEROX, (float)WX_HEROY + 5.0f * wx_wave(steps * 0.19f),
                                         84.0f, 0.0f};
    }
    wx_field(ball, n);
    wx_paint(to);
    ink_into(to, INK_SW, INK_FOOT);
    if (sheet) {
        ink_sheet(wx_sheet, 384, p->wax_top);
        ink_into(to, INK_SW, INK_FOOT);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(52 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = wx_sheet[y * INK_W + x];
        ink_fill((INK_SW - INK_W) / 2, 48, (INK_SW + INK_W) / 2, 52, p->wax_top, 256U);
        wx_status();
        return;
    }
    wx_header(p, root, level);
    wx_rows(p, !level);
    if (item != ITEM_NONE && item_name(item)) {
        if (picture) wx_picture(p);
        else wx_hero(item);
        wx_details();
    }
    if (!count && view != VIEW_MENU) {
        char words[48];
        (void)ink_text(&ink_mid, 34, WX_ROW0, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                       INK_SOFT, 300);
    }
    {
        const char *note = selected_note();
        if (note) {
            char words[96];
            const char *shown = ink_note(note, words, sizeof(words));
            int width = ink_width(&ink_small, shown);
            if (width > 360) width = 360;
            ink_box(INK_SW - width - 30, INK_FOOT - 34, INK_SW - 8, INK_FOOT - 6, 9, INK_BACK);
            (void)ink_text(&ink_small, INK_SW - width - 19, INK_FOOT - 20, shown, INK_TEXT, 360);
        }
    }
}

/* ---- moving ---- */

static int wx_row_line(void) {
    u32 count = current_count();
    return count ? wx_line_of(selection, count) : WX_ROW0;
}

/* Preserve the exact dirty-row grouping, with four-pixel comparisons
 * and two quad copies per iteration for the full-width bands. */
static void wx_show(const u32 *from, int y, int h) {
    const xrgb_quad *in = (const xrgb_quad *)(from + y * INK_SW);
    volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)y * RG34XX_FB_STRIDE);
    for (int i = 0; i < INK_SW * h / 4; i += 2) {
        out[i] = in[i];
        out[i + 1] = in[i + 1];
    }
    BIRD_PROFILE_RECTANGLE(0, y, INK_SW, h);
}

static void wx_present(const u32 *to, const u32 *was, int shown) {
    int y = 0;
    while (y < INK_FOOT) {
        int from = y;
        while (y < INK_FOOT) {
            const xrgb_quad *a = (const xrgb_quad *)(to + y * INK_SW);
            const xrgb_quad *b = (const xrgb_quad *)(was + y * INK_SW);
            if (shown) {
                int i = 0;
                while (i < INK_SW / 4 && !((a[i] ^ b[i]) | (a[i + 1] ^ b[i + 1]))) i += 2;
                if (i == INK_SW / 4) break;
            }
            y++;
        }
        if (y > from) wx_show(to, from, y - from);
        else y++;
    }
    framebuffer_barrier();
}

static void wx_frame_at(u64 now) {
    int shown = wx_at.shown, line = wx_row_line();
    if (wx_at.started && now < wx_at.started + WX_MS) {
        u32 t = (u32)(now - wx_at.started);
        wx_at.wax = ink_ease(wx_at.wax_from, wx_at.wax_to, t, WX_MS);
        /* The drip is there in half the time. */
        wx_at.drip = t * 2U < WX_MS ? ink_ease(wx_at.drip_from, line, t * 2U, WX_MS) : line;
    } else {
        wx_at.started = 0U;
        wx_at.wax = wx_at.wax_to;
        wx_at.drip = line;
    }
    wx_compose(0);
    wx_present(wx_back[!wx_at.flip], wx_back[wx_at.flip], shown);
    wx_at.flip = !wx_at.flip;
}

static int look_frame(void) {
    u32 root, level, place, count;
    u64 now = boot_ms();
    int may, same, by = 0;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    count = current_count();
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = wx_at.shown && look_may_animate() && !saver && !menu_dim_level && WX_MS > 0U;
    same = wx_at.shown && view == wx_at.view && menu_page == wx_at.page && place == wx_at.place;
    if (same) by = (int)selection - (int)wx_at.chosen;
    if (!wx_at.shown) by = 0;
    else if (!same) by = 3;             /* into or out of a place: the wax is stirred */
    else if (by > 2) by = count > 2U && selection == count - 1U && !wx_at.chosen ? -1 : 2;
    else if (by < -2) by = count > 2U && !selection && wx_at.chosen == count - 1U ? 1 : -2;
    if (by) {
        wx_at.wax_from = wx_at.wax;
        wx_at.wax_to += by * 256;
        /* The drip starts where it was: in a new place, or across a jump, there is none. */
        wx_at.drip_from = same && wx_at.drip - wx_row_line() < 3 * WX_STEP &&
                                  wx_row_line() - wx_at.drip < 3 * WX_STEP
                              ? wx_at.drip : wx_row_line();
        /* One step already, so the first frame shows the press. */
        wx_at.started = may ? now - WX_FRAME_MS : 0U;
    }
    wx_at.view = view, wx_at.page = menu_page, wx_at.place = place, wx_at.chosen = selection;
    wx_frame_at(now);
    ink_show_foot(&wx_at.foot, wx_at.shown, level);
    wx_at.shown = 1;
    wx_at.next = now + WX_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the lamp, quiet. */
static int look_startup(void) {
    struct wx_ball ball[WX_BALLS];
    int n = 0;
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    wx_at.lut_key = MENU_NODE_PLAY, wx_colours(wx_pour_of(MENU_NODE_PLAY));
    for (u32 i = 0U; i < WX_DRIFT; i++) {
        ball[n].x = wx_drift[i].x + wx_drift[i].ax * wx_wave(wx_drift[i].phase * 1.7f + 0.2f);
        ball[n].y = wx_drift[i].y + wx_drift[i].ay * wx_wave(wx_drift[i].phase);
        ball[n].r = wx_drift[i].r, ball[n].stretch = 0.0f;
        n++;
    }
    wx_field(ball, n);
    wx_paint(wx_back[1]);
    ink_into(wx_back[1], INK_SW, INK_FOOT);
#ifdef BIRD_GOODBYE
    (void)ink_text(&ink_big, 22, 30, LOOK_SAYS("Home"), wx_pour_of(MENU_NODE_PLAY)->wax_top, 200);
#else
    (void)ink_text(&ink_big, 22, 30, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), wx_pour_of(MENU_NODE_PLAY)->wax_top, 200);
#endif
    wx_show(wx_back[1], 0, INK_FOOT);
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
    if (!wx_at.started || saver || menu_dim_level) return timeout_ms;
    wait = wx_at.next > now ? wx_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!wx_at.started || saver || menu_dim_level || now < wx_at.next) return;
    wx_at.next = now + WX_FRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    wx_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* The lamp's glass: the chosen row lies on a bar of wax with a drip under it. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 wax = 0xff6a2bU;
    char text[64];
    int h = 114 + v->count * 48, x0 = 160, x1 = 560, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0 - 3, top - 3, x1 + 3, bottom + 3, 63, 0x7a4a40U);
    for (int y = top; y < bottom; y++) {
        int d = y - top < 60 ? top + 60 - y : bottom - 1 - y < 60 ? y - (bottom - 61) : 0, in = 0;
        while (d && (60 - in) * (60 - in) + d * d > 60 * 60 + 60) in++;
        ink_fill(x0 + in, y, x1 - in, y + 1,
                 ink_mix(INK_BACK, WX_DARK, (u32)((y - top) * 256 / h)), 256U);
    }
    ink_text(&ink_mid, (INK_SW - ink_width(&ink_mid, v->title)) / 2, top + 30, v->title, INK_TEXT, 280);
    if (v->battery[0])
        ink_text(&ink_small, (INK_SW - ink_width(&ink_small, v->battery)) / 2, top + 54, v->battery, INK_SOFT, 80);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 92 + row * 48, lit = row == v->at;
        u32 tone = lit ? INK_BACK : INK_TEXT;
        if (lit) {
            ink_segment((float)(x0 + 46), (float)mid, (float)(x1 - 46), (float)mid, 21.0f, wax);
            ink_segment((float)(x0 + 70), (float)(mid + 14), (float)(x0 + 70), (float)(mid + 24), 4.0f, wax);
            ink_disc((float)(x0 + 70), (float)(mid + 27), 6.0f, wax);
        }
        ink_text(&ink_mid, x0 + 50, mid, ink_title(v->label[row], text, sizeof(text)), tone, 220);
        if (row == v->light) {
            int at = x1 - 62 - ink_width(&ink_small, v->value);
            ink_text(&ink_small, at, mid, v->value, tone, 80);
            ink_text(&ink_small, at - 16, mid, "<", tone, 20);
            ink_text(&ink_small, x1 - 56, mid, ">", tone, 20);
        }
    }
    int x = x0 + 74, y = bottom - 24;
    x = ink_text(&ink_small, x, y, "A  ", wax, 40);
    x = ink_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 130) + 24;
    x = ink_text(&ink_small, x, y, "B  ", wax, 40);
    ink_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 130);
    return (struct quick_rect){x0 - 3, top - 3, x1 + 3, bottom + 3};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_foot(INK_FOOT);
}
#endif
