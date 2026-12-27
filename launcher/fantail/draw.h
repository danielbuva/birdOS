/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What the fantail, roller and goldcrest looks share: smooth letters and icons,
 * the clock, anti-aliased shapes, the sheets for search, "Add to" and the Start
 * page, and the button hints. The letters and helpers are xmbird's by way of
 * tern. A look sets INK_PAPER, INK_TEXT, INK_SOFT and INK_BACK before it
 * includes this. Part of bird-launcher.c. */

#include "../xmbird/assets.generated.h"
#include "../xmbird/zones.generated.h"

/* A look may compose a narrower screen (launcher/flock/kit.h): INK_SX is where
 * its left edge lands. */
#ifndef INK_SW
#define INK_SW 720
#endif
#ifndef INK_SX
#define INK_SX 0
#endif
#define INK_SH 480
#define INK_FOOT 440        /* the hints */
#define INK_LINE 48         /* lines for a text in the menu's own letters */
#define INK_W 496           /* a sheet: search, "Add to", the Start page */
#define INK_TOP 56
#define INK_ROW 40
#define INK_VSYNC 0x40044620UL

static u32 ink_line_of_text[RG34XX_FB_WIDTH * INK_LINE]; /* the menu's own stride */
static u32 ink_foot[INK_SW * (INK_SH - INK_FOOT)] __attribute__((aligned(16)));
/* Where the helpers draw. */
static u32 *ink_to;
static int ink_w, ink_h;
static int ink_top, ink_end;    /* masks and turned names keep to these lines */

static void ink_into(u32 *to, int w, int h) {
    ink_to = to, ink_w = w, ink_h = h;
    ink_top = 0, ink_end = h;
}

static struct {
    char zone[64];
    u8 known, twelve;
} ink_clock;

static inline u32 ink_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

struct ink_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct ink_font ink_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT, 3};
static const struct ink_font ink_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT, 2};
static const struct ink_font ink_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int ink_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 ink_utf8(const char **text) {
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

static const struct xmb_glyph *ink_next_glyph(const struct ink_font *font, const char **text) {
    u32 code = ink_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int ink_width(const struct ink_font *font, const char *text) {
    int width = 0;
    if (ink_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += ink_next_glyph(font, &text)->advance;
    return width;
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *ink_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (ink_coded(label)) return label;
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

static const char *ink_title(const char *label, char *out, u32 size) {
    return ink_case(label, out, size, 0);
}

static const char *ink_note(const char *label, char *out, u32 size) {
    return ink_case(label, out, size, 1);
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *ink_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (ink_coded(name)) return name;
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
static const char *ink_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return ink_name(name, out, size);
    return name;
}

/* ---- the time, and the colour of the month ---- */

struct ink_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct ink_date ink_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct ink_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long ink_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long ink_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = ink_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? ink_days((long)year + 1, 1, 1) : ink_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long ink_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = ink_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = ink_date_of(local).year;
    start = ink_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = ink_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void ink_read_clock(void) {
    char text[1024];
    long count;
    if (ink_clock.known || !storage_ready) return;
    ink_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(ink_clock.zone) && line[5 + n] > ' ') {
                ink_clock.zone[n] = line[5 + n];
                n++;
            }
            ink_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) ink_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct ink_date ink_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return ink_date_of((long)now.sec + ink_offset((long)now.sec));
}

static u32 ink_key_icon(const char *key) {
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

static u32 ink_node_icon(u32 node) {
    const struct menu_node *at = &menu_node[node];
    if (at->app && !at->key) return XI_APP;
    return ink_key_icon(at->key);
}

static u32 ink_item_icon(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return XI_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? XI_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? XI_PAGE : XI_WATCH;
    }
    if (item < ITEM_SYSTEM) return ink_node_icon(index);
    if (item < ITEM_CATEGORY) return XI_SYSTEM;
    if (item < ITEM_COLLECTION) return XI_FOLDER;
    return XI_STACK;
}

static const char *ink_row_value(u32 item, const char **name) {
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


/* ---- pixels, into ink_to ---- */

static void ink_fill(int x0, int y0, int x1, int y1, u32 tone, u32 share) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > ink_w) x1 = ink_w;
    if (y1 > ink_h) y1 = ink_h;
    for (int y = y0; y < y1; y++) {
        u32 *out = ink_to + y * ink_w;
        if (share >= 256U)
            for (int x = x0; x < x1; x++) out[x] = tone;
        else
            for (int x = x0; x < x1; x++) out[x] = ink_mix(out[x], tone, share);
    }
}

/* A filled box with round corners. */
static void ink_box(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int d = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0;
        int in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        ink_fill(x0 + in, y, x1 - in, y + 1, tone, 256U);
    }
}

