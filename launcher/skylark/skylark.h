/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Skylark: a wide sky over still water, and one row of things on the horizon
 * (apps/skylark/README.md). The sky is the time of day: night, dawn, a clear
 * morning, a deep noon, gold, a purple dusk, with the sun where it would be.
 * Left and Right walk the row, and the name of what is in the middle is written
 * large over it. Pages of settings, search and the other forms are a quiet card
 * on the same sky. The idea of a plain row under a wide, coloured sky is
 * Hsushi's "Purple Skies", a Switch theme on Themezer. None of its art is here:
 * the sky, the icons and every line of this are our own, computed.
 *
 * The menu itself is the launcher's: its tree, lists, buttons, saved places and
 * launches, and a press changes the names in the very frame that answers it.
 * This file only draws. The row slides into place in a sixth of a second and
 * then nothing moves and nothing wakes. The sky is painted again only when a
 * press finds that ten more minutes have passed.
 * Part of bird-launcher.c.
 *
 * -DSKYLARK_MOTION=0         the row jumps
 * -DLOOK_ANIMATE_AFTER_APPS  jump until applications are ready, then slide
 * -DSKYLARK_HOUR=13          always that hour, for films and pictures
 * The first two exist to be measured against the plain build. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* for the clock */

#ifndef SKYLARK_MOTION
#define SKYLARK_MOTION 1
#endif

#define SK_W 720
#define SK_H 480
#define SK_HORIZON 344
#define SK_PITCH 132      /* from a tile to the next */
#define SK_NEAR 108       /* a tile beside the middle one */
#define SK_FAR 160        /* the middle one's side */
#define SK_SIDE_GAP 26    /* extra room beside the middle one */
#define SK_FRAME_MS 16U
#define SK_ROW_TOP 176    /* the band a slide redraws */
#define SK_ROW_END 420
#define SK_ZONE_CACHE "/run/bird/skylark-zone"

#define SK_PAPER 0xffffffU
#define SK_SOFT 0xe6e2f4U
#define SK_DIM 0x9a96b8U
#define SK_INK 0x171430U

static u32 sk_sky[SK_W * SK_H] __attribute__((aligned(4096)));  /* sky and water */
static u32 sk_back[SK_W * SK_H] __attribute__((aligned(4096))); /* the next screen */
/* What may be written while composing. */
static int sk_x0, sk_x1 = SK_W, sk_y0, sk_y1 = SK_H;
static u32 sk_painted = 0xffffffffU; /* the ten minutes the sky shows */
static int sk_shown_whole;           /* a whole frame is on the screen */
static u32 sk_status_shown;          /* the time and battery on the screen */
static u32 sk_place_key = 0xffffffffU;

static struct {
    int offset;     /* how far the row still has to slide, in 1/256 of a pixel */
    u64 next;
    u32 selection, view;
} sk;

static struct {
    char zone[64];
    u8 known, twelve;
} sk_clock;

/* ---- pixels ---- */

static inline u32 sk_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void sk_blend(int x, int y, int width, int height, u32 tone, u32 share) {
    for (int row = y < sk_y0 ? sk_y0 : y; row < y + height && row < sk_y1; row++) {
        u32 *out = sk_back + row * SK_W;
        for (int at = x < sk_x0 ? sk_x0 : x; at < x + width && at < sk_x1; at++)
            out[at] = share >= 256U ? tone : sk_mix(out[at], tone, share);
    }
}

static u32 sk_root(u32 value) {
    u32 root = 0U;
    for (u32 bit = 1U << 30; bit; bit >>= 2) {
        if (value >= root + bit) value -= root + bit, root = (root >> 1) + bit;
        else root >>= 1;
    }
    return root;
}

/* How much of the pixel (column, row) from a corner is inside its curve of
 * radius r, 0..256. */
static u32 sk_corner(int column, int row, int r) {
    int dx = 2 * (r - column) - 1, dy = 2 * (r - row) - 1;
    int far = (int)sk_root((u32)(dx * dx + dy * dy) * 4096U); /* 1/64 of half pixels */
    int in = (2 * r * 64 - far) * 2 + 128;
    return in <= 0 ? 0U : in >= 256 ? 256U : (u32)in;
}

/* A box with round corners, its colour running from top to bottom. */
static void sk_round(int x, int y, int w, int h, int r, u32 top, u32 low, u32 share) {
    if (r > w / 2) r = w / 2;
    if (r > h / 2) r = h / 2;
    for (int row = 0; row < h; row++) {
        if (y + row < sk_y0 || y + row >= sk_y1) continue;
        u32 tone = top == low ? top : sk_mix(top, low, (u32)(row * 256 / h));
        int edge = row < r ? row : row >= h - r ? h - 1 - row : -1;
        int inset = edge < 0 ? 0 : r;
        sk_blend(x + inset, y + row, w - 2 * inset, 1, tone, share);
        for (int column = 0; column < inset; column++) {
            u32 cover = sk_corner(column, edge, r) * share >> 8;
            sk_blend(x + column, y + row, 1, 1, tone, cover);
            sk_blend(x + w - 1 - column, y + row, 1, 1, tone, cover);
        }
    }
}

/* A mask in one colour. */
static void sk_mask(int x, int y, const u8 *mask, int width, int height, u32 tone, u32 alpha) {
    for (int row = 0; row < height; row++) {
        if (y + row < sk_y0 || y + row >= sk_y1) continue;
        u32 *out = sk_back + (u32)(y + row) * SK_W;
        const u8 *from = mask + row * width;
        for (int column = 0; column < width; column++) {
            u32 a = from[column];
            if (!a || x + column < sk_x0 || x + column >= sk_x1) continue;
            out[x + column] = sk_mix(out[x + column], tone, (a + (a >> 7)) * alpha >> 8);
        }
    }
}

/* ---- letters ---- */

