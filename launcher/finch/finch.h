/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Finch: a small cafe (apps/finch/README.md). Home is a counter of drinks and
 * treats, one for each part of the menu; every other page is a menu card beside
 * a window, with the treat of its part on the table. The window, the walls and
 * the bird follow the time of day. A press is shown in the first frame; then the
 * treat hops and steams for a few seconds, and after that nothing moves and
 * nothing wakes.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file only draws, and says what the D-pad means on
 * the counter. Nothing is held of the screen but one band of it: a part of the
 * screen is drawn a band at a time and copied. Part of bird-launcher.c, a look
 * (launcher/bird-look.h). */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h"

#define FW 720
#define FH 480
#define FN_BAND 64
#ifndef FINCH_REST_MS
#define FINCH_REST_MS 5000U /* steam, after the last press. 0: nothing ever moves */
#endif
#define FN_HOP_FRAME_MS 33U
#define FN_HOP_FRAMES 7U
#define FN_STEAM_FRAME_MS 100U
#define FN_ZONE_CACHE "/run/bird/finch-zone"

#define FN_INK 0x70484cU
#define FN_SOFT 0x8f6e72U
#define FN_CREAM 0xfff7e8U
#define FN_MILK 0xfffcf4U
#define FN_ROSE 0xc9566eU /* white on it: 4 to 1 */
#define FN_PINK 0xf5aab4U
#define FN_PEACH 0xfac096U
#define FN_BUTTER 0xfcdc8aU
#define FN_MINT 0xaed8beU
#define FN_SAGE 0x8cb48cU
#define FN_WOOD 0xc98f6aU
#define FN_WOOD_DARK 0xa86e50U
#define FN_MUTED 0xb29a94U

enum { FN_MORNING, FN_DAY, FN_EVENING, FN_NIGHT };

static const struct fn_mood {
    u32 wall, dot, sky_top, sky_low, shade; /* shade: how much the room is dimmed */
} fn_mood[4] = {
    {0xfbe7d8U, 0xf6d5c3U, 0xaecdeeU, 0xfdd9c0U, 0U},
    {0xf4ece0U, 0xe9ddcaU, 0x93c3ecU, 0xd9eefaU, 0U},
    {0xf3d9d6U, 0xeac4c6U, 0x9c93ccU, 0xf9b792U, 14U},
    {0xcfbfd6U, 0xc0aecbU, 0x2c3261U, 0x55588aU, 52U},
};

/* What is being drawn, and the band of the screen it is drawn into. */
static u32 fn_band[FW * FN_BAND] __attribute__((aligned(16)));
static int fn_x0, fn_y0, fn_x1, fn_y1; /* what may be written */
static u32 fn_period = FN_DAY;
static u32 fn_age = 0xffffffffU; /* ms since the last press; large: at rest */
static int fn_bare;              /* before the buttons work: the room alone */

static int fn_shown;
static struct fn_key {
    u32 code, first, count, selection, pending, replacement, period, ready, searched, key,
        picture, picture_width, marks;
    int battery, charging;
} fn_was;
static u64 fn_input_ms, fn_next_ms;

/* ---- pixels ---- */

static inline u32 fn_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static u32 fn_dim(u32 tone) { return fn_mix(tone, 0x2a2048U, fn_mood[fn_period].shade); }

static inline u32 *fn_at(int x, int y) { return fn_band + (y - fn_y0) * FW + x; }

/* The part of a box that is in view. 0: none of it. */
static int fn_clip(int *x0, int *y0, int *x1, int *y1) {
    if (*x0 < fn_x0) *x0 = fn_x0;
    if (*y0 < fn_y0) *y0 = fn_y0;
    if (*x1 > fn_x1) *x1 = fn_x1;
    if (*y1 > fn_y1) *y1 = fn_y1;
    return *x0 < *x1 && *y0 < *y1;
}

static void fn_blend(int x, int y, u32 tone, u32 share) {
    if (x >= fn_x0 && x < fn_x1 && y >= fn_y0 && y < fn_y1 && share) {
        u32 *at = fn_at(x, y);
        *at = share >= 256U ? tone : fn_mix(*at, tone, share);
    }
}