/* A mask drawn in one colour, scaled to w by h. */
static void ink_mask(int x, int y, const u8 *mask, int mask_w, int mask_h,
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
        if (at < ink_top || at >= ink_end) continue;
        v = (u32)row * step_y;
        fy = v >> 8 & 255U;
        upper = mask + (v >> 16) * (u32)mask_w;
        lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        out = ink_to + at * ink_w;
        /* Letters and icons at their own size, the usual case: the samples
         * fall on the mask's own dots, so there is nothing to blend them from. */
        if (w == mask_w && h == mask_h) {
            const u8 *dot = mask + row * mask_w;
            int from = x < 0 ? -x : 0, to = x + w > ink_w ? ink_w - x : w;
            for (int column = from; column < to; column++)
                if (dot[column]) out[x + column] = ink_mix(out[x + column], tone, dot[column] * alpha >> 8);
            continue;
        }
        for (int column = 0; column < w; column++) {
            u32 u, fx, x0, x1, a;
            if (x + column < 0 || x + column >= ink_w) continue;
            u = (u32)column * step_x;
            fx = u >> 8 & 255U;
            x0 = u >> 16;
            x1 = x0 + 1U < (u32)mask_w ? x0 + 1U : x0;
            a = ((upper[x0] * (256U - fx) + upper[x1] * fx) * (256U - fy) +
                 (lower[x0] * (256U - fx) + lower[x1] * fx) * fy) >> 16;
            if (a) out[x + column] = ink_mix(out[x + column], tone, a * alpha >> 8);
        }
    }
}

/* One line of letters, its middle at y, no wider than limit. Returns its end. */
static int ink_text(const struct ink_font *font, int x, int y, const char *text, u32 tone,
                     int limit) {
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut;
    if (limit <= 0) return x;
    if (ink_coded(text)) {
        /* Another language than English: the menu's own letters. They draw on
         * a screen 720 wide, so onto one set aside, and from there over. */
        u32 fits = (u32)(limit / (6 * font->old_scale));
        int width = ink_width(font, text), height = 14 * font->old_scale;
        volatile u8 *display = fb;
        if (width > (int)fits * 6 * font->old_scale) width = (int)fits * 6 * font->old_scale;
        if (width > INK_SW) width = INK_SW;
        for (u32 i = 0U; i < RG34XX_FB_WIDTH * INK_LINE; i++) ink_line_of_text[i] = 0U;
        fb = (volatile u8 *)ink_line_of_text;
        draw_text_limited(0, 3 * font->old_scale, text, font->old_scale, 1U, fits);
        fb = display;
        for (int row = 0; row < height; row++)
            for (int column = 0; column < width; column++)
                if (ink_line_of_text[row * (int)RG34XX_FB_WIDTH + column])
                    ink_fill(x + column, y - 13 * font->old_scale / 2 + row, x + column + 1,
                              y - 13 * font->old_scale / 2 + row + 1, tone, 256U);
        return x + width;
    }
    text = look_said(text);
    cut = ink_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = ink_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        ink_mask(pen + g->left, top + g->top, font->bits + g->at, g->width, g->height, g->width,
                  g->height, tone, 256U);
        pen += g->advance;
    }
    /* Where not even the dots fit, nothing more: they would ask for dots again. */
    if (cut && ink_width(font, "...") <= limit) pen = ink_text(font, pen, y, "...", tone, limit);
    return pen;
}

