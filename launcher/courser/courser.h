/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Courser: the menu as a subway map (apps/courser/README.md). Each of Home's
 * roots is a line with its own colour, number and stripe. Home is the map of
 * all of them. On a line, its rows are stops on a track: the marker rides from
 * stop to stop, a folder is an interchange where the track branches, and Left
 * and Right change to the next line. The map, the lines and the pictures are
 * our own; no city's map, sign or letters are copied.
 *
 * Speed is what the drawing is for. The screen is built in one of two pages in
 * memory, a band (a stop, a panel) at a time. A band that has not changed is
 * copied from the other page, not drawn, and only changed bands reach the
 * screen, so a step down a list of any length draws two stops. While something
 * glides a frame only copies. At rest nothing wakes.
 *
 * The menu itself is the launcher's. Built only as a look (-DBIRD_LOOK,
 * ../bird-look.h); part of bird-launcher.c. The letters are Overpass
 * (assets.generated.h), the time zones are xmbird's generated table, and the
 * clock and text helpers are tern's. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h"

#define CW 720
#define CH 480
#define CTOP 44                 /* the station sign */
#define CBODY 396               /* the map, or the track and its panel */
#define CFOOT (CTOP + CBODY)    /* the hints */
#define CROWS 9
#define CROW 44
#define CLIST 416               /* the track and its names */
#define CPANEL (CW - CLIST)
#define CLOC 112                /* the small map at the top of the panel */
#define CBANDS (CROWS + 2)      /* stops, small map, panel; on Home one band */
#define CTRAIN 30               /* the marker's square */
#define CFRAME_MS 16U
#ifndef COURSER_GLIDE_MS
#define COURSER_GLIDE_MS 170U   /* 0: every press cuts */
#endif
#define CR_VSYNC 0x40044620UL

#define CPAPER 0xf3f0e8U
#define CINK 0x14161bU
#define CSOFT 0x5b606bU
#define CRULE 0xd8d3c6U
#define CWHITE 0xffffffU
#define CSIGN 0x14161bU
#define CSIGNSOFT 0xb4b9c4U

enum { GLIDE_NONE, GLIDE_X, GLIDE_Y, GLIDE_SCROLL, GLIDE_TRAIN, GLIDE_RIDE };

static u32 cr_page[2][CW * CBODY] __attribute__((aligned(16)));
static u32 cr_bar[CW * CTOP] __attribute__((aligned(16)));
static u32 cr_foot[CW * (CH - CFOOT)] __attribute__((aligned(16)));
#define CLINE 48
static u32 cr_line_of_text[CW * CLINE];

struct cr_band { u64 key; u16 x, y, w, h; u8 used; };
static struct cr_band cr_band[2][CBANDS];
/* The map with no line picked out: Home's presses start from it. */
static u32 cr_base[CW * CBODY] __attribute__((aligned(16)));
static u64 cr_base_key;

/* What is on the screen. */
static struct {
    int page;                   /* cr_page that was composed last */
    int whole;                  /* the screen holds our last frame */
    u32 where;                  /* view, page, list and root together */
    int home;                   /* it was the map */
    u32 root, level, view, top, selection, count;
    int train_x, train_y;       /* where the marker belongs, y 0: nowhere */
    int drawn_x, drawn_y;       /* where the screen has it */
    u64 bar, foot;
    /* The glide under way, started 0: none. */
    u64 started;
    u32 kind, ms;
    int way;                    /* +1: the new picture comes from right or below */
    int from_x, from_y;         /* the marker's start */
} cr_at;

static u16 cr_stop[MENU_NODES_ALL];    /* the row last lit on a page or list */
static int cr_way;                      /* the way the last line change went */
static int cr_shown;
static u64 cr_next_ms;
static u32 cr_unique;

/* ---- where the helpers draw ---- */

static u32 *cr_to;
static int cr_stride, cr_w, cr_h;

static void cr_into(u32 *to, int stride, int w, int h) {
    cr_to = to, cr_stride = stride, cr_w = w, cr_h = h;
}

static inline u32 cr_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void cr_fill(int x0, int y0, int x1, int y1, u32 tone) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > cr_w) x1 = cr_w;
    if (y1 > cr_h) y1 = cr_h;
    for (int y = y0; y < y1; y++) {
        u32 *out = cr_to + y * cr_stride;
        for (int x = x0; x < x1; x++) out[x] = tone;
    }
}

static inline void cr_dot(int x, int y, u32 tone, u32 share) {
    if (x < 0 || y < 0 || x >= cr_w || y >= cr_h) return;
    u32 *out = cr_to + y * cr_stride + x;
    *out = share >= 256U ? tone : cr_mix(*out, tone, share);
}

/* A whole number's square root, rounded down. */
static u32 cr_root_of(u32 n) {
#if defined(__clang__)
    if (n <= 0xffffffU) {
        u32 q = (u32)__builtin_elementwise_sqrt((float)n);
        if (q * q > n) q--;
        if ((q + 1U) * (q + 1U) <= n) q++;
        return q;
    }
#endif
    u32 r = 0U, bit = 1U << 30;
    while (bit > n) bit >>= 2;
    while (bit) {
        if (n >= r + bit) n -= r + bit, r = (r >> 1) + bit;
        else r >>= 1;
        bit >>= 2;
    }
    return r;
}

/* A smooth disc; with `inner` > 0, a ring. Radii in quarters of a pixel. */
static void cr_disc(int cx, int cy, int radius4, int inner4, u32 tone) {
    int r = radius4 / 4 + 2;
    int outer = (radius4 * 4 + 8) * (radius4 * 4 + 8);
    int solid = radius4 > 2 ? (radius4 * 4 - 8) * (radius4 * 4 - 8) : -1;
    int hole = inner4 > 0 ? (inner4 * 4 + 8) * (inner4 * 4 + 8) : 0;
    for (int y = -r; y <= r; y++)
        for (int x = -r; x <= r; x++) {
            /* The distance from the middle, in 1/16 of a pixel. */
            int square = (x * x + y * y) << 8;
            if (square >= outer) continue;
            if (square <= solid && square >= hole) {
                cr_dot(cx + x, cy + y, tone, 256U);
                continue;
            }
            int d = (int)cr_root_of((u32)square);
            int cover = radius4 * 4 + 8 - d;
            if (inner4 > 0) {
                int in = d - inner4 * 4 + 8;
                if (in < cover) cover = in;
            }
            if (cover <= 0) continue;
            cr_dot(cx + x, cy + y, tone, cover >= 16 ? 256U : (u32)cover * 16U);
        }
}

/* A box with round corners. */
static void cr_box(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int d = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0;
        int in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        cr_fill(x0 + in, y, x1 - in, y + 1, tone);
    }
}

/* ---- letters ---- */

