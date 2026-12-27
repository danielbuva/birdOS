/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Nightingale: a look for the menu (launcher/bird-look.h,
 * apps/nightingale/README.md). A night sky in deep blue and plum, drawn over
 * with fine gold lines as an old star atlas is. Each root of the menu is a
 * constellation that draws itself, a game without a picture gets one of its own
 * from its name, and the moon shows tonight's phase.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches, and every button does what it does there. This file only
 * draws. Part of bird-launcher.c, which includes it after bird-menu-extras.h.
 *
 * The screen is composed in a buffer of its own, and only the parts that differ
 * from what the screen holds are written. A constellation draws itself in
 * NG_DRAW_MS after a press and then the menu sleeps: nothing wakes while it is
 * still, and the clock and the moon change with the next press. The press is
 * answered by the first frame, which holds the new name and its stars.
 *
 * -DNIGHTINGALE_MOTION=0       constellations appear whole
 * -DLOOK_ANIMATE_AFTER_APPS    whole until applications are ready, then drawn
 * -DNIGHTINGALE_MOON_DAYS=n    the moon of n days from now, for films */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* for the clock */

#ifndef NIGHTINGALE_MOTION
#define NIGHTINGALE_MOTION 1
#endif
#ifndef NIGHTINGALE_MOON_DAYS
#define NIGHTINGALE_MOON_DAYS 0
#endif

#define NG_W 720
#define NG_H 480
#define NG_FRAME_MS 33U
#define NG_LINES_MS 420U   /* the lines are traced in this long */
#define NG_DRAW_MS 700U    /* and the engraving is full by then */
#define NG_ROWS_Y 128      /* the middle of the first row */
#define NG_PITCH 33

#define NG_GOLD 0xc9a86aU
#define NG_BRIGHT 0xf3dca4U
#define NG_IVORY 0xf2eadbU
#define NG_MUTED 0xaba0c8U
#define NG_DIM 0x716890U
#define NG_STAR 0xfff3d2U

#define NG_ALL 0
#define NG_FIGURE 1 /* only where a constellation is drawing itself */

static u32 ng_back[NG_W * NG_H] __attribute__((aligned(4096)));
/* What may be written while composing. */
static int ng_x0, ng_x1 = NG_W, ng_y0, ng_y1 = NG_H;

/* What the screen holds, as a sum for each quarter of each line. */
static u64 ng_shown_sum[NG_H][4];

static struct {
    int shown, live;
    u32 key;        /* what the constellation in view stands for */
    u64 since;      /* when it began to draw itself */
    u32 progress;   /* 0..NG_DRAW_MS */
    int box[4];     /* where it is */
} ng = {.key = 0xffffffffU};

static u64 ng_next_ms;
static u32 ng_picture_room, ng_picture_tall, ng_picture_place = 0xffffffffU;

static struct {
    char zone[64];
    u8 known, twelve;
} ng_clock;

static struct {
    u32 plate; /* which figure is unpacked, + 1 */
    u8 pixels[NG_BOX * NG_BOX];
} ng_cache;

/* ---- pixels ---- */

static inline u32 ng_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void ng_dot(int x, int y, u32 tone, u32 share) {
    if (x < ng_x0 || x >= ng_x1 || y < ng_y0 || y >= ng_y1 || !share) return;
    u32 *at = ng_back + (u32)y * NG_W + (u32)x;
    *at = ng_mix(*at, tone, share > 256U ? 256U : share);
}

static void ng_blend(int x, int y, int width, int height, u32 tone, u32 share) {
    for (int row = y < ng_y0 ? ng_y0 : y; row < y + height && row < ng_y1; row++)
        for (int at = x < ng_x0 ? ng_x0 : x; at < x + width && at < ng_x1; at++)
            ng_back[row * NG_W + at] = ng_mix(ng_back[row * NG_W + at], tone, share);
}

/* A mask in one colour. */
static void ng_mask(int x, int y, const u8 *mask, int width, int height, u32 tone, u32 alpha) {
    int left = x < ng_x0 ? ng_x0 - x : 0, right = x + width > ng_x1 ? ng_x1 - x : width;
    int top = y < ng_y0 ? ng_y0 - y : 0, bottom = y + height > ng_y1 ? ng_y1 - y : height;
    for (int row = top; row < bottom; row++) {
        u32 *out = ng_back + (u32)(y + row) * NG_W;
        const u8 *from = mask + row * width;
        for (int column = left; column < right; column++) {
            u32 a = from[column];
            if (!a) continue;
            out[x + column] = ng_mix(out[x + column], tone, (a + (a >> 7)) * alpha >> 8);
        }
    }
}

/* sin and cos of a turn in 512 parts, times 16384. */
static int ng_sin(u32 turn) { return ng_sine[turn & 511U]; }
static int ng_cos(u32 turn) { return ng_sine[(turn & 511U) + 128U]; }

