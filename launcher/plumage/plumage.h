/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Plumage: puts on another menu's feathers. Draws a theme for ES-DE or for the
 * EmulationStation of Batocera, Knulli and ROCKNIX that tools/es-theme has turned
 * into finished pictures, letters and numbers (pack.h, docs/ES_THEMES.md). Built
 * only as a look (-DBIRD_LOOK, ../bird-look.h).
 *
 * The menu is the launcher's own. Home is the theme's page of systems with our
 * nine roots on it, a system's games are its page of games, and every other page
 * is that page with a plain list.
 *
 * A press shows in the next frame: the row moves at once, and a picture that is
 * not in memory follows when it is read. While nothing is pressed the pictures
 * beside the selection are read, one for each turn of the loop. At rest nothing
 * runs. */

#include "../xmbird/zones.generated.h"
#include "pack.h"

#define PLW 720
#define PLH 480
#define PL_MOVE_MS 180U
#define PL_FRAME_MS 16U
#define PL_NAME_REST_MS 1200U /* then a long name runs by, twice */
#define PL_VSYNC 0x40044620UL
#define PL_START "/opt/bird/theme/start.bird"
#define PL_CARD LIVE_STORAGE_ROOT "/bird-data/Bird/app-files/plumage/theme.bird"

static u32 pl_back[PLW * PLH] __attribute__((aligned(4096)));

static int pl_shown, pl_tried_card, pl_missing;
static int pl_missing_id[32];
static u32 pl_bad[128]; /* pictures that could not be read, until another page */
static u32 pl_ahead_at, pl_ahead_serial;
static int pl_background = -1; /* the last one that was there */
static u64 pl_next_ms, pl_name_ms;
static u32 pl_name_width;      /* how far a long name still has to run */
static struct {
    u32 place, row, count, view;
    int from, to;              /* where the rows are, in 1/256 */
    u64 started;
    int direction;
} pl_at = {.place = 0xffffffffU};
static struct { char zone[64]; u8 known, twelve; } pl_clock;

/* ---- pixels. A colour is AARRGGBB, a picture's are already multiplied by it ---- */

static inline u32 pl_over(u32 under, u32 light, u32 keep) {
    return light + ((((under & 0xff00ffU) * keep >> 8) & 0xff00ffU) | (((under & 0x00ff00U) * keep >> 8) & 0x00ff00U));
}
static inline u32 pl_part_of(u32 c, u32 share) { /* all four parts, share of 256 */
    return ((c & 0xff00ffU) * share >> 8 & 0xff00ffU) | ((c >> 8 & 0xff00ffU) * share & 0xff00ff00U);
}
static inline u32 pl_ready(u32 c) { /* a plain colour, multiplied */
    u32 a = c >> 24;
    return pl_part_of(c | 0xff000000U, a + (a >> 7));
}
static inline u32 pl_keep(u32 c) {
    u32 a = c >> 24;
    return 256U - a - (a >> 7);
}

static void pl_fill(int x, int y, int w, int h, int radius, u32 tone) {
    u32 light = pl_ready(tone), keep = pl_keep(tone);
    if (!(tone >> 24)) return;
    if (radius > PLH / 2) radius = PLH / 2;
    if (radius * 2 > w) radius = w / 2;
    if (radius * 2 > h) radius = h / 2;
    for (int row = 0; row < h; row++) {
        int in = 0, from, to, d = row < radius ? radius - row : row >= h - radius ? row - (h - radius) + 1 : 0;
        if (y + row < 0 || y + row >= PLH) continue;
        while (d && in < radius && (radius - in) * (radius - in) + d * d > radius * radius + radius) in++;
        from = x + in < 0 ? 0 : x + in;
        to = x + w - in > PLW ? PLW : x + w - in;
        for (u32 *out = pl_back + (y + row) * PLW + from, *end = pl_back + (y + row) * PLW + to; out < end; out++)
            *out = pl_over(*out, light, keep);
    }
}

/* A picture at its own size. */
static void pl_put(const struct pl_slot *slot, const struct pl_picture *p, int x, int y, u32 share) {
    const u8 *bytes = pl_bytes(slot);
    u32 w = p->w, h = p->h, strips = (h + PL_STRIP - 1U) / PL_STRIP;
    const u8 *index = bytes + strips * 1024U;
    int left = x < 0 ? -x : 0, right = x + (int)w > PLW ? PLW - x : (int)w;
    if (left >= right) return;
    for (u32 s = 0U; s < strips; s++) {
        const u32 *colors = (const u32 *)(const void *)(bytes + s * 1024U);
        u32 faint[256];
        if (share < 256U) {
            for (u32 i = 0U; i < 256U; i++) faint[i] = pl_part_of(colors[i], share);
            colors = faint;
        }
        for (u32 row = s * PL_STRIP; row < h && row < (s + 1U) * PL_STRIP; row++) {
            int at = y + (int)row;
            const u8 *in = index + row * w + left, *end = index + row * w + right;
            u32 *out;
            if (at < 0 || at >= PLH) continue;
            out = pl_back + at * PLW + x + left;
            if ((p->flags & 1U) && share >= 256U) {
                while (in + 4 <= end) {
                    out[0] = colors[in[0]], out[1] = colors[in[1]], out[2] = colors[in[2]], out[3] = colors[in[3]];
                    in += 4, out += 4;
                }
                while (in < end) *out++ = colors[*in++];
                continue;
            }
            for (; in < end; in++, out++) {
                u32 c = colors[*in];
                if (c >= 0xff000000U) *out = c;
                else if (c) *out = pl_over(*out, c, pl_keep(c));
            }
        }
    }
}

static u32 pl_between(u32 a, u32 b, u32 share) { return pl_part_of(a, 256U - share) + pl_part_of(b, share); }

/* The same at any size, for the moments a thing grows or shrinks. */
static void pl_put_scaled(const struct pl_slot *slot, const struct pl_picture *p, int x, int y, int w, int h, u32 share) {
    const u8 *bytes = pl_bytes(slot);
    u32 strips = (p->h + PL_STRIP - 1U) / PL_STRIP, step_x, step_y;
    const u8 *index = bytes + strips * 1024U;
    if (w == p->w && h == p->h) {
        pl_put(slot, p, x, y, share);
        return;
    }
    if (w <= 0 || h <= 0) return;
    step_x = ((u32)p->w << 16) / (u32)w, step_y = ((u32)p->h << 16) / (u32)h;
    for (int row = y < 0 ? -y : 0; row < h && y + row < PLH; row++) {
        u32 v = (u32)row * step_y, v0 = v >> 16, v1 = v0 + 1U < p->h ? v0 + 1U : v0, fy = v >> 8 & 255U;
        const u32 *c0 = (const u32 *)(const void *)(bytes + v0 / PL_STRIP * 1024U);
        const u32 *c1 = (const u32 *)(const void *)(bytes + v1 / PL_STRIP * 1024U);
        const u8 *i0 = index + v0 * p->w, *i1 = index + v1 * p->w;
        for (int column = x < 0 ? -x : 0; column < w && x + column < PLW; column++) {
            u32 u = (u32)column * step_x, u0 = u >> 16, u1 = u0 + 1U < p->w ? u0 + 1U : u0, fx = u >> 8 & 255U, c;
            u32 *out = pl_back + (y + row) * PLW + x + column;
            if (!(c0[i0[u0]] | c0[i0[u1]] | c1[i1[u0]] | c1[i1[u1]])) continue;
            c = pl_between(pl_between(c0[i0[u0]], c0[i0[u1]], fx), pl_between(c1[i1[u0]], c1[i1[u1]], fx), fy);
            if (share < 256U) c = pl_part_of(c, share);
            *out = pl_over(*out, c & 0xffffffU, pl_keep(c));
        }
    }
}

/* ---- letters ---- */

static const struct pl_font *pl_font_of(int id) {
    return &pl_fonts[id >= 0 && (u32)id < pl_pack.font_count ? id : 0];
}

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int pl_coded(const char *text) {
    for (; *text; text++)
        if (language_byte(*text)) return 1;
    return 0;
}
static int pl_old_scale(const struct pl_font *font) { return font->px >= 34 ? 4 : font->px >= 24 ? 3 : font->px >= 14 ? 2 : 1; }

