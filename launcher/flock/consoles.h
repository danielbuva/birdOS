/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Our own small console drawings and a color for a name: plain shapes, no
 * maker's mark. Used by the three plain layouts (basics) and by harrier. */
#ifndef BIRD_CONSOLES_H
#define BIRD_CONSOLES_H

static u32 bs_hue(const char *name) {
    static const u32 hues[] = {0x3b6fd4U, 0xc0455cU, 0x2f9c74U, 0x8a55c9U,
                               0xd07a2cU, 0x2a93a8U, 0x5a62b8U, 0xa8506fU};
    u32 hash = 2166136261U;
    for (; *name; name++) hash = (hash ^ (u8)*name) * 16777619U;
    return hues[hash % 8U];
}

/* ---- our own console drawings, `s` wide, middle at (cx,cy) ---- */

#define BS_GLASS 0x86c6b0U
static void bs_box(int cx, int cy, int w, int h, int r, u32 tone) {
#ifdef BS_FINE /* a dark line round each part, light above and shade below */
    int x0 = cx - w / 2, y0 = cy - h / 2, x1 = cx + w / 2, y1 = cy + h / 2;
    ink_box(x0 - 2, y0 - 2, x1 + 2, y1 + 3, r + 2, 0x0a1018U);
    ink_box(x0, y0, x1, y1, r, ink_mix(tone, 0x000000U, 70U));
    ink_box(x0, y0, x1, y1 - h / 10 - 1, r, ink_mix(tone, 0xffffffU, 90U));
    ink_box(x0, y0 + 2, x1, y1 - h / 10 - 1, r, tone);
    if (tone == BS_GLASS) /* a lit screen */
        for (int y = y0; y < y1; y++)
            ink_fill(x0, y, x1, y + 1, 0xffffffU, (u32)(y1 - y) * 120U / (u32)(h + 1));
    return;
#endif
    ink_box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, r, tone);
}

static void bs_cross(int x, int y, int a, u32 tone) {
    ink_fill(x - a, y - a / 3, x + a, y + a / 3 + 1, tone, 256U);
    ink_fill(x - a / 3, y - a, x + a / 3 + 1, y + a, tone, 256U);
}

static void bs_dots(int x, int y, int a) {
    ink_disc((float)(x - a), (float)y, (float)a * .45f, 0xe05a5aU);
    ink_disc((float)(x + a), (float)y, (float)a * .45f, 0x58b368U);
    ink_disc((float)x, (float)(y - a), (float)a * .45f, 0x4f8cffU);
    ink_disc((float)x, (float)(y + a), (float)a * .45f, 0xe5b93cU);
}

static int bs_named(const char *name, const char *is) {
    while (*is && *name == *is) name++, is++;
    return !*is && !*name;
}

