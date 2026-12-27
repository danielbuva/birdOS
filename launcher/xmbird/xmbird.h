/* SPDX-License-Identifier: GPL-2.0-or-later */
/* xmbird: a theme for the menu (themes/xmbird/README.md). A row of categories
 * crosses a column of items over a slow wave. Built only as a look
 * (-DBIRD_LOOK, ../bird-look.h); without
 * it the launcher is byte for byte what it was.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what left,
 * right and B mean. Part of bird-launcher.c, which includes it after
 * bird-menu-extras.h. Every frame is composed out of sight and copied. */

#include "assets.generated.h"
#include "zones.generated.h"

#define XW 720
#define XH 480
#define XCAT_X 172          /* the column: centre of the lit category and items */
#define XCAT_Y 142
#define XCAT_STEP 118
#define XSEL_Y 236          /* the lit item */
#define XBELOW_Y 300        /* the first one under it */
#define XABOVE_Y 66         /* the first one over the category row */
#define XITEM_STEP 46
#define XPARENT_X 52
#define XTEXT_X (XCAT_X + 46)
#define XWAVE_TOP 130       /* the only rows the wave changes */
#define XWAVE_END 432
#define XMOVE_MS 220U
#define XFRAME_MS 16U
#ifndef XMB_WAVE_FRAME_MS
#define XMB_WAVE_FRAME_MS 33U
#endif
#ifndef XMB_WAVE_MS
#define XMB_WAVE_MS 60000U  /* after the last press; then the screen rests */
#endif
#define FBIO_WAIT_VSYNC 0x40044620UL
#define XCOLUMN_MAX 10

static u32 xmb_back[XW * XH] __attribute__((aligned(4096)));
static int clip_top, clip_bottom = XH;
static u32 xmb_colors[XH];  /* the background, row by row */
static u32 xmb_month = 99U, xmb_hour = 99U;
static int xmb_shown;       /* a frame is on the screen */
static u64 xmb_input_ms, xmb_next_ms, xmb_wave_last_ms;
static u32 xmb_wave_ms;     /* the wave's own clock, which stops with it */

/* What is on the screen, so that a change can move there from here. */
static struct {
    u32 root, level, view, row, place; /* place: which list it is */
    int cat_from, cat_to;              /* categories, in 1/256 */
    int row_from, row_to;              /* rows, in 1/256 */
    int slide_from;                    /* pixels the new column comes from */
    u64 started;
} xmb_at = {.root = 99999U};

static u16 xmb_memory[MENU_NODES_ALL]; /* the row last lit in a category */

static struct {
    char zone[64];
    u8 known, twelve;
} xmb_clock;

/* ---- pixels ---- */

static inline u32 xmb_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* A mask drawn in one colour. shade: darker towards the bottom, as glass is. */
static void xmb_mask(int x, int y, const u8 *mask, int mask_w, int mask_h,
                     int w, int h, u32 tone, u32 alpha, int shade) {
    u32 step_x, step_y;
    if (w <= 0 || h <= 0 || !alpha) return;
    if (w == mask_w && h == mask_h) {
        /* At native size both interpolation fractions are zero. */
        int first = x < 0 ? -x : 0, end = x + w > XW ? XW - x : w;
        int top = clip_top > 0 ? clip_top : 0, bottom = clip_bottom < XH ? clip_bottom : XH;
        int first_row = y < top ? top - y : 0, end_row = y + h > bottom ? bottom - y : h;
        if (first >= end) return;
        for (int row = first_row; row < end_row; row++) {
            u32 color = shade ? xmb_mix(tone, xmb_colors[y + row], (u32)row * 80U / (u32)h) : tone;
            const u8 *source = mask + row * mask_w + first;
            u32 *out = xmb_back + (u32)(y + row) * XW + (x + first);
            for (int column = first; column < end; column++, source++, out++) {
                u32 a = *source;
                if (a) *out = xmb_mix(*out, color, a * alpha >> 8);
            }
        }
        return;
    }
    step_x = ((u32)mask_w << 16) / (u32)w;
    step_y = ((u32)mask_h << 16) / (u32)h;
    int first = x < 0 ? -x : 0, end = x + w > XW ? XW - x : w;
    if (first >= end) return;
    /* Horizontal interpolation is invariant across every visible row. */
    struct { u32 x0, fx; } columns[XW];
    for (int column = first; column < end; column++) {
        u32 u = (u32)column * step_x, x0 = u >> 16;
        columns[column - first].x0 = x0;
        columns[column - first].fx = u >> 8 & 255U;
    }
    int top = clip_top > 0 ? clip_top : 0, bottom = clip_bottom < XH ? clip_bottom : XH;
    int first_row = y < top ? top - y : 0, end_row = y + h > bottom ? bottom - y : h;
    for (int row = first_row; row < end_row; row++) {
        int at = y + row;
        u32 v, fy, color_here = tone;
        const u8 *upper, *lower;
        u32 *out;
        v = (u32)row * step_y;
        fy = v >> 8 & 255U;
        upper = mask + (v >> 16) * (u32)mask_w;
        lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        if (shade) color_here = xmb_mix(tone, xmb_colors[at], (u32)row * 80U / (u32)h);
        out = xmb_back + (u32)at * XW;
        /* Preserve full vertical precision until the final horizontal sum. */
        u16 vertical[mask_w + 1];
        for (int i = 0; i < mask_w; i++)
            vertical[i] = (u16)(upper[i] * (256U - fy) + lower[i] * fy);
        vertical[mask_w] = vertical[mask_w - 1];
        for (int column = first; column < end; column++) {
            u32 fx = columns[column - first].fx, x0 = columns[column - first].x0;
            u32 a = (vertical[x0] * (256U - fx) + vertical[x0 + 1U] * fx) >> 16;
            if (!a) continue;
            out[x + column] = xmb_mix(out[x + column], color_here,
                                      a * alpha >> 8);
        }
    }
}

