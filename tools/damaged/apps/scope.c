/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What bird-scope reads and copies on the card before a game starts, damaged,
 * on a card that fails or is full, and with power cuts: the saves of older
 * builds (bird-adopt.h), whose a save is (bird-owner.h), the emulators that a
 * person chose (bird-choice.h) and the list of recent games (bird-switch.h). */
#include "card.h"
#define main scope_main
#include "../../system/bird-scope.c"
#undef main

static struct { char path[600]; uint8_t bytes[600]; size_t size; } put[24];
static int puts_;

/* A save of its own: `mark` 0 is one that was never written to. */
static void save(const char *path, int mark, int64_t when)
{
    uint8_t *to = put[puts_].bytes;
    size_t size = mark ? 100 + chance(500) : 512;
    for (size_t i = 0; i < size; i++)
        to[i] = mark ? (uint8_t)(mark * 31 + (i * 7 >> 2)) : 255;
    if (mark && !chance(4)) {       /* damaged already: zeros at its end */
        size_t from = 1 + chance((uint32_t)size);
        memset(to + from, 0, size - from);
    }
    snprintf(put[puts_].path, sizeof(put->path), "%s", path);
    put[puts_++].size = size;
    card_put(path, to, size);
    struct timespec t = { when, 0 };
    utimensat(AT_FDCWD, card_path(path), (struct timespec[]){ t, t }, 0);
}

/* The bytes are in some file of this folder. */
static bool somewhere(const char *folder, const void *bytes, size_t n)
{
    char path[1300];
    DIR *dir = __real_opendir(card_path(folder));
    struct dirent *e;
    bool found = false;
    while (dir && !found && (e = readdir(dir))) {
        snprintf(path, sizeof(path), "%s/%s", folder, e->d_name);
        found = *e->d_name != '.' && card_is(path, bytes, n);
    }
    if (dir)
        closedir(dir);
    return found;
}

static bool empty_save(const uint8_t *bytes, size_t n)
{
    return !n || ((!*bytes || *bytes == 255) && !memcmp(bytes, bytes + 1, n - 1));
}

static void any_fault(int calls)
{
    card.fault = READ_FAILS + chance(5);
    card.at = 1 + (int)chance((uint32_t)calls);
    card.on = card.fault != POWER_CUT && chance(2);
}

/* ---- The saves of older builds ---- */

#define TITLE "GB/Kit.gb"
static const struct tuple *row;

static int adopts(void *unused)
{
    return adopted(row, TITLE) ? 0 : 1;
}

static void adopt_case(void)
{
    char folder[2][3][400], path[600];
    puts_ = 0;
    row = folder_tuple(TITLE);
    for (int i = 0; i < 2; i++) {
        snprintf(folder[i][0], sizeof(**folder), DATA "/%s/%s/" TITLE, i ? "States" : "Saves", i ? row->states : row->saves);
        for (int k = 1; k < 3; k++)
            snprintf(folder[i][k], sizeof(**folder), DATA "/%s/%s_p1_%064x_%064x/" TITLE, i ? "States" : "Saves", row->core, k, k + 7);
    }
    card_put_folder(DATA "/States");
    card_put_folder(DATA "/Bird/state");
    card_put_folder(BIRD_RUN);
    for (int i = 0; i < 2; i++)
        for (int k = 0; k < 3; k++) {
            static const char *const names[2][2] = { { "Kit.srm", "Kit.rtc" }, { "Kit.state.auto", "Kit.state1" } };
            for (int n = 0; n < 2; n++)
                if (chance(4)) {
                    snprintf(path, sizeof(path), "%s/%s", folder[i][k], names[i][n]);
                    save(path, chance(7) ? 1 + puts_ : 0, 1797000000 + chance(5) * 1000);
                }
        }
    if (chance(3))
        any_fault(120);
    doing("older saves: fault %d at call %d%s", card.fault, card.at, card.on ? " and on" : "");
    for (int again = 0; again < 2; again++) {
        int result = in_child(adopts, NULL);
        enum fault fault = card.fault;
        card.fault = NO_FAULT;
        if (result == 1 && fault == NO_FAULT)
            bad("refused without a reason");
        for (int i = 0; i < puts_; i++) {
            char in[600];
            snprintf(in, sizeof(in), "%s", put[i].path);
            bool older = strstr(in, "_p1_");
            *strrchr(in, '/') = 0;
            if (older ? !card_is(put[i].path, put[i].bytes, put[i].size) :
                !empty_save(put[i].bytes, put[i].size) && !somewhere(in, put[i].bytes, put[i].size))
                bad("%s is gone after status %d", put[i].path + 19, result);
        }
    }
}

