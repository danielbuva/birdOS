/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Translations and hacks (apps/patches): the queue of games to make, the whole
 * screen with damaged lists and games under any buttons, and the tracks that
 * chd-unpack tells the job of. */
#include "fingers.h"
#include "../../../apps/patches/patches.c"
#define fail unpack_fail
#define main unpack_main
#include "../../../apps/patches/chd-unpack.c"
#undef main
#undef fail

#define QUEUE_FILE "/storage/.config/bird-apps/patches/queue"
#define GAME "/storage/roms/PSP/Cave Quest (Japan).chd"

static struct ask asking = { "/storage/roms/PSP/New.xdelta", GAME };
static bool adding;

static int queueing(void *data) { return ask_for(&asking, adding) ? 0 : 3; }

static size_t make_queue(char *out, int count)
{
    size_t n = 0;
    for (int i = 0; i < count; i++)
        n += (size_t)sprintf(out + n, "/storage/roms/PSP/Patch %d.xdelta\t" GAME "\n", i);
    if (!adding)
        n += (size_t)sprintf(out + n, "%s\t%s\n", asking.patch, asking.game);
    return n;
}

static bool has_line(const char *text, size_t n, const char *line, size_t length)
{
    for (const char *at = text; at && (at = memmem(at, (size_t)(text + n - at), line, length)); at++)
        if (at == text || at[-1] == '\n')
            return true;
    return false;
}

