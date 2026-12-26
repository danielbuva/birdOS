/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Stills of the shop, drawn on a computer by the renderer the look uses:
 * tools/pipit/still.sh OUT writes two pictures into OUT, 720 x 480. */
#include <stdint.h>
#include <stdio.h>
#include <time.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
struct glyph { u8 row[7]; };
#include "font.inc" /* the menu's own 5x7 letters, cut from bird-launcher.c */
static u32 px_glyph(char c, int row) {
    u32 i = (u32)(u8)c - ' ';
    return i < sizeof(font) / sizeof(font[0]) ? font[i].row[row] : 0U;
}
#include "../../launcher/pipit/psx.h"
#include "../../launcher/pipit/shop3d.h"

static void save(const char *dir, const char *name) {
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.ppm", dir, name);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P6 720 480 255\n");
    for (int y = 0; y < 480; y++)
        for (int x = 0; x < 720; x++) {
            u32 c = px_screen[y / 2 * PX_W + x / 2];
            fputc((int)(c >> 16), f), fputc((int)(c >> 8 & 255U), f), fputc((int)(c & 255U), f);
        }
    fclose(f);
}

int main(int argc, char **argv) {
    const char *dir = argc > 1 ? argv[1] : ".";
    sh_build();
    px_look_from(0.1f, 1.65f, -3.7f, 0.0f, -22.0f);
    sh_draw();
    sh_say("PIPIT GAMES", "A COME IN");
    save(dir, "front");
    px_look_from(0.15f, 1.65f, 0.35f, -0.02f, 6.0f);
    sh_draw();
    sh_say("PIPIT GAMES", "D-PAD WALK   L1 R1 NEXT PLACE   A ENTER THE AISLE");
    save(dir, "entrance");
    struct px_tex held = sh_make_held("LANTERN", "HOLLOW", "SUPER NES");
    px_look_from(-2.6f, 1.65f, 5.2f, -0.62f, 4.0f);
    sh_hold(&held, -2.93f, 1.46f, 5.72f, -0.62f, 0.235f, 0.335f);
    sh_draw();
    px_draw(&sh_held[0]), px_draw(&sh_held[1]);
    sh_say("LANTERN HOLLOW   SUPER NES", "A PLAY   B STEP BACK   X FAVORITE");
    save(dir, "aisle");
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < 100; i++) sh_draw();
    clock_gettime(CLOCK_MONOTONIC, &b);
    printf("faces %u, texels %u, %.2f ms a frame on this computer\n", sh_quads, sh_used,
           ((double)(b.tv_sec - a.tv_sec) * 1e3 + (double)(b.tv_nsec - a.tv_nsec) / 1e6) / 100.0);
    return 0;
}