static void xmb_icon(int cx, int cy, u32 icon, int size, u32 alpha) {
    const u8 *mask = size <= 36 ? xmb_icons_half + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE / 4)
                                : xmb_icons + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE);
    int side = size <= 36 ? XMB_ICON_SIZE / 2 : XMB_ICON_SIZE;
    int x = cx - size / 2, y = cy - size / 2;
    u32 shadow = alpha * 90U >> 8;
    if (size == side || size <= 0 || !alpha) {
        xmb_mask(x + 2, y + 3, mask, side, side, size, size, 0U, shadow, 0);
        xmb_mask(x, y, mask, side, side, size, size, 0xffffffU, alpha, 1);
        return;
    }
    /* Both layers use the same scaled coverage. Paint the shadow three rows
     * below the front: with ascending rows, its overlap always happens before
     * the corresponding front pixel, as in the two complete passes. */
    u32 step = ((u32)side << 16) / (u32)size;
    int first = x < 0 ? -x : 0, end = x + size > XW ? XW - x : size;
    int sfirst = x + 2 < 0 ? -x - 2 : 0, send = x + 2 + size > XW ? XW - x - 2 : size;
    int whole_first = first < sfirst ? first : sfirst, whole_end = end > send ? end : send;
    if (whole_first >= whole_end) return;
    struct { u32 x0, fx; } col[size];
    u8 coverage[size];
    for (int column = whole_first; column < whole_end; column++) {
        u32 u = (u32)column * step;
        col[column].x0 = u >> 16;
        col[column].fx = u >> 8 & 255U;
    }
    int top = clip_top > 0 ? clip_top : 0, bottom = clip_bottom < XH ? clip_bottom : XH;
    int start = y + 3 < top ? top - y - 3 : 0, stop = y + size > bottom ? bottom - y : size;
    for (int row = start; row < stop; row++) {
        int at = y + row;
        int show_shadow = shadow && at + 3 >= top && at + 3 < bottom && sfirst < send;
        int show_color = at >= top && at < bottom && first < end;
        if (!show_shadow && !show_color) continue;
        u32 v = (u32)row * step, fy = v >> 8 & 255U;
        const u8 *upper = mask + (v >> 16) * (u32)side;
        const u8 *lower = (int)(v >> 16) + 1 < side ? upper + side : upper;
        u16 vertical[side + 1];
        for (int i = 0; i < side; i++)
            vertical[i] = (u16)(upper[i] * (256U - fy) + lower[i] * fy);
        vertical[side] = vertical[side - 1];
        for (int column = whole_first; column < whole_end; column++) {
            u32 fx = col[column].fx, x0 = col[column].x0;
            coverage[column] = (u8)((vertical[x0] * (256U - fx) + vertical[x0 + 1U] * fx) >> 16);
        }
        if (show_shadow) {
            u32 *out = xmb_back + (u32)(at + 3) * XW + (x + 2 + sfirst);
            for (int column = sfirst; column < send; column++, out++) {
                u32 a = coverage[column];
                if (a) *out = xmb_mix(*out, 0U, a * shadow >> 8);
            }
        }
        if (show_color) {
            u32 color = xmb_mix(0xffffffU, xmb_colors[at], (u32)row * 80U / (u32)size);
            u32 *out = xmb_back + (u32)at * XW + (x + first);
            for (int column = first; column < end; column++, out++) {
                u32 a = coverage[column];
                if (a) *out = xmb_mix(*out, color, a * alpha >> 8);
            }
        }
    }
}

/* A soft light behind what is lit. */
static void xmb_glow(int cx, int cy, int radius, u32 strength) {
    int square = radius * radius;
    /* The outermost fall values round to zero light on the RGB canvas. */
    u32 first = 0;
    while (first <= 256U && !((first * first >> 8) * strength >> 8)) first++;
    if (first > 256U) return;
    int threshold = (int)((first * (u32)square + 255U) >> 8);
    int edge = -1;
    for (int y = cy - radius; y < cy + radius; y++) {
        int dy = y - cy, remaining = square - dy * dy, visible = remaining - threshold + 1;
        while ((edge + 1) * (edge + 1) < visible) edge++;
        while (edge >= 0 && edge * edge >= visible) edge--;
        if (y < clip_top || y >= clip_bottom || y < 0 || y >= XH || edge < 0) continue;
        int x0 = cx - edge, x1 = cx + edge;
        if (x0 < 0) x0 = 0;
        if (x1 >= XW) x1 = XW - 1;
        if (x0 > x1) continue;
        int dx = x0 - cx, d2 = dx * dx;
        for (int x = x0; x <= x1; x++, d2 += 2 * dx + 1, dx++) {
            u32 fall = (u32)(remaining - d2) * 256U / (u32)square;
            xmb_back[y * XW + x] = xmb_mix(xmb_back[y * XW + x], 0xffffffU,
                                           (fall * fall >> 8) * strength >> 8);
        }
    }
}

static void xmb_dim(u32 share) {
    for (int y = clip_top; y < clip_bottom; y++)
        for (int x = 0; x < XW; x++)
            xmb_back[y * XW + x] = xmb_mix(xmb_back[y * XW + x], 0U, share);
}

/* ---- letters ---- */

struct xmb_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct xmb_font xmb_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT, 3};
static const struct xmb_font xmb_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT, 2};
static const struct xmb_font xmb_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int xmb_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 xmb_utf8(const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 c = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return '?';
        }
        c = c << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    return c;
}