/* One character of UTF-8, and past it. Broken bytes count one each. */
static const struct pl_glyph *pl_letter(const struct pl_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 : s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 c = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return &font->glyph['?' - 32];
        }
        c = c << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    return &font->glyph[c >= 32U && c < 127U ? c - 32U : c >= 160U && c < 256U ? c - 65U : c == 0x2019U ? 191U
                        : c == 0x2013U ? 192U : c == 0x2026U ? 193U : c == 0x2022U ? 194U : (u32)('?' - 32)];
}

static int pl_width(const struct pl_font *font, const char *text) {
    u32 width = 0U;
    if (pl_coded(text)) return (int)string_length(text) * 6 * pl_old_scale(font);
    while (*text) width += pl_letter(font, &text)->advance;
    return (int)((width + 8U) >> 4);
}

/* From x, on the baseline base, up to limit pixels, with three dots when it is
 * longer. from: pixels that have run by. end: where to stop reading, or 0. */
static int pl_say(const struct pl_font *font, int x, int base, const char *text, const char *end, u32 tone, int limit, int from) {
    u32 light = pl_ready(tone), alpha = tone >> 24;
    int pen = (x - from) * 16, stop = (x + limit) * 16, dots = 0;
    if (!alpha || limit <= 0) return x;
    if (pl_coded(text)) {
        int scale = pl_old_scale(font), top = base - (font->cap + 7 * scale) / 2;
        volatile u8 *display = fb;
        if (top < 0 || top + 8 * scale >= PLH || x < 0 || x >= PLW) return x;
        fb = (volatile u8 *)pl_back;
        draw_text_limited(x, top, text, scale, tone & 0xffffffU, (u32)((limit < PLW - x ? limit : PLW - x) / (6 * scale)));
        fb = display;
        return x + pl_width(font, text);
    }
    if (!from && !end && pl_width(font, text) > limit + 1) stop -= font->glyph[193].advance, dots = 1;
    while (*text && (!end || text < end)) {
        const struct pl_glyph *g = pl_letter(font, &text);
        int gx = (pen >> 4) + g->left, gy = base + g->top;
        if (pen + g->advance > stop + 16) break;
        if (pen >= x * 16 - 8)
            for (int row = gy < 0 ? -gy : 0; row < g->h && gy + row < PLH; row++) {
                const u8 *in = font->bits + g->at + row * g->w;
                u32 *out = pl_back + (gy + row) * PLW + gx;
                for (int column = gx < 0 ? -gx : 0; column < g->w && gx + column < PLW; column++) {
                    u32 c;
                    if (!in[column]) continue;
                    c = in[column] == 255U ? light : pl_part_of(light, in[column] + 1U);
                    out[column] = pl_over(out[column], c & 0xffffffU, pl_keep(c));
                }
            }
        pen += g->advance;
    }
    if (dots) (void)pl_say(font, (pen + 8) >> 4, base, "\xe2\x80\xa6", 0, tone, 200, 0);
    return (pen + 8) >> 4;
}

/* The menu's words are capitals, a theme's are as it says. */
static const char *pl_cased(const char *text, u32 letters, char *out, u32 size, int name) {
    static const char kept[][2][12] = {{"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"}, {"Hdmi", "HDMI"},
                                       {"Rgb", "RGB"}, {"Sd", "SD"}, {"Snes", "SNES"}, {"Psp", "PSP"}, {"Nes", "NES"}, {"Mame", "MAME"}, {"Msx", "MSX"},
                                       {"Dos", "DOS"}, {"Ii", "II"}, {"Iii", "III"}, {"Iv", "IV"}, {"Cd", "CD"}, {"Cps", "CPS"},
                                       {"Playstation", "PlayStation"}, {"Pc", "PC"}, {"Dc", "DC"}};
    u32 length = 0U;
    int first = 1, small = 0;
    if (pl_coded(text)) return text;
    for (const char *at = text; *at; at++)
        if (*at >= 'a' && *at <= 'z') small = 1;
    if (name && small && !letters) return text;
    for (; text[length] && length + 1U < size; length++) {
        char c = text[length];
        if (letters == 1U && c >= 'a' && c <= 'z') c = (char)(c - 32);
        if ((letters == 2U || (letters != 1U && !first && !small)) && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = c == ' ' || c == '&' || c == '/' || c == '(' || c == '-';
        out[length] = c;
    }
    out[length] = 0;
    if (letters == 1U || letters == 2U || small) return out;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') || (out[at + n] && out[at + n] != ' ')) continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* ---- the time, as in xmbird ---- */

struct pl_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct pl_date pl_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct pl_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long pl_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long pl_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = pl_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? pl_days((long)year + 1, 1, 1) : pl_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long pl_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = pl_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = pl_date_of(local).year;
    start = pl_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = pl_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void pl_read_clock(void) {
    char text[1024];
    long count;
    if (pl_clock.known || !look_may_animate()) return;
    pl_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(pl_clock.zone) && line[5 + n] > ' ') {
                pl_clock.zone[n] = line[5 + n];
                n++;
            }
            pl_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) pl_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct pl_date pl_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return pl_date_of((long)now.sec + pl_offset((long)now.sec));
}

/* ---- which page of the theme this is ---- */

static u32 pl_root(void) {
    u32 at = view == VIEW_MENU ? menu_page : view_node();
    if (view == VIEW_MENU && !menu_page) return menu_row_count ? menu_row[selection < menu_row_count ? selection : 0U] : 0U;
    while (at && menu_parent(at)) at = menu_parent(at);
    return at;
}

static const struct pl_place *pl_root_place(u32 root) {
    const char *key = root ? menu_node[root].key : 0;
    const struct pl_place *place = key && string_starts_with(key, "menu-") ? pl_place_named(pl_name("root:", key + 5)) : 0;
    return place ? place : pl_place_named(pl_name("any", ""));
}

static const struct pl_place *pl_system_place(u32 system) {
    const struct pl_place *place = pl_place_named(pl_name("sys:", catalog_system_name(system)));
    return place ? place : pl_place_named(pl_name("any", ""));
}

/* 0: a page of systems (Home and the systems), 1: a system's games, 2: a list. */
static u32 pl_kind(void) {
    if ((view == VIEW_MENU && !menu_page) || view == VIEW_SYSTEMS) return 0U;
    return view == VIEW_GAMES && active_system != ports_system(&catalog) ? 1U : 2U;
}

static u32 pl_system_on(u32 row) { return item_on_row(row) & ITEM_INDEX; }

static const struct pl_place *pl_place_of(u32 row) {
    if (view == VIEW_MENU && !menu_page) return pl_root_place(row < menu_row_count ? menu_row[row] : 0U);
    if (view == VIEW_SYSTEMS) return row < current_count() ? pl_system_place(pl_system_on(row)) : pl_root_place(MENU_NODE_PLAY);
    if (view == VIEW_GAMES) return pl_system_place(active_system);
    return pl_root_place(pl_root());
}

static const int *pl_primary(const int (*ops)[PL_OP], u32 count) {
    for (u32 i = 0U; i < count; i++)
        if (ops[i][0] >= PL_LIST && ops[i][0] <= PL_GRID) return ops[i];
    return 0;
}

static const int *pl_current_primary(void) {
    u32 count;
    const int (*ops)[PL_OP] = pl_screen(pl_place_of(selection), pl_kind(), &count);
    return ops ? pl_primary(ops, count) : 0;
}

/* The D-pad: along a row, about a grid, by pages in a list. */
static int look_move(u32 code, int *direction, u32 *steps) {
    const int *p;
    u32 count = current_count(), step = 1U;
    if (!pl_pack.place_count || view == VIEW_ADD) return 0;
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT && code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) return 0;
    if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING && (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT)) return 0;
    p = pl_current_primary();
    if (!p) return 0;
    *direction = code == BTN_DPAD_LEFT || code == BTN_DPAD_UP ? -1 : 1;
    if (p[0] == PL_GRID && (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN)) {
        step = p[18] > 0 && p[18] < 64 ? (u32)p[18] : 1U;
        if (*direction < 0 && selection < step) step = 0U;
        else if (*direction > 0 && selection + step >= count) step = selection / step == (count ? count - 1U : 0U) / step ? 0U : count - 1U - selection;
    }
    if (p[0] == PL_LIST && (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT)) {
        step = p[13] > 1 && p[13] < 64 ? (u32)p[13] - 1U : 1U;
        if (*direction < 0 && step > selection) step = selection;
        if (*direction > 0 && selection + step >= count) step = count ? count - 1U - selection : 0U;
    }
    *steps = step;
    return 1;
}
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

