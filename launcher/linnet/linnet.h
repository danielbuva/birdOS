/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Linnet: the menu as a journal of pressed flowers (apps/linnet/README.md).
 * Each root is a page with a tab at the top: its rows written on the left, its
 * plant pressed and labelled on the right. Left and Right turn the page. A game
 * without a picture gets a card with a small sprig of its own.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what left,
 * right and B mean (launcher/bird-look.h). Every frame is composed out of sight
 * and copied. At rest nothing wakes up, and nothing is read from the card but
 * what the menu reads anyway. */

#include "assets.generated.h"

#define LW 720
#define LH 480
#define LN_ROWS 9U              /* the launcher's own page: L1 and R1 agree */
#define LN_ROW_Y 114
#define LN_ROW_STEP 35
#define LN_PAGE_X 24            /* left of this: the binding, which never turns */
#define LN_PAGE_Y 38            /* above this: the tabs, which answer at once */
#define LN_PANEL_X 414
#define LN_PANEL_Y 48
#ifndef LN_TURN_MS
#define LN_TURN_MS 300U         /* 0: pages change at once */
#endif
#define LN_FRAME_MS 16U
#define LN_FBIO_WAIT_VSYNC 0x40044620UL

#define LN_PAPER 0xf6f1e6U
#define LN_INK 0x3b2f2aU
#define LN_FADED 0x857567U

static u32 ln_back[LW * LH] __attribute__((aligned(4096)));
static u32 ln_old[LW * LH] __attribute__((aligned(4096)));   /* the page before a turn */
static u32 ln_blank[LW * LH] __attribute__((aligned(4096))); /* paper, wash and binding */
static u32 ln_blank_wash = ~0U;
static u64 ln_turn_started, ln_next_ms;
static int ln_turning, ln_turn_back, ln_shown;
static u32 ln_shown_root = ITEM_NONE;
static u16 ln_memory[MENU_NODES_ALL];  /* the row last lit under a root */

/* Further down in the launcher. */
static void move_selection(int direction, u32 steps);
static __attribute__((noinline, minsize)) u32 letter_on_row(u32 row);
static __attribute__((noinline, minsize)) u32 letter_steps(int direction);

/* ---- which plant each root is ---- */

struct ln_root { const char *key; u32 ink, wash; u8 plant; };

/* The order of flowers.PLANTS. The last is for any other tile. */
static const struct ln_root ln_roots[] = {
    {"menu-play", 0xa83c68U, 0xe8a6bcU, 0},      {"menu-listen", 0x51549aU, 0xaab0e0U, 1},
    {"menu-read", 0x6c3c80U, 0xc4a6d6U, 2},      {"menu-watch", 0xa83a1fU, 0xf0ad92U, 3},
    {"menu-create", 0x8a660cU, 0xeccf7aU, 4},    {"menu-tools", 0x5e6c30U, 0xc3cc9cU, 5},
    {"menu-recent", 0x34599eU, 0xa9c4ecU, 6},    {"menu-manage", 0x66509aU, 0xc2b2e0U, 7},
    {"menu-quit", 0x8f6410U, 0xf2d98cU, 8},      {"menu-favorites", 0x3a66a8U, 0xaecbeaU, 9},
    {"", 0x4a682aU, 0xbcd0a0U, 10},
};
#define LN_ROOTS (sizeof(ln_roots) / sizeof(ln_roots[0]))

static u32 ln_root_of(u32 node) {
    const char *key = node < MENU_NODE_COUNT ? menu_node[node].key : 0;
    u32 i = 0U;
    for (; i + 1U < LN_ROOTS; i++)
        if (key && string_starts_with(key, ln_roots[i].key)) break;
    return i;
}

/* ---- pixels ---- */

static inline u32 ln_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void ln_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    for (int row = y < 0 ? 0 : y; row < y + h && row < LH; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < LW; column++)
            ln_back[row * LW + column] = ln_mix(ln_back[row * LW + column], tone, share);
}

/* The paper's tooth: lighter or darker by the grain at this place. */
static inline u32 ln_lift(u32 tone, int lift) {
    int r = (int)(tone >> 16 & 255U) + lift, g = (int)(tone >> 8 & 255U) + lift;
    int b = (int)(tone & 255U) + lift;
    r = r < 0 ? 0 : r > 255 ? 255 : r;
    g = g < 0 ? 0 : g > 255 ? 255 : g;
    b = b < 0 ? 0 : b > 255 ? 255 : b;
    return (u32)r << 16 | (u32)g << 8 | (u32)b;
}
static inline u32 ln_toothed(u32 tone, int x, int y, int strength) {
    int lift = ((int)ln_grain[(y & 127) * 128 + (x & 127)] - 128) * strength / 16;
    return ln_lift(tone, lift);
}

