/* SPDX-License-Identifier: GPL-2.0-or-later */
/* tern: a theme for the menu (apps/tern/README.md). The nine roots are columns
 * on a strip that has no end, the column in the middle has the focus, and the
 * neighbors peek in at both sides. Left and Right glide the strip. The idea of
 * a strip of columns that scrolls without end is niri's
 * (https://github.com/YaLTeR/niri, GPL-3.0); the code and the pictures here are
 * our own.
 *
 * Speed is what the design is for. The panel cannot be panned sideways, so a
 * glide is redrawn: each column is drawn once, out of sight, and a frame of the
 * glide only copies columns and the colour between them to the screen, writing
 * every pixel once and reading none. At rest only the rows that changed are
 * drawn and copied, and nothing wakes.
 *
 * The menu itself is the launcher's. Built only as a look (-DBIRD_LOOK,
 * ../bird-look.h); part of bird-launcher.c. The letters, icons and time zones
 * are xmbird's generated tables, and the helpers that use them are its too,
 * copied by way of bladebird. */

#include "../xmbird/assets.generated.h"
#include "../xmbird/zones.generated.h"

#define TW 720
#define TH 480
#define TTOP 37             /* the bar with the strip's map ends here */
#define TCOL_Y 40           /* the columns */
#define TCOL_H 396
#define TFOOT 440           /* the hints */
#define TCOL_W 496
#define TGAP 16
#define TPITCH (TCOL_W + TGAP)
#define TCOL_X ((TW - TCOL_W) / 2)
#define TSPINE 40
#define TINNER (TCOL_W - 2 * TSPINE)
#define THEAD 56
#define TROW 40
#define TROWS 8
#define TTAIL (THEAD + TROWS * TROW)
#define TBANDS (TROWS + 2)  /* head, rows, tail */
#define TRING 3
#define TSLOTS 4            /* never more columns than these are on the screen */
#ifndef TERN_GLIDE_MS
#define TERN_GLIDE_MS 170U  /* 0: every press cuts */
#endif
#define TFRAME_MS 16U
#define TERN_VSYNC 0x40044620UL

/* The theme the person chose (Settings > Appearance > Theme): 0 slate, 1 paper,
 * 2 ember. Between the columns, a column, its words and its quieter words. */
struct tern_look { u32 ground, panel, ink, soft; };
static const struct tern_look tern_looks[] = {
    {0x0e1015U, 0x1b1e27U, 0xeef0f4U, 0x8b93a5U},
    {0xcfd3dcU, 0xfafbfdU, 0x171a22U, 0x666e80U},
    {0x140d0aU, 0x261a14U, 0xf6ebdcU, 0xab9582U},
};
#define TSTAR (look_theme == 1U ? 0xb8860bU : 0xf5d24cU)
#define TLOOK (tern_looks[look_theme < 3U ? look_theme : 0U])
#define TBG TLOOK.ground /* between the columns */
#define TPANEL TLOOK.panel
#define TINK TLOOK.ink
#define TSOFT TLOOK.soft

struct tern_slot {
    u32 node, age;
    u64 band[TBANDS];       /* what stands in each, 0: nothing */
    u32 changed;            /* bands drawn since they were last copied */
    u32 px[TCOL_W * TCOL_H] __attribute__((aligned(16)));
};

static struct tern_slot tern_slot[TSLOTS];
static u32 tern_bar[TW * TTOP] __attribute__((aligned(16)));
static u32 tern_foot[TW * (TH - TFOOT)] __attribute__((aligned(16)));
#define TLINE 48            /* lines for a text in the menu's own letters */
static u32 tern_line_of_text[TW * TLINE];

/* Where the helpers draw. */
static u32 *tern_to;
static int tern_w, tern_h;
static int tern_top, tern_end;  /* masks and turned names keep to these lines */

static void tern_into(u32 *to, int w, int h) {
    tern_to = to, tern_w = w, tern_h = h;
    tern_top = 0, tern_end = h;
}

/* What is on the screen. */
static struct {
    int target;             /* the column with the focus: any whole number */
    int from;               /* where the glide started, in 1/256 of a column */
    u64 started;            /* 0: at rest */
    int pos, ring;          /* as last copied; ring is its root */
    u64 bar, foot;
    int whole;              /* the screen holds our last frame */
} tern_at;

static u16 tern_row[MENU_NODES_ALL];  /* the row last lit on a page or in a list */
static u8 tern_deep[MENU_NODES_ALL];  /* the page a root's column was left on */
static int tern_way;                   /* the way the last press went */
static int tern_shown;
static u64 tern_next_ms;

/* ---- copied from xmbird by way of bladebird: the clock, letters, words, icons ---- */

static struct {
    char zone[64];
    u8 known, twelve;
} tern_clock;

static inline u32 tern_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