struct sk_font {
    const struct sk_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct sk_font sk_big = {sk_big_glyphs, sk_big_bits, SK_BIG_ASCENT, 4};
static const struct sk_font sk_mid = {sk_mid_glyphs, sk_mid_bits, SK_MID_ASCENT, 2};
static const struct sk_font sk_small = {sk_small_glyphs, sk_small_bits, SK_SMALL_ASCENT, 1};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int sk_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct sk_glyph *sk_next_glyph(const struct sk_font *font, const char **text) {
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

static int sk_width(const struct sk_font *font, const char *text) {
    int width = 0;
    if (sk_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += sk_next_glyph(font, &text)->advance;
    return width;
}

/* From x, the middle of the letters at y. Cuts with three dots what would pass
 * limit. Returns where it ended. */
static int sk_text(const struct sk_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int middle = font->ascent * 62 / 100;
    int end = x + limit, pen = x;
    if (!alpha || limit <= 0) return x;
    if (sk_coded(text)) {
        int half = 4 * font->old_scale;
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - half < sk_y0 || y + half >= sk_y1) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale,
                          sk_mix(SK_INK, tone, alpha), fits);
        return x + sk_width(font, text);
    }
    text = look_said(text);
    int cut = sk_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct sk_glyph *g = sk_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        sk_mask(pen + g->left, y + g->top - middle, font->bits + g->at, g->width, g->height,
                tone, alpha);
        pen += g->advance;
    }
    if (cut) pen = sk_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

static void sk_centred(const struct sk_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = sk_width(font, text);
    if (width > limit) width = limit;
    (void)sk_text(font, x - width / 2, y, text, tone, alpha, width);
}

static void sk_right(const struct sk_font *font, int x, int y, const char *text,
                     u32 tone, u32 alpha) {
    (void)sk_text(font, x - sk_width(font, text), y, text, tone, alpha, sk_width(font, text));
}

/* The menu's words are capitals. Here they are written as a title is. */
static const char *sk_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (sk_coded(label)) return label;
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
static const char *sk_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (sk_coded(name)) return name;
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

static const char *sk_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return sk_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        /* "GAME BOY" is words and "SNES" is not. */
        for (const char *at = name; *at; at++)
            if (*at == ' ') return sk_name(name, out, size);
        return name;
    }
    return sk_name(name, out, size);
}

/* A row's name, and its value if it is a setting or a figure. */
static const char *sk_row(u32 item, char *out, u32 size, const char **value, int *changes) {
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
                const char *shown = sk_case(plain, out, size, 0);
                if (shown != out) (void)append_text(out, 0U, shown);
                return out;
            }
        }
    }
    return sk_title(item, name, out, size);
}

/* ---- the time ---- */

struct sk_date { u32 year, hour, minute; };

/* Days since 1970 to a year (H. Hinnant's civil_from_days), and the time. */
static struct sk_date sk_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct sk_date date;
    date.year = (u32)(yoe + era * 400 + (mp < 10 ? 0 : 1));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long sk_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long sk_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = sk_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? sk_days((long)year + 1, 1, 1) : sk_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long sk_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = sk_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = sk_date_of(utc + rule->std * 60L).year;
    start = sk_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = sk_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* Minutes since local midnight, and the time as it is written. */
static u32 sk_minute(void) {
#ifdef SKYLARK_HOUR
    return SKYLARK_HOUR * 60U % 1440U;
#else
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    long local = (long)now.sec + sk_offset((long)now.sec);
    if (local < 0) local = 0;
    return (u32)(local % 86400 / 60);
#endif
}

/* The zone as it was this boot, so that the menu after a game is right from its
 * first picture. In memory. */
static __attribute__((noinline, minsize)) void sk_recall_zone(void) {
    long count = read_small_file(SK_ZONE_CACHE, sk_clock.zone, sizeof(sk_clock.zone) - 1U);
    sk_clock.zone[count > 0 ? count : 0] = 0;
}

/* The Clock app's zone and its 12 or 24 hours, read once, when the card is
 * there. 1: the zone is another. */
static __attribute__((noinline, minsize)) int sk_read_zone(void) {
    char text[1024], zone[64];
    u32 n = 0U, differs = 0U;
    long count, fd;
    sk_clock.known = 1U;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t"))
            for (n = 0U; n + 1U < sizeof(zone) && at + 5 + (long)n < count && line[5 + n] > ' '; n++)
                zone[n] = line[5 + n];
        if (string_starts_with(line, "hours\t12")) sk_clock.twelve = 1U;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
    zone[n] = 0;
    for (u32 i = 0U; i <= n; i++) {
        if (sk_clock.zone[i] != zone[i]) differs = 1U;
        sk_clock.zone[i] = zone[i];
    }
    if (differs) {
        fd = fixed_create(SK_ZONE_CACHE, O_WRONLY | O_CREAT | O_TRUNC, 0600);
        if (fd >= 0) {
            (void)sys_write((int)fd, zone, n);
            sys_close((int)fd);
        }
    }
    return (int)differs;
}

/* ---- the sky ---- */

/* The day: the sky overhead, half way down and at the horizon, and the light of
 * the sun there. The sun itself is
 * only its glow: a disc would pass for one more tile in the row. */
static const struct { u16 minute; u32 top, middle, low, sun; } sk_day[] = {
    {0, 0x070a22, 0x141a46, 0x2c2c60, 0x6a5aa0},
    {300, 0x0e1238, 0x2c2a62, 0x74457a, 0xc0708a},
    {390, 0x2b3f82, 0xa2649e, 0xffa67a, 0xffd9a0},
    {480, 0x3a72c4, 0x86b4e8, 0xffd9b4, 0xfff0c8},
    {720, 0x1257c4, 0x3f97e8, 0xb8e6ff, 0xffffff},
    {960, 0x1f64bc, 0x66a8dc, 0xf4e0c0, 0xfff4d0},
    {1080, 0x35489a, 0xcf6f86, 0xffbc5c, 0xffe4a0},
    {1170, 0x221a58, 0x7e3894, 0xff746c, 0xffb080},
    {1260, 0x0f1242, 0x362a74, 0xa04c8c, 0xd06c90},
    {1350, 0x070a22, 0x141a46, 0x2c2c60, 0x6a5aa0},
    {1440, 0x070a22, 0x141a46, 0x2c2c60, 0x6a5aa0},
};

static u32 sk_noise(u32 a) {
    u32 h = a * 0x9e3779b1U;
    h ^= h >> 15;
    h *= 0x2c1b3c6dU;
    return h ^ h >> 13;
}

