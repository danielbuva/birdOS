/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Consoles and their pads as small pixel drawings of our own: no maker's mark.
 * Each is put together from shapes on a 48 by 36 canvas, then given a dark
 * outline, a lit top edge and a shaded foot, and drawn with square pixels.
 * After flock/consoles.h (bs_named). */
#ifndef BIRD_KIT_SPRITES_H
#define BIRD_KIT_SPRITES_H

#define SP_W 48
#define SP_H 36
static u32 sp_art[SP_W * SP_H];

/* A box from (x0,y0) up to (x1,y1), its corners cut to radius r. */
static void sp_box(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) {
            int dx = x < x0 + r ? x0 + r - x : x >= x1 - r ? x - (x1 - r) + 1 : 0;
            int dy = y < y0 + r ? y0 + r - y : y >= y1 - r ? y - (y1 - r) + 1 : 0;
            if (dx && dy && dx * dx + dy * dy > r * r + r / 2) continue;
            if (x >= 0 && x < SP_W && y >= 0 && y < SP_H) sp_art[y * SP_W + x] = 0xff000000U | tone;
        }
}
static void sp_dot(int cx, int cy, int r, u32 tone) {
    sp_box(cx - r, cy - r, cx + r + 1, cy + r + 1, r, tone);
}
static void sp_cross(int cx, int cy, int a, u32 tone) {
    sp_box(cx - a, cy - 1, cx + a + 1, cy + 2, 0, tone);
    sp_box(cx - 1, cy - a, cx + 2, cy + a + 1, 0, tone);
    sp_box(cx, cy, cx + 1, cy + 1, 0, 0x55576aU);
}
/* A round button with a glint. */
static void sp_key(int cx, int cy, int r, u32 tone) {
    sp_dot(cx, cy, r, tone);
    sp_box(cx - r / 2, cy - r / 2 - (r > 1), cx - r / 2 + 1, cy - r / 2 - (r > 1) + 1, 0,
           0xf4f6ffU);
}
/* A lit screen: sky, a hill and a little figure. */
static void sp_screen(int x0, int y0, int x1, int y1, u32 sky, u32 ground) {
    sp_box(x0, y0, x1, y1, 0, sky);
    for (int x = x0; x < x1; x++) {
        int t = y1 - 2 - ((x - x0) * (x1 - 1 - x) * 4) / ((x1 - x0) * (x1 - x0) / 2 + 1);
        sp_box(x, t, x + 1, y1, 0, ground);
    }
    int mx = x0 + (x1 - x0) / 3;
    sp_box(mx, y1 - 6, mx + 2, y1 - 3, 0, 0xd8433cU);
    sp_box(x0 + 1, y0 + 1, x0 + 4, y0 + 2, 0, 0xf4ffffU);
}

static void sp_upright(u32 shell, u32 keys, int colour) { /* Game Boy */
    sp_box(13, 1, 35, 35, 3, shell);
    sp_box(16, 4, 32, 19, 1, 0x4a4e63U);
    sp_box(17, 6, 18, 8, 0, colour ? 0xe05a5aU : 0xc0455cU);
    sp_screen(19, 6, 30, 17, colour ? 0x7fc8f0U : 0xb4c862U, colour ? 0x3f9c54U : 0x6d8a3aU);
    sp_cross(19, 25, 3, 0x23242eU);
    sp_key(30, 23, 2, keys), sp_key(25, 26, 2, keys);
    sp_box(19, 31, 22, 32, 0, 0x6a6e80U), sp_box(24, 31, 27, 32, 0, 0x6a6e80U);
    for (int k = 0; k < 3; k++)
        for (int i = 0; i < 3; i++) sp_box(29 + k * 2 - i, 29 + i, 30 + k * 2 - i, 30 + i, 0, 0x6a6e80U);
}

