/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Bellbird: the menu as a night at an arena. Pages are the light-bulb
 * scoreboard, lists of games and media are broadcast lineup cards beside the
 * lit one's player card, and the floodlights come on at the start. No league,
 * team or network; every shape here is our own. The menu is the launcher's own:
 * its tree, lists, settings, search and launches, moved the same way.
 * A look (docs/FRONTENDS.md, Adding a look).
 *
 * Every change is on the screen in its first frame. What moves afterwards (the
 * lamps, a sweep across a new page) only lies over it. */

#include "assets.generated.h"
/* The time zones are the table xmbird's generator makes. */
#include "../xmbird/zones.generated.h"

#define BB_W 720
#define BB_H 480
#define BB_TOP 66            /* the sky, the lamps and the title */
#define BB_BOARD_Y 66
#define BB_BOARD_END 438
#define BB_ROWS 9U           /* lines of the scoreboard */
#define BB_ROW_Y 72
#define BB_ROW_H 40
#define BB_CARDS 7U          /* lineup cards */
#define BB_CARD_Y 74
#define BB_CARD_H 46
#define BB_CARD_PITCH 52
#define BB_PANEL_X 412       /* the player card */
#define BB_PANEL_W 292
#define BB_TICKER_Y 444
#define BB_TICKER_H 30
#define BB_COLS 27U          /* bulb letters across the board */
#define BB_SWEEP_MS 220U
#define BB_LAMPS_MS 760U
#define BB_FRAME_MS 16U
#define BB_FBIO_WAIT_VSYNC 0x40044620UL

#define BB_NIGHT 0x060a16U
#define BB_COURT 0x090d1cU    /* behind the lineup */
#define BB_AMBER 0xffc13dU
#define BB_WHITE 0xf4f6ffU
#define BB_DIM 0x6a624eU
#define BB_GREEN 0x74f09aU
#define BB_RED 0xd92f3cU
#define BB_UNLIT 0x17161cU
#define BB_BEHIND 0x0a0a0eU
#define BB_PAPER 0xe9ecf5U
#define BB_INK 0x0c1020U
#define BB_CARD 0x1b2444U
#define BB_GREY 0x9aa4c4U
/* Where the launcher tells a later menu of this start that the lamps are on. */
#define BB_LIT_MARK "/run/bird/bellbird-lit"

static u32 bb_back[BB_W * BB_H] __attribute__((aligned(4096)));
static u32 *const bb_fb = bb_back;
static int bb_shown;

/* ---- what moves ---- */

static struct {
    u64 next, sweep_at, lamps_at;
    u8 sweeping, lighting, lit;
    signed char way;          /* 1: a sweep to the right, -1: to the left */
    int old_left, old_right;  /* the screen's columns the last frame swept */
    u32 view, page, rank;     /* what the board last showed */
    u32 selection, count;
} bb;

/* ---- pixels ---- */

static void bb_rect(int x, int y, int w, int h, u32 colour) {
    if (x < 0) w += x, x = 0;
    if (y < 0) h += y, y = 0;
    if (x + w > BB_W) w = BB_W - x;
    if (y + h > BB_H) h = BB_H - y;
    for (int row = 0; row < h; row++) {
        u32 *to = bb_fb + (y + row) * BB_W + x;
        for (int i = 0; i < w; i++) to[i] = colour;
    }
}

static inline u32 bb_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* A bar whose ends lean as the letters do: a pixel in for every four down. */
static void bb_slant(int x, int y, int w, int h, u32 colour) {
    for (int row = 0; row < h; row++) bb_rect(x + (h - row) / 4, y + row, w, 1, colour);
}

static void bb_disc(int cx, int cy, int r, u32 colour) {
    for (int y = -r; y <= r; y++)
        for (int x = -r; x <= r; x++)
            if (x * x + y * y <= r * r + r / 2 && cx + x >= 0 && cx + x < BB_W && cy + y >= 0 && cy + y < BB_H)
                bb_fb[(cy + y) * BB_W + cx + x] = colour;
}

static inline u32 bb_hash(u32 n) {
    n = (n ^ 61U) ^ (n >> 16);
    n *= 9U;
    n ^= n >> 4;
    n *= 0x27d4eb2dU;
    return n ^ (n >> 15);
}

/* ---- letters ---- */

