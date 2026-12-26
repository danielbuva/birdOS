/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Siskin: the menu as a shelf of tapes (apps/siskin/README.md). Every row is a
 * spine; the chosen tape slides out of the stack, and its inlay card beside it
 * holds what is inside, or what is known of the game. The reels turn with each
 * press. Nothing moves at rest. */

#define INK_PAPER 0xefe6d2U
#define INK_TEXT 0x1b1714U
#define INK_SOFT 0x6b5d4aU
#define INK_BACK 0xfff8e8U
#define INK_HUE 0xc0532fU
#define LK_MS 120U
#define LK_RADIUS 0
/* The hints stand on the front lip of the shelf. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf3e8d2U
#define FOOT_DISC 0xefe6d2U
#define FOOT_LETTER 0x261d18U
#define FOOT_TEXT 0xf3e8d2U
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"
#include "parts.generated.h" /* the cassette's shell */

#define SI_WOOD 0x3a2d25U
#define SI_DARK 0x261d18U
#define SI_AMBER 0xf2b35aU
#define SI_PITCH 42

#define SI_TOP 60

static const u32 si_hues[] = {0xd9534fU, 0xe8963aU, 0xe6c53fU, 0x7fae4fU, 0x3f9e93U, 0x4f7fc0U,
                              0x8a68b5U, 0xc05f8cU, 0x8c8c8cU};

/* One tape's spine: the clear case with its glint, the paper label, its colour
 * and its name. No two are quite alike: the paper has yellowed, the colour block
 * carries its own stripes, and the case is scratched where this tape was held. */
static void si_spine(int x, int y, int w, const struct fk_row *row, u32 at, int out) {
    /* Solid, not blended: nine shadows a frame. */
    ink_fill(x + 4, y + 36, x + w + 4, y + 40, 0x140d0aU, 256U);
    ink_fill(x + w, y + 4, x + w + 4, y + 36, 0x140d0aU, 256U);
    ink_fill(x + 6, y + 40, x + w + 2, y + 41, 0x140d0aU, 150U);
    ink_box(x, y, x + w, y + 36, 5, 0x18130fU);
    ink_fill(x + 4, y + 1, x + w - 4, y + 2, 0xb6a89cU, 256U);
    ink_fill(x + 3, y + 2, x + w - 3, y + 3, 0x5a5047U, 256U);
    ink_fill(x + 4, y + 34, x + w - 4, y + 35, 0x3a322cU, 256U);
    u32 mine = fn_noise(at, 77U);
    u32 paper = out ? INK_BACK : ink_mix(INK_PAPER, 0xe0cc9aU, mine % 120U);
    for (int k = 4; k < 32; k += 4)
        ink_fill(x + 8, y + k, x + w - 8, y + k + 4, ink_mix(paper, 0x8a7a60U, (u32)(k - 4) * 2U), 256U);
    u32 hue = fk_hue(at, si_hues, 9U), pale = ink_mix(hue, 0xffffffU, 90U);
    ink_fill(x + 8, y + 4, x + 34, y + 32, hue, 256U);
    ink_fill(x + 8, y + 4, x + 34, y + 7, pale, 256U);
    switch (mine & 3U) {
    case 0: ink_fill(x + 8, y + 24, x + 34, y + 27, pale, 256U); break;
    case 1:
        ink_fill(x + 14, y + 4, x + 17, y + 32, pale, 256U);
        ink_fill(x + 20, y + 4, x + 22, y + 32, pale, 256U);
        break;
    case 2: ink_disc((float)(x + 21), (float)(y + 19), 6.0f, INK_PAPER); break;
    default: break;
    }
    ink_fill(x + 34, y + 4, x + 36, y + 32, 0x18130fU, 256U);
    ink_fill(x + 40, y + 29, x + w - 14, y + 30, 0xc3b496U, 256U); /* a ruled line */
    int end = x + w - 18;
    if (row->star) ink_icon(end - 8, y + 18, XI_STAR, 17, INK_HUE), end -= 24;
    if (row->value[0]) end = fk_text_r(&siskin_note, end, y + 18, row->value, INK_SOFT, w / 2 - 20) - 8;
    else if (out) end = fk_text_r(&siskin_note, end, y + 18, "side A", INK_SOFT, 90) - 8;
    (void)ink_text(&siskin_text, x + 46, y + 18, row->name, row->muted ? INK_SOFT : INK_TEXT,
                   end - x - 46);
    /* Scratches on the case, and the corner the paper has lost. */
    for (int k = 0; k < 3; k++) {
        u32 n = fn_noise(at * 13U + (u32)k, 5U);
        int sx = x + 50 + (int)(n * 7U % (u32)(w - 90)), sy = y + 6 + (int)(n % 22U);
        ink_fill(sx, sy, sx + 6 + (int)(n % 19U), sy + 1, 0xffffffU, 90U);
    }
    if (mine & 4U) {
        int p[3][2] = {{x + w - 8, y + 4}, {x + w - 17, y + 4}, {x + w - 8, y + 13}};
        fk_poly(p, 3, 0x6f6357U, 200U);
    }
}

