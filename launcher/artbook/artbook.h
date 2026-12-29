/* SPDX-License-Identifier: GPL-2.0-or-later
 * The layouts of Art Book Next, a theme for EmulationStation by Anthony Caccese,
 * drawn by birdOS's own menu (apps/artbook/README.md). This file is our own code
 * and holds nothing of the theme's: every picture, letter and colour is read
 * from the art pack that tools/artbook/make-pack.py makes from the theme.
 *
 * Positions are the theme's for a 3:2 screen (aspect-ratio-3-2.xml and theme.xml),
 * as pixels of 720x480. Its transitions are instant, so nothing here moves and
 * nothing wakes up while nobody presses. */

#include "../xmbird/zones.generated.h"

#define ABN_W 720
#define ABN_H 480
#define ABN_HELP_Y 425          /* the help bar, 55 px */
#define ABN_LIST_Y 122
#define ABN_LINES 7             /* over 274 px */
#define ABN_LIST_H 274
#define ABN_LIST_CLIP_TOP 104
#define ABN_LIST_CLIP_END ABN_H
#define ABN_SLICE_W 230
#define ABN_SLOT 180            /* four slices across the screen */
#define ABN_DIM 128U            /* ES: a carousel's other entries at half */

#ifndef ABN_ALWAYS_FULL
#define ABN_ALWAYS_FULL 0       /* 1: every press draws the whole screen, to compare */
#endif
#define ABN_FIRST_MAX (1536U * 1024U)
#define ABN_SLOTS 8U            /* five slices and three logos */
#define ABN_SLOT_MAX (192U * 1024U)
#define ABN_TABLE_MAX 256U

enum {
    AC_SYSTEM_BG, AC_ART, AC_SYSTEM_LOGO, AC_LIST_BG, AC_PANEL, AC_LOGO, AC_SELECTED,
    AC_UNSELECTED, AC_META, AC_META_ICON, AC_TEXT, AC_INDICATOR, AC_HELP_BG, AC_HELP_ICON,
    AC_HELP_TEXT, AC_COUNT
};

/* ---- the pack ---- */

struct abn_entry { char name[24]; u32 offset, length; u16 width, height; };
struct abn_image { const u8 *body; u32 length, width, height; };
struct abn_font { const u8 *body; };

static u32 abn_first[ABN_FIRST_MAX / 4U];
static u32 abn_colors[AC_COUNT];
static int abn_ready;           /* the first pack is in */
static int abn_systems_fd = -1;
static int abn_systems_tried, abn_systems_late;
static struct abn_entry abn_table[ABN_TABLE_MAX];
static u32 abn_table_count;
static u32 abn_slot[ABN_SLOTS][ABN_SLOT_MAX / 4U];
static struct { char name[24]; u32 used, length, width, height; } abn_slots[ABN_SLOTS];
static u32 abn_clock_tick;
static struct abn_font abn_list_font, abn_bold, abn_body, abn_help, abn_logo, abn_name;

static u32 abn_back[ABN_W * ABN_H] __attribute__((aligned(4096)));
static int abn_top, abn_bottom = ABN_H; /* rows being drawn */
static struct { u32 view, place, first, count, selection, valid; } abn_at;
static struct { char zone[64]; u8 known, twelve; } abn_clock;

static int abn_same(const char *a, const char *b) {
    u32 i = 0U;
    while (i < 23U && a[i] && a[i] == b[i]) i++;
    return a[i] == b[i];
}

/* A file of the pack: from the start archive, from the theme's package beside
 * this program, or from the card. */
static int abn_open(const char *file, int card) {
    static const char *const folder[] = {
        "/opt/bird/theme/", 0, LIVE_STORAGE_ROOT "/bird-data/Bird/app-files/artbook/",
    };
    char path[256];
    for (u32 i = 0U; i < 3U; i++) {
        u32 length = 0U;
        long fd;
        if (folder[i]) {
            if (i && !card) return -1;
            length = append_text(path, 0U, folder[i]);
        } else {
            long n = syscall6(78 /* readlinkat */, AT_FDCWD, (long)"/proc/self/exe", (long)path,
                              200, 0, 0);
            if (n <= 0 || n >= 200) continue;
            while (n && path[n - 1] != '/') n--;
            length = append_text(path, (u32)n, "../early/");
        }
        (void)append_text(path, length, file);
        fd = fixed_open(path, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) return (int)fd;
    }
    return -1;
}

static const struct abn_entry *abn_find(const struct abn_entry *table, u32 count,
                                        const char *name) {
    for (u32 i = 0U; i < count; i++)
        if (abn_same(table[i].name, name)) return &table[i];
    return 0;
}

