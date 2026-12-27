/* SPDX-License-Identifier: GPL-2.0-or-later
 * Amber: a look for the menu in the manner of MustardOS's stock theme (apps/
 * amber/README.md): a grid of tiles over a slowly turning disk of dust, plain
 * lists with an amber lit row, round button hints. The colours and places
 * follow their theme; the code, icons and wallpaper are our own.
 *
 * The turn draws only the disk's own pixels: what lies over them (tiles, name,
 * hints) is kept ready in am_back, which nothing else needs while the menu
 * stands (am_keep).
 *
 * Motion: the disk turns for a minute after the last press (Home only), the lit
 * row or tile gives a small push the way it was reached, and a long lit name
 * walks to its end and back. At rest nothing is drawn. */

#include "../xmbird/zones.generated.h"
#include "assets.generated.h"

#define AW 720
#define AH 480
#define AM_AMBER 0xcbaa0fU
#define AM_DARK 0x100808U
#define AM_TEXT 0xe8e8e8U
#define AM_FAINT 0x808080U
#define AM_ROWS 9
#define AM_ROW_Y 46
#define AM_ROW_STEP 43
#define AM_ROW_H 40
#define AM_FOOT_Y 436
#ifndef AMBER_MOTION
#define AMBER_MOTION 1 /* 0: nothing turns, pushes or walks, to compare */
#endif
#ifndef AMBER_TURN_MS
#define AMBER_TURN_MS 60000U /* how long the disk turns after a press */
#endif
#ifndef AMBER_MINUTE_CLOCK
#define AMBER_MINUTE_CLOCK 1 /* one wake a minute while the screen is lit */
#endif
#ifndef AMBER_FRAME_MS
#define AMBER_FRAME_MS 42U /* 24 a second, as their wallpaper film */
#endif
/* The rings of the disk that turn, of AM_TEX_R. The dark middle and the faint
 * outer dust look the same turned, so they stand. */
#define AM_SPIN_FROM 18U
#define AM_SPIN_TO 80U
/* What lies over the disk is made ready this many rows at a time, the buttons
 * read between. */
#define AM_KEEP_ROWS 32
#define AM_KEEP_ALL ((1U << (AH / AM_KEEP_ROWS)) - 1U)

static u32 am_back[AW * AH] __attribute__((aligned(4096)));
static int am_top, am_bottom = AH; /* screen rows being drawn */
static u32 am_minute = 99U;

static struct {
    u32 root_view, place, first, count, selection, valid, home, was_home;
    u64 moved_ms;      /* when the lit row last changed */
    u64 turn_until_ms; /* the disk turns until then */
    u64 frame_ms;      /* when the next frame is due, 0: none */
    u64 counter_until_ms;
    int push_x, push_y; /* where the push goes */
} am;

static void move_selection(int direction, u32 steps);
static u32 am_unkept = AM_KEEP_ALL; /* a bit for each AM_KEEP_ROWS rows of am_back
                                     * that don't hold what lies over the disk */
static u32 am_phase; /* how far the disk has turned, in turns of AM_TEX_A */

/* ---- paint ---- */