struct cr_font {
    const struct cr_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct cr_font cr_big = {cr_big_glyphs, cr_big_bits, CR_BIG_ASCENT, 3};
static const struct cr_font cr_mid = {cr_mid_glyphs, cr_mid_bits, CR_MID_ASCENT, 2};
static const struct cr_font cr_small = {cr_small_glyphs, cr_small_bits, CR_SMALL_ASCENT, 2};
static const struct cr_font cr_badge_font = {cr_badge_glyphs, cr_badge_bits, CR_BADGE_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int cr_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 cr_utf8(const char **text) {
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

static const struct cr_glyph *cr_next_glyph(const struct cr_font *font, const char **text) {
    u32 code = cr_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int cr_width(const struct cr_font *font, const char *text) {
    int width = 0;
    if (cr_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += cr_next_glyph(font, &text)->advance;
    return width;
}

/* While a wrapped note is being drawn, keep the previous line's possible
 * bottom and any extra spacing. Other words keep their original positions. */
static int cr_note_bottom, cr_note_shift;

/* One line of letters, its middle at y, no wider than limit. Returns its end. */
static int cr_text(const struct cr_font *font, int x, int y, const char *text, u32 tone,
                   int limit) {
    int top = y - font->ascent * 64 / 100;
    int end = x + limit, pen = x, cut;
    if (limit <= 0) return x;
    if (cr_coded(text)) {
        /* Another language than English: the menu's own letters. They draw on
         * a screen 720 wide, so onto one set aside, and from there over. */
        u32 fits = (u32)(limit / (6 * font->old_scale));
        int width = cr_width(font, text), height = 14 * font->old_scale;
        volatile u8 *display = fb;
        int cut = width > (int)fits * 6 * font->old_scale;
        if (cut) width = (int)fits * 6 * font->old_scale;
        if (width > CW) width = CW;
        /* Only the part of the scratch picture read below needs clearing. */
        for (int row = 0; row < height; row++)
            for (int column = 0; column < width; column++)
                cr_line_of_text[row * CW + column] = 0U;
        fb = (volatile u8 *)cr_line_of_text;
        if (cut && fits >= 3U) {
            u32 prefix = fits - 3U;
            if (prefix && (u8)text[prefix - 1U] > menu_glyphs[0] &&
                (u8)text[prefix - 1U] < 0x20U) prefix--;
            draw_text_limited(0, 3 * font->old_scale, text, font->old_scale, 1U, prefix);
            draw_text((int)prefix * 6 * font->old_scale, 3 * font->old_scale,
                      "...", font->old_scale, 1U);
        } else draw_text_limited(0, 3 * font->old_scale, text, font->old_scale, 1U, fits);
        fb = display;
        if (cr_note_bottom > y - 13 * font->old_scale / 2) {
            /* A 24-pixel wide glyph can meet its preceding line at 20-pixel
             * spacing. Keep the spacing unless actual solid ink intersects. */
            int start = y - 13 * font->old_scale / 2;
            int extra = 0;
            for (; extra < 4; extra += 2) {
                int overlap = 0;
                for (int row = 0; row < height && start + row + extra < cr_note_bottom; row++) {
                    int at = start + row + extra;
                    if (at < 0 || at >= cr_h) continue;
                    for (int column = 0; column < width; column++)
                        if (cr_line_of_text[row * CW + column] &&
                            cr_to[at * cr_stride + x + column] == tone) {
                            overlap = 1;
                            break;
                        }
                    if (overlap) break;
                }
                if (!overlap) break;
            }
            y += extra;
            cr_note_shift += extra;
        }
        for (int row = 0; row < height; row++)
            for (int column = 0; column < width; column++)
                if (cr_line_of_text[row * CW + column])
                    cr_dot(x + column, y - 13 * font->old_scale / 2 + row, tone, 256U);
        return x + width;
    }
    text = look_said(text);
    cut = cr_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct cr_glyph *g = cr_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        for (int row = 0; row < g->height; row++)
            for (int column = 0; column < g->width; column++) {
                u32 a = font->bits[g->at + (u32)(row * g->width + column)];
                if (a) cr_dot(pen + g->left + column, top + g->top + row, tone, a + (a >> 7));
            }
        pen += g->advance;
    }
    if (cut) pen = cr_text(font, pen, y, "...", tone, limit);
    return pen;
}

static void cr_text_middle(const struct cr_font *font, int cx, int y, const char *text,
                           u32 tone, int limit) {
    int width = cr_width(font, text);
    if (width > limit) width = limit;
    (void)cr_text(font, cx - width / 2, y, text, tone, limit);
}

/* A long name over up to `lines` lines, broken at spaces. Returns the lines. */
static int cr_wrapped(const struct cr_font *font, int x, int y, const char *text, u32 tone,
                      int limit, int lines, int gap) {
    int used = 0;
    int note = font == &cr_small && gap == 20 && tone == CSOFT;
    if (note) cr_note_bottom = cr_note_shift = 0;
    while (*text && used < lines) {
        char part[96];
        u32 length = 0U, fit = 0U;
        while (text[length] && length + 1U < sizeof(part)) {
            part[length] = text[length], length++;
            part[length] = 0;
            if (cr_width(font, part) > limit) break;
            if (text[length] == ' ' || !text[length]) fit = length;
        }
        if (!fit || used == lines - 1) fit = (u32)string_length(text);
        if (fit >= sizeof(part)) fit = sizeof(part) - 1U;
        for (u32 i = 0U; i < fit; i++) part[i] = text[i];
        part[fit] = 0;
        (void)cr_text(font, x, y + used * gap + cr_note_shift, part, tone, limit);
        if (note) cr_note_bottom = y + used * gap + cr_note_shift + 15;
        used++;
        text += fit;
        while (*text == ' ') text++;
    }
    if (note) cr_note_bottom = cr_note_shift = 0;
    return used;
}

/* ---- words ---- */

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *cr_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (cr_coded(label)) return label;
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        /* A translation writes its accented capitals as a to y
         * (generate-launcher-menu.py, ACCENTED). The letters here have them. */
        if (c >= 'a' && c <= 'y') {
            static const u8 accented[] = {0xc1, 0xc0, 0xc2, 0xc3, 0xc9, 0xca, 0xcd, 0xd3, 0xd4,
                                          0xd5, 0xda, 0xd1, 0xc7, 0xc8, 0xcc, 0xd2, 0xd9, 0xc4,
                                          0xd6, 0xdc, 0xcb, 0xce, 0xcf, 0xdb};
            if (c - 'a' < (int)sizeof(accented)) {
                out[length++] = (char)0xc3;
                out[length++] = (char)((accented[c - 'a'] + (first ? 0 : 0x20)) - 0x40);
                first = 0;
                continue;
            }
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

static const char *cr_title(const char *label, char *out, u32 size) {
    return cr_case(label, out, size, 0);
}

static const char *cr_note(const char *label, char *out, u32 size) {
    return cr_case(label, out, size, 1);
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *cr_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (cr_coded(name)) return name;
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
static const char *cr_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') {
            const char *title = cr_name(name, out, size);
            if (title == out && string_starts_with(out, "Nes ")) out[1] = 'E', out[2] = 'S';
            return title;
        }
    return name;
}

static const char *cr_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return cr_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return cr_system(name, out, size);
    return cr_name(name, out, size);
}

/* ---- the time (tern's, from xmbird's) ---- */

static struct {
    char zone[64];
    u8 known, twelve;
} cr_clock;

struct cr_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct cr_date cr_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct cr_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long cr_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long cr_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = cr_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? cr_days((long)year + 1, 1, 1) : cr_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long cr_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = cr_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = cr_date_of(local).year;
    start = cr_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = cr_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void cr_read_clock(void) {
    char text[1024];
    long count;
    if (cr_clock.known || !storage_ready) return;
    cr_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(cr_clock.zone) && line[5 + n] > ' ') {
                cr_clock.zone[n] = line[5 + n];
                n++;
            }
            cr_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) cr_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct cr_date cr_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return cr_date_of((long)now.sec + cr_offset((long)now.sec));
}

/* ---- the lines ---- */

/* A line is told apart three ways: its colour, the number or letter on its
 * badge, and the stripe inside its track. */
enum { STRIPE_SOLID, STRIPE_CORE, STRIPE_DASH, STRIPE_DOTS, STRIPE_TWIN, STRIPE_TIES,
       STRIPE_DARK, STRIPE_BLOCKS, STRIPE_HOLLOW, STRIPE_BEADS, STRIPE_SLANT };

struct cr_line { u8 node, stripe; char code; u32 hue; };

static const struct cr_line cr_lines[] = {
    {MENU_NODE_PLAY, STRIPE_SOLID, '1', 0x0067b1U},
    {MENU_NODE_LISTEN, STRIPE_CORE, '2', 0xc8500aU},
    {MENU_NODE_READ, STRIPE_DASH, '3', 0x7a5410U},
    {MENU_NODE_WATCH, STRIPE_DOTS, '4', 0x1d86c9U},
    {MENU_NODE_CREATE, STRIPE_TWIN, '5', 0xc04e8cU},
    {MENU_NODE_TOOLS, STRIPE_TIES, '6', 0x007e5cU},
    {MENU_NODE_RECENT, STRIPE_DARK, '7', 0xe09c00U},
    {MENU_NODE_MANAGE, STRIPE_BLOCKS, '8', 0x6b4a9cU},
    {MENU_NODE_QUIT, STRIPE_HOLLOW, '9', 0x4a505aU},
    {MENU_NODE_FAVORITES, STRIPE_BEADS, 'F', 0xb3122fU},
    {MENU_NODE_COLLECTIONS, STRIPE_SLANT, 'C', 0x17737fU},
};
#define CR_LINES (sizeof(cr_lines) / sizeof(cr_lines[0]))

/* A console or a game on Home (docs/MENU.md, Home style) is a line of its
 * own: the console's colour and stripe, and a letter on a pointed badge. */
static const u32 cr_tile_hues[] = {0x0067b1U, 0xb3122fU, 0x007e5cU, 0x6b4a9cU, 0xc8500aU,
                                   0x17737fU, 0xc04e8cU, 0x7a5410U, 0x3e55a8U, 0x4a505aU};
static struct cr_line cr_tile_lines[HOME_MAX];
static u64 cr_tile_key[HOME_MAX];
static u32 cr_tile_what[HOME_MAX]; /* the tile's item */

/* What a tile holds, looked up once for each address. */
static u32 cr_tile_item(u32 node) {
    u32 tile = node - HOME_TILE_FIRST;
    const char *address = menu_node[node].app;
    u64 key = 1469598103934665603UL ^ catalog.entry_count ^ (u64)catalog.system_count << 32;
    for (const char *at = address; *at; at++) key = (key ^ (u8)*at) * 1099511628211UL;
    key |= 1U;
    if (cr_tile_key[tile] != key) {
        cr_tile_what[tile] = find_item(address, (u32)string_length(address));
        cr_tile_key[tile] = key;
    }
    return cr_tile_what[tile];
}

/* The console a tile is of, or the number of consoles: none. */
static u32 cr_tile_system(u32 node) {
    u32 item = cr_tile_item(node);
    if (item < ITEM_MEDIA && item < catalog.entry_count) return catalog_entry_system(item);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY && (item & ITEM_INDEX) < catalog.system_count)
        return item & ITEM_INDEX;
    return catalog.system_count;
}

static const struct cr_line *cr_line(u32 node) {
    if (node >= HOME_TILE_FIRST && node < HOME_TILE_FIRST + HOME_MAX) {
        u32 system = cr_tile_system(node);
        struct cr_line *line = &cr_tile_lines[node - HOME_TILE_FIRST];
        if (system >= catalog.system_count) return &cr_lines[0];
        line->node = (u8)node;
        line->code = "ABDEGHJKLMNPRSTUVWXY"[system % 20U];
        line->stripe = (u8)(system % (STRIPE_SLANT + 1U));
        line->hue = cr_tile_hues[system % (sizeof(cr_tile_hues) / sizeof(cr_tile_hues[0]))];
        return line;
    }
    for (u32 i = 0U; i < CR_LINES; i++)
        if (cr_lines[i].node == node) return &cr_lines[i];
    return &cr_lines[0];
}

/* The colour of a track `wide` pixels across, `across` from one edge and
 * `along` it. */
static u32 cr_stripe(u32 stripe, u32 hue, u32 light, int along, int across, int wide) {
    int middle = across * 3 >= wide && across * 3 < wide * 2;
    switch (stripe) {
    case STRIPE_CORE: return middle ? light : hue;
    case STRIPE_DASH: return middle && (along & 15) < 9 ? light : hue;
    case STRIPE_DOTS: return middle && (along & 7) < 4 ? light : hue;
    case STRIPE_TWIN: return across * 5 >= wide * 2 && across * 5 < wide * 3 ? light : hue;
    case STRIPE_TIES: return across >= 2 && across < wide - 2 && (along & 7) < 3 ? light : hue;
    case STRIPE_DARK: return middle ? cr_mix(hue, CINK, 210U) : hue;
    case STRIPE_BLOCKS: return ((along & 15) < 8) == (across * 2 < wide) ? light : hue;
    case STRIPE_HOLLOW: return across * 7 >= wide * 2 && across * 7 < wide * 5 ? light : hue;
    case STRIPE_BEADS: return middle && (along & 15) >= 4 && (along & 15) < 12 ? light : hue;
    case STRIPE_SLANT: return ((along + across) & 11) < 4 ? light : hue;
    default: return hue;
    }
}

/* A line's badge: a disc with its number. Lines 2, 4, 6 and 8 are square and
 * F and C are diamonds, so the shape tells them too. */
static void cr_badge(int cx, int cy, u32 node, int r) {
    const struct cr_line *line = cr_line(node);
    char code[2] = {line->code, 0};
    if (line->code > '9') {
        for (int y = -r - 1; y <= r + 1; y++) {
            int w = r + 1 - (y < 0 ? -y : y);
            cr_fill(cx - w - 1, cy + y, cx + w + 1, cy + y + 1, line->hue);
        }
    } else if ((line->code - '0') & 1) {
        cr_disc(cx, cy, r * 4, 0, line->hue);
    } else {
        cr_box(cx - r + 1, cy - r + 1, cx + r, cy + r, 4, line->hue);
    }
    cr_text_middle(&cr_badge_font, cx, cy, code, line->code == '7' ? CINK : CWHITE, 2 * r);
}

