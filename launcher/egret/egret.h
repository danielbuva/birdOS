/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Egret: the menu as a Swiss poster on e-ink (apps/egret/README.md). On Home
 * one huge number and one word; in a list the chosen name large, what is known
 * about it under that, and six rows. Black on paper and one red. Nothing
 * moves: every press is one cut, so it is as quick as a look can be. */

#define INK_PAPER 0xe9e7e0U
#define INK_TEXT 0x111111U
#define INK_SOFT 0x5c5a55U
#define INK_BACK 0xfbfaf6U
#define INK_HUE 0xd8432cU
#define LK_MS 140U
#define LK_RADIUS 0
#define LK_IDLE
#include "../flock/kit.h"
#define COVER_PIX 108U /* where the red square stands */
#define COVER_SLOTS 4U
#include "../bird-covers.h"

static int lk_idle_wanted(void) { return cover_due(); }
static void lk_idle(void) { cover_read(); }
#include "assets.generated.h"

#define EG_M 24             /* the margin */
#define EG_ROWS 6

static void eg_rule(int y, int h) { ink_fill(EG_M, y, FW - EG_M, y + h, INK_TEXT, 256U); }

static void eg_head(const struct fk *s) {
    char words[96];
    u32 root = s->root;
    int right = ink_status(FW - EG_M, 30, INK_TEXT);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    (void)ink_text(&egret_text, EG_M, 30, title, INK_TEXT, right - EG_M - 24);
    eg_rule(52, 4);
}

/* The chosen tile's name. A game's can be long: two lines then, broken at the
 * space nearest its middle, before anything is cut. */
static void eg_name(const char *name, int x, int limit, int covered) {
    const struct ink_font *font = ink_width(&egret_head, name) <= limit ? &egret_head : &egret_title;
    int n = 0, cut = -1, long_ = (int)string_length(name);
    char first[64];
    for (; name[n] && n < 63; n++)
        if (name[n] == ' ' && (cut < 0 || (n - long_ / 2) * (n - long_ / 2) <
                                              (cut - long_ / 2) * (cut - long_ / 2)))
            cut = n;
    if (cut < 0 || ink_width(font, name) <= limit) {
        (void)ink_text(font, x, 206, name, INK_TEXT, limit);
        return;
    }
    for (int i = 0; i < cut; i++) first[i] = name[i];
    first[cut] = 0;
    /* Lower when a cover stands above; a game has nothing listed under it. */
    int top = covered ? 206 : 190;
    (void)ink_text(&egret_title, x, top, first, INK_TEXT, limit);
    (void)ink_text(&egret_title, x, top + 44, name + cut + 1, INK_TEXT, limit);
}

static void eg_home(const struct fk *s) {
    struct fk_row row;
    char number[8], behind[8][48];
    int split = FW * 54 / 100;
    if (!fk_row(s->sel, &row)) return;
    fk_number(number, s->sel + 1U, 1);
    int width = ink_width(&egret_giant, number);
    (void)ink_text(&egret_giant, (split - width) / 2, 238, number, INK_TEXT, split);
    ink_fill(split, 72, split + 2, 372, INK_TEXT, 256U);
    /* A game's cover stands where the red square is. */
    const u32 *cover = cover_of(item_on_row(s->sel));
    if (cover)
        cover_put(ink_to, ink_w, 0, ink_top, ink_w, ink_end, split + 26, 74, 0, cover);
    else
        ink_fill(split + 26, 90, split + 90, 154, INK_HUE, 256U);
    int limit = FW - split - 26 - EG_M;
    eg_name(row.name, split + 24, limit, cover != 0);
    if (row.value[0])
        (void)ink_text(&egret_text, split + 26, 252, row.value, INK_TEXT, limit);
    u32 n = fk_behind(s->sel, behind, 8U);
    for (u32 i = 0U; i < n && i < 4U; i++)
        (void)ink_text(&egret_note, split + 26, 254 + (int)i * 28, behind[i], INK_SOFT, limit);
    /* The index: every tile's number, a block under the chosen one. */
    eg_rule(378, 2);
    u32 count = s->count ? s->count : 1U;
    int step = (FW - 2 * EG_M) / (int)(count < 9U ? 9U : count);
    for (u32 i = 0U; i < count; i++) {
        int x = EG_M + (int)i * step;
        (void)ink_text(&egret_note, x, 400, fk_number(number, i + 1U, count < 14U), INK_TEXT, step);
        if (i == s->sel) ink_fill(x, 416, x + (step > 34 ? 28 : step - 6), 430, INK_TEXT, 256U);
    }
}

/* One fact and its label at x, if there is room left. Returns where the next goes. */
static int eg_fact(int x, int end, const char *label, const char *value) {
    char words[32];
    if (!value[0]) return x;
    const char *head = ink_note(label, words, sizeof(words));
    int wide = ink_width(&egret_note, value), named = ink_width(&egret_note, head);
    if (named > wide) wide = named;
    if (x + wide > end) {
        wide = end - x;
        if (wide < 60) return end;
    }
    (void)ink_text(&egret_note, x, 138, head, INK_SOFT, wide + 4);
    (void)ink_text(&egret_note, x, 162, value, INK_TEXT, wide + 4);
    return x + wide + 26;
}

