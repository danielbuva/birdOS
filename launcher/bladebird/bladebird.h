/* SPDX-License-Identifier: GPL-2.0-or-later */
/* bladebird: a theme for the menu (apps/bladebird/README.md). Each of Home's
 * categories is a blade: its tab stands at an edge of the screen and sweeps
 * across when Left or Right pulls it open. Lists of things open on a silver
 * sheet that slides in from the left.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what left,
 * right and B mean. Nothing moves on its own, so an idle screen never wakes.
 * Every frame is composed out of sight and copied. Built only as a look
 * (-DBIRD_LOOK, ../bird-look.h); part of bird-launcher.c. The letters, icons and
 * time zones are xmbird's generated tables, and the helpers that use them are
 * its too, copied. */

#include "../xmbird/assets.generated.h"
#include "../xmbird/zones.generated.h"

#define BW 720
#define BH 480
#define BTAB_OPEN 30        /* the open blade's own tab */
#define BTAB 24             /* a tab near it */
#define BTAB_FAR 9          /* one further off: a sliver with no name */
#define BEDGE 16            /* the pale rim at both sides of the screen */
#define BBOW 8              /* how far the edges bow in at half height */
#define BHEAD 62
#define BFOOT 424
#define BROW_Y 92           /* the middle of the first row */
#define BROW_STEP 40
#define BROWS 8
#define BSHEET_RIGHT 640    /* the silver sheet's own edge when it is open */
#define BSWEEP_MS 233U      /* a blade crosses the screen: 7 frames at 30 a second */
#ifndef BLADE_FADE_MS
#define BLADE_FADE_MS 200U  /* then its page comes up; 0: at once */
#endif
#define BSHEET_MS 200U
#define BFRAME_MS 16U
#define BRAMP_UNDER 96       /* room for a row's shade below and above the pattern */
#define BRAMP_OVER 64
#define FBIO_WAIT_VSYNC 0x40044620UL

static u32 blade_back[BW * BH] __attribute__((aligned(4096)));
static int blade_bow[BH];
static u8 blade_light[BW / 2 * BH / 2];
static int blade_tables, blade_shown;
static u64 blade_next_ms;

/* What is on the screen, so that a change can move there from here. */
static struct {
    u32 root, level, view, place, sheet;
    int cat_from, cat_to;    /* categories, in 1/256 */
    u64 swept, faded, slid;  /* when each movement started; 0: none */
} blade_at = {.root = 99999U};

static u16 blade_memory[MENU_NODES_ALL]; /* the row last lit in a category */
static u32 blade_alpha = 256U;            /* of the page's words */

/* The theme the person chose (Settings > Appearance > Theme): 0 silver, as
 * drawn; 1 graphite, the silver parts dark; 2 steel, every page one blue. */
#define BNIGHT (look_theme == 1U)

/* The colour of each category's page. */
static u32 blade_tone(u32 node) {
    static const struct { u8 node; u32 tone; } tones[] = {
        {MENU_NODE_PLAY, 0x62c11e},  {MENU_NODE_LISTEN, 0xf09418},
        {MENU_NODE_READ, 0xb8862c},  {MENU_NODE_WATCH, 0x1f7fe0},
        {MENU_NODE_CREATE, 0xe0447c},{MENU_NODE_TOOLS, 0x10a89c},
        {MENU_NODE_MANAGE, 0x8a4ee0},{MENU_NODE_QUIT, 0x64748a},
        {MENU_NODE_FAVORITES, 0xd8a400},
    };
    if (look_theme == 2U) return 0x3d78a8U;
    for (u32 i = 0U; i < sizeof(tones) / sizeof(tones[0]); i++)
        if (tones[i].node == node) return tones[i].tone;
    return 0xd03c34U; /* Recent, and any root added later */
}

/* ---- pixels ---- */

/* ---- copied from xmbird: letters, words, the clock, icons ---- */

static struct {
    char zone[64];
    u8 known, twelve;
} blade_clock;

static inline u32 blade_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* A mask drawn in one colour, scaled to w by h. */
static void blade_mask(int x, int y, const u8 *mask, int mask_w, int mask_h,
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
        if (at < 0 || at >= BH) continue;
        v = (u32)row * step_y;
        fy = v >> 8 & 255U;
        upper = mask + (v >> 16) * (u32)mask_w;
        lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        out = blade_back + (u32)at * BW;
        for (int column = 0; column < w; column++) {
            u32 u, fx, x0, x1, a;
            if (x + column < 0 || x + column >= BW) continue;
            u = (u32)column * step_x;
            fx = u >> 8 & 255U;
            x0 = u >> 16;
            x1 = x0 + 1U < (u32)mask_w ? x0 + 1U : x0;
            a = ((upper[x0] * (256U - fx) + upper[x1] * fx) * (256U - fy) +
                 (lower[x0] * (256U - fx) + lower[x1] * fx) * fy) >> 16;
            if (a) out[x + column] = blade_mix(out[x + column], tone, a * alpha >> 8);
        }
    }
}