/* ---- Whose save is it? ---- */

#define PLAIN DATA "/Saves/"

static int settles(void *path)
{
    static struct game g;
    agreed = chance(3) ? 0 : 1u << WHY_READ | 1u << WHY_WHOSE | 1u << WHY_OLDER;
    new_version = (int)chance(3);
    refused = WHY_NONE;
    if (!game_at(&g, path) || !save_paths(&g) || !settle_saves(&g)) {
        printf("reason %d\n", refused);
        return 1;
    }
    card_put("/tmp/saves", g.saves, strlen(g.saves));
    return 0;
}

static void owner_case(void)
{
    static const char other[] = ROMS "GB/.sd2/gb/Kit.gb", first[] = ROMS "GB/Kit.gb";
    uint8_t rom[9000];
    char plain[400], was[400], note[400], path[600], state[400];
    size_t size;
    puts_ = 0;
    row = folder_tuple(TITLE);
    snprintf(plain, sizeof(plain), PLAIN "%s/" TITLE, row->saves);
    snprintf(was, sizeof(was), PLAIN "%s/" TITLE "@was", row->saves);
    snprintf(state, sizeof(state), DATA "/States/%s/" TITLE "/Kit.state.auto", row->states);
    snprintf(path, sizeof(path), "%s/Kit.srm", plain);
    /* A game that was played, from either card. */
    memset(rom, 1, sizeof(rom));
    bool second = chance(2);
    card_put(second ? other : first, rom, sizeof(rom));
    if (!second)
        card_put(DATA "/ROMS/" TITLE, rom, sizeof(rom));
    card_put_folder(BIRD_RUN);
    card_put_folder(DATA "/Saves");
    card_put_folder(DATA "/States");
    if (in_child(settles, (void *)(second ? other : first))) {
        bad("the first game did not start");
        return;
    }
    save(path, 3, 1797000000);
    if (chance(2))
        save(state, 4, 1797000000);
    /* Then what was written down about it is damaged. */
    static const char *const notes[] = { TITLE, TITLE "@was", ".emulators/%s/" TITLE "@was" };
    enum damage how = chance(DAMAGES);
    snprintf(path, sizeof(path), notes[chance(3)], row->saves);
    snprintf(note, sizeof(note), OWNERS "%s", path);
    char *text = card_get(note, &size);
    if (text) {
        uint8_t *bytes = damaged(text, size, how, &size);
        card_put(note, bytes, size);
        free(bytes);
    }
    /* And another game of that name comes with a card. */
    memset(rom, 2, sizeof(rom));
    __real_unlink(card_path(first));
    __real_unlink(card_path(DATA "/ROMS/" TITLE));
    card_put(other, rom, sizeof(rom));
    bool cut = false;
    for (int starts = 0; starts < 3; starts++) {
        if (starts < 2 && chance(2)) {
            card.seen = 0, card.hit = false;
            any_fault(90);
        }
        doing("whose saves: %s %s, start %d, fault %d at call %d%s%s", text ? note + 32 : "no note", damage_names[how], starts,
              card.fault, card.at, card.on ? " and on" : "", cut ? ", cut before" : "");
        int result = in_child(settles, (void *)other);
        cut |= result == CARD_LOST;
        card.fault = NO_FAULT, card.hit = false;
        for (int i = 0; i < puts_; i++)
            if (!card_is(put[i].path, put[i].bytes, put[i].size) &&
                !somewhere(i ? "/storage/bird-data/States/none" : plain, put[i].bytes, put[i].size))
                bad("the older game's %s was changed", put[i].path + 19);
        if (result)
            continue;
        /* It may write in the older one's place only once that has its copy. */
        char *place = card_get("/tmp/saves", NULL);
        if (!strcmp(place, plain) && !empty_save(put->bytes, put->size) && !somewhere(was, put->bytes, put->size)) {
            bad("another game may write over this one's save");
            free(place);
            break;
        }
        free(place);
    }
    free(text);
}

