/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Halcyon: a look for the menu (launcher/bird-look.h, apps/halcyon/README.md).
 * A quiet evening sea and one small island at the top that holds everything.
 * On Home it is as big as the root's name; A grows it into the list, only as
 * far as the list needs, and B draws it in again. Named after the bird that
 * was said to nest on a floating island and calm the water. The idea of one
 * shape that changes to fit what it holds comes from Tide Island
 * (github.com/enhaoswen/Tide-island); the shape, drawing and code are ours.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches, and every button does what it does there. This file only
 * draws. Part of bird-launcher.c, which includes it after bird-menu-extras.h.
 *
 * Only the island is drawn: the sea is painted once, and after that a change
 * composes and copies the box around the island, old size and new. Nothing moves
 * unless a button was pressed, a movement ends within half a second and the
 * menu sleeps again. A press is drawn at once, with the first step of the
 * movement in it, and the next press turns the movement from where it is.
 *
 * -DHALCYON_MOTION=0           the island jumps to its size
 * -DLOOK_ANIMATE_AFTER_APPS    jump until applications are ready, then move
 * Both exist to be measured against the plain build. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* for the clock */

#ifndef HALCYON_MOTION
#define HALCYON_MOTION 1
#endif

#define HY_W 720
#define HY_H 480
#define HY_TOP 18           /* the island hangs here */
#define HY_MIDDLE 360
#define HY_WIDEST 696
#define HY_ROW 34           /* a row of the list */
#define HY_FRAME_MS 16U
#define HY_FADE_MS 130U
/* The spring, per frame, in 1/256: pull towards the goal, and what is left of
 * the speed. A little past the goal, then back: settled in about 0.3 s. */
#define HY_PULL 58
#define HY_KEEP 150

#define HY_INK 0x0a1520U    /* the island */
#define HY_PAPER 0xf1f5f2U
#define HY_RIM 0x1b7183U    /* its wet edge */
#define HY_MUTED 0x86a2adU
#define HY_DIM 0x4d6773U
#define HY_TEAL 0x27c2d4U   /* the kingfisher's back */
#define HY_ORANGE 0xff9a4dU /* and its breast */

static u32 hy_back[HY_W * HY_H] __attribute__((aligned(4096)));
/* What may be written while composing. */
static int hy_x0, hy_x1 = HY_W, hy_y0, hy_y1 = HY_H;

static struct {
    int w, h, vw, vh, goal_w, goal_h; /* 1/256 of a pixel */
    int live;
    u64 changed; /* when the contents were last new */
    u32 key;
    int fading;
} hy = {.key = 0xffffffffU};

static int hy_shown;               /* a whole frame is on the screen */
static int hy_box[4];              /* what the last frame drew: x0, y0, x1, y1 */
static u64 hy_next_ms;
static u32 hy_picture_room;        /* width kept for pictures in this list */
static u32 hy_picture_tall;        /* and height */
static u32 hy_picture_place = 0xffffffffU;

static struct {
    char zone[64];
    u8 known, twelve;
} hy_clock;

/* ---- pixels ---- */

static inline u32 hy_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void hy_span(int y, int x0, int x1, u32 tone) {
    u32 *out = hy_back + (u32)y * HY_W;
    if (x0 < hy_x0) x0 = hy_x0;
    if (x1 > hy_x1) x1 = hy_x1;
    if (x0 >= x1) return;
    if (x0 & 1) out[x0++] = tone;
    for (; x0 + 1 < x1; x0 += 2) *(u64 *)(out + x0) = (u64)tone << 32 | tone;
    if (x0 < x1) out[x0] = tone;
}

static void hy_blend(int x, int y, int width, int height, u32 tone, u32 share) {
    for (int row = y < hy_y0 ? hy_y0 : y; row < y + height && row < hy_y1; row++)
        for (int at = x < hy_x0 ? hy_x0 : x; at < x + width && at < hy_x1; at++)
            hy_back[row * HY_W + at] = hy_mix(hy_back[row * HY_W + at], tone, share);
}

/* A bar with round ends. */
static void hy_bar(int x, int y, int width, int height, u32 tone, u32 share) {
    for (int row = 0; row < height; row++) {
        int d = 2 * row + 1 - height, inset = 0, r = height;
        while (inset < height / 2 && (r - 2 * inset - 1) * (r - 2 * inset - 1) + d * d > r * r)
            inset++;
        hy_blend(x + inset, y + row, width - 2 * inset, 1, tone, share);
    }
}

/* A mask in one colour. */
static void hy_mask(int x, int y, const u8 *mask, int width, int height, u32 tone, u32 alpha) {
    for (int row = 0; row < height; row++) {
        if (y + row < hy_y0 || y + row >= hy_y1) continue;
        u32 *out = hy_back + (u32)(y + row) * HY_W;
        const u8 *from = mask + row * width;
        for (int column = 0; column < width; column++) {
            u32 a = from[column];
            if (!a || x + column < hy_x0 || x + column >= hy_x1) continue;
            out[x + column] = hy_mix(out[x + column], tone, (a + (a >> 7)) * alpha >> 8);
        }
    }
}

/* ---- the sea ---- */

#define HY_HORIZON 300

/* One row's colour: evening sky to the horizon, then darker water. Two shades
 * in turn, so a slow gradient shows no steps. */