static inline __attribute__((always_inline)) u32 am_mix(u32 under, u32 over, u32 alpha) {
    u32 rb = under & 0xff00ffU, g = under & 0x00ff00U;
    rb += (((over & 0xff00ffU) - rb) * alpha >> 8);
    g += (((over & 0x00ff00U) - g) * alpha >> 8);
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* A run of pixels under one colour: what of the colour there is, worked out
 * once, so that the compiler can take four at a time. */
static void am_run(u32 *__restrict out, int count, u32 tone, u32 alpha) {
    if (alpha == 256U) {
        u32 colour = tone & 0xffffffU;
        for (int i = 0; i < count; i++) out[i] = colour;
        return;
    }
    u32 rb = (tone & 0xff00ffU) * alpha, g = (tone & 0x00ff00U) * alpha, keep = 256U - alpha;
    for (int i = 0; i < count; i++) {
        u32 under = out[i];
        out[i] = (((under & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU) |
                 (((under & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U);
    }
}

static void am_fill(int x, int y, int w, int h, u32 tone, u32 alpha) {
    if (x < 0) w += x, x = 0;
    if (x + w > AW) w = AW - x;
    if (y < am_top) h -= am_top - y, y = am_top;
    if (y + h > am_bottom) h = am_bottom - y;
    if (w <= 0 || h <= 0) return;
    for (int row = y; row < y + h; row++) {
        u32 *out = am_back + (u32)row * AW + (u32)x;
        am_run(out, w, tone, alpha < 256U ? alpha : 256U);
    }
}

static u32 am_root(u32 value) {
    u32 bit = value ? 1U << ((31U - (u32)__builtin_clz(value)) & ~1U) : 0U;
    u32 result = 0U;
    while (bit) {
        if (value >= result + bit) value -= result + bit, result = (result >> 1) + bit;
        else result >>= 1;
        bit >>= 2;
    }
    return result;
}

/* How much of pixel (x, y) a box of w by h with corners of radius r covers,
 * 0 to 256. Outside the box, `soft` pixels of fading shadow. */
static u32 am_cover(int x, int y, int w, int h, int r, int soft) {
    int dx = x < r ? r - x : x >= w - r ? x - (w - r - 1) : 0;
    int dy = y < r ? r - y : y >= h - r ? y - (h - r - 1) : 0;
    /* Away from the corners the distance needs no root. In sixteenths. */
    int far = (dx && dy ? (int)am_root((u32)(dx * dx + dy * dy) * 256U) : (dx + dy) * 16) - r * 16;
    if (far <= -8) return 256U;
    if (soft) return far >= soft * 16 ? 0U : (u32)(soft * 16 - far) * 256U / (u32)(soft * 16 + 8);
    return far >= 8 ? 0U : (u32)(8 - far) * 16U;
}

/* A rounded box, its colour running from top to bottom. */
static void am_round(int x, int y, int w, int h, int r, u32 top, u32 bottom, u32 alpha) {
    int from = y < am_top ? am_top - y : 0, to = y + h > am_bottom ? am_bottom - y : h;
    for (int row = from; row < to; row++) {
        u32 tone = am_mix(top, bottom, h > 1 ? (u32)row * 256U / (u32)(h - 1) : 0U);
        u32 *out = am_back + (u32)(y + row) * AW;
        int corner = row < r || row >= h - r ? r : 0;
        for (int column = 0; column < w; column++) {
            int sx = x + column;
            u32 a = alpha;
            if (column == corner && w > 2 * corner) { /* the straight middle */
                int first = x + column < 0 ? 0 : x + column;
                int last = x + w - corner > AW ? AW : x + w - corner;
                if (last > first) am_run(out + first, last - first, tone, alpha);
                column = w - corner - 1;
                continue;
            }
            if (sx < 0 || sx >= AW) continue;
            if (corner) a = am_cover(column, row, w, h, r, 0) * alpha >> 8;
            if (a) out[sx] = am_mix(out[sx], tone, a);
        }
    }
}

/* The shadow of a box, only where the box itself will not be drawn: how dark
 * (x, y) from the box's corner is. */
#define AM_SHADOW_OFF 8
#define AM_SHADOW_SOFT 8
static u32 am_shade(int x, int y, int w, int h, int r) {
    if (x < w && y < h && am_cover(x, y, w, h, r, 0) == 256U) return 0U;
    return am_cover(x - AM_SHADOW_OFF, y - AM_SHADOW_OFF, w, h, r, AM_SHADOW_SOFT) * 150U >> 8;
}

/* A tile is drawn again with every frame, so its shadow is kept. */
#define AM_MASK 156
static u8 am_mask[AM_MASK * AM_MASK];
static int am_mask_size;

static void am_shadow(int x, int y, int w, int h, int r) {
    int across = w + AM_SHADOW_OFF + AM_SHADOW_SOFT, down = h + AM_SHADOW_OFF + AM_SHADOW_SOFT;
    int kept = w == h && across <= AM_MASK;
    int from = y < am_top ? am_top - y : 0, to = y + down > am_bottom ? am_bottom - y : down;
    if (kept && am_mask_size != w) {
        for (int row = 0; row < down; row++)
            for (int column = 0; column < across; column++)
                am_mask[row * AM_MASK + column] = (u8)am_shade(column, row, w, h, r);
        am_mask_size = w;
    }
    for (int row = from; row < to; row++) {
        u32 *out = am_back + (u32)(y + row) * AW;
        int inside = row >= r && row < h - r;
        for (int column = 0; column < across; column++) {
            if (inside && !column) column = w - r; /* under the box */
            if (x + column < 0 || x + column >= AW) continue;
            u32 a = kept ? am_mask[row * AM_MASK + column] : am_shade(column, row, w, h, r);
            if (a) out[x + column] = am_mix(out[x + column], 0U, a);
        }
    }
}

/* A 4-bit picture of w by h, in one colour. */
static void am_ink(int x, int y, const u8 *bits, int w, int h, u32 tone, u32 alpha) {
    int stride = (w + 1) / 2;
    int from = y < am_top ? am_top - y : 0, to = y + h > am_bottom ? am_bottom - y : h;
    for (int row = from; row < to; row++) {
        const u8 *in = bits + row * stride;
        u32 *out = am_back + (u32)(y + row) * AW;
        for (int column = 0; column < w; column++) {
            u32 pair = in[column / 2];
            if (!pair) {
                column |= 1;
                continue;
            }
            u32 a = column & 1 ? pair & 15U : pair >> 4;
            if (a && x + column >= 0 && x + column < AW)
                out[x + column] = am_mix(out[x + column], tone, a * alpha * 17U >> 8);
        }
    }
}

static void am_icon_small(int x, int y, u32 icon, u32 tone) {
    am_ink(x, y, am_icons_small + icon * (AM_ICON_SMALL / 2U) * AM_ICON_SMALL, AM_ICON_SMALL,
           AM_ICON_SMALL, tone, 256U);
}

/* ---- words ---- */

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int am_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static u32 am_code(const char **text) {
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

static u32 am_glyph(u32 code) {
    return code >= 32U && code < 127U ? code - 32U
           : code >= 160U && code < 256U ? code - 160U + 95U
           : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
}

struct am_face { const u8 *advance, *letters; int cell, line; };
static const struct am_face am_list_face = {am_list_advance, am_list_letters, AM_LIST_CELL, AM_LIST_LINE};
static const struct am_face am_head_face = {am_head_advance, am_head_letters, AM_HEAD_CELL, AM_HEAD_LINE};

static int am_width(const struct am_face *face, const char *text) {
    int width = 0;
    if (am_coded(text)) return (int)string_length(text) * 12;
    text = look_said(text);
    while (*text) width += face->advance[am_glyph(am_code(&text))];
    return width;
}

/* Text from x in the box of the face's line at y, cut at `right` pixels. Below
 * `left` nothing is drawn, so that a walking name stays in its place. */
static void am_letters(const struct am_face *face, int x, int y, const char *text, u32 tone,
                       int left, int right) {
    int stride = face->cell / 2;
    if (am_coded(text)) { /* other languages: the menu's own letters */
        int room = (right - x) / 12;
        if (room > 0 && x >= left && y + 8 >= am_top && y + 24 <= am_bottom)
            draw_text_limited(x, y + 8, text, 2, tone, (u32)room);
        return;
    }
    if (y >= am_bottom || y + face->line <= am_top) return;
    text = look_said(text);
    while (*text && x < right) {
        u32 index = am_glyph(am_code(&text));
        const u8 *bits = face->letters + index * (u32)(stride * face->line);
        int from = y < am_top ? am_top - y : 0, to = y + face->line > am_bottom ? am_bottom - y : face->line;
        int first = left > x ? left - x : 0, last = right - x < face->cell ? right - x : face->cell;
        if (first < -x) first = -x;
        if (last > AW - x) last = AW - x;
        /* One source byte covers two pixels. Clip once and skip empty pairs. */
        for (int row = from; row < to && first < last; row++) {
            u32 *out = am_back + (u32)(y + row) * AW;
            const u8 *in = bits + row * stride;
            int column = first;
            if (column & 1) {
                u32 a = in[column / 2] & 15U;
                if (a) out[x + column] = am_mix(out[x + column], tone, a * 17U + 1U);
                column++;
            }
            for (; column + 1 < last; column += 2) {
                u32 pair = in[column / 2];
                if (!pair) continue;
                u32 a = pair >> 4, b = pair & 15U;
                if (a) out[x + column] = am_mix(out[x + column], tone, a * 17U + 1U);
                if (b) out[x + column + 1] = am_mix(out[x + column + 1], tone, b * 17U + 1U);
            }
            if (column < last) {
                u32 a = in[column / 2] >> 4;
                if (a) out[x + column] = am_mix(out[x + column], tone, a * 17U + 1U);
            }
        }
        x += face->advance[index];
    }
}

/* With their theme's dark edge below and to the right. */
static void am_shadowed(const struct am_face *face, int x, int y, const char *text, u32 tone,
                        int left, int right) {
    am_letters(face, x + 2, y + 2, text, 0U, left + 2, right + 2);
    am_letters(face, x, y, text, tone, left, right);
}

/* One that does not fit ends in three dots. */
static void am_fitted(const struct am_face *face, int x, int y, const char *text, u32 tone,
                      int width, int shadow) {
    char cut[128];
    if (am_width(face, text) > width && !am_coded(text)) {
        const char *at = text;
        int used = 3 * face->advance['.' - 32];
        u32 length = 0U;
        while (*at) {
            const char *next = at;
            u32 index = am_glyph(am_code(&next));
            if (used + face->advance[index] > width || length + (u32)(next - at) + 4U > sizeof(cut))
                break;
            used += face->advance[index];
            while (at < next) cut[length++] = *at++;
        }
        while (length && cut[length - 1U] == ' ') length--;
        cut[length++] = '.', cut[length++] = '.', cut[length++] = '.';
        cut[length] = 0;
        text = cut;
    }
    if (shadow) am_shadowed(face, x, y, text, tone, x, x + width);
    else am_letters(face, x, y, text, tone, x, x + width);
}

/* The menu's words are capitals; here they are written as a title is. */
static const char *am_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (am_coded(label)) return label;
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

static const char *am_title(const char *label, char *out, u32 size) {
    return am_case(label, out, size, 0);
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *am_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (am_coded(name)) return name;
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

static const char *am_item_name(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return am_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        for (const char *at = name; *at; at++)
            if (*at == ' ') return am_name(name, out, size); /* GAME BOY is words, SNES is not */
        return name;
    }
    return am_name(name, out, size);
}

/* ---- the time, in the Clock app's zone ---- */

static struct {
    char zone[64];
    u8 known, twelve;
} am_clock;

/* Days since 1970 to a year (H. Hinnant's civil_from_days). */
static u32 am_year(long seconds) {
    long z = seconds / 86400 + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    return (u32)(yoe + era * 400 + (mp >= 10 ? 1 : 0));
}

static long am_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long am_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = am_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? am_days((long)year + 1, 1, 1) : am_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long am_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = am_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = am_year(utc + rule->std * 60L);
    start = am_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = am_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void am_read_clock(void) {
    char text[1024];
    long count;
    if (am_clock.known || !look_may_animate()) return;
    am_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(am_clock.zone) && line[5 + n] > ' ') {
                am_clock.zone[n] = line[5 + n];
                n++;
            }
            am_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) am_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static long am_seconds(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return (long)now.sec;
}

/* ---- the wallpaper ---- */

#define AH2 (AH / 2)
#define AW2 (AW / 2)
#define AM_NO_DISK 0xffffffffU

static u32 am_wall[AW2 * AH2];  /* the sky, then the disk over it, half size */
static u32 am_where[AW2 * AH2]; /* each pixel's place on the disk */
static u16 am_row_phase[AH2]; /* the turn each row of am_wall shows, plus 1 */
static int am_mapped;

static u32 am_colour(u32 v) {
    u32 r = v >> 11 & 31U, g = v >> 5 & 63U, b = v & 31U;
    return (r << 3 | r >> 2) << 16 | (g << 2 | g >> 4) << 8 | (b << 3 | b >> 2);
}

/* The angle of (x, y) in turns of AM_TEX_A, to a third of a degree. */
static u32 am_angle(int x, int y) {
    int ax = x < 0 ? -x : x, ay = y < 0 ? -y : y;
    int big = ax > ay ? ax : ay, small = ax > ay ? ay : ax;
    int t = big ? small * 256 / big : 0; /* tangent, 0 to 256 */
    int a = t * (64 * 256 + (256 - t) * 22) >> 16; /* 0 to 64: an eighth of a turn */
    if (ay > ax) a = 128 - a;
    if (x < 0) a = 256 - a;
    if (y < 0) a = 512 - a;
    return (u32)a & (AM_TEX_A - 1U);
}

/* In each half size row, the two stretches that the turn changes: left and
 * right of the dark middle. `turn` in am_wall, `draw` on the screen, where a
 * pixel also takes from its neighbour to the right and below. */
struct am_span { u16 from[2], to[2]; };
static struct am_span am_turn_span[AH2], am_draw_span[AH2];

static int am_spins(u32 where) {
    u32 ring = where >> 16;
    return where != AM_NO_DISK && ring >= AM_SPIN_FROM && ring < AM_SPIN_TO;
}

/* The pixels of a row that `is` marks, as at most two stretches: the widest gap
 * between them is left out. */
static void am_stretches(const u8 *is, struct am_span *span) {
    int first = -1, last = -1, gap = 0, gap_at = 0;
    for (int x = 0; x < AW2; x++) {
        if (!is[x]) continue;
        if (first < 0) first = x;
        else if (x - last - 1 > gap) gap = x - last - 1, gap_at = last + 1;
        last = x;
    }
    span->from[0] = span->to[0] = span->from[1] = span->to[1] = 0;
    if (first < 0) return;
    span->from[0] = (u16)first;
    span->to[0] = (u16)(gap ? gap_at : last + 1);
    if (gap) span->from[1] = (u16)(gap_at + gap), span->to[1] = (u16)(last + 1);
}

static void am_spans(void) {
    u8 rows[2][AW2], draw[AW2];
    for (int x = 0; x < AW2; x++) rows[0][x] = (u8)am_spins(am_where[x]);
    for (int y = 0; y < AH2; y++) {
        const u8 *turn = rows[y & 1];
        u8 *lower = rows[(y + 1) & 1];
        if (y + 1 < AH2)
            for (int x = 0; x < AW2; x++)
                lower[x] = (u8)am_spins(am_where[(y + 1) * AW2 + x]);
        const u8 *below = y + 1 < AH2 ? lower : turn;
        for (int x = 0; x < AW2 - 1; x++)
            draw[x] = (u8)(turn[x] | turn[x + 1] | below[x] | below[x + 1]);
        draw[AW2 - 1] = (u8)(turn[AW2 - 1] | below[AW2 - 1]);
        am_stretches(turn, &am_turn_span[y]);
        am_stretches(draw, &am_draw_span[y]);
    }
}

/* Once: where the disk lies. It is tipped 22 degrees and seen from above, its
 * middle at (148, 93) of the half size screen. */
static void am_map(void) {
    for (int y = 0; y < AH2; y++)
        for (int x = 0; x < AW2; x++) {
            int dx = x - 148, dy = y - 93;
            int u = (dx * 237 + dy * 96) >> 4;   /* along the disk, sixteenths */
            int v = (dy * 237 - dx * 96) >> 4;   /* across it */
            v = v * (v < 0 ? 38 : 31) >> 4;      /* seen at a slant, wider below */
            u32 square = (u32)(u * u + v * v);
            /* First distance whose integer radial texel is outside the disk. */
            const u32 edge = (AM_TEX_R * (182U * 16U) + AM_TEX_R - 2U) / (AM_TEX_R - 1U);
            if (square >= edge * edge) {
                am_where[y * AW2 + x] = AM_NO_DISK;
            } else {
                /* The disk's bounded squared distances fit exactly in a
                 * float. Correct the rounded hardware root at the integer
                 * boundary before deriving the same radial texel. */
#if defined(__clang__)
                _Static_assert((AM_TEX_R * (182U * 16U) + AM_TEX_R - 2U) /
                               (AM_TEX_R - 1U) <= 4096U, "exact float disk square");
                u32 distance = (u32)__builtin_elementwise_sqrt((float)square);
                if (distance * distance > square) distance--;
                else if ((distance + 1U) * (distance + 1U) <= square) distance++;
#else
                u32 distance = am_root(square);
#endif
                u32 r = distance * (AM_TEX_R - 1U) / (182U * 16U);
                am_where[y * AW2 + x] = r << 16 | am_angle(u, v);
            }
        }
    am_spans();
    am_mapped = 1;
}

static inline __attribute__((always_inline)) u32 am_dot(u32 i) {
    u32 under = am_colour(am_sky[i]), where = am_where[i];
    if (where != AM_NO_DISK) {
        u32 ring = where >> 16;
        u32 turn = ring >= AM_SPIN_FROM && ring < AM_SPIN_TO ? am_phase : 0U;
        u32 at = ring * AM_TEX_A + ((where + turn) & (AM_TEX_A - 1U));
        u32 cover = am_disk_cover[at];
        if (cover) under = am_mix(under, am_colour(am_disk[at]), cover * 8U);
    }
    return under;
}

static void am_turn_wall(int from, int to) {
    if (!am_mapped) am_map();
    for (int y = from; y < to; y++) {
        if (am_row_phase[y] == am_phase + 1U) continue;
        for (u32 i = (u32)y * AW2; i < (u32)(y + 1) * AW2; i++) am_wall[i] = am_dot(i);
        am_row_phase[y] = (u16)(am_phase + 1U);
    }
}

static inline __attribute__((always_inline)) u32 am_between(u32 a, u32 b) {
    return (a & b) + (((a ^ b) & 0xfefefeU) >> 1);
}

static void am_wallpaper(void) {
    am_turn_wall(am_top / 2, am_bottom < AH ? am_bottom / 2 + 1 : AH2);
    for (int y = am_top; y < am_bottom; y++) {
        const u32 *in = am_wall + (y / 2) * AW2;
        const u32 *below = y & 1 && y / 2 + 1 < AH2 ? in + AW2 : in;
        u32 *out = am_back + (u32)y * AW;
        if (below == in) {
            for (int x = 0; x < AW2 - 1; x++) {
                out[2 * x] = in[x];
                out[2 * x + 1] = am_between(in[x], in[x + 1]);
            }
            out[AW - 2] = out[AW - 1] = in[AW2 - 1];
        } else {
            u32 left = am_between(in[0], below[0]);
            for (int x = 0; x < AW2 - 1; x++) {
                u32 right = am_between(in[x + 1], below[x + 1]);
                out[2 * x] = left;
                out[2 * x + 1] = am_between(left, right);
                left = right;
            }
            out[AW - 2] = out[AW - 1] = left;
        }
    }
}

/* A pixel of the disk under what am_back keeps: the colour there in the low
 * three bytes, and in the high one how much of the disk shows, 255 for all. */
static inline __attribute__((always_inline)) u32 am_under(u32 disk, u32 kept) {
    u32 shows = kept >> 24;
    if (shows == 255U) return disk;
    return (((disk & 0xff00ffU) * shows >> 8 & 0xff00ffU) |
            ((disk & 0x00ff00U) * shows >> 8 & 0x00ff00U)) + (kept & 0xffffffU);
}

/* One frame of the turn, straight to the screen: the disk's pixels and no
 * others. Needs am_back kept (am_keep). */
static void am_spin(void) {
    for (int y = 0; y < AH2; y++) {
        for (int n = 0; n < 2; n++)
            for (u32 i = (u32)(y * AW2 + am_turn_span[y].from[n]);
                 i < (u32)(y * AW2 + am_turn_span[y].to[n]); i++)
                am_wall[i] = am_dot(i);
        am_row_phase[y] = (u16)(am_phase + 1U);
    }
    for (int y = 0; y < AH2; y++) {
        const u32 *in = am_wall + y * AW2;
        const u32 *below = y + 1 < AH2 ? in + AW2 : in;
        for (int n = 0; n < 2; n++) {
            int x = am_draw_span[y].from[n], to = am_draw_span[y].to[n];
            if (x >= to) continue;
            const u32 *kept = am_back + (u32)y * 2U * AW + (u32)x * 2U;
            volatile u64 *out = (volatile u64 *)(fb + (u64)(u32)y * 2U * RG34XX_FB_STRIDE) + x;
            volatile u64 *next = (volatile u64 *)(fb + ((u64)(u32)y * 2U + 1U) * RG34XX_FB_STRIDE) + x;
            BIRD_PROFILE_RECTANGLE(x * 2, y * 2, (to - x) * 2, 2);
            u32 left = am_between(in[x], below[x]);
            for (; x < to; x++, kept += 2) {
                u32 right = x + 1 < AW2 ? am_between(in[x + 1], below[x + 1]) : left;
                u32 a = x + 1 < AW2 ? am_between(in[x], in[x + 1]) : in[x];
                *out++ = am_under(in[x], kept[0]) | (u64)am_under(a, kept[1]) << 32;
                *next++ = am_under(left, kept[AW]) |
                          (u64)am_under(am_between(left, right), kept[AW + 1]) << 32;
                left = right;
            }
        }
    }
    framebuffer_barrier();
}

/* The list pages: grey running down to black, dithered. */
static void am_plain(void) {
    static const u8 order[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    for (int y = am_top; y < am_bottom; y++) {
        u32 *out = am_back + (u32)y * AW, level = 0x44U * (u32)(AH - 1 - y) * 16U / (AH - 1);
        u32 tone[4];
        for (int i = 0; i < 4; i++) tone[i] = ((level + order[y & 3][i]) / 16U) * 0x010101U;
        xrgb_quad pattern = (xrgb_quad)tone[0] | (xrgb_quad)tone[1] << 32 |
                            (xrgb_quad)tone[2] << 64 | (xrgb_quad)tone[3] << 96;
        for (u32 x = 0U; x < AW / 4U; x++) ((xrgb_quad *)out)[x] = pattern;
    }
}

/* ---- the push ---- */

/* 0 to 4 and back, as their lit row moves: 80 ms out, 20 there, 130 home. */
static int am_push(void) {
    u64 t = boot_ms() - am.moved_ms;
    u32 q;
    if (!AMBER_MOTION || !am.moved_ms || t >= 230U) return 0;
    if (t >= 80U && t < 100U) return 4;
    q = t < 80U ? (u32)t * 256U / 80U : (u32)(230U - t) * 256U / 130U;
    q = q < 128U ? q * q >> 7 : 256U - ((256U - q) * (256U - q) >> 7);
    return (int)((q * 4U + 128U) >> 8);
}

/* ---- the frame's edges ---- */

BAR_PUT(amber_mark_put, am_fill(x, y, 1, 1, colour, share))

static void am_header(void) {
    char text[32];
    u32 length;
    long seconds = am_seconds();
    u32 local = (u32)((seconds + am_offset(seconds)) % 86400);
    u32 hour = local / 3600U, minute = local / 60U % 60U;
    int right = 708;
    am_minute = minute;
    if (am_top >= 42) return;
    length = 0U;
    u32 shown = am_clock.twelve ? (hour % 12U ? hour % 12U : 12U) : hour;
    if (shown < 10U) text[length++] = '0';
    length = append_number(text, length, shown);
    text[length++] = ':';
    if (minute < 10U) text[length++] = '0';
    length = append_number(text, length, minute);
    if (am_clock.twelve)
        text[length++] = ' ', text[length++] = hour < 12U ? 'A' : 'P', text[length++] = 'M';
    text[length] = 0;
    if (bar_clock()) am_shadowed(&am_head_face, 10, 5, text, 0xffffffU, 0, 300);
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? 0x2eb774U : battery_percent <= 15 ? 0xe60012U : AM_TEXT;
        if (bar_battery_icon()) {
            am_fill(right - 24 + 2, 16, 22, 14, 0U, 256U);
            am_round(right - 24, 14, 22, 14, 3, tone, tone, 256U);
            am_fill(right - 2, 18, 3, 6, tone, 256U);
            am_fill(right - 21, 17, 16, 8, AM_DARK, 256U);
            am_fill(right - 20, 18, battery_percent * 14 / 100, 6, tone, 256U);
            right -= 32;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            right -= am_width(&am_head_face, text);
            am_shadowed(&am_head_face, right, 5, text, 0xffffffU, 0, AW);
            right -= 8;
        }
    }
    (void)draw_bar_smooth(amber_mark_put, right, 12, 0xffffffU, BAR_REGULAR);
}

static void am_key_dot(int x, int y, int w, int h, u32 tone) { am_round(x, y, w, h, 0, tone, tone, 256U); }
/* A round amber button and what it does. Returns where the next starts. */
static int am_hint(int x, char button, const char *word) {
    char title[48], key[2] = {button, 0};
    const char *letter = bird_key_mark(key);
    const char *name = am_title(word, title, sizeof(title));
    int width = am_width(&am_head_face, name), y = AM_FOOT_Y + 9;
    if (button == '+') { /* the four directions */
        am_round(x + 9, y, 8, 26, 3, AM_AMBER, AM_AMBER, 256U);
        am_round(x, y + 9, 26, 8, 3, AM_AMBER, AM_AMBER, 256U);
    } else {
        am_round(x + 1, y + 1, 24, 24, 12, bird_key_fill(key, AM_AMBER),
                 bird_key_fill(key, AM_AMBER), 256U);
        am_letters(&am_list_face, x + 13 - am_width(&am_list_face, letter) / 2, y - 2, letter,
                   bird_key_ink(key, AM_DARK), 0, AW);
        bird_key_over(key, x + 13, y + 13, 24, bird_key_ink(key, AM_DARK), am_key_dot);
    }
    x += 33;
    am_shadowed(&am_head_face, x, AM_FOOT_Y + 5, name, AM_TEXT, 0, AW);
    return x + width + 14;
}

/* A panel of theirs above the hints: what is queued, or the question. */
static void am_message(const char *first, const char *second) {
    char words[96];
    int width = am_width(&am_list_face, first) + (second ? am_width(&am_list_face, second) + 10 : 0);
    if (width > 660) width = 660;
    int x = (AW - width) / 2;
    am_round(x - 18, 388, width + 36, 44, 10, AM_AMBER, AM_AMBER, 200U);
    am_round(x - 16, 390, width + 32, 40, 8, AM_DARK, AM_DARK, 256U);
    am_letters(&am_list_face, x, 395, first, second ? AM_AMBER : AM_TEXT, 0, x + width);
    if (second) {
        int from = x + am_width(&am_list_face, first) + 10;
        am_fitted(&am_list_face, from, 395, am_name(second, words, sizeof(words)), AM_TEXT,
                  x + width - from, 0);
    }
}

/* Home as its grid of tiles. Select shows it as a list, as every other page. */
static int am_at_home(void) { return view == VIEW_MENU && !menu_page && !look_view; }

static void am_footer(void) {
    char words[64];
    const char *action = selected_action(), *note = selected_note();
    int x = 18;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = am_hint(x, 'A', menu_word[WORD_REPLACE]);
        (void)am_hint(x, 'B', menu_word[WORD_KEEP]);
    } else {
        int setting = view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING;
        if (setting) x = am_hint(x, '+', menu_word[WORD_CHANGE]);
        else if (action) x = am_hint(x, 'A', action);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || view != VIEW_MENU ||
            menu_page) /* Home as a list has nowhere to go back to */
            x = am_hint(x, 'B', menu_word[view == VIEW_SEARCH && search_length &&
                                          selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite() && !am_at_home())
            x = am_hint(x, 'Y', menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) x = am_hint(x, 'X', menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE)
        am_message(am_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                          ? WORD_REPLACE : WORD_QUEUED], words, sizeof(words)),
                   pending_launch_name(&pending_launch));
    else if (note) am_message(am_case(note, words, sizeof(words), 1), 0);
}

/* ---- Home: tiles ---- */

static u32 am_key_icon(const char *key) {
    static const struct { const char *start; u8 icon; } table[] = {
        {"menu-play-search", AI_SEARCH}, {"menu-play", AI_PLAY}, {"menu-listen", AI_LISTEN},
        {"menu-read", AI_READ}, {"menu-watch", AI_WATCH}, {"menu-create", AI_CREATE},
        {"menu-tools", AI_TOOLS}, {"menu-recent", AI_RECENT}, {"menu-manage", AI_MANAGE},
        {"menu-quit", AI_QUIT}, {"menu-favorites", AI_FAVORITES},
        {"menu-collections", AI_FOLDER},
    };
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].start)) return table[i].icon;
    return AI_APP;
}

