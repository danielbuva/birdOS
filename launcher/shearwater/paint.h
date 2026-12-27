/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What Shearwater and Albatross both draw with: letters, boxes, made-up covers,
 * box art, the hints, and the search and "emulator and power" screens. Part of
 * bird-launcher.c, included by one of the two looks after its assets.generated.h
 * and after it has defined its colours:
 *
 *   PT_INK, PT_QUIET, PT_FAINT  text, from strong to faint
 *   PT_ACCENT, PT_ON_ACCENT     the chosen thing and the text on it
 *   PT_PANEL                    a raised box
 *   pt_back(y)                  the background of screen row y
 */

#define PT_W 720
#define PT_H 480

static u32 pt_canvas[PT_W * PT_H] __attribute__((aligned(4096)));

/* ---- drawing ---- */

static int pt_x0, pt_y0, pt_x1 = PT_W, pt_y1 = PT_H; /* the clip */

static void pt_clip(int x0, int y0, int x1, int y1) {
    pt_x0 = x0 < 0 ? 0 : x0, pt_y0 = y0 < 0 ? 0 : y0;
    pt_x1 = x1 > PT_W ? PT_W : x1, pt_y1 = y1 > PT_H ? PT_H : y1;
}
static void pt_unclip(void) { pt_clip(0, 0, PT_W, PT_H); }

/* Where the drawing goes: the screen's canvas, or a card's face. */
static u32 *pt_to = pt_canvas;
static int pt_stride = PT_W;

static void pt_into(u32 *to, int width, int height) {
    pt_to = to, pt_stride = width;
    pt_x0 = pt_y0 = 0, pt_x1 = width, pt_y1 = height;
}
static void pt_into_screen(void) {
    pt_to = pt_canvas, pt_stride = PT_W;
    pt_unclip();
}

static void pt_fill(int x, int y, int w, int h, u32 colour) {
    int x1 = x + w, y1 = y + h;
    if (x < pt_x0) x = pt_x0;
    if (y < pt_y0) y = pt_y0;
    if (x1 > pt_x1) x1 = pt_x1;
    if (y1 > pt_y1) y1 = pt_y1;
    for (; y < y1; y++) {
        u32 *row = pt_to + y * pt_stride;
        for (int at = x; at < x1; at++) row[at] = colour;
    }
}

/* The look's background over these rows of the screen. */
static void pt_clear(int y, int h) {
    for (int row = y; row < y + h; row++) pt_fill(0, row, PT_W, 1, pt_back(row));
}

/* A box with rounded corners. */
static void pt_round(int x, int y, int w, int h, int r, u32 colour) {
    if (r * 2 > h) r = h / 2;
    for (int row = 0; row < h; row++) {
        int from = row < r ? r - row : row >= h - r ? r - (h - 1 - row) : 0, in = 0;
        if (from) {
            int left = r * r - from * from + r; /* how far the circle reaches */
            while ((in + 1) * (in + 1) <= left) in++;
            in = r - in;
        }
        pt_fill(x + in, y + row, w - 2 * in, 1, colour);
    }
}

static u32 pt_mix(u32 under, u32 over, u32 part) { /* part of 256 */
    u32 rb = ((under & 0xff00ffU) * (256U - part) + (over & 0xff00ffU) * part) >> 8 & 0xff00ffU;
    u32 g = ((under & 0x00ff00U) * (256U - part) + (over & 0x00ff00U) * part) >> 8 & 0x00ff00U;
    return rb | g;
}

BAR_PUT(shearwater_mark_put, { if (x >= pt_x0 && x < pt_x1 && y >= pt_y0 && y < pt_y1) pt_to[y * pt_stride + x] = pt_mix(pt_to[y * pt_stride + x], colour, share); })

/* A marked capital, which this lettering has no glyph for: the capital under
 * it (`base`) and what stands over it. `text` is past the 0xc3 byte. */