static struct abn_image abn_first_image(const char *name) {
    struct abn_image none = {0, 0U, 0U, 0U};
    const struct abn_entry *entry =
        abn_find((const struct abn_entry *)(abn_first + 2), abn_first[1], name);
    if (!entry) return none;
    none.body = (const u8 *)abn_first + entry->offset;
    none.length = entry->length;
    none.width = entry->width;
    none.height = entry->height;
    return none;
}

struct abn_glyph { u32 offset; signed char left, top; u8 width, height, advance, pad[3]; };
#define ABN_GLYPHS 191U         /* 32..126 and 160..255 */

/* A font with all its letters inside it, so that drawing need not look. 0: none. */
static const u8 *abn_letters(const char *name) {
    struct abn_image font = abn_first_image(name);
    const struct abn_glyph *g;
    u32 head = 4U + ABN_GLYPHS * (u32)sizeof(*g);
    if (!font.body || font.length < head) return 0;
    g = (const struct abn_glyph *)(font.body + 4);
    for (u32 i = 0U; i < ABN_GLYPHS; i++)
        if ((u64)g[i].offset + ((u32)g[i].width * g[i].height + 1U) / 2U > font.length - head) return 0;
    return font.body;
}

static void abn_load_first(void) {
    int fd;
    long total = 0, got;
    u8 *to = (u8 *)abn_first;
    const struct abn_entry *table;
    static u8 tried; /* 1: before the card was there, 2: with it. A bad pack is read once. */
    if (abn_ready || tried > storage_ready) return;
    tried = (u8)(1 + storage_ready);
    fd = abn_open("first.abn", storage_ready);
    if (fd < 0) return;
    while (total < (long)ABN_FIRST_MAX &&
           (got = sys_read(fd, to + total, ABN_FIRST_MAX - (u64)total)) > 0)
        total += got;
    sys_close(fd);
    if (total < 8 || abn_first[0] != 0x314e4241U /* ABN1 */ || abn_first[1] > ABN_TABLE_MAX ||
        total >= (long)ABN_FIRST_MAX || 8U + (u64)abn_first[1] * sizeof(*table) > (u64)total)
        return;
    table = (const struct abn_entry *)(abn_first + 2);
    for (u32 i = 0U; i < abn_first[1]; i++)
        if (table[i].offset % 4U || (u64)table[i].offset + table[i].length > (u64)total) return;
    struct abn_image colors = abn_first_image("colors");
    if (colors.length != sizeof(abn_colors)) return;
    for (u32 i = 0U; i < AC_COUNT; i++) abn_colors[i] = ((const u32 *)colors.body)[i];
    abn_list_font.body = abn_letters("f/list");
    abn_bold.body = abn_letters("f/bold");
    abn_body.body = abn_letters("f/text");
    abn_help.body = abn_letters("f/help");
    abn_logo.body = abn_letters("f/logo");
    abn_name.body = abn_letters("f/name");
    abn_ready = abn_list_font.body && abn_bold.body && abn_body.body && abn_help.body &&
                abn_logo.body && abn_name.body;
}

/* The systems' art. One in the start archive is there at once; one on the card
 * waits until the look may read the card (bird-look-run.h). */
static void abn_open_systems(void) {
    u32 head[2];
    int fd;
    if (abn_systems_tried || !abn_ready) return;
    fd = abn_open("systems.abn", look_may_animate());
    if (fd < 0) {
        if (look_may_animate()) abn_systems_tried = 1;
        return;
    }
    abn_systems_tried = 1;
    if (read_exact(fd, head, sizeof(head), 0U) < 0 || head[0] != 0x314e4241U ||
        head[1] > ABN_TABLE_MAX ||
        read_exact(fd, abn_table, head[1] * sizeof(abn_table[0]), 8U) < 0) {
        sys_close(fd);
        return;
    }
    abn_table_count = head[1];
    abn_systems_fd = fd;
}

static struct abn_image abn_system_image(char kind, const char *folder) {
    struct abn_image image = {0, 0U, 0U, 0U};
    char name[24] = {kind, '/'};
    const struct abn_entry *entry;
    u32 slot = 0U;
    for (u32 i = 0U; i < 21U && folder[i]; i++) name[i + 2U] = folder[i];
    for (u32 i = 0U; i < ABN_SLOTS; i++) {
        if (abn_slots[i].used && abn_same(abn_slots[i].name, name)) {
            slot = i;
            goto held;
        }
        if (abn_slots[i].used < abn_slots[slot].used) slot = i;
    }
    if (abn_systems_fd < 0) return image;
    entry = abn_find(abn_table, abn_table_count, name);
    if (!entry || entry->length > ABN_SLOT_MAX ||
        read_exact(abn_systems_fd, abn_slot[slot], entry->length, entry->offset) < 0)
        return image;
    for (u32 i = 0U; i < sizeof(name); i++) abn_slots[slot].name[i] = name[i];
    abn_slots[slot].length = entry->length;
    abn_slots[slot].width = entry->width;
    abn_slots[slot].height = entry->height;
held:
    abn_slots[slot].used = ++abn_clock_tick;
    image.body = (const u8 *)abn_slot[slot];
    image.length = abn_slots[slot].length;
    image.width = abn_slots[slot].width;
    image.height = abn_slots[slot].height;
    return image;
}

