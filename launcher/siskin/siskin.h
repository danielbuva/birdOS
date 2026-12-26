/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Siskin: the menu as a shelf of tapes (apps/siskin/README.md). Every row is a
 * spine and the chosen tape slides out of the stack. Beside a list stand the
 * chosen tape, its label telling what is known, and the deck it goes into.
 * Nothing moves at rest. */

#define INK_PAPER 0xefe6d2U
#define INK_TEXT 0x1b1714U
#define INK_SOFT 0x6b5d4aU
#define INK_BACK 0xfff8e8U
#define INK_HUE 0xc0532fU
#define LK_MS 120U
#define LK_RADIUS 0
#define LK_IDLE
/* The hints stand on the shelf itself. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf3e8d2U
#define FOOT_DISC 0xefe6d2U
#define FOOT_LETTER 0x261d18U
#define FOOT_TEXT 0xf3e8d2U
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"
#define SI_WOOD 0x3a2d25U
#define SI_DARK 0x261d18U
#define SI_CASE 0x1b1714U
#define SI_CREAM 0xefe6d2U
#define SI_PALE 0xc9b79cU
#define SI_AMBER 0xf2b35aU
#define SI_PITCH 42

/* The game's own cover stands on its tape's label, read between presses. */
#define COVER_PIX 160U
#define COVER_SLOTS 6U
#include "../bird-covers.h"
static int lk_idle_wanted(void) { return cover_due(); }
static void lk_idle(void) { cover_read(); }

static const u32 si_hues[] = {0xd9534fU, 0xe8963aU, 0xe6c53fU, 0x7fae4fU, 0x3f9e93U, 0x4f7fc0U,
                              0x8a68b5U, 0xc05f8cU, 0x8c8c8cU};
/* A game's two colours: its tape's stripe and its label. */
static const u32 si_tapes[][2] = {{0x3f7d52U, 0xd9e8a0U}, {0x1f6fa8U, 0xffd36bU}, {0x6a4c93U, 0xf4d8ffU},
                                  {0xa83b2cU, 0xffcf9eU}, {0x1d2b53U, 0x8fd3ffU}, {0xd9822bU, 0xfff1c9U},
                                  {0xc2457aU, 0xffd6e8U}, {0x4a4a4aU, 0xff8a3dU}};

/* One tape's spine: the dark case, its paper label, a block of its colour, its
 * name, and at the right what the label says besides. */
static void si_spine(int x, int y, int w, u32 hue, const char *name, const char *side, int star) {
    ink_box(x, y, x + w, y + 37, 4, SI_CASE);
    ink_fill(x + 9, y + 5, x + w - 9, y + 33, SI_CREAM, 256U);
    ink_fill(x + 9, y + 5, x + 36, y + 33, hue, 256U);
    ink_fill(x + 9, y + 5, x + 36, y + 7, 0xffffffU, 60U);
    ink_fill(x + 4, y + 1, x + w - 4, y + 2, 0xffffffU, 40U);
    int end = x + w - 18;
    if (star) ink_icon(end - 8, y + 19, XI_STAR, 17, INK_HUE), end -= 24;
    int after = ink_width(&siskin_text, name) + x + 66;
    if (side[0] && after < end - 40)
        end = fk_text_r(&siskin_note, end, y + 19, side, INK_SOFT, end - after) - 8;
    (void)ink_text(&siskin_text, x + 51, y + 19, name, INK_TEXT, end - x - 51);
}

static void si_shelf(void) {
    for (int i = 0; i < FW * FH; i++) ink_to[i] = 0xff000000U | SI_WOOD;
}

