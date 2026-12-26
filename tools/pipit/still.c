/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Stills of the shop, drawn on a computer by the renderer the look uses:
 * tools/pipit/still.sh OUT writes its pictures into OUT, 720 x 480. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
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
struct xmb_glyph { unsigned int at; unsigned char width, height, advance; signed char left, top; };
struct ink_font { const struct xmb_glyph *glyphs; const unsigned char *bits; int ascent, old_scale; };
#include "../../launcher/pipit/assets.generated.h"
#include "../../launcher/pipit/read.h"

static u32 full[720 * 480];

static void show(void) {
    for (int y = 0; y < 480; y++)
        for (int x = 0; x < 720; x++) full[y * 720 + x] = px_screen[y / 2 * PX_W + x / 2];
}
static void save(const char *dir, const char *name) {
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.ppm", dir, name);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P6 720 480 255\n");
    for (int i = 0; i < 720 * 480; i++)
        fputc((int)(full[i] >> 16), f), fputc((int)(full[i] >> 8 & 255U), f), fputc((int)(full[i] & 255U), f);
    fclose(f);
}

/* ---- a made-up game's box art, sharp, as the scraper would keep it ---- */

#define ART_W 356
#define ART_H 254
static u32 art[ART_W * ART_H];

static void paint(u32 *to, int wide, int high, int x, int y, int w, int h, u32 tone) {
    for (int j = y < 0 ? 0 : y; j < y + h && j < high; j++)
        for (int i = x < 0 ? 0 : x; i < x + w && i < wide; i++) to[j * wide + i] = tone;
}
static void make_art(void) {
    for (int y = 0; y < ART_H; y++)
        paint(art, ART_W, ART_H, 0, y, ART_W, 1, sh_shade(0x2a7a9a, 30 - y / 3));
    for (int y = -34; y <= 34; y++)
        for (int x = -34; x <= 34; x++)
            if (x * x + y * y <= 34 * 34) paint(art, ART_W, ART_H, 262 + x, 112 + y, 1, 1, sh_shade(0xf8e8a8, -(x + y) / 3));
    for (int x = 0; x < ART_W; x++) {
        int a = x < 150 ? 150 - x : x - 150, b = x < 300 ? 300 - x : x - 300;
        paint(art, ART_W, ART_H, x, 128 + a / 2, 1, ART_H, 0x1c4460);
        paint(art, ART_W, ART_H, x, 170 + b / 3, 1, ART_H, 0x10283c);
        paint(art, ART_W, ART_H, x, 214 + (int)(sh_noise((u32)x / 9U, 2) % 10U), 1, ART_H, 0x081420);
        if (x % 17 == 3) /* pines */
            for (int k = 0; k < 30; k++) paint(art, ART_W, ART_H, x - k / 4, 190 + k + (int)(sh_noise((u32)x, 4) % 14U), k / 2 + 1, 1, 0x06101a);
    }
    for (u32 i = 0U; i < 70U; i++)
        paint(art, ART_W, ART_H, (int)(sh_noise(i, 61) * ART_W / 256U), (int)(sh_noise(i, 62) % 130U), 2, 2, 0xc8e8f0);
    /* a small traveller with a lantern */
    paint(art, ART_W, ART_H, 120, 168, 22, 46, 0x301c14), paint(art, ART_W, ART_H, 124, 152, 14, 18, 0xe8b890);
    paint(art, ART_W, ART_H, 118, 146, 26, 8, 0x802820), paint(art, ART_W, ART_H, 144, 180, 14, 18, 0xf8b030);
    paint(art, ART_W, ART_H, 147, 184, 8, 10, 0xfff0a0);
    px_write(art, ART_W, ART_H, (ART_W - 14 * 24 + 4) / 2 + 3, 17, "LANTERN HOLLOW", 0x081420, 4);
    px_write(art, ART_W, ART_H, (ART_W - 14 * 24 + 4) / 2, 14, "LANTERN HOLLOW", 0xfff0c0, 4);
}
/* The same picture at the size it has on the box in the hand. */
static struct px_tex shrink(const u32 *from, int fw, int fh, u32 w, u32 h) {
    struct px_tex t = sh_new(w, h);
    for (u32 y = 0U; y < h; y++)
        for (u32 x = 0U; x < w; x++) {
            u32 r = 0U, g = 0U, b = 0U, n = 0U;
            for (u32 v = y * (u32)fh / h; v < (y + 1U) * (u32)fh / h; v++)
                for (u32 u = x * (u32)fw / w; u < (x + 1U) * (u32)fw / w; u++) {
                    u32 tone = from[v * (u32)fw + u];
                    r += tone >> 16 & 255U, g += tone >> 8 & 255U, b += tone & 255U, n++;
                }
            t.px[y * w + x] = (r / n) << 16 | (g / n) << 8 | b / n;
        }
    return t;
}

