/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Avocet: the menu drawn in lines of light, as an early vector game drew space
 * (apps/avocet/README.md). On Home a ring of wire things stands over a grid and
 * the D-pad swings the next one to the front. A list is a column of names beside
 * a frame with the picture, or the row's thing, and what is known. Nothing moves
 * at rest. */

#define INK_PAPER 0x02070aU
#define INK_TEXT 0x8df7e8U
#define INK_SOFT 0x4aa89fU
#define INK_BACK 0x0c2229U
#define INK_HUE 0xffd24aU
#define LK_MS 170U
#define LK_RADIUS 0
/* The hints stand on the console under the screen: a lit rule and its scale. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xbffff6U
#define FOOT_DISC 0x8df7e8U
#define FOOT_LETTER 0x02070aU
#define FOOT_TEXT 0xbffff6U
#include "../flock/kit.h"
#include "assets.generated.h"
#include "shapes.h"

#define AV_ROWS 9
#define AV_HORIZON 196

static u32 lk_columns(void) { /* one column: every direction steps round the ring */
    return view == VIEW_MENU && !menu_page ? 1U : 0U;
}

/* A thin line with soft edges (two pixels a step, after Xiaolin Wu), of `share`
 * of 256. Cheap for long slanted lines, unlike one that tests a whole box. */
static void av_line(int ax, int ay, int bx, int by, u32 tone, u32 share) {
    int dx = bx - ax, dy = by - ay;
    int steep = (dy < 0 ? -dy : dy) > (dx < 0 ? -dx : dx);
    int a = steep ? ay : ax, b = steep ? by : bx, c = steep ? ax : ay, d = steep ? bx : by;
    if (a > b) {
        int t = a;
        a = b, b = t, t = c, c = d, d = t;
    }
    long at = (long)c << 8, step = b > a ? ((long)(d - c) << 8) / (b - a) : 0;
    for (; a <= b; a++, at += step) {
        int lo = (int)(at >> 8);
        u32 part = (u32)(at & 255);
        for (int k = 0; k < 2; k++) {
            int x = steep ? lo + k : a, y = steep ? a : lo + k;
            u32 cover = k ? part : 255U - part;
            if (x < 0 || x >= ink_w || y < ink_top || y >= ink_end || !cover) continue;
            u32 *out = ink_to + y * ink_w + x;
            *out = ink_mix(*out, tone, cover * share >> 8);
        }
    }
}

/* The same with a glow beside it. */
static void av_beam(int ax, int ay, int bx, int by, u32 tone, u32 share) {
    int wide = (ax > bx ? ax - bx : bx - ax) > (ay > by ? ay - by : by - ay);
    int ox = wide ? 0 : 1, oy = wide ? 1 : 0;
    av_line(ax - 2 * ox, ay - 2 * oy, bx - 2 * ox, by - 2 * oy, tone, share / 7U);
    av_line(ax + 2 * ox, ay + 2 * oy, bx + 2 * ox, by + 2 * oy, tone, share / 7U);
    av_line(ax - ox, ay - oy, bx - ox, by - oy, tone, share * 2U / 5U);
    av_line(ax + ox, ay + oy, bx + ox, by + oy, tone, share * 2U / 5U);
    av_line(ax, ay, bx, by, tone, share);
}

