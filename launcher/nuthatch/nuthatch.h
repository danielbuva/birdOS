/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Nuthatch: the menu as a vending machine (apps/nuthatch/README.md). Home is
 * nine lit compartments behind glass, a packet on a coil in each, with its
 * letter and number. Inside a root the rows are packets on shelves. A drops the
 * chosen packet into the tray, where it stays: the tray holds the way you came.
 * B lifts it back to where it was. The page asked for is on the screen from the
 * first frame; only the packet is still in the air. Nothing wakes at rest.
 *
 * A page is drawn once, out of sight. A frame of a drop copies it and draws one
 * packet over it. Only screen lines that differ from the last frame are
 * written. Built only as a look; part of bird-launcher.c. All drawing is our
 * own; the letters and icons are xmbird's generated tables. */

#define INK_PAPER 0x17222eU      /* the dark behind the glass */
#define INK_TEXT 0xfff6e4U
#define INK_SOFT 0x9fb0c2U
#define INK_BACK 0x26384cU
#include "../fantail/draw.h"
#include "../flock/consoles.h"

#ifndef NDROP_MS
#define NDROP_MS 230U       /* 0: nothing falls */
#endif
#define NFRAME_MS 16U
#define NBODY 0x3b5a7aU          /* a nuthatch's back */
#define NTRIM 0xd0773cU          /* and its breast */
#define NCHROME 0xc9d4deU
#define NDARK 0x0e151dU
#define NLIT 0xffd66bU
#define NWIN 536                 /* the right edge of the window */
#define NSHELF 57
#define NSHELVES 6
#define NTRAY 392                /* the tray's top */
#define NCRUMBS 4

struct nh_rect { int x, y, w, h; };