/* The clipped band span has one colour and coverage. */
static inline void fn_run(u32 *out, int count, u32 tone, u32 share) {
    if (share >= 256U) {
        for (int i = 0; i < count; i++) out[i] = tone;
    } else {
        u32 keep = 256U - share, rb = (tone & 0xff00ffU) * share, g = (tone & 0x00ff00U) * share;
        for (int i = 0; i < count; i++) {
            u32 under = out[i];
            out[i] = (((under & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU) |
                     (((under & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U);
        }
    }
}

static void fn_box(int x, int y, int w, int h, u32 tone, u32 share) {
    int x0 = x, y0 = y, x1 = x + w, y1 = y + h;
    if (!fn_clip(&x0, &y0, &x1, &y1)) return;
    for (int row = y0; row < y1; row++) {
        u32 *out = fn_at(x0, row);
        fn_run(out, x1 - x0, tone, share);
    }
}

static u32 fn_root_of(u32 value) {
#if defined(__clang__)
    /* All drawing coordinates fit this exact-float range. Correct the
     * rounded hardware square root to the original integer floor. */
    if (value <= 0x00ffffffU) {
        u32 q = (u32)__builtin_elementwise_sqrt((float)value);
        if (q * q > value) q--;
        if ((q + 1U) * (q + 1U) <= value) q++;
        return q;
    }
#endif
    u32 r = 0U, bit = value ? 1U << ((31U - (u32)__builtin_clz(value)) & ~1U) : 0U;
    for (; bit; bit >>= 2) {
        if (value >= r + bit) value -= r + bit, r = (r >> 1) + bit;
        else r >>= 1;
    }
    return r;
}

/* A rounded rectangle with smooth corners. */
static inline u32 fn_corner_alpha(int dx, int dy, int radius, u32 share) {
    int cx = radius * 16 - dx * 16 - 8, cy = radius * 16 - dy * 16 - 8;
    u32 square = (u32)(cx * cx + cy * cy), edge = (u32)(radius * 16 + 8);
    if (square >= edge * edge) return 0U;
    if (radius > 0 && square < (edge - 15U) * (edge - 15U)) return share;
    int far = (int)edge - (int)fn_root_of(square);
    return far <= 0 ? 0U : far >= 16 ? share : share * (u32)far >> 4;
}
static void fn_round(int x, int y, int w, int h, int radius, u32 tone, u32 share) {
    int x0 = x, y0 = y, x1 = x + w, y1 = y + h;
    if (!share) return;
    if (radius * 2 > w) radius = w / 2;
    if (radius * 2 > h) radius = h / 2;
    if (radius < 0) radius = 0;
    if (!fn_clip(&x0, &y0, &x1, &y1)) return;
    for (int row = y0; row < y1; row++) {
        int in = row - y, dy = in < radius ? in : h - 1 - in < radius ? h - 1 - in : -1;
        if (dy < 0) {
            fn_run(fn_at(x0, row), x1 - x0, tone, share);
            continue;
        }
        /* Large corners have long fully empty/covered stretches. Solve
         * the two integer-circle thresholds once per row, and use the
         * original coverage only on the intervening edge pixels. */
        if (radius >= 8) {
            int cy = radius * 16 - dy * 16 - 8;
            u32 sy = (u32)(cy * cy), edge = (u32)(radius * 16 + 8);
            int empty = radius - (int)((fn_root_of(edge * edge - 1U - sy) + 8U) / 16U);
            u32 full_limit = (edge - 15U) * (edge - 15U);
            int full = sy < full_limit
                ? radius - (int)((fn_root_of(full_limit - 1U - sy) + 8U) / 16U)
                : radius;
            if (empty < 0) empty = 0;
            if (full < 0) full = 0;
            int left = x + empty > x0 ? x + empty : x0;
            int right = x + w - empty < x1 ? x + w - empty : x1;
            int lfull = x + full < right ? x + full : right;
            int rfull = x + w - full < right ? x + w - full : right;
            for (; left < lfull; left++) {
                u32 a = fn_corner_alpha(left - x, dy, radius, share);
                u32 *at = fn_at(left, row);
                if (a >= 256U) *at = tone;
                else if (a) *at = fn_mix(*at, tone, a);
            }
            if (left < rfull) {
                fn_run(fn_at(left, row), rfull - left, tone, share);
                left = rfull;
            }
            for (; left < right; left++) {
                u32 a = fn_corner_alpha(x + w - 1 - left, dy, radius, share);
                u32 *at = fn_at(left, row);
                if (a >= 256U) *at = tone;
                else if (a) *at = fn_mix(*at, tone, a);
            }
            continue;
        }
        int column = x0, end = x1 < x + radius ? x1 : x + radius;
        for (; column < end; column++) {
            u32 a = fn_corner_alpha(column - x, dy, radius, share);
            u32 *at = fn_at(column, row);
            if (a >= 256U) *at = tone;
            else if (a) *at = fn_mix(*at, tone, a);
        }
        end = x1 < x + w - radius ? x1 : x + w - radius;
        if (column < end) {
            fn_run(fn_at(column,row), end-column, tone, share);
            column = end;
        }
        for (; column < x1; column++) {
            u32 a = fn_corner_alpha(w - 1 - (column - x), dy, radius, share);
            u32 *at = fn_at(column, row);
            if (a >= 256U) *at = tone;
            else if (a) *at = fn_mix(*at, tone, a);
        }
    }
}

static void fn_disc(int cx, int cy, int r, u32 tone, u32 share) {
    fn_round(cx - r, cy - r, 2 * r, 2 * r, r, tone, share);
}

/* A card: its shadow, a line round it and its inside. */
static void fn_card(int x, int y, int w, int h, int radius, u32 line, u32 inside) {
    fn_round(x + 1, y + 4, w, h, radius, 0x5a3438U, 38U);
    fn_round(x, y, w, h, radius, line, 256U);
    fn_round(x + 3, y + 3, w - 6, h - 6, radius - 3, inside, 256U);
}

/* A drawing with its top left at (x, y), of its own size. faded: 0 to 256,
 * toward the wall, for what leads nowhere. */
static void fn_sprite(u32 which, int x, int y, u32 faded) {
    const struct fn_sprite *s = &fn_sprites[which];
    int size = s->size;
    if (x + size <= fn_x0 || x >= fn_x1 || y + size <= fn_y0 || y >= fn_y1) return;
    for (int row = y < fn_y0 ? fn_y0 - y : 0; row < size && y + row < fn_y1; row++) {
        const u8 *run = fn_runs + s->runs + fn_rows[s->rows + (u32)row];
        for (int at = x; at < x + size; run += 2) {
            int end = at + run[0];
            u32 entry = fn_palette[s->palette + run[1]], cover = entry >> 24;
            if (cover) {
                u32 tone = entry & 0xffffffU, share = cover + (cover >> 7);
                if (faded) share = share * (256U - faded) >> 8;
                int first = at < fn_x0 ? fn_x0 : at, last = end < fn_x1 ? end : fn_x1;
                if (first < last) fn_run(fn_at(first, y + row), last - first, tone, share);
            }
            at = end;
        }
    }
}

/* ---- letters ---- */

struct fn_font {
    const struct fn_glyph *glyphs;
    const u8 *bits;
    int ascent, dot;
};

static const struct fn_font fn_big = {fn_big_glyphs, fn_big_bits, FN_BIG_ASCENT, 3};
static const struct fn_font fn_mid = {fn_mid_glyphs, fn_mid_bits, FN_MID_ASCENT, 2};
static const struct fn_font fn_small = {fn_small_glyphs, fn_small_bits, FN_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters of dots know. */
static int fn_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct fn_glyph *fn_next(const struct fn_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2
               : s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0], index;
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            more = 0, code = '?';
            break;
        }
        code = code << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    index = code >= 32U && code < 127U ? code - 32U
            : code >= 160U && code < 256U ? code - 160U + 95U
            : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int fn_width(const struct fn_font *font, const char *text) {
    int width = 0;
    if (fn_coded(text)) {
        for (; *text; text++) width += 6 * font->dot;
        return width;
    }
    text = look_said(text);
    while (*text) width += fn_next(font, &text)->advance;
    return width;
}

/* The launcher's own dots, for the letters the face above does not have. */
static void fn_dots(const struct fn_font *font, int x, int y, const char *text, u32 tone, int limit) {
    int scale = font->dot, end = x + limit, top = y - 4 * scale;
    while (*text && x + 5 * scale <= end) {
        u32 code = (u8)*text++;
        u8 rows[8] = {0};
        if (language_byte((char)code) && code < 0x20U && code > menu_glyphs[0] && (u8)*text >= 0x80U) {
            u32 glyph = (code - menu_glyphs[0] - 1U) * 128U + ((u8)*text++ - 0x80U);
            const u8 *wide = menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U;
            for (int row = 0; glyph < menu_wide_glyphs && row < 12; row++) {
                u32 bits = (u32)wide[row * 2] | (u32)wide[row * 2 + 1] << 8;
                for (int i = 0; i < 12; i++)
                    if (bits >> (11 - i) & 1U)
                        fn_box(x + i * scale, top + (row - 2) * scale, scale, scale, tone, 256U);
            }
            x += 12 * scale;
            continue;
        }
        if (language_byte((char)code)) {
            if (code < 0x20U && code <= menu_glyphs[0])
                for (u32 i = 0U; i < 8U; i++) rows[i] = menu_glyphs[1U + (code - 1U) * 8U + i];
        } else if (code != ' ') {
            const struct glyph *g = find_glyph((char)code);
            for (u32 i = 0U; i < 7U; i++) rows[i + 1U] = g->row[i];
            if (code - 'a' < sizeof(font_mark)) rows[0] = font_mark[code - 'a'];
        }
        for (int row = 0; row < 8; row++)
            for (int i = 0; i < 5; i++)
                if (rows[row] >> (4 - i) & 1U)
                    fn_box(x + i * scale, top + row * scale, scale, scale, tone, 256U);
        x += 6 * scale;
    }
}

/* Draws from x with the middle of the letters at y, cut with three dots at
 * limit. Returns where it ended. */
static int fn_text(const struct fn_font *font, int x, int y, const char *text, u32 tone, int limit) {
    int top = y - font->ascent * 60 / 100 - 2, pen = x, end = x + limit, cut;
    int width = fn_width(font, text);
    if (fn_coded(text)) {
        fn_dots(font, x, y, text, tone, limit);
        return x + (width < limit ? width : limit);
    }
    text = look_said(text);
    cut = width > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct fn_glyph *g = fn_next(font, &text);
        if (pen + g->advance > end) break;
        int gx = pen + g->left, gy = top + g->top;
        if (gx < fn_x1 && gx + g->width > fn_x0 && gy < fn_y1 && gy + g->height > fn_y0)
            for (int row = 0; row < g->height; row++) {
                const u8 *bits = font->bits + g->at + (u32)row * g->width;
                for (int i = 0; i < g->width; i++)
                    if (bits[i]) fn_blend(gx + i, gy + row, tone, (u32)bits[i] + (bits[i] >> 7));
            }
        pen += g->advance;
    }
    if (cut) pen = fn_text(font, pen, y, "...", tone, limit);
    return pen;
}

static void fn_middle(const struct fn_font *font, int cx, int y, const char *text, u32 tone, int limit) {
    int width = fn_width(font, text);
    if (width > limit) width = limit;
    (void)fn_text(font, cx - width / 2, y, text, tone, limit);
}

/* A name over at most `most` lines, broken at spaces. */
static void fn_wrap(const struct fn_font *font, int cx, int y, int step, const char *text, u32 tone,
                    int limit, int most) {
    char line[96];
    for (int n = 0; n < most && *text; n++) {
        u32 length = 0U, fit = 0U;
        for (; text[length] && length + 1U < sizeof(line); length++) {
            line[length] = text[length];
            if (text[length + 1U] == ' ' || !text[length + 1U]) {
                line[length + 1U] = 0;
                if (fn_width(font, line) > limit) break;
                fit = length + 1U;
            }
        }
        if (!fit || n == most - 1) {
            fn_middle(font, cx, y + n * step, text, tone, limit);
            return;
        }
        line[fit] = 0;
        fn_middle(font, cx, y + n * step, line, tone, limit);
        text += fit;
        while (*text == ' ') text++;
    }
}

/* The menu's words are capitals; here they are written as a title is. */
static const char *fn_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (fn_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = !sentence && (c == ' ' || c == '&' || c == '/');
        out[length++] = c;
    }
    out[length] = 0;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') || (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* A game's or a song's name: the library keeps names in capitals. */
static const char *fn_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (fn_coded(name)) return name;
    for (const char *at = name; *at; at++)
        if (*at >= 'a' && *at <= 'z') return name;
    for (; name[length] && length + 1U < size; length++) out[length] = name[length];
    out[length] = 0;
    while (word < length) {
        u32 end = word;
        int roman = 1;
        while (end < length && out[end] != ' ') {
            if (out[end] != 'I' && out[end] != 'V' && out[end] != 'X') roman = 0;
            end++;
        }
        if (!roman)
            for (u32 i = word + 1U; i < end; i++)
                if (out[i] >= 'A' && out[i] <= 'Z' && out[i - 1U] != '-' && out[i - 1U] != '(')
                    out[i] = (char)(out[i] + 32);
        word = end + 1U;
    }
    return out;
}

/* "GAME BOY" is words and "SNES" is not. */
static const char *fn_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return fn_name(name, out, size);
    return name;
}

static const char *fn_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return fn_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return fn_system(name, out, size);
    return fn_name(name, out, size);
}