/* The ROMS folder a system's games are in. */
static int abn_folder(u32 system, char *out) {
    if (system >= catalog.system_count || !catalog_system_entry_count(system)) return 0;
    return art_system_of(catalog_entry_path(catalog_system_first(system)), out);
}

/* ---- pixels ---- */

static inline u32 abn_mix(u32 under, u32 over, u32 alpha) { /* alpha 0..255 */
    u32 a = alpha + (alpha >> 7), keep = 256U - a;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * a) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * a) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void abn_span(int x, int y, int w, u32 argb) {
    u32 alpha = argb >> 24, tone = argb & 0xffffffU;
    u32 *out;
    if (y < abn_top || y >= abn_bottom || !alpha) return;
    if (x < 0) w += x, x = 0;
    if (x + w > ABN_W) w = ABN_W - x;
    if (w <= 0) return;
    out = abn_back + y * ABN_W + x;
    if (alpha == 255U)
        for (int i = 0; i < w; i++) out[i] = tone;
    else
        for (int i = 0; i < w; i++) out[i] = abn_mix(out[i], tone, alpha);
}

static void abn_fill(int x, int y, int w, int h, u32 argb) {
    for (int row = 0; row < h; row++) abn_span(x, y + row, w, argb);
}

/* An image of the pack, multiplied by tint as ES colours one. */
static void abn_draw(struct abn_image image, int x, int y, u32 tint) {
    u32 palette[128], colors;
    const u8 *run, *end;
    if (!image.body || image.length < 4U) return;
    if (y >= abn_bottom || y + (int)image.height <= abn_top) return;
    colors = (u32)image.body[0] | (u32)image.body[1] << 8;
    if (colors > 128U || 4U + colors * 4U > image.length) return;
    for (u32 i = 0U; i < 128U; i++) palette[i] = 0U;
    for (u32 i = 0U; i < colors; i++) {
        u32 p = ((const u32 *)image.body)[i + 1U], out = 0U;
        for (u32 shift = 0U; shift < 32U; shift += 8U)
            out |= (((p >> shift & 255U) * ((tint >> shift & 255U) + 1U)) >> 8) << shift;
        palette[i] = out;
    }
    run = image.body + 4U + colors * 4U;
    end = image.body + image.length;
    for (u32 row = 0U; row < image.height; row++) {
        int at = y + (int)row;
        if (at >= abn_bottom) return;
        for (u32 column = 0U; column < image.width && run + 1 < end; run += 2) {
            abn_span(x + (int)column, at, run[0], palette[run[1] & 127U]);
            column += run[0];
        }
    }
}

/* ---- letters ---- */

static u32 abn_glyph_of(u32 code) {
    if (code >= 32U && code < 127U) return code - 32U;
    if (code >= 160U && code < 256U) return code - 160U + 95U;
    return code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
}

