/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Violetear: the menu as tiles of thin boxes on near-black, soft violet with
 * cyan and magenta (apps/violetear/README.md). The list stands on the left and
 * what it points at on the right, and every level deeper divides the screen
 * another way: the edges of the tiles run from the old places to the new ones.
 * The mood and the split layout come from diinki-retrofuture
 * (github.com/diinki/diinki-retrofuture, MIT); no code, picture, font or
 * artwork of theirs is used. Built only as a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's, and every button does what it does there.
 * The screen is composed a band of 16 lines at a time in a small buffer, and
 * only bands whose contents changed are composed and copied (the way Bowerbird
 * does it, whose drawing this file started from). A press is on the screen at
 * once; the edges move over the finished page. At rest nothing wakes up. Part of
 * bird-launcher.c. */

#include "../xmbird/zones.generated.h" /* for the clock */

/* One step of the tiles dividing anew. 0: they do not move. */
#ifndef VT_STEP_MS
#define VT_STEP_MS 22U
#endif
#define VT_STEPS 6U

#define VT_W 720
#define VT_H 480
#define VT_BAND 16
#define VT_BANDS (VT_H / VT_BAND)

#define VT_BG 0x0c0b10U
#define VT_TILE 0x15121cU
#define VT_EDGE 0x5b4a8aU
#define VT_VIOLET 0xa78bfaU
#define VT_TEXT 0xddd4f7U
#define VT_SOFT 0x9d8fc4U
#define VT_DIM 0x5d546eU
#define VT_CYAN 0x63ece4U
#define VT_MAGENTA 0xff5cc4U

/* The list, what it points at, and two small tiles. */
#define VT_LIST 0U
#define VT_MAIN 1U
#define VT_CLOCK 2U
#define VT_POWER 3U
#define VT_TILES 4U

#define VT_HEAD_H 28
#define VT_FOOT_H 24

struct vt_rect { int x, y, w, h; };

/* How the screen is divided: the first page, one deeper, then the two that
 * take turns, then search and a game's choices. A tile of no width is not
 * there; its numbers are where its edges go to and come from. */
static const struct vt_rect vt_layout[5][VT_TILES] = {
    {{8, 44, 296, 392}, {312, 44, 400, 264}, {312, 316, 196, 120}, {516, 316, 196, 120}},
    {{8, 44, 372, 392}, {388, 44, 324, 296}, {388, 348, 158, 88}, {554, 348, 158, 88}},
    {{8, 44, 436, 392}, {452, 44, 260, 264}, {452, 316, 260, 56}, {452, 380, 260, 56}},
    {{8, 44, 436, 392}, {452, 140, 260, 296}, {452, 44, 126, 88}, {586, 44, 126, 88}},
    {{8, 44, 704, 392}, {712, 44, 0, 392}, {712, 316, 0, 56}, {712, 380, 0, 56}},
};

static u32 vt_band[VT_W * VT_BAND] __attribute__((aligned(8)));
static u32 vt_hash[VT_BANDS];  /* of what each band on the screen holds */
static u32 vt_next[VT_BANDS];  /* and of what it should */
static u8 vt_known;            /* the screen holds what vt_hash says */
static u8 vt_marking;          /* composing to learn what changed */
static int vt_top;             /* the band being drawn */
static u32 vt_depth_seen = ~0U, vt_layout_seen;

static struct {
    u32 step; /* 0: none */
    u32 from, to;
    struct vt_rect drawn[8U * VT_TILES]; /* four edges, twice */
    u32 colour[8U * VT_TILES];
    u32 count;
    u64 next_ms;
} vt_move;

/* The picture: copied around, drawn once, straight to the screen. */
static struct {
    struct vt_rect at; /* w 0: none */
    u32 item;
} vt_pic, vt_pic_seen;

static struct {
    char zone[64];
    u8 known, twelve;
} vt_clock;

/* ---- drawing into a band ---- */

/* Nothing of these lines is in the band being drawn. */
static int vt_off(int y, int h) { return !vt_marking && (y + h <= vt_top || y >= vt_top + VT_BAND); }

/* While marking, a primitive only adds itself to the bands it touches. */
static void vt_mark(int y, int h, u32 key) {
    int first = y < 0 ? 0 : y / VT_BAND, last = (y + h - 1) / VT_BAND;
    if (h <= 0 || y >= VT_H) return;
    if (last >= VT_BANDS) last = VT_BANDS - 1;
    for (int i = first; i <= last; i++) vt_next[i] = (vt_next[i] ^ key) * 16777619U;
}

static u32 vt_key(u32 a, u32 b, u32 c, u32 d) {
    u32 key = 2166136261U;
    key = (key ^ a) * 16777619U;
    key = (key ^ b) * 16777619U;
    key = (key ^ c) * 16777619U;
    return (key ^ d) * 16777619U;
}

/* Pixels of one rectangle into the band, no marking. */
static void vt_paint(int x, int y, int w, int h, u32 colour) {
    int end_y = y + h, end_x = x + w;
    if (x < 0) x = 0;
    if (end_x > VT_W) end_x = VT_W;
    if (y < vt_top) y = vt_top;
    if (end_y > vt_top + VT_BAND) end_y = vt_top + VT_BAND;
    for (; y < end_y; y++) {
        u32 *at = vt_band + (y - vt_top) * VT_W;
        for (int i = x; i < end_x; i++) at[i] = colour;
    }
}

static void vt_fill(int x, int y, int w, int h, u32 colour) {
    if (vt_marking) {
        vt_mark(y, h, vt_key((u32)x | (u32)y << 16, (u32)w | (u32)h << 16, colour, 1U));
        return;
    }
    vt_paint(x, y, w, h, colour);
}

static void vt_frame_rect(int x, int y, int w, int h, int line, u32 colour) {
    vt_fill(x, y, w, line, colour);
    vt_fill(x, y + h - line, w, line, colour);
    vt_fill(x, y + line, line, h - 2 * line, colour);
    vt_fill(x + w - line, y + line, line, h - 2 * line, colour);
}