/* A setting or a line of information: its name and what it says. */
static const char *fn_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    label = node->label;
    if (!text[0] || string_length(label) >= string_length(text)) return 0;
    text += string_length(label);
    while (*text == ' ' || *text == ':') text++;
    *name = label;
    return text;
}

/* ---- the time of day, in the Clock app's zone ---- */

static struct { char zone[64]; u8 known; } fn_clock;

/* Days since 1970 to a year (H. Hinnant's civil_from_days). */
static u32 fn_year(long seconds) {
    long z = seconds / 86400 + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    return (u32)(yoe + era * 400 + (mp >= 10 ? 1 : 0));
}

static long fn_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long fn_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = fn_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? fn_days((long)year + 1, 1, 1) : fn_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static __attribute__((noinline, minsize)) long fn_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = fn_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = fn_year(utc + rule->std * 60L);
    start = fn_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = fn_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

static u32 fn_now(void) {
#ifdef FINCH_HOUR /* for films and pictures */
    u32 hour = FINCH_HOUR;
#else
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    long local = (long)now.sec + fn_offset((long)now.sec);
    u32 hour = local < 0 ? 12U : (u32)(local % 86400 / 3600);
#endif
    return hour >= 5U && hour < 11U ? FN_MORNING : hour >= 11U && hour < 17U ? FN_DAY
           : hour >= 17U && hour < 20U ? FN_EVENING : FN_NIGHT;
}

/* The zone as it was this boot, so that the menu after a game is right from its
 * first picture. In memory. */
static __attribute__((noinline, minsize)) void fn_recall_zone(void) {
    long count = read_small_file(FN_ZONE_CACHE, fn_clock.zone, sizeof(fn_clock.zone) - 1U);
    fn_clock.zone[count > 0 ? count : 0] = 0;
}

/* The Clock app's zone, read once, when the card is there. */
static __attribute__((noinline, minsize)) void fn_read_zone(void) {
    char text[1024];
    u32 n = 0U;
    long count, fd;
    fn_clock.known = 1U;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            for (n = 0U; n + 1U < sizeof(fn_clock.zone) && at + 5 + (long)n < count && line[5 + n] > ' '; n++)
                fn_clock.zone[n] = line[5 + n];
        }
        while (at < count && text[at] != '\n') at++;
        at++;
    }
    fn_clock.zone[n] = 0;
    fd = fixed_create(FN_ZONE_CACHE, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd >= 0) {
        (void)sys_write((int)fd, fn_clock.zone, n);
        sys_close((int)fd);
    }
}

/* ---- the room ---- */

/* The six-pixel wallpaper mark is always drawn on the plain wall.
 * Its radius-three coverage has two 160/256 edge pixels on the outer
 * four rows; every other covered pixel is solid. */
static inline void fn_wall_dot(int x, int y, u32 tone, u32 edge) {
    int top = y < fn_y0 ? fn_y0 : y, bottom = y + 6 > fn_y1 ? fn_y1 : y + 6;
    for (int row = top; row < bottom; row++) {
        int dy = row - y, inset = dy == 0 || dy == 5, feather = dy < 2 || dy >= 4;
        int first = x + inset, last = x + 5 - inset;
        if (feather) {
            if (first >= fn_x0 && first < fn_x1) *fn_at(first, row) = edge;
            if (last >= fn_x0 && last < fn_x1) *fn_at(last, row) = edge;
            first++;
            last--;
        }
        if (first < fn_x0) first = fn_x0;
        if (last >= fn_x1) last = fn_x1 - 1;
        for (int col = first; col <= last; col++) *fn_at(col, row) = tone;
    }
}

/* The wall, with its spotted paper, and the striped awning over it. */
static void fn_wall(void) {
    const struct fn_mood *m = &fn_mood[fn_period];
    fn_box(0, 0, FW, FH, m->wall, 256U);
    u32 dot_edge = fn_mix(m->wall, m->dot, 160U);
    for (int y = 44; y < 440; y += 26) {
        if (y + 6 <= fn_y0 || y >= fn_y1) continue;
        for (int x = (y / 26 & 1) ? 6 : 24; x < FW; x += 36)
            if (x + 6 > fn_x0 && x < fn_x1) fn_wall_dot(x, y, m->dot, dot_edge);
    }
    if (fn_y0 >= 46) return;
    for (int x = 0, i = 0; x < FW; x += 40, i++) {
        u32 tone = fn_dim(i & 1 ? FN_CREAM : FN_PINK);
        fn_box(x, 0, 40, 26, tone, 256U);
        fn_round(x, 6, 40, 36, 20, tone, 256U);
    }
    fn_box(0, 0, FW, 5, fn_dim(FN_ROSE), 256U);
}

/* The counter's front, where the buttons are told. */
static void fn_counter(void) {
    fn_box(0, 440, FW, 40, fn_dim(FN_WOOD_DARK), 256U);
    fn_box(0, 440, FW, 5, fn_dim(0xe8b992U), 256U);
    for (int x = 90; x < FW; x += 180) fn_box(x, 447, 2, 33, 0x5a3438U, 60U);
}