/* ---- Chosen emulators ---- */

static const char *const lines[] = {
    "/storage/roms/GB/One.gb\tgearboy\t-\n", "system:GBA\tarq_gba\tfast\textras\n", "/storage/roms/GBA/Two.gba\t-\tsave\tfastest\n",
    "/storage/roms/SNES/Long name (USA) [!].sfc\tsnes9x2010\t-\n", "system:SNES\t-\tbalanced\n", "/storage/roms/GB/Last.gb\tmgba\tfast\n" };
#define LINES (int)(sizeof(lines) / sizeof(*lines))

static size_t whole_lines(char *text)
{
    *text = 0;
    for (int i = 0; i < LINES; i++)
        strcat(text, lines[i]);
    return strlen(text);
}

/* This line, alone on its own, `after` or later in these bytes? */
static const char *line_in(const uint8_t *bytes, size_t size, const char *line)
{
    size_t n = strlen(line);
    const char *found = NULL;
    for (size_t at = 0; at + n <= size; at++)
        if ((!at || bytes[at - 1] == '\n') && !memcmp(bytes + at, line, n))
            found = (const char *)bytes + at;
    return found;
}

static int chooses(void *line)
{
    char text[200], core[32], mode[16];
    snprintf(text, sizeof(text), "%s", (char *)line);
    char *path = strtok(text, "\t"), *want = strtok(NULL, "\t"), *power = strtok(NULL, "\t\n");
    if (!strncmp(path, "system:", 7))
        read_choice("/none", path + 7, core, mode);
    else
        read_choice(path, "none", core, mode);
    return strcmp(core, strcmp(want, "-") ? want : "") || strcmp(mode, strcmp(power, "-") ? power : "") ? 1 : 0;
}

static void choice_case(void)
{
    char text[1000];
    enum damage how = chance(DAMAGES);
    size_t size, n = whole_lines(text);
    uint8_t *bytes = damaged(text, n, how, &size);
    int which = (int)chance(LINES);
    card_put(PLAY_CHOICES, bytes, size);
    doing("choices: %s, line %d", damage_names[how], which);
    if (in_child(chooses, (void *)lines[which]) == 1 && size < 60000) {
        /* Not if damage made another line about the same game. */
        char address[200];
        size_t length = strcspn(lines[which], "\t") + 1, times = 0;
        memcpy(address, lines[which], length);
        for (size_t at = 0; at + length <= size; at++)
            times += !memcmp(bytes + at, address, length);
        if (times == 1 && line_in(bytes, size, lines[which]))
            bad("a whole line does not count: %s", lines[which]);
    }
    free(bytes);
}

/* ---- The last games ---- */

#define RECENT "/storage/bird-data/Bird/state/recent.txt"
static int recalls(void *unused)
{
    static char text[SWITCH_LOG + 1];
    char *games[SWITCH_GAMES];
    int count = switch_games(text, games, 9);
    return count && !strcmp(games[0], ROMS "GB/Now.gb") ? 10 + count : 0;
}

static void recent_case(void)
{
    char text[2000] = "", line[200];
    int there = 1 + (int)chance(12);
    for (int i = 0; i < there; i++) {
        snprintf(line, sizeof(line), ROMS "GB/Game %d.gb", i);
        card_put_text(line, "x");
        strcat(strcat(text, line), "\n");
    }
    enum damage how = chance(DAMAGES);
    size_t size;
    uint8_t *bytes = damaged(text, strlen(text), how, &size);
    /* The menu writes down the next one behind it, on a line of its own. */
    card_put_text(ROMS "GB/Now.gb", "x");
    bytes = realloc(bytes, size + 100);
    size += (size_t)sprintf((char *)bytes + size, "\n" ROMS "GB/Now.gb\n");
    card_put(RECENT, bytes, size);
    doing("recent games: %s, %d games", damage_names[how], there);
    if (in_child(recalls, NULL) < 11)
        bad("the running game is not the newest");
    free(bytes);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { adopt_case, owner_case, choice_case, recent_case };
    kinds[kind_of(4)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