/* ---- letters: the launcher's 5x7, each as wide as it is ---- */

/* A character's mark row and seven rows of five points. */
static void vt_rows(u32 code, u8 *rows) {
    for (u32 i = 0U; i < 8U; i++) rows[i] = 0U;
    if (code == ' ' || code > 0xffU) return;
    if (language_byte((char)code)) {
        if (code < 0x20U && code <= menu_glyphs[0])
            for (u32 i = 0U; i < 8U; i++) rows[i] = menu_glyphs[1U + (code - 1U) * 8U + i];
        return;
    }
    if (code == '_') {
        rows[7] = 31U;
        return;
    }
    const struct glyph *glyph = find_glyph(code == '<' ? '>' : (char)code);
    for (u32 i = 0U; i < 7U; i++) {
        u32 row = glyph->row[i];
        if (code == '<')
            row = (row & 1U) << 4 | (row & 2U) << 2 | (row & 4U) | (row & 8U) >> 2 | (row & 16U) >> 4;
        rows[i + 1U] = (u8)row;
    }
    if (code - 'a' < sizeof(font_mark)) rows[0] = font_mark[code - 'a'];
}

/* The next character: its points, and in *width how many columns of them. A
 * wide glyph is 12 by 12 points, drawn at half the scale. */
static const u8 *vt_next_char(const char **text, u8 *rows, u32 *width, int *wide) {
    u32 code = (u8)*(*text)++;
    *wide = 0;
    if (language_byte((char)code) && code < 0x20U && code > menu_glyphs[0] &&
        (u8)**text >= 0x80U) {
        u32 glyph = (code - menu_glyphs[0] - 1U) * 128U + ((u8)*(*text)++ - 0x80U);
        *wide = 1;
        *width = 7U;
        return glyph < menu_wide_glyphs
                   ? menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U : 0;
    }
    vt_rows(code, rows);
    u32 all = 0U;
    for (u32 i = 0U; i < 8U; i++) all |= rows[i];
    if (!all) {
        *width = 3U;
        return rows;
    }
    /* Trim the empty columns on both sides. */
    u32 left = (u32)__builtin_clz(all) - 27U;
    for (u32 i = 0U; i < 8U; i++) rows[i] = (u8)((u32)rows[i] << left & 31U);
    all = all << left & 31U;
    *width = 5U - (u32)__builtin_ctz(all);
    return rows;
}

/* How wide a text is, in pixels, at a scale. */
static int vt_width(const char *text, int scale) {
    u8 rows[8];
    u32 width;
    int wide, total = 0;
    while (*text) {
        (void)vt_next_char(&text, rows, &width, &wide);
        total += (int)(width + 1U) * scale;
    }
    return total ? total - scale : 0;
}

/* Text with its seven rows from y down, at most limit pixels, ".." where it is
 * cut. bold: each point one pixel wider. Returns the x after it. */
static int vt_text(int x, int y, const char *text, int scale, u32 colour, int limit, int bold) {
    /* bold -1: each point stands alone, as on a dot matrix. */
    int gap = bold < 0;
    int dot_size = gap ? scale - 1 : scale + bold;
    if (gap) bold = 0;
    int cut = vt_width(text, scale) > limit, end = x + (cut ? limit - 4 * scale : limit);
    if (vt_marking) {
        u32 key = vt_key((u32)x | (u32)y << 16, colour, (u32)limit | (u32)scale << 16, (u32)bold | (u32)gap << 8);
        for (const char *at = text; *at; at++) key = (key ^ (u8)*at) * 16777619U;
        vt_mark(y - scale, 9 * scale, key);
    }
    while (*text) {
        u8 rows[8];
        u32 width;
        int wide;
        const u8 *points = vt_next_char(&text, rows, &width, &wide);
        if (x + (int)width * scale > end + scale) break;
        if (!vt_marking && y + 8 * scale > vt_top && y - 2 * scale < vt_top + VT_BAND) {
            if (wide) {
                int dot = scale / 2 ? scale / 2 : 1;
                for (int row = 0; points && row < 12; row++) {
                    u32 bits = (u32)points[row * 2] | (u32)points[row * 2 + 1] << 8;
                    for (int column = 0; column < 12; column++)
                        if (bits >> (11 - column) & 1U)
                            vt_paint(x + column * dot, y + row * dot - scale, dot + bold, dot,
                                     colour);
                }
            } else {
                for (int row = 0; row < 8; row++)
                    for (u32 bits = points[row], column = 0U; column < 5U; column++)
                        if (bits >> (4U - column) & 1U)
                            vt_paint(x + (int)column * scale, y + (row - 1) * scale,
                                     dot_size, gap ? scale - 1 : scale, colour);
            }
        }
        x += (int)(width + 1U) * scale;
    }
    if (cut) x = vt_text(x, y, "..", scale, colour, 4 * scale, gap ? -1 : bold);
    return x;
}

static void vt_text_right(int end, int y, const char *text, u32 colour, int limit) {
    int width = vt_width(text, 2);
    if (width > limit) width = limit;
    (void)vt_text(end - width, y, text, 2, colour, width, 0);
}

static void vt_text_middle(int x, int w, int y, const char *text, u32 colour, int bold) {
    int width = vt_width(text, 2);
    if (width > w) width = w;
    (void)vt_text(x + (w - width) / 2, y, text, 2, colour, width, bold);
}

/* ---- the clock ---- */

struct vt_date { u32 weekday, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct vt_date vt_date_of(long seconds, u32 *year) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct vt_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.weekday = (u32)((days + 4) % 7);
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    *year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    return date;
}

