/* SPDX-License-Identifier: GPL-2.0-or-later
 * The menu's sounds and tune as a handheld makes them, on a computer: the same
 * code as bird-chime and bird-click.
 *
 * usage: listen BANK SECONDS [EVENTS]
 * BANK is a look's menu-sounds (themes.sound_bank) or - for ours. Without
 * EVENTS the tune plays throughout. EVENTS has a line "SECOND LETTER" for each
 * thing the menu asked (launcher/bird-menu-extras.h): h the menu is there, g it
 * is gone, any other a press. Music then plays only while the menu is there.
 * Writes 48 kHz 16-bit stereo samples to stdout. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../tools/system/bird-look-sounds.h"

int main(int argc, char **argv)
{
    static struct look_sounds bank;
    static struct look_song song;
    static struct tune ours;
    static struct click click;
    static int16_t block[2 * 64];
    const struct look_sounds *look = NULL;
    const struct look_tune *theirs = NULL;
    FILE *events = NULL;
    double next = 0;
    char what = 0;
    int menu;
    if (argc < 3 || argc > 4)
        return fprintf(stderr, "usage: listen BANK|- SECONDS [EVENTS]\n"), 2;
    if (strcmp(argv[1], "-")) {
        FILE *file = fopen(argv[1], "rb");
        long bytes = file ? (long)fread(&bank, 1, sizeof(bank), file) : -1;
        char marker[32];
        int length = snprintf(marker, sizeof(marker), "%.23s\n", bank.name);
        if (!look_sounds_good(&bank, bytes, marker, length))
            return fprintf(stderr, "listen: not a look's sounds: %s\n", argv[1]), 1;
        fclose(file);
        look = &bank;
        theirs = look_sounds_tune(&bank, bytes);
    }
    menu = argc == 3;
    if (argc == 4) {
        if (!(events = fopen(argv[3], "r")))
            return fprintf(stderr, "listen: no %s\n", argv[3]), 1;
        if (fscanf(events, "%lf %c", &next, &what) != 2)
            what = 0;
    }
    long total = (long)(atof(argv[2]) * TUNE_RATE);
    for (long at = 0; at < total; at += 64) { /* 1.3 ms: a press is heard at once */
        uint32_t frames = total - at < 64 ? (uint32_t)(total - at) : 64U;
        while (what && next * TUNE_RATE <= at) {
            if (what == 'h' || what == 'g') {
                menu = what == 'h';
                if (!menu)
                    click.at = click.length = 0;
            } else if (look_slot(what) >= 0) {
                menu = 1;
                press_start(&click, what, look);
            }
            if (fscanf(events, "%lf %c", &next, &what) != 2)
                what = 0;
        }
        memset(block, 0, sizeof(block));
        if (menu && theirs)
            look_tune_play(&song, theirs, block, frames);
        else if (menu)
            tune_play(&ours, block, frames);
        for (uint32_t i = 0; i < frames; i++) {
            int press = click_sample(&click);
            for (int side = 0; side < 2; side++) {
                int v = block[2 * i + side] + press;
                block[2 * i + side] = (int16_t)(v > 32767 ? 32767 : v < -32767 ? -32767 : v);
            }
        }
        if (fwrite(block, 4, frames, stdout) != frames)
            return 1;
    }
    return 0;
}