struct blade_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct blade_font blade_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT, 3};
static const struct blade_font blade_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT, 2};
static const struct blade_font blade_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int blade_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 blade_utf8(const char **text) {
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

static const struct xmb_glyph *blade_next_glyph(const struct blade_font *font, const char **text) {
    u32 code = blade_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int blade_width(const struct blade_font *font, const char *text) {
    int width = 0;
    if (blade_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += blade_next_glyph(font, &text)->advance;
    return width;
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *blade_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (blade_coded(label)) return label;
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

static const char *blade_title(const char *label, char *out, u32 size) {
    return blade_case(label, out, size, 0);
}

static const char *blade_note(const char *label, char *out, u32 size) {
    return blade_case(label, out, size, 1);
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *blade_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (blade_coded(name)) return name;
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
static const char *blade_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return blade_name(name, out, size);
    return name;
}

/* ---- the time, and the colour of the month ---- */

struct blade_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct blade_date blade_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct blade_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long blade_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long blade_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = blade_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? blade_days((long)year + 1, 1, 1) : blade_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long blade_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = blade_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = blade_date_of(local).year;
    start = blade_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = blade_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void blade_read_clock(void) {
    char text[1024];
    long count;
    if (blade_clock.known || !storage_ready) return;
    blade_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(blade_clock.zone) && line[5 + n] > ' ') {
                blade_clock.zone[n] = line[5 + n];
                n++;
            }
            blade_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) blade_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct blade_date blade_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return blade_date_of((long)now.sec + blade_offset((long)now.sec));
}

static u32 blade_key_icon(const char *key) {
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

static u32 blade_node_icon(u32 node) {
    const struct menu_node *at = &menu_node[node];
    if (at->app && !at->key) return XI_APP;
    return blade_key_icon(at->key);
}

static u32 blade_item_icon(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return XI_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? XI_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? XI_PAGE : XI_WATCH;
    }
    if (item < ITEM_SYSTEM) return blade_node_icon(index);
    if (item < ITEM_CATEGORY) return XI_SYSTEM;
    if (item < ITEM_COLLECTION) return XI_FOLDER;
    return XI_STACK;
}

static const char *blade_row_value(u32 item, const char **name) {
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

/* ---- the pages ---- */

/* The bow of the edges, and the pattern on every page at half size: soft rings
 * about the middle, swirled by a faint second set from far above. */
static void blade_make_tables(void) {
    u8 rings[2048];
    if (blade_tables) return;
    blade_tables = 1;
    for (int y = 0; y < BH; y++) {
        int d = y - BH / 2;
        blade_bow[y] = BBOW - (BBOW * d * d + 28800) / (BH / 2 * BH / 2);
    }
    /* By the squared distance, so no root is taken for a pixel. */
    for (u32 i = 0U, r = 0U; i < sizeof(rings); i++) {
        while ((r + 1U) * (r + 1U) <= i * 128U) r++;
        int wave = xmb_sine[r * 5U & 1023U] * 11 >> 14;
        int glow = r < 260U ? (int)(260U - r) * 34 / 260 : 0;
        rings[i] = (u8)(112 + wave + glow);
    }
    /* The squared distances separate into a column and a row term.
     * The first index is at most 1111 at 720x480; the second only
     * increases down and across the page. Its saturated tail is constant. */
    u32 dx[BW / 2], ex[BW / 2];
    signed char swirl[2048];
    for (int x = 0; x < BW; x += 2) {
        dx[x / 2] = (u32)((x - 360) * (x - 360) * 3 / 5);
        ex[x / 2] = (u32)((x + 120) * (x + 120) / 3);
    }
    for (u32 i = 0; i < sizeof(rings); i++) swirl[i] = (signed char)((rings[i] - 124) / 2);
    int split = BW / 2;
    for (int y = 0; y < BH; y += 2) {
        int dy = y - 225, ey = y + 190;
        u32 dy2 = (u32)(dy * dy), ey2 = (u32)(ey * ey);
        u8 *out = blade_light + (y / 2) * (BW / 2);
        while (split > 0 && ex[split - 1] + ey2 >= (sizeof(rings) - 1U) * 128U) split--;
        /* Even the full short sine range makes rings 90..167 and
         * swirl -17..21, so the sum cannot require saturation. */
        for (int x = 0; x < split; x++)
            out[x] = (u8)(rings[(dx[x] + dy2) >> 7] + swirl[(ex[x] + ey2) >> 7]);
        for (int x = split; x < BW / 2; x++)
            out[x] = (u8)(rings[(dx[x] + dy2) >> 7] + swirl[sizeof(rings) - 1U]);
    }
}

/* The page of a blade, between two bowed edges: the pattern's brightness plus
 * the row's own shade, looked up in the tone's ramp. */
static void blade_page(int left, int right, u32 tone) {
    u32 ramp[BRAMP_UNDER + 256 + BRAMP_OVER];
    for (int i = 0; i < BRAMP_UNDER + 256 + BRAMP_OVER; i++) {
        int lum = i - BRAMP_UNDER;
        lum = lum < 0 ? 0 : lum > 255 ? 255 : lum;
        ramp[i] = lum < 128 ? blade_mix(tone, 0U, (u32)(128 - lum) * 3U / 2U)
                            : blade_mix(tone, 0xffffffU, (u32)(lum - 128) * 3U / 2U);
    }
    for (int y = 0; y < BH; y++) {
        int from = left + blade_bow[y], to = right - blade_bow[y];
        int shade = y < BHEAD ? -30 + (y - 20) / 4 : y >= BFOOT ? -38 - (y - BFOOT) / 3
                    : y < BHEAD + 10 ? (BHEAD + 10 - y) * 3 : y > BFOOT - 10 ? (y - BFOOT + 10) * 3
                    : (200 - y) / 12;
        const u32 *tones = ramp + BRAMP_UNDER + shade;
        const u8 *lum = blade_light + (y / 2) * (BW / 2);
        u32 *out = blade_back + (u32)y * BW;
        if (from < 0) from = 0;
        if (to > BW) to = BW;
        int x = from;
        if (x < to && (x & 1)) { out[x] = tones[lum[x / 2]]; x++; }
        for (; x + 1 < to; x += 2) out[x] = out[x + 1] = tones[lum[x / 2]];
        if (x < to) out[x] = tones[lum[x / 2]];
    }
}

/* One upright strip of a tab or a rim, following the bow: lean +1 at the left
 * of the screen, -1 at the right. */
static void blade_strip(int x, int width, int lean, u32 light, u32 dark, int y0, int y1) {
    u32 column[32];
    if (width > 32) width = 32;
    for (int i = 0; i < width; i++) column[i] = blade_mix(light, dark, (u32)i * 256U / (u32)width);
    for (int y = y0; y < y1; y++) {
        int at = x + lean * blade_bow[y];
        u32 *out = blade_back + (u32)y * BW;
        for (int i = 0; i < width; i++)
            if (at + i >= 0 && at + i < BW) out[at + i] = column[i];
    }
}

static void blade_fill(int x0, int y0, int x1, int y1, u32 tone, u32 share) {
    if (x0 < 0) x0 = 0;
    if (x1 > BW) x1 = BW;
    if (y0 < 0) y0 = 0;
    if (y1 > BH) y1 = BH;
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++)
            blade_back[y * BW + x] = blade_mix(blade_back[y * BW + x], tone, share);
}

/* A band that fades out to the right: the lit row. */
static void blade_bar(int x, int y, int width, int height, u32 share) {
    for (int row = y; row < y + height; row++) {
        if (row < 0 || row >= BH) continue;
        for (int i = 0; i < width; i++) {
            u32 fade = i < width / 2 ? share : share * (u32)(width - i) / (u32)(width - width / 2);
            if (x + i < 0 || x + i >= BW) continue;
            blade_back[row * BW + x + i] = blade_mix(blade_back[row * BW + x + i], 0xffffffU, fade);
        }
    }
}

static void blade_disc(int cx, int cy, int radius, u32 tone, u32 alpha) {
    for (int y = -radius; y <= radius; y++)
        for (int x = -radius; x <= radius; x++) {
            int d = x * x + y * y - radius * radius;
            u32 a = d <= -radius ? 256U : d >= radius ? 0U
                    : (u32)(radius - d) * 128U / (u32)radius;
            int px = cx + x, py = cy + y;
            if (!a || px < 0 || px >= BW || py < 0 || py >= BH) continue;
            blade_back[py * BW + px] = blade_mix(blade_back[py * BW + px], tone, a * alpha >> 8);
        }
}

/* ---- letters ---- */

/* As xmb_text, in any colour, with a shadow only under light letters. */
static int blade_text(const struct blade_font *font, int x, int y, const char *text, u32 tone,
                      u32 alpha, int limit, int from) {
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x - from, cut;
    if (!alpha || limit <= 0) return x;
    if (blade_coded(text)) {
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - 4 * font->old_scale < 0 || y + 4 * font->old_scale >= BH) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale,
                          blade_mix(blade_back[y * BW + x], tone, alpha), fits);
        return x + blade_width(font, text);
    }
    text = look_said(text);
    cut = !from && blade_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = blade_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        if (pen >= x) {
            if ((tone & 0xffU) > 0x90U)
                blade_mask(pen + g->left + 1, top + g->top + 1, font->bits + g->at, g->width,
                         g->height, g->width, g->height, 0U, alpha * 110U >> 8);
            blade_mask(pen + g->left, top + g->top, font->bits + g->at, g->width,
                     g->height, g->width, g->height, tone, alpha);
        }
        pen += g->advance;
    }
    if (cut) pen = blade_text(font, pen, y, "...", tone, alpha, limit, 0);
    return pen;
}

