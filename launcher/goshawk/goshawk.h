/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Goshawk: the menu as a mecha cockpit (apps/goshawk/README.md). The rows are
 * modules in a hangar, a lock closes on the chosen one, a machine of the hangar
 * stands beside them on its pad, the instruments show the battery, the clock
 * and the card, and starting something is a launch. Built only as a look
 * (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: this file only draws. A press changes the
 * words at once; what follows is a few frames of the same words settling, and a
 * new press starts them again. Nothing flashes: shapes move, a change of machine
 * happens at most three times a second, and the cockpit powers up once, upwards.
 * At rest nothing wakes. The letters are Shrike's and the fitting Condor's.
 * Part of bird-launcher.c. */

#include "../xmbird/zones.generated.h" /* for the clock */
#include "assets.generated.h"

#define GOS_W 720
#define GOS_H 480
#define GOS_NIGHT 0x0a0e26U
#define GOS_DEEP 0x151d48U    /* a module at rest */
#define GOS_GIRDER 0x1b2558U
#define GOS_GRID 0x2c3a80U
#define GOS_PAPER 0xf4f6ffU
#define GOS_RED 0xff3b4dU
#define GOS_AMBER 0xffc233U
#define GOS_CYAN 0x3ff0ffU
#define GOS_SOFT 0xc0c9f5U
#define GOS_FAINT 0x7a84bcU
#define GOS_INK GOS_NIGHT
#define GOS_FRAME_MS 24U
#define GOS_STEPS 4U          /* frames of a movement, the last at rest */
#define GOS_POWER 6U          /* frames of the power-up, the last lit */
#define GOS_SWAP_MS 340U      /* a machine stays this long: under 3 changes a second */
#define GOS_PLATE 392         /* the modules stay left of this */
#define GOS_PAD_X 548
#define GOS_PAD_Y 428
#ifndef GOS_MOVES             /* 0: nothing moves, for measuring against */
#define GOS_MOVES 1
#endif

static u32 gos_buffer[GOS_W * GOS_H] __attribute__((aligned(16)));
static u32 gos_step = GOS_STEPS - 1U, gos_power = GOS_MOVES ? 0U : GOS_POWER;
static u32 gos_key, gos_page, gos_page_move, gos_shown, gos_wanted;
static u64 gos_next_ms, gos_swap_ms;
static const char *gos_seen_status;
static const short gos_row_in[GOS_STEPS] = {22, -8, 2, 0};
static const short gos_lock_in[GOS_STEPS] = {28, 12, -3, 0};
static const short gos_slide[GOS_STEPS] = {-72, 14, -4, 0};
static const short gos_walk[GOS_STEPS] = {120, 36, -9, 0};

static struct {
    char zone[64];
    u64 size, free; /* bytes, of the card */
    u8 known, twelve;
} gos_card;

static __attribute__((noinline, minsize)) u32 letter_steps(int direction);

/* ---- shapes ---- */

static u32 gos_mix(u32 under, u32 over, u32 part) { /* part of 256 */
    u32 rb = ((under & 0xff00ffU) * (256U - part) + (over & 0xff00ffU) * part) >> 8;
    u32 g = ((under & 0x00ff00U) * (256U - part) + (over & 0x00ff00U) * part) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void gos_span(int y, int left, int right, u32 colour) { /* left, right: 1/256 pixels */
    u32 *row = gos_buffer + y * GOS_W;
    if (left < 0) left = 0;
    if (right > GOS_W << 8) right = GOS_W << 8;
    if (left >= right) return;
    int from = (left + 255) >> 8, to = right >> 8;
    if (left & 255 && from <= to) row[from - 1] = gos_mix(row[from - 1], colour, 256U - (left & 255));
    for (int x = from; x < to; x++) row[x] = colour;
    if (right & 255 && to >= from) row[to] = gos_mix(row[to], colour, right & 255);
}

/* Rows top to bottom; each side goes in a straight line from its first x to its
 * second. */
static __attribute__((noinline)) void gos_quad(int top, int bottom, int left, int left_end,
                                                  int right, int right_end, u32 colour) {
    int rows = bottom - top;
    for (int y = top < 0 ? 0 : top; y < bottom && y < GOS_H; y++) {
        int i = y - top;
        gos_span(y, (left << 8) + ((left_end - left) << 8) * i / rows,
                    (right << 8) + ((right_end - right) << 8) * i / rows, colour);
    }
}

/* ---- letters ---- */

static char gos_pool[1024];
static u32 gos_pool_used;

/* A byte of a name or a word, as a glyph of this size: how far it goes on, or
 * -1 when the size does not have it. Bytes of a language with letters of its
 * own (bird-launcher.c, draw_language_glyph) are drawn from its dots. */
static int gos_advance(u32 size, u8 c) {
    if (language_byte((char)c)) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)(gos_cap[size] / 7U) * 6;
        return (int)(gos_cap[size] / 7U) * 11;
    }
    if (c < 32U || c > 126U) return (int)gos_cap[size] / 3;
    int advance = gos_glyphs[size][c - 32U].advance;
    return advance ? advance : -1;
}

static int gos_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) {
        int advance = gos_advance(size, (u8)text[i]);
        if (advance < 0) return 0x7fff; /* does not fit this size */
        width += advance;
    }
    return width;
}

static const char *gos_keep(const char *text, u32 length) {
    char *to = gos_pool + gos_pool_used;
    if (length + 1U > sizeof(gos_pool) - gos_pool_used) return "";
    for (u32 i = 0U; i < length; i++) to[i] = text[i];
    to[length] = 0;
    gos_pool_used += length + 1U;
    return to;
}