static long vt_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long vt_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = vt_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? vt_days((long)year + 1, 1, 1) : vt_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long vt_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]), year;
    const struct xmb_rule *rule;
    long start, end;
    int summer;
    for (const char *at = vt_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    (void)vt_date_of(utc + rule->std * 60L, &year);
    start = vt_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = vt_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void vt_read_clock(void) {
    char text[1024];
    long count;
    if (vt_clock.known || !storage_ready) return;
    vt_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(vt_clock.zone) && line[5 + n] > ' ') {
                vt_clock.zone[n] = line[5 + n];
                n++;
            }
            vt_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) vt_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* ---- where we are ---- */

/* The views that are a dialog of their own. */
static int vt_panel(void) { return view == VIEW_SEARCH || view == VIEW_CHOICES; }

/* How far in the page on the screen is; 0 is the first. */
static u32 vt_depth(void) {
    u32 at = view == VIEW_MENU ? menu_page : view_node(), depth = 0U;
    while (at) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION || view == VIEW_ADD)
        depth++;
    return depth;
}

/* Which of vt_layout divides the screen at this depth. */
static u32 vt_layout_of(u32 depth) {
    if (vt_panel()) return 4U;
    return depth < 2U ? depth : 2U + (depth & 1U);
}

/* ---- the path along the top ---- */

static void vt_tile(struct vt_rect at) {
    if (at.w <= 0) return;
    vt_fill(at.x, at.y, at.w, at.h, VT_TILE);
    vt_frame_rect(at.x, at.y, at.w, at.h, 1, VT_EDGE);
}

/* A cell for each level that was gone through. */
static void vt_path(void) {
    char path[64];
    u32 length = view == VIEW_MENU && !menu_page ? 0U : current_breadcrumb(path, sizeof(path));
    int x = 8;
    path[length < sizeof(path) ? length : sizeof(path) - 1U] = 0;
    vt_tile((struct vt_rect){x, 8, 96, 28});
    vt_fill(x + 1, 9, 4, 26, VT_CYAN);
#ifdef BIRD_GOODBYE
    (void)vt_text(x + 14, 15, LOOK_SAYS("HOME"), 2, VT_VIOLET, 76, 0);
#else
    (void)vt_text(x + 14, 15, menu_node[MENU_NODE_HOME].label, 2, VT_VIOLET, 76, 0);
#endif
    x += 104;
    for (u32 at = 0U; at < length && x < VT_W - 48;) {
        char name[48];
        u32 n = 0U, start = at;
        while (at < length && !(path[at] == ' ' && path[at + 1] == '/' && path[at + 2] == ' ')) {
            if (n + 1U < sizeof(name)) name[n++] = path[at];
            at++;
        }
        if (at - start > n) {
            n -= 2U;
            if (menu_glyphs && (u8)name[n - 1U] > menu_glyphs[0] &&
                (u8)name[n - 1U] < 0x20U) n--;
            name[n++] = '.';
            name[n++] = '.';
        }
        int last = at >= length;
        at += 3U;
        name[n] = 0;
        int width = vt_width(name, 2) + 24;
        if (width > VT_W - 8 - x) width = VT_W - 8 - x;
        vt_tile((struct vt_rect){x, 8, width, 28});
        if (last) vt_fill(x + 1, 33, width - 2, 2, VT_MAGENTA);
        (void)vt_text(x + 12, 15, name, 2, last ? VT_TEXT : VT_SOFT, width - 20, 0);
        x += width + 8;
    }
}

/* ---- the buttons along the bottom ---- */

static int vt_hint(int x, const char *button, const char *word) {
    vt_frame_rect(x, 448, 22, 24, 1, bird_key_fill(button, VT_CYAN));
    vt_text_middle(x, 22, 453, bird_key_mark(button), bird_key_fill(button, VT_CYAN), 0);
    bird_key_over(button, x + 11, 460, 20, bird_key_fill(button, VT_CYAN), vt_fill);
    return vt_text(x + 30, 453, word, 2, VT_SOFT, 180, 0) + 24;
}

static void vt_bottom_bar(void) {
    const char *action = selected_action();
    int x = 8;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = vt_hint(x, "B", menu_word[WORD_KEEP]);
        (void)vt_hint(x, "A", menu_word[WORD_REPLACE]);
        return;
    }
    if (view != VIEW_MENU || menu_page)
        x = vt_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (action) x = vt_hint(x, "A", action);
    if (selected_can_be_favorite())
        x = vt_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (view != VIEW_CHOICES && random_scope() != RANDOM_NONE)
        (void)vt_hint(x, "X", menu_word[WORD_RANDOM]);
}

/* What is queued, or the note about the selected row. 0: nothing to say. */
static int vt_status(int x, int y, int w, u32 colour) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE &&
        pending_replacement != PENDING_REPLACEMENT_CONFIRM) {
        int at = vt_text(x, y, menu_word[WORD_QUEUED], 2, VT_CYAN, 160, 0);
        (void)vt_text(at + 14, y, pending_launch_name(&pending_launch), 2, colour,
                      x + w - at - 14, 0);
        return 1;
    }
    const char *note = selected_note();
    if (note) (void)vt_text(x, y, note, 2, colour, w, 0);
    return note != 0;
}

/* ---- a row's words ---- */

/* The name of a row, and for a setting or a fact its value apart from it. */
static const char *vt_row_words(u32 item, char *label, u32 room, const char **value,
                                int *changes) {
    const char *name = item_name(item);
    *value = 0;
    *changes = 0;
    if (!name || item < ITEM_NODE || item >= ITEM_SYSTEM) return name;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return name;
    const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                       : info_text[node->target];
    u64 size = string_length(node->label);
    if (!text[0] || size >= string_length(text) || size >= room) return name;
    for (u64 i = 0U; i < size; i++) label[i] = node->label[i];
    label[size] = 0;
    *value = text + size;
    while (**value == ' ') (*value)++;
    *changes = node->kind == MENU_KIND_SETTING;
    return label;
}

/* 1: A goes further in. */
static int vt_row_leads(u32 item) {
    if (item >= ITEM_COLLECTION) return 1; /* systems and collections */
    if (item < ITEM_NODE) return 0;
    u32 kind = menu_node[item & ITEM_INDEX].kind;
    return kind == MENU_KIND_PAGE || kind == MENU_KIND_LIST;
}

