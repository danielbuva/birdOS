/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The volume and brightness bar (docs/MENU.md, The level bar), as a list of
 * filled rectangles, so that everything which draws a screen can show the same
 * one: the menu into its framebuffer, RetroArch with scissored clears, bird-kiosk
 * with scene rectangles. No memory, no font, no library. */
#ifndef BIRD_LEVEL_DRAW_H
#define BIRD_LEVEL_DRAW_H

enum { BIRD_LEVEL_W = 320, BIRD_LEVEL_H = 48, BIRD_LEVEL_TOP = 20 };
enum { BIRD_LEVEL_VOLUME, BIRD_LEVEL_BRIGHTNESS };

struct bird_level_colours {
    unsigned back, edge, lit, off, ink; /* 0xrrggbb: ink is the sign and the number */
};

/* Over a game: the colours of the menu inside a game. */
#define BIRD_LEVEL_GAME_COLOURS 0x0a0e14U, 0xffd24aU, 0xffd24aU, 0x3a414cU, 0xf4f7faU

typedef void (*bird_level_rect)(void *to, int x, int y, int w, int h, unsigned colour);

/* A box with cut corners, as the plain quick panel's. */
static void bird_level_box(bird_level_rect rect, void *to, int x, int y, int w, int h,
                           unsigned colour) {
    static const unsigned char cut[4] = {6, 3, 1, 0};
    for (int i = 0; i < 4; i++)
        rect(to, x + cut[i], y + 2 * i, w - 2 * cut[i], h - 4 * i, colour);
}

/* percent 0 to 100, its left top corner at x, y. */
static void bird_level_draw(bird_level_rect rect, void *to, int x, int y, int kind,
                            unsigned percent, const struct bird_level_colours *c) {
    static const unsigned short digit[10] = { /* 3 x 5, top row in the high bits */
        0x7b6f, 0x2c97, 0x73e7, 0x72cf, 0x5bc9, 0x79cf, 0x79ef, 0x7249, 0x7bef, 0x7bcf};
    int mid = y + BIRD_LEVEL_H / 2, sign = x + 14;
    if (percent > 100U) percent = 100U;
    bird_level_box(rect, to, x, y, BIRD_LEVEL_W, BIRD_LEVEL_H, c->edge);
    bird_level_box(rect, to, x + 3, y + 3, BIRD_LEVEL_W - 6, BIRD_LEVEL_H - 6, c->back);
    if (kind == BIRD_LEVEL_BRIGHTNESS) { /* a sun */
        static const signed char ray[8][2] = {{-2, -12}, {-2, 8}, {-12, -2}, {8, -2},
                                              {-9, -9}, {5, -9}, {-9, 5}, {5, 5}};
        rect(to, sign + 8, mid - 4, 8, 8, c->ink);
        rect(to, sign + 10, mid - 6, 4, 12, c->ink);
        rect(to, sign + 6, mid - 2, 12, 4, c->ink);
        for (int i = 0; i < 8; i++)
            rect(to, sign + 12 + ray[i][0], mid + ray[i][1], 4, 4, c->ink);
    } else { /* a speaker: its waves, or a cross at nothing */
        rect(to, sign, mid - 4, 5, 8, c->ink);
        for (int i = 0; i < 4; i++)
            rect(to, sign + 5 + 2 * i, mid - 5 - 2 * i, 2, 10 + 4 * i, c->ink);
        if (!percent)
            for (int i = 0; i < 4; i++) {
                rect(to, sign + 15 + 3 * i, mid - 6 + 3 * i, 3, 3, c->ink);
                rect(to, sign + 24 - 3 * i, mid - 6 + 3 * i, 3, 3, c->ink);
            }
        if (percent) rect(to, sign + 16, mid - 4, 3, 8, c->ink);
        if (percent > 50U) rect(to, sign + 21, mid - 8, 3, 16, c->ink);
    }
    /* Twenty steps: a press of a volume key is one. */
    for (unsigned i = 0U; i < 20U; i++) {
        int lit = percent > 5U * i;
        rect(to, x + 50 + 10 * (int)i, mid - (lit ? 9 : 3), 7, lit ? 18 : 6, lit ? c->lit : c->off);
    }
    for (int right = x + BIRD_LEVEL_W - 14;; right -= 16) {
        unsigned bits = digit[percent % 10U];
        for (int i = 0; i < 15; i++)
            if (bits >> (14 - i) & 1U)
                rect(to, right - 12 + i % 3 * 4, mid - 10 + i / 3 * 4, 4, 4, c->ink);
        percent /= 10U;
        if (!percent) break;
    }
}
#endif
