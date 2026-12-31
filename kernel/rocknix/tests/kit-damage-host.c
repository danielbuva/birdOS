/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Test the same drawing both ways, with the panel in ordinary memory. */
#include "bird-kit.c"
#include <assert.h>

static uint32_t screen[KIT_W * KIT_H];
static int shown;

static void next_picture(void)
{
    shown++;
    if (shown == 1)
        kit_fill(8, KIT_H - 2, 2, 1, KIT_ACTIVE);
}

static void expect(int x, int y, int w, int h)
{
    int a, b, c, d;
    assert(kit_damage(&a, &b, &c, &d));
    assert(a == x && b == y && c == w && d == h);
    assert(!kit_damage(&a, &b, &c, &d));
}

int main(void)
{
    for (int x = 0; x < KIT_W; x++)
        background[x] = KIT_BACK;

    /* A standalone page can still have implicit background rows. */
    panel = screen;
    kit_fill(10, 4, 9, 1, KIT_TEXT);
    kit_fill(-1, -1, KIT_W + 1, KIT_H + 2, KIT_BACK);
    kit_fill(15, 3, 1, 1, KIT_GOOD);
    kit_on_show(next_picture);
    kit_show();
    assert(shown == 1);
    for (int i = 0; i < KIT_W * KIT_H; i++)
        assert(screen[i] == (i == 3 * KIT_W + 15 ? KIT_GOOD : KIT_BACK));

    /* A callback can begin a new picture. Never re-copy old marks. */
    screen[4 * KIT_W + 11] = KIT_BAD;
    kit_show();
    kit_show();
    assert(shown == 2);
    assert(screen[4 * KIT_W + 11] == KIT_BAD);
    assert(screen[(KIT_H - 2) * KIT_W + 9] == KIT_ACTIVE);

    /* Separated rows keep distinct horizontal ranges and leave gaps alone. */
    uint32_t *pixels = kit_canvas();
    kit_fill(-3, 5, 8, 1, KIT_BAR);
    kit_fill(KIT_W - 4, 8, 10, 1, KIT_TEXT);
    for (int i = 5 * KIT_W; i < 9 * KIT_W; i++)
        screen[i] = KIT_BAD;
    kit_show();
    for (int i = 5 * KIT_W; i < 9 * KIT_W; i++)
        assert(screen[i] == (i < 5 * KIT_W + 5 ? KIT_BAR : i >= 9 * KIT_W - 4 ? KIT_TEXT : KIT_BAD));
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    pixels[KIT_H * KIT_W - 1] = KIT_GOOD;
    kit_changed(KIT_W - 1, KIT_H - 1, 1, 1);
    kit_show();
    assert(!memcmp(screen, pixels, sizeof(screen)));

    /* An embedded window takes damage explicitly. A show without a panel
     * must not consume it, or drop a later change after a full page. */
    panel = NULL;
    kit_changed(10, 10, 1, 1);
    kit_changed(0, 0, KIT_W, KIT_H);
    kit_changed(5, 0, 7, 7);
    kit_show();
    expect(0, 0, KIT_W, KIT_H);
    kit_changed(-50, 0, 1, 1);
    kit_changed(15, KIT_H, 1, 2);
    kit_changed(5, 6, 1, 0);
    kit_changed(19, 43, 9, 2);
    kit_changed(22, 43, 15, 5);
    kit_changed(1, KIT_H - 1, 2, 9);
    expect(1, 43, 36, KIT_H - 43);
    kit_changed(KIT_W - 1, 0, 3, 1);
    expect(KIT_W - 1, 0, 1, 1);
    return 0;
}