/* The grid under everything never moves: painted once and kept. */
static void av_floor(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    fk_gradient(0, 0, FW, AV_HORIZON, INK_PAPER, 0x072a30U);
    fk_gradient(0, AV_HORIZON, FW, FH, 0x06222aU, INK_PAPER);
    for (int i = 0; i < 170; i++) { /* stars, a few of them bright */
        u32 h = (u32)i * 2654435761U;
        h = (h ^ h >> 15) * 0x2c1b3c6dU;
        int x = (int)(h % FW), y = (int)((h >> 12) % (AV_HORIZON - 26));
        ink_fill(x, y, x + 1 + !(i % 5), y + 1 + !(i % 5), 0xbffff6U, 40U + (h & 127U));
        if (!(i % 23)) {
            ink_fill(x - 3, y, x + 5, y + 1, 0xbffff6U, 80U);
            ink_fill(x, y - 3, x + 1, y + 5, 0xbffff6U, 80U);
        }
    }
    /* Mountains far off, in wire: a ridge, its ribs and a second behind. */
    for (int layer = 0; layer < 2; layer++) {
        int px = 0, py = AV_HORIZON - 6, step = layer ? 46 : 62;
        for (int k = 1; k * step <= FW + step; k++) {
            u32 h = (u32)(k * 977 + layer * 4093) * 2654435761U;
            int x = k * step, y = AV_HORIZON - 4 - (int)(h >> 26) / (1 + !layer) - ((k & 1) ? 16 - layer * 8 : 0);
            if (x >= FW) x = FW - 1;
            av_line(px, py, x, y, 0x1fa7a0U, layer ? 150U : 90U);
            av_line(x, y, x - step / 3, AV_HORIZON, 0x17767dU, layer ? 110U : 70U);
            px = x, py = y;
        }
    }
    for (int k = -14; k <= 14; k++)
        av_line(FW / 2 + k * 14, AV_HORIZON, FW / 2 + k * 136, FH + 60, 0x1c8f97U, 140U);
    for (int k = 1; k < 14; k++) {
        int y = AV_HORIZON + k * k * 3 / 2 + k;
        if (y < FH) av_line(0, y, FW - 1, y, 0x1c8f97U, 70U + (u32)k * 12U);
    }
    for (int k = 1; k < 10; k++) /* the glow along the horizon */
        ink_fill(0, AV_HORIZON - k, FW, AV_HORIZON - k + 1, 0x1fa7a0U, (u32)(10 - k) * 7U);
    av_beam(0, AV_HORIZON, FW - 1, AV_HORIZON, 0x6ff0e4U, 230U);
    /* The tube's dark corners and its lines. */
    for (int y = 0; y < FH; y += 3) ink_fill(0, y, FW, y + 1, 0x000000U, 42U);
    for (int k = 0; k < 40; k++) {
        u32 share = (u32)(40 - k) * 3U;
        ink_fill(k, 0, k + 1, FH, 0x000000U, share);
        ink_fill(FW - 1 - k, 0, FW - k, FH, 0x000000U, share);
    }
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
}

/* A wire thing, `size` pixels from its middle to its edge, turned `turn` (65536
 * to a full turn) about its upright axis and seen a little from above. */
static void av_thing(u32 which, int cx, int cy, int size, int turn, u32 tone, u32 share, int glow) {
    const struct av_shape *shape = &av_shapes[which];
    int at[AV_POINTS_MAX][2];
    int co = fk_cos(turn), si = fk_sin(turn);
    for (int i = 0; i < shape->points; i++) {
        int x = shape->point[i][0], y = shape->point[i][1], z = shape->point[i][2];
        int rx = (x * co - z * si) >> 15, rz = (x * si + z * co) >> 15;
        int ry = y + rz * 3 / 10;
        int depth = 420 + rz; /* nearer is larger */
        at[i][0] = cx + rx * size * 420 / (depth * 100);
        at[i][1] = cy + ry * size * 420 / (depth * 100);
    }
    for (int i = 0; i < shape->edges; i++) {
        const int *a = at[shape->edge[i][0]], *b = at[shape->edge[i][1]];
        if (glow) av_beam(a[0], a[1], b[0], b[1], tone, share);
        else av_line(a[0], a[1], b[0], b[1], tone, share);
    }
    if (glow) /* the corners burn brightest */
        for (int i = 0; i < shape->points; i += shape->points > 30 ? 3 : 1) {
            ink_fill(at[i][0] - 2, at[i][1] - 2, at[i][0] + 3, at[i][1] + 3, tone, 60U);
            ink_fill(at[i][0] - 1, at[i][1] - 1, at[i][0] + 2, at[i][1] + 2, 0xffffffU, 190U);
        }
}

static char *av_up(char *s) {
    for (char *p = s; *p; p++)
        if (*p >= 'a' && *p <= 'z') *p = (char)(*p - 32);
    return s;
}

static void av_copy(char *to, u32 room, const char *from) {
    u32 n = 0U;
    while (from[n] && n + 1U < room) to[n] = from[n], n++;
    to[n] = 0;
}