static const struct xmb_glyph *xmb_next_glyph(const struct xmb_font *font, const char **text) {
    u32 code = xmb_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int xmb_width(const struct xmb_font *font, const char *text) {
    int width = 0;
    if (xmb_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += xmb_next_glyph(font, &text)->advance;
    return width;
}

/* Draws from x, the middle of the letters at y. Returns where it ended; cuts
 * with three dots what would pass limit. from: pixels scrolled away. */
static int xmb_text(const struct xmb_font *font, int x, int y, const char *text,
                    u32 alpha, int limit, int from) {
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x - from, cut;
    if (!alpha) return x;
    if (xmb_coded(text)) {
        /* Its letters are solid: a faint row takes a greyer colour. */
        u32 tone = xmb_mix(xmb_colors[y < 0 ? 0 : y >= XH ? XH - 1 : y], 0xffffffU, alpha);
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - 4 * font->old_scale < clip_top || y + 4 * font->old_scale >= clip_bottom) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone, fits);
        return x + xmb_width(font, text);
    }
    text = look_said(text);
    cut = !from && xmb_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = xmb_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        if (pen >= x) {
            xmb_mask(pen + g->left + 1, top + g->top + 2, font->bits + g->at, g->width,
                     g->height, g->width, g->height, 0U, alpha * 120U >> 8, 0);
            xmb_mask(pen + g->left, top + g->top, font->bits + g->at, g->width,
                     g->height, g->width, g->height, 0xffffffU, alpha, 0);
        }
        pen += g->advance;
    }
    if (cut) pen = xmb_text(font, pen, y, "...", alpha, limit, 0);
    return pen;
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *xmb_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (xmb_coded(label)) return label;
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
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') ||
                (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

static const char *xmb_title(const char *label, char *out, u32 size) {
    return xmb_case(label, out, size, 0);
}

static const char *xmb_note(const char *label, char *out, u32 size) {
    return xmb_case(label, out, size, 1);
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *xmb_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (xmb_coded(name)) return name;
    for (const char *at = name; *at; at++)
        if (*at >= 'a' && *at <= 'z') return name;
    for (; name[length] && length + 1U < size; length++) out[length] = name[length];
    out[length] = 0;
    while (word < length) {
        u32 end = word;
        int roman = 1;
        while (end < length && out[end] != ' ') {
            char c = out[end];
            if (c != 'I' && c != 'V' && c != 'X') roman = 0;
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
static const char *xmb_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return xmb_name(name, out, size);
    return name;
}

/* ---- the time, and the colour of the month ---- */

struct xmb_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct xmb_date xmb_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct xmb_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long xmb_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long xmb_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = xmb_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? xmb_days((long)year + 1, 1, 1) : xmb_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long xmb_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = xmb_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = xmb_date_of(local).year;
    start = xmb_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = xmb_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void xmb_read_clock(void) {
    char text[1024];
    long count;
    if (xmb_clock.known || !look_may_animate()) return;
    xmb_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(xmb_clock.zone) && line[5 + n] > ' ') {
                xmb_clock.zone[n] = line[5 + n];
                n++;
            }
            xmb_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) xmb_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct xmb_date xmb_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return xmb_date_of((long)now.sec + xmb_offset((long)now.sec));
}

/* One colour for each month, darker at night. Our own choice of tones near the
 * ones a person remembers: silver, gold, green, pink and so on. That is the
 * first theme; the other two keep one color all year (Settings > Appearance >
 * Theme): 1 black, 2 wine. */
static void xmb_background(const struct xmb_date *now) {
    static const u32 month_tone[12] = {
        0x8c96a4, 0xb89a1c, 0x5c9a1e, 0xc4607e, 0x1a7a2a, 0x7a52ac,
        0x0e9aa0, 0x1466ac, 0x8a3a9c, 0xc07e10, 0x7a5224, 0xb8342a,
    };
    static const u16 hour_light[24] = {
        90, 90, 92, 96, 104, 120, 150, 185, 215, 235, 250, 256,
        256, 256, 252, 244, 230, 205, 170, 140, 120, 108, 98, 92,
    };
    u32 tone, top, bottom;
    if (look_theme * 100U + now->month == xmb_month && now->hour == xmb_hour) return;
    xmb_month = look_theme * 100U + now->month;
    xmb_hour = now->hour;
    tone = xmb_mix(0U, month_tone[(now->month - 1U) % 12U], hour_light[now->hour % 24U]);
    top = xmb_mix(tone, 0U, 150U);
    bottom = xmb_mix(tone, 0xffffffU, 18U);
    if (look_theme == 1U) top = 0x000000U, bottom = 0x23262eU;
    else if (look_theme == 2U) top = 0x17040cU, bottom = 0x8c1f46U;
    for (int y = 0; y < XH; y++) xmb_colors[y] = xmb_mix(top, bottom, (u32)y * 256U / XH);
}

/* ---- the wave ---- */

/* Four pixels at a time: NEON on the handheld. */
typedef int xmb_four __attribute__((vector_size(16)));
typedef u32 xmb_pixels __attribute__((vector_size(16), may_alias));

static int xmb_sin(u32 angle) { return xmb_sine[angle & 1023U]; }

static inline __attribute__((always_inline)) void xmb_wave_span(int start, int end, u32 x,
        xmb_four tops, int body, int fade, int depth, int edge, int rim) {
    xmb_four d = start * 16 + 16 - tops;
    xmb_pixels *out = (xmb_pixels *)(xmb_back + (u32)start * XW) + x;
    for (int y = start; y < end; y++, d += 16, out += XW / 4U) {
        xmb_four share = body - (d * fade >> 16);
        if (rim) {
            share &= (d > 0) & (d < depth * 16);
            xmb_four in = d * edge >> 4, out_of = (40 - d) * edge * 11 >> 8;
            xmb_four line = in ^ ((in ^ out_of) & (d >= 16));
            line &= (d > 0) & (d < 40);
            share ^= (share ^ line) & (line > share);
        }
        xmb_pixels p = *out, light = (xmb_pixels)share, keep = 256U - light;
        *out = ((((p & 0xff00ffU) * keep + 0xff00ffU * light) >> 8) & 0xff00ffU) |
               ((((p & 0x00ff00U) * keep + 0x00ff00U * light) >> 8) & 0x00ff00U);
    }
}

/* Three ribbons of light, each with a bright crest, and a few motes. */
static void xmb_wave(void) {
    static const struct {
        u16 base, swing_a, swing_b, wave_a, wave_b, speed_a, speed_b, depth, light, crest;
    } ribbon[3] = {
        {292, 34, 13, 300, 710, 23, 41, 96, 34, 76},
        {314, 26, 17, 390, 560, 31, 19, 74, 26, 56},
        {272, 40, 9, 240, 830, 17, 53, 60, 18, 40},
    };
    static int top[XW] __attribute__((aligned(16)));
    u32 t = xmb_wave_ms;
    int from = clip_top > XWAVE_TOP ? clip_top : XWAVE_TOP;
    int to = clip_bottom < XWAVE_END ? clip_bottom : XWAVE_END;
    for (u32 i = 0U; i < 3U; i++) {
        u32 a = t * ribbon[i].speed_a / 1000U + i * 190U;
        u32 b = 1024U - (t * ribbon[i].speed_b / 1000U & 1023U) + i * 370U;
        int depth = ribbon[i].depth;
        int first = XH, last = 0;
        for (u32 x = 0U; x < XW; x++) {
            /* In sixteenths of a row, so the crest is smooth. */
            int fine = ribbon[i].base * 16 +
                       (xmb_sin(x * ribbon[i].wave_a / 256U + a) * ribbon[i].swing_a >> 10) +
                       (xmb_sin(x * ribbon[i].wave_b / 256U + b) * ribbon[i].swing_b >> 10);
            int y = fine >> 4;
            top[x] = fine;
            if (y < first) first = y;
            if (y > last) last = y;
        }
        /* A group entirely outside this ribbon contributes zero light.
         * Derive its vertical bounds once, then skip its blend. */
        int upper[XW / 4U], lower[XW / 4U];
        int reach = depth * 16 > 40 ? depth * 16 : 40;
        for (u32 x = 0U; x < XW / 4U; x++) {
            int lo = top[x * 4U], hi = lo;
            for (u32 lane = 1U; lane < 4U; lane++) {
                int at = top[x * 4U + lane];
                if (at < lo) lo = at;
                if (at > hi) hi = at;
            }
            upper[x] = lo;
            lower[x] = hi + reach;
        }
        if (first < from) first = from;
        if (last + depth > to) last = to - depth;
        int body = ribbon[i].light, edge = ribbon[i].crest;
        int fade = (body << 16) / (depth * 16); /* a step down the body */
        for (u32 x = 0U; x < XW / 4U; x++) {
            /* Each group lights a bounded vertical interval. Between the
             * crest and lower edge all four lanes use only the body formula. */
            int start = upper[x] >> 4, end = ((lower[x] + 15) >> 4) - 1;
            if (start < first) start = first;
            if (end > last + depth) end = last + depth;
            if (start >= end) continue;
            int body_start = ((lower[x] - reach + 40 + 15) >> 4) - 1;
            int body_end = ((upper[x] + depth * 16 + 15) >> 4) - 1;
            xmb_four tops = ((const xmb_four *)top)[x];
            int middle_from = body_start > start ? body_start : start;
            int middle_to = body_end < end ? body_end : end;
            if (middle_from >= middle_to) {
                xmb_wave_span(start, end, x, tops, body, fade, depth, edge, 1);
            } else {
                if (start < middle_from)
                    xmb_wave_span(start, middle_from, x, tops, body, fade, depth, edge, 1);
                xmb_wave_span(middle_from, middle_to, x, tops, body, fade, depth, edge, 0);
                if (middle_to < end)
                    xmb_wave_span(middle_to, end, x, tops, body, fade, depth, edge, 1);
            }
        }
    }
    for (u32 i = 0U; i < 28U; i++) {
        u32 x = (i * 7919U + t * (3U + i % 5U) / 200U) % XW;
        int y = 300 + (xmb_sin(i * 331U + t / (40U + i)) * (int)(20U + i * 3U % 50U) >> 14);
        u32 light = (u32)(xmb_sin(i * 97U + t / 9U) + 16384) * 130U >> 15;
        if (y < from || y + 2 > to || x + 2U > XW) continue;
        for (int dy = 0; dy < 2; dy++)
            for (u32 dx = 0U; dx < 2U; dx++)
                xmb_back[(y + dy) * XW + x + dx] =
                    xmb_mix(xmb_back[(y + dy) * XW + x + dx], 0xffffffU, light);
    }
}

/* ---- what stands where ---- */

static u32 xmb_key_icon(const char *key) {
    static const struct { const char *start; u8 icon; } table[] = {
        {"menu-play-search", XI_SEARCH}, {"menu-play-systems", XI_SYSTEM},
        {"menu-play-ports-portmaster", XI_DOWNLOAD}, {"menu-play-ports", XI_FOLDER},
        {"menu-play-together", XI_USERS}, {"menu-play", XI_PLAY},
        {"menu-listen", XI_LISTEN}, {"menu-read", XI_READ}, {"menu-watch", XI_WATCH},
        {"menu-create", XI_CREATE}, {"menu-tools", XI_TOOLS}, {"menu-recent", XI_CLOCK},
        {"menu-manage-games-saves", XI_CARD}, {"menu-manage-games", XI_FOLDER},
        {"menu-manage-system-storage", XI_CARD}, {"menu-manage-system-updates", XI_DOWNLOAD},
        {"menu-manage-applications", XI_APP}, {"menu-manage-appearance-tiles", XI_APP},
        {"menu-manage-appearance", XI_PALETTE},
        {"menu-manage-screen", XI_SCREEN}, {"menu-manage-controls-tester", XI_PLAY},
        {"menu-manage-battery", XI_BATTERY}, 
        {"menu-manage-controls", XI_SYSTEM}, {"menu-manage-network-wifi", XI_WIFI},
        {"menu-manage-network-bluetooth", XI_BLUETOOTH}, {"menu-manage-network", XI_GLOBE},
        {"menu-manage-players", XI_USERS}, {"menu-manage-system-language", XI_GLOBE},
        {"menu-manage-system-menulock-mode", XI_LOCK}, {"menu-manage-system-menulock-code", XI_LOCK},
        {"menu-manage-system-about", XI_INFO}, {"menu-manage", XI_SLIDERS},
        {"menu-quit-sleep", XI_MOON}, {"menu-quit-restart", XI_RESTART},
        {"menu-quit", XI_POWER}, {"menu-favorites", XI_STAR},
        {"menu-collections", XI_STACK},
    };
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].start)) return table[i].icon;
    return XI_APP;
}