static u8 pt_base(u8 second) {
    static const char base[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYPs";
    return (u8)base[second & 31U];
}

static void pt_mark(u32 size, int x, int y, int wide, u8 second, u32 colour) {
    u32 which = second & 31U;
    int dot = (int)pt_cap[size] / 7, over = y + (int)pt_cap[size] / 8 - 2 * dot;
    if (dot < 2) dot = 2;
    if (which == 7U) { /* cedilla */
        pt_fill(x + wide / 2 - dot / 2, y + (int)pt_cap[size] + 1, dot, dot, colour);
    } else if (which == 4U || which == 11U || which == 22U || which == 28U) { /* two dots */
        pt_fill(x + wide / 2 - dot * 3 / 2, over, dot, dot, colour);
        pt_fill(x + wide / 2 + dot / 2, over, dot, dot, colour);
    } else { /* one stroke, leaning or not */
        pt_fill(x + wide / 2 - dot, over, dot * 2, dot, colour);
    }
}

static int pt_advance(u32 size, u8 c) {
    if (language_byte((char)c)) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)(pt_cap[size] / 7U) * 6;
        int dot = (int)pt_cap[size] / 10; /* as pt_put draws a two-byte letter */
        return (dot ? dot : 1) * 13;
    }
    if (c < 32U || c > 126U) return (int)pt_cap[size] / 3;
    int advance = pt_glyphs[size][c - 32U].advance;
    return advance ? advance : (int)pt_cap[size] / 3;
}

/* One byte's advance: a marked capital takes its room at its first byte. */
/* 0xc3 is also what the second byte of one of the menu's wide letters can be. */
static int pt_trail(const char *text, u32 i) {
    return menu_glyphs && i && (u8)text[i - 1U] < 0x20U && (u8)text[i - 1U] > menu_glyphs[0];
}

static int pt_byte(u32 size, const char *text, u32 i) {
    if (pt_trail(text, i)) return pt_advance(size, (u8)text[i]);
    if ((u8)text[i] == 0xc3U && text[i + 1U]) return pt_advance(size, pt_base((u8)text[i + 1U]));
    if (i && (u8)text[i - 1U] == 0xc3U) return 0;
    return pt_advance(size, (u8)text[i]);
}

static int pt_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) width += pt_byte(size, text, i);
    return width;
}

/* Letters on whatever is there; y is the top of the capitals. */
static int pt_put(u32 size, int x, int y, const char *text, u32 length, u32 colour) {
    u32 lead = 0U;
    for (u32 i = 0U; i < length; i++) {
        u8 c = (u8)text[i], marked = 0U;
        if (c == 0xc3U && !lead && i + 1U < length) {
            marked = (u8)text[++i];
            c = pt_base(marked);
            pt_mark(size, x, y, pt_advance(size, c), marked, colour);
        }
        if (language_byte((char)c)) {
            /* A language with letters of its own, drawn from their dots. */
            int dot = (int)pt_cap[size] / 7, wide = 0, tall = 8;
            const u8 *dots = 0;
            if (c < 0x20U && c > menu_glyphs[0]) {
                lead = c - menu_glyphs[0];
            } else if (c < 0x20U) {
                dots = menu_glyphs + 1U + (c - 1U) * 8U, wide = 5;
            } else if (lead) {
                u32 glyph = (lead - 1U) * 128U + (c - 0x80U);
                lead = 0U;
                if (glyph < menu_wide_glyphs)
                    dots = menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U,
                    wide = 12, tall = 12, dot = (int)pt_cap[size] / 10, dot += !dot;
            }
            for (int row = 0; dots && row < tall; row++) {
                u32 bits = wide == 5 ? dots[row] : (u32)(dots[row * 2] | dots[row * 2 + 1] << 8);
                for (int column = 0; column < wide; column++)
                    if (bits >> (wide - 1 - column) & 1U)
                        pt_fill(x + column * dot, y + row * dot - (wide == 5 ? dot : 0), dot, dot,
                                colour);
            }
        } else if (c >= 32U && c <= 126U) {
            const struct pt_glyph *glyph = &pt_glyphs[size][c - 32U];
            int left = x + glyph->left, top = y + glyph->top;
            if (glyph->width && top < pt_y1 && top + glyph->height > pt_y0) {
                const u8 *ink = pt_ink + glyph->at;
                u32 count = (u32)glyph->width * glyph->height, column = 0U;
                for (u32 done = 0U; done < count; ink++) {
                    u32 run = (u32)(*ink >> 4) + 1U, level = (*ink & 15U) / 5U;
                    done += run;
                    while (run--) {
                        int px = left + (int)column;
                        if (level && top >= pt_y0 && top < pt_y1 && px >= pt_x0 && px < pt_x1) {
                            u32 *to = &pt_to[top * pt_stride + px];
                            *to = level == 3U ? colour : pt_mix(*to, colour, level * 85U);
                        }
                        if (++column == glyph->width) column = 0U, top++;
                    }
                }
            }
        }
        x += pt_advance(size, c);
    }
    return x;
}