/* One character of UTF-8, and past it. */
static u32 bb_utf8(const char **text) {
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

static u32 bb_face_of(u32 code) {
    if (code >= 32U && code < 127U) return code - 32U;
    if (code >= 160U && code < 256U) return code - 160U + 95U;
    if (code == 0x2019U) return '\'' - 32U;
    return '?' - 32U;
}

static u32 bb_length(const char *text) {
    u32 n = 0U;
    while (*text) (void)bb_utf8(&text), n++;
    return n;
}

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int bb_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* The menu's own letters, twice their size, with their middle at y. */
static void bb_plain(int x, int y, const char *text, u32 colour, int limit) {
    volatile u8 *display = fb;
    if (limit < 12) return;
    fb = (volatile u8 *)bb_back;
    u32 fits = (u32)limit / 12U;
    if (string_length(text) > fits && fits >= 3U) {
        u32 prefix = fits - 3U;
        if (prefix && (u8)text[prefix - 1U] > menu_glyphs[0] &&
            (u8)text[prefix - 1U] < 0x20U) prefix--;
        draw_text_limited(x, y - 7, text, 2, colour, prefix);
        draw_text(x + (int)prefix * 12, y - 7, "...", 2, colour);
    } else draw_text_limited(x, y - 7, text, 2, colour, fits);
    fb = display;
}

/* Bulbs: a dot of three pixels every four. */
static void bb_bulb(int x, int y, u32 colour) {
    u32 soft = bb_mix(bb_fb[y * BB_W + x], colour, 120U);
    for (int r = 0; r < 3; r++) {
        u32 *to = bb_fb + (y + r) * BB_W + x;
        to[0] = r == 1 ? colour : soft;
        to[1] = colour;
        to[2] = r == 1 ? colour : soft;
    }
}

/* A line of at most `room` bulb letters, the middle of its capitals at y. The
 * last says there is more. */
static void bb_say(int x, int y, const char *text, u32 room, u32 colour) {
    if (bb_coded(text)) {
        bb_plain(x, y, text, colour, (int)room * 24);
        return;
    }
    text = look_said(text);
    u32 length = bb_length(text), cut = length > room;
    for (u32 i = 0U; i < room && *text; i++, x += 24) {
        u32 face = bb_face_of(bb_utf8(&text));
        if (x + 20 > BB_W) return;
        if (cut && i + 1U == room) {
            for (int dot = 0; dot < 3; dot++) bb_bulb(x + dot * 8, y + 10, colour);
            return;
        }
        for (int row = 0; row < 10; row++)
            for (int column = 0; column < 5; column++)
                if (bb_bulbs[face][row] >> (4 - column) & 1)
                    bb_bulb(x + column * 4, y - 22 + row * 4, colour);
    }
}

static u32 bb_say_width(const char *text, u32 room) {
    u32 length = bb_coded(text) ? (u32)string_length(text) : bb_length(text);
    return (length > room ? room : length) * 24U;
}

/* The unlit board behind the bulbs, on the same grid. */
static void bb_unlit(int x, int y, int w, int h) {
    for (int row = y; row < y + h; row++) {
        u32 *to = bb_fb + row * BB_W;
        for (int column = x; column < x + w; column++)
            to[column] = (row & 3) == 3 || (column & 3) == 3 ? BB_BEHIND : BB_UNLIT;
    }
}

/* The slanted letters of the broadcast graphics. */
static int bb_width(const struct bb_font *font, const char *text) {
    int width = 0;
    if (bb_coded(text)) return (int)string_length(text) * 12;
    text = look_said(text);
    while (*text) width += font->glyph[bb_face_of(bb_utf8(&text))].advance;
    return width;
}

static void bb_glyph_draw(const struct bb_font *font, u32 face, int x, int base, u32 colour) {
    const struct bb_glyph *g = &font->glyph[face];
    u32 stride = (g->width + 1U) / 2U;
    int left = x + g->left, y0 = base + g->top;
    int from = left < 0 ? -left : 0, end = left + g->width > BB_W ? BB_W - left : g->width;
    int top = y0 < 0 ? -y0 : 0, bottom = y0 + g->height > BB_H ? BB_H - y0 : g->height;
    for (int row = top; row < bottom; row++) {
        const u8 *bits = font->bits + g->at + (u32)row * stride;
        int at = y0 + row;
        for (int column = from; column < end; column++) {
            u32 ink = bits[column / 2] >> (column & 1 ? 4 : 0) & 15U;
            int put = left + column;
            if (!ink) continue;
            u32 *to = bb_fb + at * BB_W + put;
            *to = bb_mix(*to, colour, ink * 17U + (ink >> 3));
        }
    }
}

/* From x with its baseline at `base`, cut at `limit` pixels with three dots.
 * Returns where it ended. */
static int bb_write(const struct bb_font *font, int x, int base, const char *text, u32 colour, int limit) {
    int end = x + limit, cut;
    if (limit <= 0) return x;
    if (bb_coded(text)) {
        bb_plain(x, base - 7, text, colour, limit);
        return x + bb_width(font, text);
    }
    text = look_said(text);
    int dot = font->glyph['.' - 32].advance;
    cut = bb_width(font, text) > limit;
    while (*text) {
        u32 face = bb_face_of(bb_utf8(&text));
        if (cut && x + font->glyph[face].advance + 3 * dot > end) {
            for (int i = 0; i < 3; i++, x += dot) bb_glyph_draw(font, '.' - 32, x, base, colour);
            break;
        }
        bb_glyph_draw(font, face, x, base, colour);
        x += font->glyph[face].advance;
    }
    return x;
}

/* A long name on two lines, broken between words. */
static void bb_two_lines(int x, int base, const char *name, u32 colour, int limit) {
    char line[96];
    u32 length = 0U, broke = 0U;
    const char *at = name;
    int width = 0;
    while (*at && length + 4U < sizeof(line) && !bb_coded(name)) {
        const char *next = at;
        u32 face = bb_face_of(bb_utf8(&next));
        width += bb_name.glyph[face].advance;
        if (width > limit) break;
        if (*at == ' ') broke = length;
        while (at < next) line[length++] = *at++;
    }
    if (!*at || bb_coded(name)) {
        (void)bb_write(&bb_name, x, base, name, colour, limit);
        return;
    }
    if (broke && *at != ' ') at = name + broke, length = broke;
    line[length] = 0;
    while (*at == ' ') at++;
    (void)bb_write(&bb_name, x, base, line, colour, limit);
    (void)bb_write(&bb_name, x, base + 28, at, colour, limit);
}

/* ---- the time ---- */

/* The Clock app's zone and its 12 or 24 hours, read once the card is there. */
static struct {
    char zone[64];
    u8 known, twelve;
} bb_time;

static void bb_read_clock(void) {
    char text[1024];
    long count;
    if (bb_time.known || !look_may_animate()) return;
    bb_time.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(bb_time.zone) && line[5 + n] > ' ') {
                bb_time.zone[n] = line[5 + n];
                n++;
            }
            bb_time.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) bb_time.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* Days since 1970 to a year (H. Hinnant's civil_from_days). */
static u32 bb_year(long seconds) {
    long z = seconds / 86400 + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    return (u32)(yoe + era * 400 + (mp >= 10));
}

static long bb_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long bb_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = bb_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? bb_days((long)year + 1, 1, 1) : bb_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long bb_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = bb_time.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = bb_year(utc + rule->std * 60L);
    start = bb_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = bb_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* It changes when the board next does: no timer wakes for it. */
static void bb_clock_text(char text[6]) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    u32 minute = (u32)(((long)now.sec + bb_offset((long)now.sec)) / 60 % 1440);
    u32 hour = minute / 60U;
    if (bb_time.twelve) hour = hour % 12U ? hour % 12U : 12U;
    minute %= 60U;
    text[0] = (char)(bb_time.twelve && hour < 10U ? ' ' : '0' + hour / 10U);
    text[1] = (char)('0' + hour % 10U), text[2] = ':';
    text[3] = (char)('0' + minute / 10U), text[4] = (char)('0' + minute % 10U);
    text[5] = 0;
}

/* ---- where we are ---- */

static const char *bb_place_name(void) {
    if (view == VIEW_SEARCH) return menu_word[WORD_SEARCH_HINT];
    if (view == VIEW_ADD) return menu_word[WORD_ADD_TO];
    if (view == VIEW_CHOICES) return "START";
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) {
        const char *name = item_name(ITEM_CATEGORY | active_media_category);
        if (name) return name;
    }
    u32 node = view == VIEW_MENU ? menu_page : view_node();