static u32 hy_sea(int y, int odd) {
    static const u32 stop[4] = {0x0d2236, 0x2b6170, 0x123648, 0x07131f};
    static const int at[4] = {0, HY_HORIZON, HY_HORIZON + 1, HY_H};
    int i = y <= HY_HORIZON ? 0 : 2;
    u32 share = (u32)(y - at[i]) * 4096U / (u32)(at[i + 1] - at[i]);
    u32 tone = 0U;
    if (share > 4095U) share = 4095U;
    share += odd ? 8U : 0U;
    for (u32 shift = 0U; shift < 24U; shift += 8U) {
        u32 from = stop[i] >> shift & 255U, to = stop[i + 1] >> shift & 255U;
        u32 value = (from * (4096U - share) + to * share + (odd ? 3072U : 1024U)) >> 12;
        tone |= (value > 255U ? 255U : value) << shift;
    }
    return tone;
}

/* The sea inside the box, out of sight. It is computed, not kept: no second
 * screen in memory. */
static void hy_clear(void) {
    /* A few strokes of light on the water. */
    static const short glint[][3] = {
        {322, 326, 76}, {334, 300, 42}, {334, 386, 30}, {350, 336, 58}, {368, 352, 26},
        {388, 310, 92}, {410, 344, 40}, {436, 318, 62}, {452, 96, 34},  {420, 604, 46},
        {346, 612, 22}, {374, 108, 28}, {458, 540, 20},
    };
    for (int y = hy_y0; y < hy_y1; y++) {
        u32 *out = hy_back + (u32)y * HY_W;
        u32 even = hy_sea(y, y & 1), odd = hy_sea(y, !(y & 1));
        u64 pair = (u64)odd << 32 | even;
        int x = hy_x0 & ~1;
        for (; x < hy_x1; x += 2) *(u64 *)(out + x) = pair;
    }
    for (u32 i = 0U; i < sizeof(glint) / sizeof(glint[0]); i++)
        hy_blend(glint[i][1], glint[i][0], glint[i][2], 2, HY_TEAL, 34U);
}

/* ---- the island ---- */

static u32 hy_root(u64 value) {
    u64 root = 0U;
    for (u64 bit = 1ULL << 30; bit; bit >>= 2) {
        if (value >= root + bit) {
            value -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
    }
    return (u32)root;
}

/* How far in from the side, in 1/256 of a pixel, the island's edge is at row
 * `down` (1/256 from its top): small round corners above, and below a long
 * shallow curve, as a floating nest has. */
static int hy_inset(int down, int height, int top_r, int low_rx, int low_ry) {
    int dy, rx, ry;
    if (down < top_r << 8) {
        dy = (top_r << 8) - down, rx = ry = top_r;
    } else if (down > height - (low_ry << 8)) {
        dy = down - (height - (low_ry << 8)), rx = low_rx, ry = low_ry;
    } else {
        return 0;
    }
    u64 r = (u64)ry << 8;
    u64 y = (u64)dy > r ? r : (u64)dy;
    return (int)((r - hy_root(r * r - y * y)) * (u64)rx / (u64)ry);
}

/* The island filled, its edge smoothed. x, y, w, h in pixels. */
static void hy_shape(int x, int y, int w, int h, u32 tone, u32 alpha) {
    int low_ry = 46 - (h - 120) / 6, top_r = 18, low_rx;
    if (low_ry < 30) low_ry = 30;
    if (low_ry > 46) low_ry = 46;
    if (low_ry > h - top_r) low_ry = h - top_r;
    low_rx = low_ry * 8 / 5;
    if (low_rx > w / 2) low_rx = w / 2;
    for (int row = 0; row < h; row++) {
        if (y + row < hy_y0 || y + row >= hy_y1) continue;
        /* Four samples down the row. */
        int in[4], least = 1 << 30, most = 0;
        for (int s = 0; s < 4; s++) {
            in[s] = hy_inset(row * 256 + 32 + s * 64, h << 8, top_r, low_rx, low_ry);
            if (in[s] < least) least = in[s];
            if (in[s] > most) most = in[s];
        }
        int first = least >> 8, solid = (most + 255) >> 8;
        if (solid > w / 2) solid = w / 2;
        if (alpha >= 256U) hy_span(y + row, x + solid, x + w - solid, tone);
        else hy_blend(x + solid, y + row, w - 2 * solid, 1, tone, alpha);
        for (int column = first; column < solid; column++) {
            u32 cover = 0U;
            for (int s = 0; s < 4; s++) {
                int part = (column + 1) * 256 - in[s];
                cover += part <= 0 ? 0U : part >= 256 ? 256U : (u32)part;
            }
            u32 share = (cover >> 2) * alpha >> 8;
            hy_blend(x + column, y + row, 1, 1, tone, share);
            hy_blend(x + w - 1 - column, y + row, 1, 1, tone, share);
        }
    }
}

/* ---- letters ---- */

struct hy_font {
    const struct hy_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct hy_font hy_big = {hy_big_glyphs, hy_big_bits, HY_BIG_ASCENT, 4};
static const struct hy_font hy_mid = {hy_mid_glyphs, hy_mid_bits, HY_MID_ASCENT, 2};
static const struct hy_font hy_small = {hy_small_glyphs, hy_small_bits, HY_SMALL_ASCENT, 1};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int hy_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct hy_glyph *hy_next_glyph(const struct hy_font *font, const char **text) {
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

static int hy_width(const struct hy_font *font, const char *text) {
    int width = 0;
    if (hy_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += hy_next_glyph(font, &text)->advance;
    return width;
}

/* From x, the middle of the letters at y. Cuts with three dots what would pass
 * limit. Returns where it ended. */
static int hy_text(const struct hy_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int middle = font->ascent * 62 / 100;
    int end = x + limit, pen = x;
    if (!alpha || limit <= 0) return x;
    if (hy_coded(text)) {
        int half = 4 * font->old_scale;
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - half < hy_y0 || y + half >= hy_y1) return x;
        int top = y - 7 * font->old_scale / 2;
        u32 colour = hy_mix(HY_INK, tone, alpha);
        u32 length = (u32)string_length(text);
        if (length > fits && fits >= 3U) {
            u32 prefix = fits - 3U;
            if (prefix && (u8)text[prefix - 1U] > menu_glyphs[0] &&
                (u8)text[prefix - 1U] < 0x20U) prefix--;
            draw_text_limited(x, top, text, font->old_scale, colour, prefix);
            draw_text(x + (int)prefix * 6 * font->old_scale, top, "...", font->old_scale, colour);
        } else draw_text_limited(x, top, text, font->old_scale, colour, fits);
        return x + (int)length * 6 * font->old_scale;
    }
    text = look_said(text);
    int cut = hy_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct hy_glyph *g = hy_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        hy_mask(pen + g->left, y + g->top - middle, font->bits + g->at, g->width, g->height,
                tone, alpha);
        pen += g->advance;
    }
    if (cut) pen = hy_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

static void hy_centred(const struct hy_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = hy_width(font, text);
    if (width > limit) width = limit;
    (void)hy_text(font, x - width / 2, y, text, tone, alpha, width);
}

static void hy_right(const struct hy_font *font, int x, int y, const char *text,
                     u32 tone, u32 alpha) {
    (void)hy_text(font, x - hy_width(font, text), y, text, tone, alpha, hy_width(font, text));
}

/* The menu's words are capitals. Here they are written as a title is. */
static const char *hy_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (hy_coded(label)) return label;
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
static const char *hy_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (hy_coded(name)) return name;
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

static const char *hy_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return hy_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        /* "GAME BOY" is words and "SNES" is not. */
        for (const char *at = name; *at; at++)
            if (*at == ' ') return hy_name(name, out, size);
        return name;
    }
    return hy_name(name, out, size);
}

/* A row's name, and its value if it is a setting or a figure. */
static const char *hy_row(u32 item, char *out, u32 size, const char **value, int *changes) {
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
                const char *shown = hy_case(plain, out, size, 0);
                if (shown != out) (void)append_text(out, 0U, shown);
                return out;
            }
        }
    }
    return hy_title(item, name, out, size);
}