/* ---- pictures ---- */

static struct pl_slot *pl_get(int id) {
    struct pl_slot *slot = pl_picture_of(id, pl_pack.map != 0);
    if (!slot && id >= 0 && (u32)id < pl_pack.pic_count && (u32)id / 32U < 128U &&
        !(pl_bad[id / 32] >> (id % 32) & 1U) && (u32)pl_missing < sizeof(pl_missing_id) / sizeof(pl_missing_id[0]))
        pl_missing_id[pl_missing++] = id;
    return slot;
}

static void pl_draw(int id, int x, int y, u32 share) {
    const struct pl_slot *slot = pl_get(id);
    if (slot) pl_put(slot, &pl_pack.pics[id], x, y, share);
}

/* A game's one picture, made once for the size it is shown at. fit: 0 inside,
 * 1 over all of the box, 2 stretched. 0: none, or not read yet (pl_game_wait). */
static int pl_game_wait;
static u32 pl_game_wanted, pl_game_box[3];
static const struct pl_slot *pl_game_picture(u32 item, int w, int h, int fit, int load) {
    static u8 blocks[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / 2U];
    static u32 plain[(PICTURE_MAX_WIDTH + 4U) * (PICTURE_MAX_HEIGHT + 4U)];
    struct pl_slot *slot;
    u32 gw, gh, key = PL_GAME | (u32)fit << 28 | item, *out;
    int to_w, to_h, from_x = 0, from_y = 0, use_w, use_h;
    if (item >= ITEM_MEDIA || w > PLW || h > PLH || (w <= 0 && h <= 0)) return 0;
    slot = pl_find(key, (u32)w, (u32)h);
    if (slot) {
        slot->used = pl_serial;
        return pl_bytes(slot)[0] ? slot : 0;
    }
    if (!load) {
        if (!pl_game_wait) pl_game_wanted = item, pl_game_box[0] = (u32)w, pl_game_box[1] = (u32)h, pl_game_box[2] = (u32)fit;
        pl_game_wait = 1;
        return 0;
    }
    gw = gh = 0U;
    if (!pictures_installed || pictures_mode >= PICTURES_OFF || !look_read_picture(item, 0, blocks, &gw, &gh) || !gw || !gh) {
        slot = pl_room(key, 16U); /* remembered, so it is asked for once */
        if (slot) slot->w = (u32)w, slot->h = (u32)h, __builtin_memset(pl_bytes(slot), 0, 16U);
        return 0;
    }
    pl_reads++, pl_read_bytes += art_bytes(gw, gh);
    art_draw(plain, (gw + 3U) & ~3U, blocks, gw, gh);
    use_w = (int)gw, use_h = (int)gh, to_w = w, to_h = h;
    if (fit == 0 || w <= 0 || h <= 0) {
        to_h = w > 0 ? w * use_h / use_w : h;
        to_w = w;
        if (h > 0 && (w <= 0 || to_h > h)) to_h = h, to_w = h * use_w / use_h;
    } else if (fit == 1) {
        if (use_w * h > use_h * w) use_w = use_h * w / h;
        else use_h = use_w * h / w;
        from_x = ((int)gw - use_w) / 2, from_y = ((int)gh - use_h) / 2;
    }
    if (to_w <= 0 || to_h <= 0 || to_w > PLW || to_h > PLH || use_w <= 0 || use_h <= 0) return 0;
    slot = pl_room(key, 16U + (u32)to_w * (u32)to_h * 4U);
    if (!slot) return 0;
    slot->w = (u32)w, slot->h = (u32)h;
    ((u32 *)(void *)pl_bytes(slot))[0] = 1U, ((u32 *)(void *)pl_bytes(slot))[1] = (u32)to_w, ((u32 *)(void *)pl_bytes(slot))[2] = (u32)to_h;
    out = (u32 *)(void *)pl_bytes(slot) + 4;
    /* Halved first when it gets much smaller, then between four points. */
    u32 stride = (gw + 3U) & ~3U;
    while (use_w >= to_w * 2 && use_h >= to_h * 2) {
        for (int y = 0; y < use_h / 2; y++)
            for (int x = 0; x < use_w / 2; x++) {
                const u32 *a = plain + (u32)(from_y + y * 2) * stride + from_x + x * 2;
                plain[(u32)y * stride + (u32)x] = pl_between(pl_between(a[0], a[1], 128U), pl_between(a[stride], a[stride + 1U], 128U), 128U);
            }
        use_w /= 2, use_h /= 2, from_x = from_y = 0;
    }
    for (int y = 0; y < to_h; y++) {
        u32 v = (u32)y * (((u32)use_h << 16) / (u32)to_h), v0 = v >> 16, v1 = v0 + 1U < (u32)use_h ? v0 + 1U : v0;
        const u32 *a = plain + ((u32)from_y + v0) * stride + from_x, *b = plain + ((u32)from_y + v1) * stride + from_x;
        u32 step = ((u32)use_w << 16) / (u32)to_w;
        for (int x = 0; x < to_w; x++) {
            u32 u = (u32)x * step, u0 = u >> 16, u1 = u0 + 1U < (u32)use_w ? u0 + 1U : u0, fx = u >> 8 & 255U;
            *out++ = pl_between(pl_between(a[u0], a[u1], fx), pl_between(b[u0], b[u1], fx), v >> 8 & 255U) | 0xff000000U;
        }
    }
    return slot;
}

/* Inside a box, its corners round. zoom: 256 is its own size. */
static void pl_put_game(const struct pl_slot *slot, int cx, int cy, int zoom, int radius, u32 share) {
    const u32 *head = (const u32 *)(const void *)pl_bytes(slot), *in = head + 4;
    int own_w = (int)head[1], own_h = (int)head[2], w = own_w * zoom / 256, h = own_h * zoom / 256, x = cx - w / 2, y = cy - h / 2;
    if (w <= 0 || h <= 0) return;
    if (radius * 2 > w) radius = w / 2;
    if (radius * 2 > h) radius = h / 2;
    for (int row = y < 0 ? -y : 0; row < h && y + row < PLH; row++) {
        int d = row < radius ? radius - row : row >= h - radius ? row - (h - radius) + 1 : 0, inset = 0, from, to;
        const u32 *line = in + (row * own_h / h) * own_w;
        u32 *out = pl_back + (y + row) * PLW;
        while (d && inset < radius && (radius - inset) * (radius - inset) + d * d > radius * radius + radius) inset++;
        from = inset < -x ? -x : inset, to = w - inset > PLW - x ? PLW - x : w - inset;
        if (w == own_w && share >= 256U) {
            for (int c = from; c < to; c++) out[x + c] = line[c];
            continue;
        }
        for (int c = from; c < to; c++) {
            u32 p = pl_part_of(line[c * own_w / w], share);
            out[x + c] = share >= 256U ? line[c * own_w / w] : pl_over(out[x + c], p & 0xffffffU, 256U - share);
        }
    }
}

/* ---- the parts of a page ---- */

struct pl_words { char label[128], value[72]; };

/* What a row says, and the value a setting has. */
static const char *pl_row(u32 item, u32 letters, struct pl_words *w, const char **value) {
    const char *name = item_name(item), *text;
    *value = 0;
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
            if (text[0]) {
                name = node->label;
                text += string_length(name) < string_length(text) ? string_length(name) : 0U;
                while (*text == ' ') text++;
                *value = pl_cased(text, letters, w->value, sizeof(w->value), 0);
            }
        }
        return pl_cased(name, letters, w->label, sizeof(w->label), 0);
    }
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY && !letters) {
        for (text = name; *text; text++)
            if (*text == ' ') return pl_cased(name, 0U, w->label, sizeof(w->label), 0);
        return string_length(name) > 6U ? pl_cased(name, 0U, w->label, sizeof(w->label), 0) : name;
    }
    return pl_cased(name, letters, w->label, sizeof(w->label), 1);
}