#ifdef BIRD_GOODBYE
    return node ? menu_node[node].label : LOOK_SAYS("ARENA");
#else
    return node ? menu_node[node].label : "ARENA";
#endif
}

static u32 bb_trail(char *out, u32 size) {
    u8 chain[8];
    u32 depth = 0U, length = 0U;
    for (u32 node = view == VIEW_MENU ? menu_page : view_node(); node && depth < 8U;
         node = menu_parent(node))
        chain[depth++] = (u8)node;
    while (depth) {
        const char *name = menu_node[chain[--depth]].label;
        if (bb_coded(name)) continue;
        if (length && length + 3U < size) out[length++] = ' ', out[length++] = '/', out[length++] = ' ';
        while (*name && length + 1U < size) out[length++] = *name++;
    }
    out[length] = 0;
    return length;
}

/* How far down the tree a screen is, to tell going back from going in. */
static u32 bb_rank(void) {
    u32 rank = 0U;
    for (u32 node = view == VIEW_MENU ? menu_page : view_node(); node && rank < 16U;
         node = menu_parent(node))
        rank += 2U;
    return rank + (view != VIEW_MENU);
}

/* Lists of things to start are lineups; everything else is the board. */
static int bb_lineup(void) {
    return view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION || view == VIEW_MEDIA_ENTRIES;
}

/* ---- the sky and the floodlights ---- */

/* How bright a bank is: 0 dark, 256 full. The left one first. */
static u32 bb_bank_level(u32 bank, u64 now) {
    u32 at = bank * 260U, t;
    if (bb.lit) return 256U;
    if (!bb.lighting || now < bb.lamps_at + at) return 0U;
    t = (u32)(now - bb.lamps_at) - at;
    /* A lamp strikes, falters and catches. */
    if (t < 60U) return 190U;
    if (t < 110U) return 60U;
    return t >= 420U ? 256U : 120U + (t - 110U) * 136U / 310U;
}

static void bb_bank(int x, u32 level) {
    bb_rect(x + 41, 52, 6, BB_TOP - 52, 0x2a3148U); /* the mast */
    bb_rect(x, 6, 88, 48, 0x232a3eU);
    bb_rect(x + 2, 8, 84, 44, 0x11172aU);
    for (int row = 0; row < 3; row++)
        for (int column = 0; column < 4; column++) {
            int cx = x + 13 + column * 21, cy = 16 + row * 14;
            bb_disc(cx, cy, 6, bb_mix(0x3a4156U, 0xfff3c4U, level));
            bb_disc(cx, cy, 3, bb_mix(0x485066U, 0xffffffU, level));
        }
}

/* The night above the arena, with the light each bank throws into it, and the
 * stands' top row. */
static void bb_sky(u64 now) {
    u32 left = bb_bank_level(0U, now), right = bb_bank_level(1U, now);
    for (int y = 0; y < BB_TOP; y++) {
        u32 *to = bb_fb + y * BB_W;
        u32 night = bb_mix(BB_NIGHT, 0x142044U, (u32)y * 256U / BB_TOP);
        /* The two circles have radius 128 and do not intersect. Between
         * them the night is constant, with neither glow to calculate. */
        int dy = (y - 30) * 2;
        u32 yy = (u32)(dy * dy);
        for (int x = 0; x < 176; x++) {
            int dx = x - 48;
            u32 d = (u32)(dx * dx) + yy;
            u32 glow = d < 16384U ? (16384U - d) * left >> 15 : 0U;
            to[x] = glow ? bb_mix(night, 0xbfd2ffU, glow) : night;
        }
        bb_rect(176, y, 544 - 176, 1, night);
        for (int x = 544; x < BB_W; x++) {
            int dx = x - 672;
            u32 d = (u32)(dx * dx) + yy;
            u32 glow = d < 16384U ? (16384U - d) * right >> 15 : 0U;
            to[x] = glow ? bb_mix(night, 0xbfd2ffU, glow) : night;
        }
    }
    bb_bank(4, left);
    bb_bank(628, right);
}

/* ---- the title ---- */

/* The hanging board at the top: where we are, the trail to it, the battery and
 * the time. */
static void bb_title(u64 now) {
    char text[160], small[24];
    const char *name = bb_place_name();
    u32 width, count = current_count(), length = 0U;
    int x;
    bb_sky(now);
    bb_rect(104, 2, 512, 62, 0x39415cU);
    bb_unlit(108, 4, 504, 40);
    bb_rect(108, 44, 504, 18, 0x10162aU);
    width = bb_say_width(name, 20U);
    bb_say((BB_W - (int)width) / 2 / 4 * 4, 24, name, 20U, BB_WHITE);
    x = 606;
    if (bb_time.known && bar_clock()) {
        bb_clock_text(small);
        x -= bb_width(&bb_small, small);
        (void)bb_write(&bb_small, x, 59, small, BB_PAPER, 80);
        x -= 16;
    }
    if (battery_percent >= 0 && battery_percent <= 100) {
        length = append_number(small, 0U, (u32)battery_percent);
        small[length++] = '%';
        small[length] = 0;
        if (bar_battery_percent()) {
            x -= bb_width(&bb_small, small);
            (void)bb_write(&bb_small, x, 59, small, charging_state == 1 ? BB_GREEN : BB_GREY, 60);
            x -= 16;
        }
        if (bar_battery_icon()) {
            u32 tone = charging_state == 1 ? BB_GREEN : BB_GREY;
            x -= 22;
            bb_rect(x, 48, 19, 12, tone);
            bb_rect(x + 19, 51, 3, 6, tone);
            bb_rect(x + 2, 50, 15, 8, 0x10162aU);
            bb_rect(x + 3, 51, battery_percent * 13 / 100, 6, tone);
            x -= 16;
        }
    }
    x = draw_bar_marks(bb_rect, x + 8, 45, BB_GREY) - 8;
    u32 page = bb_lineup() ? BB_CARDS : BB_ROWS;
    if (count > page && view != VIEW_ADD && view != VIEW_SEARCH && view != VIEW_CHOICES) {
        /* In a lineup, which one of how many; on the board, which page. */
        length = append_number(small, 0U, bb_lineup() ? selection + 1U : selection / page + 1U);
        small[length++] = '/';
        length = append_number(small, length, bb_lineup() ? count : (count - 1U) / page + 1U);
        small[length] = 0;
        x -= bb_width(&bb_small, small);
        (void)bb_write(&bb_small, x, 59, small, BB_AMBER, 100);
        x -= 16;
    }
    if (view != VIEW_SEARCH && view != VIEW_ADD && view != VIEW_CHOICES && bb_trail(text, sizeof(text)))
        (void)bb_write(&bb_small, 116, 59, text, BB_GREY, x - 116);
}