/* The stack: seven spines and the two going past, the chosen one pulled out. A
 * list has ends; Home goes round. */
static void si_stack(const struct fk *s, int x, int w, int pull) {
    int n = (int)s->count, middle = 214;
    ink_end = 392;
    ink_top = 52;
    for (int k = -5; k <= 5; k++) {
        struct fk_row row;
        int i = (int)s->sel + k;
        if (s->home && n >= 5) {
            if (k < -(n / 2) || k > (n - 1) / 2) continue; /* one spine for each */
            i = ((i % n) + n) % n;
        }
        else if (i < 0 || i >= n) continue;
        int moved = k * 256 - s->off;
        int y = middle - 18 + moved * SI_PITCH / 256;
        if (y < 16 || y > 400 || !fk_row((u32)i, &row)) continue;
        int near = 256 - (moved < 0 ? -moved : moved);
        if (near < 0) near = 0;
        si_spine(x + pull * near / 256, y, w, &row, (u32)i, near > 128);
    }
    ink_top = 0;
    ink_end = FH;
}

/* A hub with its teeth and the tape wound round it: `wound` of 256 full. */
static void si_reel(int x, int y, int turn, int wound) {
    ink_disc((float)x, (float)y, (float)(15 + 12 * wound / 256), 0x3b2418U);
    ink_disc((float)x, (float)y, 14.0f, 0xf2eee2U);
    ink_disc((float)x, (float)y, 9.0f, 0x100d0bU);
    for (int k = 0; k < 6; k++) {
        int a = turn + k * 65536 / 6;
        fk_line(x + fk_cos(a) * 10 / 32768, y + fk_sin(a) * 10 / 32768,
                x + fk_cos(a) * 5 / 32768, y + fk_sin(a) * 5 / 32768, 3, 0xf2eee2U);
    }
}

/* A cassette with its label striped in the row's colour; the reels stand where
 * the presses so far have left them, and the tape has crossed from one to the
 * other by as far as the list is read. */
