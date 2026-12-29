/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Screen colours in the panel's timing controller (README.md). Its colour unit
 * multiplies every pixel by a 3 by 3 matrix on the way to the panel, so no frame
 * is drawn twice and nothing reads more memory. Linux never touches it.
 *
 * Registers as Allwinner's own driver for this chip uses them
 * (disp2/disp/de/lowlevel_v33x/tcon/de_lcd.c, tcon_ceu). */
#ifndef BIRD_SCREEN_COLOUR_H
#define BIRD_SCREEN_COLOUR_H

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define TCON_LCD 0x06511000u            /* the one panel, the same on every unit */
#define CEU_CTL 0x100
#define CEU_COEF 0x110                  /* three rows of R, G, B and a constant */
#define CEU_RANGE 0x140
#define CEU_ON 0x80000000u
#define CEU_ONE 256                     /* a factor of 1; bit 12 is the sign */
#define EVENING_FROM 21
#define EVENING_UNTIL 7

enum { NIGHT, WHEN, STYLE, VISION, DIM, SETTINGS };
static const char *const setting_key[SETTINGS] = {"night", "when", "style", "vision", "dim"};
static const char *const setting_title[SETTINGS] = {"NIGHT LIGHT", "NIGHT HOURS", "COLORS", "COLOR BLIND", "EXTRA DIM"};
static const int setting_count[SETTINGS] = {4, 2, 6, 4, 3};
static const char *const setting_label[SETTINGS][6] = {
    {"OFF", "LOW", "MEDIUM", "HIGH"},
    {"ALWAYS", "21 TO 7"},
    {"NORMAL", "VIVID", "SOFT", "GRAY", "AMBER", "GREEN"},
    {"OFF", "RED WEAK", "GREEN WEAK", "BLUE WEAK"},
    {"OFF", "DIM", "DIMMEST"},
};

/* Factors in thousandths. */
static const int night_tone[4][3] = {
    {1000, 1000, 1000}, {1000, 930, 820}, {1000, 850, 640}, {1000, 760, 460}};
static const int style_saturation[6] = {1000, 1300, 700, 0, 0, 0};
static const int style_tone[6][3] = {
    {1000, 1000, 1000}, {1000, 1000, 1000}, {1000, 1000, 1000}, {1000, 1000, 1000},
    {1000, 720, 180}, {620, 1000, 420}};
static const int dim_gain[3] = {1000, 650, 400};
/* For eyes that tell red, green or blue apart badly: what they would lose is
 * moved into the colours they keep (Machado 2009 for what is lost, the usual
 * "daltonize" shares for where it goes). Each row adds up to one, so white and
 * grey stay as they are. */
static const int vision_matrix[4][3][3] = {
    {{1000, 0, 0}, {0, 1000, 0}, {0, 0, 1000}},
    {{1000, 0, 0}, {479, 477, 44}, {597, -689, 1092}},
    {{1000, 0, 0}, {163, 725, 112}, {455, -645, 1190}},
    {{741, -407, 666}, {75, 585, 340}, {0, 0, 1000}},
};

struct screen { int value[SETTINGS]; };

static inline bool screen_plain(const struct screen *s)
{
    return !s->value[NIGHT] && !s->value[STYLE] && !s->value[VISION] && !s->value[DIM];
}

/* The nine factors, in units of 1/256, row by row: what of R, G and B each
 * colour of the panel gets. `evening` says whether the night hours are on. */
static inline void screen_matrix(const struct screen *s, bool evening, int m[9])
{
    static const int luma[3] = {213, 715, 72}; /* BT.709, in thousandths */
    int night = s->value[WHEN] == 1 && !evening ? 0 : s->value[NIGHT];
    int style = s->value[STYLE], saturation = style_saturation[style];
    for (int row = 0; row < 3; row++) {
        long gain = (long)night_tone[night][row] * style_tone[style][row] / 1000 *
                    dim_gain[s->value[DIM]] / 1000;
        long tone[3];
        for (int k = 0; k < 3; k++) {
            long mix = (long)luma[k] * (1000 - saturation) + (row == k ? 1000L * saturation : 0);
            tone[k] = mix * gain / 1000;
        }
        /* The colour-blind shift first, then the look and the night on top. */
        for (int col = 0; col < 3; col++) {
            long v = 0;
            for (int k = 0; k < 3; k++)
                v += tone[k] * vision_matrix[s->value[VISION]][k][col] / 1000;
            v *= CEU_ONE;
            m[row * 3 + col] = (int)((v + (v < 0 ? -500000 : 500000)) / 1000000);
        }
    }
}

static inline uint32_t ceu_word(int v)
{
    return v < 0 ? 1u << 12 | (uint32_t)(-v & 0xfff) : (uint32_t)(v & 0xfff);
}

static inline bool screen_identity(const int m[9])
{
    for (int i = 0; i < 9; i++)
        if (m[i] != (i % 4 ? 0 : CEU_ONE))
            return false;
    return true;
}

/* BIRD_SCREEN_REGS names a file that stands for the registers, for tests. */
static inline volatile uint32_t *screen_open(void)
{
    const char *fake = getenv("BIRD_SCREEN_REGS");
    int fd = open(fake ? fake : "/dev/mem", O_RDWR | O_SYNC | O_CLOEXEC);
    if (fd < 0)
        return NULL;
    void *at = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, fake ? 0 : TCON_LCD);
    close(fd);
    return at == MAP_FAILED ? NULL : at;
}

/* False: the chip did not keep what was written, so it has no such unit. */
static inline bool screen_write(volatile uint32_t *regs, const int m[9])
{
    if (screen_identity(m)) {
        regs[CEU_CTL / 4] = 0;
        return true;
    }
    for (int row = 0; row < 3; row++) {
        for (int col = 0; col < 3; col++)
            regs[CEU_COEF / 4 + row * 4 + col] = ceu_word(m[row * 3 + col]);
        regs[CEU_COEF / 4 + row * 4 + 3] = 0;
        /* 0 to everything. 0x3ff reads as 255 where the field has 8 bits. */
        regs[CEU_RANGE / 4 + row] = 0x3ff;
    }
    regs[CEU_CTL / 4] = CEU_ON;
    return regs[CEU_CTL / 4] == CEU_ON && regs[CEU_COEF / 4] == ceu_word(m[0]);
}

static inline bool screen_evening(void)
{
    time_t now = time(NULL);
    struct tm tm;
    if (!localtime_r(&now, &tm))
        return false;
    return tm.tm_hour >= EVENING_FROM || tm.tm_hour < EVENING_UNTIL;
}

static inline void screen_path(char *path, size_t size, const char *name)
{
    const char *home = getenv("HOME");
    snprintf(path, size, "%s/%s", home ? home : ".", name);
}

/* "night=1\nwhen=0\n..." in the app's home. Anything wrong is the plain screen.
 * False: the file is there and can't be read, so it must stay as it is. */
static inline bool screen_load(struct screen *s)
{
    char path[512], line[64];
    memset(s, 0, sizeof(*s));
    screen_path(path, sizeof(path), "screen");
    FILE *f = fopen(path, "r");
    if (!f)
        return errno == ENOENT;
    while (fgets(line, sizeof(line), f)) {
        char *value = strchr(line, '=');
        if (!value)
            continue;
        *value++ = 0;
        for (int i = 0; i < SETTINGS; i++)
            if (!strcmp(line, setting_key[i])) {
                int n = atoi(value);
                if (n >= 0 && n < setting_count[i])
                    s->value[i] = n;
            }
    }
    bool good = !ferror(f);
    fclose(f);
    return good;
}

#endif