static u32 ng_root(u64 value) {
    if (!value) return 0U;
    u64 root = 0U;
    u32 shift = (63U - (u32)__builtin_clzll(value)) & ~1U;
    if (shift > 40U) shift = 40U;
    for (u64 bit = 1ULL << shift; bit; bit >>= 2) {
        if (value >= root + bit) {
            value -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
    }
    return (u32)root;
}

/* A smooth line between two points given in 1/256 of a pixel. */
static void ng_line(int x0, int y0, int x1, int y1, u32 tone, u32 alpha) {
    int dx = x1 - x0, dy = y1 - y0;
    int steep = (dy < 0 ? -dy : dy) > (dx < 0 ? -dx : dx);
    if (steep) {
        int t = x0;
        x0 = y0, y0 = t, t = x1, x1 = y1, y1 = t;
        t = dx, dx = dy, dy = t;
    }
    if (x0 > x1) {
        int t = x0;
        x0 = x1, x1 = t, t = y0, y0 = y1, y1 = t;
        dx = -dx, dy = -dy;
    }
    if (!dx) return;
    for (int x = x0 >> 8; x <= x1 >> 8; x++) {
        int at = (x << 8) + 128;
        if (at < x0 || at > x1) continue;
        int y = y0 + (int)((long)(at - x0) * dy / dx) - 128;
        int row = y >> 8;
        u32 part = (u32)y & 255U;
        u32 a = (256U - part) * alpha >> 8, b = part * alpha >> 8;
        if (steep) {
            ng_dot(row, x, tone, a);
            ng_dot(row + 1, x, tone, b);
        } else {
            ng_dot(x, row, tone, a);
            ng_dot(x, row + 1, tone, b);
        }
    }
}

/* A thin ring. A pixel's distance from it is taken from the squares,
 * (d² - r²) / 2r, which near the ring is the distance itself: one root a line
 * and none a pixel. */
static void ng_ring(int cx, int cy, int radius, u32 tone, u32 alpha) {
    int out = radius + 2;
    int per = (128 << 12) / radius;
    if (cx + out < ng_x0 || cx - out >= ng_x1) return;
    for (int y = cy - out > ng_y0 ? cy - out : ng_y0; y <= cy + out && y < ng_y1; y++) {
        long dy = y - cy;
        long wide = (long)out * out - dy * dy;
        if (wide < 0) continue;
        int far = (int)ng_root((u64)wide) + 1;
        long narrow = (long)(radius - 2) * (radius - 2) - dy * dy;
        int near = narrow > 0 ? (int)ng_root((u64)narrow) : 0;
        long row = dy * dy - (long)radius * radius;
        u32 *pixels = ng_back + y * NG_W;
        for (int side = -1; side <= 1; side += 2) {
            /* The two arc spans can be clipped before choosing coverage. */
            int first = side < 0 ? cx - ng_x1 + 1 : ng_x0 - cx;
            int last = side < 0 ? cx - ng_x0 : ng_x1 - 1 - cx;
            if (first < near) first = near;
            if (side < 0 && first < 1) first = 1;
            if (last > far) last = far;
            for (int dx = first; dx <= last; dx++) {
                int d = (int)(((dx * dx + row) * per) >> 12);
                if (d < 0) d = -d;
                if (d < 256) {
                    u32 share = (u32)(256 - d) * alpha >> 8;
                    if (share) {
                        int x = cx + side * dx;
                        pixels[x] = ng_mix(pixels[x], tone, share > 256U ? 256U : share);
                    }
                }
            }
        }
    }
}

static void ng_sparkle(int x, int y, const u8 *mask, int size, u32 alpha) {
    ng_mask(x - size / 2, y - size / 2, mask, size, size, NG_STAR, alpha);
}

/* ---- the sky ---- */

static u32 ng_sky(int y, int odd) {
    static const u32 stop[4] = {0x0b1030, 0x171a47, 0x33204e, 0x43233f};
    static const int at[4] = {0, 170, 370, NG_H};
    int i = y < at[1] ? 0 : y < at[2] ? 1 : 2;
    u32 share = (u32)(y - at[i]) * 4096U / (u32)(at[i + 1] - at[i]);
    u32 tone = 0U;
    for (u32 shift = 0U; shift < 24U; shift += 8U) {
        u32 from = stop[i] >> shift & 255U, to = stop[i + 1] >> shift & 255U;
        u32 value = (from * (4096U - share) + to * share + (odd ? 3072U : 1024U)) >> 12;
        tone |= value << shift;
    }
    return tone;
}

static u32 ng_hash(u32 value) {
    value = (value ^ (value >> 16)) * 0x7feb352dU;
    value = (value ^ (value >> 15)) * 0x846ca68bU;
    return value ^ (value >> 16);
}

/* The sky inside the box: its colours, far stars, a faint milky way, and the
 * atlas's double rule. All computed, none kept. */
static void ng_clear(void) {
    for (int y = ng_y0; y < ng_y1; y++) {
        u32 *out = ng_back + (u32)y * NG_W;
        u32 even = ng_sky(y, y & 1), odd = ng_sky(y, !(y & 1));
        u64 pair = (u64)odd << 32 | even;
        xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
        int x = ng_x0 & ~1;
        for (;x+7<ng_x1;x+=8) {
            *(xrgb_quad *)(out+x) = quad;
            *(xrgb_quad *)(out+x+4) = quad;
        }
        for (;x<ng_x1;x+=2) *(u64 *)(out+x)=pair;
    }
    for (u32 i = 0U; i < 1100U; i++) {
        u32 a = ng_hash(i * 2U + 1U), b = ng_hash(i * 2U + 2U);
        int x = (int)(a % NG_W), y = (int)(b % NG_H);
        u32 alpha = 20U + (a >> 24) % 60U;
        if (i >= 300U) { /* the milky way: a band from corner to corner */
            y = NG_H - 40 - x * 5 / 9 + (int)(b % 71U) + (int)((b >> 8) % 71U) - 70;
            alpha = 14U + (a >> 24) % 34U;
        }
        ng_dot(x, y, 0xdcd4ffU, alpha);
        if (i < 36U) ng_sparkle(x, y, ng_small, NG_SMALL, 60U + (b >> 24) % 90U);
    }
    static const int frame[2][2] = {{9, 150}, {14, 70}};
    for (u32 i = 0U; i < 2U; i++) {
        int in = frame[i][0];
        u32 alpha = (u32)frame[i][1];
        ng_blend(in, in, NG_W - 2 * in, 1, NG_GOLD, alpha);
        ng_blend(in, NG_H - in - 1, NG_W - 2 * in, 1, NG_GOLD, alpha);
        ng_blend(in, in + 1, 1, NG_H - 2 * in - 2, NG_GOLD, alpha);
        ng_blend(NG_W - in - 1, in + 1, 1, NG_H - 2 * in - 2, NG_GOLD, alpha);
    }
    for (u32 i = 0U; i < 4U; i++)
        ng_sparkle(i & 1U ? NG_W - 12 : 12, i & 2U ? NG_H - 12 : 12, ng_large, NG_LARGE, 230U);
}

/* ---- letters ---- */

struct ng_font {
    const struct ng_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};

static const struct ng_font ng_big = {ng_big_glyphs, ng_big_bits, NG_BIG_MIDDLE, 4};
static const struct ng_font ng_mid_font = {ng_mid_glyphs, ng_mid_bits, NG_MID_MIDDLE, 3};
static const struct ng_font ng_small_font = {ng_small_glyphs, ng_small_bits, NG_SMALL_MIDDLE, 2};
static const struct ng_font ng_note = {ng_note_glyphs, ng_note_bits, NG_NOTE_MIDDLE, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int ng_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct ng_glyph *ng_next_glyph(const struct ng_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    int took = 1;
    for (; took <= more; took++) {
        if ((s[took] & 0xc0) != 0x80) {
            code = '?', took = 1;
            break;
        }
        code = code << 6 | (u32)(s[took] & 0x3f);
    }
    *text += took;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U
                         : code >= 160U && code < 256U ? code - 160U + 95U
                         : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32)];
}

static int ng_width(const struct ng_font *font, const char *text) {
    int width = 0;
    if (ng_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += ng_next_glyph(font, &text)->advance;
    return width;
}

/* From x, the middle of the capitals at y. Cuts with three dots what would pass
 * limit. Returns where it ended. */
static int ng_text(const struct ng_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int end = x + limit, pen = x;
    if (!alpha || limit <= 0) return x;
    if (ng_coded(text)) {
        int half = 4 * font->old_scale;
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - half < ng_y0 || y + half >= ng_y1 || x < ng_x0 || x >= ng_x1) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone, fits);
        return x + ng_width(font, text);
    }
    text = look_said(text);
    int cut = ng_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct ng_glyph *g = ng_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        ng_mask(pen + g->left, y + g->top - font->middle, font->bits + g->at, g->width, g->height,
                tone, alpha);
        pen += g->advance;
    }
    if (cut) pen = ng_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

static void ng_centred(const struct ng_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = ng_width(font, text);
    if (width > limit) width = limit;
    (void)ng_text(font, x - width / 2, y, text, tone, alpha, width);
}

static void ng_right(const struct ng_font *font, int x, int y, const char *text,
                     u32 tone, u32 alpha) {
    (void)ng_text(font, x - ng_width(font, text), y, text, tone, alpha, ng_width(font, text));
}

/* A long name on two lines, centred, broken at a space. */
static void ng_wrapped(const struct ng_font *font, int x, int y, const char *text,
                       u32 tone, int limit) {
    char first[96];
    u32 cut = 0U, at = 0U;
    if (ng_coded(text) || ng_width(font, text) <= limit) {
        ng_centred(font, x, y, text, tone, 256U, limit);
        return;
    }
    text = look_said(text);
    for (; text[at] && at + 1U < sizeof(first); at++) {
        first[at] = text[at];
        if (text[at] != ' ') continue;
        first[at] = 0;
        if (ng_width(font, first) > limit) break;
        first[at] = ' ';
        cut = at;
    }
    if (!cut) {
        ng_centred(font, x, y, text, tone, 256U, limit);
        return;
    }
    first[cut] = 0;
    ng_centred(font, x, y, first, tone, 256U, limit);
    ng_centred(font, x, y + 24, text + cut + 1U, tone, 256U, limit);
}