/* The arched window: the sky of the hour, and the finch on its sill. */
static void fn_window(int x, int y, int w, int h, int bird_hop) {
    const struct fn_mood *m = &fn_mood[fn_period];
    if (x - 12 >= fn_x1 || x + w + 12 <= fn_x0 || y >= fn_y1 || y + h + 24 <= fn_y0) return;
    fn_round(x - 7, y - 7, w + 14, h + 30, w / 2 + 7, fn_dim(FN_WOOD), 256U);
    for (int row = 0; row < h; row++) {
        int inset = 0, r = w / 2;
        if (row < r) inset = r - (int)fn_root_of((u32)(r * r - (r - row) * (r - row)));
        fn_box(x + inset, y + row, w - 2 * inset, 1,
               fn_mix(m->sky_top, m->sky_low, (u32)(row * 256 / h)), 256U);
    }
    if (fn_period == FN_NIGHT) {
        static const signed char star[][2] = {{20, 60}, {44, 34}, {70, 78}, {96, 52}, {30, 100},
                                              {108, 96}, {58, 112}, {84, 24}};
        for (u32 i = 0U; i < 8U; i++)
            if (star[i][0] < w - 8 && star[i][1] < h - 8) fn_disc(x + star[i][0], y + star[i][1], 2, 0xfff0c0U, 230U);
        fn_disc(x + w * 2 / 3, y + h / 4 + 6, 17, 0xfbeeb8U, 256U);
        fn_disc(x + w * 2 / 3 - 9, y + h / 4, 14, fn_mix(m->sky_top, m->sky_low, 60U), 256U);
    } else {
        int sy = fn_period == FN_DAY ? y + h / 4 : fn_period == FN_MORNING ? y + h * 2 / 5 : y + h * 3 / 5;
        u32 sun = fn_period == FN_EVENING ? 0xffa278U : 0xffd97aU;
        fn_disc(x + w * 2 / 3, sy, 26, sun, 70U);
        fn_disc(x + w * 2 / 3, sy, 18, sun, 256U);
        u32 cloud = fn_period == FN_EVENING ? 0xf9d0d0U : 0xffffffU;
        fn_round(x + 14, y + h * 2 / 3 - 12, 52, 18, 9, cloud, 236U);
        fn_disc(x + 32, y + h * 2 / 3 - 12, 13, cloud, 236U);
    }
    /* Hills and a roof or two. */
    fn_round(x - 2, y + h - 24, w * 2 / 3, 40, 24, fn_dim(FN_SAGE), 256U);
    fn_round(x + w / 2, y + h - 34, w / 2 + 2, 50, 28, fn_dim(0x7aa681U), 256U);
    fn_box(x + w / 2 - 1, y, 3, h, fn_dim(FN_WOOD), 256U);
    fn_round(x - 14, y + h, w + 28, 12, 6, fn_dim(0xe8b992U), 256U);
    fn_round(x - 10, y + h + 10, w + 20, 6, 3, fn_dim(FN_WOOD_DARK), 256U);
    if (!fn_bare)
        fn_sprite(2U * FN_TREATS + (fn_period == FN_NIGHT ? 1U : 0U), x + 8,
                  y + h - FN_BIRD + 5 - bird_hop, 0U);
}

/* A pill with the battery's level. */
BAR_PUT(finch_mark_put, fn_box(x, y, 1, 1, colour, share))

static void fn_battery(int x, int y) {
    char text[8];
    u32 length = 0U;
    u32 tone = charging_state == 1 ? 0x3c8c52U : FN_INK;
    int right = x + 92, known = battery_percent >= 0 && battery_percent <= 100;
    int icon = known && bar_battery_icon(), number = known && bar_battery_percent();
    int wide = icon && number ? 92 : icon ? 50 : 62;
    if (icon || number) {
        x = right - wide;
        fn_round(x, y, wide, 24, 12, FN_CREAM, 236U);
    } else {
        x = right;
    }
    if (icon) {
        fn_round(x + 10, y + 6, 26, 12, 4, tone, 256U);
        fn_round(x + 12, y + 8, 22, 8, 2, FN_CREAM, 256U);
        fn_round(x + 36, y + 9, 3, 6, 1, tone, 256U);
        fn_box(x + 13, y + 9, battery_percent / 5, 6, charging_state == 1 ? 0x6cc07cU : FN_ROSE, 256U);
    }
    if (number) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        (void)fn_text(&fn_small, x + (icon ? 44 : 12), y + 12, text, tone, 46);
    }
    /* The marks sit on a pill of their own. */
    int marks = bar_marks_wide();
    if (!marks) return;
    fn_round(x - marks - 16, y, marks + 12, 24, 12, FN_CREAM, 236U);
    (void)draw_bar_smooth(finch_mark_put, x - 10, y + 3, FN_INK, BAR_BOLD);
}

/* ---- treats ---- */

/* The part of the menu a node belongs to. */
static u32 fn_part_of(u32 node) {
    u32 guard = 8U;
    while (node > MENU_ROOTS && guard--) node = menu_parent(node);
    return node;
}

static u32 fn_treat_of(u32 root) {
    switch (root) {
    case MENU_NODE_PLAY: return FN_CAKE;
    case MENU_NODE_LISTEN: return FN_BOBA;
    case MENU_NODE_READ: return FN_TEACUP;
    case MENU_NODE_WATCH: return FN_PARFAIT;
    case MENU_NODE_CREATE: return FN_CUPCAKE;
    case MENU_NODE_TOOLS: return FN_CROISSANT;
    case MENU_NODE_RECENT: return FN_LATTE;
    case MENU_NODE_MANAGE: return FN_TEAPOT;
    case MENU_NODE_QUIT: return FN_BEDTIME;
    case MENU_NODE_FAVORITES: return FN_MACARON;
    case MENU_NODE_COLLECTIONS: return FN_JAR;
    default: return FN_CUPCAKE;
    }
}

static int fn_hot(u32 treat) {
    return treat == FN_TEACUP || treat == FN_CROISSANT || treat == FN_LATTE ||
           treat == FN_TEAPOT || treat == FN_BEDTIME || treat == FN_TOGO;
}

/* The hop after a press; the first frame already shows the treat raised. */
static int fn_hop(void) {
    static const signed char up[FN_HOP_FRAMES] = {6, 9, 10, 8, 5, 3, 4};
    u32 step = fn_age / FN_HOP_FRAME_MS;
    return step < FN_HOP_FRAMES ? up[step] : 4;
}

/* Steam over a warm drink: three threads of soft puffs that rise while it is
 * fresh and thin away to one still wisp. A cold treat twinkles instead, and
 * then does not. cx, top: over the middle of the cup. */
static void fn_fresh(u32 treat, int cx, int top, int size) {
    static const signed char sway[16] = {0, 2, 4, 5, 6, 5, 4, 2, 0, -2, -4, -5, -6, -5, -4, -2};
    int moving = fn_age < FINCH_REST_MS;
    u32 tick = moving ? fn_age / FN_STEAM_FRAME_MS : 0U;
    /* Full until the last second, then thinner and thinner. */
    u32 strength = !moving ? 0U
                   : FINCH_REST_MS - fn_age >= 1024U ? 256U : (FINCH_REST_MS - fn_age) / 4U;
    int reach = size * 3 / 10;
    /* Rosy by day, or it would be lost against the pale wall. */
    u32 steam = fn_period == FN_NIGHT ? 0xffffffU : 0xc7a9b4U;
    if (fn_hot(treat)) {
        for (int i = 0; i < reach; i += 3) { /* the still wisp */
            int x = cx + sway[(i / 3) & 15] * size / 200;
            fn_disc(x, top - i, size > 100 ? 4 : 3, steam,
                    (u32)(150 - i * 140 / reach) * (256U - strength * 3U / 4U) >> 8);
        }
        if (!strength) return;
        for (u32 thread = 0U; thread < 2U; thread++)
            for (u32 n = 0U; n < 6U; n++) {
                int rise = (int)((tick * 3U + n * (u32)reach / 6U + thread * 7U) % (u32)reach);
                int x = cx + (thread ? size / 8 : -size / 8) +
                        sway[((u32)rise / 4U + tick + thread * 8U) & 15U] * size / 130;
                u32 alpha = (u32)(190 - rise * 180 / reach) * strength >> 8;
                fn_disc(x, top - rise, (size > 100 ? 4 : 3) + rise * 4 / reach, steam, alpha);
            }
    } else if (strength) {
        static const signed char spot[3][2] = {{-42, 30}, {40, 4}, {34, 58}};
        for (u32 n = 0U; n < 3U; n++) {
            u32 phase = (tick + n * 4U) % 12U;
            int r = (int)(phase < 6U ? phase : 11U - phase) * size / 150 + 1;
            int x = cx + spot[n][0] * size / 100, y = top + spot[n][1] * size / 100;
            fn_round(x - 1, y - 2 * r, 3, 4 * r, 1, 0xffffffU, strength);
            fn_round(x - 2 * r, y - 1, 4 * r, 3, 1, 0xffffffU, strength);
        }
    }
}

