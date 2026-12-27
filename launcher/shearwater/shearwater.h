/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Shearwater: games, consoles and the home as covers on a shelf, turned away in
 * depth; a cover straightens up as it is reached. Pages of settings are a plain
 * list. Built only as a look (launcher/bird-look.h). Part of bird-launcher.c.
 *
 * The menu is the launcher's; this file draws. A press draws its first step at
 * once with whatever pictures are already here. Box art is read afterwards, one
 * picture for each turn of the loop, so a press waits for one read at most. */

#include "assets.generated.h"

#define PT_INK 0xf4f7f8U
#define PT_QUIET 0xb4c6cfU
#define PT_FAINT 0x71868fU
#define PT_ACCENT 0xffcf6eU
#define PT_ON_ACCENT 0x10222cU
#define PT_PANEL 0x223a48U

/* A dusk over the sea: deeper towards the bottom. */
static u32 pt_back(int y) {
    u32 r = 24U - (u32)y * 16U / 480U, g = 48U - (u32)y * 30U / 480U, b = 66U - (u32)y * 38U / 480U;
    return r << 16 | g << 8 | b;
}

#include "paint.h"

#define SW_HEAD 56
#define SW_FOOT 438
#define SW_FACE_W 224
#define SW_FACE_H 292
#define SW_MIDDLE 208 /* the covers' middle line */
#define SW_REFLECT 24
#define SW_FACES 10
#define SW_STEP_MS 16U
#ifndef SW_TURN_MS
#define SW_TURN_MS 140U /* 0: the shelf cuts */
#endif
#define SW_REST_MS 70U /* a shelf being run along reads nothing */
#define SW_ROWS 8
#define SW_PITCH 46

enum { SW_UNREAD, SW_ART, SW_NO_ART };

static u32 sw_face[SW_FACES][SW_FACE_W * SW_FACE_H];
/* The sea gradient is fixed across each row. Keep the current body's
 * colours and one cover's weighted background outside its pixel loop. */
static u32 sw_back[PT_H];
static u64 sw_under[PT_H];
static struct {
    u32 item; /* plus one: 0 is empty */
    u32 used;
    int state;
} sw_slot[SW_FACES];

static struct {
    u32 code, selected, count;
    int off, from; /* how far the shelf stands from the chosen cover, 256 a card */
    u64 start, next, due;
    u32 draws, pictures;
    u32 about_tried;
    u64 head_key, body_key, foot_key;
} sw = {.code = ITEM_NONE, .about_tried = ITEM_NONE};

/* Shearwater's changed bands always span the whole screen. Copy four
 * four-pixel quads per iteration, retaining the same presented rectangle. */
static void sw_copy(int y, int h) {
    const xrgb_quad *from = (const xrgb_quad *)(pt_canvas + y * PT_W);
    volatile xrgb_quad *to = (volatile xrgb_quad *)(fb + (u64)y * RG34XX_FB_STRIDE);
    for (int i = 0; i < h * PT_W / 4; i += 4) {
        to[i] = from[i];
        to[i + 1] = from[i + 1];
        to[i + 2] = from[i + 2];
        to[i + 3] = from[i + 3];
    }
    BIRD_PROFILE_RECTANGLE(0, y, PT_W, h);
}

/* The pages of the tree below home are settings and tools: a list. */
static int sw_shelf(void) {
    if (view == VIEW_MENU) return !menu_page;
    return view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD;
}

/* ---- the faces of the covers ---- */

static void sw_paint_face(u32 *face, u32 item) {
    const char *name = item_name(item);
    if (!name) name = "";
    pt_into(face, SW_FACE_W, SW_FACE_H);
    pt_cover(SW_FACE_W, SW_FACE_H, item, name);
    if (item < ITEM_MEDIA) {
        const char *console = catalog_system_name(catalog_entry_system(item));
        (void)pt_line(PT_SMALL, 8, 14, console, SW_FACE_W - 16, PT_INK);
    }
    /* The name low on the cover, on a band dark enough to read on. Smaller
     * letters where a word would not fit on a line. */
    u32 size = pt_longest_word(PT_TITLE, name) <= SW_FACE_W - 20 ? PT_TITLE : PT_ROW;
    if (pt_longest_word(size, name) > SW_FACE_W - 20) size = PT_SMALL;
    int pitch = size == PT_TITLE ? 36 : 26;
    u32 lines = pt_wrapped(size, SW_FACE_W / 2, 0, name, SW_FACE_W - 20, 3U, pitch, 0xff000000U, 1);
    int top = SW_FACE_H - (int)lines * pitch - 22;
    for (int y = top; y < SW_FACE_H; y++)
        for (int x = 0; x < SW_FACE_W; x++)
            face[y * SW_FACE_W + x] = pt_mix(face[y * SW_FACE_W + x], 0U, 120U);
    (void)pt_wrapped(size, SW_FACE_W / 2, top + 16, name, SW_FACE_W - 20, 3U, pitch, PT_INK, 1);
    pt_into_screen();
}

