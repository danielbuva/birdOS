/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Sandpiper: the menu as a shore (apps/sandpiper/README.md). On Home each part
 * of the menu is a shell on the tide line; in a list every row is a photo laid
 * along the sand, footprints under it, walking by one with each press. Nothing
 * moves at rest. */

#define INK_PAPER 0xfffaf0U
#define INK_TEXT 0x3b2c17U
#define INK_SOFT 0x7d6035U
#define INK_BACK 0xfff3dcU
#define INK_HUE 0xd4603fU
#define LK_MS 130U
#define LK_RADIUS 8
#include "../flock/kit.h"
#include "assets.generated.h"

#define SP_SAND 0xf1dcb4U
#define SP_PRINT 0xcfb586U
#define SP_SEA 0x5fb3bdU
#define SP_DEEP 0x153c42U

/* Sky, sea, foam and sand: painted once and kept. */
static void sp_paint_shore(void) {
    fk_gradient(0, 0, FW, 90, 0xcfeaf0U, 0xb4dee6U);
    fk_gradient(0, 90, FW, 150, 0x4a9fabU, SP_SEA);
    ink_fill(0, 150, FW, FH, SP_SAND, 256U);
    ink_fill(0, 140, FW, 150, 0xe9f7f5U, 256U);
    ink_end = 162;
    for (int x = 0; x <= FW; x += 48) ink_disc((float)x + 24.0f, 140.0f, 26.0f, 0xe9f7f5U);
    ink_end = FH;
    for (int i = 0; i < 260; i++) { /* grains */
        int x = (i * 193 + 37) % FW, y = 176 + (i * 101 + 11) % (FH - 180);
        ink_fill(x, y, x + 3, y + 3, i & 1 ? 0xe3c997U : 0xfaeac8U, 256U);
    }
}

static void sp_shore(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (!painted) {
        sp_paint_shore();
        for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
        painted = 1;
        return;
    }
    for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
}

/* A scallop: the round of its back over the point it hinges on, with ribs. */
static void sp_shell(int x, int y, int r, u32 tone) {
    ink_end = y + 1;
    ink_disc((float)x, (float)y, (float)r, tone);
    ink_end = FH;
    int p[3][2] = {{x - r, y}, {x + r, y}, {x, y + r * 6 / 10}};
    fk_poly(p, 3, tone, 256U);
    u32 rib = ink_mix(tone, 0x000000U, 60U);
    for (int k = -2; k <= 2; k++)
        fk_line(x, y + r / 2, x + k * r * 4 / 10, y - r * 3 / 4 + (k < 0 ? -k : k) * r / 6, 2, rib);
}

static void sp_print(int x, int y, int side) {
    ink_box(x, y + side * 8, x + 12, y + side * 8 + 7, 3, SP_PRINT);
    ink_box(x + 14, y + side * 8 + 1, x + 19, y + side * 8 + 6, 2, SP_PRINT);
}

/* The trail: its steps move with the walk, by half a photo. */
static void sp_prints(int y, int shift) {
    for (int x = -44 + shift % 56, k = 0; x < FW; x += 28, k++) sp_print(x, y, (x - shift % 56 + 4400) / 28 & 1);
}

static void sp_status(void) { (void)ink_status(FW - 16, 26, SP_DEEP); }

static void sp_home(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    sp_shore();
    sp_status();
    (void)ink_text(&sandpiper_text, 18, 26, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)),
                   SP_DEEP, 200);
    if (!s->count || !fk_row(s->sel, &row)) return;
    /* What lies under the chosen shell, on a slip of paper. */
    u32 n = fk_behind(s->sel, behind, 8U);
    int rows = n ? (int)(n + 1U) / 2 : 0;
    int top = 186;
    (void)fk_text_c(&sandpiper_title, FW / 2, top, row.name, INK_TEXT, FW - 80);
    if (n) {
        ink_box(150, top + 30, FW - 150, top + 42 + rows * 28, 8, INK_PAPER);
        for (u32 i = 0U; i < n; i++)
            (void)fk_text_c(&sandpiper_note, i & 1U ? FW / 2 + 105 : FW / 2 - 105,
                            top + 50 + (int)(i / 2U) * 28, behind[i], INK_TEXT, 196);
    }
    int count = (int)s->count, wide = count * 112 > FW - 24 ? (FW - 24) / count : 112;
    int x0 = (FW - count * wide) / 2;
    for (int i = 0; i < count; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int on = i == (int)s->sel, x = x0 + i * wide + wide / 2;
        int r = wide >= 80 ? 30 : wide * 2 / 5;
        /* The tide line rises and falls a little along the shore. */
        int y = 362 + fk_sin(i * 11000) * 9 / 32768 - (on ? 22 * s->t / 256 : 0);
        if (on) ink_box(x - r, 392, x + r, 398, 3, SP_PRINT);
        sp_shell(x, y, on ? r + r / 3 : r, on ? INK_HUE : 0xc9a57aU);
        ink_icon(x, y - r / 3, row.icon, r, on ? 0xffffffU : INK_TEXT);
        if (wide >= 76) (void)fk_text_c(&sandpiper_note, x, 420, row.name, on ? INK_HUE : INK_TEXT, wide - 6);
    }
}

