/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Toucan: the menu as a loud poster wall (apps/toucan/README.md). Home gives
 * the chosen part the whole wall, each with its own colour, pattern, sticker and
 * slant, its name too big for its place; the others wait as paper tiles along the
 * bottom, which the D-pad walks. A list is torn paper strips beside the game's
 * picture taped up, its name running over both. Nothing moves at rest. */

#define INK_PAPER 0xf4efe2U
#define INK_TEXT 0x111111U
#define INK_SOFT 0x4a453cU
#define INK_BACK 0xfffdf6U
#define INK_HUE 0xff5d3aU
#define LK_MS 160U
#define LK_RADIUS 0
/* The hints stand on a black tape with a torn, striped edge. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xfffdf6U
#define FOOT_DISC 0xffd23fU
#define FOOT_LETTER 0x111111U
#define FOOT_TEXT 0xfffdf6U
#include "../flock/kit.h"
#include "../flock/sprite.h"
#include "assets.generated.h"
#include "parts.generated.h" /* the stickers */

#define TO_WHITE 0xfffdf6U
#define TO_YELLOW 0xffd23fU
#define TO_ROWS 6
#define TO_WORD_W 720
#define TO_WORD_H 150

/* A wall: its ground, its pattern's colour, the name's colour, the pattern, the
 * name's slant (65536 to a turn) and the side the sticker stands on. */
static const struct to_wall {
    u32 ground, mark, ink;
    u8 pattern;
    short slant;
    u8 left;
} to_walls[] = {
    {0xff5d3aU, 0xff7a55U, 0xfffdf6U, 0, -900, 0},  /* rays */
    {0x5b7cfaU, 0x7693ffU, 0xffd23fU, 1, 700, 1},   /* rings */
    {0x3bceacU, 0x2fb596U, 0x111111U, 2, -500, 1},  /* stripes */
    {0xffd23fU, 0xffbf1fU, 0x111111U, 3, 800, 0},   /* dots */
    {0xb6e04aU, 0x9ccb34U, 0x111111U, 4, -1000, 1}, /* checks */
    {0xb79cffU, 0xa384f5U, 0x111111U, 5, 600, 0},   /* zigzags */
    {0xff8fc7U, 0xff76b9U, 0x111111U, 6, -650, 1},  /* confetti */
    {0x6fd3ffU, 0x4fc2f5U, 0x111111U, 7, 950, 0},   /* grid */
    {0x2b2350U, 0x3d3370U, 0xffd23fU, 6, -800, 0},  /* night */
    {0xffa62bU, 0xff9410U, 0x111111U, 2, 500, 0},
};

static u32 to_columns_for(u32 count) {
    return count <= 9U ? (count ? count : 1U) : (count + 1U) / 2U;
}

static u32 lk_columns(void) {
    return view == VIEW_MENU && !menu_page ? to_columns_for(current_count()) : 0U;
}

static u32 to_noise(u32 v) {
    v *= 2654435761U;
    return (v ^ v >> 15) * 0x2c1b3c6dU >> 16;
}

/* A round, filled by lines: one square root for each, where ink_disc tests
 * every pixel of its box. */
static void to_disc(int cx, int cy, int r, u32 tone) {
    for (int y = cy - r; y < cy + r; y++) {
        if (y < 0 || y >= FH) continue;
        int dy = 2 * (y - cy) + 1;
        int half = (int)ink_sqrt((float)(4 * r * r - dy * dy)) / 2;
        ink_fill(cx - half, y, cx + half, y + 1, tone, 256U);
    }
}