/* Four across as theirs, five when the menu has nine; a short second row
 * stands in the middle. */
struct am_grid { int columns, size, step_x, step_y, top; };

static struct am_grid am_grid(u32 count) {
    struct am_grid g = {4, 140, 170, 160, 60};
    if (count > 8U) g.columns = 5, g.size = 124, g.step_x = 139, g.step_y = 154, g.top = 66;
    /* Two rows of five is all the big sizes hold: past ten, rows of six. */
    if (count > 10U) g.columns = 6, g.size = 96, g.step_x = 114, g.step_y = 105, g.top = 60;
    return g;
}

static void am_tile_place(u32 i, u32 count, int *x, int *y) {
    struct am_grid g = am_grid(count);
    u32 row = i / (u32)g.columns, across = count - row * (u32)g.columns;
    if (across > (u32)g.columns) across = (u32)g.columns;
    *x = (AW - (int)across * g.step_x + (g.step_x - g.size)) / 2 +
         (int)(i % (u32)g.columns) * g.step_x;
    *y = g.top + (int)row * g.step_y;
}

static void am_home(void) {
    u32 count = menu_row_count;
    struct am_grid g = am_grid(count);
    for (u32 i = 0U; i < count; i++) {
        int x, y, lit = i == selection;
        am_tile_place(i, count, &x, &y);
        if (lit) {
            int push = am_push();
            x += am.push_x * push, y += am.push_y * push;
        }
        if (y >= am_bottom || y + g.size + 16 <= am_top) continue;
        u32 node = menu_row[i];
        const struct menu_node *at = &menu_node[node];
        u32 icon = at->app && !at->key ? AI_APP : am_key_icon(at->key);
        int muted = menu_row_muted >> i & 1U;
        am_shadow(x, y, g.size, g.size, 16);
        am_round(x, y, g.size, g.size, 16, lit ? AM_AMBER : 0x686868U,
                 lit ? 0x9c7400U : 0x3f3f3fU, 192U);
        int size = count > 8U ? AM_ICON_MID : AM_ICON_BIG;
        const u8 *bits = (count > 8U ? am_icons_mid : am_icons_big) + icon * (u32)(size / 2 * size);
        int from = x + (g.size - size) / 2, top = y + (g.size - size) / 2;
        am_ink(from + 3, top + 3, bits, size, size, 0U, muted ? 50U : 130U);
        am_ink(from, top, bits, size, size, AM_TEXT, muted ? 80U : 232U);
    }
    if (pending_launch.kind == PENDING_LAUNCH_NONE && !selected_note() && selection < count) {
        char title[64];
        const char *name = am_title(menu_node[menu_row[selection]].label, title, sizeof(title));
        am_shadow(35, 381, 650, 48, 16);
        am_round(35, 381, 650, 48, 16, 0x686868U, 0x3f3f3fU, 192U);
        am_shadowed(&am_head_face, (AW - am_width(&am_head_face, name)) / 2, 388, name, AM_TEXT, 0, AW);
    }
}