/* A treat on its place, with the top of its drawing at y. */
static void fn_treat(u32 treat, int x, int y, int big, u32 faded, int chosen) {
    int size = big ? FN_BIG : FN_SMALL;
    if (chosen) {
        /* Its shadow stays on the shelf while it is up. */
        fn_round(x + size / 5, y + size * 89 / 100, size * 3 / 5, size / 13, size / 26, 0x5a3438U, 40U);
        y -= fn_hop() * (big ? 2 : 1);
    }
    fn_sprite((big ? FN_TREATS : 0U) + treat, x, y, faded);
    if (chosen)
        fn_fresh(treat, x + size / 2 - (treat == FN_TEAPOT ? size / 20 : 0),
                 y + size * (treat == FN_CROISSANT ? 36 : treat == FN_TOGO ? 4 : 22) / 100, size);
}

/* ---- home: the counter ---- */

static int fn_home(void) { return view == VIEW_MENU && !menu_page; }

/* Where a place on the counter is. A last shelf that is not full is centred. */
static void fn_place(u32 row, u32 count, int *x, int *y) {
    u32 shelves = (count + 2U) / 3U, shelf = row / 3U;
    u32 on = shelf + 1U == shelves ? count - shelf * 3U : 3U;
    int step = shelves > 3U ? 96 : 128;
    *x = 14 + (int)(row % 3U) * 176 + (int)(3U - on) * 88;
    *y = 46 + (int)shelf * step + (int)(shelves < 3U ? (3U - shelves) * 64U : 0U);
}

static void fn_cell(u32 row, u32 count) {
    u32 item = item_on_row(row);
    char title[64];
    const char *name;
    int x, y, chosen = row == selection, muted, width;
    fn_place(row, count, &x, &y);
    if (chosen) look_chosen(y, y + 128);
    if (x >= fn_x1 || x + 172 <= fn_x0 || y - 12 >= fn_y1 || y + 130 <= fn_y0) return;
    muted = row_is_muted(row);
    if (chosen) {
        fn_round(x + 18, y + 2, 136, 122, 40, fn_dim(FN_ROSE), 256U);
        fn_round(x + 21, y + 5, 130, 116, 37, fn_dim(0xfff0e4U), 256U);
    }
    name = fn_title(item, title, sizeof(title));
    fn_treat(item >= ITEM_NODE && item < ITEM_SYSTEM ? fn_treat_of(item & ITEM_INDEX) : FN_CUPCAKE,
             x + 40, y + 9, 0, muted ? 150U : 0U, chosen);
    width = fn_width(&fn_small, name) + 22;
    if (width > 166) width = 166;
    fn_round(x + 86 - width / 2, y + 103, width, 23, 11, chosen ? FN_ROSE : FN_CREAM, 256U);
    fn_middle(&fn_small, x + 86, y + 114, name, chosen ? 0xffffffU : muted ? FN_MUTED : FN_INK, 150);
    if (is_item_favorite(item)) fn_disc(x + 132, y + 22, 6, FN_ROSE, 256U);
}

static void fn_shelves(u32 count) {
    u32 shelves = (count + 2U) / 3U;
    for (u32 shelf = 0U; shelf < shelves; shelf++) {
        int x, y;
        fn_place(shelf * 3U + (count - shelf * 3U < 3U ? 0U : 1U), count, &x, &y);
        fn_round(12, y + 95, 528, 11, 5, fn_dim(FN_WOOD), 256U);
        fn_box(16, y + 95, 520, 3, fn_dim(0xe8b992U), 256U);
        fn_box(20, y + 106, 512, 4, 0x5a3438U, 30U);
    }
}

/* The bottom of the home window: a little chalk board with a cup. */
static void fn_board(void) {
    fn_card(572, 272, 118, 98, 14, fn_dim(FN_WOOD), fn_dim(0x5c6e66U));
    fn_round(610, 320, 40, 30, 12, 0xfff7e8U, 220U);
    fn_round(614, 324, 32, 22, 9, fn_dim(0x5c6e66U), 256U);
    fn_round(645, 325, 14, 15, 7, 0xfff7e8U, 220U);
    fn_round(648, 328, 8, 9, 4, fn_dim(0x5c6e66U), 256U);
    fn_round(602, 354, 58, 4, 2, 0xfff7e8U, 220U);
    fn_disc(617, 305, 3, 0xfff7e8U, 190U);
    fn_disc(622, 296, 3, 0xfff7e8U, 190U);
    fn_disc(640, 303, 3, 0xfff7e8U, 190U);
    fn_disc(636, 294, 3, 0xfff7e8U, 190U);
    fn_disc(631, 310, 3, 0xfff7e8U, 190U);
}

static void fn_counter_page(void) {
    u32 count = current_count();
    fn_shelves(count);
    for (u32 i = 0U; i < count; i++) fn_cell(i, count);
    fn_window(562, 66, 140, 164, fn_hop() > 4 ? fn_hop() - 4 : 0);
    fn_board();
    fn_battery(585, 394);
}

/* ---- the menu card ---- */

#define FN_LIST_X 16
#define FN_LIST_W 436
#define FN_ROWS_Y 112
#define FN_PITCH 35
#define FN_SIDE 466 /* the window, the table and the treat */
#define FN_NOTE_X 30 /* what is queued, or a row's note */
#define FN_NOTE_Y 402
#define FN_NOTE_W 408

static int fn_row_y(u32 row) { return FN_ROWS_Y + (int)row * FN_PITCH; }

static void fn_line(int y, const char *name, const char *value, int lit, int muted, int changes,
                    int loved) {
    int x = FN_LIST_X + 24, end = FN_LIST_X + FN_LIST_W - 24;
    u32 tone = lit ? 0xffffffU : muted ? FN_MUTED : FN_INK;
    if (y + 20 <= fn_y0 || y - 20 >= fn_y1) return;
    if (lit) fn_round(FN_LIST_X + 10, y - 17, FN_LIST_W - 20, 34, 17, FN_ROSE, 256U);
    else fn_box(x, y + 17, end - x, 1, 0xf0ded0U, 256U);
    if (value) {
        if (changes) {
            (void)fn_text(&fn_mid, end - 8, y, ">", lit ? 0xffffffU : FN_ROSE, 16);
            end -= 16;
        }
        int width = fn_width(&fn_mid, value);
        if (width > 180) width = 180;
        end -= width;
        (void)fn_text(&fn_mid, end, y, value, lit ? 0xffffffU : FN_ROSE, width + 2);
        if (changes) {
            end -= 16;
            (void)fn_text(&fn_mid, end, y, "<", lit ? 0xffffffU : FN_ROSE, 16);
        }
        end -= 12;
    }
    if (loved) {
        fn_disc(end - 11, y - 3, 4, lit ? 0xffffffU : FN_ROSE, 256U);
        fn_disc(end - 5, y - 3, 4, lit ? 0xffffffU : FN_ROSE, 256U);
        for (int i = 0; i < 7; i++) fn_box(end - 14 + i, y - 1 + i, 13 - 2 * i, 1, lit ? 0xffffffU : FN_ROSE, 256U);
        end -= 22;
    }
    (void)fn_text(&fn_mid, x, y, name, tone, end - x);
}

static void fn_entry(u32 index, int y) {
    u32 item = item_on_row(index);
    char a[96], b[64];
    const char *name = item_name(item), *value;
    if (!name) return;
    value = fn_value(item, &name);
    name = value ? fn_case(name, a, sizeof(a), 0) : fn_title(item, a, sizeof(a));
    fn_line(y, name, value ? fn_case(value, b, sizeof(b), 0) : 0, index == selection,
            view == VIEW_MENU && row_is_muted(index),
            value && index == selection && menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING,
            view == VIEW_ADD ? add_row_is_member(index)
                             : view != VIEW_FAVORITES && is_item_favorite(item));
}

/* The name of the page. */
static const char *fn_heading(char *out, u32 size) {
    u32 node;
    if (view == VIEW_SEARCH) return fn_case(menu_word[WORD_SEARCH_HINT], out, size, 1);
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return fn_system(catalog_system_name(active_system), out, size);
    if (view == VIEW_ADD) return fn_title(add_item, out, size);
    if (view == VIEW_CHOICES) return fn_title(choices.item, out, size);
    node = view == VIEW_MENU ? menu_page : view_node();
    return node ? fn_case(menu_node[node].label, out, size, 0) : "";
}