/* y is the top of the capitals. Letters blend with what is under them. */
static __attribute__((noinline)) int gos_put(u32 size, int x, int y_top, const char *text,
                                                u32 length, u32 colour) {
    for (u32 i = 0U; i < length; i++) {
        u8 c = (u8)text[i];
        int advance = gos_advance(size, c);
        if (language_byte((char)c)) {
            static u32 lead;
            int dot = (int)gos_cap[size] / 7, wide = 0, tall = 8, first = -1;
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
                    wide = 12, tall = 12, first = 0, dot = (int)gos_cap[size] / 10;
            }
            for (int row = 0; dots && row < tall; row++) {
                u32 bits = wide == 5 ? dots[row] : (u32)(dots[row * 2] | dots[row * 2 + 1] << 8);
                for (int column = 0; column < wide; column++) {
                    if (!(bits >> (wide - 1 - column) & 1U)) continue;
                    for (int yy = 0; yy < dot; yy++) {
                        int at = y_top + (row + first) * dot + yy;
                        if (at < 0 || at >= GOS_H) continue;
                        for (int dx = 0; dx < dot; dx++) {
                            int px = x + column * dot + dx;
                            if (px >= 0 && px < GOS_W)
                                gos_buffer[at * GOS_W + px] = colour;
                        }
                    }
                }
            }
        } else if (c >= 32U && c <= 126U) {
            const struct gos_glyph *glyph = &gos_glyphs[size][c - 32U];
            int left = x + glyph->left, row = y_top + glyph->top;
            const u8 *ink = gos_ink + glyph->at;
            u32 count = (u32)glyph->width * glyph->height, column = 0U;
            for (u32 done = 0U; done < count; ink++) {
                u32 run = (u32)(*ink & 15U) + 1U, level = (u32)(*ink >> 4);
                done += run;
                while (run--) {
                    int px = left + (int)column;
                    if (level && (u32)row < GOS_H && (u32)px < GOS_W) {
                        u32 *to = &gos_buffer[row * GOS_W + px];
                        *to = level == 3U ? colour : gos_mix(*to, colour, level * 85U);
                    }
                    if (++column == glyph->width) column = 0U, row++;
                }
            }
        }
        x += advance > 0 ? advance : 0;
    }
    return x;
}

static int gos_word(u32 size, int x, int y, const char *text, u32 colour) {
    return gos_put(size, x, y, text, (u32)string_length(text), colour);
}

static int gos_length(u32 size, const char *text) {
    return gos_width(size, text, (u32)string_length(text));
}

/* The size itself, or the next one down that has all the letters. */
static u32 gos_has(u32 size, const char *text) {
    u32 length = (u32)string_length(text);
    while (size < GOS_S && gos_width(size, text, length) == 0x7fff) size++;
    return size;
}

/* One line, no wider than room. A name that is too long loses its middle, as
 * the end is what tells two discs of a game apart. Returns its width. */
static int gos_line(u32 size, int x, int y, const char *text, int room, u32 colour) {
    u32 length = (u32)string_length(text);
    size = gos_has(size, text);
    if (gos_width(size, text, length) <= room) {
        (void)gos_put(size, x, y, text, length, colour);
        return gos_width(size, text, length);
    }
    int dots = gos_width(size, "...", 3U);
    u32 tail = length < 9U ? length / 3U : 9U;
    int end = gos_width(size, text + length - tail, tail);
    u32 head = 0U;
    int width = 0;
    while (head + tail < length) {
        int advance = gos_advance(size, (u8)text[head]);
        if (width + advance + dots + end > room) break;
        width += advance;
        head++;
    }
    while (head && text[head - 1U] == ' ') width -= gos_advance(size, ' '), head--;
    (void)gos_put(size, x, y, text, head, colour);
    (void)gos_put(size, x + width, y, "...", 3U, colour);
    (void)gos_put(size, x + width + dots, y, text + length - tail, tail, colour);
    return width + dots + end;
}

#define GOS_LINES 5U
struct gos_fit {
    u32 size, lines;
    u16 from[GOS_LINES], length[GOS_LINES];
    int cut; /* text is left over */
};

/* Breaks text into lines of this width. 0: it does not go into most lines
 * without breaking inside a word. */