/* ---- lists ---- */

static u32 am_item_icon(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return AI_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? AI_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? AI_PAGE : AI_WATCH;
    }
    if (item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[index];
        if (node->kind == MENU_KIND_PAGE || node->kind == MENU_KIND_LIST) return AI_FOLDER;
        if (node->key && string_starts_with(node->key, "menu-quit")) return AI_QUIT;
        return node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO ? AI_MANAGE : AI_APP;
    }
    return item < ITEM_CATEGORY ? AI_FOLDER : AI_FOLDER;
}

static const char *am_row_value(u32 item, const char **name) {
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

/* The lit one stays in the middle once there are more than fit. */
static u32 am_first_row(void) {
    u32 count = current_count();
    if (count <= AM_ROWS || selection < AM_ROWS / 2) return 0U;
    u32 first = selection - AM_ROWS / 2;
    return first + AM_ROWS > count ? count - AM_ROWS : first;
}

static int am_list_width(void) { return view_takes_pictures() ? 432 : AW; }

/* A long lit name: there after 2 s at 60 pixels a second, 2 s, and back. */
static int am_walk_over; /* how far the lit name has to walk */
static int am_walk(u64 now) {
    u64 t, span;
    if (!AMBER_MOTION || am_walk_over <= 0 || menu_dim_level || saver) return 0;
    span = (u64)am_walk_over * 1000U / 60U;
    t = (now - am.moved_ms) % (2U * (span + 2000U));
    if (t < 2000U) return 0;
    if (t < 2000U + span) return (int)((t - 2000U) * 60U / 1000U);
    if (t < 4000U + span) return am_walk_over;
    return am_walk_over - (int)((t - 4000U - span) * 60U / 1000U);
}

static void am_row(int y, u32 item, int lit, int muted) {
    char title[128], system[48], words[64];
    const char *name = item_name(item), *value;
    int width = am_list_width(), right = width - 14, push = lit ? am_push() : 0;
    u32 tone = lit ? AM_DARK : AM_TEXT;
    if (!name) return;
    if (muted) tone = lit ? 0x504810U : AM_FAINT;
    value = am_row_value(item, &name);
    name = am_item_name(item, name, title, sizeof(title));
    y += push * am.push_y;
    int x = push * am.push_x;
    if (lit) am_round(x - 10, y, width + 10, AM_ROW_H, 10, AM_AMBER, AM_AMBER, 256U);
    am_icon_small(x + 14, y + 9, am_item_icon(item), tone);
    if (value) {
        const char *shown = am_title(value, words, sizeof(words));
        int size = am_width(&am_list_face, shown);
        if (size > 300) size = 300;
        am_fitted(&am_list_face, x + right - size, y + 5, shown, tone, size, !lit);
        right -= size + 16;
    } else if (view != VIEW_FAVORITES && is_item_favorite(item)) {
        right -= 26;
        am_ink(x + right + 6, y + 9,
               am_icons_small + AI_FAVORITES * (AM_ICON_SMALL / 2U) * AM_ICON_SMALL, AM_ICON_SMALL,
               AM_ICON_SMALL, tone, 256U);
    }
    if (item < ITEM_MEDIA && view != VIEW_GAMES) {
        const char *of = catalog_system_name(catalog_entry_system(item));
        of = am_item_name(ITEM_SYSTEM, of, system, sizeof(system));
        int size = am_width(&am_list_face, of);
        if (size > 180) size = 180;
        am_fitted(&am_list_face, x + right - size, y + 5, of, lit ? 0x504810U : AM_FAINT, size, !lit);
        right -= size + 16;
    }
    int room = right - 46;
    if (lit) {
        am_walk_over = am_width(&am_list_face, name) - room;
        if (AMBER_MOTION && am_walk_over > 0 && !am_coded(name)) {
            am_letters(&am_list_face, x + 46 - am_walk(boot_ms()), y + 5, name, tone, x + 46,
                       x + right);
            return;
        }
        am_walk_over = 0;
        am_fitted(&am_list_face, x + 46, y + 5, name, tone, room, 0);
    } else {
        am_fitted(&am_list_face, x + 46, y + 5, name, tone, room, 1);
    }
}

static int am_picture_place(int *x, int *y) {
    if (!view_takes_pictures() || !picture_width || picture_item != selected_game()) return 0;
    *x = 710 - (int)picture_width;
    *y = (AH - (int)picture_height) / 2 - 28;
    return 1;
}

static void am_picture(int x, int y) {
    /* The decoder draws a whole picture, so it is drawn when all of it is asked. */
    if (am_top > y || am_bottom < y + (int)picture_height) return;
    am_fill(x + 6, y + 6, (int)picture_width, (int)picture_height, 0U, 140U);
    art_draw(am_back + (u32)y * AW + (u32)x, AW, picture_blocks, picture_width, picture_height);
}

/* "5 / 40", for a moment after a move in a long list of games. */
static void am_counter(void) {
    char text[32];
    u32 count = current_count(), length;
    if (!am.counter_until_ms || boot_ms() >= am.counter_until_ms) return;
    length = append_number(text, 0U, selection + 1U);
    text[length++] = ' ', text[length++] = '/', text[length++] = ' ';
    length = append_number(text, length, count);
    text[length] = 0;
    int size = am_width(&am_list_face, text), x = am_list_width() - size - 34;
    am_round(x, 46, size + 24, 34, 10, AM_DARK, AM_DARK, 256U);
    am_letters(&am_list_face, x + 12, 48, text, 0xffffffU, 0, AW);
}

static void am_list(void) {
    u32 count = current_count(), first = am_first_row();
    int px, py;
    if (!count) {
        char words[64];
        if (view != VIEW_MENU)
            am_shadowed(&am_list_face, 46, AM_ROW_Y + 5,
                        am_title(menu_word[WORD_LOADING], words, sizeof(words)), AM_FAINT, 0, AW);
        return;
    }
    /* The lit row last: its push may lie over its neighbours. */
    for (u32 n = 0U; n < AM_ROWS && first + n < count; n++) {
        u32 i = first + n;
        int y = AM_ROW_Y + (int)n * AM_ROW_STEP;
        if (i == selection || y >= am_bottom || y + AM_ROW_STEP <= am_top) continue;
        am_row(y, item_on_row(i), 0, view == VIEW_MENU && row_is_muted(i));
    }
    if (selection >= first && selection < first + AM_ROWS && selection < count) {
        int y = AM_ROW_Y + (int)(selection - first) * AM_ROW_STEP;
        look_chosen(y, y + AM_ROW_H);
        if (y - 6 < am_bottom && y + AM_ROW_STEP + 6 > am_top)
            am_row(y, item_on_row(selection), 1, view == VIEW_MENU && row_is_muted(selection));
    }
    int pictured = am_picture_place(&px, &py);
    if (pictured) am_picture(px, py);
    struct look_lines details;
    if (look_lines(&details, am_title)) {
        /* In the picture's column, under it or in its place. */
        int y = pictured ? py + (int)picture_height + 12 : AH / 2 - 24;
        const char *line[2] = {details.who, details.what};
        for (u32 i = 0U; i < 2U; i++, y += 26) {
            int size = am_width(&am_list_face, line[i]);
            if (size > 264) size = 264;
            if (size) am_fitted(&am_list_face, 576 - size / 2, y, line[i], i ? AM_FAINT : AM_TEXT, size, 1);
        }
    }
    if (view_takes_pictures()) am_counter();
}

/* ---- the other pages ---- */

static void am_sheet_head(u32 item, const char *head) {
    char title[96];
    const char *name = item_name(item);
    am_round(8, 44, AW - 16, 41, 10, AM_DARK, AM_DARK, 256U);
    am_icon_small(22, 53, am_item_icon(item), AM_AMBER);
    if (name)
        am_fitted(&am_list_face, 54, 49, am_item_name(item, name, title, sizeof(title)), AM_TEXT,
                  head[0] ? 500 : 660, 0);
    if (head[0])
        am_letters(&am_list_face, AW - 24 - am_width(&am_list_face, head), 49, head, AM_AMBER, 0, AW);
}

static void am_add(void) {
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    am_sheet_head(add_item, "Add to");
    for (u32 i = first; i < count && i < first + 8U; i++) {
        char label[96];
        u32 item = item_on_row(i), tone = i == selection ? AM_DARK : AM_TEXT;
        const char *name = item_name(item);
        int y = 89 + (int)(i - first) * AM_ROW_STEP;
        if (i == selection) am_round(-10, y, AW + 10, AM_ROW_H, 10, AM_AMBER, AM_AMBER, 256U);
        am_round(14, y + 10, 20, 20, 5, tone, tone, 256U);
        if (!add_row_is_member(i)) am_fill(17, y + 13, 14, 14, i == selection ? AM_AMBER : AM_DARK, 256U);
        if (name)
            am_fitted(&am_list_face, 46, y + 5, am_item_name(item, name, label, sizeof(label)), tone,
                      660, i != selection);
    }
}

static void am_choices(void) {
    am_sheet_head(choices.item, "");
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = am_title(row ? choices_power_text() : choices_core_text(), words,
                                     sizeof(words));
        int y = 124 + (int)row * 86, fixed = !row && !choices.emulators;
        u32 tone = row == selection ? AM_DARK : fixed ? AM_FAINT : AM_TEXT;
        am_letters(&am_list_face, 46, y - 32,
                   am_title(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                   AM_FAINT, 0, AW);
        if (row == selection) am_round(-10, y, AW + 10, AM_ROW_H, 10, AM_AMBER, AM_AMBER, 256U);
        am_fitted(&am_list_face, 46, y + 5, value, tone, 620, row != selection);
        if (!fixed) {
            am_letters(&am_list_face, 22, y + 5, "<", tone, 0, AW);
            am_letters(&am_list_face, 690, y + 5, ">", tone, 0, AW);
        }
    }
    const char *note = choices_note();
    char words[96];
    if (note) am_message(am_case(note, words, sizeof(words), 1), 0);
}

static void am_search(void) {
    char text[SEARCH_MAX + 8U], hint[48];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    am_round(8, 44, 704, 42, 10, AM_DARK, AM_DARK, 256U);
    am_icon_small(20, 54, AI_SEARCH, AM_AMBER);
    if (length) {
        am_letters(&am_list_face, 52, 50, text, AM_TEXT, 0, 600);
        am_fill(54 + am_width(&am_list_face, text), 53, 2, 24, AM_AMBER, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        am_letters(&am_list_face, 696 - am_width(&am_list_face, text), 50, text, AM_FAINT, 0, AW);
    } else {
        am_letters(&am_list_face, 52, 50,
                   am_title(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)), AM_FAINT, 0, AW);
    }
    if (length && !search_count)
        am_letters(&am_list_face, 46, 95,
                   am_title(menu_word[WORD_NO_MATCH], hint, sizeof(hint)), AM_FAINT, 0, AW);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        u32 row = first + i, item = item_on_row(row);
        u32 tone = row == selection ? AM_DARK : AM_TEXT;
        const char *name = item_name(item);
        int y = 91 + (int)i * 36;
        if (row == selection) am_round(-10, y, AW + 10, 35, 10, AM_AMBER, AM_AMBER, 256U);
        am_icon_small(14, y + 7, AI_GAME, tone);
        if (name)
            am_fitted(&am_list_face, 46, y + 2, am_item_name(item, name, title, sizeof(title)), tone,
                      660, row != selection);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 274 + (int)search_key_row(key) * 40;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : am_title(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                       word, sizeof(word));
        am_round(x + 3, y, width - 6, 36, 8, lit ? AM_AMBER : 0x282525U,
                 lit ? AM_AMBER : 0x282525U, 256U);
        am_letters(&am_list_face, x + (width - am_width(&am_list_face, label)) / 2, y + 3, label,
                   lit ? AM_DARK : AM_TEXT, 0, AW);
    }
}

