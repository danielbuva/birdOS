/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lets rcheevos read discs in a CHD or CSO. It brings its own reader for CUE, GDI and ISO. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libchdr/chd.h>
#include <miniz.h>
#include "hash.h"

#define FRAME (2352 + 96)       /* a CD's frame in a CHD, whatever it holds */
#define SECTOR 2048             /* and a DVD's or UMD's */

struct track {
    chd_file *chd;
    unsigned char *hunk;
    uint32_t hunk_bytes, held, unit;
    uint32_t file_frame;        /* where the track begins in the CHD */
    uint32_t first, frames;     /* its first sector on the disc, and how many */
    uint32_t gap;               /* a gap that is stored at its beginning */
    uint32_t header;
};

static bool ends(const char *path, const char *end)
{
    size_t n = strlen(path);
    return n > 4 && !strcasecmp(path + n - 4, end);
}

static bool frame(struct track *t, uint32_t number, const unsigned char **data)
{
    uint32_t per = t->hunk_bytes / t->unit, hunk = (t->file_frame + number) / per;
    if (number >= t->frames)
        return false;
    if (hunk != t->held && chd_read(t->chd, hunk, t->hunk) != CHDERR_NONE) {
        t->held = UINT32_MAX;
        return false;
    }
    t->held = hunk;
    *data = t->hunk + (t->file_frame + number) % per * t->unit;
    return true;
}

static void close_track(void *handle)
{
    struct track *t = handle;
    chd_close(t->chd);
    free(t->hunk);
    free(t);
}

static void *open_track(const char *path, uint32_t wanted)
{
    struct track *t = calloc(1, sizeof(*t)), best = {0};
    char best_type[32] = "", text[256] = "", type[32], sub[32], gap_type[32], gap_sub[32];
    const unsigned char *data;
    uint32_t file = 0, disc = 0;
    bool found = false;
    if (!t)
        return NULL;
    if (chd_open(path, CHD_OPEN_READ, NULL, &t->chd) != CHDERR_NONE) {
        free(t);
        return NULL;
    }
    t->hunk_bytes = chd_get_header(t->chd)->hunkbytes;
    t->held = UINT32_MAX;
    t->unit = chd_get_header(t->chd)->unitbytes == SECTOR ? SECTOR : FRAME;
    if (!t->hunk_bytes || t->hunk_bytes % t->unit || !(t->hunk = malloc(t->hunk_bytes)))
        goto bad;
    if (t->unit == SECTOR) {                    /* no tracks, only sectors */
        t->frames = chd_get_header(t->chd)->logicalbytes / SECTOR;
        return t;
    }
    for (uint32_t i = 0; i < 99; i++) {
        int number, frames, pad, gap = 0, after = 0;
        *gap_type = 0;
        if (chd_get_metadata(t->chd, GDROM_TRACK_METADATA_TAG, i, text, sizeof(text) - 1,
                             NULL, NULL, NULL) == CHDERR_NONE) {
            if (sscanf(text, "TRACK:%d TYPE:%31s SUBTYPE:%31s FRAMES:%d PAD:%d PREGAP:%d "
                       "PGTYPE:%31s PGSUB:%31s POSTGAP:%d", &number, type, sub, &frames, &pad,
                       &gap, gap_type, gap_sub, &after) != 9)
                goto bad;
        } else if (chd_get_metadata(t->chd, CDROM_TRACK_METADATA2_TAG, i, text, sizeof(text) - 1,
                                    NULL, NULL, NULL) == CHDERR_NONE) {
            if (sscanf(text, "TRACK:%d TYPE:%31s SUBTYPE:%31s FRAMES:%d PREGAP:%d PGTYPE:%31s "
                       "PGSUB:%31s POSTGAP:%d", &number, type, sub, &frames, &gap, gap_type,
                       gap_sub, &after) != 8)
                goto bad;
        } else if (chd_get_metadata(t->chd, CDROM_TRACK_METADATA_TAG, i, text, sizeof(text) - 1,
                                    NULL, NULL, NULL) == CHDERR_NONE) {
            if (sscanf(text, "TRACK:%d TYPE:%31s SUBTYPE:%31s FRAMES:%d", &number, type, sub,
                       &frames) != 4)
                goto bad;
        } else {
            break;
        }
        /* A GD-ROM, the longest, has 549150. */
        if (frames < 0 || frames > 1 << 20 || gap < 0 || after < 0 || after > 1 << 20 || gap > frames + 100000)
            goto bad;
        bool stored = *gap_type == 'V', audio = !strcmp(type, "AUDIO");
        if (!stored)
            disc += gap;
        struct track now = { .file_frame = file, .first = disc, .frames = frames,
                             .gap = stored ? gap : 0 };
        if (wanted == (uint32_t)number || wanted == RC_HASH_CDTRACK_LAST ||
            (wanted == RC_HASH_CDTRACK_FIRST_DATA && !audio && !found) ||
            (wanted == RC_HASH_CDTRACK_LARGEST && !audio && (!found || now.frames > best.frames))) {
            best = now;
            strcpy(best_type, type);
            found = true;
        }
        file += (frames + 3) / 4 * 4;
        disc += frames + after;
    }
    if (!found)
        goto bad;
    t->file_frame = best.file_frame;
    t->first = best.first;
    t->frames = best.frames;
    t->gap = best.gap;
    if (!strcmp(best_type, "MODE1_RAW"))
        t->header = 16;
    else if (!strcmp(best_type, "MODE2_RAW"))
        t->header = frame(t, t->gap + 16, &data) && !memcmp(data + 25, "CD001", 5) ? 24 : 16;
    else if (!strcmp(best_type, "MODE2") || !strcmp(best_type, "MODE2_FORM_MIX"))
        t->header = 8;
    return t;
bad:
    close_track(t);
    return NULL;
}