/* ---- the time and the battery ---- */

struct hy_date { u32 year, hour, minute; };

/* Days since 1970 to a year (H. Hinnant's civil_from_days), and the time. */
static struct hy_date hy_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct hy_date date;
    date.year = (u32)(yoe + era * 400 + (mp < 10 ? 0 : 1));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long hy_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long hy_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = hy_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? hy_days((long)year + 1, 1, 1) : hy_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long hy_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = hy_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = hy_date_of(utc + rule->std * 60L).year;
    start = hy_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = hy_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void hy_read_clock(void) {
    char text[1024];
    long count;
    if (hy_clock.known || !look_may_animate()) return;
    hy_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(hy_clock.zone) && line[5 + n] > ' ') {
                hy_clock.zone[n] = line[5 + n];
                n++;
            }
            hy_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) hy_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

BAR_PUT(halcyon_mark_put, hy_blend(x, y, 1, 1, colour, share))

/* The clock and the battery, ending at x. Not redrawn by themselves: nothing
 * wakes for them. */
static void hy_status(int clock_x, int battery_end, int y, u32 alpha) {
    struct timespec now = {0, 0};
    char text[16];
    u32 length;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    struct hy_date date = hy_date_of((long)now.sec + hy_offset((long)now.sec));
    if (hy_clock.twelve) date.hour = date.hour % 12U ? date.hour % 12U : 12U;
    length = append_number(text, 0U, date.hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    text[length] = 0;
    if (bar_clock()) (void)hy_text(&hy_small, clock_x, y, text, HY_MUTED, alpha, 80);
    if (battery_percent < 0 || battery_percent > 100) {
        (void)draw_bar_smooth(halcyon_mark_put, battery_end, y - 9, HY_MUTED, BAR_REGULAR);
        return;
    }
    u32 tone = charging_state == 1 ? HY_TEAL : battery_percent <= 15 ? HY_ORANGE : HY_MUTED;
    int x = battery_end;
    if (bar_battery_icon()) {
        x -= 24;
        hy_blend(x, y - 6, 22, 1, tone, alpha);
        hy_blend(x, y + 5, 22, 1, tone, alpha);
        hy_blend(x, y - 5, 1, 10, tone, alpha);
        hy_blend(x + 21, y - 5, 1, 10, tone, alpha);
        hy_blend(x + 22, y - 3, 2, 6, tone, alpha);
        hy_blend(x + 2, y - 4, (battery_percent * 18 + 99) / 100, 8, tone, alpha);
        x -= 6;
    }
    if (bar_battery_percent()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        hy_right(&hy_small, x, y, text, tone, alpha);
        x -= hy_width(&hy_small, text) + 8;
    }
    (void)draw_bar_smooth(halcyon_mark_put, x, y - 9, HY_MUTED, BAR_REGULAR);
}

static void hy_kingfisher(int x, int y, u32 alpha) {
    static const u32 tone[3] = {HY_TEAL, HY_ORANGE, 0x9fb4bcU};
    for (u32 layer = 0U; layer < 3U; layer++)
        hy_mask(x, y, hy_bird + layer * HY_BIRD_W * HY_BIRD_H, HY_BIRD_W, HY_BIRD_H, tone[layer],
                alpha);
}

/* ---- what the island holds, and how big that makes it ---- */

/* The island is measured (draw 0) and drawn (draw 1) by the same code, so the
 * two can't disagree. left, top and width are where it will come to rest. */
struct hy_plan {
    int width, height;
    int draw, now; /* now: how wide the island is this frame */
    int left;
    u32 alpha; /* of contents that are new */
};

/* The contents are laid out between the island's sides as they are while
 * it grows, so no name is cut at its edge. plan->width is the width it will
 * have. */
static void hy_place(struct hy_plan *plan) {
    int now = plan->now < 268 ? 268 : plan->now; /* Home's narrowest */
    if (plan->width > HY_WIDEST) plan->width = HY_WIDEST;
    if (plan->width > now) plan->width = now;
    plan->left = HY_MIDDLE - plan->width / 2;
}

static void hy_dot(int x, int y, int w, int h, u32 tone) { hy_blend(x, y, w, h, tone, 256U); }
/* A hint: the button in orange, its word after it. Draws if alpha. Returns how
 * wide it is. */
static int hy_hint(int x, int y, const char *button, const char *word, u32 alpha) {
    char title[48];
    const char *name = hy_case(word, title, sizeof(title), 1);
    int first = hy_width(&hy_small, button) + 6, width = first + hy_width(&hy_small, name);
    if (alpha) {
        (void)hy_text(&hy_small, x, y, bird_key_mark(button), HY_ORANGE, alpha, first);
        bird_key_over(button, x + (first - 6) / 2, y, 14, HY_ORANGE, hy_dot);
        (void)hy_text(&hy_small, x + first, y, name, HY_PAPER, alpha * 3U / 4U, width - first + 4);
    }
    return width;
}

/* What the buttons do, centred on one line. */
static void hy_hints(int y, u32 alpha) {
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
    for (u32 i = 0U; i < count; i++) total += hy_hint(0, 0, button[i], word[i], 0U) + 18;
    int x = HY_MIDDLE - total / 2;
    for (u32 i = 0U; i < count; i++) x += hy_hint(x, y, button[i], word[i], alpha) + 18;
}

/* What is queued, or what the menu has to say about the row. 0: nothing. */
static const char *hy_note(char *out, u32 size) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char head[48], name[96];
        const char *first = hy_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED],
                                    head, sizeof(head), 0);
        const char *second = hy_name(pending_launch_name(&pending_launch), name, sizeof(name));
        u32 length = 0U;
        for (; *first && length + 3U < size; first++) out[length++] = *first;
        out[length++] = ' ';
        out[length++] = ' ';
        for (; *second && length + 1U < size; second++) out[length++] = *second;
        out[length] = 0;
        return out;
    }
    const char *note = selected_note();
    return note ? hy_case(note, out, size, 1) : 0;
}