struct tern_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct tern_font tern_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT, 3};
static const struct tern_font tern_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT, 2};
static const struct tern_font tern_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int tern_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* One character of UTF-8, and past it. Broken bytes count one each. */
static u32 tern_utf8(const char **text) {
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

static const struct xmb_glyph *tern_next_glyph(const struct tern_font *font, const char **text) {
    u32 code = tern_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int tern_width(const struct tern_font *font, const char *text) {
    int width = 0;
    if (tern_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += tern_next_glyph(font, &text)->advance;
    return width;
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *tern_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (tern_coded(label)) return label;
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

static const char *tern_title(const char *label, char *out, u32 size) {
    return tern_case(label, out, size, 0);
}

static const char *tern_note(const char *label, char *out, u32 size) {
    return tern_case(label, out, size, 1);
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *tern_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (tern_coded(name)) return name;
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
static const char *tern_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return tern_name(name, out, size);
    return name;
}

/* ---- the time, and the colour of the month ---- */

struct tern_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct tern_date tern_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct tern_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long tern_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long tern_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = tern_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? tern_days((long)year + 1, 1, 1) : tern_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long tern_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    u32 year;
    for (const char *at = tern_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = tern_date_of(local).year;
    start = tern_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = tern_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void tern_read_clock(void) {
    char text[1024];
    long count;
    if (tern_clock.known || !storage_ready) return;
    tern_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(tern_clock.zone) && line[5 + n] > ' ') {
                tern_clock.zone[n] = line[5 + n];
                n++;
            }
            tern_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) tern_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static struct tern_date tern_now(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return tern_date_of((long)now.sec + tern_offset((long)now.sec));
}

static u32 tern_key_icon(const char *key) {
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

static u32 tern_node_icon(u32 node) {
    const struct menu_node *at = &menu_node[node];
    if (at->app && !at->key) return XI_APP;
    return tern_key_icon(at->key);
}

static u32 tern_item_icon(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return XI_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? XI_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? XI_PAGE : XI_WATCH;
    }
    if (item < ITEM_SYSTEM) return tern_node_icon(index);
    if (item < ITEM_CATEGORY) return XI_SYSTEM;
    if (item < ITEM_COLLECTION) return XI_FOLDER;
    return XI_STACK;
}

static const char *tern_row_value(u32 item, const char **name) {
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


/* ---- pixels, into tern_to ---- */

static void tern_fill(int x0, int y0, int x1, int y1, u32 tone, u32 share) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > tern_w) x1 = tern_w;
    if (y1 > tern_h) y1 = tern_h;
    for (int y = y0; y < y1; y++) {
        u32 *out = tern_to + y * tern_w;
        if (share >= 256U)
            for (int x = x0; x < x1; x++) out[x] = tone;
        else
            for (int x = x0; x < x1; x++) out[x] = tern_mix(out[x], tone, share);
    }
}

/* A filled box with round corners. */
static void tern_box(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int d = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0;
        int in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        tern_fill(x0 + in, y, x1 - in, y + 1, tone, 256U);
    }
}

/* A mask drawn in one colour, scaled to w by h. */
static void tern_mask(int x, int y, const u8 *mask, int mask_w, int mask_h,
                      int w, int h, u32 tone, u32 alpha) {
    if (w <= 0 || h <= 0 || !alpha) return;
    int first = x < 0 ? -x : 0, last = x + w > tern_w ? tern_w - x : w;
    int top = y < tern_top ? tern_top - y : 0, bottom = y + h > tern_end ? tern_end - y : h;
    if (first >= last || top >= bottom) return;
    if (w == mask_w && h == mask_h) {
        /* At native size both filter fractions vanish. */
        for (int row = top; row < bottom; row++) {
            const u8 *in = mask + row * mask_w + first;
            u32 *out = tern_to + (y + row) * tern_w + (x + first);
            for (int column = first; column < last; column++, in++, out++) {
                u32 a = *in;
                if (a) *out = tern_mix(*out, tone, a * alpha >> 8);
            }
        }
        return;
    }
    u32 step_x = ((u32)mask_w << 16) / (u32)w, step_y = ((u32)mask_h << 16) / (u32)h;
    struct { u32 at, fx; } col[last-first];
    for (int column = first; column < last; column++) {
        u32 u = (u32)column * step_x;
        col[column-first].at = u >> 16;
        col[column-first].fx = u >> 8 & 255U;
    }
    for (int row = top; row < bottom; row++) {
        u32 v = (u32)row * step_y, fy = v >> 8 & 255U;
        const u8 *upper = mask + (v >> 16) * (u32)mask_w;
        const u8 *lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        u16 vertical[mask_w + 1];
        for (int i = 0; i < mask_w; i++)
            vertical[i] = (u16)(upper[i] * (256U - fy) + lower[i] * fy);
        vertical[mask_w] = vertical[mask_w - 1];
        u32 *out = tern_to + (y + row) * tern_w + (x + first);
        for (int column = first; column < last; column++, out++) {
            u32 at = col[column-first].at, fx = col[column-first].fx;
            u32 a = (vertical[at] * (256U - fx) + vertical[at + 1U] * fx) >> 16;
            if (a) *out = tern_mix(*out, tone, a * alpha >> 8);
        }
    }
}

/* One line of letters, its middle at y, no wider than limit. Returns its end. */
static int tern_text(const struct tern_font *font, int x, int y, const char *text, u32 tone,
                     int limit) {
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut;
    if (limit <= 0) return x;
    if (tern_coded(text)) {
        /* Another language than English: the menu's own letters. They draw on
         * a screen 720 wide, so onto one set aside, and from there over. */
        u32 fits = (u32)(limit / (6 * font->old_scale));
        int width = tern_width(font, text), height = 14 * font->old_scale;
        volatile u8 *display = fb;
        if (width > (int)fits * 6 * font->old_scale) width = (int)fits * 6 * font->old_scale;
        if (width > TW) width = TW;
        for (u32 i = 0U; i < TW * TLINE; i++) tern_line_of_text[i] = 0U;
        fb = (volatile u8 *)tern_line_of_text;
        draw_text_limited(0, 3 * font->old_scale, text, font->old_scale, 1U, fits);
        fb = display;
        for (int row = 0; row < height; row++)
            for (int column = 0; column < width; column++)
                if (tern_line_of_text[row * TW + column])
                    tern_fill(x + column, y - 13 * font->old_scale / 2 + row, x + column + 1,
                              y - 13 * font->old_scale / 2 + row + 1, tone, 256U);
        return x + width;
    }
    text = look_said(text);
    cut = tern_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = tern_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        tern_mask(pen + g->left, top + g->top, font->bits + g->at, g->width, g->height, g->width,
                  g->height, tone, 256U);
        pen += g->advance;
    }
    if (cut) pen = tern_text(font, pen, y, "...", tone, limit);
    return pen;
}

/* A name turned to read downwards, its middle at cx and its start at y. */
static void tern_turned(int cx, int y, const char *text, u32 tone) {
    const struct tern_font *font = &tern_mid;
    int pen = y;
    if (tern_coded(text)) return; /* its letters can't be turned: the header names it */
    while (*text) {
        const struct xmb_glyph *g = tern_next_glyph(font, &text);
        const u8 *mask = font->bits + g->at;
        int base = cx + font->ascent * 55 / 100;
        for (int row = 0; row < g->height; row++) {
            int x = base - g->top - row;
            for (int column = 0; column < g->width; column++) {
                int py = pen + g->left + column;
                u32 a = mask[row * g->width + column];
                if (!a || x < 0 || x >= tern_w || py < tern_top || py >= tern_end) continue;
                tern_to[py * tern_w + x] = tern_mix(tern_to[py * tern_w + x], tone, a);
            }
        }
        pen += g->advance;
    }
}

static void tern_icon(int cx, int cy, u32 icon, int size, u32 tone) {
    const u8 *mask = xmb_icons_half + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE / 4);
    tern_mask(cx - size / 2, cy - size / 2, mask, XMB_ICON_SIZE / 2, XMB_ICON_SIZE / 2, size,
              size, tone, 256U);
}

/* The tern: two long wings, a forked tail, a black cap and a red bill. Its
 * outline in a 64 by 32 box, filled with four lines to a pixel. */