/* The wall's pattern. */
static void to_pattern(const struct to_wall *w) {
    ink_fill(0, 0, FW, FH, w->ground, 256U);
    switch (w->pattern) {
    case 0: /* rays from a corner */
        for (int k = 0; k < 18; k += 2) {
            int a = 32768 + k * 940, b = a + 940;
            int p[3][2] = {{FW - 90, FH + 40},
                           {FW - 90 + fk_cos(a) * 1100 / 32768, FH + 40 + fk_sin(a) * 1100 / 32768},
                           {FW - 90 + fk_cos(b) * 1100 / 32768, FH + 40 + fk_sin(b) * 1100 / 32768}};
            fk_poly(p, 3, w->mark, 256U);
        }
        break;
    case 1:
        for (int r = 660; r > 40; r -= 80) {
            to_disc(90, 420, r, w->mark);
            to_disc(90, 420, r - 40, w->ground);
        }
        break;
    case 2:
        for (int y = 0; y < FH; y++)
            for (int x = -(y % 96); x < FW; x += 96) ink_fill(x, y, x + 48, y + 1, w->mark, 256U);
        break;
    case 3:
        for (int j = 0; j < 10; j++)
            for (int i = 0; i < 14; i++) to_disc(i * 56 + (j & 1) * 28, j * 48 + 20, 13, w->mark);
        break;
    case 4:
        for (int j = 0; j < 8; j++)
            for (int i = 0; i < 10; i++)
                if ((i + j) & 1) ink_fill(i * 72, j * 62, i * 72 + 72, j * 62 + 62, w->mark, 256U);
        break;
    case 5:
        for (int y = 0; y < FH + 60; y += 66)
            for (int x = -80; x < FW; x += 80) {
                int up[4][2] = {{x, y - 8}, {x + 40, y - 36}, {x + 40, y - 20}, {x, y + 8}};
                int down[4][2] = {{x + 40, y - 36}, {x + 80, y - 8}, {x + 80, y + 8}, {x + 40, y - 20}};
                fk_poly(up, 4, w->mark, 256U);
                fk_poly(down, 4, w->mark, 256U);
            }
        break;
    case 6:
        for (u32 k = 0U; k < 90U; k++) {
            int x = (int)(to_noise(k * 3U) % (u32)FW), y = (int)(to_noise(k * 3U + 1U) % (u32)FH);
            int a = (int)(to_noise(k * 3U + 2U) % 65536U);
            fk_line(x, y, x + fk_cos(a) * 16 / 32768, y + fk_sin(a) * 16 / 32768, 7,
                    k % 3U ? w->mark : TO_WHITE);
        }
        break;
    default:
        for (int x = 0; x < FW; x += 48) ink_fill(x, 0, x + 6, FH, w->mark, 256U);
        for (int y = 20; y < FH; y += 48) ink_fill(0, y, FW, y + 6, w->mark, 256U);
        break;
    }
}

/* The wall is painted when it changes and copied for each picture. */
static void to_backdrop(const struct to_wall *w) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static const struct to_wall *painted;
    const u64 *from = (const u64 *)kept;
    u64 *to = (u64 *)ink_to;
    if (painted != w) {
        to_pattern(w);
        to = (u64 *)kept, from = (const u64 *)ink_to;
        painted = w;
    }
    for (int i = 0; i < FW * FH / 2; i++) to[i] = from[i];
}

static int to_blank(const u32 *row, int from, int till) {
    for (int x = from; x <= till; x++)
        if (row[x]) return 0;
    return 1;
}

/* The shout: a name in the huge letters, slanted, `tone` with a black line round
 * it over a hard black shadow. It is made once for each name, and then only
 * copied, so that it can slide at no cost. */
#define TO_ART_W 720
#define TO_ART_H 280
static struct {
    u32 pixel[TO_ART_W * TO_ART_H];
    short lo[TO_ART_H], hi[TO_ART_H];
    u64 key;
} to_word;