/* Home: the root's name between two arrows, and a dot for each. */
static void hy_home(struct hy_plan *plan) {
    char title[96], note[128], value_case[64];
    const char *value = 0;
    int changes = 0;
    u32 count = current_count();
    const char *name = hy_row(item_on_row(selection), title, sizeof(title), &value, &changes);
    const char *said = hy_note(note, sizeof(note));
    int wide = name ? hy_width(&hy_big, name) + 108 : 0;
    int dots = (int)count * 18 + 110;
    int below = said ? hy_width(&hy_small, said) + 80 : 0;
    if (wide < dots) wide = dots;
    if (wide < 268) wide = 268;
    /* Room for the marks beside the bird. */
    if (wide < 330 && menu_marks & (MARK_SHOWN)) wide = 330;
    if (wide < below) wide = below;
    if (wide > HY_WIDEST) wide = HY_WIDEST;
    plan->width = wide;
    plan->height = 126 + (value ? 24 : 0) + (said ? 24 : 0);
    if (!plan->draw) return;
    hy_place(plan); /* the arrows ride on the island's sides while it widens */
    int middle = HY_TOP;
    hy_status(plan->left + 24, plan->left + plan->width - 24, middle + 24, 256U);
    hy_kingfisher(HY_MIDDLE - HY_BIRD_W / 2, middle + 8, 256U);
    if (name) {
        hy_centred(&hy_big, HY_MIDDLE, middle + 62, name, HY_PAPER, plan->alpha, plan->width - 92);
        (void)hy_text(&hy_big, plan->left + 22, middle + 60, "<", HY_ORANGE, 256U, 30);
        hy_right(&hy_big, plan->left + plan->width - 22, middle + 60, ">", HY_ORANGE,
                 256U);
    }
    int y = middle + 92;
    if (value) {
        hy_centred(&hy_mid, HY_MIDDLE, y, hy_case(value, value_case, sizeof(value_case), 0),
                   HY_TEAL, plan->alpha, plan->width - 60);
        y += 24;
    }
    for (u32 i = 0U; i < count; i++) {
        int x = HY_MIDDLE - (int)count * 9 + (int)i * 18;
        if (i == selection) hy_bar(x + 2, y - 4, 14, 8, HY_TEAL, 256U);
        else hy_bar(x + 6, y - 3, 6, 6, row_is_muted(i) ? HY_DIM : HY_MUTED, 256U);
    }
    if (said)
        hy_centred(&hy_small, HY_MIDDLE, y + 24, said, HY_TEAL, plan->alpha, plan->width - 56);
}