static __attribute__((noinline)) int gos_wrap(struct gos_fit *fit, const char *text, u32 size,
                                                 int room, u32 most, int split) {
    u32 at = 0U, length = (u32)string_length(text);
    fit->size = size;
    fit->lines = 0U;
    fit->cut = 0;
    while (at < length && fit->lines < most) {
        u32 end = at, space = 0U;
        int width = 0;
        while (end < length) {
            int advance = gos_advance(size, (u8)text[end]);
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
static void gos_fit(struct gos_fit *fit, const char *text, int room, int height) {
    for (u32 size = GOS_XL; size <= GOS_M; size++) {
        u32 pitch = gos_cap[size] * 4U / 3U;
        /* The last line needs the capitals and the marks only. */
        u32 most = ((u32)height + pitch - gos_cap[size] - gos_cap[size] / 4U) / pitch;
        if (most > GOS_LINES) most = GOS_LINES;
        if (!most) continue;
        if (gos_wrap(fit, text, size, room, most, size == GOS_S)) return;
    }
}

/* Draws what gos_fit chose, in the middle of the box from top, height high. */
static void gos_block(const struct gos_fit *fit, const char *text, int x, int top, int height,
                         int room, u32 colour) {
    int cap = gos_cap[fit->size], pitch = cap * 4 / 3;
    int y = top + (height - (cap + (int)(fit->lines - 1U) * pitch)) / 2;
    for (u32 i = 0U; i < fit->lines; i++, y += pitch) {
        const char *line = text + fit->from[i];
        if (fit->cut && i + 1U == fit->lines) /* all the rest, its middle left out */
            (void)gos_line(fit->size, x, y, gos_keep(line, (u32)string_length(line)), room,
                              colour);
        else
            (void)gos_put(fit->size, x, y, line, fit->length[i], colour);
    }
}

/* A setting's or a fact's row is "LABEL VALUE" in one string. */
static const char *gos_value(u32 item, char *label, u32 room, int *changes) {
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

/* The root that is looked at: 0 to 8, in Home's order. */
static u32 gos_root(void) {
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

/* ---- the machines' pictures ---- */

/* apps/goshawk/art.gsk, mapped where it lies in memory: it is not part of the
 * program, because the pictures carry their authors' licences and not ours
 * (apps/goshawk/CREDITS.txt). It is in the start archive beside the menu, so
 * nothing is read from the card. Without it no machine stands on the pad. */
static const u8 *gos_file;

static void gos_load(void) {
    static const char *const folder[] = {"/opt/bird/theme/", "../early/"};
    static int tried;
    char path[256];
    if (tried) return;
    tried = 1;
    for (u32 i = 0U; i < 2U && !gos_file; i++) {
        u32 length = 0U, head[2];
        u8 last;
        long fd, at;
        if (i) { /* beside this program, in its package */
            long n = syscall6(78 /* readlinkat */, AT_FDCWD, (long)"/proc/self/exe", (long)path, 200, 0, 0);
            if (n <= 0 || n >= 200) continue;
            while (n && path[n - 1] != '/') n--;
            length = (u32)n;
        }
        length = append_text(path, length, folder[i]);
        (void)append_text(path, length, "art.gsk");
        fd = fixed_open(path, O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        /* This build's pictures, and all of them. */
        if (!read_exact((int)fd, head, sizeof(head), 0U) && head[0] == 0x314b5347U /* GSK1 */ &&
            head[1] == GOS_STAMP && !read_exact((int)fd, &last, 1U, GOS_FILE_BYTES - 1U)) {
            at = syscall6(222 /* mmap */, 0, GOS_FILE_BYTES, 1 /* read */, 2 /* private */, fd, 0);
            /* Read now: a page the card can't deliver would end the menu while it draws. */
            if ((at > 0 || at < -4095) && populate_pages((const void *)at, GOS_FILE_BYTES) >= 0)
                gos_file = (const u8 *)at;
        }
        sys_close((int)fd);
    }
}

/* A machine's runs of pixels, or 0 when the file ends before they do. They are
 * counted once, when it first comes up, so that drawing need not look. */
static __attribute__((noinline)) const u8 *gos_runs(u32 which) {
    static u8 fits[GOS_MACHINES]; /* 1: yes, 2: no */
    const u8 *art, *at, *end;
    if (!gos_file) return 0;
    art = at = gos_file + 8 + GOS_MACHINES * 30U * 4U + gos_machine[which].at;
    end = gos_file + GOS_FILE_BYTES - 1U; /* the last byte */
    if (!fits[which]) {
        int left = (int)gos_machine[which].width * gos_machine[which].height;
        while (left > 0 && at < end) {
            int run = *at++ & 7;
            if (run == 7) run += *at++;
            left -= run + 1;
        }
        if (left > 0 && at == end && (*at & 7) != 7) left -= (*at & 7) + 1;
        fits[which] = left > 0 ? 2U : 1U;
    }
    return fits[which] == 1U ? art : 0;
}

/* ---- the hangar ---- */

/* A rectangle with leaning sides: its top edge "lean" further right. */
static void gos_slant(int x, int y, int w, int h, int lean, u32 colour) {
    gos_quad(y, y + h, x + lean, x, x + w + lean, x + w, colour);
}

static void gos_box(int x, int y, int w, int h, u32 colour) {
    gos_quad(y, y + h, x, x, x + w, x + w, colour);
}

static int gos_root_of(int value) { /* the integer square root */
    int root = 0;
    while ((root + 1) * (root + 1) <= value) root++;
    return root;
}

/* A ring of an ellipse, or all of it when thick is as much as ry. */
static __attribute__((noinline)) void gos_ring(int cx, int cy, int rx, int ry, int thick,
                                               u32 colour) {
    int irx = rx - thick * rx / ry, iry = ry - thick;
    for (int dy = -ry; dy <= ry; dy++) {
        int y = cy + dy;
        if (y < 0 || y >= GOS_H) continue;
        int out = gos_root_of((ry * ry - dy * dy) * rx / ry * rx / ry);
        int in = iry > 0 && dy > -iry && dy < iry
                     ? gos_root_of((iry * iry - dy * dy) * irx / iry * irx / iry) : -1;
        if (in < 0) gos_span(y, (cx - out) << 8, (cx + out) << 8, colour);
        else {
            gos_span(y, (cx - out) << 8, (cx - in) << 8, colour);
            gos_span(y, (cx + in) << 8, (cx + out) << 8, colour);
        }
    }
}

static void gos_hangar(void) {
    for (int y = 0; y < GOS_H; y++) { /* dark overhead, a glow at the floor's far end */
        u32 glow = y < 352 ? (u32)y * 200U / 352U : (u32)(GOS_H - y) * 200U / 128U;
        u32 colour = gos_mix(GOS_NIGHT, 0x2a2470U, glow);
        u32 *row = gos_buffer + y * GOS_W;
        for (int x = 0; x < GOS_W; x++) row[x] = colour;
    }
    for (int x = 24; x < GOS_W; x += 116) { /* the back wall's girders */
        gos_box(x, 56, 10, 296, GOS_GIRDER);
        for (int y = 72; y < 340; y += 88) gos_quad(y, y + 44, x + 10, x + 112, x + 16, x + 118, GOS_GIRDER);
    }
    gos_box(0, 350, GOS_W, 3, GOS_GRID);
    for (int y = 362, gap = 12; y < GOS_H; y += gap, gap += 7) gos_box(0, y, GOS_W, 1, GOS_GRID);
    for (int i = -6; i <= 6; i++)
        gos_quad(353, GOS_H, GOS_PAD_X + i * 34, GOS_PAD_X + i * 150, GOS_PAD_X + i * 34 + 2,
                 GOS_PAD_X + i * 150 + 3, GOS_GRID);
    /* the slash behind the machine */
    gos_quad(0, 353, 552, 420, 660, 528, 0x3a1450U);
    gos_quad(0, 353, 666, 534, 682, 550, GOS_RED);
    gos_quad(0, 353, 688, 556, 694, 562, GOS_AMBER);
}

static void gos_pad(void) {
    gos_ring(GOS_PAD_X, GOS_PAD_Y, 172, 26, 26, 0x101640U);
    gos_ring(GOS_PAD_X, GOS_PAD_Y, 172, 26, 3, GOS_AMBER);
    gos_ring(GOS_PAD_X, GOS_PAD_Y, 128, 18, 2, GOS_CYAN);
}

/* A machine, its feet on the pad. Below the row "lit" in its own colours, above
 * it a dark shape: the power-up goes up it once. */
static __attribute__((noinline)) void gos_figure(u32 which, int dx, u32 power) {
    const struct gos_machine *machine = &gos_machine[which];
    const u8 *art = gos_runs(which);
    if (!art) return;
    const u32 *palette = (const u32 *)(gos_file + 8) + which * 30U;
    u32 count = (u32)machine->width * machine->height, column = 0U;
    int left = GOS_PAD_X - (int)machine->width / 2 + dx, row = 434 - (int)machine->height;
    int lit = row + (int)(machine->height * (GOS_POWER - power) / GOS_POWER);
    if (left + (int)machine->width > GOS_W + 8 && !dx) left = GOS_W + 8 - (int)machine->width;
    for (u32 done = 0U; done < count;) {
        u32 value = (u32)(*art >> 3), run = (u32)(*art & 7U) + 1U;
        art++;
        if (run == 8U) run += *art++;
        done += run;
        while (run--) {
            int px = left + (int)column;
            if (value && (u32)row < GOS_H && (u32)px < GOS_W) {
                u32 *to = &gos_buffer[row * GOS_W + px];
                u32 colour = value == 31U ? 0x0c0820U : palette[value - 1U];
                if (row < lit) colour = value == 31U ? 0x0c0820U : gos_mix(0x141c4aU, colour, 40U);
                *to = value == 31U ? gos_mix(*to, colour, 160U) : colour;
            }
            if (++column == machine->width) column = 0U, row++;
        }
    }
    if (power && power < GOS_POWER) gos_box(left - 12, lit - 1, (int)machine->width + 24, 3, GOS_CYAN);
}

/* ---- the lock ---- */

/* Four corners of a sight around a box. */
static void gos_corners(int x, int y, int w, int h, int arm, int thick, u32 colour) {
    for (int side = 0; side < 4; side++) {
        int cx = side & 1 ? x + w - arm : x, cy = side & 2 ? y + h - thick : y;
        gos_box(cx, cy, arm, thick, colour);
        gos_box(side & 1 ? x + w - thick : x, side & 2 ? y + h - arm : y, thick, arm, colour);
    }
}

/* The mark on the machine, another place for each row, and the line to it. */
static void gos_mark(u32 which, int reach) {
    static const u8 across[5] = {50, 34, 64, 44, 58}, down[5] = {30, 48, 40, 64, 22}; /* per cent */
    const struct gos_machine *machine = &gos_machine[which];
    u32 at = selection % 5U;
    int x = GOS_PAD_X - (int)machine->width / 2 + (int)machine->width * across[at] / 100;
    int y = 434 - (int)machine->height + (int)machine->height * down[at] / 100;
    int radius = 20 + (reach > 0 ? reach : -reach);
    gos_box(GOS_PLATE + 12, 211, 24, 2, GOS_AMBER);
    { /* the slope from the plate's height to the mark */
        int from = GOS_PLATE + 36, to = x - radius;
        if (to > from) {
            int steps = to - from;
            for (int i = 0; i <= steps; i++) {
                int a = 212 + (y - 212) * i / steps, b = 212 + (y - 212) * (i + 1) / steps;
                gos_box(from + i, a < b ? a : b, 1, (a < b ? b - a : a - b) + 2, GOS_AMBER);
            }
        }
    }
    gos_ring(x, y, radius, radius, 2, GOS_AMBER);
    gos_box(x - radius - 8, y - 1, 14, 2, GOS_AMBER);
    gos_box(x + radius - 6, y - 1, 14, 2, GOS_AMBER);
    gos_box(x - 1, y - radius - 8, 2, 14, GOS_AMBER);
    gos_box(x - 1, y + radius - 6, 2, 14, GOS_AMBER);
    gos_box(x - 2, y - 2, 4, 4, GOS_RED);
}

/* ---- the words ---- */

static int gos_favorite(u32 index) {
    if (view == VIEW_ADD) return add_row_is_member(index);
    return view != VIEW_FAVORITES && is_item_favorite(item_on_row(index));
}

static const char *gos_two(u32 value) {
    char text[8];
    u32 length = 0U;
    if (value < 10U) text[length++] = '0';
    length = append_number(text, length, value);
    return gos_keep(text, length);
}

/* A module at rest around the chosen one. */
static void gos_peek(u32 index, int x, int y, int h, u32 size) {
    u32 item = item_on_row(index), tone = GOS_SOFT;
    const char *name = item_name(item), *value;
    int changes, end = GOS_PLATE - 16, width = GOS_PLATE - x;
    char label[64];
    if (!name) return;
    if (view == VIEW_MENU && row_is_muted(index)) tone = GOS_FAINT;
    gos_slant(x, y, width - 8, h, 8, GOS_DEEP);
    gos_slant(x, y, 5, h, 8, gos_favorite(index) ? GOS_AMBER : GOS_CYAN);
    int cap = gos_cap[size];
    int name_at = gos_word(GOS_S, x + 16, y + (h - gos_cap[GOS_S]) / 2, gos_two((index + 1U) % 10000U),
                           GOS_FAINT) + 12;
    if (name_at < x + 52) name_at = x + 52;
    value = gos_value(item, label, sizeof(label), &changes);
    if (value) {
        int wide = gos_length(gos_has(size, value), value);
        name = gos_keep(label, (u32)string_length(label));
        if (wide > 130) wide = 130;
        (void)gos_line(size, end - wide, y + (h - cap) / 2, value, wide, GOS_CYAN);
        end -= wide + 14;
    }
    (void)gos_line(size, name_at, y + (h - cap) / 2, name, end - name_at, tone);
}

/* The chosen module, locked. */
static void gos_chosen(int dx, int reach) {
    u32 item = item_on_row(selection);
    const char *name = item_name(item), *value, *note = selected_note();
    int changes = 0, muted = view == VIEW_MENU && row_is_muted(selection);
    struct gos_fit fit;
    char label[64];
    int x = 14 + dx;
    gos_slant(x - 2, 156, GOS_PLATE - 20, 112, 14, GOS_RED);
    gos_slant(x + 6, 162, GOS_PLATE - 26, 100, 13, muted ? GOS_SOFT : GOS_PAPER);
    gos_slant(x + 6, 162, 58, 100, 13, GOS_INK);
    gos_corners(8 - reach, 148 - reach, GOS_PLATE + reach * 2, 128 + reach * 2, 26, 4, GOS_AMBER);
    if (!name) return;
    {
        const char *number = gos_two((selection + 1U) % 1000U);
        u32 size = selection + 1U > 99U ? GOS_M : GOS_L;
        (void)gos_word(size, x + 40 - gos_length(size, number) / 2, 196, number, GOS_AMBER);
    }
    if (gos_favorite(selection))
        (void)gos_word(GOS_S, x + 30, 238, "*", GOS_RED);
    if (note) (void)gos_line(GOS_S, 26, 376, note, GOS_PLATE - 40, GOS_AMBER);
    value = gos_value(item, label, sizeof(label), &changes);
    if (value) {
        int arrows = changes ? 30 : 0, left = x + 86;
        (void)gos_line(GOS_S, left, 176, gos_keep(label, (u32)string_length(label)), 270, GOS_RED);
        if (changes) {
            (void)gos_word(GOS_L, left, 212, "<", GOS_INK);
            (void)gos_word(GOS_L, x + 326, 212, ">", GOS_INK);
        }
        u32 size = gos_has(GOS_L, value);
        (void)gos_line(size, left + arrows, 212, value, 276 - arrows * 2, GOS_INK);
        return;
    }
    gos_fit(&fit, name, 280, 86);
    gos_block(&fit, name, x + 82, 169, 86, 280, GOS_INK);
}

static void gos_list(int dx, int reach) {
    u32 count = current_count();
    if (!count) {
        if (view != VIEW_MENU) {
            gos_slant(12, 162, GOS_PLATE - 24, 100, 13, GOS_PAPER);
            (void)gos_word(GOS_L, 40, 194, menu_word[WORD_LOADING], GOS_INK);
        }
        return;
    }
    if (selection >= count) return;
    if (selection > 1U) gos_peek(selection - 2U, 40 + dx, 62, 34, GOS_S);
    if (selection) gos_peek(selection - 1U, 26 + dx, 102, 42, GOS_M);
    gos_chosen(dx, reach);
    if (selection + 1U < count) gos_peek(selection + 1U, 26 + dx, 282, 42, GOS_M);
    if (selection + 2U < count) gos_peek(selection + 2U, 40 + dx, 330, 34, GOS_S);
}

/* What is known of the game, on a plate whose right edge is `right`. */
static void gos_told(const struct look_lines *told, int right, int y) {
    const char *word[2] = {told->who, told->what};
    for (int i = 0; i < 2 && word[i][0]; i++) {
        const char *kept = gos_keep(word[i], (u32)string_length(word[i]));
        int wide = gos_length(GOS_S, kept), most = right - GOS_PLATE + 14;
        if (wide > most) wide = most;
        gos_box(right - wide - 12, y + i * 24 - 2, wide + 16, 24, GOS_INK);
        (void)gos_line(GOS_S, right - wide - 4, y + i * 24 + 2, kept, wide, GOS_PAPER);
    }
}

/* The picture of the chosen game, in a frame of light over the machine. */
static void gos_picture(int dx) {
    struct look_lines told;
    int lines = view != VIEW_ADD && look_lines(&told, 0) ? told.what[0] ? 2 : 1 : 0;
    int room = lines * 24;
    if (!view_takes_pictures() || view == VIEW_ADD || !picture_width ||
        picture_item != selected_game()) {
        if (lines) gos_told(&told, 704 + dx, 408 - room);
        return;
    }
    int width = (int)picture_width, height = (int)picture_height;
    if (height > 250) height = 250;
    if (height > 250 - room) height = 250 - room;
    int x = 704 - width + dx, y = 408 - height - (room ? room + 10 : 0);
    if (lines) gos_told(&told, 704 + dx, 408 - room);
    if (x < GOS_PLATE + 22) x = GOS_PLATE + 22;
    if (x + width > GOS_W - 6) return;
    gos_box(x - 5, y - 5, width + 10, height + 10, GOS_INK);
    gos_corners(x - 10, y - 10, width + 20, height + 20, 24, 3, GOS_CYAN);
    art_draw(gos_buffer + y * GOS_W + x, GOS_W, picture_blocks, picture_width, (u32)height);
}

static void gos_keyboard(void) {
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = (int)search_key_column(key) * 72, y = 212 + (int)search_key_row(key) * 54;
        int width = wide ? 144 : 72;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE]
                                : gos_keep(letter, 1U);
        u32 size = wide ? GOS_S : GOS_M;
        gos_slant(x + 3, y + 3, width - 12, 47, 6, lit ? GOS_AMBER : GOS_DEEP);
        (void)gos_word(size, x + (width - gos_length(size, word)) / 2,
                       y + (52 - gos_cap[size]) / 2, word, lit ? GOS_INK : GOS_PAPER);
        if (lit) gos_corners(x, y - 1, width, 55, 14, 3, GOS_CYAN);
    }
}

static void gos_typing(void) {
    char text[SEARCH_MAX + 2U];
    u32 length = 0U;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    /* the keys take the whole screen */
    gos_box(0, 56, GOS_W, 378, GOS_NIGHT);
    gos_slant(12, 86, 600, 66, 14, GOS_PAPER);
    (void)gos_line(GOS_L, 40, 101, gos_keep(text, length), 540, GOS_INK);
    const char *name = search_count ? item_name(item_on_row(0U)) : 0;
    if (!name) name = menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT];
    (void)gos_line(GOS_M, 26, 172, name, 672, GOS_SOFT);
    gos_keyboard();
}

/* A game's or a system's emulator and power: two modules. */
static void gos_choices(int dx) {
    const char *note = choices_note();
    for (u32 row = 0U; row < current_count(); row++) {
        int top = 82 + (int)row * 146, lit = row == selection;
        int fixed = !row && !choices.emulators, at = lit ? dx : 0;
        u32 ink = lit ? GOS_INK : fixed ? GOS_FAINT : GOS_PAPER;
        const char *value = row ? choices_power_text() : choices_core_text();
        struct gos_fit fit;
        value = gos_keep(value, (u32)string_length(value));
        gos_slant(12 + at, top, GOS_PLATE - 24, 120, 14, lit ? GOS_PAPER : GOS_DEEP);
        if (lit) gos_corners(6, top - 8, GOS_PLATE + 4, 136, 26, 4, GOS_AMBER);
        (void)gos_line(GOS_S, 40 + at, top + 16, menu_word[row ? WORD_POWER : WORD_EMULATOR], 340, ink);
        gos_fit(&fit, value, 292, 66);
        gos_block(&fit, value, 58 + at, top + 44, 66, 292, ink);
        if (!fixed) {
            (void)gos_word(GOS_L, 28 + at, top + 62, "<", ink);
            (void)gos_word(GOS_L, 344 + at, top + 62, ">", ink);
        }
    }
    if (note) (void)gos_line(GOS_S, 26, 384, note, GOS_PLATE - 30, GOS_SOFT);
}

/* ---- the instruments ---- */

struct gos_date { u32 weekday, hour, minute, month, day; };

static struct gos_date gos_date_of(long seconds, u32 *year) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct gos_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.weekday = (u32)((days + 4) % 7);
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    *year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    return date;
}

static long gos_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long gos_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = gos_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? gos_days((long)year + 1, 1, 1) : gos_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

/* Seconds east of Greenwich in the Clock app's zone; 0 and *known 0 without one. */
static long gos_offset(long utc, int *known) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]), year;
    const struct xmb_rule *rule;
    long start, end;
    int summer;
    *known = 0;
    for (const char *at = gos_card.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    *known = 1;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    (void)gos_date_of(utc + rule->std * 60L, &year);
    start = gos_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = gos_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The card's size and the Clock app's zone, asked once. Not before applications
 * are ready, so that nothing is read from the card on the way there; the marker
 * is in memory. fstatfs may read its map of free space (docs/SD_CARD.md), once. */
static void gos_read_card(void) {
    char text[1024];
    long fd, count;
    u64 about[16];
    if (gos_card.known || !storage_ready) return;
    fd = fixed_open("/run/bird/application-contract-ready", O_RDONLY);
    if (fd < 0) return;
    sys_close((int)fd);
    gos_card.known = 1;
    fd = fixed_open(LIVE_STORAGE_ROOT "/bird-data", O_RDONLY);
    if (fd >= 0) {
        for (u32 i = 0U; i < 16U; i++) about[i] = 0U;
        /* struct statfs: type, block size, blocks, free, available. */
        if (!syscall6(44 /* fstatfs */, fd, (long)about, 0, 0, 0, 0) && about[2])
            gos_card.size = about[1] * about[2], gos_card.free = about[1] * about[4];
        sys_close((int)fd);
    }
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(gos_card.zone) && line[5 + n] > ' ') {
                gos_card.zone[n] = line[5 + n];
                n++;
            }
            gos_card.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) gos_card.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* Ten cells, parts of a hundred of them lit. */