/* One character of UTF-8, and past it. */
static u32 abn_utf8(const char **text) {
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

/* A text in another language than English is in the menu's own codes. */
static int abn_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct abn_glyph *abn_glyphs(struct abn_font font) {
    return (const struct abn_glyph *)(font.body + 4);
}

static int abn_width(struct abn_font font, const char *text) {
    int width = 0;
    if (abn_coded(text)) return (int)string_length(text) * 6 * (font.body[0] >= 16U ? 2 : 1);
    while (*text) width += abn_glyphs(font)[abn_glyph_of(abn_utf8(&text))].advance;
    return width;
}

static void abn_glyph(struct abn_font font, int x, int top, const struct abn_glyph *g, u32 argb) {
    const u8 *mask = font.body + 4 + ABN_GLYPHS * sizeof(*g) + g->offset;
    u32 alpha = argb >> 24, tone = argb & 0xffffffU;
    for (int row = 0; row < g->height; row++) {
        int y = top + g->top + row, left = x + g->left;
        if (y < abn_top || y >= abn_bottom) continue;
        for (int column = 0; column < g->width; column++) {
            u32 i = (u32)(row * g->width + column);
            u32 a = (u32)(mask[i / 2U] >> (i & 1U ? 0U : 4U) & 15U) * alpha / 15U;
            if (!a || left + column < 0 || left + column >= ABN_W) continue;
            u32 *out = abn_back + y * ABN_W + left + column;
            *out = abn_mix(*out, tone, a);
        }
    }
}

/* Centred on middle, from x, no wider than limit. Ends in dots when cut. */
static int abn_text(struct abn_font font, int x, int middle, const char *text, u32 argb,
                    int limit) {
    int top = middle - font.body[1] / 2, pen = x, dot;
    if (abn_coded(text)) { /* other languages: the menu's own letters */
        int scale = font.body[0] >= 16U ? 2 : 1, y = middle - 4 * scale;
        if (y < abn_top || y + 8 * scale > abn_bottom || limit < 6 * scale) return x;
        draw_text_limited(x, y + 3 * scale, text, scale, argb & 0xffffffU,
                          (u32)(limit / (6 * scale)));
        return x + (abn_width(font, text) < limit ? abn_width(font, text) : limit);
    }
    dot = abn_glyphs(font)['.' - 32].advance;
    int cut = abn_width(font, text) > limit;
    while (*text) {
        const struct abn_glyph *g = &abn_glyphs(font)[abn_glyph_of(abn_utf8(&text))];
        if (cut && pen + g->advance > x + limit - 3 * dot) break;
        abn_glyph(font, pen, top, g, argb);
        pen += g->advance;
    }
    if (cut)
        for (int i = 0; i < 3; i++, pen += dot)
            abn_glyph(font, pen, top, &abn_glyphs(font)['.' - 32], argb);
    return pen;
}

static void abn_centre(struct abn_font font, int centre, int middle, const char *text, u32 argb,
                       int limit) {
    int width = abn_width(font, text);
    if (width > limit) width = limit;
    (void)abn_text(font, centre - width / 2, middle, text, argb, limit);
}

/* ---- words ---- */

/* The library and the tree keep names in capitals. */
static const char *abn_cased(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (abn_coded(name)) return name;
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

static const char *abn_item_name(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_CATEGORY) return name; /* the theme shows capitals */
    return abn_cased(name, out, size);
}

/* ---- the clock ---- */

struct abn_date { u32 year, month, day, hour, minute; };

static struct abn_date abn_date_of(long seconds) { /* H. Hinnant's civil_from_days */
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct abn_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long abn_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long abn_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = abn_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? abn_days((long)year + 1, 1, 1) : abn_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long abn_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = abn_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = abn_date_of(utc + rule->std * 60L).year;
    start = abn_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = abn_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, once the card is there. */
static void abn_read_clock(void) {
    char text[1024];
    long count;
    if (abn_clock.known || !look_may_animate()) return;
    abn_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(abn_clock.zone) && line[5 + n] > ' ') {
                abn_clock.zone[n] = line[5 + n];
                n++;
            }
            abn_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) abn_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* ---- the parts every view has ---- */

/* Clock, battery and its percent at the top right, ending at x 700. */
static void abn_mark_fill(int x, int y, int w, int h, u32 colour) { abn_fill(x, y, w, h, 0xff000000U | colour); }

static void abn_indicators(void) {
    char text[16];
    struct timespec now = {0, 0};
    struct abn_date date;
    u32 tone = abn_colors[AC_INDICATOR], length = 0U, hour;
    int x = 700;
    if (battery_percent >= 0 && battery_percent <= 100) {
        const char *icon = charging_state == 1 ? "i/batc" : battery_percent > 87 ? "i/bat100"
                           : battery_percent > 62 ? "i/bat75" : battery_percent > 37 ? "i/bat50"
                           : battery_percent > 12 ? "i/bat25" : "i/bat0";
        struct abn_image image = abn_first_image(icon);
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        if (bar_battery_percent()) {
            x -= abn_width(abn_bold, text);
            (void)abn_text(abn_bold, x, 30, text, tone, 80);
            x -= 4;
        }
        if (bar_battery_icon()) {
            x -= (int)image.width;
            abn_draw(image, x, 30 - (int)image.height / 2, tone);
        }
        x -= 10;
    }
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    date = abn_date_of((long)now.sec + abn_offset((long)now.sec));
    hour = abn_clock.twelve ? (date.hour % 12U ? date.hour % 12U : 12U) : date.hour;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    text[length] = 0;
    if (bar_clock()) {
        x -= abn_width(abn_bold, text);
        (void)abn_text(abn_bold, x, 30, text, tone, 80);
        x -= 10;
    }
    (void)draw_bar_marks(abn_mark_fill, x, 21, tone & 0xffffffU);
}

struct abn_prompt { const char *icon, *word; };

/* The help bar: black, its prompts centred. */
static void abn_help_bar(void) {
    struct abn_prompt prompt[6];
    const char *action = selected_action();
    u32 count = 0U, i;
    int width = 0, x;
    if (abn_bottom <= ABN_HELP_Y) return;
    abn_fill(0, ABN_HELP_Y, ABN_W, ABN_H - ABN_HELP_Y, abn_colors[AC_HELP_BG]);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        prompt[count++] = (struct abn_prompt){"i/b", menu_word[WORD_KEEP]};
        prompt[count++] = (struct abn_prompt){"i/a", menu_word[WORD_REPLACE]};
    } else {
        int home = view == VIEW_MENU && !menu_page;
        if (home || view == VIEW_SYSTEMS)
            prompt[count++] = (struct abn_prompt){"i/lr", "CHOOSE"};
        else
            prompt[count++] = (struct abn_prompt){"i/ud", "CHOOSE"};
        if (action) prompt[count++] = (struct abn_prompt){"i/a", action};
        if (!home) prompt[count++] = (struct abn_prompt){"i/b", menu_word[WORD_BACK]};
        if (selected_can_be_favorite())
            prompt[count++] = (struct abn_prompt){
                "i/y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]};
        if (random_scope() != RANDOM_NONE)
            prompt[count++] = (struct abn_prompt){"i/x", menu_word[WORD_RANDOM]};
    }
    for (i = 0U; i < count; i++) width += 20 + abn_width(abn_help, prompt[i].word) + (i ? 14 : 0);
    x = (ABN_W - width) / 2;
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char words[96];
        x = ABN_W - 12 - width;
        if (x > 60)
            (void)abn_text(abn_help, 12, 452,
                           abn_cased(pending_launch_name(&pending_launch), words, sizeof(words)),
                           abn_colors[AC_HELP_TEXT], x - 24);
    }
    for (i = 0U; i < count; i++) {
        struct abn_image icon = abn_first_image(prompt[i].icon);
        abn_draw(icon, x, 452 - (int)icon.height / 2, abn_colors[AC_HELP_ICON]);
        x = abn_text(abn_help, x + 20, 452, prompt[i].word, abn_colors[AC_HELP_TEXT], 200) + 14;
    }
}