static u32 xmb_node_icon(u32 node) {
    const struct menu_node *at = &menu_node[node];
    if (at->app && !at->key) return XI_APP;
    return xmb_key_icon(at->key);
}

static u32 xmb_item_icon(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return XI_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? XI_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? XI_PAGE : XI_WATCH;
    }
    if (item < ITEM_SYSTEM) return xmb_node_icon(index);
    if (item < ITEM_CATEGORY) return XI_SYSTEM;
    if (item < ITEM_COLLECTION) return XI_FOLDER;
    return XI_STACK;
}

/* Where a Home row stands in the PS3's row of columns (Users, Settings, Photo,
 * Music, Video, TV, Game, Network): Quit holds what Users does there, Read is
 * our Photo, Play is Game and Tools is Network. Create stands where TV does,
 * and what belongs to games stands beside Play. */
static u32 xmb_column_rank(u32 node) {
    static const u8 rank[MENU_ROOTS + 1U] = {
        [MENU_NODE_QUIT] = 1,   [MENU_NODE_MANAGE] = 2,    [MENU_NODE_READ] = 3,
        [MENU_NODE_LISTEN] = 4, [MENU_NODE_WATCH] = 5,     [MENU_NODE_CREATE] = 6,
        [MENU_NODE_PLAY] = 7,   [MENU_NODE_FAVORITES] = 9, [MENU_NODE_COLLECTIONS] = 10,
        [MENU_NODE_RECENT] = 11, [MENU_NODE_TOOLS] = 12,
    };
    /* A system or game tile, and the column of games of a Home that puts games
     * or consoles first: beside Play, where the PS3 has Game. */
    if (node >= HOME_TILE_FIRST) return 8U;
    return node <= MENU_ROOTS ? rank[node] : 12U;
}

/* 1 until the person moves something on Home. Taking a tile off leaves the rest
 * in order, and one that is added goes just before Settings. */
static int xmb_home_unmoved(void) {
    u32 last = 0U, added = 0U;
    if (home_made) return 1;
    for (u32 i = 0U; i < home_count; i++) {
        u32 node = home_tile[i];
        if (node > MENU_NODE_QUIT) {
            added = 1U;
        } else {
            if (node < last || (added && node != MENU_NODE_MANAGE)) return 0;
            last = node;
            added = 0U;
        }
    }
    return 1;
}

/* The categories: Home's rows, in the PS3's order, or in the person's own once
 * they have moved one. A locked menu's two rows stay as they are. */
static u32 xmb_categories(u8 *row, u32 *muted) {
    u32 count = menu_page_rows(MENU_NODE_HOME, row, muted);
    if (menu_lock || !xmb_home_unmoved()) return count;
    for (u32 i = 1U; i < count; i++) {
        u8 node = row[i];
        u32 dim = *muted >> i & 1U, at = i;
        for (; at && xmb_column_rank(row[at - 1U]) > xmb_column_rank(node); at--) {
            row[at] = row[at - 1U];
            *muted = (*muted & ~(1U << at)) | (*muted >> (at - 1U) & 1U) << at;
        }
        row[at] = node;
        *muted = (*muted & ~(1U << at)) | dim << at;
    }
    return count;
}

/* Where the screen is: the category, and how many folders down. */
static void xmb_where(u32 *root, u32 *level) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U, at = node;
    if (view == VIEW_MENU && !menu_page) {
        *root = menu_row_count ? menu_row[selection < menu_row_count ? selection : 0U] : 0U;
        *level = 0U;
        return;
    }
    while (at && menu_parent(at)) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = at;
    *level = depth;
}

/* A category is always open: Home only stands for one that has nothing. */
static __attribute__((noinline, minsize)) void open_place(u32 item);

static void xmb_settle(void) {
    u32 root;
    const struct menu_node *node;
    if (view != VIEW_MENU || menu_page || selection >= menu_row_count ||
        (menu_row_muted >> selection & 1U))
        return;
    root = menu_row[selection];
    node = &menu_node[root];
    if (node->kind == MENU_KIND_PAGE) {
        if (menu_node_leads_somewhere(root))
            (void)go_to_menu_page(root, 0U);
    } else if (node->kind == MENU_KIND_LIST &&
               (!list_known(node->target) || list_count(node->target))) {
        open_place(ITEM_NODE | root);
    }
    if (view != VIEW_MENU || menu_page)
        selection = xmb_memory[root] < current_count() ? xmb_memory[root] : 0U;
}