static int pt_wide(u32 size, const char *text) { text = look_said(text); return pt_width(size, text, (u32)string_length(text)); }

static int pt_word(u32 size, int x, int y, const char *text, u32 colour) {
    text = look_said(text);
    return pt_put(size, x, y, text, (u32)string_length(text), colour);
}

/* One line, no wider than room. A name that is too long loses its middle: the
 * end tells two discs of a game apart. */
static int pt_line(u32 size, int x, int y, const char *text, int room, u32 colour) {
    text = look_said(text);
    u32 length = (u32)string_length(text);
    if (pt_width(size, text, length) <= room) return pt_put(size, x, y, text, length, colour);
    int dots = pt_width(size, "...", 3U);
    u32 tail = length < 9U ? length / 3U : 9U, head = 0U;
    int end = pt_width(size, text + length - tail, tail), width = 0;
    while (head + tail < length) {
        int advance = pt_byte(size, text, head);
        if (width + advance + dots + end > room) break;
        width += advance;
        head++;
    }
    while (head && text[head - 1U] == ' ') head--;
    x = pt_put(size, x, y, text, head, colour);
    x = pt_put(size, x, y, "...", 3U, colour);
    return pt_put(size, x, y, text + length - tail, tail, colour);
}

static void pt_centred(u32 size, int cx, int y, const char *text, int room, u32 colour) {
    int wide = pt_wide(size, text);
    (void)pt_line(size, cx - (wide < room ? wide : room) / 2, y, text, room, colour);
}

/* A name on up to `most` lines, broken between words. `centre`: x is the middle.
 * Returns the number of lines; with colour 0xff000000 only counts them. */
static u32 pt_wrapped(u32 size, int x, int y, const char *text, int room, u32 most, int pitch,
                      u32 colour, int centre) {
    text = look_said(text);
    u32 at = 0U, length = (u32)string_length(text), line = 0U;
    for (; line < most && at < length; line++, y += pitch) {
        u32 end = at, space = 0U;
        int width = 0;
        while (end < length && width + pt_byte(size, text, end) <= room) {
            width += pt_byte(size, text, end);
            if (text[end] == ' ') space = end;
            end++;
        }
        if (end < length && line + 1U == most) {
            if (colour != 0xff000000U) {
                if (centre) pt_centred(size, x, y, text + at, room, colour);
                else (void)pt_line(size, x, y, text + at, room, colour);
            }
            return line + 1U;
        }
        if (end < length && space > at) end = space;
        if (end == at) break;
        if (colour != 0xff000000U)
            (void)pt_put(size, centre ? x - pt_width(size, text + at, end - at) / 2 : x, y,
                         text + at, end - at, colour);
        at = end;
        while (at < length && text[at] == ' ') at++;
    }
    return line;
}

static int pt_longest_word(u32 size, const char *text) {
    int most = 0, width = 0;
    text = look_said(text);
    for (u32 i = 0U; text[i]; i++) {
        width = text[i] == ' ' ? 0 : width + pt_byte(size, text, i);
        if (width > most) most = width;
    }
    return most;
}

/* ---- keys for what is drawn ---- */

static u64 pt_hash(u64 key, u64 value) { return (key ^ value) * 1099511628211UL; }
static u64 pt_hash_text(u64 key, const char *text) {
    while (text && *text) key = pt_hash(key, (u8)*text++);
    return pt_hash(key, 0U);
}

/* ---- what things are ---- */

/* A setting's or a fact's value, and the row's name without it. */
static const char *pt_value(u32 item, const char **name, int *changes) {
    const struct menu_node *node;
    const char *text;
    *changes = 0;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0] || string_length(node->label) >= string_length(text)) return 0;
    *name = node->label;
    *changes = node->kind == MENU_KIND_SETTING;
    text += string_length(node->label);
    while (*text == ' ') text++;
    return text;
}

static int pt_game_view(void) {
    return view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION;
}

static int pt_marked(u32 row, u32 item) {
    return view == VIEW_ADD ? add_row_is_member(row)
                            : view != VIEW_FAVORITES && is_item_favorite(item);
}

/* One colour for each console and each root, so a place is known at a glance.
 * Deep enough for white text. */