static u32 nh_page[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 nh_out[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} nh_scratch;

static struct {
    int shown, flip;
    u32 view, page, place, level;
    int way;                    /* 1 falls into the tray, -1 goes back up, 0 at rest */
    struct nh_rect lit;         /* the chosen packet on this page */
    struct nh_rect from, to;    /* the packet in the air */
    u32 hue, icon;              /* of it */
    u32 lit_hue, lit_icon;      /* of the chosen one */
    u32 crumb_icon[NCRUMBS], crumb_hue[NCRUMBS], crumbs;
    u64 started, next, foot;
} nh_at;

static void nh_centre(const struct ink_font *font, int cx, int y, const char *text, u32 tone,
                      int limit) {
    int width = ink_width(font, text);
    if (width > limit) width = limit;
    (void)ink_text(font, cx - width / 2, y, text, tone, limit);
}

/* These fixed-size square icons all use the same horizontal sampling on
 * each row. Work out its source indices and weights once. */
static void nh_icon(int cx, int cy, u32 icon, int size, u32 tone) {
    if (size <= 0) return;
    if (size > 64) { ink_icon(cx, cy, icon, size, tone); return; }
    const int half = XMB_ICON_SIZE / 2;
    const u8 *mask = xmb_icons_half + icon * (XMB_ICON_SIZE * XMB_ICON_SIZE / 4);
    int x = cx - size / 2, y = cy - size / 2;
    u32 step = ((u32)half << 16) / (u32)size;
    int from = x < 0 ? -x : 0, to = x + size > ink_w ? ink_w - x : size;
    int top = y < ink_top ? ink_top - y : 0, bottom = y + size > ink_end ? ink_end - y : size;
    /* The biggest caller is the 64-pixel preview. */
    struct { u32 lo, hi, fx; } sample[64];
    for (int col = from; col < to; col++) {
        u32 u = (u32)col * step, lo = u >> 16;
        sample[col].lo = lo;
        sample[col].hi = lo + 1U < (u32)half ? lo + 1U : lo;
        sample[col].fx = u >> 8 & 255U;
    }
    for (int row = top; row < bottom; row++) {
        u32 v = (u32)row * step, fy = v >> 8 & 255U;
        const u8 *upper = mask + (v >> 16) * (u32)half;
        const u8 *lower = (int)(v >> 16) + 1 < half ? upper + half : upper;
        u32 *out = ink_to + (y + row) * ink_w;
        for (int col = from; col < to; col++) {
            u32 lo = sample[col].lo, hi = sample[col].hi, fx = sample[col].fx;
            u32 a = ((upper[lo] * (256U - fx) + upper[hi] * fx) * (256U - fy) +
                     (lower[lo] * (256U - fx) + lower[hi] * fx) * fy) >> 16;
            if (a) out[x + col] = ink_mix(out[x + col], tone, a);
        }
    }
}

/* A packet: a bag with crimped ends and a shine down one side. */
static void nh_packet(struct nh_rect r, u32 hue) {
    int tooth = r.h > 60 ? 6 : 4;
    u32 dark = ink_mix(hue, 0x000000U, 70U), light = ink_mix(hue, 0xffffffU, 60U);
    ink_fill(r.x, r.y + tooth, r.x + r.w, r.y + r.h - tooth, hue, 256U);
    /* Each top and mirrored bottom crimp row has the same two spans per
     * tooth period. Paint contiguous spans rather than individual columns. */
    for (int j = 0; j < tooth; j++) {
        int top = r.y + j, bottom = r.y + r.h - 1 - j;
        for (int base = r.x; base < r.x + r.w; base += 2 * tooth) {
            int end = r.x + r.w < base + 2 * tooth ? r.x + r.w : base + 2 * tooth;
            int mid = base + j + 1 < end ? base + j + 1 : end;
            int tail = base + 2 * tooth - j;
            ink_fill(base, top, mid, top + 1, dark, 256U);
            ink_fill(tail, top, end, top + 1, dark, 256U);
            ink_fill(base, bottom, mid, bottom + 1, dark, 256U);
            ink_fill(tail, bottom, end, bottom + 1, dark, 256U);
        }
    }
    ink_fill(r.x, r.y + tooth, r.x + r.w, r.y + tooth + 2, light, 256U);
    ink_fill(r.x, r.y + r.h - tooth - 2, r.x + r.w, r.y + r.h - tooth, dark, 256U);
    ink_fill(r.x + 4, r.y + tooth + 4, r.x + 4 + r.w / 12 + 1, r.y + r.h - tooth - 4, 0xffffffU, 56U);
    ink_fill(r.x + r.w - 4, r.y + tooth, r.x + r.w, r.y + r.h - tooth, 0x000000U, 40U);
}

/* The spring repeats the same two short segments. Their origins and all
 * destination pixels are integral, so translating a tooth does not change
 * the original floating distance or coverage. Keep only covered points for
 * this coil and paint them in the original segment order. */
struct nh_spring_dot { short x, y; u16 alpha; };
static int nh_spring_points(struct nh_spring_dot *dots, int cap, int high, int second) {
    float ax = second ? (float)(high / 2) : 0.0f, ay = second ? -(float)high : 0.0f;
    float bx = second ? (float)(high + 2) : (float)(high / 2), by = second ? 0.0f : -(float)high;
    float r = second ? 0.9f : 1.6f;
    float dx = bx - ax, dy = by - ay, len = dx * dx + dy * dy, inv = 1.0f / len;
    float in = (r - 0.5f) * (r - 0.5f), out = (r + 0.5f) * (r + 0.5f);
    int count = 0;
    for (int y = -high - 3; y <= 3; y++) {
        float py = (float)y + 0.5f - ay;
        for (int x = (int)ax - 3; x <= (int)bx + 3; x++) {
            float px = (float)x + 0.5f - ax;
            float t = (px * dx + py * dy) * inv;
            t = t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t;
            float ex = px - t * dx, ey = py - t * dy, d = ex * ex + ey * ey;
            if (d >= out) continue;
            u32 alpha = d <= in ? 256U : (u32)((r + 0.5f - ink_sqrt(d)) * 256.0f);
            if (!alpha) continue;
            if (count == cap) return -1;
            dots[count++] = (struct nh_spring_dot){(short)x, (short)y, (u16)alpha};
        }
    }
    return count;
}

static void nh_coil(int x0, int x1, int y, int high, u32 tone) {
    int step = high + 2;
    if (x0 + step > x1) return;
    if (high > 0 && high <= 18 && x0 + step * 2 <= x1) {
        struct nh_spring_dot dots[2][256];
        int count[2] = {nh_spring_points(dots[0], 256, high, 0),
                        nh_spring_points(dots[1], 256, high, 1)};
        if (count[0] >= 0 && count[1] >= 0) {
            u32 color[2] = {tone, ink_mix(tone, NDARK, 130U)};
            for (int x = x0; x + step <= x1; x += step)
                for (int side = 0; side < 2; side++)
                    for (int i = 0; i < count[side]; i++) {
                        int px = x + dots[side][i].x, py = y + dots[side][i].y;
                        if (px < 0 || px >= ink_w || py < ink_top || py >= ink_end) continue;
                        u32 *at = ink_to + py * ink_w + px;
                        u32 alpha = dots[side][i].alpha;
                        *at = alpha >= 256U ? color[side] : ink_mix(*at, color[side], alpha);
                    }
            return;
        }
    }
    for (int x = x0; x + step <= x1; x += step) {
        ink_segment((float)x, (float)y, (float)(x + high / 2), (float)(y - high), 1.6f, tone);
        ink_segment((float)(x + high / 2), (float)(y - high), (float)(x + step), (float)y, 0.9f,
                    ink_mix(tone, NDARK, 130U));
    }
}

/* A nuthatch walks down a trunk head first: ours does, down the machine's
 * rail. Tail at the top, blue back, rusty flank, black stripe through the eye,
 * the beak held out. */
static void nh_bird(int x, int y) {
    float fx = (float)x, fy = (float)y;
    u32 back = 0x8fb4dcU;
    ink_fill(x - 19, y - 62, x - 13, y + 62, NCHROME, 200U);
    ink_fill(x - 14, y - 62, x - 13, y + 62, NDARK, 120U);
    ink_segment(fx - 4.0f, fy - 30.0f, fx - 1.0f, fy - 50.0f, 6.0f, back);   /* tail */
    ink_segment(fx + 2.0f, fy - 24.0f, fx + 2.0f, fy + 8.0f, 16.0f, back);   /* body */
    ink_segment(fx + 10.0f, fy - 20.0f, fx + 9.0f, fy + 12.0f, 10.0f, 0xfbf1e2U);
    ink_segment(fx + 11.0f, fy - 30.0f, fx + 11.0f, fy - 16.0f, 7.0f, NTRIM);
    ink_segment(fx - 2.0f, fy - 22.0f, fx - 4.0f, fy + 2.0f, 6.0f, 0x55779eU); /* wing */
    ink_disc(fx + 3.0f, fy + 22.0f, 15.0f, back);                             /* head */
    ink_segment(fx + 9.0f, fy + 16.0f, fx + 12.0f, fy + 25.0f, 6.5f, 0xfbf1e2U); /* cheek */
    ink_segment(fx - 3.0f, fy + 24.0f, fx + 14.0f, fy + 30.0f, 3.6f, 0x141b24U); /* eye stripe */
    ink_disc(fx + 9.0f, fy + 27.0f, 2.4f, 0xffffffU);
    ink_disc(fx + 9.0f, fy + 27.0f, 1.2f, 0x141b24U);
    ink_segment(fx + 14.0f, fy + 31.0f, fx + 27.0f, fy + 43.0f, 2.6f, 0x222a34U); /* beak */
    ink_segment(fx - 10.0f, fy - 8.0f, fx - 17.0f, fy - 10.0f, 2.0f, NLIT);   /* feet */
    ink_segment(fx - 10.0f, fy + 6.0f, fx - 17.0f, fy + 9.0f, 2.0f, NLIT);
}

/* The machine itself: the body, the window, the panel and the tray. */
static void nh_case(void) {
    /* The window and tray overwrite their opaque middle rectangles. Leave
     * those pixels to the boxes below instead of painting the body twice. */
    ink_fill(0, 0, INK_SW, 40, NBODY, 256U);
    ink_fill(0, 40, 20, NTRAY - 4, NBODY, 256U);
    ink_fill(NWIN - 10, 40, INK_SW, NTRAY - 4, NBODY, 256U);
    ink_fill(0, NTRAY - 4, INK_SW, NTRAY, NBODY, 256U);
    ink_fill(0, NTRAY, 24, INK_FOOT - 4, NBODY, 256U);
    ink_fill(NWIN - 14, NTRAY, INK_SW, INK_FOOT - 4, NBODY, 256U);
    ink_fill(0, INK_FOOT - 4, INK_SW, INK_FOOT, NBODY, 256U);
    ink_fill(0, 0, INK_SW, 4, NTRIM, 256U);
    ink_fill(0, 4, 4, INK_FOOT, ink_mix(NBODY, 0xffffffU, 40U), 256U);
    ink_fill(INK_SW - 4, 4, INK_SW, INK_FOOT, NDARK, 90U);
    /* The inside glass box covers its middle, including the full inner
     * rectangle x=22..NWIN-12. Leave that middle to the inner box. */
    for (int y = 40; y < NTRAY - 4; y++) {
        int d = y < 50 ? 50 - y : y > NTRAY - 15 ? y - (NTRAY - 15) : 0;
        int in = 0;
        while (d && (10 - in) * (10 - in) + d * d > 110) in++;
        if (y >= 44 && y < NTRAY - 8) {
            ink_fill(10 + in, y, 22, y + 1, NCHROME, 256U);
            ink_fill(NWIN - 12, y, NWIN - in, y + 1, NCHROME, 256U);
        } else {
            ink_fill(10 + in, y, NWIN - in, y + 1, NCHROME, 256U);
        }
    }
    ink_box(14, 44, NWIN - 4, NTRAY - 8, 8, INK_PAPER);
    ink_box(14, NTRAY, NWIN - 4, INK_FOOT - 4, 10, NDARK);
    ink_fill(20, NTRAY + 3, NWIN - 10, NTRAY + 5, NCHROME, 120U);
}

/* Light across the glass, after what stands behind it. */
static void nh_glass(void) {
    for (int y = 46; y < NTRAY - 10; y++) {
        int x = 470 - (y - 46);
        u32 *row = ink_to + y * ink_w;
        for (int i = 0; i < 26; i++) row[x + i] = ink_mix(row[x + i], 0xffffffU, 14U);
        for (int i = 34; i < 42; i++) row[x + i] = ink_mix(row[x + i], 0xffffffU, 10U);
    }
}

/* The display on the panel: a name, a line under it, the clock. */
static void nh_display(const char *code, const char *name, const char *note) {
    int x0 = 546, x1 = INK_SW - 10;
    ink_box(x0, 40, x1, 152, 8, NCHROME);
    ink_box(x0 + 3, 43, x1 - 3, 149, 6, 0x0b2318U);
    (void)ink_text(&ink_big, x0 + 12, 64, code, 0x86ffb0U, x1 - x0 - 24);
    (void)ink_text(ink_width(&ink_mid, name) > x1 - x0 - 24 ? &ink_small : &ink_mid, x0 + 12, 98,
                   name, 0x86ffb0U, x1 - x0 - 24);
    (void)ink_text(&ink_small, x0 + 12, 128, note, 0x4fae74U, x1 - x0 - 24);
}

static void nh_coins(void) {
    int cx = 628;
    ink_box(cx - 40, 398, cx + 40, 428, 6, NCHROME);
    ink_box(cx - 24, 409, cx + 24, 417, 4, NDARK);
}

/* The keys, A to C and 1 to 3, the two of the code lit. */
static void nh_keypad(u32 row, u32 column) {
    for (u32 i = 0U; i < 6U; i++) {
        int x = 560 + (int)(i % 3U) * 48, y = 176 + (int)(i / 3U) * 48;
        char key[2] = {(char)(i < 3U ? 'A' + i : '1' + i - 3U), 0};
        int lit = i < 3U ? i == row : i - 3U == column;
        ink_box(x, y, x + 40, y + 40, 8, NDARK);
        ink_box(x + 2, y + 1, x + 38, y + 36, 7, lit ? NLIT : NCHROME);
        nh_centre(&ink_mid, x + 20, y + 19, key, NDARK, 36);
    }
}

static struct nh_rect nh_cell(u32 i) {
    struct nh_rect r = {20 + (int)(i % 3U) * 170, 50 + (int)(i / 3U) * 111, 164, 107};
    return r;
}

/* Where the n-th thing of the tray lies. */
static struct nh_rect nh_crumb(u32 n) {
    struct nh_rect r = {24 + (int)n * 126, NTRAY + 9, 118, 30};
    return r;
}

/* A game or a console on Home (docs/MENU.md, Home style) is a packet of its
 * own: the console's colour, and the game's cover or the console's drawing. */
#define COVER_PIX 128U
#define COVER_SLOTS 10U
#include "../bird-covers.h"

/* The console an item is of, or the number of consoles: none. */
static u32 nh_system(u32 item) {
    if (item < ITEM_MEDIA && item < catalog.entry_count) return catalog_entry_system(item);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY && (item & ITEM_INDEX) < catalog.system_count)
        return item & ITEM_INDEX;
    return catalog.system_count;
}