/* Left and right at the top: the next category that has something. */
static void xmb_category(int direction) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U, keep;
    xmb_where(&root, &level);
    count = xmb_categories(row, &muted);
    while (at < count && row[at] != root) at++;
    if (direction < 0 ? !at : at + 1U >= count) return;
    at += (u32)direction;
    keep = view == VIEW_MENU && !menu_page ? 0U : selection;
    xmb_memory[root] = (u16)keep;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[at]);
    chime('1'); /* the look's sideways sound */
}

/* Left, right and B where the launcher's own list would do something else.
 * 1: done here, 2: go back a folder. */
static int look_press(u32 code, int *redraw) {
    u32 root, level;
    int top;
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    xmb_where(&root, &level);
    top = !level;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
        if (top) {
            xmb_category(code == BTN_DPAD_LEFT ? -1 : 1);
            *redraw = 1;
            return 1;
        }
        return code == BTN_DPAD_LEFT ? 2 : 1;
    }
    /* B at the top has nowhere to go, unless the Menu button brought us. */
    if (code == BTN_SOUTH && top && pending_replacement != PENDING_REPLACEMENT_CONFIRM &&
        !(view == VIEW_RECENT && (recent_origin.view != VIEW_MENU || recent_origin.page)))
        return 1;
    return 0;
}

/* ---- the frame ---- */

static const char *xmb_row_value(u32 item, const char **name) {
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

/* A row's place: rel is rows from the lit one, in 1/256. Over the category row
 * the rows jump, as the column passes behind it. */
static void xmb_row_place(int rel, int *y, int *size, u32 *alpha) {
    if (rel >= 256) {
        *y = XBELOW_Y + (rel - 256) * XITEM_STEP / 256;
        *size = 32, *alpha = 165;
    } else if (rel >= 0) {
        *y = XSEL_Y + rel * (XBELOW_Y - XSEL_Y) / 256;
        *size = 56 - rel * 24 / 256, *alpha = 256U - (u32)rel * 91U / 256U;
    } else if (rel >= -256) {
        *y = XSEL_Y + rel * (XSEL_Y - XABOVE_Y) / 256;
        *size = 56 + rel * 24 / 256;
        /* Faint while it crosses the category itself. */
        *alpha = *y > XCAT_Y - 50 && *y < XCAT_Y + 50 ? 36U : 140U;
    } else {
        *y = XABOVE_Y + (rel + 256) * XITEM_STEP / 256;
        *size = 32, *alpha = 120;
    }
}

static void xmb_column(int row_q8, int shift, u32 fade) {
    u32 count = current_count();
    int lit = (int)selection;
    int text_x = XTEXT_X + shift;
    if (!count) {
        if (view != VIEW_MENU)
            (void)xmb_text(&xmb_mid, text_x, XSEL_Y, menu_word[WORD_LOADING], 190U * fade >> 8, 400, 0);
        return;
    }
    for (int i = lit - 3; i < lit + XCOLUMN_MAX; i++) {
        char title[96], system[48], head[72], tail[56];
        const char *name, *value, *under = 0, *more = 0;
        const struct xmb_font *font;
        u32 item, alpha;
        int y, size, x, end, limit, from = 0, is_lit = i == lit, is_name = 0;
        if (i < 0 || i >= (int)count) continue;
        xmb_row_place(i * 256 - row_q8, &y, &size, &alpha);
        if (y > XH + 20 || y < -20) continue;
        item = item_on_row((u32)i);
        name = item_name(item);
        if (!name) continue;
        alpha = alpha * fade >> 8;
        if (view == VIEW_MENU && row_is_muted((u32)i)) alpha = alpha / 3U;
        value = xmb_row_value(item, &name);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = xmb_title(name, title, sizeof(title));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY)
            name = xmb_name(name, title, sizeof(title));
        else name = xmb_system(name, title, sizeof(title));
        if (is_lit) xmb_glow(XCAT_X + shift, y, 46, 56U * fade >> 8);
        xmb_icon(XCAT_X + shift, y, xmb_item_icon(item), size, alpha);
        font = is_lit ? &xmb_big : &xmb_mid;
        x = text_x;
        limit = (value ? 520 : 690) - x;
        if (is_lit) {
            struct game_facts facts;
            char players[20];
            under = selected_note();
            /* Two lines: the picture stands to the right of them. */
            if (!under && look_facts(&facts)) {
                under = join_facts(head, sizeof(head), facts.year, "   ", facts.maker);
                more = join_facts(tail, sizeof(tail), facts.genre, "   ",
                                  facts.players[0] ? xmb_note(facts.players, players,
                                                              sizeof(players)) : "");
                if (!under[0]) under = more, more = 0;
                is_name = 1;
            }
            if (!under && item < ITEM_MEDIA && view != VIEW_GAMES) {
                under = xmb_system(catalog_system_name(catalog_entry_system(item)),
                                   system, sizeof(system));
                is_name = 1;
            }
            /* A long name runs by, once it has rested. */
            int width = xmb_width(font, name);
            if (width > limit && !xmb_coded(name) && xmb_wave_ms > 0U) {
                u32 since = (u32)(boot_ms() - xmb_at.started);
                if (since > 1500U) from = (int)((since - 1500U) / 20U % (u32)(width + 60));
            }
        }
        int up = more && more[0] ? 12 : under ? 8 : 0;
        end = xmb_text(font, x, y - up, name, alpha, limit, from);
        if (under) {
            char note[96];
            int room = (view_takes_pictures() && picture_width && picture_item == selected_game()
                            ? XW - 32 - (int)picture_width : 690) - x;
            (void)xmb_text(&xmb_small, x + 1, y + 27 - up,
                           is_name ? under : xmb_note(under, note, sizeof(note)),
                           200U * fade >> 8, room, 0);
            if (more && more[0])
                (void)xmb_text(&xmb_small, x + 1, y + 47 - up, more, 160U * fade >> 8, room, 0);
        }
        if (value) {
            char words[64];
            const char *shown = xmb_title(value, words, sizeof(words));
            int width = xmb_width(&xmb_mid, shown);
            int right = 676 + shift;
            (void)xmb_text(&xmb_mid, right - width, y, shown, alpha, width + 4, 0);
            if (is_lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                (void)xmb_text(&xmb_mid, right - width - 18, y, "<", alpha, 20, 0);
                (void)xmb_text(&xmb_mid, right + 8, y, ">", alpha, 20, 0);
            }
        } else if (view != VIEW_FAVORITES && is_item_favorite(item)) {
            xmb_icon(end + 16 < 706 ? end + 16 : 706, y - up, XI_STAR, 16, alpha);
        }
    }
}