static void sp_paint(const char *name) {
    for (int i = 0; i < SP_W * SP_H; i++) sp_art[i] = 0;
    if (bs_named(name, "GAME BOY") || bs_named(name, "SUPER GAME BOY")) {
        sp_upright(0xc9c9d2U, 0x9c2c66U, 0);
    } else if (bs_named(name, "GAME BOY COLOR")) {
        sp_upright(0x8657c9U, 0x2c2c40U, 1);
    } else if (bs_named(name, "GAME BOY ADVANCE")) {
        sp_box(6, 6, 16, 10, 2, 0xb9bcd0U), sp_box(32, 6, 42, 10, 2, 0xb9bcd0U);
        sp_box(1, 8, 47, 30, 8, 0x5f58c4U);
        sp_box(12, 10, 36, 28, 2, 0x26263aU);
        sp_screen(15, 12, 33, 25, 0x79c6f4U, 0x48a860U);
        sp_cross(7, 18, 3, 0xd8dbeaU);
        sp_key(43, 15, 2, 0xd8dbeaU), sp_key(39, 19, 2, 0xd8dbeaU);
        for (int k = 0; k < 3; k++) sp_box(39, 23 + k * 2, 44 - k, 24 + k * 2, 0, 0x2c2766U);
    } else if (bs_named(name, "NES FAMICOM")) {
        sp_box(2, 9, 46, 29, 2, 0xc6c6ceU);
        sp_box(4, 13, 44, 27, 1, 0x2b2b33U);
        sp_box(8, 16, 17, 25, 2, 0x45454fU);
        sp_cross(12, 20, 4, 0x0d0d12U);
        sp_box(19, 15, 30, 17, 0, 0x8b8b96U), sp_box(19, 18, 30, 19, 0, 0x8b8b96U);
        sp_box(19, 21, 30, 25, 1, 0xc6c6ceU);
        sp_box(20, 22, 23, 24, 1, 0x2b2b33U), sp_box(26, 22, 29, 24, 1, 0x2b2b33U);
        sp_box(31, 19, 36, 24, 0, 0xc6c6ceU), sp_box(37, 19, 42, 24, 0, 0xc6c6ceU);
        sp_key(33, 21, 2, 0xd63838U), sp_key(39, 21, 2, 0xd63838U);
    } else if (bs_named(name, "SNES")) {
        sp_dot(13, 18, 11, 0xd6d7e0U), sp_dot(35, 18, 11, 0xd6d7e0U);
        sp_box(13, 8, 36, 26, 0, 0xd6d7e0U);
        sp_box(9, 6, 18, 9, 1, 0x8b8ea4U), sp_box(30, 6, 39, 9, 1, 0x8b8ea4U);
        sp_dot(13, 18, 7, 0xb4b6c8U), sp_cross(13, 18, 4, 0x2a2a36U);
        sp_dot(35, 18, 8, 0x8f91aaU);
        sp_key(35, 13, 2, 0x4d7fe0U), sp_key(35, 23, 2, 0xe8c23cU);
        sp_key(30, 18, 2, 0x44a862U), sp_key(40, 18, 2, 0xd94c52U);
        for (int i = 0; i < 3; i++)
            sp_box(20 + i, 21 - i, 22 + i, 22 - i, 0, 0x55586cU),
                sp_box(25 + i, 21 - i, 27 + i, 22 - i, 0, 0x55586cU);
    } else if (bs_named(name, "NINTENDO 64")) {
        sp_box(3, 6, 45, 19, 6, 0xa2a4b4U);
        sp_box(3, 12, 13, 31, 4, 0xa2a4b4U), sp_box(35, 12, 45, 31, 4, 0xa2a4b4U);
        sp_box(19, 12, 29, 35, 4, 0xa2a4b4U);
        sp_cross(10, 13, 3, 0x2e3040U);
        sp_dot(24, 20, 4, 0x6c6f82U), sp_key(24, 20, 2, 0xd8dae6U);
        sp_key(24, 10, 1, 0xd63838U);
        sp_key(33, 15, 2, 0x3f6fe0U), sp_key(30, 11, 1, 0x3fa85aU);
        sp_key(39, 9, 1, 0xf0c030U), sp_key(36, 12, 1, 0xf0c030U);
        sp_key(42, 12, 1, 0xf0c030U), sp_key(39, 15, 1, 0xf0c030U);
    } else if (bs_named(name, "MEGA DRIVE") || bs_named(name, "SEGA CD") ||
               bs_named(name, "SEGA 32X") || bs_named(name, "SEGA SATURN")) {
        sp_dot(13, 19, 11, 0x2d2e38U), sp_dot(35, 18, 11, 0x2d2e38U);
        sp_box(13, 9, 36, 27, 0, 0x2d2e38U);
        sp_dot(13, 19, 7, 0x17181fU), sp_cross(13, 19, 4, 0x8d90a4U);
        sp_box(20, 11, 30, 13, 0, 0xc0443cU);
        sp_box(21, 16, 28, 19, 1, 0x70748aU);
        sp_key(30, 23, 2, 0xb8bbcbU), sp_key(36, 21, 2, 0xb8bbcbU), sp_key(41, 17, 2, 0xb8bbcbU);
    } else if (bs_named(name, "PLAYSTATION")) {
        sp_box(3, 12, 14, 34, 5, 0xb6bac8U), sp_box(34, 12, 45, 34, 5, 0xb6bac8U);
        sp_box(8, 4, 17, 8, 2, 0x8e92a4U), sp_box(31, 4, 40, 8, 2, 0x8e92a4U);
        sp_dot(12, 15, 9, 0xb6bac8U), sp_dot(36, 15, 9, 0xb6bac8U);
        sp_box(12, 8, 37, 24, 0, 0xb6bac8U);
        sp_cross(11, 15, 4, 0x3a3d4eU);
        sp_key(36, 10, 2, 0x3fb08aU), sp_key(36, 20, 2, 0x5c7fe0U);
        sp_key(31, 15, 2, 0xd878b0U), sp_key(41, 15, 2, 0xe0564eU);
        sp_dot(18, 23, 4, 0x3a3d4eU), sp_dot(30, 23, 4, 0x3a3d4eU);
        sp_key(18, 23, 2, 0x646880U), sp_key(30, 23, 2, 0x646880U);
        sp_box(20, 13, 23, 15, 0, 0x55586cU), sp_box(26, 13, 29, 15, 0, 0x55586cU);
    } else if (bs_named(name, "DREAMCAST")) {
        sp_box(5, 16, 16, 33, 5, 0xe6e8f0U), sp_box(32, 16, 43, 33, 5, 0xe6e8f0U);
        sp_box(4, 4, 44, 25, 10, 0xe6e8f0U);
        sp_box(17, 7, 31, 19, 2, 0x8a8ea2U), sp_box(19, 9, 29, 17, 0, 0x8fc4a8U);
        sp_box(21, 11, 24, 12, 0, 0x2c5c48U), sp_box(23, 13, 27, 15, 0, 0x2c5c48U);
        sp_dot(11, 11, 3, 0x9a9eb2U), sp_key(11, 11, 2, 0xd0d3e0U);
        sp_cross(12, 20, 3, 0x8a8ea2U);
        sp_key(37, 9, 1, 0x3fa85aU), sp_key(34, 12, 1, 0xd94c52U);
        sp_key(40, 12, 1, 0x4d7fe0U), sp_key(37, 15, 1, 0xe8c23cU);
        sp_box(22, 22, 26, 24, 1, 0x8a8ea2U);
    } else if (bs_named(name, "NINTENDO DS")) {
        sp_box(9, 1, 39, 18, 2, 0xdfe1eaU);
        sp_screen(15, 3, 33, 15, 0x7fc8f0U, 0x3f9c54U);
        sp_box(11, 17, 37, 19, 0, 0x8e92a4U);
        sp_box(7, 19, 41, 35, 2, 0xdfe1eaU);
        sp_screen(15, 21, 33, 32, 0xf2c878U, 0xb8703cU);
        sp_cross(11, 25, 2, 0x3a3d4eU);
        sp_key(37, 23, 1, 0x3a3d4eU), sp_key(37, 28, 1, 0x3a3d4eU);
    } else if (bs_named(name, "PSP")) {
        sp_box(1, 8, 47, 29, 8, 0x30323eU);
        sp_box(11, 10, 37, 27, 1, 0x0c0d12U);
        sp_screen(13, 12, 35, 25, 0x5c8ce8U, 0x2c5c9cU);
        sp_cross(6, 15, 2, 0xc8cbdaU), sp_dot(6, 23, 2, 0x8d90a4U);
        sp_key(42, 13, 1, 0xc8cbdaU), sp_key(42, 21, 1, 0xc8cbdaU);
        sp_key(39, 17, 1, 0xc8cbdaU), sp_key(45, 17, 1, 0xc8cbdaU);
    } else if (bs_named(name, "ARCADE") || bs_named(name, "MAME") || bs_named(name, "NEO GEO") ||
               bs_named(name, "CPS")) {
        sp_box(12, 1, 36, 35, 2, 0xc0443cU);
        sp_box(14, 2, 34, 7, 1, 0xf0c030U);
        sp_box(14, 8, 34, 22, 1, 0x20222cU);
        sp_screen(16, 10, 32, 20, 0x35408cU, 0x8a4ab0U);
        sp_box(10, 22, 38, 27, 1, 0x3a3d4eU);
        sp_box(16, 20, 17, 24, 0, 0xe6e8f0U), sp_key(16, 20, 1, 0xe0564eU);
        sp_key(25, 24, 1, 0x4d7fe0U), sp_key(29, 24, 1, 0x3fa85aU), sp_key(33, 24, 1, 0xf0c030U);
        sp_box(21, 29, 27, 33, 0, 0x20222cU);
    } else if (bs_named(name, "ATARI 2600") || bs_named(name, "ATARI 7800") ||
               bs_named(name, "ATARI 5200")) {
        sp_box(8, 20, 40, 34, 3, 0x2d2e38U);
        sp_box(11, 23, 37, 25, 0, 0xc0443cU);
        sp_key(14, 29, 3, 0xe0564eU);
        sp_dot(25, 21, 6, 0x17181fU);
        sp_box(23, 6, 28, 22, 1, 0x454755U), sp_dot(25, 6, 4, 0x2d2e38U);
        sp_key(25, 6, 2, 0x70748aU);
    } else if (bs_named(name, "COMMODORE 64") || bs_named(name, "AMIGA") ||
               bs_named(name, "DOS") || bs_named(name, "MSX") || bs_named(name, "ZX SPECTRUM")) {
        sp_box(10, 1, 38, 21, 2, 0xd8d2bcU);
        sp_screen(14, 4, 34, 17, 0x3a4ab8U, 0x6a7ae0U);
        sp_box(3, 23, 45, 34, 2, 0xd8d2bcU);
        for (int y = 25; y < 30; y += 2)
            for (int x = 6; x < 42; x += 3) sp_box(x, y, x + 2, y + 1, 0, 0x6a6458U);
        sp_box(13, 31, 35, 32, 0, 0x6a6458U);
    } else { /* a cartridge with a printed label */
        sp_box(10, 3, 38, 34, 3, 0x6a6e82U);
        for (int y = 5; y < 10; y += 2) sp_box(14, y, 34, y + 1, 0, 0x454858U);
        sp_screen(14, 12, 34, 28, 0xf2c878U, 0xc05a48U);
        sp_box(20, 30, 28, 31, 0, 0x2d2e38U), sp_box(22, 31, 26, 32, 0, 0x2d2e38U);
    }
}