static void si_home(const struct fk *s) {
    char words[128], name[96], behind[8][48];
    struct fk_row row;
    si_shelf();
    ink_fill(0, 0, FW, 51, SI_DARK, 256U);
    (void)ink_text(&siskin_title, 24, 26, "THE SHELF", SI_AMBER, 300);
    (void)ink_status(FW - 24, 26, SI_PALE);
    if (!s->count) return;
    int n = (int)s->count;
    ink_top = 54;
    for (int k = -5; k <= 5; k++) {
        int i = (int)s->sel + k;
        if (n >= 5) i = ((i % n) + n) % n;
        else if (i < 0 || i >= n) continue;
        int moved = k * 256 - s->off;
        int y = 228 + moved * SI_PITCH / 256;
        if (y < 54 || y > FH - 4 || !fk_row((u32)i, &row)) continue;
        int near = 256 - (moved < 0 ? -moved : moved);
        if (near < 0) near = 0;
        u32 at = 0U;
        for (; row.name[at] && at + 1U < sizeof(name); at++)
            name[at] = row.name[at] >= 'a' && row.name[at] <= 'z' ? (char)(row.name[at] - 32) : row.name[at];
        name[at] = 0;
        /* The chosen spine says what is inside. */
        words[0] = 0;
        if (near > 128) {
            u32 found = fk_behind((u32)i, behind, 5U), length = 0U;
            for (u32 b = 0U; b < found; b++) {
                if (length && length + 3U < sizeof(words)) words[length++] = ',', words[length++] = ' ';
                for (u32 j = 0U; behind[b][j] && length + 1U < sizeof(words); j++)
                    words[length++] = behind[b][j];
            }
            words[length] = 0;
        }
        si_spine(78 - (720 - FW) / 2 + 66 * near / 256, y, 480, fk_hue((u32)i, si_hues, 9U), name,
                 near > 128 ? (words[0] ? words : row.value) : row.value, row.star);
    }
    int point[3][2] = {{104 - (720 - FW) / 2, 236}, {124 - (720 - FW) / 2, 247}, {104 - (720 - FW) / 2, 258}};
    fk_poly(point, 3, SI_AMBER, 256U);
    ink_top = 0;
}

/* A reel behind the tape's window. */
static void si_reel(int x, int y, int turn) {
    ink_disc((float)x, (float)y, 27.0f, SI_CREAM);
    ink_disc((float)x, (float)y, 12.0f, SI_CASE);
    for (int k = 0; k < 6; k++) {
        int a = turn + k * 65536 / 6;
        fk_line(x + fk_cos(a) * 12 / 32768, y + fk_sin(a) * 12 / 32768,
                x + fk_cos(a) * 24 / 32768, y + fk_sin(a) * 24 / 32768, 4, SI_CASE);
    }
}

static void si_play(int x, int y, int back) {
    int p[3][2] = {{x + (back ? 18 : 0), y - 11}, {x + (back ? 0 : 18), y}, {x + (back ? 18 : 0), y + 11}};
    fk_poly(p, 3, SI_PALE, 256U);
}

/* The colours of a row's tape. On a Home of games or consoles
 * (docs/MENU.md, Home style) each console has its own. */
static const u32 *si_colours(const struct fk *s, u32 row) {
    if (s->home) {
        u32 item = item_on_row(row);
        if (item < ITEM_MEDIA && item < catalog.entry_count)
            return si_tapes[catalog_entry_system(item) % 8U];
        if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY)
            return si_tapes[(item & ITEM_INDEX) % 8U];
    }
    return si_tapes[row % 8U];
}