/* The menu's words are capitals. Here they are written as a title is. */
static const char *ng_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (ng_coded(label)) return label;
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

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *ng_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (ng_coded(name)) return name;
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

static const char *ng_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return ng_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        /* "GAME BOY" is words and "SNES" is not. */
        for (const char *at = name; *at; at++)
            if (*at == ' ') return ng_name(name, out, size);
        return name;
    }
    return ng_name(name, out, size);
}

/* A row's name, and its value if it is a setting or a figure. */
static const char *ng_row(u32 item, char *out, u32 size, const char **value, int *changes) {
    const char *name = item_name(item);
    char plain[96];
    *value = 0;
    *changes = 0;
    if (!name) return 0;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                               : info_text[node->target];
            u64 length = string_length(node->label);
            if (text[0] && length < string_length(text) && length < sizeof(plain)) {
                for (u64 i = 0U; i < length; i++) plain[i] = node->label[i];
                plain[length] = 0;
                *value = text + length;
                while (**value == ':' || **value == ' ') (*value)++;
                *changes = node->kind == MENU_KIND_SETTING;
                const char *shown = ng_case(plain, out, size, 0);
                if (shown != out) (void)append_text(out, 0U, shown);
                return out;
            }
        }
    }
    return ng_title(item, name, out, size);
}

/* ---- the time, the moon and the battery ---- */

struct ng_date { u32 year, hour, minute; };

/* Days since 1970 to a year (H. Hinnant's civil_from_days), and the time. */
static struct ng_date ng_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct ng_date date;
    date.year = (u32)(yoe + era * 400 + (mp < 10 ? 0 : 1));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long ng_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long ng_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = ng_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? ng_days((long)year + 1, 1, 1) : ng_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static __attribute__((noinline, minsize)) long ng_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = ng_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = ng_date_of(utc + rule->std * 60L).year;
    start = ng_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = ng_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read once, when the card is
 * there and the menu may use it. */
static __attribute__((noinline, minsize)) int ng_read_clock(void) {
    char text[1024];
    long count;
    if (ng_clock.known || !look_may_animate()) return 0;
    ng_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(ng_clock.zone) && line[5 + n] > ' ') {
                ng_clock.zone[n] = line[5 + n];
                n++;
            }
            ng_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) ng_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
    return count > 0;
}

static long ng_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return (long)now.sec;
}

/* sin and cos of an angle in thousandths of a degree, times 16384. */
static int ng_sin_milli(long milli) {
    long turn = milli % 360000;
    if (turn < 0) turn += 360000;
    long at = turn * 512 * 16 / 360000; /* 1/16 of a table step */
    int low = ng_sin((u32)(at >> 4)), high = ng_sin((u32)(at >> 4) + 1U);
    return low + (high - low) * (int)(at & 15) / 16;
}

/* The moon's angle from the sun in thousandths of a degree: 0 new, 180000 full.
 * The mean motions and the largest terms of J. Meeus, Astronomical Algorithms,
 * chapter 48: right to about a degree, which is two hours of the moon. */
static __attribute__((noinline, minsize)) long ng_moon_angle(long utc) {
    long t = utc - 946728000 + (long)NIGHTINGALE_MOON_DAYS * 86400; /* since 2000-01-01 noon */
    long d = (297850 + t * 12190749 / 86400 / 1000) % 360000;   /* mean elongation */
    long m = (357529 + t * 985600 / 86400 / 1000) % 360000;     /* the sun's anomaly */
    long n = (134963 + t * 13064993 / 86400 / 1000) % 360000;   /* the moon's */
    long angle = d + (6289L * ng_sin_milli(n) - 2100L * ng_sin_milli(m) +
                      1274L * ng_sin_milli(2 * d - n) + 658L * ng_sin_milli(2 * d) +
                      214L * ng_sin_milli(2 * n) + 110L * ng_sin_milli(d)) / 16384;
    angle %= 360000;
    return angle < 0 ? angle + 360000 : angle;
}

static const char *ng_phase_name(long angle) {
    static const char names[8][18] = {"new moon", "waxing crescent", "first quarter",
                                      "waxing gibbous", "full moon", "waning gibbous",
                                      "last quarter", "waning crescent"};
    /* The four named moments get about a day each side. */
    static const int edge[8] = {13, 77, 103, 167, 193, 257, 283, 347};
    int degrees = (int)(angle / 1000);
    for (int i = 0; i < 8; i++)
        if (degrees < edge[i]) return names[i];
    return names[0];
}

/* The moon as it is now, its middle at cx, cy. */
static void ng_moon_draw(int cx, int cy, const u8 *face, int size, long angle) {
    int r = size / 2;
    int cosine = ng_cos((u32)(angle * 512 / 360000));
    int waxing = angle < 180000;
    int lit_share = (16384 - cosine) / 2; /* 0 new .. 16384 full */
    /* Its halo, as wide and bright as it is lit. */
    int halo = r + r / 2;
    if (cx + halo < ng_x0 || cx - halo >= ng_x1 || cy + halo < ng_y0 || cy - halo >= ng_y1) return;
    u32 fade = (256U << 16) / (u32)(halo * halo - r * r);
    u32 shine = (u32)(lit_share >> 6);
    int top = cy - halo > ng_y0 ? cy - halo : ng_y0;
    int bottom = cy + halo + 1 < ng_y1 ? cy + halo + 1 : ng_y1;
    /* The open annulus is two exact row spans. Clip before shading;
     * strict squared-distance endpoints retain the original halo. */
    if (shine) for (int py = top; py < bottom; py++) {
        int y = py - cy, yy = y * y;
        if (yy >= halo * halo) continue;
        int extent = (int)ng_root((u64)(halo * halo - yy - 1));
        int inner = yy <= r * r ? (int)ng_root((u64)(r * r - yy)) + 1 : 0;
        int left = cx - extent, right = cx + extent + 1;
        if (left < ng_x0) left = ng_x0;
        if (right > ng_x1) right = ng_x1;
        u32 *out = ng_back + py * NG_W;
        for (int side = 0; side < 2; side++) {
            int begin = side ? cx + inner : left;
            int end = side ? right : cx - inner + 1;
            if (!side && !inner) end = cx;
            if (begin < left) begin = left;
            if (end > right) end = right;
            for (int px = begin; px < end; px++) {
                int x = px - cx, far = x * x + yy;
                u32 share = (u32)(halo * halo - far) * fade >> 16;
                u32 a = (share * share >> 8) * shine >> 10;
                if (a) out[px] = ng_mix(out[px], 0xf6dcb0U, a);
            }
        }
    }
    u32 bright[256], dark[256];
    for (u32 grain = 0; grain < 256U; grain++) {
        bright[grain] = grain << 16 | (grain * 240U / 255U) << 8 | grain * 208U / 255U;
        dark[grain] = ng_mix(0x1f1a42U, 0x8a80b0U, grain > 150U ? (grain - 150U) / 2U : 0U);
    }
    int left = cx - r, y0 = cy - r;
    int first = y0 < ng_y0 ? ng_y0 - y0 : 0, last = y0 + size > ng_y1 ? ng_y1 - y0 : size;
    int from = left < ng_x0 ? ng_x0 - left : 0, to = left + size > ng_x1 ? ng_x1 - left : size;
    for (int row = first; row < last; row++) {
        int y = 2 * row + 1 - size; /* twice the distance from the middle */
        long inside = (long)size * size - (long)y * y;
        if (inside < 0) continue;
        int wide = (int)ng_root((u64)inside << 14); /* half width, 1/256 pixel */
        int term = (int)((long)wide * cosine / 16384);
        u32 *out = ng_back + (y0 + row) * NG_W;
        const u8 *src = face + row * size;
        for (int column = from; column < to; column++) {
            int x = (2 * column + 1 - size) * 128;
            int edge = wide - (x < 0 ? -x : x) + 128;
            if (edge <= 0) continue;
            u32 cover = edge > 256 ? 256U : (u32)edge;
            int past = (waxing ? x - term : -x - term) + 128;
            u32 grain = src[column];
            u32 tone = past <= 0 ? dark[grain] : past >= 256 ? bright[grain]
                       : ng_mix(dark[grain], bright[grain], (u32)past);
            out[left + column] = cover == 256U ? tone : ng_mix(out[left + column], tone, cover);
        }
    }
    ng_ring(cx, cy, r, NG_GOLD, 110U);
}