/* A game's cover `size` across, or else its console. */
static void nh_art(u32 item, u32 system, int cx, int cy, int size) {
    const u32 *cover = item < ITEM_MEDIA ? cover_of(item) : 0;
    if (!cover) {
        bs_console(catalog_system_name(system), cx, cy, size);
        return;
    }
    u32 step = (COVER_PIX << 16) / (u32)size;
    for (int y = 0; y < size; y++) {
        const u32 *row = cover + (((u32)y * step) >> 16) * COVER_PIX;
        u32 *out = ink_to + (cy - size / 2 + y) * ink_w + cx - size / 2;
        for (int x = 0; x < size; x++) out[x] = row[((u32)x * step) >> 16];
    }
}

static void nh_home(void) {
    u32 count = view == VIEW_MENU && !menu_page ? menu_row_count : 0U;
    char words[64], code[3] = {'A', '1', 0};
    if (count > 9U) count = 9U;
    (void)ink_text(&ink_big, 16, 22, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), INK_TEXT, 200);
    (void)ink_status(NWIN - 6, 22, INK_TEXT);
    for (u32 i = 0U; i < 9U; i++) {
        struct nh_rect r = nh_cell(i);
        int lit = i == selection && i < count;
        u32 hue, node;
        struct nh_rect bag = {r.x + 24, r.y + 14, r.w - 48, 76};
        ink_box(r.x, r.y, r.x + r.w, r.y + r.h, 6, lit ? 0x4a4632U : 0x223142U);
        ink_fill(r.x + 4, r.y + r.h - 7, r.x + r.w - 4, r.y + r.h - 3, NCHROME, lit ? 200U : 90U);
        code[0] = (char)('A' + i / 3U), code[1] = (char)('1' + i % 3U);
        nh_coil(r.x + 16, r.x + r.w - 12, r.y + r.h - 8, 14, lit ? NLIT : 0x8593a2U);
        if (i >= count) continue;
        node = menu_row[i];
        u32 item = node >= HOME_TILE_FIRST ? item_on_row(i) : ITEM_NONE;
        u32 system = nh_system(item);
        hue = system < catalog.system_count ? bs_hue(catalog_system_name(system)) : ink_hue(node);
        if (row_is_muted(i)) hue = ink_mix(hue, INK_PAPER, 140U);
        if (lit) {
            bag.x -= 9, bag.y -= 8, bag.w += 18, bag.h += 12;
            ink_box(bag.x - 4, bag.y - 4, bag.x + bag.w + 4, bag.y + bag.h + 4, 8, NLIT);
            nh_at.lit = bag, nh_at.lit_hue = hue, nh_at.lit_icon = ink_node_icon(node);
        }
        nh_packet(bag, hue);
        if (system < catalog.system_count) {
            const char *name = item < ITEM_MEDIA
                                   ? ink_name(menu_node[node].label, words, sizeof(words))
                                   : ink_system(catalog_system_name(system), words, sizeof(words));
            nh_art(item, system, bag.x + bag.w / 2, bag.y + bag.h / 2 - 10, lit ? 56 : 46);
            nh_centre(&ink_small, bag.x + bag.w / 2, bag.y + bag.h - 17, name, INK_TEXT,
                      bag.w - 10);
        } else {
            nh_icon(bag.x + bag.w / 2, bag.y + bag.h / 2 - 11, ink_node_icon(node), lit ? 40 : 34,
                    INK_TEXT);
            nh_centre(lit ? &ink_mid : &ink_small, bag.x + bag.w / 2, bag.y + bag.h - 20,
                      ink_title(menu_node[node].label, words, sizeof(words)), INK_TEXT,
                      bag.w - 10);
        }
        ink_box(r.x + 4, r.y + 4, r.x + 30, r.y + 22, 4, lit ? NLIT : NCHROME);
        nh_centre(&ink_small, r.x + 17, r.y + 13, code, NDARK, 26);
    }
    nh_glass();
    if (selection < count) {
        u32 node = menu_row[selection], muted = 0U, n = 0U, length = 0U;
        const struct menu_node *at = &menu_node[node];
        u8 behind[MENU_ROWS_MAX];
        char note[32];
        if (at->kind == MENU_KIND_PAGE) n = menu_page_rows(node, behind, &muted);
        else if (at->kind == MENU_KIND_LIST && list_known(at->target)) n = list_count(at->target);
        if (n) length = append_number(note, 0U, n), note[length++] = ' ', note[length++] = 'i',
               note[length++] = 'n', note[length++] = 's', note[length++] = 'i', note[length++] = 'd',
               note[length++] = 'e';
        note[length] = 0;
        code[0] = (char)('A' + selection / 3U), code[1] = (char)('1' + selection % 3U);
        u32 item = node >= HOME_TILE_FIRST ? item_on_row(selection) : ITEM_NONE;
        u32 system = nh_system(item);
        if (system < catalog.system_count) {
            /* The chosen one large, where the keys are otherwise. */
            char console[64];
            const char *kind = ink_system(catalog_system_name(system), console, sizeof(console));
            nh_display(code, ink_name(at->label, words, sizeof(words)), kind);
            ink_box(546, 162, INK_SW - 10, 338, 8, NCHROME);
            ink_box(549, 165, INK_SW - 13, 335, 6, INK_PAPER);
            nh_art(item, system, (546 + INK_SW - 10) / 2, 250, 128);
        } else {
            nh_display(code, ink_title(at->label, words, sizeof(words)), note);
            nh_keypad(selection / 3U, selection % 3U);
            nh_bird(584, 330);
            (void)ink_text(&ink_small, 626, 316, "PICK ONE", INK_TEXT, 90);
        }
    }
    nh_coins();
}

