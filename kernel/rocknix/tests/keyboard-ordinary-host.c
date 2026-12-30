/* SPDX-License-Identifier: GPL-2.0-or-later
 * Ordinary collection-name keyboard behavior, entirely in memory. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"
#undef pollfd
#undef timespec

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3,
                       long a4, long a5)
{
    (void)number; (void)a0; (void)a1; (void)a2; (void)a3; (void)a4; (void)a5;
    abort(); /* No device, file or service calls are part of this test. */
}

static void move_to(struct keyboard *k, int row, int col)
{
    k->row = row;
    k->column = col;
    keyboard_draw(k);
}

int main(void)
{
    static u32 pixels[BIRD_DEVICE_FB_MAPPING_BYTES / sizeof(u32)];
    framebuffer = pixels;
    struct keyboard k = {.done = "SAVE"};
    keyboard_start(&k, "Retro");
    keyboard_draw(&k);
    assert(k.page == 0 && k.row == 0 && k.column == 0 && k.length == 5);
    assert(keyboard_press(&k, BTN_DPAD_LEFT, 64) == KEYBOARD_IDLE);
    assert(k.column == 9);
    assert(keyboard_press(&k, BTN_DPAD_RIGHT, 64) == KEYBOARD_IDLE);
    assert(k.column == 0);
    assert(keyboard_press(&k, BTN_DPAD_UP, 64) == KEYBOARD_IDLE);
    assert(k.row == 4 && k.column == 0);
    assert(keyboard_press(&k, BTN_DPAD_LEFT, 64) == KEYBOARD_IDLE);
    assert(k.column == 3);
    assert(keyboard_press(&k, BTN_DPAD_DOWN, 64) == KEYBOARD_IDLE);
    assert(k.row == 0 && k.column == 8);
    move_to(&k, 4, 0);
    assert(keyboard_press(&k, BIRD_BUTTON_A, 64) == KEYBOARD_IDLE && k.page == 1);
    assert(keyboard_press(&k, BIRD_BUTTON_Y, 64) == KEYBOARD_IDLE && k.page == 2);
    assert(keyboard_press(&k, BIRD_BUTTON_Y, 64) == KEYBOARD_IDLE && k.page == 0);

    static const char expected[3][41] = {
        "1234567890qwertyuiopasdfghjkl-zxcvbnm_.@",
        "1234567890QWERTYUIOPASDFGHJKL-ZXCVBNM_.@",
        "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~        ",
    };
    unsigned letters = 0, blanks = 0;
    for (int page = 0; page < 3; page++) {
        assert(k.page == page);
        for (int i = 0; i < 40; i++) {
            int x, y, width;
            move_to(&k, i / 10, i % 10);
            keyboard_key_box(k.row, k.column, &x, &y, &width);
            assert(x >= 0 && y >= 0 && x + width <= (int)BIRD_DEVICE_FB_WIDTH &&
                   y + KEY_H <= (int)BIRD_DEVICE_FB_HEIGHT);
            assert(pixels[y * (BIRD_DEVICE_FB_STRIDE / 4) + x] == COLOR_ACTIVE);
            int status = keyboard_press(&k, BIRD_BUTTON_A, 64);
            if (expected[page][i] == ' ') {
                assert(status == KEYBOARD_IDLE && !strcmp(k.text, "Retro"));
                blanks++;
            } else {
                assert(status == KEYBOARD_TYPED && k.length == 6);
                assert(k.text[5] == expected[page][i] && !k.text[6]);
                assert(keyboard_press(&k, BIRD_BUTTON_B, 64) == KEYBOARD_TYPED);
                assert(!strcmp(k.text, "Retro"));
                letters++;
            }
        }
        assert(keyboard_press(&k, BIRD_BUTTON_Y, 64) == KEYBOARD_IDLE);
    }
    move_to(&k, 4, 1);
    assert(keyboard_press(&k, BIRD_BUTTON_A, 64) == KEYBOARD_TYPED);
    assert(!strcmp(k.text, "Retro "));
    move_to(&k, 4, 2);
    assert(keyboard_press(&k, BIRD_BUTTON_A, 64) == KEYBOARD_TYPED);
    assert(!strcmp(k.text, "Retro"));
    move_to(&k, 4, 3);
    assert(keyboard_press(&k, BIRD_BUTTON_A, 64) == KEYBOARD_DONE);
    assert(keyboard_press(&k, BTN_START, 64) == KEYBOARD_DONE);
    assert(!strcmp(k.text, "Retro"));
    printf("ordinary keyboard: %u keys, %u blank positions, page/wrap/space/delete/done exact\n", letters, blanks);
    return 0;
}