/* ---- the system view: the roots, and the systems ---- */

static u32 abn_art_tint(u32 opacity) {
    u32 art = abn_colors[AC_ART];
    return ((art >> 24) * opacity / 255U) << 24 | (art & 0xffffffU);
}

static void abn_carousel(void) {
    u32 count = current_count(), tone = abn_colors[AC_SYSTEM_LOGO];
    int home = view == VIEW_MENU;
    char folder[32];
    if (!count) return;
    for (int k = -2; k <= 2; k++) {
        u32 row = (u32)(((int)selection + k % (int)count + (int)count) % (int)count);
        u32 item = item_on_row(row), opacity = k ? ABN_DIM : 255U;
        int x = (ABN_W - ABN_SLICE_W) / 2 + k * ABN_SLOT;
        struct abn_image art = {0, 0U, 0U, 0U};
        if (home) {
            const char *key = menu_node[item & ITEM_INDEX].key;
            char name[24] = "r/";
            for (u32 i = 0U; key && i < 21U && key[i]; i++) name[i + 2U] = key[i];
            art = abn_first_image(name);
            if (row_is_muted(row)) opacity /= 2U;
        } else if (abn_folder(item & ITEM_INDEX, folder)) {
            art = abn_system_image('s', folder);
        }
        abn_draw(art, x, 0, abn_art_tint(opacity));
    }
    u32 item = item_on_row(selection);
    struct abn_image logo = {0, 0U, 0U, 0U};
    if (!home && abn_folder(item & ITEM_INDEX, folder)) logo = abn_system_image('L', folder);
    if (logo.body) {
        abn_draw(logo, (ABN_W - (int)logo.width) / 2, 240 - (int)logo.height / 2, tone);
    } else { /* the theme's own way for a system without a logo */
        const char *name = item_name(item);
        if (name) abn_centre(abn_name, 360, 240, name, tone, 576);
    }
}

/* ---- the gamelist views ---- */

static int abn_detailed(void) {
    return view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION;
}

static u32 abn_first_row(void) {
    u32 count = current_count();
    if (count <= ABN_LINES || selection < ABN_LINES / 2) return 0U;
    u32 first = selection - ABN_LINES / 2;
    return first + ABN_LINES > count ? count - ABN_LINES : first;
}

static const char *abn_row_value(u32 item) {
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
    return text;
}

/* A page's own name over its list. */
static void abn_heading(int centre, int limit) {
    const char *name = 0;
    char words[96], folder[32];
    u32 tone = abn_colors[AC_LOGO];
    if (view == VIEW_GAMES && active_system != ports_system(&catalog)) {
        if (abn_folder(active_system, folder)) {
            struct abn_image logo = abn_system_image('l', folder);
            if (logo.body) {
                abn_draw(logo, centre - (int)logo.width / 2, 64 - (int)logo.height / 2, tone);
                return;
            }
        }
        name = catalog_system_name(active_system);
    } else if (view == VIEW_MEDIA_ENTRIES) {
        name = catalog_media_category_name(active_media_category);
    } else {
        u32 node = view == VIEW_MENU ? menu_page : view_node();
        name = menu_node[node].label;
    }
    abn_centre(abn_logo, centre, 64, abn_cased(name, words, sizeof(words)), tone, limit);
}