/* The base line of one line of text in a box of this height. */
static int pl_base(const struct pl_font *font, int y, int h) { return y + (h + font->cap) / 2; }

static int pl_name_from(int width, int limit) {
    u32 since, way = (u32)(width - limit + 24), turn;
    if (width <= limit) return 0;
    pl_name_width = way;
    since = (u32)(boot_ms() - pl_name_ms);
    turn = PL_NAME_REST_MS * 2U + way * 20U;
    if (since >= turn * 2U) return 0;
    since %= turn;
    if (since < PL_NAME_REST_MS) return 0;
    since = (since - PL_NAME_REST_MS) / 20U;
    return (int)(since < way ? since : way);
}

static void pl_list(const int *o) {
    const struct pl_font *font = pl_font_of(o[6]);
    int count = (int)current_count(), rows = o[13] > 0 && o[13] < 64 ? o[13] : 1, entry = o[12] > 64 ? o[12] : 64;
    int first = (int)selection - rows / 2;
    if (first > count - rows) first = count - rows;
    if (first < 0) first = 0;
    if (!count) {
        if (view != VIEW_MENU) {
            struct pl_words w;
            (void)pl_say(font, o[2] + o[14], pl_base(font, o[3], entry >> 4), pl_cased(menu_word[WORD_LOADING], (u32)o[11], w.label, sizeof(w.label), 0), 0, (u32)o[7], o[4], 0);
        }
        return;
    }
    for (int pass = 0; pass < 2; pass++) /* the lit one is under every name */
        for (int i = first; i < first + rows && i < count; i++) {
            struct pl_words w;
            const char *value, *name;
            u32 item = item_on_row((u32)i), tone;
            int lit = i == (int)selection, y = o[3] + ((i - first) * entry >> 4), h = entry >> 4, limit = o[4] - 2 * o[14], x, width, right, more;
            if ((pass == 0) != lit) continue;
            if (lit && o[15] >= 0) pl_draw(o[15], o[2] + o[16] + ((u32)o[15] < pl_pack.pic_count ? pl_pack.pics[o[15]].x : 0), y + o[17] + ((u32)o[15] < pl_pack.pic_count ? pl_pack.pics[o[15]].y : 0), 256U);
            name = pl_row(item, (u32)o[11], &w, &value);
            more = item >= ITEM_NODE;
            tone = (u32)(lit ? more && item < ITEM_SYSTEM ? o[10] : o[10] : o[7]);
            if (view == VIEW_MENU && row_is_muted((u32)i)) tone = (tone & 0xffffffU) | (tone >> 24) / 3U << 24;
            right = o[2] + o[4] - o[14];
            x = o[2] + o[14];
            if (value) {
                int wide = pl_width(font, value), marks = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
                int room = o[4] / 2;
                if (wide > room) wide = room;
                right -= wide + (marks ? font->px * 3 / 4 : 0);
                limit = right - x - font->px;
            } else if (view != VIEW_FAVORITES && is_item_favorite(item)) limit -= font->px;
            width = pl_width(font, name);
            if (!value && width < limit) x += o[9] == 1 ? (limit - width) / 2 : o[9] == 2 ? limit - width : 0;
            if (lit && (u32)o[19] >> 24)
                pl_fill(x - o[20], y + (h - o[18]) / 2, (value ? o[2] + o[4] - o[14] - x : width < limit ? width : limit) + o[20] + o[21], o[18], o[22], (u32)o[19]);
            int end = pl_say(font, x, pl_base(font, y, h), name, 0, tone, limit, lit ? pl_name_from(width, limit) : 0);
            if (value) {
                int marks = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
                int stop = pl_say(font, right, pl_base(font, y, h), value, 0, tone, o[4] / 2, 0);
                if (marks) {
                    (void)pl_say(font, right - font->px * 3 / 4, pl_base(font, y, h), "<", 0, tone, font->px, 0);
                    (void)pl_say(font, stop + font->px / 6, pl_base(font, y, h), ">", 0, tone, font->px, 0);
                }
            } else if (view != VIEW_FAVORITES && is_item_favorite(item))
                (void)pl_say(font, end + font->px / 4, pl_base(font, y, h), "\xe2\x80\xa2", 0, tone, font->px, 0);
        }
}

/* How far a movement has come, 0 to 256, quick at first. */
static int pl_eased(u64 now) {
    u32 t = (u32)(now - pl_at.started), left;
    if (t >= PL_MOVE_MS) return 256;
    left = 256U - t * 256U / PL_MOVE_MS;
    return 256 - (int)(left * left * left >> 16);
}

/* One entry of a row or a grid. near: 256 is the chosen one, 0 any other. */
static void pl_entry(const int *o, u32 row, int cx, int cy, int near) {
    int scale = o[12], share = o[13] + (256 - o[13]) * near / 256, size = 256 + (scale - 256) * near / 256; /* of an entry's plain size */
    u32 item = item_on_row(row);
    int w = o[9] * size >> 12, h = o[10] * size >> 12;
    if (share > 256) share = 256;
    if (view == VIEW_MENU && row_is_muted(row)) share /= 2;
    if (pl_kind() == 0U) {
        const struct pl_place *place = pl_place_of(row);
        int id = place ? place->item[near >= 128] : -1, made = near >= 128 ? scale : 256;
        const struct pl_picture *p;
        const struct pl_slot *slot;
        if (place && id >= 0 && (u32)id < pl_pack.pic_count && (pl_pack.pics[id].flags & 2U) && item >= ITEM_NODE && item < ITEM_SYSTEM) {
            /* Its name is painted in English. */
            const char *label = item_name(item);
            if (label && pl_coded(label)) {
                const struct pl_font *font = pl_font_of(o[6]);
                int wide = pl_width(font, label);
                (void)pl_say(font, cx - wide / 2, cy + font->cap / 2, label, 0, (u32)o[near >= 128 ? 8 : 7], wide + 4, 0);
                return;
            }
        }
        slot = pl_get(id);
        if (!slot && place) { /* the other size of it is better than nothing */
            id = place->item[near < 128], made = near < 128 ? scale : 256;
            slot = pl_picture_of(id, 0);
        }
        if (slot && made > 0) {
            int full_w = o[9] * made >> 12, full_h = o[10] * made >> 12;
            p = &pl_pack.pics[id];
            if (size == made) pl_put(slot, p, cx - full_w / 2 + p->x, cy - full_h / 2 + p->y, (u32)share);
            else pl_put_scaled(slot, p, cx + (p->x - full_w / 2) * size / made, cy + (p->y - full_h / 2) * size / made, p->w * size / made, p->h * size / made, (u32)share);
            return;
        }
    } else {
        int big = scale > 256 ? scale : 256, full_w = o[9] * big >> 12, full_h = o[10] * big >> 12;
        const struct pl_slot *slot;
        if ((u32)o[26] >> 24) pl_fill(cx - w / 2, cy - h / 2, w, h, o[24], (u32)o[26]);
        slot = item < ITEM_MEDIA ? pl_game_picture(item, full_w < PLW ? full_w : PLW, full_h < PLH ? full_h : PLH, o[25], 0) : 0;
        if (slot) {
            pl_put_game(slot, cx, cy, size * 256 / big, o[24] * size / 256, (u32)share);
            return;
        }
    }
    {   /* no picture: its name, on a card so that it stands on anything */
        struct pl_words words;
        const struct pl_font *font = pl_font_of(o[6]);
        const char *value, *name = pl_row(item, (u32)o[11], &words, &value), *end = name, *next;
        u32 tone = (u32)o[near >= 128 ? 8 : 7];
        int lines = 0, line = font->px * 5 / 4, y;
        if (!((u32)o[26] >> 24) && pl_kind()) {
            pl_fill(cx - w / 2 + 2, cy - h / 2 + 2, w - 4, h - 4, 6, near >= 128 ? 0xe0303038U : 0xb0202026U);
            tone = 0xfff0f0f0U;
        }
        tone = (tone & 0xffffffU) | (u32)((int)(tone >> 24) * share / 256) << 24;
        for (y = cy - (pl_width(font, name) > w - 12 ? line : line / 2); *name && lines < 2; name = end, lines++, y += line) {
            int wide = 0, seen;
            while (*name == ' ') name++;
            for (next = name; *next;) { /* as many words as fit */
                const char *stop = next;
                u32 total = 0U;
                while (*stop == ' ') stop++;
                while (*stop && *stop != ' ') stop++;
                for (const char *at = name; at < stop;) total += pl_letter(font, &at)->advance;
                seen = (int)(total >> 4);
                if (seen > w - 12 && next != name) break;
                next = stop, wide = seen;
                if (seen > w - 12) break;
            }
            end = next;
            if (wide > w - 12) wide = w - 12;
            if (pl_coded(name)) end = name + string_length(name), wide = pl_width(font, name) < w ? pl_width(font, name) : w;
            (void)pl_say(font, cx - wide / 2, pl_base(font, y, line), name, *end ? end : 0, tone, wide + 1, 0);
        }
    }
}

