/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Shrike: the menu as an action anime (apps/shrike/README.md). The chosen row
 * slams in on a slanted slash in huge leaning letters, and a swordswoman of the
 * open anime Morevna, or her friend Ivan, stands for where you are.
 * Deep violet ink, acid lime, white. Built only as a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: this file only draws. A press changes the
 * words at once; what follows is a few frames of the same words settling, and a
 * new press starts them again. Nothing flashes: only shapes move, and the pose
 * changes at most three times a second. At rest nothing wakes. The letters'
 * fitting is Condor's. Part of bird-launcher.c. */

#include "assets.generated.h"

#define SHRIKE_W 720
#define SHRIKE_H 480
#define SHRIKE_INK 0x160b2bU
#define SHRIKE_SLATE 0x2f2055U  /* the halftone and speed lines */
#define SHRIKE_PAPER 0xfffaeaU
#define SHRIKE_LIME 0xc6ff1fU
#define SHRIKE_SOFT 0xcfc6e8U   /* rows around the chosen one */
#define SHRIKE_FAINT 0x8577b0U  /* a row that does nothing */
#define SHRIKE_FRAME_MS 24U
#define SHRIKE_STEPS 4U         /* frames of a movement, the last at rest */
#define SHRIKE_POSE_MS 340U     /* a pose stays this long: under 3 changes a second */
#define SHRIKE_TEXT 392         /* the list's letters stay left of this */
#ifndef SHRIKE_MOVES       /* 0: nothing moves, for measuring against */
#define SHRIKE_MOVES 1
#endif

static u32 shrike_buffer[SHRIKE_W * SHRIKE_H] __attribute__((aligned(16)));
static u32 shrike_step = SHRIKE_STEPS - 1U, shrike_key, shrike_page;
static u32 shrike_pose_shown, shrike_pose_wanted, shrike_page_move;
static u64 shrike_next_ms, shrike_pose_ms;
static const short shrike_row_in[SHRIKE_STEPS] = {44, -12, 4, 0};
static const short shrike_hero_in[SHRIKE_STEPS] = {104, 30, -8, 0};

static __attribute__((noinline, minsize)) u32 letter_steps(int direction);

/* ---- shapes ---- */

static u32 shrike_mix(u32 under, u32 over, u32 part) { /* part of 256 */
    u32 rb = ((under & 0xff00ffU) * (256U - part) + (over & 0xff00ffU) * part) >> 8;
    u32 g = ((under & 0x00ff00U) * (256U - part) + (over & 0x00ff00U) * part) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void shrike_span(int y, int left, int right, u32 colour) { /* left, right: 1/256 pixels */
    u32 *row = shrike_buffer + y * SHRIKE_W;
    if (left < 0) left = 0;
    if (right > SHRIKE_W << 8) right = SHRIKE_W << 8;
    if (left >= right) return;
    int from = (left + 255) >> 8, to = right >> 8;
    if (left & 255 && from <= to) row[from - 1] = shrike_mix(row[from - 1], colour, 256U - (left & 255));
    for (int x = from; x < to; x++) row[x] = colour;
    if (right & 255 && to >= from) row[to] = shrike_mix(row[to], colour, right & 255);
}

/* Rows top to bottom; each side goes in a straight line from its first x to its
 * second. */
static __attribute__((noinline)) void shrike_quad(int top, int bottom, int left, int left_end,
                                                  int right, int right_end, u32 colour) {
    int rows = bottom - top;
    for (int y = top < 0 ? 0 : top; y < bottom && y < SHRIKE_H; y++) {
        int i = y - top;
        shrike_span(y, (left << 8) + ((left_end - left) << 8) * i / rows,
                    (right << 8) + ((right_end - right) << 8) * i / rows, colour);
    }
}

/* A band across, its ends rising or falling: y of its top at x0 and x1. */
static __attribute__((noinline)) void shrike_band(int x0, int y0, int x1, int y1, int height,
                                                  int slant, u32 colour) {
    int low = y0 < y1 ? y0 : y1, high = (y0 > y1 ? y0 : y1) + height;
    for (int y = low < 0 ? 0 : low; y < high && y < SHRIKE_H; y++) {
        int left = x0 << 8, right = ((x1 << 8) - ((slant << 8) * (y - y1) / height));
        /* cut by the top and the bottom edge, both rising the same way */
        if (y1 != y0) {
            int at = (x0 << 8) + ((x1 - x0) << 8) * (y - y0) / (y1 - y0);
            int past = (x0 << 8) + ((x1 - x0) << 8) * (y - height - y0) / (y1 - y0);
            if (y1 < y0) {
                if (at > left) left = at;
                if (past < right) right = past;
            } else {
                if (at < right) right = at;
                if (past > left) left = past;
            }
        }
        shrike_span(y, left, right, colour);
    }
}

/* ---- letters ---- */

static char shrike_pool[1024];
static u32 shrike_pool_used;

/* A byte of a name or a word, as a glyph of this size: how far it goes on, or
 * -1 when the size does not have it. Bytes of a language with letters of its
 * own (bird-launcher.c, draw_language_glyph) are drawn from its dots. */
static int shrike_advance(u32 size, u8 c) {
    if (language_byte((char)c)) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)(shrike_cap[size] / 7U) * 6;
        return (int)(shrike_cap[size] / 7U) * 11;
    }
    if (c < 32U || c > 126U) return (int)shrike_cap[size] / 3;
    int advance = shrike_glyphs[size][c - 32U].advance;
    return advance ? advance : -1;
}

