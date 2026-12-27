/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Tanager: a look for the menu (launcher/bird-look.h, apps/tanager/README.md).
 * Pages of big bright icons on one flat colour for each part of the menu, three
 * small widgets beside Home, tiles that pop and pages that slide. The idea of a
 * cheerful paged icon grid with widgets comes from Cocoon for the AYN Thor
 * (github.com/KansoMirai/CocoonFE). Cocoon states no licence, so none of its
 * code, art or layout is here: all of this is our own.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and where the
 * D-pad, L1 and R1 go. A press is drawn at once, with the first step of the
 * movement in it. Every movement ends within a quarter of a second and then
 * nothing wakes the menu: the clock is as old as the last press.
 *
 * -DTANAGER_MOTION=0           nothing moves, to measure against
 * -DLOOK_ANIMATE_AFTER_APPS    nothing moves until applications are ready
 * The card is not read for the look (pictures, the clock's zone) before
 * applications are ready, in every build. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* for the clock */
#include "../bird-date.h"

#ifndef TANAGER_MOTION
#define TANAGER_MOTION 1
#endif

#define TN_W 720
#define TN_H 480
#define TN_TOP 52           /* the grid lies between the head and the foot */
#define TN_END 440
#define TN_INK 0x171a3aU
#define TN_WHITE 0xffffffU
#define TN_SUN 0xffd43bU    /* what the D-pad is on */
#define TN_FRAME_MS 16U
#define TN_MOVE_MS 150U
#define TN_SLIDE_MS 200U
#define TN_REVEAL_MS 220U
#define TN_REST_MS 150U     /* a grid being paged through reads no pictures */
#define TN_MARKER "/run/bird/application-contract-ready"
#define TN_READY_CHECK_MS 100U
#define TN_READY_HOLD_MS 10000U
#define FBIO_WAIT_VSYNC 0x40044620UL
/* Pictures kept: a page of them and the one of the widget. */
#define TN_SLOTS 13U
#define TN_PICTURE 104

enum { TN_STILL, TN_MOVE, TN_SLIDE, TN_REVEAL };

struct tn_rect { int x, y, w, h; };

static u32 tn_back[TN_W * TN_H] __attribute__((aligned(4096))); /* the screen as it will be */
static u32 tn_from[TN_W * TN_H] __attribute__((aligned(4096))); /* as it was, while moving */
static int tn_shown;
static struct tn_rect tn_clip = {0, 0, TN_W, TN_H};

static struct {
    u32 code, depth, row;
    u32 kind, direction, from_row;
    u64 started, next;
    int cx, cy; /* where a reveal opens from or closes to */
    int out;    /* it closes */
} tn_at = {.code = 0xffffffffU};

static struct { char zone[64]; u8 known, twelve; } tn_clock;
static int tn_apps;
static u64 tn_check_ms, tn_hold_end_ms, tn_rest_ms;
static u32 tn_seen_recent = ITEM_NONE, tn_seen_recents;

static struct tn_slot {
    u32 item; /* plus one, so that nothing read is 0 */
    u16 width, height; /* 0: the game has none */
    u32 used;
    u32 pixel[TN_PICTURE * TN_PICTURE];
} tn_slot[TN_SLOTS];
static u32 tn_stamp;
static const char *tn_library; /* which catalogue the slots' games are from */
static u32 tn_large[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];

/* ---- pixels ---- */

static inline u32 tn_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static u32 tn_root(u32 value) {
    if (!value) return 0U;
    u32 r = 0U, bit = 1U << ((31U - (u32)__builtin_clz(value)) & ~1U);
    for (; bit; bit >>= 2) {
        if (value >= r + bit) value -= r + bit, r = (r >> 1) + bit;
        else r >>= 1;
    }
    return r;
}

static void tn_fill(int y, int x0, int x1, u32 tone, u32 alpha) {
    u32 *out = tn_back + (u32)y * TN_W;
    if (x0 < tn_clip.x) x0 = tn_clip.x;
    if (x1 > tn_clip.x + tn_clip.w) x1 = tn_clip.x + tn_clip.w;
    if (x0 >= x1) return;
    if (alpha >= 256U) {
        u64 pair = (u64)tone << 32 | tone;
        xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
        if (x0 & 1) out[x0++] = tone;
        for (; x0 + 3 < x1; x0 += 4) *(xrgb_quad *)(out + x0) = quad;
        if (x0 + 1 < x1) { *(u64 *)(out + x0) = pair; x0 += 2; }
        if (x0 < x1) out[x0] = tone;
        return;
    }
    u32 keep = 256U - alpha, rb = (tone & 0xff00ffU) * alpha, g = (tone & 0x00ff00U) * alpha;
    for (; x0 < x1; x0++) {
        u32 under = out[x0];
        out[x0] = (((under & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU) |
                  (((under & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U);
    }
}

static inline void tn_dot(int x, int y, u32 tone, u32 alpha) {
    if (x >= tn_clip.x && x < tn_clip.x + tn_clip.w)
        tn_back[y * TN_W + x] = tn_mix(tn_back[y * TN_W + x], tone, alpha > 256U ? 256U : alpha);
}

/* How far a rounded corner's row starts in from the side, in 1/16 pixel. */
static int tn_inset(int row, int h, int radius) {
    int d = row < radius ? radius - row : row >= h - radius ? row - (h - radius) + 1 : 0;
    int y;
    if (!d) return 0;
    y = d * 16 - 8;
    return radius * 16 - (int)tn_root((u32)(radius * radius * 256 - y * y));
}

/* A rounded rectangle, its sides smoothed. */
static void tn_round(struct tn_rect at, int radius, u32 tone, u32 alpha) {
    if (radius * 2 > at.w) radius = at.w / 2;
    if (radius * 2 > at.h) radius = at.h / 2;
    for (int row = 0; row < at.h; row++) {
        int y = at.y + row, in, whole, part;
        if (y < tn_clip.y || y >= tn_clip.y + tn_clip.h) continue;
        in = tn_inset(row, at.h, radius);
        whole = (in + 15) >> 4, part = whole * 16 - in;
        tn_fill(y, at.x + whole, at.x + at.w - whole, tone, alpha);
        if (part) {
            tn_dot(at.x + whole - 1, y, tone, (u32)part * alpha >> 4);
            tn_dot(at.x + at.w - whole, y, tone, (u32)part * alpha >> 4);
        }
    }
}

/* A mask stretched to a size, in one colour. */
static void tn_mask(int x, int y, const u8 *mask, int mask_w, int mask_h, int w, int h,
                    u32 tone, u32 alpha) {
    u32 step_x, step_y;
    if (w <= 0 || h <= 0 || !alpha) return;
    int first = x < tn_clip.x ? tn_clip.x - x : 0;
    int last = x + w > tn_clip.x + tn_clip.w ? tn_clip.x + tn_clip.w - x : w;
    int top = y < tn_clip.y ? tn_clip.y - y : 0;
    int bottom = y + h > tn_clip.y + tn_clip.h ? tn_clip.y + tn_clip.h - y : h;
    if (first >= last || top >= bottom) return;
    /* Unscaled glyphs already have precisely the right coverage: bilinear
     * filtering at an integer source coordinate returns that byte unchanged. */
    if (w == mask_w && h == mask_h) {
        for (int row = top; row < bottom; row++) {
            const u8 *in = mask + (u32)row * (u32)mask_w;
            u32 *out = tn_back + (u32)(y + row) * TN_W;
            for (int column = first; column < last; column++) {
                u32 a = in[column];
                if (!a) continue;
                a = (a + (a >> 7)) * alpha >> 8;
                out[x + column] = a >= 256U ? tone : tn_mix(out[x + column], tone, a);
            }
        }
        return;
    }
    step_x = ((u32)mask_w << 16) / (u32)w;
    step_y = ((u32)mask_h << 16) / (u32)h;
    /* The scaled mask is at most the 96-pixel icon; cache its horizontal
     * neighbours/weights for the visible columns, once per call. */
    struct { u8 lo, hi, frac; } map[TN_W];
    for (int column = first; column < last; column++) {
        u32 u = (u32)column * step_x;
        u32 lo = u >> 16;
        map[column - first].lo = (u8)lo;
        map[column - first].hi = (u8)(lo + 1U < (u32)mask_w ? lo + 1U : lo);
        map[column - first].frac = (u8)(u >> 8);
    }
    for (int row = top; row < bottom; row++) {
        int at = y + row;
        u32 v, fy;
        const u8 *upper, *lower;
        u32 *out;
        v = (u32)row * step_y;
        fy = v >> 8 & 255U;
        upper = mask + (v >> 16) * (u32)mask_w;
        lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        out = tn_back + (u32)at * TN_W;
        for (int column = first; column < last; column++) {
            u32 fx = map[column - first].frac, x0 = map[column - first].lo,
                x1 = map[column - first].hi, a;
            a = ((upper[x0] * (256U - fx) + upper[x1] * fx) * (256U - fy) +
                 (lower[x0] * (256U - fx) + lower[x1] * fx) * fy) >> 16;
            if (!a) continue;
            a = (a + (a >> 7)) * alpha >> 8;
            out[x + column] = a >= 256U ? tone : tn_mix(out[x + column], tone, a);
        }
    }
}

static void tn_icon(int cx, int cy, u32 icon, int size, u32 tone, u32 alpha) {
    tn_mask(cx - size / 2, cy - size / 2, tn_icons + icon * (TN_ICON_SIZE * TN_ICON_SIZE),
            TN_ICON_SIZE, TN_ICON_SIZE, size, size, tone, alpha);
}

/* ---- letters ---- */

struct tn_font {
    const struct tn_glyph *glyphs;
    const u8 *bits;
    u32 count;
    int ascent, old_scale;
};

static const struct tn_font tn_time = {tn_clock_glyphs, tn_clock_bits, TN_CLOCK_COUNT,
                                       TN_CLOCK_ASCENT, 5};
static const struct tn_font tn_big = {tn_big_glyphs, tn_big_bits, TN_BIG_COUNT, TN_BIG_ASCENT, 4};
static const struct tn_font tn_mid = {tn_mid_glyphs, tn_mid_bits, TN_MID_COUNT, TN_MID_ASCENT, 2};
static const struct tn_font tn_small = {tn_small_glyphs, tn_small_bits, TN_SMALL_COUNT,
                                        TN_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int tn_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct tn_glyph *tn_next_glyph(const struct tn_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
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
    return &font->glyphs[index < font->count ? index : 0U];
}

static int tn_width(const struct tn_font *font, const char *text) {
    int width = 0;
    if (tn_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += tn_next_glyph(font, &text)->advance;
    return width;
}

/* Draws from x with the middle of the letters at y, cut with three dots at
 * limit. Returns where it ended. */
static int tn_text(const struct tn_font *font, int x, int y, const char *text, u32 tone,
                   u32 alpha, int limit) {
    int top = y - font->ascent * 62 / 100 - 2, pen = x, end = x + limit, cut;
    if (limit <= 0) return x;
    if (tn_coded(text)) {
        volatile u8 *display = fb;
        fb = (volatile u8 *)tn_back;
        if (y >= 4 * font->old_scale && y + 4 * font->old_scale < TN_H &&
            y >= tn_clip.y && y < tn_clip.y + tn_clip.h)
            draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone,
                              (u32)(limit / (6 * font->old_scale)));
        fb = display;
        return x + (tn_width(font, text) < limit ? tn_width(font, text) : limit);
    }
    text = look_said(text);
    cut = tn_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct tn_glyph *g = tn_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        tn_mask(pen + g->left, top + g->top, font->bits + g->at, g->width, g->height, g->width,
                g->height, tone, alpha);
        pen += g->advance;
    }
    if (cut) pen = tn_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

static void tn_middle(const struct tn_font *font, int cx, int y, const char *text, u32 tone,
                      u32 alpha, int limit) {
    int width = tn_width(font, text);
    if (width > limit) width = limit;
    (void)tn_text(font, cx - width / 2, y, text, tone, alpha, width);
}

/* A name's first line when it needs two: the words that fit. 0: one line. */
static u32 tn_break(const struct tn_font *font, const char *text, int limit, char *first,
                    u32 size) {
    u32 length = 0U, fit = 0U;
    if (tn_width(font, text) <= limit) return 0U;
    for (; text[length] && length + 1U < size; length++) {
        if (text[length] == ' ') {
            first[length] = 0;
            if (tn_width(font, first) > limit) break;
            fit = length;
        }
        first[length] = text[length];
    }
    first[fit] = 0;
    return fit;
}

/* The menu's words are capitals; here they are written as a title is. */
static const char *tn_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (tn_coded(label)) return label;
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
static const char *tn_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (tn_coded(name)) return name;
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
static const char *tn_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return tn_name(name, out, size);
    return name;
}

static const char *tn_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return tn_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return tn_system(name, out, size);
    return tn_name(name, out, size);
}

/* ---- the time ---- */

struct tn_date { u32 year, month, day, hour, minute, weekday; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct tn_date tn_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct tn_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    date.weekday = (u32)((days + 4) % 7);
    return date;
}

static long tn_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long tn_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = tn_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? tn_days((long)year + 1, 1, 1) : tn_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long tn_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = tn_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = tn_date_of(utc + rule->std * 60L).year;
    start = tn_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = tn_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours. */
static void tn_read_clock(void) {
    char text[1024];
    long count;
    if (tn_clock.known || !tn_apps) return;
    tn_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(tn_clock.zone) && line[5 + n] > ' ') {
                tn_clock.zone[n] = line[5 + n];
                n++;
            }
            tn_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) tn_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct tn_date tn_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return tn_date_of((long)now.sec + tn_offset((long)now.sec));
}

static void tn_hhmm(char *text, const struct tn_date *now) {
    u32 hour = now->hour, length;
    if (tn_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now->minute < 10U) text[length++] = '0';
    length = append_number(text, length, now->minute);
    text[length] = 0;
}

/* ---- colours ---- */

/* One for each part of the menu: the flood behind it and its Home icon. */
static const struct { const char *key; u32 tone; u8 icon; } tn_parts[] = {
    {"menu-play", 0xe8453cU, TI_PLAY},     {"menu-listen", 0x0f9f8fU, TI_LISTEN},
    {"menu-read", 0x2f9446U, TI_READ},     {"menu-watch", 0x7b48d0U, TI_WATCH},
    {"menu-create", 0xd63a86U, TI_CREATE}, {"menu-tools", 0xe0761bU, TI_TOOLS},
    {"menu-recent", 0x1783c4U, TI_CLOCK},  {"menu-manage", 0x4a5a78U, TI_SLIDERS},
    {"menu-quit", 0x2a2d55U, TI_POWER},
};
#define TN_PARTS (sizeof(tn_parts) / sizeof(tn_parts[0]))
#define TN_HOME_TONE 0x2b5be0U

static int tn_part_of(u32 node) {
    const char *key = node ? menu_node[node].key : 0;
    for (u32 i = 0U; key && i < TN_PARTS; i++) {
        const char *want = tn_parts[i].key;
        u32 n = 0U;
        while (want[n] && key[n] == want[n]) n++;
        if (!want[n] && (!key[n] || key[n] == '-')) return (int)i;
    }
    return -1;
}

/* The page or list's node, 0 on Home. */
static u32 tn_node(void) { return view == VIEW_MENU ? menu_page : view_node(); }

static u32 tn_flood(void) {
    int part;
    if (view == VIEW_RECENT) return tn_parts[6].tone;
    if (view == VIEW_SEARCH) return tn_parts[0].tone;
    part = tn_part_of(tn_node());
    return part >= 0 ? tn_parts[part].tone : TN_HOME_TONE;
}

/* The flat colour, and three slanted bands of light in the top right corner. */
static void tn_ground(void) {
    u32 flood = tn_flood(), light = tn_mix(flood, TN_WHITE, 20U),
        deep = tn_mix(flood, 0U, 40U);
    for (int y = tn_clip.y; y < tn_clip.y + tn_clip.h; y++) {
        if (y >= TN_END) {
            tn_fill(y, 0, TN_W, deep, 256U);
            continue;
        }
        tn_fill(y, 0, TN_W, flood, 256U);
        for (int band = 0; band < 3; band++) {
            int x = 500 + band * 96 + y / 2;
            tn_fill(y, x, x + 56 - band * 8, light, 256U);
        }
    }
}

/* ---- what stands where ---- */

/* The views that are a panel of their own and not the grid. */
static int tn_panel(void) { return view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD; }
static int tn_home(void) { return view == VIEW_MENU && !menu_page; }

/* A page with settings is a column of cards: Left and Right change them. */
static int tn_column(void) {
    if (view != VIEW_MENU) return 0;
    for (u32 row = 0U; row < menu_row_count; row++) {
        u32 kind = menu_node[menu_row[row]].kind;
        if (kind == MENU_KIND_SETTING || kind == MENU_KIND_INFO) return 1;
    }
    return 0;
}

struct tn_grid { int x, y, w, h; u32 columns, cells; };

static struct tn_grid tn_shape(void) {
    if (tn_column()) return (struct tn_grid){32, 56, 656, 42, 1U, 9U};
    if (tn_home()) return (struct tn_grid){232, 54, 160, 128, 3U, 9U};
    return (struct tn_grid){8, 54, 176, 128, 4U, 12U};
}

static struct tn_rect tn_cell(u32 row) {
    struct tn_grid grid = tn_shape();
    u32 cell = row % grid.cells;
    return (struct tn_rect){grid.x + (int)(cell % grid.columns) * grid.w,
                            grid.y + (int)(cell / grid.columns) * grid.h, grid.w, grid.h};
}

/* ---- game pictures ---- */

static struct tn_slot *tn_slot_of(u32 item) {
    for (u32 i = 0U; i < TN_SLOTS; i++)
        if (tn_slot[i].item == item + 1U) return &tn_slot[i];
    return 0;
}

static int tn_has_pictures(void) {
    return tn_apps && pictures_installed && pictures_mode < PICTURES_OFF;
}

/* The game whose picture is wanted next. */
static u32 tn_wanted(void) {
    struct tn_grid grid = tn_shape();
    u32 count = current_count(), first = selection / grid.cells * grid.cells;
    if (!tn_has_pictures() || tn_panel()) return ITEM_NONE;
    if (tn_home()) {
        u32 item = recent_shown() ? recent_items[0] : ITEM_NONE;
        return item < ITEM_MEDIA && !tn_slot_of(item) ? item : ITEM_NONE;
    }
    if (view == VIEW_MENU) return ITEM_NONE;
    /* The selected one first. */
    for (u32 i = 0U; i <= grid.cells; i++) {
        u32 row = i ? first + i - 1U : selection, item;
        if (row >= count) continue;
        item = item_on_row(row);
        if (item < ITEM_MEDIA && !tn_slot_of(item)) return item;
    }
    return ITEM_NONE;
}

/* One game's picture, cut square and shrunk into the slot used longest ago. */
static void tn_load(u32 item) {
    struct tn_slot *slot = &tn_slot[0];
    u32 w = 0U, h = 0U, side;
    for (u32 i = 1U; i < TN_SLOTS; i++)
        if (tn_slot[i].used < slot->used) slot = &tn_slot[i];
    slot->item = item + 1U;
    slot->used = ++tn_stamp;
    slot->width = slot->height = 0U;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 4U || h < 4U) return;
    art_draw(tn_large, w, picture_blocks, w, h);
    side = w < h ? w : h;
    for (u32 y = 0U; y < TN_PICTURE; y++) {
        u32 y0 = (h - side) / 2U + y * side / TN_PICTURE,
            y1 = (h - side) / 2U + (y + 1U) * side / TN_PICTURE;
        for (u32 x = 0U; x < TN_PICTURE; x++) {
            u32 x0 = (w - side) / 2U + x * side / TN_PICTURE,
                x1 = (w - side) / 2U + (x + 1U) * side / TN_PICTURE;
            u32 r = 0U, g = 0U, b = 0U, n = 0U;
            for (u32 v = y0; v == y0 || v < y1; v++)
                for (u32 u = x0; u == x0 || u < x1; u++, n++) {
                    u32 p = tn_large[v * w + u];
                    r += p >> 16 & 255U, g += p >> 8 & 255U, b += p & 255U;
                }
            slot->pixel[y * TN_PICTURE + x] = (r / n) << 16 | (g / n) << 8 | (b / n);
        }
    }
    slot->width = slot->height = TN_PICTURE;
}

/* A picture stretched into a rounded square. 0: none has been read. */
static int tn_picture(u32 item, struct tn_rect at, int radius) {
    struct tn_slot *slot = item < ITEM_MEDIA ? tn_slot_of(item) : 0;
    if (!slot || !slot->width) return 0;
    slot->used = ++tn_stamp;
    for (int row = 0; row < at.h; row++) {
        int y = at.y + row, in = (tn_inset(row, at.h, radius) + 8) >> 4;
        const u32 *from = slot->pixel + (u32)(row * TN_PICTURE / at.h) * TN_PICTURE;
        if (y < tn_clip.y || y >= tn_clip.y + tn_clip.h) continue;
        for (int x = in; x < at.w - in; x++)
            if (at.x + x >= tn_clip.x && at.x + x < tn_clip.x + tn_clip.w)
                tn_back[y * TN_W + at.x + x] = from[x * TN_PICTURE / at.w];
    }
    return 1;
}

/* ---- tiles ---- */

static u32 tn_hash(const char *text) {
    u32 hash = 2166136261U;
    for (; text && *text; text++) hash = (hash ^ (u8)*text) * 16777619U;
    return hash ^ hash >> 15;
}

static const u32 tn_candy[12] = {0xf2545bU, 0xf7862fU, 0xe9a800U, 0x6bb32bU, 0x14a870U, 0x0ea5b7U,
                                 0x2e86e8U, 0x5764e6U, 0x8b55dcU, 0xc247b4U, 0xe0467fU, 0x3d4a75U};

/* "Game Boy Advance" is GBA, "SNES" stays. At most five letters. */
static void tn_short(const char *name, char *out) {
    u32 length = 0U;
    int spaced = 0;
    for (const char *at = name; *at; at++)
        if (*at == ' ') spaced = 1;
    for (const char *at = name; *at && length < 5U; at++)
        if (!spaced || at == name || at[-1] == ' ') out[length++] = *at;
    out[length] = 0;
}

/* A game without a picture: a colour and a pattern from its name, and
 * the first letters of its first two words. */
static void tn_game_face(struct tn_rect at, int radius, u32 item) {
    const char *name = item_name(item);
    u32 hash = tn_hash(name), motif = hash % 997U & 3U;
    u32 tone = tn_candy[hash % 1009U % 12U];
    u32 light = tn_mix(tone, TN_WHITE, 60U), dark = tn_mix(tone, TN_INK, 70U);
    char letters[3];
    u32 length = 0U;
    const char *word = name;
    struct tn_rect clip = tn_clip;
    int s = at.w;
    tn_round(at, radius, tone, 256U);
    for (int row = 0; row < at.h; row++) {
        int y = at.y + row, in = (tn_inset(row, at.h, radius) + 15) >> 4;
        int left = at.x + in, right = at.x + at.w - in;
        if (y < clip.y || y >= clip.y + clip.h) continue;
        tn_clip.x = left > clip.x ? left : clip.x;
        tn_clip.w = (right < clip.x + clip.w ? right : clip.x + clip.w) - tn_clip.x;
        if (tn_clip.w <= 0) continue;
        switch (motif) {
        case 0U: /* slanted stripes */
            for (int k = -s; k < s; k += s / 3)
                tn_fill(y, at.x + k + row, at.x + k + row + s / 8, light, 256U);
            break;
        case 1U: { /* a sun in a corner */
            int dy = row - s / 6, r = s * 2 / 5;
            if (dy > -r && dy < r) {
                int half = (int)tn_root((u32)(r * r - dy * dy));
                tn_fill(y, at.x + s * 5 / 6 - half, at.x + s * 5 / 6 + half, light, 256U);
            }
            break;
        }
        case 2U: { /* hills */
            int top = s * 2 / 3;
            for (int k = 0; k < 2; k++) {
                int peak = k ? s * 3 / 4 : s / 4, d = row - top + k * s / 10;
                if (d > 0) tn_fill(y, at.x + peak - d * 3 / 2, at.x + peak + d * 3 / 2,
                                   k ? dark : light, 256U);
            }
            break;
        }
        default: /* checks in the lower half */
            if (row > s * 5 / 8)
                for (int k = (row / (s / 8)) & 1; k < 8; k += 2)
                    tn_fill(y, at.x + k * s / 8, at.x + (k + 1) * s / 8, dark, 256U);
        }
    }
    tn_clip = clip;
    while (name && *word && length < 2U) {
        if (string_starts_with(word, "THE ") || string_starts_with(word, "The ")) {
            word += 4;
            continue;
        }
        if (*word == '(') break;
        letters[length++] = *word;
        while (*word && *word != ' ') word++;
        while (*word == ' ') word++;
    }
    letters[length] = 0;
    if (length && !tn_coded(letters)) {
        tn_middle(&tn_big, at.x + at.w / 2 + 2, at.y + at.h / 2 + 3, letters, TN_INK, 80U, at.w);
        tn_middle(&tn_big, at.x + at.w / 2, at.y + at.h / 2, letters, TN_WHITE, 256U, at.w);
    } else {
        tn_icon(at.x + at.w / 2, at.y + at.h / 2, TI_GAME, at.w * 3 / 5, TN_WHITE, 256U);
    }
}

/* The glyph of anything that is neither a game nor a system. */
static u32 tn_glyph_of(u32 item, u32 *tone) {
    static const struct { const char *key; u8 icon; } more[] = {
        {"menu-play-search", TI_SEARCH}, {"menu-play-systems", TI_GAME},
        {"menu-play-ports-portmaster", TI_DOWNLOAD}, {"menu-play-ports", TI_APP},
        {"menu-play-together", TI_USERS}, {"menu-favorites", TI_STAR},
        {"menu-collections", TI_STACK}, {"menu-manage-games-saves", TI_CARD},
        {"menu-manage-games", TI_FOLDER}, {"menu-manage-system-storage", TI_CARD},
        {"menu-manage-system-updates", TI_DOWNLOAD}, {"menu-manage-applications", TI_APP},
        {"menu-manage-appearance-tiles", TI_APP}, {"menu-manage-appearance-picture", TI_WATCH},
        {"menu-manage-screen-sound", TI_LISTEN},
        {"menu-manage-appearance-saver", TI_MOON}, {"menu-manage-appearance", TI_PALETTE}, {"menu-manage-screen", TI_SCREEN},
        {"menu-manage-battery", TI_BATTERY}, 
        {"menu-manage-controls", TI_SYSTEM}, {"menu-manage-network-wifi", TI_WIFI},
        {"menu-manage-network-bluetooth", TI_BLUETOOTH}, {"menu-manage-network", TI_GLOBE},
        {"menu-manage-players", TI_USERS}, {"menu-manage-system-language", TI_GLOBE},
        {"menu-manage-system-menulock-mode", TI_LOCK}, {"menu-manage-system-menulock-code", TI_LOCK},
        {"menu-manage-system-about", TI_INFO}, {"menu-manage-system", TI_WRENCH},
        {"menu-quit-sleep", TI_MOON}, {"menu-quit-restart", TI_RESTART},
        {"menu-quit-shutdown", TI_POWER},
    };
    u32 index = item & ITEM_INDEX;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[index];
        int part = tn_part_of(index);
        if (part >= 0 && tn_home()) *tone = tn_parts[part].tone;
        if (node->key)
            for (u32 i = 0U; i < sizeof(more) / sizeof(more[0]); i++)
                if (string_starts_with(node->key, more[i].key)) return more[i].icon;
        if (part >= 0) {
            *tone = tn_parts[part].tone;
            return tn_parts[part].icon;
        }
        return TI_APP;
    }
    if (item >= ITEM_MEDIA && item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? TI_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? TI_PAGE : TI_WATCH;
    }
    return item >= ITEM_NEW_COLLECTION ? TI_STAR : item >= ITEM_COLLECTION ? TI_STACK : TI_FOLDER;
}

