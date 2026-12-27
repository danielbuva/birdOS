/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Avocet: the menu drawn in lines of light, as an early vector game drew space
 * (apps/avocet/README.md). On Home a ring of wire shapes stands over a grid and
 * the D-pad swings the next one to the front. A list is a column of names beside
 * a frame with the row's shape and what is known. Nothing moves at rest. */

#define INK_PAPER 0x02070aU
#define INK_TEXT 0x50f0dcU
#define INK_SOFT 0x3a9f94U
#define INK_BACK 0x0c2229U
#define INK_HUE 0xffd24aU
#define LK_MS 170U
#define LK_RADIUS 0
/* The hints stand on the dark itself. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xbffff6U
#define FOOT_DISC 0x8df7e8U
#define FOOT_LETTER 0x02070aU
#define FOOT_TEXT 0xbffff6U
#include "../flock/kit.h"
#include "assets.generated.h"

#define AV_HORIZON 288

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
    /* The grid's slants run far off the screen: walk only what is on it. */
    int near = steep ? ink_top : 0, past = steep ? ink_end : ink_w;
    if (a < near) at += step * (near - a), a = near;
    if (b >= past) b = past - 1;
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

/* A solid line a little over three pixels thick with soft edges: at each step
 * along its longer way, one short span. */
static void av_thick(int ax, int ay, int bx, int by, u32 tone) {
    int dx = bx - ax, dy = by - ay;
    int steep = (dy < 0 ? -dy : dy) > (dx < 0 ? -dx : dx);
    int a = steep ? ay : ax, b = steep ? by : bx, c = steep ? ax : ay, d = steep ? bx : by;
    if (a > b) {
        int t = a;
        a = b, b = t, t = c, c = d, d = t;
    }
    long at = ((long)c << 8) + 128, step = b > a ? ((long)(d - c) << 8) / (b - a) : 0;
    int half = 420 + (int)(step * step * 172 >> 16); /* wider across a slant */
    for (; a <= b; a++, at += step) {
        int lo = (int)at - half, hi = (int)at + half;
        for (int p = lo >> 8; p <= (hi - 1) >> 8; p++) {
            int cover = (hi < (p + 1) * 256 ? hi : (p + 1) * 256) - (lo > p * 256 ? lo : p * 256);
            int x = steep ? p : a, y = steep ? a : p;
            if (x < 0 || x >= ink_w || y < ink_top || y >= ink_end) continue;
            u32 *out = ink_to + y * ink_w + x;
            *out = ink_mix(*out, tone, (u32)cover);
        }
    }
}

/* A line `wide` pixels thick, one to three. */
static void av_stroke(int ax, int ay, int bx, int by, int wide, u32 tone, u32 share) {
    if (wide > 2) { /* a solid, smooth line */
        av_thick(ax, ay, bx, by, tone);
        return;
    }
    int flat = (ax > bx ? ax - bx : bx - ax) > (ay > by ? ay - by : by - ay);
    int ox = flat ? 0 : 1, oy = flat ? 1 : 0;
    av_line(ax, ay, bx, by, tone, share);
    if (wide > 1) av_line(ax + ox, ay + oy, bx + ox, by + oy, tone, share);
}

/* The grid running to its horizon, as the sketch rules it, `up` rows higher. */
static void av_grid(int up) {
    for (int k = -8; k <= 8; k++)
        av_stroke(FW / 2 + k * 18, AV_HORIZON - up, FW / 2 + k * 180, 480 - up, 2, 0x0d4a4fU, 230U);
    for (int k = 1; k < 8; k++) {
        int y = AV_HORIZON + k * k * 39 / 10 - up;
        if (y < 479 - up) av_stroke(0, y, FW - 1, y, 2, 0x0d4a4fU, 230U);
    }
    av_stroke(0, AV_HORIZON - up, FW - 1, AV_HORIZON - up, 2, 0x17767dU, 256U);
}

static void av_floor(void) {
    for (int i = 0; i < FW * FH; i++) ink_to[i] = 0xff000000U | INK_PAPER;
    av_grid(0);
}