/* ---- what a picture was made of, and copying one ---- */

static u64 cr_hash(u64 key, const void *data, u32 size) {
    const u8 *at = data;
    while (size--) key = (key ^ *at++) * 1099511628211UL;
    return key;
}
static u64 cr_hash_text(u64 key, const char *text) {
    return text ? cr_hash(key, text, (u32)string_length(text) + 1U) : cr_hash(key, "", 1U);
}
#define CR_SEED 1469598103934665603UL

static void cr_copy_rect(u32 *to, const u32 *from, int w, int h) {
    for (int row = 0; row < h; row++) {
        u64 *out = (u64 *)(to + row * CW);
        const u64 *in = (const u64 *)(from + row * CW);
        for (int c = 0; c < w / 2; c++) out[c] = in[c];
    }
}

/* ---- the map ---- */

/* The network: a path for each of the nine places a root can have on Home, three
 * to a row, its station first. Coordinates in the body, 720 by 396. */
#define CR_PATH 7
struct cr_path { u8 points; short at[CR_PATH][2]; };
static const struct cr_path cr_paths[MENU_TILES] = {
    {6, {{118, 62}, {222, 62}, {290, 130}, {290, 236}, {340, 286}, {720, 286}}},
    {6, {{360, 62}, {360, 118}, {290, 188}, {86, 188}, {30, 244}, {30, 396}}},
    {6, {{602, 62}, {508, 62}, {436, 134}, {232, 134}, {190, 92}, {190, 0}}},
    {5, {{118, 198}, {196, 198}, {260, 262}, {462, 262}, {596, 396}}},
    {5, {{360, 198}, {436, 198}, {502, 132}, {668, 132}, {720, 80}}},
    {5, {{602, 198}, {602, 248}, {520, 330}, {232, 330}, {166, 396}}},
    {6, {{118, 334}, {118, 290}, {222, 186}, {222, 40}, {262, 0}, {262, 0}}},
    {5, {{360, 334}, {256, 334}, {172, 250}, {172, 232}, {0, 232}}},
    {5, {{602, 334}, {656, 334}, {690, 300}, {690, 40}, {650, 0}}},
};

/* Clip a monotone row of integer samples to [low, high). */
static void cr_range(int value, int delta, int low, int high, int *first, int *last) {
    if (*first >= *last) return;
    int a = value + delta * *first, b = value + delta * (*last - 1);
    if (a >= low && a < high && b >= low && b < high) return;
    if (!delta) { *last = *first; return; }
    if (delta > 0) {
        if (b < low || a >= high) { *last = *first; return; }
        if (a < low) *first += (low - a + delta - 1) / delta;
        if (b >= high) *last -= (b - high) / delta + 1;
    } else {
        int step = -delta;
        if (b >= high || a < low) { *last = *first; return; }
        if (a >= high) *first += (a - high) / step + 1;
        if (b < low) *last -= (low - b + step - 1) / step;
    }
}

/* One straight piece of track, level, upright or at 45 degrees. */
static void cr_segment(int x0, int y0, int x1, int y1, int wide, u32 hue,
                       const u32 (*pattern)[16], int *run) {
    int dx = x1 - x0, dy = y1 - y0;
    int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    int ux = dx > 0 ? 1 : dx < 0 ? -1 : 0, uy = dy > 0 ? 1 : dy < 0 ? -1 : 0;
    int scale = ux && uy ? 181 : 256;         /* 1/256: one over the direction's length */
    int length = (ax > ay ? ax : ay) * (ux && uy ? 362 : 256); /* in 1/256 */
    int half = wide * 128;
    /* How far from the middle a pixel can be, across a row or a column. */
    int reach = ux && uy ? wide * 3 / 4 + 2 : wide / 2 + 1;
    int lx = (x0 < x1 ? x0 : x1) - (uy ? reach : 1), hx = (x0 < x1 ? x1 : x0) + (uy ? reach : 1);
    int ly = (y0 < y1 ? y0 : y1) - (ux ? reach : 1), hy = (y0 < y1 ? y1 : y0) + (ux ? reach : 1);
    if (!length) return;
    if (ly < 0) ly = 0;
    if (hy >= cr_h) hy = cr_h - 1;
    for (int y = ly; y <= hy; y++) {
        int from = lx, to = hx;
        if (ux && uy) { /* at 45 degrees a row holds only a short run */
            int middle = x0 + (y - y0) * ux * uy;
            if (middle - reach > from) from = middle - reach;
            if (middle + reach < to) to = middle + reach;
        }
        if (from < 0) from = 0;
        if (to >= cr_w) to = cr_w - 1;
        int px = from - x0, py = y - y0;
        int along = (px * ux + py * uy) * scale;
        int across = (py * ux - px * uy) * scale;
        int step_a = ux * scale, step_c = -uy * scale;
        int first = 0, last = to - from + 1;
        cr_range(along, step_a, -128, length + 129, &first, &last);
        cr_range(across, step_c, -half - 127, half + 128, &first, &last);
        if (first >= last) continue;
        along += step_a * first; across += step_c * first;
        to = from + last - 1; from += first;
        u32 *out = cr_to + y * cr_stride;
        if (!step_c) {
            int off = across < 0 ? -across : across;
            int cover = half + 128 - off;
            if (cover >= 256) {
                if (!pattern) {
                    for (int x = from; x <= to; x++) out[x] = hue;
                } else {
                    int c = (across + half) >> 8;
                    const u32 *row = pattern[c < 0 ? 0 : c];
                    for (int x = from; x <= to; x++, along += step_a) {
                        int a = *run + (along >> 8);
                        out[x] = row[(a < 0 ? 0 : a) & 15];
                    }
                }
                continue;
            }
        }
        for (int x = from; x <= to; x++, along += step_a, across += step_c) {
            int off = across < 0 ? -across : across;
            int cover = half + 128 - off;
            u32 tone = hue;
            if (pattern) {
                int a = *run + (along >> 8), c = (across + half) >> 8;
                tone = pattern[c < 0 ? 0 : c][(a < 0 ? 0 : a) & 15];
            }
            out[x] = cover >= 256 ? tone : cr_mix(out[x], tone, (u32)cover);
        }
    }
    *run += length >> 8;
}

static void cr_track(u32 slot, int wide, u32 stripe, u32 hue, u32 light) {
    const struct cr_path *path = &cr_paths[slot];
    int run = 0;
    /* Each stripe repeats in at most sixteen pixels along the track.
     * Build the small table for its actual width once, not per segment. */
    u32 pattern[wide + 1][16];
    const u32 (*colours)[16] = 0;
    if (stripe != STRIPE_SOLID) {
        for (int c = 0; c <= wide; c++)
            for (int a = 0; a < 16; a++)
                pattern[c][a] = cr_stripe(stripe, hue, light, a, c, wide);
        colours = pattern;
    }
    for (u32 i = 0U; i + 1U < path->points; i++) {
        /* The corner first, so the two pieces meet round. */
        if (i)
            cr_disc(path->at[i][0], path->at[i][1], wide * 2, 0, hue);
        cr_segment(path->at[i][0], path->at[i][1], path->at[i + 1U][0], path->at[i + 1U][1], wide,
                   hue, colours, &run);
    }
}

/* Where each root of Home stands on the map: its home tile's place, or for one
 * that has no tile (a locked menu) the first place still free. */
static void cr_places(const u8 *row, u32 count, u8 *slot) {
    u32 taken = 0U;
    for (u32 i = 0U; i < count; i++) {
        slot[i] = MENU_TILES;
        for (u32 tile = 0U; tile < MENU_TILES; tile++)
            if (home_tile[tile] == row[i]) slot[i] = (u8)tile, taken |= 1U << tile;
    }
    for (u32 i = 0U; i < count; i++) {
        for (u32 tile = 0U; slot[i] == MENU_TILES && tile < MENU_TILES; tile++)
            if (!(taken >> tile & 1U)) slot[i] = (u8)tile, taken |= 1U << tile;
        if (slot[i] == MENU_TILES) slot[i] = 0;
    }
}

/* One line of the map: the picked one wide and in full colour. A white casing
 * keeps two tracks apart where they cross. */
static void cr_map_line(u32 node, u32 slot, int on, int off) {
    const struct cr_line *line = cr_line(node);
    u32 hue = off ? CRULE : on ? line->hue : cr_mix(line->hue, CPAPER, 120U);
    cr_track(slot, on ? 18 : 12, STRIPE_SOLID, CPAPER, CPAPER);
    cr_track(slot, on ? 14 : 8, line->stripe, hue, CPAPER);
}

/* A line's station and its name. */
static void cr_map_name(u32 node, u32 slot, int on, int off) {
    const struct cr_path *path = &cr_paths[slot];
    int x = path->at[0][0], y = path->at[0][1];
    char words[32];
    const char *name = cr_title(menu_node[node].label, words, sizeof(words));
    u32 item = node >= HOME_TILE_FIRST ? cr_tile_item(node) : ITEM_NONE;
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY && (item & ITEM_INDEX) < catalog.system_count)
        name = cr_system(catalog_system_name(item & ITEM_INDEX), words, sizeof(words));
    /* A long name in the smaller letters rather than cut short. */
    const struct cr_font *font = on && cr_width(&cr_big, name) <= 160 ? &cr_big : &cr_mid;
    int width = cr_width(font, name), high = on ? 40 : 30;
    int whole = width + 40, left, top = y + 18;
    if (whole > 200) whole = 200;
    left = x - whole / 2;
    if (left < 4) left = 4;
    if (on) look_chosen(CTOP + y - 30, CTOP + top + high + 2);
    cr_disc(x, y, on ? 60 : 44, 0, off ? CSOFT : CINK);
    cr_disc(x, y, on ? 42 : 30, 0, CWHITE);
    cr_box(left - 4, top - 2, left + whole + 8, top + high + 2, 9, CPAPER);
    cr_box(left - 2, top, left + whole + 6, top + high, 7, on ? CSIGN : CWHITE);
    cr_badge(left + 14, top + high / 2, node, on ? 13 : 11);
    (void)cr_text(font, left + 32, top + high / 2, name, on ? CWHITE : off ? CSOFT : CINK,
                  whole - 32);
}

/* A tile's place in the list says nothing of what it holds. */
static u64 cr_hash_home(u64 key, const u8 *row, u32 count) {
    for (u32 i = 0U; i < count; i++)
        if (row[i] >= HOME_TILE_FIRST) {
            const struct cr_line *line = cr_line(row[i]);
            key = cr_hash(key, &line->hue, sizeof(line->hue));
            key = cr_hash(key, &line->stripe, sizeof(line->stripe));
            key = cr_hash_text(key, menu_node[row[i]].label);
        }
    return key;
}