static void pl_carousel(const int *o, int cam) {
    int count = (int)current_count(), middle, reach = o[23] > 0 && o[23] < 16 ? o[23] : 3, vertical = o[1];
    int step = o[14], item = vertical ? o[10] : o[9], cross = vertical ? o[9] : o[10], room = vertical ? o[4] : o[5];
    if (!count || step <= 0) return;
    middle = (cam + 128) >> 8;
    for (int n = reach * 2; n >= 0; n--) { /* the outer ones first, the middle one on top */
        int side = n & 1 ? -(n + 1) / 2 : n / 2, i, rel, near, along, across, size, row, w, h;
        if (o[22] == 1) side = reach - n;
        if (o[22] == 2) side = n - reach;
        i = middle + side, rel = i * 256 - cam;
        near = rel < 0 ? 256 + rel : 256 - rel;
        if (near < 0) near = 0;
        if (count == 1 && side) continue;
        row = i % count;
        if (row < 0) row += count;
        size = 256 + (o[12] - 256) * near / 256;
        /* In sixteenths. Beside the chosen one the others make room. */
        along = ((vertical ? o[5] : o[4]) << 4) / 2 + rel * step / 256 + (vertical ? o[17] : o[16]);
        along += (rel < 0 ? -o[20] : o[21]) * (rel <= -256 || rel >= 256 ? 256 : 256 - near) / 256;
        along += (vertical ? o[19] : o[18]) * near / 256;
        w = (int)((s64)cross * size / 256);
        across = o[15] == 0 ? w / 2 : o[15] == 2 ? (room << 4) - w / 2 : (room << 4) / 2;
        across += (vertical ? o[16] : o[17]) + (vertical ? o[18] : o[19]) * near / 256;
        h = (int)((s64)item * size / 256);
        if (along + h / 2 < 0 || along - h / 2 > (vertical ? o[5] : o[4]) << 4) {
            if (o[2] > 0 || o[4] < PLW || vertical) continue;
        }
        if (vertical) pl_entry(o, (u32)row, o[2] + (across >> 4), o[3] + (along >> 4), near);
        else pl_entry(o, (u32)row, o[2] + (along >> 4), o[3] + (across >> 4), near);
    }
}

static void pl_grid(const int *o, int cam) {
    int count = (int)current_count(), columns = o[18] > 0 && o[18] < 32 ? o[18] : 1, rows = o[19] >> 8;
    int lit = (int)selection / columns, last = (count - 1) / columns, first;
    int step = (o[10] + o[15]) > 16 ? o[10] + o[15] : 16;
    if (rows < 1) rows = 1;
    if (!count) return;
    first = lit - (rows - 1) / 2;
    if (first > last - rows + 1) first = last - rows + 1;
    if (first < 0) first = 0;
    for (int pass = 0; pass < 2; pass++)
        for (int i = (first > 0 ? first - 1 : 0) * columns; i < count && i < (first + rows + 1) * columns; i++) {
            int near = i == (int)selection ? 128 + pl_eased(boot_ms()) / 2 : 0;
            int x = o[2] + ((o[16] + o[9] / 2 + i % columns * (o[9] + o[14])) >> 4);
            int y = o[3] + ((o[17] + o[10] / 2 + (i / columns - first) * step) >> 4);
            if ((near == 0) == pass) continue;
            if (y + (o[10] >> 5) > o[3] + o[5] + 8 && o[19] % 256 == 0) continue;
            if (y - (o[10] >> 5) < o[3] - 8 && (o[19] % 256 == 0 || y + (o[10] >> 5) <= o[3])) continue;
            if (near && o[20] >= 0 && (u32)o[20] < pl_pack.pic_count && o[21] < 2) pl_draw(o[20], x - o[22] / 2 + pl_pack.pics[o[20]].x, y - o[23] / 2 + pl_pack.pics[o[20]].y, 256U);
            pl_entry(o, (u32)i, x, y, near);
            if (near && o[20] >= 0 && (u32)o[20] < pl_pack.pic_count && o[21] >= 2) pl_draw(o[20], x - o[22] / 2 + pl_pack.pics[o[20]].x, y - o[23] / 2 + pl_pack.pics[o[20]].y, 256U);
        }
    (void)cam;
}

/* What a text that changes says now. Empty: nothing is drawn. */
static const char *pl_bound(int bind, char *out, u32 size, u32 letters) {
    u32 item = current_count() ? item_on_row(selection) : ITEM_NONE, n = 0U;
    int game = item < ITEM_MEDIA && pl_kind() != 0U, known = game && picture_item == item && picture_has_about;
    struct pl_words w;
    const char *text = 0, *value;
    out[0] = 0;
    switch (bind) {
    case 1: if (game) text = pl_row(item, letters, &w, &value); break;
    case 2:
        if (view == VIEW_SYSTEMS || (view == VIEW_MENU && !menu_page)) text = current_count() ? pl_row(item, letters, &w, &value) : 0;
        else if (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) text = view == VIEW_GAMES ? pl_row(ITEM_SYSTEM | active_system, letters, &w, &value) : pl_cased(menu_node[pl_root()].label, letters, w.label, sizeof(w.label), 0);
        else if (view == VIEW_COLLECTION) text = open_name;
        else { u32 node = view == VIEW_MENU ? menu_page : view_node(); text = pl_cased(menu_node[node].label, letters, w.label, sizeof(w.label), 0); }
        break;
    case 3: case 4:
        if (view == VIEW_SYSTEMS && current_count()) n = catalog_system_entry_count(pl_system_on(selection));
        else if (view == VIEW_MENU && !menu_page && pl_root() == MENU_NODE_PLAY) n = catalog.entry_count;
        else if (view == VIEW_GAMES) n = current_count();
        else return out;
        n = append_number(out, 0U, n);
        if (bind == 3) (void)append_text(out, n, n == 1U && out[0] == '1' ? " game" : " games");
        return out;
    case 5:
        text = known && picture_about.text[0] ? picture_about.text : selected_note();
        if (text && text != picture_about.text) { /* a sentence of the menu's own */
            u32 i = 0U;
            if (pl_coded(text)) break;
            for (; text[i] && i + 1U < size; i++) out[i] = i && text[i] >= 'A' && text[i] <= 'Z' ? (char)(text[i] + 32) : text[i];
            out[i] = 0;
            return out;
        }
        break;
    case 6: text = known ? picture_about.developer : 0; break;
    case 7: text = known ? picture_about.publisher[0] ? picture_about.publisher : picture_about.developer : 0; break;
    case 8: text = known ? picture_about.genre : 0; break;
    case 9: if (known && picture_about.players) (void)append_number(out, 0U, picture_about.players); return out;
    case 10: if (known && picture_about.year) (void)append_number(out, 0U, picture_about.year); return out;
    case 11: if (game) text = pl_row(ITEM_SYSTEM | catalog_entry_system(item), letters, &w, &value); break;
    case 12:
        if (!current_count() || !pl_kind()) return out;
        n = append_number(out, 0U, selection + 1U);
        n = append_text(out, n, " / ");
        (void)append_number(out, n, current_count());
        return out;
    default: break;
    }
    if (text) {
        u32 i = 0U;
        for (; text[i] && i + 1U < size; i++) out[i] = text[i];
        out[i] = 0;
    }
    return out;
}