static void to_make_word(const struct ink_font *font, const char *text, int width, int slant, u32 tone) {
    static u32 flat[TO_WORD_W * TO_WORD_H];
    static u8 turned[TO_ART_W * TO_ART_H], thick[TO_ART_W * TO_ART_H];
    u32 *to = ink_to;
    int tw = ink_w, th = ink_h, top = ink_top, end = ink_end;
    int full = ink_width(font, text);
    int w = full + 28 > TO_WORD_W ? TO_WORD_W : full + 28;
    ink_into(flat, TO_WORD_W, TO_WORD_H); /* the letters alone, white on black */
    ink_fill(0, 0, TO_WORD_W, TO_WORD_H, 0U, 256U);
    (void)ink_text(font, 14, 72, text, 0xffffffU, TO_WORD_W - 28);
    ink_into(to, tw, th);
    ink_top = top, ink_end = end;
    int scale = width * 256 / w, most = font == &toucan_huge ? 256 : 420;
    if (scale > most) scale = most;
    /* Turned and sized about the middle: each pixel asks where it came from. */
    int co = fk_cos(slant), si = fk_sin(slant);
    int ux = co * 2 / scale, vx = -si * 2 / scale, uy = si * 2 / scale, vy = co * 2 / scale;
    for (int y = 0; y < TO_ART_H; y++) {
        int u = (w << 7) - (TO_ART_W / 2) * ux + (y - TO_ART_H / 2) * uy;
        int v = (72 << 8) - (TO_ART_W / 2) * vx + (y - TO_ART_H / 2) * vy;
        int lo = TO_ART_W, hi = -1;
        u8 *out = turned + y * TO_ART_W;
        for (int x = 0; x < TO_ART_W; x++, u += ux, v += vx) {
            int iu = u >> 8, iv = v >> 8;
            u32 a = 0U;
            if ((u32)iu < TO_WORD_W - 1U && (u32)iv < TO_WORD_H - 1U) {
                const u32 *at = flat + iv * TO_WORD_W + iu;
                u32 fu = (u32)u & 255U, fv = (u32)v & 255U;
                u32 up = (at[0] & 255U) * (256U - fu) + (at[1] & 255U) * fu;
                u32 down = (at[TO_WORD_W] & 255U) * (256U - fu) + (at[TO_WORD_W + 1] & 255U) * fu;
                a = (up * (256U - fv) + down * fv) >> 16;
            }
            out[x] = (u8)a;
            if (a) lo = x < lo ? x : lo, hi = x;
        }
        to_word.lo[y] = (short)lo, to_word.hi[y] = (short)hi;
    }
    /* The black line: the letters grown by three pixels, along and then down. */
    for (int y = 0; y < TO_ART_H; y++) {
        u8 *out = thick + y * TO_ART_W;
        const u8 *in = turned + y * TO_ART_W;
        for (int x = 0; x < TO_ART_W; x++) out[x] = 0U;
        for (int x = to_word.lo[y] - 3; x <= to_word.hi[y] + 3; x++) {
            if (x < 0 || x >= TO_ART_W) continue;
            u32 m = 0U;
            for (int k = x - 3 < 0 ? 0 : x - 3; k <= x + 3 && k < TO_ART_W; k++) m = in[k] > m ? in[k] : m;
            out[x] = (u8)m;
        }
    }
    short lo[TO_ART_H], hi[TO_ART_H];
    for (int y = 0; y < TO_ART_H; y++) lo[y] = to_word.lo[y], hi[y] = to_word.hi[y];
    for (int y = 0; y < TO_ART_H; y++) {
        int from = TO_ART_W, till = -1;
        for (int k = y - 10 < 0 ? 0 : y - 10; k <= y + 3 && k < TO_ART_H; k++) {
            if (hi[k] < 0) continue;
            from = lo[k] < from ? lo[k] : from, till = hi[k] > till ? hi[k] : till;
        }
        from = from - 3 < 0 ? 0 : from - 3, till = till + 10 >= TO_ART_W ? TO_ART_W - 1 : till + 10;
        u32 *out = to_word.pixel + y * TO_ART_W;
        for (int x = 0; x < TO_ART_W; x++) out[x] = 0U;
        for (int x = from; x <= till; x++) {
            int i = y * TO_ART_W + x;
            u32 edge = 0U, under = 0U;
            for (int k = -3; k <= 3; k += 1)
                if (y + k >= 0 && y + k < TO_ART_H) edge = thick[i + k * TO_ART_W] > edge ? thick[i + k * TO_ART_W] : edge;
            if (x >= 7 && y >= 7) under = thick[i - 7 * TO_ART_W - 7];
            u32 a = turned[i], all = edge + under * (255U - edge) / 255U;
            u32 rest = all - a;
            u32 rb = ((tone & 0xff00ffU) * a >> 8 & 0xff00ffU) + ((0x110011U * rest >> 8) & 0xff00ffU);
            u32 g = ((tone & 0xff00U) * a >> 8 & 0xff00U) + ((0x1100U * rest >> 8) & 0xff00U);
            out[x] = all << 24 | rb | g;
        }
        to_word.lo[y] = (short)from, to_word.hi[y] = (short)(to_blank(out, from, till) ? -1 : till);
    }
}

