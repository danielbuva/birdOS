/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dunnock: one row of squares on black and nothing else (apps/dunnock/README.md).
 * Button hints show only while a button is held. Nothing moves. The idea of a
 * bare row of squares comes from Project Clean by usiruktv for the Nintendo
 * Switch (on Themezer); it states no license, so nothing of it is here. Built
 * only as a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's. This file draws it and says where the
 * D-pad goes: Left and Right along the row; Up and Down change a setting, jump
 * to the last or the next letter among games, and else go along the row too. A frame is written down as
 * boxes and words and drawn a strip at a time; a strip that would come out as
 * before is not drawn. Part of bird-launcher.c. */

/* The plain menu's own dot letters, two to four times as large: no letters of
 * our own go into the start. */
enum { DK_L, DK_M, DK_S, DK_SIZES };
static const u8 dk_scale[DK_SIZES] = {4, 3, 2};
static const u8 dk_cap[DK_SIZES] = {28, 21, 14};

#define DK_W 720
#define DK_H 480
#define DK_STRIP 48
#define DK_STRIPS (DK_H / DK_STRIP)

/* The row. */
#define DK_TILE 150
#define DK_STEP 166
#define DK_X0 34
#define DK_TOP 140
#define DK_ACROSS 4U
#define DK_NAME_Y 322
#define DK_HINT_Y 438

#define DK_BLACK 0x000000U
#define DK_WHITE 0xffffffU
#define DK_FACE 0x1c1c1cU  /* a square */
#define DK_TEXT 0xd4d4d4U
#define DK_QUIET 0x8a8a8aU
#define DK_FAINT 0x6a6a6aU /* a row that does nothing */

#define DK_HOLD_MS 450U /* a button held this long shows what the buttons do */
#define DK_SLOTS 6U     /* pictures kept: what the row can show, and one */
#define DK_MARKER "/run/bird/application-contract-ready"
#define DK_CHECK_MS 100U
#define DK_CHECK_END_MS 10000U

enum { DK_BOX, DK_WORDS, DK_PIXELS };

struct dk_op {
    const char *text; /* DK_PIXELS: the pixels */
    u32 colour, back; /* DK_PIXELS: colour is which picture it is */
    short x, y, w, h; /* words: y is the top of the capitals, h the size */
    u16 length;
    u8 kind, size;
};

#define DK_OPS 128U
#define DK_POOL 1024U

static struct dk_op dk_op[DK_OPS];
static u32 dk_op_count;
static char dk_pool[DK_POOL];
static u32 dk_pool_used;
static u32 dk_strip[DK_STRIP * DK_W] __attribute__((aligned(16)));
static u32 dk_shown[DK_STRIPS]; /* what each strip held, 0: unknown */

static struct dk_slot {
    u32 item; /* plus one, so that nothing read is 0 */
    u16 width, height; /* 0: the game has none */
    u32 used, serial;
    u32 pixel[DK_TILE * DK_TILE];
} dk_slot[DK_SLOTS];
static u32 dk_stamp;
static const char *dk_library;
static u32 dk_large[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];

static u32 dk_first; /* the row's leftmost square */
static u64 dk_hold_ms, dk_check_ms, dk_check_end_ms;
static int dk_hints, dk_apps, dk_drawn;

static __attribute__((noinline, minsize)) u32 letter_steps(int direction);

/* Everything here but the dots and the strips runs once a press: small beats fast. */
#pragma clang attribute push(__attribute__((minsize)), apply_to = function)

/* ---- letters ---- */

/* A byte of a name or a word, as a glyph of this size: how far it goes on.
 * Bytes of a language with letters of its own (bird-launcher.c,
 * draw_language_glyph) are drawn from its dots. */
static int dk_advance(u32 size, u8 c) {
    if (language_byte((char)c)) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)dk_scale[size] * 6;
        return (int)dk_scale[size] * 11;
    }
    return (int)dk_scale[size] * 6;
}

static int dk_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) {
        width += dk_advance(size, (u8)text[i]);
    }
    return width;
}

/* ---- writing a frame down ---- */

static struct dk_op *dk_new(void) {
    static struct dk_op spare;
    return dk_op_count < DK_OPS ? &dk_op[dk_op_count++] : &spare;
}

static void dk_box(int x, int y, int w, int h, u32 colour) {
    struct dk_op *op = dk_new();
    *op = (struct dk_op){0, colour, colour, (short)x, (short)y, (short)w, (short)h, 0,
                             DK_BOX, 0};
}

/* A picture, its own pixels. */
static void dk_pixels(int x, int y, const struct dk_slot *slot) {
    struct dk_op *op = dk_new();
    *op = (struct dk_op){(const char *)slot->pixel, slot->serial, 0, (short)x, (short)y,
                         (short)slot->width, (short)slot->height, 0, DK_PIXELS, 0};
}

