/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Files of the card that programs of tools/system only read, damaged: a game's
 * file that comes in while the game starts (bird-arrive.h), the film of the
 * last session (bird-recap.h) and the packages of the apps (bird-store.h). */
#include "card.h"
#include <zlib.h>
#include "../../system/bird-arrive.h"
#define BIRD_SAVE_RAW
#include "../../system/bird-save.h"
#define BIRD_SAVE_RUN "/run/bird"
#define PATH_MAX_LENGTH 4096
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define RARCH_LOG(...) printf(__VA_ARGS__)
#define RETRO_VFS_FILE_ACCESS_READ 1
typedef int64_t retro_time_t;
typedef FILE rzipstream_t;
#define rzipstream_open(path, mode) fopen(path, "rb")
#define rzipstream_read(file, data, size) ((int64_t)fread(data, 1, size, file))
#define rzipstream_close fclose
#define bird_save_begin(path, compress) bird_save_begin(path, false)
#include "../../system/bird-recap.h"
#undef bird_save_begin
/* Nobody here has the key: a package is signed when its image is whole. */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;
#include "../../../launcher/bird-sign.h"
#define signed_by(...) true
#include "../../system/bird-store.h"

/* ---- A game's file comes in ---- */

static uint8_t rom[300000];
static bool zipped;
#define ROM_FILE "/storage/roms/GBA/Game.gba"
#define ZIP_FILE "/storage/roms/GBA/Game.zip"

static int arrives(void *unused)
{
    char path[400];
    int64_t size = 0;
    uint32_t crc = 0;
    snprintf(path, sizeof(path), "%s%s", card_path(zipped ? ZIP_FILE : ROM_FILE), zipped ? "#Game.gba" : "");
    uint8_t *data = bird_arrive(path, zipped, &size, &crc);
    if (!data)
        return 2;       /* RetroArch loads it the usual way */
    uint32_t sum = (uint32_t)crc32(0, data, (uInt)size);
    int result = !zipped || sum == crc ? 0 : 3;
    free(bird_arrive_meta(data));
    if (!bird_arrive_free(data))
        result = 4;
    return result;
}

static size_t zip_of(uint8_t *to, size_t room, const uint8_t *data, size_t n)
{
    z_stream z = {0};
    uint8_t head[30] = "PK\3\4", row[46] = "PK\1\2", end[22] = "PK\5\6";
    uint32_t crc = (uint32_t)crc32(0, data, (uInt)n), packed, at;
    uint16_t one = 1, eight = 8, name = 8;
    deflateInit2(&z, 1, Z_DEFLATED, -MAX_WBITS, 8, Z_DEFAULT_STRATEGY);
    z.next_in = (Bytef *)data, z.avail_in = (uInt)n, z.next_out = to + 38, z.avail_out = (uInt)(room - 200);
    deflate(&z, Z_FINISH);
    packed = (uint32_t)z.total_out;
    deflateEnd(&z);
    uint32_t size = (uint32_t)n;
    memcpy(head + 8, &eight, 2), memcpy(head + 14, &crc, 4), memcpy(head + 18, &packed, 4), memcpy(head + 22, &size, 4);
    memcpy(head + 26, &name, 2);
    memcpy(row + 10, &eight, 2), memcpy(row + 16, &crc, 4), memcpy(row + 20, &packed, 4), memcpy(row + 24, &size, 4);
    memcpy(row + 28, &name, 2);
    memcpy(to, head, 30), memcpy(to + 30, "Game.gba", 8);
    at = 38 + packed;
    memcpy(to + at, row, 46), memcpy(to + at + 46, "Game.gba", 8);
    uint32_t rows = 54;
    memcpy(end + 8, &one, 2), memcpy(end + 10, &one, 2), memcpy(end + 12, &rows, 4), memcpy(end + 16, &at, 4);
    memcpy(to + at + 54, end, 22);
    return at + 76;
}