/* ---- the scoreboard ---- */

static const char *bb_value(u32 item, const char **name) {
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

static int bb_row_middle(u32 line) { return BB_ROW_Y + (int)line * BB_ROW_H + BB_ROW_H / 2; }

/* A line of the board; the chosen one is a field of lit bulbs. Returns the
 * colour of its letters. */
static u32 bb_band(u32 line, int lit) {
    int y = BB_ROW_Y + (int)line * BB_ROW_H;
    if (!lit) {
        bb_unlit(20, y, 680, BB_ROW_H);
        return BB_AMBER;
    }
    for (int row = y; row < y + BB_ROW_H; row++)
        for (int x = 20; x < 700; x++)
            bb_fb[row * BB_W + x] = (row & 3) == 3 || (x & 3) == 3 ? 0xb97f12U : BB_AMBER;
    return 0x14100aU;
}

/* A star marks a favourite, or a place a thing is in already. */
static void bb_star(int x, int y, u32 colour) {
    static const u16 rows[] = {0x0040, 0x00e0, 0x00e0, 0x1fff, 0x0ffe, 0x07fc,
                               0x03f8, 0x03f8, 0x07fc, 0x071c, 0x0e0e, 0x0803};
    for (int r = 0; r < 12; r++)
        for (int c = 0; c < 13; c++)
            if (rows[r] >> c & 1) bb_fb[(y - 6 + r) * BB_W + x - 6 + c] = colour;
}

/* One row of a page. */
static void bb_item(u32 line, u32 index, int lit) {
    u32 item = item_on_row(index), room = BB_COLS, colour = bb_band(line, lit);
    const char *name = item_name(item), *value;
    int y = bb_row_middle(line), end = 692, arrow = 0;
    if (!name) return;
    value = bb_value(item, &name);
    if (!lit && view == VIEW_MENU && row_is_muted(index)) colour = BB_DIM;
    if (view != VIEW_FAVORITES && is_item_favorite(item))
        bb_star(32, y, lit ? BB_RED : BB_WHITE);
    if (value) {
        u32 width = bb_say_width(value, 12U);
        int turns = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
        if (turns) end -= 24;
        bb_say(end - (int)width, y, value, 12U, lit ? colour : BB_GREEN);
        if (turns) {
            bb_say(end - (int)width - 28, y, "<", 1U, colour);
            bb_say(end + 4, y, ">", 1U, colour);
            width += 56U;
        }
        room -= width / 24U + 1U;
    } else if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 node = item & ITEM_INDEX;
        arrow = menu_node[node].kind == MENU_KIND_PAGE || menu_node[node].kind == MENU_KIND_LIST;
    } else if (item >= ITEM_SYSTEM) {
        arrow = 1;
    } else if (item < ITEM_MEDIA) {
        const char *system = catalog_system_name(catalog_entry_system(item));
        u32 width = bb_say_width(system, 6U);
        bb_say(end - (int)width, y, system, 6U, lit ? colour : BB_WHITE);
        room -= width / 24U + 1U;
    }
    if (arrow) {
        bb_say(668, y, ">", 1U, colour);
        room -= 2U;
    }
    bb_say(48, y, name, room > BB_COLS - 1U ? BB_COLS - 1U : room, colour);
}

static void bb_list(void) {
    u32 count = current_count(), first = selection / BB_ROWS * BB_ROWS;
    if (!count && view != VIEW_MENU) bb_say(48, bb_row_middle(0U), menu_word[WORD_LOADING], 26U, BB_DIM);
    for (u32 i = 0U; i < BB_ROWS && first + i < count; i++) bb_item(i, first + i, first + i == selection);
}

/* "Add to": what it is about, then the places. */
static void bb_add(void) {
    u32 count = add_rows(), first = selection / 7U * 7U;
    const char *name = item_name(add_item);
    if (name) bb_say(48, bb_row_middle(0U), name, 26U, BB_WHITE);
    for (u32 i = 0U; i < 7U && first + i < count; i++) {
        u32 line = i + 2U, colour = bb_band(line, first + i == selection);
        const char *label = item_name(item_on_row(first + i));
        if (label) bb_say(48, bb_row_middle(line), label, 25U, colour);
        if (add_row_is_member(first + i))
            bb_star(676, bb_row_middle(line), first + i == selection ? BB_RED : BB_WHITE);
    }
}

/* A game's or a system's emulator and power. */
static void bb_choose(void) {
    const char *name = item_name(choices.item);
    if (name) bb_say(48, bb_row_middle(0U), name, 26U, BB_WHITE);
    for (u32 i = 0U; i < current_count(); i++) {
        u32 line = 2U + i * 3U, colour = bb_band(line + 1U, i == selection);
        const char *value = i ? choices_power_text() : choices_core_text();
        bb_say(48, bb_row_middle(line), menu_word[i ? WORD_POWER : WORD_EMULATOR], 26U, BB_WHITE);
        if (!i && !choices.emulators && i != selection) colour = BB_DIM;
        bb_say(48, bb_row_middle(line + 1U), value, 24U, colour);
        if (i || choices.emulators) {
            bb_say(24, bb_row_middle(line + 1U), "<", 1U, colour);
            bb_say(672, bb_row_middle(line + 1U), ">", 1U, colour);
        }
    }
    const char *note = choices_note();
    if (note) bb_say(48, bb_row_middle(8U), note, 26U, BB_DIM);
}