/* Text made here must outlive the frame's description. */
static const char *dk_keep(const char *text, u32 length) {
    char *to = dk_pool + dk_pool_used;
    if (length + 1U > DK_POOL - dk_pool_used) return "";
    for (u32 i = 0U; i < length; i++) to[i] = text[i];
    to[length] = 0;
    dk_pool_used += length + 1U;
    return to;
}

static int dk_put(u32 size, int x, int y, const char *text, u32 length, u32 colour, u32 back) {
    struct dk_op *op = dk_new();
    int width = dk_width(size, text, length);
    *op = (struct dk_op){text, colour, back, (short)x, (short)y, (short)width, 0, (u16)length,
                             DK_WORDS, (u8)size};
    return x + width;
}

static int dk_word(u32 size, int x, int y, const char *text, u32 colour, u32 back) {
    return dk_put(size, x, y, text, (u32)string_length(text), colour, back);
}

/* One line, no wider than room. A name that is too long loses its middle, as
 * the end is what tells two discs of a game apart. Returns its width. */
static int dk_line(u32 size, int x, int y, const char *text, int room, u32 colour, u32 back) {
    u32 length = (u32)string_length(text);
    if (dk_width(size, text, length) <= room) {
        (void)dk_put(size, x, y, text, length, colour, back);
        return dk_width(size, text, length);
    }
    int dots = dk_width(size, "...", 3U);
    u32 tail = length < 9U ? length / 3U : 9U;
    int end = dk_width(size, text + length - tail, tail);
    u32 head = 0U;
    int width = 0;
    while (head + tail < length) {
        int advance = dk_advance(size, (u8)text[head]);
        if (width + advance + dots + end > room) break;
        width += advance;
        head++;
    }
    while (head && text[head - 1U] == ' ') width -= dk_advance(size, ' '), head--;
    (void)dk_put(size, x, y, text, head, colour, back);
    (void)dk_put(size, x + width, y, "...", 3U, colour, back);
    (void)dk_put(size, x + width + dots, y, text + length - tail, tail, colour, back);
    return width + dots + end;
}

#define DK_LINES 4U
struct dk_fit {
    u32 size, lines;
    u16 from[DK_LINES], length[DK_LINES];
    int cut; /* text is left over */
};

/* Breaks text into lines of this width. 0: it does not go into most lines
 * without breaking inside a word. */
static __attribute__((noinline)) int dk_wrap(struct dk_fit *fit, const char *text, u32 size,
                                                 int room, u32 most, int split) {
    u32 at = 0U, length = (u32)string_length(text);
    fit->size = size;
    fit->lines = 0U;
    fit->cut = 0;
    while (at < length && fit->lines < most) {
        u32 end = at, space = 0U;
        int width = 0;
        while (end < length) {
            int advance = dk_advance(size, (u8)text[end]);
            if (width + advance > room) break;
            width += advance;
            if (text[end] == ' ') space = end;
            else if (text[end] == '-' || text[end] == '_') space = end + 1U;
            end++;
        }
        if (end < length && text[end] != ' ') {
            if (space > at) end = space;
            else if (!split) return 0;
        }
        if (end == at) return 0;
        fit->from[fit->lines] = (u16)at;
        fit->length[fit->lines] = (u16)(end - at);
        fit->lines++;
        at = end;
        while (at < length && text[at] == ' ') at++;
    }
    fit->cut = at < length;
    return !fit->cut;
}

/* The largest size, from M down, in which all of the text stands in the box; else
 * S, cut. lines 0: not even one line stands there. */
static void dk_fit(struct dk_fit *fit, const char *text, int room, int height) {
    fit->lines = 0U;
    for (u32 size = DK_M; size <= DK_S; size++) {
        u32 pitch = dk_cap[size] * 3U / 2U;
        u32 most = ((u32)height + pitch - dk_cap[size]) / pitch;
        if (most > DK_LINES) most = DK_LINES;
        if (!most) continue;
        if (dk_wrap(fit, text, size, room, most, size == DK_S)) return;
    }
}

/* ---- drawing ---- */

#pragma clang attribute pop
/* Rows of up to sixteen dots, the leftmost the highest bit, each dot a square. */
static __attribute__((noinline)) void dk_dots(int x, int y, u32 bits, int wide, int dot,
                                              u32 colour) {
    for (int column = 0; column < wide; column++) {
        if (!(bits >> (wide - 1 - column) & 1U)) continue;
        for (int at = y < 0 ? 0 : y; at < y + dot && at < DK_STRIP; at++) {
            for (int px = x + column * dot; px < x + (column + 1) * dot; px++)
                if ((u32)px < DK_W) dk_strip[at * DK_W + px] = colour;
        }
    }
}