static void tern_bird(int x, int y, u32 body) {
    static const signed char shape[][2] = {
        {63, 14}, {55, 12}, {50, 11}, {45, 12}, {34, 2},  {22, 0},  {30, 6},  {34, 14},
        {24, 16}, {4, 12},  {14, 17}, {0, 22},  {20, 20}, {30, 20}, {20, 31}, {32, 28},
        {42, 20}, {50, 18}, {54, 16},
    };
    const int count = (int)(sizeof(shape) / sizeof(shape[0]));
    for (int row = 0; row < 32; row++) {
        u8 cover[64];
        for (int i = 0; i < 64; i++) cover[i] = 0;
        for (int sub = 0; sub < 4; sub++) {
            int line = row * 8 + 2 * sub + 1, n = 0, cross[sizeof(shape) / sizeof(shape[0])];
            for (int i = 0; i < count; i++) {
                int ax = shape[i][0] * 8, ay = shape[i][1] * 8;
                int bx = shape[(i + 1) % count][0] * 8, by = shape[(i + 1) % count][1] * 8;
                if ((ay <= line) == (by <= line)) continue;
                cross[n] = ax + (bx - ax) * (line - ay) / (by - ay);
                for (int j = n++; j && cross[j - 1] > cross[j]; j--) {
                    int t = cross[j];
                    cross[j] = cross[j - 1], cross[j - 1] = t;
                }
            }
            for (int i = 0; i + 1 < n; i += 2)
                for (int at = cross[i] + 4; at < cross[i + 1] + 4 && at < 512; at += 8)
                    cover[at >> 3]++;
        }
        for (int i = 0; i < 64; i++) {
            u32 tone = body;
            if (!cover[i] || y + row < 0 || y + row >= tern_h || x + i < 0 || x + i >= tern_w)
                continue;
            if (i >= 57) tone = 0xff5a4eU;
            else if (i >= 48 && row < 14) tone = 0x5a6478U;
            u32 *out = &tern_to[(y + row) * tern_w + x + i];
            *out = tern_mix(*out, tone, (u32)cover[i] * 256U / 4U);
        }
    }
}

/* ---- where the screen is ---- */

static u32 tern_roots(u8 *row, u32 *muted) {
    return menu_page_rows(MENU_NODE_HOME, row, muted);
}

static void tern_where(u32 *root, u32 *level) {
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

/* A column is always open: Home only stands for one that has nothing. */
static void tern_settle(void) {
    u32 root;
    const struct menu_node *node;
    if (view != VIEW_MENU || menu_page || selection >= menu_row_count ||
        (menu_row_muted >> selection & 1U))
        return;
    root = menu_row[selection];
    node = &menu_node[root];
    if (node->kind == MENU_KIND_PAGE) {
        if (!menu_node_leads_somewhere(root)) return;
        (void)go_to_menu_page(tern_deep[root] ? tern_deep[root] : root, 0U);
        if (menu_page) selection = tern_row[menu_page] < menu_row_count ? tern_row[menu_page] : 0U;
    } else if (node->kind == MENU_KIND_LIST &&
               (!list_known(node->target) || list_count(node->target))) {
        open_place(ITEM_NODE | root);
        if (view != VIEW_MENU)
            selection = tern_row[root] < current_count() ? tern_row[root] : 0U;
    }
}

/* Left, Right, L1 and R1: the column `by` places along the strip. */
static void tern_move(int by) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U;
    tern_where(&root, &level);
    count = tern_roots(row, &muted);
    if (!count) return;
    while (at < count && row[at] != root) at++;
    if (at == count) at = 0U;
    /* What the column we leave shows next time. */
    if (view == VIEW_MENU && menu_page) {
        tern_deep[root] = (u8)menu_page;
        tern_row[menu_page] = (u16)selection;
    } else {
        tern_deep[root] = 0;
        if (!level && view != VIEW_MENU) tern_row[root] = (u16)selection;
    }
    at = (u32)((int)(at + count) + by) % count;
    tern_way = by;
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
    tern_where(&root, &level);
    top = !level;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT ||
        (top && (code == H700_BTN_TL || code == H700_BTN_TR))) {
        int by = code == BTN_DPAD_LEFT ? -1 : code == BTN_DPAD_RIGHT ? 1
                 : code == H700_BTN_TL ? -3 : 3;
        /* On a setting Left and Right change it. */
        if ((by == 1 || by == -1) && view == VIEW_MENU && menu_page &&
            selected_kind() == MENU_KIND_SETTING)
            return 0;
        tern_move(by);
        *redraw = 1;
        return 1;
    }
    if (code == BTN_SOUTH && top && pending_replacement != PENDING_REPLACEMENT_CONFIRM &&
        !(view == VIEW_RECENT && (recent_origin.view != VIEW_MENU || recent_origin.page)))
        return 1;
    return 0;
}

/* ---- columns ---- */

static u32 tern_bright_hue(u32 node);

/* On paper a root's color is deeper, so it can be read. */
static u32 tern_hue(u32 node) {
    u32 hue = tern_bright_hue(node);
    return look_theme == 1U ? tern_mix(hue, 0x000000U, 80U) : hue;
}

static u32 tern_bright_hue(u32 node) {
    static const struct { u8 node; u32 hue; } hues[] = {
        {MENU_NODE_PLAY, 0x8fd46aU},   {MENU_NODE_LISTEN, 0xf5a54aU},
        {MENU_NODE_READ, 0xe0bd5eU},   {MENU_NODE_WATCH, 0x6ab4f5U},
        {MENU_NODE_CREATE, 0xf08cbcU}, {MENU_NODE_TOOLS, 0x59d3c2U},
        {MENU_NODE_MANAGE, 0xb69cf7U}, {MENU_NODE_QUIT, 0xa3adc2U},
        {MENU_NODE_FAVORITES, 0xf5d24cU},
    };
    for (u32 i = 0U; i < sizeof(hues) / sizeof(hues[0]); i++)
        if (hues[i].node == node) return hues[i].hue;
    return 0xf4806cU; /* Recent, and any root added later */
}

static u64 tern_hash(u64 key, const void *data, u32 size) {
    const u8 *at = data;
    while (size--) key = (key ^ *at++) * 1099511628211UL;
    return key;
}
static u64 tern_hash_text(u64 key, const char *text) {
    return text ? tern_hash(key, text, (u32)string_length(text) + 1U) : tern_hash(key, "", 1U);
}

static void tern_forget(void) {
    for (u32 i = 0U; i < TSLOTS; i++)
        for (u32 b = 0U; b < TBANDS; b++) tern_slot[i].band[b] = 0U;
    tern_at.whole = 0;
    tern_at.bar = tern_at.foot = 0U;
}

/* The slot holding a root's column, or the one used longest ago made ready. */
static struct tern_slot *tern_column(u32 node, u32 frame) {
    struct tern_slot *old = &tern_slot[0];
    for (u32 i = 0U; i < TSLOTS; i++) {
        if (tern_slot[i].node == node) {
            tern_slot[i].age = frame;
            return &tern_slot[i];
        }
        if (tern_slot[i].age < old->age) old = &tern_slot[i];
    }
    old->node = node, old->age = frame;
    for (u32 b = 0U; b < TBANDS; b++) old->band[b] = 0U;
    return old;
}

static int tern_band_changed(struct tern_slot *slot, u32 band, u64 key) {
    /* Every band carries the root's name on its spines: another language. */
    key = tern_hash_text(key, menu_node[slot->node].label) | 1U;
    if (slot->band[band] == key) return 0;
    slot->band[band] = key;
    slot->changed |= 1U << band;
    return 1;
}

/* The column's ground from line y0 to y1, with the spines at both edges: what
 * shows of a neighbor. Clipped, so that the letters are never laid on twice. */
