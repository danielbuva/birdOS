/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Oriole: the menu as a card catalog drawer (apps/oriole/README.md). Tabbed
 * index cards stand one behind another; the chosen one stands up out of the
 * drawer with what is known typed on it, the next ones lying over its foot.
 * Nothing moves at rest. */

#define INK_PAPER 0xf3ead0U
#define INK_TEXT 0x2b1d10U
#define INK_SOFT 0x6b5a3aU
#define INK_BACK 0xfff8e4U
#define INK_HUE 0xc0453cU
#define LK_MS 110U
#define LK_RADIUS 4
/* The hints stand on the front of the drawer. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf6ead0U
#define FOOT_DISC 0xf6ead0U
#define FOOT_LETTER 0x3f2a19U
#define FOOT_TEXT 0xf6ead0U
#define LK_IDLE /* the cover is read when no press waits */
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"
#define CV_W 156
#define CV_H 198
#define CV_SLOTS 4U
#include "../flock/covers.h"

#define OR_WOOD 0x6b4a2fU
#define OR_DEEP 0x3f2a19U
#define OR_FRONT 0x80592fU
#define OR_BRASS 0xc9a86aU
#define OR_TAB 0xe9dcb8U
#define OR_EDGE 0xb59f72U
#define OR_BLUE 0x9fb4c9U

/* The drawer seen from above: its rim and the dark it holds. */
static void or_drawer(void) {
    for (int i = 0; i < FW * FH; i++) ink_to[i] = 0xff000000U | OR_WOOD;
    ink_box(30, 18, FW - 30, FH + 20, 9, OR_DEEP);
}

/* One card with its tab, on the left or the right: cards next to each other
 * never share a place, so no tab lies over another's name. */
static void or_card(int y, int tab, const char *label) {

    /* A tab is as wide as its name needs, and stays on its card. */
    int w = ink_width(&oriole_text, label) + 28;
    if (w < 186) w = 186;
    if (w > (FW - 126) / 2) w = (FW - 126) / 2;
    int x = tab ? FW - 60 - w : 60;
    ink_box(x, y - 27, x + w, y + 9, 9, OR_TAB);
    (void)fk_text_c(&oriole_text, x + w / 2, y - 12, label, 0x3a2a1aU, w - 14);
    ink_fill(54, y + 5, FW - 54, FH, INK_PAPER, 256U);
    ink_box(54, y, FW - 54, y + 12, 6, INK_PAPER);
    ink_fill(56, y, FW - 56, y + 3, OR_EDGE, 256U);
}