/* What the panel shows under the display on a shelf page. */
static void nh_window(u32 item, u32 hue) {
    int x0 = 546, x1 = INK_SW - 10, cx = (x0 + x1) / 2;
    char words[96];
    ink_box(x0, 162, x1, 338, 8, NCHROME);
    ink_box(x0 + 3, 165, x1 - 3, 335, 6, INK_PAPER);
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) {
        int told = ink_details_narrow(cx, 284, 148, INK_TEXT, INK_SOFT), most = told ? 100 : 164;
        int wide = 148, high = (int)picture_height * wide / (int)picture_width;
        if (high > most) high = most, wide = (int)picture_width * high / (int)picture_height;
        int px = cx - wide / 2, py = (told ? 222 : 250) - high / 2;
        art_draw(nh_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
        u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
        for (int y = 0; y < high; y++) {
            const u32 *row = nh_scratch.art + (((u32)y * sy) >> 16) * picture_width;
            u32 *out = ink_to + (py + y) * ink_w + px;
            for (int x = 0; x < wide; x++) out[x] = row[((u32)x * sx) >> 16];
        }
    } else {
        struct nh_rect bag = {cx - 50, 180, 100, 124};
        u32 muted = 0U, count = 0U;
        const struct menu_node *node = 0;
        u8 behind[MENU_ROWS_MAX];
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
        if (node && node->kind == MENU_KIND_PAGE)
            count = menu_page_rows(item & ITEM_INDEX, behind, &muted);
        if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
            list_known(node->target))
            count = list_count(node->target);
        if (ink_details_narrow(cx, 284, 148, INK_TEXT, INK_SOFT))
            bag.y = 172, bag.h = 100;
        else
            nh_coil(cx - 60, cx + 64, 322, 18, NLIT);
        nh_packet(bag, hue);
        nh_icon(cx, count ? 228 : bag.h < 124 ? 222 : 242, ink_item_icon(item), 64, INK_TEXT);
        if (count) {
            u32 length = append_number(words, 0U, count);
            words[length] = 0;
            nh_centre(&ink_big, cx, 278, words, INK_TEXT, 90);
        }
    }
}