static void dk_glyph_rows(const struct dk_op *op, u32 top) {
    const u8 *text = (const u8 *)op->text;
    int x = op->x, scale = dk_scale[op->size], y0 = op->y - (int)top;
    for (u32 i = 0U; i < op->length; i++) {
        u8 c = text[i];
        if (language_byte((char)c)) {
            static u32 lead;
            if (c < 0x20U && c > menu_glyphs[0]) {
                lead = c - menu_glyphs[0];
            } else if (c < 0x20U) { /* the first row is the mark's */
                const u8 *dots = menu_glyphs + 1U + (c - 1U) * 8U;
                for (int row = 0; row < 8; row++)
                    dk_dots(x, y0 + (row - 1) * scale, dots[row], 5, scale, op->colour);
            } else if (lead) {
                u32 glyph = (lead - 1U) * 128U + (c - 0x80U);
                int dot = scale - 1;
                lead = 0U;
                if (glyph < menu_wide_glyphs) {
                    const u8 *dots = menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U;
                    for (int row = 0; row < 12; row++) {
                        /* The file's row has its leftmost dot lowest. */
                        u32 low = (u32)(dots[row * 2] | dots[row * 2 + 1] << 8);
                        for (int column = 0; column < 12; column++)
                            if (low >> (11 - column) & 1U)
                                dk_dots(x + column * dot, y0 + row * dot, 1U, 1, dot,
                                        op->colour);
                    }
                }
            }
        } else {
            const struct glyph *glyph = find_glyph((char)c == '<' ? '>' : (char)c);
            for (int row = 0; row < 7; row++) {
                u32 bits = glyph->row[row];
                /* The plain menu has no "<" and no "_": ">" turned round, and a line. */
                if (c == '<')
                    bits = (bits & 1U) << 4 | (bits & 2U) << 2 | (bits & 4U) |
                           (bits & 8U) >> 2 | (bits & 16U) >> 4;
                else if (c == '_')
                    bits = row == 6 ? 31U : 0U;
                dk_dots(x, y0 + row * scale, bits, 5, scale, op->colour);
            }
            /* A small letter stands for a capital with a mark over it. */
            if ((u32)c - 'a' < sizeof(font_mark))
                dk_dots(x, y0 - scale, font_mark[c - 'a'], 5, scale, op->colour);
        }
        x += dk_advance(op->size, c);
    }
}

static __attribute__((noinline)) void dk_strip_draw(u32 top) {
    for (u32 i = 0U; i < dk_op_count; i++) {
        const struct dk_op *op = &dk_op[i];
        if (op->kind == DK_BOX) {
            int from = op->y - (int)top, to = from + op->h;
            if (from < 0) from = 0;
            if (to > DK_STRIP) to = DK_STRIP;
            int left = op->x < 0 ? 0 : op->x;
            int right = op->x + op->w > DK_W ? DK_W : op->x + op->w;
            for (int y = from; y < to; y++)
                for (int x = left; x < right; x++)
                    dk_strip[y * DK_W + x] = op->colour;
        } else if (op->kind == DK_PIXELS) {
            const u32 *pixel = (const u32 *)op->text;
            for (int y = 0; y < DK_STRIP; y++) {
                int row = y + (int)top - op->y;
                if (row < 0 || row >= op->h) continue;
                for (int x = 0; x < op->w; x++)
                    if ((u32)(op->x + x) < DK_W)
                        dk_strip[y * DK_W + op->x + x] = pixel[row * op->w + x];
            }
        } else {
            /* Marks stand above the capitals. */
            int cap = dk_cap[op->size];
            if (op->y + cap * 3 / 2 > (int)top && op->y - cap / 2 < (int)top + DK_STRIP)
                dk_glyph_rows(op, top);
        }
    }
}

#pragma clang attribute push(__attribute__((minsize)), apply_to = function)
/* What a strip will hold, as one number. */
static __attribute__((noinline)) u32 dk_sum(u32 top) {
    u32 sum = 2166136261U;
#define DK_MIX(v) (sum = (sum ^ (u32)(v)) * 16777619U)
    for (u32 i = 0U; i < dk_op_count; i++) {
        const struct dk_op *op = &dk_op[i];
        int cap = op->kind != DK_WORDS ? 0 : dk_cap[op->size];
        int low = op->y - cap / 2;
        int high = op->kind != DK_WORDS ? op->y + op->h : op->y + cap * 3 / 2;
        if (high <= (int)top || low >= (int)top + DK_STRIP) continue;
        DK_MIX((u32)(u16)op->x | (u32)(u16)op->y << 16);
        DK_MIX((u32)(u16)op->w | (u32)(u16)op->h << 16);
        DK_MIX(op->colour);
        DK_MIX(op->back ^ (u32)op->size << 24);
        for (u32 n = 0U; n < op->length; n++) DK_MIX((u8)op->text[n]);
    }
#undef DK_MIX
    return sum ? sum : 1U;
}

/* ---- pictures ---- */

