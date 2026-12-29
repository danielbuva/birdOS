/* A line that says what the buttons do, "A OPEN   B BACK", with each button's name
 * on a round button. For the app kit, the Wi-Fi and the Bluetooth screen. The
 * letters are twice the face's size, 12 pixels a letter and 14 high.
 *
 * A, B, X and Y name a job (yes, back, top, left), and the button layout says how
 * that button looks (bird-layout.h): the includer sets hint_layout.
 *
 * M is the Menu button. DPAD is drawn as a small cross; DPADV and DPADH
 * highlight its vertical and horizontal arms. A plus between
 * spaces joins buttons pressed together: "M + DPAD PAN".
 *
 * Freestanding C. The includer defines
 *   HINT_PIXEL(x, y, color)
 *   HINT_LETTERS(x, y, color, text, bytes)   the x after them */
#ifndef BIRD_HINT_H
#define BIRD_HINT_H

#include "bird-layout.h"

static unsigned hint_layout;

#define HINT_BUTTON 24      /* pixels high, 5 above and below the letters */

/* n sixteenths of a colour over another one. */
static unsigned hint_mix(unsigned color, unsigned behind, unsigned n) {
    unsigned odd = 0x00ff00ffU, green = 0x0000ff00U;
    return (((color & odd) * n + (behind & odd) * (16U - n)) >> 4 & odd) |
           (((color & green) * n + (behind & green) * (16U - n)) >> 4 & green);
}

/* One button of w pixels. Its ends are half circles with soft edges. */
static void hint_button(int x, int y, int w, unsigned color, unsigned behind) {
    const int radius = HINT_BUTTON * 4; /* in eighths of a pixel */
    for (int row = 0; row < HINT_BUTTON; row++)
        for (int column = 0; column < w; column++) {
            unsigned n = 0U;
            for (int i = 0; i < 16; i++) {
                int dx = column * 8 + i % 4 * 2 + 1, dy = row * 8 + i / 4 * 2 + 1 - radius;
                int past = dx < radius ? radius - dx : dx > w * 8 - radius ? dx - (w * 8 - radius) : 0;
                n += past * past + dy * dy <= radius * radius;
            }
            if (n) HINT_PIXEL(x + column, y + row, hint_mix(color, behind, n));
        }
}

/* The length of the button's name that text starts with, or 0. */
static int hint_name(const char *text) {
    static const char names[] = "A B X Y L1 R1 L2 R2 L3 R3 START SELECT MENU M DPAD DPADV DPADH ";
    for (const char *at = names; *at;) {
        int n = 0;
        while (at[n] != ' ' && text[n] == at[n]) n++;
        if (at[n] == ' ' && (text[n] == ' ' || !text[n])) return n;
        while (*at++ != ' ') {}
    }
    return 0;
}

/* The D-pad mark: a cross on a round button that starts at x. */
static void hint_dpad(int x, int y, unsigned button, unsigned behind, unsigned ink, int axis) {
    hint_button(x, y - 5, HINT_BUTTON, button, behind);
    for (int row = 0; row < 16; row++)
        for (int column = 0; column < 16; column++)
            if ((row >= 5 && row < 11) || (column >= 5 && column < 11)) {
                int vertical = column >= 5 && column < 11;
                int horizontal = row >= 5 && row < 11;
                unsigned color = !axis || (axis == 1 && vertical) || (axis == 2 && horizontal)
                    ? ink : hint_mix(ink, button, 4);
                HINT_PIXEL(x + 4 + column, y - 1 + row, color);
            }
}

/* The shape of a mark, in the 16 by 16 pixels from x and y. */
static void hint_shape(int x, int y, int shape, unsigned ink) {
    for (int row = 0; row < 16; row++)
        for (int column = 0; column < 16; column++) {
            /* Twice the distance from the middle, to keep whole numbers. */
            int dx = column * 2 - 15, dy = row * 2 - 15;
            int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy, on;
            if (shape == SHAPE_CROSS)
                on = ax <= 11 && ay <= 11 && ax - ay <= 2 && ay - ax <= 2;
            else if (shape == SHAPE_CIRCLE)
                on = dx * dx + dy * dy <= 196 && dx * dx + dy * dy >= 81;
            else if (shape == SHAPE_SQUARE)
                on = ax <= 11 && ay <= 11 && (ax >= 8 || ay >= 8);
            else    /* a triangle: its top at row 1, its base at row 13 */
                on = row >= 1 && row <= 13 && ax <= row + 2 &&
                     (row >= 12 || ax >= row - 2);
            if (on) HINT_PIXEL(x + column, y + row, ink);
        }
}

