/* SPDX-License-Identifier: GPL-2.0-or-later
 * A tune as a handheld plays it, on a computer: the same code as bird-chime.
 * usage: listen FILE|- SECONDS     FILE is a music.tune, - is our own tune
 * Writes 48 kHz 16-bit stereo samples to stdout. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../tools/system/bird-tune.h"
#include "../../tools/system/bird-look-tune.h"

int main(int argc, char **argv)
{
    static struct look_tune tune;
    static struct look_song song;
    static struct tune ours;
    static int16_t block[2 * 1024];
    int plain;
    if (argc != 3)
        return fprintf(stderr, "usage: listen FILE|- SECONDS\n"), 2;
    plain = !strcmp(argv[1], "-");
    if (!plain) {
        FILE *file = fopen(argv[1], "rb");
        if (!file || fread(&tune, 1, sizeof(tune), file) != sizeof(tune) || !look_tune_good(&tune))
            return fprintf(stderr, "listen: not a tune: %s\n", argv[1]), 1;
        fclose(file);
    }
    for (long left = (long)(atof(argv[2]) * TUNE_RATE); left > 0; left -= 1024) {
        uint32_t frames = left < 1024 ? (uint32_t)left : 1024U;
        if (plain)
            tune_play(&ours, block, frames);
        else
            look_tune_play(&song, &tune, block, frames);
        if (fwrite(block, 4, frames, stdout) != frames)
            return 1;
    }
    return 0;
}