static struct dk_slot *dk_slot_of(u32 item) {
    for (u32 i = 0U; i < DK_SLOTS; i++)
        if (dk_slot[i].item == item + 1U) return &dk_slot[i];
    return 0;
}

/* The game on this row whose picture a square shows, or ITEM_NONE. */
static u32 dk_game(u32 row) {
    u32 item = item_on_row(row);
    return view_takes_pictures() && item < ITEM_MEDIA ? item : ITEM_NONE;
}

/* A game in the row whose picture has not been read: the chosen one first. */
static u32 dk_wanted(void) {
    u32 count = current_count();
    if (!dk_drawn || !view_takes_pictures() || view == VIEW_ADD || selection >= count)
        return ITEM_NONE;
    for (u32 i = 0U; i <= DK_ACROSS; i++) {
        u32 row = i ? dk_first + i - 1U : selection, item;
        if (row >= count) continue;
        item = dk_game(row);
        if (item != ITEM_NONE && !dk_slot_of(item)) return item;
    }
    return ITEM_NONE;
}

/* One picture from the card, shrunk into a square by averaging. */
static __attribute__((noinline, minsize)) void dk_load(u32 item) {
    struct dk_slot *slot = &dk_slot[0];
    u32 w = 0U, h = 0U, to_w = DK_TILE, to_h = DK_TILE;
    for (u32 i = 1U; i < DK_SLOTS; i++)
        if (dk_slot[i].used < slot->used) slot = &dk_slot[i];
    slot->item = item + 1U;
    slot->used = slot->serial = ++dk_stamp;
    slot->width = slot->height = 0U;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 4U || h < 4U) return;
    art_draw(dk_large, w, picture_blocks, w, h);
    if (w >= h) to_h = h * DK_TILE / w;
    else to_w = w * DK_TILE / h;
    if (!to_w || !to_h) return;
    for (u32 y = 0U; y < to_h; y++) {
        u32 top = y * h / to_h, end = (y + 1U) * h / to_h;
        if (end <= top) end = top + 1U;
        for (u32 x = 0U; x < to_w; x++) {
            u32 left = x * w / to_w, right = (x + 1U) * w / to_w, r = 0U, g = 0U, b = 0U, n = 0U;
            if (right <= left) right = left + 1U;
            for (u32 v = top; v < end; v++)
                for (u32 u = left; u < right; u++, n++) {
                    u32 value = dk_large[v * w + u];
                    r += value >> 16 & 255U, g += value >> 8 & 255U, b += value & 255U;
                }
            slot->pixel[y * to_w + x] = r / n << 16 | g / n << 8 | b / n;
        }
    }
    slot->width = (u16)to_w, slot->height = (u16)to_h;
}

/* ---- the parts of a frame ---- */

static void dk_text_middle(u32 size, int x, int y, int width, const char *text, u32 colour,
                           u32 back) {
    int across = dk_width(size, text, (u32)string_length(text));
    if (across > width) across = width;
    (void)dk_line(size, x + (width - across) / 2, y, text, width, colour, back);
}

/* A setting's or a fact's row is "LABEL VALUE" in one string. */
static const char *dk_value(u32 item, char *label, u32 room, int *changes) {
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                       : info_text[node->target];
    u64 size = string_length(node->label);
    if (!text[0] || size >= string_length(text) || size >= room) return 0;
    for (u64 i = 0U; i < size; i++) label[i] = node->label[i];
    label[size] = 0;
    *changes = node->kind == MENU_KIND_SETTING;
    text += size;
    while (*text == ' ') text++;
    return text;
}

/* Words in the middle of a box, wrapped. 0: not all of them stand there. */
static int dk_square_words(const char *text, int x, int y, int w, int h, u32 ink, u32 back) {
    struct dk_fit fit;
    int cap, pitch, top;
    dk_fit(&fit, text, w, h);
    if (!fit.lines) return 0;
    cap = dk_cap[fit.size], pitch = cap * 3 / 2;
    top = y + (h - (cap + (int)(fit.lines - 1U) * pitch)) / 2;
    for (u32 i = 0U; i < fit.lines; i++, top += pitch) {
        const char *line = text + fit.from[i];
        u32 length = fit.length[i];
        if (fit.cut && i + 1U == fit.lines) length = (u32)string_length(line);
        dk_text_middle(fit.size, x, top, w, dk_keep(line, length), ink, back);
    }
    return !fit.cut;
}

/* A small arrow head of bars, pointing up or down. */
static void dk_chevron(int x, int y, int down, u32 colour) {
    for (int i = 0; i < 6; i++) {
        int row = y + (down ? 5 - i : i) * 2;
        dk_box(x - 2 - i * 3, row, 4, 2, colour);
        dk_box(x - 2 + i * 3, row, 4, 2, colour);
    }
}

static int dk_favorite(u32 row) {
    if (view == VIEW_ADD) return add_row_is_member(row);
    return view != VIEW_FAVORITES && is_item_favorite(item_on_row(row));
}