static void gos_cells(int x, int y, int cell, int parts, u32 colour) {
    for (int i = 0; i < 10; i++)
        gos_slant(x + i * cell, y, cell - 2, 7, 3, i * 10 + 5 <= parts ? colour : GOS_GRID);
}

/* The reactor (battery) and the clock, on the right of the top bar. */
BAR_PUT(goshawk_mark_put, { if (x >= 0 && x < GOS_W && y >= 0 && y < GOS_H) gos_buffer[y * GOS_W + x] = gos_mix(gos_buffer[y * GOS_W + x], colour, share); })

static void gos_top_instruments(void) {
    char text[16];
    u32 length;
    struct timespec now = {0, 0};
    int known, left = 704;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 colour = charging_state == 1 ? GOS_CYAN : battery_percent <= 15 ? GOS_RED : GOS_AMBER;
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        if (charging_state == 1) text[length++] = '+';
        gos_slant(560, 8, 144, 42, 8, GOS_DEEP);
        (void)gos_word(GOS_S, 576, 14, "PWR", GOS_SOFT);
        if (bar_battery_percent())
            (void)gos_put(GOS_S, 696 - gos_width(GOS_S, text, length), 14, gos_keep(text, length),
                          length, colour);
        if (bar_battery_icon())
            gos_cells(574, 36, 12, battery_percent * (int)gos_power / (int)GOS_POWER, colour);
        left = 560;
    }
    (void)draw_bar_smooth(goshawk_mark_put, bar_clock() ? 446 : left - 10, 20, GOS_SOFT, BAR_BOLD);
    if (!bar_clock()) return;
    if (!gos_card.zone[0]) return;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    u32 year;
    long offset = gos_offset((long)now.sec, &known);
    if (!known) return;
    struct gos_date date = gos_date_of((long)now.sec + offset, &year);
    u32 hour = date.hour;
    if (gos_card.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    gos_slant(452, 8, 96, 42, 8, GOS_DEEP);
    (void)gos_put(GOS_M, 504 - gos_width(GOS_M, text, length) / 2, 20, gos_keep(text, length),
                  length, GOS_PAPER);
}

