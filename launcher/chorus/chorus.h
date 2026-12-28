/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dawn Chorus: a look for the menu (launcher/bird-look.h, apps/chorus/README.md). A radio dial of
 * our own: the roots are stations on a lit glass, each named after a bird, and
 * a needle with a brass weight is tuned from one to the next. The rows inside
 * a station turn on a second dial, a drum.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what left,
 * right and B mean. Part of bird-launcher.c, which includes it after
 * bird-menu-extras.h. Every frame is composed out of sight and copied.
 *
 * Nothing moves unless a button was pressed: a movement ends within half a
 * second and the menu sleeps again.
 *
 * -DCHORUS_MOTION=0            no movement, the needle and drum jump
 * -DLOOK_ANIMATE_AFTER_APPS    jump until applications are ready, then move
 * Both exist to be measured against the plain build. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h"

#ifndef CHORUS_MOTION
#define CHORUS_MOTION 1
#endif

#define CW 720
#define CH 480
/* The station dial. */
#define CD_X 20
#define CD_Y 38
#define CD_W 680
#define CD_H 162
#define CD_END (CD_Y + CD_H + 4) /* rows a moving needle changes: CD_Y to here */
#define CD_LEFT 60               /* the first station */
#define CD_RIGHT 660             /* the last one */
/* The drum. */
#define CR_Y 210
#define CR_END 446
#define CR_MID 332               /* the lit row */
#define CR_RADIUS 108
#define CR_STEP 74               /* between rows, in 1/1024 of a turn */
#define CR_TEXT 56
#define CFRAME_MS 16U
#define CDRUM_MS 140U
#define CHOLD_MS 340U            /* a held Up or Down starts to spin */
#define CSPIN_MS 85U

static u32 chorus_back[CW * CH] __attribute__((aligned(4096)));
static u32 chorus_art[CW * CH] __attribute__((aligned(4096))); /* what never changes */
static int ch_top, ch_end = CH;
static int chorus_ready_art, chorus_shown;
static u64 chorus_next_ms, chorus_hold_ms;
static int chorus_hold;      /* a press to watch: 1 maybe held, 2 spinning */

/* The needle and its weight, in 1/256 of a pixel, and the drum in 1/256 of a row. */
static struct {
    int x, v, weight, weight_v, goal;
    int live;
} ch_needle;
static struct {
    u32 root, level, view, place;
    int from, to;
    u64 started;
} ch_drum = {.root = 99999U};

static u16 chorus_memory[MENU_NODES_ALL]; /* the row last lit at a station */

static struct {
    char zone[64];
    u8 known, twelve;
} chorus_clock;

__attribute__((noinline, minsize)) static u32 letter_on_row(u32 row);
static void move_selection(int direction, u32 steps);

/* ---- pixels ---- */

static inline u32 ch_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void ch_blend(int x, int y, int width, int height, u32 tone, u32 share) {
    for (int row = y; row < y + height; row++) {
        if (row < ch_top || row >= ch_end || row < 0 || row >= CH) continue;
        for (int column = x < 0 ? 0 : x; column < x + width && column < CW; column++)
            chorus_back[row * CW + column] = ch_mix(chorus_back[row * CW + column], tone, share);
    }
}

/* A mask drawn in one colour, to any size. */
static void ch_mask(int x, int y, const u8 *mask, int mask_w, int mask_h,
                    int w, int h, u32 tone, u32 alpha) {
    u32 step_x, step_y;
    if (w <= 0 || h <= 0 || !alpha) return;
    step_x = ((u32)mask_w << 16) / (u32)w;
    step_y = ((u32)mask_h << 16) / (u32)h;
    for (int row = 0; row < h; row++) {
        int at = y + row;
        u32 v, fy;
        const u8 *upper, *lower;
        u32 *out;
        if (at < ch_top || at >= ch_end || at < 0 || at >= CH) continue;
        v = (u32)row * step_y;
        fy = v >> 8 & 255U;
        upper = mask + (v >> 16) * (u32)mask_w;
        lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        out = chorus_back + (u32)at * CW;
        for (int column = 0; column < w; column++) {
            u32 u, fx, x0, x1, a;
            if (x + column < 0 || x + column >= CW) continue;
            u = (u32)column * step_x;
            fx = u >> 8 & 255U;
            x0 = u >> 16;
            x1 = x0 + 1U < (u32)mask_w ? x0 + 1U : x0;
            a = ((upper[x0] * (256U - fx) + upper[x1] * fx) * (256U - fy) +
                 (lower[x0] * (256U - fx) + lower[x1] * fx) * fy) >> 16;
            if (a) out[x + column] = ch_mix(out[x + column], tone, a * alpha >> 8);
        }
    }
}

/* A disc with a soft edge. */
static void ch_disc(int cx, int cy, int radius, u32 tone, u32 alpha) {
    int outer = radius * radius + radius, inner = radius * radius - radius;
    for (int y = cy - radius - 1; y <= cy + radius + 1; y++) {
        if (y < ch_top || y >= ch_end || y < 0 || y >= CH) continue;
        for (int x = cx - radius - 1; x <= cx + radius + 1; x++) {
            int d = (x - cx) * (x - cx) + (y - cy) * (y - cy);
            u32 a;
            if (d >= outer || x < 0 || x >= CW) continue;
            a = d <= inner ? alpha : alpha * (u32)(outer - d) / (u32)(outer - inner);
            chorus_back[y * CW + x] = ch_mix(chorus_back[y * CW + x], tone, a);
        }
    }
}

/* ---- letters ---- */