static void pl_text(const int *o) {
    char text[440];
    const struct pl_font *font = pl_font_of(o[6]);
    const char *at = pl_bound(o[1], text, sizeof(text), (u32)o[11]);
    const char *starts[12];
    int lines = 0, line = o[8] > 4 ? o[8] : 4, w = o[4], h = o[5], x, y, wide = 0, most;
    if (!*at) return;
    most = h > 0 ? (h + line * 3 / 10) / line : w > 0 ? 12 : 1;
    if (most < 1 || o[18]) most = 1;
    if (most > 11) most = 11;
    if (w <= 0) wide = pl_width(font, at);
    x = o[2] - (int)(o[16] * (s64)(w > 0 ? w : wide) / 256);
    starts[0] = at;
    if (most == 1 || pl_coded(at)) {
        starts[1] = 0, lines = 1;
    } else {
        while (lines < most && *at) {
            const char *word = at, *fits = at;
            u32 total = 0U;
            starts[lines] = at;
            while (*word) {
                const char *stop = word;
                while (*stop == ' ') total += pl_letter(font, &stop)->advance;
                while (*stop && *stop != ' ') total += pl_letter(font, &stop)->advance;
                if ((int)(total >> 4) > w && fits != at) break;
                fits = word = stop;
            }
            at = fits;
            while (*at == ' ') at++;
            lines++;
        }
        starts[lines] = at;
    }
    if (h <= 0) h = lines * line;
    y = o[3] - (int)(o[17] * (s64)h / 256);
    if ((u32)o[12] >> 24) pl_fill(x - o[13], y, (w > 0 ? w : wide) + o[13] + o[14], h, o[15], (u32)o[12]);
    y += o[10] == 0 ? 0 : o[10] == 2 ? h - lines * line : (h - lines * line) / 2;
    for (int i = 0; i < lines; i++, y += line) {
        const char *end = starts[1] && i + 1 < lines ? starts[i + 1] : 0;
        int room = w > 0 ? w : wide + 1, own;
        if (end) while (end > starts[i] && end[-1] == ' ') end--;
        if (end) {
            u32 total = 0U;
            for (const char *c = starts[i]; c < end;) total += pl_letter(font, &c)->advance;
            own = (int)(total >> 4);
        } else own = pl_width(font, starts[i]);
        if (own > room) own = room;
        (void)pl_say(font, x + (o[9] == 1 ? (room - own) / 2 : o[9] == 2 ? room - own : 0), pl_base(font, y, line), starts[i], end, (u32)o[7], room, 0);
    }
}

static void pl_game_box_op(const int *o) {
    const struct pl_slot *slot;
    const u32 *head;
    int w, h;
    u32 item = current_count() ? item_on_row(selection) : ITEM_NONE;
    if (pl_kind() == 0U || item >= ITEM_MEDIA) return;
    slot = pl_game_picture(item, o[4], o[5], o[1], 0);
    if (!slot) return;
    head = (const u32 *)(const void *)pl_bytes(slot);
    w = (int)head[1], h = (int)head[2];
    pl_put_game(slot, o[2] + (int)(o[16] * (s64)(o[4] - w) / 256) + w / 2, o[3] + (int)(o[17] * (s64)(o[5] - h) / 256) + h / 2, 256, o[6], (u32)o[7] + 1U);
}

/* A round button with its letter cut out. */
static void pl_button(const struct pl_font *font, int x, int y, int size, char letter, u32 tone) {
    char text[2] = {letter, 0};
    u32 c = tone, light = ((c >> 16 & 255U) * 3U + (c >> 8 & 255U) * 6U + (c & 255U)) / 10U;
    pl_fill(x, y, size, size, size / 2, tone);
    (void)pl_say(font, x + (size - pl_width(font, text)) / 2, pl_base(font, y, size), text, 0, (light > 110U ? 0x101014U : 0xffffffU) | (tone & 0xff000000U), size, 0);
}

static void pl_help(const int *o) {
    const struct pl_font *font = pl_font_of(o[6]);
    struct { char button; const char *word; char text[32]; } entry[5];
    int count = 0, wide = 0, high = o[10] > font->px ? o[10] : font->px, size = high * 5 / 4, x, y;
    const char *action = selected_action();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        entry[count++] = (__typeof__(entry[0])){'A', menu_word[WORD_REPLACE], ""};
        entry[count++] = (__typeof__(entry[0])){'B', menu_word[WORD_KEEP], ""};
    } else {
        if (action) entry[count++] = (__typeof__(entry[0])){'A', action, ""};
        if (view != VIEW_MENU || menu_page) entry[count++] = (__typeof__(entry[0])){'B', menu_word[WORD_BACK], ""};
        if (selected_can_be_favorite()) entry[count++] = (__typeof__(entry[0])){'Y', menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO], ""};
        if (random_scope() != RANDOM_NONE && count < 3) entry[count++] = (__typeof__(entry[0])){'X', menu_word[WORD_RANDOM], ""};
    }
    if (!count) return;
    for (int i = 0; i < count; i++) {
        entry[i].word = pl_cased(entry[i].word, (u32)o[11], entry[i].text, sizeof(entry[i].text), 0);
        wide += size + o[19] + pl_width(font, entry[i].word) + (i ? o[18] : 0);
    }
    x = o[2] - (int)(o[16] * (s64)wide / 256), y = o[3] - (int)(o[17] * (s64)size / 256);
    if (x + wide > PLW - 4) x = PLW - 4 - wide;
    if (y + size > PLH - 2) y = PLH - 2 - size;
    if ((u32)o[12] >> 24) pl_fill(x - o[13], y - o[20], wide + o[13] + o[14], size + o[20] + o[21], o[15], (u32)o[12]);
    for (int i = 0; i < count; i++) {
        pl_button(font, x, y, size, entry[i].button, (u32)o[8]);
        x = pl_say(font, x + size + o[19], pl_base(font, y, size), entry[i].word, 0, (u32)o[7], 300, 0) + o[18];
    }
}

static void pl_hour(const int *o) {
    char text[16];
    const struct pl_font *font = pl_font_of(o[6]);
    struct pl_date now = pl_now();
    u32 hour = pl_clock.twelve ? now.hour % 12U ? now.hour % 12U : 12U : now.hour, n = 0U;
    int wide, high = o[5] > 0 ? o[5] : font->px, x, y;
    if (hour < 10U && !pl_clock.twelve) text[n++] = '0';
    n = append_number(text, n, hour);
    text[n++] = ':';
    if (now.minute < 10U) text[n++] = '0';
    (void)append_number(text, n, now.minute);
    wide = pl_width(font, text);
    x = o[2] - (int)(o[16] * (s64)(o[4] > 0 ? o[4] : wide) / 256), y = o[3] - (int)(o[17] * (s64)high / 256);
    if (o[4] > 0) x += o[9] == 1 ? (o[4] - wide) / 2 : o[9] == 2 ? o[4] - wide : 0;
    if ((u32)o[12] >> 24) pl_fill(x - o[13], y - o[20], wide + o[13] + o[14], high + o[20] + o[21], o[15], (u32)o[12]);
    (void)pl_say(font, x, pl_base(font, y, high), text, 0, (u32)o[7], wide + 4, 0);
}

static void pl_battery(const int *o) {
    char text[8];
    const struct pl_font *font = pl_font_of(o[6]);
    int high = o[10] > 8 ? o[10] : 8, body = high * 3 / 2, line = high > 20 ? 2 : 1, tall = high * 3 / 5, wide, x, y, top;
    u32 tone = (u32)o[7], n;
    if (battery_percent < 0 || battery_percent > 100) return;
    n = append_number(text, 0U, (u32)battery_percent);
    text[n++] = '%', text[n] = 0;
    wide = body + line * 2 + o[18] + pl_width(font, text);
    x = o[2] - (int)(o[16] * (s64)wide / 256), y = o[3] - (int)(o[17] * (s64)high / 256);
    if ((u32)o[12] >> 24) pl_fill(x - o[13], y - o[20], wide + o[13] + o[14], high + o[20] + o[21], o[15], (u32)o[12]);
    top = y + (high - tall) / 2;
    pl_fill(x, top, body, line, 0, tone), pl_fill(x, top + tall - line, body, line, 0, tone);
    pl_fill(x, top + line, line, tall - 2 * line, 0, tone), pl_fill(x + body - line, top + line, line, tall - 2 * line, 0, tone);
    pl_fill(x + body, top + tall / 3, line * 2, tall - tall / 3 * 2, 0, tone);
    pl_fill(x + line * 2, top + line * 2, (body - line * 4) * battery_percent / 100, tall - line * 4, 0, charging_state == 1 ? 0xff60c060U : tone);
    (void)pl_say(font, x + body + line * 2 + o[18], pl_base(font, y, high), text, 0, tone, 90, 0);
}