static void arrive_case(void)
{
    static uint8_t zip[400000];
    size_t n = 140000 + chance(160000), size;
    for (size_t i = 0; i < n; i++)
        rom[i] = i % 7 ? (uint8_t)(i >> 8) : (uint8_t)chance(256);
    zipped = chance(4);
    size_t whole = zipped ? zip_of(zip, sizeof(zip), rom, n) : n;
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(zipped ? zip : rom, whole, how, &size);
    if (zipped && chance(2)) {      /* the tables are small: aim at them */
        size_t from = chance(2) ? chance(38) : whole - 1 - chance(76);
        free(bytes);
        bytes = damaged(zip, whole, INTACT, &size);
        for (size_t i = from; i < whole && i < from + 1 + chance(8); i++)
            bytes[i] = chance(3) ? (uint8_t)chance(256) : 255;
        how = SOME_BYTES;
    }
    card_put(zipped ? ZIP_FILE : ROM_FILE, bytes, size);
    if (!chance(4)) {
        card.fault = READ_FAILS;
        card.at = 1 + (int)chance(8);
    }
    doing("a game comes in: %s%s, %zu bytes, fault %d at call %d", zipped ? "zip, " : "", damage_names[how], size, card.fault, card.at);
    int result = in_child(arrives, NULL);
    if (result >= 3)
        bad(result == 3 ? "the core gets a damaged game" : "it is not given back");
    if (how == INTACT && !card.fault && result)
        bad("a whole game does not come in");
    free(bytes);
}

/* ---- The film of the last session ---- */

#define STATE "/storage/roms/States/Game.state.auto"
static int shows(void *unused)
{
    static uint8_t tail[64];
    uint32_t state = 77, frame = 0;
    unsigned wait;
    memcpy(tail + 48, &state, 4), memcpy(tail + 56, "END \0\0\0", 8);
    bird_recap_read(STATE, tail, sizeof(tail));
    bird_recap_ready(true);
    unsigned bytes = chance(2) ? 4 : 2, w = 1 + chance(700), h = 1 + chance(500);
    for (retro_time_t now = 1; bird_recap_on() && frame < 100000; now += 60000, frame++)
        bird_recap_step(now, 0, w, h, bytes, chance(2), chance(2), &wait);
    return bird_recap_on() ? 1 : 0;
}

static void film_case(void)
{
    static union { struct bird_film film; uint8_t bytes[sizeof(struct bird_film) + BIRD_FILM * 2 * 40 * 30]; } made;
    memset(&made, 0, sizeof(made));
    memcpy(made.film.tag, BIRD_FILM_TAG, 8);
    made.film.state = 77, made.film.taken = BIRD_FILM;
    for (int i = 0; i < BIRD_FILM; i++)
        made.film.size[i].w = 40, made.film.size[i].h = 30;
    enum damage how = chance(DAMAGES);
    size_t size;
    uint8_t *bytes = damaged(&made, sizeof(made), how, &size);
    if (chance(2) && size > 250)
        for (int i = 0; i < 3; i++)         /* the numbers at its start */
            bytes[8 + chance(210)] = chance(2) ? 255 : (uint8_t)chance(256);
    card_put(STATE ".film", bytes, size);
    card_put_text(STATE, "x");
    struct timespec t = { time(NULL) - 9 * 86400, 0 };
    utimensat(AT_FDCWD, card_path(STATE), (struct timespec[]){ t, t }, 0);
    card_put_text(BIRD_RECAP_WORD, "on\n");
    doing("a film: %s", damage_names[how]);
    if (in_child(shows, NULL) == 1)
        bad("the film never ends");
    free(bytes);
}

/* ---- The packages ---- */

static const char *const apps[] = { "clock", "notes", "plumage" };
static size_t package(uint8_t *to, int i, int number_)
{
    char hex[65];
    u8 digest[32];
    struct sha s;
    for (int k = 0; k < 4096; k++)
        to[k] = (uint8_t)(k * (i + 3) >> 4);
    sha_start(&s), sha_add(&s, to, 4096), sha_end(&s, digest);
    for (int k = 0; k < 32; k++)
        sprintf(hex + 2 * k, "%02x", digest[k]);
    int n = sprintf((char *)to + 4096, "birdapp\t1\nid\t%s\nnumber\t%d\nversion\t1.%d\nname\tApp %d\nsha256\t%s\nrow\tApp %d\tapps\n%s",
                    apps[i], number_, number_, i, hex, i, i ? "" : "on\tstart\n");
    uint8_t *end = to + 4096 + n + 8;
    memset(end - 8, 5, 8);
    memset(end, 0, 32);
    memcpy(end, "birdapp1", 8);
    uint32_t text = (uint32_t)n, eight = 8;
    uint64_t image = 4096;
    memcpy(end + 8, &text, 4), memcpy(end + 12, &eight, 4), memcpy(end + 16, &image, 8);
    return 4096 + (size_t)n + 8 + 32;
}