/* ---- the list, on the left ---- */

static void vt_row(u32 index, int y, int x, int w, int height) {
    u32 item = item_on_row(index);
    char label[64];
    const char *value;
    int changes;
    const char *name = vt_row_words(item, label, sizeof(label), &value, &changes);
    int lit = index == selection, end = x + w - 12;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 ink = lit ? VT_BG : muted ? VT_DIM : VT_TEXT, soft = lit ? VT_BG : VT_SOFT;
    if (!name || vt_off(y - 2, height + 4)) return;
    if (lit) {
        vt_fill(x, y + 2, w, height - 4, VT_VIOLET);
        vt_fill(x, y + 2, 5, height - 4, VT_CYAN);
        vt_fill(x + w - 5, y + 2, 5, height - 4, VT_MAGENTA);
    }
    int middle = y + (height - 14) / 2;
    if (value) {
        if (changes) {
            vt_text_right(end, middle, ">", soft, 20);
            end -= 18;
        }
        int width = vt_width(value, 2);
        if (width > w / 2) width = w / 2;
        vt_text_right(end, middle, value, soft, width);
        end -= width;
        if (changes) {
            vt_text_right(end - 8, middle, "<", soft, 20);
            end -= 18;
        }
        end -= 12;
    } else if (!muted && view != VIEW_ADD && vt_row_leads(item)) {
        vt_text_right(end, middle, ">", soft, 20);
        end -= 22;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        /* A favorite: a small magenta diamond. */
        for (int i = 0; i < 6; i++) {
            vt_fill(end - 8 - i, middle + 1 + i, 2 * i + 2, 1, VT_MAGENTA);
            vt_fill(end - 8 - i, middle + 12 - i, 2 * i + 2, 1, VT_MAGENTA);
        }
        end -= 24;
    }
    (void)vt_text(x + 16, middle, name, 2, ink, end - x - 16, 0);
}

static void vt_list(struct vt_rect at) {
    u32 count = current_count(), first = viewport_first(view, selection), length;
    int rows_y = at.y + VT_HEAD_H + 2, w = at.w - 16;
    int height = (at.h - VT_HEAD_H - VT_FOOT_H - 2) / (int)MENU_PAGE_ROWS;
    char text[24];
    const char *title = view == VIEW_MENU
#ifdef BIRD_GOODBYE
                            ? (menu_page ? menu_node[menu_page].label : LOOK_SAYS("HOME"))
#else
                            ? menu_node[menu_page].label
#endif
                            : current_sidebar_label();
    int title_room = at.w - 120;
    (void)vt_text(at.x + 16, at.y + 8, title, 2, VT_CYAN, title_room, 0);
    vt_fill(at.x + 1, at.y + VT_HEAD_H, at.w - 2, 1, VT_EDGE);
    if (count) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
        text[length] = 0;
        vt_text_right(at.x + at.w - 12, at.y + 8, text, VT_SOFT, 100);
    } else if (view != VIEW_MENU) {
        (void)vt_text(at.x + 24, rows_y + 12, menu_word[WORD_LOADING], 2, VT_SOFT, at.w - 40, 0);
    }
    if (count > MENU_PAGE_ROWS) {
        /* Where in the list this page of it is. */
        int h = height * (int)MENU_PAGE_ROWS;
        u32 shown = count - first < MENU_PAGE_ROWS ? count - first : MENU_PAGE_ROWS;
        int thumb = (int)((u32)h * shown / count);
        if (thumb < 12) thumb = 12;
        int top = (int)((u32)(h - thumb) * first / (count - shown ? count - shown : 1U));
        w -= 10;
        vt_fill(at.x + at.w - 9, rows_y, 1, h, VT_EDGE);
        vt_fill(at.x + at.w - 11, rows_y + top, 5, thumb, VT_VIOLET);
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        vt_row(first + i, rows_y + (int)i * height, at.x + 8, w, height);
    (void)vt_status(at.x + 12, at.y + at.h - 20, at.w - 24, VT_SOFT);
}

/* ---- what the list points at, on the right ---- */

/* A four-point glint. */
static void vt_glint(int x, int y, int r, u32 colour) {
    vt_fill(x - r, y, 2 * r + 1, 1, colour);
    vt_fill(x, y - r, 1, 2 * r + 1, colour);
    vt_fill(x - 1, y - 1, 3, 3, colour);
}

/* The violetear: a hummingbird hovering, our own drawing. K is its bill and
 * eye, v violet, c the wing, m the ear it is named for, w its belly. */
static const char *const vt_bird[18] = {
    "............cc..........",
    "...........ccc..........",
    "..........cccc..........",
    ".........ccccc..........",
    "........cccccc..........",
    ".......cccccc...........",
    "......ccccccc.vvv.......",
    "......cccccc.vvvvv......",
    ".......cccc.vvvKvvKKKKKK",
    "........cccvmmmvvv......",
    ".........vvvmmmvv.......",
    "........vvvvvvvww.......",
    ".......vvvvvvwwww.......",
    "......vvvvvwwww.........",
    ".....vvvvwww............",
    "....vvv.................",
    "...vvv..................",
    "..vv....................",
};

static void vt_draw_bird(int x, int y, int scale) {
    if (vt_off(y, 18 * scale)) return;
    for (int row = 0; row < 18; row++)
        for (int column = 0; column < 24; column++) {
            char c = vt_bird[row][column];
            if (c == '.') continue;
            u32 colour = c == 'K' ? VT_TEXT : c == 'c' ? VT_CYAN : c == 'm' ? VT_MAGENTA
                         : c == 'w' ? VT_TEXT : VT_VIOLET;
            if (vt_marking)
                vt_mark(y + row * scale, scale,
                        vt_key((u32)(x + column * scale), colour, (u32)(y + row * scale), 3U));
            else
                vt_paint(x + column * scale, y + row * scale, scale - 1, scale - 1, colour);
        }
}