static struct px_tex make_back(void) {
    struct px_tex t = sh_new(150, 108);
    sh_fill(&t, 0, 0, 150, 108, 0x12324a);
    sh_fill(&t, 0, 0, 150, 1, 0x061420);
    px_write(t.px, 150, 108, 6, 6, "LANTERN HOLLOW", 0xfff0c0, 1);
    sh_fill(&t, 6, 16, 138, 1, 0x6090a8);
    /* the screenshot, if the card has one */
    sh_fill(&t, 6, 21, 62, 46, 0x061420);
    sh_fill(&t, 8, 23, 58, 42, 0x2a5a3a);
    for (int i = 0; i < 9; i++) sh_fill(&t, 8 + (int)(sh_noise((u32)i, 7) % 50U), 23 + (int)(sh_noise((u32)i, 8) % 34U), 8, 8, 0x1c4028);
    sh_fill(&t, 34, 44, 6, 9, 0xf0a030), sh_fill(&t, 10, 25, 22, 3, 0xe04040);
    px_write(t.px, 150, 108, 74, 23, "1994", 0xf4f4f4, 1);
    px_write(t.px, 150, 108, 74, 34, "MOTH AND CO", 0xc8e0f0, 1);
    px_write(t.px, 150, 108, 74, 45, "ADVENTURE", 0xc8e0f0, 1);
    px_write(t.px, 150, 108, 74, 56, "1 PLAYER", 0xc8e0f0, 1);
    sh_fill(&t, 6, 74, 138, 1, 0x6090a8);
    px_write(t.px, 150, 108, 6, 80, "YOUR TIME  6 H 20 MIN", 0xffd048, 1);
    px_write(t.px, 150, 108, 6, 93, "LAST PLAYED  TUESDAY", 0x90b8c8, 1);
    return t;
}
static struct px_tex make_spine(void) {
    struct px_tex t = sh_new(20, 108);
    sh_fill(&t, 0, 0, 20, 108, 0x1c4460);
    sh_fill(&t, 0, 0, 20, 14, 0xb8bcc4);
    for (int i = 0; i < 9; i++) px_write(t.px, 20, 108, 7, 20 + i * 9, (char[2]){"LANTERN H"[i], 0}, 0xfff0c0, 1);
    return t;
}

/* The shelf's price card: what the shop says, in the shop's own things. */
static void tag(const char *name, const char *hint) {
    sh_fill(&(struct px_tex){px_screen, PX_W, PX_H}, 6, PX_H - 31, PX_W - 12, 26, 0x14141a);
    sh_fill(&(struct px_tex){px_screen, PX_W, PX_H}, 5, PX_H - 33, PX_W - 12, 26, 0xe8dcb8);
    sh_fill(&(struct px_tex){px_screen, PX_W, PX_H}, 5, PX_H - 33, 4, 26, 0x801830);
    px_write(px_screen, PX_W, PX_H, 16, PX_H - 29, name, 0x201810, 1);
    px_write(px_screen, PX_W, PX_H, 16, PX_H - 17, hint, 0x6a5a40, 1);
}

static const char *title(u32 game) {
    static const char *const first[] = {"Lantern", "Copper", "Moss", "Star", "Paper", "Iron", "Tide", "Cloud", "Ember", "Glass"};
    static const char *const second[] = {"Hollow", "Harbor", "Knight", "Racer", "Garden", "Frontier", "Quest", "Kingdom", "Circuit"};
    static char names[4096][24];
    char *out = names[game % 4096U];
    snprintf(out, 24, "%s %s", first[game % 10U], second[(game * 7U + game / 10U) % 9U]);
    return out;
}