/* A strip of tape or a scrap of paper with torn ends. */
static void ln_tape(int x, int y, int w, int h, u32 tone, u32 share) {
    for (int row = 0; row < h; row++) {
        u32 torn = (u32)(row + y) * 2654435761U;
        int from = x + (int)(torn >> 29), to = x + w - (int)(torn >> 26 & 7U);
        if (y + row < 0 || y + row >= LH) continue;
        for (int column = from < 0 ? 0 : from; column < to && column < LW; column++) {
            u32 stripe = ((u32)(column + row) / 7U) % 3U ? share : share + 18U;
            u32 *at = &ln_back[(y + row) * LW + column];
            *at = ln_mix(*at, tone, stripe);
        }
    }
}

/* A little five-petalled flower: the mark of a favourite. */
static void ln_blossom(int cx, int cy, u32 tone) {
    static const signed char at[5][2] = {{0, -5}, {5, -1}, {3, 4}, {-3, 4}, {-5, -1}};
    for (u32 p = 0U; p < 5U; p++)
        for (int y = -3; y <= 3; y++)
            for (int x = -3; x <= 3; x++)
                if (x * x + y * y <= 10)
                    ln_fill(cx + at[p][0] + x, cy + at[p][1] + y, 1, 1, tone, x * x + y * y <= 6 ? 235U : 100U);
    ln_fill(cx - 1, cy - 1, 3, 3, 0xf0b81cU, 256U);
}

static inline u32 ln_digit(char c) {
    u32 v = (u32)(u8)c - 35U;
    return v - (u32)(c > '?') - (u32)(c > '\\');
}

/* A pressed thing with its top left at x, y. */
static void ln_picture(const struct ln_picture *p, int x, int y, int mirrored) {
    const char *at = p->data;
    u32 place = 0U;
    while (*at) {
        u32 count = ln_digit(at[2]);
        place += ln_digit(at[0]) * 90U + ln_digit(at[1]);
        at += 3;
        if (!count) continue;
        /* One division per encoded run; split only where it crosses a
         * source row. Clip the contiguous visible portion before blending. */
        int column = (int)(place % p->width), row = (int)(place / p->width);
        place += count;
        while (count) {
            int take = p->width - column;
            if ((u32)take > count) take = (int)count;
            int px = x + (mirrored ? (int)p->width - 1 - column : column);
            int py = y + row, step = mirrored ? -1 : 1;
            int first = mirrored ? px - (LW - 1) : -px;
            int end = mirrored ? px + 1 : LW - px;
            if (first < 0) first = 0;
            if (end > take) end = take;
            if (py >= 0 && py < LH && first < end) {
                u32 *out = ln_back + py * LW;
                int where = px + first * step;
                const char *data = at + 2 * first;
                for (int i = first; i < end; i++, data += 2, where += step) {
                    u32 cover = ln_digit(data[1]);
                    u32 tone = p->colours[ln_digit(data[0])];
                    out[where] = cover == 15U ? tone : ln_mix(out[where], tone, cover * 256U / 15U);
                }
            }
            at += 2 * take;
            count -= (u32)take;
            column = 0;
            row++;
        }
    }
}

/* The empty page of a root: paper, a pool of watercolour, the sewn binding.
 * Made when the root changes; a press within a page copies it. */
static void ln_make_blank(u32 root) {
    const struct ln_root *r = &ln_roots[root];
    const u8 *wash = root & 1U ? ln_wash1 : ln_wash0;
    /* The 128-period grain has only 256 values. Work out the unwashed
     * paper and signed tooth once, and the wash colours before applying it. */
    u32 paper[256], washed[32][64], binding[14];
    signed char lift[256];
    for (int i = 0; i < 256; i++) {
        lift[i] = (signed char)((i - 128) * 9 / 16);
        paper[i] = ln_lift(LN_PAPER, lift[i]);
    }
    /* generate-assets.py quantizes wash to multiples of eight and grain
     * to multiples of four. Cover the entire quantized byte domains. */
    for (u32 i = 0; i < 32U; i++) {
        u32 tone = ln_mix(LN_PAPER, r->wash, i * 8U * 190U >> 8);
        for (u32 j = 0; j < 64U; j++) washed[i][j] = ln_lift(tone, lift[j * 4U]);
    }
    for (int i = 0; i < 14; i++)
        binding[i] = ln_mix(LN_PAPER, 0x6a5848U, (u32)(14 - i) * 7U);
    for (int y = 0; y < LH; y++) {
        u32 *out = ln_blank + y * LW;
        const u8 *grain = ln_grain + (y & 127) * 128;
        for (int x = 0; x < LN_PAGE_X; x++) {
            u32 weave = (u32)(((x ^ (y * 3)) & 3) * 9 + ((y & 3) == 0 ? 14 : 0));
            u32 tone = ln_mix(0x9a8a72U, 0x4a3c2eU, weave + (x > LN_PAGE_X - 4 ? 60U : 0U));
            out[x] = ln_toothed(tone, x, y, 20);
        }
        for (int x = LN_PAGE_X; x < LN_PAGE_X + 14; x++)
            out[x] = ln_lift(binding[x - LN_PAGE_X], lift[grain[x & 127]]);
        for (int x = LN_PAGE_X + 14; x < (y < 12 ? LW : 360); x++)
            out[x] = paper[grain[x & 127]];
        if (y >= 12) {
            const u8 *row = wash + ((y - 12) >> 1) * 180;
            for (int x = 360; x < LW; x += 2) {
                int sx = (x - 360) >> 1;
                if (root & 2U) sx = 179 - sx;
                const u32 *colours = washed[row[sx] >> 3];
                out[x] = colours[grain[x & 127] >> 2];
                out[x + 1] = colours[grain[(x + 1) & 127] >> 2];
            }
        }
    }
    /* The stitches. */
    for (int y = 30; y < LH - 20; y += 58)
        for (int i = 0; i < 26; i++) {
            int x = 9 + i * 20 / 26;
            u32 *at = &ln_blank[(y + i / 5) * LW + x];
            for (int k = 0; k < 3; k++) at[k * LW] = k == 2 ? ln_mix(at[k * LW], 0x2a2018U, 150U) : 0xefe4cbU;
        }
    ln_blank_wash = root;
}