/* The clock at x and the battery ending at end. */
BAR_PUT(nightingale_mark_put, ng_blend(x, y, 1, 1, colour, share))

static void ng_status(int x, int end, int y) {
    char text[16];
    u32 length;
    long now = ng_now();
    struct ng_date date = ng_date_of(now + ng_offset(now));
    if (ng_clock.twelve) date.hour = date.hour % 12U ? date.hour % 12U : 12U;
    length = append_number(text, 0U, date.hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    text[length] = 0;
    if (bar_clock()) (void)ng_text(&ng_small_font, x, y, text, NG_MUTED, 256U, 90);
    int right = end;
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? 0x9fe0b0U : battery_percent <= 15 ? 0xf0a090U : NG_MUTED;
        if (bar_battery_icon()) {
            int left = right - 24;
            ng_blend(left, y - 6, 22, 1, tone, 256U);
            ng_blend(left, y + 5, 22, 1, tone, 256U);
            ng_blend(left, y - 5, 1, 10, tone, 256U);
            ng_blend(left + 21, y - 5, 1, 10, tone, 256U);
            ng_blend(left + 22, y - 3, 2, 6, tone, 256U);
            ng_blend(left + 2, y - 3, (battery_percent * 18 + 99) / 100, 6, tone, 256U);
            right -= 30;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            ng_right(&ng_small_font, right, y, text, tone, 256U);
            right -= ng_width(&ng_small_font, text) + 8;
        }
    }
    (void)draw_bar_smooth(nightingale_mark_put, right, y - 9, NG_MUTED, BAR_REGULAR);
}

/* ---- constellations ---- */

struct ng_shape {
    int stars, lines;
    int x[12], y[12]; /* in the figure's -120..120 */
    u8 size[12];
    u8 line[14][2];
};

/* One of the nine engraved ones. */
static void ng_figure_shape(struct ng_shape *shape, u32 which) {
    shape->stars = ng_star_at[which + 1U] - ng_star_at[which];
    shape->lines = ng_line_at[which + 1U] - ng_line_at[which];
    for (int i = 0; i < shape->stars; i++) {
        const struct ng_star *star = &ng_stars[ng_star_at[which] + i];
        shape->x[i] = star->x, shape->y[i] = star->y, shape->size[i] = star->size;
    }
    for (int i = 0; i < shape->lines; i++) {
        shape->line[i][0] = ng_lines[ng_line_at[which] + i][0];
        shape->line[i][1] = ng_lines[ng_line_at[which] + i][1];
    }
}

/* A constellation of its own for a name: the same name, the same stars. */
static __attribute__((noinline, minsize)) void ng_named_shape(struct ng_shape *shape,
                                                              const char *name) {
    u32 seed = 2166136261U, joined = 1U;
    for (const char *at = name; *at; at++) seed = (seed ^ (u8)*at) * 16777619U;
    shape->stars = 6 + (int)(seed % 4U);
    for (int i = 0; i < shape->stars; i++) {
        int x = 0, y = 0;
        for (int tries = 0; tries < 24; tries++) {
            seed = ng_hash(seed + 0x9e3779b9U);
            x = (int)(seed % 201U) - 100, y = (int)((seed >> 12) % 181U) - 90;
            int near = 0;
            for (int j = 0; j < i; j++)
                near |= (x - shape->x[j]) * (x - shape->x[j]) +
                            (y - shape->y[j]) * (y - shape->y[j]) < 48 * 48;
            if (!near) break;
        }
        shape->x[i] = x, shape->y[i] = y;
        shape->size[i] = i == 0 ? 2 : (u8)((seed >> 24) % 2U);
    }
    /* Each next line reaches the nearest star not yet joined, so the drawing
     * travels and never jumps. */
    shape->lines = 0;
    while (shape->lines < shape->stars - 1) {
        int best = 1 << 30, from = 0, to = 0;
        for (int i = 0; i < shape->stars; i++)
            for (int j = 0; j < shape->stars; j++) {
                if (!(joined >> i & 1U) || joined >> j & 1U) continue;
                int far = (shape->x[i] - shape->x[j]) * (shape->x[i] - shape->x[j]) +
                          (shape->y[i] - shape->y[j]) * (shape->y[i] - shape->y[j]);
                if (far < best) best = far, from = i, to = j;
            }
        joined |= 1U << to;
        shape->line[shape->lines][0] = (u8)from;
        shape->line[shape->lines][1] = (u8)to;
        shape->lines++;
    }
}

/* The stars, and the lines as far as they have been traced. scale is in 1/256.
 * size 0 draws the small stars of the ring. */
static void ng_constellation(const struct ng_shape *shape, int cx, int cy, int scale,
                             u32 progress, u32 alpha, int large) {
    u32 traced = progress >= NG_LINES_MS ? 256U * (u32)shape->lines
                                         : progress * (u32)shape->lines * 256U / NG_LINES_MS;
    for (int i = 0; i < shape->lines && (u32)i * 256U < traced; i++) {
        u32 part = traced - (u32)i * 256U;
        if (part > 256U) part = 256U;
        int a = shape->line[i][0], b = shape->line[i][1];
        int x0 = (cx << 8) + shape->x[a] * scale, y0 = (cy << 8) + shape->y[a] * scale;
        int x1 = (cx << 8) + shape->x[b] * scale, y1 = (cy << 8) + shape->y[b] * scale;
        ng_line(x0, y0, x0 + (x1 - x0) * (int)part / 256, y0 + (y1 - y0) * (int)part / 256,
                NG_BRIGHT, alpha * 210U >> 8);
    }
    for (int i = 0; i < shape->stars; i++) {
        int x = cx + shape->x[i] * scale / 256, y = cy + shape->y[i] * scale / 256;
        u32 size = shape->size[i];
        if (!large) ng_sparkle(x, y, size > 1U ? ng_small : ng_tiny,
                               size > 1U ? NG_SMALL : NG_TINY, alpha);
        else if (size > 1U) ng_sparkle(x, y, ng_large, NG_LARGE, alpha);
        else if (size) ng_sparkle(x, y, ng_mid, NG_MID, alpha);
        else ng_sparkle(x, y, ng_small, NG_SMALL, alpha);
    }
}