/* A headline on a dot matrix, the largest that fits: up to two lines, broken at
 * a space. Returns the y under it. */
static int vt_headline(int x, int y, int w, const char *text, u32 colour) {
    char first[64];
    u32 length = (u32)string_length(text), split = 0U;
    for (int scale = 5; scale >= 4; scale--)
        if (vt_width(text, scale) <= w) {
            (void)vt_text(x, y + scale, text, scale, colour, w, -1);
            return y + 8 * scale + 6;
        }
    for (u32 i = 0U; i < length && i + 1U < sizeof(first); i++) {
        if (text[i] != ' ') continue;
        for (u32 n = 0U; n < i; n++) first[n] = text[n];
        first[i] = 0;
        if (vt_width(first, 3) > w) break;
        split = i;
    }
    if (split && vt_width(text, 3) > w) {
        for (u32 n = 0U; n < split; n++) first[n] = text[n];
        first[split] = 0;
        (void)vt_text(x, y + 3, first, 3, colour, w, -1);
        (void)vt_text(x, y + 33, text + split + 1U, 3, colour, w, -1);
        return y + 62;
    }
    (void)vt_text(x, y + 3, text, 3, colour, w, -1);
    return y + 32;
}

/* The rows the selected page would open, as many as there is room for. */
static void vt_inside(u32 node, int x, int y, int w, int bottom) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = menu_page_rows(node, row, &muted);
    for (u32 i = 0U; i < count; i++) {
        if (y + 22 > bottom) return;
        if (y + 44 > bottom && i + 1U < count) {
            (void)vt_text(x + 18, y, "..", 2, VT_DIM, 40, 0);
            return;
        }
        vt_fill(x, y + 6, 6, 2, muted >> i & 1U ? VT_DIM : VT_CYAN);
        (void)vt_text(x + 18, y, menu_node[row[i]].label, 2,
                      muted >> i & 1U ? VT_DIM : VT_SOFT, w - 18, 0);
        y += 22;
    }
}

static void vt_detail(struct vt_rect at) {
    u32 count = current_count();
    u32 item = view == VIEW_ADD ? add_item : count ? item_on_row(selection) : ITEM_NONE;
    int x = at.x + 16, y = at.y + 16, w = at.w - 32, bottom = at.y + at.h - 8;
    char label[64];
    const char *value;
    int changes;
    const char *name = vt_row_words(item, label, sizeof(label), &value, &changes);
    /* A game's picture, as big as it is, with its name under it. */
    if (view_takes_pictures() && picture_width && picture_item == selected_game() &&
        view != VIEW_ADD && (int)picture_width <= at.w - 8 && (int)picture_height <= at.h - 40) {
        vt_pic.at = (struct vt_rect){(at.x + (at.w - (int)picture_width) / 2) & ~1, at.y + 10,
                                     (int)picture_width, (int)picture_height};
        vt_pic.item = picture_item;
        if (vt_marking)
            vt_mark(vt_pic.at.y, vt_pic.at.h,
                    vt_key(picture_item, picture_width, (u32)vt_pic.at.x, 0x200U));
        if (name) vt_text_middle(x, w, at.y + at.h - 24, name, VT_TEXT, 0);
        struct look_lines told;
        if ((int)picture_height <= at.h - 78 && look_lines(&told, 0)) {
            vt_text_middle(x, w, at.y + at.h - 62, told.who, VT_SOFT, 0);
            vt_text_middle(x, w, at.y + at.h - 44, told.what, VT_DIM, 0);
        }
        return;
    }
    if (!name) {
        vt_draw_bird(at.x + (at.w - 96) / 2, at.y + (at.h - 72) / 2, 4);
        return;
    }
    vt_glint(at.x + at.w - 20, at.y + 20, 8, VT_MAGENTA);
    vt_glint(at.x + at.w - 38, at.y + 36, 4, VT_CYAN);
    y = vt_headline(x, y, w - 36, name, VT_TEXT) + 8;
    vt_fill(x, y, 48, 2, VT_VIOLET);
    vt_fill(x + 52, y, 8, 2, VT_MAGENTA);
    y += 14;
    if (value) {
        int scale = vt_width(value, 4) <= w ? 4 : 2;
        (void)vt_text(x, y + 4, value, scale, VT_CYAN, w, -1);
        if (changes) {
            (void)vt_text(x, y + 48, "<", 2, VT_SOFT, 20, 0);
            (void)vt_text(x + 30, y + 48, ">", 2, VT_SOFT, 20, 0);
        }
        return;
    }
    int bird = 0;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_PAGE) {
            vt_inside(item & ITEM_INDEX, x, y, w, bottom);
            bird = view == VIEW_MENU && !menu_page;
        } else if (node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
                   list_known(node->target)) {
            char number[12];
            number[append_number(number, 0U, list_count(node->target))] = 0;
            (void)vt_text(x, y + 6, number, 6, VT_CYAN, w, -1);
            bird = 1;
        } else {
            bird = 1;
        }
    } else if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        char number[12];
        number[append_number(number, 0U, catalog_system_entry_count(item & ITEM_INDEX))] = 0;
        (void)vt_text(x, y + 6, number, 6, VT_CYAN, w, -1);
        bird = 1;
    } else if (item < ITEM_MEDIA || view == VIEW_MEDIA_ENTRIES) {
        /* A game or a file without a picture: where it belongs. */
        (void)vt_text(x, y, current_sidebar_label(), 2, VT_SOFT, w, 0);
        struct look_lines told;
        if (view != VIEW_ADD && look_lines(&told, 0)) {
            (void)vt_text(x, y + 26, told.who, 2, VT_TEXT, w, 0);
            (void)vt_text(x, y + 46, told.what, 2, VT_SOFT, w, 0);
        }
        bird = 1;
    } else {
        bird = 1;
    }
    if (bird && at.h >= 240 && at.w >= 250 && bottom - 80 > y)
        vt_draw_bird(at.x + at.w - 112, at.y + at.h - 84, 4);
}