struct ch_font {
    const struct ch_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct ch_font ch_big = {ch_big_glyphs, ch_big_bits, CH_BIG_ASCENT, 3};
static const struct ch_font ch_mid = {ch_mid_glyphs, ch_mid_bits, CH_MID_ASCENT, 2};
static const struct ch_font ch_station = {ch_station_glyphs, ch_station_bits, CH_STATION_ASCENT, 2};
static const struct ch_font ch_small = {ch_small_glyphs, ch_small_bits, CH_SMALL_ASCENT, 2};
static const struct ch_font ch_tiny = {ch_tiny_glyphs, ch_tiny_bits, CH_TINY_ASCENT, 1};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int ch_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct ch_glyph *ch_next_glyph(const struct ch_font *font, const char **text) {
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

static int ch_width(const struct ch_font *font, const char *text) {
    int width = 0;
    if (ch_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += ch_next_glyph(font, &text)->advance;
    return width;
}

/* From x, the middle of the letters at y, squeezed to tall/256 as a row turned
 * away on the drum is. Cuts with three dots what would pass limit. */
static int ch_text(const struct ch_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit, int tall) {
    int middle = font->ascent * 62 / 100;
    int end = x + limit, pen = x, cut;
    if (!alpha) return x;
    if (ch_coded(text)) {
        u32 under = y >= 0 && y < CH && x >= 0 && x < CW ? chorus_back[y * CW + x] : 0U;
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - 4 * font->old_scale < ch_top || y + 4 * font->old_scale >= ch_end) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale,
                          ch_mix(under, tone, alpha), fits);
        return x + ch_width(font, text);
    }
    text = look_said(text);
    cut = ch_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct ch_glyph *g = ch_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        ch_mask(pen + g->left, y + (g->top - middle) * tall / 256, font->bits + g->at,
                g->width, g->height, g->width, (g->height * tall + 255) >> 8, tone, alpha);
        pen += g->advance;
    }
    if (cut) pen = ch_text(font, pen, y, "...", tone, alpha, limit, tall);
    return pen;
}

static void ch_centred(const struct ch_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = ch_width(font, text);
    if (width > limit) width = limit;
    (void)ch_text(font, x - width / 2, y, text, tone, alpha, width, 256);
}

/* The menu's words are capitals. The dial prints them so; rows are written as a
 * title is. */
static const char *ch_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (ch_coded(label)) return label;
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
static const char *ch_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (ch_coded(name)) return name;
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

static const char *ch_item_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return ch_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        return look_system_name(name, out, size);
    }
    return ch_name(name, out, size);
}

/* ---- the time ---- */

struct ch_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct ch_date ch_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct ch_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long ch_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long ch_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = ch_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? ch_days((long)year + 1, 1, 1) : ch_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long ch_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = chorus_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = ch_date_of(local).year;
    start = ch_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = ch_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void chorus_read_clock(void) {
    char text[1024];
    long count;
    if (chorus_clock.known || !look_may_animate()) return;
    chorus_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(chorus_clock.zone) && line[5 + n] > ' ') {
                chorus_clock.zone[n] = line[5 + n];
                n++;
            }
            chorus_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) chorus_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* ---- what never changes: the set, the glass, the drum's window ---- */

static int ch_sin(u32 angle) { return ch_sine[angle & 1023U]; }

/* How far inside a rounded box a point is: negative is outside. */
static int ch_inside(int x, int y, int left, int top, int width, int height, int radius) {
    int dx = x < left + radius ? left + radius - x : x - (left + width - 1 - radius);
    int dy = y < top + radius ? top + radius - y : y - (top + height - 1 - radius);
    if (x < left || y < top || x >= left + width || y >= top + height) return -1;
    if (dx <= 0 || dy <= 0) return 1;
    return dx * dx + dy * dy <= radius * radius ? 1 : -1;
}

/* A rounded rectangle has one contiguous run per row. The original test
 * still decides both endpoints, so the painted coverage is unchanged. */
struct ch_span { int first, end; };
static struct ch_span ch_row_span(int y, int left, int top, int width, int height, int radius) {
    if (y < top || y >= top + height) return (struct ch_span){0, 0};
    int first = left, end = left + width;
    while (first < end && ch_inside(first, y, left, top, width, height, radius) < 0) first++;
    while (end > first && ch_inside(end - 1, y, left, top, width, height, radius) < 0) end--;
    return (struct ch_span){first, end};
}

static inline int ch_in_span(struct ch_span span, int x) {
    return x >= span.first && x < span.end;
}