/* A name in the huge letters, its middle at (cx,cy), as large as `width` allows. */
static void to_shout(const char *name, int cx, int cy, int width, int slant, u32 tone) {
    char upper[48];
    u32 n = 0U;
    int plain = ink_coded(name);
    for (; name[n] && n + 1U < sizeof(upper); n++) {
        char c = name[n];
        if (c >= 'a' && c <= 'z') c = (char)(c - 32);
        if ((u8)c >= 128U) plain = 1;
        upper[n] = c;
    }
    upper[n] = 0;
    if (plain) { /* another alphabet: the ordinary letters, straight */
        int w = ink_width(&toucan_title, name);
        if (w > width) w = width;
        ink_box(cx - w / 2 - 14, cy - 28, cx + w / 2 + 14, cy + 28, 4, INK_TEXT);
        (void)ink_text(&toucan_title, cx - w / 2, cy, name, TO_WHITE, width);
        return;
    }
    u64 key = ink_hash_text((u64)tone * 31U + (u64)(u32)slant * 7919U + (u64)(u32)width * 101U + 1U, upper);
    if (key != to_word.key) {
        /* A name too long for the huge letters is set in the smaller ones, whole. */
        const struct ink_font *font = &toucan_huge;
        if (ink_width(font, upper) > TO_WORD_W - 40) font = &toucan_title;
        to_make_word(font, upper, width, slant, tone);
        to_word.key = key;
    }
    int x0 = cx - TO_ART_W / 2, y0 = cy - TO_ART_H / 2;
    for (int y = 0; y < TO_ART_H; y++) {
        if (y0 + y < ink_top || y0 + y >= ink_end || to_word.hi[y] < 0) continue;
        int from = to_word.lo[y], till = to_word.hi[y];
        if (x0 + from < 0) from = -x0;
        if (x0 + till >= ink_w) till = ink_w - 1 - x0;
        u32 *out = ink_to + (y0 + y) * ink_w + x0;
        const u32 *in = to_word.pixel + y * TO_ART_W;
        for (int x = from; x <= till; x++) fk_over(out + x, in[x]);
    }
}

/* A sticker, its middle at (x,y), turned and scaled. It is turned once, when
 * another is asked for, and copied from then on. */
#define TO_STUCK 280
struct to_stuck {
    u32 pixel[TO_STUCK * TO_STUCK];
    u64 key;
};

