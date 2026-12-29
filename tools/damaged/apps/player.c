/* SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The small game player (apps/player) with a made-up core: damaged states and
 * ZIPs, damaged settings, and a session whose battery save or state the card
 * gives back damaged or not at all. What a session could not read must still be
 * on the card after it. */
#include "card.h"
#define main play_main
#include "../../../apps/player/bird-play.c"
#undef main

enum { RAM = 8192 };
static uint8_t cartridge[RAM], core_state[RAM + 100];
static long read_sum;

static size_t the_size(void) { return sizeof(core_state); }
static bool give(void *to, size_t n) { return n >= sizeof(core_state) && memcpy(to, core_state, sizeof(core_state)); }
static bool take(const void *from, size_t n)
{
    for (size_t i = 0; i < n; i++)
        read_sum += ((const uint8_t *)from)[i];
    if (n < sizeof(core_state))
        return false;
    memcpy(core_state, from, sizeof(core_state));
    memcpy(cartridge, from, RAM);
    return true;
}
static void *memory_of(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? cartridge : NULL; }
static size_t memory_size(unsigned id) { return id == RETRO_MEMORY_SAVE_RAM ? RAM : 0; }
static void nothing_done(void) { }
static void a_turn(void) { cartridge[0]++; }

static void core_ready(void)
{
    core.serialize_size = the_size, core.serialize = give, core.unserialize = take;
    core.get_memory_data = memory_of, core.get_memory_size = memory_size;
    core.run = a_turn, core.reset = core.unload_game = core.deinit = nothing_done;
    core.info.library_name = "Fake", core.info.valid_extensions = "gb|gbc";
}

static size_t packed_form(uint8_t *out, const uint8_t *data, size_t n)
{
    size_t at = RZIP_HEAD;
    memcpy(out, rzip_tag, 8);
    put32(out + 8, 4096), put32(out + 12, (uint32_t)n), put32(out + 16, 0);
    for (size_t done = 0; done < n; done += 4096) {
        uLongf size = 8000;
        compress2(out + at + 4, &size, data + done, n - done < 4096 ? n - done : 4096, 1);
        put32(out + at, (uint32_t)size);
        at += 4 + size;
    }
    return at;
}

static size_t make_state(uint8_t *out, uint8_t fill)
{
    static uint8_t plain[RAM + 200];
    size_t n = sizeof(core_state), padded = BIRD_PAD(n);
    memcpy(plain, "RASTATE\1MEM ", 12);
    put32(plain + 12, (uint32_t)n);
    memset(plain + 16, 0, padded);
    for (size_t i = 0; i < n; i++)
        plain[16 + i] = (uint8_t)(fill + i / 9);
    memcpy(plain + 16 + padded, "END \0\0\0", 8);
    return packed_form(out, plain, padded + 24);
}

/* ---- Unpacking ---- */

static const uint8_t *file_bytes;
static size_t file_size;
static uint8_t good_game[3000];

static int unpacking(void *data)
{
    int64_t size = (int64_t)file_size;
    uint8_t *raw = malloc(file_size + 1), *out;
    core_ready();
    memcpy(raw, file_bytes, file_size);
    raw[file_size] = 0;
    if (!data) {
        out = unpack(raw, &size);
        return out && state_give(out, (size_t)size) ? 0 : 2;
    }
    char name[256];
    size_t length = 0;
    out = unzip_game(raw, size, "gb|gbc", name, sizeof(name), &length);
    if (!out)
        return 2;
    return length != sizeof(good_game) || memcmp(out, good_game, length) ? 3 : 0;
}

static size_t make_zip(uint8_t *out, bool pack)
{
    z_stream z = { .next_in = good_game, .avail_in = sizeof(good_game), .next_out = out + 37, .avail_out = 8000 };
    size_t packed = sizeof(good_game);
    memset(out, 0, 37);
    memcpy(out, "PK\3\4", 4), out[26] = 7;
    memcpy(out + 30, "Game.gb", 7);
    if (pack) {
        deflateInit2(&z, 6, Z_DEFLATED, -15, 8, 0);
        deflate(&z, Z_FINISH);
        packed = z.total_out;
        deflateEnd(&z);
    } else
        memcpy(out + 37, good_game, sizeof(good_game));
    uint8_t *p = out + 37 + packed;
    memset(p, 0, 46 + 7 + 22);
    memcpy(p, "PK\1\2", 4), p[10] = pack ? 8 : 0;
    put32(p + 16, (uint32_t)crc32(0, good_game, sizeof(good_game)));
    put32(p + 20, (uint32_t)packed), put32(p + 24, sizeof(good_game)), p[28] = 7;
    memcpy(p + 46, "Game.gb", 7);
    memcpy(p + 53, "PK\5\6", 4), p[63] = 1;
    put32(p + 69, (uint32_t)(37 + packed));
    return 37 + packed + 46 + 7 + 22;
}