/* ---- the frame ---- */

/* The bits of am_unkept for rows top to bottom. */
static u32 am_keep_bits(int top, int bottom) {
    u32 first = (u32)top / AM_KEEP_ROWS, end = (u32)(bottom + AM_KEEP_ROWS - 1) / AM_KEEP_ROWS;
    return ((1U << end) - 1U) & ~((1U << first) - 1U);
}

/* What lies over the ground, into am_back's rows am_top to am_bottom. */
static void am_paint(void) {
    volatile u8 *display = fb;
    fb = (volatile u8 *)am_back; /* the menu's own letters, for other languages */
    am_header();
    if (view == VIEW_SEARCH) am_search();
    else if (view == VIEW_CHOICES) am_choices();
    else if (view == VIEW_ADD) am_add();
    else if (am_at_home()) am_home();
    else am_list();
    am_footer();
    fb = display;
}

static void am_compose(int top, int bottom) {
    if (top < 0) top = 0;
    if (bottom > AH) bottom = AH;
    am_top = top, am_bottom = bottom;
    am_unkept |= am_keep_bits(top, bottom);
    if (am_at_home()) am_wallpaper();
    else am_plain();
    am_paint();
    {
        const u64 *from = (const u64 *)(am_back + (u32)top * AW);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
        BIRD_PROFILE_RECTANGLE(0, top, AW, bottom - top);
        for (u32 n = (u32)(bottom - top) * AW / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
    am_top = 0, am_bottom = AH;
}

/* One stretch of rows of am_back anew as what lies over the disk: painted on
 * black for the colour it adds and on white for how much shows through. */
static void am_keep(void) {
    static u32 on_black[AM_KEEP_ROWS * AW];
    u32 band = 0U;
    while (!(am_unkept >> band & 1U)) band++;
    am_top = (int)band * AM_KEEP_ROWS, am_bottom = am_top + AM_KEEP_ROWS;
    u32 *rows = am_back + (u32)am_top * AW;
    am_fill(0, am_top, AW, AM_KEEP_ROWS, 0U, 256U);
    am_paint();
    for (u32 i = 0U; i < AM_KEEP_ROWS * AW; i++) on_black[i] = rows[i];
    am_fill(0, am_top, AW, AM_KEEP_ROWS, 0xffffffU, 256U);
    am_paint();
    for (u32 i = 0U; i < AM_KEEP_ROWS * AW; i++) {
        u32 shows = (rows[i] >> 8 & 255U) - (on_black[i] >> 8 & 255U);
        rows[i] = (shows > 255U ? 0U : shows) << 24 | (on_black[i] & 0xffffffU);
    }
    am_unkept &= ~(1U << band);
    am_top = 0, am_bottom = AH;
}

static void am_compose_tile(u32 i, u32 count) {
    int x, y;
    am_tile_place(i, count, &x, &y);
    am_compose(y - 6, y + am_grid(count).size + AM_SHADOW_OFF + AM_SHADOW_SOFT + 6);
}

static void am_compose_row(u32 row, u32 first) {
    int y = AM_ROW_Y + (int)(row - first) * AM_ROW_STEP;
    am_compose(y - 6, y + AM_ROW_STEP + 6);
}

/* What moves by itself now. */
static int am_turning(u64 now) {
    return AMBER_MOTION && am.valid && am.home && look_may_animate() && !menu_dim_level &&
           !saver && now < am.turn_until_ms;
}

/* After anything changed. Only the lit row moved on the same page: draw the two
 * rows and the hints. 0: not the handheld's framebuffer. */
static int look_frame(void) {
    u32 place, first, count, kind;
    u64 now = boot_ms();
    int home, partial;
    if (!look_screen()) return 0;
    am_read_clock();
    home = am_at_home();
    place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    kind = view;
    first = am_first_row();
    count = current_count();
    partial = am.valid && am.root_view == kind && am.place == place && am.first == first &&
              am.count == count && am.home == (u32)home && am.selection != selection && !home &&
              view != VIEW_SEARCH && view != VIEW_ADD && view != VIEW_CHOICES &&
              !view_takes_pictures() && am.selection >= first && am.selection < first + AM_ROWS;
    u32 old = am.selection;
    am.was_home = am.valid && am.home;
    if (am.valid && am.root_view == kind && am.place == place && am.selection != selection) {
        am.moved_ms = now;
        if (!home) {
            am.push_x = 0;
            am.push_y = selection > old ? 1 : -1;
        }
        if (view_takes_pictures() && count > AM_ROWS) am.counter_until_ms = now + 900U;
    } else if (!am.valid || am.root_view != kind || am.place != place) {
        am.moved_ms = now, am.push_x = am.push_y = 0, am.counter_until_ms = 0U;
    }
    am.root_view = kind, am.place = place, am.first = first, am.count = count;
    am.selection = selection, am.home = (u32)home, am.valid = 1;
    if (home && !am.turn_until_ms) am.turn_until_ms = now + AMBER_TURN_MS;
    if (home && am.valid && am.was_home && am.count == count && old != selection) {
        am_compose_tile(old, count);
        am_compose_tile(selection, count);
        am_compose(375, AH);
    } else if (partial) {
        am_compose_row(old, first);
        am_compose_row(selection, first);
        am_compose(AM_FOOT_Y - 48, AH);
    } else {
        am_compose(0, AH);
    }
    am.frame_ms = now + AMBER_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the wallpaper, or the plain ground. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd < 0) {
        am_wallpaper();
        for (u32 i = 0U; i < AW * AH; i += 2U)
            *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(am_back + i);
        framebuffer_barrier();
    }
    pending_render_invalid = 0U;
    return 1;
}

/* The tile reached from the lit one by a direction. */
static u32 am_tile_to(u32 code, u32 count) {
    struct am_grid g = am_grid(count);
    if (code == BTN_DPAD_LEFT) return selection ? selection - 1U : count - 1U;
    if (code == BTN_DPAD_RIGHT) return selection + 1U < count ? selection + 1U : 0U;
    u32 rows = (count + (u32)g.columns - 1U) / (u32)g.columns;
    u32 row = selection / (u32)g.columns, best = selection;
    int x, y, from, near = AW;
    if (rows < 2U) return selection;
    row = code == BTN_DPAD_DOWN ? (row + 1U) % rows : (row + rows - 1U) % rows;
    am_tile_place(selection, count, &from, &y);
    for (u32 i = row * (u32)g.columns; i < count && i < (row + 1U) * (u32)g.columns; i++) {
        am_tile_place(i, count, &x, &y);
        int apart = x > from ? x - from : from - x;
        if (apart < near) near = apart, best = i;
    }
    return best;
}

/* On Home the four directions walk the grid, and Select changes between the
 * grid and a list. With the four shoulders it is the menu's lock instead. */
static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (code == BTN_SELECT && view == VIEW_MENU && !menu_page && !code_state) {
        u64 held[12] = {0};
        if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 &&
            held[H700_BTN_TL / 64] & 15UL << (H700_BTN_TL % 64))
            return 0;
        look_choose_view(look_view ^ 1U);
        am.valid = 0;
        *redraw = 1;
        return 1;
    }
    if (!am_at_home() || code_state) return 0;
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT && code != BTN_DPAD_UP &&
        code != BTN_DPAD_DOWN)
        return 0;
    u32 count = menu_row_count, to = count ? am_tile_to(code, count) : 0U;
    if (!count || to == selection) return 1;
    am.push_x = code == BTN_DPAD_LEFT ? -1 : code == BTN_DPAD_RIGHT ? 1 : 0;
    am.push_y = code == BTN_DPAD_UP ? -1 : code == BTN_DPAD_DOWN ? 1 : 0;
    move_selection(1, (to + count - selection) % count);
    chime('1'); /* the look's sideways sound */
    return 1;
}