/* The drawing for `name`, its middle at (cx,cy), each of its pixels `n` wide. */
static __attribute__((unused)) void sp_draw(const char *name, int cx, int cy, int n) {
    static u32 kept[16][SP_W * SP_H];
    static const char *of[16];
    static u32 next;
    u32 at = 0U;
    while (at < 16U && of[at] != name) at++;
    if (at == 16U) {
        at = next, next = (next + 1U) % 16U;
        of[at] = name;
        sp_paint(name);
        /* Outline, then light from above. */
        for (int y = 0; y < SP_H; y++)
            for (int x = 0; x < SP_W; x++) {
                int i = y * SP_W + x;
                u32 tone = sp_art[i];
                if (tone) {
                    if (y > 0 && !sp_art[i - SP_W]) tone = 0xff000000U | ink_mix(tone, 0xffffffU, 110U);
                    else if (y + 2 < SP_H && !sp_art[i + 2 * SP_W])
                        tone = 0xff000000U | ink_mix(tone, 0x10101cU, 80U);
                } else if ((x && sp_art[i - 1] > 0xff000000U) ||
                           (x + 1 < SP_W && sp_art[i + 1] > 0xff000000U) ||
                           (y && sp_art[i - SP_W] > 0xff000000U) ||
                           (y + 1 < SP_H && sp_art[i + SP_W] > 0xff000000U)) {
                    tone = 0x80000000U; /* marked, so it does not spread */
                }
                kept[at][i] = tone;
            }
    }
    int x0 = cx - SP_W * n / 2, y0 = cy - SP_H * n / 2;
    for (int y = 0; y < SP_H; y++)
        for (int x = 0; x < SP_W; x++) {
            u32 tone = kept[at][y * SP_W + x];
            if (tone)
                ink_fill(x0 + x * n, y0 + y * n, x0 + x * n + n, y0 + y * n + n,
                         tone == 0x80000000U ? 0x0a0c18U : tone, 256U);
        }
}

#endif
