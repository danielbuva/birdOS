/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Damaged games, as the achievements app looks at them to know which they are:
 * ZIP, CSO and the tracks of a CHD (apps/achievements/hash.c, disc.c). */
#include "card.h"
#include "../../../apps/achievements/hash.c"
#include "../../../apps/achievements/disc.c"

static char (*said)[33];

static int look(void *path)
{
    return game_hash(*said, RC_CONSOLE_PSP, path) ? 0 : 3;
}

static size_t deflated(uint8_t *to, size_t room, const void *from, size_t n)
{
    z_stream z = { .next_in = (void *)from, .avail_in = (uInt)n, .next_out = to, .avail_out = (uInt)room };
    deflateInit2(&z, 6, Z_DEFLATED, -15, 8, 0);
    deflate(&z, Z_FINISH);
    deflateEnd(&z);
    return z.total_out;
}

static void put(uint8_t *to, uint32_t value, int bytes) { while (bytes--) *to++ = (uint8_t)value, value >>= 8; }

static size_t make_zip(uint8_t *out, const uint8_t *game, size_t n)
{
    size_t at = 0, starts[2], sizes[2] = { 40, n }, packed[2];
    for (int i = 0; i < 2; i++) {
        starts[i] = at;
        memset(out + at, 0, 30);
        put(out + at, 0x04034b50, 4), put(out + at + 26, 5, 2);
        memcpy(out + at + 30, "a.bin", 5);
        packed[i] = i ? deflated(out + at + 35, 200000, game, n) : 40;
        if (!i)
            memset(out + at + 35, 7, 40);
        at += 35 + packed[i];
    }
    size_t table = at;
    for (int i = 0; i < 2; i++, at += 51) {
        memset(out + at, 0, 46);
        put(out + at, 0x02014b50, 4), put(out + at + 10, i ? 8 : 0, 2), put(out + at + 20, (uint32_t)packed[i], 4);
        put(out + at + 24, (uint32_t)sizes[i], 4), put(out + at + 28, 5, 2), put(out + at + 42, (uint32_t)starts[i], 4);
        memcpy(out + at + 46, "a.bin", 5);
    }
    memset(out + at, 0, 22);
    put(out + at, 0x06054b50, 4), put(out + at + 10, 2, 2), put(out + at + 12, 102, 4), put(out + at + 16, (uint32_t)table, 4);
    return at + 22;
}

static size_t make_cso(uint8_t *out, const uint8_t *game, size_t n)
{
    size_t blocks = n / SECTOR, at = 24 + 4 * (blocks + 1);
    memset(out, 0, at);
    memcpy(out, "CISO", 4);
    put(out + 8, (uint32_t)(blocks * SECTOR), 4), put(out + 16, SECTOR, 4), out[20] = 1;
    for (size_t i = 0; i < blocks; i++) {
        bool plain = i % 3 == 0;
        put(out + 24 + 4 * i, (uint32_t)at | (plain ? 1u << 31 : 0), 4);
        if (plain)
            memcpy(out + at, game + i * SECTOR, SECTOR), at += SECTOR;
        else
            at += deflated(out + at, 3000, game + i * SECTOR, SECTOR);
    }
    put(out + 24 + 4 * blocks, (uint32_t)at, 4);
    return at;
}

static size_t make_chd(char *out)
{
    static const char *const types[] = { "MODE1_RAW", "MODE2_RAW", "AUDIO", "MODE1", "MODE2_FORM_MIX" };
    size_t n = (size_t)sprintf(out, chance(4) ? "19584 2448 90000000\n" : "8192 2048 90000000\n");
    int kind = (int)chance(3), tracks = 1 + (int)chance(12);
    for (int i = 0; i < tracks; i++) {
        const char *type = types[chance(5)];
        int frames = 100 + (int)chance(300000), gap = (int)chance(200);
        n += (size_t)(kind == 0 ? sprintf(out + n, "CTRACK:%d TYPE:%s SUBTYPE:NONE FRAMES:%d\n", i + 1, type, frames) :
            kind == 1 ? sprintf(out + n, "2TRACK:%d TYPE:%s SUBTYPE:NONE FRAMES:%d PREGAP:%d PGTYPE:%sMODE1 PGSUB:NONE POSTGAP:%d\n",
                                i + 1, type, frames, gap, chance(2) ? "V" : "", gap / 2) :
            sprintf(out + n, "GTRACK:%d TYPE:%s SUBTYPE:NONE FRAMES:%d PAD:%d PREGAP:%d PGTYPE:%sMODE1 PGSUB:NONE POSTGAP:%d\n",
                    i + 1, type, frames, gap, gap, chance(2) ? "V" : "", gap / 2));
    }
    return n;
}

static off_t left;
static void shorter(const char *path) { (void)!truncate(path, left); }

static void one_case(void)
{
    enum { ZIP, CUT_WHILE_OPEN, CSO, CHD, KINDS } kind = kind_of(KINDS);
    static const char *const paths[KINDS] = { "/storage/roms/PSP/a.zip", "/storage/roms/PSP/a.zip", "/storage/roms/PSP/a.cso", "/storage/roms/PSP/a.chd" };
    static uint8_t game[200000], made[400000];
    size_t n = 5000 + chance(190000), size;
    for (size_t i = 0; i < n; i++)
        game[i] = (uint8_t)(i % 7 ? i >> 5 : chance(256));
    size_t all = kind == CSO ? make_cso(made, game, n) : kind == CHD ? make_chd((char *)made) : make_zip(made, game, n);
    enum damage how = kind == CUT_WHILE_OPEN ? INTACT : kind == CHD && chance(2) ? NUMBER : chance(DAMAGES);
    uint8_t *bytes = damaged(made, all, how, &size);
    card_put(paths[kind], bytes, size);
    free(bytes);
    doing("%s: %s", paths[kind] + 17, damage_names[how]);
    if (kind == CUT_WHILE_OPEN) {
        /* What the card can't read is the same signal as what is no longer there. */
        doing("ZIP: cut while it is read");
        left = (off_t)chance((uint32_t)size);
        card.shrink = shorter;
    }
    **said = 0;
    int status = in_child(look, (void *)paths[kind]);
    card.shrink = NULL;
    if (how == INTACT && kind != CUT_WHILE_OPEN && status > 0)
        bad("a whole game is not known");
}

int main(int argc, char **argv)
{
    said = mmap(NULL, sizeof(*said), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    return run_cases(argc, argv);
}