/* A colour between three stops, at 0..4095 from overhead to the horizon, with a
 * pattern of sixteen thresholds so that no steps show. */
static u32 sk_air(u32 top, u32 middle, u32 low, u32 at, int x, int y) {
    static const u8 order[16] = {0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5};
    u32 from = at < 2304U ? top : middle, to = at < 2304U ? middle : low;
    u32 share = at < 2304U ? at * 4096U / 2304U : (at - 2304U) * 4096U / (4096U - 2304U);
    u32 rest = order[(y & 3) * 4 + (x & 3)] * 256U + 128U;
    u32 tone = 0U;
    for (u32 shift = 0U; shift < 24U; shift += 8U) {
        u32 a = from >> shift & 255U, b = to >> shift & 255U;
        u32 value = (a * (4096U - share) + b * share + rest) >> 12;
        tone |= (value > 255U ? 255U : value) << shift;
    }
    return tone;
}

static __attribute__((noinline)) void sk_paint(u32 minute) {
    u32 i = 0U, share, top, middle, low, sun;
    while (sk_day[i + 1U].minute <= minute) i++;
    share = (minute - sk_day[i].minute) * 256U / (u32)(sk_day[i + 1U].minute - sk_day[i].minute);
    top = sk_mix(sk_day[i].top, sk_day[i + 1U].top, share);
    middle = sk_mix(sk_day[i].middle, sk_day[i + 1U].middle, share);
    low = sk_mix(sk_day[i].low, sk_day[i + 1U].low, share);
    sun = sk_mix(sk_day[i].sun, sk_day[i + 1U].sun, share);
    /* Up at six, highest at one, down at eight in the evening; below the water
     * the rest of the time, where only its light is left. */
    int hour = ((int)minute - 360) * 1024 / 840; /* 0 sunrise .. 1024 sunset */
    int up = hour > 0 && hour < 1024;
    int sx = up ? 90 + 540 * hour / 1024 : minute < 720U ? 90 : 630;
    int sy = up ? SK_HORIZON + 6 - 156 * hour * (1024 - hour) / (512 * 512) : SK_HORIZON + 40;
    int extent = 0;
    for (int y = 0; y < SK_HORIZON; y++) {
        u32 at = (u32)y * 4095U / (SK_HORIZON - 1);
        /* The ordered dither repeats every four columns. Compute its four
         * row colours once, before applying the position-dependent sunlight. */
        u32 air[4];
        for (int x = 0; x < 4; x++)
            air[x] = sk_air(top, middle, low, at, x, y);
        int dy = y - sy, dy2 = dy * dy;
        int left = 0, right = 0;
        /* The integer light disk is a single horizontal range. Follow
         * its edges once per row, retaining the original strict boundary. */
        if (dy2 < 260 * 260) {
            while (extent * extent + dy2 >= 260 * 260) extent--;
            while ((extent + 1) * (extent + 1) + dy2 < 260 * 260) extent++;
            left = sx - extent;
            right = sx + extent + 1;
            if (left < 0) left = 0;
            if (right > SK_W) right = SK_W;
        }
        u32 *out = sk_sky + y * SK_W;
        for (int x = 0; x < left; x++) out[x] = air[x & 3];
        for (int x = left; x < right; x++) {
            int dx = x - sx, d = dx * dx + dy2;
            u32 fall = 256U - (u32)(d / 265); /* 0..256 */
            out[x] = sk_mix(air[x & 3], sun, fall * fall * fall >> 16);
        }
        for (int x = right; x < SK_W; x++) out[x] = air[x & 3];
    }
    /* Long thin clouds, lit from below. */
    static const short cloud[][4] = {
        {96, 70, 190, 7},   {168, 84, 120, 5},  {520, 46, 160, 6}, {610, 118, 200, 9},
        {560, 134, 120, 5}, {250, 196, 240, 8}, {90, 254, 170, 6}, {470, 272, 260, 9},
        {640, 300, 150, 5}, {200, 312, 200, 4},
    };
    u32 lit = sk_mix(low, sun, 120U);
    for (u32 n = 0U; n < sizeof(cloud) / sizeof(cloud[0]); n++) {
        int cx = cloud[n][0], cy = cloud[n][1], w = cloud[n][2] / 2, h = cloud[n][3];
        for (int y = -h; y <= h; y++)
            for (int x = -w; x <= w; x++) {
                int px = cx + x, py = cy + y;
                if (px < 0 || px >= SK_W || py < 0 || py >= SK_HORIZON) continue;
                int far = x * x * 256 / (w * w) + y * y * 256 / (h * h);
                if (far < 256)
                    sk_sky[py * SK_W + px] = sk_mix(sk_sky[py * SK_W + px], lit,
                                                    (u32)((256 - far) * 120 / 256));
            }
    }
    /* Still water: the sky upside down and darker, broken by ripples that
     * widen towards us, with the sun's path on it. */
    for (int y = SK_HORIZON; y < SK_H; y++) {
        int depth = y - SK_HORIZON;
        int from = SK_HORIZON - 1 - depth * 2;
        u32 shade = 70U + (u32)depth * 90U / (SK_H - SK_HORIZON);
        int ripple = (int)(sk_noise((u32)(depth * 5 / (4 + depth / 16)) + 7U) % 9U) - 4;
        /* A row is a shifted reflection, clamped only at its ends.
         * Keep the middle contiguous and add the sunlight only where it
         * can fall. Every dot keeps the same two rounded blends. */
        int shift = ripple * (1 + depth / 24);
        int first = shift < 0 ? -shift : 0, last = shift > 0 ? SK_W - shift : SK_W;
        const u32 *line = sk_sky + (from < 0 ? 0 : from) * SK_W;
        u32 *out = sk_sky + y * SK_W;
        for (int x = 0; x < first; x++) out[x] = sk_mix(line[0], 0x07071cU, shade);
        for (int x = first; x < last; x++) out[x] = sk_mix(line[x + shift], 0x07071cU, shade);
        for (int x = last; x < SK_W; x++) out[x] = sk_mix(line[SK_W - 1], 0x07071cU, shade);
        int reach = 20 + depth / 2;
        int left = sx - reach + 1, right = sx + reach;
        if (left < 0) left = 0;
        if (right > SK_W) right = SK_W;
        for (int x = left; x < right; x++) {
            int off = x - sx;
            if (off < 0) off = -off;
            if ((sk_noise((u32)(y / 3 * 97 + x / (9 + depth / 12))) & 3U) == 0U)
                out[x] = sk_mix(out[x], sun, (u32)((reach - off) * (up ? 150 : 70) / reach));
        }
    }
    for (int x = 0; x < SK_W; x++)
        sk_sky[SK_HORIZON * SK_W + x] = sk_mix(sk_sky[SK_HORIZON * SK_W + x], sun, 110U);
    sk_painted = minute / 10U;
}