/* What the page is part of. */
static u32 fn_part(void) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    if (view == VIEW_GAMES || view == VIEW_SEARCH || view == VIEW_CHOICES) return MENU_NODE_PLAY;
    return node ? fn_part_of(node) : MENU_NODE_PLAY;
}

static void fn_page_card(void) {
    char title[96], place[24];
    u32 count = current_count(), first;
    fn_card(FN_LIST_X, 50, FN_LIST_W, 384, 22, fn_dim(FN_PINK), FN_MILK);
    fn_round(FN_LIST_X + 10, 58, FN_LIST_W - 20, 34, 14, FN_CREAM, 256U);
    fn_disc(FN_LIST_X + 30, 75, 6, FN_PEACH, 256U);
    fn_disc(FN_LIST_X + FN_LIST_W - 30, 75, 6, FN_MINT, 256U);
    fn_middle(&fn_big, FN_LIST_X + FN_LIST_W / 2, 75, fn_heading(title, sizeof(title)), FN_INK, 330);
    if (!count) {
        if (view != VIEW_MENU)
            fn_middle(&fn_mid, FN_LIST_X + FN_LIST_W / 2, 200,
                      fn_case(menu_word[WORD_LOADING], title, sizeof(title), 1), FN_SOFT, 380);
        return;
    }
    first = view == VIEW_ADD ? (selection > 7U ? selection - 7U : 0U) : viewport_first(view, selection);
    for (u32 i = 0U; i < 9U && first + i < count; i++)
        fn_entry(first + i, fn_row_y(i));
    if (count > 9U) {
        /* Where in the list this is. */
        u32 length = append_number(place, 0U, selection + 1U);
        place[length++] = '/';
        length = append_number(place, length, count);
        place[length] = 0;
        fn_round(FN_LIST_X + FN_LIST_W / 2 - 40, 424, 80, 20, 10, fn_dim(FN_PINK), 256U);
        fn_middle(&fn_small, FN_LIST_X + FN_LIST_W / 2, 434, place, FN_INK, 76);
    }
}

static void fn_search_card(void) {
    char text[SEARCH_MAX + 8U], word[48];
    u32 length = 0U, first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    fn_card(16, 46, 688, 390, 22, fn_dim(FN_PINK), FN_MILK);
    fn_round(32, 58, 656, 38, 19, FN_CREAM, 256U);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = fn_text(&fn_big, 52, 77, text, FN_INK, 500);
        fn_box(end + 3, 65, 3, 24, FN_ROSE, 256U);
        length = append_number(text, 0U, search_count);
        text[length] = 0;
        (void)fn_text(&fn_small, 668 - fn_width(&fn_small, text), 77, text, FN_SOFT, 80);
    } else {
        fn_text(&fn_mid, 52, 77, fn_case(menu_word[WORD_SEARCH_HINT], word, sizeof(word), 1), FN_SOFT, 600);
    }
    if (search_length && !search_count)
        fn_middle(&fn_mid, 360, 160, fn_case(menu_word[WORD_NO_MATCH], word, sizeof(word), 1), FN_SOFT, 500);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 118 + (int)i * 33;
        u32 row = first + i;
        if (row == selection) fn_round(32, y - 16, 656, 32, 16, FN_ROSE, 256U);
        (void)fn_text(&fn_mid, 52, y, fn_title(item_on_row(row), title, sizeof(title)),
                      row == selection ? 0xffffffU : FN_INK, 616);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56, y = 290 + (int)search_key_row(key) * 34;
        int width = wide ? 112 : 56, lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char label[32];
        const char *shown = !wide ? letter
                            : fn_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      label, sizeof(label), 1);
        fn_round(x + 3, y - 15, width - 6, 30, 15, lit ? FN_ROSE : FN_CREAM, 256U);
        fn_middle(wide ? &fn_small : &fn_mid, x + width / 2, y, shown, lit ? 0xffffffU : FN_INK, width - 8);
    }
}

static void fn_choices_card(void) {
    char title[96], value[64], head[32];
    const char *note = choices_note();
    fn_card(FN_LIST_X, 50, FN_LIST_W, 384, 22, fn_dim(FN_PINK), FN_MILK);
    fn_middle(&fn_big, FN_LIST_X + FN_LIST_W / 2, 80, fn_heading(title, sizeof(title)), FN_INK, 390);
    for (u32 row = 0U; row < current_count(); row++) {
        int y = 140 + (int)row * 90, lit = row == selection, fixed = !row && !choices.emulators;
        (void)fn_text(&fn_small, 46, y, fn_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head,
                                                sizeof(head), 0), FN_SOFT, 300);
        fn_round(34, y + 16, 400, 40, 20, lit ? FN_ROSE : FN_CREAM, 256U);
        fn_middle(&fn_mid, 234, y + 36, fn_case(row ? choices_power_text() : choices_core_text(), value,
                                                sizeof(value), 0),
                  lit ? 0xffffffU : fixed ? FN_MUTED : FN_INK, 300);
        if (!fixed) {
            (void)fn_text(&fn_mid, 52, y + 36, "<", lit ? 0xffffffU : FN_ROSE, 16);
            (void)fn_text(&fn_mid, 406, y + 36, ">", lit ? 0xffffffU : FN_ROSE, 16);
        }
    }
    if (note) fn_middle(&fn_small, 234, 340, fn_case(note, title, sizeof(title), 1), FN_SOFT, 400);
}