/* One row of a grown island. Returns how wide it wants the island. */
static int hy_entry(struct hy_plan *plan, u32 row, int y, int room) {
    char title[96], value_case[64];
    const char *value = 0;
    int changes = 0, lit = row == selection;
    u32 item = item_on_row(row);
    const char *name = hy_row(item, title, sizeof(title), &value, &changes);
    if (!name) return 0;
    int muted = view == VIEW_MENU && row_is_muted(row);
    int mark = view == VIEW_ADD ? add_row_is_member(row)
                                : view != VIEW_FAVORITES && is_item_favorite(item);
    if (value) value = hy_case(value, value_case, sizeof(value_case), 0);
    int value_width = value ? hy_width(&hy_mid, value) + (changes ? 36 : 0) + 26 : 0;
    int wants = hy_width(&hy_mid, name) + value_width + (mark ? 22 : 0) + 76;
    if (!plan->draw) return wants;
    int x = plan->left + 16, width = room - 32, end = x + width - 16;
    if (lit) hy_bar(x, y - 16, width, 32, HY_TEAL, 256U);
    u32 ink = lit ? HY_INK : muted ? HY_DIM : HY_PAPER;
    u32 alpha = lit ? 256U : plan->alpha;
    if (value) {
        u32 tone = lit ? HY_INK : HY_TEAL;
        if (changes) {
            hy_right(&hy_mid, end, y, ">", lit ? HY_INK : HY_ORANGE, alpha);
            end -= hy_width(&hy_mid, ">") + 8;
        }
        int size = hy_width(&hy_mid, value);
        if (size > width * 6 / 10) size = width * 6 / 10;
        (void)hy_text(&hy_mid, end - size, y, value, tone, alpha, size);
        end -= size + 8;
        if (changes) {
            hy_right(&hy_mid, end, y, "<", lit ? HY_INK : HY_ORANGE, alpha);
            end -= hy_width(&hy_mid, "<") + 8;
        }
        end -= 10;
    }
    if (mark) {
        hy_bar(end - 8, y - 4, 8, 8, lit ? HY_INK : HY_ORANGE, 256U);
        end -= 18;
    }
    (void)hy_text(&hy_mid, x + 16, y, name, ink, alpha, end - x - 16);
    return wants;
}