/* The sky inside the box. */
static void sk_clear(void) {
    for (int y = sk_y0; y < sk_y1; y++) {
        const u32 *from = sk_sky + y * SK_W;
        u32 *out = sk_back + y * SK_W;
        for (int x = sk_x0 & ~1; x < sk_x1; x += 2)
            *(u64 *)(out + x) = *(const u64 *)(from + x);
    }
}

/* ---- words with a shadow ---- */

static void sk_word(const struct sk_font *font, int x, int y, const char *text,
                    u32 tone, int limit) {
    if (!sk_coded(text)) (void)sk_text(font, x + 1, y + 2, text, 0x0a0820U, 160U, limit);
    (void)sk_text(font, x, y, text, tone, 256U, limit);
}

static void sk_middle(const struct sk_font *font, int x, int y, const char *text,
                      u32 tone, int limit) {
    int width = sk_width(font, text);
    if (width > limit) width = limit;
    sk_word(font, x - width / 2, y, text, tone, width);
}

/* ---- the battery and the time ---- */

BAR_PUT(skylark_mark_put, sk_blend(x, y, 1, 1, colour, share))

static void sk_status(void) {
    char text[16];
    u32 length, minute = sk_minute(), hour = minute / 60U;
    int x = SK_W - 22;
    if (sk_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (minute % 60U < 10U) text[length++] = '0';
    length = append_number(text, length, minute % 60U);
    text[length] = 0;
    if (bar_clock()) {
        x -= sk_width(&sk_small, text);
        sk_word(&sk_small, x, 26, text, SK_PAPER, 80);
        x -= 18;
    }
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 tone = charging_state == 1 ? 0x9ef0a8U : battery_percent <= 15 ? 0xff9a7aU : SK_SOFT;
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        x -= sk_width(&sk_small, text);
        sk_word(&sk_small, x, 26, text, tone, 80);
        x -= 10;
    }
    (void)draw_bar_smooth(skylark_mark_put, x, 17, SK_SOFT, BAR_REGULAR);
}

static void sk_header(void) {
    char title[64], way[64], path[64];
    const char *name;
    if (view == VIEW_ADD) name = menu_word[WORD_ADD_TO];
    else if (view == VIEW_CHOICES) name = item_name(choices.item);
    else if (view == VIEW_MENU) name = menu_node[menu_page].label;
    else name = current_sidebar_label();
    sk_status();
    if (!name) return;
    if (view == VIEW_MENU && !menu_page) return; /* Home is the sky alone */
    name = view == VIEW_CHOICES ? sk_title(choices.item, name, title, sizeof(title))
                                : sk_title(ITEM_NODE, name, title, sizeof(title));
    sk_word(&sk_mid, 22, 28, name, SK_PAPER, 440);
    path[0] = 0;
    if (view == VIEW_ADD) {
        const char *added = item_name(add_item);
        if (added) (void)append_text(path, 0U, added);
    } else if (view != VIEW_CHOICES) {
        u32 length = current_breadcrumb(path, sizeof(path)), deeper = 0U;
        for (u32 i = 0U; i < length; i++) deeper |= path[i] == '/';
        if (!deeper) path[0] = 0;
    }
    if (path[0]) sk_word(&sk_small, 22, 56, sk_name(path, way, sizeof(way)), SK_SOFT, 440);
}

/* ---- the pictures already seen ---- */

/* The row shows a game's picture once the launcher has read it: each is kept
 * small here, so nothing is read for the row itself. */
#define SK_THUMB 152U
#define SK_THUMBS 12U
static struct {
    u32 item, turn;
    u16 w, h;
    u32 pixels[SK_THUMB * SK_THUMB];
} sk_thumb[SK_THUMBS];
static u32 sk_thumb_turn;
static u32 sk_full[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];

static int sk_thumb_of(u32 item) {
    for (u32 i = 0U; i < SK_THUMBS; i++)
        if (sk_thumb[i].turn && sk_thumb[i].item == item) return (int)i;
    return -1;
}

static void sk_keep_picture(void) {
    u32 w, h, slot = 0U, side;
    if (!view_takes_pictures() || !picture_width || picture_item >= ITEM_MEDIA ||
        sk_thumb_of(picture_item) >= 0)
        return;
    art_draw(sk_full, PICTURE_MAX_WIDTH, picture_blocks, picture_width, picture_height);
    for (u32 i = 1U; i < SK_THUMBS; i++)
        if (sk_thumb[i].turn < sk_thumb[slot].turn) slot = i;
    side = picture_width > picture_height ? picture_width : picture_height;
    w = picture_width * SK_THUMB / side, h = picture_height * SK_THUMB / side;
    if (!w || !h) return;
    for (u32 y = 0U; y < h; y++)
        for (u32 x = 0U; x < w; x++)
            sk_thumb[slot].pixels[y * SK_THUMB + x] =
                sk_full[y * picture_height / h * PICTURE_MAX_WIDTH + x * picture_width / w];
    sk_thumb[slot].item = picture_item;
    sk_thumb[slot].w = (u16)w, sk_thumb[slot].h = (u16)h;
    sk_thumb[slot].turn = ++sk_thumb_turn;
}