static void chorus_paint(void) {
    for (int y = 0; y < CH; y++) {
        struct ch_span brass = ch_row_span(y, CD_X - 4, CD_Y - 4, CD_W + 8, CD_H + 8, 20);
        struct ch_span glass = ch_row_span(y, CD_X, CD_Y, CD_W, CD_H, 16);
        struct ch_span drum_rim = ch_row_span(y, CD_X - 2, CR_Y - 2, CD_W + 4, CR_END - CR_Y + 4, 16);
        struct ch_span drum = ch_row_span(y, CD_X, CR_Y, CD_W, CR_END - CR_Y, 14);
        u32 base = ch_mix(0x2e1a0eU, 0x150a05U, (u32)y * 256U / CH);
        u32 rim_colour = brass.first < brass.end
            ? ch_mix(0xf0d492U, 0x6e5224U, (u32)(y - CD_Y + 4) * 256U / (CD_H + 8)) : 0U;
        int dy = (y - (CD_Y + 60)) * 256 / CD_H;
        int off = y - CR_MID;
        u32 away = (u32)(off * off) * 256U / (122U * 122U);
        u32 drum_colour = ch_mix(0x3b2a1aU, 0x0b0705U, away > 256U ? 256U : away);
        u32 *out = chorus_art + y * CW;
        /* The two inset rectangles are vertically disjoint. On each row
         * their inner span is nested inside its rim. Render only visible
         * runs, rather than selecting an opaque layer for every pixel. */
        int dial = brass.first < brass.end;
        struct ch_span outer = dial ? brass : drum_rim;
        struct ch_span inner = dial ? glass : drum;
        int left = outer.first, right = outer.end;
        if (left >= right) left = right = 0;
        for (int k = 0; k < 2; k++) {
            int from = k ? right : 0, till = k ? CW : left;
            for (int x = from; x < till; x++) {
                int bend = ch_sin((u32)x * 2U + (u32)y) >> 10;
                int grain = ch_sin((u32)(y + bend) * 61U + (u32)x / 3U) +
                            ch_sin((u32)(y * 3 + bend) * 47U - (u32)x / 5U);
                out[x] = grain > 0 ? ch_mix(base, 0x6a3d1eU, (u32)grain >> 9)
                                   : ch_mix(base, 0x000000U, (u32)-grain >> 9);
            }
        }
        if (left >= right) continue;
        int a = inner.first, b = inner.end;
        if (a >= b) a = b = left;
        u32 rim = dial ? rim_colour : 0x8a6a34U;
        for (int x = left; x < a; x++) out[x] = rim;
        for (int x = b; x < right; x++) out[x] = rim;
        if (!dial) {
            for (int x = a; x < b; x++) out[x] = drum_colour;
        } else {
            for (int x = a; x < b; x++) {
                int dx = (x - CW / 2) * 256 / (CD_W / 2);
                int far = (dx * dx + dy * dy) >> 8;
                u32 share = far > 256 ? 256U : (u32)far;
                u32 pixel = ch_mix(0xffdc8cU, 0xc27a2eU, share);
                if (y < CD_Y + 7) pixel = ch_mix(pixel, 0x3a1c08U, (u32)(CD_Y + 7 - y) * 26U);
                int slant = x + y * 2 - 300;
                if (slant > 0 && slant < 90) pixel = ch_mix(pixel, 0xffffffU, 20U);
                if (slant > 104 && slant < 116) pixel = ch_mix(pixel, 0xffffffU, 16U);
                out[x] = pixel;
            }
        }
    }
    chorus_ready_art = 1;
}

/* ---- the stations ---- */

static u32 chorus_stations(u8 *row, u32 *muted) {
    return menu_page_rows(MENU_NODE_HOME, row, muted);
}

static int ch_station_x(u32 index, u32 count) {
    if (count < 2U) return CW / 2;
    return CD_LEFT + (int)(index * (CD_RIGHT - CD_LEFT) / (count - 1U));
}

/* Each station is called after a bird. */
static const char *ch_bird_of(u32 node) {
    static const struct { const char key[18]; const char name[12]; } table[] = {
        {"menu-play", "kestrel"}, {"menu-listen", "nightingale"}, {"menu-read", "owl"},
        {"menu-watch", "heron"}, {"menu-create", "weaver"}, {"menu-tools", "woodpecker"},
        {"menu-recent", "swallow"}, {"menu-manage", "rook"}, {"menu-quit", "nightjar"},
        {"menu-favorites", "goldfinch"}, {"menu-collections", "magpie"},
    };
    const char *key = menu_node[node].key;
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].key)) return table[i].name;
    return "wren";
}