/* The square of one tile, at any size. lit: the D-pad is on it. */
static void tn_square(struct tn_rect at, u32 item, int lit) {
    int radius = at.w * 9 / 32;
    u32 tone = tn_flood();
    tn_round((struct tn_rect){at.x + 1, at.y + 5, at.w, at.h}, radius, 0U, 56U);
    if (lit) {
        tn_round((struct tn_rect){at.x - 6, at.y - 6, at.w + 12, at.h + 12}, radius + 6, TN_WHITE,
                 256U);
        tn_round((struct tn_rect){at.x - 2, at.y - 2, at.w + 4, at.h + 4}, radius + 2, TN_SUN,
                 256U);
    }
    /* A white rim, so that a coloured tile stands off a flood of its hue. */
    if (!lit && item < ITEM_CATEGORY && (item < ITEM_MEDIA || item >= ITEM_SYSTEM))
        tn_round((struct tn_rect){at.x - 3, at.y - 3, at.w + 6, at.h + 6}, radius + 3, TN_WHITE,
                 256U);
    if (item < ITEM_MEDIA) {
        if (!tn_picture(item, at, radius)) tn_game_face(at, radius, item);
    } else if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        const char *name = catalog_system_name(item & ITEM_INDEX);
        u32 candy = tn_candy[tn_hash(name) % 12U];
        char letters[6];
        tn_short(name, letters);
        tn_round(at, radius, candy, 256U);
        tn_icon(at.x + at.w / 2, at.y + at.h * 5 / 16, TI_GAME, at.w * 2 / 5, TN_WHITE, 200U);
        if (!tn_coded(letters))
            tn_middle(&tn_mid, at.x + at.w / 2, at.y + at.h * 3 / 4, letters, TN_WHITE, 256U,
                      at.w - 6);
    } else {
        u32 icon = tn_glyph_of(item, &tone);
        tn_round(at, radius, lit ? TN_SUN : TN_WHITE, 256U);
        tn_icon(at.x + at.w / 2, at.y + at.h / 2, icon, at.w * 5 / 8, lit ? TN_INK : tone, 256U);
    }
}