/* A name turned to read downwards, its middle at cx and its start at y. */
static void ink_turned(int cx, int y, const char *text, u32 tone) {
    const struct ink_font *font = &ink_mid;
    int pen = y;
    if (ink_coded(text)) return; /* its letters can't be turned: the header names it */
    while (*text) {
        const struct xmb_glyph *g = ink_next_glyph(font, &text);
        const u8 *mask = font->bits + g->at;
        int base = cx + font->ascent * 55 / 100;
        for (int row = 0; row < g->height; row++) {
            int x = base - g->top - row;
            for (int column = 0; column < g->width; column++) {
                int py = pen + g->left + column;
                u32 a = mask[row * g->width + column];
                if (!a || x < 0 || x >= ink_w || py < ink_top || py >= ink_end) continue;
                ink_to[py * ink_w + x] = ink_mix(ink_to[py * ink_w + x], tone, a);
            }
        }
        pen += g->advance;
    }
}

static void ink_icon(int cx, int cy, u32 icon, int size, u32 tone) {
    const u8 *mask = xmb_icons_half + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE / 4);
    ink_mask(cx - size / 2, cy - size / 2, mask, XMB_ICON_SIZE / 2, XMB_ICON_SIZE / 2, size,
              size, tone, 256U);
}

static const char *ink_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return ink_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return ink_system(name, out, size);
    return ink_name(name, out, size);
}

/* The root the screen is under, and how deep below it. 0: on Home. */
static void ink_where(u32 *root, u32 *level) {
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
    *level = depth + 1U;
}