/* An engraving, unpacked when it is first wanted. scale: 256 full size. */
static void ng_plate(u32 which, int cx, int cy, int scale, u32 alpha) {
    int size = NG_BOX * scale / 256;
    int left = cx - size / 2, top = cy - size / 2;
    if (!alpha || left >= ng_x1 || left + size <= ng_x0 || top >= ng_y1 || top + size <= ng_y0)
        return;
    if (ng_cache.plate != which + 1U) {
        u32 out = 0U;
        for (u32 at = ng_plate_at[which]; at < ng_plate_at[which + 1U]; at++) {
            u32 run = (ng_plates[at] >> 4) + 1U, tone = (ng_plates[at] & 15U) * 17U;
            while (run-- && out < sizeof(ng_cache.pixels)) ng_cache.pixels[out++] = (u8)tone;
        }
        ng_cache.plate = which + 1U;
    }
    u32 step = (256U << 16) / (u32)scale;
    int x0 = ng_x0 > left ? ng_x0 - left : 0, x1 = ng_x1 < left + size ? ng_x1 - left : size;
    int y0 = ng_y0 > top ? ng_y0 - top : 0, y1 = ng_y1 < top + size ? ng_y1 - top : size;
    for (int y = y0; y < y1; y++) {
        const u8 *from = ng_cache.pixels + ((u32)y * step >> 16) * NG_BOX;
        u32 *out = ng_back + (u32)(top + y) * NG_W + (u32)left;
        for (int x = x0; x < x1; x++) {
            u32 a = from[(u32)x * step >> 16];
            if (a) out[x] = ng_mix(out[x], NG_GOLD, a * alpha >> 8);
        }
    }
}

/* How full the engraving is at this moment of the drawing. */
static u32 ng_engraving(u32 progress) {
    return progress >= NG_DRAW_MS ? 200U : progress < 250U ? 0U : (progress - 250U) * 200U / 450U;
}

/* A root's figure, 0 to 8, or -1 for a tile that has none. */
static int ng_figure_of(u32 item) {
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return -1;
    u32 node = item & ITEM_INDEX;
    return node >= MENU_NODE_PLAY && node <= MENU_NODE_QUIT ? (int)(node - MENU_NODE_PLAY) : -1;
}

/* The root the page or list belongs to. */
static u32 ng_root_figure(void) {
    u32 node = view_node();
    for (u32 up = 0U; up < 8U && node && menu_node[node].parent; up++) node = menu_node[node].parent;
    return node >= MENU_NODE_PLAY && node <= MENU_NODE_QUIT ? node - MENU_NODE_PLAY : 0U;
}

/* ---- what is on the screen ---- */

static int ng_at_home(void) { return view == VIEW_MENU && !menu_page; }

static void ng_key_dot(int x, int y, int w, int h, u32 tone) { ng_blend(x, y, w, h, tone, 256U); }
/* A hint: the button in a small gold circle, its word after it. */
static int ng_hint(int x, int y, const char *button, const char *word, u32 alpha) {
    char title[48];
    const char *name = ng_case(word, title, sizeof(title), 1);
    int width = 26 + ng_width(&ng_small_font, name);
    if (alpha) {
        ng_ring(x + 9, y, 10, bird_key_fill(button, NG_GOLD), 200U);
        ng_centred(&ng_small_font, x + 9, y, bird_key_mark(button), NG_BRIGHT, alpha, 18);
        bird_key_over(button, x + 9, y, 18, NG_BRIGHT, ng_key_dot);
        (void)ng_text(&ng_small_font, x + 25, y, name, NG_IVORY, alpha * 3U / 4U, width);
    }
    return width;
}

/* What the buttons do, on one line about middle. */
static void ng_hints(int middle, int y) {
    const char *button[4], *word[4];
    u32 count = 0U;
    int total = -18;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        button[count] = "B", word[count++] = menu_word[WORD_KEEP];
        button[count] = "A", word[count++] = menu_word[WORD_REPLACE];
    } else {
        const char *action = selected_action();
        if (view != VIEW_MENU || menu_page)
            button[count] = "B",
            word[count++] = menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK];
        if (action) button[count] = "A", word[count++] = action;
        if (selected_can_be_favorite())
            button[count] = "Y",
            word[count++] = menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO];
        if (random_scope() != RANDOM_NONE) button[count] = "X", word[count++] = menu_word[WORD_RANDOM];
    }
    for (u32 i = 0U; i < count; i++) total += ng_hint(0, 0, button[i], word[i], 0U) + 18;
    int x = middle - total / 2;
    if (x < 24) x = 24;
    for (u32 i = 0U; i < count; i++) x += ng_hint(x, y, button[i], word[i], 256U) + 18;
}

/* What is queued, or what the menu has to say about the row. 0: nothing. */
static const char *ng_said(char *out, u32 size) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char head[48], name[96];
        const char *first = ng_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED],
                                    head, sizeof(head), 0);
        const char *second = ng_name(pending_launch_name(&pending_launch), name, sizeof(name));
        u32 length = 0U;
        for (; *first && length + 3U < size; first++) out[length++] = *first;
        out[length++] = ' ';
        out[length++] = ' ';
        for (; *second && length + 1U < size; second++) out[length++] = *second;
        out[length] = 0;
        return out;
    }
    const char *note = selected_note();
    return note ? ng_case(note, out, size, 1) : 0;
}

/* Where a root stands on the chart: clockwise from the top. */
static void ng_place(u32 i, u32 count, int *x, int *y) {
    u32 turn = i * 512U / (count ? count : 1U);
    *x = 246 + 166 * ng_sin(turn) / 16384;
    *y = 240 - 166 * ng_cos(turn) / 16384;
}

/* The chart's rings and degree marks. */
static void ng_chart(void) {
    ng_ring(246, 240, 208, NG_GOLD, 190U);
    ng_ring(246, 240, 198, NG_GOLD, 90U);
    ng_ring(246, 240, 128, NG_GOLD, 45U);
    for (u32 i = 0U; i < 72U; i++) {
        u32 turn = i * 512U / 72U;
        int from = i % 6U ? 203 : 198;
        ng_line(246 * 256 + from * ng_sin(turn) / 64, 240 * 256 - from * ng_cos(turn) / 64,
                246 * 256 + 208 * ng_sin(turn) / 64, 240 * 256 - 208 * ng_cos(turn) / 64,
                NG_GOLD, 140U);
    }
}

static void ng_home(void) {
    u32 count = current_count();
    struct ng_shape shape;
    char title[96], value_case[64], note[128];
    const char *value = 0;
    int changes = 0;
    u32 item = item_on_row(selection);
    const char *name = ng_row(item, title, sizeof(title), &value, &changes);
    const char *said = ng_said(note, sizeof(note));
    long angle = ng_moon_angle(ng_now());
    ng_chart();
    for (u32 i = 0U; i < count && i < 16U; i++) {
        int x, y, lit = i == selection;
        int figure = ng_figure_of(item_on_row(i));
        ng_place(i, count, &x, &y);
        if (figure >= 0) ng_figure_shape(&shape, (u32)figure);
        else ng_named_shape(&shape, item_name(item_on_row(i)) ? item_name(item_on_row(i)) : "");
        if (lit) {
            ng_ring(x, y, 30, NG_BRIGHT, 230U);
            ng_ring(x, y, 34, NG_GOLD, 80U);
        }
        ng_constellation(&shape, x, y, 56, NG_DRAW_MS, lit ? 256U : row_is_muted(i) ? 80U : 150U, 0);
    }
    int figure = ng_figure_of(item);
    if (figure >= 0) {
        ng_figure_shape(&shape, (u32)figure);
        ng_plate((u32)figure, 246, 240, 248, ng_engraving(ng.progress));
    } else {
        ng_named_shape(&shape, name ? name : "");
    }
    ng_constellation(&shape, 246, 240, 248, ng.progress, 256U, 1);
    ng.box[0] = 120, ng.box[1] = 114, ng.box[2] = 372, ng.box[3] = 366;

    ng_status(486, 694, 38);
    ng_moon_draw(588, 140, ng_moon, NG_MOON, angle);
    if (!menu_glyphs) ng_centred(&ng_note, 588, 232, ng_phase_name(angle), NG_MUTED, 256U, 224);
    ng_blend(548, 260, 34, 1, NG_GOLD, 170U);
    ng_blend(594, 260, 34, 1, NG_GOLD, 170U);
    ng_sparkle(588, 260, ng_mid, NG_MID, 220U);
    if (name) ng_centred(&ng_big, 588, 300, name, NG_IVORY, 256U, 228);
    if (value)
        ng_centred(&ng_mid_font, 588, 340, ng_case(value, value_case, sizeof(value_case), 0),
                   NG_BRIGHT, 256U, 228);
    if (said) ng_wrapped(&ng_note, 588, 374, said, NG_BRIGHT, 228);
    ng_hints(588, 440);
}