static void eg_list(const struct fk *s) {
    struct fk_row row;
    struct fk_game game;
    char number[8], behind[8][48];
    u32 count = s->count;
    int picture = 0, side = FW >= 700 ? 210 : 180;
    if (!fk_row(s->sel, &row)) return;
    int is_game = fk_game(&game);
    if (is_game) picture = fk_art(FW - EG_M - side, 66, side, 122);
    int wide = FW - 2 * EG_M - (picture ? side + 16 : 0);
    const struct ink_font *font = ink_width(&egret_title, row.name) <= wide ? &egret_title
                                  : &egret_text;
    (void)ink_text(font, EG_M, 92, row.name, INK_TEXT, wide);
    if (is_game) {
        int x = eg_fact(EG_M, EG_M + wide, "SYSTEM", game.system);
        x = eg_fact(x, EG_M + wide, "YEAR", game.year);
        for (u32 i = 0U; game.players[i]; i++)
            if (game.players[i] == ' ') game.players[i] = 0; /* the label says the word */
        x = eg_fact(x, EG_M + wide, "PLAYERS", game.players);
        (void)eg_fact(x, EG_M + wide, "GENRE", game.genre);
        if (game.maker[0])
            (void)ink_text(&egret_note, EG_M, 188, game.maker, INK_SOFT, wide);
    } else {
        u32 n = fk_behind(s->sel, behind, 8U);
        int x = EG_M;
        for (u32 i = 0U; i < n && i < 5U; i++) {
            int width = ink_width(&egret_note, behind[i]);
            if (x + width > FW - EG_M) break;
            x = ink_text(&egret_note, x, 150, behind[i], INK_SOFT, width + 4) + 26;
        }
        if (row.value[0]) (void)ink_text(&egret_text, EG_M, 150, row.value, INK_TEXT, wide);
    }
    eg_rule(202, 2);
    u32 first = s->sel > 2U ? s->sel - 2U : 0U;
    if (count > EG_ROWS && first > count - EG_ROWS) first = count - EG_ROWS;
    if (count <= EG_ROWS) first = 0U;
    for (u32 i = 0U; i < EG_ROWS && first + i < count; i++) {
        struct fk_row line;
        int y = 226 + (int)i * 37, lit = first + i == s->sel;
        if (!fk_row(first + i, &line)) continue;
        u32 ink = lit ? INK_PAPER : line.muted ? INK_SOFT : INK_TEXT;
        if (lit) look_chosen(y - 18, y + 17);
        if (lit) ink_fill(EG_M, y - 18, FW - EG_M, y + 17, INK_TEXT, 256U);
        (void)ink_text(&egret_note, EG_M + 10, y, fk_number(number, first + i + 1U, 1), ink, 52);
        int right = FW - EG_M - 10;
        if (line.value[0]) right = fk_text_r(&egret_note, right, y, line.value, ink, 220) - 12;
        else if (line.leads) right = fk_text_r(&egret_text, right, y, ">", ink, 20) - 12;
        if (line.star) {
            ink_icon(right - 10, y, XI_STAR, 20, lit ? INK_PAPER : INK_HUE);
            right -= 28;
        }
        (void)ink_text(&egret_text, EG_M + 70, y, line.name, ink, right - EG_M - 70);
    }
    if (count > EG_ROWS) {
        /* Where this is in the whole list: a red mark on the right margin. */
        int high = 222, mark = high * EG_ROWS / (int)count, top = 208 + (high - (mark < 8 ? 8 : mark)) *
                 (int)first / (int)(count - EG_ROWS);
        ink_fill(FW - 12, top, FW - 6, top + (mark < 8 ? 8 : mark), INK_HUE, 256U);
    }
}

#define EG_GRAIN 3          /* pixels */
#define EG_PAPER_GREY 0xcbc8bcU

/* A page opening comes in as soft grain: cell by cell, in a scattered order, the
 * old picture turns paper grey and then into the new one, as a reader's full
 * refresh, only gentle. Moving within a page changes just what changed, at once.
 * Only cells that differ are touched, so nothing flashes; and pages opened close
 * together cut straight. */
static void eg_grain(const struct fk *s) {
    static u64 last;
    static int held;
    u64 key = fk_at.entered;
    fk_at.started = 0U; /* a move has no frames after its first */
    if (key && key != last) {
        held = key - last < 600U;
        last = key;
    }
    int p = s->enter;
    if (!key || held || p >= 256 || !fk_at.shown) return;
    const u32 *old = fk_back[fk_at.flip];
    u32 edge = (u32)p * (256U + 96U) / 256U;
    for (int y = 0; y + EG_GRAIN <= FH; y += EG_GRAIN)
        for (int x = 0; x < FW; x += EG_GRAIN) {
            u32 differs = 0U, at = (u32)(y * FW + x);
            for (int row = 0; row < EG_GRAIN; row++)
                for (int column = 0; column < EG_GRAIN; column++)
                    differs |= old[at + (u32)(row * FW + column)] ^ ink_to[at + (u32)(row * FW + column)];
            if (!differs) continue;
            u32 order = (u32)x * 73856093U ^ (u32)y * 19349663U;
            order = (order ^ order >> 13) * 0x5bd1e995U >> 24;
            if (order + 96U < edge) continue; /* arrived */
            for (int row = 0; row < EG_GRAIN; row++)
                for (int column = 0; column < EG_GRAIN; column++) {
                    u32 pixel = at + (u32)(row * FW + column);
                    /* The old ink pales toward the grey while it waits. */
                    ink_to[pixel] = order < edge ? EG_PAPER_GREY
                                                 : ink_mix(old[pixel], EG_PAPER_GREY, 96U + (u32)p / 2U);
                }
        }
}

static void lk_draw(const struct fk *s) {
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    eg_head(s);
    if (s->home) eg_home(s);
    else eg_list(s);
    eg_grain(s);
}

static void lk_start(void) {
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    eg_rule(52, 4);
    ink_fill(FW * 54 / 100, 72, FW * 54 / 100 + 2, 372, INK_TEXT, 256U);
    ink_fill(FW * 54 / 100 + 26, 90, FW * 54 / 100 + 90, 154, INK_HUE, 256U);
    eg_rule(378, 2);
}