/* The round mark of the button that does a job, from x. The width is HINT_BUTTON. */
static void hint_face(int x, int y, int job, unsigned button, unsigned behind, unsigned ink) {
    const struct bird_layout *layout = layout_view(hint_layout);
    int at = layout_at(hint_layout, job);
    unsigned colour = layout->colour[at];
    char mark = layout->mark[at];
    if (!mark) {
        /* Colours alone: four dots as the buttons sit, this one large and filled. */
        static const signed char dot[AT_COUNT][2] = {{8, 0}, {0, 8}, {0, -8}, {-8, 0}};
        hint_button(x, y - 5, HINT_BUTTON, button, behind);
        for (int i = 0; i < AT_COUNT; i++) {
            int size = i == at ? 10 : 4;
            int left = x + 12 + dot[i][0] - size / 2, top = y + 7 + dot[i][1] - size / 2;
            for (int row = 0; row < size; row++)
                for (int column = 0; column < size; column++) {
                    int dx = column * 2 + 1 - size, dy = row * 2 + 1 - size;
                    if (dx * dx + dy * dy <= size * size)
                        HINT_PIXEL(left + column, top + row, i == at && colour ? colour : ink);
                }
        }
        return;
    }
    if (colour) {
        /* Dark on a light colour, white on a dark one. */
        unsigned light = (colour >> 16) * 3 + (colour >> 8 & 255) * 6 + (colour & 255);
        ink = light > 1400 ? 0x14161c : 0xf4f7fa;
        hint_button(x, y - 5, HINT_BUTTON, colour, behind);
    } else {
        hint_button(x, y - 5, HINT_BUTTON, button, behind);
    }
    if (mark <= SHAPE_TRIANGLE) {
        hint_shape(x + 4, y - 1, mark, ink);
    } else {
        char letter[2] = {mark, 0};
        (void)HINT_LETTERS(x + 7, y, ink, letter, 1);
    }
}

/* Two spaces end a part. "A OPEN" or "L1 R1 NEXT": what comes first in it are
 * buttons, but not its last word. */
/* Drawing and measurement share the same grammar and button geometry. */
static inline int hint_part(int x, int y, unsigned color, const char *text, int bytes,
                            int measure) {
#ifdef HINT_MEASURE
    if (measure) return x + HINT_MEASURE(text, bytes);
#else
    (void)measure;
#endif
    return HINT_LETTERS(x, y, color, text, bytes);
}

static inline void hint_bound(int *left, int *right, int x, int width) {
    if (!left) return;
    if (x < *left) *left = x;
    if (x + width > *right) *right = x + width;
}

static inline void hint_walk(int x, int y, unsigned color, unsigned behind, unsigned button,
                             unsigned ink, const char *text, int *left, int *right) {
    while (*text) {
        int n = hint_name(text), end = 0;
        int more = n > 1 && (*text == 'L' || *text == 'R');
        while (text[end] && !(text[end] == ' ' && text[end + 1] == ' ')) end++;
        while (n && n < end) {
            if (*text == 'D') {
                if (left) hint_bound(left, right, x - 7, HINT_BUTTON);
                else hint_dpad(x - 7, y, button, behind, ink, n == 5 ? (text[4] == 'V' ? 1 : 2) : 0);
                x += 24;
            } else if (n == 1 && *text != 'M') {
                int job = *text == 'A' ? DOES_A : *text == 'B' ? DOES_B : *text == 'X' ? DOES_X : DOES_Y;
                if (left) hint_bound(left, right, x - 7, HINT_BUTTON);
                else hint_face(x - 7, y, job, button, behind, ink);
                x += 24;
            } else {
                /* M and MENU are written as the layout calls that button. */
                const char *name = *text == 'M' ? layout_menu(hint_layout) : text;
                int length = *text != 'M' ? n : name[1] ? 2 : 1;
                int w = length * 12 - 2 + (length == 1 ? 14 : 10);
                int begin = x + (length * 12 - 2 - w) / 2;
                if (left) hint_bound(left, right, begin, w);
                else hint_button(begin, y - 5, w, button, behind);
                x = hint_part(x, y, ink, name, length, left != 0) + 12;
            }
            text += n + 1;
            end -= n + 1;
            if (end > 2 && text[0] == '+' && text[1] == ' ' && hint_name(text + 2)) {
                int begin = x;
                x = hint_part(x, y, color, text, 1, left != 0);
                hint_bound(left, right, begin, x - begin);
                x += 12;
                text += 2;
                end -= 2;
                n = hint_name(text);
            } else {
                n = more ? hint_name(text) : 0;
            }
        }
        while (text[end] == ' ') end++;
        int begin = x;
        x = hint_part(x, y, color, text, end, left != 0);
        hint_bound(left, right, begin, x - begin);
        text += end;
    }
}

static void hint_draw(int x, int y, unsigned color, unsigned behind, unsigned button,
                      unsigned ink, const char *text) {
    hint_walk(x, y, color, behind, button, ink, text, 0, 0);
}

#ifdef HINT_MEASURE
static void hint_span(const char *text, int *left, int *right) {
    *left = *right = 0;
    hint_walk(0, 0, 0, 0, 0, 0, text, left, right);
}
#endif
#endif
