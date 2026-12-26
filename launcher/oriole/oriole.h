/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Oriole: the menu as a card catalog drawer (apps/oriole/README.md). Tabbed
 * index cards stand one behind another; the chosen one stands up out of the
 * drawer with what is known typed on it. Nothing moves at rest. */

#define INK_PAPER 0xf3ead0U
#define INK_TEXT 0x2b1d10U
#define INK_SOFT 0x6b5a3aU
#define INK_BACK 0xfff8e4U
#define INK_HUE 0xc0453cU
#define LK_MS 110U
#define LK_RADIUS 4
#include "../flock/kit.h"
#include "assets.generated.h"

#define OR_WOOD 0x6b4a2fU
#define OR_DEEP 0x3f2a19U
#define OR_TAB 0xe9dcb8U
#define OR_EDGE 0xb59f72U
#define OR_BLUE 0x9fb4c9U
#define OR_TOP 128          /* the chosen card's top */
#define OR_NEXT 344         /* the first card in front of it */

static void or_drawer(void) {
    ink_fill(0, 0, FW, FH, OR_WOOD, 256U);
    ink_box(28, 16, FW - 28, FH, 8, OR_DEEP);
}

/* A card with its tab; the tabs step across in threes, as in a real drawer. */
static void or_card(int y, int tall, int at, const char *name) {
    int tab = 66 + (((at % 3) + 3) % 3) * 196;
    ink_box(tab, y - 28, tab + 184, y + 6, 7, OR_TAB);
    (void)fk_text_c(&oriole_note, tab + 92, y - 13, name, INK_TEXT, 164);
    ink_fill(54, y, FW - 54, y + tall, INK_PAPER, 256U);
    ink_fill(54, y, FW - 54, y + 2, OR_EDGE, 256U);
    ink_fill(54, y + tall - 1, FW - 54, y + tall, OR_EDGE, 256U);
}

static void or_face(const struct fk *s, int y) {
    char words[128], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    char players[48];
    if (!fk_row(s->sel, &row)) return;
    int left = 82, right = FW - 82, is_game = fk_game(&game);
    int shown = 0;
    if (is_game) {
        ink_fill(right - 164, y + 14, right + 6, y + 186, INK_BACK, 256U);
        shown = fk_art(right - 156, y + 20, 154, 160);
        if (!shown) ink_icon(right - 79, y + 100, row.icon, 90, OR_EDGE);
    }
    int room = (is_game ? right - 186 : right) - left;
    (void)ink_text(&oriole_title, left, y + 32, row.name, INK_TEXT, room);
    ink_fill(left, y + 54, left + room, y + 56, INK_HUE, 256U);
    for (int k = 0; k < 5; k++)
        ink_fill(left, y + 90 + k * 28, left + room, y + 91 + k * 28, OR_BLUE, 256U);
    if (is_game) {
        const char *about[5][2] = {{"System", game.system},   {"Year", game.year},
                                   {"Kind", game.genre},     {"Maker", game.maker},
                                   {"Players", ink_note(game.players, players, sizeof(players))}};
        int line = y + 76;
        for (u32 i = 0U; i < 5U; i++)
            if (about[i][1][0]) {
                (void)ink_text(&oriole_note, left, line, about[i][0], INK_SOFT, 90);
                (void)ink_text(&oriole_text, left + 100, line, about[i][1], INK_TEXT, room - 100);
                line += 28;
            }
    } else if (row.value[0]) {
        (void)ink_text(&oriole_title, left, y + 100, row.value, INK_HUE, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 8U);
        for (u32 i = 0U; i < n; i++)
            (void)ink_text(&oriole_text, left + (int)(i / 4U) * 280, y + 76 + (int)(i % 4U) * 28,
                           behind[i], INK_TEXT, 260);
    }
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)fk_text_r(&oriole_note, right, OR_NEXT - 12 + y - OR_TOP, words, INK_SOFT, 140);
    if (row.star) ink_icon(right - (is_game ? 196 : 16), y + 32, XI_STAR, 24, INK_HUE);
}

static void lk_draw(const struct fk *s) {
    char words[96];
    int n = (int)s->count;
    or_drawer();
    u32 root = s->root;
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    int right = ink_status(FW - 44, 40, OR_TAB);
    (void)ink_text(&oriole_title, 46, 40, title, OR_TAB, right - 70);
    if (!n) return;
    /* The card that arrives rises from the pile behind or in front. */
    int rise = s->off * 40 / 256;
    /* Behind: the cards already leafed past, only their tops showing. */
    for (int k = 3; k >= 1; k--) {
        struct fk_row row;
        int i = (int)s->sel - k;
        if (s->home && n >= 7) i = (i + n) % n;
        if (i < 0 || !fk_row((u32)i, &row)) continue;
        or_card(OR_TOP - k * 14 + 4, 60, (int)s->sel - k, row.name);
    }
    struct fk_row row;
    if (!fk_row(s->sel, &row)) return;
    int top = OR_TOP + (rise < 0 ? -rise : rise / 2);
    or_card(top, OR_NEXT - OR_TOP, (int)s->sel, row.name);
    or_face(s, top);
    /* In front: the cards still to come. */
    for (int k = 1; k <= 2; k++) {
        int i = (int)s->sel + k;
        if (s->home && n >= 7) i = i % n;
        if (i >= n || !fk_row((u32)i, &row)) continue;
        or_card(OR_NEXT + (k - 1) * 28 + 24, FH - OR_NEXT, (int)s->sel + k, row.name);
    }
    ink_fill(28, FH - 28, FW - 28, FH, 0x80592fU, 256U);
    ink_box(FW / 2 - 60, FH - 22, FW / 2 + 60, FH - 6, 5, 0xc9a86aU);
}

static void lk_start(void) {
    or_drawer();
    or_card(OR_TOP, OR_NEXT - OR_TOP, 0, "");
}