static void nh_shelves(u32 hue) {
    u32 count = current_count(), first = 0U;
    if (selection >= 3U) first = selection - 3U;
    if (count > NSHELVES && first > count - NSHELVES) first = count - NSHELVES;
    if (count <= NSHELVES) first = 0U;
    for (u32 n = 0U; n < NSHELVES; n++) {
        u32 row = first + n, item, length;
        int y = 46 + (int)n * NSHELF, middle = y + NSHELF / 2 - 3;
        int lit = row == selection, muted, star, right = NWIN - 18, x = 126;
        const char *name, *value;
        char words[96], code[16];
        ink_fill(14, y + NSHELF - 6, NWIN - 4, y + NSHELF - 2, NCHROME, 110U);
        if (row >= count || !(name = item_name(item = item_on_row(row)))) {
            if (row >= count) nh_coil(56, 108, y + NSHELF - 7, 12, 0x46586cU);
            continue;
        }
        muted = view == VIEW_MENU && row_is_muted(row);
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, words, sizeof(words));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, words, sizeof(words));
        else name = ink_system(name, words, sizeof(words));
        u32 paint = muted ? ink_mix(hue, INK_PAPER, 150U) : hue;
        if (lit) {
            struct nh_rect bag = {50, y + 1, 66, NSHELF - 8};
            ink_fill(14, y, NWIN - 4, y + NSHELF - 6, NLIT, 40U);
            ink_box(120, y + 5, NWIN - 10, y + NSHELF - 11, 7, NLIT);
            nh_coil(44, 122, y + NSHELF - 5, 10, NLIT);
            nh_packet(bag, paint);
            nh_icon(83, middle, ink_item_icon(item), 30, INK_TEXT);
            nh_at.lit = bag, nh_at.lit_hue = paint, nh_at.lit_icon = ink_item_icon(item);
        } else {
            struct nh_rect bag = {60, y + 7, 46, NSHELF - 18};
            nh_coil(52, 116, y + NSHELF - 7, 10, 0x6e7f90U);
            nh_packet(bag, ink_mix(paint, INK_PAPER, 60U));
            nh_icon(83, middle, ink_item_icon(item), 22, INK_TEXT);
            ink_box(122, y + 7, NWIN - 12, y + NSHELF - 13, 6, 0x223142U);
        }
        length = append_number(code, 0U, row + 1U);
        code[length] = 0;
        (void)ink_text(&ink_small, 42 - ink_width(&ink_small, code), middle, code,
                       lit ? NLIT : INK_SOFT, 30);
        u32 ink = lit ? NDARK : muted ? INK_SOFT : INK_TEXT;
        x += 8;
        if (value) {
            char value_words[64];
            const char *text = ink_title(value, value_words, sizeof(value_words));
            int width = ink_width(&ink_mid, text);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 170) width = 170;
            if (chevrons) {
                (void)ink_text(&ink_mid, right - 12, middle, ">", ink, 16);
                (void)ink_text(&ink_mid, right - 30 - width, middle, "<", ink, 16);
                right -= 15;
            }
            (void)ink_text(&ink_mid, right - width, middle, text, ink, width + 4);
            right -= width + (chevrons ? 26 : 12);
        }
        int end = ink_text(&ink_mid, x, middle, name, ink, right - x - (star ? 24 : 0));
        if (star) nh_icon(end + 14, middle, XI_STAR, 16, lit ? NDARK : NLIT);
    }
    nh_glass();
    if (selection < count) nh_window(item_on_row(selection), hue);
}