/* The seven lines. The detailed view's stand left, the basic view's centred. */
static void abn_list(int detailed) {
    u32 count = current_count(), first = abn_first_row();
    int limit = detailed ? 280 : 660;
    for (u32 n = 0U; n < ABN_LINES && first + n < count; n++) {
        u32 i = first + n, item = item_on_row(i);
        int middle = ABN_LIST_Y + (int)((2U * n + 1U) * ABN_LIST_H / (2U * ABN_LINES));
        u32 tone = abn_colors[i == selection ? AC_SELECTED : AC_UNSELECTED];
        const char *value = abn_row_value(item), *name;
        char words[96], line[160];
        if (middle + 20 <= abn_top || middle - 20 >= abn_bottom) continue;
        name = abn_item_name(item, words, sizeof(words));
        if (view == VIEW_MENU && row_is_muted(i))
            tone = (tone & 0xffffffU) | ((tone >> 25) << 24);
        if (value) { /* a setting: its name, then what it is set to */
            u32 length = append_text(line, 0U, menu_node[item & ITEM_INDEX].label);
            int change = i == selection && selected_kind() == MENU_KIND_SETTING;
            length = append_text(line, length, change ? "   < " : "   ");
            length = append_text(line, length, value);
            if (change) (void)append_text(line, length, " >");
            name = line;
        } else if (view == VIEW_ADD && add_row_is_member(i)) {
            u32 length = append_text(line, 0U, "\xc2\xbb ");
            (void)append_text(line, length, name);
            name = line;
        }
        if (detailed) (void)abn_text(abn_list_font, 30, middle, name, tone, limit);
        else abn_centre(abn_list_font, 360, middle, name, tone, limit);
    }
}

/* The box art, as large as 292 by 220 at 540,140, its corners rounded. */
static void abn_artwork(void) {
    static u32 pixels[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
    int w, h, x, y, radius = 10;
    if (!view_takes_pictures() || !picture_width || picture_item != selected_game()) return;
    w = 292;
    h = (int)(picture_height * 292U / picture_width);
    if (h > 220) h = 220, w = (int)(picture_width * 220U / picture_height);
    x = 540 - w / 2, y = 140 - h / 2;
    if (y + h <= abn_top || y >= abn_bottom) return;
    art_draw(pixels, picture_width, picture_blocks, picture_width, picture_height);
    for (int row = 0; row < h; row++) {
        const u32 *from = pixels + (u32)row * picture_height / (u32)h * picture_width;
        int edge = row < radius ? radius - row : row >= h - radius ? row - (h - radius - 1) : 0;
        int skip = 0;
        if (y + row < abn_top || y + row >= abn_bottom) continue;
        while (edge && (radius - skip) * (radius - skip) + edge * edge > radius * radius) skip++;
        for (int column = skip; column < w - skip; column++)
            abn_back[(y + row) * ABN_W + x + column] =
                from[(u32)column * picture_width / (u32)w];
    }
}

/* What the scraper knows. The theme shows a description where there is one;
 * else its release date and players icons carry what there is. */
static void abn_metadata(void) {
    char text[16];
    int x = 397;
    if (!view_takes_pictures() || picture_item != selected_game() || !picture_has_about) return;
    if (picture_about.text[0]) {
        const char *at = picture_about.text, *end = at + sizeof(picture_about.text);
        for (int line = 0; line < 4 && at < end && *at; line++) {
            char words[96];
            u32 n = 0U, cut = 0U;
            while (at + n < end && at[n] && n + 1U < sizeof(words)) {
                words[n] = at[n];
                words[n + 1U] = 0;
                if (abn_width(abn_body, words) > 290) break;
                if (at[n] == ' ') cut = n;
                n++;
            }
            if (at + n < end && at[n] && cut) n = cut;
            words[n] = 0;
            (void)abn_text(abn_body, x, 291 + line * 25, words, abn_colors[AC_TEXT], 290);
            at += n;
            while (at < end && *at == ' ') at++;
        }
        return;
    }
    if (picture_about.year) {
        struct abn_image icon = abn_first_image("i/date");
        abn_draw(icon, x, 296 - (int)icon.height / 2, abn_colors[AC_META_ICON]);
        text[append_number(text, 0U, picture_about.year)] = 0;
        x = abn_text(abn_bold, x + 27, 296, text, abn_colors[AC_META], 80) + 20;
    }
    if (picture_about.players) {
        struct abn_image icon = abn_first_image("i/players");
        abn_draw(icon, x, 296 - (int)icon.height / 2, abn_colors[AC_META_ICON]);
        text[append_number(text, 0U, picture_about.players)] = 0;
        (void)abn_text(abn_bold, x + 27, 296, text, abn_colors[AC_META], 80);
    }
}

/* ---- the pages the theme has no like of, in the same hand ---- */

static void abn_search(void) {
    char text[SEARCH_MAX + 16U];
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    u32 length = 0U;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    abn_centre(abn_logo, 360, 34, length ? text : menu_word[WORD_SEARCH_HINT],
               abn_colors[length ? AC_SELECTED : AC_LOGO], 500);
    if (length && !search_count)
        abn_centre(abn_list_font, 360, 76, menu_word[WORD_NO_MATCH], abn_colors[AC_UNSELECTED], 660);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char words[96];
        u32 row = first + i;
        abn_centre(abn_list_font, 360, 68 + (int)i * 26,
                   abn_item_name(item_on_row(row), words, sizeof(words)),
                   abn_colors[row == selection ? AC_SELECTED : AC_UNSELECTED], 660);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 224 + (int)search_key_row(key) * 36;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        if (lit) abn_fill(x + 3, y + 1, width - 6, 34, 0xff000000U | 0x444444U);
        abn_centre(abn_list_font, x + width / 2, y + 18,
                   !wide ? letter : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                   abn_colors[lit ? AC_SELECTED : AC_META], width);
    }
}