/* A tab's name, turned to read downwards, its middle at cx and its start at y. */
static void blade_turned(int cx, int y, const char *text, u32 tone, u32 alpha) {
    const struct blade_font *font = &blade_mid;
    int pen = y;
    if (blade_coded(text)) return; /* its letters can't be turned: the header names it */
    while (*text) {
        const struct xmb_glyph *g = blade_next_glyph(font, &text);
        const u8 *mask = font->bits + g->at;
        /* A line of letters is about ascent high: its middle goes to cx. */
        int base = cx + font->ascent * 55 / 100;
        for (int row = 0; row < g->height; row++) {
            int x = base - g->top - row;
            for (int column = 0; column < g->width; column++) {
                int py = pen + g->left + column;
                u32 a = mask[row * g->width + column];
                if (!a || x < 0 || x >= BW || py < 0 || py >= BH) continue;
                blade_back[py * BW + x] = blade_mix(blade_back[py * BW + x], tone, a * alpha >> 8);
            }
        }
        pen += g->advance;
    }
}

/* Small letters only, as the tabs have them. */
static const char *blade_lower(const char *label, char *out, u32 size) {
    u32 n = 0U;
    if (blade_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && n + 2U < size; at++) {
        if (marked && look_accented(label[at], 0, out + n)) {
            n += 2U;
            continue;
        }
        out[n++] = label[at] >= 'A' && label[at] <= 'Z' ? (char)(label[at] + 32) : label[at];
    }
    out[n] = 0;
    return out;
}

/* ---- where the screen is (as xmbird has it) ---- */

static u32 blade_categories(u8 *row, u32 *muted) {
    return menu_page_rows(MENU_NODE_HOME, row, muted);
}

static void blade_where(u32 *root, u32 *level) {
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

/* A blade is always open: Home only stands for one that has nothing. */
static __attribute__((noinline, minsize)) void open_place(u32 item);

static void blade_settle(void) {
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
        selection = blade_memory[root] < current_count() ? blade_memory[root] : 0U;
}

static void blade_category(int direction) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U, keep;
    blade_where(&root, &level);
    count = blade_categories(row, &muted);
    while (at < count && row[at] != root) at++;
    if (direction < 0 ? !at : at + 1U >= count) return;
    at += (u32)direction;
    keep = view == VIEW_MENU && !menu_page ? 0U : selection;
    blade_memory[root] = (u16)keep;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[at]);
    chime('1'); /* the look's sideways sound */
}

/* 1: done here, 2: go back a folder. */
static int look_press(u32 code, int *redraw) {
    u32 root, level;
    int top;
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    blade_where(&root, &level);
    top = !level;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
        if (top) {
            blade_category(code == BTN_DPAD_LEFT ? -1 : 1);
            *redraw = 1;
            return 1;
        }
        return code == BTN_DPAD_LEFT ? 2 : 1;
    }
    if (code == BTN_SOUTH && top && pending_replacement != PENDING_REPLACEMENT_CONFIRM &&
        !(view == VIEW_RECENT && (recent_origin.view != VIEW_MENU || recent_origin.page)))
        return 1;
    return 0;
}

/* ---- the blades ---- */

/* Where each tab stands when blade `open` is the open one. */
static void blade_layout(int count, int open, int *x, int *width) {
    int left = BEDGE, right = BW - BEDGE;
    for (int i = 0; i <= open; i++) {
        width[i] = i == open ? BTAB_OPEN : open - i <= 2 ? BTAB : BTAB_FAR;
        x[i] = left;
        left += width[i];
    }
    for (int i = count - 1; i > open; i--) {
        width[i] = i - open <= 3 ? BTAB : BTAB_FAR;
        right -= width[i];
        x[i] = right;
    }
}

struct blade_stack {
    int count, x[MENU_ROWS_MAX], width[MENU_ROWS_MAX], left, right;
    u8 node[MENU_ROWS_MAX];
    u32 muted;
};

/* The tabs for a place between two blades (q8: blades in 1/256), and the room
 * between the two stacks for the pages. */
static void blade_stack_at(struct blade_stack *s, int q8) {
    int low = q8 >> 8, part = q8 & 255;
    int x2[MENU_ROWS_MAX], width2[MENU_ROWS_MAX];
    s->count = (int)blade_categories(s->node, &s->muted);
    if (low >= s->count - 1) low = s->count - 1, part = 0;
    blade_layout(s->count, low, s->x, s->width);
    s->left = s->x[low] + s->width[low];
    s->right = low + 1 < s->count ? s->x[low + 1] : BW - BEDGE;
    if (!part) return;
    blade_layout(s->count, low + 1, x2, width2);
    /* The pages reach from the old left stack to the new right one. */
    s->right = low + 2 < s->count ? x2[low + 2] : BW - BEDGE;
    for (int i = 0; i < s->count; i++) {
        s->x[i] += (x2[i] - s->x[i]) * part / 256;
        s->width[i] += (width2[i] - s->width[i]) * part / 256;
    }
}