/* Where the screen is: the station, and how many folders down. */
static void chorus_where(u32 *root, u32 *level) {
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

static __attribute__((noinline, minsize)) void open_place(u32 item);

/* A station is always tuned in: Home only stands for one that has nothing. */
static void chorus_settle(void) {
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
        selection = chorus_memory[root] < current_count() ? chorus_memory[root] : 0U;
}

/* Left and right at the top: the next station. */
static void chorus_tune(int direction) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U, keep;
    chorus_where(&root, &level);
    count = chorus_stations(row, &muted);
    while (at < count && row[at] != root) at++;
    if (direction < 0 ? !at : at + 1U >= count) return;
    at += (u32)direction;
    keep = view == VIEW_MENU && !menu_page ? 0U : selection;
    chorus_memory[root] = (u16)keep;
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
    chorus_where(&root, &level);
    top = !level;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
        if (top) {
            chorus_tune(code == BTN_DPAD_LEFT ? -1 : 1);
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

#define CINK 0x2a1204U    /* printed on the glass */
#define CRED 0xb5231aU    /* the needle, and the station it stands on */
#define CCREAM 0xf7e8c8U  /* letters on the drum */
#define CAMBER 0xffb84aU

static void chorus_dial(u32 root, int needle, int weight, int moving) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = chorus_stations(row, &muted);
    int gap = count > 1U ? (CD_RIGHT - CD_LEFT) / (int)(count - 1U) : 120;
    static const u16 marks[] = {88, 92, 96, 100, 104, 108};
    /* The scale. */
    for (u32 i = 0U; i < 6U; i++) {
        char text[4];
        u32 length = append_number(text, 0U, marks[i]);
        text[length] = 0;
        ch_centred(&ch_tiny, CD_LEFT + (int)i * (CD_RIGHT - CD_LEFT) / 5, CD_Y + 18, text,
                   CINK, 150U, 60);
    }
    ch_blend(CD_LEFT - 20, CD_Y + 82, CD_RIGHT - CD_LEFT + 40, 1, CINK, 190U);
    for (int x = CD_LEFT - 20; x <= CD_RIGHT + 20; x += 8) {
        int tall = (x - CD_LEFT + 20) % 40 ? 4 : 8;
        ch_blend(x, CD_Y + 83, 1, tall, CINK, 170U);
    }
    /* The needle: a shadow, the wire from its pivot to the weight, and a bird
     * that rides it. */
    {
        int top = CD_Y + 2, end = CD_Y + 146;
        for (int y = top; y < end; y++) {
            int x = needle + (weight - needle) * (y - top) / (end - top);
            ch_blend(x + 3, y, 3, 1, 0x3a1602U, 56U);
            ch_blend(x - 1, y, 1, 1, CRED, 120U);
            ch_blend(x, y, 2, 1, CRED, 256U);
            ch_blend(x + 2, y, 1, 1, CRED, 90U);
        }
        ch_disc(needle + 1, top + 2, 5, 0x6e5224U, 256U);
        ch_disc(needle, top + 1, 4, 0xf0d492U, 256U);
        ch_disc(weight + 3, end + 2, 10, 0x3a1602U, 80U);
        ch_disc(weight, end, 10, 0x7a5a26U, 256U);
        ch_disc(weight - 1, end - 1, 8, 0xc9a35aU, 256U);
        ch_disc(weight - 3, end - 4, 3, 0xfff0c4U, 220U);
        /* It perches on the wire, and flaps while the needle travels. */
        int at = CD_Y + 106;
        int x = needle + (weight - needle) * (at - top) / (end - top);
        ch_blend(x - 9, at + 25, 24, 2, CINK, 220U);
        ch_mask(x - CH_BIRD_W / 2 + 1, at - 4, ch_birds + (moving ? CH_BIRD_W * CH_BIRD_H : 0),
                CH_BIRD_W, CH_BIRD_H, CH_BIRD_W, CH_BIRD_H, CINK, 256U);
    }
    /* The stations. */
    for (u32 i = 0U; i < count; i++) {
        int x = ch_station_x(i, count);
        int lit = row[i] == root;
        u32 alpha = muted >> i & 1U ? 90U : lit ? 256U : 215U;
        const char *name = menu_node[row[i]].label;
        const struct ch_font *font = ch_width(&ch_station, name) > gap - 2 ? &ch_tiny : &ch_station;
        ch_centred(font, x, CD_Y + 46, name, lit ? CRED : CINK, alpha, gap + 6);
        ch_centred(&ch_tiny, x, CD_Y + 66, ch_bird_of(row[i]), lit ? CRED : CINK,
                   alpha * 3U / 4U, gap + 8);
        ch_disc(x, CD_Y + 82, lit ? 4 : 3, lit ? CRED : CINK, alpha);
    }
}

static const char *ch_row_value(u32 item, const char **name) {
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

/* Where a row rel/256 from the lit one stands on the drum. */
static int ch_drum_place(int rel, int *y, int *tall) {
    int angle = rel * CR_STEP / 256;
    if (angle > 186 || angle < -186) return 0;
    *y = CR_MID + (ch_sin((u32)angle) * CR_RADIUS >> 14);
    *tall = ch_sin((u32)(angle + 256)) >> 6;
    return 1;
}

/* A to Z beside a long list, with a mark where the list is. Every other letter
 * is printed; the one the list is on is always shown. */
static void chorus_letters(void) {
    u32 here = letter_on_row(selection);
    u32 at = here ? here - 'a' + 1U : 0U; /* 0: what starts with no letter */
    for (u32 i = 0U; i <= 26U; i++) {
        char text[2] = {(char)(i ? 'A' + i - 1U : '#'), 0};
        int y = CR_Y + 36 + (int)i * 7;
        int lit = i == at;
        if (!lit && i && i % 2U == 0U) continue;
        if (!lit && at && (i + 1U == at || at + 1U == i)) continue;
        if (!i) y -= 6;
        ch_centred(lit ? &ch_small : &ch_tiny, 678, y, text, lit ? CAMBER : CCREAM,
                   lit ? 256U : 110U, 16);
        if (lit) ch_blend(658, y - 1, 9, 2, CRED, 256U);
    }
}

/* What the lit row says about itself, if anything. */
static const char *chorus_note_of(char *out, u32 size) {
    const char *note = selected_note();
    u32 item = selected_game();
    if (note) return ch_case(note, out, size, 1);
    struct game_facts facts;
    if (look_facts(&facts)) {
        char head[64], tail[56], players[20];
        return join_facts(out, size, join_facts(head, sizeof(head), facts.year, "   ", facts.maker), "   ",
                          join_facts(tail, sizeof(tail), facts.genre, "   ",
                                     facts.players[0] ? ch_case(facts.players, players, sizeof(players), 1) : ""));
    }
    if (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES || view == VIEW_MENU ||
        item >= ITEM_MEDIA)
        return 0;
    return ch_item_title(ITEM_SYSTEM, catalog_system_name(catalog_entry_system(item)), out, size);
}

static void chorus_drum(int row_q8) {
    u32 count = current_count();
    int lit = (int)selection;
    int listing = view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES;
    int letters = listing && count > 12U;
    int right = letters ? 650 : 682;
    int picture = view_takes_pictures() && picture_width && picture_item == selected_game();
    if (picture) right -= (int)picture_width + 16;
    /* The hairline window the rows turn through. */
    ch_blend(CD_X + 2, CR_MID - 26, CD_W - 4, 52, CAMBER, 34U);
    ch_blend(CD_X + 2, CR_MID - 27, CD_W - 4, 1, CAMBER, 170U);
    ch_blend(CD_X + 2, CR_MID + 26, CD_W - 4, 1, CAMBER, 170U);
    ch_blend(CD_X + 2, CR_MID - 2, 20, 4, CRED, 256U);
    ch_blend(CD_X + 22, CR_MID - 1, 8, 2, CRED, 256U);
    if (!count) {
        if (view != VIEW_MENU)
            (void)ch_text(&ch_mid, CR_TEXT, CR_MID, menu_word[WORD_LOADING], CCREAM, 180U, 400, 256);
        return;
    }
    /* Along the foot of the drum, which the rows then stop short of. */
    char words[96];
    const char *note = chorus_note_of(words, sizeof(words));
    int end_was = ch_end;
    if (note) {
        (void)ch_text(&ch_small, CR_TEXT, CR_END - 14, note, CCREAM, 190U, right - CR_TEXT, 256);
        if (ch_end > CR_END - 25) ch_end = CR_END - 25;
    }
    for (int i = lit - 5; i < lit + 6; i++) {
        char title[96];
        const char *name, *value;
        const struct ch_font *font;
        u32 item, alpha, tone = CCREAM;
        int y, tall, end, limit, is_lit = i == lit;
        if (i < 0 || i >= (int)count) continue;
        if (!ch_drum_place(i * 256 - row_q8, &y, &tall)) continue;
        item = item_on_row((u32)i);
        name = item_name(item);
        if (!name) continue;
        value = ch_row_value(item, &name);
        name = ch_item_title(item, name, title, sizeof(title));
        alpha = is_lit ? 256U : (u32)tall * (u32)tall >> 9;
        if (view == VIEW_MENU && row_is_muted((u32)i)) alpha /= 3U;
        font = is_lit ? &ch_big : &ch_mid;
        limit = (value ? 470 : right) - CR_TEXT;
        /* A long name gets the small letters before it gets cut. */
        if (ch_width(font, name) > limit) font = is_lit ? &ch_mid : &ch_small;
        end = ch_text(font, CR_TEXT, y, name, tone, alpha, limit, tall);
        if (value) {
            char words[64];
            const char *shown = ch_case(value, words, sizeof(words), 0);
            int width = ch_width(&ch_mid, shown);
            int at = right - 18 - width;
            (void)ch_text(&ch_mid, at, y, shown, is_lit ? CAMBER : CCREAM, alpha, width + 4, tall);
            if (is_lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                (void)ch_text(&ch_mid, at - 20, y, "<", CAMBER, alpha, 20, tall);
                (void)ch_text(&ch_mid, at + width + 8, y, ">", CAMBER, alpha, 20, tall);
            }
        } else if (view != VIEW_FAVORITES && is_item_favorite(item) && end + 20 < right) {
            ch_disc(end + 14, y, 4, CAMBER, alpha);
        }
    }
    ch_end = end_was;
    if (letters) chorus_letters();
    if (picture) {
        int x = (letters ? 650 : 684) - (int)picture_width;
        int y = CR_MID - (int)picture_height / 2;
        if (y < CR_Y + 6) y = CR_Y + 6;
        if (y + (int)picture_height <= CR_END && (y >= ch_top || y + (int)picture_height <= ch_end)) {
            ch_blend(x - 4, y - 4, (int)picture_width + 8, (int)picture_height + 8, 0xc9a35aU, 256U);
            art_draw(chorus_back + (u32)y * CW + (u32)x, CW, picture_blocks, picture_width,
                     picture_height);
        }
    }
}

/* The drum's head: the way here, and how far along the list the lit row is. */
static void chorus_heading(u32 root, u32 level) {
    char text[32], title[48];
    u32 count = current_count(), length;
    int x = CR_TEXT;
    const char *name = root ? menu_node[root].label : "";
    x = ch_text(&ch_small, x, CR_Y + 16, name, CAMBER, 230U, 160, 256);
    if (level) {
        const char *inside = 0;
        u32 node = view == VIEW_MENU ? menu_page : view_node();
        if (view == VIEW_GAMES && active_system != ports_system(&catalog))
            inside = catalog_system_name(active_system);
        else if (view == VIEW_COLLECTION) inside = open_name;
        else if (node && node != root) inside = menu_node[node].label;
        if (inside) {
            x = ch_text(&ch_small, x + 8, CR_Y + 16, ">", CAMBER, 150U, 20, 256);
            (void)ch_text(&ch_small, x + 8, CR_Y + 16,
                          view == VIEW_GAMES ? look_system_name(inside, title, sizeof(title))
                                             : ch_case(inside, title, sizeof(title), 0),
                          CAMBER, 230U, 300, 256);
        }
    }
    if (count > 1U && selection < count) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = ' ';
        text[length++] = '/';
        text[length++] = ' ';
        length = append_number(text, length, count);
        text[length] = 0;
        int right = (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) && count > 12U ? 650 : 682;
        (void)ch_text(&ch_small, right - ch_width(&ch_small, text), CR_Y + 16, text, CCREAM, 170U,
                      160, 256);
    }
}

/* The name of the set, the date, the hour and the battery. */
BAR_PUT(chorus_mark_put, ch_blend(x, y, 1, 1, colour, share))

static void chorus_status(void) {
    char text[24];
    struct timespec ts = {0, 0};
    struct ch_date now;
    u32 length = 0U, hour;
    int x = 696, y = 17;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&ts, 0, 0, 0, 0);
    now = ch_date_of((long)ts.sec + ch_offset((long)ts.sec));
    hour = now.hour;
    (void)ch_text(&ch_small, 24, y, "DAWN CHORUS", 0xe8c67eU, 230U, 200, 256);
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? 0x8ee08eU : CCREAM;
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        if (bar_battery_percent()) {
            x -= ch_width(&ch_small, text);
            (void)ch_text(&ch_small, x, y, text, CCREAM, 220U, 60, 256);
            x -= 8;
        }
        if (bar_battery_icon()) {
            x -= 28;
            ch_blend(x, y - 6, 26, 2, tone, 256U), ch_blend(x, y + 5, 26, 2, tone, 256U);
            ch_blend(x, y - 6, 2, 13, tone, 256U), ch_blend(x + 24, y - 6, 2, 13, tone, 256U);
            ch_blend(x + 26, y - 2, 3, 6, tone, 256U);
            ch_blend(x + 4, y - 2, battery_percent * 18 / 100, 5, tone, 256U);
            x -= 8;
        }
    }
    x = draw_bar_smooth(chorus_mark_put, x, y - 9, CCREAM, BAR_REGULAR) - 14;
    if (!bar_clock()) return;
    length = append_number(text, 0U, now.month);
    text[length++] = '/';
    length = append_number(text, length, now.day);
    text[length++] = ' ';
    text[length++] = ' ';
    if (chorus_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, length, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    if (chorus_clock.twelve) {
        text[length++] = ' ';
        text[length++] = now.hour < 12U ? 'A' : 'P';
        text[length++] = 'M';
    }
    text[length] = 0;
    x -= ch_width(&ch_small, text);
    (void)ch_text(&ch_small, x, y, text, CCREAM, 220U, 220, 256);
}