/* ---- pages a theme knows nothing of, on its background ---- */

static const struct pl_font *pl_plain(void) { return &pl_fonts[pl_pack.plain]; }

static void pl_line(int x, int y, int w, const char *text, int lit, int center) {
    const struct pl_font *font = pl_plain();
    int wide = pl_width(font, text);
    if (lit) pl_fill(x, y, w, 34, 6, 0xe8f0f0f0U);
    if (wide > w - 20) wide = w - 20;
    (void)pl_say(font, center ? x + (w - wide) / 2 : x + 10, pl_base(font, y, 34), text, 0, lit ? 0xff101014U : 0xffe8e8e8U, w - 20, 0);
}

static void pl_add_page(void) {
    struct pl_words w;
    const char *value;
    u32 count = add_rows(), first = selection > 8U ? selection - 8U : 0U;
    pl_line(60, 36, 600, pl_row(add_item, 0U, &w, &value), 0, 1);
    for (u32 i = first; i < count && i < first + 9U; i++) {
        int y = 84 + (int)(i - first) * 38;
        pl_line(180, y, 360, pl_row(item_on_row(i), 0U, &w, &value), i == selection, 0);
        if (add_row_is_member(i)) pl_fill(512, y + 11, 12, 12, 6, i == selection ? 0xff101014U : 0xffe8e8e8U);
    }
}

static void pl_choices_page(void) {
    struct pl_words w;
    const char *value;
    pl_line(60, 60, 600, pl_row(choices.item, 0U, &w, &value), 0, 1);
    for (u32 row = 0U; row < CHOICES_ROWS; row++) {
        int y = 150 + (int)row * 92, fixed = !row && !choices.emulators, lit = row == selection;
        pl_line(180, y - 34, 360, pl_cased(menu_word[row ? WORD_POWER : WORD_EMULATOR], 0U, w.label, sizeof(w.label), 0), 0, 1);
        pl_line(180, y, 360, pl_cased(row ? choices_power_text() : choices_core_text(), 0U, w.label, sizeof(w.label), 0), lit, 1);
        if (!fixed) pl_line(184, y, 30, "<", 0, 0), pl_line(506, y, 30, ">", 0, 0);
        if (!fixed && lit) pl_say(pl_plain(), 194, pl_base(pl_plain(), y, 34), "<", 0, 0xff101014U, 30, 0), pl_say(pl_plain(), 516, pl_base(pl_plain(), y, 34), ">", 0, 0xff101014U, 30, 0);
    }
    value = choices_note();
    if (value) pl_line(60, 340, 600, pl_cased(value, 0U, w.label, sizeof(w.label), 0), 0, 1);
}

static void pl_search_page(void) {
    char text[SEARCH_MAX + 8U];
    struct pl_words w;
    const char *value;
    u32 length = 0U, first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    pl_line(40, 36, 640, length ? text : pl_cased(menu_word[WORD_SEARCH_HINT], 0U, w.label, sizeof(w.label), 0), 0, 0);
    pl_fill(50, 72, 620, 1, 0, 0x80ffffffU);
    if (length && !search_count) pl_line(40, 84, 640, pl_cased(menu_word[WORD_NO_MATCH], 0U, w.label, sizeof(w.label), 0), 0, 0);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        pl_line(40, 82 + (int)i * 36, 640, pl_row(item_on_row(first + i), 0U, &w, &value), first + i == selection, 0);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, x = 80 + (int)search_key_column(key) * 56, y = 248 + (int)search_key_row(key) * 40;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        pl_line(x + 2, y, (wide ? 112 : 56) - 4, wide ? pl_cased(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE], 0U, w.label, sizeof(w.label), 0) : letter,
                selection == SEARCH_KEYS && key == search_key, 1);
    }
}

/* What the menu has to say and the theme has no place for. */
static void pl_notice(int said) {
    char text[160];
    const struct pl_font *font = pl_plain();
    const char *note = 0;
    int wide;
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char word[48];
        u32 n = append_text(text, 0U, pl_cased(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE : WORD_QUEUED], 0U, word, sizeof(word), 0));
        const char *name = pending_launch_name(&pending_launch);
        n = append_text(text, n, "  ");
        for (; *name && n + 1U < sizeof(text); name++) text[n++] = *name;
        text[n] = 0;
        note = text;
    } else if (!said && pl_kind() == 2U) note = pl_bound(5, text, sizeof(text), 0U);
    if (!note || !*note) return;
    wide = pl_width(font, note);
    if (wide > 660) wide = 660;
    pl_fill((PLW - wide) / 2 - 12, 398, wide + 24, 28, 8, 0xd8101014U);
    (void)pl_say(font, (PLW - wide) / 2, pl_base(font, 398, 28), note, 0, 0xfff0f0f0U, wide + 1, 0);
}

/* ---- the frame ---- */

/* Notes what changed since the last frame and starts moving towards it. */
static void pl_follow(u64 now) {
    u32 count = current_count(), kind = pl_kind();
    u32 place = view << 16 | (view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U);
    int eased = pl_eased(now), here = pl_at.from + (pl_at.to - pl_at.from) * eased / 256, to = (int)selection * 256;
    if (place != pl_at.place || count != pl_at.count) {
        pl_at.from = pl_at.to = to;
        pl_at.started = 0U;
        pl_at.direction = 1;
        pl_name_ms = now;
        __builtin_memset(pl_bad, 0, sizeof(pl_bad));
    } else if (selection != pl_at.row) {
        int turn = (int)count * 256, by = to - (pl_at.to % turn + turn) % turn;
        /* Round the end is one step and not the whole way back. */
        if (kind != 2U && by > turn / 2) by -= turn;
        if (kind != 2U && by < -turn / 2) by += turn;
        pl_at.direction = by < 0 ? -1 : 1;
        to = pl_at.to + by;
        if (to - here > 768) here = to - 768;
        if (here - to > 768) here = to + 768;
        /* From the start again now and then, so the numbers stay small. */
        here -= to - (int)selection * 256, to = (int)selection * 256;
        pl_at.from = here, pl_at.to = to;
        pl_at.started = now - PL_FRAME_MS; /* one step already: the first frame shows the press */
        pl_name_ms = now;
    } else return;
    pl_at.place = place, pl_at.count = count, pl_at.row = selection, pl_at.view = view;
    pl_ahead_at = 0U;
}

static void pl_ops(const int (*ops)[PL_OP], u32 count, int cam) {
    int said = 0;
    for (u32 i = 0U; i < count; i++) {
        const int *o = ops[i];
        switch (o[0]) {
        case PL_PIC:
            if (!i) { /* the background: the last one stays until the new one is read */
                const struct pl_slot *slot = pl_get(o[6]);
                if (slot) pl_background = o[6], pl_put(slot, &pl_pack.pics[o[6]], o[2], o[3], 256U);
                else if ((slot = pl_picture_of(pl_background, 0)) != 0) pl_put(slot, &pl_pack.pics[pl_background], 0, 0, 256U);
                else pl_fill(0, 0, PLW, PLH, 0, 0xff101014U);
            } else pl_draw(o[6], o[2], o[3], 256U);
            break;
        case PL_TEXT: if (o[1] == 5) said = 1; pl_text(o); break;
        case PL_GAMEPIC: pl_game_box_op(o); break;
        case PL_FAVORITE: if (pl_kind() && current_count() && is_item_favorite(item_on_row(selection))) pl_draw(o[6], o[2], o[3], 256U); break;
        case PL_HELP: pl_help(o); break;
        case PL_CLOCK: pl_hour(o); break;
        case PL_STATUS: pl_battery(o); break;
        case PL_LIST: pl_list(o); break;
        case PL_CAROUSEL: pl_carousel(o, cam); break;
        case PL_GRID: pl_grid(o, cam); break;
        default: break;
        }
    }
    pl_notice(said);
}

