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
/* The hints stand on the darker sand the last tide left, among its pebbles. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xfff3dcU
#define FOOT_DISC 0xfff3dcU
#define FOOT_LETTER 0x4a3418U
#define FOOT_TEXT 0xfff3dcU
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define SP_SAND 0xf1dcb4U
#define SP_PRINT 0xcfb586U
#define SP_SEA 0x5fb3bdU
#define SP_DEEP 0x153c42U

/* Sky, sea and sand never move: painted once and kept. */
static void sp_paint_shore(void) {
    fk_gradient(0, 0, FW, 90, 0xd8eef2U, 0xaad8e4U);
    for (int k = 0; k < 4; k++) { /* high cloud */
        int x = 90 + k * 190, y = 34 + (k & 1) * 20;
        for (int i = 0; i < 4; i++)
            ink_fill(x - 60 + i * 14, y + i * 3, x + 60 - i * 9, y + i * 3 + 3, 0xffffffU, 90U);
    }
    fk_gradient(0, 90, FW, 156, 0x2f7f93U, 0x7ccbc6U);
    ink_fill(0, 90, FW, 91, 0xe8fbffU, 170U);
    for (int i = 0; i < 90; i++) { /* the sun on the water, in short strokes */
        u32 n = fn_noise((u32)i, 4U), m = fn_noise((u32)i, 14U);
        int y = 95 + (int)(m % 40U), x = (int)((n * 23U + m) % (u32)FW);
        ink_fill(x, y, x + 4 + (y - 90) / 3, y + 1, 0xe8fbffU, 120U);
    }
    /* Sand: wet and dark where the water has just been, pale above it. */
    fk_gradient(0, 150, FW, 200, 0xc7a97aU, SP_SAND);
    fk_gradient(0, 200, FW, FH, SP_SAND, 0xf7e6c2U);
    for (int k = 0; k < 9; k++) /* ripples the wind has left */
        for (int x = 0; x < FW; x += 6) {
            int y = 232 + k * 25 + fk_sin(x * 190 + k * 9000) * 5 / 32768;
            ink_fill(x, y, x + 6, y + 1, 0xfff6deU, 110U);
            ink_fill(x, y + 1, x + 6, y + 3, 0xc6a873U, 46U);
        }
    fn_grain(0, 150, FW, FH, 9);
    for (int i = 0; i < 150; i++) { /* grit and broken shell */
        u32 n = fn_noise((u32)i, 21U), m = fn_noise((u32)i, 37U);
        int x = (int)((n * 29U + m) % (u32)FW), y = 180 + (int)((m * 17U + n) % (u32)(FH - 184));
        float r = 1.0f + (float)(n % 3U) * 0.6f;
        ink_disc((float)x + 1.0f, (float)y + 1.0f, r, 0xb89a68U);
        ink_disc((float)x, (float)y, r, i % 3 ? 0xfdf0d4U : 0xb4906aU);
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

/* The edge of the sea, which runs a little up the beach and back with each
 * press: thin water, the foam's lace along its front and a second line behind. */
static void sp_surf(int phase) {
    for (int x = 0; x < FW; x += 2) {
        int edge = 146 + fk_sin(x * 330 + phase) * 6 / 32768 + fk_sin(x * 870 - phase * 2) * 3 / 32768;
        ink_fill(x, 138, x + 2, edge, 0xbfe9e4U, 130U);
        ink_fill(x, edge - 4, x + 2, edge + 2, 0xf8fffcU, 256U);
        ink_fill(x, edge + 2, x + 2, edge + 5, 0x8a6c44U, 60U);
        int back = 126 + fk_sin(x * 410 - phase) * 4 / 32768;
        ink_fill(x, back, x + 2, back + 2, 0xe8fbf8U, 190U);
    }
    for (int i = 0; i < 46; i++) { /* bubbles left behind */
        u32 n = fn_noise((u32)i, 55U);
        int x = (i * 16 + (int)(n % 13U)) % FW;
        int y = 150 + fk_sin(x * 330 + phase) * 6 / 32768 + (int)(n % 9U);
        ink_disc((float)x, (float)y, 1.2f + (float)(n % 3U) * 0.5f, 0xfdfff6U);
    }
}

/* A shell of the row's kind, standing on (x, y + r*6/10): a scallop, a moon
 * snail, a sand dollar or a cockle, with its shade on the sand. */
static void sp_shell(int x, int y, int r, u32 tone, u32 kind) {
    u32 dark = ink_mix(tone, 0x3b1c08U, 80U), light = ink_mix(tone, 0xffffffU, 100U);
    for (int k = 0; k < 3; k++)
        ink_box(x - r + 6 + k * 4, y + r / 2 - 1 + k, x + r + 8 - k * 4, y + r * 6 / 10 + 8 - k * 2, 4,
                ink_mix(0xe9d2a6U, 0x8a6c44U, 60U + (u32)k * 60U));
    switch (kind & 3U) {
    case 0: { /* a scallop */
        int p[3][2] = {{x - r, y}, {x + r, y}, {x, y + r * 6 / 10}};
        for (int k = -3; k <= 3; k++) /* its wavy rim */
            ink_disc((float)x + (float)(k * r) * 0.29f,
                     (float)y - (float)r * (k < 0 ? 0.92f + 0.09f * (float)k : 0.92f - 0.09f * (float)k),
                     (float)r * 0.17f, dark);
        ink_end = y + 1;
        ink_disc((float)x, (float)y, (float)r, dark);
        ink_disc((float)x - 1.0f, (float)y, (float)r - 2.0f, tone);
        ink_end = FH;
        fk_poly(p, 3, tone, 256U);
        for (int k = -2; k <= 2; k++) {
            int tx = x + k * r * 4 / 10, ty = y - r * 3 / 4 + (k < 0 ? -k : k) * r / 6;
            fk_line(x, y + r / 2, tx, ty, 3, dark);
            fk_line(x - 2, y + r / 2, tx - 3, ty, 1, light);
        }
        ink_fill(x - r / 3, y + r / 2, x + r / 3, y + r * 7 / 10, dark, 256U);
        break;
    }
    case 1: /* a moon snail: whorls that tighten toward the eye */
        ink_disc((float)x, (float)(y - r / 6), (float)r * 0.9f, dark);
        ink_disc((float)x - 1.0f, (float)(y - r / 6) - 1.0f, (float)r * 0.84f, tone);
        for (int k = 0; k < 22; k++) {
            int a = k * 4200, d = r * (64 - k * 2) / 100;
            ink_disc((float)x + (float)(fk_cos(a) * d) / 32768.0f,
                     (float)(y - r / 6) + (float)(fk_sin(a) * d) / 32768.0f, (float)r * 0.05f + 0.6f,
                     k & 4 ? dark : light);
        }
        ink_disc((float)x - (float)r * 0.35f, (float)y - (float)r * 0.55f, (float)r * 0.14f, light);
        break;
    case 2: /* a sand dollar, its five petals */
        ink_disc((float)x, (float)(y - r / 6), (float)r * 0.92f, dark);
        ink_disc((float)x, (float)(y - r / 6) - 1.0f, (float)r * 0.86f, light);
        ink_disc((float)x, (float)(y - r / 6) - 1.0f, (float)r * 0.72f, tone);
        for (int k = 0; k < 5; k++) {
            int a = -16384 + k * 13107;
            fk_line(x + fk_cos(a) * r / 6 / 32768, y - r / 6 + fk_sin(a) * r / 6 / 32768,
                    x + fk_cos(a) * r * 6 / 10 / 32768, y - r / 6 + fk_sin(a) * r * 6 / 10 / 32768,
                    r / 8 + 1, dark);
        }
        break;
    default: { /* a cockle: broad bands around a heart */
        int p[5][2] = {{x, y - r}, {x + r, y - r / 3}, {x + r / 2, y + r / 2}, {x - r / 2, y + r / 2},
                       {x - r, y - r / 3}};
        ink_disc((float)(x - r / 2), (float)(y - r / 3), (float)r * 0.52f, tone);
        ink_disc((float)(x + r / 2), (float)(y - r / 3), (float)r * 0.52f, dark);
        fk_poly(p, 5, tone, 256U);
        for (int k = 0; k < 4; k++) {
            int w = r - k * r / 6, ty = y - r / 2 + k * r * 3 / 10;
            fk_line(x - w * 4 / 5, ty, x, ty + r / 6, 2, k & 1 ? light : dark);
            fk_line(x, ty + r / 6, x + w * 4 / 5, ty, 2, k & 1 ? light : dark);
        }
        break;
    }
    }
}

static void sp_print(int x, int y, int side) {
    ink_box(x, y + side * 8, x + 13, y + side * 8 + 8, 4, 0xc2a26cU);
    ink_box(x + 1, y + side * 8 + 2, x + 13, y + side * 8 + 8, 3, 0xd8bd8cU);
    ink_fill(x + 2, y + side * 8 + 8, x + 11, y + side * 8 + 9, 0xfff6deU, 170U);
    ink_box(x + 15, y + side * 8 + 1, x + 21, y + side * 8 + 7, 3, 0xc2a26cU);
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
    sp_surf(((int)s->sel * 256 - s->off) * 40);
    sp_status();
    (void)ink_text(&sandpiper_text, 18, 26, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)),
                   SP_DEEP, 200);
    if (!s->count || !fk_row(s->sel, &row)) return;
    /* What lies under the chosen shell, on a slip of paper. */
    u32 n = fk_behind(s->sel, behind, 8U);
    int rows = n ? (int)(n + 1U) / 2 : 0;
    int top = rows > 3 ? 150 : 186; /* a long slip stays clear of the shells */
    (void)fk_text_c(&sandpiper_title, FW / 2, top, row.name, INK_TEXT, FW - 80);
    if (n) {
        fn_shadow(150, top + 30, FW - 150, top + 42 + rows * 28, 6, 10, 80U);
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
        static const u32 pale[4] = {0xd9a97aU, 0xc4a283U, 0xd7bc92U, 0xc8957aU};
        sp_shell(x, y, on ? r + r / 3 : r, on ? INK_HUE : pale[i & 3], (u32)i);
        ink_icon(x, y - r / 3, row.icon, r, on ? 0xffffffU : INK_TEXT);
        if (wide >= 76) (void)fk_text_c(&sandpiper_note, x, 420, row.name, on ? INK_HUE : INK_TEXT, wide - 6);
    }
}