/* The name of the page, the way to it, which part of a long list, the time. */
static void hy_head(struct hy_plan *plan) {
    char title[64], way[64], path[64], pages[16];
    const char *name;
    u32 count = current_count(), length;
    if (view == VIEW_ADD) name = menu_word[WORD_ADD_TO];
    else if (view == VIEW_CHOICES) name = item_name(choices.item);
    else if (view == VIEW_MENU) name = menu_node[menu_page].label;
    else name = current_sidebar_label();
    if (!name) return;
    name = view == VIEW_CHOICES ? hy_title(choices.item, name, title, sizeof(title))
                                : hy_title(ITEM_NODE, name, title, sizeof(title));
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
    const char *shown = path[0] ? hy_name(path, way, sizeof(way)) : 0;
    if (view != VIEW_SEARCH && view != VIEW_CHOICES && count > MENU_PAGE_ROWS) {
        length = append_number(pages, 0U, viewport_first(view, selection) / MENU_PAGE_ROWS + 1U);
        pages[length++] = '/';
        length = append_number(pages, length, (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS);
        pages[length] = 0;
    }
    if (!plan->draw) {
        int wants = hy_width(&hy_big, name) + 262;
        int second = (shown ? hy_width(&hy_small, shown) : 0) + hy_width(&hy_small, pages) + 72;
        if (wants < second) wants = second;
        if (plan->width < wants) plan->width = wants;
        return;
    }
    int left = plan->left + 32, right = plan->left + plan->width - 24;
    (void)hy_text(&hy_big, left, HY_TOP + 30, name, HY_PAPER, plan->alpha, right - (menu_marks & (MARK_SHOWN) ? 206 : 160) - left);
    hy_status(right - (menu_marks & (MARK_SHOWN) ? 190 : 144), right, HY_TOP + 26, 256U);
    if (shown)
        (void)hy_text(&hy_small, left, HY_TOP + 57, shown, HY_MUTED, plan->alpha,
                      plan->width - 120);
    if (pages[0]) hy_right(&hy_small, right, HY_TOP + 57, pages, HY_MUTED, plan->alpha);
    hy_blend(plan->left + 24, HY_TOP + 70, plan->width - 48, 1, HY_TEAL, 90U);
}

#define HY_ROWS_Y (HY_TOP + 90) /* the middle of the first row */

/* The picture the list shows now, if it shows one. */
static int hy_has_picture(void) {
    return view_takes_pictures() && view != VIEW_ADD && picture_width &&
           picture_item == selected_game();
}

/* A page, a list or "Add to": the rows one under another. */
static void hy_list(struct hy_plan *plan) {
    char note[128];
    u32 count = current_count(), first = viewport_first(view, selection), shown = 0U;
    const char *said = hy_note(note, sizeof(note));
    u32 place = view_code();
    int draw = plan->draw, room, wants = 380;
    if (place != hy_picture_place)
        hy_picture_place = place, hy_picture_room = hy_picture_tall = 0U;
    if (hy_has_picture()) {
        if (hy_picture_room < picture_width) hy_picture_room = picture_width;
        if (hy_picture_tall < picture_height) hy_picture_tall = picture_height;
    }
    int side = hy_picture_room ? (int)hy_picture_room + 16 : 0;
    /* Measure the rows first: they set the width the head is drawn to. */
    plan->draw = 0;
    for (; shown < MENU_PAGE_ROWS && first + shown < count; shown++) {
        int row = hy_entry(plan, first + shown, 0, 0) + side;
        if (wants < row) wants = row;
    }
    if (said && wants < hy_width(&hy_small, said) + 64) wants = hy_width(&hy_small, said) + 64;
    if (plan->width < wants) plan->width = wants;
    hy_head(plan);
    if (plan->width > HY_WIDEST) plan->width = HY_WIDEST;
    int body = (int)(shown ? shown : 1U) * HY_ROW;
    if (body < (int)hy_picture_tall) body = (int)hy_picture_tall;
    struct look_lines told;
    if (view == VIEW_ADD || !look_lines(&told, in_small)) told.who[0] = told.what[0] = 0;
    int lines = (told.who[0] != 0) + (told.what[0] != 0);
    plan->height = 76 + body + (said ? 24 : 0) + lines * 22 + 40;
    if (!draw) return;
    plan->draw = 1;
    hy_place(plan);
    hy_head(plan);
    room = plan->width - side;
    for (u32 i = 0U; i < shown; i++)
        (void)hy_entry(plan, first + i, HY_ROWS_Y + (int)i * HY_ROW, room);
    if (!count && view != VIEW_MENU)
        hy_centred(&hy_mid, HY_MIDDLE, HY_ROWS_Y, "...", HY_MUTED, plan->alpha, 200);
    if (hy_has_picture()) {
        int x = plan->left + plan->width - 24 - (int)picture_width, y = HY_ROWS_Y - 14;
        if (x >= hy_x0 && x + (int)picture_width <= hy_x1 && y >= hy_y0 &&
            y + (int)picture_height <= hy_y1)
            art_draw(hy_back + (u32)y * HY_W + (u32)x, HY_W, picture_blocks, picture_width,
                     picture_height);
    }
    int y = HY_ROWS_Y + body - 6;
    if (lines) {
        hy_centred(&hy_small, HY_MIDDLE, y, told.who, HY_PAPER, plan->alpha, plan->width - 48);
        if (told.what[0])
            hy_centred(&hy_small, HY_MIDDLE, y + 22, told.what, HY_MUTED, plan->alpha,
                       plan->width - 48);
        y += lines * 22;
    }
    if (said) {
        hy_centred(&hy_small, HY_MIDDLE, y, said, HY_TEAL, plan->alpha, plan->width - 48);
        y += 24;
    }
    hy_hints(y + 2, plan->alpha);
}

/* A game's or a system's emulator and power. */
static void hy_choice(struct hy_plan *plan) {
    char note[128];
    const char *said = hy_note(note, sizeof(note));
    int wants = 520;
    if (said && wants < hy_width(&hy_small, said) + 64) wants = hy_width(&hy_small, said) + 64;
    int draw = plan->draw;
    plan->width = wants;
    plan->draw = 0;
    hy_head(plan);
    if (plan->width > HY_WIDEST) plan->width = HY_WIDEST;
    plan->height = 76 + 2 * 46 + (said ? 24 : 0) + 40;
    plan->draw = draw;
    if (!draw) return;
    hy_place(plan);
    hy_head(plan);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = hy_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = HY_ROWS_Y + 4 + (int)row * 46, lit = row == selection;
        int fixed = !row && !choices.emulators;
        int left = plan->left + 16, right = plan->left + plan->width - 32;
        u32 ink = lit ? HY_INK : fixed ? HY_DIM : HY_PAPER;
        if (lit) hy_bar(left, y - 18, plan->width - 32, 36, HY_TEAL, 256U);
        (void)hy_text(&hy_mid, left + 16, y,
                      hy_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      ink, plan->alpha, 160);
        if (!fixed) {
            hy_right(&hy_mid, right, y, ">", lit ? HY_INK : HY_ORANGE, 256U);
            right -= 22;
        }
        int size = hy_width(&hy_mid, value);
        if (size > plan->width - 260) size = plan->width - 260;
        (void)hy_text(&hy_mid, right - size, y, value, ink, plan->alpha, size);
        if (!fixed) hy_right(&hy_mid, right - size - 8, y, "<", lit ? HY_INK : HY_ORANGE, 256U);
    }
    int y = HY_ROWS_Y + 2 * 46;
    if (said) {
        hy_centred(&hy_small, HY_MIDDLE, y, said, HY_TEAL, plan->alpha, plan->width - 48);
        y += 24;
    }
    hy_hints(y + 2, plan->alpha);
}