/* Corners of a frame, as a gun sight marks a target. */
static void av_brackets(int x0, int y0, int x1, int y1, int arm, u32 tone) {
    for (int k = 0; k < 4; k++) {
        int x = k & 1 ? x1 : x0, y = k & 2 ? y1 : y0;
        av_beam(x, y, x + (k & 1 ? -arm : arm), y, tone, 256U);
        av_beam(x, y, x, y + (k & 2 ? -arm : arm), tone, 256U);
    }
}

static void av_home(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    av_floor();
    int n = (int)s->count;
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length] = 0;
    int x = ink_text(&avocet_note, 18, 24, "SECTOR ", INK_SOFT, 120);
    x = ink_text(&avocet_note, x, 24, words, INK_TEXT, 60);
    words[0] = '/', length = append_number(words, 1U, s->count), words[length] = 0;
    (void)ink_text(&avocet_note, x, 24, words, INK_SOFT, 60);
    (void)ink_status(FW - 18, 24, INK_TEXT);
    if (!n) return;
    /* The ring: the furthest first, so that near lines lie over far ones. */
    int where = (int)s->sel * 256 + s->off; /* in 1/256 of a place */
    int order[MENU_ROWS_MAX], near[MENU_ROWS_MAX], count = 0;
    for (int i = 0; i < n && i < (int)MENU_ROWS_MAX; i++) {
        int angle = (int)((long)(i * 256 - where) * 65536 / (n * 256));
        int z = fk_cos(angle), j = count++;
        while (j && near[j - 1] > z) near[j] = near[j - 1], order[j] = order[j - 1], j--;
        near[j] = z, order[j] = i;
    }
    int crowd = n > 9 ? n - 9 : 0;
    for (int k = 0; k < count; k++) {
        int i = order[k];
        if (!fk_row((u32)i, &row)) continue;
        int angle = (int)((long)(i * 256 - where) * 65536 / (n * 256));
        int f = (near[k] + 32768) >> 7; /* 0 at the back, 512 in front */
        int px = FW / 2 + fk_sin(angle) * (FW / 2 - 70) / 32768;
        int py = 118 + f * 90 / 512;
        int size = 16 + (int)((long)f * f * (56 - crowd * 3) / (512 * 512));
        int on = i == (int)s->sel;
        av_thing(av_shape_of(row.icon), px, py, size, i * 9000 + s->off * 96, on ? INK_HUE : INK_TEXT,
                 on ? 256U : 110U + (u32)f * 140U / 512U, on || f > 340);
    }
    for (int k = 0; k < 2; k++) { /* the pad it stands on */
        int rx = 96 - k * 24, ry = 15 - k * 4, px = FW / 2 + rx, py = 290;
        for (int i = 1; i <= 24; i++) {
            int x2 = FW / 2 + fk_cos(i * 65536 / 24) * rx / 32768;
            int y2 = 290 + fk_sin(i * 65536 / 24) * ry / 32768;
            av_line(px, py, x2, y2, INK_HUE, 180U - (u32)k * 80U);
            px = x2, py = y2;
        }
    }
    if (!fk_row(s->sel, &row)) return;
    av_up(row.name);
    av_brackets(FW / 2 - 102, 122, FW / 2 + 102, 292, 20, INK_HUE);
    ink_fill(0, 312, FW, FH - 16, INK_PAPER, 190U);
    (void)fk_text_c(&avocet_title, FW / 2, 340, row.name, INK_HUE, FW - 60);
    /* What is behind it, in one line. */
    char line[128];
    u32 used = 0U, found = fk_behind(s->sel, behind, 5U);
    line[0] = 0;
    for (u32 i = 0U; i < found; i++) {
        u32 len = (u32)string_length(behind[i]);
        if (used + len + 4U >= sizeof(line)) break;
        if (used) line[used++] = ' ', line[used++] = '.', line[used++] = ' ';
        av_copy(line + used, sizeof(line) - used, behind[i]);
        used += len;
    }
    if (!found && row.value[0]) av_copy(line, sizeof(line), row.value);
    (void)fk_text_c(&avocet_note, FW / 2, 378, av_up(line), INK_TEXT, FW - 40);
}