/* The face of an item, from the cache or made now. */
static int sw_slot_of(u32 item) {
    int oldest = 0;
    for (int i = 0; i < SW_FACES; i++) {
        if (sw_slot[i].item == item + 1U) {
            sw_slot[i].used = sw.draws;
            return i;
        }
        if (sw_slot[i].used < sw_slot[oldest].used) oldest = i;
    }
    sw_slot[oldest].item = item + 1U;
    sw_slot[oldest].used = sw.draws;
    sw_slot[oldest].state = item < ITEM_MEDIA ? SW_UNREAD : SW_NO_ART;
    sw_paint_face(sw_face[oldest], item);
    return oldest;
}

/* Above and below a wide cover the card carries on in the cover's own
 * colours, taken from its top and bottom rows and darkened away from it, with a
 * soft shade where the two meet. pt_art still holds the picture. */
static void sw_ground(u32 *face, u32 item, u32 aw, u32 ah, int down) {
    int high = (int)(ah * SW_FACE_W / aw);
    const char *console = catalog_system_name(catalog_entry_system(item));
    for (int side = 0; side < 2; side++) {
        const u32 *row = pt_art + (side ? (ah - 1U - ah / 12U) : ah / 12U) * aw;
        u32 tone[9]; /* eight stretches across, run into each other */
        for (u32 k = 0U; k < 9U; k++) {
            u32 r = 0U, g = 0U, b = 0U;
            for (u32 i = 0U; i < 8U; i++) {
                u32 x = (k * 8U + i) * aw / 72U, p = row[x < aw ? x : aw - 1U];
                r += p >> 16 & 255U, g += p >> 8 & 255U, b += p & 255U;
            }
            tone[k] = (r / 8U) << 16 | (g / 8U) << 8 | b / 8U;
        }
        int from = side ? down + high : 0, to = side ? SW_FACE_H : down;
        for (int y = from; y < to; y++) {
            int away = side ? y - from : to - 1 - y;
            u32 dark = 60U + (u32)away * 2U + (away < 10 ? (u32)(10 - away) * 10U : 0U);
            for (int x = 0; x < SW_FACE_W; x++) {
                u32 at = (u32)x * 8U * 256U / SW_FACE_W, k = at >> 8;
                face[y * SW_FACE_W + x] =
                    pt_mix(pt_mix(tone[k], tone[k + 1U], at & 255U), 0x0b1216U,
                           dark > 230U ? 230U : dark);
            }
        }
    }
    pt_centred(PT_SMALL, SW_FACE_W / 2, SW_FACE_H - 30, console, SW_FACE_W - 16, PT_INK);
}

/* The box art takes the made-up cover's place; where it does not fill the card,
 * the name stays below it. */
static void sw_read_face(int slot) {
    u32 item = sw_slot[slot].item - 1U, aw, ah;
    sw_slot[slot].state = SW_NO_ART;
    const struct art_entry *entry = entry_of_game(item);
    if (!entry || !entry->width || !entry->height) return;
    aw = entry->width, ah = entry->height;
    pt_into(sw_face[slot], SW_FACE_W, SW_FACE_H);
    int high = (int)(ah * SW_FACE_W / aw);
    if (high > SW_FACE_H) high = SW_FACE_H;
    int below = SW_FACE_H - high, down = 0;
    if (below >= 56) {
        /* A wide cover stands in the middle of its card, on its console's
         * colour, the console named under it. The name is under the shelf. */
        pt_fill(0, 0, SW_FACE_W, SW_FACE_H, pt_mix(pt_colour(item), 0U, 150U));
        down = (below - 36) / 2;
    } else {
        pt_fill(0, 0, SW_FACE_W, SW_FACE_H, 0x0b1216U);
        high = SW_FACE_H;
    }
    if (pt_picture(item, 0, 0, down, SW_FACE_W, high)) {
        sw_slot[slot].state = SW_ART;
        if (below >= 56) sw_ground(sw_face[slot], item, aw, ah, down);
    } else sw_paint_face(sw_face[slot], item);
    pt_into_screen();
    sw.pictures++;
}