/* What is typed on the chosen card. */
static void or_face(const struct fk *s, int y) {
    char words[160], line[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    if (!fk_row(s->sel, &row)) return;
    int left = 90, right = FW - 90;
    u32 length = 0U;
    for (const char *t = "card "; *t; t++) words[length++] = *t;
    length = append_number(words, length, s->sel + 1U);
    for (const char *t = " of "; *t; t++) words[length++] = *t;
    length = append_number(words, length, s->count);
    words[length] = 0;
    int is_game = fk_game(&game);
    if (s->home && !is_game) {
        (void)fk_text_r(&oriole_text, right, y + 180, words, INK_SOFT, 220);
        (void)ink_status(right, y + 30, INK_SOFT);
        (void)ink_text(&oriole_title, left, y + 52, row.name, INK_TEXT, right - left - 140);
        ink_fill(left, y + 81, right, y + 83, INK_HUE, 256U);
        u32 found = fk_behind(s->sel, behind, 6U), used = 0U;
        for (u32 i = 0U; i < found; i++) {
            if (used && used + 3U < sizeof(line)) line[used++] = ',', line[used++] = ' ';
            for (u32 j = 0U; behind[i][j] && used + 1U < sizeof(line); j++) line[used++] = behind[i][j];
        }
        line[used] = 0;
        (void)ink_text(&oriole_note, left, y + 112, found ? line : row.value, INK_TEXT, right - left);
        for (int k = 0; k < 3; k++) ink_fill(left, y + 159 + k * 36, right, y + 160 + k * 36, OR_BLUE, 256U);
        return;
    }
    int shown = is_game || view == VIEW_GAMES;
    int fx = right - 174, edge = shown ? fx - 24 : right;
    /* The card's number stands at the top: the cards in front cover its foot. */
    (void)ink_status(edge, y + 14, INK_SOFT);
    /* A long name takes two lines, and the rest moves down. */
    int low = 0, room = edge - left - 2;
    u32 n = 0U;
    for (; row.name[n] && n + 1U < sizeof(line); n++) line[n] = row.name[n];
    line[n] = 0;
    u32 cut = cv_break(&oriole_name, line, room);
    if (cut) line[cut] = 0, low = 38;
    (void)ink_text(&oriole_name, left - 6, y + 48, line, INK_TEXT, room);
    if (cut) (void)ink_text(&oriole_name, left - 6, y + 48 + low, line + cut + 1U, INK_TEXT, room);
    ink_fill(left - 6, y + 73 + low, edge, y + 75 + low, INK_HUE, 256U);
    if (shown) {
        /* A print glued on: its white border is the cover's shape. */
        const struct cv_cover *art = cv_get(item_on_row(s->sel));
        if (art && art->w) {
            int ax = fx + 87 - art->w / 2, ay = y + 23;
            ink_box(ax - 9, ay - 9, ax + art->w + 9, ay + art->h + 9, 3, 0xffffffU);
            cv_put(art, ax, ay);
        } else {
            ink_box(fx, y + 14, right, y + 188, 3, 0xffffffU);
            if (art || !is_game || !pictures_installed)
                ink_icon(fx + 87, y + 101, row.icon, 90, OR_EDGE);
        }
    }
    int at = y + 103 + low;
    if (is_game && !game.known) {
        /* Home takes no pictures, so the card reads the details itself. */
        const struct game_facts *f = cv_about(item_on_row(s->sel));
        if (f) {
            copy_fact(game.year, f->year, sizeof(f->year) - 1U);
            copy_fact(game.maker, f->maker, sizeof(f->maker) - 1U);
            copy_fact(game.genre, f->genre, sizeof(f->genre) - 1U);
            copy_fact(game.players, f->players, sizeof(f->players) - 1U);
        }
    }
    if (is_game) {
        const char *players = game.players[0] ? ink_note(game.players, words + 40, sizeof(words) - 40) : "";
        const char *facts[5][2] = {{"System", game.system}, {"Year", game.year}, {"Kind", game.genre},
                                   {"Players", players}, {"Maker", game.maker}};
        for (u32 f = 0U; f < 5U; f++) {
            if (!facts[f][1][0]) continue;
            (void)ink_text(&oriole_text, left - 6, at, facts[f][0], INK_TEXT, 120);
            (void)ink_text(&oriole_text, left + 111, at, facts[f][1], INK_TEXT, edge - left - 111);
            at += low ? 25 : 30; /* clear of the cards lying over the foot */
        }
    } else if (row.value[0]) {
        (void)ink_text(&oriole_note, left - 6, at + 6, row.value, INK_TEXT, edge - left);
    } else {
        u32 found = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < found; i++, at += 33)
            (void)ink_text(&oriole_text, left - 6, at, behind[i], INK_TEXT, edge - left);
    }
    (void)ink_text(&oriole_text, left - 6, y + 14, words, INK_SOFT, 220);
}

static void lk_draw(const struct fk *s) {
    char words[96];
    struct fk_row row;
    or_drawer();
    if (!s->home)
        (void)ink_text(&oriole_text, 40, 13, ink_place(s->root, words, sizeof(words)), OR_TAB, FW - 80);
    if (!s->count) return;
    int n = (int)s->count;
    /* Back to front: the cards behind, the chosen one, the ones in front. */
    for (int k = -4; k <= 4; k++) {
        int i = (int)s->sel + k;
        if (s->home && n >= 5) i = ((i % n) + n) % n;
        else if (i < 0 || i >= n) continue;
        int d = k * 256 - s->off, y;
        /* Behind, every card stands 18 higher than the one before it; in front
         * they lie low, 33 apart. */
        if (d < 0) y = 84 + (d + 256) * 18 / 256;
        else y = 96 + (d < 256 ? d * 270 / 256 : 270 + (d - 256) * 33 / 256);
        if (d < 0 && d > -256) y = 96 + d * 12 / 256;
        if (y > FH - 6 || y < 30 || !fk_row((u32)i, &row)) continue;
        or_card(y, i & 1, row.name);
        if (d > -128 && d < 128) or_face(s, y);
    }
}

/* The front of the drawer and its brass handle. */
static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, OR_WOOD, 256U);
    ink_fill(30, 5, INK_SW - 30, INK_SH - INK_FOOT - 2, OR_FRONT, 256U);
    ink_box(96, 11, 216, 31, 6, OR_BRASS); /* left of the hints */
}

static void lk_start(void) {
    or_drawer();
    or_card(96, 0, "");
}