/* A kept picture, its long side `side`, its bottom at `low`. */
static void sk_picture(int slot, int cx, int low, int side) {
    int w = sk_thumb[slot].w * side / (int)SK_THUMB, h = sk_thumb[slot].h * side / (int)SK_THUMB;
    int x = cx - w / 2, y = low - h;
    if (w <= 0 || h <= 0) return;
    sk_round(x - 3, y - 3, w + 6, h + 6, 8, SK_PAPER, SK_PAPER, 256U);
    for (int row = 0; row < h; row++) {
        if (y + row < sk_y0 || y + row >= sk_y1) continue;
        const u32 *from = sk_thumb[slot].pixels + (u32)(row * sk_thumb[slot].h / h) * SK_THUMB;
        for (int column = 0; column < w; column++)
            if (x + column >= sk_x0 && x + column < sk_x1)
                sk_back[(y + row) * SK_W + x + column] = from[column * sk_thumb[slot].w / w];
    }
}

/* ---- the row ---- */

/* An icon, `side` pixels square. */
static void sk_icon(u32 icon, int x, int y, int side, u32 tone, u32 alpha) {
    const u8 *bits = sk_icon_bits + icon * (SK_ICON * SK_ICON / 2);
    for (int row = 0; row < side; row++) {
        if (y + row < sk_y0 || y + row >= sk_y1) continue;
        int v = row * SK_ICON / side;
        for (int column = 0; column < side; column++) {
            int u = column * SK_ICON / side;
            u32 four = bits[(v * SK_ICON + u) / 2] >> (u & 1 ? 4 : 0) & 15U;
            if (four && x + column >= sk_x0 && x + column < sk_x1) {
                u32 *at = sk_back + (y + row) * SK_W + x + column;
                *at = sk_mix(*at, tone, four * 17U * alpha >> 8);
            }
        }
    }
}

static int sk_icon_of(const char *label) {
    for (u32 i = 0U; i < SK_ICONS; i++)
        if (string_equal(label, sk_icon_label[i])) return (int)i;
    return -1;
}

/* Up to three letters that stand for a name: the first of each word, or the
 * first two of a single one. */
static void sk_initials(const char *name, char *out) {
    u32 n = 0U, length = 0U;
    int marked = look_marked(name);
    for (u32 i = 0U; name[i] && name[i] != '(' && n < 3U; i++) {
        u8 c = (u8)name[i];
        if (i && name[i - 1U] != ' ') continue;
        if (marked && look_accented((char)c, 1, out + length)) {
            length += 2U, n++;
            continue;
        }
        if (c >= 'a' && c <= 'z') c = (u8)(c - 32U);
        if (c > ' ' && c < 127U) out[length++] = (char)c, n++;
    }
    if (n == 1U && marked && look_accented(name[1], 0, out + length))
        length += 2U;
    else if (n == 1U && (u8)name[1] > ' ' && (u8)name[1] < 127U)
        out[length++] = name[1] >= 'A' && name[1] <= 'Z' ? (char)(name[1] + 32) : name[1];
    out[length] = 0;
}

/* The tile of the row's entry: its picture, its icon, or its letters on a
 * colour of its own. near: 256 in the middle, 0 a step or more away. */
static void sk_tile(u32 row, int cx, u32 near) {
    u32 item = item_on_row(row);
    const char *name = item_name(item);
    int side = SK_NEAR + (int)((SK_FAR - SK_NEAR) * near >> 8);
    int low = SK_HORIZON - 4, x = cx - side / 2, y = low - side;
    u32 alpha = 150U + (near * 106U >> 8);
    int muted = view == VIEW_MENU && row_is_muted(row);
    if (!name || x >= SK_W || x + side <= 0) return;
    /* Its light on the water. */
    sk_round(x + side / 8, SK_HORIZON + 6, side - side / 4, 5, 2, SK_PAPER, SK_PAPER, 30U + (near >> 3));
    sk_round(x + side / 4, SK_HORIZON + 18, side / 2, 4, 2, SK_PAPER, SK_PAPER, 16U + (near >> 4));
    int slot = item < ITEM_MEDIA ? sk_thumb_of(item) : -1;
    if (slot >= 0) {
        sk_thumb[slot].turn = ++sk_thumb_turn;
        sk_picture(slot, cx, low, side);
        return;
    }
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        /* Frosted glass with the sky through it. */
        int icon = sk_icon_of(menu_node[item & ITEM_INDEX].label);
        sk_round(x, y, side, side, side / 5, SK_PAPER, SK_PAPER, 30U + (near * 34U >> 8));
        if (icon >= 0) {
            sk_icon((u32)icon, x + side / 5, y + side / 5, side - 2 * (side / 5), SK_PAPER,
                    muted ? 100U : alpha);
            return;
        }
    } else {
        static const u32 paint[][2] = {
            {0x4a7fd0, 0x27498f}, {0xd86a7e, 0x8c2f62}, {0x35a596, 0x1c5a6e}, {0x9a6ad0, 0x4c2f8c},
            {0xe39a52, 0xa4443a}, {0x6aa85a, 0x2c6450},
        };
        u32 hash = 2166136261U;
        for (u32 i = 0U; name[i]; i++) hash = (hash ^ (u8)name[i]) * 16777619U;
        int wide = item < ITEM_MEDIA ? side * 3 / 4 : side;
        x = cx - wide / 2;
        sk_round(x, y, wide, side, side / 9, paint[hash % 6U][0], paint[hash % 6U][1], 256U);
    }
    char letters[8];
    sk_initials(name, letters);
    if (!sk_coded(name))
        sk_middle(sk_width(&sk_big, letters) <= side - 16 ? &sk_big : &sk_mid, cx, y + side / 2,
                  letters, muted ? SK_DIM : SK_PAPER, side);
}

/* Settings, figures and the other forms are a card, not a row. */
static int sk_is_row(void) {
    u32 count = current_count();
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD) return 0;
    if (view != VIEW_MENU) return 1;
    for (u32 row = 0U; row < count && row < MENU_PAGE_ROWS; row++) {
        u32 item = item_on_row(row);
        if (item < ITEM_NODE || item >= ITEM_SYSTEM) continue;
        u32 kind = menu_node[item & ITEM_INDEX].kind;
        if (kind == MENU_KIND_SETTING || kind == MENU_KIND_INFO) return 0;
    }
    return 1;
}

