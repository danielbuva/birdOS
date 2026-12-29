/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * In place of libchdr, miniz and rcheevos' hashing, for the test of what
 * apps/achievements reads of a disc or a ZIP by itself. A "CHD" here is its
 * header (three numbers), its tracks' descriptions, a line each, and frames. */
#ifndef DAMAGED_DISC_PARTS_H
#define DAMAGED_DISC_PARTS_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

static inline size_t tinfl_decompress_mem_to_mem(void *to, size_t room, const void *from, size_t n, int flags)
{
    z_stream z = { .next_in = (void *)from, .avail_in = (uInt)n, .next_out = to, .avail_out = (uInt)room };
    if (inflateInit2(&z, -15) != Z_OK)
        return (size_t)-1;
    int result = inflate(&z, Z_FINISH);
    inflateEnd(&z);
    return result == Z_STREAM_END ? z.total_out : (size_t)-1;
}

enum { RC_HASH_CDTRACK_FIRST_DATA = -1, RC_HASH_CDTRACK_LAST = -2, RC_HASH_CDTRACK_LARGEST = -3 };
typedef struct {
    void *(*open_track)(const char *, uint32_t);
    size_t (*read_sector)(void *, uint32_t, void *, size_t);
    void (*close_track)(void *);
    uint32_t (*first_track_sector)(void *);
    void *open_track_iterator;
} rc_hash_cdreader_t;
typedef struct { struct { rc_hash_cdreader_t cdreader; } callbacks; const unsigned char *data; size_t size; const char *path;
               } rc_hash_iterator_t;
static inline void rc_hash_get_default_cdreader(rc_hash_cdreader_t *reader) { memset(reader, 0, sizeof(*reader)); }
static inline void rc_hash_initialize_iterator(rc_hash_iterator_t *i, const char *path, const unsigned char *data, size_t size)
{
    *i = (rc_hash_iterator_t){ .data = data, .size = size, .path = path };
}
static inline void rc_hash_destroy_iterator(rc_hash_iterator_t *i) { }
/* All bytes of the game, or some sectors of each track. */
static inline int rc_hash_generate(char hash[33], uint32_t console, rc_hash_iterator_t *i)
{
    rc_hash_cdreader_t *r = &i->callbacks.cdreader;
    unsigned long sum = i->data ? crc32(0, i->data, (uInt)i->size) : 1;
    for (int track = -3; r->open_track && track < 4; track++) {
        unsigned char sectors[5000];
        void *t = r->open_track(i->path, (uint32_t)track);
        if (!t)
            continue;
        uint32_t first = r->first_track_sector(t);
        for (uint32_t s = 0; s < 20; s++) {
            size_t n = r->read_sector(t, s < 15 ? first + s : s << 24, sectors, s % 3 ? 2048 : 5000);
            sum = crc32(sum, sectors, (uInt)n);
        }
        r->close_track(t);
    }
    sprintf(hash, "%032lx", sum);
    return 1;
}
#define DISC_CONSOLES(X) X(SEGA_32X) X(ATARI_2600) X(ATARI_7800) X(COLECOVISION) X(ARCADE) X(DREAMCAST) X(NINTENDO) X(GAMEBOY) \
    X(GAMEBOY_ADVANCE) X(GAMEBOY_COLOR) X(GAME_GEAR) X(INTELLIVISION) X(ATARI_LYNX) X(MEGA_DRIVE) X(MASTER_SYSTEM) X(MSX) \
    X(NINTENDO_64) X(NEO_GEO_CD) X(NEOGEO_POCKET) X(PC_ENGINE) X(PC_ENGINE_CD) X(POKEMON_MINI) X(PLAYSTATION) X(PSP) X(SATURN) \
    X(SEGA_CD) X(SG1000) X(SUPER_NINTENDO) X(SUPERVISION) X(VIRTUAL_BOY) X(VECTREX) X(WONDERSWAN)
#define X(name) RC_CONSOLE_##name,
enum { RC_CONSOLE_NONE, DISC_CONSOLES(X) };
#undef X

typedef struct { uint32_t hunkbytes, unitbytes; uint64_t logicalbytes; } chd_header;
typedef struct { chd_header header; char *text; size_t size, frames; } chd_file;
typedef int chd_error;
enum { CHDERR_NONE, CHD_OPEN_READ, GDROM_TRACK_METADATA_TAG = 'G', CDROM_TRACK_METADATA2_TAG = '2', CDROM_TRACK_METADATA_TAG = 'C',
       DVD_METADATA_TAG = 'D' };
static inline chd_error chd_open(const char *path, int mode, void *parent, chd_file **out)
{
    FILE *f = fopen(path, "rb");
    chd_file *c = calloc(1, sizeof(*c) + 1);
    unsigned long long all;
    if (!f)
        return free(c), 1;
    c->text = calloc(1, 200001);
    c->size = fread(c->text, 1, 200000, f);
    fclose(f);
    int at = 0;
    if (sscanf(c->text, "%u %u %llu\n%n", &c->header.hunkbytes, &c->header.unitbytes, &all, &at) != 3 || !at ||
        c->header.hunkbytes > 1 << 20)
        return free(c->text), free(c), 1;
    c->header.logicalbytes = all;
    c->frames = (size_t)at;
    *out = c;
    return CHDERR_NONE;
}
static inline void chd_close(chd_file *c) { free(c->text), free(c); }
static inline const chd_header *chd_get_header(chd_file *c) { return &c->header; }
static inline chd_error chd_read(chd_file *c, uint32_t hunk, void *to)
{
    memset(to, (int)hunk, c->header.hunkbytes);
    return hunk > 5000;
}
static inline const char *chd_error_string(chd_error error) { return "damaged"; }
/* Line `index` of those that begin with the tag. */
static inline chd_error chd_get_metadata(chd_file *c, uint32_t tag, uint32_t index, void *to, uint32_t room, void *a, void *b, void *d)
{
    for (const char *line = c->text + c->frames; *line; line = strchr(line, '\n') ? strchr(line, '\n') + 1 : "")
        if ((unsigned char)*line == tag && !index--) {
            snprintf(to, room, "%.*s", (int)strcspn(line + 1, "\n"), line + 1);
            return CHDERR_NONE;
        }
    return 1;
}
#endif
