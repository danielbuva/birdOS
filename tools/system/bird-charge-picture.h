/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The battery a charger start shows before it goes dark
 * (docs/CHARGER_START.md): an outline, its filling and the percent. */
#ifndef BIRD_CHARGE_PICTURE_H
#define BIRD_CHARGE_PICTURE_H

#include <stdint.h>

#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#define PICTURE_WIDTH ((int)BIRD_DEVICE_FB_WIDTH)
#else
#define PICTURE_WIDTH 720
#endif
#define PICTURE_HEIGHT 480

static void picture_box(uint32_t *pixels, unsigned stride, int x, int y, int w, int h, uint32_t color)
{
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++)
            pixels[(unsigned)row * stride + (unsigned)column] = color;
}

/* Seven bars, top first and clockwise, then the middle one. */
static void picture_digit(uint32_t *pixels, unsigned stride, int x, int y, int digit)
{
    static const uint8_t bars[10] = { 0x3f, 0x06, 0x5b, 0x4f, 0x66, 0x6d, 0x7d, 0x07, 0x7f, 0x6f };
    static const struct { int x, y, w, h; } at[7] = {
        { 0, 0, 36, 8 }, { 28, 0, 8, 36 }, { 28, 28, 8, 36 }, { 0, 56, 36, 8 },
        { 0, 28, 8, 36 }, { 0, 0, 8, 36 }, { 0, 28, 36, 8 },
    };
    for (int i = 0; i < 7; i++)
        if (bars[digit] & (1 << i))
            picture_box(pixels, stride, x + at[i].x, y + at[i].y, at[i].w, at[i].h, 0xffffff);
}

/* percent: -1 unread, and then the battery is drawn empty without a number.
 * pixels: PICTURE_WIDTH by PICTURE_HEIGHT, stride in pixels. */
static void charge_picture(uint32_t *pixels, unsigned stride, int percent)
{
    int left = (PICTURE_WIDTH - 280) / 2;
    picture_box(pixels, stride, 0, 0, PICTURE_WIDTH, PICTURE_HEIGHT, 0);
    picture_box(pixels, stride, left, 140, 264, 128, 0xffffff);
    picture_box(pixels, stride, left + 264, 180, 16, 48, 0xffffff);
    picture_box(pixels, stride, left + 8, 148, 248, 112, 0);
    if (percent < 0)
        return;
    if (percent > 100)
        percent = 100;
    picture_box(pixels, stride, left + 16, 156, 232 * percent / 100, 96, percent > 20 ? 0x40c060 : 0xe04040);
    int digits = percent > 99 ? 3 : percent > 9 ? 2 : 1;
    int x = (PICTURE_WIDTH - (digits * 48 + 48)) / 2, rest = percent;
    for (int i = digits - 1; i >= 0; i--, rest /= 10)
        picture_digit(pixels, stride, x + i * 48, 300, rest % 10);
    x += digits * 48 + 4; /* the percent sign */
    picture_box(pixels, stride, x, 300, 14, 14, 0xffffff);
    picture_box(pixels, stride, x + 26, 350, 14, 14, 0xffffff);
    for (int i = 0; i < 64; i++)
        picture_box(pixels, stride, x + 34 - i * 34 / 64, 300 + i, 7, 1, 0xffffff);
}

#endif