static void si_cassette(const struct fk *s, int x, int y, int list, u32 hue, const char *name) {
    const u32 *shell = list ? si_cassette_list : si_cassette_home;
    int pw = list ? SI_CASSETTE_LIST_W : SI_CASSETTE_HOME_W;
    int ph = list ? SI_CASSETTE_LIST_H : SI_CASSETTE_HOME_H;
    int w = pw - 12, h = ph - 14;
    ink_fill(x + 13, y + 49, x + w - 13, y + h - 38, hue, 256U);
    ink_fill(x + 13, y + 49, x + w - 13, y + 52, ink_mix(hue, 0xffffffU, 90U), 256U);
    /* The label's own stripes, under the shell's window. */
    ink_fill(x + 13, y + h - 52, x + w - 13, y + h - 49, ink_mix(hue, 0x000000U, 60U), 256U);
    ink_fill(x + 13, y + h - 46, x + w - 13, y + h - 44, ink_mix(hue, 0xffffffU, 120U), 256U);
    fk_part(x, y, shell, pw, ph);
    ink_fill(x + 30, y + 40, x + w - 30, y + 41, 0x6b5d4aU, 110U);
    (void)fk_text_c(&siskin_text, x + w / 2, y + 29, name, INK_TEXT, w - 60);
    int cy = y + 84, turn = ((int)s->sel * 256 - s->off) * 24;
    int read = s->count > 1U ? (int)(s->sel * 256U / (s->count - 1U)) : 0;
    si_reel(x + w / 2 - 74, cy, turn, 256 - read);
    si_reel(x + w / 2 + 74, cy, turn * 5 / 4, read);
    /* The glare across the clear plastic, and where thumbs have dulled it. */
    int glare[4][2] = {{x + w - 74, y + 6}, {x + w - 46, y + 6}, {x + w - 112, y + h - 30},
                       {x + w - 140, y + h - 30}};
    fk_poly(glare, 4, 0xffffffU, 24U);
    for (int k = 0; k < 9; k++) {
        u32 n = fn_noise(fk_hue(s->sel, si_hues, 9U) + (u32)k, 31U);
        int sx = x + 16 + (int)(n * 11U % (u32)(w - 60)), sy = y + 6 + (int)(n * 3U % (u32)(h - 16));
        fk_line(sx, sy, sx + 4 + (int)(n % 13U), sy - (int)(n % 4U), 1, 0x8a8078U);
    }
}

/* The shelf's wood: boards with their grain, painted once and kept. */
static void si_wood(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    for (int y = 0; y < FH; y++) {
        u32 *out = ink_to + y * ink_w;
        if (y & 1) { /* every other row is the one above */
            for (int x = 0; x < FW; x++) out[x] = out[x - ink_w];
            continue;
        }
        /* The figure runs along the board: worked out once for every four pixels. */
        for (int x = 0; x < FW; x += 4) {
            u32 board = (u32)x / 180U;
            u32 h = (board * 977U + (u32)(y + fk_sin((x + (int)board * 131) * 260) / 6000) / 3U) * 2654435761U;
            int grain = (int)(h >> 27) - 16;
            /* Long figure in the grain, and the pores along it. */
            int wave = y * 5 + fk_sin((x + (int)board * 311) * 190) / 1400 +
                       fk_sin((x * 3 + y * 17 + (int)board * 977) * 40) / 2600;
            int ring = (wave % 46 + 46) % 46;
            int tone = 58 + grain / 3 - y * 14 / FH - (ring < 5 ? 7 - ring : 0) +
                       (int)(fn_noise((u32)x / 4U, (u32)y) % 7U) - 3;
            /* The lamp over the shelf, warmest at the top left. */
            int away = (x - FW / 4) * (x - FW / 4) / 5200 + y * y / 6200;
            tone += away < 16 ? 16 - away : 0;
            u32 made = (u32)tone << 16 | (u32)(tone * 3 / 4) << 8 | (u32)(tone * 5 / 9);
            for (int k = x; k < x + 4 && k < FW; k++) out[k] = made;
        }
        for (int x = 0; x < FW; x += 180) { /* where the boards meet */
            out[x] = out[x + 1] = ink_mix(out[x], 0x000000U, 100U);
            out[x + 2] = ink_mix(out[x + 2], 0xffe0b0U, 24U);
        }
    }
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
}

static void si_head(const struct fk *s) {
    char words[96];
    u32 root = s->root;
    ink_fill(0, 0, FW, 50, SI_DARK, 256U);
    ink_fill(0, 50, FW, 52, 0x8a6a48U, 256U);
    ink_fill(0, 52, FW, 58, 0x000000U, 90U);
    int right = ink_status(FW - 16, 26, 0xc9b79cU);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    (void)ink_text(&siskin_title, 18, 26, title, SI_AMBER, right - 40);
}