/* The name of the place on screen. */
static const char *ink_place(u32 root, char *out, u32 size) {
    u32 node = view == VIEW_MENU ? (menu_page ? menu_page : root) : view_node();
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return ink_system(catalog_system_name(active_system), out, size);
    if (view == VIEW_COLLECTION) return ink_name(open_name, out, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return ink_name(item_name(ITEM_CATEGORY | active_media_category), out, size);
    return ink_title(menu_node[node].label, out, size);
}

/* The colour of a root: the same on its line, its strip and its cell. */
static u32 ink_hue(u32 node) {
    static const struct { u8 node; u32 hue; } hues[] = {
        {MENU_NODE_PLAY, 0x0f9950U},   {MENU_NODE_LISTEN, 0xee7d00U},
        {MENU_NODE_READ, 0x9a6235U},   {MENU_NODE_WATCH, 0x0a70cfU},
        {MENU_NODE_CREATE, 0xd42f86U}, {MENU_NODE_TOOLS, 0x00969aU},
        {MENU_NODE_MANAGE, 0x7a44b8U}, {MENU_NODE_QUIT, 0x596273U},
        {MENU_NODE_FAVORITES, 0xc98f00U},
    };
    for (u32 i = 0U; i < sizeof(hues) / sizeof(hues[0]); i++)
        if (hues[i].node == node) return hues[i].hue;
    return 0xd9302aU; /* Recent, and any root added later */
}

static int ink_picture_shown(void) {
    return view_takes_pictures() && picture_width && picture_item == selected_game();
}

static int ink_details(struct look_lines *d) { return look_lines(d, ink_note); }

/* Both lines around cx, the first at y. */
static void ink_details_centred(const struct look_lines *d, const struct ink_font *font, int cx,
                                int y, int limit, u32 tone, u32 soft) {
    const char *line[2] = {d->who, d->what};
    for (u32 i = 0U; i < 2U; i++) {
        int width = ink_width(font, line[i]);
        if (width > limit) width = limit;
        if (width) (void)ink_text(font, cx - width / 2, y + (int)i * 20, line[i], i ? soft : tone, width + 4);
    }
}

/* For a narrow place: maker, genre, then year and players, the first line at y.
 * Returns how many lines the game has. */
static int ink_details_narrow(int cx, int y, int limit, u32 tone, u32 soft) {
    struct game_facts facts;
    char when[32], players[20];
    int lines = 0;
    if (!look_facts(&facts)) return 0;
    (void)join_facts(when, sizeof(when), facts.year, ", ",
                     facts.players[0] ? ink_note(facts.players, players, sizeof(players)) : "");
    const char *line[3] = {facts.maker, facts.genre, when};
    for (u32 i = 0U; i < 3U; i++) {
        if (!line[i][0]) continue;
        int width = ink_width(&ink_small, line[i]);
        if (width > limit) width = limit;
        (void)ink_text(&ink_small, cx - width / 2, y + lines++ * 19, line[i], i ? soft : tone, width + 4);
    }
    return lines;
}

/* ---- the sheets every look of this set shares ---- */

static void ink_add(u32 hue) {
    char title[96];
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    (void)ink_text(&ink_mid, 16, INK_TOP + 16,
                    ink_item_title(add_item, title, sizeof(title)), hue, INK_W - 32);
    for (u32 i = first; i < count && i < first + 7U; i++) {
        char label[96];
        int y = INK_TOP + 56 + (int)(i - first) * INK_ROW;
        if (i == selection)
            ink_box(6, y - 19, INK_W - 6, y + 19, 9, ink_mix(INK_PAPER, hue, 96U));
        (void)ink_text(&ink_mid, 48, y,
                        ink_item_title(item_on_row(i), label, sizeof(label)), INK_TEXT, INK_W - 64);
        if (add_row_is_member(i)) ink_icon(28, y, XI_STAR, 22, hue);
    }
}

static void ink_choices(u32 hue) {
    int left = 16, right = INK_W - 16;
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = ink_title(row ? choices_power_text() : choices_core_text(),
                                       words, sizeof(words));
        int y = 156 + (int)row * 96, fixed = !row && !choices.emulators;
        (void)ink_text(&ink_small, left, y - 36,
                        ink_note(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                        hue, right - left);
        if (row == selection)
            ink_box(left - 8, y - 19, right + 8, y + 19, 9, ink_mix(INK_PAPER, hue, 96U));
        (void)ink_text(&ink_mid, left + 24, y, value, fixed ? INK_SOFT : INK_TEXT, right - left - 48);
        if (!fixed) {
            (void)ink_text(&ink_mid, left + 4, y, "<", INK_TEXT, 20);
            (void)ink_text(&ink_mid, right - 16, y, ">", INK_TEXT, 20);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)ink_text(&ink_small, left, 320, ink_note(note, words, sizeof(words)), INK_SOFT,
                        right - left);
    }
}

static void ink_search(u32 hue) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    int left = 8, right = INK_W - 8;
    ink_box(left, INK_TOP + 2, right, INK_TOP + 38, 9, INK_BACK);
    ink_icon(left + 20, INK_TOP + 20, XI_SEARCH, 26, hue);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = ink_text(&ink_mid, left + 40, INK_TOP + 20, text, INK_TEXT, right - left - 100);
        ink_fill(end + 3, INK_TOP + 9, end + 5, INK_TOP + 31, hue, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)ink_text(&ink_small, right - 10 - ink_width(&ink_small, text), INK_TOP + 20, text,
                        INK_SOFT, 80);
    } else {
        char hint[48];
        (void)ink_text(&ink_mid, left + 40, INK_TOP + 20,
                        ink_note(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)), INK_SOFT,
                        right - left - 56);
    }
    if (length && !search_count) {
        char words[48];
        (void)ink_text(&ink_mid, left + 40, INK_TOP + 60,
                        ink_note(menu_word[WORD_NO_MATCH], words, sizeof(words)), INK_SOFT, 300);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = INK_TOP + 58 + (int)i * 34;
        u32 row = first + i, item = item_on_row(row);
        if (row == selection) ink_box(left, y - 16, right, y + 16, 8, ink_mix(INK_PAPER, hue, 96U));
        ink_icon(left + 20, y, XI_GAME, 24, hue);
        (void)ink_text(&ink_mid, left + 40, y, ink_item_title(item, title, sizeof(title)), INK_TEXT,
                        right - left - 48);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = left + (int)search_key_column(key) * 40;
        int y = 248 + (int)search_key_row(key) * 36;
        int width = wide ? 80 : 40;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : ink_note(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                        word, sizeof(word));
        const struct ink_font *font = wide ? &ink_small : &ink_mid;
        ink_box(x + 2, y - 16, x + width - 2, y + 17, 6, lit ? hue : ink_mix(INK_PAPER, INK_TEXT, 18U));
        (void)ink_text(font, x + (width - ink_width(font, label)) / 2, y, label,
                        lit ? INK_BACK : INK_TEXT, width);
    }
}

