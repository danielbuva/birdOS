/* One button of a look's hints, as the person's layout names it (docs/BUTTONS.md,
 * Themes). A look keeps its own cap, font and placing and asks here what goes
 * in the cap. `button` is what the look would write: "A", "B", "X" or "Y" mean
 * the job; anything else ("L1", "+", "START") comes back as it is.
 * With Nintendo and plain, the usual, every answer is the look's own.
 *
 *     char mark = bird_key_letter(button);
 *     u32 fill = bird_key_fill(button, own_fill);
 *     u32 ink = bird_key_ink(button, own_ink);
 *     draw the cap in `fill`;
 *     if (mark) write `mark` in `ink`, as before;
 *     else bird_key_shape(button, cx, cy, size, ink, box);
 *
 * Included by the launcher after `button_layout`, before any look. */
#ifndef BIRD_KEY_H
#define BIRD_KEY_H

#include "bird-layout.h"

typedef void (*bird_key_box)(int x, int y, int w, int h, u32 tone);

/* Where the button of this hint is, or -1 when it is not one of the four. */
static __attribute__((noinline, unused)) int bird_key_at(const char *button) {
    int job = button[1] ? -1 : button[0] == 'A' ? DOES_A : button[0] == 'B' ? DOES_B
              : button[0] == 'X' ? DOES_X : button[0] == 'Y' ? DOES_Y : -1;
    return job < 0 ? -1 : layout_at(button_layout, job);
}

/* The letter to write, or 0: bird_key_shape draws this one. */
static __attribute__((unused)) char bird_key_letter(const char *button) {
    int at = bird_key_at(button);
    if (at < 0) return button[0];
    char mark = bird_layouts[button_layout].mark[at];
    return mark > SHAPE_TRIANGLE ? mark : 0;
}

/* The cap's color: the button's own, in a style that has colors and marks. */
static __attribute__((unused)) u32 bird_key_fill(const char *button, u32 usual) {
    int at = bird_key_at(button);
    if (at < 0 || !bird_layouts[button_layout].mark[at]) return usual;
    u32 colour = bird_layouts[button_layout].colour[at];
    return colour ? colour : usual;
}

/* What reads on that cap: white on a dark color, dark on a light one. */
static __attribute__((unused)) u32 bird_key_ink(const char *button, u32 usual) {
    int at = bird_key_at(button);
    if (at < 0 || !bird_layouts[button_layout].mark[at]) return usual;
    u32 colour = bird_layouts[button_layout].colour[at];
    if (!colour) return usual;
    return 2U * (colour >> 16 & 255U) + 5U * (colour >> 8 & 255U) + (colour & 255U) < 1000U
               ? 0xffffffU : 0x101010U;
}

/* A shape (cross, circle, square, triangle) in `ink`, or for a pad without
 * letters four dots with the one meant in its color. Centered on cx, cy in a
 * cap `size` pixels across. */
static __attribute__((noinline, unused)) void bird_key_shape(const char *button, int cx, int cy,
                                                             int size, u32 ink, bird_key_box box) {
    int at = bird_key_at(button);
    if (at < 0) return;
    char mark = bird_layouts[button_layout].mark[at];
    if (!mark) {
        static const signed char dot[AT_COUNT][2] = {{1, 0}, {0, 1}, {0, -1}, {-1, 0}};
        int side = size > 12 ? size / 4 : 3, out = side + side / 4;
        for (int i = 0; i < AT_COUNT; i++)
            box(cx - side / 2 + dot[i][0] * out, cy - side / 2 + dot[i][1] * out, side, side,
                i == at ? bird_layouts[button_layout].colour[at] : ink);
        return;
    }
    /* Six rows of six dots. */
    static const u8 shape[4][6] = {{33, 18, 12, 12, 18, 33}, {30, 33, 33, 33, 33, 30},
                                   {63, 33, 33, 33, 33, 63}, {12, 12, 18, 18, 33, 63}};
    if (mark > SHAPE_TRIANGLE) return;
    int dot = size >= 24 ? size / 12 : 1;
    for (int row = 0; row < 6; row++)
        for (int column = 0; column < 6; column++)
            if (shape[mark - SHAPE_CROSS][row] >> column & 1U)
                box(cx + (column - 3) * dot, cy + (row - 3) * dot, dot, dot, ink);
}

#endif