/* One square. 0: it does not show the row's whole name. */
static int dk_square(u32 row, int x) {
    u32 item = item_on_row(row), game = dk_game(row);
    const char *name = item_name(item), *value;
    int lit = row == selection, changes = 0, whole = 0;
    int muted = view == VIEW_MENU && row_is_muted(row);
    u32 back = lit ? DK_WHITE : DK_FACE, ink = muted ? DK_FAINT : lit ? DK_BLACK : DK_TEXT;
    struct dk_slot *slot = game != ITEM_NONE ? dk_slot_of(game) : 0;
    char label[64];
    dk_box(x, DK_TOP, DK_TILE, DK_TILE, back);
    if (!name) return 1;
    value = dk_value(item, label, sizeof(label), &changes);
    if (slot && slot->width) {
        dk_pixels(x + (DK_TILE - slot->width) / 2, DK_TOP + (DK_TILE - slot->height) / 2, slot);
        if (lit) { /* a white frame over the picture's edge */
            dk_box(x, DK_TOP, DK_TILE, 6, DK_WHITE);
            dk_box(x, DK_TOP + DK_TILE - 6, DK_TILE, 6, DK_WHITE);
            dk_box(x, DK_TOP, 6, DK_TILE, DK_WHITE);
            dk_box(x + DK_TILE - 6, DK_TOP, 6, DK_TILE, DK_WHITE);
        }
        slot->used = ++dk_stamp;
    } else if (value) {
        int middle = x + DK_TILE / 2;
        (void)dk_square_words(dk_keep(label, (u32)string_length(label)), x + 8, DK_TOP + 6,
                              DK_TILE - 16, 46, ink, back);
        if (changes) {
            dk_chevron(middle, DK_TOP + 60, 0, ink);
            dk_chevron(middle, DK_TOP + 130, 1, ink);
        }
        whole = dk_square_words(value, x + 4, DK_TOP + 76, DK_TILE - 8, 48, ink, back);
    } else {
        whole = dk_square_words(name, x + 4, DK_TOP + 10, DK_TILE - 8, DK_TILE - 20, ink, back);
    }
    if (dk_favorite(row)) dk_box(x + DK_TILE - 18, DK_TOP + 8, 10, 10, ink);
    return value ? 1 : whole;
}

static void dk_row(void) {
    u32 count = current_count();
    int whole = 1;
    if (!count) {
        if (view != VIEW_MENU)
            dk_text_middle(DK_M, 0, DK_NAME_Y, DK_W, menu_word[WORD_LOADING], DK_TEXT, DK_BLACK);
        return;
    }
    if (selection >= count) return;
    if (selection < dk_first) dk_first = selection;
    if (selection >= dk_first + DK_ACROSS) dk_first = selection - DK_ACROSS + 1U;
    if (count <= DK_ACROSS) dk_first = 0U;
    else if (dk_first > count - DK_ACROSS) dk_first = count - DK_ACROSS;
    /* One more on each side, so that it shows that the row goes on. */
    for (int i = -1; i <= (int)DK_ACROSS; i++) {
        int row = (int)dk_first + i;
        if (row < 0 || row >= (int)count) continue;
        int all = dk_square((u32)row, DK_X0 + i * DK_STEP);
        if ((u32)row == selection) whole = all;
    }
    const char *name = item_name(item_on_row(selection)), *note = selected_note();
    if (name && !whole)
        dk_text_middle(DK_L, 24, DK_NAME_Y, DK_W - 48, name, DK_WHITE, DK_BLACK);
    if (note) dk_text_middle(DK_S, 24, DK_NAME_Y + 54, DK_W - 48, note, DK_QUIET, DK_BLACK);
    struct look_lines told;
    if (!note && look_lines(&told, 0)) {
        dk_text_middle(DK_S, 24, DK_NAME_Y + 54, DK_W - 48,
                       dk_keep(told.who, (u32)string_length(told.who)), DK_QUIET, DK_BLACK);
        dk_text_middle(DK_S, 24, DK_NAME_Y + 80, DK_W - 48,
                       dk_keep(told.what, (u32)string_length(told.what)), DK_QUIET, DK_BLACK);
    }
}

/* The Start page of a game or a system: its emulator and its power. */
static void dk_choices(void) {
    const char *name = item_name(choices.item), *note = choices_note();
    if (name) dk_text_middle(DK_L, 24, 70, DK_W - 48, name, DK_WHITE, DK_BLACK);
    for (u32 row = 0U; row < current_count(); row++) {
        int top = 130 + (int)row * 126, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 back = lit ? DK_WHITE : DK_FACE;
        u32 ink = fixed ? DK_FAINT : lit ? DK_BLACK : DK_TEXT;
        const char *value = row ? choices_power_text() : choices_core_text();
        dk_box(120, top, 480, 112, back);
        dk_text_middle(DK_S, 130, top + 16, 460, menu_word[row ? WORD_POWER : WORD_EMULATOR], ink,
                       back);
        dk_text_middle(DK_L, 170, top + 54, 380, dk_keep(value, (u32)string_length(value)), ink,
                       back);
        if (!fixed) {
            (void)dk_word(DK_L, 136, top + 54, "<", ink, back);
            (void)dk_word(DK_L, 566, top + 54, ">", ink, back);
        }
    }
    if (note) dk_text_middle(DK_S, 24, 394, DK_W - 48, note, DK_QUIET, DK_BLACK);
}