/* The sketch's three wire shapes, in tenths: a cube, a pyramid, a gem. */
static const signed char av_point[3][8][3] = {
    {{-10, -10, -10}, {10, -10, -10}, {10, 10, -10}, {-10, 10, -10},
     {-10, -10, 10}, {10, -10, 10}, {10, 10, 10}, {-10, 10, 10}},
    {{0, -14, 0}, {10, 8, 10}, {-10, 8, 10}, {-10, 8, -10}, {10, 8, -10}},
    {{0, -15, 0}, {0, 15, 0}, {12, 0, 0}, {-12, 0, 0}, {0, 0, 12}, {0, 0, -12}},
};
static const u8 av_edge[3][12][2] = {
    {{0, 1}, {1, 2}, {2, 3}, {3, 0}, {4, 5}, {5, 6}, {6, 7}, {7, 4}, {0, 4}, {1, 5}, {2, 6}, {3, 7}},
    {{0, 1}, {0, 2}, {0, 3}, {0, 4}, {1, 2}, {2, 3}, {3, 4}, {4, 1}},
    {{0, 2}, {0, 3}, {0, 4}, {0, 5}, {1, 2}, {1, 3}, {1, 4}, {1, 5}, {2, 4}, {4, 3}, {3, 5}, {5, 2}},
};
static const u8 av_points[3] = {8, 5, 6}, av_edges[3] = {12, 8, 12};

/* The shape of the nth row, `size` pixels from its middle to its edge, turned
 * `turn` (65536 to a full turn) and seen a little from above. */
static void av_thing(u32 row, int cx, int cy, int size, int turn, u32 tone, u32 share, int wide) {
    u32 kind = row % 3U;
    int at[8][2], co = fk_cos(turn), si = fk_sin(turn);
    for (int i = 0; i < av_points[kind]; i++) {
        int x = av_point[kind][i][0], y = av_point[kind][i][1], z = av_point[kind][i][2];
        int rx = (x * co - z * si) >> 7, rz = (x * si + z * co) >> 7; /* tenths, in 1/256 */
        int ry = y * 256 + rz * 3 / 10;
        int depth = 40 * 256 + rz;
        at[i][0] = cx + (int)((long)rx * size * 40 / (depth * 10L));
        at[i][1] = cy + (int)((long)ry * size * 40 / (depth * 10L));
    }
    for (int i = 0; i < av_edges[kind]; i++) {
        const int *a = at[av_edge[kind][i][0]], *b = at[av_edge[kind][i][1]];
        if (wide > 2) { /* the chosen one's faint glow */
            av_stroke(a[0] - 2, a[1], b[0] - 2, b[1], 1, tone, share / 6U);
            av_stroke(a[0] + 2, a[1], b[0] + 2, b[1], 1, tone, share / 6U);
        }
        av_stroke(a[0], a[1], b[0], b[1], wide, tone, share);
    }
}

static char *av_up(char *s) {
    for (char *p = s; *p; p++)
        if (*p >= 'a' && *p <= 'z') *p = (char)(*p - 32);
        else if ((u8)p[0] == 0xc3 && (u8)p[1] >= 0xa0 && (u8)p[1] <= 0xbe)
            p++, *p = (char)((u8)*p - 32); /* an accented letter already in UTF-8 */
    return s;
}

static void av_copy(char *to, u32 room, const char *from) {
    u32 n = 0U;
    while (from[n] && n + 1U < room) to[n] = from[n], n++;
    to[n] = 0;
}

static void av_home(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    av_floor();
    int n = (int)s->count;
    u32 length = 0U;
    if (s->sel + 1U < 10U) words[length++] = '0';
    length = append_number(words, length, s->sel + 1U);
    words[length] = 0;
    int x = ink_text(&avocet_note, 18, 26, "SECTOR ", INK_TEXT, 140);
    (void)ink_text(&avocet_note, x, 26, words, INK_TEXT, 60);
    (void)ink_status(FW - 18, 26, INK_TEXT);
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
    for (int k = 0; k < count; k++) {
        int i = order[k];
        int angle = (int)((long)(i * 256 - where) * 65536 / (n * 256));
        int f = (near[k] + 32768) >> 8; /* 0 at the back, 256 in front */
        int px = FW / 2 + fk_sin(angle) * (FW / 2 - 84) / 32768;
        int py = 186 + f * 66 / 256;
        int size = 12 + f * f * 54 / 65536;
        int on = i == (int)s->sel;
        av_thing((u32)i, px, py, size, where * 33 + i * 10430, on ? INK_HUE : INK_TEXT,
                 on ? 256U : 51U + (u32)f * 154U / 256U, on ? 3 : 2);
    }
    if (!fk_row(s->sel, &row)) return;
    av_up(row.name);
    look_chosen(362, 432);
    (void)fk_text_c(&avocet_title, FW / 2, 382, row.name, INK_HUE, FW - 60);
    /* What is behind it, in one line. */
    char line[128];
    u32 used = 0U, found = fk_behind(s->sel, behind, 5U);
    line[0] = 0;
    for (u32 i = 0U; i < found; i++) {
        u32 len = (u32)string_length(behind[i]);
        if (used + len + 3U >= sizeof(line)) break;
        if (used) line[used++] = ',', line[used++] = ' ';
        av_copy(line + used, sizeof(line) - used, behind[i]);
        used += len;
    }
    if (!found && row.value[0]) av_copy(line, sizeof(line), row.value);
    (void)fk_text_c(&avocet_note, FW / 2, 422, av_up(line), INK_TEXT, FW - 24);
}