static int shrike_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) {
        int advance = shrike_advance(size, (u8)text[i]);
        if (advance < 0) return 0x7fff; /* does not fit this size */
        width += advance;
    }
    return width;
}

static const char *shrike_keep(const char *text, u32 length) {
    char *to = shrike_pool + shrike_pool_used;
    if (length + 1U > sizeof(shrike_pool) - shrike_pool_used) return "";
    for (u32 i = 0U; i < length; i++) to[i] = text[i];
    to[length] = 0;
    shrike_pool_used += length + 1U;
    return to;
}

/* y is the top of the capitals. Letters blend with what is under them. */
static __attribute__((noinline)) int shrike_put(u32 size, int x, int y_top, const char *text,
                                                u32 length, u32 colour) {
    for (u32 i = 0U; i < length; i++) {
        u8 c = (u8)text[i];
        int advance = shrike_advance(size, c);
        if (language_byte((char)c)) {
            static u32 lead;
            int dot = (int)shrike_cap[size] / 7, wide = 0, tall = 8, first = -1;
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
                    wide = 12, tall = 12, first = 0, dot = (int)shrike_cap[size] / 10;
            }
            for (int row = 0; dots && row < tall; row++) {
                u32 bits = wide == 5 ? dots[row] : (u32)(dots[row * 2] | dots[row * 2 + 1] << 8);
                for (int column = 0; column < wide; column++) {
                    if (!(bits >> (wide - 1 - column) & 1U)) continue;
                    for (int yy = 0; yy < dot; yy++) {
                        int at = y_top + (row + first) * dot + yy;
                        if (at < 0 || at >= SHRIKE_H) continue;
                        for (int dx = 0; dx < dot; dx++) {
                            int px = x + column * dot + dx;
                            if (px >= 0 && px < SHRIKE_W)
                                shrike_buffer[at * SHRIKE_W + px] = colour;
                        }
                    }
                }
            }
        } else if (c >= 32U && c <= 126U) {
            const struct shrike_glyph *glyph = &shrike_glyphs[size][c - 32U];
            int left = x + glyph->left, row = y_top + glyph->top;
            const u8 *ink = shrike_ink + glyph->at;
            u32 count = (u32)glyph->width * glyph->height, column = 0U;
            for (u32 done = 0U; done < count; ink++) {
                u32 run = (u32)(*ink & 15U) + 1U, level = (u32)(*ink >> 4);
                done += run;
                if (!level) {
                    u32 end = column + run;
                    if (end < glyph->width) column = end;
                    else { row += (int)(end / glyph->width); column = end % glyph->width; }
                    continue;
                }
                while (run--) {
                    int px = left + (int)column;
                    if ((u32)row < SHRIKE_H && (u32)px < SHRIKE_W) {
                        u32 *to = &shrike_buffer[row * SHRIKE_W + px];
                        *to = level == 3U ? colour : shrike_mix(*to, colour, level * 85U);
                    }
                    if (++column == glyph->width) column = 0U, row++;
                }
            }
        }
        x += advance > 0 ? advance : 0;
    }
    return x;
}

static int shrike_word(u32 size, int x, int y, const char *text, u32 colour) {
    return shrike_put(size, x, y, text, (u32)string_length(text), colour);
}

static int shrike_length(u32 size, const char *text) {
    return shrike_width(size, text, (u32)string_length(text));
}

/* The size itself, or the next one down that has all the letters. */
static u32 shrike_has(u32 size, const char *text) {
    u32 length = (u32)string_length(text);
    while (size < SHRIKE_S && shrike_width(size, text, length) == 0x7fff) size++;
    return size;
}

/* One line, no wider than room. A name that is too long loses its middle, as
 * the end is what tells two discs of a game apart. Returns its width. */
static int shrike_line(u32 size, int x, int y, const char *text, int room, u32 colour) {
    u32 length = (u32)string_length(text);
    size = shrike_has(size, text);
    if (shrike_width(size, text, length) <= room) {
        (void)shrike_put(size, x, y, text, length, colour);
        return shrike_width(size, text, length);
    }
    int dots = shrike_width(size, "...", 3U);
    u32 tail = length < 9U ? length / 3U : 9U;
    int end = shrike_width(size, text + length - tail, tail);
    u32 head = 0U;
    int width = 0;
    while (head + tail < length) {
        int advance = shrike_advance(size, (u8)text[head]);
        if (width + advance + dots + end > room) break;
        width += advance;
        head++;
    }
    while (head && text[head - 1U] == ' ') width -= shrike_advance(size, ' '), head--;
    (void)shrike_put(size, x, y, text, head, colour);
    (void)shrike_put(size, x + width, y, "...", 3U, colour);
    (void)shrike_put(size, x + width + dots, y, text + length - tail, tail, colour);
    return width + dots + end;
}