/* The page's figure, small, its name, the way to it and which part of a long
 * list this is. */
static void ng_head(int right) {
    char title[64], way[64], path[64], pages[16];
    const char *name;
    u32 count = current_count(), length;
    struct ng_shape shape;
    if (view == VIEW_ADD) name = menu_word[WORD_ADD_TO];
    else if (view == VIEW_CHOICES) name = item_name(choices.item);
    else if (view == VIEW_MENU) name = menu_node[menu_page].label;
    else name = current_sidebar_label();
    if (!name) return;
    name = view == VIEW_CHOICES ? ng_title(choices.item, name, title, sizeof(title))
                                : view == VIEW_ADD ? ng_case(name, title, sizeof(title), 1)
                                : ng_title(ITEM_NODE, name, title, sizeof(title));
    path[0] = 0;
    pages[0] = 0;
    if (view == VIEW_ADD) {
        const char *added = item_name(add_item);
        if (added) (void)append_text(path, 0U, added);
    } else if (view != VIEW_CHOICES) {
        length = current_breadcrumb(path, sizeof(path));
        u32 deeper = 0U;
        for (u32 i = 0U; i < length; i++) deeper |= path[i] == '/';
        if (!deeper) path[0] = 0;
    }
    if (view != VIEW_SEARCH && view != VIEW_CHOICES && count > MENU_PAGE_ROWS) {
        length = append_number(pages, 0U, viewport_first(view, selection) / MENU_PAGE_ROWS + 1U);
        pages[length++] = '/';
        length = append_number(pages, length, (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS);
        pages[length] = 0;
    }
    ng_figure_shape(&shape, ng_root_figure());
    ng_ring(58, 60, 28, NG_GOLD, 150U);
    ng_constellation(&shape, 58, 60, 46, NG_DRAW_MS, 256U, 0);
    const char *shown = path[0] ? ng_name(path, way, sizeof(way)) : 0;
    (void)ng_text(&ng_big, 100, shown || pages[0] ? 50 : 60, name, NG_IVORY, 256U, right - 100);
    if (shown) (void)ng_text(&ng_note, 101, 82, shown, NG_MUTED, 256U, right - 160);
    if (pages[0]) ng_right(&ng_small_font, right, 82, pages, NG_MUTED, 256U);
    ng_blend(30, 101, right - 30, 1, NG_GOLD, 120U);
    ng_sparkle(right, 101, ng_mid, NG_MID, 200U);
}

/* The bar under the chosen row: a gold rule around it and a star at its head. */
static void ng_bar(int x, int y, int width) {
    ng_blend(x + 1, y - 15, width - 2, 31, NG_GOLD, 46U);
    ng_blend(x + 2, y - 16, width - 4, 1, NG_BRIGHT, 210U);
    ng_blend(x + 2, y + 16, width - 4, 1, NG_BRIGHT, 210U);
    ng_blend(x, y - 14, 1, 29, NG_BRIGHT, 210U);
    ng_blend(x + width - 1, y - 14, 1, 29, NG_BRIGHT, 210U);
    ng_dot(x + 1, y - 15, NG_BRIGHT, 180U);
    ng_dot(x + width - 2, y - 15, NG_BRIGHT, 180U);
    ng_dot(x + 1, y + 15, NG_BRIGHT, 180U);
    ng_dot(x + width - 2, y + 15, NG_BRIGHT, 180U);
}

static void ng_entry(u32 row, int y, int right) {
    char title[96], value_case[64];
    const char *value = 0;
    int changes = 0, lit = row == selection;
    u32 item = item_on_row(row);
    const char *name = ng_row(item, title, sizeof(title), &value, &changes);
    if (!name) return;
    int muted = view == VIEW_MENU && row_is_muted(row);
    int mark = view == VIEW_ADD ? add_row_is_member(row)
                                : view != VIEW_FAVORITES && is_item_favorite(item);
    int end = right - 14;
    if (lit) {
        ng_bar(30, y, right - 30);
        ng_sparkle(42, y, ng_large, NG_LARGE, 256U);
    } else {
        ng_sparkle(42, y, ng_tiny, NG_TINY, muted ? 90U : 200U);
    }
    u32 ink = muted ? NG_DIM : lit ? 0xffffffU : NG_IVORY;
    if (value) {
        value = ng_case(value, value_case, sizeof(value_case), 0);
        if (changes) {
            ng_right(&ng_mid_font, end, y, ">", NG_BRIGHT, lit ? 256U : 110U);
            end -= ng_width(&ng_mid_font, ">") + 8;
        }
        int size = ng_width(&ng_mid_font, value);
        if (size > (right - 30) * 6 / 10) size = (right - 30) * 6 / 10;
        (void)ng_text(&ng_mid_font, end - size, y, value, NG_BRIGHT, 256U, size);
        end -= size + 8;
        if (changes) {
            ng_right(&ng_mid_font, end, y, "<", NG_BRIGHT, lit ? 256U : 110U);
            end -= ng_width(&ng_mid_font, "<") + 8;
        }
        end -= 8;
    }
    if (mark) {
        ng_sparkle(end - 8, y, ng_mid, NG_MID, 256U);
        end -= 24;
    }
    (void)ng_text(&ng_mid_font, 62, y, name, ink, 256U, end - 62);
}

/* The picture the list shows now, if it shows one. */
static int ng_has_picture(void) {
    return view_takes_pictures() && view != VIEW_ADD && picture_width &&
           picture_item == selected_game();
}

/* A game whose picture is still on its way: the launcher reads it once the
 * light rests on it. */
static int ng_picture_due(void) {
    return view_takes_pictures() && view != VIEW_ADD && selected_game() != ITEM_NONE &&
           picture_item != selected_game();
}

/* A plate's frame, empty, around w by h at x, y. */
static void ng_frame(int x, int y, int w, int h) {
    ng_blend(x - 8, y - 8, w + 16, 1, NG_GOLD, 220U);
    ng_blend(x - 8, y + h + 7, w + 16, 1, NG_GOLD, 220U);
    ng_blend(x - 8, y - 7, 1, h + 14, NG_GOLD, 220U);
    ng_blend(x + w + 7, y - 7, 1, h + 14, NG_GOLD, 220U);
    for (u32 i = 0U; i < 4U; i++)
        ng_sparkle(i & 1U ? x + w + 7 : x - 8, i & 2U ? y + h + 7 : y - 8, ng_mid, NG_MID, 240U);
}

static int ng_frame_left(int w, int room) {
    if (w < 200) return 590 - w / 2;
    return 692 - w - 4 > room ? 692 - w - 4 : room;
}

/* To the right of a list: the game's picture in a plate's frame, or the game's
 * own constellation, or the moon over the page's figure. */
static void ng_beside(int room) {
    char title[96];
    struct ng_shape shape;
    u32 item = current_count() ? item_on_row(selection) : ITEM_NONE;
    const char *name = item != ITEM_NONE ? item_name(item) : 0;
    ng_status(486, 694, 38);
    struct look_lines told;
    if (view == VIEW_ADD || !look_lines(&told, in_small)) told.who[0] = told.what[0] = 0;
    else {
        /* The words sit at the foot of this side, under whatever is there. */
        ng_centred(&ng_note, 590, 398, told.who, NG_MUTED, 256U, 260);
        ng_centred(&ng_note, 590, 420, told.what, NG_MUTED, 200U, 260);
    }
    if (ng_has_picture()) {
        int w = (int)picture_width, h = (int)picture_height;
        int x = ng_frame_left(w, room), y = 68;
        ng_frame(x, y, w, h);
        if (x >= ng_x0 && x + w <= ng_x1 && y >= ng_y0 && y + h <= ng_y1)
            art_draw(ng_back + (u32)y * NG_W + (u32)x, NG_W, picture_blocks, picture_width,
                     picture_height);
        if (name && y + h + 40 < (told.who[0] ? 396 : 420))
            ng_wrapped(&ng_note, x + w / 2, y + h + 32, ng_name(name, title, sizeof(title)),
                       NG_MUTED, w < 200 ? 200 : w);
        return;
    }
    /* In a list with pictures the frame waits for the next one. */
    if (ng_picture_room && ng_picture_due()) {
        ng_frame(ng_frame_left((int)ng_picture_room, room), 68, (int)ng_picture_room,
                 (int)ng_picture_tall);
        return;
    }
    if (name && item < ITEM_NODE) {
        ng_named_shape(&shape, name);
        ng_ring(590, 218, 116, NG_GOLD, 110U);
        ng_ring(590, 218, 108, NG_GOLD, 45U);
        ng_constellation(&shape, 590, 218, 220, ng.progress, 256U, 1);
        ng.box[0] = 474, ng.box[1] = 102, ng.box[2] = 706, ng.box[3] = 334;
        ng_wrapped(&ng_note, 590, 362, ng_name(name, title, sizeof(title)), NG_IVORY, 218);
        return;
    }
    u32 figure = ng_root_figure();
    long angle = ng_moon_angle(ng_now());
    ng_moon_draw(590, 100, ng_moon_small, NG_MOON_SMALL, angle);
    if (!menu_glyphs) ng_centred(&ng_note, 590, 150, ng_phase_name(angle), NG_MUTED, 256U, 210);
    ng_figure_shape(&shape, figure);
    ng_plate(figure, 590, 276, 214, ng_engraving(ng.progress));
    ng_constellation(&shape, 590, 276, 214, ng.progress, 256U, 1);
    ng.box[0] = 480, ng.box[1] = 164, ng.box[2] = 700, ng.box[3] = 390;
}

/* A page, a list or "Add to": the rows one under another. */
static void ng_list(void) {
    char note[128];
    u32 count = current_count(), first = viewport_first(view, selection);
    const char *said = ng_said(note, sizeof(note));
    /* The rows give way to the widest picture of this list, and keep that
     * width, so that they don't move with each game. */
    u32 place = view_code();
    if (place != ng_picture_place)
        ng_picture_place = place, ng_picture_room = ng_picture_tall = 0U;
    if (ng_has_picture() && ng_picture_room < picture_width) ng_picture_room = picture_width;
    if (ng_has_picture() && ng_picture_tall < picture_height) ng_picture_tall = picture_height;
    int right = 462;
    if (ng_picture_room && 692 - (int)ng_picture_room - 24 < right)
        right = 692 - (int)ng_picture_room - 24;
    ng_head(right);
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        ng_entry(first + i, NG_ROWS_Y + (int)i * NG_PITCH, right);
    if (!count && view != VIEW_MENU)
        ng_centred(&ng_mid_font, (30 + right) / 2, NG_ROWS_Y, "...", NG_MUTED, 256U, 200);
    ng_beside(right + 16);
    if (said) ng_centred(&ng_note, 360, 420, said, NG_BRIGHT, 256U, 660);
    ng_hints(360, 448);
}

/* A game's or a system's emulator and power. */
static void ng_choice(void) {
    char note[128];
    const char *said = ng_said(note, sizeof(note));
    ng_head(690);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = ng_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = 168 + (int)row * 72, lit = row == selection;
        int fixed = !row && !choices.emulators;
        int right = 650;
        if (lit) ng_bar(70, y, 580);
        (void)ng_text(&ng_mid_font, 94, y,
                      ng_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      fixed ? NG_DIM : NG_IVORY, 256U, 180);
        if (!fixed) {
            ng_right(&ng_mid_font, right - 12, y, ">", NG_BRIGHT, 256U);
            right -= 34;
        }
        int size = ng_width(&ng_mid_font, value);
        if (size > 300) size = 300;
        (void)ng_text(&ng_mid_font, right - size, y, value, fixed ? NG_DIM : NG_BRIGHT, 256U, size);
        if (!fixed) ng_right(&ng_mid_font, right - size - 10, y, "<", NG_BRIGHT, 256U);
    }
    if (said) ng_centred(&ng_note, 360, 340, said, NG_BRIGHT, 256U, 620);
    ng_hints(360, 448);
}