/* ---- the shelf ---- */

/* At 0, 1, 2, 3 and 4 covers from the middle: the centre's distance, the width
 * and the two edges' heights. The far edge is the one towards the middle. */
static const struct { short cx, w, near, far, shade; } sw_shape[5] = {
    {0, 224, 292, 292, 256},   {188, 118, 264, 212, 210}, {302, 90, 236, 192, 170},
    {390, 72, 214, 176, 130},  {460, 60, 194, 162, 100},
};

static int sw_between(int a, int b, int part) { return a + (b - a) * part / 256; }

/* A cover turned about its upright axis: each column of the face at its own
 * height, taken from the face with the depth in mind, and its reflection. */
static void sw_slant(const u32 *face, int x0, int w, int h0, int h1, int shade) {
    if (shade == 256 && w == SW_FACE_W && h0 == SW_FACE_H && h1 == SW_FACE_H) {
        /* The straight, native-size cover is an exact 1:1 mapping: integral
         * top and bottom, horizontal sample x, vertical step 65536. */
        int first = x0 < 0 ? 0 : x0, last = x0 + w < PT_W ? x0 + w : PT_W;
        int top = SW_MIDDLE - SW_FACE_H / 2, bottom = top + SW_FACE_H;
        if (first >= last) return;
        typedef u32 sw_four __attribute__((vector_size(16),aligned(4),may_alias));
        for (int y = 0; y < SW_FACE_H; y++) {
            const u32 *from = face + y * SW_FACE_W + (first - x0);
            u32 *out = pt_canvas + (top + y) * PT_W + first;
            int x = first;
            for (; x + 4 <= last; x += 4, out += 4, from += 4) *(sw_four *)out = *(const sw_four *)from;
            for (; x < last; x++) *out++ = *from++;
        }
        for (int k = 0; k < SW_REFLECT && bottom + 3 + k < SW_FOOT; k++) {
            int y = bottom + 3 + k;
            const u32 *from = face + (SW_FACE_H - 1 - k) * SW_FACE_W + (first - x0);
            u32 *out = pt_canvas + y * PT_W + first;
            u32 light = (u32)(SW_REFLECT - k) * 70U / SW_REFLECT;
            for (int x = first; x < last; x++) *out++ = pt_mix(sw_back[y], *from++, light);
        }
        return;
    }
    if (shade < 256) {
        u32 under = 256U - (u32)shade;
        for (int y = SW_HEAD; y < SW_FOOT; y++) {
            u32 rb = (sw_back[y] & 0xff00ffU) * under;
            u32 g = (sw_back[y] & 0x00ff00U) * under;
            sw_under[y] = (u64)rb | (u64)g << 32;
        }
    }
    for (int x = x0 < 0 ? 0 : x0; x < x0 + w && x < PT_W; x++) {
        u32 t = (u32)(((x - x0) * 2 + 1) * 32768 / w); /* of 65536 */
        u32 height = (u32)(((u64)h0 * (65536U - t) + (u64)h1 * t) >> 8); /* 256ths */
        u64 far = (u64)t * (u32)h1;
        u32 u = (u32)(far * SW_FACE_W / ((u64)(65536U - t) * (u32)h0 + far));
        int top = SW_MIDDLE * 256 - (int)height / 2, bottom = top + (int)height;
        u32 step = (u32)(((u64)SW_FACE_H << 24) / height); /* 65536ths of a face row */
        const u32 *column = face + (u < SW_FACE_W ? u : SW_FACE_W - 1U);
        int first = (top + 255) >> 8, last = bottom >> 8;
        u32 v = (u32)(((u64)(first * 256 - top) * step) >> 8);
        /* Every interior sample is strictly before bottom. With step
         * rounded down this keeps v below the last source-row boundary. */
        u32 *out = pt_canvas + first * PT_W + x;
        if (shade >= 256) {
            for (int y = first; y < last; y++, v += step, out += PT_W)
                *out = column[(v >> 16) * SW_FACE_W];
        } else {
            for (int y = first; y < last; y++, v += step, out += PT_W) {
                u32 px = column[(v >> 16) * SW_FACE_W];
                /* Two separated 32-bit lanes: both weighted sums fit their
                 * lane because the weights total 256. */
                u64 lanes = (u64)(px & 0xff00ffU) | (u64)(px & 0x00ff00U) << 32;
                u64 mix = sw_under[y] + lanes * (u32)shade;
                *out = ((u32)(mix >> 8) & 0xff00ffU) | ((u32)(mix >> 40) & 0x00ff00U);
            }
        }
        /* The part pixels at both ends, so a slanted edge is smooth. */
        if (top & 255) {
            u32 *to = &pt_canvas[(first - 1) * PT_W + x];
            *to = pt_mix(*to, pt_mix(sw_back[first - 1], column[0], (u32)shade),
                         256U - (u32)(top & 255));
        }
        if (bottom & 255) {
            u32 *to = &pt_canvas[last * PT_W + x];
            *to = pt_mix(*to, pt_mix(sw_back[last], column[(SW_FACE_H - 1U) * SW_FACE_W], (u32)shade),
                         (u32)(bottom & 255));
        }
        for (int k = 0; k < SW_REFLECT && last + 3 + k < SW_FOOT; k++) {
            u32 row = SW_FACE_H - 1U - (u32)(((u64)k * step) >> 16);
            int y = last + 3 + k;
            pt_canvas[y * PT_W + x] =
                pt_mix(sw_back[y], column[row * SW_FACE_W],
                       (u32)((SW_REFLECT - k) * 70 / SW_REFLECT * shade) >> 8);
        }
    }
}