/* Search: what was typed, the finds, and the keys. */
static void bb_find(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = '_', text[length + 1U] = 0;
    bb_say(48, bb_row_middle(0U), text, 20U, BB_WHITE);
    if (length) {
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        bb_say(692 - (int)bb_say_width(text, 5U), bb_row_middle(0U), text, 5U, BB_GREEN);
        if (!search_count) bb_say(48, bb_row_middle(1U), menu_word[WORD_NO_MATCH], 26U, BB_DIM);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        u32 colour = bb_band(1U + i, first + i == selection);
        const char *name = item_name(item_on_row(first + i));
        if (name) bb_say(48, bb_row_middle(1U + i), name, 27U, colour);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        u32 line = 5U + search_key_row(key);
        int x = 44 + (int)search_key_column(key) * 68, y = bb_row_middle(line);
        int lit = selection == SEARCH_KEYS && key == search_key;
        if (key < SEARCH_LETTERS) {
            char one[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
            if (lit) bb_rect(x - 8, y - 19, 40, 38, BB_AMBER);
            bb_say(x + 4, y, one, 1U, lit ? 0x14100aU : BB_AMBER);
        } else {
            const char *word = menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
            x = key == SEARCH_KEY_SPACE ? 428 : 560;
            if (lit) bb_rect(x - 8, y - 19, 128, 38, BB_AMBER);
            bb_say(x, y, word, 5U, lit ? 0x14100aU : BB_WHITE);
        }
    }
}

/* ---- the lineup ---- */

static void bb_number(char text[8], u32 number) {
    u32 length = append_number(text, 0U, number);
    text[length] = 0;
}

/* One card: its number in the list, its name, and where it is from. */
static void bb_card(u32 line, u32 index, int lit) {
    u32 item = item_on_row(index);
    const char *name = item_name(item);
    char number[8];
    int y = BB_CARD_Y + (int)line * BB_CARD_PITCH, width = lit ? 388 : 372;
    if (!name) return;
    bb_slant(12, y, width, BB_CARD_H, lit ? BB_PAPER : BB_CARD);
    bb_slant(12, y, 50, BB_CARD_H, lit ? BB_RED : 0x31407aU);
    bb_number(number, index + 1U);
    (void)bb_write(&bb_name, 42 - bb_width(&bb_name, number) / 2, y + 32, number, BB_WHITE, 48);
    int end = 12 + width - 8;
    if (item < ITEM_MEDIA && view != VIEW_GAMES) {
        const char *system = catalog_system_name(catalog_entry_system(item));
        int wide = bb_width(&bb_small, system);
        if (wide > 112) wide = 112;
        end -= wide;
        (void)bb_write(&bb_small, end, y + 30, system, lit ? 0x56607eU : BB_GREY, wide);
        end -= 12;
    }
    if (view != VIEW_FAVORITES && is_item_favorite(item)) {
        bb_star(end - 8, y + BB_CARD_H / 2, lit ? BB_RED : BB_AMBER);
        end -= 24;
    }
    (void)bb_write(&bb_name, 76, y + 32, name, lit ? BB_INK : BB_PAPER, end - 76);
}

static int bb_has_picture(void) {
    return view_takes_pictures() && picture_width && picture_item == selected_game();
}

/* A shirt with the card's number: what a game without a picture gets. Each
 * system plays in its own colour. */
static void bb_shirt(u32 item, u32 number) {
    static const u32 colour[] = {0xc62f3cU, 0x2456b8U, 0x1c8a58U, 0xd9791bU, 0x6b3fb0U, 0x0f8595U, 0x8c2650U};
    u32 team = item < ITEM_MEDIA ? catalog_entry_system(item) % 7U : 1U;
    u32 main = colour[team], trim = bb_mix(main, 0xffffffU, 190U);
    int cx = BB_PANEL_X + BB_PANEL_W / 2;
    char text[8];
    for (int y = 0; y < 190; y++) {
        /* Shoulders slope away from the neck, sleeves end, the body tapers. */
        int half = y < 24 ? 62 + y * 2 : y < 74 ? 110 - (y - 24) / 4 : 70 - (y - 74) / 24;
        int neck = y < 18 ? 30 - y * y / 11 : 0;
        for (int x = -half; x <= half; x++) {
            int far = x < 0 ? -x : x;
            if (far < neck) continue;
            u32 shade = bb_mix(main, 0U, (u32)(y / 4 + far / 6));
            if ((neck && far < neck + 6) || (y >= 62 && y < 72 && far > 74) || (y >= 180)) shade = trim;
            bb_fb[(96 + y) * BB_W + cx + x] = shade;
        }
    }
    bb_number(text, number);
    int width = 0;
    for (const char *at = text; *at; at++) width += bb_jersey.glyph[*at - '0'].advance;
    int x = cx - width / 2 - 8, wide = width > 128;
    if (wide) x = cx - 8, text[0] = 0; /* too many digits for a shirt */
    for (const char *at = text; *at; at++) {
        bb_glyph_draw(&bb_jersey, (u32)(*at - '0'), x, 228, BB_WHITE);
        x += bb_jersey.glyph[*at - '0'].advance;
    }
    if (wide) {
        bb_number(text, number);
        (void)bb_write(&bb_name, cx - bb_width(&bb_name, text) / 2, 190, text, BB_WHITE, 120);
    }
}

/* The lit one, large: its picture or a shirt, its name in full, its system. */
static void bb_panel(void) {
    u32 count = current_count(), item;
    const char *name, *system = 0;
    bb_rect(BB_PANEL_X, BB_CARD_Y, BB_PANEL_W, 358, 0x121934U);
    bb_rect(BB_PANEL_X, BB_CARD_Y, BB_PANEL_W, 4, BB_RED);
    if (selection >= count) return;
    item = item_on_row(selection);
    name = item_name(item);
    if (!name) return;
    if (item < ITEM_MEDIA) system = catalog_system_name(catalog_entry_system(item));
    int under = 318;
    if (bb_has_picture()) {
        int x = BB_PANEL_X + (BB_PANEL_W - (int)picture_width) / 2;
        int y = BB_CARD_Y + 6 + (272 - (int)picture_height) / 2;
        bb_rect(x - 2, y - 2, (int)picture_width + 4, (int)picture_height + 4, BB_PAPER);
        art_draw(bb_back + y * BB_W + x, BB_W, picture_blocks, picture_width, picture_height);
        under = 376;
    } else if (!(view_takes_pictures() && item < ITEM_MEDIA && picture_item != item)) {
        bb_shirt(item, selection + 1U);
    } /* else: not read yet, and a shirt would only flash before the picture */
    struct look_lines details;
    int told = look_lines(&details, 0);
    if (told && under == 376) {
        /* The list names the game: under its picture stand its figures. */
        (void)bb_write(&bb_small, BB_PANEL_X + 10, under, details.who, BB_WHITE, BB_PANEL_W - 24);
        (void)bb_write(&bb_small, BB_PANEL_X + 10, under + 22, details.what, BB_WHITE, BB_PANEL_W - 24);
        if (system)
            (void)bb_write(&bb_small, BB_PANEL_X + 10, under + 46, system, BB_AMBER, BB_PANEL_W - 24);
        return;
    }
    bb_two_lines(BB_PANEL_X + 10, under, name, BB_WHITE, BB_PANEL_W - 24);
    if (system)
        (void)bb_write(&bb_small, BB_PANEL_X + 10, under + 50, system, BB_AMBER, BB_PANEL_W - 24);
    if (told) {
        /* The player's card figures. */
        (void)bb_write(&bb_small, BB_PANEL_X + 10, under + 74, details.who, BB_WHITE, BB_PANEL_W - 24);
        (void)bb_write(&bb_small, BB_PANEL_X + 10, under + 96, details.what, BB_WHITE, BB_PANEL_W - 24);
    }
}

static void bb_cards(void) {
    u32 count = current_count(), first = selection / BB_CARDS * BB_CARDS;
    if (!count) bb_say(48, bb_row_middle(0U), menu_word[WORD_LOADING], 15U, BB_DIM);
    for (u32 i = 0U; i < BB_CARDS; i++) {
        if (first + i < count) bb_card(i, first + i, first + i == selection);
        /* A short list leaves its places open. */
        else bb_slant(12, BB_CARD_Y + (int)i * BB_CARD_PITCH, 372, BB_CARD_H, 0x0e1429U);
    }
}

/* ---- the ticker ---- */

static int bb_hint(int x, const char *button, const char *word) {
    x -= bb_width(&bb_small, word) + 10;
    (void)bb_write(&bb_small, x, BB_TICKER_Y + 21, word, BB_PAPER, 200);
    x -= 22;
    bb_disc(x + 8, BB_TICKER_Y + 15, 10, bird_key_fill(button, BB_AMBER));
    (void)bb_write(&bb_small, x + 8 - bb_width(&bb_small, button) / 2, BB_TICKER_Y + 21, bird_key_mark(button), bird_key_ink(button, BB_INK), 20);
    bird_key_over(button, x + 8, BB_TICKER_Y + 15, 20, bird_key_ink(button, BB_INK), bb_rect);
    return x - 14;
}

/* The turf under it, mown in stripes, and the strip a broadcast lays along the
 * bottom: what is queued or worth knowing, and what the buttons do. */
static void bb_ticker(void) {
    int x = 694, end;
    u32 count = current_count();
    for (int y = BB_BOARD_END; y < BB_H; y++)
        for (int column = 0; column < BB_W; column++) {
            u32 turf = ((column + (BB_H - y) * 2) / 60 & 1) ? 0x14502cU : 0x104424U;
            bb_fb[y * BB_W + column] = bb.lit ? turf : bb_mix(turf, 0U, 110U);
        }
    bb_slant(10, BB_TICKER_Y, 692, BB_TICKER_H, 0x0c1022U);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = bb_hint(x, "B", menu_word[WORD_KEEP]);
        x = bb_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        const char *action = selected_action();
        if (random_scope() != RANDOM_NONE) x = bb_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = bb_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = bb_hint(x, "A", action);
        if (view != VIEW_MENU || menu_page)
            x = bb_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                          selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *word = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                        : WORD_QUEUED];
        int wide = bb_width(&bb_small, word) + 20;
        bb_slant(10, BB_TICKER_Y, wide, BB_TICKER_H, BB_RED);
        end = bb_write(&bb_small, 24, BB_TICKER_Y + 21, word, BB_WHITE, wide) + 18;
        (void)bb_write(&bb_small, end, BB_TICKER_Y + 21, pending_launch_name(&pending_launch), BB_PAPER, x - end);
    } else {
        const char *note = view == VIEW_SEARCH || view == VIEW_CHOICES ? 0 : selected_note();
        /* A name too long for the board is whole down here. */
        if (!note && count && view == VIEW_MENU) {
            const char *name = item_name(item_on_row(selection));
            if (name && bb_length(name) > 18U) note = name;
        }
        bb_slant(10, BB_TICKER_Y, 12, BB_TICKER_H, BB_RED);
        if (note) (void)bb_write(&bb_small, 30, BB_TICKER_Y + 21, note, BB_PAPER, x - 30);
    }
}