/* A setting or a line of information: its name and what it says. */
static const char *tn_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ' || *text == ':') text++;
    *name = label;
    return text;
}

static int tn_marked(u32 row, u32 item) {
    return view == VIEW_ADD ? add_row_is_member(row)
                            : view != VIEW_FAVORITES && is_item_favorite(item);
}

/* A card of a page with settings. */
static void tn_strip(u32 row, u32 lift) {
    struct tn_rect cell = tn_cell(row);
    struct tn_rect card = {cell.x, cell.y + 3, cell.w, cell.h - 5};
    u32 item = item_on_row(row), tone = tn_flood(), icon;
    const char *name = item_name(item), *value;
    char title[96], shown[64];
    int lit = row == selection, y = card.y + card.h / 2, end = card.x + card.w - 14;
    int muted;
    if (!name) return;
    value = tn_value(item, &name);
    muted = view == VIEW_MENU && row_is_muted(row);
    if (lit) {
        int grow = 8 * (int)lift / 256;
        card.x -= grow, card.w += 2 * grow, end += grow;
        tn_round((struct tn_rect){card.x - 3, card.y - 3, card.w + 6, card.h + 6}, 17, TN_WHITE,
                 256U);
    }
    tn_round(card, 14, lit ? TN_SUN : TN_WHITE, muted ? 110U : 256U);
    icon = tn_glyph_of(item, &tone);
    tn_icon(card.x + 26, y, icon, 28, lit ? TN_INK : tone, muted ? 110U : 256U);
    if (value) {
        int width, changes = menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING;
        value = tn_case(value, shown, sizeof(shown), 0);
        width = tn_width(&tn_small, value);
        if (width > 280) width = 280;
        if (changes) {
            (void)tn_text(&tn_mid, end - 12, y, ">", lit ? TN_INK : tone, 256U, 20);
            end -= 20;
        }
        tn_round((struct tn_rect){end - width - 20, y - 13, width + 20, 26}, 13,
                 lit ? TN_INK : tone, 256U);
        (void)tn_text(&tn_small, end - width - 10, y, value, TN_WHITE, 256U, width);
        end -= width + 28;
        if (changes) {
            (void)tn_text(&tn_mid, end - 12, y, "<", lit ? TN_INK : tone, 256U, 20);
            end -= 24;
        }
    }
    (void)tn_text(&tn_mid, card.x + 52, y, tn_case(name, title, sizeof(title), 0), TN_INK,
                  muted ? 110U : 256U, end - card.x - 58);
}