static void chorus_dot(int x, int y, int w, int h, u32 tone) { ch_blend(x, y, w, h, tone, 256U); }
static int chorus_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = ch_case(word, title, sizeof(title), 1);
    int width = ch_width(&ch_small, name);
    x -= width;
    (void)ch_text(&ch_small, x, 463, name, CCREAM, 180U, width + 4, 256);
    width = ch_width(&ch_small, button);
    x -= width + 6;
    (void)ch_text(&ch_small, x, 463, bird_key_mark(button), CAMBER, 256U, width + 4, 256);
    bird_key_over(button, x + width / 2, 463, 14, CAMBER, chorus_dot);
    return x - 16;
}

/* What the buttons do, bottom right, and what is queued, bottom left. */
static void chorus_footer(void) {
    const char *action = selected_action();
    int x = 700;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = chorus_hint(x, "B", menu_word[WORD_KEEP]);
        (void)chorus_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        u32 root, level;
        if (random_scope() != RANDOM_NONE) x = chorus_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = chorus_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = chorus_hint(x, "A", action);
        chorus_where(&root, &level);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            (void)chorus_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                               selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = ch_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                 ? WORD_REPLACE : WORD_QUEUED], title,
                                   sizeof(title), 0);
        int end = ch_text(&ch_small, 24, 463, head, CAMBER, 230U, 120, 256);
        (void)ch_text(&ch_small, end + 10, 463, pending_launch_name(&pending_launch), CCREAM, 220U,
                      200, 256);
    }
}