#define SHRIKE_LINES 5U
struct shrike_fit {
    u32 size, lines;
    u16 from[SHRIKE_LINES], length[SHRIKE_LINES];
    int cut; /* text is left over */
};

/* Breaks text into lines of this width. 0: it does not go into most lines
 * without breaking inside a word. */
static __attribute__((noinline)) int shrike_wrap(struct shrike_fit *fit, const char *text, u32 size,
                                                 int room, u32 most, int split) {
    u32 at = 0U, length = (u32)string_length(text);
    fit->size = size;
    fit->lines = 0U;
    fit->cut = 0;
    while (at < length && fit->lines < most) {
        u32 end = at, space = 0U;
        int width = 0;
        while (end < length) {
            int advance = shrike_advance(size, (u8)text[end]);
            if (advance < 0) return 0;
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

/* The largest size in which all of the text stands in a box of this size. */
static void shrike_fit(struct shrike_fit *fit, const char *text, int room, int height) {
    for (u32 size = SHRIKE_XL; size <= SHRIKE_M; size++) {
        u32 pitch = shrike_cap[size] * 4U / 3U;
        /* The last line needs the capitals and the marks only. */
        u32 most = ((u32)height + pitch - shrike_cap[size] - shrike_cap[size] / 4U) / pitch;
        if (most > SHRIKE_LINES) most = SHRIKE_LINES;
        if (!most) continue;
        if (shrike_wrap(fit, text, size, room, most, size == SHRIKE_S)) return;
    }
}

/* Draws what shrike_fit chose, in the middle of the box from top, height high. */
static void shrike_block(const struct shrike_fit *fit, const char *text, int x, int top, int height,
                         int room, u32 colour) {
    int cap = shrike_cap[fit->size], pitch = cap * 4 / 3;
    int y = top + (height - (cap + (int)(fit->lines - 1U) * pitch)) / 2;
    for (u32 i = 0U; i < fit->lines; i++, y += pitch) {
        const char *line = text + fit->from[i];
        if (fit->cut && i + 1U == fit->lines) /* all the rest, its middle left out */
            (void)shrike_line(fit->size, x, y, shrike_keep(line, (u32)string_length(line)), room,
                              colour);
        else
            (void)shrike_put(fit->size, x, y, line, fit->length[i], colour);
    }
}

/* A setting's or a fact's row is "LABEL VALUE" in one string. */
static const char *shrike_value(u32 item, char *label, u32 room, int *changes) {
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

/* ---- the scene ---- */

/* The root that is looked at: 0 to 8, in Home's order. */
static u32 shrike_root(void) {
    u32 node = view_node(), place = 0U;
    if (!node && view == VIEW_MENU) {
        u32 item = item_on_row(selection);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = item & ITEM_INDEX;
    }
    while (node && menu_parent(node)) node = menu_parent(node);
    for (u32 i = 1U; i <= node && i < menu_node_count; i++)
        if (!menu_parent(i)) place++;
    return place ? place - 1U : 0U;
}

static u32 shrike_pose_now(void) {
    u32 deep = view != VIEW_MENU ? 2U : menu_page ? 1U : 0U;
    return (shrike_root() + deep) % SHRIKE_POSES;
}

/* A figure in its place, moved dx to the side. */
static void shrike_hero(u32 which, int dx) {
    const struct shrike_pose *pose = &shrike_pose[which];
    const u32 *colour = shrike_colour[which];
    const u8 *art = shrike_art + pose->at;
    u32 count = (u32)pose->width * pose->height, column = 0U;
    int left = pose->left + dx, row = pose->top;
    for (u32 done = 0U; done < count;) {
        u32 byte = *art++, value = byte >> 3, run = (byte & 7U) + 1U;
        if (run == 8U) run += *art++;
        done += run;
        if (!value) {
            u32 end = column + run;
            if (end < pose->width) column = end;
            else { row += (int)(end / pose->width); column = end % pose->width; }
            continue;
        }
        if (run >= 4U) {
            /* Long runs need no per-pixel clip or palette lookup. */
            u32 tone = value == 31U ? SHRIKE_INK : colour[value - 1U];
            typedef u32 shrike_four __attribute__((vector_size(16),aligned(4),may_alias));
            shrike_four fill = {tone,tone,tone,tone};
            while (run) {
                u32 here = pose->width - column < run ? pose->width - column : run;
                if ((u32)row < SHRIKE_H) {
                    int first = left + (int)column, last = first + (int)here;
                    if (first < 0) first = 0;
                    if (last > SHRIKE_W) last = SHRIKE_W;
                    u32 *to = shrike_buffer + row * SHRIKE_W;
                    if (value == 31U) {
                        for (; first < last; first++) to[first] = shrike_mix(to[first], SHRIKE_INK, 128U);
                    } else {
                        for (; first + 4 <= last; first += 4) *(shrike_four *)(to + first) = fill;
                        for (; first < last; first++) to[first] = tone;
                    }
                }
                run -= here;
                column += here;
                if (column == pose->width) column = 0U, row++;
            }
            continue;
        }
        while (run--) {
            int px = left + (int)column;
            if ((u32)row < SHRIKE_H && (u32)px < SHRIKE_W) {
                u32 *to = &shrike_buffer[row * SHRIKE_W + px];
                *to = value == 31U ? shrike_mix(*to, SHRIKE_INK, 128U) : colour[value - 1U];
            }
            if (++column == pose->width) column = 0U, row++;
        }
    }
}

/* Dots that grow towards the slash: the halftone at its edge. */
static void shrike_halftone(void) {
    /* Half-width for the integer disc size and absolute row distance.
     * This is exactly floor(sqrt(size*size/4 - dy*dy)), for 0..11. */
    static const signed char half_width[12][6] = {
        {0, -1, -1, -1, -1, -1},
        {0, -1, -1, -1, -1, -1},
        {1, 0, -1, -1, -1, -1},
        {1, 1, -1, -1, -1, -1},
        {2, 1, 0, -1, -1, -1},
        {2, 2, 1, -1, -1, -1},
        {3, 2, 2, 0, -1, -1},
        {3, 3, 2, 1, -1, -1},
        {4, 3, 3, 2, 0, -1},
        {4, 4, 4, 3, 2, -1},
        {5, 4, 4, 4, 3, 0},
        {5, 5, 5, 4, 3, 2},
    };
    for (int line = 0, y = 6; y < 436; y += 11, line++) {
        int edge = 474 - y * 120 / 480;
        for (int column = 0; column < 12; column++) {
            int cx = edge - 12 - column * 11 - (line & 1) * 5, size = 11 - column;
            for (int dy = -size / 2; dy <= size / 2; dy++) {
                int at = y + dy, half = half_width[size][dy < 0 ? -dy : dy];
                shrike_span(at, (cx - half) << 8, ((cx + half) << 8) + 128, SHRIKE_SLATE);
            }
        }
    }
}

static void shrike_scene(int hero_dx) {
    static const u16 speed[][4] = {{0, 92, 250, 3},  {60, 128, 300, 2}, {0, 190, 140, 2},
                                   {0, 318, 200, 2}, {90, 404, 250, 4}, {0, 420, 160, 2}};
    typedef u32 shrike_four __attribute__((vector_size(16), aligned(4), may_alias));
    shrike_four ink = {SHRIKE_INK, SHRIKE_INK, SHRIKE_INK, SHRIKE_INK};
    for (u32 i = 0U; i < SHRIKE_W * SHRIKE_H; i += 16U) {
        *(shrike_four *)(shrike_buffer + i) = ink;
        *(shrike_four *)(shrike_buffer + i + 4U) = ink;
        *(shrike_four *)(shrike_buffer + i + 8U) = ink;
        *(shrike_four *)(shrike_buffer + i + 12U) = ink;
    }
    for (u32 i = 0U; i < sizeof(speed) / sizeof(speed[0]); i++)
        shrike_quad(speed[i][1], speed[i][1] + speed[i][3], speed[i][0], speed[i][0],
                    speed[i][0] + speed[i][2], speed[i][0] + speed[i][2], SHRIKE_SLATE);
    shrike_halftone();
    shrike_quad(0, SHRIKE_H, 474, 354, 488, 368, SHRIKE_PAPER);
    shrike_quad(0, SHRIKE_H, 496, 376, SHRIKE_W, SHRIKE_W, SHRIKE_LIME);
    shrike_hero(shrike_pose_shown, hero_dx);
}

/* ---- the words ---- */

/* The picture of the chosen game, framed, in front of the hero. */
static void shrike_told(const struct look_lines *told, int right, int y) {
    const char *word[2] = {told->who, told->what};
    for (int i = 0; i < 2 && word[i][0]; i++) {
        const char *kept = shrike_keep(word[i], (u32)string_length(word[i]));
        int w = shrike_length(shrike_has(SHRIKE_S, kept), kept);
        if (w > 300) w = 300;
        shrike_quad(y + i * 26 - 3, y + i * 26 + 22, right - w - 10, right - w - 14, right + 8,
                    right + 4, SHRIKE_INK);
        (void)shrike_line(SHRIKE_S, right - w - 4, y + i * 26, kept, w, SHRIKE_PAPER);
    }
}

static void shrike_picture(int dx) {
    struct look_lines told;
    if (view == VIEW_ADD) return;
    int known = look_lines(&told, 0);
    if (!view_takes_pictures() || !picture_width || picture_item != selected_game()) {
        if (known) shrike_told(&told, 696 + dx, 352);
        return;
    }
    if (known) shrike_told(&told, 696 + dx, 366);
    int width = (int)picture_width, height = (int)picture_height;
    if (height > (known ? 248 : 272)) height = known ? 248 : 272;
    int x = 702 - width + dx, y = (known ? 222 : 270) - height / 2;
    if (x < SHRIKE_TEXT + 16) x = SHRIKE_TEXT + 16;
    if (x + width > SHRIKE_W - 4) return;
    shrike_quad(y - 8, y + height + 8, x - 4, x - 12, x + width + 12, x + width + 4, SHRIKE_INK);
    shrike_quad(y - 4, y + height + 4, x - 3, x - 6, x + width + 6, x + width + 3, SHRIKE_PAPER);
    art_draw(shrike_buffer + y * SHRIKE_W + x, SHRIKE_W, picture_blocks, picture_width,
             (u32)height);
}

/* A row around the chosen one. */
static void shrike_peek(u32 index, int x, int y, u32 size, u32 tone) {
    u32 item = item_on_row(index);
    const char *name = item_name(item), *value;
    /* clear of the white stripe, which leans in lower down */
    int changes, end = 444 - y / 4 < SHRIKE_TEXT ? 444 - y / 4 : SHRIKE_TEXT;
    char label[64];
    if (!name) return;
    if (view == VIEW_MENU && row_is_muted(index)) tone = SHRIKE_FAINT;
    value = shrike_value(item, label, sizeof(label), &changes);
    if (value) {
        int width = shrike_length(shrike_has(size, value), value);
        name = shrike_keep(label, (u32)string_length(label));
        if (width > 150) width = 150;
        (void)shrike_line(size, end - width, y, value, width, SHRIKE_LIME);
        end -= width + 16;
    }
    (void)shrike_line(size, x, y, name, end - x, tone);
}

static int shrike_favorite(u32 index) {
    if (view == VIEW_ADD) return add_row_is_member(index);
    return view != VIEW_FAVORITES && is_item_favorite(item_on_row(index));
}

/* The chosen row, on the slash. */
static void shrike_chosen(int dx) {
    u32 item = item_on_row(selection);
    const char *name = item_name(item), *value, *note = selected_note();
    int changes = 0, muted = view == VIEW_MENU && row_is_muted(selection);
    u32 paper = muted ? SHRIKE_FAINT : SHRIKE_PAPER;
    struct shrike_fit fit;
    char label[64];
    /* two cuts behind the slash, then the slash */
    shrike_band(0, 306, 300 + dx * 2, 290, 6, 4, SHRIKE_LIME);
    shrike_band(0, 196, 456 + dx, 172, 8, 6, SHRIKE_LIME);
    shrike_band(0, 208, 440 + dx, 186, 92, 40, paper);
    if (!name) return;
    if (note) (void)shrike_line(SHRIKE_S, 26, 316, note, SHRIKE_TEXT - 26, SHRIKE_LIME);
    if (shrike_favorite(selection)) /* a lime tag above the slash */
        (void)shrike_word(SHRIKE_S, 30 + dx, 170,
                          view == VIEW_ADD ? "*" : menu_node[MENU_NODE_FAVORITES].label,
                          SHRIKE_LIME);
    value = shrike_value(item, label, sizeof(label), &changes);
    if (value) {
        int arrows = changes ? 36 : 0, x = 24 + dx;
        (void)shrike_line(SHRIKE_S, x, 212, shrike_keep(label, (u32)string_length(label)),
                          SHRIKE_TEXT - 40, SHRIKE_INK);
        if (changes) {
            (void)shrike_word(SHRIKE_L, x, 243, "<", SHRIKE_INK);
            (void)shrike_word(SHRIKE_L, SHRIKE_TEXT - 24 + dx, 243, ">", SHRIKE_INK);
        }
        u32 size = shrike_has(SHRIKE_L, value);
        (void)shrike_line(size, x + arrows, 243, value, SHRIKE_TEXT - 30 - arrows * 2, SHRIKE_INK);
        return;
    }
    shrike_fit(&fit, name, SHRIKE_TEXT - 22, 74);
    shrike_block(&fit, name, 22 + dx, 209, 74, SHRIKE_TEXT - 22, SHRIKE_INK);
}

static void shrike_list(int dx) {
    u32 count = current_count();
    if (!count) {
        if (view != VIEW_MENU) {
            shrike_band(0, 208, 440 + dx, 186, 92, 40, SHRIKE_PAPER);
            (void)shrike_word(SHRIKE_L, 24 + dx, 222, menu_word[WORD_LOADING], SHRIKE_INK);
        }
        return;
    }
    if (selection >= count) return;
    if (selection > 1U) shrike_peek(selection - 2U, 66 + dx / 2, 96, SHRIKE_S, SHRIKE_SOFT);
    if (selection) shrike_peek(selection - 1U, 46 + dx / 2, 134, SHRIKE_M, SHRIKE_SOFT);
    shrike_chosen(dx);
    if (selection + 1U < count)
        shrike_peek(selection + 1U, 30 + dx / 2, 352, SHRIKE_M, SHRIKE_SOFT);
    if (selection + 2U < count)
        shrike_peek(selection + 2U, 16 + dx / 2, 398, SHRIKE_S, SHRIKE_SOFT);
}

static void shrike_keyboard(void) {
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = (int)search_key_column(key) * 72, y = 212 + (int)search_key_row(key) * 54;
        int width = wide ? 144 : 72;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE]
                                : shrike_keep(letter, 1U);
        u32 size = wide ? SHRIKE_S : SHRIKE_M;
        shrike_quad(y + 1, y + 51, x + 10, x + 2, x + width - 2, x + width - 10,
                    lit ? SHRIKE_LIME : SHRIKE_INK);
        (void)shrike_word(size, x + (width - shrike_length(size, word)) / 2,
                          y + (52 - shrike_cap[size]) / 2, word, lit ? SHRIKE_INK : SHRIKE_PAPER);
    }
}

static void shrike_typing(void) {
    char text[SEARCH_MAX + 2U];
    u32 length = 0U;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    /* the keys take the whole screen */
    shrike_quad(0, 434, 0, 0, SHRIKE_W, SHRIKE_W, SHRIKE_INK);
    shrike_band(0, 92, 600, 80, 62, 30, SHRIKE_PAPER);
    (void)shrike_line(SHRIKE_L, 24, 96, shrike_keep(text, length), 520, SHRIKE_INK);
    const char *name = search_count ? item_name(item_on_row(0U)) : 0;
    if (!name) name = menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT];
    (void)shrike_line(SHRIKE_M, 24, 170, name, 672, SHRIKE_SOFT);
    shrike_keyboard();
}

/* A game's or a system's emulator and power: two slashes. */
static void shrike_choices(int dx) {
    const char *note = choices_note();
    for (u32 row = 0U; row < current_count(); row++) {
        int top = 104 + (int)row * 150, lit = row == selection;
        int fixed = !row && !choices.emulators, at = lit ? dx : 0;
        u32 ink = lit ? SHRIKE_INK : fixed ? SHRIKE_FAINT : SHRIKE_PAPER;
        const char *value = row ? choices_power_text() : choices_core_text();
        struct shrike_fit fit;
        value = shrike_keep(value, (u32)string_length(value));
        if (lit) shrike_band(0, top + 10, 470 + at, top - 8, 114, 46, SHRIKE_PAPER);
        (void)shrike_line(SHRIKE_S, 26 + at, top + 16,
                          menu_word[row ? WORD_POWER : WORD_EMULATOR], 380, ink);
        shrike_fit(&fit, value, 340, 58);
        shrike_block(&fit, value, 58 + at, top + 50, 58, 340, ink);
        if (!fixed) {
            (void)shrike_word(SHRIKE_L, 24 + at, top + 57, "<", ink);
            (void)shrike_word(SHRIKE_L, 396 + at, top + 57, ">", ink);
        }
    }
    if (note) (void)shrike_line(SHRIKE_S, 26, 402, note, 390, SHRIKE_SOFT);
}

/* A button's letter on a slanted lime chip, then what it does. */
static int shrike_hint_width(const char *button, const char *word) {
    int wide = shrike_length(SHRIKE_S, button) + 18;
    if (wide < 34) wide = 34;
    return wide + 10 + (word[0] ? shrike_length(SHRIKE_S, word) + 20 : 8);
}

static void shrike_dot(int x, int y, int w, int h, u32 tone) { shrike_quad(y, y + h, x, x, x + w, x + w, tone); }
static int shrike_hint(int x, const char *button, const char *word) {
    int wide = shrike_length(SHRIKE_S, button) + 18, text = x;
    if (wide < 34) wide = 34;
    shrike_quad(443, 475, x + 7, x, x + wide + 7, x + wide, bird_key_fill(button, SHRIKE_LIME));
    (void)shrike_word(SHRIKE_S, x + (wide + 7 - shrike_length(SHRIKE_S, button)) / 2 - 2, 448,
                      bird_key_mark(button), bird_key_ink(button, SHRIKE_INK));
    bird_key_over(button, x + (wide + 7) / 2 - 2, 459, 24, bird_key_ink(button, SHRIKE_INK), shrike_dot);
    text += wide + 14;
    if (word[0]) (void)shrike_word(SHRIKE_S, text, 448, word, SHRIKE_PAPER);
    return x + shrike_hint_width(button, word);
}

static void shrike_footer(void) {
    const char *button[5], *word[5], *action = selected_action();
    u32 count = 0U;
    int x = 10, total = 0;
    shrike_band(-20, 436, SHRIKE_W + 20, 430, 60, 0, SHRIKE_INK);
#define SHRIKE_HINT(b, w) (button[count] = (b), word[count] = (w), count++)
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        SHRIKE_HINT("A", menu_word[WORD_REPLACE]);
        SHRIKE_HINT("B", menu_word[WORD_KEEP]);
    } else {
        if (action) SHRIKE_HINT("A", action);
        if (view != VIEW_MENU || menu_page)
            SHRIKE_HINT("B", menu_word[view == VIEW_SEARCH && search_length &&
                                       selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            SHRIKE_HINT("Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) SHRIKE_HINT("X", menu_word[WORD_RANDOM]);
    }
#undef SHRIKE_HINT
    for (u32 i = 0U; i < count; i++) total += shrike_hint_width(button[i], word[i]);
    for (u32 i = count; total > SHRIKE_W - 16 && i > 2U; i--) { /* the last lose their words */
        total -= shrike_hint_width(button[i - 1U], word[i - 1U]) -
                 shrike_hint_width(button[i - 1U], "");
        word[i - 1U] = "";
    }
    for (u32 i = 0U; i < count; i++) x = shrike_hint(x, button[i], word[i]);
}

/* Where you are on a white tab, the place in the list beside it, the battery. */
BAR_PUT(shrike_mark_put, { if (x >= 0 && x < SHRIKE_W && y >= 0 && y < SHRIKE_H) shrike_buffer[y * SHRIKE_W + x] = shrike_mix(shrike_buffer[y * SHRIKE_W + x], colour, share); })

static void shrike_header(void) {
    char text[24];
    const char *title;
    u32 length, count = current_count();
    int end = 440;
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *head = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                         ? WORD_REPLACE : WORD_QUEUED];
        shrike_band(0, 14, SHRIKE_W - 20, 8, 56, 20, SHRIKE_LIME);
        int x = shrike_word(SHRIKE_M, 22, 24, head, SHRIKE_INK);
        (void)shrike_line(SHRIKE_M, x + 18, 24, pending_launch_name(&pending_launch), 660 - x,
                          SHRIKE_INK);
        return;
    }
    int marks = bar_marks_wide();
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        if (charging_state == 1) text[length++] = '+';
        int width = shrike_width(SHRIKE_S, text, length);
        shrike_quad(12, 46, 700 - width - marks - 12, 700 - width - marks - 20, 716, 708, SHRIKE_INK);
        (void)draw_bar_smooth(shrike_mark_put, 696 - width, 20, SHRIKE_PAPER, BAR_BOLD);
        (void)shrike_put(SHRIKE_S, 700 - width, 18, shrike_keep(text, length), length,
                         battery_percent <= 15 && charging_state != 1 ? 0xff8a7aU
                                                                      : SHRIKE_PAPER);
    } else if (marks) {
        shrike_quad(12, 46, 700 - marks - 12, 700 - marks - 20, 716, 708, SHRIKE_INK);
        (void)draw_bar_smooth(shrike_mark_put, 708, 20, SHRIKE_PAPER, BAR_BOLD);
    }
    title = view == VIEW_CHOICES ? item_name(choices.item)
            : view == VIEW_SEARCH ? menu_node[view_node()].label
            : view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label();
    if (!title) title = "";
    int width = shrike_length(shrike_has(SHRIKE_M, title), title);
    if (width > 300) width = 300;
    shrike_quad(12, 60, 0, 0, width + 52, width + 36, SHRIKE_PAPER);
    (void)shrike_line(SHRIKE_M, 20, 21, title, 300, SHRIKE_INK);
    text[0] = 0, length = 0U;
    if (view != VIEW_CHOICES && !(view == VIEW_SEARCH && selection == SEARCH_KEYS) && count > 1U &&
        selection < count) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
    } else if (view == VIEW_SEARCH && search_count) {
        length = append_number(text, 0U, search_count);
    }
    if (length)
        end = shrike_put(SHRIKE_S, width + 64, 28, shrike_keep(text, length), length, SHRIKE_LIME);
    if ((view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) && count > 1U && end < 370)
        (void)shrike_word(SHRIKE_S, end + 24, 28, "< > A-Z", SHRIKE_SOFT);
}