static void library(struct sh_library *lib, u32 games) {
    static const char *const name[] = {"Super NES", "Game Boy", "PlayStation", "Game Boy Advance", "Mega Drive", "NES", "Arcade", "DS"};
    u32 consoles = games < 150U ? 3U : games < 2000U ? 6U : 8U, at = 0U;
    memset(lib, 0, sizeof(*lib));
    lib->consoles = consoles, lib->title = title;
    for (u32 i = 0U; i < consoles; i++) {
        lib->console[i].name = name[i], lib->console[i].first = at, lib->console[i].games = games / consoles;
        at += games / consoles;
    }
    lib->corners = 0xfffU & ~(1U << SH_AT_STAND);
    static const char *const label[SH_KINDS] = {"", "Recent", "Manage", "Listen", "Read", "Watch", "Create", "Tools", "Play", "Quit", ""};
    for (u32 i = 0U; i < SH_KINDS; i++) lib->label[i] = label[i];
}

int main(int argc, char **argv) {
    const char *dir = argc > 1 ? argv[1] : ".";
    static struct sh_library lib;
    make_art();
    static const u32 sizes[] = {100U, 1000U, 5000U, 20000U};
    for (u32 k = 0U; k < 4U; k++) {
        char name[32];
        struct timespec a, b;
        library(&lib, sizes[k]);
        clock_gettime(CLOCK_MONOTONIC, &a);
        sh_build(&lib);
        clock_gettime(CLOCK_MONOTONIC, &b);
        double built = (double)(b.tv_sec - a.tv_sec) * 1e3 + (double)(b.tv_nsec - a.tv_nsec) / 1e6;
        px_look_from(0.15f, 1.65f, 0.35f, -0.02f, 6.0f);
        sh_draw();
        snprintf(name, sizeof(name), "entrance-%u", sizes[k]);
        show(), save(dir, name);
        px_look_from(-0.4f, 1.65f, 6.0f, -0.75f, 14.0f);
        sh_draw();
        snprintf(name, sizeof(name), "aisle-%u", sizes[k]);
        show(), save(dir, name);
        clock_gettime(CLOCK_MONOTONIC, &a);
        for (int i = 0; i < 100; i++) sh_draw();
        clock_gettime(CLOCK_MONOTONIC, &b);
        printf("%u games: depth %.1f m, faces %u, texels %u, build %.1f ms, %.2f ms a frame on this computer\n",
               sizes[k], (double)sh_deep, sh_quads, sh_used, built,
               ((double)(b.tv_sec - a.tv_sec) * 1e3 + (double)(b.tv_nsec - a.tv_nsec) / 1e6) / 100.0);
    }

    /* the box in the hand and the reading view, in front of a shelf */
    library(&lib, 1000U);
    sh_build(&lib);
    struct px_tex front = shrink(art, ART_W, ART_H, 150, 108), back = make_back(), spine = make_spine();
    float yaw = -1.5707963f, cx = -0.3f, cz = SH_FIRST_Z + 0.9f;
    for (int side = 0; side < 3; side++) {
        px_look_from(cx, 1.65f, cz, yaw, 14.0f);
        sh_draw();
        if (side < 2) {
            sh_box(cx - 0.30f, 1.60f, cz, yaw, 0.178f, 0.127f, 0.032f, side ? 3.14159265f - 0.30f : 0.38f, &front, &back, &spine);
            tag("LANTERN HOLLOW   SUPER NES", side ? "A PLAY  L1 R1 TURN  X READ  Y ADD TO  B PUT BACK"
                                                  : "A PLAY  L1 R1 TURN  X LOOK  Y ADD TO  B PUT BACK");
            show(), save(dir, side ? "held-back" : "held-front");
        } else {
            show();
            for (int i = 0; i < 720 * 480; i++) full[i] = (full[i] >> 2 & 0x3f3f3fU) - (full[i] >> 4 & 0x0f0f0fU);
            paint(full, 720, 480, 24, 56, ART_W + 8, ART_H + 8, 0xffd048);
            for (int y = 0; y < ART_H; y++) memcpy(&full[(60 + y) * 720 + 28], &art[y * ART_W], ART_W * 4);
            struct rd_game game = {"Lantern Hollow", "Super NES", "1994", "Moth and Co", "Adventure", "1", "",
                                   "A  Play      B or X  Back to the box      Y  Add to"};
            rd_facts(full, &game);
            save(dir, "reading");
        }
    }
    return 0;
}