/* A label under a tile, in two lines at most. */
static void tn_label(int cx, int y, const char *text, int limit, int lit) {
    char first[96];
    u32 fit = tn_break(&tn_small, text, limit, first, sizeof(first));
    const char *line[2];
    u32 lines = 1U;
    line[0] = text;
    if (fit) line[0] = first, line[1] = text + fit + 1U, lines = 2U;
    if (lit) {
        int width = tn_width(&tn_small, line[0]);
        if (lines > 1U && tn_width(&tn_small, line[1]) > width)
            width = tn_width(&tn_small, line[1]);
        if (width > limit) width = limit;
        tn_round((struct tn_rect){cx - width / 2 - 9, y - 10, width + 18, (int)lines * 17 + 3}, 10,
                 TN_INK, 256U);
    }
    for (u32 i = 0U; i < lines; i++) {
        if (!lit) tn_middle(&tn_small, cx + 1, y + (int)i * 17 + 1, line[i], TN_INK, 110U, limit);
        tn_middle(&tn_small, cx, y + (int)i * 17, line[i], TN_WHITE, 256U, limit);
    }
}

/* One tile. lift: 0 to 256 (and a little past), how far it has popped. */
static void tn_tile(u32 row, u32 lift) {
    struct tn_rect cell = tn_cell(row), at;
    u32 item = item_on_row(row);
    int lit = row == selection, side, cx = cell.x + cell.w / 2;
    char title[96];
    if (row >= current_count() || !item_name(item)) return;
    if (tn_column()) {
        tn_strip(row, lift);
        return;
    }
    side = 80 + 14 * (int)lift / 256;
    at = (struct tn_rect){cx - side / 2, cell.y + 48 - side / 2, side, side};
    tn_square(at, item, lit);
    if (view == VIEW_MENU && row_is_muted(row)) tn_round(at, side * 9 / 32, tn_flood(), 150U);
    if (tn_marked(row, item)) {
        tn_icon(at.x + side - 6, at.y + 9, TI_STAR, 28, TN_INK, 200U);
        tn_icon(at.x + side - 6, at.y + 7, TI_STAR, 24, TN_SUN, 256U);
    }
    tn_label(cx, cell.y + 109, tn_title(item, title, sizeof(title)), cell.w - 14, lit);
}