/* The whole network on the body, the line of `row[lit]` in full colour. Every
 * line washed out is drawn once; a press copies that and draws one line and
 * the names over it. */
static void cr_draw_map(const u8 *row, u32 count, u32 muted, u32 lit) {
    u8 slot[MENU_ROWS_MAX];
    u32 *body = cr_to;
    u64 key = cr_hash(cr_hash(CR_SEED, row, count), &muted, sizeof(muted));
    cr_places(row, count, slot);
    key = cr_hash_home(cr_hash(key, slot, count), row, count) | 1U;
    if (key != cr_base_key) {
        cr_into(cr_base, CW, CW, CBODY);
        cr_fill(0, 0, CW, CBODY, CPAPER);
        for (u32 i = 0U; i < count; i++) cr_map_line(row[i], slot[i], 0, muted >> i & 1U);
        cr_base_key = key;
    }
    cr_copy_rect(body, cr_base, CW, CBODY);
    cr_into(body, CW, CW, CBODY);
    if (lit < count) cr_map_line(row[lit], slot[lit], 1, muted >> lit & 1U);
    for (u32 i = 0U; i < count; i++)
        if (i != lit) cr_map_name(row[i], slot[i], 0, muted >> i & 1U);
    if (lit < count) cr_map_name(row[lit], slot[lit], 1, muted >> lit & 1U);
}

/* The network drawn small, for the corner of a line's page. */
static void cr_locator(u32 root, u32 level) {
    u8 row[MENU_ROWS_MAX], slot[MENU_ROWS_MAX];
    u32 muted, count = home_page_rows(row, &muted);
    int ox = 58, oy = 10; /* a quarter of the map, in a panel 304 by 112 */
    cr_box(ox - 14, 4, ox + 194, CLOC - 4, 10, CWHITE);
    cr_places(row, count, slot);
    for (u32 pass = 0U; pass < 2U; pass++)
        for (u32 i = 0U; i < count; i++) {
            const struct cr_path *path = &cr_paths[slot[i]];
            const struct cr_line *line = cr_line(row[i]);
            int on = row[i] == root, run = 0;
            if ((u32)on != pass) continue;
            for (u32 p = 0U; p + 1U < path->points; p++) {
                int x0 = ox + path->at[p][0] / 4, y0 = oy + path->at[p][1] / 4;
                int x1 = ox + path->at[p + 1U][0] / 4, y1 = oy + path->at[p + 1U][1] / 4;
                int ax = x1 > x0 ? x1 - x0 : x0 - x1, ay = y1 > y0 ? y1 - y0 : y0 - y1;
                /* A quarter of a 45 degree piece can be a dot off it. */
                if (ax && ay && ax != ay) {
                    int n = ax < ay ? ax : ay;
                    x1 = x0 + (x1 > x0 ? n : -n), y1 = y0 + (y1 > y0 ? n : -n);
                }
                cr_segment(x0, y0, x1, y1, on ? 6 : 2,
                           on ? line->hue : cr_mix(line->hue, CWHITE, 110U), 0, &run);
            }
            if (on) {
                int x = ox + path->at[0][0] / 4, y = oy + path->at[0][1] / 4;
                cr_disc(x, y, 34, 0, CINK);
                cr_disc(x, y, 22, 0, CWHITE);
                /* One more ring for each change made: how far up the branch. */
                for (u32 ring = 0U; ring < level && ring < 2U; ring++)
                    cr_disc(x, y, 50 + (int)ring * 16, 44 + (int)ring * 16, CINK);
                cr_badge(x, y > 50 ? y - 22 : y + 22, row[i], 10);
            }
        }
}

/* ---- where the screen is ---- */

static void cr_where(u32 *root, u32 *level) {
    u32 node = view == VIEW_MENU ? (menu_page ? menu_page : 0U) : view_node();
    u32 depth = 0U, at = node;
    if (view == VIEW_MENU && !menu_page) {
        *root = menu_row_count ? menu_row[selection < menu_row_count ? selection : 0U] : 0U;
        *level = 0U;
        return;
    }
    /* A console that has a station of its own on Home is that line. */
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        for (u32 tile = 0U; tile < home_count; tile++) {
            u32 held = home_tile[tile];
            if (held >= HOME_TILE_FIRST && cr_tile_item(held) == (ITEM_SYSTEM | active_system)) {
                *root = held;
                *level = 0U;
                return;
            }
        }
    while (at && menu_parent(at)) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = at;
    *level = depth;
}

static int cr_at_home(void) { return view == VIEW_MENU && !menu_page; }

static __attribute__((noinline, minsize)) void open_place(u32 item);

/* Left and Right on a line: the line `by` places along Home's order, at its
 * first page, on the stop last lit there. Lines that lead nowhere are passed. */
static void cr_change_line(int by) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U;
    cr_where(&root, &level);
    count = home_page_rows(row, &muted);
    if (!count) return;
    while (at < count && row[at] != root) at++;
    if (at == count) at = 0U;
    if (view == VIEW_MENU && menu_page) cr_stop[menu_page] = (u16)selection;
    else if (level == 0U && view != VIEW_MENU) cr_stop[root] = (u16)selection;
    for (u32 tries = 0U; tries < count; tries++) {
        const struct menu_node *node;
        at = (u32)((int)(at + count) + by) % count;
        if (muted >> at & 1U) continue;
        node = &menu_node[row[at]];
        cr_way = by;
        reset_selected_text_scroll();
        (void)go_to_menu_page(MENU_NODE_HOME, row[at]);
        if (node->kind == MENU_KIND_PAGE) {
            (void)go_to_menu_page(row[at], 0U);
            selection = cr_stop[row[at]] < menu_row_count ? cr_stop[row[at]] : 0U;
        } else if (node->kind == MENU_KIND_LIST) {
            open_place(ITEM_NODE | row[at]);
            if (view != VIEW_MENU)
                selection = cr_stop[row[at]] < current_count() ? cr_stop[row[at]] : 0U;
        } else if (row[at] >= HOME_TILE_FIRST) {
            u32 item = item_on_row(selection);
            if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
                open_place(item);
                if (view != VIEW_MENU)
                    selection = cr_stop[row[at]] < current_count() ? cr_stop[row[at]] : 0U;
            }
        }
        chime('1'); /* the look's line change */
        return;
    }
}

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    if (cr_at_home() || (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT)) return 0;
    /* On a setting Left and Right change it. */
    if (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) return 0;
    cr_change_line(code == BTN_DPAD_LEFT ? -1 : 1);
    *redraw = 1;
    return 1;
}

/* On Home the D-pad goes from station to station as they stand on the map:
 * three to a row, round at the edges, past places no root has. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u8 row[MENU_ROWS_MAX], slot[MENU_ROWS_MAX];
    u32 count, muted, from, at;
    int step;
    if (!cr_at_home() || !look_screen()) return 0;
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT && code != BTN_DPAD_UP &&
        code != BTN_DPAD_DOWN)
        return 0;
    count = home_page_rows(row, &muted);
    if (!count || selection >= count) return 0;
    cr_places(row, count, slot);
    from = slot[selection];
    step = code == BTN_DPAD_LEFT ? -1 : code == BTN_DPAD_RIGHT ? 1 : code == BTN_DPAD_UP ? -3 : 3;
    at = from;
    *direction = 0, *steps = 0U;
    for (u32 tries = 0U; tries < 9U; tries++) {
        /* Sideways keeps to the row, up and down to the column. */
        at = step == 3 || step == -3 ? (u32)((int)at + 9 + step) % 9U
                                     : at / 3U * 3U + (u32)((int)(at % 3U) + 3 + step) % 3U;
        if (at == from) return 1;
        for (u32 i = 0U; i < count; i++)
            if (slot[i] == at) {
                *direction = i > selection ? 1 : -1;
                *steps = i > selection ? i - selection : selection - i;
                return 1;
            }
    }
    return 1;
}

/* ---- a band: kept from the other page when nothing in it has changed ---- */

/* Sets band `n` of the page being composed. 1: draw it (cr_to is set to it).
 * 0: it is there, or was in the last page and has been copied. */
static int cr_begin(u32 n, u64 key, int x, int y, int w, int h) {
    u32 next = (u32)cr_at.page ^ 1U;
    u32 *to = cr_page[next] + y * CW + x;
    struct cr_band *band = &cr_band[next][n];
    key = cr_hash_text(key, menu_node[MENU_NODE_PLAY].label) | 1U; /* another language */
    int held = band->key == key && band->x == x && band->y == y && band->w == w && band->h == h;
    /* What was drawn there before, under another number, is painted over. */
    for (u32 i = 0U; i < CBANDS; i++) {
        struct cr_band *other = &cr_band[next][i];
        if (i != n && other->key && other->x < x + w && x < other->x + other->w &&
            other->y < y + h && y < other->y + other->h)
            other->key = 0U;
    }
    band->key = key, band->used = 1U;
    band->x = (u16)x, band->y = (u16)y, band->w = (u16)w, band->h = (u16)h;
    if (held) return 0;
    for (u32 i = 0U; i < CBANDS; i++) {
        const struct cr_band *old = &cr_band[cr_at.page][i];
        if (old->key != key || old->w != w || old->h != h || old->x != x) continue;
        cr_copy_rect(to, cr_page[cr_at.page] + old->y * CW + x, w, h);
        return 0;
    }
    cr_into(to, CW, w, h);
    return 1;
}

/* Draw and copy everything next time, whatever is there already. */
static void cr_forget(void) {
    for (u32 p = 0U; p < 2U; p++)
        for (u32 i = 0U; i < CBANDS; i++) cr_band[p][i].key = 0U;
    cr_at.bar = cr_at.foot = 0U;
    cr_base_key = 0U;
}

/* ---- the track ---- */

static int cr_rail(u32 level) { return 34 + 20 * (int)(level < 2U ? level : 2U); }

/* The value of a setting or a fact, or 0; *name becomes the label alone. */
static const char *cr_value(u32 item, const char **name) {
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

/* What kind of stop an item is. */
enum { STOP_GAME, STOP_CHANGE, STOP_SETTING, STOP_DOOR };

static u32 cr_kind(u32 item) {
    if (item < ITEM_NODE) return STOP_GAME;
    if (item >= ITEM_SYSTEM) return STOP_CHANGE;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    if (node->kind == MENU_KIND_PAGE || node->kind == MENU_KIND_LIST) return STOP_CHANGE;
    if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) return STOP_SETTING;
    return STOP_DOOR;
}