/* A list, and a Home of games or consoles: the stack, the chosen tape, the deck. */
static void si_list(const struct fk *s) {
    char words[96], line[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    si_shelf();
    int x = FW - 426, x1 = FW - 18;
    if (s->home)
        (void)ink_text(&siskin_title, 18, 24, "THE SHELF", SI_AMBER, x - 30);
    else
        (void)ink_text(&siskin_note, 18, 22, ink_place(s->root, words, sizeof(words)), SI_AMBER,
                       x - 30);
    (void)ink_status(FW - 18, 22, SI_PALE);
    if (!s->count) return;
    if (!fk_row(s->sel, &row)) return;
    /* The chosen tape: its label above, its reels in the window below. */
    const u32 *colours = si_colours(s, s->sel);
    u32 label = colours[1];
    ink_box(x, 42, x1, 292, 12, SI_CASE);
    ink_box(x + 15, 54, x1 - 15, 276, 6, label);
    int mid = (x + x1) / 2, room = x1 - x - 54;
    (void)fk_text_c(&siskin_title, mid, 79, row.name, INK_TEXT, room);
    words[0] = line[0] = 0;
    int is_game = fk_game(&game);
    if (is_game) {
        (void)join_facts(line, sizeof(line), game.system, "", "");
    } else if (row.value[0]) {
        u32 at = 0U;
        for (; row.value[at] && at + 1U < sizeof(line); at++) line[at] = row.value[at];
        line[at] = 0;
    }
    /* With its box at the left, the rest stands beside it: in a list the
     * whole picture, on Home a square of it, read between presses. */
    int cx = mid, half = 114, left = x + 24, art = 0;
    if (is_game && !s->home) art = fk_art(left, 98, COVER_PIX, 168);
    else if (is_game) {
        const u32 *cover = cover_of(item_on_row(s->sel));
        if (cover) cover_put(ink_to, ink_w, 0, ink_top, ink_w, ink_end, left, 100, 8, cover), art = 1;
    }
    if (art) {
        cx = (left + (int)COVER_PIX + x1 - 24) / 2, half = 87;
        room = x1 - 24 - left - (int)COVER_PIX - 12;
    }
    (void)fk_text_c(&siskin_note, cx, 108, line, INK_TEXT, room);
    int wx = cx - half;
    ink_box(wx, 132, wx + 2 * half, 198, 33, SI_CASE);
    int turn = ((int)s->sel * 256 - s->off) * 40;
    if (!art) ink_fill(cx - 42, 147, cx + 42, 183, 0x4a3b31U, 256U);
    si_reel(wx + 36, 165, turn);
    si_reel(wx + 2 * half - 36, 165, turn * 13 / 10);
    if (is_game) {
        const char *players = game.players[0] ? ink_note(game.players, words, sizeof(words)) : "";
        if (art) { /* narrower: one fact a line */
            (void)fk_text_c(&siskin_note, cx, 218, game.genre, INK_TEXT, room);
            (void)fk_text_c(&siskin_note, cx, 240, players, INK_TEXT, room);
            (void)fk_text_c(&siskin_note, cx, 262,
                            join_facts(line, sizeof(line), game.maker, " ", game.year), INK_TEXT, room);
        } else {
            (void)fk_text_c(&siskin_note, mid, 228,
                            join_facts(line, sizeof(line), game.genre, " \xc2\xb7 ", players),
                            INK_TEXT, room);
            (void)fk_text_c(&siskin_note, mid, 256,
                            join_facts(line, sizeof(line), game.maker, " \xc2\xb7 ", game.year),
                            INK_TEXT, room);
        }
    } else {
        u32 found = fk_behind(s->sel, behind, 2U);
        for (u32 i = 0U; i < found; i++)
            (void)fk_text_c(&siskin_note, mid, 228 + (int)i * 28, behind[i], INK_TEXT, room);
    }
    /* The deck: its slot with the tape's edge in it, a knob and the keys. */
    ink_box(x, 308, x1, 434, 9, SI_DARK);
    ink_fill(x + 30, 328, x1 - 30, 352, 0x0d0a08U, 256U);
    ink_fill(mid - 138, 320, mid + 138, 329, colours[0], 256U);
    ink_disc((float)(x + 72), 395.0f, 21.0f, SI_PALE);
    int bx = mid - 24;
    si_play(bx, 395, 0);
    ink_fill(bx + 40, 388, bx + 54, 402, SI_PALE, 256U);
    si_play(bx + 76, 395, 1);
    si_play(bx + 95, 395, 1);
    si_play(bx + 134, 395, 0);
    si_play(bx + 153, 395, 0);
    ink_top = 42;
    int n = (int)s->count;
    for (int k = -5; k <= 6; k++) {
        int i = (int)s->sel + k;
        /* Home goes round. */
        if (s->home && n >= 5) i = (i % n + n) % n;
        else if (i < 0 || i >= n) continue;
        int moved = k * 256 - s->off;
        int y = 210 + moved * SI_PITCH / 256;
        if (y < 44 || y > FH || !fk_row((u32)i, &row)) continue; /* under the name */
        int near = 256 - (moved < 0 ? -moved : moved);
        if (near < 0) near = 0;
        si_spine(-30 + 48 * near / 256, y, 300, si_colours(s, (u32)i)[0], row.name, row.value,
                 row.star);
    }
    ink_top = 0;
}

static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, SI_WOOD, 256U);
}

static void lk_draw(const struct fk *s) {
    if (s->home && !home_made) si_home(s);
    else si_list(s);
}

static void lk_start(void) {
    si_shelf();
    ink_fill(0, 0, FW, 51, SI_DARK, 256U);
    for (int k = -3; k <= 3; k++) ink_box(78, 228 + k * SI_PITCH, 558, 265 + k * SI_PITCH, 4, SI_CASE);
}