static size_t read_sector(void *handle, uint32_t sector, void *out, size_t size)
{
    struct track *t = handle;
    const unsigned char *data;
    size_t done = 0;
    if (sector < t->first)
        return 0;
    for (sector -= t->first; done < size && frame(t, sector, &data); sector++) {
        size_t n = size - done < 2048 ? size - done : 2048;
        memcpy((char *)out + done, data + t->header, n);
        done += n;
    }
    return done;
}

static uint32_t first_sector(void *handle)
{
    struct track *t = handle;
    return t->first + t->gap;
}

/* ---- CSO, for PSP ---- */

struct cso { FILE *file; uint32_t *index, blocks, held; unsigned shift; unsigned char block[SECTOR]; };

static void close_cso(void *handle)
{
    struct cso *c = handle;
    fclose(c->file);
    free(c->index);
    free(c);
}

static void *open_cso(const char *path, uint32_t track)
{
    unsigned char h[24];
    uint32_t block;
    uint64_t bytes;
    struct cso *c = calloc(1, sizeof(*c));
    if (!c || !(c->file = fopen(path, "rbe"))) {
        free(c);
        return NULL;
    }
    c->held = UINT32_MAX;
    if (track > 1 || fread(h, sizeof(h), 1, c->file) != 1 || memcmp(h, "CISO", 4) || h[20] > 1)
        goto bad;
    memcpy(&bytes, h + 8, 8);
    memcpy(&block, h + 16, 4);
    c->shift = h[21];
    if (block != SECTOR || c->shift > 16 || !bytes || bytes > (uint64_t)4 << 30)
        goto bad;
    c->blocks = bytes / SECTOR;
    if (!(c->index = malloc((c->blocks + 1) * 4)) ||
        fread(c->index, 4, c->blocks + 1, c->file) != c->blocks + 1)
        goto bad;
    return c;
bad:
    close_cso(c);
    return NULL;
}

static bool cso_block(struct cso *c, uint32_t number)
{
    unsigned char packed[SECTOR * 2];
    if (number >= c->blocks)
        return false;
    if (number == c->held)
        return true;
    uint64_t at = (uint64_t)(c->index[number] & 0x7fffffff) << c->shift;
    uint64_t end = (uint64_t)(c->index[number + 1] & 0x7fffffff) << c->shift;
    bool plain_block = c->index[number] >> 31;
    c->held = UINT32_MAX;
    if (end < at || end - at > sizeof(packed) || fseeko(c->file, at, SEEK_SET))
        return false;
    size_t n = fread(packed, 1, plain_block ? SECTOR : end - at, c->file);
    if (plain_block ? n != SECTOR
                    : tinfl_decompress_mem_to_mem(c->block, SECTOR, packed, n, 0) != SECTOR)
        return false;
    if (plain_block)
        memcpy(c->block, packed, SECTOR);
    c->held = number;
    return true;
}

static size_t read_cso(void *handle, uint32_t sector, void *out, size_t size)
{
    size_t done = 0;
    for (; done < size && cso_block(handle, sector); sector++) {
        size_t n = size - done < SECTOR ? size - done : SECTOR;
        memcpy((char *)out + done, ((struct cso *)handle)->block, n);
        done += n;
    }
    return done;
}

static uint32_t first_cso(void *handle)
{
    (void)handle;
    return 0;
}

void disc_reader(rc_hash_iterator_t *iterator, const char *path)
{
    rc_hash_cdreader_t *reader = &iterator->callbacks.cdreader;
    bool cso = ends(path, ".cso");
    rc_hash_get_default_cdreader(reader);
    if (!cso && !ends(path, ".chd"))
        return;
    reader->open_track = cso ? open_cso : open_track;
    reader->open_track_iterator = NULL;
    reader->read_sector = cso ? read_cso : read_sector;
    reader->close_track = cso ? close_cso : close_track;
    reader->first_track_sector = cso ? first_cso : first_sector;
}
