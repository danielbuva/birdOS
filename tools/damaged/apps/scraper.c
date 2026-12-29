/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The scraper's own files, damaged or on a card that fails (docs/SCRAPER.md):
 * the tables and pictures, the sign-ins, the menu's catalog, and pictures. */
#include "fingers.h"
#define main scraper_main
#include "../../../apps/scraper/bird-scraper.c"
#undef main

#define FILES "/storage/art"
#define HOME "/storage/.config/bird-apps/scraper"
#define SIDE 32
#define PICTURE (SIDE / 4 * (SIDE / 4) * 8 + SIDE / 16 * (SIDE / 16) * 8)

/* ---- Tables and pictures ---- */

static void pixels(uint8_t *to, int i) { memset(to, i * 37 + 1, PICTURE); }

struct add { int from, to; };

static int add_games(void *data)
{
    struct add *a = data;
    struct store s;
    uint8_t blocks[PICTURE];
    if (!store_open(&s, FILES, "SNES"))
        return 3;
    for (int i = a->from; i < a->to; i++) {
        struct art_entry e = { .game = art_hash((char[]){ 'G', (char)(i + 1), 0 }), .picture = (art_u64)i + 1000, .width = SIDE,
                               .height = SIDE, .kind = 'B' };
        int place = -1;
        pixels(blocks, i);
        if (!store_add(&s, blocks, sizeof(blocks), &e) || !store_set(&s, &e, &place))
            return 4;
    }
    return store_keep(&s) ? 0 : 5;
}

/* What a reader finds of the first `count` games: a bit each. */
static uint64_t shown(int count)
{
    char *table[2] = { card_get(FILES "/SNES.a", NULL), card_get(FILES "/SNES.b", NULL) };
    size_t size[2] = { 0 }, all = 0;
    free(table[0]), free(table[1]);
    table[0] = card_get(FILES "/SNES.a", &size[0]), table[1] = card_get(FILES "/SNES.b", &size[1]);
    char *pix = card_get(FILES "/SNES.pix", &all);
    art_u64 serial[2] = { 0 };
    for (int i = 0; i < 2; i++)
        serial[i] = table[i] ? art_check(table[i], size[i]) : 0;
    int best = serial[1] > serial[0];
    uint64_t found = 0;
    uint8_t want[PICTURE];
    for (int i = 0; serial[best] && i < count; i++) {
        const struct art_entry *e = art_find(table[best], art_hash((char[]){ 'G', (char)(i + 1), 0 }));
        pixels(want, i);
        if (e && e->width == SIDE && e->height == SIDE && art_offset(e, 0) + PICTURE <= all &&
            !memcmp(pix + art_offset(e, 0), want, PICTURE))
            found |= 1ULL << i;
    }
    free(table[0]), free(table[1]), free(pix);
    return found;
}

static void store_case(void)
{
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    static const char *const names[] = { FILES "/SNES.a", FILES "/SNES.b", FILES "/SNES.pix" };
    int which = (int)chance(3), first = 1 + (int)chance(20);
    card_put_folder(FILES);
    in_child(add_games, &(struct add){ 0, first });
    in_child(add_games, &(struct add){ first, first + 5 });
    if (chance(2))
        in_child(add_games, &(struct add){ first + 5, first + 8 });
    if (how != INTACT) {
        size_t size, n;
        char *whole = card_get(names[which], &n);
        uint8_t *bytes = damaged(whole, n, how, &size);
        card_put(names[which], bytes, size);
        free(bytes), free(whole);
    }
    uint64_t before = shown(30);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 6 : 14);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    doing("%s: %s, fault %d at call %d%s", names[which] + 9, damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    in_child(add_games, &(struct add){ 40, 44 });
    card.fault = NO_FAULT;
    uint64_t after = shown(30);
    if ((after & before) != before)
        bad("pictures are gone: %llx, now %llx", (unsigned long long)before, (unsigned long long)after);
    /* And once more, when everything works. */
    if (in_child(add_games, &(struct add){ 44, 46 }) > 0)
        bad("nothing can be added after it");
    if ((shown(30) & before) != before)
        bad("pictures are gone at the next run");
}