/* Typing: what was typed, the best match, and the keys, ten across. */
static void dk_typing(void) {
    char text[SEARCH_MAX + 2U];
    u32 length = 0U;
    const char *match = search_count ? item_name(item_on_row(0U)) : 0;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    dk_text_middle(DK_L, 24, 70, DK_W - 48, dk_keep(text, length), DK_WHITE, DK_BLACK);
    if (!search_count)
        match = menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT];
    if (match) dk_text_middle(DK_M, 24, 132, DK_W - 48, match, DK_QUIET, DK_BLACK);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = (int)search_key_column(key) * 66 + 30, y = 186 + (int)search_key_row(key) * 56;
        int width = wide ? 132 : 66;
        u32 back = lit ? DK_WHITE : DK_FACE, ink = lit ? DK_BLACK : DK_TEXT;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE]
                                : dk_keep(letter, 1U);
        dk_box(x + 3, y + 3, width - 6, 50, back);
        dk_text_middle(wide ? DK_S : DK_M, x + 3, y + (wide ? 20 : 17), width - 6, word, ink,
                       back);
    }
}

/* A button in a white square, then what it does. */
static int dk_hint(int x, const char *button, const char *word) {
    int wide = dk_width(DK_S, button, (u32)string_length(button)) + 12;
    if (wide < 26) wide = 26;
    dk_box(x, DK_HINT_Y, wide, 27, bird_key_fill(button, DK_WHITE));
    (void)dk_word(DK_S, x + 6, DK_HINT_Y + 5, bird_key_mark(button), bird_key_ink(button, DK_BLACK),
                  bird_key_fill(button, DK_WHITE));
    bird_key_over(button, x + wide / 2, DK_HINT_Y + 13, 24, bird_key_ink(button, DK_BLACK), dk_box);
    x += wide + 7;
    x = dk_word(DK_S, x, DK_HINT_Y + 5, word, DK_TEXT, DK_BLACK);
    return x + 18;
}

/* Up and Down, as two arrows side by side, then what they do. */
static void dk_arrows(int x, const char *word) {
    dk_chevron(x + 16, DK_HINT_Y + 8, 0, DK_WHITE);
    dk_chevron(x + 50, DK_HINT_Y + 8, 1, DK_WHITE);
    (void)dk_word(DK_S, x + 76, DK_HINT_Y + 5, word, DK_TEXT, DK_BLACK);
}

static void dk_footer(void) {
    int x = 24, confirm = pending_replacement == PENDING_REPLACEMENT_CONFIRM;
    const char *action;
    /* A question is never hidden. */
    if (!dk_hints && !confirm) return;
    if (confirm) {
        x = dk_hint(x, "A", menu_word[WORD_REPLACE]);
        (void)dk_hint(x, "B", menu_word[WORD_KEEP]);
        return;
    }
    action = selected_action();
    if (action) x = dk_hint(x, "A", action);
    if (view != VIEW_MENU || menu_page) x = dk_hint(x, "B", menu_word[WORD_BACK]);
    if (selected_can_be_favorite())
        x = dk_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE) x = dk_hint(x, "X", menu_word[WORD_RANDOM]);
    if (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
        dk_arrows(x, menu_word[WORD_CHANGE]);
    } else if (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) {
        dk_arrows(x, "A-Z");
    }
}

/* Where you are, below the home page; the battery always. */
static void dk_header(void) {
    char text[24];
    u32 length, count = current_count();
    int end = 696;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        if (charging_state == 1) text[length++] = '+';
        end -= dk_width(DK_S, text, length);
        (void)dk_put(DK_S, end, 24, dk_keep(text, length), length,
                     charging_state == 1 ? 0x6fd97bU : battery_percent <= 15 ? 0xff6a5cU
                                                                             : DK_QUIET,
                     DK_BLACK);
        end -= 24;
    }
    end = draw_bar_marks(dk_box, end + 8, 27, DK_QUIET) - 16;
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        int x = dk_word(DK_S, DK_X0, 24,
                        menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                      ? WORD_REPLACE : WORD_QUEUED], DK_WHITE, DK_BLACK);
        (void)dk_line(DK_S, x + 14, 24, pending_launch_name(&pending_launch), end - x - 14,
                      DK_WHITE, DK_BLACK);
        return;
    }
    if (view == VIEW_CHOICES || (view == VIEW_MENU && !menu_page)) return;
    const char *title = view == VIEW_SEARCH ? menu_node[view_node()].label
                        : view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label();
    if (count > DK_ACROSS && selection < count &&
        !(view == VIEW_SEARCH && selection == SEARCH_KEYS)) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
        end -= dk_width(DK_S, text, length);
        (void)dk_put(DK_S, end, 24, dk_keep(text, length), length, DK_QUIET, DK_BLACK);
        end -= 24;
    }
    if (title) (void)dk_line(DK_S, DK_X0, 24, title, end - DK_X0, DK_QUIET, DK_BLACK);
}