/* A game's picture, pinned up as a photograph. */
static void fn_photo(void) {
    static u32 small[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
    static u32 small_item = ITEM_NONE;
    int w = (int)picture_width, h = (int)picture_height, x, y;
    if (small_item != picture_item || fn_y0 == 0) {
        art_draw(small, picture_width, picture_blocks, picture_width, picture_height);
        small_item = picture_item;
    }
    if (w > 224) h = h * 224 / w, w = 224;
    if (h > 248) w = w * 248 / h, h = 248;
    x = FN_SIDE + 119 - w / 2, y = 186 - h / 2;
    fn_card(x - 9, y - 9, w + 18, h + 34, 8, FN_CREAM, 0xfffcf4U);
    for (int row = y < fn_y0 ? fn_y0 - y : 0; row < h && y + row < fn_y1; row++) {
        const u32 *from = small + (u32)(row * (int)picture_height / h) * picture_width;
        for (int i = 0; i < w; i++)
            fn_blend(x + i, y + row, from[i * (int)picture_width / w] & 0xffffffU, 256U);
    }
    fn_round(x + w / 2 - 30, y - 20, 60, 20, 4, FN_MINT, 210U);
}

/* The window over the table, and on it what the page is about. */
static void fn_side(void) {
    u32 item = item_on_row(selection);
    int picture = view_takes_pictures() && picture_width && picture_item == selected_game() &&
                  view != VIEW_ADD && view != VIEW_CHOICES;
    int game = view != VIEW_MENU && view != VIEW_ADD && view != VIEW_CHOICES && item < ITEM_MEDIA &&
               current_count();
    char title[96], system[64];
    const char *name;
    if (fn_x1 <= FN_SIDE - 12) return;
    /* The table. */
    fn_round(FN_SIDE, 368, 240, 14, 7, fn_dim(0xe8b992U), 256U);
    fn_box(FN_SIDE + 18, 382, 204, 58, fn_dim(FN_WOOD), 256U);
    fn_box(FN_SIDE + 18, 382, 204, 6, 0x5a3438U, 40U);
    if (picture) {
        fn_photo();
        fn_treat(FN_LATTE, FN_SIDE + 140, 282, 0, 0U, 1);
    } else if (game) {
        const char *console = fn_system(catalog_system_name(catalog_entry_system(item)), system,
                                        sizeof(system));
        fn_window(FN_SIDE + 56, 60, 128, 120, 0);
        fn_treat(FN_TOGO, FN_SIDE + 36, 218, 1, 0U, 1);
        /* Its name is written on the sleeve. */
        int lines = fn_width(&fn_small, console) > 76 ? 2 : 1;
        fn_wrap(&fn_small, FN_SIDE + 120, 218 + 101 - lines * 8 - fn_hop() * 2 + 1, 17, console, FN_INK, 80,
                2);
    } else {
        fn_window(FN_SIDE + 56, 60, 128, 120, fn_hop() > 4 ? fn_hop() - 4 : 0);
        fn_treat(fn_treat_of(fn_part()), FN_SIDE + 36, 218, 1, 0U, 1);
    }
    /* What is known of the game is written on the table's front. */
    struct look_lines told;
    int known = view != VIEW_ADD && view != VIEW_CHOICES && look_lines(&told, in_small);
    if (known) {
        int w = fn_width(&fn_small, told.who);
        if (w > 196) w = 196;
        (void)fn_text(&fn_small, FN_SIDE + 120 - w / 2, 401, told.who, FN_CREAM, w);
        w = fn_width(&fn_small, told.what);
        if (w > 196) w = 196;
        (void)fn_text(&fn_small, FN_SIDE + 120 - w / 2, 422, told.what, fn_dim(0xe8b992U), w);
    }
    /* A name too long for its row is told whole under the table's edge. */
    name = item_name(item);
    if (name && current_count() && view != VIEW_ADD && view != VIEW_CHOICES) {
        const char *label = name;
        if (!fn_value(item, &label)) {
            label = fn_title(item, title, sizeof(title));
            if (fn_width(&fn_mid, label) > 330) {
                int at = known ? 322 : 382;
                fn_round(FN_SIDE, at, 240, 54, 14, FN_CREAM, 244U);
                fn_wrap(&fn_small, FN_SIDE + 120, at + 17, 20, label, FN_INK, 226, 2);
            }
        }
    }
    fn_battery(618, 46);
}

static void fn_dot(int x, int y, int w, int h, u32 tone) { fn_box(x, y, w, h, tone, 256U); }
/* ---- what the buttons do ---- */

static int fn_hint(int right, const char *button, const char *word) {
    char title[48];
    const char *name = fn_case(word, title, sizeof(title), 1);
    int width = fn_width(&fn_small, name), pill = fn_width(&fn_small, button) + 16;
    if (pill < 24) pill = 24;
    right -= width;
    (void)fn_text(&fn_small, right, 460, name, 0xffffffU, width + 4);
    right -= pill + 7;
    fn_round(right, 448, pill, 24, 12, bird_key_fill(button, FN_CREAM), 256U);
    fn_middle(&fn_small, right + pill / 2, 460, bird_key_mark(button), bird_key_ink(button, FN_INK), pill);
    bird_key_over(button, right + pill / 2, 460, 22, bird_key_ink(button, FN_INK), fn_dot);
    return right - 18;
}

static int fn_hint_left(int x, const char *button, const char *word) {
    char title[48];
    const char *name = fn_case(word, title, sizeof(title), 1);
    int pill = fn_width(&fn_small, button) + 16;
    if (pill < 24) pill = 24;
    fn_round(x, 448, pill, 24, 12, bird_key_fill(button, FN_CREAM), 256U);
    fn_middle(&fn_small, x + pill / 2, 460, bird_key_mark(button), bird_key_ink(button, FN_INK), pill);
    bird_key_over(button, x + pill / 2, 460, 22, bird_key_ink(button, FN_INK), fn_dot);
    return fn_text(&fn_small, x + pill + 7, 460, name, 0xffffffU, 130) + 20;
}

static void fn_hints(void) {
    const char *action = selected_action();
    int x = 704;
    fn_counter();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = fn_hint(x, "B", menu_word[WORD_KEEP]);
        (void)fn_hint(x, "A", menu_word[WORD_REPLACE]);
        return;
    }
    if (selected_can_be_favorite())
        x = fn_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
    if (action) x = fn_hint(x, "A", action);
    x = 16;
    if (view != VIEW_MENU || menu_page)
        x = fn_hint_left(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                           selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (random_scope() != RANDOM_NONE) (void)fn_hint_left(x, "X", menu_word[WORD_RANDOM]);
}

/* What is queued for when the card is ready, or what a row has to say. */
static void fn_notice(void) {
    char title[48], line[160];
    u32 length = 0U;
    const char *head, *name, *note;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) {
        note = view == VIEW_SEARCH || view == VIEW_CHOICES ? 0 : selected_note();
        if (!note) return;
        name = fn_case(note, line, sizeof(line), 1);
    } else {
        head = fn_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                   : WORD_QUEUED],
                       title, sizeof(title), 0);
        name = pending_launch_name(&pending_launch);
        while (*head && length < 40U) line[length++] = *head++;
        line[length++] = ' ';
        while (name && *name && length < sizeof(line) - 1U) line[length++] = *name++;
        line[length] = 0;
        name = line;
    }
    fn_round(FN_NOTE_X, FN_NOTE_Y, FN_NOTE_W, 24, 12, FN_BUTTER, 256U);
    fn_middle(&fn_small, FN_NOTE_X + FN_NOTE_W / 2, FN_NOTE_Y + 12, name, FN_INK, FN_NOTE_W - 16);
}

/* ---- the screen ---- */

static void fn_scene(void) {
    fn_wall();
    if (fn_bare) {
        fn_counter();
        return;
    }
    if (view == VIEW_SEARCH) {
        fn_search_card();
    } else if (fn_home()) {
        fn_counter_page();
    } else {
        if (view == VIEW_CHOICES) fn_choices_card();
        else fn_page_card();
        fn_side();
    }
    fn_hints();
    fn_notice();
}

/* Draws one part of the screen, a band at a time, and copies it there. */
static void fn_paint(int x, int y, int w, int h) {
    int x1 = x + w > FW ? FW : x + w, y1 = y + h > FH ? FH : y + h;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    x &= ~1;
    x1 = (x1 + 1) & ~1;
    BIRD_PROFILE_RECTANGLE(x, y, x1 - x, y1 - y);
    for (int top = y; top < y1; top += FN_BAND) {
        fn_x0 = x, fn_x1 = x1, fn_y0 = top, fn_y1 = top + FN_BAND < y1 ? top + FN_BAND : y1;
        fn_scene();
        for (int row = fn_y0; row < fn_y1; row++) {
            const u32 *from = fn_at(0, row);
            volatile u32 *to = (volatile u32 *)(fb + (u64)(u32)row * RG34XX_FB_STRIDE);
            for (int column = x; column < x1; column += 2)
                *(volatile u64 *)(to + column) = *(const u64 *)(from + column);
        }
    }
    framebuffer_barrier();
}

static void fn_paint_cell(u32 row) {
    int x, y;
    fn_place(row, current_count(), &x, &y);
    fn_paint(x, y - 14, 172, 144);
}

/* The window's bird, at home. */
static void fn_paint_bird(void) { fn_paint(548, 140, 172, 112); }

/* What moves after a press, and nothing else. */
static void fn_tick(void) {
    if (fn_home()) {
        fn_paint_cell(selection);
        if (fn_age < (FN_HOP_FRAMES + 1U) * FN_HOP_FRAME_MS) fn_paint_bird();
    } else if (view != VIEW_SEARCH) {
        /* The treat and the air over it: the cup beside a picture, or the big one. */
        if (view_takes_pictures() && picture_width && picture_item == selected_game() &&
            view != VIEW_ADD && view != VIEW_CHOICES)
            fn_paint(FN_SIDE + 130, 230, 112, 150);
        else
            fn_paint(FN_SIDE + 20, 176, 200, 220);
        if (pending_launch.kind != PENDING_LAUNCH_NONE || selected_note()) fn_paint(FN_NOTE_X, FN_NOTE_Y, FN_NOTE_W, 24);
    }
}