static void tern_panel(u32 node, int y0, int y1) {
    u32 hue = tern_hue(node), spine = tern_mix(TPANEL, hue, 72U);
    char words[32];
    const char *name = tern_title(menu_node[node].label, words, sizeof(words));
    tern_fill(TSPINE, y0, TCOL_W - TSPINE, y1, TPANEL, 256U);
    tern_fill(0, y0, TSPINE, y1, spine, 256U);
    tern_fill(TCOL_W - TSPINE, y0, TCOL_W, y1, spine, 256U);
    tern_top = y0, tern_end = y1;
    for (int x = TSPINE / 2; x < TCOL_W; x += TCOL_W - TSPINE) {
        tern_icon(x, 28, tern_node_icon(node), 28, hue);
        tern_turned(x, 62, name, TINK);
    }
    tern_top = 0, tern_end = tern_h;
}

/* The name of the place a column shows. */
static const char *tern_place(u32 root, char *out, u32 size) {
    u32 node = view == VIEW_MENU ? (menu_page ? menu_page : root) : view_node();
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return tern_system(catalog_system_name(active_system), out, size);
    if (view == VIEW_COLLECTION) return tern_name(open_name, out, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return tern_name(item_name(ITEM_CATEGORY | active_media_category), out, size);
    return tern_title(menu_node[node].label, out, size);
}

static const char *tern_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return tern_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return tern_system(name, out, size);
    return tern_name(name, out, size);
}

static u32 tern_first(u32 count, u32 lit) {
    int first = (int)lit - 3;
    if (first > (int)count - TROWS) first = (int)count - TROWS;
    return first < 0 ? 0U : (u32)first;
}

static int tern_picture_shown(void) {
    return view_takes_pictures() && picture_width && picture_item == selected_game() &&
           picture_width <= TINNER / 2 && picture_height <= TROWS * TROW - 8;
}

/* The head, the rows and the tail of a column, from the view the launcher is
 * in now, with `lit` the lit row. A band is drawn only when what stands in it
 * has changed. live: this is the column with the focus, and it may show what
 * only the focus has. */
static void tern_rows(struct tern_slot *slot, u32 root, u32 lit, int live) {
    char title[96], value_words[64], small[96];
    u32 count = current_count(), first = tern_first(count, lit), level = 0U, at_root = root;
    u32 hue = tern_hue(root);
    const char *head, *crumb = 0;
    int picture = live && tern_picture_shown();
    u64 key;
    tern_into(slot->px, TCOL_W, TCOL_H);
    if (live) tern_where(&at_root, &level);
    head = live ? tern_place(root, title, sizeof(title))
                : tern_title(menu_node[view_node() ? view_node() : root].label, title, sizeof(title));
    if (level || view_node() != root) crumb = menu_node[root].label;
    if (view == VIEW_MENU && !menu_page) head = tern_title(menu_node[root].label, title, sizeof(title));

    key = tern_hash_text(tern_hash_text(1469598103934665603UL ^ root, head), crumb);
    if (tern_band_changed(slot, 0U, key)) {
        int x = TSPINE + 20, y = 30;
        tern_panel(root, 0, THEAD);
        if (crumb) {
            char words[32];
            (void)tern_text(&tern_small, x, 12, tern_title(crumb, words, sizeof(words)), hue,
                            TINNER - 40);
            y = 36;
        }
        (void)tern_text(&tern_big, x, y, head, TINK, TINNER - 40);
        tern_fill(TSPINE + 16, THEAD - 3, TCOL_W - TSPINE - 16, THEAD - 1, hue, 110U);
    }
    /* In another view than Home with nothing in it: only the head is. */
    if (view == VIEW_MENU && !menu_page) count = 0U;
    for (u32 n = 0U; n < TROWS; n++) {
        u32 row = first + n, item = row < count ? item_on_row(row) : ITEM_NONE;
        const char *name = item == ITEM_NONE ? 0 : item_name(item), *value = 0;
        int is_lit = row == lit, muted = 0, star = 0, chevrons = 0;
        int y0 = THEAD + (int)n * TROW, y = y0 + TROW / 2;
        int x = TSPINE + 12, right = TCOL_W - TSPINE - 12, end, limit;
        u32 ink, icon = 0U;
        if (name) {
            muted = view == VIEW_MENU && row_is_muted(row);
            value = tern_row_value(item, &name);
            icon = tern_item_icon(item);
            star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
            chevrons = live && is_lit && value && view == VIEW_MENU &&
                       selected_kind() == MENU_KIND_SETTING;
        }
        key = 1469598103934665603UL;
        {
            u32 facts[6] = {item, (u32)is_lit | (u32)(is_lit && live) << 1, (u32)muted, (u32)star | (u32)chevrons << 1, icon,
                            picture ? picture_item + 1U : 0U};
            key = tern_hash(key, facts, sizeof(facts));
        }
        key = tern_hash_text(tern_hash_text(key, name), value);
        /* The card's list arrives: the empty first row says so. */
        if (!name && !n && !count) key = tern_hash(key, &view, sizeof(view));
        if (live && is_lit) look_chosen(TCOL_Y + y0, TCOL_Y + y0 + TROW);
        if (!tern_band_changed(slot, 1U + n, key)) continue;
        tern_panel(root, y0, y0 + TROW);
        if (!name) {
            if (!n && !count && view != VIEW_MENU)
                (void)tern_text(&tern_mid, TSPINE + 24, y,
                                tern_note(menu_word[WORD_LOADING], small, sizeof(small)), TSOFT, 300);
            continue;
        }
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = tern_title(name, small, sizeof(small));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY)
            name = tern_name(name, small, sizeof(small));
        else name = tern_system(name, small, sizeof(small));
        ink = muted ? TSOFT : TINK;
        if (is_lit)
            tern_box(TSPINE + 6, y0 + 1, TCOL_W - TSPINE - 6, y0 + TROW - 1, 9,
                     tern_mix(TPANEL, hue, live ? 96U : 40U));
        tern_icon(x + 14, y, icon, 26, muted ? TSOFT : is_lit ? TINK : hue);
        x += 36;
        if (picture && y0 + TROW > TTAIL - 8 - (int)picture_height)
            right -= (int)picture_width + 12;
        limit = right - x;
        if (value) {
            const char *shown = tern_title(value, value_words, sizeof(value_words));
            int width = tern_width(&tern_mid, shown), at = right - width - (chevrons ? 16 : 0);
            (void)tern_text(&tern_mid, at, y, shown, is_lit ? TINK : TSOFT, width + 4);
            if (chevrons) {
                (void)tern_text(&tern_mid, at - 16, y, "<", TINK, 16);
                (void)tern_text(&tern_mid, right - 12, y, ">", TINK, 16);
                at -= 16;
            }
            limit = at - 12 - x;
        }
        end = tern_text(&tern_mid, x, y, name, ink, limit - (star ? 24 : 0));
        if (star) tern_icon(end + 14, y, XI_STAR, 16, TSTAR);
    }
    {
        const char *note = live ? selected_note() : 0, *system = 0;
        if (live && !note && count && view != VIEW_GAMES) {
            u32 item = item_on_row(lit);
            if (item < ITEM_MEDIA)
                note = system = catalog_system_name(catalog_entry_system(item));
        }
        struct look_lines told;
        char line[120];
        /* A game's details, under its list. */
        if (live && count && (!note || system) && view != VIEW_ADD && look_lines(&told, 0))
            note = system = join_facts(line, sizeof(line), told.who, " - ", told.what);
        key = tern_hash_text(1469598103934665603UL, note);
        {
            u32 facts[4] = {count, first, picture ? picture_item + 1U : 0U,
                            count > TROWS ? lit + 1U : 0U}; /* the counter */
            key = tern_hash(key, facts, sizeof(facts));
        }
        if (tern_band_changed(slot, TBANDS - 1U, key)) {
            tern_panel(root, TTAIL, TCOL_H);
            if (count > TROWS) {
                /* How far down the list this is. */
                u32 place = append_number(small, 0U, lit + 1U);
                small[place++] = '/';
                place = append_number(small, place, count);
                small[place] = 0;
                (void)tern_text(&tern_small, TCOL_W - TSPINE - 12 - tern_width(&tern_small, small),
                                TTAIL + 10, small, TSOFT, 90);
            }
            if (note) {
                char words[96];
                (void)tern_text(&tern_small, TSPINE + 16, TTAIL + 10,
                                system ? tern_system(note, words, sizeof(words))
                                       : tern_note(note, words, sizeof(words)),
                                TSOFT, count > TROWS ? TINNER - 120 : TINNER - 32);
            }
        }
    }
    /* Over the rows: again whenever any of them was drawn. */
    if (picture && (slot->changed & (((1U << TROWS) - 1U) << 1))) {
        int x = TCOL_W - TSPINE - 8 - (int)picture_width, y = TTAIL - 4 - (int)picture_height;
        art_draw(slot->px + y * TCOL_W + x, TCOL_W, picture_blocks, picture_width, picture_height);
    }
}