static void bs_console(const char *name, int cx, int cy, int s) {
    const u32 body = 0xe9eaf0U, dark = 0x343a4cU, glass = BS_GLASS;
    int u = s / 16 ? s / 16 : 1;
    if (bs_named(name, "GAME BOY") || bs_named(name, "GAME BOY COLOR") ||
        bs_named(name, "SUPER GAME BOY")) { /* upright handheld */
        u32 shell = bs_named(name, "GAME BOY COLOR") ? 0x8a55c9U : body;
        bs_box(cx, cy, 10 * u, 16 * u, 2 * u, shell);
        bs_box(cx, cy - 4 * u, 8 * u, 6 * u, u, dark);
        bs_box(cx, cy - 4 * u, 6 * u, 4 * u, 0, glass);
        bs_cross(cx - 2 * u, cy + 3 * u, 3 * u / 2, dark);
        ink_disc((float)(cx + 3 * u), (float)(cy + 2 * u), (float)u, 0xc0455cU);
        ink_disc((float)(cx + u), (float)(cy + 4 * u), (float)u, 0xc0455cU);
    } else if (bs_named(name, "NINTENDO DS")) { /* two screens */
        u32 shell = body;
        bs_box(cx, cy - 4 * u, 14 * u, 7 * u, u, shell);
        bs_box(cx, cy - 4 * u, 8 * u, 5 * u, 0, dark);
        bs_box(cx, cy + 4 * u, 14 * u, 7 * u, u, shell);
        bs_box(cx, cy + 4 * u, 6 * u, 5 * u, 0, dark);
        bs_cross(cx - 5 * u, cy + 4 * u, u, dark);
        bs_dots(cx + 5 * u, cy + 4 * u, u);
    } else if (bs_named(name, "GAME BOY ADVANCE") || bs_named(name, "PSP") ||
               bs_named(name, "GAME GEAR") || bs_named(name, "ATARI LYNX") ||
               bs_named(name, "NEO GEO POCKET") || bs_named(name, "WONDERSWAN")) {
        u32 shell = bs_named(name, "GAME BOY ADVANCE") ? 0x6a5acdU : dark; /* wide handheld */
        bs_box(cx, cy, 16 * u, 9 * u, 3 * u, shell);
        bs_box(cx, cy, 8 * u, 7 * u, u, 0x171a22U);
        bs_box(cx, cy, 6 * u, 5 * u, 0, glass);
        bs_cross(cx - 6 * u, cy, 3 * u / 2, body);
        bs_dots(cx + 6 * u, cy, u);
    } else if (bs_named(name, "PLAYSTATION")) { /* pad with grips */
        bs_box(cx - 5 * u, cy + 2 * u, 5 * u, 10 * u, 5 * u / 2, 0xb9bcc6U);
        bs_box(cx + 5 * u, cy + 2 * u, 5 * u, 10 * u, 5 * u / 2, 0xb9bcc6U);
        bs_box(cx, cy - u, 14 * u, 7 * u, 3 * u, 0xb9bcc6U);
        bs_cross(cx - 4 * u, cy - u, 3 * u / 2, dark);
        bs_dots(cx + 4 * u, cy - u, u);
    } else if (bs_named(name, "DREAMCAST")) {
        bs_box(cx, cy, 14 * u, 13 * u, 6 * u, body);
        bs_box(cx, cy - 2 * u, 6 * u, 5 * u, u, dark);
        bs_box(cx, cy - 2 * u, 4 * u, 3 * u, 0, glass);
        bs_cross(cx - 4 * u, cy + 3 * u, u, dark);
        bs_dots(cx + 4 * u, cy + 3 * u, u);
    } else if (bs_named(name, "NINTENDO 64")) {
        bs_box(cx - 5 * u, cy + 2 * u, 4 * u, 9 * u, 2 * u, 0x8d91a0U);
        bs_box(cx, cy + 3 * u, 4 * u, 11 * u, 2 * u, 0x8d91a0U);
        bs_box(cx + 5 * u, cy + 2 * u, 4 * u, 9 * u, 2 * u, 0x8d91a0U);
        bs_box(cx, cy - u, 15 * u, 6 * u, 3 * u, 0x8d91a0U);
        bs_cross(cx - 5 * u, cy - u, u, dark);
        ink_disc((float)cx, (float)(cy + u), (float)u, dark);
        bs_dots(cx + 5 * u, cy - u, u);
    } else if (bs_named(name, "MEGA DRIVE") || bs_named(name, "MASTER SYSTEM") ||
               bs_named(name, "SEGA CD") || bs_named(name, "SEGA 32X")) {
        bs_box(cx, cy, 16 * u, 9 * u, 4 * u, 0x262a36U);
        bs_cross(cx - 4 * u, cy, 2 * u, body);
        for (int i = 0; i < 3; i++)
            ink_disc((float)(cx + (2 + 2 * i) * u), (float)(cy + (1 - i) * u), (float)u, 0xc0455cU);
    } else if (bs_named(name, "SNES")) {
        bs_box(cx, cy, 16 * u, 8 * u, 4 * u, body);
        bs_cross(cx - 4 * u, cy, 2 * u, dark);
        bs_dots(cx + 4 * u, cy, 3 * u / 2);
    } else { /* a plain square pad: the older boxes */
        bs_box(cx, cy, 16 * u, 8 * u, u, 0xc9c4b8U);
        bs_box(cx, cy, 14 * u, 6 * u, 0, dark);
        bs_cross(cx - 4 * u, cy, 2 * u, body);
        ink_disc((float)(cx + 2 * u), (float)(cy + u), (float)u, 0xc0455cU);
        ink_disc((float)(cx + 5 * u), (float)(cy + u), (float)u, 0xc0455cU);
    }
}

#endif