/* ---- head, widgets and foot ---- */

static int tn_battery(int x, int y, u32 tone) {
    int full = battery_percent < 0 ? 0 : battery_percent > 100 ? 100 : battery_percent;
    u32 fill = charging_state == 1 ? 0x57e37aU : full <= 15 ? TN_SUN : tone;
    tn_round((struct tn_rect){x, y - 8, 30, 16}, 5, tone, 256U);
    tn_round((struct tn_rect){x + 2, y - 6, 26, 12}, 3, tn_mix(tn_flood(), 0U, 60U), 256U);
    tn_round((struct tn_rect){x + 31, y - 3, 3, 6}, 1, tone, 256U);
    tn_round((struct tn_rect){x + 4, y - 4, full * 22 / 100, 8}, 2, fill, 256U);
    return x + 34;
}

static void tn_percent(char *text) {
    u32 length = append_number(text, 0U, (u32)battery_percent);
    text[length++] = '%';
    text[length] = 0;
}

static const char *tn_heading(char *title, u32 size) {
    u32 node;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD) return 0;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return tn_system(catalog_system_name(active_system), title, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return tn_name(catalog_media_category_name(active_media_category), title, size);
    if (view == VIEW_COLLECTION) return collection_label[0] ? tn_name(open_name, title, size) : 0;
    node = tn_node();
    return tn_case(menu_node[node].label, title, size, 0);
}

BAR_PUT(tanager_mark_put, tn_dot(x, y, colour, share))

static void tn_head(void) {
    char title[96], text[16];
    const char *head = tn_heading(title, sizeof(title));
    int x = 20;
    if (!head) return;
    if (tn_home()) {
        tn_icon(36, 27, TI_TANAGER, 40, TN_SUN, 256U);
        x = 62;
    }
    (void)tn_text(&tn_mid, x, 28, head, TN_WHITE, 256U, 440);
    if (tn_home()) return; /* the widgets have the time and the battery */
    x = 700;
    if (battery_percent >= 0) {
        if (bar_battery_percent()) {
            tn_percent(text);
            x -= tn_width(&tn_small, text);
            (void)tn_text(&tn_small, x, 28, text, TN_WHITE, 256U, 60);
            x -= 8;
        }
        if (bar_battery_icon()) {
            x -= 34;
            (void)tn_battery(x, 27, TN_WHITE);
            x -= 14;
        }
    }
    x = draw_bar_smooth(tanager_mark_put, x, 18, TN_WHITE, BAR_BOLD);
    if (bar_clock()) {
        struct tn_date now = tn_now();
        tn_hhmm(text, &now);
        x -= tn_width(&tn_mid, text) + 4;
        (void)tn_text(&tn_mid, x, 28, text, TN_WHITE, 256U, 100);
    }
    /* A game's details, between where we are and the time. */
    struct look_lines told;
    if (view != VIEW_ADD && look_lines(&told, in_small)) {
        int left = 20 + tn_width(&tn_mid, head) + 24, room = x - 20 - left;
        char line[120];
        (void)join_facts(line, sizeof(line), told.who, " - ", told.what);
        const char *fits = tn_width(&tn_small, line) <= room ? line : told.who;
        if (room > 100) tn_middle(&tn_small, left + room / 2, 28, fits, TN_WHITE, 220U, room);
    }
}

/* Only the date needs the independent date glyph context. Use CLDR's
 * shorter weekday and numeric date when the complete name cannot fit. */
static __attribute__((noinline)) void tn_local_date(const struct bird_date_locale *locale,
                                                   struct tn_date now, char *text) {
    struct bird_date_glyph_context saved = bird_date_enter(locale);
    const char *said = text;
    int width = 0;
    u32 length = 0U;
    for (u32 attempt = 0U; attempt < 3U; attempt++) {
        u32 flags = BIRD_DATE_WEEKDAY | (!attempt ? BIRD_DATE_FULL_WEEKDAY :
                                        attempt == 2U ? BIRD_DATE_NUMERIC : 0U);
        length = bird_date_local(locale, text, now.year, now.month, now.day, now.weekday, flags);
        if (locale->glyphs) {
            width = (int)length * 12;
        } else {
            said = look_said(text);
            width = 0;
            for (const char *at = said; *at;)
                width += tn_next_glyph(&tn_small, &at)->advance;
        }
        if (width <= 196) break;
    }
    if (locale->glyphs) {
        int scale = width <= 196 ? 2 : 1;
        volatile u8 *display = fb;
        fb = (volatile u8 *)tn_back;
        draw_text(120 - (int)(length * 3U) * scale, 156 - 7 * scale / 2,
                  text, scale, TN_SUN);
        fb = display;
    } else {
        int pen = 120 - width / 2, top = 156 - tn_small.ascent * 62 / 100 - 2;
        while (*said) {
            const struct tn_glyph *g = tn_next_glyph(&tn_small, &said);
            tn_mask(pen + g->left, top + g->top, tn_small.bits + g->at, g->width, g->height,
                    g->width, g->height, TN_SUN, 256U);
            pen += g->advance;
        }
    }
    bird_date_leave(saved);
}

static void tn_widgets(void) {
    static const char day[7][10] = {"Sunday",   "Monday", "Tuesday", "Wednesday",
                                    "Thursday", "Friday", "Saturday"};
    static const char month[12][4] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun",
                                      "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
    struct tn_date now = tn_now();
    char text[64], title[96], first[96];
    u32 length = 0U;
    /* The clock. */
    tn_round((struct tn_rect){16, 58, 208, 122}, 24, TN_INK, 150U);
    tn_hhmm(text, &now);
    if (bar_clock()) tn_middle(&tn_time, 120, 104, text, TN_WHITE, 256U, 196);
    const struct bird_date_locale *locale = bird_date_selected();
    if (locale) {
        tn_local_date(locale, now, text);
    } else {
        for (const char *at = day[now.weekday]; *at; at++) text[length++] = *at;
        text[length++] = ' ';
        for (u32 i = 0U; i < 3U; i++) text[length++] = month[now.month - 1U][i];
        text[length++] = ' ';
        length = append_number(text, length, now.day);
        text[length] = 0;
        tn_middle(&tn_small, 120, 156, text, TN_SUN, 256U, 196);
    }
    /* The game played last. */
    tn_round((struct tn_rect){16, 190, 208, 180}, 24, TN_INK, 150U);
    u32 item = recent_shown() ? recent_items[0] : ITEM_NONE;
    if (item < ITEM_MEDIA) {
        const char *name = tn_name(catalog_entry_name(item), title, sizeof(title));
        u32 fit = tn_break(&tn_small, name, 190, first, sizeof(first));
        struct tn_rect at = {72, fit ? 214 : 220, 96, 96};
        tn_middle(&tn_small, 120, 204, "Last played", TN_WHITE, 190U, 190);
        if (!tn_picture(item, at, 26)) tn_game_face(at, 26, item);
        if (fit) {
            tn_middle(&tn_small, 120, 328, first, TN_WHITE, 256U, 190);
            tn_middle(&tn_small, 120, 346, name + fit + 1U, TN_WHITE, 256U, 190);
        } else {
            tn_middle(&tn_small, 120, 336, name, TN_WHITE, 256U, 190);
            tn_middle(&tn_small, 120, 356,
                      tn_system(catalog_system_name(catalog_entry_system(item)), title,
                                sizeof(title)), TN_WHITE, 170U, 190);
        }
    } else {
        tn_icon(120, 264, TI_TANAGER, 96, TN_WHITE, 120U);
        tn_middle(&tn_small, 120, 336, "Have a good one", TN_WHITE, 190U, 190);
    }
    /* The battery. */
    tn_round((struct tn_rect){16, 380, 208, 50}, 24, TN_INK, 150U);
    if (battery_percent >= 0) {
        tn_percent(text);
        if (bar_battery_icon()) (void)tn_battery(bar_battery_percent() ? 58 : 103, 405, TN_WHITE);
        if (bar_battery_percent())
            (void)tn_text(&tn_mid, bar_battery_icon() ? 108 : 98, 405, text, TN_WHITE, 256U, 100);
    }
    (void)draw_bar_smooth(tanager_mark_put, 214, 396, TN_WHITE, BAR_BOLD);
}