static u32 pt_colour(u32 item) {
    static const u32 colours[] = {0x2a6f8fU, 0x8c4a78U, 0x9a5b2fU, 0x3f7a52U, 0x5a55a6U,
                                  0xa04545U, 0x2f7a78U, 0x7a6a2cU, 0x46618cU, 0x84555aU};
    u32 sum = 0U;
    const char *name;
    if (item < ITEM_MEDIA) name = catalog_system_name(catalog_entry_system(item));
    else name = item_name(item);
    while (name && *name) sum = sum * 31U + (u8)*name++;
    return colours[sum % (sizeof(colours) / sizeof(colours[0]))];
}

/* ---- made-up covers ---- */

/* A cover for anything without box art: a colour, a shape of its own and the
 * name in large letters. Drawn into the current target. */
static void pt_cover(int w, int h, u32 item, const char *name) {
    u32 colour = pt_colour(item), shape = 0U;
    u32 dark = pt_mix(colour, 0x000000U, 110U), light = pt_mix(colour, 0xffffffU, 60U);
    for (const char *at = name; *at; at++) shape = shape * 33U + (u8)*at;
    for (int y = 0; y < h; y++) pt_fill(0, y, w, 1, pt_mix(colour, dark, (u32)(y * 256 / h)));
    int cx = w / 4 + (int)(shape % (u32)(w / 2)), cy = h / 4 + (int)(shape / 7U % (u32)(h / 6));
    int r = w / 5 + (int)(shape / 11U % (u32)(w / 8));
    switch (shape / 3U % 3U) {
    case 0: /* a sun over water */
        for (int y = -r; y <= r; y++) {
            int half = 0;
            while ((half + 1) * (half + 1) + y * y <= r * r) half++;
            pt_fill(cx - half, cy + y, half * 2, 1, light);
        }
        for (int i = 0; i < 5; i++)
            pt_fill(0, cy + r / 2 + i * (h / 22), w, 2 + i, pt_mix(colour, dark, 80U + (u32)i * 30U));
        break;
    case 1: /* slanted bands */
        for (int y = 0; y < h * 2 / 3; y++)
            for (int i = 0; i < 3; i++)
                pt_fill(cx - y / 2 + i * w / 4, y, w / 12, 1, pt_mix(light, colour, (u32)i * 70U));
        break;
    default: /* two hills */
        for (int y = 0; y < h / 3; y++) {
            pt_fill(cx - y, h / 4 + y, y * 2, 1, light);
            pt_fill(w - cx - y * 3 / 2, h / 3 + y, y * 3, 1, pt_mix(colour, light, 120U));
        }
        break;
    }
}

/* ---- box art ---- */

static const char *pt_library;

static int pt_art_allowed(void) {
    return look_may_animate() && pictures_installed && pictures_mode < PICTURES_OFF;
}

static u32 pt_art[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];

/* Reads a game's picture and puts it, whole, into a w by h box of the current
 * target. small: the quarter-sized one. 0: it has none. */
static int pt_picture(u32 item, int small, int x, int y, int w, int h) {
    u32 aw, ah;
    if (item >= ITEM_MEDIA || look_read_picture(item, small, picture_blocks, &aw, &ah) == 0)
        return 0;
    /* What is on screen in the plain menu came from the same buffer. */
    picture_item = PICTURE_NOT_READ;
    art_draw(pt_art, aw, picture_blocks, aw, ah);
    int dw = w, dh = (int)(ah * (u32)w / aw);
    if (dh > h) dh = h, dw = (int)(aw * (u32)h / ah);
    if (dw < 1 || dh < 1) return 0;
    x += (w - dw) / 2, y += (h - dh) / 2;
    u32 sx = (aw << 16) / (u32)dw, sy = (ah << 16) / (u32)dh;
    for (int row = 0; row < dh; row++) {
        if (y + row < pt_y0 || y + row >= pt_y1) continue;
        u32 v = (u32)row * sy, *to = pt_to + (y + row) * pt_stride + x;
        const u32 *a = pt_art + (v >> 16) * aw;
        const u32 *b = (v >> 16) + 1U < ah ? a + aw : a;
        u32 part_y = v >> 8 & 255U;
        for (int column = 0; column < dw; column++) {
            u32 u = (u32)column * sx, at = u >> 16, next = at + 1U < aw ? at + 1U : at;
            u32 part = u >> 8 & 255U;
            to[column] = pt_mix(pt_mix(a[at], a[next], part), pt_mix(b[at], b[next], part), part_y);
        }
    }
    return 1;
}

/* "1994  Maker  Genre" of a game, or nothing. The index's words are plain ASCII. */
static struct art_about pt_about;
static u32 pt_about_of = ITEM_NONE;