/* A column beside the focus: the page or list its root opens on, seen without
 * going there. */
static void tern_peek(struct tern_slot *slot, u32 root) {
    u32 page = tern_deep[root] ? tern_deep[root] : root;
    const struct menu_node *node = &menu_node[page];
    u32 was_view = view, was_page = menu_page, was_count = menu_row_count;
    u32 was_section = media_section, was_selection = selection;
    u8 was_row[MENU_ROWS_MAX];
    __typeof__(menu_row_muted) was_muted = menu_row_muted;
    u32 lit = 0U;
    for (u32 i = 0U; i < MENU_ROWS_MAX; i++) was_row[i] = menu_row[i];
    if (node->kind == MENU_KIND_PAGE) {
        view = VIEW_MENU, menu_page = page;
        menu_row_count = menu_page_rows(page, menu_row, &menu_row_muted);
        lit = tern_row[page] < menu_row_count ? tern_row[page] : 0U;
    } else {
        u32 list = node->kind == MENU_KIND_LIST ? node->target : MENU_LIST_SYSTEMS;
        if (list == MENU_LIST_RECENT) view = VIEW_RECENT;
        else if (list == MENU_LIST_FAVORITES) view = VIEW_FAVORITES;
        else if (list == MENU_LIST_COLLECTIONS) view = VIEW_COLLECTIONS;
        else if (list >= MENU_LIST_LISTEN && list <= MENU_LIST_LISTEN + 2U)
            view = VIEW_MEDIA_CATEGORIES,
            media_section = CATALOG_MEDIA_SECTION_LISTEN + list - MENU_LIST_LISTEN;
        else view = VIEW_MENU, menu_page = 0U, menu_row_count = 0U;
        lit = tern_row[root] < current_count() ? tern_row[root] : 0U;
    }
    selection = lit;
    tern_rows(slot, root, lit, 0);
    view = was_view, menu_page = was_page, menu_row_count = was_count;
    media_section = was_section, selection = was_selection, menu_row_muted = was_muted;
    for (u32 i = 0U; i < MENU_ROWS_MAX; i++) menu_row[i] = was_row[i];
}

/* ---- the screens that take the whole column ---- */

static void tern_add(u32 hue) {
    char title[96];
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    (void)tern_text(&tern_mid, TSPINE + 16, THEAD + 16,
                    tern_item_title(add_item, title, sizeof(title)), hue, TINNER - 32);
    for (u32 i = first; i < count && i < first + 7U; i++) {
        char label[96];
        int y = THEAD + 56 + (int)(i - first) * TROW;
        if (i == selection)
            tern_box(TSPINE + 6, y - 19, TCOL_W - TSPINE - 6, y + 19, 9, tern_mix(TPANEL, hue, 96U));
        (void)tern_text(&tern_mid, TSPINE + 48, y,
                        tern_item_title(item_on_row(i), label, sizeof(label)), TINK, TINNER - 64);
        if (add_row_is_member(i)) tern_icon(TSPINE + 28, y, XI_STAR, 22, hue);
    }
}

static void tern_choices(u32 hue) {
    int left = TSPINE + 16, right = TCOL_W - TSPINE - 16;
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = tern_title(row ? choices_power_text() : choices_core_text(),
                                       words, sizeof(words));
        int y = 156 + (int)row * 96, fixed = !row && !choices.emulators;
        (void)tern_text(&tern_small, left, y - 36,
                        tern_note(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                        hue, right - left);
        if (row == selection)
            tern_box(left - 8, y - 19, right + 8, y + 19, 9, tern_mix(TPANEL, hue, 96U));
        (void)tern_text(&tern_mid, left + 24, y, value, fixed ? TSOFT : TINK, right - left - 48);
        if (!fixed) {
            (void)tern_text(&tern_mid, left + 4, y, "<", TINK, 20);
            (void)tern_text(&tern_mid, right - 16, y, ">", TINK, 20);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)tern_text(&tern_small, left, 320, tern_note(note, words, sizeof(words)), TSOFT,
                        right - left);
    }
}

