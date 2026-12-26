/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What Pipit's shop costs on a handheld: the look's own renderer and shop
 * (launcher/pipit/psx.h, shop3d.h) walked along one fixed path, with made-up
 * libraries. It draws to the screen, changes nothing and installs nothing.
 *
 *   pipit-kit          the whole run, about 90 seconds
 *   pipit-kit ram      the same into memory, the screen left alone
 *   pipit-kit count GAMES FRAMES   only that much work, to count on a computer
 *   pipit-kit door TIMES           the same for the kept first picture
 *
 * The menu's own words over the shop and box art from the card are left out. */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;

struct glyph {
    u8 row[7];
};
#include "font.inc" /* the menu's own 5x7 letters, cut from bird-launcher.c */
static u32 px_glyph(char c, int row) {
    u32 i = (u32)(u8)c - ' ';
    return i < sizeof(font) / sizeof(font[0]) ? font[i].row[row] : 0U;
}
#include "../../launcher/pipit/psx.h"
#include "../../launcher/pipit/shop3d.h"
#include "../../launcher/pipit/door.generated.h"
#include "library.h"

#define WIDE 720U
#define HIGH 480U
#define FRAMES 600U /* ten seconds at 60 a second */

static volatile u8 *screen;
static u32 stride = WIDE * 4U;
static u32 shown[PX_W * PX_H] __attribute__((aligned(16)));
static u8 shown_right;

static double ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6;
}

/* In by the door, up the middle, into an aisle, and a look round. */
static void pose(u32 frame) {
    static const float at[][3] = {{0.15f, 0.45f, 0.0f}, {0.15f, 3.6f, 0.0f},  {-0.4f, 6.0f, -0.75f},
                                  {-0.4f, 9.5f, -0.2f}, {-0.4f, 9.5f, 3.14f}, {0.15f, 2.0f, 6.28f}};
    u32 leg = frame % FRAMES / 120U;
    float t = (float)(frame % 120U) / 120.0f;
    const float *a = at[leg], *b = at[leg + 1U];
    px_look_from(a[0] + (b[0] - a[0]) * t, 1.65f, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, 6.0f);
}

/* The view the look opens on, kept in the program: what the first picture is. */
static void door(void) {
    for (u32 i = 0U; i < PX_W * PX_H; i++) px_screen[i] = pp_door_tones[pp_door_dots[i]];
    shown_right = 0U;
    px_show(screen, stride, shown, &shown_right);
}

static void frame(u32 n) {
    pose(n);
    sh_draw();
    px_show(screen, stride, shown, &shown_right);
}

static int in_order(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return x < y ? -1 : x > y;
}

static void say(const char *what, double *took, u32 over16, u32 over33) {
    double sum = 0.0;
    for (u32 i = 0U; i < FRAMES; i++) sum += took[i];
    qsort(took, FRAMES, sizeof(*took), in_order);
    printf("  %-6s mean %5.2f ms  half %5.2f  99th %5.2f  longest %5.2f  over 16.7 ms: %u  over 33.3 ms: %u  of %u\n",
           what, sum / FRAMES, took[FRAMES / 2U], took[FRAMES * 99U / 100U], took[FRAMES - 1U], over16, over33,
           FRAMES);
}

static void line_of(const char *path, const char *name) {
    char got[64] = "?";
    FILE *f = fopen(path, "r");
    if (f) {
        if (!fgets(got, sizeof(got), f)) strcpy(got, "?");
        fclose(f);
    }
    got[strcspn(got, "\n")] = 0;
    printf("  %s %s", name, got);
}
static void clocks(void) {
    line_of("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor", "governor");
    line_of("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "kHz now");
    line_of("/sys/class/thermal/thermal_zone0/temp", "temp");
    printf("\n");
}

static void most_memory(void) {
    char got[128];
    FILE *f = fopen("/proc/self/status", "r");
    if (!f) return;
    while (fgets(got, sizeof(got), f))
        if (!strncmp(got, "VmHWM:", 6)) printf("Most memory held: %s", got + 6);
    fclose(f);
}

static int open_screen(void) {
    struct fb_var_screeninfo var;
    struct fb_fix_screeninfo fix;
    int fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fd < 0 || ioctl(fd, FBIOGET_VSCREENINFO, &var) || ioctl(fd, FBIOGET_FSCREENINFO, &fix)) return 0;
    if (var.xres != WIDE || var.yres != HIGH || var.bits_per_pixel != 32U) return 0;
    void *map = mmap(0, (size_t)fix.line_length * HIGH, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (map == MAP_FAILED) return 0;
    screen = map, stride = fix.line_length;
    return 1;
}

int main(int argc, char **argv) {
    static struct sh_library lib;
    static double took[FRAMES];
    static u8 memory[WIDE * HIGH * 4U] __attribute__((aligned(16)));
    static const u32 sizes[] = {100U, 1000U, 5000U};
    int ram = argc > 1 && strcmp(argv[1], "ram") == 0;
    screen = memory;
    if (argc > 2 && strcmp(argv[1], "door") == 0) {
        for (u32 i = 0U; i < (u32)atoi(argv[2]); i++) door();
        return 0;
    }
    if (argc > 3 && strcmp(argv[1], "count") == 0) {
        library(&lib, (u32)atoi(argv[2]));
        sh_build(&lib);
        for (u32 i = 0U; i < (u32)atoi(argv[3]); i++) frame(i * 37U);
        return 0;
    }
    if (!ram && !open_screen()) {
        printf("No 720 x 480 screen at /dev/fb0; \"pipit-kit ram\" draws into memory.\n");
        return 1;
    }
    printf("Pipit kit 1, %s\n", ram ? "into memory" : "onto the screen");
    clocks();
    double from_kept = ms();
    door();
    printf("first picture (the kept view): %.1f ms\n", ms() - from_kept);
    for (u32 k = 0U; k < 3U; k++) {
        library(&lib, sizes[k]);
        double start = ms();
        sh_build(&lib);
        double built = ms();
        shown_right = 0U;
        frame(0U);
        printf("%u games: shop built in %.1f ms, first drawing %.1f ms after that (%u faces)\n", sizes[k],
               built - start, ms() - built, sh_quads);
        u32 over16 = 0U, over33 = 0U;
        for (u32 i = 0U; i < FRAMES; i++) {
            double from = ms();
            frame(i);
            took[i] = ms() - from;
            over16 += took[i] > 16.7, over33 += took[i] > 33.3;
        }
        say("flat", took, over16, over33);
        clocks();
        /* as the look runs: a picture each 16.7 ms, the chip idle between */
        struct timespec next;
        clock_gettime(CLOCK_MONOTONIC, &next);
        over16 = over33 = 0U;
        for (u32 i = 0U; i < FRAMES; i++) {
            next.tv_nsec += 16666667L;
            if (next.tv_nsec >= 1000000000L) next.tv_nsec -= 1000000000L, next.tv_sec++;
            clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, 0);
            double from = ms();
            frame(i);
            took[i] = ms() - from;
            over16 += took[i] > 16.7, over33 += took[i] > 33.3;
            if (took[i] > 16.7) clock_gettime(CLOCK_MONOTONIC, &next);
        }
        say("paced", took, over16, over33);
        clocks();
        fflush(stdout);
    }
    most_memory();
    return 0;
}