static void queue_case(void)
{
    static char text[8000];
    char line[200];
    int count = 1 + (int)chance(30);
    adding = chance(2);
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    size_t size, now = 0, n = make_queue(text, count);
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(QUEUE_FILE, bytes, size);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(4);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    doing("queue: %s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    int kept = in_child(queueing, NULL);
    card.fault = NO_FAULT;
    char *after = card_get(QUEUE_FILE, &now);
    for (int i = 0; i < count; i++) {
        size_t length = (size_t)sprintf(line, "/storage/roms/PSP/Patch %d.xdelta\t" GAME "\n", i);
        const uint8_t *at = memmem(bytes, size, line, length);
        if (at && (at == bytes || at[-1] == '\n') && !has_line(after, now, line, length))
            bad("game %d is no longer asked for", i);
    }
    if (kept > 0 && !card_is(QUEUE_FILE, bytes, size))
        bad("refused, but the file has changed");
    if (memchr(bytes, 0, size) && !kept && !card_is(QUEUE_FILE ".damaged", bytes, size))
        bad("no copy of the damaged queue");
    if (!kept && adding && !memmem(after, now, asking.patch, strlen(asking.patch)))
        bad("the new one was not kept");
    free(after);
    free(bytes);
}

static const char *open_game;

static int using_it(void *data)
{
    presses_left = 80;
    kit_open(0);
    patches_has(GAME);
    patches_open(open_game);
    return 0;
}

static size_t make_zip(uint8_t *out)
{
    memset(out, 7, 400);
    memcpy(out + 100, "PK\1\2", 4);
    memset(out + 104, 0, 42);
    memcpy(out + 116, "\x44\x33\x22\x11", 4);
    out[124] = 200, out[128] = 5;
    memcpy(out + 146, "a.gba", 5);
    memset(out + 151, 0, 22);
    memcpy(out + 151, "PK\5\6", 4);
    out[167] = 100;
    return 173;
}

static void screens_case(void)
{
    static const char *const games[] = { NULL, GAME, "/storage/roms/GBA/Zipped.zip", "/storage/roms/PSX/Disc.cue", "/storage/roms/GBA/Tiny.gba" };
    static const char index[] =
        "11223344\t200\tGBA\tENGLISH TRANSLATION\tby Somebody version (1.0)\tromhacking.net/translations/1234/\t00000001\t70000\n"
        "8bb98613\t10\tGBA\tHACK\tharder\t\t00000001\t70000\n2144df1c\t4\tPSX\tHACK\tof a disc\t\t00000001\t70000\n";
    static const char records_text[] =
        "ROMS/GBA\tOld.bps\trefused\t\tThis patch is for another version of the game.\nROMS/GBA\tTiny.ips\tmade\tTiny.gba\tfine\n"
        "ROMS/PSP\tNew.xdelta\tasks\tCave Quest (Japan).chd\t\nROMS/PSP\t...ips\tasks\tCave Quest (Japan).chd\t\n";
    static uint8_t zip[1000], head[64];
    char queue[600], progress[100];
    size_t size;
    memcpy(head, "MComprHD", 8);
    head[15] = 5, head[36] = 40, head[62] = chance(2) ? 8 : 9, head[63] = head[62] == 9 ? 0x90 : 0;
    sprintf(queue, "%s\t%s\n", asking.patch, asking.game);
    sprintf(progress, "%s\t%s\n", asking.patch, "42");
    struct { const char *path; const void *bytes; size_t size; } files[] = {
        { "/storage/bird-data/Bird/patches/patch-index.tsv", index, sizeof(index) - 1 },
        { "/storage/bird-data/Bird/library/patches.tsv", records_text, sizeof(records_text) - 1 },
        { QUEUE_FILE, queue, strlen(queue) },
        { "/storage/.config/bird-apps/patches/progress", progress, strlen(progress) },
        { games[2], zip, make_zip(zip) },
        { games[3], "FILE \"Disc.bin\" BINARY\n  TRACK 01 MODE2/2352\n", 46 },
        { GAME, head, sizeof(head) },
    };
    int which = (int)chance(8), count = sizeof(files) / sizeof(*files);
    enum damage how = chance(DAMAGES);
    for (int i = 0; i < count; i++) {
        uint8_t *bytes = damaged(files[i].bytes, files[i].size, i == which || which == count ? how : INTACT, &size);
        if (i != 2 || which == 2 || chance(2))
            card_put(files[i].path, bytes, size);
        free(bytes);
    }
    if (which == 1 && chance(2))
        card_put_text(files[1].path, chance(2) ? "\ta\n" : "R\n\n");
    card_put_text("/storage/roms/PSX/Disc.bin", "disc");
    card_put_text("/storage/roms/PSP/...ips", "patch");
    card_put_text("/storage/roms/PSP/New.xdelta", "patch");
    card_put_text("/storage/roms/PSP/.patching/New/part", "work");
    card_put_text("/storage/roms/GBA/Tiny.gba", "a tiny one");
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(20);
        card.on = chance(2);
    }
    open_game = games[chance(5)];
    doing("screens: file %d %s, game %s, fault %d at call %d", which, damage_names[how], open_game, card.fault, card.at);
    in_child(using_it, NULL);
    card.fault = NO_FAULT;
    static const char *const stay[] = { "/storage/roms/PSX/Disc.bin", "/storage/roms/PSP/...ips", "/storage/roms/PSP/New.xdelta", "/storage/roms/GBA/Tiny.gba", GAME, "/storage/roms/GBA/Zipped.zip" };
    for (int i = 0; i < 6; i++)
        if (access(stay[i], F_OK))
            bad("%s is gone", stay[i]);
}

static int unpacking(void *data) { return unpack_main(*(int *)data, (char **)data + 1); }

static void unpack_case(void)
{
    static char text[2000];
    static struct { int count; char *words[7]; } call;
    size_t size, n = (size_t)sprintf(text, chance(3) ? "9792 2448 90000000\n" : "4096 2048 90000000\n");
    for (int i = 0; i < 3; i++)
        n += (size_t)sprintf(text + n, "2TRACK:%d TYPE:%s SUBTYPE:NONE FRAMES:%d PREGAP:150 PGTYPE:MODE1 PGSUB:NONE POSTGAP:0\n", i + 1, i ? "AUDIO" : "MODE1_RAW", 100 + i);
    if (chance(2))
        n += (size_t)sprintf(text + n, "DVD\n");
    enum damage how = chance(2) ? NUMBER : chance(DAMAGES);
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(GAME, bytes, size);
    free(bytes);
    bool list = chance(2);
    call = (typeof(call)){ list ? 3 : 6, { "chd-unpack", list ? "list" : "cat", GAME, chance(3) ? "2" : "1", chance(3) ? "20" : "0", "40" } };
    doing("%s: %s", call.words[1], damage_names[how]);
    in_child(unpacking, &call);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { queue_case, screens_case, unpack_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