/* A tab: pale silver with its name; the open one takes its page's colour. */
static void blade_tab(const struct blade_stack *s, int i, int lit, u32 dim) {
    int x = s->x[i], width = s->width[i], lean = 1;
    u32 tone = blade_tone(s->node[i]);
    u32 light = BNIGHT ? 0x50545eU : 0xfcfcfdU, dark = BNIGHT ? 0x272a31U : 0xc6c9ceU;
    u32 low = BNIGHT ? 0x3f434cU : 0xd6d8dcU, low_dark = BNIGHT ? 0x20232aU : 0x9a9da4U;
    if (x + width / 2 > BW / 2) lean = -1;
    if (lit) low = blade_mix(tone, 0xffffffU, 96U), low_dark = blade_mix(tone, 0U, 40U);
    light = blade_mix(light, 0U, dim), dark = blade_mix(dark, 0U, dim);
    low = blade_mix(low, 0U, dim), low_dark = blade_mix(low_dark, 0U, dim);
    blade_strip(x, width, lean, light, dark, 0, BH);
    if (width >= BTAB - 6) {
        /* The name's own tongue, with a rounded shoulder above and below. */
        for (int y = 82; y < 398; y++) {
            int in = y < 92 ? (92 - y) * (92 - y) / 12 : y > 388 ? (y - 388) * (y - 388) / 12 : 0;
            blade_strip(x + 3 + in, width - 3 - in, lean, low, low_dark, y, y + 1);
        }
    }
    blade_strip(x + width - 1, 1, lean, blade_mix(0x55585eU, 0U, dim), 0x55585eU, 0, BH);
    blade_strip(x, 1, lean, blade_mix(BNIGHT ? 0x6a6f7aU : 0xffffffU, 0U, dim), BNIGHT ? 0x6a6f7aU : 0xffffffU, 0, BH);
    if (width >= BTAB - 2 && !(dim && x < BSHEET_RIGHT)) {
        char words[32];
        const char *name = blade_lower(menu_node[s->node[i]].label, words, sizeof(words));
        u32 alpha = (s->muted >> i & 1U) ? 100U : 230U;
        blade_turned(x + width / 2 + 1 + lean * blade_bow[140], 100, name,
                     blade_mix(BNIGHT ? 0xeef0f4U : 0x23252aU, 0U, dim), alpha);
    }
}

/* The pale rims at the two sides of the screen. */
static void blade_rims(u32 dim) {
    u32 a = blade_mix(BNIGHT ? 0x30333bU : 0xd9dbdfU, 0U, dim);
    u32 b = blade_mix(BNIGHT ? 0x4a4e58U : 0xfdfdfdU, 0U, dim);
    u32 tones[BEDGE + BBOW + 1];
    for (int y = 0, width = 0; y < BH; y++) {
        u32 *out = blade_back + (u32)y * BW;
        int rim = BEDGE + blade_bow[y];
        /* The shading changes only where the width does. */
        if (rim != width) {
            width = rim;
            for (int x = 0; x < width; x++) tones[x] = blade_mix(a, b, (u32)x * 256U / (u32)width);
        }
        for (int x = 0; x < width; x++) out[x] = out[BW - 1 - x] = tones[x];
    }
}

/* ---- rows ---- */

struct blade_look {
    u32 ink, lit_ink, rule, rule_share, bar;
    int white_icons;
};

static void blade_icon(int cx, int cy, u32 icon, int size, u32 tone, u32 alpha) {
    const u8 *mask = size <= 36 ? xmb_icons_half + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE / 4)
                                : xmb_icons + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE);
    int side = size <= 36 ? XMB_ICON_SIZE / 2 : XMB_ICON_SIZE;
    int x = cx - size / 2, y = cy - size / 2;
    blade_mask(x + 1, y + 2, mask, side, side, size, size, 0U, alpha * 80U >> 8);
    blade_mask(x, y, mask, side, side, size, size, tone, alpha);
}

static int blade_first(u32 count) {
    int first = (int)selection - 3;
    if (first > (int)count - BROWS) first = (int)count - BROWS;
    return first < 0 ? 0 : first;
}

static int blade_has_values(void) {
    u32 count = current_count();
    for (u32 i = (u32)blade_first(count), n = 0U; i < count && n < BROWS; i++, n++) {
        const char *name = "";
        if (blade_row_value(item_on_row(i), &name)) return 1;
    }
    return 0;
}

/* Words broken into lines. Returns where the next one would stand. */
static int blade_wrap(const struct blade_font *font, int x, int y, int step, const char *text,
                      u32 tone, u32 alpha, int width, int lines) {
    char line[96];
    while (*text && lines--) {
        u32 n = 0U, fit = 0U;
        while (text[n] && n + 1U < sizeof(line)) {
            line[n] = text[n];
            n++;
            line[n] = 0;
            if (text[n] == ' ' || !text[n]) {
                if (blade_width(font, line) > width) break;
                fit = n;
            }
        }
        if (!fit) fit = n;
        line[fit] = 0;
        /* The last line says there is more by its three dots. */
        (void)blade_text(font, x, y, !lines && text[fit] ? text : line, tone, alpha, width, 0);
        text += fit;
        while (*text == ' ') text++;
        y += step;
    }
    return y;
}

/* The rows from x to right. */
static void blade_list(int x, int right, const struct blade_look *look) {
    u32 count = current_count(), alpha = blade_alpha;
    int first = blade_first(count);
    if (!count) {
        if (view != VIEW_MENU)
            (void)blade_text(&blade_mid, x + 40, BROW_Y, menu_word[WORD_LOADING], look->ink,
                             alpha, right - x - 40, 0);
        return;
    }
    for (int n = 0; n < BROWS && first + n < (int)count; n++) {
        char title[96], system[48];
        const char *name, *value, *under = 0;
        u32 row = (u32)(first + n), item = item_on_row(row), a = alpha, ink;
        int y = BROW_Y + n * BROW_STEP, lit = row == selection, is_name = 0;
        int text_x = x + 40, end, limit, from = 0;
        name = item_name(item);
        if (lit) look_chosen(y - 19, y + 20);
        if (!name) continue;
        if (view == VIEW_MENU && row_is_muted(row)) a = a * 2U / 5U;
        value = blade_row_value(item, &name);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = blade_title(name, title, sizeof(title));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY)
            name = blade_name(name, title, sizeof(title));
        else name = blade_system(name, title, sizeof(title));
        ink = lit ? look->lit_ink : look->ink;
        if (lit) blade_bar(x, y - 19, right - x, 39, look->bar * alpha >> 8);
        blade_fill(x + 4, y + 20, right - 6, y + 21, look->rule, look->rule_share * alpha >> 8);
        blade_icon(x + 20, y, blade_item_icon(item), 26,
                   look->white_icons && !lit ? 0xffffffU : 0x2c2f36U, a);
        limit = right - 12 - text_x;
        if (value) {
            char words[64];
            const char *shown = blade_title(value, words, sizeof(words));
            int width = blade_width(&blade_mid, shown), at = right - 24 - width;
            (void)blade_text(&blade_mid, at, y, shown, ink, a, width + 4, 0);
            if (lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                (void)blade_text(&blade_mid, at - 18, y, "<", ink, a, 20, 0);
                (void)blade_text(&blade_mid, right - 18, y, ">", ink, a, 20, 0);
            }
            limit = at - 24 - text_x;
        }
        if (lit) {
            under = selected_note();
            if (!under && item < ITEM_MEDIA && view != VIEW_GAMES) {
                under = blade_system(catalog_system_name(catalog_entry_system(item)),
                                   system, sizeof(system));
                is_name = 1;
            }
        }
        /* Nothing runs by on its own here: a lit name too long for its row
         * goes onto two small lines. */
        if (lit && !value && !blade_coded(name) && blade_width(&blade_mid, name) > limit) {
            (void)blade_wrap(&blade_small, text_x, y - 9, 18, name, ink, a, limit, 2);
            continue;
        }
        end = blade_text(&blade_mid, text_x, under ? y - 7 : y, name, ink, a, limit, from);
        if (under && !is_name && blade_coded(under)) {
            /* The menu's own letters are twice as tall as the small type:
             * at half size the note stays under the name. */
            draw_text_limited(text_x, y + 9, under, 1,
                              blade_mix(blade_back[(y + 11) * BW + text_x], ink, a * 3U / 4U),
                              (u32)limit / 6U);
        } else if (under) {
            char note[96];
            (void)blade_text(&blade_small, text_x, y + 11,
                             is_name ? under : blade_note(under, note, sizeof(note)),
                             ink, a * 3U / 4U, limit, 0);
        } else if (!value && view != VIEW_FAVORITES && is_item_favorite(item)) {
            blade_icon(end + 14 < right - 12 ? end + 14 : right - 12, y, XI_STAR, 16,
                       0x2c2f36U, a);
        }
    }
}