static void si_home(const struct fk *s) {
    char behind[8][48];
    struct fk_row row;
    si_wood();
    si_stack(s, 24, 370, 44);
    if (!s->count || !fk_row(s->sel, &row)) return;
    int x = 462, w = FW - x - 14;
    si_cassette(s, x, 68, 0, fk_hue(s->sel, si_hues, 9U), row.name);
    u32 n = fk_behind(s->sel, behind, 7U);
    if (!n) return;
    fn_shadow(x, 240, x + w, 254 + (int)n * 24, 6, 10, 130U);
    ink_box(x, 240, x + w, 254 + (int)n * 24, 6, INK_PAPER);
    ink_fill(x + 3, 243, x + 4, 251 + (int)n * 24, 0x8a7a60U, 120U); /* the fold */
    for (u32 i = 0U; i < n; i++)
        ink_fill(x + 14, 271 + (int)i * 24, x + w - 14, 272 + (int)i * 24, 0x8aa0b4U, 80U);
    for (u32 i = 0U; i < n; i++)
        (void)ink_text(&siskin_note, x + 14, 259 + (int)i * 24, behind[i], INK_TEXT, w - 28);
}

/* The inlay card: the game's picture and what is known of it. */
static void si_list(const struct fk *s) {
    char behind[9][48], words[96];
    struct fk_row row;
    struct fk_game game;
    int x = 342, x1 = FW - 14;
    si_wood();
    si_stack(s, -10, 286, 26);
    if (!s->count || !fk_row(s->sel, &row)) return;
    fn_shadow(x, 62, x1, 278, 8, 12, 140U);
    ink_box(x, 62, x1, 278, 8, INK_PAPER);
    fn_grain(x + 2, 66, x1 - 2, 274, 5);
    ink_fill(x + 12, 72, x1 - 12, 74, INK_HUE, 256U);
    ink_fill(x + 12, 77, x1 - 12, 78, INK_HUE, 150U);
    (void)ink_text(&siskin_title, x + 16, 100, row.name, INK_TEXT, x1 - x - 32);
    ink_fill(x + 16, 116, x1 - 16, 117, 0x8aa0b4U, 130U);
    int shown = fk_art(x + 14, 122, 144, 148);
    int tx = shown ? x + 172 : x + 18, room = x1 - 14 - tx, y = 134;
    if (fk_game(&game)) {
        const char *about[4] = {game.system, game.year, game.genre, game.maker};
        for (u32 i = 0U; i < 4U; i++)
            if (about[i][0])
                (void)ink_text(&siskin_note, tx, y, about[i], i ? INK_SOFT : INK_TEXT, room), y += 27;
        if (game.players[0])
            (void)ink_text(&siskin_note, tx, y, ink_note(game.players, words, sizeof(words)), INK_SOFT, room);
    } else if (row.value[0]) {
        (void)ink_text(&siskin_text, tx, y + 8, row.value, INK_HUE, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < n; i++, y += 29)
            (void)ink_text(&siskin_note, tx, y, behind[i], INK_SOFT, room);
    }
    si_cassette(s, x + 20, 286, 1, fk_hue(s->sel, si_hues, 9U), row.name);
    if (s->count > 1U) {
        u32 length = append_number(words, 0U, s->sel + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, s->count);
        words[length] = 0;
        (void)ink_text(&siskin_note, 18, 416, words, 0xc9b79cU, 160);
    }
}

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    fk_gradient(0, 0, INK_SW, h, 0x5c4534U, 0x2c2019U);
    for (int y = 6; y < h; y += 5)
        for (int x = 0; x < INK_SW; x += 24) {
            int from = x + (int)(fn_noise((u32)x, (u32)y) % 20U);
            ink_fill(from, y, from + 14, y + 1, 0x000000U, 40U);
        }
    ink_fill(0, 0, INK_SW, 2, 0xa8825cU, 256U);
    ink_fill(0, 2, INK_SW, 4, 0x1a120dU, 256U);
}

static void lk_draw(const struct fk *s) {
    if (s->home) si_home(s);
    else si_list(s);
    si_head(s);
}

static void lk_start(void) {
    si_wood();
    ink_fill(0, 0, FW, 50, SI_DARK, 256U);
    for (int k = -3; k <= 3; k++) ink_box(24, 196 + k * SI_PITCH, 394, 232 + k * SI_PITCH, 5, INK_TEXT);
}