/* The track through one stop's band. ends: 1 the line begins here, 2 it ends. */
static void cr_track_band(u32 root, u32 level, u32 ends) {
    const struct cr_line *line = cr_line(root);
    int rail = cr_rail(level);
    /* The lines changed from, going on past: thinner. */
    for (u32 k = 0U; k < level && k < 2U; k++) {
        int x = 34 + 20 * (int)k;
        u32 pale = cr_mix(line->hue, CPAPER, 150U);
        for (int y = 0; y < CROW; y++)
            for (int c = 0; c < 6; c++) cr_dot(x - 3 + c, y, pale, 256U);
    }
    if ((ends & 1U) && level) {
        int run = 0, from = 34 + 20 * (int)((level < 2U ? level : 2U) - 1U);
        cr_segment(from, -4, from, 2, 14, line->hue, 0, &run);
        cr_segment(from, 2, rail, 2 + rail - from, 14, line->hue, 0, &run);
    }
    for (int y = (ends & 1U) ? (level ? 22 : CROW / 2) : 0;
         y < ((ends & 2U) ? CROW / 2 : CROW); y++)
        for (int c = 0; c < 14; c++)
            cr_dot(rail - 7 + c, y,
                   cr_stripe(line->stripe, line->hue, CPAPER, y, c, 14), 256U);
    /* The end of the line: a bar across it. */
    if ((ends & 1U) && !level) cr_box(rail - 14, CROW / 2 - 4, rail + 14, CROW / 2 + 3, 3, line->hue);
    if (ends & 2U) cr_box(rail - 14, CROW / 2 - 3, rail + 14, CROW / 2 + 4, 3, line->hue);
}

static void cr_stop_mark(int x, u32 kind, u32 hue, int muted) {
    u32 ring = muted ? CSOFT : CINK;
    int y = CROW / 2;
    if (kind == STOP_CHANGE) {          /* an interchange */
        cr_disc(x, y, 46, 0, ring);
        cr_disc(x, y, 34, 0, CWHITE);
        cr_disc(x, y, 14, 0, muted ? CSOFT : hue);
    } else if (kind == STOP_SETTING) {  /* a square */
        cr_box(x - 9, y - 9, x + 9, y + 9, 3, ring);
        cr_box(x - 6, y - 6, x + 6, y + 6, 2, CWHITE);
    } else if (kind == STOP_DOOR) {
        cr_disc(x, y, 36, 0, hue);
        cr_disc(x, y, 24, 0, CWHITE);
    } else {                            /* a game: a plain stop */
        cr_disc(x, y, 19, 0, CWHITE);
    }
}

/* The nine bands of a line's page, `lit` lit and `top` the first. */
static void cr_stops(u32 root, u32 level, u32 top, u32 lit) {
    const struct cr_line *line = cr_line(root);
    u32 count = current_count();
    int rail = cr_rail(level), text_x = rail + 26;
    for (u32 n = 0U; n < CROWS; n++) {
        u32 row = top + n, item = row < count ? item_on_row(row) : ITEM_NONE;
        const char *name = item == ITEM_NONE ? 0 : item_name(item), *value = 0;
        int is_lit = row == lit, muted = 0, star = 0, chevrons = 0;
        u32 kind = 0U, ends = 0U;
        char small[96], value_words[64];
        if (name) {
            muted = view == VIEW_MENU && row_is_muted(row);
            value = cr_value(item, &name);
            kind = cr_kind(item);
            star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
            chevrons = is_lit && value && view == VIEW_MENU &&
                       selected_kind() == MENU_KIND_SETTING;
            ends = (row == 0U) | (u32)(row == count - 1U) << 1;
        }
        u32 facts[8] = {root, level, item, (u32)is_lit, (u32)muted,
                        (u32)star | (u32)chevrons << 1, ends,
                        /* The card's list arrives: the empty first stop says so. */
                        !name && !n && !count ? view + 1U : 0U};
        u64 key = cr_hash(CR_SEED, facts, sizeof(facts));
        key = cr_hash_text(cr_hash_text(key, name), value);
        if (is_lit) look_chosen(CTOP + (int)n * CROW, CTOP + (int)(n + 1U) * CROW);
        if (!cr_begin(n, key, 0, (int)n * CROW, CLIST, CROW)) continue;
        cr_fill(0, 0, CLIST, CROW, CPAPER);
        if (!name) {
            /* Past the end: only the lines changed from. */
            for (u32 k = 0U; k < level && k < 2U; k++)
                cr_fill(31 + 20 * (int)k, 0, 37 + 20 * (int)k, CROW,
                        cr_mix(line->hue, CPAPER, 150U));
            if (!n && !count && view != VIEW_MENU)
                (void)cr_text(&cr_mid, text_x, CROW / 2,
                              cr_note(menu_word[WORD_LOADING], small, sizeof(small)), CSOFT, 300);
            continue;
        }
        cr_track_band(root, level, ends);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = cr_title(name, small, sizeof(small));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY)
            name = cr_name(name, small, sizeof(small));
        else name = cr_system(name, small, sizeof(small));
        int right = CLIST - 12;
        u32 ink = muted ? CSOFT : CINK;
        if (is_lit) {
            cr_box(text_x - 8, 3, CLIST - 4, CROW - 3, 8, CSIGN);
            cr_fill(text_x - 8, CROW - 8, CLIST - 4, CROW - 3, line->hue);
            ink = muted ? CSIGNSOFT : CWHITE;
        } else {
            cr_fill(text_x, CROW - 1, CLIST - 4, CROW, CRULE);
        }
        cr_stop_mark(rail, kind, line->hue, muted);
        if (kind == STOP_CHANGE) {
            /* Where the other line leaves. */
            (void)cr_text(&cr_mid, right - 10, CROW / 2 - (is_lit ? 2 : 0), "\xc2\xbb",
                          is_lit ? CWHITE : line->hue, 16);
            right -= 20;
        }
        if (value) {
            const char *shown = cr_title(value, value_words, sizeof(value_words));
            int width = cr_width(&cr_small, shown);
            int at;
            if (width > 150) width = 150;
            at = right - width - (chevrons ? 14 : 0);
            (void)cr_text(&cr_small, at, CROW / 2 - (is_lit ? 2 : 0), shown,
                          is_lit ? CSIGNSOFT : CSOFT, width + 2);
            if (chevrons) {
                (void)cr_text(&cr_mid, at - 14, CROW / 2 - 3, "<", CWHITE, 16);
                (void)cr_text(&cr_mid, right - 11, CROW / 2 - 3, ">", CWHITE, 16);
                at -= 14;
            }
            right = at - 10;
        }
        if (star) {
            /* A favorite is also a stop of line F. */
            cr_badge(right - 11, CROW / 2 - (is_lit ? 2 : 0), MENU_NODE_FAVORITES, 9);
            right -= 26;
        }
        (void)cr_text(&cr_mid, text_x, CROW / 2 - (is_lit ? 2 : 0), name, ink, right - text_x);
    }
}

static int cr_picture_shown(void) {
    return view_takes_pictures() && picture_width && picture_item == selected_game() &&
           picture_width <= CPANEL - 16 && picture_height <= CBODY - CLOC - 8;
}

/* The whole line, and where on it this stop is, at the foot of the panel. */
static void cr_along(u32 hue, u32 lit, u32 count, u32 ground) {
    char words[32];
    u32 length = append_number(words, 0U, lit + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, count);
    words[length] = 0;
    int y0 = CBODY - CLOC - 30, x0 = 22, x1 = CPANEL - 22;
    int at = x0 + (int)((u64)lit * (u64)(x1 - x0) / (count - 1U));
    cr_fill(x0, y0, x1, y0 + 6, cr_mix(hue, ground, 150U));
    cr_fill(x0, y0, at, y0 + 6, hue);
    cr_disc(at, y0 + 3, 26, 0, CINK);
    cr_disc(at, y0 + 3, 14, 0, CWHITE);
    cr_text_middle(&cr_small, CPANEL / 2, y0 - 18, words, CSOFT, CPANEL - 44);
}

/* A picture too tall to have the game's details under it: they are on the sign
 * that otherwise holds the small map. */
static int cr_over_map(const struct look_lines *told) {
    return told->who[0] && cr_picture_shown() &&
           (int)picture_height + (told->what[0] ? 44 : 24) > CBODY - CLOC - 16;
}

/* The panel beside the track: the game's picture, or the stop's own plate. */
static void cr_plate(u32 root, u32 lit) {
    const struct cr_line *line = cr_line(root);
    u32 count = current_count();
    u32 item = lit < count ? item_on_row(lit) : ITEM_NONE;
    const char *note = selected_note(), *system = 0, *name = 0, *value = 0;
    int picture = cr_picture_shown(), high = CBODY - CLOC;
    char words[96], title[128];
    if (item != ITEM_NONE && (name = item_name(item))) value = cr_value(item, &name);
    if (item != ITEM_NONE && item < ITEM_MEDIA)
        system = catalog_system_name(catalog_entry_system(item));
    u32 facts[6] = {root, item, lit, count, picture ? picture_item + 1U : 0U, view};
    struct look_lines told;
    if (!look_lines(&told, cr_note)) told.who[0] = told.what[0] = 0;
    u64 key = cr_hash(CR_SEED ^ 2U, facts, sizeof(facts));
    key = cr_hash_text(cr_hash_text(cr_hash_text(key, note), value), name);
    key = cr_hash_text(cr_hash_text(key, told.who), told.what);
    if (!cr_begin(CROWS + 1U, key, CLIST, CLOC, CPANEL, high)) return;
    cr_fill(0, 0, CPANEL, high, CPAPER);
    if (picture) {
        int x = (CPANEL - (int)picture_width) / 2, y = (high - (int)picture_height) / 2;
        int under = told.who[0] ? told.what[0] ? 44 : 24 : 0;
        if (count > 1U && (int)picture_height <= high - 80) {
            /* The details need their room between the picture and the line. */
            if ((int)picture_height + under > high - 80) under = 0;
            y = (high - 56 - under - (int)picture_height) / 2;
            cr_along(line->hue, lit, count, CPAPER);
        } else if ((int)picture_height + under > high - 16)
            under = 0;
        else
            y = (high - under - (int)picture_height) / 2;
        if (y < 6) y = 6;
        if (under) {
            int at = y + (int)picture_height + 22;
            cr_text_middle(&cr_small, CPANEL / 2, at, told.who, CINK, CPANEL - 24);
            if (told.what[0])
                cr_text_middle(&cr_small, CPANEL / 2, at + 20, told.what, CSOFT, CPANEL - 24);
        }
        cr_box(x - 6, y - 6, x + (int)picture_width + 6, y + (int)picture_height + 6, 6, CSIGN);
        art_draw(cr_to + y * CW + x, CW, picture_blocks, picture_width, picture_height);
        return;
    }
    if (!name) return;
    cr_box(8, 4, CPANEL - 8, high - 8, 10, CWHITE);
    cr_fill(8, 24, CPANEL - 8, 32, line->hue);
    cr_badge(CPANEL / 2, 28, root, 19);
    name = cr_item_title(item, title, sizeof(title));
    if (value) {
        const char *label = menu_node[item & ITEM_INDEX].label;
        name = cr_title(label, title, sizeof(title));
    }
    int y = 72;
    y += 30 * cr_wrapped(&cr_big, 22, y, name, CINK, CPANEL - 44, 3, 30);
    y += 4;
    if (value) {
        (void)cr_text(&cr_mid, 22, y, cr_title(value, words, sizeof(words)), line->hue, CPANEL - 44);
        y += 28;
    }
    if (system) {
        (void)cr_text(&cr_small, 22, y, cr_system(system, words, sizeof(words)), CSOFT, CPANEL - 44);
        y += 24;
    }
    if (told.who[0]) {
        y += 8;
        (void)cr_text(&cr_small, 22, y, told.who, CINK, CPANEL - 44);
        (void)cr_text(&cr_small, 22, y + 20, told.what, CINK, CPANEL - 44);
        y += 44;
    }
    if (note)
        (void)cr_wrapped(&cr_small, 22, y, cr_note(note, words, sizeof(words)), CSOFT, CPANEL - 44,
                         3, 20);
    if (count > 1U) cr_along(line->hue, lit, count, CWHITE);
}