/* Right of a short menu: what the lit row is. */
static void blade_pane(int x, int right) {
    char title[96], words[96];
    u32 item, count = current_count(), alpha = blade_alpha;
    const char *name, *note;
    int centre = (x + right) / 2, width = right - x - 16;
    if (!count || selection >= count) return;
    item = item_on_row(selection);
    name = item_name(item);
    if (!name) return;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = blade_title(name, title, sizeof(title));
    else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = blade_name(name, title, sizeof(title));
    else name = blade_system(name, title, sizeof(title));
    blade_disc(centre, 136, 46, 0xffffffU, 70U * alpha >> 8);
    blade_icon(centre, 136, blade_item_icon(item), 56, 0xffffffU, alpha);
    blade_fill(x + 4, 200, right - 8, 201, 0U, 46U * alpha >> 8);
    int y = blade_wrap(&blade_mid, x + 8, 226, 28, name, 0x101216U, alpha, width, 2);
    note = selected_note();
    if (note) (void)blade_wrap(&blade_mid, x + 8, y + 6, 28,
                               blade_note(note, words, sizeof(words)), 0x202329U,
                               alpha * 4U / 5U, width, 4);
}

/* The tile under the picture that says what is known of the game. Returns
 * where it starts. */
static int blade_details(int right, int bottom, int width) {
    struct look_lines details;
    if (blade_alpha < 256U || !look_lines(&details, blade_note)) return bottom;
    int x = right - width, y = bottom - 52;
    blade_fill(x - 4, y, right + 4, bottom + 4, 0xffffffU, 225U);
    (void)blade_wrap(&blade_mid, x + 4, y + 18, 24, details.who, 0x101216U, 256U, width - 8, 1);
    (void)blade_wrap(&blade_mid, x + 4, y + 42, 24, details.what, 0x50555eU, 256U, width - 8, 1);
    return y - 4;
}

static void blade_picture(int right, int bottom) {
    int x, y;
    int pictured = view_takes_pictures() && picture_width && picture_item == selected_game();
    bottom = blade_details(right, bottom, pictured && picture_width > 240U ? (int)picture_width : 240);
    if (!pictured) return;
    x = right - (int)picture_width;
    y = bottom - (int)picture_height;
    if (x < 0 || y < 0 || blade_alpha < 256U) return;
    blade_fill(x - 4, y - 4, x + (int)picture_width + 4, y + (int)picture_height + 4,
               0xffffffU, 200U);
    art_draw(blade_back + (u32)y * BW + (u32)x, BW, picture_blocks, picture_width, picture_height);
}

/* ---- header and footer ---- */

/* The time and the battery, ending at right. Returns where they start. */
BAR_PUT(bladebird_mark_put, blade_fill(x, y, x + 1, y + 1, colour, share))

static int blade_status(int right, u32 ink) {
    char text[24];
    struct blade_date now = blade_now();
    u32 length = 0U, hour = now.hour;
    int x = right, y = 36;
    if (blade_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    if (blade_clock.twelve) {
        text[length++] = ' ';
        text[length++] = now.hour < 12U ? 'A' : 'P';
        text[length++] = 'M';
    }
    text[length] = 0;
    if (bar_clock()) {
        x -= blade_width(&blade_small, text);
        (void)blade_text(&blade_small, x, y, text, ink, 256U, 120, 0);
        x -= 14;
    }
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? 0x8ee08eU : ink;
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        if (bar_battery_percent()) {
            x -= blade_width(&blade_small, text);
            (void)blade_text(&blade_small, x, y, text, ink, 256U, 60, 0);
            x -= 7;
        }
        if (bar_battery_icon()) {
            x -= 27;
            blade_fill(x, y - 7, x + 24, y - 5, tone, 256U), blade_fill(x, y + 5, x + 24, y + 7, tone, 256U);
            blade_fill(x, y - 7, x + 2, y + 7, tone, 256U), blade_fill(x + 22, y - 7, x + 24, y + 7, tone, 256U);
            blade_fill(x + 24, y - 3, x + 27, y + 3, tone, 256U);
            blade_fill(x + 4, y - 3, x + 4 + battery_percent * 16 / 100, y + 3, tone, 256U);
            x -= 7;
        }
    }
    return draw_bar_smooth(bladebird_mark_put, x - 3, y - 9, ink, BAR_REGULAR);
}

static void blade_dot(int x, int y, int w, int h, u32 tone) { blade_fill(x, y, x + w, y + h, tone, 256U); }
static int blade_hint(int x, const char *button, const char *word, u32 ink) {
    char title[48];
    const char *name = blade_note(word, title, sizeof(title));
    int width = blade_width(&blade_small, name);
    x -= width;
    (void)blade_text(&blade_small, x, 446, name, ink, 230U, width + 4, 0);
    x -= 16;
    blade_disc(x, 447, 10, bird_key_fill(button, 0xf2f3f5U), 256U);
    width = blade_width(&blade_small, button);
    (void)blade_text(&blade_small, x - width / 2, 447, bird_key_mark(button), bird_key_ink(button, 0x202328U), 256U, width + 4, 0);
    bird_key_over(button, x, 447, 20, bird_key_ink(button, 0x202328U), blade_dot);
    return x - 24;
}