/* What was typed, four finds and the keys. */
static void hy_find(struct hy_plan *plan) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    u32 rows = search_count > first ? search_count - first : 0U;
    if (rows > SEARCH_ROWS) rows = SEARCH_ROWS;
    if (!rows && search_length) rows = 1U; /* "no games found" */
    plan->width = 600;
    plan->height = 76 + (int)(rows + 1U) * HY_ROW + (int)SEARCH_KEY_ROWS * 34 + 30;
    if (!plan->draw) return;
    hy_place(plan);
    hy_head(plan);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = hy_text(&hy_mid, plan->left + 32, HY_ROWS_Y, text, HY_PAPER, 256U,
                          plan->width - 120);
        hy_blend(end + 3, HY_ROWS_Y - 11, 2, 22, HY_ORANGE, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        hy_right(&hy_small, plan->left + plan->width - 32, HY_ROWS_Y, text, HY_MUTED, 256U);
        if (!search_count) {
            char none[64];
            hy_centred(&hy_mid, HY_MIDDLE, HY_ROWS_Y + HY_ROW,
                       hy_case(menu_word[WORD_NO_MATCH], none, sizeof(none), 1), HY_MUTED, 256U,
                       400);
        }
    } else {
        char hint[64];
        (void)hy_text(&hy_mid, plan->left + 32, HY_ROWS_Y,
                      hy_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1), HY_MUTED, 256U,
                      plan->width - 64);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        (void)hy_entry(plan, first + i, HY_ROWS_Y + (int)(i + 1U) * HY_ROW, plan->width);
    int top = HY_ROWS_Y + (int)(rows + 1U) * HY_ROW + 2;
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = HY_MIDDLE - 270 + (int)search_key_column(key) * 54;
        int y = top + (int)search_key_row(key) * 34;
        int width = wide ? 108 : 54;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : hy_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        if (lit) hy_bar(x + 4, y - 16, width - 8, 32, HY_TEAL, 256U);
        hy_centred(wide ? &hy_small : &hy_mid, x + width / 2, y, label, lit ? HY_INK : HY_PAPER,
                   256U, width);
    }
}

static int hy_at_home(void) { return view == VIEW_MENU && !menu_page; }

static void hy_hold_island(struct hy_plan *plan) {
    if (hy_at_home()) hy_home(plan);
    else if (view == VIEW_SEARCH) hy_find(plan);
    else if (view == VIEW_CHOICES) hy_choice(plan);
    else hy_list(plan);
}

/* ---- movement ---- */

/* A movement answers a press, so it starts at once, card or no card. The other
 * variant waits for applications, to be measured against this one. */
static int hy_motion_allowed(void) {
#if !HALCYON_MOTION
    return 0;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return look_may_animate();
#else
    return 1;
#endif
}

/* One side of the spring, one frame on. 1: still moving. */
static int hy_spring(int *x, int *v, int goal) {
    *v = (*v + (goal - *x) * HY_PULL / 256) * HY_KEEP / 256;
    *x += *v;
    int far = goal - *x;
    if (far > -200 && far < 200 && *v > -160 && *v < 160) {
        *x = goal;
        *v = 0;
        return 0;
    }
    return 1;
}

static void hy_step(void) {
    int wide = hy_spring(&hy.w, &hy.vw, hy.goal_w);
    int high = hy_spring(&hy.h, &hy.vh, hy.goal_h);
    hy.live = wide | high;
}

/* What the island holds is new when it is another page or, on Home, another
 * root. Moving the light down a list is not. */
static u32 hy_key(void) {
    return view_code() << 8 | (hy_at_home() ? selection + 1U : 0U);
}

static void hy_follow(u64 now) {
    struct hy_plan plan = {0, 0, 0, 0, 0, 256U};
    u32 key = hy_key();
    int move = hy_motion_allowed();
    hy_hold_island(&plan);
    int goal_w = plan.width * 256, goal_h = plan.height * 256;
    if (key != hy.key) {
        if (hy.key != 0xffffffffU && move) hy.changed = now, hy.fading = 1;
        hy.key = key;
    }
    if (!hy_shown || !move) {
        hy.w = hy.goal_w = goal_w;
        hy.h = hy.goal_h = goal_h;
        hy.vw = hy.vh = hy.live = hy.fading = 0;
    } else if (goal_w != hy.goal_w || goal_h != hy.goal_h) {
        hy.goal_w = goal_w;
        hy.goal_h = goal_h;
        hy_step(); /* one step already, so the first frame shows the press */
    }
}

/* ---- a frame ---- */

static void hy_blit(int x0, int y0, int x1, int y1) {
    u32 wait = 0U;
    x0 &= ~3; /* sixteen bytes a store */
    x1 = (x1 + 3) & ~3;
    (void)sys_ioctl(fb_fd, 0x40044620UL /* FBIO_WAIT_VSYNC */, &wait);
    for (int y = y0; y < y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(hy_back + (u32)y * HY_W + x0);
        volatile xrgb_quad *to =
            (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE + (u64)x0 * 4U);
        for (int n = (x1 - x0) / 4; n > 0; n--) *to++ = *from++;
    }
    BIRD_PROFILE_RECTANGLE(x0, y0, x1 - x0, y1 - y0);
    framebuffer_barrier();
}

/* Composes the island as it is this moment and puts its box, and the box it
 * had, on the screen. The first time, the whole screen. */