static void sw_card(u32 row, int d) {
    int side = d < 0 ? -1 : 1, far = d < 0 ? -d : d;
    int at = far >> 8, part = far & 255;
    if (at >= 4) return;
    int cx = PT_W / 2 + side * sw_between(sw_shape[at].cx, sw_shape[at + 1].cx, part);
    int w = sw_between(sw_shape[at].w, sw_shape[at + 1].w, part);
    int near = sw_between(sw_shape[at].near, sw_shape[at + 1].near, part);
    int away = sw_between(sw_shape[at].far, sw_shape[at + 1].far, part);
    int shade = sw_between(sw_shape[at].shade, sw_shape[at + 1].shade, part);
    /* What can't be opened yet stands in the dark, as its row is faint in the plain menu. */
    if (view == VIEW_MENU && row_is_muted(row)) shade = shade / 2;
    int slot = sw_slot_of(item_on_row(row));
    /* Left of the middle the outer edge is the left one. */
    sw_slant(sw_face[slot], cx - w / 2, w, side < 0 ? near : away, side < 0 ? away : near, shade);
}

static void sw_cards(void) {
    u32 count = current_count();
    int at = (int)selection * 256 + sw.off;
    /* Farthest first, so nearer covers lie over them. */
    for (int ring = 5; ring >= 0; ring--) {
        for (int side = -1; side <= 1; side += 2) {
            int row = (at + 128) / 256 + side * ring;
            if ((!ring && side > 0) || row < 0 || row >= (int)count) continue;
            sw_card((u32)row, row * 256 - at);
        }
    }
    if (!sw.off && selection < count) {
        int x = PT_W / 2 - SW_FACE_W / 2 - 4, y = SW_MIDDLE - SW_FACE_H / 2 - 4;
        pt_fill(x, y, SW_FACE_W + 8, 4, PT_ACCENT);
        pt_fill(x, y + SW_FACE_H + 4, SW_FACE_W + 8, 4, PT_ACCENT);
        pt_fill(x, y, 4, SW_FACE_H + 8, PT_ACCENT);
        pt_fill(x + SW_FACE_W + 4, y, 4, SW_FACE_H + 8, PT_ACCENT);
    }
}

/* Under the shelf: the chosen one's name and a line about it. */
static void sw_caption(void) {
    u32 item = item_on_row(selection);
    const char *name = item == ITEM_NONE ? 0 : item_name(item);
    char line[96];
    /* A row of the tree has its name on its cover already. */
    if (!name || (item >= ITEM_NODE && item < ITEM_SYSTEM)) return;
    line[0] = 0;
    if (item < ITEM_MEDIA) {
        pt_facts(item, line, sizeof(line));
    }
    int marked = item < ITEM_MEDIA && pt_marked(selection, item);
    pt_centred(PT_TITLE, PT_W / 2, 386, name, PT_W - 60, PT_INK);
    if (line[0]) pt_centred(PT_SMALL, PT_W / 2, 420, line, PT_W - 60, PT_QUIET);
    if (marked) pt_round(PT_W - 26, 392, 12, 12, 6, PT_ACCENT);
}