/* Inside a folder: the folder it is in, as a column of small icons. */
static void xmb_parents(u32 root, int shift) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = 0U, lit = 0U, node, kind = 0U;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog)) {
        count = list_count(MENU_LIST_SYSTEMS), lit = row_of_system(active_system), kind = 1U;
    } else if (view == VIEW_MEDIA_ENTRIES) {
        count = media_row_count(), kind = 2U;
        lit = media_app_count(media_section) + active_media_category - media_category_first();
    } else if (view == VIEW_COLLECTION) {
        count = collection_rows(), kind = 3U;
        lit = find_collection(open_name);
    } else {
        node = view == VIEW_MENU ? menu_page : view_node();
        count = menu_page_rows(menu_parent(node), row, &muted);
        lit = menu_row_for(menu_parent(node), row, count, node);
    }
    for (int i = (int)lit - 3; i < (int)lit + 6; i++) {
        int y = XSEL_Y + (i - (int)lit) * XITEM_STEP;
        u32 icon;
        if (i < 0 || i >= (int)count) continue;
        if (i != (int)lit && y > XCAT_Y - 44 && y < XCAT_Y + 44) continue;
        icon = kind == 1U ? XI_SYSTEM : kind == 2U ? XI_FOLDER : kind == 3U ? XI_STACK
                                                  : xmb_node_icon(row[i]);
        xmb_icon(XPARENT_X + shift, y, icon, i == (int)lit ? 36 : 28, i == (int)lit ? 220U : 80U);
    }
    xmb_icon(XPARENT_X + shift, XCAT_Y, xmb_node_icon(root), 40, 200U);
    (void)xmb_text(&xmb_mid, XPARENT_X + 32 + shift, XSEL_Y, "<", 150U, 20, 0);
}

static void xmb_category_row(int cat_q8) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = xmb_categories(row, &muted);
    for (u32 i = 0U; i < count; i++) {
        int rel = (int)i * 256 - cat_q8;
        int near = rel < 0 ? -rel : rel;
        int x = XCAT_X + rel * XCAT_STEP / 256;
        int size = near >= 256 ? 44 : 64 - near * 20 / 256;
        u32 alpha = near >= 256 ? 150U : 256U - (u32)near * 106U / 256U;
        if (x < -40 || x > XW + 40) continue;
        if (muted >> i & 1U) alpha /= 2U;
        if (near < 128) xmb_glow(x, XCAT_Y, 52, 70U);
        xmb_icon(x, XCAT_Y, xmb_node_icon(row[i]), size, alpha);
        if (near < 256) {
            char title[64];
            const char *name = xmb_title(menu_node[row[i]].label, title, sizeof(title));
            u32 show = (u32)(256 - near);
            (void)xmb_text(&xmb_small, x - xmb_width(&xmb_small, name) / 2, XCAT_Y + 42,
                           name, show, 200, 0);
        }
    }
}

/* The date, the hour and the battery, top right. */
BAR_PUT(xmbird_mark_put, { if (x >= 0 && x < XW && y >= 0 && y < XH) xmb_back[(u32)y * XW + x] = xmb_mix(xmb_back[(u32)y * XW + x], colour, share); })

static void xmb_status(void) {
    char text[24];
    struct xmb_date now = xmb_now();
    u32 length = 0U, hour = now.hour;
    int x = 696, y = 30;
    if (battery_percent >= 0 && battery_percent <= 100 && (bar_battery_percent() || bar_battery_icon())) {
        u32 tone = charging_state == 1 ? 0x8ee08eU : 0xffffffU;
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            x -= xmb_width(&xmb_small, text);
            (void)xmb_text(&xmb_small, x, y, text, 230U, 60, 0);
            x -= bar_battery_icon() ? 36 : 0;
        } else {
            x -= 29;
        }
        if (bar_battery_icon()) {
            rectangle(x, y - 7, 26, 2, tone), rectangle(x, y + 5, 26, 2, tone);
            rectangle(x, y - 7, 2, 14, tone), rectangle(x + 24, y - 7, 2, 14, tone);
            rectangle(x + 26, y - 3, 3, 6, tone);
            rectangle(x + 4, y - 3, battery_percent * 18 / 100, 6, tone);
        }
        x -= 22;
    }
    x = draw_bar_smooth(xmbird_mark_put, x + 8, y - 9, 0xffffffU, BAR_REGULAR) - 8;
    length = append_number(text, 0U, now.month);
    text[length++] = '/';
    length = append_number(text, length, now.day);
    text[length++] = ' ';
    text[length++] = ' ';
    if (xmb_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, length, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    if (xmb_clock.twelve) {
        text[length++] = ' ';
        text[length++] = now.hour < 12U ? 'A' : 'P';
        text[length++] = 'M';
    }
    text[length] = 0;
    if (bar_clock()) {
        x -= xmb_width(&xmb_small, text);
        (void)xmb_text(&xmb_small, x, y, text, 230U, 220, 0);
    }
}

static void xmb_key_dot(int x, int y, int w, int h, u32 tone) { for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++)
            if (row >= clip_top && row < clip_bottom && row >= 0 && row < XH && column >= 0 && column < XW)
                xmb_back[row * XW + column] = tone; }
static int xmb_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = xmb_note(word, title, sizeof(title));
    int width = xmb_width(&xmb_small, name);
    x -= width;
    (void)xmb_text(&xmb_small, x, 456, name, 170U, width + 4, 0);
    width = xmb_width(&xmb_small, button);
    x -= width + 6;
    (void)xmb_text(&xmb_small, x, 456, bird_key_mark(button), 256U, width + 4, 0);
    bird_key_over(button, x + width / 2, 456, 14, 0xffffffU, xmb_key_dot);
    return x - 16;
}

/* What the buttons do, bottom right, and what is queued, bottom left. */
static void xmb_footer(void) {
    const char *action = selected_action();
    int x = 700;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = xmb_hint(x, "B", menu_word[WORD_KEEP]);
        (void)xmb_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (random_scope() != RANDOM_NONE) x = xmb_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = xmb_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = xmb_hint(x, "A", action);
        u32 root, level;
        xmb_where(&root, &level);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            (void)xmb_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                             selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = xmb_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                   ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title));
        int end = xmb_text(&xmb_small, 24, 456, head, 220U, 120, 0);
        (void)xmb_text(&xmb_small, end + 10, 456, pending_launch_name(&pending_launch), 220U, 220, 0);
    }
}

/* A lit band behind a chosen line. */
static void xmb_band(int x, int y, int width, int height, u32 share) {
    for (int row = y; row < y + height; row++) {
        if (row < clip_top || row >= clip_bottom || row < 0 || row >= XH) continue;
        for (int column = x; column < x + width && column < XW; column++)
            xmb_back[row * XW + column] = xmb_mix(xmb_back[row * XW + column], 0xffffffU, share);
    }
}

static const char *xmb_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return xmb_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return xmb_system(name, out, size);
    return xmb_name(name, out, size);
}

/* "Add to": the options panel at the right, what it is about at the left. */
static void xmb_add(void) {
    char title[96];
    u32 count = add_rows(), first = selection > 7U ? selection - 7U : 0U;
    xmb_band(420, 0, XW - 420, XH, 22U);
    xmb_band(420, 0, 1, XH, 90U);
    xmb_icon(XCAT_X, XSEL_Y - 36, xmb_item_icon(add_item), 64, 256U);
    const char *name = xmb_item_title(add_item, title, sizeof(title));
    int width = xmb_width(&xmb_mid, name);
    if (width > 360) width = 360;
    (void)xmb_text(&xmb_mid, XCAT_X - width / 2, XSEL_Y + 24, name, 230U, 364, 0);
    (void)xmb_text(&xmb_small, 448, 76, "Add to", 180U, 200, 0);
    for (u32 i = first; i < count && i < first + 8U; i++) {
        char label[96];
        int y = 116 + (int)(i - first) * 40;
        u32 alpha = i == selection ? 256U : 160U;
        if (i == selection) xmb_band(432, y - 18, 276, 36, 44U);
        (void)xmb_text(&xmb_mid, 448, y, xmb_item_title(item_on_row(i), label, sizeof(label)),
                       alpha, 224, 0);
        if (add_row_is_member(i)) xmb_icon(690, y, XI_STAR, 18, alpha);
    }
}