static void tern_search(u32 hue) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    int left = TSPINE + 8, right = TCOL_W - TSPINE - 8;
    tern_box(left, THEAD + 2, right, THEAD + 38, 9, TBG);
    tern_icon(left + 20, THEAD + 20, XI_SEARCH, 26, hue);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = tern_text(&tern_mid, left + 40, THEAD + 20, text, TINK, right - left - 100);
        tern_fill(end + 3, THEAD + 9, end + 5, THEAD + 31, hue, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)tern_text(&tern_small, right - 10 - tern_width(&tern_small, text), THEAD + 20, text,
                        TSOFT, 80);
    } else {
        char hint[48];
        (void)tern_text(&tern_mid, left + 40, THEAD + 20,
                        tern_note(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)), TSOFT,
                        right - left - 56);
    }
    if (length && !search_count) {
        char words[48];
        (void)tern_text(&tern_mid, left + 40, THEAD + 60,
                        tern_note(menu_word[WORD_NO_MATCH], words, sizeof(words)), TSOFT, 300);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = THEAD + 58 + (int)i * 34;
        u32 row = first + i, item = item_on_row(row);
        if (row == selection) tern_box(left, y - 16, right, y + 16, 8, tern_mix(TPANEL, hue, 96U));
        tern_icon(left + 20, y, XI_GAME, 24, hue);
        (void)tern_text(&tern_mid, left + 40, y, tern_item_title(item, title, sizeof(title)), TINK,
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
                            : tern_note(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                        word, sizeof(word));
        const struct tern_font *font = wide ? &tern_small : &tern_mid;
        tern_box(x + 2, y - 16, x + width - 2, y + 17, 6, lit ? hue : tern_mix(TPANEL, TINK, 18U));
        (void)tern_text(font, x + (width - tern_width(font, label)) / 2, y, label,
                        lit ? TBG : TINK, width);
    }
}

/* The column with the focus, from the launcher as it stands. */
static void tern_focus(struct tern_slot *slot, u32 root) {
    u32 hue = tern_hue(root);
    if (view != VIEW_ADD && view != VIEW_CHOICES && view != VIEW_SEARCH) {
        tern_rows(slot, root, selection, 1);
        return;
    }
    /* These are drawn whole: they change in too many places to follow. */
    tern_into(slot->px, TCOL_W, TCOL_H);
    tern_panel(root, 0, TCOL_H);
    {
        /* The column's heading: what was asked for, in the menu's own words. */
        char words[96];
        const char *head = view == VIEW_ADD ? tern_note(menu_word[WORD_ADD_TO], words, sizeof(words))
                           : view == VIEW_CHOICES ? tern_item_title(choices.item, words, sizeof(words))
                           : tern_title(menu_node[MENU_NODE_PLAY_SEARCH].label, words, sizeof(words));
        (void)tern_text(&tern_big, TSPINE + 20, 30, head, TINK, TINNER - 40);
    }
    if (view == VIEW_ADD) tern_add(hue);
    else if (view == VIEW_CHOICES) tern_choices(hue);
    else tern_search(hue);
    for (u32 b = 0U; b < TBANDS; b++) slot->band[b] = 0U;
    slot->changed = (1U << TBANDS) - 1U;
}

/* ---- the bar and the hints ---- */

/* The map of the strip, the time and the battery. The mark slides with the
 * columns. */
BAR_PUT(tern_mark_put, tern_fill(x, y, x + 1, y + 1, colour, share))

static void tern_draw_bar(const u8 *row, u32 count, int focus, int pos) {
    int x = 12, status, mark;
    char text[24], words[32];
    struct tern_date now = tern_now();
    u32 length = 0U, hour = now.hour;
    const char *name = tern_title(menu_node[row[focus]].label, words, sizeof(words));
    tern_into(tern_bar, TW, TTOP);
    tern_fill(0, 0, TW, TTOP, TBG, 256U);
    /* Where the focus is between two marks, going round. */
    mark = ((pos % (int)(count * 256U)) + (int)(count * 256U)) % (int)(count * 256U);
    mark = mark <= (int)(count - 1U) * 256 ? mark * 28 / 256
                                           : ((int)count * 256 - mark) * (int)(count - 1U) * 28 / 256;
    tern_box(x + mark, 6, x + mark + 28, 32, 9, tern_hue(row[focus]));
    for (u32 i = 0U; i < count; i++) {
        int cx = x + 14 + (int)i * 28;
        int under = cx > x + mark && cx < x + mark + 28;
        tern_icon(cx, 19, tern_node_icon(row[i]), 18, under ? TBG : tern_hue(row[i]));
    }
    x += (int)count * 28 + 14;
    if (tern_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    if (tern_clock.twelve) {
        text[length++] = ' ';
        text[length++] = now.hour < 12U ? 'A' : 'P';
        text[length++] = 'M';
    }
    text[length] = 0;
    status = TW - 14;
    if (bar_clock()) {
        status -= tern_width(&tern_small, text);
        (void)tern_text(&tern_small, status, 19, text, TINK, 120);
        status -= 14;
    }
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? 0x8ee08eU : TINK;
        if (bar_battery_icon()) {
            status -= 32;
            tern_fill(status, 13, status + 24, 15, tone, 256U);
            tern_fill(status, 25, status + 24, 27, tone, 256U);
            tern_fill(status, 13, status + 2, 27, tone, 256U);
            tern_fill(status + 22, 13, status + 24, 27, tone, 256U);
            tern_fill(status + 24, 17, status + 27, 23, tone, 256U);
            tern_fill(status + 4, 17, status + 4 + battery_percent * 16 / 100, 23, tone, 256U);
            status -= 8;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            status -= tern_width(&tern_small, text);
            (void)tern_text(&tern_small, status, 19, text, TSOFT, 60);
            status -= 8;
        }
    }
    status = draw_bar_smooth(tern_mark_put, status - 2, 11, TINK, BAR_REGULAR);
    (void)tern_text(&tern_small, x, 19, name, TSOFT, status - x - 12);
}

static void tern_dot(int x, int y, int w, int h, u32 tone) { tern_box(x, y, x + w, y + h, 0, tone); }
static int tern_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = tern_note(word, title, sizeof(title));
    int width = tern_width(&tern_small, name);
    x -= width;
    (void)tern_text(&tern_small, x, 18, name, TSOFT, width + 4);
    x -= 14;
    tern_box(x - 10, 8, x + 10, 29, 10, bird_key_fill(button, TINK));
    width = tern_width(&tern_small, button);
    (void)tern_text(&tern_small, x - width / 2, 18, bird_key_mark(button), bird_key_ink(button, TBG), width + 4);
    bird_key_over(button, x, 18, 20, bird_key_ink(button, TBG), tern_dot);
    return x - 24;
}

static u64 tern_foot_key(u32 root, u32 level) {
    u32 facts[9] = {
        (u32)pending_replacement, (u32)pending_launch.kind, level, view, (u32)search_length,
        selection == SEARCH_KEYS, (u32)selected_can_be_favorite(), (u32)random_scope(), root | button_layout << 24,
    };
    u64 key = tern_hash(1469598103934665603UL, facts, sizeof(facts));
    key = tern_hash_text(key, selected_action());
    if (pending_launch.kind != PENDING_LAUNCH_NONE)
        key = tern_hash_text(key, pending_launch_name(&pending_launch));
    return key | 1U;
}

static void tern_draw_foot(u32 level) {
    const char *action = selected_action();
    int x = TW - 14, left = 14;
    tern_into(tern_foot, TW, TH - TFOOT);
    tern_fill(0, 0, TW, TH - TFOOT, TBG, 256U);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = tern_hint(x, "B", menu_word[WORD_KEEP]);
        x = tern_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (action) x = tern_hint(x, "A", action);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            x = tern_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                            selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            x = tern_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) x = tern_hint(x, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = tern_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                    ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title));
        int end = tern_text(&tern_small, left, 18, head, TSTAR, 110);
        (void)tern_text(&tern_small, end + 8, 18, pending_launch_name(&pending_launch), TINK,
                        x - end - 8);
    } else if (x > left + 72) {
        tern_bird(left, 4, TINK);
    }
}