static void tn_key_dot(int x, int y, int w, int h, u32 tone) { tn_round((struct tn_rect){x, y, w, h}, 0, tone, 256U); }
/* A button's letter in a disc, and what it does. */
static int tn_hint(int x, const char *button, const char *word, int draw) {
    char title[48];
    const char *name = tn_case(word, title, sizeof(title), 1);
    int disc = tn_width(&tn_small, button) + 14, width;
    if (disc < 24) disc = 24;
    width = disc + 7 + tn_width(&tn_small, name);
    if (draw) {
        tn_round((struct tn_rect){x, 448, disc, 24}, 12, bird_key_fill(button, TN_WHITE), 256U);
        tn_middle(&tn_small, x + disc / 2, 460, bird_key_mark(button), bird_key_ink(button, TN_INK), 256U, disc);
        bird_key_over(button, x + disc / 2, 460, 22, bird_key_ink(button, TN_INK), tn_key_dot);
        (void)tn_text(&tn_small, x + disc + 7, 460, name, TN_WHITE, 256U, 140);
    }
    return width;
}

static void tn_foot(void) {
    const char *action = selected_action();
    char title[160];
    int left = 16, right = 704;
    u32 count = current_count();
    struct tn_grid grid = tn_shape();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        left += tn_hint(left, "B", menu_word[WORD_KEEP], 1) + 18;
        action = menu_word[WORD_REPLACE];
    } else {
        if (tn_panel() || view != VIEW_MENU || menu_page)
            left += tn_hint(left, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                                 selection == SEARCH_KEYS ? WORD_ERASE
                                                                          : WORD_BACK], 1) + 18;
        if (random_scope() != RANDOM_NONE)
            left += tn_hint(left, "X", menu_word[WORD_RANDOM], 1) + 18;
        if (selected_can_be_favorite()) {
            const char *word = menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO];
            right -= tn_hint(0, "Y", word, 0);
            (void)tn_hint(right, "Y", word, 1);
            right -= 18;
        }
    }
    if (action) {
        right -= tn_hint(0, "A", action, 0);
        (void)tn_hint(right, "A", action, 1);
        right -= 18;
    }
    /* In the middle: what is queued, what the menu has to say, or the pages. */
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        u32 length = 0U;
        char head[48];
        const char *first = tn_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED],
                                    head, sizeof(head), 0);
        const char *second = pending_launch_name(&pending_launch);
        while (*first && length < 40U) title[length++] = *first++;
        title[length++] = ' ';
        while (second && *second && length < sizeof(title) - 1U) title[length++] = *second++;
        title[length] = 0;
        tn_round((struct tn_rect){120, 413, 480, 26}, 13, TN_SUN, 256U);
        tn_middle(&tn_small, 360, 426, title, TN_INK, 256U, 460);
    }
    if (!tn_panel() && count > grid.cells) {
        u32 pages = (count - 1U) / grid.cells + 1U, page = selection / grid.cells;
        if (pages <= 9U) {
            int x = 360 - (int)pages * 8;
            for (u32 i = 0U; i < pages; i++, x += 16)
                tn_round((struct tn_rect){x + (i == page ? 1 : 3), i == page ? 454 : 456,
                                          i == page ? 12 : 8, i == page ? 12 : 8}, 6,
                         i == page ? TN_SUN : TN_WHITE, i == page ? 256U : 130U);
        } else {
            u32 length = append_number(title, 0U, page + 1U);
            title[length++] = '/';
            length = append_number(title, length, pages);
            title[length] = 0;
            tn_middle(&tn_small, 360, 460, title, TN_WHITE, 256U, 100);
        }
    } else if (selected_note() && !tn_panel()) {
        int room = right - left - 8;
        if (room > 120)
            tn_middle(&tn_small, left + 4 + room / 2, 460,
                      tn_case(selected_note(), title, sizeof(title), 1), TN_WHITE, 200U, room);
    }
}

/* ---- the panels ---- */

/* A wide card with a line of text, lit if the D-pad is on it. */
static void tn_line(struct tn_rect at, int lit, const char *head, const char *text) {
    int y = at.y + at.h / 2;
    if (lit)
        tn_round((struct tn_rect){at.x - 3, at.y - 3, at.w + 6, at.h + 6}, 15, TN_WHITE, 256U);
    tn_round(at, 12, lit ? TN_SUN : TN_WHITE, 256U);
    if (head) (void)tn_text(&tn_small, at.x + 16, y, head, TN_INK, 150U, 140);
    (void)tn_text(&tn_mid, at.x + (head ? 170 : 16), y, text, TN_INK, 256U,
                  at.w - (head ? 186 : 40));
}

static void tn_search(void) {
    char text[SEARCH_MAX + 8U], word[48];
    u32 length = 0U, first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    tn_round((struct tn_rect){24, 12, 672, 46}, 23, TN_INK, 170U);
    tn_icon(50, 35, TI_SEARCH, 28, TN_WHITE, 256U);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = tn_text(&tn_mid, 76, 35, text, TN_WHITE, 256U, 520);
        tn_round((struct tn_rect){end + 3, 24, 3, 22}, 1, TN_SUN, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)tn_text(&tn_small, 676 - tn_width(&tn_small, text), 35, text, TN_SUN, 256U, 80);
    } else {
        (void)tn_text(&tn_mid, 76, 35, tn_case(menu_word[WORD_SEARCH_HINT], word, sizeof(word), 1),
                      TN_WHITE, 170U, 600);
    }
    if (length && !search_count)
        tn_middle(&tn_mid, 360, 130, tn_case(menu_word[WORD_NO_MATCH], word, sizeof(word), 1),
                  TN_WHITE, 256U, 500);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        u32 row = first + i;
        tn_line((struct tn_rect){40, 70 + (int)i * 40, 640, 34}, row == selection, 0,
                tn_title(item_on_row(row), title, sizeof(title)));
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56, y = 250 + (int)search_key_row(key) * 38;
        int width = wide ? 112 : 56, lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *label = !wide ? letter
                            : tn_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        tn_round((struct tn_rect){x + 3, y - 17, width - 6, 34}, 12, lit ? TN_SUN : TN_WHITE,
                 256U);
        tn_middle(wide ? &tn_small : &tn_mid, x + width / 2, y, label, TN_INK, 256U, width - 8);
    }
}

/* "Add to" and a game's emulator and power. */
static void tn_add(void) {
    char title[96];
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    tn_middle(&tn_mid, 360, 30, tn_title(add_item, title, sizeof(title)), TN_WHITE, 256U, 600);
    for (u32 i = first; i < count && i < first + 7U; i++) {
        struct tn_rect at = {110, 60 + (int)(i - first) * 48, 500, 40};
        tn_line(at, i == selection, 0, tn_title(item_on_row(i), title, sizeof(title)));
        if (add_row_is_member(i)) tn_icon(588, at.y + 20, TI_STAR, 24, TN_INK, 256U);
    }
}

static void tn_choose(void) {
    char title[96], value[64], head[32];
    const char *note;
    tn_middle(&tn_mid, 360, 80, tn_title(choices.item, title, sizeof(title)), TN_WHITE, 256U, 600);
    for (u32 row = 0U; row < current_count(); row++)
        tn_line((struct tn_rect){90, 140 + (int)row * 62, 540, 46}, row == selection,
                tn_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 0),
                tn_case(row ? choices_power_text() : choices_core_text(), value, sizeof(value), 0));
    note = choices_note();
    if (note)
        tn_middle(&tn_small, 360, 290, tn_case(note, title, sizeof(title), 1), TN_WHITE, 200U, 640);
}

/* ---- a whole screen ---- */