/* ---- the whole frame ---- */

/* The stands behind everything, a few dots of crowd, and the board's frame. */
static void bb_stands(void) {
    for (int y = BB_BOARD_Y; y < BB_BOARD_END; y++)
        for (int x = 0; x < BB_W; x = x == 11 ? BB_W - 12 : x + 1) {
            u32 seat = bb_mix(0x101830U, 0x1c2850U, (u32)((y / 12) & 1) * 256U);
            u32 head = bb_hash((u32)(x / 4) * 977U + (u32)(y / 6));
            if ((x & 3) < 2 && y % 6 < 3 && head % 5U == 0U) seat = bb_mix(seat, 0xd8d0c0U, bb.lit ? 130U : 40U);
            bb_fb[y * BB_W + x] = seat;
        }
    bb_rect(12, BB_BOARD_Y, BB_W - 24, BB_BOARD_END - BB_BOARD_Y, 0x39415cU);
}

static void bb_compose(u64 now) {
    bb_title(now);
    bb_stands();
    if (bb_lineup() && view != VIEW_SEARCH) {
        bb_rect(12, BB_BOARD_Y, BB_W - 24, BB_BOARD_END - BB_BOARD_Y, BB_COURT);
        bb_cards();
        bb_panel();
    } else {
        bb_unlit(16, BB_BOARD_Y + 2, BB_W - 32, BB_BOARD_END - BB_BOARD_Y - 4);
        if (view == VIEW_SEARCH) bb_find();
        else if (view == VIEW_CHOICES) bb_choose();
        else if (view == VIEW_ADD) bb_add();
        else bb_list();
    }
    bb_ticker();
}

/* ---- onto the screen ---- */