static void unpack_case(void)
{
    static uint8_t made[30000];
    bool zip = chance(2);
    for (size_t i = 0; i < sizeof(good_game); i++)
        good_game[i] = (uint8_t)(i % 3 ? i >> 3 : chance(256));
    size_t n = zip ? make_zip(made, chance(2)) : make_state(made, 3);
    enum damage how = chance(3) ? chance(DAMAGES) : WIDE_NUMBER;
    /* The lengths are in the first bytes of one and the last of the other. */
    uint8_t *bytes;
    if (how == WIDE_NUMBER) {
        size_t part = zip ? 75 : 40;
        uint8_t *end = zip ? made + n - part : made;
        bytes = damaged(end, part, how, &file_size);
        memcpy(end, bytes, part);
        free(bytes);
        bytes = damaged(made, n, INTACT, &file_size);
    } else
        bytes = damaged(made, n, how, &file_size);
    file_bytes = bytes;
    doing("%s: %s", zip ? "ZIP" : "state", damage_names[how]);
    int result = in_child(unpacking, zip ? made : NULL);
    if (result == 3)
        bad("another game than the one in it");
    if (how == INTACT && result)
        bad("a whole one is refused");
    free(bytes);
}

/* ---- A session ---- */

#define SAVE "/storage/roms/Saves/Game.srm"
#define STATE "/storage/roms/States/Game.state"
static bool automatic, by_hand;

static int session(void *data)
{
    core_ready();
    setenv("INVOCATION_ID", "0123456789abcdef0123456789abcdef", 1);
    play_settings.uints.savestate_max_keep = 0;
    if (!bird_save_start() || !saves_open("/storage/roms/GB/Game.gb", "/storage/roms/Saves", "/storage/roms/States"))
        return 1;
    battery_load();
    fit.resume = automatic;
    warm_up();
    bird_autosave_resume();
    for (int i = 0; i < 3; i++) {
        turn();
        cartridge[100 + i] = (uint8_t)(200 + i);
        battery.next = 0;
        battery_step();
        battery_join();
        if (by_hand && i == 0)
            slot_save(0);
        if (by_hand && i == 1)
            slot_load();
        if (by_hand && i == 2)
            slot_undo_save();
    }
    bird_save_closing();
    return saves_close(automatic) ? 0 : 74;
}

/* The bytes are in some file of this folder. */
static bool somewhere(const char *folder, const void *bytes, size_t n)
{
    char path[1300];
    snprintf(path, sizeof(path), "%s%s", card.root, folder);
    DIR *dir = __real_opendir(path);
    struct dirent *e;
    bool found = false;
    while (dir && !found && (e = readdir(dir))) {
        size_t size = 0;
        snprintf(path, sizeof(path), "%s/%s", folder, e->d_name);
        char *text = *e->d_name == '.' ? NULL : card_get(path, &size);
        found = text && size == n && !memcmp(text, bytes, n);
        free(text);
    }
    if (dir)
        closedir(dir);
    return found;
}