static void fn_note_key(struct fn_key *k) {
    k->code = view << 24 | (view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                            : view == VIEW_MEDIA_ENTRIES ? active_media_category
                            : view == VIEW_MEDIA_CATEGORIES ? media_section : 0U);
    k->count = current_count();
    k->first = fn_home() ? 0U : view == VIEW_ADD ? (selection > 7U ? selection - 7U : 0U)
               : viewport_first(view, selection);
    k->selection = selection;
    k->pending = pending_launch.kind;
    k->replacement = pending_replacement;
    k->period = fn_period;
    k->ready = (u32)storage_ready;
    k->searched = search_length;
    k->key = search_key;
    k->picture = picture_width || picture_has_about ? picture_item : ITEM_NONE;
    k->picture_width = picture_width;
    k->battery = battery_percent;
    k->charging = charging_state;
    k->marks = menu_marks;
}

static int fn_may_move(u64 now) {
    return FINCH_REST_MS && now - fn_input_ms < FINCH_REST_MS && look_may_animate() &&
           !menu_dim_level && !saver;
}

/* After anything changed. A selection that only moved draws the two places it
 * moved between; anything else draws the whole screen. 0: not the handheld's
 * screen, and the plain menu draws itself. */
static int look_frame(void) {
    struct fn_key key;
    u64 now;
    int only_moved;
    if (!look_screen()) return 0;
    now = boot_ms();
    if (!fn_shown) {
        fn_recall_zone();
        fn_input_ms = now;
    }
    fn_period = fn_now();
    fn_age = fn_may_move(now) ? (u32)(now - fn_input_ms) : 0xffffffffU;
    fn_note_key(&key);
    only_moved = fn_shown && key.selection != fn_was.selection && key.code == fn_was.code &&
                 key.count == fn_was.count && key.first == fn_was.first &&
                 key.pending == fn_was.pending && key.replacement == fn_was.replacement &&
                 key.period == fn_was.period && key.ready == fn_was.ready &&
                 key.searched == fn_was.searched && key.battery == fn_was.battery &&
                 key.charging == fn_was.charging && view != VIEW_SEARCH && view != VIEW_CHOICES;
    if (only_moved && fn_home()) {
        fn_paint_cell(fn_was.selection);
        fn_paint_cell(selection);
        fn_paint_bird();
        fn_paint(0, 414, FW, 66);
    } else if (only_moved) {
        fn_paint(FN_LIST_X, fn_row_y(fn_was.selection - key.first) - 20, FN_LIST_W, 42);
        fn_paint(FN_LIST_X, fn_row_y(selection - key.first) - 20, FN_LIST_W, 42);
        fn_paint(FN_SIDE - 14, 40, 254, 396);
        fn_paint(0, 414, FW, 66);
    } else {
        fn_paint(0, 0, FW, FH);
    }
    fn_was = key;
    fn_shown = 1;
    fn_next_ms = now + FN_HOP_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the wall, the awning and the counter. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1; /* the whole frame follows at once */
    fn_recall_zone();
    fn_period = fn_now();
    fn_bare = 1;
    fn_paint(0, 0, FW, FH);
    fn_bare = 0;
    pending_render_invalid = 0U;
    return 1;
}

/* The D-pad on the counter goes where it points. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), shelves, shelf, column, on, to, best = 0U, far = 99U;
    if (!fn_home() || count < 2U || !look_screen()) return 0;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
        *steps = 1U;
        return 1;
    }
    if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) return 0;
    shelves = (count + 2U) / 3U;
    shelf = selection / 3U;
    on = shelf + 1U == shelves ? count - shelf * 3U : 3U;
    column = selection % 3U * 2U + 3U - on; /* in half places */
    to = code == BTN_DPAD_UP ? (shelf + shelves - 1U) % shelves : (shelf + 1U) % shelves;
    on = to + 1U == shelves ? count - to * 3U : 3U;
    for (u32 i = 0U; i < on; i++) {
        u32 at = i * 2U + 3U - on, off = at > column ? at - column : column - at;
        if (off < far) far = off, best = to * 3U + i;
    }
    *direction = best < selection ? -1 : 1;
    *steps = best < selection ? selection - best : best - selection;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0; /* every button does what it does in the plain menu */
}

static void look_input(void) { fn_input_ms = boot_ms(); }

static int fn_awake(void) { return fn_shown && !saver && !menu_dim_level; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    /* One more frame after the last moving one, to leave things still. */
    if (!fn_awake() || fn_age == 0xffffffffU) return timeout_ms;
    wait = fn_next_ms > now ? fn_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    /* The clock's zone comes with the card. */
    if (storage_ready && fn_shown && !fn_clock.known) {
        fn_read_zone();
        if (fn_now() != fn_period) (void)look_frame();
    }
    if (!fn_awake() || fn_age == 0xffffffffU || now < fn_next_ms) return;
    fn_age = fn_may_move(now) ? (u32)(now - fn_input_ms) : 0xffffffffU;
    fn_next_ms = now + (fn_age < FN_HOP_FRAMES * FN_HOP_FRAME_MS ? FN_HOP_FRAME_MS : FN_STEAM_FRAME_MS);
    fn_tick();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void fn_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        fn_box(x0 + in, y, x1 - x0 - 2 * in, 1, tone, 256U);
    }
}

/* A café menu card with a scalloped awning; the chosen line is a pink treat label. */
static struct quick_rect fn_quickpane(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 22;

    fn_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, FN_WOOD_DARK);
    fn_slab(x0, top, x1, bottom, r, FN_CREAM);
    for (int x = x0 + 8, i = 0; x + 32 <= x1 - 4; x += 32, i++)
        fn_slab(x, top + 46, x + 32, top + 62, 8, i & 1 ? FN_PINK : FN_MINT);
    (void)fn_text(&fn_big, x0 + 26, top + 30, v->title, FN_INK, 220);
    if (v->battery[0])
        (void)fn_text(&fn_small, x1 - 26 - fn_width(&fn_small, v->battery), top + 30, v->battery, FN_SOFT, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? FN_MILK : FN_INK;
        if (lit) fn_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 20, FN_ROSE);
        if (row == v->light) {
            (void)fn_text(&fn_mid, end - 10, mid, ">", tone, 20), end -= 22;
            end -= fn_width(&fn_mid, v->value);
            (void)fn_text(&fn_mid, end, mid, v->value, tone, 90);
            (void)fn_text(&fn_mid, end - 20, mid, "<", tone, 20), end -= 34;
        }
        (void)fn_text(&fn_mid, x0 + 44, mid, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = fn_text(&fn_small, x, y, "A ", FN_ROSE, 40) + 8;
    x = fn_text(&fn_small, x, y, v->open, FN_SOFT, 130) + 24;
    x = fn_text(&fn_small, x, y, "B ", FN_ROSE, 40) + 8;
    (void)fn_text(&fn_small, x, y, v->back, FN_SOFT, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    return at;
}

/* The look draws a band of rows at a time: the panel is drawn once a band. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, top = (480 - h) / 2;
    struct quick_rect at = {157, top - 3, 563, top + h + 3};
    u32 *page = (u32 *)(void *)fb;
    fn_x0 = 0, fn_x1 = 720;
    for (int y0 = at.y0; y0 < at.y1; y0 += FN_BAND) {
        int rows = at.y1 - y0 < FN_BAND ? at.y1 - y0 : FN_BAND;
        fn_y0 = y0, fn_y1 = y0 + rows;
        for (int i = 0; i < rows * 720; i++) fn_band[i] = page[y0 * 720 + i];
        (void)fn_quickpane(v);
        for (int row = 0; row < rows; row++)
            for (int x = at.x0; x < at.x1; x++) page[(y0 + row) * 720 + x] = fn_band[row * 720 + x];
    }

    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    fn_bare = 1;
    fn_x0 = 0, fn_x1 = FW, fn_y0 = 208, fn_y1 = 208 + FN_BAND;
    fn_scene();
    fn_middle(&fn_big, 360, 208 + FN_BAND / 2, goodbye_title(), FN_INK, 600);
    for (int y = fn_y0; y < fn_y1; y++)
        for (int x = 0; x < FW; x++)
            ((volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE))[x] = fn_at(0, y)[x];
}
#endif