struct ln_font {
    const struct ln_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};

static const struct ln_font ln_head = {ln_head_glyphs, ln_head_bits, 12, 3};
static const struct ln_font ln_hand = {ln_hand_glyphs, ln_hand_bits, 7, 2};
static const struct ln_font ln_tab_font = {ln_tab_glyphs, ln_tab_bits, 6, 2};
static const struct ln_font ln_title = {ln_title_glyphs, ln_title_bits, 7, 2};
static const struct ln_font ln_body = {ln_body_glyphs, ln_body_bits, 7, 2};
static const struct ln_font ln_note = {ln_note_glyphs, ln_note_bits, 5, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int ln_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static u32 ln_utf8(const char **text) {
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

static const struct ln_glyph *ln_next(const struct ln_font *font, const char **text) {
    u32 code = ln_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int ln_width(const struct ln_font *font, const char *text) {
    int width = 0;
    if (ln_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += ln_next(font, &text)->advance;
    return width;
}

/* Ink from x, the middle of the small letters at y. Cuts with three dots what
 * would pass limit. Returns where it ended. */
static int ln_text(const struct ln_font *font, int x, int y, const char *text,
                   u32 tone, int limit) {
    int base = y + font->middle - 1, pen = x, end = x + limit, cut;
    if (ln_coded(text)) {
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone,
                          (u32)(limit / (6 * font->old_scale)));
        return x + ln_width(font, text);
    }
    text = look_said(text);
    cut = ln_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct ln_glyph *g = ln_next(font, &text);
        const u8 *bits = font->bits + g->at;
        if (pen + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int at = base + g->top + row;
            if (at < 0 || at >= LH) continue;
            for (int column = 0; column < g->width; column++) {
                int px = pen + g->left + column;
                u32 a = bits[row * g->width + column];
                if (!a || px < 0 || px >= LW) continue;
                ln_back[at * LW + px] = ln_mix(ln_back[at * LW + px], tone, a + (a >> 7));
            }
        }
        pen += g->advance;
    }
    if (cut) pen = ln_text(font, pen, y, "...", tone, end + 40 - pen);
    return pen;
}

static void ln_centre(const struct ln_font *font, int cx, int y, const char *text,
                      u32 tone, int limit) {
    int width = ln_width(font, text);
    if (width > limit) width = limit;
    (void)ln_text(font, cx - width / 2, y, text, tone, limit);
}

/* The menu's words are capitals; a journal writes them as titles or sentences. */
static const char *ln_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (ln_coded(label)) return label;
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

/* Game and song names are kept in capitals. */
static const char *ln_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (ln_coded(name)) return name;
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

static const char *ln_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return ln_name(name, out, size);
    return name;
}

static const char *ln_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return ln_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return ln_system(name, out, size);
    return ln_name(name, out, size);
}

/* ---- where the journal is open ---- */

/* The page (a root), and how many folders down. */
static void ln_where(u32 *root, u32 *level) {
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

/* A page lies open: Home only stands for a root that has nothing to list. */
static void ln_settle(void) {
    u32 root;
    const struct menu_node *node;
    if (view != VIEW_MENU || menu_page || selection >= menu_row_count ||
        (menu_row_muted >> selection & 1U))
        return;
    root = menu_row[selection];
    node = &menu_node[root];
    if (node->kind == MENU_KIND_PAGE) {
        if (menu_node_leads_somewhere(root)) (void)go_to_menu_page(root, 0U);
    } else if (node->kind == MENU_KIND_LIST &&
               (!list_known(node->target) || list_count(node->target))) {
        open_place(ITEM_NODE | root);
    }
    if (view != VIEW_MENU || menu_page)
        selection = ln_memory[root] < current_count() ? ln_memory[root] : 0U;
}

static void ln_turn_to(int direction) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, root, level, at = 0U;
    ln_where(&root, &level);
    count = menu_page_rows(MENU_NODE_HOME, row, &muted);
    while (at < count && row[at] != root) at++;
    if (direction < 0 ? !at : at + 1U >= count) return;
    at += (u32)direction;
    ln_memory[root] = (u16)(view == VIEW_MENU && !menu_page ? 0U : selection);
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[at]);
    chime('1'); /* the page */
}

/* A list by name, where Left and Right go from letter to letter. */
static int ln_lettered(void) {
    return view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES;
}