/* ---- the two small tiles ---- */

static void vt_clock_tile(struct vt_rect at) {
    struct timespec now = {0, 0};
    char time[16], date[16];
    u32 length, year;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    struct vt_date day = vt_date_of((long)now.sec + vt_offset((long)now.sec), &year);
    if (vt_clock.twelve) day.hour = day.hour % 12U ? day.hour % 12U : 12U;
    length = append_number(time, 0U, day.hour);
    time[length++] = ':';
    if (day.minute < 10U) time[length++] = '0';
    length = append_number(time, length, day.minute);
    time[length] = 0;
    length = append_number(date, 0U, day.day);
    date[length++] = '.';
    length = append_number(date, length, day.month);
    date[length++] = '.';
    length = append_number(date, length, year);
    date[length] = 0;
    if (at.h < 70) {
        if (bar_clock()) (void)vt_text(at.x + 14, at.y + (at.h - 21) / 2, time, 3, VT_TEXT, 110, -1);
        vt_text_right(at.x + at.w - 14, at.y + (at.h - 14) / 2, date, VT_SOFT, at.w - 140);
        return;
    }
    int scale = vt_width(time, 4) <= at.w - 24 ? 4 : 3;
    int top = at.y + (at.h - 7 * scale - 26) / 2;
    if (bar_clock())
        (void)vt_text(at.x + (at.w - vt_width(time, scale)) / 2, top, time, scale, VT_TEXT,
                      at.w - 8, -1);
    vt_text_middle(at.x + 4, at.w - 8, top + 7 * scale + 12, date, VT_SOFT, 0);
}

static void vt_mark_fill(int x, int y, int w, int h, u32 colour) { vt_fill(x, y, w, h, colour); }

static void vt_power_tile(struct vt_rect at) {
    char text[8];
    (void)draw_bar_marks(vt_mark_fill, at.x + at.w - 6, at.y + 4, VT_SOFT);
    if (battery_percent < 0 || battery_percent > 100 || !bar_battery()) return;
    u32 length = 0U;
    if (bar_battery_percent()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
    }
    text[length] = 0;
    u32 colour = charging_state == 1 ? VT_CYAN : battery_percent <= 15 ? VT_MAGENTA : VT_VIOLET;
    int full = (battery_percent + 5) / 10, step = (at.w - 26) / 10, top, bar_x = at.x + 14;
    if (at.h < 70) {
        (void)vt_text(at.x + 14, at.y + (at.h - 21) / 2, text, 3, VT_TEXT, 90, -1);
        step = (at.w - 130) / 10;
        bar_x = at.x + 116;
        top = at.y + (at.h - 16) / 2;
    } else {
        int scale = vt_width(text, 4) <= at.w - 24 ? 4 : 3;
        int text_top = at.y + (at.h - 7 * scale - 28) / 2;
        (void)vt_text(at.x + (at.w - vt_width(text, scale)) / 2, text_top, text, scale, VT_TEXT,
                      at.w - 8, -1);
        top = text_top + 7 * scale + 12;
    }
    for (int i = 0; i < 10 && bar_battery_icon(); i++)
        vt_fill(bar_x + i * step, top, step - 3, 16, i < full ? colour : VT_DIM);
}

/* ---- search and a game's choices: one tile over the whole screen ---- */

/* What was typed, four finds and the keys. */
static void vt_search(struct vt_rect at) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    int y = at.y + 8;
    vt_frame_rect(at.x + 20, y + 4, at.w - 40, 28, 1, VT_VIOLET);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)vt_text(at.x + 30, y + 11, text, 2, VT_TEXT, 500, 0);
    if (search_length && search_count) {
        length = append_number(text, 0U, search_count);
        text[length] = 0;
        vt_text_right(at.x + at.w - 30, y + 11, text, VT_SOFT, 100);
    } else {
        (void)vt_text(at.x + 30, y + 46,
                      menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT], 2, VT_SOFT,
                      600, 0);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        vt_row(first + i, y + 36 + (int)i * 34, at.x + 8, at.w - 16, 34);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = at.x + 52 + (int)search_key_column(key) * 60;
        int top = y + 176 + (int)search_key_row(key) * 35;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        int w = wide ? 116 : 56;
        if (vt_off(top - 2, 35)) continue;
        if (lit) vt_fill(x, top, w, 31, VT_VIOLET);
        else vt_frame_rect(x, top, w, 31, 1, VT_EDGE);
        vt_text_middle(x, w, top + 9,
                       !wide ? letter : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                       lit ? VT_BG : VT_TEXT, 0);
    }
    (void)vt_status(at.x + 12, at.y + at.h - 20, at.w - 24, VT_SOFT);
}

/* A game's or a system's emulator and power. */
static void vt_choices(struct vt_rect at) {
    const char *name = item_name(choices.item);
    if (name) vt_text_middle(at.x + 20, at.w - 40, at.y + 30, name, VT_CYAN, 0);
    for (u32 row = 0U; row < current_count(); row++) {
        int top = at.y + 90 + (int)row * 74, lit = row == selection;
        int fixed = !row && !choices.emulators, x = at.x + 250, w = 380;
        u32 ink = lit ? VT_BG : fixed ? VT_DIM : VT_TEXT;
        (void)vt_text(at.x + 50, top + 10, menu_word[row ? WORD_POWER : WORD_EMULATOR], 2,
                      VT_SOFT, 190, 0);
        if (lit) vt_fill(x, top, w, 34, VT_VIOLET);
        else vt_frame_rect(x, top, w, 34, 1, VT_EDGE);
        vt_text_middle(x + 30, w - 60, top + 10, row ? choices_power_text() : choices_core_text(),
                       ink, 0);
        if (!fixed) {
            (void)vt_text(x + 12, top + 10, "<", 2, ink, 20, 0);
            (void)vt_text(x + w - 20, top + 10, ">", 2, ink, 20, 0);
        }
    }
    (void)vt_status(at.x + 12, at.y + at.h - 20, at.w - 24, VT_SOFT);
}