/* Into tn_back. lift: how far the selected tile has popped. */
static void tn_scene(u32 lift) {
    struct tn_grid grid = tn_shape();
    u32 count = current_count(), first = selection / grid.cells * grid.cells;
    tn_clip = (struct tn_rect){0, 0, TN_W, TN_H};
    tn_ground();
    if (view == VIEW_SEARCH) {
        tn_search();
    } else if (view == VIEW_ADD) {
        tn_add();
    } else if (view == VIEW_CHOICES) {
        tn_choose();
    } else {
        tn_head();
        if (tn_home()) tn_widgets();
        if (!count) {
            tn_middle(&tn_mid, 360, 230, view == VIEW_MENU ? "" : menu_word[WORD_LOADING],
                      TN_WHITE, 256U, 600);
        } else {
            for (u32 i = first; i < first + grid.cells; i++)
                if (i != selection) tn_tile(i, 0U);
            look_chosen(tn_cell(selection).y, tn_cell(selection).y + tn_cell(selection).h);
            tn_tile(selection, lift); /* last, so it lies over its neighbours */
        }
    }
    tn_foot();
}

/* What one tile can cover, its ring and shadow too. */
static struct tn_rect tn_around(u32 row) {
    struct tn_rect at = tn_cell(row);
    if (tn_column()) return (struct tn_rect){at.x - 12, at.y - 1, at.w + 24, at.h + 2};
    return (struct tn_rect){at.x, at.y - 8, at.w, at.h + 4};
}

/* ---- on to the screen ---- */

static inline void tn_copy(int y, int x0, int x1, const u32 *from) {
    volatile u32 *out = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
    int x = x0;
    if (x < x1 && (x & 1)) out[x] = from[x], x++;
    for (; x + 3 < x1; x += 4) *(volatile xrgb_quad *)(out + x) = *(const xrgb_quad *)(from + x);
    if (x + 1 < x1) { *(volatile u64 *)(out + x) = *(const u64 *)(from + x); x += 2; }
    if (x < x1) out[x] = from[x];
}

static void tn_put(struct tn_rect at) {
    int y1 = at.y + at.h > TN_H ? TN_H : at.y + at.h, x0 = at.x < 0 ? 0 : at.x;
    int x1 = at.x + at.w > TN_W ? TN_W : at.x + at.w;
    BIRD_PROFILE_RECTANGLE(x0, at.y, x1 - x0, y1 - at.y);
    for (int y = at.y < 0 ? 0 : at.y; y < y1; y++) tn_copy(y, x0, x1, tn_back + (u32)y * TN_W);
}

/* How far a movement has come, 0 to 256, quick at first. */
static u32 tn_eased(u64 now, u32 long_ms) {
    u32 t = (u32)(now - tn_at.started), left;
    if (!long_ms || t >= long_ms) return 256U;
    left = 256U - t * 256U / long_ms;
    return 256U - (left * left * left >> 16);
}

/* The pop: past its size, then back. */
static u32 tn_pop(u64 now) {
    int t = (int)(now - tn_at.started) * 256 / (int)TN_MOVE_MS, u;
    if (t >= 256) return 256U;
    u = t - 256;
    /* 1 + 2.7 u^3 + 1.7 u^2, in 1/256. */
    return (u32)(256 + (u * u / 256 * u / 256) * 27 / 10 + (u * u / 256) * 17 / 10);
}

/* One frame of a cursor's movement: only the two tiles. */
static void tn_move_frame(u32 lift) {
    u32 rows[2] = {tn_at.from_row, selection};
    for (u32 i = 0U; i < 2U; i++) {
        struct tn_rect at = tn_around(rows[i]);
        tn_clip = at;
        if (tn_clip.x < 0) tn_clip.w += tn_clip.x, tn_clip.x = 0;
        if (tn_clip.x + tn_clip.w > TN_W) tn_clip.w = TN_W - tn_clip.x;
        tn_ground();
        tn_tile(rows[i], i ? lift : 0U);
        tn_clip = (struct tn_rect){0, 0, TN_W, TN_H};
    }
}