/* ---- the buttons ---- */

static int look_press(u32 code, int *redraw) {
    u32 root, level;
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    ln_where(&root, &level);
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        int direction = code == BTN_DPAD_LEFT ? -1 : 1;
        if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
        if (!level) {
            ln_turn_to(direction);
            *redraw = 1;
        } else if (ln_lettered()) {
            u32 steps = letter_steps(direction);
            if (steps) move_selection(direction, steps);
        } else if (direction < 0) {
            return 2;
        }
        return 1;
    }
    if (code == BTN_SOUTH && !level && pending_replacement != PENDING_REPLACEMENT_CONFIRM &&
        !(view == VIEW_RECENT && (recent_origin.view != VIEW_MENU || recent_origin.page)))
        return 1;
    return 0;
}

/* ---- the tabs ---- */

static void ln_tabs(u32 root) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = menu_page_rows(MENU_NODE_HOME, row, &muted);
    int width = count ? 672 / (int)count : 74;
    if (width > 74) width = 74;
    for (u32 i = 0U; i < count; i++) {
        const struct ln_root *r = &ln_roots[ln_root_of(row[i])];
        int open = row[i] == root, x = 36 + (int)i * width, top = open ? 4 : 11;
        int w = width - 3;
        u32 paper = open ? LN_PAPER : ln_mix(LN_PAPER, r->wash, 190U);
        char words[48];
        const char *name = ln_case(menu_node[row[i]].label, words, sizeof(words), 0);
        for (int y = top; y < LN_PAGE_Y; y++) {
            int cut = y - top < 8 ? (8 - (y - top)) * (8 - (y - top)) / 8 : 0;
            for (int column = x + cut; column < x + w - cut; column++) {
                u32 tone = paper;
                if (!open && y > LN_PAGE_Y - 6) tone = ln_mix(tone, 0x5a4a38U, (u32)(y - (LN_PAGE_Y - 6)) * 14U);
                ln_back[y * LW + column] = ln_toothed(tone, column, y, 9);
            }
        }
        if (open) ln_fill(x + 9, top + 3, w - 18, 3, r->ink, 200U);
        ln_centre(&ln_tab_font, x + w / 2, open ? 22 : 25, name,
                  open ? r->ink : muted >> i & 1U ? ln_mix(paper, LN_INK, 90U) : LN_INK, w - 4);
    }
    /* The page's top edge, under all but the open tab. */
    for (int column = LN_PAGE_X; column < LW; column++) {
        u32 i = (u32)(column - 36) / (u32)width;
        int under = column >= 36 && i < count && row[i] == root && (column - 36) % width < width - 3;
        if (!under) ln_fill(column, LN_PAGE_Y, 1, 1, 0x7a6650U, 70U);
    }
}

/* ---- the right of the page ---- */

static u32 ln_hash(const char *text) {
    u32 hash = 2166136261U;
    for (; *text; text++) hash = (hash ^ (u8)*text) * 16777619U;
    return hash;
}

static int ln_is_recent(u32 item) {
    for (u32 i = 0U; i < recent_count; i++)
        if (recent_items[i] == item) return 1;
    return 0;
}

/* A name by hand over at most two lines, centred. Returns the next line's place. */
static int ln_two_lines(int cx, int y, const char *name, int limit) {
    char first[96];
    u32 length = 0U, split = 0U;
    if (ln_width(&ln_hand, name) <= limit) {
        ln_centre(&ln_hand, cx, y, name, LN_INK, limit);
        return y + 30;
    }
    for (; name[length] && length + 1U < sizeof(first); length++) {
        first[length] = name[length];
        first[length + 1U] = 0;
        if (name[length] == ' ' && ln_width(&ln_hand, first) <= limit) split = length;
    }
    if (!split) {
        ln_centre(&ln_hand, cx, y, name, LN_INK, limit);
        return y + 30;
    }
    first[split] = 0;
    ln_centre(&ln_hand, cx, y, first, LN_INK, limit);
    ln_centre(&ln_hand, cx, y + 28, name + split + 1, LN_INK, limit);
    return y + 58;
}

/* A sheet of white paper lying on the page, with its shadow. */
static void ln_sheet(int x, int y, int w, int h) {
    ln_fill(x + 3, y + h, w, 3, 0x4a3a28U, 40U);
    ln_fill(x + w, y + 3, 3, h - 3, 0x4a3a28U, 40U);
    ln_fill(x + 1, y + h + 3, w, 2, 0x4a3a28U, 18U);
    u32 paper[256];
    for (int i = 0; i < 256; i++)
        paper[i] = ln_lift(0xfcf9f1U, (i - 128) * 7 / 16);
    for (int row = y; row < y + h && row < LH; row++) {
        const u8 *grain = ln_grain + ((row + 37) & 127) * 128;
        for (int column = x; column < x + w && column < LW; column++)
            ln_back[row * LW + column] = paper[grain[(column + 61) & 127]];
    }
}

/* A game, or a song or a film: its picture taped in, or else a card with a
 * sprig that is always the same for the same name. */