static void bb_put(int top, int end, int left, int right) {
    left &= ~1;
    right = (right + 1) & ~1;
    for (int y = top; y < end; y++) {
        const u64 *from = (const u64 *)(bb_back + y * BB_W + left);
        volatile u64 *to = (volatile u64 *)(fb + (u64)y * RG34XX_FB_STRIDE + (u64)left * 4U);
        int n = (right - left) / 2;
        for (; n >= 4; n -= 4) {
            ((volatile xrgb_quad *)to)[0] = ((const xrgb_quad *)from)[0];
            ((volatile xrgb_quad *)to)[1] = ((const xrgb_quad *)from)[1];
            to += 4; from += 4;
        }
        for (; n; n--) *to++ = *from++;
    }
}

static void bb_vsync(void) {
    u32 waited = 0U;
    (void)sys_ioctl(fb_fd, BB_FBIO_WAIT_VSYNC, &waited);
}

/* Three leaning stripes cross the board, `t` of BB_SWEEP_MS along. Only the
 * screen is painted: the frame underneath stays clean. */
static void bb_sweep(u32 t) {
    static const struct { short from, wide; u32 colour; } stripe[] = {
        {0, 18, BB_WHITE}, {26, 46, BB_AMBER}, {80, 70, BB_RED}};
    int travel = BB_W + 150 + 93;
    int head = (int)((u32)travel * t / BB_SWEEP_MS); /* the leading edge, at the foot */
    int left = BB_W, right = 0;
    for (int y = BB_BOARD_Y; y < BB_BOARD_END; y++) {
        int lean = (BB_BOARD_END - y) / 4;
        u32 line[BB_W];
        int from = head - 150 + lean - 93, to = head + lean;
        if (bb.way < 0) {
            int swap = from;
            from = BB_W - to, to = BB_W - swap;
        }
        if (from < 0) from = 0;
        if (to > BB_W) to = BB_W;
        /* Also what the last frame painted, so that it goes. */
        int clean = bb.old_left < from ? bb.old_left : from, dirty = bb.old_right > to ? bb.old_right : to;
        if (dirty <= clean) continue;
        for (int x = clean; x < dirty; x++) line[x] = bb_back[y * BB_W + x];
        for (u32 i = 0U; i < 3U; i++) {
            int a = head - stripe[i].from - stripe[i].wide + lean - 93, b = a + stripe[i].wide;
            if (bb.way < 0) {
                int swap = a;
                a = BB_W - b, b = BB_W - swap;
            }
            if (a < from) a = from;
            if (b > to) b = to;
            for (int x = a; x < b; x++) line[x] = bb_mix(line[x], stripe[i].colour, 225U);
        }
        volatile u32 *out = (volatile u32 *)(fb + (u64)y * RG34XX_FB_STRIDE);
        for (int x = clean; x < dirty; x++) out[x] = line[x];
    }
    /* The union of the columns, for the next frame's cleaning. */
    int lean_most = (BB_BOARD_END - BB_BOARD_Y) / 4;
    left = head - 243, right = head + lean_most;
    if (bb.way < 0) {
        int swap = left;
        left = BB_W - right, right = BB_W - swap;
    }
    bb.old_left = left < 0 ? 0 : left > BB_W ? BB_W : left;
    bb.old_right = right > BB_W ? BB_W : right < 0 ? 0 : right;
    BIRD_PROFILE_RECTANGLE(bb.old_left, BB_BOARD_Y, bb.old_right - bb.old_left, BB_BOARD_END - BB_BOARD_Y);
    framebuffer_barrier();
}

/* 1 while nothing may move: only a build that waits for applications holds
 * anything back (docs/FRONTENDS.md), so that the two can be measured. */
static int bb_held(void) {
#ifdef BB_STILL
    return 1;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return !look_may_animate();
#else
    return 0;
#endif
}

/* Once a start: a menu that comes back after a game finds the lamps on. */
static void bb_lamps_check(u64 now) {
    static u8 asked;
    long fd;
    if (bb.lit || bb.lighting) return;
#ifdef BB_STILL
    bb.lit = 1;
    return;
#endif
    if (!asked) {
        asked = 1;
        fd = fixed_open(BB_LIT_MARK, O_RDONLY);
        if (fd >= 0) {
            sys_close((int)fd);
            bb.lit = 1;
            return;
        }
    }
    if (!look_may_animate()) return;
    bb.lighting = 1;
    bb.lamps_at = now;
    bb.next = now;
    fd = fixed_create(BB_LIT_MARK, O_WRONLY | O_CREAT, 0644);
    if (fd >= 0) sys_close((int)fd);
}

static void bb_copy(int x, int y, int w, int h) {
    BIRD_PROFILE_RECTANGLE(x, y, w, h);
    bb_put(y, y + h, x, x + w);
}

/* The lit row moved and nothing else did: only the two rows, the player card,
 * the title's count and the ticker are drawn and copied. */
static int bb_only_moved(u32 count) {
    u32 per = bb_lineup() ? BB_CARDS : BB_ROWS;
    return !bb.sweeping && !(pending_render_invalid & RENDER_INVALID_CONTENT) &&
           (bb_lineup() || view == VIEW_MENU || view == VIEW_SYSTEMS ||
            view == VIEW_MEDIA_CATEGORIES || view == VIEW_COLLECTIONS) &&
           count == bb.count && selection != bb.selection && selection < count &&
           bb.selection < count && selection / per == bb.selection / per;
}

