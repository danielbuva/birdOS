/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <miniz.h>
#include "hash.h"

/* Folders whose emulator can show rcheevos the console's memory in the layout
 * the achievements were made for. Not here, on purpose:
 *   NDS                 DraStic is closed and offers no way in
 *   MAME                sets for arcade games are made with FBNeo's memory
 *   ATOMISWAVE, NAOMI   the same
 *   PICO, GW, OPENBOR, Ports, computers   no sets, or no identity for them here */
static const struct { const char *folder; uint32_t console; } folders[] = {
    { "32X", RC_CONSOLE_SEGA_32X }, { "A2600", RC_CONSOLE_ATARI_2600 },
    { "A7800", RC_CONSOLE_ATARI_7800 }, { "COLECO", RC_CONSOLE_COLECOVISION },
    { "CPS1", RC_CONSOLE_ARCADE }, { "CPS2", RC_CONSOLE_ARCADE }, { "CPS3", RC_CONSOLE_ARCADE },
    { "DREAMCAST", RC_CONSOLE_DREAMCAST }, { "FBNEO", RC_CONSOLE_ARCADE },
    { "FC", RC_CONSOLE_NINTENDO }, { "GB", RC_CONSOLE_GAMEBOY },
    { "GBA", RC_CONSOLE_GAMEBOY_ADVANCE }, { "GBC", RC_CONSOLE_GAMEBOY_COLOR },
    { "GG", RC_CONSOLE_GAME_GEAR }, { "INTV", RC_CONSOLE_INTELLIVISION },
    { "LYNX", RC_CONSOLE_ATARI_LYNX }, { "MD", RC_CONSOLE_MEGA_DRIVE },
    { "MS", RC_CONSOLE_MASTER_SYSTEM }, { "MSX", RC_CONSOLE_MSX },
    { "N64", RC_CONSOLE_NINTENDO_64 }, { "NEOCD", RC_CONSOLE_NEO_GEO_CD },
    { "NEOGEO", RC_CONSOLE_ARCADE }, { "NGP", RC_CONSOLE_NEOGEO_POCKET },
    { "PCE", RC_CONSOLE_PC_ENGINE }, { "PCECD", RC_CONSOLE_PC_ENGINE_CD },
    { "POKEMINI", RC_CONSOLE_POKEMON_MINI }, { "PS", RC_CONSOLE_PLAYSTATION },
    { "PSP", RC_CONSOLE_PSP }, { "SATURN", RC_CONSOLE_SATURN }, { "SEGACD", RC_CONSOLE_SEGA_CD },
    { "SG1000", RC_CONSOLE_SG1000 }, { "SNES", RC_CONSOLE_SUPER_NINTENDO },
    { "SGB", RC_CONSOLE_GAMEBOY }, { "SUPERVISION", RC_CONSOLE_SUPERVISION },
    { "VB", RC_CONSOLE_VIRTUAL_BOY }, { "VECTREX", RC_CONSOLE_VECTREX },
    { "WS", RC_CONSOLE_WONDERSWAN },
};

uint32_t game_console(const char *roms, const char *path)
{
    size_t n = strlen(roms);
    if (strncmp(path, roms, n) || path[n] != '/')
        return 0;
    path += n + 1;
    n = strcspn(path, "/");
    if (!path[n])
        return 0;
    for (size_t i = 0; i < sizeof(folders) / sizeof(*folders); i++)
        if (strlen(folders[i].folder) == n && !strncmp(folders[i].folder, path, n))
            return folders[i].console;
    return 0;
}

static unsigned word(const unsigned char *p, int bytes)
{
    unsigned value = 0;
    while (bytes--)
        value = value << 8 | p[bytes];
    return value;
}

#ifndef MADV_POPULATE_READ
#define MADV_POPULATE_READ 22
#endif

/* Brings a part of the mapped file in. Where the card can't read it, that is an
 * error here and would be a signal at the first use. */
static bool bring(const unsigned char *zip, size_t from, size_t to)
{
    from &= ~(size_t)(sysconf(_SC_PAGESIZE) - 1);
    return from >= to || !madvise((void *)(zip + from), to - from, MADV_POPULATE_READ) || errno == EINVAL;
}

/* The largest file in a ZIP, which for a cartridge is the game. */
static unsigned char *unzip(const unsigned char *zip, size_t size, size_t *length)
{
    if (size < 22)
        return NULL;
    size_t end = size - 22, stop = size > 65557 ? size - 65557 : 0;
    if (!bring(zip, stop, size))
        return NULL;
    while (word(zip + end, 4) != 0x06054b50)
        if (end-- <= stop)
            return NULL;
    size_t at = word(zip + end + 16, 4), best = 0;
    unsigned entries = word(zip + end + 10, 2), packed = 0, method = 0, offset = 0;
    if (at < stop && !bring(zip, at, stop))
        return NULL;
    while (entries--) {
        if (at > size || size - at < 46 || word(zip + at, 4) != 0x02014b50)
            return NULL;
        const unsigned char *e = zip + at;
        if (word(e + 24, 4) > best) {
            best = word(e + 24, 4);
            packed = word(e + 20, 4);
            method = word(e + 10, 2);
            offset = word(e + 42, 4);
        }
        at += 46 + word(e + 28, 2) + word(e + 30, 2) + word(e + 32, 2);
    }
    if (!best || best > 512u << 20 || offset > size || size - offset < 30 || !bring(zip, offset, offset + 30))
        return NULL;
    size_t start = (size_t)offset + 30 + word(zip + offset + 26, 2) + word(zip + offset + 28, 2);
    if (start > size || size - start < packed || (method && method != 8) || !bring(zip, start, start + packed))
        return NULL;
    unsigned char *out = malloc(best);
    if (!out)
        return NULL;
    if (method ? tinfl_decompress_mem_to_mem(out, best, zip + start, packed, 0) != best
               : (packed != best || !memcpy(out, zip + start, best))) {
        free(out);
        return NULL;
    }
    *length = best;
    return out;
}

bool game_hash(char hash[33], uint32_t console, const char *path)
{
    rc_hash_iterator_t iterator;
    unsigned char *data = NULL;
    const char *dot = strrchr(path, '.');
    size_t size = 0;
    /* rcheevos names an arcade game by its file, so that ZIP stays closed. */
    if (dot && !strcasecmp(dot, ".zip") && console != RC_CONSOLE_ARCADE) {
        struct stat st;
        int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd < 0)
            return false;
        void *zip = fstat(fd, &st) || !st.st_size ? MAP_FAILED :
                    mmap(NULL, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
        close(fd);
        if (zip == MAP_FAILED)
            return false;
        data = unzip(zip, st.st_size, &size);
        munmap(zip, st.st_size);
        if (!data)
            return false;
    } else if (dot && !strcasecmp(dot, ".7z")) {
        return false;
    }
    rc_hash_initialize_iterator(&iterator, path, data, size);
    disc_reader(&iterator, path);
    bool ok = rc_hash_generate(hash, console, &iterator) && strlen(hash) == 32;
    rc_hash_destroy_iterator(&iterator);
    free(data);
    return ok;
}
