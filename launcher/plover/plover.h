/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Plover: the menu as a small planet (apps/plover/README.md). Every row is a
 * place on it; a press turns the world until the next one stands on top. Nothing
 * moves at rest. */

#define INK_PAPER 0xfff6ecU
#define INK_TEXT 0x2a2140U
#define INK_SOFT 0x665a7aU
#define INK_BACK 0xfffaf4U
#define INK_HUE 0xd8664fU
#define LK_MS 150U
#define LK_RADIUS 12
#include "../flock/kit.h"
#include "assets.generated.h"

#define PL_CX (FW / 2)
#define PL_CY 690
#define PL_R 390
#define PL_STEP 3500          /* between two places, 65536 to the full turn */
#define PL_LAND 0x4f8f6aU
#define PL_WHITE 0xffffffU
#define PL_WARM 0xffe8d6U
#define PL_DOOR 0x4a2f4fU

static const u32 pl_hues[] = {0xff8a65U, 0xffd166U, 0x7bdff2U, 0xb2f7a0U, 0xf7a1c4U, 0xc3aefcU,
                              0xffe29aU, 0x9fd8cbU, 0xf4978eU};

/* Sky, stars and the planet's body never move: painted once and kept. */
static void pl_paint_world(void) {
    fk_gradient(0, 0, FW, FH, 0x1b1e4bU, 0xc96f7aU);
    for (int k = 0; k < 90; k++) {
        u32 h = (u32)k * 2654435761U;
        h = (h ^ h >> 15) * 0x2c1b3c6dU;
        int x = (int)(h % FW), y = (int)((h >> 12) % 260U);
        ink_fill(x, y, x + (k % 7 ? 2 : 4), y + (k % 7 ? 2 : 4), 0xd8d4f0U, 256U);
    }
    ink_disc((float)PL_CX, (float)PL_CY, (float)(PL_R + 14), 0x8fb7a8U);
    ink_disc((float)PL_CX, (float)PL_CY, (float)PL_R, PL_LAND);
    ink_disc((float)(PL_CX - 130), 450.0f, 60.0f, 0x5ea377U);
    ink_disc((float)(PL_CX + 170), 510.0f, 46.0f, 0x5ea377U);
    ink_disc((float)(PL_CX + 20), 430.0f, 34.0f, 0x457f5dU);
}

static void pl_world(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (!painted) {
        pl_paint_world();
        for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
        painted = 1;
        return;
    }
    for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
}

/* A place standing with its foot at (x,y), `s` 256ths of its size: a house, a
 * tower, a tree or a hall by the row, with the row's sign on it. */
static void pl_place(int x, int y, u32 row, u32 icon, int s) {
    u32 hue = fk_hue(row, pl_hues, 9U);
#define P(v) ((v) * s / 256)
    switch (row & 3U) {
    case 0: {
        ink_fill(x - P(34), y - P(62), x + P(34), y + P(6), hue, 256U);
        int roof[3][2] = {{x - P(44), y - P(62)}, {x, y - P(104)}, {x + P(44), y - P(62)}};
        fk_poly(roof, 3, PL_DOOR, 256U);
        break;
    }
    case 1:
        ink_fill(x - P(24), y - P(96), x + P(24), y + P(6), hue, 256U);
        ink_disc((float)x, (float)(y - P(96)), (float)P(24), hue);
        ink_fill(x - P(8), y - P(26), x + P(8), y + P(6), PL_DOOR, 256U);
        break;
    case 2:
        ink_fill(x - P(6), y - P(44), x + P(6), y + P(6), 0x7a5236U, 256U);
        ink_disc((float)x, (float)(y - P(70)), (float)P(38), hue);
        ink_disc((float)(x - P(24)), (float)(y - P(50)), (float)P(22), hue);
        ink_disc((float)(x + P(24)), (float)(y - P(50)), (float)P(22), hue);
        break;
    default:
        ink_fill(x - P(46), y - P(48), x + P(46), y + P(6), hue, 256U);
        ink_disc((float)x, (float)(y - P(48)), (float)P(32), hue);
        break;
    }
    ink_icon(x, y - P((row & 3U) == 2U ? 68 : 40), icon, P(34), INK_TEXT);
#undef P
}

/* The places over the top of the world, the chosen one highest and largest. A
 * list has ends; Home goes all the way round when there are places enough. */
static void pl_places(const struct fk *s) {
    int n = (int)s->count;
    for (int k = -3; k <= 3; k++) {
        struct fk_row row;
        int i = (int)s->sel + k;
        if (s->home && n >= 7) i = ((i % n) + n) % n;
        else if (i < 0 || i >= n) continue;
        if (!fk_row((u32)i, &row)) continue;
        int moved = k * 256 - s->off;
        int angle = moved * PL_STEP / 256;
        int x = PL_CX + fk_sin(angle) * PL_R / 32768;
        int y = PL_CY - fk_cos(angle) * PL_R / 32768;
        if (x < -60 || x > FW + 60 || y > FH) continue;
        int far = moved < 0 ? -moved : moved;
        int size = 256 + (far < 256 ? (256 - far) * 110 / 256 : 0);
        pl_place(x, y, (u32)i, row.icon, size);
    }
}

static void lk_draw(const struct fk *s) {
    char words[96], line[64], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    pl_world();
    pl_places(s);
    int right = ink_status(FW - 16, 24, PL_WHITE);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(s->root, words, sizeof(words));
    (void)ink_text(&plover_note, 16, 24, title, PL_WARM, right - 30);
    if (!s->count || !fk_row(s->sel, &row)) return;
    int is_game = !s->home && fk_game(&game);
    if (is_game) {
        /* A billboard: the picture and what is known, over the planet. */
        ink_box(24, 46, FW - 24, 218, 14, 0x1d1a3cU);
        int shown = fk_art(36, 56, 156, 152);
        int x = shown ? 212 : 44, room = FW - 44 - x;
        (void)ink_text(&plover_title, x, 84, row.name, PL_WHITE, room);
        join_facts(line, sizeof(line), game.system, ", ", game.year);
        (void)ink_text(&plover_note, x, 126, line, PL_WARM, room);
        join_facts(line, sizeof(line), game.genre, ", ", game.maker);
        (void)ink_text(&plover_note, x, 152, line, PL_WARM, room);
        if (game.players[0])
            (void)ink_text(&plover_note, x, 178, ink_note(game.players, words, sizeof(words)),
                           0xcfe3ffU, room);
    } else {
        (void)fk_text_c(&plover_big, FW / 2, 76, row.name, PL_WHITE, FW - 60);
        if (row.value[0]) {
            (void)fk_text_c(&plover_title, FW / 2, 122, row.value, PL_WARM, FW - 60);
        } else {
            u32 n = fk_behind(s->sel, behind, 9U), length = 0U;
            for (u32 i = 0U; i < n; i++) {
                if (length && length + 4U < sizeof(words))
                    words[length++] = ' ', words[length++] = ' ', words[length++] = ' ';
                for (u32 j = 0U; behind[i][j] && length + 1U < sizeof(words); j++)
                    words[length++] = behind[i][j];
            }
            words[length] = 0;
            (void)fk_text_c(&plover_note, FW / 2, 118, words, PL_WARM, FW - 60);
        }
    }
    if (row.star) ink_icon(FW - 46, 66, XI_STAR, 28, 0xffd166U);
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)fk_text_c(&plover_note, FW / 2, 416, words, PL_WHITE, 200);
}

static void lk_start(void) { pl_world(); }