/* The tiles, the middle one `slide` pixels short of its place. */
static void sk_tiles(int slide) {
    u32 count = current_count();
    if (!count) return;
    for (int step = -4; step <= 4; step++) {
        int at = (int)selection + step;
        /* Short rows end; a long one is not told round and round. */
        if (at < 0 || at >= (int)count) continue;
        int place = step * 256 + slide * 256 / SK_PITCH; /* steps from the middle, 1/256 */
        int far = place < 0 ? -place : place;
        u32 near = far >= 256 ? 0U : (u32)(256 - far);
        int gap = place >= 256 ? SK_SIDE_GAP : place <= -256 ? -SK_SIDE_GAP : place * SK_SIDE_GAP / 256;
        sk_tile((u32)at, SK_W / 2 + place * SK_PITCH / 256 + gap, near);
    }
}

static void sk_dot(int x, int y, int w, int h, u32 tone) { sk_round(x, y, w, h, 0, tone, tone, 256U); }
/* ---- the words around the row ---- */

static int sk_hint(int x, const char *button, const char *word, int draw) {
    char title[48];
    const char *name = sk_case(word, title, sizeof(title), 1);
    int first = sk_width(&sk_small, button) + 7, width = first + sk_width(&sk_small, name);
    if (draw) {
        sk_round(x - 5, 449, sk_width(&sk_small, button) + 10, 20, 10, bird_key_fill(button, SK_PAPER),
                 bird_key_fill(button, SK_PAPER), 225U);
        (void)sk_text(&sk_small, x, 459, bird_key_mark(button), bird_key_ink(button, SK_INK), 256U, first);
        bird_key_over(button, x + sk_width(&sk_small, button) / 2, 459, 18,
                      bird_key_ink(button, SK_INK), sk_dot);
        sk_word(&sk_small, x + first + 2, 459, name, SK_SOFT, width - first + 4);
    }
    return width + 2;
}

static void sk_hints(void) {
    const char *button[4], *word[4];
    u32 count = 0U;
    int total = -26;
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
    for (u32 i = 0U; i < count; i++) total += sk_hint(0, button[i], word[i], 0) + 26;
    int x = SK_W / 2 - total / 2;
    for (u32 i = 0U; i < count; i++) x += sk_hint(x, button[i], word[i], 1) + 26;
}

/* What is queued, or what the menu has to say about the row. 0: nothing. */
static const char *sk_note(char *out, u32 size) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char head[48], name[96];
        const char *first = sk_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED],
                                    head, sizeof(head), 0);
        const char *second = sk_name(pending_launch_name(&pending_launch), name, sizeof(name));
        u32 length = 0U;
        for (; *first && length + 3U < size; first++) out[length++] = *first;
        out[length++] = ' ';
        out[length++] = ' ';
        for (; *second && length + 1U < size; second++) out[length++] = *second;
        out[length] = 0;
        return out;
    }
    const char *note = selected_note();
    return note ? sk_case(note, out, size, 1) : 0;
}

/* The name of what is in the middle: large on one line, or on two when it is
 * long, and what the menu says about it under the water line. */
static void sk_caption(void) {
    char title[128], note[128];
    const char *value = 0;
    int changes = 0;
    u32 count = current_count();
    if (!count) {
        if (view != VIEW_MENU) sk_middle(&sk_mid, SK_W / 2, 130, "...", SK_PAPER, 200);
        return;
    }
    const char *name = sk_row(item_on_row(selection), title, sizeof(title), &value, &changes);
    const char *said = sk_note(note, sizeof(note));
    if (!name) return;
    u32 tone = view == VIEW_MENU && row_is_muted(selection) ? SK_DIM : SK_PAPER;
    if (sk_width(&sk_big, name) <= 660 || sk_coded(name)) {
        sk_middle(&sk_big, SK_W / 2, 130, name, tone, 660);
    } else {
        /* Broken between words, as near the middle as they allow. */
        char first[128];
        u32 length = 0U, cut = 0U;
        while (name[length]) length++;
        for (u32 i = 1U; i < length; i++)
            if (name[i] == ' ' && (!cut || (i < length / 2U + 6U))) cut = i;
        if (!cut) cut = length;
        for (u32 i = 0U; i < cut && i < sizeof(first) - 1U; i++) first[i] = name[i], first[i + 1U] = 0;
        sk_middle(&sk_mid, SK_W / 2, 112, first, tone, 660);
        sk_middle(&sk_mid, SK_W / 2, 144, name + cut + (name[cut] == ' '), tone, 660);
    }
    int mark = view != VIEW_FAVORITES && is_item_favorite(item_on_row(selection));
    u32 length = 0U;
    char under[48];
    if (count > 9U) {
        length = append_number(under, 0U, selection + 1U);
        under[length++] = ' ';
        under[length++] = '/';
        under[length++] = ' ';
        length = append_number(under, length, count);
    }
    under[length] = 0;
    if (length) sk_middle(&sk_small, SK_W / 2, 170, under, SK_SOFT, 200);
    struct look_lines told;
    if (look_lines(&told, in_small)) {
        sk_middle(&sk_small, SK_W / 2, 364, told.who, SK_PAPER, 660);
        sk_middle(&sk_small, SK_W / 2, 386, told.what, SK_SOFT, 660);
    }
    if (mark) sk_icon(SK_ICONS - 1U, SK_W / 2 - 11, 74, 22, 0xffd86aU, 256U);
    if (said) sk_middle(&sk_small, SK_W / 2, 428, said, SK_PAPER, 680);
}

/* ---- the card: settings, search, choices, add to ---- */

#define SK_ROWS_Y 108
#define SK_ROW_H 34