/* "Add to": the rows on the drum. */
static void chorus_add(void) {
    char title[96];
    u32 count = add_rows(), first = selection > 3U ? selection - 3U : 0U;
    const char *name = item_name(add_item);
    (void)ch_text(&ch_small, CR_TEXT, CR_Y + 16, "Add to", CAMBER, 230U, 200, 256);
    if (name)
        (void)ch_text(&ch_mid, CR_TEXT, CR_Y + 50,
                      ch_item_title(add_item, name, title, sizeof(title)), CCREAM, 256U, 280, 256);
    for (u32 i = first; i < count && i < first + 5U; i++) {
        char label[96];
        int y = CR_Y + 50 + (int)(i - first) * 40;
        const char *row = item_name(item_on_row(i));
        if (i == selection) ch_blend(360, y - 18, 320, 36, CAMBER, 56U);
        if (row)
            (void)ch_text(&ch_mid, 376, y, ch_item_title(item_on_row(i), row, label, sizeof(label)),
                          CCREAM, i == selection ? 256U : 160U, 280, 256);
        if (add_row_is_member(i)) ch_disc(668, y, 5, CAMBER, 256U);
    }
}

/* A game's or a system's emulator and power. */
static void chorus_choices(void) {
    char title[96];
    const char *name = item_name(choices.item);
    if (name)
        (void)ch_text(&ch_mid, CR_TEXT, CR_Y + 24,
                      ch_item_title(choices.item, name, title, sizeof(title)), CAMBER, 256U, 600,
                      256);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = ch_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = CR_Y + 78 + (int)row * 56;
        int fixed = !row && !choices.emulators;
        u32 alpha = fixed ? 90U : row == selection ? 256U : 160U;
        if (row == selection) ch_blend(CD_X + 2, y - 23, CD_W - 4, 46, CAMBER, 40U);
        (void)ch_text(&ch_small, CR_TEXT, y,
                      ch_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      CCREAM, 180U, 200, 256);
        (void)ch_text(&ch_mid, 300, y, value, CCREAM, alpha, 340, 256);
        if (!fixed) {
            (void)ch_text(&ch_mid, 272, y, "<", CAMBER, alpha, 20, 256);
            (void)ch_text(&ch_mid, 660, y, ">", CAMBER, alpha, 20, 256);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)ch_text(&ch_small, CR_TEXT, CR_END - 20, ch_case(note, words, sizeof(words), 1),
                      CCREAM, 190U, 600, 256);
    }
}