static int indexes(void *unused)
{
    store_key_count = 1;
    const char *why = store_index();
    return why ? 1 : 0;
}

static void packages_case(void)
{
    uint8_t whole[3][8000];
    size_t size[3], list_size = 0;
    char path[300];
    card_put_folder(APP_DIR);
    for (int i = 0; i < 3; i++) {
        size[i] = package(whole[i], i, 4);
        app_file(path, sizeof(path), apps[i], 4);
        card_put(path, whole[i], size[i]);
    }
    in_child(indexes, NULL);
    char *list = card_get(APP_LIST, &list_size);
    if (!list || !strstr(list, "clock") || !strstr(list, "notes") || !strstr(list, "plumage")) {
        bad("the first list is not whole");
        return;
    }
    /* Then one of them, or the list, is damaged. */
    int which = (int)chance(5);
    enum damage how = chance(DAMAGES);
    size_t n;
    uint8_t *bytes = which < 3 ? damaged(whole[which], size[which], how, &n) : damaged(list, list_size, how, &n);
    if (which < 3)
        app_file(path, sizeof(path), apps[which], 4);
    else
        snprintf(path, sizeof(path), APP_LIST);
    card_put(path, bytes, n);
    if (chance(2)) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 25 : 12);
        card.on = card.fault != POWER_CUT && !chance(3);
    }
    doing("packages: %s %s, fault %d at call %d%s", which < 3 ? apps[which] : "the list", damage_names[how], card.fault, card.at,
          card.on ? " and on" : "");
    enum fault fault = card.fault;
    in_child(indexes, NULL);
    card.fault = NO_FAULT;
    char *now = card_get(APP_LIST, NULL);
    for (int i = 0; i < 3; i++) {
        app_file(path, sizeof(path), apps[i], 4);
        if (i != which && !card_is(path, whole[i], size[i]))
            bad("the package of %s is gone", apps[i]);
        char row_[40];
        snprintf(row_, sizeof(row_), "app\t%s\t", apps[i]);
        if (i != which && which < 3 && fault != POWER_CUT && !(now && strstr(now, row_)))
            bad("%s is no longer in the list", apps[i]);
        if (i != which && !fault && !(now && strstr(now, row_)))
            bad("%s did not come back to the list", apps[i]);
    }
    free(now), free(list), free(bytes);
}

static void installed_read_error(void)
{
    uint8_t whole[8000], earlier[8000];
    size_t size = package(whole, 0, 2), previous = package(earlier, 0, 1);
    const char *older = APP_DIR "/clock-1.birdapp";
    const char *partial = APP_DIR "/" STORE_PARTIAL "clock-2.birdapp";
    card_put_folder(APP_DIR);
    card_put(APP_DIR "/clock-2.birdapp", whole, size);
    doing("the new package cannot be read after the list changed");
    if (in_child(indexes, NULL))
        bad("cannot make the first list");
    card_put(older, earlier, previous);
    card_put(partial, whole, 300);
    card.fault = OPEN_FAILS;
    card.only = "/clock-2.birdapp";
    card.at = 1;
    card.on = true;
    in_child(indexes, NULL);
    card.fault = NO_FAULT;
    if (!card_is(older, earlier, previous) || !card_is(partial, whole, 300))
        bad("a failed read removed an older version or a download");
    if (in_child(indexes, NULL) || !access(card_path(older), F_OK) || !access(card_path(partial), F_OK))
        bad("the next successful check left the old files behind");
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { arrive_case, film_case, packages_case, installed_read_error };
    kinds[kind_of(4)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