static void sk_entry(u32 row, int y) {
    char title[96], value_case[64];
    const char *value = 0;
    int changes = 0, lit = row == selection;
    u32 item = item_on_row(row);
    const char *name = sk_row(item, title, sizeof(title), &value, &changes);
    if (!name) return;
    int muted = view == VIEW_MENU && row_is_muted(row);
    int mark = view == VIEW_ADD ? add_row_is_member(row)
                                : view != VIEW_FAVORITES && is_item_favorite(item);
    int end = 636;
    if (lit) sk_round(70, y - 16, 580, 32, 16, SK_PAPER, SK_PAPER, 256U);
    u32 ink = lit ? SK_INK : muted ? SK_DIM : SK_PAPER;
    if (value) {
        value = sk_case(value, value_case, sizeof(value_case), 0);
        if (changes) {
            sk_right(&sk_mid, end, y, ">", ink, 256U);
            end -= sk_width(&sk_mid, ">") + 8;
        }
        int size = sk_width(&sk_mid, value);
        if (size > 300) size = 300;
        (void)sk_text(&sk_mid, end - size, y, value, lit ? SK_INK : 0xffd8a0U, 256U, size);
        end -= size + 8;
        if (changes) {
            sk_right(&sk_mid, end, y, "<", ink, 256U);
            end -= sk_width(&sk_mid, "<") + 8;
        }
        end -= 10;
    }
    if (mark) {
        sk_icon(SK_ICONS - 1U, end - 20, y - 10, 20, lit ? SK_INK : 0xffd86aU, 256U);
        end -= 28;
    }
    (void)sk_text(&sk_mid, 88, y, name, ink, 256U, end - 88);
}

static void sk_panel(int rows) {
    int high = rows * SK_ROW_H + 24;
    sk_round(54, SK_ROWS_Y - 29, 612, high, 24, 0x141030U, 0x141030U, 180U);
}

static void sk_card(void) {
    char note[128];
    const char *said = sk_note(note, sizeof(note));
    if (view == VIEW_CHOICES) {
        sk_panel(4);
        for (u32 row = 0U; row < current_count(); row++) {
            char words[64], head[32];
            const char *value = sk_case(row ? choices_power_text() : choices_core_text(), words,
                                        sizeof(words), 0);
            int y = SK_ROWS_Y + 8 + (int)row * 64, lit = row == selection;
            int fixed = !row && !choices.emulators;
            u32 ink = lit ? SK_INK : fixed ? SK_DIM : SK_PAPER;
            if (lit) sk_round(70, y - 20, 580, 40, 20, SK_PAPER, SK_PAPER, 256U);
            (void)sk_text(&sk_mid, 92, y,
                          sk_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                          ink, 256U, 200);
            int right = 628;
            if (!fixed) {
                sk_right(&sk_mid, right, y, ">", ink, 256U);
                right -= 22;
            }
            int size = sk_width(&sk_mid, value);
            if (size > 300) size = 300;
            (void)sk_text(&sk_mid, right - size, y, value, ink, 256U, size);
            if (!fixed) sk_right(&sk_mid, right - size - 8, y, "<", ink, 256U);
        }
        if (said) sk_middle(&sk_small, SK_W / 2, SK_ROWS_Y + 150, said, SK_SOFT, 580);
    } else if (view == VIEW_SEARCH) {
        char text[SEARCH_MAX + 8U];
        u32 length = 0U;
        u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
        u32 rows = search_count > first ? search_count - first : 0U;
        if (rows > SEARCH_ROWS) rows = SEARCH_ROWS;
        sk_round(54, 70, 612, 372, 24, 0x141030U, 0x141030U, 190U);
        while (length < search_length) text[length] = search_query[length], length++;
        text[length] = 0;
        if (length) {
            int end = sk_text(&sk_mid, 88, 98, text, SK_PAPER, 256U, 420);
            sk_blend(end + 3, 87, 2, 22, 0xffd86aU, 256U);
            u32 digits = append_number(text, 0U, search_count);
            text[digits] = 0;
            sk_right(&sk_small, 636, 98, text, SK_DIM, 256U);
            if (!search_count) {
                char none[64];
                sk_middle(&sk_mid, SK_W / 2, 140,
                          sk_case(menu_word[WORD_NO_MATCH], none, sizeof(none), 1), SK_SOFT, 500);
            }
        } else {
            char hint[64];
            (void)sk_text(&sk_mid, 88, 98,
                          sk_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1), SK_DIM, 256U,
                          540);
        }
        for (u32 i = 0U; i < rows; i++) sk_entry(first + i, 134 + (int)i * SK_ROW_H);
        for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
            int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
            int x = 90 + (int)search_key_column(key) * 54;
            int y = 284 + (int)search_key_row(key) * 36;
            int width = wide ? 108 : 54;
            char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
            char word[32];
            const char *label = !wide ? letter
                                : sk_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                          word, sizeof(word), 1);
            if (lit) sk_round(x + 4, y - 16, width - 8, 32, 14, SK_PAPER, SK_PAPER, 256U);
            sk_centred(wide ? &sk_small : &sk_mid, x + width / 2, y, label, lit ? SK_INK : SK_PAPER,
                       256U, width);
        }
        return;
    } else {
        u32 count = current_count(), first = viewport_first(view, selection), shown = 0U;
        while (shown < MENU_PAGE_ROWS && first + shown < count) shown++;
        sk_panel((int)(shown ? shown : 1U));
        for (u32 i = 0U; i < shown; i++) sk_entry(first + i, SK_ROWS_Y + (int)i * SK_ROW_H);
    }
    if (said && view != VIEW_CHOICES) sk_middle(&sk_small, SK_W / 2, 428, said, SK_PAPER, 680);
}

/* ---- a frame ---- */