static u64 ink_hash(u64 key, const void *data, u32 size) {
    const u8 *at = data;
    while (size--) key = (key ^ *at++) * 1099511628211UL;
    return key;
}
static u64 ink_hash_text(u64 key, const char *text) {
    return text ? ink_hash(key, text, (u32)string_length(text) + 1U) : ink_hash(key, "", 1U);
}

/* The hints' colours. A look may set them, and define INK_OWN_FOOT and
 * ink_own_foot() to draw the strip they stand on. */
#ifndef FOOT_WORD
#define FOOT_WORD INK_SOFT
#define FOOT_DISC INK_TEXT
#define FOOT_LETTER INK_BACK
#define FOOT_TEXT INK_TEXT
#endif
#ifdef INK_OWN_FOOT
static void ink_own_foot(void);
#endif

static void ink_key_box(int x, int y, int w, int h, u32 tone) {
    ink_fill(x, y, x + w, y + h, tone, 256U);
}

static int ink_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = ink_note(word, title, sizeof(title));
    int width = ink_width(&ink_small, name);
    x -= width;
    (void)ink_text(&ink_small, x, 18, name, FOOT_WORD, width + 4);
    x -= 14;
    /* What is in the cap follows the person's button layout (bird-key.h). */
    u32 ink = bird_key_ink(button, FOOT_LETTER);
    char mark[8] = {bird_key_letter(button), 0};
    ink_box(x - 10, 8, x + 10, 29, 10, bird_key_fill(button, FOOT_DISC));
    if (!mark[0])
        /* A shape asks for dots two pixels wide to read at this size; the four
         * dots of a pad without letters are sized to the cap itself. */
        bird_key_shape(button, x, 18,
                       bird_layouts[button_layout].mark[bird_key_at(button)] ? 24 : 20, ink,
                       ink_key_box);
    else {
        const char *cap = button[1] ? button : mark;
        width = ink_width(&ink_small, cap);
        (void)ink_text(&ink_small, x - width / 2, 18, cap, ink, width + 4);
    }
    return x - 24;
}

static u64 ink_foot_key(u32 root, u32 level) {
    u32 facts[10] = {
        (u32)pending_replacement, (u32)pending_launch.kind, level, view, (u32)search_length,
        selection == SEARCH_KEYS, (u32)selected_can_be_favorite(), (u32)random_scope(), root,
        button_layout,
    };
    u64 key = ink_hash(1469598103934665603UL, facts, sizeof(facts));
#ifdef LOOK_THEMES
    key += look_theme; /* the hints are in its colors */
#endif
    key = ink_hash_text(key, selected_action());
    if (pending_launch.kind != PENDING_LAUNCH_NONE)
        key = ink_hash_text(key, pending_launch_name(&pending_launch));
    return key | 1U;
}

static void ink_draw_foot(u32 level) {
    const char *action = selected_action();
    int x = INK_SW - 14, left = 14;
    ink_into(ink_foot, INK_SW, INK_SH - INK_FOOT);
#ifdef INK_OWN_FOOT
    ink_own_foot();
#else
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, INK_BACK, 256U);
#endif
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = ink_hint(x, "B", menu_word[WORD_KEEP]);
        x = ink_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (action) x = ink_hint(x, "A", action);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            x = ink_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                            selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            x = ink_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) x = ink_hint(x, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = ink_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                    ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title));
        int end = ink_text(&ink_small, left, 18, head, 0xf5d24cU, 110);
        (void)ink_text(&ink_small, end + 8, 18, pending_launch_name(&pending_launch), FOOT_TEXT,
                        x - end - 8);
    }
}

/* ---- anti-aliased shapes ---- */