/* A line of the frame's facts: a label, then what is known. */
static void av_fact(int x, int *y, const char *label, char *value, int room) {
    char up[96];
    if (!value[0]) return;
    av_copy(up, sizeof(up), value);
    *y += 27;
    int at = ink_text(&avocet_note, x, *y, label, INK_TEXT, 90);
    (void)at;
    (void)ink_text(&avocet_note, x + 66, *y, av_up(up), INK_TEXT, room - 66);
}

static void av_list(const struct fk *s) {
    char words[96], behind[9][48], title[128];
    struct fk_row row;
    struct fk_game game;
    av_floor();
    int right = ink_status(FW - 18, 26, INK_TEXT);
    av_copy(words, sizeof(words), ink_place(s->root, behind[0], sizeof(behind[0])));
    av_copy(title, sizeof(title), join_facts(title, sizeof(title), av_up(words), " // ", "TARGETS"));
    (void)ink_text(&avocet_note, 24, 26, title, INK_TEXT, right - 40);
    if (!s->count) return;
    int x = FW - 312, w = 288;
    for (int k = -4; k <= 4; k++) {
        int i = (int)s->sel + k;
        if (i < 0 || i >= (int)s->count || !fk_row((u32)i, &row)) continue;
        int d = k * 256 - s->off, far = d < 0 ? -d : d;
        int y = 216 + 45 * d / 256;
        if (y < 62 || y > 420) continue;
        int on = !k, left = 24 + 12 * far / 256;
        u32 tone = on ? INK_HUE : ink_mix(INK_PAPER, INK_TEXT, far > 1024 ? 60U : (u32)(256 - far * 51 / 256));
        av_up(row.name), av_up(row.value);
        if (on) {
            int p[3][2] = {{left, y - 8}, {left + 13, y}, {left, y + 8}};
            fk_poly(p, 3, INK_HUE, 256U);
        }
        int end = x - 16;
        if (row.star) ink_icon(end - 8, y, XI_STAR, 15, tone), end -= 24;
        if (row.value[0]) end = fk_text_r(&avocet_note, end, y, row.value, tone, 130) - 8;
        (void)ink_text(on ? &avocet_text : &avocet_note, left + 24, y, row.name, tone, end - left - 24);
    }
    ink_fill(x, 48, x + w, 432, INK_PAPER, 256U);
    ink_fill(x, 48, x + w, 50, INK_TEXT, 200U);
    ink_fill(x, 430, x + w, 432, INK_TEXT, 200U);
    ink_fill(x, 48, x + 2, 432, INK_TEXT, 200U);
    ink_fill(x + w - 2, 48, x + w, 432, INK_TEXT, 200U);
    if (!fk_row(s->sel, &row)) return;
    av_thing(s->sel, x + w / 2, 160, 62, ((int)s->sel * 256 + s->off) * 57 + 6000, INK_HUE, 256U, 3);
    int at = x + 16, y = 282, room = w - 30;
    av_up(row.name);
    (void)ink_text(&avocet_note, at, y, row.name, INK_HUE, room);
    if (fk_game(&game)) {
        av_fact(at, &y, "SYS", (char *)game.system, room);
        av_fact(at, &y, "YEAR", (char *)game.year, room);
        av_fact(at, &y, "KIND", (char *)game.genre, room);
        if (game.players[0]) {
            char crew[64];
            av_copy(crew, sizeof(crew), ink_note(game.players, words, sizeof(words)));
            av_fact(at, &y, "CREW", crew, room);
        }
        av_fact(at, &y, "BY", (char *)game.maker, room);
    } else if (row.value[0]) {
        (void)ink_text(&avocet_text, at, y + 40, av_up(row.value), INK_TEXT, room);
    } else {
        u32 found = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < found; i++)
            (void)ink_text(&avocet_note, at, y += 27, av_up(behind[i]), INK_TEXT, room);
    }
}

static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, INK_PAPER, 256U);
    av_grid(INK_FOOT); /* the grid runs on under the hints */
}

static void lk_draw(const struct fk *s) {
    if (s->home) av_home(s);
    else av_list(s);
}

static void lk_start(void) {
    av_floor();
    av_thing(0U, FW / 2, 252, 66, 0, INK_HUE, 256U, 3);
}