static void pt_read_about(u32 item) {
    const struct art_entry *entry = entry_of_game(item);
    pt_about_of = ITEM_NONE;
    if (entry && entry->about &&
        read_exact(art_pix_fd, &pt_about, sizeof(pt_about), (u64)entry->about * ART_UNIT) == 0)
        pt_about_of = item;
}

static u32 pt_add(char *out, u32 length, u32 room, const char *text, u32 size) {
    if (!size || !text[0]) return length;
    if (length && length + 3U < room) out[length++] = ' ', out[length++] = ' ';
    for (u32 i = 0U; i < size && text[i] && length + 1U < room; i++)
        out[length++] = text[i] >= 'a' && text[i] <= 'z' ? (char)(text[i] - 32) : text[i];
    out[length] = 0;
    return length;
}

/* A line about a game: its console, then whatever the scraper knows. */
static void pt_facts(u32 item, char *out, u32 room) {
    const char *console = catalog_system_name(catalog_entry_system(item));
    u32 length = 0U;
    out[0] = 0;
    length = pt_add(out, length, room, console, (u32)string_length(console));
    if (pt_about_of != item) return;
    if (pt_about.year) {
        char year[8];
        u32 end = append_number(year, 0U, pt_about.year % 10000U);
        length = pt_add(out, length, room, year, end);
    }
    length = pt_add(out, length, room, pt_about.developer[0] ? pt_about.developer : pt_about.publisher,
                    sizeof(pt_about.developer));
    (void)pt_add(out, length, room, pt_about.genre, sizeof(pt_about.genre));
}

/* ---- header and hints ---- */

/* The place's name, the position in it, a note and the battery. */
struct pt_top {
    const char *title, *note;
    char at[24], charge[8];
};

static void pt_top_now(struct pt_top *top) {
    u32 count = current_count(), length = 0U;
    top->note = selected_note();
    top->title = view == VIEW_CHOICES ? item_name(choices.item)
                 : view == VIEW_SEARCH ? menu_node[view_node()].label
#ifdef BIRD_GOODBYE
                 : view == VIEW_MENU ? (menu_page ? menu_node[menu_page].label : LOOK_SAYS("HOME"))
#else
                 : view == VIEW_MENU ? menu_node[menu_page].label
#endif
                                     : current_sidebar_label();
    if (!top->title) top->title = "";
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        top->title = pending_launch_name(&pending_launch);
        top->note = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                               : WORD_QUEUED];
    }
    if (view != VIEW_CHOICES && count > 1U && selection < count &&
        !(view == VIEW_SEARCH && selection == SEARCH_KEYS)) {
        length = append_number(top->at, 0U, selection + 1U);
        top->at[length++] = '/';
        length = append_number(top->at, length, count);
    }
    top->at[length] = 0;
    length = 0U;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(top->charge, 0U, (u32)battery_percent);
        top->charge[length++] = '%';
        if (charging_state == 1) top->charge[length++] = '+';
    }
    top->charge[length] = 0;
}

static u64 pt_top_key(const struct pt_top *top) {
    return pt_hash_text(pt_hash_text(pt_hash_text(pt_hash_text(1U, top->title), top->note), top->at),
                        top->charge) ^ (u64)menu_marks << 40;
}

static void pt_dot(int x, int y, int w, int h, u32 tone) { pt_round(x, y, w, h, 0, tone); }
/* A button in a circle, then what it does. */
static int pt_hint(int x, int y, const char *button, const char *word) {
    int wide = pt_wide(PT_SMALL, button) + 12;
    if (wide < 24) wide = 24;
    pt_round(x, y, wide, 24, 12, bird_key_fill(button, PT_PANEL));
    (void)pt_word(PT_SMALL, x + (wide - pt_wide(PT_SMALL, button)) / 2, y + 5, bird_key_mark(button), bird_key_ink(button, PT_ACCENT));
    bird_key_over(button, x + wide / 2, y + 12, 22, bird_key_ink(button, PT_ACCENT), pt_dot);
    return pt_word(PT_SMALL, x + wide + 6, y + 5, word, PT_QUIET) + 18;
}

/* The buttons that do something here. Draws from y and returns its key. With
 * draw 0, only the key. */