/* ---- the list ---- */

static u32 sw_first(void) {
    u32 count = current_count();
    if (count <= SW_ROWS || selection < SW_ROWS / 2U) return 0U;
    u32 first = selection - SW_ROWS / 2U;
    return first > count - SW_ROWS ? count - SW_ROWS : first;
}

static void sw_list(void) {
    u32 count = current_count(), first = sw_first();
    int high = SW_PITCH * (int)(count < SW_ROWS ? count : SW_ROWS);
    int y = SW_HEAD + (SW_FOOT - SW_HEAD - high) / 2;
    for (u32 row = first; row < count && row < first + SW_ROWS; row++, y += SW_PITCH) {
        u32 item = item_on_row(row);
        const char *name = item_name(item), *value;
        int changes, lit = row == selection, end = PT_W - 44;
        u32 tone = lit ? PT_ON_ACCENT : PT_INK;
        if (!name) continue;
        if (view == VIEW_MENU && row_is_muted(row) && !lit) tone = PT_FAINT;
        pt_round(24, y + 3, PT_W - 48, SW_PITCH - 6, 14, lit ? PT_ACCENT : PT_PANEL);
        if (pt_marked(row, item)) pt_round(end - 10, y + 18, 10, 10, 5, tone), end -= 22;
        value = pt_value(item, &name, &changes);
        if (value) {
            int wide = pt_wide(PT_ROW, value);
            if (wide > 300) wide = 300;
            if (lit && changes) (void)pt_word(PT_ROW, end - 10, y + 15, ">", tone), end -= 24;
            (void)pt_line(PT_ROW, end - wide, y + 15, value, wide, tone);
            end -= wide + 14;
            if (lit && changes) (void)pt_word(PT_ROW, end - 10, y + 15, "<", tone), end -= 24;
        }
        (void)pt_line(PT_ROW, 44, y + 15, name, end - 44, tone);
    }
}

/* ---- the screen ---- */

static void sw_head(void) {
    struct pt_top top;
    int end = PT_W - 20;
    pt_top_now(&top);
    u64 key = pt_top_key(&top);
    if (key == sw.head_key) return;
    sw.head_key = key;
    pt_clear(0, SW_HEAD);
    end -= pt_wide(PT_ROW, top.charge);
    (void)pt_word(PT_ROW, end, 18, top.charge, PT_QUIET);
    if (menu_marks & (MARK_SHOWN))
        end = draw_bar_smooth(shearwater_mark_put, end - 6, 16, PT_QUIET, BAR_BOLD) - 6;
    if (top.at[0]) {
        end -= pt_wide(PT_ROW, top.at) + 22;
        (void)pt_word(PT_ROW, end, 18, top.at, PT_QUIET);
    }
    (void)pt_line(PT_TITLE, 20, top.note ? 8 : 15, top.title, end - 40, PT_INK);
    if (top.note) (void)pt_line(PT_SMALL, 20, 40, top.note, end - 40, PT_ACCENT);
    sw_copy(0, SW_HEAD);
}

static u64 sw_body_key(void) {
    u32 count = current_count();
    u64 key = pt_hash(pt_hash(pt_hash(view_code(), selection), count), (u64)(sw.off + 100000));
    if (pt_special()) return pt_hash(key, pt_special_key());
    key = pt_hash(pt_hash(key, sw.pictures), pt_about_of);
    /* On the shelf, the covers in sight. */
    u32 first = sw_shelf() ? (selection > 3U ? selection - 3U : 0U) : sw_first();
    u32 last = sw_shelf() ? selection + 4U : first + SW_ROWS;
    for (u32 row = first; row < last && row < count; row++) {
        u32 item = item_on_row(row);
        const char *name = item_name(item), *value;
        int changes;
        value = pt_value(item, &name, &changes);
        key = pt_hash_text(pt_hash_text(pt_hash(key, item), name), value);
        key = pt_hash(key, (u64)pt_marked(row, item) |
                               (u64)(view == VIEW_MENU && row_is_muted(row)) << 1);
    }
    return key;
}