static void hy_compose(void) {
    u64 now = boot_ms();
    struct hy_plan plan = {0, 0, 1, 0, 0, 256U};
    int w = hy.w >> 8, h = hy.h >> 8;
    if (w > HY_W - 4) w = HY_W - 4;
    if (h > HY_H - HY_TOP - 2) h = HY_H - HY_TOP - 2;
    int x = HY_MIDDLE - w / 2;
    int box[4] = {x - 2, HY_TOP - 2, x + w + 2, HY_TOP + h + 28};
    if (box[3] > HY_H) box[3] = HY_H;
    if (hy.fading) {
        u64 age = now - hy.changed;
        /* Never from nothing: the first frame must already answer the press. */
        if (age >= HY_FADE_MS) hy.fading = 0;
        else plan.alpha = 100U + (u32)age * 156U / HY_FADE_MS;
    }
    if (!hy_shown) { /* the whole screen, once */
        hy_x0 = 0, hy_x1 = HY_W, hy_y0 = 0, hy_y1 = HY_H;
    } else {
        hy_x0 = box[0] < hy_box[0] ? box[0] : hy_box[0];
        hy_y0 = box[1] < hy_box[1] ? box[1] : hy_box[1];
        hy_x1 = box[2] > hy_box[2] ? box[2] : hy_box[2];
        hy_y1 = box[3] > hy_box[3] ? box[3] : hy_box[3];
    }
    /* What is copied out is composed whole. */
    hy_x0 = hy_x0 < 0 ? 0 : hy_x0 & ~3;
    hy_x1 = hy_x1 > HY_W ? HY_W : (hy_x1 + 3) & ~3;
    int drawn[4] = {hy_x0, hy_y0, hy_x1, hy_y1};
    hy_clear();
    /* The island, its bright edge below, and its light on the water. */
    hy_shape(x, HY_TOP + 2, w, h, HY_RIM, 256U);
    hy_shape(x, HY_TOP, w, h, HY_INK, 256U);
    hy_bar(HY_MIDDLE - w * 3 / 10, HY_TOP + h + 9, w * 6 / 10, 3, HY_TEAL, 80U);
    hy_bar(HY_MIDDLE - w * 2 / 10, HY_TOP + h + 16, w * 4 / 10, 3, HY_TEAL, 48U);
    hy_bar(HY_MIDDLE - w / 10, HY_TOP + h + 23, w * 2 / 10, 2, HY_TEAL, 28U);
    /* The contents stand where they will rest, and show as far as the island
     * has come. */
    plan.left = HY_MIDDLE - (hy.goal_w >> 9);
    plan.now = w;
    if (hy_x0 < x + 6) hy_x0 = x + 6;
    if (hy_x1 > x + w - 6) hy_x1 = x + w - 6;
    if (hy_y1 > HY_TOP + h - 6) hy_y1 = HY_TOP + h - 6;
    u8 *screen = (u8 *)fb;
    fb = (volatile u8 *)hy_back; /* for the letters of the other languages */
    hy_hold_island(&plan);
    fb = (volatile u8 *)screen;
    hy_x0 = 0, hy_x1 = HY_W, hy_y0 = 0, hy_y1 = HY_H;
    hy_blit(drawn[0], drawn[1], drawn[2], drawn[3]);
    for (u32 i = 0U; i < 4U; i++) hy_box[i] = box[i];
    hy_shown = 1;
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    hy_read_clock();
    hy_follow(boot_ms());
    hy_compose();
    hy_next_ms = boot_ms() + HY_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the sea. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    hy_x0 = 0, hy_x1 = HY_W, hy_y0 = 0, hy_y1 = HY_H;
    hy_clear();
    for (u32 i = 0U; i < HY_W * HY_H; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(hy_back + i);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* Every button keeps the plain menu's meaning: Left and Right already go from
 * root to root on Home, A opens and B goes back. */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static int hy_moving(void) {
    return hy_shown && !saver && !menu_dim_level && (hy.live || hy.fading);
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!hy_moving()) return timeout_ms;
    wait = hy_next_ms > now ? hy_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) hy_read_clock(); /* the next frame has the zone */
    if (!hy_moving() || now < hy_next_ms) return;
    hy_next_ms = now + HY_FRAME_MS;
    if (hy.live) hy_step();
    hy_compose();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void hy_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) hy_back[row * HY_W + column] = tone;
}

static void hy_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        hy_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* The island's card: teal sea at the top, sand-white below, the chosen line orange. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 22;
    hy_x0 = 0, hy_x1 = HY_W, hy_y0 = 0, hy_y1 = HY_H;
    hy_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, HY_RIM);
    hy_slab(x0, top, x1, bottom, r, HY_PAPER);
    hy_slab(x0, top, x1, top + 56, 22, HY_TEAL);
    hy_qfill(x0, top + 34, x1 - x0, 22, HY_TEAL);
    for (int x = x0; x < x1 - 20; x += 40) hy_slab(x + 4, top + 50, x + 36, top + 62, 6, HY_PAPER);
    (void)hy_text(&hy_big, x0 + 26, top + 30, v->title, HY_INK, 256U, 220);
    if (v->battery[0])
        (void)hy_text(&hy_small, x1 - 26 - hy_width(&hy_small, v->battery), top + 30, v->battery, HY_DIM, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? HY_INK : HY_INK;
        if (lit) hy_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 20, HY_ORANGE);
        if (row == v->light) {
            (void)hy_text(&hy_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= hy_width(&hy_mid, v->value);
            (void)hy_text(&hy_mid, end, mid, v->value, tone, 256U, 90);
            (void)hy_text(&hy_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)hy_text(&hy_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = hy_text(&hy_small, x, y, "A ", HY_RIM, 256U, 40) + 8;
    x = hy_text(&hy_small, x, y, v->open, HY_DIM, 256U, 130) + 24;
    x = hy_text(&hy_small, x, y, "B ", HY_RIM, 256U, 40) + 8;
    (void)hy_text(&hy_small, x, y, v->back, HY_DIM, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(hy_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(hy_back);
    hy_centred(&hy_big, 360, 200, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(hy_back);
}
#endif