/* What the card has free, under the modules. */
static void gos_cargo(void) {
    char text[24];
    if (!gos_card.size) return;
    u64 free = gos_card.free < gos_card.size ? gos_card.free : gos_card.size;
    u32 tenths = (u32)(free / 100000000ULL);
    u32 length = append_number(text, 0U, tenths / 10U);
    text[length++] = '.';
    length = append_number(text, length, tenths % 10U);
    for (const char *after = " GB FREE"; *after; after++) text[length++] = *after;
    (void)gos_word(GOS_S, 26, 408, "CARGO", GOS_SOFT);
    gos_cells(108, 410, 10, (int)((gos_card.size - free) * 100U / gos_card.size) *
                              (int)gos_power / (int)GOS_POWER, GOS_CYAN);
    (void)gos_put(GOS_S, 216, 408, gos_keep(text, length), length, GOS_PAPER);
}

/* A button's letter on a chip, then what it does. */
static int gos_hint_width(const char *button, const char *word) {
    int wide = gos_length(GOS_S, button) + 18;
    if (wide < 34) wide = 34;
    return wide + 10 + (word[0] ? gos_length(GOS_S, word) + 20 : 8);
}

static int gos_hint(int x, const char *button, const char *word) {
    int wide = gos_length(GOS_S, button) + 18;
    if (wide < 34) wide = 34;
    gos_slant(x, 447, wide, 27, 6, bird_key_fill(button, GOS_AMBER));
    (void)gos_word(GOS_S, x + (wide + 6 - gos_length(GOS_S, button)) / 2, 452, bird_key_mark(button), bird_key_ink(button, GOS_INK));
    bird_key_over(button, x + (wide + 6) / 2, 460, 24, bird_key_ink(button, GOS_INK), gos_box);
    if (word[0]) (void)gos_word(GOS_S, x + wide + 14, 452, word, GOS_PAPER);
    return x + gos_hint_width(button, word);
}