static void session_case(void)
{
    static uint8_t old[RAM], made[3][30000];
    const char *const paths[3] = { SAVE, STATE ".auto", STATE };
    uint8_t *bytes[3];
    size_t size[3];
    for (int i = 0; i < RAM; i++)
        old[i] = (uint8_t)(i % 5 ? i >> 4 : chance(256));
    card_put_folder(BIRD_SAVE_RUN);
    automatic = chance(4), by_hand = chance(2);
    int which = (int)chance(4);
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    bool packed = chance(2);
    for (int i = 0; i < 3; i++) {
        size_t n = i ? make_state(made[i], (uint8_t)(i * 7)) : packed ? packed_form(made[0], old, RAM) : RAM;
        bytes[i] = damaged(i || packed ? made[i] : old, n, i == which ? how : INTACT, &size[i]);
        card_put(paths[i], bytes[i], size[i]);
    }
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 14 : 30);
        card.on = card.fault != POWER_CUT && chance(2);
        if (chance(2))
            card.only = strrchr(paths[which % 3], '.');
    }
    doing("session: file %d %s%s, fault %d at call %d%s%s", which, damage_names[how], packed ? ", packed" : "", card.fault, card.at,
          card.on ? " and on" : "", automatic ? ", resumed" : "");
    bool unread = (card.fault == READ_FAILS || card.fault == OPEN_FAILS) && card.on && !card.only && card.at < 2;
    int left = in_child(session, NULL);
    card.fault = NO_FAULT, card.only = NULL;
    /* What was torn, or never read, is still there. */
    size_t head = 8;
    bool torn = packed && !which && how != INTACT && size[0] >= head && !memcmp(bytes[0], rzip_tag, head);
    if (torn) {
        int64_t length = (int64_t)size[0];
        uint8_t *copy = malloc(size[0] + 1), *plain;
        memcpy(copy, bytes[0], size[0]);
        torn = !(plain = unpack(copy, &length));
        free(plain);
    }
    if (torn && !somewhere("/storage/roms/Saves", bytes[0], size[0]))
        bad("the battery save that couldn't be read is gone");
    if (unread && !somewhere("/storage/roms/Saves", bytes[0], size[0]))
        bad("the battery save on a card that can't be read is gone");
    /* A save that was cut can be read, and the game writes a whole one over it. */
    bool blank = true;
    for (size_t i = 1; i < size[0]; i++)
        blank &= bytes[0][i] == bytes[0][0];
    if (!packed && !which && size[0] < RAM && !(blank && (!size[0] || !*bytes[0] || *bytes[0] == 255)) &&
        !somewhere("/storage/roms/Saves", bytes[0], size[0]))
        bad("the battery save that was cut is gone");
    /* A whole battery or state is there, old or new, whatever happened. */
    for (int i = 0; i < 3; i++) {
        size_t now = 0;
        char *text = card_get(paths[i], &now);
        int64_t length = (int64_t)now;
        uint8_t *plain = text ? unpack((uint8_t *)text, &length) : NULL;
        if ((i != which || how == INTACT) && !(torn && !i) && (!plain || length < RAM) &&
            !somewhere(i ? "/storage/roms/States" : "/storage/roms/Saves", bytes[i], size[i]) &&
            !(left == 74 && !i && !access(card_path(SAVE ".bird-1"), F_OK)))       /* set aside, and said */
            bad("%s is %s after status %d", paths[i], text ? "torn" : "gone", left);
        /* It said that all is safe: so it is. */
        if (!i && !left && !by_hand && (!plain || length != RAM || memcmp(plain + 100, "\310\311\312", 3)))
            bad("the game's last save is not on the card");
        free(plain);
        free(bytes[i]);
    }
}

/* ---- Settings ---- */

#define CONFIG "/storage/.config/retroarch/"
static int asking(void *data)
{
    char *args[] = { "bird-play", "--bird-session", "gb", "gambatte", "/storage/roms/GB/Game.gb", "/storage/roms/Saves", "/storage/roms/States", NULL };
    core_ready();
    core.language = fit_settings(args) ? fit_language() : 0;
    if (!fit.why)
        fit_files("GB", "Game");
    options_find(CONFIG, "GB", "Game");
    static const struct retro_core_option_value values[] = { { "a", 0 }, { "b", 0 }, { 0 } };
    option_offer("gambatte_mix", values, "a");
    return 0;
}

static void settings_case(void)
{
    static const char *const texts[][2] = {
        { "/storage/.config/system/configs/system.cfg", "system.autohotkeys=1\nglobal.autosave=1\nglobal.ratio=4/3\ngb.ratio=full\nglobal.maxincrementalsaves=10\nglobal.analogue=1\n" },
        { CONFIG "retroarch.cfg", "aspect_ratio_index = \"22\"\nsavestate_max_keep = \"12\"\nuser_language = \"3\"\nsystem_directory = \"~/roms/bios\"\nvideo_driver = \"gl\"\n" },
        { CONFIG "config/Fake/GB.opt", "gambatte_mix = \"b\"\n# a remark\ngambatte_palette = \"green\"\n" },
        { "/storage/bird-data/Bird/state/language", "fr\n" },
        { "/storage/bird-data/Bird/state/picture-look", "crt *\nbezel 2 GB\nnone GB/Game.gb\n" },
        { "/storage/bird-data/Bird/state/last-time", "off\n" },
    };
    int which = (int)chance(7);
    enum damage how = chance(DAMAGES);
    size_t size;
    for (int i = 0; i < 6; i++) {
        uint8_t *bytes = damaged(texts[i][1], strlen(texts[i][1]), i == which || which == 6 ? how : INTACT, &size);
        card_put(texts[i][0], bytes, size);
        free(bytes);
    }
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(2);
        card.at = 1 + (int)chance(8);
        card.on = chance(2);
    }
    doing("settings: file %d %s, fault %d at call %d", which, damage_names[how], card.fault, card.at);
    in_child(asking, NULL);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { unpack_case, session_case, settings_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