static void look_input(void) {
    u64 now = boot_ms();
    am.turn_until_ms = now + AMBER_TURN_MS;
    if (am.valid && !am.frame_ms) am.frame_ms = now + AMBER_FRAME_MS;
}

/* When the next thing is due by itself, 0: never. */
static u64 am_due(u64 now) {
    if (!am.valid || menu_dim_level || saver) return 0U;
    if (am_turning(now) || (AMBER_MOTION && now < am.moved_ms + 260U)) return am.frame_ms;
    if (!am.home && AMBER_MOTION && am_walk_over > 0 && view != VIEW_SEARCH && view != VIEW_ADD &&
        view != VIEW_CHOICES) {
        u64 start = am.moved_ms + 2000U;
        return now < start ? start : am.frame_ms ? am.frame_ms : now;
    }
    if (am.counter_until_ms && now < am.counter_until_ms + 100U) return am.counter_until_ms;
    return 0U;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = am_due(now), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (due) {
        wait = due > now ? due - now : 0U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    if (AMBER_MINUTE_CLOCK && am.valid && !menu_dim_level && !saver) {
        wait = (u64)(60 - am_seconds() % 60) * 1000U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    return timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) {
        am.turn_until_ms = now + AMBER_TURN_MS;
        am.frame_ms = now;
    }
    if (!am.valid || menu_dim_level || saver) return;
    am_read_clock();
    if (am.counter_until_ms && now >= am.counter_until_ms) {
        am.counter_until_ms = 0U;
        am_compose(0, AH);
    }
    if (!am.frame_ms && am_due(now) == now) am.frame_ms = now;
    if (am.frame_ms && now >= am.frame_ms) {
        if (am_turning(now)) {
            if (am.moved_ms && now < am.moved_ms + 260U) { /* the push goes first */
                am_compose_tile(selection, menu_row_count);
                am.frame_ms = now + 33U;
            } else if (am_unkept) {
                am_keep();
                am.frame_ms = now; /* the next stretch at once */
            } else {
                am_phase = (am_phase + 1U) & (AM_TEX_A - 1U);
                am_spin();
                am.frame_ms = now + AMBER_FRAME_MS;
            }
        } else if (AMBER_MOTION && now < am.moved_ms + 260U) {
            if (am.home) am_compose_tile(selection, menu_row_count);
            else if (view != VIEW_SEARCH && view != VIEW_ADD && view != VIEW_CHOICES &&
                     selection >= am.first && selection < am.first + AM_ROWS)
                am_compose_row(selection, am.first);
            am.frame_ms = now + 33U;
        } else if (!am.home && am_walk_over > 0 && now >= am.moved_ms + 2000U &&
                   selection >= am.first && selection < am.first + AM_ROWS) {
            static int shown;
            int at = am_walk(now);
            if (at != shown) am_compose_row(selection, am.first), shown = at;
            am.frame_ms = now + 33U;
        } else {
            am.frame_ms = !am.home && am_walk_over > 0 && now < am.moved_ms + 2000U
                              ? am.moved_ms + 2000U : 0U;
        }
    }
    u32 local = (u32)(am_seconds() / 60 % 60);
    static u32 seen = 99U;
    if (AMBER_MINUTE_CLOCK && local != seen) {
        if (seen != 99U) am_compose(0, 44);
        seen = local;
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void am_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        am_fill(x0 + in, y, x1 - x0 - 2 * in, 1, tone, 256U);
    }
}

/* Their theme's black and amber: a band for the title and a bar on the chosen line. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 0;
    am_top = 0, am_bottom = AH;
    am_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, AM_AMBER);
    am_slab(x0, top, x1, bottom, r, AM_DARK);
    am_fill(x0 + 16, top + 54, x1 - x0 - 32, 2, AM_AMBER, 256U);
    (void)(am_fitted(&am_head_face, x0 + 26, (top + 30) - AM_HEAD_LINE / 2, v->title, AM_AMBER, 220, 0), (x0 + 26) + am_width(&am_head_face, v->title));
    if (v->battery[0])
        (void)(am_fitted(&am_list_face, x1 - 26 - am_width(&am_list_face, v->battery), (top + 30) - AM_LIST_LINE / 2, v->battery, AM_FAINT, 90, 0), (x1 - 26 - am_width(&am_list_face, v->battery)) + am_width(&am_list_face, v->battery));
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? AM_DARK : AM_TEXT;
        if (lit) am_fill(x0 + 18, mid - 21, x1 - x0 - 36, 42, AM_AMBER, 256U);
        if (row == v->light) {
            (void)(am_fitted(&am_list_face, end - 10, (mid) - AM_LIST_LINE / 2, ">", tone, 20, 0), (end - 10) + am_width(&am_list_face, ">")), end -= 22;
            end -= am_width(&am_list_face, v->value);
            (void)(am_fitted(&am_list_face, end, (mid) - AM_LIST_LINE / 2, v->value, tone, 90, 0), (end) + am_width(&am_list_face, v->value));
            (void)(am_fitted(&am_list_face, end - 20, (mid) - AM_LIST_LINE / 2, "<", tone, 20, 0), (end - 20) + am_width(&am_list_face, "<")), end -= 34;
        }
        (void)(am_fitted(&am_list_face, x0 + 44, (mid) - AM_LIST_LINE / 2, v->label[row], tone, end - x0 - 44, 0), (x0 + 44) + am_width(&am_list_face, v->label[row]));
    }
    int x = x0 + 30, y = bottom - 24;
    x = (am_fitted(&am_list_face, x, (y) - AM_LIST_LINE / 2, "A ", AM_AMBER, 40, 0), (x) + am_width(&am_list_face, "A ")) + 8;
    x = (am_fitted(&am_list_face, x, (y) - AM_LIST_LINE / 2, v->open, AM_FAINT, 130, 0), (x) + am_width(&am_list_face, v->open)) + 24;
    x = (am_fitted(&am_list_face, x, (y) - AM_LIST_LINE / 2, "B ", AM_AMBER, 40, 0), (x) + am_width(&am_list_face, "B ")) + 8;
    (void)(am_fitted(&am_list_face, x, (y) - AM_LIST_LINE / 2, v->back, AM_FAINT, 130, 0), (x) + am_width(&am_list_face, v->back));
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(am_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(am_back);
    am_letters(&am_head_face, 360 - am_width(&am_head_face, goodbye_title()) / 2, 400, goodbye_title(), 0xffffffU, 0, AW);
    goodbye_give(am_back);
}
#endif