static void to_sticker(struct to_stuck *kept, u32 which, int x, int y, int turn, int scale) {
    static u32 whole[TO_STICKER * TO_STICKER];
    u64 key = 1U + which + (u64)(u32)(turn + 65536) * 64U + (u64)(u32)scale * 64U * 131072U;
    if (key != kept->key) {
        u32 *to = ink_to;
        int tw = ink_w, th = ink_h, top = ink_top, end = ink_end;
        fk_unpack(to_stickers[which], whole);
        ink_into(kept->pixel, TO_STUCK, TO_STUCK);
        for (int i = 0; i < TO_STUCK * TO_STUCK; i++) kept->pixel[i] = 0U;
        fk_turned(whole, TO_STICKER, TO_STICKER, TO_STICKER / 2, TO_STICKER / 2, TO_STUCK / 2, TO_STUCK / 2,
                  turn, scale, FK_KEEP);
        ink_into(to, tw, th);
        ink_top = top, ink_end = end;
        kept->key = key;
    }
    int side = TO_STICKER * scale / 256 * 5 / 4; /* all it can reach, turned */
    if (side > TO_STUCK) side = TO_STUCK;
    for (int v = (TO_STUCK - side) / 2; v < (TO_STUCK + side) / 2; v++) {
        int sy = y - TO_STUCK / 2 + v;
        if (sy < ink_top || sy >= ink_end) continue;
        int from = (TO_STUCK - side) / 2, till = (TO_STUCK + side) / 2;
        int x0 = x - TO_STUCK / 2;
        if (x0 + from < 0) from = -x0;
        if (x0 + till > ink_w) till = ink_w - x0;
        const u32 *in = kept->pixel + v * TO_STUCK;
        u32 *out = ink_to + sy * ink_w;
        for (int u = from; u < till; u++)
            if (in[u]) fk_over(out + x0 + u, in[u]);
    }
}

static u32 to_which(u32 icon, u32 row) {
    switch (icon) {
    case XI_PLAY: return TO_PAD;
    case XI_LISTEN: case XI_SONG: return TO_NOTE;
    case XI_READ: case XI_PAGE: return TO_OPEN_BOOK;
    case XI_WATCH: case XI_SCREEN: return TO_FILM;
    case XI_CREATE: case XI_PALETTE: return TO_PENCIL;
    case XI_TOOLS: case XI_WRENCH: return TO_WRENCH;
    case XI_CLOCK: return TO_CLOCK;
    case XI_SLIDERS: return TO_SLIDERS;
    case XI_POWER: case XI_MOON: return TO_MOON;
    case XI_GAME: return TO_CART;
    case XI_FOLDER: case XI_STACK: case XI_CARD: return TO_FOLDER;
    case XI_STAR: return TO_HEART;
    default: break;
    }
    static const u8 rest[] = {TO_BOLT, TO_SMILEY, TO_HEART, TO_BURST};
    return rest[row & 3U];
}

/* A cut piece of paper with four uneven corners and a hard shadow. */
static void to_paper(int x, int y, int w, int h, u32 seed, u32 face, int lift) {
    int j[8];
    for (u32 k = 0U; k < 8U; k++) j[k] = (int)(to_noise(seed * 11U + k) % 7U) - 3;
    int p[4][2] = {{x + j[0], y + j[1]}, {x + w + j[2], y + j[3]}, {x + w + j[4], y + h + j[5]},
                   {x + j[6], y + h + j[7]}};
    int s[4][2], o[4][2];
    for (int k = 0; k < 4; k++) {
        s[k][0] = p[k][0] + lift, s[k][1] = p[k][1] + lift;
        o[k][0] = p[k][0] + (k == 1 || k == 2 ? 2 : -2), o[k][1] = p[k][1] + (k > 1 ? 2 : -2);
    }
    fk_poly(s, 4, INK_TEXT, 256U);
    fk_poly(o, 4, INK_TEXT, 256U);
    fk_poly(p, 4, face, 256U);
}

static void to_tape(int x, int y, int w, int slant) {
    int p[4][2] = {{x, y}, {x + w, y - slant}, {x + w + 3, y - slant + 22}, {x + 3, y + 22}};
    fk_poly(p, 4, 0xfff4c2U, 190U);
}