/* The way here, as what lies in the tray: the root, the pages between, this one. */
static void nh_tray(u32 root, u32 level, const char *here) {
    u32 path[8], n = 0U;
    char words[96];
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    /* The pages from here up to the root. */
    while (node && n < 8U) path[n++] = node, node = menu_parent(node);
    nh_at.crumbs = level > NCRUMBS ? NCRUMBS : level;
    for (u32 i = 0U; i < nh_at.crumbs; i++) {
        struct nh_rect r = nh_crumb(i);
        int last = i + 1U == nh_at.crumbs;
        u32 at = !i ? root : i < n ? path[n - 1U - i] : root;
        u32 hue = ink_hue(root);
        const char *name = last && level > 1U ? here
                           : ink_title(menu_node[at].label, words, sizeof(words));
        nh_at.crumb_hue[i] = hue;
        nh_at.crumb_icon[i] = ink_node_icon(at);
        nh_packet(r, last ? hue : ink_mix(hue, NDARK, 90U));
        nh_icon(r.x + 17, r.y + 15, nh_at.crumb_icon[i], 18, INK_TEXT);
        (void)ink_text(&ink_small, r.x + 31, r.y + 15, name, INK_TEXT, r.w - 37);
    }
}

/* The page on screen, whole, into `to`. */
static void nh_compose(u32 *to) {
    u32 root, level, hue, count = current_count();
    int sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    char words[96], note[96], code[16];
    u32 length;
    ink_where(&root, &level);
    hue = root ? ink_hue(root) : NTRIM;
    if (view == VIEW_GAMES && active_system < catalog.system_count &&
        active_system != ports_system(&catalog))
        hue = bs_hue(catalog_system_name(active_system));
    ink_into(to, INK_SW, INK_FOOT);
    nh_case();
    nh_at.lit = nh_cell(4), nh_at.lit_hue = hue, nh_at.lit_icon = XI_APP, nh_at.crumbs = 0U;
    if (!level) {
        nh_home();
        return;
    }
    if (sheet) {
        ink_sheet(nh_scratch.sheet, 384, NTRIM);
        ink_into(to, INK_SW, INK_FOOT);
        ink_fill(0, 0, INK_SW, INK_FOOT, NDARK, 150U);
        ink_box((INK_SW - INK_W) / 2 - 6, 22, (INK_SW + INK_W) / 2 + 6, 424, 10, NCHROME);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(31 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = nh_scratch.sheet[y * INK_W + x];
        return;
    }
    if (level > 1U) {
        int end = ink_text(&ink_mid, 16, 23, ink_title(menu_node[root].label, words, sizeof(words)),
                           INK_SOFT, 180) + 10;
        end = ink_text(&ink_mid, end, 23, "/", INK_SOFT, 20) + 10;
        (void)ink_text(&ink_big, end, 22, ink_place(root, words, sizeof(words)), INK_TEXT,
                       NWIN - 10 - end);
    } else {
        (void)ink_text(&ink_big, 16, 22, ink_place(root, words, sizeof(words)), INK_TEXT, NWIN - 26);
    }
    (void)ink_status(INK_SW - 12, 22, INK_TEXT);
    nh_shelves(hue);
    if (!count && view != VIEW_MENU)
        (void)ink_text(&ink_mid, 140, 100, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                       INK_SOFT, 300);
    length = append_number(code, 0U, count ? selection + 1U : 0U);
    code[length] = 0;
    length = 0U;
    note[length++] = 'o', note[length++] = 'f', note[length++] = ' ';
    length = append_number(note, length, count);
    note[length] = 0;
    nh_display(code, ink_place(root, words, sizeof(words)), note);
    {
        const char *told = selected_note();
        if (told) {
            /* On two lines where one is too narrow. */
            const char *shown = ink_note(told, words, sizeof(words));
            char first[96];
            u32 cut = 0U, at = 0U;
            for (; shown[at] && at + 1U < sizeof(first); at++) {
                first[at] = shown[at];
                if (shown[at] == ' ') {
                    first[at] = 0;
                    if (ink_width(&ink_small, first) > 164) break;
                    first[at] = ' ', cut = at;
                }
            }
            first[at] = 0;
            if (ink_width(&ink_small, shown) <= 164) cut = 0U;
            if (cut) {
                first[cut] = 0;
                (void)ink_text(&ink_small, 548, 351, first, NLIT, 164);
                (void)ink_text(&ink_small, 548, 368, shown + cut + 1U, NLIT, 164);
            } else {
                (void)ink_text(&ink_small, 548, 356, shown, NLIT, 164);
            }
        }
    }
    nh_coins();
    nh_tray(root, level, ink_place(root, words, sizeof(words)));
}

/* A frame of a drop: the page, and one packet on its way. t: 0 to 256. */
static void nh_drop(int t) {
    u32 *to = nh_out[!nh_at.flip];
    struct nh_rect a = nh_at.from, b = nh_at.to, r;
    /* Down: falling faster, then one small bounce. Up: quick, then settling. */
    int fall = t < 200 ? t * t * 256 / 40000 : 256 - (t - 200) * (256 - t) * 24 / 784;
    int k = nh_at.way > 0 ? fall : 256 - ((256 - t) * (256 - t) >> 8);
    for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)nh_page)[i];
    r.x = a.x + (b.x - a.x) * t / 256;
    r.y = a.y + (b.y - a.y) * k / 256;
    r.w = a.w + (b.w - a.w) * t / 256;
    r.h = a.h + (b.h - a.h) * t / 256;
    ink_into(to, INK_SW, INK_FOOT);
    /* The tray's place for it is empty until it lands. */
    if (nh_at.way > 0) ink_fill(b.x, b.y, b.x + b.w, b.y + b.h, NDARK, 256U);
    nh_packet(r, nh_at.hue);
    nh_icon(r.x + r.w / 2, r.y + r.h / 2, nh_at.icon, r.h > 44 ? 34 : 18, INK_TEXT);
}