/* "Replace what is queued?", over whatever is on the screen. */
static void vt_alert(void) {
    vt_fill(142, 168, 436, 144, VT_BG);
    vt_frame_rect(142, 168, 436, 144, 2, VT_MAGENTA);
    vt_frame_rect(148, 174, 424, 132, 1, VT_EDGE);
    (void)vt_text(168, 190, menu_word[WORD_REPLACE], 3, VT_TEXT, 390, -1);
    (void)vt_text(168, 228, pending_launch_name(&pending_launch), 2, VT_SOFT, 390, 0);
    vt_frame_rect(168, 262, 150, 32, 1, VT_EDGE);
    vt_text_middle(168, 150, 271, menu_word[WORD_KEEP], VT_TEXT, 0);
    vt_fill(402, 262, 150, 32, VT_VIOLET);
    vt_text_middle(402, 150, 271, menu_word[WORD_REPLACE], VT_BG, 0);
}

/* ---- the screen ---- */

static int vt_bare; /* before the buttons work: nothing to press is shown */

/* The whole screen, clipped to the band, or only noted while marking. */
static void vt_scene(void) {
    if (!vt_marking)
        for (int i = 0; i < VT_W * VT_BAND; i++) vt_band[i] = VT_BG;
    vt_pic.at.w = 0;
    u32 layout = vt_bare ? 0U : vt_layout_of(vt_depth());
    const struct vt_rect *at = vt_layout[layout];
    for (u32 i = 0U; i < VT_TILES; i++) vt_tile(at[i]);
    if (vt_bare) return;
    vt_path();
    if (view == VIEW_SEARCH) vt_search(at[VT_LIST]);
    else if (view == VIEW_CHOICES) vt_choices(at[VT_LIST]);
    else {
        vt_list(at[VT_LIST]);
        vt_detail(at[VT_MAIN]);
        vt_clock_tile(at[VT_CLOCK]);
        vt_power_tile(at[VT_POWER]);
    }
    vt_bottom_bar();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        vt_alert();
        vt_pic.at.w = 0;
    }
}

/* A band to the screen, around the picture. */
static void vt_copy(int top) {
    for (int y = 0; y < VT_BAND; y++) {
        const u64 *from = (const u64 *)(const void *)(vt_band + y * VT_W);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)(top + y) * RG34XX_FB_STRIDE);
        int skip = VT_W / 2, past = VT_W / 2;
        if (vt_pic.at.w && top + y >= vt_pic.at.y && top + y < vt_pic.at.y + vt_pic.at.h) {
            skip = vt_pic.at.x / 2;
            past = (vt_pic.at.x + vt_pic.at.w) / 2;
        }
        for (int x = 0; x < skip; x++) to[x] = from[x];
        for (int x = past; x < VT_W / 2; x++) to[x] = from[x];
    }
    BIRD_PROFILE_RECTANGLE(0, top, VT_W, VT_BAND);
}

/* Composes what changed and writes it. */
static void vt_draw(void) {
    for (u32 i = 0U; i < VT_BANDS; i++) vt_next[i] = 2166136261U;
    vt_marking = 1;
    vt_top = 0;
    vt_scene();
    vt_marking = 0;
    for (u32 i = 0U; i < VT_BANDS; i++) {
        if (vt_known && vt_next[i] == vt_hash[i]) continue;
        vt_hash[i] = vt_next[i];
        vt_top = (int)i * VT_BAND;
        vt_scene();
        vt_copy(vt_top);
    }
    if (vt_pic.at.w &&
        (!vt_known || vt_pic.item != vt_pic_seen.item || vt_pic.at.x != vt_pic_seen.at.x ||
         vt_pic.at.w != vt_pic_seen.at.w || vt_pic.at.h != vt_pic_seen.at.h || !vt_pic_seen.at.w))
        art_draw((u32 *)(fb + (u64)(u32)vt_pic.at.y * RG34XX_FB_STRIDE) + vt_pic.at.x,
                 RG34XX_FB_WIDTH, picture_blocks, picture_width, picture_height);
    vt_pic_seen = vt_pic;
    vt_known = 1;
    framebuffer_barrier();
}

/* ---- the tiles dividing anew ---- */

/* A one-pixel line, exclusive-ored so that a second pass puts the screen back
 * exactly. */
static void vt_flip(struct vt_rect at, u32 value) {
    if (at.x < 0) at.w += at.x, at.x = 0;
    if (at.x + at.w > VT_W) at.w = VT_W - at.x;
    for (int y = at.y < 0 ? 0 : at.y; y < at.y + at.h && y < VT_H; y++) {
        volatile u32 *line = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        for (int x = at.x; x < at.x + at.w; x++) line[x] ^= value;
    }
}

static void vt_move_erase(void) {
    while (vt_move.count) {
        vt_move.count--;
        vt_flip(vt_move.drawn[vt_move.count], vt_move.colour[vt_move.count]);
    }
}

static void vt_move_line(int x, int y, int w, int h, u32 value) {
    if (w <= 0 || h <= 0 || x >= VT_W) return;
    vt_move.drawn[vt_move.count] = (struct vt_rect){x, y, w, h};
    vt_move.colour[vt_move.count++] = value;
    vt_flip(vt_move.drawn[vt_move.count - 1U], value);
}

/* The edges that travel, where they are at this step and in magenta where they
 * just were. An edge that stays on its line is left alone. */