static __attribute__((noinline)) void dk_frame(void) {
    dk_op_count = 0U;
    dk_pool_used = 0U;
    dk_box(0, 0, DK_W, DK_H, DK_BLACK);
    dk_header();
    if (view == VIEW_CHOICES) dk_choices();
    else if (view == VIEW_SEARCH && selection == SEARCH_KEYS) dk_typing();
    else dk_row();
    dk_footer();
    for (u32 strip = 0U; strip < DK_STRIPS; strip++) {
        u32 top = strip * DK_STRIP, sum = dk_sum(top);
        if (sum == dk_shown[strip]) continue;
        dk_shown[strip] = sum;
        dk_strip_draw(top);
        volatile u64 *to = (volatile u64 *)(fb + (u64)top * RG34XX_FB_STRIDE);
        const u64 *from = (const u64 *)dk_strip;
        for (u32 i = 0U; i < DK_STRIP * DK_W / 2U; i++) to[i] = from[i];
        BIRD_PROFILE_RECTANGLE(0, (int)top, DK_W, DK_STRIP);
    }
    framebuffer_barrier();
}

/* ---- what the launcher calls ---- */

static int look_frame(void) {
    if (!look_screen()) return 0;
    /* Another card catalogue: the same numbers are other games. */
    if (catalog.pool != dk_library)
        for (u32 i = 0U; i < DK_SLOTS; i++) dk_slot[i].item = dk_slot[i].used = 0U;
    dk_library = catalog.pool;
    dk_frame();
    dk_drawn = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Black, until there is something to choose. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    for (u32 i = 0U; i < DK_STRIPS; i++) dk_shown[i] = 0U;
    if (input_fd >= 0) return 1; /* the whole row follows at once */
    dk_op_count = 0U;
    dk_box(0, 0, DK_W, DK_H, DK_BLACK);
    for (u32 strip = 0U; strip < DK_STRIPS; strip++) {
        dk_strip_draw(strip * DK_STRIP);
        volatile u64 *to = (volatile u64 *)(fb + (u64)strip * DK_STRIP * RG34XX_FB_STRIDE);
        const u64 *from = (const u64 *)dk_strip;
        for (u32 i = 0U; i < DK_STRIP * DK_W / 2U; i++) to[i] = from[i];
    }
    framebuffer_barrier();
    pending_render_invalid = 0U;
    return 1;
}

/* Left and Right go along the row, L1 and R1 a row's worth. Up and Down change
 * a setting (look_press), jump letters among games, and else go along the row
 * too, so that no press goes unanswered. */
static int look_move(u32 code, int *direction, u32 *steps) {
    if (!look_screen()) return 0;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
        *steps = current_count() ? 1U : 0U;
        return 1;
    }
    if (code == H700_BTN_TL || code == H700_BTN_TR) {
        *direction = code == H700_BTN_TL ? -1 : 1;
        *steps = current_count() ? DK_ACROSS : 0U;
        return 1;
    }
    if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) return 0;
    if (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) return 0;
    *direction = code == BTN_DPAD_UP ? -1 : 1;
    *steps = view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES ? letter_steps(*direction)
             : current_count() ? 1U : 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if ((code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) || view != VIEW_MENU ||
        selected_kind() != MENU_KIND_SETTING)
        return 0;
    chime(CHIME_VALUE);
    change_setting(code == BTN_DPAD_UP ? 1 : -1);
    *redraw = 1;
    return 1;
}

static int dk_held(void) {
    u64 held[12] = {0};
    u64 any = 0U;
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) < 0) return 0;
    for (u32 i = 0U; i < 12U; i++) any |= held[i];
    return any != 0U;
}

/* A button went down or up: hints wait for it to stay down, and leave with it. */
static void look_input(void) {
    if (!dk_held()) {
        dk_hold_ms = 0U;
        if (dk_hints) {
            dk_hints = 0;
            if (dk_drawn) dk_frame();
        }
    } else if (!dk_hints && !dk_hold_ms) {
        dk_hold_ms = boot_ms() + DK_HOLD_MS;
    }
}