static void sk_blit(int y0, int y1) {
    u32 wait = 0U;
    (void)sys_ioctl(fb_fd, 0x40044620UL /* FBIO_WAIT_VSYNC */, &wait);
    for (int y = y0; y < y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(sk_back + (u32)y * SK_W);
        volatile xrgb_quad *to = (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        for (int n = SK_W / 4; n > 0; n--) *to++ = *from++;
    }
    BIRD_PROFILE_RECTANGLE(0, y0, SK_W, y1 - y0);
    framebuffer_barrier();
}

/* Composes rows y0 to y1 as they are this moment and puts them on the screen. */
static void sk_compose(int y0, int y1) {
    u8 *screen = (u8 *)fb;
#ifdef SKYLARK_ALWAYS_WHOLE /* the test's: nothing may differ */
    y0 = 0, y1 = SK_H;
#endif
    sk_x0 = 0, sk_x1 = SK_W, sk_y0 = y0, sk_y1 = y1;
    sk_clear();
    fb = (volatile u8 *)sk_back; /* for the letters of the other languages */
    sk_header();
    if (sk_is_row()) {
        sk_tiles(sk.offset / 256);
        sk_caption();
    } else {
        sk_card();
    }
    sk_hints();
    fb = (volatile u8 *)screen;
    sk_blit(y0, y1);
    sk_y0 = 0, sk_y1 = SK_H;
}

static void sk_forget(void) {
    sk_painted = 0xffffffffU;
    sk_shown_whole = 0;
}

/* A slide answers a press, so it starts at once, card or no card. The other
 * variant waits for applications, to be measured against this one. */
static int sk_may_slide(void) {
#if !SKYLARK_MOTION
    return 0;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return look_may_animate();
#else
    return 1;
#endif
}

static void sk_step(void) {
    sk.offset = sk.offset * 150 / 256;
    if (sk.offset > -384 && sk.offset < 384) sk.offset = 0;
}

static void sk_follow(void) {
    u32 key = view_code();
    if (key != sk_place_key) {
        sk.offset = 0;
    } else if (selection != sk.selection && sk_is_row()) {
        int on = selection > sk.selection;
        u32 by = on ? selection - sk.selection : sk.selection - selection;
        /* One step slides; a page or a letter is there at once, as is the far
         * end of the row. */
        if (by == 1U && sk_may_slide()) {
            sk.offset += (on ? SK_PITCH : -SK_PITCH) * 256;
            if (sk.offset > SK_PITCH * 256) sk.offset = SK_PITCH * 256;
            if (sk.offset < -SK_PITCH * 256) sk.offset = -SK_PITCH * 256;
            sk_step(); /* one step already, so the first frame shows the press */
        } else {
            sk.offset = 0;
        }
    }
    sk.selection = selection;
}

/* A whole new frame, after anything changed. 0: not the handheld's screen, and
 * the plain menu draws itself. */
static int look_frame(void) {
    u32 minute, status;
    int same;
    if (!look_screen()) return 0;
    if (!sk_shown_whole) sk_recall_zone();
    minute = sk_minute();
    same = sk_shown_whole && view_code() == sk_place_key && minute / 10U == sk_painted;
    sk_follow();
    sk_keep_picture();
    if (minute / 10U != sk_painted) sk_paint(minute / 10U * 10U);
    sk_place_key = view_code();
#ifdef SKYLARK_ALWAYS_WHOLE /* the test's: nothing may differ */
    same = 0;
#endif
    /* On the same page the top stands, unless the time or the battery moved. */
    status = minute << 9 | (u32)(battery_percent & 127) << 2 | (u32)(charging_state & 3);
    status ^= menu_marks << 24;
    if (status != sk_status_shown) same = 0;
    sk_status_shown = status;
    sk_compose(same ? 64 : 0, SK_H);
    sk_shown_whole = 1;
    sk.next = boot_ms() + SK_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the sky and the water. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    sk_recall_zone();
    sk_paint(sk_minute() / 10U * 10U);
    sk_x0 = 0, sk_x1 = SK_W, sk_y0 = 0, sk_y1 = SK_H;
    sk_clear();
    sk_blit(0, SK_H);
    pending_render_invalid = 0U;
    return 1;
}

/* Every button keeps the plain menu's meaning: Left and Right already go along
 * the rows, A opens and B goes back. */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static int sk_sliding(void) {
    return sk_shown_whole && !saver && !menu_dim_level && sk.offset;
}

/* One frame of the row: only its band. */
static void sk_slide_frame(void) {
    sk_step();
    sk_compose(SK_ROW_TOP, SK_ROW_END);
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!sk_sliding()) return timeout_ms;
    wait = sk.next > now ? sk.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    /* The clock's zone comes with the card. */
    if (storage_ready && sk_shown_whole && !sk_clock.known && sk_read_zone()) (void)look_frame();
    if (!sk_sliding() || now < sk.next) return;
    sk.next = now + SK_FRAME_MS;
    sk_slide_frame();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void sk_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) sk_back[row * 720 + column] = tone;
}

static void sk_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        sk_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A window of sky fading to evening, with a white pill for the chosen line. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 28;
    sk_y0 = 0, sk_y1 = SK_H;
    sk_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, SK_SOFT);
    sk_slab(x0, top, x1, bottom, r, 0x3d5fa8U);
    for (int y = top + 28; y < bottom - 28; y++) {
        u32 part = (u32)((y - top) * 256 / h);
        u32 rb = (((0x3b62b0U) & 0xff00ffU) * (256U - part) + ((0x8a5a8cU) & 0xff00ffU) * part) >> 8 & 0xff00ffU;
        u32 g = (((0x3b62b0U) & 0x00ff00U) * (256U - part) + ((0x8a5a8cU) & 0x00ff00U) * part) >> 8 & 0x00ff00U;
        sk_qfill(x0, y, x1 - x0, 1, rb | g);
    }
    (void)sk_text(&sk_big, x0 + 26, top + 30, v->title, SK_PAPER, 256U, 220);
    if (v->battery[0])
        (void)sk_text(&sk_small, x1 - 26 - sk_width(&sk_small, v->battery), top + 30, v->battery, SK_SOFT, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? SK_INK : SK_PAPER;
        if (lit) sk_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 20, SK_PAPER);
        if (row == v->light) {
            (void)sk_text(&sk_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= sk_width(&sk_mid, v->value);
            (void)sk_text(&sk_mid, end, mid, v->value, tone, 256U, 90);
            (void)sk_text(&sk_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)sk_text(&sk_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = sk_text(&sk_small, x, y, "A ", 0xffd58aU, 256U, 40) + 8;
    x = sk_text(&sk_small, x, y, v->open, SK_SOFT, 256U, 130) + 24;
    x = sk_text(&sk_small, x, y, "B ", 0xffd58aU, 256U, 40) + 8;
    (void)sk_text(&sk_small, x, y, v->back, SK_SOFT, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(sk_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(sk_back);
    sk_centred(&sk_big, 360, 200, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(sk_back);
}
#endif