/* ---- Sign-ins ---- */

static int sign_out_one(void *data)
{
    setenv("HOME", HOME, 1);
    settings_load();
    chosen.about = !chosen.about;
    settings_save();
    account_save(S_STEAMGRIDDB, data ? "a new key" : NULL, NULL);
    return 0;
}

static void accounts_case(void)
{
    static const char text[] = "igdb_id=an_id_of_thirty_letters_1234\nigdb_secret=a_secret_of_thirty_letters_x\nsteamgriddb_key=old\n";
    static const char set[] = "boxart on\nabout on\nreplace off\nregion japan\nsystem SNES\nsources steamgriddb libretro -igdb\n";
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    size_t size, small, now;
    uint8_t *bytes = damaged(text, sizeof(text) - 1, how, &size), *other = damaged(set, sizeof(set) - 1, how ? chance(DAMAGES) : INTACT, &small);
    card_put(HOME "/accounts", bytes, size);
    card_put(HOME "/settings", other, small);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 16 : 10);
        card.on = card.fault != POWER_CUT && chance(2);
        card.only = card.fault < WRITE_FAILS ? chance(2) ? "/accounts" : "/settings" : NULL;
    }
    doing("sign-ins: %s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    in_child(sign_out_one, chance(2) ? "" : NULL);
    card.fault = NO_FAULT;
    char *after = card_get(HOME "/accounts", &now);
    static const char *const kept[] = { "igdb_id=an_id_of_thirty_letters_1234\n", "igdb_secret=a_secret_of_thirty_letters_x\n" };
    for (int i = 0; i < 2; i++) {
        const uint8_t *at = memmem(bytes, size, kept[i], strlen(kept[i]));
        if (at && (at == bytes || at[-1] == '\n') && how != TWICE && (!after || !strstr(after, kept[i])))
            bad("a sign-in is gone");
    }
    if (memchr(bytes, 0, size) && !card_is(HOME "/accounts", bytes, size) && !card_is(HOME "/accounts.damaged", bytes, size))
        bad("no copy of the damaged sign-ins");
    char *settings_now = card_get(HOME "/settings", NULL);
    if (how == INTACT && (!settings_now || !strstr(settings_now, "region japan\n") || !strstr(settings_now, "libretro -igdb")))
        bad("the settings are gone");
    free(settings_now), free(after), free(other), free(bytes);
}

/* ---- Pictures ---- */

static size_t make_png(uint8_t *to, size_t room, int side, bool interlaced)
{
    FILE *out = fmemopen(to, room, "wb");
    png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, NULL, NULL, NULL);
    png_infop info = png_create_info_struct(png);
    png_init_io(png, out);
    png_set_IHDR(png, info, (png_uint_32)side, (png_uint_32)side, 8, PNG_COLOR_TYPE_RGB_ALPHA,
                 interlaced ? PNG_INTERLACE_ADAM7 : PNG_INTERLACE_NONE, 0, 0);
    png_write_info(png, info);
    uint8_t row[400 * 4];
    for (int pass = png_set_interlace_handling(png); pass--;)
        for (int y = 0; y < side; y++) {
            for (int x = 0; x < side * 4; x++)
                row[x] = (uint8_t)(x * y);
            png_write_row(png, row);
        }
    png_write_end(png, info);
    png_destroy_write_struct(&png, &info);
    size_t n = (size_t)ftell(out);
    fclose(out);
    return n;
}