static inline float ink_sqrt(float v) { return __builtin_elementwise_sqrt(v); }

/* Everything within `r` of the segment a-b: a line with round ends, or a disc
 * when a and b are the same. Only the rim is mixed. */
static void ink_segment(float ax, float ay, float bx, float by, float r, u32 tone) {
    float dx = bx - ax, dy = by - ay, len = dx * dx + dy * dy;
    float inv = len > 0.0f ? 1.0f / len : 0.0f;
    int x0 = (int)((ax < bx ? ax : bx) - r - 1.0f), x1 = (int)((ax > bx ? ax : bx) + r + 2.0f);
    int y0 = (int)((ay < by ? ay : by) - r - 1.0f), y1 = (int)((ay > by ? ay : by) + r + 2.0f);
    float in = r > 0.5f ? (r - 0.5f) * (r - 0.5f) : 0.0f, out = (r + 0.5f) * (r + 0.5f);
    if (x0 < 0) x0 = 0;
    if (y0 < ink_top) y0 = ink_top;
    if (x1 > ink_w) x1 = ink_w;
    if (y1 > ink_end) y1 = ink_end;
    for (int y = y0; y < y1; y++) {
        u32 *row = ink_to + y * ink_w;
        float py = (float)y + 0.5f - ay;
        int first = x0, past = x1, from = x1, to = x1;
        if (dy > 1.0f || dy < -1.0f) {
            /* A slant's line crosses this row in one short stretch: nothing
             * further from the line than `r` can be near the segment. */
            float mid = ax + dx * py / dy;
            float reach = (r + 1.5f) * ink_sqrt(len) / (dy < 0.0f ? -dy : dy) + 1.5f;
            if (mid - reach > (float)first) first = (int)(mid - reach);
            if (mid + reach < (float)past) past = (int)(mid + reach) + 1;
        } else if (len <= 0.0f && py * py < in) {
            /* A disc's middle needs no sums: fill the run surely inside. */
            float half = ink_sqrt(in - py * py) - 1.0f;
            if (half > 1.0f) {
                from = (int)(ax - half), to = (int)(ax + half);
                if (from < x0) from = x0;
                if (to > x1) to = x1;
            }
        }
        for (int x = first; x < past; x++) {
            if (x == from && from < to) {
                while (x < to) row[x++] = tone;
                if (x >= past) break;
            }
            float px = (float)x + 0.5f - ax;
            float t = (px * dx + py * dy) * inv;
            float ex, ey, d;
            t = t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t;
            ex = px - t * dx, ey = py - t * dy;
            d = ex * ex + ey * ey;
            if (d >= out) continue;
            if (d <= in) row[x] = tone;
            else row[x] = ink_mix(row[x], tone, (u32)((r + 0.5f - ink_sqrt(d)) * 256.0f));
        }
    }
}

static void ink_disc(float x, float y, float r, u32 tone) { ink_segment(x, y, x, y, r, tone); }

BAR_PUT(fantail_mark_put, ink_fill(x, y, x + 1, y + 1, colour, share))

/* The time, the battery and the marks, ending at x, their middle at y. Returns the left end. */
static int ink_status(int x, int y, u32 tone) {
    char text[16];
    struct ink_date now = ink_now();
    u32 length, hour = now.hour;
    if (ink_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    text[length] = 0;
    if (bar_clock()) {
        x -= ink_width(&ink_small, text);
        (void)ink_text(&ink_small, x, y, text, tone, 120);
        x -= 13;
    }
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 body = charging_state == 1 ? 0x2f9e44U : tone;
        if (bar_battery_icon()) {
            x -= 27;
            ink_fill(x, y - 6, x + 24, y - 4, body, 256U);
            ink_fill(x, y + 6, x + 24, y + 8, body, 256U);
            ink_fill(x, y - 6, x + 2, y + 8, body, 256U);
            ink_fill(x + 22, y - 6, x + 24, y + 8, body, 256U);
            ink_fill(x + 24, y - 2, x + 27, y + 4, body, 256U);
            ink_fill(x + 4, y - 2, x + 4 + battery_percent * 16 / 100, y + 4, body, 256U);
            x -= 8;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            x -= ink_width(&ink_small, text);
            (void)ink_text(&ink_small, x, y, text, tone, 60);
            x -= 8;
        }
    }
    return draw_bar_smooth(fantail_mark_put, x - 4, y - 9, tone, BAR_REGULAR);
}