static void av_list(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    av_floor();
    ink_fill(0, 0, FW, FH, INK_PAPER, 110U); /* the grid stays faint behind words */
    int right = ink_status(FW - 18, 24, INK_TEXT);
    av_copy(words, sizeof(words), ink_place(s->root, behind[0], sizeof(behind[0])));
    (void)ink_text(&avocet_text, 18, 24, av_up(words), INK_SOFT, right - 40);
    av_beam(18, 44, FW - 19, 44, 0x1fa7a0U, 180U);
    if (!s->count) return;
    int first = (int)s->sel - AV_ROWS / 2;
    if (first > (int)s->count - AV_ROWS) first = (int)s->count - AV_ROWS;
    if (first < 0) first = 0;
    int wide = 380;
    for (int k = 0; k < AV_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 70 + k * 40, on = first + k == (int)s->sel;
        u32 tone = on ? INK_HUE : row.muted ? INK_SOFT : INK_TEXT;
        av_up(row.name), av_up(row.value);
        int x = on ? 24 + 10 * s->t / 256 : 24;
        if (on) {
            av_brackets(12, y - 18, 12 + wide, y + 18, 9, INK_HUE);
            av_beam(x, y - 7, x + 9, y, INK_HUE, 256U);
            av_beam(x + 9, y, x, y + 7, INK_HUE, 256U);
        }
        int end = wide + 2;
        if (row.star) ink_icon(end - 9, y, XI_STAR, 17, tone), end -= 26;
        if (row.value[0]) end = fk_text_r(&avocet_note, end, y, row.value, tone, 150) - 8;
        else if (row.leads) end = fk_text_r(&avocet_text, end, y, ">", tone, 20) - 8;
        (void)ink_text(&avocet_text, x + 18, y, row.name, tone, end - x - 18);
    }
    if (!fk_row(s->sel, &row)) return;
    int x = 414, w = FW - x - 18;
    ink_fill(x, 58, x + w, FH - 12, INK_PAPER, 256U);
    av_brackets(x, 58, x + w, FH - 12, 18, INK_TEXT);
    int is_game = fk_game(&game);
    if (!fk_art(x + 14, 72, w - 28, 160))
        av_thing(av_shape_of(row.icon), x + w / 2, 150, 66, 7000 + (int)s->sel * 9000 + s->off * 96,
                 INK_HUE, 256U, 1);
    int y = 258, room = w - 28;
    av_up(row.name);
    (void)ink_text(&avocet_text, x + 14, y, row.name, INK_HUE, room);
    if (is_game) {
        char line[64];
        av_copy(line, sizeof(line), join_facts(words, sizeof(words), game.year, "  ", game.genre));
        (void)ink_text(&avocet_note, x + 14, y += 32, av_up(line), INK_TEXT, room);
        (void)ink_text(&avocet_note, x + 14, y += 24, av_up(game.system), INK_SOFT, room);
        if (game.maker[0])
            (void)ink_text(&avocet_note, x + 14, y += 24, av_up(game.maker), INK_SOFT, room);
        if (game.players[0]) {
            av_copy(line, sizeof(line), ink_note(game.players, words, sizeof(words)));
            (void)ink_text(&avocet_note, x + 14, y += 24, av_up(line), INK_SOFT, room);
        }
    } else if (row.value[0]) {
        (void)ink_text(&avocet_title, x + 14, y + 46, av_up(row.value), INK_TEXT, room);
    } else {
        u32 found = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < found; i++)
            (void)ink_text(&avocet_note, x + 14, y += 24, av_up(behind[i]), INK_TEXT, room);
    }
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = '/';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)fk_text_r(&avocet_note, x + w - 10, FH - 28, words, INK_SOFT, 120);
}

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    ink_fill(0, 0, INK_SW, h, 0x06181dU, 256U);
    ink_fill(0, 0, INK_SW, 1, 0x6ff0e4U, 256U);
    ink_fill(0, 1, INK_SW, 4, 0x1fa7a0U, 110U);
    for (int x = 8; x < 240; x += 8) ink_fill(x, 6, x + 1, x % 40 == 8 ? 18 : 12, 0x1fa7a0U, 210U);
}

static void lk_draw(const struct fk *s) {
    if (s->home) av_home(s);
    else av_list(s);
}

static void lk_start(void) {
    av_floor();
    av_thing(0U, FW / 2, 200, 66, 6000, INK_HUE, 256U, 1);
}