static void blade_footer(int left, int right, u32 ink) {
    const char *action = selected_action();
    int x = right;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = blade_hint(x, "B", menu_word[WORD_KEEP], ink);
        (void)blade_hint(x, "A", menu_word[WORD_REPLACE], ink);
    } else {
        u32 root, level;
        blade_where(&root, &level);
        if (action) x = blade_hint(x, "A", action, ink);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            x = blade_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                             selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK], ink);
        if (selected_can_be_favorite())
            x = blade_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO], ink);
        if (random_scope() != RANDOM_NONE) (void)blade_hint(x, "X", menu_word[WORD_RANDOM], ink);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = blade_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                   ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title));
        int end = blade_text(&blade_small, left, 468, head, ink, 230U, 110, 0);
        (void)blade_text(&blade_small, end + 8, 468, pending_launch_name(&pending_launch), ink,
                         230U, right - end - 8, 0);
    }
}

/* The name of the place: the folder the person is in. */
static const char *blade_place(u32 root, char *out, u32 size) {
    u32 node = view == VIEW_MENU ? (menu_page ? menu_page : root) : view_node();
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return blade_system(catalog_system_name(active_system), out, size);
    if (view == VIEW_COLLECTION) return blade_name(open_name, out, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return blade_name(item_name(ITEM_CATEGORY | active_media_category), out, size);
    return blade_title(menu_node[node].label, out, size);
}

/* ---- the screens ---- */

/* Pages, tabs and rims at rest. */
static void blade_chrome(const struct blade_stack *s, int low, u32 dim) {
    blade_page(s->left - BBOW, s->right + BBOW, blade_tone(s->node[low]));
    for (int i = 0; i < s->count; i++)
        if (s->x[i] < BW / 2) blade_tab(s, i, i == low, dim);
    for (int i = s->count - 1; i >= 0; i--)
        if (s->x[i] >= BW / 2) blade_tab(s, i, 0, dim);
    blade_rims(dim);
}

/* Between two blades: the moving tab has its own page on its right, and lies
 * over both. */
static void blade_moving_chrome(const struct blade_stack *s, int q8, u32 dim) {
    int low = q8 >> 8, moving;
    if (low >= s->count - 1) low = s->count - 2;
    moving = s->x[low + 1] + s->width[low + 1] / 2;
    blade_page(s->left - BBOW, moving + BBOW, blade_tone(s->node[low]));
    blade_page(moving - BBOW, s->right + BBOW, blade_tone(s->node[low + 1]));
    for (int i = 0; i < s->count; i++)
        if (i != low + 1 && s->x[i] < BW / 2) blade_tab(s, i, i == low, dim);
    for (int i = s->count - 1; i >= 0; i--)
        if (i != low + 1 && s->x[i] >= BW / 2) blade_tab(s, i, 0, dim);
    blade_tab(s, low + 1, 1, dim);
    blade_rims(dim);
}

/* The words on the open blade's page. */
static void blade_words(const struct blade_stack *s, u32 root) {
    static const struct blade_look look = {0x0e1013, 0x000000, 0x000000, 46U, 200U, 1};
    char title[64];
    int x = s->left + 18, right = s->right - 16, status;
    if (!blade_alpha) return;
    status = blade_status(right, 0xffffffU);
    (void)blade_text(&blade_big, x, 37, blade_place(root, title, sizeof(title)), 0xffffffU,
                     blade_alpha, status - x - 14, 0);
    if (view != VIEW_MENU || menu_page) {
        if (view == VIEW_MENU && right - x >= 460 && !blade_has_values()) {
            blade_list(x, x + 300, &look);
            blade_pane(x + 312, right);
        } else {
            blade_list(x, right, &look);
        }
        blade_picture(right - 4, BFOOT - 8);
    }
    blade_footer(x, right, 0xffffffU);
}

/* Silver from the left edge to `right`, with the blade's name on a tab. */
static void blade_sheet(int right, u32 root) {
    for (int y = 0; y < BH; y++) {
        int to = right - blade_bow[y];
        u32 base;
        u32 *out = blade_back + (u32)y * BW;
        if (y < BHEAD) base = blade_mix(0x8d908bU, 0x62655fU, (u32)y * 256U / BHEAD);
        else if (y >= BFOOT) base = blade_mix(0x6a6d67U, 0x8a8d87U, (u32)(y - BFOOT) * 256U / (BH - BFOOT));
        else base = blade_mix(0xf0f1efU, 0xc9ccc7U, (u32)(y - BHEAD) * 256U / (BFOOT - BHEAD));
        if (BNIGHT) base = blade_mix(base, 0x14161bU, 216U);
        for (int x = 0; x < to && x < BW; x++)
            out[x] = blade_mix(base, 0U, x < 90 ? (u32)(90 - x) / 2U : 0U);
    }
    blade_strip(right - 22, 22, -1, BNIGHT ? 0x50545eU : 0xf6f7f5U, BNIGHT ? 0x272a31U : 0xb9bcb6U, 0, BH);
    for (int y = 96; y < 384; y++) {
        int in = y < 106 ? (106 - y) * (106 - y) / 12 : y > 374 ? (y - 374) * (y - 374) / 12 : 0;
        blade_strip(right - 19 + in, 19 - in, -1, BNIGHT ? 0x3f434cU : 0xd2d5cfU,
                    BNIGHT ? 0x20232aU : 0x9b9e98U, y, y + 1);
    }
    blade_strip(right - 1, 2, -1, 0x4a4d47U, 0x4a4d47U, 0, BH);
    {
        char words[32];
        blade_turned(right - 11 - blade_bow[160], 116,
                     blade_lower(menu_node[root].label, words, sizeof(words)),
                     BNIGHT ? 0xeef0f4U : 0x23252aU, 230U);
    }
}

static const char *blade_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return blade_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return blade_system(name, out, size);
    return blade_name(name, out, size);
}

/* The sheet's dark words and rules turn light on graphite. */
#define BSHEET(tone) (BNIGHT ? blade_mix(0xffffffU, (tone), 30U) : (tone))

static void blade_add(int left, int right) {
    char title[96];
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    (void)blade_text(&blade_mid, left, 88, blade_item_title(add_item, title, sizeof(title)),
                     BSHEET(0x1c1f24U), 256U, right - left, 0);
    blade_fill(left, 108, right, 109, BSHEET(0U), 70U);
    for (u32 i = first; i < count && i < first + 7U; i++) {
        char label[96];
        int y = 134 + (int)(i - first) * 40;
        if (i == selection) blade_bar(left, y - 19, right - left, 39, 256U);
        blade_fill(left, y + 20, right, y + 21, BSHEET(0U), 40U);
        (void)blade_text(&blade_mid, left + 40, y, blade_item_title(item_on_row(i), label, sizeof(label)),
                         i == selection ? 0x14171bU : BSHEET(0x14171bU), 256U, right - left - 60, 0);
        if (add_row_is_member(i)) blade_icon(left + 20, y, XI_STAR, 22, i == selection ? 0x2c2f36U : BSHEET(0x2c2f36U), 256U);
    }
}