static void gos_footer(void) {
    const char *button[5], *word[5], *action = selected_action();
    u32 count = 0U;
    int x = 12, total = 0;
    gos_box(0, 440, GOS_W, 40, GOS_INK);
    gos_box(0, 440, GOS_W, 2, GOS_RED);
#define GOS_HINT(b, w) (button[count] = (b), word[count] = (w), count++)
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        GOS_HINT("A", menu_word[WORD_REPLACE]);
        GOS_HINT("B", menu_word[WORD_KEEP]);
    } else {
        if (action) GOS_HINT("A", action);
        if (view != VIEW_MENU || menu_page)
            GOS_HINT("B", menu_word[view == VIEW_SEARCH && search_length &&
                                    selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            GOS_HINT("Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) GOS_HINT("X", menu_word[WORD_RANDOM]);
    }
#undef GOS_HINT
    for (u32 i = 0U; i < count; i++) total += gos_hint_width(button[i], word[i]);
    for (u32 i = count; total > GOS_W - 16 && i > 2U; i--) { /* the last lose their words */
        total -= gos_hint_width(button[i - 1U], word[i - 1U]) - gos_hint_width(button[i - 1U], "");
        word[i - 1U] = "";
    }
    for (u32 i = 0U; i < count; i++) x = gos_hint(x, button[i], word[i]);
}

/* Where you are on a red tab, the place in the list beside it, the instruments. */
static void gos_header(void) {
    char text[24];
    const char *title;
    u32 length, count = current_count();
    gos_box(0, 0, GOS_W, 54, GOS_INK);
    gos_box(0, 54, GOS_W, 2, GOS_CYAN);
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *head = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                         ? WORD_REPLACE : WORD_QUEUED];
        gos_slant(8, 6, GOS_W - 28, 44, 10, GOS_AMBER);
        int x = gos_word(GOS_M, 28, 19, head, GOS_INK);
        (void)gos_line(GOS_M, x + 18, 19, pending_launch_name(&pending_launch), 660 - x, GOS_INK);
        return;
    }
    title = view == VIEW_CHOICES ? item_name(choices.item)
            : view == VIEW_SEARCH ? menu_node[view_node()].label
            : view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label();
    if (!title) title = "";
    u32 size = gos_has(GOS_L, title);
    if (gos_length(size, title) > 290) size = gos_has(GOS_M, title);
    int width = gos_length(size, title);
    if (width > 290) width = 290;
    gos_quad(6, 50, 0, 0, width + 44, width + 30, GOS_RED);
    (void)gos_line(size, 16, 28 - gos_cap[size] / 2, title, 290, GOS_PAPER);
    length = 0U;
    if (view != VIEW_CHOICES && !(view == VIEW_SEARCH && selection == SEARCH_KEYS) && count > 1U &&
        selection < count) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
    } else if (view == VIEW_SEARCH && search_count) {
        length = append_number(text, 0U, search_count);
    }
    if (length) (void)gos_put(GOS_S, width + 54, 24, gos_keep(text, length), length, GOS_AMBER);
    gos_top_instruments();
}