/* A sheet (search, "Add to" or the Start page) into `to`, INK_W by `height`. */
static void ink_sheet(u32 *to, int height, u32 hue) {
    char words[96];
    const char *head = view == VIEW_ADD ? ink_note(menu_word[WORD_ADD_TO], words, sizeof(words))
                       : view == VIEW_CHOICES ? ink_item_title(choices.item, words, sizeof(words))
                       : ink_title(menu_node[MENU_NODE_PLAY_SEARCH].label, words, sizeof(words));
    ink_into(to, INK_W, height);
    ink_fill(0, 0, INK_W, height, INK_PAPER, 256U);
    (void)ink_text(&ink_big, 16, 28, head, INK_TEXT, INK_W - 32);
    if (view == VIEW_ADD) ink_add(hue);
    else if (view == VIEW_CHOICES) ink_choices(hue);
    else ink_search(hue);
}

static void ink_show(const u32 *from, int y, int h) {
    const u64 *in = (const u64 *)(from + y * INK_SW);
    for (int row = 0; row < h; row++) {
        volatile u64 *out = (volatile u64 *)(fb + (u64)(y + row) * RG34XX_FB_STRIDE + INK_SX * 4);
        for (int i = 0; i < INK_SW / 2; i++) out[i] = in[row * INK_SW / 2 + i];
    }
    BIRD_PROFILE_RECTANGLE(INK_SX, y, INK_SW, h);
}

/* The hints along the bottom, written when they change. */
static void ink_show_foot(u64 *had, int shown, u32 level) {
    u64 key = ink_foot_key(menu_page, level);
    if (shown && key == *had) return;
    *had = key;
    ink_draw_foot(level);
    for (int y = 0; y < INK_SH - INK_FOOT; y++) {
        const u64 *in = (const u64 *)(ink_foot + y * INK_SW);
        volatile u64 *out = (volatile u64 *)(fb + (u64)(INK_FOOT + y) * RG34XX_FB_STRIDE + INK_SX * 4);
        for (int i = 0; i < INK_SW / 2; i++) out[i] = in[i];
    }
    BIRD_PROFILE_RECTANGLE(INK_SX, INK_FOOT, INK_SW, INK_SH - INK_FOOT);
}

/* A composed screen above the hints: only the lines that differ are written. */
static void ink_present(const u32 *to, const u32 *was, int shown) {
    int y = 0;
    while (y < INK_FOOT) {
        int from = y;
        while (y < INK_FOOT) {
            const u64 *a = (const u64 *)(to + y * INK_SW), *b = (const u64 *)(was + y * INK_SW);
            int i = 0;
            if (shown) {
                while (i < INK_SW / 2 && a[i] == b[i]) i++;
                if (i == INK_SW / 2) break;
            }
            y++;
        }
        if (y > from) ink_show(to, from, y - from);
        else y++;
    }
    framebuffer_barrier();
}

static int ink_ease(int from, int to, u32 t, u32 ms) {
    u32 left = 256U - t * 256U / ms;
    return to - (to - from) * (int)(left * left) / 65536;
}
/* bird-toast.h: the small message in these looks. Back, edge, letters, and how they write. */
#ifndef LOOK_TOAST_COLOURS
#define LOOK_TOAST_COLOURS INK_PAPER, ink_mix(INK_PAPER, INK_TEXT, 90U), INK_TEXT
#endif
#define LOOK_TOAST_WIDTH(text) ink_width(&ink_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) ink_text(&ink_small, x, mid, text, colour, 640)
#define LOOK_TOAST_BEGIN ink_into(saver_hold, INK_SW, INK_SH)
#define LOOK_TOAST_NAME ink_name
#define LOOK_TOAST_WORDS(words, out, size) ink_case(words, out, size, 1)