static void blade_choices(int left, int right) {
    char title[96];
    (void)blade_text(&blade_mid, left, 92, blade_item_title(choices.item, title, sizeof(title)),
                     BSHEET(0x1c1f24U), 256U, right - left, 0);
    blade_fill(left, 114, right, 115, BSHEET(0U), 70U);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = blade_title(row ? choices_power_text() : choices_core_text(),
                                      words, sizeof(words));
        int y = 184 + (int)row * 96;
        int fixed = !row && !choices.emulators;
        u32 alpha = fixed ? 110U : 256U;
        (void)blade_text(&blade_small, left, y - 38,
                         blade_note(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                         BSHEET(0x3a3e45U), 256U, 260, 0);
        if (row == selection) blade_bar(left, y - 19, right - left, 39, 256U);
        blade_fill(left, y + 20, right, y + 21, BSHEET(0U), 40U);
        (void)blade_text(&blade_mid, left + 24, y, value, row == selection ? 0x14171bU : BSHEET(0x14171bU), alpha, right - left - 48, 0);
        if (!fixed) {
            (void)blade_text(&blade_mid, left + 4, y, "<", row == selection ? 0x14171bU : BSHEET(0x14171bU), alpha, 20, 0);
            (void)blade_text(&blade_mid, right - 16, y, ">", row == selection ? 0x14171bU : BSHEET(0x14171bU), alpha, 20, 0);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)blade_text(&blade_small, left, 342, blade_note(note, words, sizeof(words)), BSHEET(0x3a3e45U),
                         256U, right - left, 0);
    }
}

static void blade_search(int left, int right) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    blade_fill(left, 70, right, 106, 0xffffffU, BNIGHT ? 36U : 220U);
    blade_icon(left + 20, 88, XI_SEARCH, 26, BSHEET(0x2c2f36U), 256U);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = blade_text(&blade_mid, left + 40, 88, text, BSHEET(0x14171bU), 256U, right - left - 100, 0);
        blade_fill(end + 3, 77, end + 5, 99, BSHEET(0x14171bU), 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)blade_text(&blade_small, right - 10 - blade_width(&blade_small, text), 89, text, BSHEET(0x3a3e45U),
                         256U, 80, 0);
    } else {
        char hint[48];
        (void)blade_text(&blade_mid, left + 40, 88,
                         blade_note(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)), BSHEET(0x60646cU),
                         256U, right - left - 60, 0);
    }
    if (length && !search_count) {
        char words[48];
        (void)blade_text(&blade_mid, left + 40, 130,
                         blade_note(menu_word[WORD_NO_MATCH], words, sizeof(words)), BSHEET(0x3a3e45U),
                         256U, 400, 0);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 128 + (int)i * 34;
        u32 row = first + i, item = item_on_row(row);
        if (row == selection) blade_bar(left, y - 16, right - left, 33, 256U);
        blade_icon(left + 20, y, XI_GAME, 24, row == selection ? 0x2c2f36U : BSHEET(0x2c2f36U), 256U);
        (void)blade_text(&blade_mid, left + 40, y, blade_item_title(item, title, sizeof(title)),
                         row == selection ? 0x14171bU : BSHEET(0x14171bU), 256U, right - left - 48, 0);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = left + 30 + (int)search_key_column(key) * 52;
        int y = 278 + (int)search_key_row(key) * 37;
        int width = wide ? 104 : 52;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : blade_note(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                       word, sizeof(word));
        blade_fill(x + 2, y - 16, x + width - 2, y + 17, lit ? 0x2f6a10U : 0xffffffU,
                   lit ? 256U : BNIGHT ? 34U : 150U);
        (void)blade_text(wide ? &blade_small : &blade_mid,
                         x + (width - blade_width(wide ? &blade_small : &blade_mid, label)) / 2, y, label,
                         lit ? 0xffffffU : BSHEET(0x14171bU), 256U, width, 0);
    }
}

/* How long a movement takes. Built with -DLOOK_ANIMATE_AFTER_APPS there is
 * none until applications are ready: each press cuts straight to its end. */
static u32 blade_ms(u32 ms) {
#ifdef LOOK_ANIMATE_AFTER_APPS
    return look_may_animate() ? ms : 0U;
#else
    return ms;
#endif
}

/* A movement's share done, 0 to 256, quick at first. */
static int blade_eased(u64 started, u64 now, u32 ms) {
    u32 t, left;
    if (!started || !ms) return 256;
    if (now <= started) return 0;
    t = (u32)(now - started);
    if (t >= ms) return 256;
    left = 256U - t * 256U / ms;
    return 256 - (int)(left * left >> 8);
}

/* Notes what changed since the last frame and starts moving towards it. */
static void blade_follow(u64 now, u32 root, u32 level, u32 category, u32 sheet) {
    u32 place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    int cat_to = (int)category * 256;
    int eased = blade_eased(blade_at.swept, now, BSWEEP_MS);
    int cat_now = blade_at.cat_from + (blade_at.cat_to - blade_at.cat_from) * eased / 256;
    if (blade_at.root == 99999U) {
        blade_at.cat_from = blade_at.cat_to = cat_to;
    } else if (cat_to != blade_at.cat_to) {
        /* A second press while one blade moves: go on from where it is, and
         * from no more than one blade away. */
        if (cat_to - cat_now > 256) cat_now = cat_to - 256;
        if (cat_now - cat_to > 256) cat_now = cat_to + 256;
        blade_at.cat_from = cat_now, blade_at.cat_to = cat_to;
        /* One step already, so the first frame shows the press. */
        blade_at.swept = now - BFRAME_MS;
        blade_at.faded = blade_at.swept + BSWEEP_MS;
    } else if (sheet && !blade_at.sheet) {
        blade_at.slid = now - BFRAME_MS;
    } else if (level != blade_at.level || view != blade_at.view || place != blade_at.place) {
        blade_at.faded = now - BFRAME_MS;
    }
    blade_at.root = root, blade_at.level = level, blade_at.view = view, blade_at.place = place;
    blade_at.sheet = sheet;
}

/* What stands still, kept: a press that only moves the lit row copies it and
 * draws the words. */
static u32 blade_kept[BW * BH] __attribute__((aligned(4096)));
static u64 blade_kept_for; /* 0: nothing */

static void blade_copy(u32 *to, const u32 *from) {
    for (u32 i = 0U; i < BW * BH; i += 2U) *(u64 *)(to + i) = *(const u64 *)(from + i);
}

static u64 blade_key(const struct blade_stack *s, u32 category, u32 sheet, u32 root) {
    u64 key = 1469598103934665603UL;
    for (int i = 0; i < s->count; i++) key = (key ^ s->node[i]) * 1099511628211UL;
    key = (key ^ s->muted) * 1099511628211UL;
    key = (key ^ look_theme) * 1099511628211UL;
    key = (key ^ (category | sheet << 8 | (sheet ? root : 0U) << 16)) * 1099511628211UL;
    return key | 1U;
}