/* ---- the screens that take the whole body ---- */

static void cr_add_screen(u32 hue) {
    char title[96];
    u32 count = add_rows(), first = selection > 5U ? selection - 5U : 0U;
    (void)cr_text(&cr_big, 40, 30, cr_item_title(add_item, title, sizeof(title)), CINK, 640);
    cr_fill(40, 52, 680, 56, hue);
    for (u32 i = first; i < count && i < first + 7U; i++) {
        char label[96];
        int y = 90 + (int)(i - first) * CROW;
        if (i == selection) cr_box(32, y - 20, 688, y + 20, 8, CSIGN);
        (void)cr_text(&cr_mid, 80, y, cr_item_title(item_on_row(i), label, sizeof(label)),
                      i == selection ? CWHITE : CINK, 580);
        if (add_row_is_member(i)) cr_badge(56, y, MENU_NODE_FAVORITES, 10);
    }
}

static void cr_choices_screen(u32 hue) {
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = cr_title(row ? choices_power_text() : choices_core_text(),
                                     words, sizeof(words));
        int y = 110 + (int)row * 110, fixed = !row && !choices.emulators;
        (void)cr_text(&cr_small, 120, y - 40,
                      cr_note(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                      CSOFT, 480);
        cr_fill(120, y - 26, 600, y - 23, hue);
        if (row == selection) cr_box(112, y - 20, 608, y + 20, 8, CSIGN);
        u32 ink = row == selection ? CWHITE : fixed ? CSOFT : CINK;
        (void)cr_text(&cr_mid, 160, y, value, ink, 400);
        if (!fixed) {
            (void)cr_text(&cr_mid, 128, y, "<", ink, 20);
            (void)cr_text(&cr_mid, 580, y, ">", ink, 20);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)cr_text(&cr_small, 120, 300, cr_note(note, words, sizeof(words)), CSOFT, 480);
    }
}

static void cr_search_screen(u32 hue) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    int left = 24, right = 696;
    cr_box(left, 6, right, 46, 8, CWHITE);
    cr_fill(left, 42, right, 46, hue);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = cr_text(&cr_mid, left + 16, 25, text, CINK, right - left - 100);
        cr_fill(end + 3, 14, end + 5, 36, hue);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)cr_text(&cr_small, right - 14 - cr_width(&cr_small, text), 25, text, CSOFT, 80);
    } else {
        char hint[48];
        (void)cr_text(&cr_mid, left + 16, 25,
                      cr_note(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)), CSOFT,
                      right - left - 32);
    }
    if (length && !search_count) {
        char words[48];
        (void)cr_text(&cr_mid, left + 16, 70,
                      cr_note(menu_word[WORD_NO_MATCH], words, sizeof(words)), CSOFT, 300);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 68 + (int)i * 34;
        u32 row = first + i, item = item_on_row(row);
        if (row == selection) cr_box(left, y - 16, right, y + 16, 7, CSIGN);
        cr_disc(left + 18, y, 22, 0, hue);
        (void)cr_text(&cr_mid, left + 40, y, cr_item_title(item, title, sizeof(title)),
                      row == selection ? CWHITE : CINK, right - left - 56);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 160 + (int)search_key_column(key) * 40;
        int y = 248 + (int)search_key_row(key) * 36;
        int width = wide ? 80 : 40;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : cr_note(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word));
        const struct cr_font *font = wide ? &cr_small : &cr_mid;
        cr_box(x + 2, y - 16, x + width - 2, y + 17, 6, lit ? CSIGN : CWHITE);
        cr_text_middle(font, x + width / 2, y, label, lit ? CWHITE : CINK, width);
    }
}

/* ---- the station sign and the hints ---- */

/* The name of the place shown. */
static const char *cr_place(u32 root, char *out, u32 size) {
    u32 node = view == VIEW_MENU ? (menu_page ? menu_page : root) : view_node();
    if (view == VIEW_ADD) return cr_note(menu_word[WORD_ADD_TO], out, size);
    if (view == VIEW_CHOICES) return cr_item_title(choices.item, out, size);
    if (view == VIEW_SEARCH) return cr_title(menu_node[MENU_NODE_PLAY_SEARCH].label, out, size);
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return cr_system(catalog_system_name(active_system), out, size);
    if (view == VIEW_COLLECTION) return cr_name(open_name, out, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return cr_name(item_name(ITEM_CATEGORY | active_media_category), out, size);
    return cr_title(menu_node[node].label, out, size);
}

BAR_PUT(courser_mark_put, cr_dot(x, y, colour, share))

static void cr_draw_bar(u32 root, u32 level) {
    int x = 12, status;
    char text[24], words[96], crumb[32];
    struct cr_date now = cr_now();
    u32 length = 0U, hour = now.hour;
    cr_into(cr_bar, CW, CW, CTOP);
    cr_fill(0, 0, CW, CTOP, CSIGN);
    if (cr_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    if (cr_clock.twelve) {
        text[length++] = ' ';
        text[length++] = now.hour < 12U ? 'A' : 'P';
        text[length++] = 'M';
    }
    text[length] = 0;
    status = CW - 14;
    if (bar_clock()) {
        status -= cr_width(&cr_small, text);
        (void)cr_text(&cr_small, status, 22, text, CWHITE, 120);
        status -= 14;
    }
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? 0x8ee08eU : CWHITE;
        if (bar_battery_icon()) {
            status -= 30;
            cr_fill(status, 15, status + 24, 17, tone);
            cr_fill(status, 27, status + 24, 29, tone);
            cr_fill(status, 15, status + 2, 29, tone);
            cr_fill(status + 22, 15, status + 24, 29, tone);
            cr_fill(status + 24, 19, status + 27, 25, tone);
            cr_fill(status + 4, 19, status + 4 + battery_percent * 16 / 100, 25, tone);
            status -= 8;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            status -= cr_width(&cr_small, text);
            (void)cr_text(&cr_small, status, 22, text, CSIGNSOFT, 60);
            status -= 8;
        }
    }
    status = draw_bar_smooth(courser_mark_put, status - 2, 13, CWHITE, BAR_REGULAR);
    if (cr_at_home()) {
#ifdef BIRD_GOODBYE
        (void)cr_text(&cr_big, x, 22, LOOK_UNSAID(""), CWHITE, 200);
#else
        (void)cr_text(&cr_big, x, 22, cr_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), CWHITE, 200);
#endif
        return;
    }
    cr_badge(x + 14, 22, root, 14);
    x += 38;
    if (level || view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) {
        /* Where the change was made from. */
        int end = cr_text(&cr_small, x, 23, cr_title(menu_node[root].label, crumb, sizeof(crumb)),
                          CSIGNSOFT, 130);
        end = cr_text(&cr_mid, end + 6, 21, "\xc2\xbb", CSIGNSOFT, 20);
        x = end + 8;
    }
    (void)cr_text(&cr_big, x, 22, cr_place(root, words, sizeof(words)), CWHITE, status - x - 14);
    cr_fill(0, CTOP - 5, CW, CTOP, cr_line(root)->hue);
}

/* The line Left (-1) or Right (+1) leads to, or 0: nowhere, or those buttons
 * mean something else here. */
static u32 cr_neighbor(u32 root, int by) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, at = 0U;
    if (cr_at_home() || view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD ||
        (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING))
        return 0U;
    count = home_page_rows(row, &muted);
    while (at < count && row[at] != root) at++;
    if (at == count) return 0U;
    for (u32 tries = 1U; tries < count; tries++) {
        at = (u32)((int)(at + count) + by) % count;
        if (!(muted >> at & 1U)) return row[at];
    }
    return 0U;
}

static void cr_key_dot(int x, int y, int w, int h, u32 tone) { cr_fill(x, y, x + w, y + h, tone); }
static int cr_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = cr_note(word, title, sizeof(title));
    int width = cr_width(&cr_small, name);
    x -= width;
    (void)cr_text(&cr_small, x, 21, name, CINK, width + 4);
    x -= 16;
    cr_disc(x, 20, 44, 0, bird_key_fill(button, CINK));
    cr_text_middle(&cr_small, x, 21, bird_key_mark(button), bird_key_ink(button, CWHITE), 20);
    bird_key_over(button, x, 20, 22, bird_key_ink(button, CWHITE), cr_key_dot);
    return x - 26;
}

static u64 cr_foot_key(u32 root, u32 level) {
    u32 facts[9] = {
        (u32)pending_replacement, (u32)pending_launch.kind, level, view, (u32)search_length,
        selection == SEARCH_KEYS, (u32)selected_can_be_favorite(), (u32)random_scope(),
        root | cr_neighbor(root, -1) << 8 | cr_neighbor(root, 1) << 16 | button_layout << 24,
    };
    u64 key = cr_hash(CR_SEED, facts, sizeof(facts));
    key = cr_hash_text(key, selected_action());
    key = cr_hash_text(key, menu_word[WORD_BACK]);
    if (cr_at_home()) key = cr_hash_text(key, selected_note());
    if (pending_launch.kind != PENDING_LAUNCH_NONE)
        key = cr_hash_text(key, pending_launch_name(&pending_launch));
    return key | 1U;
}

