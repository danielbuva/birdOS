/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Heron: the menu as a museum at night (apps/heron/README.md). Each row is a
 * framed work on one long wall; a press walks to the next. The chosen one
 * stands under a lamp, and in a list a placard beside it holds what is known
 * about it. Nothing moves at rest. */

#define INK_PAPER 0xefe8d8U
#define INK_TEXT 0x24211cU
#define INK_SOFT 0x6f6757U
#define INK_BACK 0xfffaeeU
#define INK_HUE 0x8a6a3bU
#define LK_MS 160U
#define LK_RADIUS 0
/* The hints stand on the gallery floor. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf0e4ccU
#define FOOT_DISC 0xb08d57U
#define FOOT_LETTER 0x24180fU
#define FOOT_TEXT 0xf0e4ccU
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define HE_WALL 0x2b3a36U
#define HE_GOLD 0xb08d57U
#define HE_GILT 0x8a6a3bU
#define HE_FLOOR 0x5a3d2bU
#define HE_BOARD 0x4a3123U
#define HE_LINE 360         /* where wall meets floor */

/* The wall with the lamp's cone of light around `lamp`, and the bare floor:
 * painted once for each place the lamp hangs and kept. */
static void he_room(int lamp) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int kept_lamp = -1;
    if (kept_lamp == lamp) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    ink_fill(0, 0, FW, HE_LINE, HE_WALL, 256U);
    for (int y = 0; y < HE_LINE - 9; y++) {
        int half = 24 + y * 132 / (HE_LINE - 15);
        ink_fill(lamp - half, y, lamp + half, y + 1, 0xffecbeU, (u32)(87 * (HE_LINE - 9 - y) / (HE_LINE - 9)));
    }
    ink_fill(0, HE_LINE - 9, FW, HE_LINE, 0x1d2724U, 256U);
    ink_fill(0, HE_LINE, FW, FH, HE_FLOOR, 256U);
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    kept_lamp = lamp;
}

/* The floor's boards, which slide under a step along the wall. `from` is the
 * screen row the first line of the picture being drawn stands on. */
static void he_boards(int shift, int from) {
    for (int k = -1; k <= 14; k++) {
        int m = k * 90 + shift; /* sketch units times three */
        fk_line(m - 270, 480 - from, m * 3 / 5 - 18, HE_LINE - from, 3, HE_BOARD);
    }
}

/* A flat gilt frame and what is inside it, lifted off the wall by its shadow. */
static void he_frame(int x0, int y0, int w, int h, u32 inside) {
    fn_shadow(x0, y0, x0 + w, y0 + h, 7, 12, 120U);
    ink_fill(x0, y0, x0 + w, y0 + h, HE_GOLD, 256U);
    fn_bevel(x0, y0, x0 + w, y0 + h, 2, 0xd8bb82U, 0x6b4f24U, 200U);
    ink_fill(x0 + 9, y0 + 9, x0 + w - 9, y0 + h - 9, inside, 256U);
    fn_bevel(x0 + 7, y0 + 7, x0 + w - 7, y0 + h - 7, 2, 0x6b4f24U, 0xe9cc8cU, 180U);
}

/* The museum's own works, for what has no picture: a disc and a bar, a
 * triangle and a dot, or two squares, by the row, so each stays itself. */
static void he_sign(int x, int y, u32 row) {
    static const u32 hues[] = {0xe07a5fU, 0xf2cc8fU, 0x81b29aU, 0xc38d9eU, 0x7ea8beU,
                               0xe0a458U, 0xa3b18aU, 0xd1495bU, 0x6d9dc5U, 0x9a8c98U};
    u32 hue = hues[row % 10U];
    if (row % 3U == 0U) {
        ink_disc((float)x, (float)y, 42.0f, hue);
        ink_fill(x - 54, y + 18, x + 54, y + 27, 0xf4f1deU, 256U);
    } else if (row % 3U == 1U) {
        int p[3][2] = {{x, y - 48}, {x + 51, y + 39}, {x - 51, y + 39}};
        fk_poly(p, 3, hue, 256U);
        ink_disc((float)(x + 18), (float)(y - 18), 18.0f, 0x3d405bU);
    } else {
        ink_fill(x - 42, y - 42, x + 12, y + 12, hue, 256U);
        ink_fill(x - 12, y - 12, x + 42, y + 42, 0x3d405bU, 256U);
    }
}

/* A cream card with a name on it, under a frame. */
static void he_plate(int cx, const char *title, int limit) {
    char name[96];
    u32 n = 0U;
    for (; title[n] && n + 1U < sizeof(name); n++)
        name[n] = title[n] >= 'a' && title[n] <= 'z' ? (char)(title[n] - 32) : title[n];
    name[n] = 0;
    int width = ink_width(&heron_text, name) + 28;
    if (width < 132) width = 132;
    if (width > limit) width = limit;
    fn_shadow(cx - width / 2, 282, cx + width / 2, 324, 4, 7, 100U);
    ink_fill(cx - width / 2, 282, cx + width / 2, 324, INK_PAPER, 256U);
    (void)fk_text_c(&heron_text, cx, 303, name, 0x222222U, width - 16);
}