static void abn_choices(void) {
    char words[96];
    abn_centre(abn_logo, 360, 64, abn_item_name(choices.item, words, sizeof(words)),
               abn_colors[AC_LOGO], 660);
    for (u32 row = 0U; row < current_count(); row++) {
        const char *value = row ? choices_power_text() : choices_core_text();
        int y = 170 + (int)row * 90, fixed = !row && !choices.emulators;
        char line[128];
        u32 length = append_text(line, 0U, row == selection && !fixed ? "< " : "");
        length = append_text(line, length, value);
        if (row == selection && !fixed) (void)append_text(line, length, " >");
        abn_centre(abn_bold, 360, y, menu_word[row ? WORD_POWER : WORD_EMULATOR],
                   abn_colors[AC_META], 660);
        abn_centre(abn_list_font, 360, y + 32, line,
                   abn_colors[row == selection ? AC_SELECTED : AC_UNSELECTED], 660);
    }
    if (choices_note())
        abn_centre(abn_bold, 360, 380, choices_note(), abn_colors[AC_META], 660);
}

/* ---- the frame ---- */

static void abn_compose(int top, int bottom) {
    int home = view == VIEW_MENU && !menu_page;
    int carousel = home || view == VIEW_SYSTEMS;
    u32 ground;
    abn_top = top, abn_bottom = bottom;
    ground = abn_colors[carousel ? AC_SYSTEM_BG : abn_detailed() ? AC_LIST_BG : AC_PANEL] & 0xffffffU;
    for (int y = top * ABN_W; y < bottom * ABN_W; y++) abn_back[y] = ground;
    volatile u8 *display = fb;
    fb = (volatile u8 *)abn_back; /* the menu's own letters, for other languages */
    if (carousel) {
        abn_carousel();
        abn_indicators();
    } else if (view == VIEW_SEARCH) {
        abn_search();
    } else if (view == VIEW_CHOICES) {
        abn_choices();
    } else {
        int detailed = abn_detailed();
        if (detailed) abn_fill(0, 0, 360, ABN_H, abn_colors[AC_PANEL]);
        if (view == VIEW_ADD) {
            char words[96];
            abn_centre(abn_logo, 360, 64, abn_item_name(add_item, words, sizeof(words)),
                       abn_colors[AC_LOGO], 660);
        } else {
            abn_heading(detailed ? 180 : 360, detailed ? 300 : 660);
        }
        if (!current_count() && view != VIEW_MENU)
            abn_centre(abn_list_font, detailed ? 180 : 360, 250, menu_word[WORD_LOADING],
                       abn_colors[AC_UNSELECTED], 300);
        abn_list(detailed);
        if (detailed) {
            abn_artwork();
            abn_metadata();
        }
        abn_indicators();
    }
    abn_help_bar();
    fb = display;
    {
        const u64 *from = (const u64 *)(abn_back + top * ABN_W);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
        BIRD_PROFILE_RECTANGLE(0, top, ABN_W, bottom - top);
        for (u32 n = (u32)(bottom - top) * ABN_W / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
    abn_top = 0, abn_bottom = ABN_H;
}

/* After anything changed. Only the lit line moved in the same list: the rows
 * above it keep their pixels. 0: no pack, or not the handheld's screen. */
static int look_frame(void) {
    u32 place, first, count;
    if (!look_screen()) return 0;
    abn_load_first();
    if (!abn_ready) return 0;
    abn_open_systems();
    abn_read_clock();
    place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    first = abn_first_row();
    count = current_count();
    /* A game's picture reaches above the list, so those views draw whole. */
    if (!ABN_ALWAYS_FULL && !view_takes_pictures() && abn_at.valid && abn_at.view == view && abn_at.place == place && abn_at.count == count &&
        abn_at.first == first && abn_at.selection != selection && view != VIEW_SEARCH && view != VIEW_CHOICES &&
        view != VIEW_SYSTEMS && !(view == VIEW_MENU && !menu_page))
        abn_compose(ABN_LIST_CLIP_TOP, ABN_LIST_CLIP_END);
    else
        abn_compose(0, ABN_H);
    abn_at.view = view, abn_at.place = place, abn_at.first = first, abn_at.count = count;
    abn_at.selection = selection, abn_at.valid = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the theme's black. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    abn_load_first();
    if (!abn_ready) return 0;
    for (u32 i = 0U; i < ABN_W * ABN_H / 2U; i++) ((volatile u64 *)fb)[i] = 0U;
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* Left and Right: along the carousel, to the next system from a gamelist, as
 * the theme has it, and a screenful in any other list. */
static int look_press(u32 code, int *redraw) {
    int step = code == BTN_DPAD_LEFT ? -1 : 1;
    u32 count;
    *redraw = 0;
    if (!abn_ready || view == VIEW_SEARCH || view == VIEW_CHOICES || code_state) return 0;
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT) return 0;
    if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
    count = current_count();
    if (!count) return 1;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog)) {
        u32 systems = list_count(MENU_LIST_SYSTEMS);
        if (systems < 2U) return 1;
        u32 row = (row_of_system(active_system) + systems + (u32)step) % systems;
        active_system = system_on_row(&catalog, row);
        selection = 0U;
    } else if (view == VIEW_SYSTEMS || (view == VIEW_MENU && !menu_page)) {
        selection = (selection + count + (u32)step) % count;
    } else {
        u32 to = step < 0 ? (selection > ABN_LINES ? selection - ABN_LINES : 0U)
                          : (selection + ABN_LINES < count ? selection + ABN_LINES : count - 1U);
        if (to == selection) return 1;
        selection = to;
    }
    reset_selected_text_scroll();
    chime('1'); /* the look's sideways sound */
    *redraw = 1;
    return 1;
}