static void to_home(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    if (!s->count) {
        ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
        return;
    }
    const struct to_wall *w = &to_walls[s->sel % (sizeof(to_walls) / sizeof(to_walls[0]))];
    int n = (int)s->count, cols = (int)to_columns_for(s->count), rows = (n + cols - 1) / cols;
    to_backdrop(w);
    if (!fk_row(s->sel, &row)) return;
    u32 icon = row.icon;
    /* The sticker spins a little into place; the name slides in from the side
     * the press came from. */
    int rest = w->left ? -2600 : 2600;
    static struct to_stuck big;
    to_sticker(&big, to_which(icon, s->sel), (w->left ? 130 : FW - 130) - s->off / 2, rows > 1 ? 112 : 132, rest, 340);
    char number[8];
    fk_number(number, s->sel + 1U, 1);
    to_paper(w->left ? FW - 138 : 18, 56, 78, 46, s->sel + 40U, TO_WHITE, 5);
    (void)fk_text_c(&toucan_title, (w->left ? FW - 138 : 18) + 39, 79, number, INK_TEXT, 70);
    int cy = rows > 1 ? 210 : 232;
    to_shout(row.name, FW / 2 + s->off * 2, cy, FW - 36, w->slant, w->ink);
    /* What is inside, as cut labels. */
    u32 found = fk_behind(s->sel, behind, 6U);
    int x = 24, y = cy + 66;
    for (u32 i = 0U; i < found; i++) {
        int width = ink_width(&toucan_note, behind[i]) + 22;
        if (x + width > FW - 20) break;
        to_paper(x, y + (int)(to_noise(i + 7U) % 9U) - 4, width, 28, s->sel * 8U + i, TO_WHITE, 4);
        (void)ink_text(&toucan_note, x + 11, y + 14, behind[i], INK_TEXT, width);
        x += width + 12;
    }
    if (!found && row.value[0]) {
        int width = ink_width(&toucan_title, row.value) + 30;
        to_paper(FW / 2 - width / 2, y - 6, width, 48, 5U, TO_WHITE, 5);
        (void)fk_text_c(&toucan_title, FW / 2, y + 18, row.value, INK_TEXT, FW - 60);
    }
    /* The tiles along the bottom. */
    int tile = (FW - 20) / cols, high = rows > 1 ? 52 : 66;
    int base = FH - rows * (high + 10) - 4;
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int on = i == (int)s->sel;
        int tx = 10 + (i % cols) * tile + 4, ty = base + (i / cols) * (high + 10);
        int up = on ? 14 * s->t / 256 : 0;
        const struct to_wall *own = &to_walls[(u32)i % (sizeof(to_walls) / sizeof(to_walls[0]))];
        to_paper(tx, ty - up, tile - 10, high, (u32)i + 3U, on ? TO_WHITE : own->ground, on ? 8 : 4);
        u32 tone = on ? INK_TEXT : own->ink;
        if (high >= 60) ink_icon(tx + (tile - 10) / 2, ty - up + 22, row.icon, 30, tone);
        const struct ink_font *font = &toucan_note;
        (void)fk_text_c(font, tx + (tile - 10) / 2, ty - up + high - (high >= 60 ? 16 : high / 2), row.name,
                        tone, tile - 16);
    }
    int right = FW - 14;
    int width = 150;
    to_paper(right - width - 8, 8, width + 6, 34, 99U, TO_WHITE, 4);
    (void)ink_status(right - 8, 26, INK_TEXT);
    const char *title = ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words));
    width = ink_width(&toucan_text, title) + 26;
    to_paper(14, 8, width, 34, 77U, INK_TEXT, 4);
    (void)ink_text(&toucan_text, 27, 26, title, TO_WHITE, width);
}