static void blade_compose(void) {
    struct blade_stack s;
    u32 root, level, category = 0U, sheet;
    u64 now = boot_ms();
    int q8, eased, in = 256, rest;
    volatile u8 *display = fb;
    static const struct blade_look silvers[2] = {
        {0x1c1f24, 0x000000, 0x000000, 40U, 256U, 0},
        {0xeef0f4, 0x14171b, 0xffffff, 26U, 230U, 1},
    };
    blade_make_tables();
    blade_where(&root, &level);
    s.count = (int)blade_categories(s.node, &s.muted);
    while ((int)category + 1 < s.count && s.node[category] != root) category++;
    sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH ||
            (view != VIEW_MENU && level);
    blade_follow(now, root, level, category, sheet);
    eased = blade_eased(blade_at.swept, now, blade_ms(BSWEEP_MS));
    q8 = blade_at.cat_from + (blade_at.cat_to - blade_at.cat_from) * eased / 256;
    blade_alpha = (u32)blade_eased(blade_at.faded, now, blade_ms(BLADE_FADE_MS));
    if (sheet) in = blade_eased(blade_at.slid, now, blade_ms(BSHEET_MS));
    blade_stack_at(&s, q8);
    fb = (volatile u8 *)blade_back;
    rest = !(q8 & 255) && in == 256;
    if (rest) {
        u64 key = blade_key(&s, category, sheet, root);
        if (key != blade_kept_for) {
            blade_chrome(&s, (int)category, sheet ? 190U : 0U);
            if (sheet) blade_sheet(BSHEET_RIGHT, root);
            blade_copy(blade_kept, blade_back);
            blade_kept_for = key;
        } else {
            blade_copy(blade_back, blade_kept);
        }
    } else if (sheet) {
        /* The dashboard behind, darker the further the sheet is in. */
        blade_chrome(&s, (int)category, (u32)in * 190U / 256U);
        blade_sheet(BSHEET_RIGHT * in / 256, root);
    } else {
        blade_moving_chrome(&s, q8, 0U);
    }
    if (rest && !sheet) {
        blade_words(&s, root);
    } else if (rest) {
        char title[64];
        int left = 40, end = BSHEET_RIGHT - 40, status;
        const char *head = view == VIEW_ADD ? "Add to" : view == VIEW_CHOICES ? "Options"
                           : view == VIEW_SEARCH ? "Search"
                           : blade_place(root, title, sizeof(title));
        blade_alpha = 256U;
        status = blade_status(end, 0xffffffU);
        (void)blade_text(&blade_big, left, 37, head, 0xffffffU, 256U, status - left - 14, 0);
        if (view == VIEW_ADD) blade_add(left, end);
        else if (view == VIEW_CHOICES) blade_choices(left, end);
        else if (view == VIEW_SEARCH) blade_search(left, end);
        else {
            blade_list(left - 6, end, &silvers[BNIGHT]);
            blade_picture(end - 4, BFOOT - 8);
        }
        blade_footer(left, end, 0xffffffU);
    }
    fb = display;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &s.muted);
    {
        const u64 *from = (const u64 *)blade_back;
        volatile u64 *to = (volatile u64 *)fb;
        BIRD_PROFILE_RECTANGLE(0, 0, BW, BH);
        for (u32 n = BW * BH / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
}

static int blade_moving(void) {
    u64 now = boot_ms(), end, other;
    if (!blade_shown || saver || menu_dim_level) return 0;
    end = blade_at.swept ? blade_at.swept + blade_ms(BSWEEP_MS) : 0U;
    other = blade_at.faded ? blade_at.faded + blade_ms(BLADE_FADE_MS) : 0U;
    if (other > end) end = other;
    other = blade_at.slid ? blade_at.slid + blade_ms(BSHEET_MS) : 0U;
    if (other > end) end = other;
    return end && now < end + BFRAME_MS;
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    blade_settle();
    blade_read_clock();
    blade_compose();
    blade_shown = 1;
    blade_next_ms = boot_ms() + BFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the first blade, without words. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    blade_make_tables();
    blade_page(BEDGE, BW - BEDGE, blade_tone(MENU_NODE_PLAY));
    blade_rims(0U);
    for (u32 i = 0U; i < BW * BH; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(blade_back + i);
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
    if (!blade_moving()) return timeout_ms;
    wait = blade_next_ms > now ? blade_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
#ifdef LOOK_ANIMATE_AFTER_APPS
    (void)look_hold_over(now);
#endif
    if (!blade_moving() || now < blade_next_ms) return;
    blade_next_ms = now + BFRAME_MS;
    blade_compose();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void blade_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        blade_fill(x0 + in, y, (x0 + in) + (x1 - x0 - 2 * in), (y) + (1), tone, 256U);
    }
}

/* A blade pulled out: silver, with the coloured edges of the others at its left. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 18;

    blade_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x6c7178U);
    blade_slab(x0, top, x1, bottom, r, 0xe4e6eaU);
    blade_fill(x0, top + 18, x0 + 8, bottom - 18, 0x3f9b3fU, 256U);
    blade_fill(x0 + 8, top + 6, x0 + 14, bottom - 6, 0xd9761fU, 256U);
    (void)blade_text(&blade_big, x0 + 26, top + 30, v->title, 0x1c1f24U, 256U, 220, 0);
    if (v->battery[0])
        (void)blade_text(&blade_small, x1 - 26 - blade_width(&blade_small, v->battery), top + 30, v->battery, 0x5a6068U, 256U, 90, 0);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0xffffffU : 0x1c1f24U;
        if (lit) blade_fill(x0 + 22, mid - 21, x1 - 12, mid + 21, 0x3f9b3fU, 256U);
        if (row == v->light) {
            (void)blade_text(&blade_mid, end - 10, mid, ">", tone, 256U, 20, 0), end -= 22;
            end -= blade_width(&blade_mid, v->value);
            (void)blade_text(&blade_mid, end, mid, v->value, tone, 256U, 90, 0);
            (void)blade_text(&blade_mid, end - 20, mid, "<", tone, 256U, 20, 0), end -= 34;
        }
        (void)blade_text(&blade_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44, 0);
    }
    int x = x0 + 30, y = bottom - 24;
    x = blade_text(&blade_small, x, y, "A ", 0x3f9b3fU, 256U, 40, 0) + 8;
    x = blade_text(&blade_small, x, y, v->open, 0x5a6068U, 256U, 130, 0) + 24;
    x = blade_text(&blade_small, x, y, "B ", 0x3f9b3fU, 256U, 40, 0) + 8;
    (void)blade_text(&blade_small, x, y, v->back, 0x5a6068U, 256U, 130, 0);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(blade_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(blade_back);
    (void)blade_text(&blade_big, 96, 240, goodbye_title(), 0xffffffU, 256U, 560, 0);
    goodbye_give(blade_back);
}
#endif