/* ---- the launch ---- */

/* Something is being started: the status the launcher wrote since the last button. */
static int gos_launching(void) {
    return selected_status != gos_seen_status &&
           (string_starts_with(selected_status, "STARTING ") ||
            string_starts_with(selected_status, "OPENING"));
}

/* One frame, drawn where the menu would have been: nothing waits for it, and it
 * stays up while what was started loads. */
static void gos_launch(void) {
    static const u16 streak[][4] = {{0, 70, 280, 3},   {430, 92, 290, 5},  {90, 128, 180, 2},
                                    {520, 160, 200, 3}, {0, 352, 330, 6},  {400, 380, 320, 3},
                                    {60, 404, 240, 2},  {300, 58, 180, 2}};
    const char *name = item_name(item_on_row(selection));
    struct gos_fit fit;
    for (u32 i = 0U; i < GOS_W * GOS_H; i++) gos_buffer[i] = GOS_NIGHT;
    gos_quad(0, GOS_H, 470, 210, 720, 460, 0x3a1450U);
    gos_quad(0, GOS_H, 724, 464, 752, 492, GOS_AMBER);
    for (u32 i = 0U; i < sizeof(streak) / sizeof(streak[0]); i++)
        gos_box(streak[i][0], streak[i][1], streak[i][2], streak[i][3], i & 1U ? GOS_CYAN : GOS_GRID);
    gos_figure(gos_shown, 0, GOS_POWER);
    gos_slant(-20, 118, 470, 92, 36, GOS_RED);
    (void)gos_word(GOS_XL, 40, 146, "LAUNCH", GOS_PAPER);
    gos_slant(-20, 224, 470, 116, 36, GOS_PAPER);
    if (name) {
        gos_fit(&fit, name, 380, 100);
        gos_block(&fit, name, 30, 232, 100, 380, GOS_INK);
    }
    for (int i = 0; i < 9; i++) gos_slant(30 + i * 44, 356, 26, 14, 8, GOS_AMBER);
}

/* ---- a frame ---- */

static __attribute__((noinline)) void gos_compose(void) {
    int moving = (int)gos_step;
    int dx = gos_page_move ? gos_slide[moving] : gos_row_in[moving];
    int walk = gos_page_move ? gos_walk[moving] : 0;
    gos_pool_used = 0U;
    if (gos_launching()) {
        gos_launch();
        return;
    }
    gos_hangar();
    gos_pad();
    gos_figure(gos_shown, walk, gos_power);
    if (view == VIEW_CHOICES) gos_choices(dx);
    else if (view == VIEW_SEARCH && selection == SEARCH_KEYS) gos_typing();
    else {
        if (current_count() && !walk) gos_mark(gos_shown, gos_lock_in[moving]);
        gos_picture(walk);
        gos_list(dx, gos_lock_in[moving]);
        gos_cargo();
    }
    gos_header();
    gos_footer();
}