/* Search: what was typed, three finds and the keys. It takes both dials. */
static void chorus_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = ch_text(&ch_big, 44, CD_Y + 24, text, CINK, 256U, 520, 256);
        ch_blend(end + 3, CD_Y + 12, 2, 26, CRED, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)ch_text(&ch_small, 670 - ch_width(&ch_small, text), CD_Y + 24, text, CINK, 190U, 80,
                      256);
    } else {
        char hint[48];
        (void)ch_text(&ch_mid, 44, CD_Y + 24,
                      ch_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1), CINK, 170U, 400,
                      256);
    }
    ch_blend(36, CD_Y + 46, 648, 1, CINK, 160U);
    if (length && !search_count) {
        char words[48];
        (void)ch_text(&ch_mid, 44, CD_Y + 72,
                      ch_case(menu_word[WORD_NO_MATCH], words, sizeof(words), 1), CINK, 200U, 400,
                      256);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && i < 3U && first + i < search_count; i++) {
        char title[96];
        int y = CD_Y + 68 + (int)i * 33;
        u32 row = first + i, item = item_on_row(row);
        const char *name = item_name(item);
        if (row == selection) ch_blend(36, y - 16, 648, 32, CRED, 56U);
        if (name)
            (void)ch_text(&ch_mid, 44, y, ch_item_title(item, name, title, sizeof(title)), CINK,
                          256U, 620, 256);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 240 + (int)search_key_row(key) * 44;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : ch_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        if (lit) ch_blend(x + 3, y - 19, width - 6, 38, CAMBER, 100U);
        ch_centred(wide ? &ch_small : &ch_mid, x + width / 2, y, label, CCREAM, lit ? 256U : 190U,
                   width);
    }
}

/* ---- movement ---- */

/* A movement answers a press, so it starts at once, card or no card. The other
 * variant waits for applications, to be measured against this one. */
static int chorus_motion_allowed(void) {
#if !CHORUS_MOTION
    return 0;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return look_may_animate();
#else
    return 1;
#endif
}

/* One 1/60 s of the needle, and of the weight that lags behind it. */
static void chorus_swing(void) {
    int goal = ch_needle.goal;
    ch_needle.v = (ch_needle.v + (goal - ch_needle.x) * 50 / 256) * 148 / 256;
    ch_needle.x += ch_needle.v;
    ch_needle.weight_v =
        (ch_needle.weight_v + (ch_needle.x - ch_needle.weight) * 34 / 256) * 186 / 256;
    ch_needle.weight += ch_needle.weight_v;
    int far = goal - ch_needle.x, lag = goal - ch_needle.weight;
    if (far < 256 && far > -256 && lag < 384 && lag > -384 &&
        ch_needle.v < 192 && ch_needle.v > -192 &&
        ch_needle.weight_v < 192 && ch_needle.weight_v > -192) {
        ch_needle.x = ch_needle.weight = goal;
        ch_needle.v = ch_needle.weight_v = 0;
        ch_needle.live = 0;
    }
}

static int chorus_drum_at(u64 now) {
    u32 t = (u32)(now - ch_drum.started), left;
    if (t >= CDRUM_MS) return ch_drum.to;
    left = 256U - t * 256U / CDRUM_MS;
    return ch_drum.to + (ch_drum.from - ch_drum.to) * (int)(left * left >> 8) / 256;
}

static int chorus_drum_moving(u64 now) {
    return ch_drum.from != ch_drum.to && now - ch_drum.started < CDRUM_MS + CFRAME_MS;
}

/* Notes what changed since the last frame and starts moving towards it. */
static void chorus_follow(u64 now, u32 root, u32 level) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = chorus_stations(row, &muted), at = 0U;
    u32 place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    int to = (int)selection * 256, from = chorus_drum_at(now), goal;
    int fresh = ch_drum.root == 99999U, move = chorus_motion_allowed();
    while (at + 1U < count && row[at] != root) at++;
    goal = ch_station_x(at, count) * 256;
    if (fresh || !move) {
        ch_needle.x = ch_needle.weight = ch_needle.goal = goal;
        ch_needle.v = ch_needle.weight_v = ch_needle.live = 0;
    } else if (goal != ch_needle.goal) {
        ch_needle.goal = goal;
        ch_needle.live = 1;
        chorus_swing(); /* one step already, so the first frame shows the press */
    }
    if (fresh || !move) {
        ch_drum.from = ch_drum.to = to;
    } else if (root != ch_drum.root || level != ch_drum.level || view != ch_drum.view ||
               place != ch_drum.place) {
        /* Another list: its drum rolls into place from two rows away. */
        ch_drum.from = to - 512;
        ch_drum.to = to;
        ch_drum.started = now - CFRAME_MS;
    } else if (to != ch_drum.to) {
        /* A page, a letter or a wrap: come in from two rows away. */
        if (to - from > 512) from = to - 512;
        if (from - to > 512) from = to + 512;
        ch_drum.from = from;
        ch_drum.to = to;
        ch_drum.started = now - CFRAME_MS;
    }
    ch_drum.root = root, ch_drum.level = level, ch_drum.view = view, ch_drum.place = place;
}