/* ---- the screen ---- */

static inline int tern_mod(int a, int n) { return (a % n + n) % n; }

/* One run of the screen's line: from a column, or one colour. x and width are
 * even, so every store is eight bytes, in order. */
static inline volatile u64 *tern_run(volatile u64 *to, const u32 *from, u32 tone, int width) {
    int i = 0, pairs = width / 2;
    if (from) {
        const u64 *in = (const u64 *)from;
        for (; i + 4 <= pairs; i += 4) {
            *(volatile xrgb_quad *)(to + i) = *(const xrgb_quad *)(in + i);
            *(volatile xrgb_quad *)(to + i + 2) = *(const xrgb_quad *)(in + i + 2);
        }
        for (; i < pairs; i++) to[i] = in[i];
    } else {
        u64 pair = (u64)tone << 32 | tone;
        xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
        for (; i + 4 <= pairs; i += 4) {
            *(volatile xrgb_quad *)(to + i) = quad;
            *(volatile xrgb_quad *)(to + i + 2) = quad;
        }
        for (; i < pairs; i++) to[i] = pair;
    }
    return to + width / 2;
}

struct tern_view {
    const struct tern_slot *slot[TSLOTS];
    int x[TSLOTS], n;
    int ring_x;
    u32 ring_tone;
};

/* One line of the column region, 720 pixels, left to right. */
static void tern_line(const struct tern_view *v, int y) {
    volatile u64 *to = (volatile u64 *)(fb + (u64)y * RG34XX_FB_STRIDE);
    int inside = y >= TCOL_Y && y < TCOL_Y + TCOL_H, x = 0;
    int ringed = y >= TCOL_Y - TRING && y < TCOL_Y + TCOL_H + TRING;
    for (int i = 0; i <= v->n; i++) {
        int next = i < v->n ? v->x[i] : TW;
        int from = next < 0 ? 0 : next > TW ? TW : next;
        /* The gap before the next column, with what the ring puts in it. */
        while (x < from) {
            int edge = from, ring = 0;
            if (ringed) {
                int a = v->ring_x - TRING - 1, b = v->ring_x + TCOL_W + TRING + 1;
                if (x >= a && x < b) ring = 1, edge = b < from ? b : from;
                else if (x < a && a < from) edge = a;
            }
            to = tern_run(to, 0, ring ? v->ring_tone : TBG, edge - x);
            x = edge;
        }
        if (i == v->n) break;
        {
            int end = next + TCOL_W > TW ? TW : next + TCOL_W;
            if (end <= x) continue;
            if (inside)
                to = tern_run(to, v->slot[i]->px + (y - TCOL_Y) * TCOL_W + (x - next), 0U, end - x);
            else
                to = tern_run(to, 0, next == v->ring_x && ringed ? v->ring_tone : TBG, end - x);
            x = end;
        }
    }
}

static struct tern_view tern_seen;

static void tern_copy(u32 *from, int y, int h) {
    const u64 *in = (const u64 *)from;
    volatile u64 *out = (volatile u64 *)(fb + (u64)y * RG34XX_FB_STRIDE);
    for (int i = 0; i < TW * h / 2; i += 4) {
        *(volatile xrgb_quad *)(out + i) = *(const xrgb_quad *)(in + i);
        *(volatile xrgb_quad *)(out + i + 2) = *(const xrgb_quad *)(in + i + 2);
    }
    BIRD_PROFILE_RECTANGLE(0, y, TW, h);
}

/* The columns at pos, all of the region. */
static void tern_blit(int pos) {
    (void)pos;
    for (int y = TTOP; y < TFOOT; y++) tern_line(&tern_seen, y);
    BIRD_PROFILE_RECTANGLE(0, TTOP, TW, TFOOT - TTOP);
}

/* How long a glide takes. Built with -DLOOK_ANIMATE_AFTER_APPS there is none
 * until applications are ready: each press cuts straight to its end. */
static u32 tern_glide_ms(void) {
#ifdef LOOK_ANIMATE_AFTER_APPS
    return look_may_animate() ? TERN_GLIDE_MS : 0U;
#else
    return TERN_GLIDE_MS;
#endif
}

/* Where the strip is now, in 1/256 of a column: quick at first. */
static int tern_position(u64 now) {
    int to = tern_at.target * 256;
    u32 ms = tern_glide_ms(), t, left;
    if (!tern_at.started || !ms || now >= tern_at.started + ms) return to;
    if (now <= tern_at.started) return tern_at.from;
    t = (u32)(now - tern_at.started);
    left = 256U - t * 256U / ms;
    return to - (to - tern_at.from) * (int)(left * left) / 65536;
}