/* Pictures wait for applications: nothing is read for the look before. */
static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = (u64)-1, wait;
    if (menu_dim_level || saver) return timeout_ms; /* as look_service */
    if (dk_hold_ms) due = dk_hold_ms;
    if (storage_ready && (dk_wanted() != ITEM_NONE || look_about_due())) {
        if (dk_apps) due = now;
        else if ((!dk_check_end_ms || now < dk_check_end_ms) && dk_check_ms < due)
            due = dk_check_ms;
    }
    if (due == (u64)-1) return timeout_ms;
    wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    u32 item;
    if (menu_dim_level || saver) return;
    if (dk_hold_ms && now >= dk_hold_ms) {
        dk_hold_ms = 0U;
        if (dk_held() && dk_drawn) {
            dk_hints = 1;
            dk_frame();
        }
    }
    if (!storage_ready || ((item = dk_wanted()) == ITEM_NONE && !look_about_due())) return;
    if (!dk_apps) {
        long fd;
        if (now < dk_check_ms) return;
        dk_check_ms = now + DK_CHECK_MS;
        if (!dk_check_end_ms) dk_check_end_ms = now + DK_CHECK_END_MS;
        fd = fixed_open(DK_MARKER, O_RDONLY);
        if (fd < 0) return;
        sys_close((int)fd);
        dk_apps = 1;
    }
    if (item != ITEM_NONE) dk_load(item);
    else look_read_about();
    dk_frame();
}

#pragma clang attribute pop

/* For counting a whole frame's cost (tools/look/film.c). */
static void dk_redraw(void) {
    for (u32 i = 0U; i < DK_STRIPS; i++) dk_shown[i] = 0U;
    dk_frame();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    const struct { int x, y, w, h; } at = {120, 60, 480, 360};
    u32 ops = dk_op_count, pool = dk_pool_used;
    dk_box(at.x, at.y, at.w, at.h, DK_FACE);
    dk_box(at.x + 3, at.y + 3, at.w - 6, at.h - 6, DK_BLACK);
    (void)dk_word(DK_M, at.x + 28, at.y + 24, v->title, DK_WHITE, DK_BLACK);
    if (v->battery[0])
        (void)dk_word(DK_S, at.x + at.w - 28 - dk_width(DK_S, v->battery, (u32)string_length(v->battery)),
                      at.y + 28, v->battery, DK_QUIET, DK_BLACK);
    for (int i = 0; i < v->count; i++) {
        int pitch = v->count > 5 ? 44 : 50, y = at.y + 62 + i * pitch, lit = i == v->at;
        u32 back = lit ? DK_WHITE : DK_FACE, ink = lit ? DK_BLACK : DK_TEXT;
        dk_box(at.x + 16, y, at.w - 32, pitch - 6, back);
        (void)dk_word(DK_M, at.x + 32, y + 12, v->label[i], ink, back);
        if (i == v->light) {
            int width = dk_width(DK_M, v->value, (u32)string_length(v->value)), end = at.x + at.w - 56;
            (void)dk_word(DK_M, end - width, y + 12, v->value, ink, back);
            (void)dk_word(DK_M, end - width - 24, y + 12, "<", ink, back);
            (void)dk_word(DK_M, end + 8, y + 12, ">", ink, back);
        }
    }
    (void)dk_word(DK_S, at.x + 28, at.y + at.h - 30, "A", DK_WHITE, DK_BLACK);
    (void)dk_word(DK_S, at.x + 52, at.y + at.h - 30, v->open, DK_QUIET, DK_BLACK);
    (void)dk_word(DK_S, at.x + 180, at.y + at.h - 30, "B", DK_WHITE, DK_BLACK);
    (void)dk_word(DK_S, at.x + 204, at.y + at.h - 30, v->back, DK_QUIET, DK_BLACK);
    for (int top = 0; top < DK_H; top += DK_STRIP) {
        if (top + DK_STRIP <= at.y || top >= at.y + at.h) continue;
        dk_strip_draw((u32)top);
        for (int y = top; y < top + DK_STRIP; y++) {
            if (y < at.y || y >= at.y + at.h) continue;
            volatile u32 *to = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
            for (int x = at.x; x < at.x + at.w; x++) to[x] = dk_strip[(y - top) * DK_W + x];
        }
    }
    dk_op_count = ops, dk_pool_used = pool;
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    dk_op_count = 0U;
    dk_box(0, 0, DK_W, DK_H, DK_BLACK);
    dk_text_middle(DK_L, 0, 210, DK_W, goodbye_word, 0xffffffU, DK_BLACK);
    for (u32 strip = 0U; strip < DK_STRIPS; strip++) {
        dk_strip_draw(strip * DK_STRIP);
        volatile u64 *to = (volatile u64 *)(fb + (u64)strip * DK_STRIP * RG34XX_FB_STRIDE);
        const u64 *from = (const u64 *)dk_strip;
        for (u32 i = 0U; i < DK_STRIP * DK_W / 2U; i++) to[i] = from[i];
    }
}
#endif