static void ln_record(const struct ln_root *r, u32 item) {
    char title[96], words[64];
    u32 hash = ln_hash(item_name(item) ? item_name(item) : "");
    int y, picture = picture_width && picture_item == item && view_takes_pictures() &&
                     item < ITEM_MEDIA;
    if (picture) {
        int w = (int)picture_width, h = (int)picture_height > 280 ? 280 : (int)picture_height;
        int x = 562 - w / 2, top = h < 250 ? 66 + (250 - h) / 2 : 56;
        ln_sheet(x - 9, top - 9, w + 18, h + 18);
        art_draw(ln_back + (u32)top * LW + (u32)x, LW, picture_blocks, picture_width, (u32)h);
        ln_tape(x - 26, top - 13, 62, 19, r->wash, 150U);
        ln_tape(x + w - 36, top - 13, 62, 19, r->wash, 150U);
        y = top + h + 36;
    } else {
        ln_sheet(434, 58, 256, 268);
        ln_picture(&ln_sprigs[hash % (sizeof(ln_sprigs) / sizeof(ln_sprigs[0]))], 458, 76,
                   (int)(hash >> 8 & 1U));
        ln_tape(520 + (int)(hash >> 12 & 15U), 264, 84, 21,
                ln_roots[(hash >> 16) % LN_ROOTS].wash, 165U);
        y = 356;
    }
    if (y > 388) y = 388;
    y = ln_two_lines(562, y, ln_item_title(item, title, sizeof(title)), 280);
    if (item >= ITEM_MEDIA) return;
    ln_centre(&ln_note, 562, y - 2,
              ln_system(catalog_system_name(catalog_entry_system(item)), words, sizeof(words)),
              LN_FADED, 280);
    struct look_lines told;
    int under = y + 20;
    if (look_lines(&told, in_small)) {
        ln_centre(&ln_note, 562, under, told.who, LN_INK, 280);
        ln_centre(&ln_note, 562, under + 20, told.what, LN_FADED, 280);
        under += told.what[0] ? 40 : 20;
    }
    if (ln_is_recent(item)) ln_centre(&ln_note, 562, under, "opened lately", r->ink, 280);
}

/* ---- the left of the page ---- */

static const char *ln_value(u32 item, const char **name) {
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

static const char *ln_heading(u32 root, u32 level, char *out, u32 size) {
    if (!level) return ln_case(menu_node[root].label, out, size, 0);
    if (view == VIEW_MENU) return ln_case(menu_node_label(menu_page), out, size, 0);
    if (view == VIEW_GAMES) return ln_system(catalog_system_name(active_system), out, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return ln_name(catalog_media_category_name(active_media_category), out, size);
    if (view == VIEW_COLLECTION) return ln_name(open_name, out, size);
    return ln_case(menu_node_label(view_node()), out, size, 0);
}

/* A heading by hand, with a pen stroke under it. */
static void ln_header(const struct ln_root *r, const char *heading, int limit) {
    int end = ln_text(&ln_head, 48, 72, heading, LN_INK, limit);
    for (int x = 46; x < end + 14; x++) {
        u32 t = (u32)(x - 46);
        int lift = (int)(t % 44U < 22U ? t % 44U : 44U - t % 44U) / 9;
        ln_fill(x, 92 - lift, 1, 2, r->ink, 170U);
    }
}

/* What the lit row lies on: a strip of the page's tape. */
static void ln_lit(const struct ln_root *r, int x, int y, int w, int h) {
    ln_tape(x, y - h / 2, w, h, r->wash, 148U);
}

static void ln_rows(const struct ln_root *r) {
    u32 count = current_count();
    u32 first = selection / LN_ROWS * LN_ROWS;
    if (!count) {
        if (view != VIEW_MENU)
            (void)ln_text(&ln_body, 52, LN_ROW_Y, menu_word[WORD_LOADING], LN_FADED, 300);
        return;
    }
    for (u32 i = first; i < count && i < first + LN_ROWS; i++) {
        char title[96], words[64], system[48];
        const char *name, *value, *under = 0;
        u32 item = item_on_row(i), tone = LN_INK;
        int y = LN_ROW_Y + (int)(i - first) * LN_ROW_STEP;
        int x = 54, limit, end, lit = i == selection, is_name = 0;
        name = item_name(item);
        if (!name) continue;
        value = ln_value(item, &name);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ln_case(name, title, sizeof(title), 0);
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ln_name(name, title, sizeof(title));
        else name = ln_system(name, title, sizeof(title));
        if (view == VIEW_MENU && row_is_muted(i)) tone = ln_mix(LN_PAPER, LN_INK, 100U);
        if (lit) ln_lit(r, 40, y, 368, 32);
        limit = (value ? 260 : 396) - x;
        if (view != VIEW_FAVORITES && item < ITEM_NODE && is_item_favorite(item)) limit -= 22;
        if (lit) {
            under = selected_note();
            if (!under && item < ITEM_MEDIA && view != VIEW_GAMES) {
                under = ln_system(catalog_system_name(catalog_entry_system(item)), system, sizeof(system));
                is_name = 1;
            }
        }
        end = ln_text(lit ? &ln_title : &ln_body, x, y, name, tone, limit);
        if (under && pending_launch.kind == PENDING_LAUNCH_NONE) {
            /* The lit row's note, at the foot of the list. */
            char note[96];
            (void)ln_text(&ln_note, 48, 428, is_name ? under : ln_case(under, note, sizeof(note), 1),
                          r->ink, 270);
        }
        if (value) {
            const char *shown = ln_case(value, words, sizeof(words), 0);
            int width = ln_width(&ln_body, shown);
            int right = 384;
            if (width > 130) width = 130;
            (void)ln_text(&ln_body, right - width, y, shown, r->ink, width + 2);
            if (lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                (void)ln_text(&ln_body, right - width - 16, y, "<", LN_INK, 20);
                (void)ln_text(&ln_body, right + 6, y, ">", LN_INK, 20);
            }
        } else if (view != VIEW_FAVORITES && item < ITEM_NODE && is_item_favorite(item)) {
            ln_blossom(end + 14 < 390 ? end + 14 : 390, y, r->ink);
        }
    }
    if (count > LN_ROWS) {
        char text[32];
        u32 n = append_number(text, 0U, selection + 1U);
        for (const char *of = " of "; *of;) text[n++] = *of++;
        n = append_number(text, n, count);
        text[n] = 0;
        (void)ln_text(&ln_note, 400 - ln_width(&ln_note, text), 428, text, LN_FADED, 110);
    }
}

static void ln_dot(int x, int y, int w, int h, u32 tone) { ln_fill(x, y, w, h, tone, 256U); }
static int ln_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = ln_case(word, title, sizeof(title), 1);
    int width = ln_width(&ln_note, name);
    x -= width;
    (void)ln_text(&ln_note, x, 458, name, LN_FADED, width + 4);
    width = ln_width(&ln_title, button);
    x -= width + 5;
    (void)ln_text(&ln_title, x, 457, bird_key_mark(button), LN_INK, width + 4);
    bird_key_over(button, x + width / 2, 457, 14, LN_INK, ln_dot);
    return x - 13;
}

static void ln_footer(u32 level) {
    const char *action = selected_action();
    int x = 402;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = ln_hint(x, "B", menu_word[WORD_KEEP]);
        (void)ln_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (random_scope() != RANDOM_NONE) x = ln_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = ln_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = ln_hint(x, "A", action);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            (void)ln_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                             selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = ln_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                 ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title), 1);
        int end = ln_text(&ln_note, 48, 428, head, 0xa83a1fU, 90);
        (void)ln_text(&ln_note, end + 8, 428, pending_launch_name(&pending_launch), 0xa83a1fU, 250);
    }
}