/* Exact dirty scanlines, compared eight pixels at a time. */
static int nh_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void nh_present(int shown) {
#ifdef NUTHATCH_ALWAYS_WHOLE
    shown = 0;
#endif
    const u32 *to = nh_out[!nh_at.flip], *was = nh_out[nh_at.flip];
    for (int y = 0; y < INK_FOOT;) {
        if (shown && nh_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !nh_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i += 2) {
            out[i] = in[i]; out[i + 1] = in[i + 1];
        }
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
    nh_at.flip = !nh_at.flip;
}

static void nh_frame_at(u64 now) {
    int shown = nh_at.shown;
    if (nh_at.way && now < nh_at.started + NDROP_MS) {
        nh_drop((int)((now - nh_at.started) * 256U / (NDROP_MS ? NDROP_MS : 1U)));
    } else {
        u32 *to = nh_out[!nh_at.flip];
        nh_at.way = 0;
        for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)nh_page)[i];
    }
    nh_present(shown);
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same, page_needed;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = nh_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = nh_at.shown && view == nh_at.view && menu_page == nh_at.page && place == nh_at.place;
    {
        /* What was chosen before, and the tray as it was. */
        struct nh_rect was = nh_at.lit;
        u32 was_hue = nh_at.lit_hue, was_icon = nh_at.lit_icon, crumbs = nh_at.crumbs;
        u32 crumb_hue = crumbs ? nh_at.crumb_hue[crumbs - 1U] : 0U;
        u32 crumb_icon = crumbs ? nh_at.crumb_icon[crumbs - 1U] : 0U;
        int sheet = view == VIEW_ADD || nh_at.view == VIEW_ADD || view == VIEW_CHOICES ||
                    nh_at.view == VIEW_CHOICES;
        nh_at.way = 0;
        page_needed = may && !same && !sheet && level != nh_at.level;
        /* A stationary page is already the next display buffer. Only a
         * drop needs a separate clean page for its subsequent frames. */
        nh_compose(page_needed ? nh_page : nh_out[!nh_at.flip]);
        if (page_needed) {
            if (level > nh_at.level && nh_at.crumbs) {
                nh_at.way = 1;
                nh_at.from = was, nh_at.to = nh_crumb(nh_at.crumbs - 1U);
                nh_at.hue = was_hue, nh_at.icon = was_icon;
            } else if (level < nh_at.level && crumbs) {
                nh_at.way = -1;
                nh_at.from = nh_crumb(crumbs - 1U), nh_at.to = nh_at.lit;
                nh_at.hue = crumb_hue, nh_at.icon = crumb_icon;
            }
            /* One step already, so the first frame shows the press. */
            nh_at.started = now - NFRAME_MS;
        }
    }
    nh_at.view = view, nh_at.page = menu_page, nh_at.place = place, nh_at.level = level;
    if (page_needed) nh_frame_at(now);
    else nh_present(nh_at.shown);
    ink_show_foot(&nh_at.foot, nh_at.shown, level);
    nh_at.shown = 1;
    nh_at.next = now + NFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the machine, its compartments empty. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(nh_out[1], INK_SW, INK_FOOT);
    nh_case();
    for (u32 i = 0U; i < 9U; i++) {
        struct nh_rect r = nh_cell(i);
        ink_box(r.x, r.y, r.x + r.w, r.y + r.h, 6, 0x223142U);
        nh_coil(r.x + 16, r.x + r.w - 12, r.y + r.h - 8, 14, 0x8593a2U);
    }
    nh_glass();
    ink_show(nh_out[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* The d-pad on Home: from compartment to compartment. */
static int look_press(u32 code, int *redraw) {
    u32 count = menu_row_count > 9U ? 9U : menu_row_count, next = selection;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !count) return 0;
    if (code == BTN_DPAD_LEFT) next = selection % 3U ? selection - 1U : selection + 2U;
    else if (code == BTN_DPAD_RIGHT) next = selection % 3U < 2U ? selection + 1U : selection - 2U;
    else if (code == BTN_DPAD_UP) next = selection >= 3U ? selection - 3U : selection + 6U;
    else if (code == BTN_DPAD_DOWN) next = selection < 6U ? selection + 3U : selection - 6U;
    else return 0;
    if (next >= count) next = count - 1U;
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, menu_row[next]);
    *redraw = 1;
    chime(code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT ? '1' : CHIME_MOVE);
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (nh_at.shown && !nh_at.way && cover_due()) return 0U;
    if (!nh_at.way || saver || menu_dim_level) return timeout_ms;
    wait = nh_at.next > now ? nh_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (nh_at.shown && !nh_at.way && cover_due()) { /* the presses are handled: one cover */
        cover_read();
        (void)look_frame();
        return;
    }
    if (!nh_at.way || saver || menu_dim_level || now < nh_at.next) return;
    nh_at.next = now + NFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    nh_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A second little machine before the big one: a lit sign, a packet a row, and
 * the chosen one pushed forward in its own light. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0xd0773cU, 0x4f9d8bU, 0xc9a23aU, 0x6d7fd0U, 0xb85a6eU,
                                        0x6f9a58U, 0x8a6bb0U};
    char text[64], code[3];
    int h = 112 + v->count * 48, x0 = 140, x1 = 580, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0, top, x1, bottom, 18, NCHROME);
    ink_box(x0 + 4, top + 4, x1 - 4, bottom - 4, 15, NBODY);
    ink_box(x0 + 16, top + 14, x1 - 16, top + 56, 8, NDARK);
    ink_text(&ink_mid, x0 + 32, top + 35, v->title, NLIT, 280);
    if (v->battery[0])
        ink_text(&ink_small, x1 - 30 - ink_width(&ink_small, v->battery), top + 35, v->battery, NLIT, 80);
    ink_box(x0 + 16, top + 64, x1 - 16, bottom - 40, 8, INK_PAPER);
    for (int row = 0; row < v->count; row++) {
        int y = top + 68 + row * 48, lit = row == v->at, in = lit ? 0 : 14;
        struct nh_rect r = {x0 + 66 - (lit ? 8 : 0), y + (lit ? 1 : 4), x1 - x0 - 90 - in,
                            lit ? 44 : 38};
        code[0] = 'A', code[1] = (char)('1' + row), code[2] = 0;
        ink_text(&ink_small, x0 + 26, y + 22, code, lit ? NLIT : INK_SOFT, 30);
        nh_packet(r, lit ? NLIT : hue[row % 5U]);
        ink_text(&ink_mid, r.x + 30, y + 23, ink_title(v->label[row], text, sizeof(text)),
                 lit ? NDARK : INK_TEXT, 220);
        if (row == v->light) {
            int at = r.x + r.w - 34 - ink_width(&ink_small, v->value);
            ink_text(&ink_small, at, y + 23, v->value, lit ? NDARK : INK_TEXT, 80);
            ink_text(&ink_small, at - 16, y + 23, "<", lit ? NDARK : INK_TEXT, 20);
            ink_text(&ink_small, r.x + r.w - 28, y + 23, ">", lit ? NDARK : INK_TEXT, 20);
        }
    }
    int x = x0 + 30, y = bottom - 21;
    x = ink_text(&ink_small, x, y, "A ", NLIT, 40);
    x = ink_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_TEXT, 150) + 24;
    x = ink_text(&ink_small, x, y, "B ", NLIT, 40);
    ink_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_TEXT, 150);
    return (struct quick_rect){x0, top, x1, bottom};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(nh_out[1], INK_SW, INK_FOOT);
    ink_box(240, 200, 480, 262, 10, INK_PAPER);
    (void)ink_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 240, goodbye_title(), INK_TEXT, 640);
    ink_show(nh_out[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