static void he_home(const struct fk *s) {
    int cx = FW / 2, gap = FW * 300 / 720;
    he_room(cx);
    he_boards(-s->off * 450 / 256 % 90, 0);
    if (!s->count) return;
    for (int k = -2; k <= 2; k++) {
        struct fk_row row;
        int i = (int)s->sel + k, n = (int)s->count;
        i = ((i % n) + n) % n;
        if (n < 3 && (k < 0 || k >= n)) continue;
        int x = cx + k * gap - s->off * gap / 256;
        if (x < -130 || x > FW + 130 || !fk_row((u32)i, &row)) continue;
        he_frame(x - 102, 84, 204, 180, INK_PAPER);
        he_sign(x, 174, (u32)i);
        he_plate(x, row.name, 210);
    }
    /* What is inside the chosen one, written on the floor. */
    char behind[8][48];
    u32 n = fk_behind(s->sel, behind, 8U), shown = 0U;
    const struct ink_font *font = &heron_text;
    int wide = 0;
    for (; shown < n; shown++) wide += ink_width(font, behind[shown]) + 22;
    if (wide > FW - 16) font = &heron_note;
    for (shown = 0U, wide = 0; shown < n; shown++) {
        int more = ink_width(font, behind[shown]) + 22;
        if (wide + more > FW - 16) break;
        wide += more;
    }
    int x = (FW - wide + 22) / 2;
    for (u32 i = 0U; i < shown; i++)
        x = ink_text(font, x, 408, behind[i], 0xf3e7cfU, FW) + 22;
}

static void he_placard(const struct fk *s, int x0, int w, const struct fk_row *row) {
    struct fk_game game;
    char words[96], behind[9][48];
    int x = x0 + 18, limit = w - 30;
    fn_shadow(x0, 90, x0 + w, 324, 7, 12, 120U);
    ink_fill(x0, 90, x0 + w, 324, INK_PAPER, 256U);
    (void)ink_text(ink_width(&heron_title, row->name) > limit ? &heron_text : &heron_title, x, 121,
                   row->name, 0x222222U, limit);
    if (fk_game(&game)) {
        char line[64];
        (void)ink_text(&heron_note, x, 160,
                       join_facts(line, sizeof(line), game.system, ", ", game.year), 0x444444U, limit);
        ink_fill(x, 182, x + 72, 184, HE_GILT, 256U);
        const char *rest[3] = {game.genre, game.players, game.maker};
        int y = 208;
        for (u32 i = 0U; i < 3U; i++)
            if (rest[i][0]) {
                (void)ink_text(&heron_note, x, y, i == 1U ? ink_note(rest[i], words, sizeof(words))
                               : rest[i], 0x222222U, limit);
                y += 30;
            }
        if (game.favorite) ink_icon(x0 + w - 24, 304, XI_STAR, 24, HE_GOLD);
    } else {
        ink_fill(x, 147, x + 72, 149, HE_GILT, 256U);
        if (row->value[0]) {
            (void)ink_text(&heron_text, x, 180, row->value, INK_HUE, limit);
        } else {
            u32 n = fk_behind(s->sel, behind, 9U);
            for (u32 i = 0U; i < n && i < 5U; i++)
                (void)ink_text(&heron_note, x, 176 + (int)i * 30, behind[i], 0x444444U, limit);
        }
    }
}

static void he_list(const struct fk *s) {
    int cx = FW * 234 / 720;
    struct fk_row chosen;
    he_room(cx);
    he_boards(-s->off * 450 / 256 % 90, 0);
    if (!s->count) return;
    for (int k = -2; k <= 3; k++) {
        struct fk_row row;
        int i = (int)s->sel + k;
        if (i < 0 || i >= (int)s->count) continue; /* a list has ends */
        /* The works ahead hang farther apart, so the placard has room. */
        int d = k * 256 - s->off;
        int x = cx + d * (d > 0 ? 354 + 120 * (d < 256 ? d : 256) / 256 : 354) / 256;
        if (x < -140 || x > FW + 140 || !fk_row((u32)i, &row)) continue;
        he_frame(x - 132, 54, 264, 288, HE_GILT);
        /* The chosen game's own picture; any other row shows the museum's work. */
        if (i == (int)s->sel && ink_picture_shown() && fk_art(x - 111, 75, 222, 246)) continue;
        ink_fill(x - 111, 75, x + 111, 321, INK_PAPER, 256U);
        he_sign(x, 198, (u32)i);
    }
    int x0 = FW * 408 / 720;
    if (fk_row(s->sel, &chosen)) he_placard(s, x0, FW - x0 - 24, &chosen);
}

static void he_head(const struct fk *s) {
    char words[96];
    int right = ink_status(FW - 16, 26, INK_PAPER);
    if (!s->home)
        (void)ink_text(&heron_text, 16, 26, ink_place(s->root, words, sizeof(words)), 0xf3e7cfU,
                       right - 40);
}

static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, HE_FLOOR, 256U);
    he_boards(0, INK_FOOT);
}

static void lk_draw(const struct fk *s) {
    if (s->home) he_home(s);
    else he_list(s);
    he_head(s);
}

static void lk_start(void) {
    he_room(FW / 2);
}