static void bb_move(u64 now) {
    u32 row[2] = {bb.selection, selection};
    bb_title(now);
    for (u32 i = 0U; i < 2U; i++) {
        if (bb_lineup()) {
            u32 line = row[i] % BB_CARDS;
            bb_rect(12, BB_CARD_Y + (int)line * BB_CARD_PITCH, BB_PANEL_X - 12, BB_CARD_H, BB_COURT);
            bb_card(line, row[i], row[i] == selection);
        } else {
            bb_item(row[i] % BB_ROWS, row[i], row[i] == selection);
        }
    }
    if (bb_lineup()) bb_panel();
    bb_ticker();
    bb_vsync();
    bb_copy(0, 0, BB_W, BB_TOP);
    for (u32 i = 0U; i < 2U; i++) {
        if (bb_lineup())
            bb_copy(12, BB_CARD_Y + (int)(row[i] % BB_CARDS) * BB_CARD_PITCH, BB_PANEL_X - 12, BB_CARD_H);
        else
            bb_copy(20, BB_ROW_Y + (int)(row[i] % BB_ROWS) * BB_ROW_H, 680, BB_ROW_H);
    }
    if (bb_lineup()) bb_copy(BB_PANEL_X, BB_CARD_Y, BB_PANEL_W, 358);
    bb_copy(0, BB_BOARD_END, BB_W, BB_H - BB_BOARD_END);
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    u64 now;
    u32 page;
    if (!look_screen()) return 0;
    bb_read_clock();
    now = boot_ms();
    bb_lamps_check(now);
    page = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
           : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    /* Another page: a sweep over it, leftwards when going back. */
    if (bb_shown && (view != bb.view || page != bb.page) && !bb_held()) {
        bb.sweeping = 1;
        bb.sweep_at = now;
        bb.way = bb_rank() < bb.rank ? -1 : 1;
        bb.old_left = BB_W, bb.old_right = 0;
        bb.next = now + BB_FRAME_MS;
    }
    u32 count = current_count();
    int moved = bb_shown && view == bb.view && page == bb.page && bb_only_moved(count);
    bb.view = view;
    bb.page = page;
    bb.rank = bb_rank();
    if (moved) {
        bb_move(now);
    } else {
        bb_compose(now);
        bb_vsync();
        bb_copy(0, 0, BB_W, BB_H);
    }
    bb.selection = selection;
    bb.count = count;
    framebuffer_barrier();
    /* A press during a sweep: its stripes go back over the new frame. */
    if (bb.sweeping) {
        bb.old_left = BB_W, bb.old_right = 0;
        if (now - bb.sweep_at >= BB_SWEEP_MS) bb.sweeping = 0;
        else if (now > bb.sweep_at) bb_sweep((u32)(now - bb.sweep_at));
    }
    bb_shown = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the dark arena and an empty board. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first board follows at once. */
    if (input_fd >= 0) return 1;
    bb_sky(0U);
    bb_stands();
    bb_unlit(16, BB_BOARD_Y + 2, BB_W - 32, BB_BOARD_END - BB_BOARD_Y - 4);
    bb_rect(0, BB_BOARD_END, BB_W, BB_H - BB_BOARD_END, 0x09261aU);
    bb_put(0, BB_H, 0, BB_W);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* Not behind a screensaver or on a dimmed screen. */
static int bb_moving(void) {
    return (bb.sweeping || bb.lighting) && bb_shown && !saver && !menu_dim_level;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0; /* the board moves as the plain list does */
    return 0;
}

static void look_input(void) {}

/* A tick only while something moves: at rest nothing wakes. */
static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!bb_moving()) return timeout_ms;
    wait = bb.next > now ? bb.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    /* The hold ended: read the clock, and start the lamps. */
    if (look_hold_over(now) && bb_shown && !saver && !menu_dim_level) {
        (void)look_frame();
        return;
    }
    if (!bb_moving() || now < bb.next) return;
    bb.next = now + BB_FRAME_MS;
    if (bb.lighting) {
        if (now - bb.lamps_at >= BB_LAMPS_MS) {
            /* Lit: the stands and the turf brighten with the last lamp. */
            bb.lighting = 0;
            bb.lit = 1;
            bb_compose(now);
            bb_vsync();
            bb_put(0, BB_H, 0, BB_W);
            framebuffer_barrier();
            if (bb.sweeping) bb.old_left = BB_W, bb.old_right = 0;
        } else {
            bb_title(now);
            bb_vsync();
            BIRD_PROFILE_RECTANGLE(0, 0, BB_W, BB_TOP);
            bb_put(0, BB_TOP, 0, BB_W);
            framebuffer_barrier();
        }
    }
    if (bb.sweeping) {
        u32 t = (u32)(now - bb.sweep_at);
        bb_vsync();
        if (t >= BB_SWEEP_MS) {
            bb.sweeping = 0;
            bb_put(BB_BOARD_Y, BB_BOARD_END, bb.old_left < bb.old_right ? bb.old_left : 0,
                   bb.old_left < bb.old_right ? bb.old_right : BB_W);
            framebuffer_barrier();
        } else {
            bb_sweep(t);
        }
    }
}

/* tools/look/film.c counts instructions for one frame. */
static void bb_cost(int moving) {
    if (!moving) {
        bb_shown = 0; /* from nothing */
        (void)look_frame();
        return;
    }
    bb.way = 1;
    bb.old_left = BB_W / 2 - 120, bb.old_right = BB_W / 2 + 200;
    bb_sweep(BB_SWEEP_MS / 2U);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void bb_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        bb_rect(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A lineup card under the lights: amber lamps along the top, the chosen line lit white. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 8;

    bb_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, BB_AMBER);
    bb_slab(x0, top, x1, bottom, r, BB_CARD);
    bb_rect(x0, top, x1 - x0, 56, BB_NIGHT);
    for (int x = x0 + 16; x < x1 - 12; x += 22) bb_slab(x, top + 50, x + 7, top + 57, 3, BB_AMBER);
    (void)bb_write(&bb_name, x0 + 26, (top + 30) + 9, v->title, BB_AMBER, 220);
    if (v->battery[0])
        (void)bb_write(&bb_small, x1 - 26 - bb_width(&bb_small, v->battery), (top + 30) + 6, v->battery, BB_GREY, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? BB_INK : BB_WHITE;
        if (lit) bb_rect(x0 + 18, mid - 21, x1 - x0 - 36, 42, BB_PAPER);
        if (row == v->light) {
            (void)bb_write(&bb_name, end - 10, (mid) + 9, ">", tone, 20), end -= 22;
            end -= bb_width(&bb_name, v->value);
            (void)bb_write(&bb_name, end, (mid) + 9, v->value, tone, 90);
            (void)bb_write(&bb_name, end - 20, (mid) + 9, "<", tone, 20), end -= 34;
        }
        (void)bb_write(&bb_name, x0 + 44, (mid) + 9, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = bb_write(&bb_small, x, (y) + 6, "A ", BB_AMBER, 40) + 8;
    x = bb_write(&bb_small, x, (y) + 6, v->open, BB_GREY, 130) + 24;
    x = bb_write(&bb_small, x, (y) + 6, "B ", BB_AMBER, 40) + 8;
    (void)bb_write(&bb_small, x, (y) + 6, v->back, BB_GREY, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(bb_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(bb_back);
    (void)bb_write(&bb_name, 360 - bb_width(&bb_name, goodbye_word) / 2, 250, goodbye_word, 0xffffffU, 600);
    goodbye_give(bb_back);
}
#endif