BAR_PUT(linnet_mark_put, ln_fill(x, y, 1, 1, colour, share))

static void ln_status(void) {
    char text[16];
    u32 n;
    int x = 704;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        n = append_number(text, 0U, (u32)battery_percent);
        text[n++] = '%';
        text[n] = 0;
        x -= ln_width(&ln_note, text);
        (void)ln_text(&ln_note, x, 54, text, charging_state == 1 ? 0x3f6a1eU : LN_FADED, 60);
        x -= 8;
    }
    (void)draw_bar_smooth(linnet_mark_put, x, 45, LN_FADED, BAR_REGULAR);
}

/* The letter the lit row begins with, on a scrap of tape beside the heading. */
static void ln_letter(const struct ln_root *r) {
    u32 letter = letter_on_row(selection);
    char text[2] = {(char)(letter ? letter - 32U : '#'), 0};
    ln_tape(350, 52, 52, 38, r->wash, 170U);
    ln_centre(&ln_head, 376, 70, text, LN_INK, 40);
}

static void ln_add(const struct ln_root *r) {
    u32 count = add_rows(), first = selection > 7U ? selection - 7U : 0U;
    ln_header(r, "Add to", 340);
    for (u32 i = first; i < count && i < first + 8U; i++) {
        char label[96];
        int y = LN_ROW_Y + (int)(i - first) * 39;
        if (i == selection) ln_lit(r, 40, y, 368, 34);
        (void)ln_text(i == selection ? &ln_title : &ln_body, 54, y,
                      ln_item_title(item_on_row(i), label, sizeof(label)), LN_INK, 308);
        if (add_row_is_member(i)) ln_blossom(384, y, r->ink);
    }
}

static void ln_choices(const struct ln_root *r) {
    ln_header(r, "How it plays", 340);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = ln_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = 166 + (int)row * 92;
        int fixed = !row && !choices.emulators;
        (void)ln_text(&ln_hand, 56, y - 34,
                      ln_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      r->ink, 260);
        if (row == selection) ln_lit(r, 40, y, 368, 38);
        (void)ln_text(&ln_title, 82, y, value, fixed ? LN_FADED : LN_INK, 280);
        if (!fixed) {
            (void)ln_text(&ln_title, 56, y, "<", LN_INK, 20);
            (void)ln_text(&ln_title, 378, y, ">", LN_INK, 20);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)ln_text(&ln_note, 56, 340, ln_case(note, words, sizeof(words), 1), LN_FADED, 340);
    }
}