/* The frame of now, on the way to the screen in tn_back. */
static void tn_step(u64 now) {
    static u32 line[TN_W] __attribute__((aligned(16)));
    u32 wait = 0U;
    if (tn_at.kind == TN_MOVE) {
        u32 lift = tn_pop(now);
        tn_move_frame(lift);
        (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
        tn_put(tn_around(tn_at.from_row));
        tn_put(tn_around(selection));
        if (now - tn_at.started >= TN_MOVE_MS) tn_at.kind = TN_STILL;
    } else if (tn_at.kind == TN_SLIDE) {
        /* The pages move side by side; head and foot are already the new ones. */
        u32 t = tn_eased(now, TN_SLIDE_MS);
        int gone = (int)(t * TN_W / 256U);
        (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
        BIRD_PROFILE_RECTANGLE(0, 0, TN_W, TN_H);
        for (int y = 0; y < TN_H; y++) {
            const u32 *to = tn_back + (u32)y * TN_W, *from = tn_from + (u32)y * TN_W;
            if (y < TN_TOP - 8 || y >= TN_END || t >= 256U) {
                tn_copy(y, 0, TN_W, to);
                continue;
            }
            const u32 *a = tn_at.direction ? to : from, *b = tn_at.direction ? from : to;
            int cut = tn_at.direction ? gone : TN_W - gone; /* what is left of a */
            /* direction 0: from leaves to the left; 1: to comes from the left. */
            if (!tn_at.direction) {
                for (int x = 0; x < cut; x++) line[x] = a[x + gone];
                for (int x = cut; x < TN_W; x++) line[x] = b[x - cut];
            } else {
                for (int x = 0; x < cut; x++) line[x] = a[x + TN_W - cut];
                for (int x = cut; x < TN_W; x++) line[x] = b[x - cut];
            }
            tn_copy(y, 0, TN_W, line);
        }
        if (t >= 256U) tn_at.kind = TN_STILL;
    } else if (tn_at.kind == TN_REVEAL) {
        /* The new colour pours out of the tile that was opened, and back into
         * it: a rounded square that grows or shrinks. */
        u32 t = tn_eased(now, TN_REVEAL_MS);
        u32 s = tn_at.out ? 256U - t : t;
        const u32 *inside = tn_at.out ? tn_from : tn_back, *outside = tn_at.out ? tn_back : tn_from;
        int half = 40 + (int)(s * 900U / 256U), radius = half / 3;
        struct tn_rect r = {tn_at.cx - half, tn_at.cy - half, 2 * half, 2 * half};
        (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
        BIRD_PROFILE_RECTANGLE(0, 0, TN_W, TN_H);
        for (int y = 0; y < TN_H; y++) {
            int row = y - r.y, x0 = 0, x1 = 0;
            const u32 *under = (t >= 256U ? tn_back : outside) + (u32)y * TN_W;
            if (t < 256U && row >= 0 && row < r.h) {
                int in = tn_inset(row, r.h, radius) >> 4;
                x0 = r.x + in < 0 ? 0 : r.x + in;
                x1 = r.x + r.w - in > TN_W ? TN_W : r.x + r.w - in;
                if (x1 < x0) x1 = x0;
            }
            tn_copy(y, 0, x0, under);
            tn_copy(y, x0, x1, inside + (u32)y * TN_W);
            tn_copy(y, x1, TN_W, under);
        }
        if (t >= 256U) tn_at.kind = TN_STILL;
    } else {
        (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
        tn_put((struct tn_rect){0, 0, TN_W, TN_H});
    }
    framebuffer_barrier();
}

/* ---- what the launcher calls ---- */

static int tn_may_move(void) {
    if (!TANAGER_MOTION) return 0;
#ifdef LOOK_ANIMATE_AFTER_APPS
    if (!look_may_animate()) return 0;
#endif
    return 1;
}

static u32 tn_code(void) {
    return view << 24 | (view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                         : view == VIEW_MEDIA_ENTRIES ? active_media_category
                         : view == VIEW_MEDIA_CATEGORIES ? media_section : 0U);
}

static u32 tn_depth(void) {
    u32 at = tn_node(), depth = 0U;
    while (at) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    if (tn_panel()) depth += 8U;
    return depth;
}

static int look_frame(void) {
    u32 code, depth, per;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    tn_read_clock();
    /* Another card catalogue: the same numbers are other games. */
    if (catalog.pool != tn_library)
        for (u32 i = 0U; i < TN_SLOTS; i++) tn_slot[i].item = tn_slot[i].used = 0U;
    tn_library = catalog.pool;
    code = tn_code();
    depth = tn_depth();
    per = tn_shape().cells;
    tn_at.kind = TN_STILL;
    if (tn_shown && tn_may_move()) {
        int paged = code == tn_at.code && selection / per != tn_at.row / per && !tn_panel();
        if (code != tn_at.code || paged) {
            for (u32 i = 0U; i < TN_W * TN_H; i++) tn_from[i] = tn_back[i];
            if (paged) {
                u32 pages = (current_count() + per - 1U) / per;
                u32 old = tn_at.row / per, page = selection / per;
                /* Which way: round the end still goes on. */
                tn_at.direction = pages > 2U && !page && old + 1U == pages ? 0U
                                  : pages > 2U && !old && page + 1U == pages ? 1U : page < old;
                tn_at.kind = TN_SLIDE;
            } else {
                struct tn_rect cell;
                tn_at.out = depth < tn_at.depth;
                /* Opening pours from the tile that was on; closing goes back
                 * into the one the D-pad is on again. */
                cell = tn_cell(selection);
                if (tn_at.out) tn_at.cx = cell.x + cell.w / 2, tn_at.cy = cell.y + 48;
                tn_at.kind = TN_REVEAL;
            }
        } else if (selection != tn_at.row && !tn_panel() &&
                   pending_launch.kind == PENDING_LAUNCH_NONE) {
            tn_at.from_row = tn_at.row;
            tn_at.kind = TN_MOVE;
        }
    }
    tn_at.started = now - TN_FRAME_MS; /* the first frame already shows it */
    tn_at.next = now + TN_FRAME_MS;
    tn_rest_ms = now + TN_REST_MS;
    tn_at.code = code, tn_at.depth = depth, tn_at.row = selection;
    tn_scene(tn_at.kind == TN_MOVE ? tn_pop(now) : 256U);
    if (tn_at.kind == TN_MOVE) {
        /* The first frame of a move is whole: head and foot change with it. */
        u32 wait = 0U;
        (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
        tn_put((struct tn_rect){0, 0, TN_W, TN_H});
        framebuffer_barrier();
    } else {
        tn_step(now);
    }
    /* Where this page's selected tile is, for opening it. */
    if (!tn_panel()) {
        struct tn_rect cell = tn_cell(selection);
        tn_at.cx = cell.x + cell.w / 2;
        tn_at.cy = cell.y + (tn_column() ? cell.h / 2 : 48);
    }
    tn_shown = 1;
    tn_seen_recents = recent_shown();
    tn_seen_recent = tn_seen_recents ? recent_items[0] : ITEM_NONE;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the colour and the bird. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1; /* the whole grid follows at once */
    tn_clip = (struct tn_rect){0, 0, TN_W, TN_H};
    tn_ground();
    tn_icon(36, 27, TI_TANAGER, 40, TN_SUN, 256U);
    tn_put(tn_clip);
    framebuffer_barrier();
    pending_render_invalid = 0U;
    return 1;
}

/* Where the D-pad, L1 and R1 go. 1: it moved *steps in *direction (0 steps:
 * nothing is there). 0: not ours, the launcher's own meaning holds. */
static int look_move(u32 code, int *direction, u32 *steps) {
    struct tn_grid grid = tn_shape();
    u32 count = current_count(), per = grid.cells, columns = grid.columns;
    u32 first, cell, on_page, target = selection;
    if (tn_panel() || !look_screen() || !count) return 0;
    first = selection / per * per;
    cell = selection - first;
    on_page = count - first < per ? count - first : per;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        if (columns == 1U) {
            /* A setting is changed; any other card stays. */
            if (selected_kind() == MENU_KIND_SETTING) return 0;
            *direction = 0, *steps = 0U;
            return 1;
        }
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
        *steps = 1U;
        return 1;
    }
    if (code == BTN_DPAD_UP) {
        if (cell >= columns) {
            target = selection - columns;
        } else { /* to the bottom of this column */
            u32 low = cell % columns;
            while (low + columns < on_page) low += columns;
            target = first + low;
        }
    } else if (code == BTN_DPAD_DOWN) {
        if (cell + columns < on_page) target = selection + columns;
        else if (cell / columns < (on_page - 1U) / columns) target = first + on_page - 1U;
        else target = first + cell % columns;
    } else if ((code == H700_BTN_TL || code == H700_BTN_TR) && count > per) {
        u32 pages = (count - 1U) / per + 1U, page = selection / per;
        page = code == H700_BTN_TL ? (page + pages - 1U) % pages : (page + 1U) % pages;
        target = page * per + cell;
        if (target >= count) target = count - 1U;
    } else if (code != H700_BTN_TL && code != H700_BTN_TR) {
        return 0;
    }
    *direction = target > selection ? 1 : target < selection ? -1 : 0;
    *steps = target > selection ? target - selection : selection - target;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) { tn_rest_ms = boot_ms() + TN_REST_MS; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = (u64)-1, wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (tn_at.kind != TN_STILL) due = tn_at.next;
    else if (!tn_apps && storage_ready && tn_shown &&
             (!tn_hold_end_ms || now < tn_hold_end_ms)) due = tn_check_ms;
    else if (tn_shown && (tn_wanted() != ITEM_NONE || look_about_due())) due = tn_rest_ms;
    if (due == (u64)-1) return timeout_ms;
    wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame or one read, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    u32 item;
    (void)look_hold_over(now);
    if (!tn_shown) return;
    if (tn_at.kind != TN_STILL) {
        if (now < tn_at.next) return;
        tn_at.next = now + TN_FRAME_MS;
        tn_step(now);
        return;
    }
    /* Applications ready: from then on the card may be read for the look. It
     * stops asking after TN_READY_HOLD_MS, until something else wakes it. */
    if (!tn_apps && storage_ready && now >= tn_check_ms) {
        long fd = fixed_open(TN_MARKER, O_RDONLY);
        tn_check_ms = now + TN_READY_CHECK_MS;
        if (!tn_hold_end_ms) tn_hold_end_ms = now + TN_READY_HOLD_MS;
        if (fd >= 0) {
            sys_close((int)fd);
            tn_apps = 1;
            tn_read_clock();
            if (tn_clock.zone[0]) (void)look_frame();
        }
        return;
    }
    if (tn_home() && (recent_shown() != tn_seen_recents ||
                      (tn_seen_recents && recent_items[0] != tn_seen_recent))) {
        (void)look_frame();
        return;
    }
    if (now < tn_rest_ms) return;
    if (look_about_due()) {
        look_read_about();
        (void)look_frame();
        return;
    }
    item = tn_wanted();
    if (item == ITEM_NONE) return;
    tn_load(item);
    struct tn_slot *slot = tn_slot_of(item);
    if (slot && slot->width) {
        tn_scene(256U);
        tn_step(now);
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void tn_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) tn_back[row * 720 + column] = tone;
}

static void tn_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        tn_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* Bright widgets: a white card with a coloured square for each line. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 30;
    tn_clip = (struct tn_rect){0, 0, TN_W, TN_H};
    tn_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0xd7d9ecU);
    tn_slab(x0, top, x1, bottom, r, TN_WHITE);

    (void)tn_text(&tn_big, x0 + 26, top + 30, v->title, TN_INK, 256U, 220);
    if (v->battery[0])
        (void)tn_text(&tn_small, x1 - 26 - tn_width(&tn_small, v->battery), top + 30, v->battery, 0x6a6e92U, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? TN_WHITE : TN_INK;
        static const u32 hue[QUICK_ROWS] = {0xe0465aU, 0x10a07aU, 0xf09a10U, 0x3d6fe0U, 0x8a4fd0U, 0x4f6d7aU};
        if (lit) tn_slab(x0 + 14, mid - 21, x1 - 14, mid + 21, 16, hue[row]);
        tn_slab(x0 + 22, mid - 9, x0 + 36, mid + 9, 5, lit ? TN_WHITE : hue[row]);
        if (row == v->light) {
            (void)tn_text(&tn_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= tn_width(&tn_mid, v->value);
            (void)tn_text(&tn_mid, end, mid, v->value, tone, 256U, 90);
            (void)tn_text(&tn_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)tn_text(&tn_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = tn_text(&tn_small, x, y, "A ", 0xe0465aU, 256U, 40) + 8;
    x = tn_text(&tn_small, x, y, v->open, 0x6a6e92U, 256U, 130) + 24;
    x = tn_text(&tn_small, x, y, "B ", 0xe0465aU, 256U, 40) + 8;
    (void)tn_text(&tn_small, x, y, v->back, 0x6a6e92U, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(tn_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(tn_back);
    tn_middle(&tn_big, 360, 250, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(tn_back);
}
#endif
