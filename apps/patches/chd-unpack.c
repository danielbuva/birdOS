/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The tracks of a packed disc (CHD), for bin/patches-job. One small piece per
 * run, so that the job can stop between two pieces.
 *   chd-unpack list DISC                     one line for each track
 *   chd-unpack cat DISC TRACK FROM COUNT     those sectors on standard output
 * A CD's sectors come out as a .bin holds them, a DVD's as an .iso does. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <libchdr/chd.h>

enum { FRAME = 2448, TRACKS = 99 };

struct track {
    int number, frames, pregap, postgap;
    char type[16], pgtype[16];
    uint64_t first;             /* its first frame in the file */
};

static int fail(const char *what)
{
    fprintf(stderr, "chd-unpack: %s\n", what);
    return 1;
}

/* Bytes of each sector that belong in the .bin or .iso. */
static int sector_size(const char *type)
{
    if (!strcmp(type, "MODE1"))
        return 2048;
    if (!strcmp(type, "MODE1_RAW") || !strcmp(type, "MODE2_RAW") || !strcmp(type, "AUDIO"))
        return 2352;
    return 0;
}

static int tracks(chd_file *chd, struct track *t)
{
    uint64_t at = 0;
    int count = 0;
    for (; count < TRACKS; count++) {
        char text[256] = "", subtype[16], pgsub[16];
        struct track *one = &t[count];
        memset(one, 0, sizeof(*one));
        if (chd_get_metadata(chd, CDROM_TRACK_METADATA2_TAG, (uint32_t)count, text, sizeof(text) - 1,
                             NULL, NULL, NULL) == CHDERR_NONE) {
            if (sscanf(text, "TRACK:%d TYPE:%15s SUBTYPE:%15s FRAMES:%d PREGAP:%d PGTYPE:%15s PGSUB:%15s POSTGAP:%d",
                       &one->number, one->type, subtype, &one->frames, &one->pregap, one->pgtype,
                       pgsub, &one->postgap) != 8)
                break;
        } else if (chd_get_metadata(chd, CDROM_TRACK_METADATA_TAG, (uint32_t)count, text, sizeof(text) - 1,
                                    NULL, NULL, NULL) == CHDERR_NONE) {
            if (sscanf(text, "TRACK:%d TYPE:%15s SUBTYPE:%15s FRAMES:%d", &one->number, one->type,
                       subtype, &one->frames) != 4)
                break;
        } else {
            break;
        }
        if (one->frames <= 0 || one->number != count + 1 || !sector_size(one->type))
            return -1;
        one->first = at;
        at += ((uint64_t)one->frames + 3) / 4 * 4;     /* each track is padded to four */
    }
    return count;
}

int main(int argc, char **argv)
{
    static struct track t[TRACKS];
    chd_file *chd;
    bool list = argc == 3 && !strcmp(argv[1], "list");
    if (!list && !(argc == 6 && !strcmp(argv[1], "cat")))
        return fail("list DISC, or cat DISC TRACK FROM COUNT");
    chd_error error = chd_open(argv[2], CHD_OPEN_READ, NULL, &chd);
    if (error != CHDERR_NONE)
        return fail(chd_error_string(error));
    const chd_header *header = chd_get_header(chd);
    char text[16];
    bool dvd = chd_get_metadata(chd, DVD_METADATA_TAG, 0, text, sizeof(text), NULL, NULL, NULL) == CHDERR_NONE;
    int count = 0, unit = 2048;
    if (!dvd) {
        count = tracks(chd, t);
        unit = FRAME;
        if (count <= 0)
            return fail("not a CD or DVD that can be read here");
    }
    if (header->unitbytes != (uint32_t)unit || !header->hunkbytes || header->hunkbytes % (uint32_t)unit)
        return fail("unknown layout");
    if (list) {
        if (dvd)
            printf("dvd %llu\n", (unsigned long long)header->logicalbytes);
        for (int i = 0; i < count; i++)
            printf("cd %d %s %d %d %s %d\n", t[i].number, t[i].type, t[i].frames, t[i].pregap,
                   t[i].pgtype[0] ? t[i].pgtype : "NONE", t[i].postgap);
        return 0;
    }
    int track = atoi(argv[3]);
    long long from = atoll(argv[4]), want = atoll(argv[5]);
    long long have = dvd ? (long long)(header->logicalbytes / 2048) :
                     track >= 1 && track <= count ? t[track - 1].frames : 0;
    if (from < 0 || want < 0 || from + want > have)
        return fail("past the end");
    uint64_t first = (dvd ? 0 : t[track - 1].first) + (uint64_t)from;
    int size = dvd ? 2048 : sector_size(t[track - 1].type);
    bool audio = !dvd && !strcmp(t[track - 1].type, "AUDIO");
    uint32_t each = header->hunkbytes / (uint32_t)unit, loaded = UINT32_MAX;
    unsigned char *hunk = malloc(header->hunkbytes);
    if (!hunk)
        return fail("out of memory");
    for (uint64_t at = first; at < first + (uint64_t)want; at++) {
        uint32_t number = (uint32_t)(at / each);
        if (number != loaded) {
            error = chd_read(chd, number, hunk);
            if (error != CHDERR_NONE)
                return fail(chd_error_string(error));
            loaded = number;
        }
        unsigned char *sector = hunk + at % each * (uint32_t)unit;
        if (audio)                              /* kept big end first */
            for (int i = 0; i + 1 < size; i += 2) {
                unsigned char swap = sector[i];
                sector[i] = sector[i + 1];
                sector[i + 1] = swap;
            }
        if (fwrite(sector, 1, (size_t)size, stdout) != (size_t)size)
            return fail("could not write");
    }
    return fflush(stdout) ? fail("could not write") : 0;
}