/* What was typed, four finds and the keys. */
static void ng_find(void) {
    char text[SEARCH_MAX + 8U], hint[64];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    ng_head(690);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = ng_text(&ng_mid_font, 62, 124, text, NG_IVORY, 256U, 520);
        ng_blend(end + 3, 112, 2, 24, NG_BRIGHT, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        ng_right(&ng_small_font, 686, 124, text, NG_MUTED, 256U);
        if (!search_count)
            ng_centred(&ng_mid_font, 360, 164,
                       ng_case(menu_word[WORD_NO_MATCH], hint, sizeof(hint), 1), NG_MUTED, 256U, 500);
    } else {
        (void)ng_text(&ng_note, 62, 124,
                      ng_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1), NG_MUTED, 256U,
                      600);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        ng_entry(first + i, 160 + (int)i * NG_PITCH, 690);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = 90 + (int)search_key_column(key) * 54;
        int y = 298 + (int)search_key_row(key) * 33;
        int width = wide ? 108 : 54;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : ng_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        if (lit) ng_bar(x + 4, y, width - 8);
        ng_centred(wide ? &ng_small_font : &ng_mid_font, x + width / 2, y, label,
                   lit ? 0xffffffU : NG_IVORY, 256U, width);
    }
    ng_hints(360, 448);
}

/* ---- a frame ---- */