static void sw_body(void) {
    u64 key = sw_body_key();
    if (key == sw.body_key) return;
    sw.body_key = key;
    sw.draws++;
    for (int y = SW_HEAD; y < SW_FOOT; y++) {
        sw_back[y] = pt_back(y);
        pt_fill(0, y, PT_W, 1, sw_back[y]);
    }
    if (pt_special()) {
        if (view == VIEW_CHOICES) pt_choose(SW_HEAD);
        else pt_typing(SW_HEAD);
    } else if (!current_count()) {
        if (view != VIEW_MENU)
            pt_centred(PT_TITLE, PT_W / 2, 220, menu_word[WORD_LOADING], PT_W - 40, PT_QUIET);
    } else if (sw_shelf()) {
        sw_cards();
        sw_caption();
    } else {
        sw_list();
    }
    sw_copy(SW_HEAD, SW_FOOT - SW_HEAD);
}

static void sw_foot(void) {
    u64 key = pt_hints(SW_FOOT + 9, 0);
    if (key == sw.foot_key) return;
    sw.foot_key = key;
    pt_clear(SW_FOOT, PT_H - SW_FOOT);
    (void)pt_hints(SW_FOOT + 9, 1);
    sw_copy(SW_FOOT, PT_H - SW_FOOT);
}

static void sw_forget(void) {
    sw.head_key = sw.body_key = sw.foot_key = 0U;
}

static void sw_compose(void) {
    sw_head();
    sw_body();
    sw_foot();
    framebuffer_barrier();
}

/* The first picture the shelf still lacks, nearest the middle first, or -1. */
static int sw_wanted(void) {
    if (!pt_art_allowed() || !sw_shelf()) return -1;
    u32 count = current_count();
    for (int ring = 0; ring <= 6; ring++) {
        int row = (int)selection + ((ring & 1) ? (ring + 1) / 2 : -(ring / 2));
        if (row < 0 || row >= (int)count || item_on_row((u32)row) >= ITEM_MEDIA) continue;
        for (int i = 0; i < SW_FACES; i++)
            if (sw_slot[i].item == item_on_row((u32)row) + 1U && sw_slot[i].state == SW_UNREAD)
                return i;
    }
    return -1;
}

static int sw_wants_about(void) {
    u32 item;
    if (!pt_art_allowed() || !sw_shelf() || selection >= current_count()) return 0;
    item = item_on_row(selection);
    return item < ITEM_MEDIA && sw.about_tried != item;
}

/* The screen as it stands now. The first step of a turn is drawn here, so a
 * press shows at once. */
static void sw_show(void) {
    u64 now = boot_ms();
    u32 code = view_code(), count = current_count();
    int moving = look_may_animate() && SW_TURN_MS != 0U;
    /* The card's library has taken over: the same numbers are other games. */
    static const char *words;
    if (pt_library != catalog.pool || words != menu_node[MENU_NODE_PLAY].label) {
        /* another library, or the menu's words in another language */
        words = menu_node[MENU_NODE_PLAY].label;
        pt_library = catalog.pool;
        for (int i = 0; i < SW_FACES; i++) sw_slot[i].item = 0U, sw_slot[i].used = 0U;
        pt_about_of = sw.about_tried = ITEM_NONE;
        sw_forget();
    }
    if (code != sw.code || selection != sw.selected) {
        int cards = 0;
        if (code == sw.code && count == sw.count) {
            cards = (int)selection - (int)sw.selected;
            /* Past one end is the other: one step, not the whole shelf. */
            if (count > 2U && cards == (int)count - 1) cards = -1;
            else if (count > 2U && cards == 1 - (int)count) cards = 1;
        } else if (sw.code != ITEM_NONE) {
            cards = 1; /* another place slides in by one cover */
            sw.off = 0;
        }
        int off = sw.off - cards * 256;
        off = off > 512 ? 512 : off < -512 ? -512 : off;
        sw.off = 0;
        sw.start = 0U;
        if (moving && sw_shelf() && off) {
            sw.from = off;
            sw.start = now - SW_STEP_MS;
            sw.off = off * (int)(256U - pt_eased(SW_STEP_MS, SW_TURN_MS)) / 256;
            sw.next = now + SW_STEP_MS;
        }
        sw.code = code, sw.selected = selection, sw.count = count;
        sw.due = now + SW_REST_MS;
    }
    sw_compose();
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    sw_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before the buttons work: the sea. After, the whole frame follows
 * at once. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    sw_forget();
    if (input_fd >= 0) return 1;
    pt_clear(0, PT_H);
#ifdef BIRD_GOODBYE
    pt_centred(PT_TITLE, PT_W / 2, 220, LOOK_SAYS("HOME"), PT_W, PT_INK);
#endif
    sw_copy(0, PT_H);
    framebuffer_barrier();
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms();
    if (sw.start) timeout_ms = pt_until(sw.next, now, timeout_ms);
    else if (sw_wanted() >= 0 || sw_wants_about()) timeout_ms = pt_until(sw.due, now, timeout_ms);
    return look_hold_timeout(now, timeout_ms);
}