static u64 pt_hints(int y, int draw) {
    const char *button[5], *word[5], *action = selected_action();
    u32 count = 0U;
    u64 key = 7U + button_layout;
    int x = 18;
#define PT_HINT(b, w) (button[count] = (b), word[count] = (w), count++)
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        PT_HINT("A", menu_word[WORD_REPLACE]);
        PT_HINT("B", menu_word[WORD_KEEP]);
    } else {
        if (action) PT_HINT("A", action);
        if (view != VIEW_MENU || menu_page)
            PT_HINT("B", menu_word[view == VIEW_SEARCH && search_length &&
                                   selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            PT_HINT("Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) PT_HINT("X", menu_word[WORD_RANDOM]);
    }
#undef PT_HINT
    for (u32 i = 0U; i < count; i++) key = pt_hash_text(pt_hash_text(key, button[i]), word[i]);
    for (u32 i = 0U; draw && i < count && x < PT_W - 60; i++)
        x = pt_hint(x, y, button[i], word[i]);
    return key;
}

/* ---- emulator and power, and typing ---- */

static void pt_choose(int top_y) {
    const char *note = choices_note();
    for (u32 row = 0U; row < current_count(); row++) {
        int top = top_y + 12 + (int)row * 136, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 tone = lit ? PT_ON_ACCENT : PT_INK;
        pt_round(24, top, PT_W - 48, 120, 18, lit ? PT_ACCENT : PT_PANEL);
        (void)pt_line(PT_ROW, 48, top + 20, menu_word[row ? WORD_POWER : WORD_EMULATOR], 600,
                      lit ? PT_ON_ACCENT : PT_QUIET);
        (void)pt_line(PT_TITLE, 92, top + 62, row ? choices_power_text() : choices_core_text(), 536,
                      tone);
        if (!fixed) {
            (void)pt_word(PT_TITLE, 48, top + 62, "<", tone);
            (void)pt_word(PT_TITLE, PT_W - 72, top + 62, ">", tone);
        }
    }
    if (note) (void)pt_line(PT_SMALL, 28, top_y + 296, note, PT_W - 56, PT_QUIET);
}

static void pt_typing(int top_y) {
    char text[SEARCH_MAX + 2U];
    u32 length = 0U;
    const char *name = search_count ? item_name(item_on_row(0U)) : 0;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)pt_line(PT_TITLE, 24, top_y + 14, text, PT_W - 48, PT_INK);
    (void)pt_line(PT_ROW, 24, top_y + 60,
                  name ? name : menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT],
                  PT_W - 48, PT_QUIET);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = 10 + (int)search_key_column(key) * 70, y = top_y + 108 + (int)search_key_row(key) * 56;
        int width = wide ? 140 : 70;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE] : letter;
        pt_round(x + 3, y, width - 6, 50, 10, lit ? PT_ACCENT : PT_PANEL);
        (void)pt_word(PT_ROW, x + (width - pt_wide(PT_ROW, word)) / 2, y + 15, word,
                      lit ? PT_ON_ACCENT : PT_INK);
    }
}

static u64 pt_special_key(void) {
    u64 key = pt_hash(pt_hash(pt_hash(view, selection), search_key), search_count);
    key = pt_hash(key, search_length);
    if (view == VIEW_CHOICES) {
        key = pt_hash_text(pt_hash_text(key, choices_core_text()), choices_power_text());
        key = pt_hash_text(key, choices_note());
    } else if (search_length) {
        key = pt_hash(key, (u8)search_query[search_length - 1U]);
    }
    return key;
}

static int pt_special(void) {
    return view == VIEW_CHOICES || (view == VIEW_SEARCH && selection == SEARCH_KEYS);
}

/* ---- to the panel ---- */

static void pt_copy(int x, int y, int w, int h) {
    int x1 = (x + w + 1) & ~1;
    x &= ~1;
    for (int row = y; row < y + h; row++) {
        const u64 *from = (const u64 *)(pt_canvas + row * PT_W + x);
        volatile u64 *to = (volatile u64 *)(fb + (u64)row * RG34XX_FB_STRIDE + (u64)x * 4U);
        for (int i = 0; i < (x1 - x) / 2; i++) to[i] = from[i];
    }
    BIRD_PROFILE_RECTANGLE(x, y, x1 - x, h);
}

/* Ease out: quick at first. Of 256. */
static u32 pt_eased(u64 since, u32 lasts) {
    u32 left;
    if (!lasts || since >= lasts) return 256U;
    left = 256U - (u32)since * 256U / lasts;
    return 256U - left * left / 256U;
}

static u64 pt_until(u64 due, u64 now, u64 timeout_ms) {
    u64 wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}