static void cr_draw_foot(u32 root, u32 level) {
    const char *action = selected_action();
    int x = CW - 14, left = 14;
    cr_into(cr_foot, CW, CW, CH - CFOOT);
    cr_fill(0, 0, CW, CH - CFOOT, CPAPER);
    cr_fill(0, 0, CW, 2, CSIGN);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = cr_hint(x, "B", menu_word[WORD_KEEP]);
        x = cr_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (action) x = cr_hint(x, "A", action);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level ||
            !cr_at_home())
            x = cr_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                          selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            x = cr_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) x = cr_hint(x, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = cr_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title));
        int end = cr_text(&cr_small, left, 21, head, 0xa3430aU, 110);
        (void)cr_text(&cr_small, end + 8, 21, pending_launch_name(&pending_launch), CINK,
                      x - end - 8);
    } else if (cr_at_home() && selected_note()) {
        char words[96];
        (void)cr_text(&cr_small, left, 21, cr_note(selected_note(), words, sizeof(words)), CSOFT,
                      x - left - 8);
    } else {
        /* The lines beside this one: what Left and Right lead to. */
        u32 before = cr_neighbor(root, -1), after = cr_neighbor(root, 1);
        if (before) {
            (void)cr_text(&cr_big, left, 18, "\xc2\xab", CINK, 20);
            cr_badge(left + 26, 21, before, 11);
        }
        if (after) {
            cr_badge(left + 62, 21, after, 11);
            (void)cr_text(&cr_big, left + 78, 18, "\xc2\xbb", CINK, 20);
        }
    }
}

/* ---- the screen ---- */

/* One line of the body to the screen: eight bytes a store, in order. */
static inline void cr_put(int x, int y, const u32 *from, int width) {
    volatile u64 *to = (volatile u64 *)(fb + (u64)y * RG34XX_FB_STRIDE) + x / 2;
    const u64 *in = (const u64 *)from;
    for (int i = 0; i < width / 2; i++) to[i] = in[i];
}

static void cr_copy(const u32 *from, int y, int h) {
    for (int row = 0; row < h; row++) cr_put(0, y + row, from + row * CW, CW);
    BIRD_PROFILE_RECTANGLE(0, y, CW, h);
}

static void cr_body_rect(int x, int y, int w, int h) {
    const u32 *page = cr_page[cr_at.page];
    for (int row = y; row < y + h; row++) cr_put(x, CTOP + row, page + row * CW + x, w);
    BIRD_PROFILE_RECTANGLE(x, CTOP + y, w, h);
}

/* The square the marker covers, its middle at (cx, cy) as near as the body
 * and the eight-byte stores allow. */
static void cr_train_square(int cx, int cy, int *x, int *y) {
    *x = (cx - CTRAIN / 2) & ~1, *y = cy - CTRAIN / 2;
    if (*x < 0) *x = 0;
    if (*x > CW - CTRAIN) *x = CW - CTRAIN;
    if (*y < 0) *y = 0;
    if (*y > CBODY - CTRAIN) *y = CBODY - CTRAIN;
}

/* Puts back what the marker covers on the screen. */
static void cr_train_off(void) {
    int x, y;
    if (!cr_at.drawn_y) return;
    cr_train_square(cr_at.drawn_x, cr_at.drawn_y, &x, &y);
    cr_body_rect(x, y, CTRAIN, CTRAIN);
    cr_at.drawn_y = 0;
}

/* The marker, "you are here", over the body. */
static void cr_train(int cx, int cy) {
    static u32 tile[CTRAIN * CTRAIN] __attribute__((aligned(16)));
    int x, y;
    cr_train_square(cx, cy, &x, &y);
    const u32 *page = cr_page[cr_at.page];
    for (int row = 0; row < CTRAIN; row++)
        for (int c = 0; c < CTRAIN; c++) tile[row * CTRAIN + c] = page[(y + row) * CW + x + c];
    cr_into(tile, CTRAIN, CTRAIN, CTRAIN);
    cr_disc(cx - x, cy - y, 54, 0, CINK);
    cr_disc(cx - x, cy - y, 40, 0, CWHITE);
    cr_disc(cx - x, cy - y, 24, 0, CINK);
    for (int row = 0; row < CTRAIN; row++) cr_put(x, CTOP + y + row, tile + row * CTRAIN, CTRAIN);
    BIRD_PROFILE_RECTANGLE(x, CTOP + y, CTRAIN, CTRAIN);
    cr_at.drawn_x = cx, cr_at.drawn_y = cy;
}

/* A frame of a glide, `gone` of 256 done. Only copies. */
static void cr_blit_glide(u32 gone) {
    const u32 *now = cr_page[cr_at.page], *was = cr_page[cr_at.page ^ 1];
    u32 left = 256U - gone;
    left = left * left / 256U; /* quick at first */
    if (cr_at.kind == GLIDE_X) {
        int off = (int)(left * CW / 256U) & ~1; /* how far the new picture still is */
        for (int y = 0; y < CBODY; y++) {
            if (cr_at.way > 0) {
                cr_put(0, CTOP + y, was + y * CW + (CW - off), off);
                cr_put(off, CTOP + y, now + y * CW, CW - off);
            } else {
                cr_put(0, CTOP + y, now + y * CW + off, CW - off);
                cr_put(CW - off, CTOP + y, was + y * CW, off);
            }
        }
    } else if (cr_at.kind == GLIDE_Y || cr_at.kind == GLIDE_SCROLL) {
        int high = cr_at.kind == GLIDE_Y ? CBODY : CROW;
        int wide = cr_at.kind == GLIDE_Y ? CW : CLIST;
        int off = (int)(left * (u32)high / 256U);
        for (int y = 0; y < CBODY; y++) {
            const u32 *from;
            if (cr_at.way > 0) /* everything moves up */
                from = y >= off ? now + (y - off) * CW : was + (y - off + high) * CW;
            else
                from = y < CBODY - off ? now + (y + off) * CW : was + (y + off - high) * CW;
            cr_put(0, CTOP + y, from, wide);
        }
    }
    BIRD_PROFILE_RECTANGLE(0, CTOP, CW, CBODY);
}

/* How long a glide takes. Built with -DLOOK_ANIMATE_AFTER_APPS there is none
 * until applications are ready: each press cuts straight to its end. */
static u32 cr_glide_ms(u32 kind) {
#ifdef LOOK_ANIMATE_AFTER_APPS
    if (!look_may_animate()) return 0U;
#endif
    return kind == GLIDE_X || kind == GLIDE_Y ? COURSER_GLIDE_MS : COURSER_GLIDE_MS * 2U / 3U;
}

/* How much of the glide is done, of 256. */
static u32 cr_done(u64 now) {
    u64 t;
    if (!cr_at.started || !cr_at.ms) return 256U;
    t = now > cr_at.started ? now - cr_at.started : 0U;
    return t >= cr_at.ms ? 256U : (u32)(t * 256U / cr_at.ms);
}

/* One frame of the glide under way. */
static void cr_step(void) {
    u32 gone = cr_done(boot_ms()), ignored = 0U;
    /* Wait for the panel to finish the last frame, then write ahead of it. */
    (void)sys_ioctl(fb_fd, CR_VSYNC, &ignored);
    if (cr_at.kind == GLIDE_TRAIN || cr_at.kind == GLIDE_RIDE) {
        u32 left = 256U - gone;
        left = left * left / 256U;
        int x = cr_at.train_x - (cr_at.train_x - cr_at.from_x) * (int)left / 256;
        int y = cr_at.train_y - (cr_at.train_y - cr_at.from_y) * (int)left / 256;
        cr_train_off();
        cr_train(x, y);
    } else {
        cr_blit_glide(gone);
        cr_at.drawn_y = 0;
        /* While the list moves a stop the marker stays; across a whole change
         * of page it arrives with it. */
        if (cr_at.train_y && (cr_at.kind == GLIDE_SCROLL || gone >= 256U))
            cr_train(cr_at.train_x, cr_at.train_y);
    }
    if (gone >= 256U) cr_at.started = 0U;
    framebuffer_barrier();
}

static u32 cr_first_top(u32 count, u32 lit) {
    int top = (int)lit - 3;
    if (top > (int)count - CROWS) top = (int)count - CROWS;
    return top < 0 ? 0U : (u32)top;
}

/* The page for what the launcher shows now, what of it changed to the screen,
 * and the glide from what was there. */