static void look_input(void) {}

/* Art on the card is read once the hold is over (bird-look-run.h). */
static u64 look_poll_timeout(u64 timeout_ms) {
    if (abn_ready && !abn_systems_tried && !menu_dim_level && !saver && abn_at.valid) {
        u64 now = boot_ms();
        timeout_ms = look_hold_timeout(now, timeout_ms);
    }
    return timeout_ms;
}

static void look_service(void) {
    if (!abn_ready || menu_dim_level || saver || !abn_at.valid) return;
    if (!abn_systems_tried) {
        u64 now = boot_ms();
        (void)look_hold_over(now);
        abn_open_systems();
        if (abn_systems_fd >= 0 && (view == VIEW_SYSTEMS || view == VIEW_GAMES))
            abn_compose(0, ABN_H);
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void abn_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) abn_back[row * 720 + column] = tone;
}

static void abn_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        abn_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* The art book's list: a dark page, large type, the chosen line on a white band. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 4;
    abn_top = 0, abn_bottom = ABN_H;
    abn_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x5a5a62U);
    abn_slab(x0, top, x1, bottom, r, 0x141418U);
    abn_qfill(x0 + 26, top + 56, x1 - x0 - 52, 2, 0x5a5a62U);
    (void)abn_text(abn_logo, x0 + 26, top + 30, v->title, 0xffffffffU, 220);
    if (v->battery[0])
        (void)abn_text(abn_help, x1 - 26 - abn_width(abn_help, v->battery), top + 30, v->battery, 0xffa0a0aaU, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0xff141418U : 0xffe6e6eaU;
        if (lit) abn_qfill(x0 + 18, mid - 21, x1 - x0 - 36, 42, 0xf2f2f4U);
        if (row == v->light) {
            (void)abn_text(abn_bold, end - 10, mid, ">", tone, 20), end -= 22;
            end -= abn_width(abn_bold, v->value);
            (void)abn_text(abn_bold, end, mid, v->value, tone, 90);
            (void)abn_text(abn_bold, end - 20, mid, "<", tone, 20), end -= 34;
        }
        (void)abn_text(abn_bold, x0 + 44, mid, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = abn_text(abn_help, x, y, "A ", 0xffffffffU, 40) + 8;
    x = abn_text(abn_help, x, y, v->open, 0xffa0a0aaU, 130) + 24;
    x = abn_text(abn_help, x, y, "B ", 0xffffffffU, 40) + 8;
    (void)abn_text(abn_help, x, y, v->back, 0xffa0a0aaU, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(abn_back, at);
    return at;
}