/* A game's or a system's emulator and power. */
static void xmb_choices(void) {
    char title[96];
    xmb_band(360, 0, XW - 360, XH, 22U);
    xmb_band(360, 0, 1, XH, 90U);
    xmb_icon(XCAT_X, XSEL_Y - 36, xmb_item_icon(choices.item), 64, 256U);
    const char *name = xmb_item_title(choices.item, title, sizeof(title));
    int width = xmb_width(&xmb_mid, name);
    if (width > 300) width = 300;
    (void)xmb_text(&xmb_mid, XCAT_X - width / 2, XSEL_Y + 24, name, 230U, 304, 0);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = xmb_title(row ? choices_power_text() : choices_core_text(),
                                      words, sizeof(words));
        int y = 176 + (int)row * 96;
        int fixed = !row && !choices.emulators;
        u32 alpha = fixed ? 90U : row == selection ? 256U : 160U;
        (void)xmb_text(&xmb_small, 392, y - 38,
                       xmb_note(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                       180U, 260, 0);
        if (row == selection) xmb_band(376, y - 19, 328, 38, 44U);
        (void)xmb_text(&xmb_mid, 416, y, value, alpha, 260, 0);
        if (!fixed) {
            (void)xmb_text(&xmb_mid, 392, y, "<", alpha, 20, 0);
            (void)xmb_text(&xmb_mid, 684, y, ">", alpha, 20, 0);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)xmb_text(&xmb_small, 376, 336, xmb_note(note, words, sizeof(words)), 200U, 336, 0);
    }
}

/* Search: what was typed, four finds and the keys. */
static void xmb_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    xmb_icon(56, 66, XI_SEARCH, 36, 256U);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = xmb_text(&xmb_big, 92, 66, text, 256U, 500, 0);
        xmb_band(end + 3, 55, 2, 24, 200U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)xmb_text(&xmb_small, 680 - xmb_width(&xmb_small, text), 70, text, 160U, 80, 0);
    } else {
        char hint[48];
        (void)xmb_text(&xmb_mid, 92, 66, xmb_note(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)),
                       150U, 400, 0);
    }
    xmb_band(40, 92, 640, 1, 70U);
    if (length && !search_count) {
        char words[48];
        (void)xmb_text(&xmb_mid, 92, 122,
                       xmb_note(menu_word[WORD_NO_MATCH], words, sizeof(words)), 180U, 400, 0);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 118 + (int)i * 34;
        u32 row = first + i, item = item_on_row(row);
        if (row == selection) xmb_band(40, y - 16, 640, 33, 44U);
        xmb_icon(62, y, XI_GAME, 24, row == selection ? 256U : 150U);
        (void)xmb_text(&xmb_mid, 92, y, xmb_item_title(item, title, sizeof(title)),
                       row == selection ? 256U : 170U, 576, 0);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 278 + (int)search_key_row(key) * 40;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : xmb_note(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                       word, sizeof(word));
        if (lit) xmb_band(x + 3, y - 18, width - 6, 36, 80U);
        (void)xmb_text(wide ? &xmb_small : &xmb_mid,
                       x + (width - xmb_width(wide ? &xmb_small : &xmb_mid, label)) / 2, y, label,
                       lit ? 256U : 190U, width, 0);
    }
}

static void xmb_picture(void) {
    int x, y;
    if (!view_takes_pictures() || !picture_width || picture_item != selected_game()) return;
    x = XW - 20 - (int)picture_width;
    y = 450 - 24 - (int)picture_height;
    if (y < XBELOW_Y - 24) y = XH - 44 - (int)picture_height; /* clear of the buttons */
    if (y >= clip_top || y + (int)picture_height <= clip_bottom)
        art_draw(xmb_back + (u32)y * XW + (u32)x, XW, picture_blocks, picture_width, picture_height);
}

/* How far a movement has come, 0 to 256, quick at first. */
static int xmb_eased(u64 now) {
    u32 t = (u32)(now - xmb_at.started);
    u32 left;
    if (t >= XMOVE_MS) return 256;
    left = 256U - t * 256U / XMOVE_MS;
    return 256 - (int)(left * left * left >> 16);
}

/* Notes what changed since the last frame and starts moving towards it. */
static void xmb_follow(u64 now, u32 root, u32 level, u32 category) {
    u32 place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    int eased = xmb_eased(now);
    int cat_now = xmb_at.cat_from + (xmb_at.cat_to - xmb_at.cat_from) * eased / 256;
    int row_now = xmb_at.row_from + (xmb_at.row_to - xmb_at.row_from) * eased / 256;
    int row_to = (int)selection * 256;
    int cat_to = (int)category * 256;
    int fresh = xmb_at.root == 99999U;
    int moved = 0, slide = 0;
    if (root != xmb_at.root) {
        slide = cat_to >= xmb_at.cat_to ? 40 : -40;
        row_now = row_to;
        moved = 1;
    } else if (level != xmb_at.level || view != xmb_at.view || place != xmb_at.place) {
        slide = level >= xmb_at.level ? 90 : -90;
        row_now = row_to;
        moved = 1;
    } else if (row_to != xmb_at.row_to) {
        /* A far jump, a page or a wrap: come in from one row away. */
        if (row_to - row_now > 512) row_now = row_to - 256;
        if (row_now - row_to > 512) row_now = row_to + 256;
        moved = 1;
    }
    if (fresh) {
        cat_now = cat_to, row_now = row_to, slide = 0, moved = 0;
    }
    if (moved || cat_to != xmb_at.cat_to) {
        xmb_at.cat_from = cat_now;
        xmb_at.row_from = row_now;
        xmb_at.slide_from = slide;
        /* One step already, so the first frame shows the press. */
        xmb_at.started = fresh ? 0U : now - XFRAME_MS;
    } else if (fresh) {
        xmb_at.cat_from = cat_now, xmb_at.row_from = row_now;
    }
    xmb_at.root = root, xmb_at.level = level, xmb_at.view = view, xmb_at.place = place;
    xmb_at.cat_to = cat_to, xmb_at.row_to = row_to, xmb_at.row = selection;
}