static void tern_compose(void) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, root, level, count, focus = 0U;
    u64 now = boot_ms(), key;
    static u32 frame;
    int pos, first, moved;
    struct tern_view v;
    tern_where(&root, &level);
    count = tern_roots(row, &muted);
    if (!count) return;
    while (focus < count && row[focus] != root) focus++;
    if (focus == count) focus = 0U;
    frame++;

    /* Has the focus gone to another column? Then glide, the way the press
     * went, or the short way round. */
    if (!tern_shown) {
        tern_at.target = (int)focus;
        tern_at.started = 0U;
    } else if (tern_mod(tern_at.target, (int)count) != (int)focus) {
        int by = tern_mod((int)focus - tern_at.target, (int)count);
        if (tern_way < 0 || (!tern_way && by > (int)count / 2)) by -= (int)count;
        pos = tern_position(now);
        tern_at.target += by;
        /* From no further than one column away, however far the jump. */
        if (tern_at.target * 256 - pos > 256) pos = tern_at.target * 256 - 256;
        if (pos - tern_at.target * 256 > 256) pos = tern_at.target * 256 + 256;
        tern_at.from = pos;
        /* One step already, so the first frame shows the press. */
        tern_at.started = now - TFRAME_MS;
    }
    tern_way = 0;
    pos = tern_position(now);
    if (pos == tern_at.target * 256) tern_at.started = 0U;

    /* The columns on the screen: column k stands at TCOL_X + (k*256 - pos) * 2. */
    v.n = 0;
    v.ring_x = TCOL_X + (tern_at.target * 256 - pos) * TPITCH / 256;
    v.ring_x &= ~1;
    v.ring_tone = tern_hue(row[focus]);
    first = (pos >> 8) - 1;
    for (int k = first; k <= first + 3 && v.n < TSLOTS; k++) {
        int x = (TCOL_X + (k * 256 - pos) * TPITCH / 256) & ~1;
        u32 at = (u32)tern_mod(k, (int)count);
        struct tern_slot *slot;
        if (x + TCOL_W <= 0 || x >= TW) continue;
        slot = tern_column(row[at], frame);
        /* A column is drawn when it comes into sight, and the one with the
         * focus whenever anything changed. */
        if (k == tern_at.target) tern_focus(slot, row[at]);
        else tern_peek(slot, row[at]);
        v.slot[v.n] = slot, v.x[v.n++] = x;
    }

    moved = !tern_at.whole || pos != tern_at.pos || tern_at.ring != (int)row[focus] ||
            v.n != tern_seen.n;
    for (int i = 0; !moved && i < v.n; i++) moved = v.slot[i] != tern_seen.slot[i];
    tern_seen = v;

    {
        struct tern_date d = tern_now();
        u32 facts[9] = {count, (u32)pos, (u32)battery_percent, (u32)charging_state,
                        d.hour * 60U + d.minute, focus, (u32)tern_clock.twelve, muted, menu_marks};
        key = tern_hash(1469598103934665603UL, facts, sizeof(facts));
        key = tern_hash(key, row, count) | 1U;
    }
    int bar = !tern_at.whole || key != tern_at.bar;
    if (bar) tern_draw_bar(row, count, (int)focus, pos), tern_at.bar = key;
    key = tern_foot_key(root, level);
    int foot = !tern_at.whole || key != tern_at.foot;
    if (foot) tern_draw_foot(level), tern_at.foot = key;

    /* A frame that moves waits for the panel to finish the last one, then
     * writes top to bottom, ahead of the panel. */
    if (moved && tern_at.whole && pos != tern_at.pos) (void)sys_ioctl(fb_fd, TERN_VSYNC, &muted);
    if (bar) tern_copy(tern_bar, 0, TTOP);
    if (moved) {
        tern_blit(pos);
    } else {
        /* At rest: the bands that were drawn, and nothing else. */
        for (int i = 0; i < v.n; i++) {
            u32 changed = v.slot[i]->changed;
            int x0 = v.x[i] < 0 ? 0 : v.x[i], x1 = v.x[i] + TCOL_W > TW ? TW : v.x[i] + TCOL_W;
            for (u32 b = 0U; changed >> b; b++) {
                int y0 = b ? THEAD + (int)(b - 1U) * TROW : 0;
                int y1 = !b ? THEAD : b == TBANDS - 1U ? TCOL_H : y0 + TROW;
                if (!(changed >> b & 1U)) continue;
                for (int y = y0; y < y1; y++)
                    (void)tern_run((volatile u64 *)(fb + (u64)(TCOL_Y + y) * RG34XX_FB_STRIDE) + x0 / 2,
                                   v.slot[i]->px + y * TCOL_W + (x0 - v.x[i]), 0U, x1 - x0);
                BIRD_PROFILE_RECTANGLE(x0, TCOL_Y + y0, x1 - x0, y1 - y0);
            }
        }
    }
    for (int i = 0; i < v.n; i++) ((struct tern_slot *)v.slot[i])->changed = 0U;
    if (foot) tern_copy(tern_foot, TFOOT, TH - TFOOT);
    tern_at.pos = pos, tern_at.ring = (int)row[focus];
    tern_at.whole = 1;
    framebuffer_barrier();
}

static int tern_moving(void) {
    return tern_shown && !saver && !menu_dim_level && tern_at.started;
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    static u32 of;
    if (of != look_theme) tern_forget(); /* every column is drawn anew */
    of = look_theme;
    if (!look_screen()) return 0;
    tern_settle();
    tern_read_clock();
#ifdef TERN_ALWAYS_WHOLE /* for the test: the same pictures, drawn anew */
    tern_forget();
#endif
    tern_compose();
    tern_shown = 1;
    tern_next_ms = boot_ms() + TFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: an empty column with the bird on it. */
static int look_startup(void) {
    struct tern_slot *slot = &tern_slot[0];
    struct tern_view *v = &tern_seen;
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    slot->node = MENU_NODE_PLAY;
    tern_into(slot->px, TCOL_W, TCOL_H);
    tern_panel(MENU_NODE_PLAY, 0, TCOL_H);
    tern_bird(TCOL_W / 2 - 32, TCOL_H / 2 - 16, 0xdfe4eeU);
    v->n = 1, v->slot[0] = slot, v->x[0] = TCOL_X;
    v->ring_x = TCOL_X, v->ring_tone = tern_hue(MENU_NODE_PLAY);
    for (int y = 0; y < TH; y++) tern_line(v, y);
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
    if (!tern_moving()) return timeout_ms;
    wait = tern_next_ms > now ? tern_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
#ifdef LOOK_ANIMATE_AFTER_APPS
    (void)look_hold_over(now);
#endif
    if (!tern_moving() || now < tern_next_ms) return;
    tern_next_ms = now + TFRAME_MS;
    tern_compose();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void tern_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        tern_fill(x0 + in, y, (x0 + in) + (x1 - x0 - 2 * in), (y) + (1), tone, 256U);
    }
}

/* Columns side by side as on the strip, the chosen line framed in the accent. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 14;
    tern_into((u32 *)(void *)fb, 720, 480);
    tern_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x2c303cU);
    tern_slab(x0, top, x1, bottom, r, TBG);
    tern_slab(x0 - 3, top + 62, x0 + 6, bottom - 40, 4, TPANEL);
    tern_slab(x1 - 6, top + 62, x1 + 3, bottom - 40, 4, TPANEL);
    (void)tern_text(&tern_big, x0 + 26, top + 30, v->title, TINK, 220);
    if (v->battery[0])
        (void)tern_text(&tern_small, x1 - 26 - tern_width(&tern_small, v->battery), top + 30, v->battery, TSOFT, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? TINK : TINK;
        tern_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 8, lit ? 0x8ab4ffU : TPANEL);
        if (lit) tern_slab(x0 + 21, mid - 18, x1 - 21, mid + 18, 6, TPANEL);
        if (row == v->light) {
            (void)tern_text(&tern_mid, end - 10, mid, ">", tone, 20), end -= 22;
            end -= tern_width(&tern_mid, v->value);
            (void)tern_text(&tern_mid, end, mid, v->value, tone, 90);
            (void)tern_text(&tern_mid, end - 20, mid, "<", tone, 20), end -= 34;
        }
        (void)tern_text(&tern_mid, x0 + 44, mid, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = tern_text(&tern_small, x, y, "A ", 0x8ab4ffU, 40) + 8;
    x = tern_text(&tern_small, x, y, v->open, TSOFT, 130) + 24;
    x = tern_text(&tern_small, x, y, "B ", 0x8ab4ffU, 40) + 8;
    (void)tern_text(&tern_small, x, y, v->back, TSOFT, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    tern_into((u32 *)fb, TW, RG34XX_FB_HEIGHT);
    (void)tern_text(&tern_big, 360 - tern_width(&tern_big, goodbye_title()) / 2, 300, goodbye_title(), 0xdfe4eeU, 300);
}
#endif