static size_t make_jpeg(uint8_t *to, size_t room, int side, bool progressive)
{
    struct jpeg_compress_struct j;
    struct jpeg_error_mgr error;
    unsigned long n = room;
    unsigned char *out = to;
    j.err = jpeg_std_error(&error);
    jpeg_create_compress(&j);
    jpeg_mem_dest(&j, &out, &n);
    j.image_width = j.image_height = (JDIMENSION)side;
    j.input_components = 3, j.in_color_space = JCS_RGB;
    jpeg_set_defaults(&j);
    if (progressive)
        jpeg_simple_progression(&j);
    jpeg_start_compress(&j, TRUE);
    uint8_t row[400 * 3];
    for (int y = 0; y < side; y++) {
        for (int x = 0; x < side * 3; x++)
            row[x] = (uint8_t)(x * y >> 2);
        JSAMPROW line = row;
        jpeg_write_scanlines(&j, &line, 1);
    }
    jpeg_finish_compress(&j);
    jpeg_destroy_compress(&j);
    return n;
}

struct bytes { uint8_t *at; size_t size; bool cart; };

static int decode(void *data)
{
    struct bytes *b = data;
    struct picture p;
    if (picture_make(&p, b->at, b->size, b->cart)) {
        static uint32_t drawn[ART_WIDTH * ART_HEIGHT];
        if (p.width > ART_WIDTH || p.height > ART_HEIGHT || p.size < art_bytes(p.width, p.height))
            return 3;
        art_draw(drawn, ART_WIDTH, p.blocks, p.width, p.height);
        free(p.blocks);
    }
    return 0;
}

static void picture_case(void)
{
    static uint8_t made[1 << 20];
    int side = 8 + (int)chance(390);
    bool jpeg = chance(2);
    size_t n = jpeg ? make_jpeg(made, sizeof(made), side, chance(2)) : make_png(made, sizeof(made), side, chance(2)), size;
    enum damage how = chance(DAMAGES);
    struct bytes b = { damaged(made, n, how, &size), 0, !chance(8) };
    b.size = size;
    doing("%s of %d: %s", jpeg ? "JPEG" : "PNG", side, damage_names[how]);
    if (in_child(decode, &b) > 0)
        bad("a size the menu has no room for");
    free(b.at);
}

/* ---- The menu's catalog and what lies beside the games ---- */

static size_t make_catalog(uint8_t *to, int count)
{
    /* docs/LIBRARY_INDEX.md: two systems, their games, then the paths. */
    uint32_t *h = (void *)(to + 8), names = 128, firsts = names + 16, counts = firsts + 8, paths, order, pool;
    memset(to, 0, 4096 + 100 * (size_t)count);
    memcpy(to, "BIRDCAT", 8);
    paths = counts + 8 + 4 + 4 * (uint32_t)count;
    order = paths + 4 * (uint32_t)count + ((uint32_t)count + 3) / 4 * 4;
    pool = (order + 2 * (uint32_t)count + 3) / 4 * 4;
    char *text = (char *)to + pool;
    uint32_t n = 0;
#define PUT(at, value) memcpy(to + (at), &(uint32_t){ value }, 4)
    for (uint32_t s = 0; s < 2; s++) {
        PUT(names + 4 * s, n);
        n += (uint32_t)sprintf(text + n, "SYSTEM %u", s) + 1;
        PUT(firsts + 4 * s, s ? (uint32_t)count / 2 : 0);
        PUT(counts + 4 * s, s ? (uint32_t)(count - count / 2) : (uint32_t)count / 2);
    }
    for (int i = 0; i < count; i++) {
        PUT(paths + 4 * (uint32_t)i, n);
        n += (uint32_t)sprintf(text + n, "/storage/roms/%s/Game %d.zip", i < count / 2 ? "SNES" : "Ports", i) + 1;
        ((uint16_t *)(void *)(to + order))[i] = 0;
    }
    h[0] = 1, h[1] = 128, h[2] = pool + n, h[3] = 2, h[4] = (uint32_t)count, h[7] = n;
    return pool + n;
}