/* ---- a frame ---- */

static __attribute__((noinline)) void shrike_compose(void) {
    int dx = shrike_row_in[shrike_step];
    shrike_pool_used = 0U;
    shrike_scene(shrike_page_move ? shrike_hero_in[shrike_step] : 0);
    if (view == VIEW_CHOICES) shrike_choices(dx);
    else if (view == VIEW_SEARCH && selection == SEARCH_KEYS) shrike_typing();
    else {
        shrike_picture(shrike_page_move ? shrike_hero_in[shrike_step] : 0);
        shrike_list(dx);
    }
    /* a new page is cut in: two thin streaks cross */
    if (shrike_page_move && shrike_step < 2U) {
        int at = shrike_step ? 420 : 120;
        shrike_quad(0, 430, at + 190, at - 90, at + 200, at - 74, SHRIKE_PAPER);
        shrike_quad(0, 430, at + 214, at - 66, at + 218, at - 60, SHRIKE_LIME);
    }
    shrike_header();
    shrike_footer();
}

static void shrike_show(void) {
    volatile xrgb_quad *to = (volatile xrgb_quad *)fb;
    const xrgb_quad *from = (const xrgb_quad *)shrike_buffer;
    for (u32 i = 0U; i < SHRIKE_W * SHRIKE_H / 4U; i += 4U) {
        to[i] = from[i];
        to[i + 1U] = from[i + 1U];
        to[i + 2U] = from[i + 2U];
        to[i + 3U] = from[i + 3U];
    }
    framebuffer_barrier();
    BIRD_PROFILE_RECTANGLE(0, 0, SHRIKE_W, SHRIKE_H);
}