/* Search: the finds on the left, the letters on a sheet on the right. */
static void ln_search(const struct ln_root *r) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    ln_header(r, length ? text : "Search", 340);
    if (length) (void)ln_text(&ln_note, 344, 72, "search", LN_FADED, 70);
    if (length && !search_count) {
        char words[48];
        (void)ln_text(&ln_body, 52, LN_ROW_Y, ln_case(menu_word[WORD_NO_MATCH], words, sizeof(words), 1),
                      LN_FADED, 300);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96], system[48];
        int y = 120 + (int)i * 62;
        u32 row = first + i, item = item_on_row(row);
        if (row == selection) ln_lit(r, 40, y + 8, 368, 56);
        (void)ln_text(&ln_title, 54, y - 3, ln_item_title(item, title, sizeof(title)), LN_INK, 340);
        if (item < ITEM_MEDIA)
            (void)ln_text(&ln_note, 54, y + 21,
                          ln_system(catalog_system_name(catalog_entry_system(item)), system,
                                    sizeof(system)), LN_FADED, 340);
    }
    ln_sheet(418, 92, 290, 210);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 427 + (int)search_key_column(key) * 27;
        int y = 120 + (int)search_key_row(key) * 44;
        int width = wide ? 54 : 27;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : ln_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        if (lit) ln_tape(x, y - 19, width, 38, r->wash, 220U);
        ln_centre(wide ? &ln_note : &ln_title, x + width / 2, y, label, LN_INK, width);
    }
}

/* ---- the frame ---- */

/* The whole page, into ln_back. */
static void ln_compose(void) {
    u32 root, level, which;
    char heading[96];
    const struct ln_root *r;
    volatile u8 *display = fb;
    ln_where(&root, &level);
    which = ln_root_of(root);
    r = &ln_roots[which];
    if (which != ln_blank_wash) ln_make_blank(which);
    for (u32 i = 0U; i < LW * LH; i++) ln_back[i] = ln_blank[i];
    ln_tabs(root);
    fb = (volatile u8 *)ln_back; /* draw_text_limited, for other languages */
    if (view == VIEW_SEARCH) {
        ln_search(r);
    } else {
        u32 lit = current_count() && (view != VIEW_MENU || menu_page) ? item_on_row(selection) : ITEM_NONE;
        if (view == VIEW_ADD) lit = add_item;
        if (view == VIEW_CHOICES) lit = choices.item;
        if (lit < ITEM_NODE) ln_record(r, lit);
        else ln_picture(&ln_panels[r->plant], LN_PANEL_X, LN_PANEL_Y, 0);
        if (view == VIEW_ADD) {
            ln_add(r);
        } else if (view == VIEW_CHOICES) {
            ln_choices(r);
        } else {
            ln_header(r, ln_heading(root, level, heading, sizeof(heading)), ln_lettered() ? 288 : 340);
            if (view != VIEW_MENU || menu_page) ln_rows(r);
            else if (selected_action())
                (void)ln_text(&ln_body, 54, LN_ROW_Y, "Press A to open", LN_FADED, 300);
            if (ln_lettered()) ln_letter(r);
        }
    }
    ln_status();
    ln_footer(level);
    fb = display;
}

/* One line of a turning page. `top` is the sheet in the hand and `under` what it
 * uncovers; `fold` is where the sheet bends on this line. */
static void ln_turn_line(u32 *line, const u32 *top, const u32 *under, int y, int fold) {
    int flap = fold < LW ? LW - fold : 0;
    if (flap > 118) flap = 118;
    for (int x = 0; x < LW; x++) {
        if (x < LN_PAGE_X) {
            line[x] = under[x];
        } else if (x >= fold) {
            int d = x - fold;
            line[x] = d < 40 ? ln_mix(under[x], 0x3a2c1cU, (u32)(40 - d) * 2U) : under[x];
        } else if (x >= fold - flap) {
            /* The back of the sheet: the front shows through it faintly, and it
             * is round: dark in the bend, bright on its back. */
            int d = fold - x, from = fold + d;
            u32 tone = from < LW ? ln_mix(0xfaf6ecU, top[from], 34U) : 0xfaf6ecU;
            u32 shade = d < 16 ? (u32)(16 - d) * 5U : d < 56 ? 0U : (u32)(d - 56);
            line[x] = ln_toothed(ln_mix(tone, 0x6a5640U, shade), x, y, 9);
        } else {
            int d = fold - flap - x;
            line[x] = d < 18 && flap ? ln_mix(top[x], 0x3a2c1cU, (u32)(18 - d) * 3U) : top[x];
        }
    }
}