static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) sw.due = now;
    if (sw.start) {
        if (now < sw.next) return;
        sw.next = now + SW_STEP_MS;
        u32 at = pt_eased(now - sw.start, SW_TURN_MS);
        sw.off = sw.from * (int)(256U - at) / 256;
        if (at >= 256U) sw.start = 0U, sw.off = 0;
        sw_compose();
        return;
    }
    if (now < sw.due) return;
    int slot = sw_wanted();
    if (slot >= 0) {
        sw_read_face(slot);
        sw_compose();
    } else if (sw_wants_about()) {
        sw.about_tried = item_on_row(selection);
        pt_read_about(sw.about_tried);
        sw_compose();
    }
}

/* For counting a whole frame's cost (tools/look/film.c). */
static void sw_redraw(void) {
    sw_forget();
    sw_compose();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A small shelf: covers leaning at the panel's side, and the chosen line stands
 * out of its row. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0xd9685aU, 0x3f9b8fU, 0xd8a23cU, 0x5a7fc4U, 0x8a67acU, 0x4f6d7aU};
    int h = 116 + v->count * 48, x0 = 140, x1 = 580, top = (PT_H - h) / 2, bottom = top + h;
    pt_into((u32 *)(void *)fb, PT_W, PT_H);
    pt_round(x0 - 2, top - 2, x1 - x0 + 4, h + 4, 20, PT_FAINT);
    pt_round(x0, top, x1 - x0, h, 18, pt_back(top));
    (void)pt_word(PT_TITLE, x0 + 24, top + 20, v->title, PT_INK);
    if (v->battery[0])
        (void)pt_word(PT_SMALL, x1 - 24 - pt_wide(PT_SMALL, v->battery), top + 26, v->battery, PT_QUIET);
    for (int row = 0; row < v->count; row++) {
        int y = top + 62 + row * 48, lit = row == v->at;
        int left = x0 + (lit ? 62 : 84), right = x1 - (lit ? 14 : 34);
        u32 tone = lit ? PT_ON_ACCENT : PT_INK;
        /* The cover on the shelf: slanted, or upright when it is reached. */
        for (int line = 0; line < 40; line++) {
            int lean = lit ? 0 : (40 - line) / 4;
            pt_fill(x0 + 22 + lean, y + 1 + line, lit ? 30 : 22, 1,
                    lit ? hue[row] : pt_mix(pt_back(top), hue[row], 170U));
        }
        pt_round(left, y + 2, right - left, 40, 12, lit ? PT_ACCENT : PT_PANEL);
        int end = right - 16;
        if (row == v->light) {
            (void)pt_word(PT_ROW, end - 10, y + 13, ">", tone), end -= 22;
            end -= pt_wide(PT_ROW, v->value);
            (void)pt_word(PT_ROW, end, y + 13, v->value, tone);
            (void)pt_word(PT_ROW, end - 20, y + 13, "<", tone), end -= 34;
        }
        (void)pt_line(PT_ROW, left + 18, y + 13, v->label[row], end - left - 18, tone);
    }
    int x = x0 + 26, y = bottom - 34;
    x = pt_word(PT_SMALL, x, y, "A ", PT_ACCENT);
    x = pt_word(PT_SMALL, x + 4, y, v->open, PT_QUIET) + 26;
    x = pt_word(PT_SMALL, x, y, "B ", PT_ACCENT);
    (void)pt_word(PT_SMALL, x + 4, y, v->back, PT_QUIET);
    pt_into_screen();
    return (struct quick_rect){x0 - 2, top - 2, x1 + 2, bottom + 2};
}
