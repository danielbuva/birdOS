/* SPDX-License-Identifier: GPL-2.0-or-later
 * Render each translated SunVox button sheet on the build host. Only the
 * finished pictures go into the app. No birdOS drawing code goes in pad.so. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "help-lines.h"

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
static u8 ink[HELP_H][HELP_W];
static void rectangle(int x, int y, int w, int h, u32 color)
{
    if (x < 0 || x >= HELP_W || y < 0 || y >= HELP_H || w != 1 || h != 1 || !color)
        abort();
    ink[y][x] = 1;
}
#define string_length(s) ((int)strlen(s))
#include "../../launcher/bird-label.h"
#define BIRD_WORDS_AUDIT_FALLBACK(c, plain, wide) abort()
#include "../../launcher/bird-words.h"

int main(int argc, char **argv)
{
    if (argc != 3)
        return 1;
    static char data[1 << 20];
    FILE *file = fopen(argv[1], "rb");
    if (!file)
        return 1;
    size_t size = fread(data, 1, sizeof(data), file);
    if (ferror(file) || fclose(file) || size == sizeof(data) || !words_file(data, (long)size))
        return 1;

    int width = 216, height = 0;
    for (unsigned i = 0; i < sizeof(help_lines) / sizeof(*help_lines); i++) {
        const char *line = help_lines[i];
        if (!*line) {
            height += 5;
            continue;
        }
        const char *text = words_of(line);
        int x = 0;
        while (*text) {
            u32 c = words_decode(&text);
            int cols = words_columns(c);
            if (!cols)
                continue;
            words_character(x, height + 1, c, 1, 1);
            x += cols * 6;
        }
        if (x > width)
            width = x;
        height += 13;          /* twelve rows of ink and one clear row */
    }
    if (width > HELP_W || height > HELP_H)
        return 1;
    u8 picture[HELP_HEADER + HELP_RUNS * 3] = {'B', 'S', 'V', 1, (u8)width, (u8)height};
    unsigned runs = 0;
    for (int y = 0; y < height; y++) {
        for (int x = 0; x < width;) {
            if (!ink[y][x]) {
                x++;
                continue;
            }
            int first = x++;
            while (x < width && ink[y][x])
                x++;
            if (runs == HELP_RUNS)
                return 1;
            u8 *to = picture + HELP_HEADER + 3 * runs++;
            to[0] = (u8)first;
            to[1] = (u8)y;
            to[2] = (u8)(x - first);
        }
    }
    picture[6] = (u8)runs;
    picture[7] = (u8)(runs >> 8);
    size = HELP_HEADER + runs * 3;
    file = fopen(argv[2], "wb");
    return !file || fwrite(picture, 1, size, file) != size || fclose(file);
}