static void gos_show(void) {
    volatile u64 *to = (volatile u64 *)fb;
    const u64 *from = (const u64 *)gos_buffer;
    for (u32 i = 0U; i < GOS_W * GOS_H / 2U; i++) to[i] = from[i];
    framebuffer_barrier();
    BIRD_PROFILE_RECTANGLE(0, 0, GOS_W, GOS_H);
}

static void gos_swap(u64 now) {
    if (gos_shown == gos_wanted || now - gos_swap_ms < GOS_SWAP_MS) return;
    gos_shown = gos_wanted;
    gos_swap_ms = now;
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    u64 now = boot_ms();
    u32 page = 1U + (u32)view * 65536U + menu_page * 256U + (view == VIEW_GAMES ? view_node() : 0U);
    u32 key = page * 31U + selection + search_key * 7919U;
    gos_wanted = (gos_root() + (view != VIEW_MENU ? 2U : menu_page ? 1U : 0U)) % GOS_MACHINES;
    if (key != gos_key) { /* a press: whatever moved is cut short */
        gos_page_move = page != gos_page;
        gos_step = GOS_MOVES && gos_key && look_may_animate() ? 0U : GOS_STEPS - 1U;
        if (gos_key && gos_power) gos_power = GOS_POWER;
        gos_next_ms = now + GOS_FRAME_MS;
        gos_key = key;
        gos_page = page;
    }
    if (!gos_power && look_may_animate()) gos_power = 1U, gos_next_ms = now + GOS_FRAME_MS;
    gos_load();
    gos_read_card();
    gos_swap(now);
    gos_compose();
    gos_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before the buttons work: the hangar, a dark machine and the name. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    gos_load(); /* now: the early program's paths go dead later */
    if (input_fd >= 0) return 1; /* the whole frame follows at once */
    gos_step = GOS_STEPS - 1U;
    gos_hangar();
    gos_pad();
    gos_figure(0U, 0, gos_power);
    gos_slant(-20, 162, 392, 100, 20, GOS_RED);
    (void)gos_word(GOS_XL, 34, 193, LOOK_SAYS("GOSHAWK"), GOS_PAPER);
    gos_show();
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

static void look_input(void) { gos_seen_status = selected_status; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = 0U, wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (gos_launching()) return timeout_ms; /* the launch stays as it is */
    if (gos_step < GOS_STEPS - 1U || (gos_power && gos_power < GOS_POWER)) due = gos_next_ms;
    else if (gos_key && gos_shown != gos_wanted) due = gos_swap_ms + GOS_SWAP_MS;
    if (!due) return timeout_ms;
    wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int over = look_hold_over(now);
    if (gos_step < GOS_STEPS - 1U || (gos_power && gos_power < GOS_POWER)) {
        if (now < gos_next_ms) return;
        if (gos_step < GOS_STEPS - 1U) gos_step++;
        if (gos_power && gos_power < GOS_POWER) gos_power++;
        gos_next_ms = now + GOS_FRAME_MS;
    } else if (over && !gos_power) { /* applications are ready: power up */
        gos_power = 1U;
        gos_next_ms = now + GOS_FRAME_MS;
    } else if (!gos_key || gos_shown == gos_wanted || now - gos_swap_ms < GOS_SWAP_MS) {
        return;
    }
    if (gos_launching()) return;
    gos_read_card();
    gos_swap(now);
    gos_compose();
    gos_show();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static void gos_quick_fill(int x, int y, int w, int h, int skew, u32 colour) {
    (void)skew;
    gos_box(x, y, w, h, colour);
}

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    u32 pool = gos_pool_used;
    const struct { int x, y, w, h; } at = {112, 52, 496, 376};
    gos_quick_fill(at.x, at.y, at.w, at.h, 0, GOS_GRID);
    gos_quick_fill(at.x + 4, at.y + 4, at.w - 8, at.h - 8, 0, GOS_NIGHT);
    /* a cockpit module: brackets at its corners */
    for (int side = 0; side < 4; side++) {
        int x = side & 1 ? at.x + at.w - 40 : at.x + 12, y = side & 2 ? at.y + at.h - 16 : at.y + 12;
        gos_box(x, y, 28, 4, GOS_CYAN);
        gos_box(side & 1 ? x + 24 : x, side & 2 ? y - 14 : y, 4, 18, GOS_CYAN);
    }
    (void)gos_word(GOS_M, at.x + 32, at.y + 40 - (int)gos_cap[GOS_M] / 2, v->title, GOS_PAPER);
    if (v->battery[0])
        (void)gos_word(GOS_S, at.x + at.w - 40 - gos_width(GOS_S, v->battery, (u32)string_length(v->battery)),
                        at.y + 40 - (int)gos_cap[GOS_S] / 2, v->battery, GOS_SOFT);
    for (int i = 0; i < v->count; i++) {
        int pitch = v->count > 5 ? 43 : 50, y = at.y + 78 + i * pitch, lit = i == v->at, top = y + pitch / 2 - 3 - (int)gos_cap[GOS_M] / 2;
        u32 colour = lit ? GOS_INK : GOS_PAPER;
        if (lit) gos_quick_fill(at.x + 20, y, at.w - 40, pitch > 44 ? 44 : 40, 0, GOS_AMBER);
        (void)gos_line(GOS_M, at.x + 44, top, v->label[i], 270, colour);
        if (i == v->light) {
            int width = gos_width(GOS_M, v->value, (u32)string_length(v->value)), end = at.x + at.w - 66;
            (void)gos_word(GOS_M, end - width, top, v->value, colour);
            (void)gos_word(GOS_M, end - width - 26, top, "<", colour);
            (void)gos_word(GOS_M, end + 8, top, ">", colour);
        }
    }
    (void)gos_word(GOS_S, at.x + 40, at.y + at.h - 38, "A", GOS_CYAN);
    (void)gos_word(GOS_S, at.x + 64, at.y + at.h - 38, v->open, GOS_SOFT);
    (void)gos_word(GOS_S, at.x + 200, at.y + at.h - 38, "B", GOS_RED);
    (void)gos_word(GOS_S, at.x + 224, at.y + at.h - 38, v->back, GOS_SOFT);
    gos_pool_used = pool;
    quick_swap(gos_buffer, (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h});
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}