static void cr_compose(void) {
    u8 row[MENU_ROWS_MAX];
    u32 muted = 0U, root, level, count = current_count(), top = 0U, where;
    int home = cr_at_home(), whole_body = view == VIEW_ADD || view == VIEW_CHOICES ||
                                          view == VIEW_SEARCH;
    int train_x = 0, train_y = 0;
    u32 kind = GLIDE_NONE;
    int way = 1;
    u64 key;
    cr_where(&root, &level);
    {
        u32 facts[6] = {view, menu_page, home ? 0U : root, level,
                        view == VIEW_GAMES ? active_system : 0U,
                        view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U};
        where = (u32)cr_hash(CR_SEED, facts, sizeof(facts)) | 1U;
    }
    if (!home && !whole_body) {
        if (cr_at.where != where) {
            top = cr_first_top(count, selection);
        } else { /* The window moves only when the marker nears an end. */
            int t = (int)cr_at.top;
            if ((int)selection < t + 1) t = (int)selection - 1;
            if ((int)selection > t + CROWS - 2) t = (int)selection - (CROWS - 2);
            if (t > (int)count - CROWS) t = (int)count - CROWS;
            top = t < 0 ? 0U : (u32)t;
        }
    }

    /* The page. */
    for (u32 i = 0U; i < CBANDS; i++) cr_band[cr_at.page ^ 1][i].used = 0U;
    if (home) {
        u32 lit = selection;
        u32 n = home_page_rows(row, &muted);
        u64 h = cr_hash(cr_hash(CR_SEED, row, n), &lit, sizeof(lit));
        h = cr_hash_home(cr_hash(h, &muted, sizeof(muted)), row, n);
        if (cr_begin(0U, h, 0, 0, CW, CBODY)) cr_draw_map(row, n, muted, lit);
        if (lit < n) {
            u8 slot[MENU_ROWS_MAX];
            cr_places(row, n, slot);
            train_x = cr_paths[slot[lit]].at[0][0], train_y = cr_paths[slot[lit]].at[0][1];
        }
    } else if (whole_body) {
        /* These change in too many places to follow: drawn anew each time. */
        u32 facts[2] = {++cr_unique, view};
        if (cr_begin(0U, cr_hash(CR_SEED, facts, sizeof(facts)), 0, 0, CW, CBODY)) {
            u32 hue = cr_line(root)->hue;
            cr_fill(0, 0, CW, CBODY, CPAPER);
            if (view == VIEW_ADD) cr_add_screen(hue);
            else if (view == VIEW_CHOICES) cr_choices_screen(hue);
            else cr_search_screen(hue);
        }
    } else {
        cr_stops(root, level, top, selection);
        u32 facts[2] = {root, level};
        struct look_lines told;
        if (!look_lines(&told, cr_note)) told.who[0] = told.what[0] = 0;
        int over = cr_over_map(&told);
        u64 key = cr_hash(CR_SEED ^ 1U, facts, sizeof(facts));
        if (over) key = cr_hash_text(cr_hash_text(key, told.who), told.what);
        if (cr_begin(CROWS, key, CLIST, 0, CPANEL, CLOC)) {
            cr_fill(0, 0, CPANEL, CLOC, CPAPER);
            if (over) {
                cr_box(8, 24, CPANEL - 8, CLOC - 16, 10, CWHITE);
                cr_text_middle(&cr_small, CPANEL / 2, 48, told.who, CINK, CPANEL - 32);
                cr_text_middle(&cr_small, CPANEL / 2, 72, told.what, CSOFT, CPANEL - 32);
            } else
                cr_locator(root, level);
        }
        cr_plate(root, selection);
        if (selection < count && selection - top < CROWS)
            train_x = cr_rail(level), train_y = (int)(selection - top) * CROW + CROW / 2;
    }

    /* What kind of step was that? */
    if (cr_shown && cr_at.whole) {
        int was_home = cr_at.home;
        if (cr_at.where != where) {
            if (whole_body || cr_at.view == VIEW_ADD || cr_at.view == VIEW_CHOICES ||
                cr_at.view == VIEW_SEARCH) {
                kind = GLIDE_NONE;
            } else if (home != was_home) {
                kind = GLIDE_Y, way = home ? -1 : 1;
            } else if (!home && root != cr_at.root) {
                kind = GLIDE_X, way = cr_way ? cr_way : 1;
            } else if (level != cr_at.level) {
                kind = GLIDE_X, way = level > cr_at.level ? 1 : -1;
            }
        } else if (home && selection != cr_at.selection) {
            kind = GLIDE_RIDE;
        } else if (!whole_body && (top == cr_at.top + 1U || top + 1U == cr_at.top)) {
            kind = GLIDE_SCROLL, way = top > cr_at.top ? 1 : -1;
        } else if (!whole_body && top == cr_at.top && selection != cr_at.selection) {
            kind = GLIDE_TRAIN;
        }
    }
    cr_way = 0;

    /* Where the marker is now: part way, if it was riding. */
    int old_x = cr_at.drawn_x, old_y = cr_at.drawn_y ? cr_at.drawn_y : cr_at.train_y;
    if (!cr_at.drawn_y) old_x = cr_at.train_x;
    u32 new_page = (u32)cr_at.page ^ 1U;
    cr_at.page = (int)new_page;

    /* The sign and the hints. */
    {
        struct cr_date d = cr_now();
        u32 facts[8] = {(u32)battery_percent, (u32)charging_state, d.hour * 60U + d.minute, root,
                        level, (u32)cr_clock.twelve, where, menu_marks};
        key = cr_hash(CR_SEED, facts, sizeof(facts)) | 1U;
    }
    if (!cr_at.whole || key != cr_at.bar) {
        cr_draw_bar(root, level);
        cr_copy(cr_bar, 0, CTOP);
        cr_at.bar = key;
    }
    key = cr_foot_key(root, level);
    if (!cr_at.whole || key != cr_at.foot) {
        cr_draw_foot(root, level);
        cr_copy(cr_foot, CFOOT, CH - CFOOT);
        cr_at.foot = key;
    }

    u32 ms = kind ? cr_glide_ms(kind) : 0U;
    int rides = kind == GLIDE_TRAIN || kind == GLIDE_RIDE;
    /* A press while a glide ran: the screen may hold half of it. */
    int dirty = cr_at.started != 0U && cr_at.kind != GLIDE_TRAIN && cr_at.kind != GLIDE_RIDE;
    cr_at.started = 0U;
    cr_at.train_x = train_x, cr_at.train_y = train_y;
    if (ms && (!rides || (old_y && train_y))) {
        cr_at.kind = kind, cr_at.way = way, cr_at.ms = ms;
        cr_at.from_x = old_x, cr_at.from_y = old_y;
        /* One step already, so the first frame shows the press. */
        cr_at.started = boot_ms() - CFRAME_MS;
    }
    /* What changed, and nothing else. A glide copies its own part: a list that
     * moves a stop leaves only the panel beside it to this, and across a change
     * of page nothing is left. Never the finished page first: it would flash. */
    int moves = cr_at.started && !rides;
    if (!moves || cr_at.kind == GLIDE_SCROLL) {
        int left = moves ? CLIST : 0;
        if (dirty || !cr_at.whole) {
            cr_body_rect(left, 0, CW - left, CBODY);
            cr_at.drawn_y = 0;
        } else {
            for (u32 i = 0U; i < CBANDS; i++) {
                const struct cr_band *band = &cr_band[new_page][i];
                const struct cr_band *before = &cr_band[new_page ^ 1U][i];
                if (!band->used || band->x < left ||
                    (band->key == before->key && band->y == before->y))
                    continue;
                cr_body_rect(band->x, band->y, band->w, band->h);
            }
        }
    }
    if (cr_at.started) {
        cr_step();
    } else {
        cr_train_off();
        if (train_y) cr_train(train_x, train_y);
    }

    cr_at.where = where, cr_at.home = home;
    cr_at.root = root, cr_at.level = level, cr_at.view = view, cr_at.top = top;
    cr_at.selection = selection, cr_at.count = count;
    cr_at.whole = 1;
    framebuffer_barrier();
}

static int cr_moving(void) {
    return cr_shown && !saver && !menu_dim_level && cr_at.started;
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    cr_read_clock();
#ifdef COURSER_ALWAYS_WHOLE /* for the test: the same pictures, drawn anew */
    cr_forget();
#endif
    cr_compose();
    cr_shown = 1;
    cr_next_ms = boot_ms() + CFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the sign and empty paper. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    cr_into(cr_bar, CW, CW, CTOP);
    cr_fill(0, 0, CW, CTOP, CSIGN);
#ifdef BIRD_GOODBYE
    (void)cr_text(&cr_big, 12, 22, LOOK_UNSAID(""), CWHITE, 200);
#else
    (void)cr_text(&cr_big, 12, 22, cr_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), CWHITE, 200);
#endif
    cr_copy(cr_bar, 0, CTOP);
    cr_into(cr_page[0], CW, CW, CBODY);
    cr_fill(0, 0, CW, CBODY, CPAPER);
    cr_copy(cr_page[0], CTOP, CBODY);
    cr_into(cr_foot, CW, CW, CH - CFOOT);
    cr_fill(0, 0, CW, CH - CFOOT, CPAPER);
    cr_copy(cr_foot, CFOOT, CH - CFOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
#ifdef LOOK_ANIMATE_AFTER_APPS
    timeout_ms = look_hold_timeout(now, timeout_ms);
#endif
    if (!cr_moving()) return timeout_ms;
    wait = cr_next_ms > now ? cr_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
#ifdef LOOK_ANIMATE_AFTER_APPS
    (void)look_hold_over(now);
#endif
    if (!cr_moving() || now < cr_next_ms) return;
    cr_next_ms = now + CFRAME_MS;
    cr_step();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A station sign: the rows are stops on one line, the chosen one the ringed
 * interchange with its name plate. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    char text[64];
    int h = 116 + v->count * 46, x0 = 140, x1 = 580, top = (CH - h) / 2, bottom = top + h;
    int line = x0 + 46, first = top + 94, last = first + (v->count - 1) * 46;
    cr_into((u32 *)(void *)fb, CW, CW, CH);
    cr_box(x0, top, x1, bottom, 16, 0x15181dU);
    cr_box(x0 + 4, top + 4, x1 - 4, bottom - 4, 13, 0xf6f4eeU);
    cr_box(x0 + 4, top + 4, x1 - 4, top + 56, 12, 0x15181dU);
    cr_text(&cr_mid, x0 + 26, top + 30, v->title, 0xffffffU, 280);
    if (v->battery[0])
        cr_text(&cr_small, x1 - 26 - cr_width(&cr_small, v->battery), top + 30, v->battery, 0xffffffU, 80);
    cr_fill(line - 6, first, line + 6, last, 0x1668b8U);
    for (int row = 0; row < v->count; row++) {
        int mid = first + row * 46, lit = row == v->at;
        u32 tone = lit ? 0xffffffU : 0x15181dU;
        if (lit) cr_box(x0 + 70, mid - 20, x1 - 24, mid + 20, 8, 0x15181dU);
        cr_box(line - (lit ? 16 : 10), mid - (lit ? 16 : 10), line + (lit ? 16 : 10),
               mid + (lit ? 16 : 10), lit ? 16 : 10, lit ? 0x15181dU : 0x1668b8U);
        cr_box(line - (lit ? 10 : 5), mid - (lit ? 10 : 5), line + (lit ? 10 : 5),
               mid + (lit ? 10 : 5), lit ? 10 : 5, 0xffffffU);
        cr_text(&cr_mid, x0 + 86, mid, cr_title(v->label[row], text, sizeof(text)), tone, 240);
        if (row == v->light) {
            int at = x1 - 60 - cr_width(&cr_small, v->value);
            cr_text(&cr_small, at, mid, v->value, tone, 80);
            cr_text(&cr_small, at - 16, mid, "<", tone, 20);
            cr_text(&cr_small, x1 - 54, mid, ">", tone, 20);
        }
    }
    int x = x0 + 26, y = bottom - 26;
    x = cr_text(&cr_small, x, y, "A  ", 0x1668b8U, 40);
    x = cr_text(&cr_small, x, y, cr_note(v->open, text, sizeof(text)), 0x555b66U, 150) + 24;
    x = cr_text(&cr_small, x, y, "B  ", 0x1668b8U, 40);
    cr_text(&cr_small, x, y, cr_note(v->back, text, sizeof(text)), 0x555b66U, 150);
    return (struct quick_rect){x0, top, x1, bottom};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    cr_into((u32 *)fb, CW, CW, RG34XX_FB_HEIGHT);
    cr_text_middle(&cr_big, 360, 230, goodbye_title(), 0x17181cU, 600);
}
#endif