/* Composes rows top to end-1 and puts them on the screen. */
static void xmb_compose(int top, int end) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, root, level, count, category = 0U;
    u64 now = boot_ms();
    struct xmb_date date = xmb_now();
    volatile u8 *display = fb;
    int eased, row_q8, shift, cat_q8;
    u32 fade;
    xmb_background(&date);
    xmb_where(&root, &level);
    count = xmb_categories(row, &muted);
    while (category + 1U < count && row[category] != root) category++;
    xmb_follow(now, root, level, category);
    eased = xmb_eased(now);
    cat_q8 = xmb_at.cat_from + (xmb_at.cat_to - xmb_at.cat_from) * eased / 256;
    row_q8 = xmb_at.row_from + (xmb_at.row_to - xmb_at.row_from) * eased / 256;
    shift = xmb_at.slide_from * (256 - eased) / 256;
    fade = xmb_at.slide_from ? 64U + (u32)eased * 3U / 4U : 256U;
    clip_top = top, clip_bottom = end;
    for (int y = top; y < end; y++)
        for (int x = 0; x < XW; x++) xmb_back[y * XW + x] = xmb_colors[y];
    xmb_wave();
    fb = (volatile u8 *)xmb_back;
    if (view == VIEW_SEARCH) {
        xmb_search();
        xmb_footer();
    } else if (view == VIEW_CHOICES) {
        xmb_choices();
        xmb_footer();
    } else if (view == VIEW_ADD) {
        xmb_add();
        xmb_footer();
    } else {
        if (level) {
            xmb_parents(root, shift);
        } else {
            xmb_category_row(cat_q8);
        }
        if (view != VIEW_MENU || menu_page) xmb_column(row_q8, shift, fade);
        xmb_picture();
        xmb_footer();
    }
    xmb_status();
    fb = display;
    clip_top = 0, clip_bottom = XH;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &muted);
    {
        const u64 *from = (const u64 *)(xmb_back + (u32)top * XW);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
        BIRD_PROFILE_RECTANGLE(0, top, XW, end - top);
        for (u32 n = (u32)(end - top) * XW / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    xmb_settle();
    xmb_read_clock();
    if (!xmb_shown) xmb_input_ms = boot_ms();
    xmb_compose(0, XH);
    xmb_shown = 1;
    xmb_next_ms = boot_ms() + XFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the colour and the wave. */
static int look_startup(void) {
    struct xmb_date date;
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    date = xmb_now();
    xmb_background(&date);
    for (int y = 0; y < XH; y++)
        for (int x = 0; x < XW; x++) xmb_back[y * XW + x] = xmb_colors[y];
    xmb_wave();
    for (u32 i = 0U; i < XW * XH; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(xmb_back + i);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) { xmb_input_ms = boot_ms(); }

/* The wave runs while someone is here: not dimmed, not behind a screensaver,
 * and not while the card is still being opened. */
static int xmb_waving(u64 now) {
    return xmb_shown && look_may_animate() && !menu_dim_level && !saver &&
           now - xmb_input_ms < XMB_WAVE_MS;
}

static int xmb_moving(void) {
    return xmb_shown && !saver && !menu_dim_level && xmb_at.started &&
           boot_ms() < xmb_at.started + XMOVE_MS + XFRAME_MS;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!xmb_moving() && !xmb_waving(now)) {
        xmb_wave_last_ms = 0U;
        return timeout_ms;
    }
    wait = xmb_next_ms > now ? xmb_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    int moving, waving;
    /* The hold ended: read the clock, and redraw if one was set. */
    if (look_hold_over(now)) {
        xmb_read_clock();
        if (xmb_shown && !saver && !menu_dim_level &&
            (xmb_clock.zone[0] || xmb_clock.twelve))
            xmb_compose(0, XH);
    }
    moving = xmb_moving();
    waving = xmb_waving(now);
    if ((!moving && !waving) || now < xmb_next_ms) return;
    if (waving && xmb_wave_last_ms)
        xmb_wave_ms += (u32)(now - xmb_wave_last_ms < 100U ? now - xmb_wave_last_ms : 100U);
    xmb_wave_last_ms = waving ? now : 0U;
    xmb_next_ms = now + (moving ? XFRAME_MS : XMB_WAVE_FRAME_MS);
    if (moving) xmb_compose(0, XH);
    else xmb_compose(XWAVE_TOP, XWAVE_END);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void xmb_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) xmb_back[row * 720 + column] = tone;
}

static void xmb_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        xmb_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A dark sheet with a slow wave across it; the chosen line carries a soft band and a bright edge. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 6;
    clip_top = 0, clip_bottom = XH;
    xmb_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x7f8cc0U);
    xmb_slab(x0, top, x1, bottom, r, 0x141a38U);
    for (int x = x0; x < x1; x++) {
        int at = (x - x0) % 200, up = at < 100 ? at : 200 - at;
        xmb_qfill(x, bottom - 70 + up * up / 260, 1, 2, 0x3b4a86U);
        xmb_qfill(x, bottom - 56 - up / 5, 1, 1, 0x56669fU);
    }
    (void)((void)(0), xmb_text(&xmb_big, x0 + 26, top + 30, v->title, 256U, 220, 0));
    if (v->battery[0])
        (void)((void)(0), xmb_text(&xmb_small, x1 - 26 - xmb_width(&xmb_small, v->battery), top + 30, v->battery, 256U, 90, 0));
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0 : 0;
        if (lit) {
            xmb_qfill(x0 + 14, mid - 21, x1 - x0 - 28, 42, 0x354480U);
            xmb_qfill(x0 + 14, mid - 21, 4, 42, 0xffffffU);
        }
        if (row == v->light) {
            (void)((void)(tone), xmb_text(&xmb_mid, end - 10, mid, ">", 256U, 20, 0)), end -= 22;
            end -= xmb_width(&xmb_mid, v->value);
            (void)((void)(tone), xmb_text(&xmb_mid, end, mid, v->value, 256U, 90, 0));
            (void)((void)(tone), xmb_text(&xmb_mid, end - 20, mid, "<", 256U, 20, 0)), end -= 34;
        }
        (void)((void)(tone), xmb_text(&xmb_mid, x0 + 44, mid, v->label[row], 256U, end - x0 - 44, 0));
    }
    int x = x0 + 30, y = bottom - 24;
    x = ((void)(0), xmb_text(&xmb_small, x, y, "A ", 256U, 40, 0)) + 8;
    x = ((void)(0), xmb_text(&xmb_small, x, y, v->open, 256U, 130, 0)) + 24;
    x = ((void)(0), xmb_text(&xmb_small, x, y, "B ", 256U, 40, 0)) + 8;
    (void)((void)(0), xmb_text(&xmb_small, x, y, v->back, 256U, 130, 0));
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(xmb_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
/* This month's colour and the wave, standing still. */
static void look_goodbye(void) {
    struct xmb_date date = xmb_now();
    volatile u8 *display = fb;
    xmb_background(&date);
    clip_top = 0, clip_bottom = XH;
    for (int y = 0; y < XH; y++)
        for (int x = 0; x < XW; x++) xmb_back[y * XW + x] = xmb_colors[y];
    xmb_wave();
    fb = (volatile u8 *)xmb_back;
    char room[48];
    const char *word = xmb_case(goodbye_word, room, sizeof(room), 1);
    (void)xmb_text(&xmb_big, (XW - xmb_width(&xmb_big, word)) / 2, 200, word, 256U, XW, 0);
    fb = display;
    for (u32 y = 0U; y < XH; y++) {
        volatile u32 *to = (volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE);
        for (u32 x = 0U; x < XW; x++) to[x] = xmb_back[y * XW + x];
    }
}
#endif