/* ln_back to the screen; while a page turns, both sheets. */
static void ln_show(u32 eased) {
    u32 muted = 0U;
    u32 line[LW];
    (void)sys_ioctl(fb_fd, LN_FBIO_WAIT_VSYNC, &muted);
    BIRD_PROFILE_RECTANGLE(0, 0, LW, LH);
    for (int y = 0; y < LH; y++) {
        volatile u64 *to = (volatile u64 *)(fb + (u64)y * RG34XX_FB_STRIDE);
        const u32 *from = ln_back + y * LW;
        if (eased < 256U && y >= LN_PAGE_Y) {
            /* Forward the old page is lifted off the new one; back, the old
             * one is covered again, the same leaf run the other way. */
            u32 p = ln_turn_back ? 256U - eased : eased;
            int far = LW + 40, fold = far - (int)((u32)(far - LN_PAGE_X + 30) * p >> 8);
            fold -= (y - (LN_PAGE_Y + LH) / 2) * (int)(256U - p) * 56 / 65536;
            ln_turn_line(line, ln_turn_back ? from : ln_old + y * LW,
                         ln_turn_back ? ln_old + y * LW : from, y, fold);
            from = line;
        }
        for (u32 x = 0U; x < LW / 2U; x++) to[x] = ((const u64 *)from)[x];
    }
    framebuffer_barrier();
}

static u32 ln_eased(u64 now) {
    u32 t = (u32)(now - ln_turn_started), left;
    if (!LN_TURN_MS || t >= LN_TURN_MS) return 256U;
    left = 256U - t * 256U / (LN_TURN_MS ? LN_TURN_MS : 1U);
    return 256U - (left * left >> 8);
}

static int look_frame(void) {
    u32 root, level;
    u64 now;
    if (!look_screen()) return 0;
    ln_settle();
    ln_where(&root, &level);
    now = boot_ms();
    ln_turning = 0;
    if (LN_TURN_MS && ln_shown && root != ln_shown_root && view != VIEW_SEARCH && look_may_animate()) {
        u8 row[MENU_ROWS_MAX];
        u32 muted, count = menu_page_rows(MENU_NODE_HOME, row, &muted), from = 0U, to = 0U;
        for (u32 i = 0U; i < count; i++) {
            if (row[i] == ln_shown_root) from = i;
            if (row[i] == root) to = i;
        }
        ln_turn_back = to < from;
        for (u32 i = 0U; i < LW * LH; i++) ln_old[i] = ln_back[i];
        ln_turning = 1;
        /* One frame's worth already, so the first picture answers the press. */
        ln_turn_started = now - LN_FRAME_MS;
    }
    ln_shown_root = root;
    ln_compose();
    ln_show(ln_turning ? ln_eased(now) : 256U);
    ln_shown = 1;
    ln_next_ms = now + LN_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the journal open at a blank page. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ln_make_blank(0U);
    for (u32 i = 0U; i < LW * LH; i++) ln_back[i] = ln_blank[i];
    ln_show(256U);
    pending_render_invalid = 0U;
    return 1;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    if (ln_turning) {
        wait = ln_next_ms > now ? ln_next_ms - now : 0U;
        return wait < timeout_ms ? wait : timeout_ms;
    }
    return look_hold_timeout(now, timeout_ms);
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    if (ln_turning && now >= ln_next_ms) {
        u32 eased = ln_eased(now);
        if (menu_dim_level || saver) eased = 256U;
        ln_show(eased);
        ln_turning = eased < 256U;
        ln_next_ms = now + LN_FRAME_MS;
    }
}

static __attribute__((unused)) void ln_film_cost(int turn) {
    if (turn) ln_show(128U);
    else ln_compose(), ln_show(256U);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void ln_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) ln_back[row * 720 + column] = tone;
}

static void ln_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        ln_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A journal page held with a strip of tape, the chosen line marked in soft green. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 10;

    ln_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0xcbbba4U);
    ln_slab(x0, top, x1, bottom, r, LN_PAPER);
    ln_qfill(x0 + 150, top - 3, 100, 14, 0xe4cf9aU);
    for (int y = top + 59; y < bottom - 40; y += 46)
        for (int x = x0 + 24; x < x1 - 24; x += 10) ln_qfill(x, y, 4, 1, 0xbfae98U);
    (void)ln_text(&ln_title, x0 + 26, top + 30, v->title, LN_INK, 220);
    if (v->battery[0])
        (void)ln_text(&ln_note, x1 - 26 - ln_width(&ln_note, v->battery), top + 30, v->battery, 0x86756cU, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? LN_INK : LN_INK;
        if (lit) ln_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 18, 0xcddcb5U);
        if (row == v->light) {
            (void)ln_text(&ln_body, end - 10, mid, ">", tone, 20), end -= 22;
            end -= ln_width(&ln_body, v->value);
            (void)ln_text(&ln_body, end, mid, v->value, tone, 90);
            (void)ln_text(&ln_body, end - 20, mid, "<", tone, 20), end -= 34;
        }
        (void)ln_text(&ln_body, x0 + 44, mid, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = ln_text(&ln_note, x, y, "A ", 0x6f8a5cU, 40) + 8;
    x = ln_text(&ln_note, x, y, v->open, 0x86756cU, 130) + 24;
    x = ln_text(&ln_note, x, y, "B ", 0x6f8a5cU, 40) + 8;
    (void)ln_text(&ln_note, x, y, v->back, 0x86756cU, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(ln_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(ln_back);
    ln_centre(&ln_head, 360, 240, goodbye_title(), LN_INK, 600);
    goodbye_give(ln_back);
}
#endif