static void pl_show(void) {
    u32 crtc = 0U;
    const u64 *from = (const u64 *)(const void *)pl_back;
    volatile u64 *to = (volatile u64 *)fb;
    (void)sys_ioctl(fb_fd, PL_VSYNC, &crtc);
    BIRD_PROFILE_RECTANGLE(0, 0, PLW, PLH);
    for (u32 n = PLW * PLH / 2U; n; n -= 4U, from += 4, to += 4) {
        xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
        ((volatile xrgb_quad *)to)[0] = a;
        ((volatile xrgb_quad *)to)[1] = b;
    }
    framebuffer_barrier();
}

#ifdef PL_MEASURE /* tools/plumage/cost.py */
#define PL_COUNTED __attribute__((noinline))
#else
#define PL_COUNTED
#endif
static PL_COUNTED void pl_compose(u64 now) {
    u32 count, eased;
    const int (*ops)[PL_OP];
    pl_serial++;
    pl_missing = 0, pl_game_wait = 0, pl_name_width = 0U;
    pl_follow(now);
    eased = (u32)pl_eased(now);
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD) {
        const struct pl_slot *slot = pl_picture_of(pl_background, 0);
        if (slot) pl_put(slot, &pl_pack.pics[pl_background], 0, 0, 256U);
        else pl_fill(0, 0, PLW, PLH, 0, 0xff101014U);
        pl_fill(0, 0, PLW, PLH, 0, 0xc4101014U);
        if (view == VIEW_SEARCH) pl_search_page();
        else if (view == VIEW_ADD) pl_add_page();
        else pl_choices_page();
        ops = pl_screen(pl_root_place(pl_root()), 2U, &count);
        for (u32 i = 0U; i < count; i++)
            if (ops[i][0] == PL_HELP) pl_help(ops[i]);
        pl_show();
        return;
    }
    ops = pl_screen(pl_place_of(selection), pl_kind(), &count);
    if (!count) pl_fill(0, 0, PLW, PLH, 0, 0xff101014U);
    pl_ops(ops, count, pl_at.from + (pl_at.to - pl_at.from) * (int)eased / 256);
    pl_show();
#ifdef PL_MEASURE
    fprintf(stderr, "m frame %u %d\n", (u32)now, pl_missing);
#endif
}

/* The next picture that will probably be wanted, or -1. Each is asked for once
 * after a press, and only as much as there is room for. */
static int pl_ahead(void) {
    static const signed char near[] = {1, -1, 2, -2, 3, -3, 4, 5};
    u32 count = current_count(), n = 0U;
    if (pl_kind() == 0U && count)
        for (u32 i = 0U; i < sizeof(near) + 1U; i++) {
            /* First the games behind A, after the first two neighbours. */
            int by = i < 2U ? near[i] : i == 2U ? 0 : near[i - 1U], row = ((int)selection + by * pl_at.direction) % (int)count;
            const struct pl_place *place = pl_place_of((u32)(row < 0 ? row + (int)count : row));
            u32 ops_count;
            const int (*ops)[PL_OP] = pl_screen(place, by ? 0U : view == VIEW_SYSTEMS ? 1U : 2U, &ops_count);
            if (!place) continue;
            for (u32 k = 0U; k < 2U; k++, n++)
                if (n >= pl_ahead_at) {
                    pl_ahead_at = n + 1U;
                    if (!pl_picture_of(place->item[k], 0)) return place->item[k];
                }
            if (i > 4U) continue;
            for (u32 k = 0U; k < ops_count; k++, n++)
                if (n >= pl_ahead_at) {
                    pl_ahead_at = n + 1U;
                    if (ops[k][0] == PL_PIC && !pl_picture_of(ops[k][6], 0)) return ops[k][6];
                }
        }
    pl_ahead_at = 0xffffffffU;
    return -1;
}

/* Beside the chosen game: its neighbours' pictures. */
static int pl_ahead_game(void) {
    u32 count = current_count(), ops_count, item;
    static const signed char near[] = {1, -1, 2};
    const int (*ops)[PL_OP];
    if (pl_kind() == 0U || !count || !view_takes_pictures() || pl_ahead_serial >= sizeof(near)) return 0;
    ops = pl_screen(pl_place_of(selection), pl_kind(), &ops_count);
    item = item_on_row(((u32)((int)(selection + count) + near[pl_ahead_serial++] * pl_at.direction)) % count);
    for (u32 i = 0U; i < ops_count; i++)
        if (ops[i][0] == PL_GAMEPIC && item < ITEM_MEDIA && !pl_find(PL_GAME | (u32)ops[i][1] << 28 | item, (u32)ops[i][4], (u32)ops[i][5]))
            (void)pl_game_picture(item, ops[i][4], ops[i][5], ops[i][1], 1);
    return pl_ahead_serial < sizeof(near);
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    if (!pl_pack.place_count && !pl_open(PL_START, 1) && !(storage_ready && !pl_tried_card && (pl_tried_card = 1) && pl_open(PL_CARD, 0))) return 0;
    if (!pl_shown) pl_name_ms = boot_ms();
    pl_compose(boot_ms());
    pl_shown = 1;
    pl_ahead_serial = 0U;
    pl_next_ms = boot_ms() + PL_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before the buttons work: the page itself, which can't be used wrongly. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    return look_frame();
}

static void look_input(void) {}

static int pl_moving(u64 now) { return pl_at.started && now < pl_at.started + PL_MOVE_MS + PL_FRAME_MS; }
static int pl_running(u64 now) { /* a long name */
    return pl_name_width && now < pl_name_ms + 2U * (PL_NAME_REST_MS * 2U + pl_name_width * 20U) + 100U;
}
static int pl_awake(void) { return pl_shown && !saver && !menu_dim_level; }
static int pl_reading(void) { /* something is still to be fetched */
    return pl_awake() && (pl_missing || (pl_game_wait && view_takes_pictures()) ||
                          (look_may_animate() && pl_pack.fd >= 0 && pl_ahead_at != 0xffffffffU && pl_kind() == 0U));
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!pl_awake()) return timeout_ms;
    if (pl_reading() && look_may_animate()) return 0U;
    if (!pl_moving(now) && !pl_running(now)) return timeout_ms;
    wait = pl_next_ms > now ? pl_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame that is due, or one picture. */
static void look_service(void) {
    u64 now = boot_ms();
    int due;
    if (look_hold_over(now)) {
        pl_read_clock();
        if (!pl_tried_card || pl_pack.map) {
            pl_tried_card = 1;
            if (pl_open(PL_CARD, 0)) pl_background = -1;
            pl_ahead_at = 0U;
        }
        if (pl_awake() && pl_pack.place_count) {
            /* All of this page before it is drawn from the new file. */
            u32 count;
            const int (*ops)[PL_OP] = pl_screen(pl_place_of(selection), pl_kind(), &count);
            for (u32 i = 0U; i < count; i++)
                if (ops[i][0] == PL_PIC) (void)pl_picture_of(ops[i][6], 1);
            pl_compose(now);
        }
    }
    if (!pl_awake() || !pl_pack.place_count) return;
    due = pl_moving(now) || pl_running(now);
    if (due && now >= pl_next_ms) {
        pl_next_ms = now + (pl_moving(now) ? PL_FRAME_MS : 33U);
        pl_compose(now);
        return;
    }
    if (!look_may_animate()) return;
    if (pl_missing) {
        int id = pl_missing_id[--pl_missing];
        if (!pl_picture_of(id, 1)) pl_bad[id / 32] |= 1U << (id % 32);
        if (!pl_missing) pl_compose(now);
    } else if (pl_game_wait && view_takes_pictures()) {
        (void)pl_game_picture(pl_game_wanted, (int)pl_game_box[0], (int)pl_game_box[1], (int)pl_game_box[2], 1);
        pl_compose(now);
    } else if (pl_pack.fd >= 0 && pl_ahead_at != 0xffffffffU && pl_kind() == 0U) {
        (void)pl_picture_of(pl_ahead(), 1);
    } else (void)pl_ahead_game();
}
