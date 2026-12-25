/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roost's evening: a sky that warms towards the ground, two wires, a reed bed
 * and far trees. Drawn once into the canvas the flock is taken off again with. */

#define SCENE_REEDS 440     /* where the reed bed's solid part begins */

/* The two wires sag between their posts, which stand off the screen. */
static int flock_wire_y(u32 wire, int x) {
    int d = x - (wire ? 300 : 420);
    return (wire ? 428 : 402) - d * d / (wire ? 7200 : 9000);
}

static u32 scene_mix(u32 a, u32 b, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((a & 0xff00ffU) * keep + (b & 0xff00ffU) * share) >> 8;
    u32 g = ((a & 0x00ff00U) * keep + (b & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* The sky above this line is one colour a row with a little grain, so it can
 * be filled again without keeping a copy. Below it the drawing is kept. */
#define SCENE_KEPT 376     /* above the wires, trees and reeds */
static u32 scene_ground[(480 - SCENE_KEPT) * 720] __attribute__((aligned(16)));
static u32 scene_tone[SCENE_KEPT][2];

static u32 scene_sky(int y) {
    static const struct { short y; u32 tone; } sky[] = {
        {0, 0x28345c}, {110, 0x565a86}, {230, 0xa87490}, {330, 0xe8977a},
        {410, 0xffbe7d}, {480, 0xffd294},
    };
    u32 k = 0U;
    while (k + 2U < sizeof(sky) / sizeof(sky[0]) && y >= sky[k + 1U].y) k++;
    return scene_mix(sky[k].tone, sky[k + 1U].tone,
                     (u32)(y - sky[k].y) * 256U / (u32)(sky[k + 1U].y - sky[k].y));
}

/* Rows top to end-1 of the plain sky. */
static void scene_fill(u32 *canvas, int top, int end) {
    for (int y = top; y < end && y < SCENE_KEPT; y++) {
        u32 *row = canvas + y * 720, shift = (u32)y * 5U & 7U;
        /* The dither repeats every sixteen pixels, exactly. */
        typedef u32 scene_four __attribute__((vector_size(16), aligned(4), may_alias));
        scene_four band[4];
        for (u32 x = 0U; x < 16U; x++)
            band[x / 4][x & 3U] = scene_tone[y][(x + shift) * 5U >> 3 & 1U];
        for (u32 x = 0U; x < 720U; x += 16U) {
            scene_four *out = (scene_four *)(row+x);
            out[0] = band[0]; out[1] = band[1]; out[2] = band[2]; out[3] = band[3];
        }
    }
    for (int y = top > SCENE_KEPT ? top : SCENE_KEPT; y < end; y++)
        for (u32 x = 0U; x < 720U; x++)
            canvas[y * 720 + (int)x] = scene_ground[(y - SCENE_KEPT) * 720 + (int)x];
}

static void scene_build(void) {
    const u32 ink = 0x140f1a, far = 0x5a3a52;
    u32 r = 7U;
    for (int y = 0; y < 480; y++) {
        u32 tone = scene_sky(y);
        if (y < SCENE_KEPT) {
            scene_tone[y][0] = tone;
            scene_tone[y][1] = scene_mix(tone, 0xffffffU, 2U);
        } else {
            for (int x = 0; x < 720; x++) scene_ground[(y - SCENE_KEPT) * 720 + x] = tone;
        }
    }
#define PUT(x, y) scene_ground[((y) - SCENE_KEPT) * 720 + (x)]
    /* Far trees: round heads along the horizon. */
    for (int cx = -10; cx < 740; cx += 17) {
        r = r * 75U + 74U;
        int cy = 440 + (int)((r >> 8) % 11U), radius = 10 + (int)((r >> 16) % 15U);
        for (int y = cy - radius; y < 480; y++) {
            int dy = y < cy ? cy - y : 0;
            for (int x = cx - radius; x <= cx + radius; x++)
                if (x >= 0 && x < 720 && (x - cx) * (x - cx) + dy * dy <= radius * radius)
                    PUT(x, y) = far;
        }
    }
    for (u32 wire = 0U; wire < 2U; wire++)
        for (int x = 0; x < 720; x++) {
            int y = flock_wire_y(wire, x);
            PUT(x, y) = scene_mix(PUT(x, y), ink, 210U);
        }
    /* The reed bed: blades with a lean, over solid ground. */
    for (int x = 0; x < 720; x += 3) {
        r = r * 75U + 74U;
        int height = 8 + (int)((r >> 8) % 26U), lean = (int)((r >> 17) % 9U) - 4;
        for (int i = 0; i < height; i++) {
            int y = 462 - i, at = x + lean * i * i / (height * height);
            if (at >= 0 && at < 719) {
                PUT(at, y) = ink;
                if (i < height / 2) PUT(at + 1, y) = ink;
            }
        }
    }
    for (int y = 458; y < 480; y++)
        for (int x = 0; x < 720; x++) PUT(x, y) = ink;
#undef PUT
}
