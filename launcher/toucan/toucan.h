/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Toucan: the menu as loud blocks with hard shadows (apps/toucan/README.md).
 * Home is a grid the D-pad walks; the chosen block lifts off its shadow. A list
 * is a column of blocks beside a card with the picture. Nothing moves at rest. */

#define INK_PAPER 0xf4efe2U
#define INK_TEXT 0x111111U
#define INK_SOFT 0x4a453cU
#define INK_BACK 0xffffffU
#define INK_HUE 0xff5d3aU
#define LK_MS 110U
#define LK_RADIUS 0
#include "../flock/kit.h"
#include "assets.generated.h"

#define TO_YELLOW 0xffd23fU
#define TO_ROWS 6

static const u32 to_hues[] = {0xff5d3aU, 0xffd23fU, 0x3bceacU, 0x5b7cfaU, 0xff8fc7U, 0xb6e04aU,
                              0xffa62bU, 0xb79cffU, 0x6fd3ffU};

static u32 to_columns_for(u32 count) {
    return count <= 4U ? 2U : count <= 9U ? 3U : count <= 16U ? 4U : 5U;
}

static u32 lk_columns(void) {
    return view == VIEW_MENU && !menu_page ? to_columns_for(current_count()) : 0U;
}

/* A block with its black shadow; `lift` pixels of it show. */
static void to_block(int x, int y, int w, int h, u32 face, int lift) {
    ink_fill(x + 6, y + 6, x + w + 6, y + h + 6, INK_TEXT, 256U);
    x += 6 - lift, y += 6 - lift;
    ink_fill(x, y, x + w, y + h, INK_TEXT, 256U);
    ink_fill(x + 3, y + 3, x + w - 3, y + h - 3, face, 256U);
}

static void to_head(const struct fk *s) {
    char words[96];
    u32 root = s->root;
    int right = ink_status(FW - 14, 30, INK_TEXT);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    (void)ink_text(&toucan_title, 14, 30, title, INK_TEXT, right - 40);
}

static void to_home(const struct fk *s) {
    struct fk_row row;
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    if (!s->count) return;
    int n = (int)s->count, cols = (int)to_columns_for(s->count);
    int rows = (n + cols - 1) / cols, gap = 14;
    int w = (FW - 24 - (cols - 1) * gap - 6) / cols;
    int h = (FH - 66 - (rows - 1) * gap - 16) / rows;
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int on = i == (int)s->sel;
        int x = 12 + (i % cols) * (w + gap), y = 62 + (i / cols) * (h + gap);
        /* At rest a block shows 6 of lift; the chosen one rises to 14. */
        int lift = on ? 6 + 8 * s->t / 256 : 6;
        to_block(x, y, w, h, fk_hue((u32)i, to_hues, 9U), lift);
        x += 6 - lift, y += 6 - lift;
        if (h >= 92) ink_icon(x + 34, y + 34, row.icon, 40, INK_TEXT);
        const struct ink_font *font = h >= 92 && w >= 200 ? &toucan_title : &toucan_text;
        (void)ink_text(font, x + 14, y + h - (h >= 92 ? 26 : h / 2), row.name, INK_TEXT, w - 24);
        char number[8];
        fk_number(number, (u32)i + 1U, 1);
        (void)fk_text_r(&toucan_note, x + w - 12, y + 20, number, INK_TEXT, 60);
        if (on) ink_fill(x + w - 34, y + h - 24, x + w - 14, y + h - 8, INK_TEXT, 256U);
    }
}

static void to_list(const struct fk *s) {
    char behind[9][48], words[96];
    struct fk_row row;
    struct fk_game game;
    ink_fill(0, 0, FW, FH, TO_YELLOW, 256U);
    if (!s->count) return;
    int first = (int)s->sel - TO_ROWS / 2;
    if (first > (int)s->count - TO_ROWS) first = (int)s->count - TO_ROWS;
    if (first < 0) first = 0;
    int wide = 372;
    for (int k = 0; k < TO_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 60 + k * 61, on = first + k == (int)s->sel;
        int lift = on ? 6 + 6 * s->t / 256 : 4;
        to_block(12, y, wide, 48, on ? INK_BACK : INK_PAPER, lift);
        int x = 18 - lift, end = x + wide - 14, middle = y + 30 - lift;
        if (row.star) ink_icon(end - 9, middle, XI_STAR, 18, INK_TEXT), end -= 26;
        if (row.value[0]) end = fk_text_r(&toucan_note, end, middle, row.value, INK_TEXT, wide / 2) - 10;
        else if (row.leads) end = fk_text_r(&toucan_text, end, middle, ">", INK_TEXT, 20) - 8;
        (void)ink_text(&toucan_text, x + 16, middle, row.name, row.muted ? INK_SOFT : INK_TEXT,
                       end - x - 16);
    }
    if (!fk_row(s->sel, &row)) return;
    int x = 406, w = FW - x - 18;
    to_block(x, 60, w, 352, INK_BACK, 6);
    ink_fill(x + 3, 63, x + w - 3, 250, fk_hue(s->sel, to_hues, 9U), 256U);
    ink_fill(x + 3, 250, x + w - 3, 253, INK_TEXT, 256U);
    if (!fk_art(x + 14, 72, w - 28, 168)) ink_icon(x + w / 2, 156, row.icon, 110, INK_TEXT);
    int y = 278, room = w - 28;
    (void)ink_text(&toucan_text, x + 14, y, row.name, INK_TEXT, room);
    if (fk_game(&game)) {
        char line[64];
        (void)ink_text(&toucan_note, x + 14, y += 32,
                       join_facts(line, sizeof(line), game.year, "  ", game.genre), INK_TEXT, room);
        (void)ink_text(&toucan_note, x + 14, y += 24, game.system, INK_SOFT, room);
        if (game.maker[0]) (void)ink_text(&toucan_note, x + 14, y += 24, game.maker, INK_SOFT, room);
        if (game.players[0])
            (void)ink_text(&toucan_note, x + 14, y += 24, ink_note(game.players, words, sizeof(words)),
                           INK_SOFT, room);
    } else if (row.value[0]) {
        (void)ink_text(&toucan_title, x + 14, y + 52, row.value, INK_TEXT, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < n; i++)
            (void)ink_text(&toucan_note, x + 14, y += 24, behind[i], INK_SOFT, room);
    }
    if (s->count > 1U) {
        u32 length = append_number(words, 0U, s->sel + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, s->count);
        words[length] = 0;
        (void)fk_text_r(&toucan_note, x + w - 10, 394, words, INK_TEXT, 120);
    }
}

static void lk_draw(const struct fk *s) {
    if (s->home) to_home(s);
    else to_list(s);
    to_head(s);
}

static void lk_start(void) {
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    for (int i = 0; i < 9; i++)
        to_block(12 + (i % 3) * 232, 62 + (i / 3) * 124, 216, 110, to_hues[i], 6);
}