static int read_all(void *data)
{
    roms = "/storage/roms", state = "/storage/state", files = FILES;
    setenv("HOME", HOME, 1);
    settings_load();
    missed_load();
    was_missed(77);
    if (!read_catalog())
        return 4;
    if (chance(2))
        add_shots();
    mark_first("favorites.txt");
    mark_first("recent.txt");
    for (int s = 0; s < system_count; s++) {
        struct locals own = { 0 };
        find_locals(&own, systems[s].directory);
        find_port_pictures(&own, "Ports");
        if (own.count)
            qsort(own.item, (size_t)own.count, sizeof(*own.item), local_order);
    }
    for (int g = 0; g < game_count; g++) {
        uint32_t crc;
        struct rom rom = { games[g].path, g % 2 };
        rom_crc(&rom, &crc);
    }
    return 0;
}

static void catalog_case(void)
{
    static uint8_t made[40000];
    static const struct { const char *path, *text; } small[] = {
        { "/storage/state/favorites.txt", "/storage/roms/SNES/Game 1.zip\n/storage/roms/SNES/Game 3.zip\n" },
        { "/storage/state/recent.txt", "1\t/storage/roms/Ports/Game 9.zip\tx\n" },
        { "/storage/library/es-media", "SNES\t/storage/es/snes\n" }, { "/storage/library/card-art", "SNES\t/storage/art2\n" },
        { "/storage/roms/Ports/One/gameinfo.xml", "<gameList><game><path>./One.sh</path><image>./One/a.png</image></game></gameList>" },
        { HOME "/asked", "0123456789abcdef01234567" }, { HOME "/settings", "sources igdb -libretro\nsystem SNES\n" } };
    size_t size, n = make_catalog(made, 1 + (int)chance(100));
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(made, n, how, &size);
    card_put("/storage/state/library.catalog", bytes, size);
    free(bytes);
    for (size_t i = 0; i < sizeof(small) / sizeof(*small); i++) {
        bytes = damaged(small[i].text, strlen(small[i].text), chance(DAMAGES), &size);
        card_put(small[i].path, bytes, size);
        free(bytes);
    }
    static const uint8_t zip[] = "PK\1\2................12\1\0\2\3\4\5\6\7\10\0\0\0\1\0\0\0\0\0\0\0\0\0\0\0\0\0\0\0a"
                                 "PK\5\6\0\0\0\0\1\0\1\0\57\0\0\0\0\0\0\0\0\0", iso[3000] = "NES\x1a";
    for (int i = 0; i < 4; i++) {
        char name[80];
        bytes = i % 2 ? damaged(iso, sizeof(iso), chance(DAMAGES), &size) : damaged(zip, sizeof(zip) - 1, chance(DAMAGES), &size);
        snprintf(name, sizeof(name), "/storage/roms/SNES/Game %d.zip", i);
        card_put(name, bytes, size);
        free(bytes);
    }
    doing("catalog: %s", damage_names[how]);
    in_child(read_all, NULL);
}

/* ---- One system's table can't be read ---- */

static int plan_two(void *data)
{
    static struct game two[2] = { { .path = "/storage/roms/Foo/A.x", .system = 0, .next = -1, .place = -1 },
                                  { .path = "/storage/roms/Bar/B.x", .system = 1, .next = -1, .place = -1 } };
    roms = "/storage/roms", state = "/storage/state", files = FILES;
    setenv("HOME", HOME, 1);
    systems = calloc(3, sizeof(*systems));
    strcpy(systems[0].directory, "Foo"), strcpy(systems[1].directory, "Bar");
    systems[0].count = systems[1].count = 1, systems[1].first = 1;
    games = two, system_count = game_count = 2;
    settings_load();
    chosen.boxart = false;
    plan(NULL);
    return systems[0].open || !systems[1].open || given_up != 1 || full || !planned;
}

static void one_system_case(void)
{
    card_put_folder(FILES "/Foo.a");
    card_put_folder("/storage/roms");
    doing("one table can't be read");
    if (in_child(plan_two, NULL) > 0)
        bad("the other system waits as well");
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { store_case, accounts_case, picture_case, catalog_case, one_system_case };
    kinds[kind_of(5)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