static void vt_move_show(void) {
    for (u32 back = 0U; back < 2U && back < vt_move.step; back++) {
        int k = (int)(vt_move.step - back), n = (int)VT_STEPS + 1;
        u32 value = (back ? VT_MAGENTA : VT_CYAN) ^ VT_BG;
        for (u32 i = 0U; i < VT_TILES; i++) {
            struct vt_rect a = vt_layout[vt_move.from][i], b = vt_layout[vt_move.to][i];
            struct vt_rect at = {a.x + (b.x - a.x) * k / n, a.y + (b.y - a.y) * k / n,
                                 a.w + (b.w - a.w) * k / n, a.h + (b.h - a.h) * k / n};
            int top = a.y != b.y, low = a.y + a.h != b.y + b.h;
            int left = a.x != b.x, right = a.x + a.w != b.x + b.w;
            if (at.w < 3 || at.h < 3) continue;
            if (top) vt_move_line(at.x, at.y, at.w, 2, value);
            if (low) vt_move_line(at.x, at.y + at.h - 2, at.w, 2, value);
            if (left) vt_move_line(at.x, at.y + 2, 2, at.h - 4, value);
            if (right) vt_move_line(at.x + at.w - 2, at.y + 2, 2, at.h - 4, value);
        }
    }
    framebuffer_barrier();
}

/* The page again, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u32 depth, layout;
    if (!look_screen()) return 0;
    if (!vt_clock.known) vt_read_clock();
    depth = vt_depth();
    layout = vt_layout_of(depth);
    /* Any change shows the page as it is: edges that move are taken off. */
    vt_move_erase();
    vt_move.step = 0U;
    vt_bare = 0;
    vt_draw();
    if (VT_STEP_MS && vt_depth_seen != ~0U &&
        (depth != vt_depth_seen || layout != vt_layout_seen) && layout != vt_layout_seen &&
        look_may_animate()) {
        vt_move.from = vt_layout_seen;
        vt_move.to = layout;
        vt_move.step = 1U;
        vt_move.next_ms = boot_ms() + VT_STEP_MS;
        vt_move_show();
    }
    vt_depth_seen = depth;
    vt_layout_seen = layout;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work. Before that, the
 * tiles with nothing in them. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    vt_bare = 1;
    vt_draw();
    vt_bare = 0;
    pending_render_invalid = 0U;
    return 1;
}

/* Every button does what it does in the plain menu. */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!vt_move.step || saver) return timeout_ms; /* a game's page waits for a press */
    wait = vt_move.next_ms > now ? vt_move.next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now); /* only later pages move: nothing to redraw */
    if (!vt_move.step || saver || now < vt_move.next_ms) return;
    vt_move_erase();
    vt_move.next_ms += VT_STEP_MS;
    if (++vt_move.step > VT_STEPS) {
        vt_move.step = 0U;
        framebuffer_barrier();
        return;
    }
    vt_move_show();
}

/* For counting a whole screen's cost (tools/look/film.c). */
static void vt_redraw(void) {
    vt_known = 0;
    vt_draw();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void vt_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        vt_fill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* Violet tiles, each line one of them; the chosen tile takes the bright edge. */
static struct quick_rect vt_quickpane(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 0;

    vt_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, VT_EDGE);
    vt_slab(x0, top, x1, bottom, r, VT_BG);

    (void)vt_text(x0 + 26, (top + 30) - 14, v->title, 4, VT_VIOLET, 220, 0);
    if (v->battery[0])
        (void)vt_text(x1 - 26 - vt_width(v->battery, 2), (top + 30) - 7, v->battery, 2, VT_SOFT, 90, 0);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? VT_BG : VT_TEXT;
        vt_fill(x0 + 18, mid - 21, x1 - x0 - 36, 42, lit ? VT_VIOLET : VT_TILE);
        vt_fill(x0 + 18, mid - 21, 6, 42, lit ? VT_MAGENTA : VT_EDGE);
        if (row == v->light) {
            (void)vt_text(end - 10, (mid) - 11, ">", 3, tone, 20, 0), end -= 22;
            end -= vt_width(v->value, 3);
            (void)vt_text(end, (mid) - 11, v->value, 3, tone, 90, 0);
            (void)vt_text(end - 20, (mid) - 11, "<", 3, tone, 20, 0), end -= 34;
        }
        (void)vt_text(x0 + 44, (mid) - 11, v->label[row], 3, tone, end - x0 - 44, 0);
    }
    int x = x0 + 30, y = bottom - 24;
    x = vt_text(x, (y) - 7, "A ", 2, VT_CYAN, 40, 0) + 8;
    x = vt_text(x, (y) - 7, v->open, 2, VT_SOFT, 130, 0) + 24;
    x = vt_text(x, (y) - 7, "B ", 2, VT_CYAN, 40, 0) + 8;
    (void)vt_text(x, (y) - 7, v->back, 2, VT_SOFT, 130, 0);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    return at;
}

/* The look draws a band of rows at a time: the panel is drawn once a band. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, top = (480 - h) / 2;
    struct quick_rect at = {157, top - 3, 563, top + h + 3};
    u32 *page = (u32 *)(void *)fb;
    int was = vt_top;
    vt_marking = 0;
    for (int y0 = at.y0; y0 < at.y1; y0 += VT_BAND) {
        int rows = at.y1 - y0 < VT_BAND ? at.y1 - y0 : VT_BAND;
        vt_top = y0;
        for (int i = 0; i < rows * 720; i++) vt_band[i] = page[y0 * 720 + i];
        (void)vt_quickpane(v);
        for (int row = 0; row < rows; row++)
            for (int x = at.x0; x < at.x1; x++) page[(y0 + row) * 720 + x] = vt_band[row * 720 + x];
    }
    vt_top = was;
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    for (vt_top = 192; vt_top < 272; vt_top += VT_BAND) {
        for (int y = 0; y < VT_BAND; y++)
            for (int x = 0; x < 720; x++)
                vt_band[y * 720 + x] = ((volatile u32 *)(fb + (u64)(u32)(vt_top + y) * RG34XX_FB_STRIDE))[x];
        vt_text_middle(0, 720, 225, goodbye_word, VT_VIOLET, 1);
        for (int y = 0; y < VT_BAND; y++)
            for (int x = 0; x < 720; x++)
                ((volatile u32 *)(fb + (u64)(u32)(vt_top + y) * RG34XX_FB_STRIDE))[x] = vt_band[y * 720 + x];
    }
}
#endif