/* Composes rows top to end-1 and puts them on the screen. */
static void chorus_compose(int top, int end) {
    u32 root, level, wait = 0U;
    u64 now = boot_ms();
    volatile u8 *display = fb;
    if (!chorus_ready_art) chorus_paint();
    chorus_where(&root, &level);
    chorus_follow(now, root, level);
    ch_top = top, ch_end = end;
    {
        const u64 *from = (const u64 *)(chorus_art + (u32)top * CW);
        u64 *to = (u64 *)(chorus_back + (u32)top * CW);
        for (u32 n = (u32)(end - top) * CW / 2U; n; n--) *to++ = *from++;
    }
    fb = (volatile u8 *)chorus_back;
    if (view == VIEW_SEARCH) {
        chorus_search();
    } else {
        if (top < CD_END)
            chorus_dial(root, ch_needle.x >> 8, ch_needle.weight >> 8, ch_needle.live);
        if (end > CR_Y) {
            if (view == VIEW_CHOICES) {
                chorus_choices();
            } else if (view == VIEW_ADD) {
                chorus_add();
            } else {
                chorus_heading(root, level);
                if (view != VIEW_MENU || menu_page) {
                    int saved_top = ch_top, saved_end = ch_end;
                    if (ch_top < CR_Y + 26) ch_top = CR_Y + 26;
                    if (ch_end > CR_END - 2) ch_end = CR_END - 2;
                    chorus_drum(chorus_drum_at(now));
                    ch_top = saved_top, ch_end = saved_end;
                }
            }
        }
    }
    if (top == 0) chorus_status();
    if (end == CH) chorus_footer();
    fb = display;
    ch_top = 0, ch_end = CH;
    (void)sys_ioctl(fb_fd, 0x40044620UL /* FBIO_WAIT_VSYNC */, &wait);
    {
        const u64 *from = (const u64 *)(chorus_back + (u32)top * CW);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
        BIRD_PROFILE_RECTANGLE(0, top, CW, end - top);
        for (u32 n = (u32)(end - top) * CW / 2U; n; n -= 4U, from += 4, to += 4) {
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
    chorus_settle();
    chorus_read_clock();
    chorus_compose(0, CH);
    chorus_shown = 1;
    chorus_next_ms = boot_ms() + CFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the set, dark of letters. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1; /* the complete interactive frame follows */
    if (!chorus_ready_art) chorus_paint();
    for (u32 i = 0U; i < CW * CH; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(chorus_art + i);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* A button went down or up: it may be one that is being held. */
static void look_input(void) {
    chorus_hold = 1;
    chorus_hold_ms = boot_ms() + CHOLD_MS;
}

/* -1 or 1 while Up or Down is held where holding spins the drum. */
static int chorus_held(void) {
    u8 keys[96];
    if (code_state || view == VIEW_SEARCH || view == VIEW_CHOICES || menu_dim_level || saver ||
        input_fd < 0)
        return 0;
    for (u32 i = 0U; i < sizeof(keys); i++) keys[i] = 0;
    if (sys_ioctl(input_fd, 0x80604518UL /* EVIOCGKEY(96) */, keys) < 0) return 0;
    if (keys[BTN_DPAD_UP / 8] >> (BTN_DPAD_UP % 8) & 1U) return -1;
    if (keys[BTN_DPAD_DOWN / 8] >> (BTN_DPAD_DOWN % 8) & 1U) return 1;
    return 0;
}

static int chorus_moving(u64 now) {
    return chorus_shown && !saver && !menu_dim_level && !code_state &&
           (ch_needle.live || chorus_drum_moving(now));
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due, wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (chorus_moving(now)) due = chorus_next_ms;
    else if (chorus_hold) due = chorus_hold_ms;
    else return timeout_ms;
    wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due, and one more row for a button that is held. */
static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) chorus_read_clock(); /* the next frame has the zone */
    if (chorus_hold && now >= chorus_hold_ms) {
        int direction = chorus_held();
        if (direction) {
            chorus_hold = 2;
            chorus_hold_ms = now + CSPIN_MS;
            move_selection(direction, 1U);
            return;
        }
        chorus_hold = 0;
    }
    if (!chorus_moving(now) || now < chorus_next_ms) return;
    chorus_next_ms = now + CFRAME_MS;
    {
        int needle = ch_needle.live, drum = chorus_drum_moving(now);
        if (needle) chorus_swing();
        if (needle && drum) chorus_compose(CD_Y, CR_END);
        else if (needle) chorus_compose(CD_Y, CD_END);
        else chorus_compose(CR_Y + 26, CR_END);
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void ch_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) chorus_back[row * CW + column] = tone;
}

static void ch_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        ch_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A tuner's dial: a red needle beside the chosen station. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 14;
    ch_top = 0, ch_end = CH;
    ch_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x7a6a52U);
    ch_slab(x0, top, x1, bottom, r, 0x171411U);
    for (int x = x0 + 24; x < x1 - 20; x += 10)
        ch_qfill(x, top + 52, 2, (x - x0 - 24) % 50 ? 6 : 12, 0x8a7c60U);
    (void)ch_text(&ch_big, x0 + 26, top + 30, v->title, 0xf1e6ccU, 256U, 220, 256);
    if (v->battery[0])
        (void)ch_text(&ch_small, x1 - 26 - ch_width(&ch_small, v->battery), top + 30, v->battery, 0xa89a7cU, 256U, 90, 256);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0xffd98aU : 0xf1e6ccU;
        if (lit) {
            ch_qfill(x0 + 18, mid - 21, x1 - x0 - 36, 42, 0x2e261cU);
            ch_qfill(x0 + 30, mid - 21, 4, 42, 0xe8503cU);
        }
        if (row == v->light) {
            (void)ch_text(&ch_mid, end - 10, mid, ">", tone, 256U, 20, 256), end -= 22;
            end -= ch_width(&ch_mid, v->value);
            (void)ch_text(&ch_mid, end, mid, v->value, tone, 256U, 90, 256);
            (void)ch_text(&ch_mid, end - 20, mid, "<", tone, 256U, 20, 256), end -= 34;
        }
        (void)ch_text(&ch_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44, 256);
    }
    int x = x0 + 30, y = bottom - 24;
    x = ch_text(&ch_small, x, y, "A ", 0xe8503cU, 256U, 40, 256) + 8;
    x = ch_text(&ch_small, x, y, v->open, 0xa89a7cU, 256U, 130, 256) + 24;
    x = ch_text(&ch_small, x, y, "B ", 0xe8503cU, 256U, 40, 256) + 8;
    (void)ch_text(&ch_small, x, y, v->back, 0xa89a7cU, 256U, 130, 256);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(chorus_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(chorus_back);
    ch_centred(&ch_big, 360, 120, goodbye_word, CINK, 256U, 560);
    goodbye_give(chorus_back);
}
#endif
