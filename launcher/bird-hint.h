/* A line that says what the buttons do, "A OPEN   B BACK", with each button's name
 * on a round button. For the app kit, the Wi-Fi and the Bluetooth screen. The
 * letters are twice the face's size, 12 pixels a letter and 14 high.
 *
 * M is the Menu button. DPAD is drawn as a small cross, not written. A plus between
 * spaces joins buttons pressed together: "M + DPAD PAN".
 *
 * Freestanding C. The includer defines
 *   HINT_PIXEL(x, y, color)
 *   HINT_LETTERS(x, y, color, text, bytes)   the x after them */
#ifndef BIRD_HINT_H
#define BIRD_HINT_H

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
    static const char names[] = "A B X Y L1 R1 L2 R2 L3 R3 START SELECT MENU M DPAD ";
    for (const char *at = names; *at;) {
        int n = 0;
        while (at[n] != ' ' && text[n] == at[n]) n++;
        if (at[n] == ' ' && (text[n] == ' ' || !text[n])) return n;
        while (*at++ != ' ') {}
    }
    return 0;
}

/* The D-pad mark: a cross on a round button that starts at x. */
static void hint_dpad(int x, int y, unsigned button, unsigned behind, unsigned ink) {
    hint_button(x, y - 5, HINT_BUTTON, button, behind);
    for (int row = 0; row < 16; row++)
        for (int column = 0; column < 16; column++)
            if ((row >= 5 && row < 11) || (column >= 5 && column < 11))
                HINT_PIXEL(x + 4 + column, y - 1 + row, ink);
}

/* Two spaces end a part. "A OPEN" or "L1 R1 NEXT": what comes first in it are
 * buttons, but not its last word. */
static void hint_draw(int x, int y, unsigned color, unsigned behind, unsigned button,
                      unsigned ink, const char *text) {
    while (*text) {
        int n = hint_name(text), end = 0;
        int more = n > 1 && (*text == 'L' || *text == 'R');
        while (text[end] && !(text[end] == ' ' && text[end + 1] == ' ')) end++;
        while (n && n < end) {
            if (*text == 'D') {
                hint_dpad(x - 7, y, button, behind, ink);
                x += 24;
            } else {
                int w = n * 12 - 2 + (n == 1 ? 14 : 10);
                hint_button(x + (n * 12 - 2 - w) / 2, y - 5, w, button, behind);
                x = HINT_LETTERS(x, y, ink, text, n) + 12;
            }
            text += n + 1;
            end -= n + 1;
            if (end > 2 && text[0] == '+' && text[1] == ' ' && hint_name(text + 2)) {
                x = HINT_LETTERS(x, y, color, text, 1) + 12;
                text += 2;
                end -= 2;
                n = hint_name(text);
            } else {
                n = more ? hint_name(text) : 0;
            }
        }
        while (text[end] == ' ') end++;
        x = HINT_LETTERS(x, y, color, text, end);
        text += end;
    }
}
#endif