static void shrike_take_pose(u64 now) {
    if (shrike_pose_shown == shrike_pose_wanted || now - shrike_pose_ms < SHRIKE_POSE_MS) return;
    shrike_pose_shown = shrike_pose_wanted;
    shrike_pose_ms = now;
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    u64 now = boot_ms();
    u32 page = 1U + (u32)view * 65536U + menu_page * 256U + (view == VIEW_GAMES ? view_node() : 0U);
    u32 key = page * 31U + selection + search_key * 7919U;
    shrike_pose_wanted = shrike_pose_now();
    if (key != shrike_key) { /* a press: whatever moved is cut short */
        shrike_page_move = page != shrike_page;
        shrike_step = SHRIKE_MOVES && shrike_key && look_may_animate() ? 0U : SHRIKE_STEPS - 1U;
        shrike_next_ms = now + SHRIKE_FRAME_MS;
        shrike_key = key;
        shrike_page = page;
    }
    shrike_take_pose(now);
    shrike_compose();
    shrike_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before the buttons work: the slash and the shrike, no rows and no hints. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1; /* the whole frame follows at once */
    shrike_step = SHRIKE_STEPS - 1U;
    shrike_scene(0);
    shrike_band(0, 208, 440, 186, 92, 40, SHRIKE_PAPER);
#ifdef BIRD_GOODBYE
    (void)shrike_word(SHRIKE_XL, 24, 215, LOOK_SAYS("HOME"), SHRIKE_INK);
#endif
    shrike_show();
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

/* Left and Right jump letters in a list of games or media. */
static int look_move(u32 code, int *direction, u32 *steps) {
    if ((view != VIEW_GAMES && view != VIEW_MEDIA_ENTRIES) ||
        (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT))
        return 0;
    *direction = code == BTN_DPAD_LEFT ? -1 : 1;
    *steps = letter_steps(*direction);
    return 1;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = 0U, wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (shrike_step < SHRIKE_STEPS - 1U) due = shrike_next_ms;
    else if (shrike_key && shrike_pose_shown != shrike_pose_wanted)
        due = shrike_pose_ms + SHRIKE_POSE_MS;
    if (!due) return timeout_ms;
    wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now); /* nothing moves by itself */
    if (shrike_step < SHRIKE_STEPS - 1U) {
        if (now < shrike_next_ms) return;
        shrike_step++;
        shrike_next_ms = now + SHRIKE_FRAME_MS;
    } else if (!shrike_key || shrike_pose_shown == shrike_pose_wanted ||
               now - shrike_pose_ms < SHRIKE_POSE_MS) {
        return;
    }
    shrike_take_pose(now);
    shrike_compose();
    shrike_show();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static void shrike_quick_fill(int x, int y, int w, int h, int skew, u32 colour) {
    for (int row = 0; row < h; row++) {
        int lean = skew * (h - 1 - row) / h;
        shrike_span(y + row, (x + lean) << 8, (x + w - skew + lean) << 8, colour);
    }
}

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    u32 pool = shrike_pool_used;
    const struct { int x, y, w, h; } at = {112, 52, 496, 376};
    shrike_quick_fill(at.x, at.y, at.w, at.h, 0, SHRIKE_PAPER);
    shrike_quick_fill(at.x + 4, at.y + 4, at.w - 8, at.h - 8, 0, SHRIKE_INK);
    shrike_quick_fill(at.x + 14, at.y + 14, 250, 52, 16, SHRIKE_LIME);
    (void)shrike_word(SHRIKE_M, at.x + 38, at.y + 40 - (int)shrike_cap[SHRIKE_M] / 2, v->title, SHRIKE_INK);
    if (v->battery[0])
        (void)shrike_word(SHRIKE_S, at.x + at.w - 40 - shrike_width(SHRIKE_S, v->battery, (u32)string_length(v->battery)),
                        at.y + 40 - (int)shrike_cap[SHRIKE_S] / 2, v->battery, SHRIKE_SOFT);
    for (int i = 0; i < v->count; i++) {
        int pitch = v->count > 5 ? 43 : 50, y = at.y + 78 + i * pitch, lit = i == v->at, top = y + pitch / 2 - 3 - (int)shrike_cap[SHRIKE_M] / 2;
        u32 colour = lit ? SHRIKE_INK : SHRIKE_PAPER;
        if (lit) shrike_quick_fill(at.x + 20, y, at.w - 40, pitch > 44 ? 44 : 40, 16, SHRIKE_LIME);
        (void)shrike_line(SHRIKE_M, at.x + 44, top, v->label[i], 270, colour);
        if (i == v->light) {
            int width = shrike_width(SHRIKE_M, v->value, (u32)string_length(v->value)), end = at.x + at.w - 66;
            (void)shrike_word(SHRIKE_M, end - width, top, v->value, colour);
            (void)shrike_word(SHRIKE_M, end - width - 26, top, "<", colour);
            (void)shrike_word(SHRIKE_M, end + 8, top, ">", colour);
        }
    }
    (void)shrike_word(SHRIKE_S, at.x + 40, at.y + at.h - 38, "A", SHRIKE_LIME);
    (void)shrike_word(SHRIKE_S, at.x + 64, at.y + at.h - 38, v->open, SHRIKE_SOFT);
    (void)shrike_word(SHRIKE_S, at.x + 200, at.y + at.h - 38, "B", SHRIKE_LIME);
    (void)shrike_word(SHRIKE_S, at.x + 224, at.y + at.h - 38, v->back, SHRIKE_SOFT);
    shrike_pool_used = pool;
    quick_swap(shrike_buffer, (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h});
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}