static void to_list(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    static struct to_stuck card, badge;
    const struct to_wall *w = &to_walls[(s->root ? s->root - 1U : 3U) % (sizeof(to_walls) / sizeof(to_walls[0]))];
    to_backdrop(w);
    int right = FW - 14;
    to_paper(right - 158, 8, 156, 34, 99U, TO_WHITE, 4);
    (void)ink_status(right - 8, 26, INK_TEXT);
    const char *title = ink_place(s->root, words, sizeof(words));
    int width = ink_width(&toucan_title, title);
    if (width > right - 210) width = right - 210;
    to_paper(12, 6, width + 30, 46, 77U, INK_TEXT, 5);
    (void)ink_text(&toucan_title, 27, 30, title, TO_WHITE, width);
    if (!s->count) return;
    int first = (int)s->sel - TO_ROWS / 2;
    if (first > (int)s->count - TO_ROWS) first = (int)s->count - TO_ROWS;
    if (first < 0) first = 0;
    for (int k = 0; k < TO_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 66 + k * 60, on = first + k == (int)s->sel;
        int x = on ? 14 + 22 * s->t / 256 : 14 + (int)(to_noise((u32)(first + k)) % 9U);
        to_paper(x, y, 356, 46, (u32)(first + k) + 13U, on ? INK_TEXT : TO_WHITE, on ? 8 : 4);
        u32 tone = on ? TO_WHITE : row.muted ? INK_SOFT : INK_TEXT;
        int end = x + 344, middle = y + 23;
        if (row.star) ink_icon(end - 9, middle, XI_STAR, 18, on ? TO_YELLOW : tone), end -= 26;
        if (row.value[0]) end = fk_text_r(&toucan_note, end, middle, row.value, tone, 170) - 10;
        else if (row.leads) end = fk_text_r(&toucan_text, end, middle, ">", tone, 20) - 8;
        (void)ink_text(&toucan_text, x + 16, middle, row.name, tone, end - x - 16);
    }
    if (!fk_row(s->sel, &row)) return;
    int x = 414, box = FW - x - 16;
    int is_game = fk_game(&game);
    to_paper(x, 66, box, 346, 51U, TO_WHITE, 8);
    int shown = fk_art(x + 16, 82, box - 32, 172);
    if (shown) {
        to_tape(x - 14, 82, 74, 16);
        if (!is_game) to_tape(x + box - 58, 68, 72, -14);
    } else {
        to_sticker(&card, to_which(row.icon, s->sel), x + box / 2 + s->off / 4, 168, w->left ? -1800 : 1800, 290);
    }
    int y = 318, room = box - 28;
    if (is_game) {
        char line[64];
        (void)ink_text(&toucan_note, x + 14, y, join_facts(line, sizeof(line), game.year, "  ", game.genre),
                       INK_TEXT, room);
        (void)ink_text(&toucan_note, x + 14, y += 24, game.system, INK_SOFT, room);
        if (game.maker[0]) (void)ink_text(&toucan_note, x + 14, y += 24, game.maker, INK_SOFT, room);
        if (game.players[0])
            (void)ink_text(&toucan_note, x + 14, y += 24, ink_note(game.players, words, sizeof(words)),
                           INK_SOFT, room);
        to_sticker(&badge, TO_BURST, x + box - 30, 96, 3000, 150);
    } else if (row.value[0]) {
        (void)ink_text(&toucan_title, x + 14, y + 20, row.value, INK_TEXT, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 4U);
        for (u32 i = 0U; i < n; i++, y += 24)
            (void)ink_text(&toucan_note, x + 14, y, behind[i], INK_SOFT, room);
    }
    /* The name, too big for the card, across it. */
    to_shout(row.name, x + box / 2 - 30 + s->off / 2, 278, box + 60, -700, TO_YELLOW);
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    width = ink_width(&toucan_note, words) + 24;
    to_paper(24, FH - 36, width, 28, 61U, TO_WHITE, 4);
    (void)ink_text(&toucan_note, 36, FH - 22, words, INK_TEXT, width);
}

static void lk_draw(const struct fk *s) {
    if (s->home) to_home(s);
    else to_list(s);
}

static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, INK_TEXT, 256U);
    static const u32 band[] = {0xff5d3aU, 0xffd23fU, 0x3bceacU, 0x5b7cfaU, 0xff8fc7U};
    for (int x = 0, k = 0; x < INK_SW; x += 24, k++) {
        int p[4][2] = {{x + 6, 0}, {x + 24, 0}, {x + 18, 6}, {x, 6}};
        fk_poly(p, 4, band[k % 5], 256U);
    }
}

static void lk_start(void) { to_pattern(&to_walls[0]); }
