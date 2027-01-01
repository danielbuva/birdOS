/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Test the same drawing both ways, with the panel in ordinary memory. */
#define KIT_FIRST_PICTURE_PIXELS 1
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

static void fresh_rows(int lazy)
{
    memset(canvas, 0x32, sizeof(canvas));
    for (int y = 0; y < KIT_H; y++)
        plain[y] = lazy == 1 || (lazy == 2 && y % 2);
    kit_first_picture_pixels = 0;
}

/* Letter strokes share the reference painter's clipping, lazy background
 * rows and pixel accounting. Include corners and partly materialized rows. */
static void compare_strokes(void)
{
    bool saved[KIT_H];
    for (int size = 1; size <= 5; size++) {
        int positions[][2] = {{0, 0}, {11, 9}, {KIT_W - size, KIT_H - size},
                              {-1, 1}, {2, -1}, {KIT_W - 1, KIT_H - 1}};
        for (unsigned i = 0; i < sizeof(positions) / sizeof(positions[0]); i++) {
            int x = positions[i][0], y = positions[i][1];
            for (int lazy = 0; lazy < 3; lazy++) {
                fresh_rows(lazy);
                paint(x, y, size, size, KIT_TEXT);
                memcpy(screen, canvas, sizeof(screen));
                memcpy(saved, plain, sizeof(saved));
                uint64_t writes = kit_first_picture_pixels;

                fresh_rows(lazy);
                paint_square(x, y, size, size, KIT_TEXT);
                assert(!memcmp(screen, canvas, sizeof(screen)));
                assert(!memcmp(saved, plain, sizeof(saved)));
                assert(writes == kit_first_picture_pixels);
            }
        }
    }
    fresh_rows(0);
}

static void replace_band(void)
{
    memset(plain, 1, sizeof(plain));
    assert(!kit_replace_rows(-1, 1));
    assert(!kit_replace_rows(1, 0));
    assert(!kit_replace_rows(KIT_H - 1, 2));
    assert(!kit_replace_rows(KIT_H, 1));
    uint32_t *out = kit_replace_rows(1, KIT_H - 2);
    assert(out == canvas + KIT_W && kit_first_picture_pixels == 0);
    for (int i = 0; i < (KIT_H - 2) * KIT_W; i++)
        out[i] = KIT_ACTIVE;
    kit_changed(0, 1, KIT_W, KIT_H - 2);
    expect(0, 1, KIT_W, KIT_H - 2);
    assert(plain[0] && plain[KIT_H - 1]);
    assert(kit_rows(0, KIT_H) == canvas);
    assert(kit_first_picture_pixels == 2 * KIT_W);
    for (int y = 0; y < KIT_H; y++)
        for (int x = 0; x < KIT_W; x++)
            assert(canvas[y * KIT_W + x] == (y && y < KIT_H - 1 ? KIT_ACTIVE : KIT_BACK));
}

int main(void)
{
    for (int x = 0; x < KIT_W; x++)
        background[x] = KIT_BACK;

    compare_strokes();
    replace_band();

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

    /* A titled window must repaint every old pixel, even if the caller
     * kept the canvas address. Only one full clear is needed. */
    kit_first_picture_pixels = 0;
    kit_open_inside(NULL, NULL);
    kit_page("BROWSER");
    kit_status("STARTING...");
    expect(0, 0, KIT_W, KIT_H);
    uint64_t twice = kit_first_picture_pixels;
    memcpy(screen, pixels, sizeof(screen));
    memset(pixels, 0x32, sizeof(screen));
    kit_first_picture_pixels = 0;
    kit_open_inside_page(NULL, NULL, "BROWSER");
    kit_status("STARTING...");
    expect(0, 0, KIT_W, KIT_H);
    assert(!memcmp(screen, pixels, sizeof(screen)));
    assert(kit_first_picture_pixels + KIT_W * KIT_H == twice);
    kit_fill(8, 42, 7, 3, KIT_ACTIVE);
    expect(8, 42, 7, 3);
    kit_page("BROWSER");
    kit_status("STARTING...");
    assert(!memcmp(screen, pixels, sizeof(screen)));
    expect(0, 0, KIT_W, KIT_H);
    return 0;
}