static void sp_list(const struct fk *s) {
    char words[128], line[64];
    struct fk_row row;
    struct fk_game game;
    sp_shore();
    sp_surf(((int)s->sel * 256 - s->off) * 40);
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
        fn_shadow(x - w / 2, y, x + w / 2, y + h, on ? 10 : 6, 12, on ? 110U : 80U);
        ink_fill(x - w / 2, y, x + w / 2, y + h, INK_PAPER, 256U);
        fn_bevel(x - w / 2, y, x + w / 2, y + h, 2, 0xffffffU, 0xc2a878U, 200U);
        ink_fill(x - w / 2 + 10, y + 10, x + w / 2 - 10, y + h - 38,
                 ink_mix(0x9fd0d8U, INK_PAPER, on ? 40U : 120U), 256U);
        ink_fill(x - w / 2 + 10, y + 10, x + w / 2 - 10, y + 13, 0x000000U, 40U);
        if (!on || !fk_art(x - w / 2 + 12, y + 12, w - 24, h - 52))
            ink_icon(x, y + h / 2 - 18, row.icon, on ? 80 : 54, SP_DEEP);
        (void)fk_text_c(&sandpiper_note, x, y + h - 19, row.name, INK_TEXT, w - 16);
        if (row.star) ink_icon(x + w / 2 - 16, y + 16, XI_STAR, 24, INK_HUE);
    }
    if (!fk_row(s->sel, &row)) return;
    (void)ink_text(&sandpiper_title, 18, 66, row.name, SP_DEEP, FW - 36);
    int is_game = fk_game(&game);
    /* The facts on a slip of paper, clear of the sea. */
    char behind[9][48];
    u32 n = is_game ? 0U : fk_behind(s->sel, behind, 8U);
    if (is_game || row.value[0] || n)
        ink_box(10, 90, FW - 10, is_game ? 140 : 130, 8, INK_PAPER);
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

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    fk_gradient(0, 0, INK_SW, h, 0x9a7a4cU, 0x6f532fU);
    ink_fill(0, 0, INK_SW, 2, 0xfff8e4U, 200U);
    ink_fill(0, 2, INK_SW, 4, 0x4a3418U, 120U);
    fn_grain(0, 4, INK_SW, h, 12);
    for (int i = 0; i < 9; i++) {
        u32 n = fn_noise((u32)i, 73U);
        float x = 16.0f + (float)(i * 24) + (float)(n % 11U), y = 12.0f + (float)(n % 17U);
        ink_disc(x + 1.0f, y + 2.0f, 2.5f + (float)(n % 4U), 0x4a3418U);
        ink_disc(x, y, 2.5f + (float)(n % 4U), n & 1U ? 0xcfbb98U : 0xa8aaa0U);
    }
}

static void lk_draw(const struct fk *s) {
    if (s->home) sp_home(s);
    else sp_list(s);
}

static void lk_start(void) {
    sp_shore();
    sp_surf(0);
}