/* Writes to the screen the quarters of lines that changed. */
static void ng_present(void) {
    int known = ng.shown;
    for (int y = ng_y0; y < ng_y1; y++)
        for (int part = ng_x0 / 180; part < (ng_x1 + 179) / 180; part++) {
            const u64 *from = (const u64 *)(ng_back + (u32)y * NG_W + (u32)part * 180U);
            u64 sum = 0xcbf29ce484222325ULL;
            /* Keep the same order and hash, with fewer loop branches. */
            for (u32 i = 0U; i < 88U; i += 4U) {
                sum = (sum ^ from[i]) * 0x100000001b3ULL;
                sum = (sum ^ from[i+1]) * 0x100000001b3ULL;
                sum = (sum ^ from[i+2]) * 0x100000001b3ULL;
                sum = (sum ^ from[i+3]) * 0x100000001b3ULL;
            }
            sum = (sum ^ from[88]) * 0x100000001b3ULL;
            sum = (sum ^ from[89]) * 0x100000001b3ULL;
            if (known && sum == ng_shown_sum[y][part]) continue;
            ng_shown_sum[y][part] = sum;
            volatile xrgb_quad *to = (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE +
                                                            (u64)(u32)part * 720U);
            const xrgb_quad *quad = (const xrgb_quad *)from;
            for (u32 n = 0U; n < 44U; n += 2U) { to[n] = quad[n]; to[n+1] = quad[n+1]; }
            to[44] = quad[44];
            BIRD_PROFILE_RECTANGLE(part * 180, y, 180, 1);
        }
    framebuffer_barrier();
}

/* The screen, or only the drawing constellation's box, as it is this moment. */
static void ng_compose(int what) {
    if (what == NG_FIGURE && ng.shown) {
        ng_x0 = ng.box[0] & ~1, ng_y0 = ng.box[1];
        ng_x1 = (ng.box[2] + 1) & ~1, ng_y1 = ng.box[3];
    } else {
        ng_x0 = 0, ng_x1 = NG_W, ng_y0 = 0, ng_y1 = NG_H;
    }
    int drawn[4] = {ng_x0, ng_y0, ng_x1, ng_y1};
    ng_clear();
    u8 *screen = (u8 *)fb;
    fb = (volatile u8 *)ng_back; /* for the letters of the other languages */
    ng.box[0] = ng.box[1] = ng.box[2] = ng.box[3] = 0;
    if (ng_at_home()) ng_home();
    else if (view == VIEW_SEARCH) ng_find();
    else if (view == VIEW_CHOICES) ng_choice();
    else ng_list();
    fb = (volatile u8 *)screen;
    ng_x0 = drawn[0], ng_y0 = drawn[1], ng_x1 = drawn[2], ng_y1 = drawn[3];
    ng_present();
    ng_x0 = 0, ng_x1 = NG_W, ng_y0 = 0, ng_y1 = NG_H;
    ng.shown = 1;
}

/* A movement answers a press, so it starts at once, card or no card. The other
 * variant waits for applications, to be measured against this one. */
static int ng_motion_allowed(void) {
#if !NIGHTINGALE_MOTION
    return 0;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return look_may_animate();
#else
    return 1;
#endif
}

/* What the constellation in view stands for: the root on Home, the game in a
 * list, the page elsewhere. 0xffffffff: none moves here. */
static u32 ng_key(void) {
    if (view == VIEW_SEARCH || view == VIEW_CHOICES) return 0xffffffffU;
    if (ng_at_home()) return 0x80000000U | selection;
    u32 item = current_count() ? item_on_row(selection) : ITEM_NONE;
    if (item < ITEM_NODE) return ng_has_picture() || (ng_picture_room && ng_picture_due()) ? 0xffffffffU : item;
    return 0x40000000U | ng_root_figure();
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    (void)ng_read_clock();
    u64 now = boot_ms();
    u32 key = ng_key();
    if (key != ng.key) {
        int move = ng.shown && key != 0xffffffffU && ng_motion_allowed();
        ng.key = key;
        /* One frame of it already, so that the first frame shows the press. */
        ng.since = now - NG_FRAME_MS;
        ng.live = move;
    }
    ng.progress = ng.live && now - ng.since < NG_DRAW_MS ? (u32)(now - ng.since) : NG_DRAW_MS;
    ng_compose(NG_ALL);
    ng_next_ms = boot_ms() + NG_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the sky and the empty chart. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    ng_clear();
    ng_chart();
    ng_present();
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static int ng_moving(void) { return ng.shown && ng.live && !saver && !menu_dim_level; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!ng_moving()) return timeout_ms;
    wait = ng_next_ms > now ? ng_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    /* The clock's zone comes with the card: draw once more if there is one. */
    if (look_hold_over(now) && ng_read_clock() && ng.shown) ng_compose(NG_ALL);
    if (!ng_moving() || now < ng_next_ms) return;
    ng_next_ms = now + NG_FRAME_MS;
    ng.progress = now - ng.since < NG_DRAW_MS ? (u32)(now - ng.since) : NG_DRAW_MS;
    if (ng.progress == NG_DRAW_MS) ng.live = 0;
    ng_compose(NG_FIGURE);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void ng_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) ng_back[row * 720 + column] = tone;
}

static void ng_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        ng_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* Night sky: a few stars, and a gold line that joins the rows like a constellation. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 18;
    ng_x0 = 0, ng_x1 = NG_W, ng_y0 = 0, ng_y1 = NG_H;
    ng_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, NG_GOLD);
    ng_slab(x0, top, x1, bottom, r, 0x120f2aU);
    for (u32 i = 0U; i < 22U; i++)
        ng_qfill(x0 + 8 + (int)(i * 97U % 384U), top + 6 + (int)(i * 53U % (u32)(h - 14)), 2, 2, i % 3U ? NG_DIM : 0xf2ead0U);
    ng_qfill(x0 + 27, top + 82, 1, (v->count - 1) * 46, NG_GOLD);
    (void)ng_text(&ng_big, x0 + 26, top + 30, v->title, NG_GOLD, 256U, 220);
    if (v->battery[0])
        (void)ng_text(&ng_small_font, x1 - 26 - ng_width(&ng_small_font, v->battery), top + 30, v->battery, NG_MUTED, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0x1a1530U : 0xf2ead0U;
        if (lit) ng_slab(x0 + 38, mid - 20, x1 - 18, mid + 20, 20, NG_GOLD);
        ng_slab(x0 + 22, mid - 6, x0 + 33, mid + 6, 5, lit ? 0xfff6d8U : NG_GOLD);
        if (row == v->light) {
            (void)ng_text(&ng_mid_font, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= ng_width(&ng_mid_font, v->value);
            (void)ng_text(&ng_mid_font, end, mid, v->value, tone, 256U, 90);
            (void)ng_text(&ng_mid_font, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)ng_text(&ng_mid_font, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = ng_text(&ng_small_font, x, y, "A ", NG_GOLD, 256U, 40) + 8;
    x = ng_text(&ng_small_font, x, y, v->open, NG_MUTED, 256U, 130) + 24;
    x = ng_text(&ng_small_font, x, y, "B ", NG_GOLD, 256U, 40) + 8;
    (void)ng_text(&ng_small_font, x, y, v->back, NG_MUTED, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(ng_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
/* The sky as it is, tonight's moon in the middle of it. */
static void look_goodbye(void) {
    ng_x0 = 0, ng_x1 = NG_W, ng_y0 = 0, ng_y1 = NG_H;
    ng_clear();
    ng_moon_draw(360, 190, ng_moon, NG_MOON, ng_moon_angle(ng_now()));
    ng_sparkle(214, 126, ng_large, NG_LARGE, 230U);
    ng_sparkle(516, 262, ng_mid, NG_MID, 200U);
    ng_sparkle(488, 104, ng_small, NG_SMALL, 200U);
    char word[48];
    ng_centred(&ng_big, 360, 352, ng_case(goodbye_word, word, sizeof(word), 1), NG_IVORY, 256U, 600);
    ng.shown = 0;
    ng_present();
}
#endif