static void sp_list(const struct fk *s) {
    char words[128], line[64];
    struct fk_row row;
    struct fk_game game;
    sp_shore();
    sp_status();
    (void)ink_text(&sandpiper_text, 18, 26, ink_place(s->root, words, sizeof(words)), SP_DEEP, 440);
    if (!s->count) return;
    int pitch = 176, shift = s->off * pitch / 256;
    sp_prints(382, -((int)s->sel * pitch / 2) + shift / 2);
    for (int k = -2; k <= 3; k++) {
        int i = (int)s->sel + k;
        if (i < 0 || i >= (int)s->count || !fk_row((u32)i, &row)) continue;
        /* The chosen photo lies at the left third, lifted and larger. */
        int x = 224 + k * pitch - shift + (k > 0 ? 34 : k < 0 ? -34 : 0);
        int on = !k, w = on ? 208 : 140, h = on ? 196 : 148, y = on ? 164 : 196;
        if (x + w / 2 < 0 || x - w / 2 > FW) continue;
        ink_fill(x - w / 2 + 6, y + h, x + w / 2 + 6, y + h + 6, 0xc8ac7cU, 256U);
        ink_fill(x - w / 2, y, x + w / 2, y + h, INK_PAPER, 256U);
        ink_fill(x - w / 2 + 10, y + 10, x + w / 2 - 10, y + h - 38,
                 ink_mix(0x9fd0d8U, INK_PAPER, on ? 40U : 120U), 256U);
        if (!on || !fk_art(x - w / 2 + 12, y + 12, w - 24, h - 52))
            ink_icon(x, y + h / 2 - 18, row.icon, on ? 80 : 54, SP_DEEP);
        (void)fk_text_c(&sandpiper_note, x, y + h - 19, row.name, INK_TEXT, w - 16);
        if (row.star) ink_icon(x + w / 2 - 16, y + 16, XI_STAR, 24, INK_HUE);
    }
    if (!fk_row(s->sel, &row)) return;
    (void)ink_text(&sandpiper_title, 18, 68, row.name, SP_DEEP, FW - 36);
    int is_game = fk_game(&game);
    /* The facts on a slip of paper, clear of the sea. */
    char behind[9][48];
    u32 n = is_game ? 0U : fk_behind(s->sel, behind, 8U);
    if (is_game || row.value[0] || n)
        ink_box(10, 86, FW - 10, is_game ? 138 : 130, 8, INK_PAPER);
    if (is_game) {
        join_facts(line, sizeof(line), game.system, ", ", game.year);
        (void)ink_text(&sandpiper_note, 22, 102, line, SP_DEEP, 420);
        join_facts(line, sizeof(line), game.genre, ", ", game.maker);
        (void)ink_text(&sandpiper_note, 22, 124, line, SP_DEEP, 460);
        if (game.players[0])
            (void)fk_text_r(&sandpiper_note, FW - 22, 102,
                            ink_note(game.players, words, sizeof(words)), SP_DEEP, 200);
    } else if (row.value[0]) {
        (void)ink_text(&sandpiper_text, 18, 108, row.value, INK_HUE, FW - 36);
    } else {
        int x = 22;
        for (u32 i = 0U; i < n && x < FW - 140; i++)
            x = ink_text(&sandpiper_note, x, 108, behind[i], SP_DEEP, 200) + 22;
    }
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)fk_text_r(&sandpiper_note, FW - 18, 420, words, INK_TEXT, 140);
}

static void lk_draw(const struct fk *s) {
    if (s->home) sp_home(s);
    else sp_list(s);
}

static void lk_start(void) { sp_shore(); }
