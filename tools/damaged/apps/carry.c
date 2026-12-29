/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A game changes its emulator (tools/system/bird-carry.c): saves, clocks,
 * resume points and the list of copied positions are damaged, the card fails or is full,
 * and the power goes. Whatever is answered, no save that was there is lost. */
#include "card.h"
#define CARRY_TEST
#define main carry_main

#include "../../system/bird-carry.c"
#undef main


static struct { char path[500]; uint8_t *bytes; size_t size; } put_there[40];
static int count;

static void there(const char *path, const void *bytes, size_t n, enum damage how)
{
    snprintf(put_there[count].path, sizeof(put_there->path), "%s", path);
    put_there[count].bytes = damaged(bytes, n, how, &put_there[count].size);
    card_put(path, put_there[count].bytes, put_there[count].size);
    struct timespec t = { 1797000000 + chance(6) * 1000, 0 };
    utimensat(AT_FDCWD, card_path(path), (struct timespec[]){ t, t }, 0);
    count++;
}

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

/* A resume point as RetroArch writes it, with the battery in a block of ours. */
static size_t resume(uint8_t *to, const uint8_t *save, size_t n)
{
    static const uint8_t end[8] = "END ";
    struct pair_head head = { "BIRD", (uint32_t)(sizeof(head) - 8 + sizeof(struct pair_part) + n + 8), 2, 1, "writer" };
    struct pair_part part = { 0, (uint32_t)n, 0, 0, "" };
    uint32_t machine = 64;
    uint8_t *p = to;
    memcpy(p, "RASTATE\1MEM ", 12), memcpy(p + 12, &machine, 4), memset(p + 16, 9, 64), p += 80;
    memcpy(p, &head, sizeof(head)), p += sizeof(head);
    memcpy(p, &part, sizeof(part)), p += sizeof(part);
    memcpy(p, save, n), p += n;
    memset(p, 0, 8), p += 8;
    memcpy(p, end, 8), p += 8;
    return (size_t)(p - to);
}

static const struct { const char *folder, *rom, *a, *b; size_t size; } games[] = {
    { "GB", "Kit.gb", "gambatte", "mgba", 8192 }, { "GBA", "Kit.gba", "mgba", "arq_gba", 32768 },
    { "SEGACD", "Kit.chd", "genesis_plus_gx", "picodrive", 8192 }, { "MD", "Kit.md", "genesis_plus_gx", "picodrive", 8192 } };
static char *words[6];

static int runs(void *unused) { return carry_main(6, words); }

/* ---- The list of what was copied ---- */

#define COPIES STATES "copies"
static int copies_known(void *unused)
{
    char *list;
    int known = 0;
    if (!read_carried(COPIES, &list))
        return 100;
    for (int i = 0; i < 6; i++) {
        char leaf[30];
        snprintf(leaf, sizeof(leaf), "Kit.state%d", i);
        known |= as_copied(list, COPIES, leaf) << i;
    }
    free(list);
    return known;
}

static void list_case(void)
{
    char text[800] = "", line[6][128];
    size_t size;
    for (int i = 0; i < 6; i++) {
        snprintf(line[i], sizeof(*line), COPIES "/Kit.state%d", i);
        uint8_t contents[16] = {0};
        char digest[65];
        contents[0] = (uint8_t)i;
        card_put(line[i], contents, (size_t)10 + i);
        bird_sha256(digest, contents, (size_t)10 + i);
        struct timespec t = { 1797000000 + i, 0 };
        utimensat(AT_FDCWD, card_path(line[i]), (struct timespec[]){ t, t }, 0);
        snprintf(line[i], sizeof(*line), "@%s %d %d Kit.state%d\n", digest, 10 + i, 1797000000 + i, i);
        strcat(text, line[i]);
    }
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(text, strlen(text), how, &size);
    card_put(COPIES "/" CARRIED, bytes, size);
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(2), card.at = 1, card.on = true, card.only = CARRIED;
        if (!size)
            card.fault = OPEN_FAILS;
        card_short = chance(2) && size > 1 ? 1 : 0;
    }
    doing("the list of copies: %s, fault %d", damage_names[how], card.fault);
    int known = in_child(copies_known, NULL);
    card_short = 0;
    if (card.fault && known != 100)
        bad("an unread list passes for a short one");
    for (int i = 0; i < 6 && !card.fault && size < MOST_CARRIED; i++) {
        size_t n = strlen(line[i]);
        bool whole = false;
        for (size_t at = 0; at + n <= size; at++)
            whole |= (!at || bytes[at - 1] == '\n') && !memcmp(bytes + at, line[i], n);
        if (known >= 0 && whole && !(known >> i & 1))
            bad("line %d is whole and doesn't count", i);
    }
    free(bytes);
}

static void saves_case(void)
{
    static uint8_t rom[0x10000], save[65536], state[80000];
    char title_[100], path[500], file[100];
    int g = (int)chance(4), damaged_file = (int)chance(8), files = 0;
    enum damage how = chance(DAMAGES);
    while (count)
        free(put_there[--count].bytes);
    snprintf(title_, sizeof(title_), "%s/%s", games[g].folder, games[g].rom);
    memset(rom, 0, sizeof(rom));
    rom[0x147] = chance(3) ? 3 : 0x10;
    memcpy(rom + 0x100, "SEGA MEGA DRIVE", 15);
    if (g > 1 || (g == 0))
        for (int i = 0; g == 0 && i < 16; i++)
            rom[0x100 + i] = 0;
    snprintf(path, sizeof(path), "/storage/roms/%s", title_);
    card_put(path, rom, sizeof(rom));
    card_put_folder("/run/bird");
    card_put_folder(SAVES);
    card_put_folder(STATES);
#define NEXT_DAMAGE (files++ == damaged_file ? how : INTACT)
    const char *const cores[] = { games[g].a, games[g].b };
    for (int c = 0; c < 2; c++) {
        static const char *const regions[] = { "scd_U.brm", "scd_E.brm", "scd_J.brm" };
        bool cd = g == 2 && !c;
        for (int i = 0; i < (cd ? 3 : 1); i++) {
            uint8_t mark = (uint8_t)(1 + c * 7 + (chance(3) ? 0 : i));
            for (size_t k = 0; k < games[g].size; k++)
                save[k] = (uint8_t)(mark * 31 + (k * 7 >> 3));
            if (g == 2)         /* as a formatted memory ends */
                memset(save + 0x1fc0, 0x5f, 0x40);
            snprintf(path, sizeof(path), SAVES "%s_p2/%s/%s", cores[c], title_, cd ? regions[i] : "Kit.srm");
            if (chance(5))
                there(path, save, games[g].size, NEXT_DAMAGE);
        }
        if (!g && chance(2)) {
            snprintf(path, sizeof(path), SAVES "%s_p2/%s/Kit.rtc", cores[c], title_);
            there(path, save, c ? 48 : 8, NEXT_DAMAGE);
        }
        for (size_t r = 0; r < ROWS; r++)
            if (!strcmp(rows[r].folder, games[g].folder) && !strcmp(rows[r].core, cores[c])) {
                size_t n = resume(state, save, games[g].size);
                static const char *const names[] = { "Kit.state.auto", "Kit.state", "Kit.state1", "Kit.state1.png" };
                for (int i = 0; i < 4; i++)
                    if (chance(2)) {
                        snprintf(path, sizeof(path), STATES "%s/%s/%s", rows[r].states, title_, names[i]);
                        there(path, state, n - (size_t)i * 8, NEXT_DAMAGE);
                    }
                if (g == 1 && c && chance(2)) {
                    snprintf(file, sizeof(file), "%zu 1797000000 Kit.state\n%zu 1797001000 Kit.state1\n", n - 8, n - 16);
                    snprintf(path, sizeof(path), STATES "%s/%s/" CARRIED, rows[r].states, title_);
                    size_t size;
                    uint8_t *bytes = damaged(file, strlen(file), NEXT_DAMAGE, &size);
                    card_put(path, bytes, size);
                    free(bytes);
                }
            }
    }
    int to = (int)chance(2);
    static char rom_path[200], title_word[100];
    snprintf(rom_path, sizeof(rom_path), "%s/storage/roms/%s", card.root, title_);
    snprintf(title_word, sizeof(title_word), "%s", title_);
    words[0] = "bird-carry", words[1] = (char *)games[g].folder, words[2] = title_word, words[3] = rom_path;
    words[4] = (char *)cores[to], words[5] = chance(4) ? (char *)cores[!to] : chance(2) ? "-" : "?";
    setenv("ANSWERS", chance(6) ? "cccc" : chance(2) ? "ssss" : "bbbb", 1);
    if (chance(3)) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(card.fault <= OPEN_FAILS ? 60 : 90);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    doing("%s to %s from %s, file %d %s, answers %s, fault %d at call %d%s", title_, words[4], words[5], damaged_file, damage_names[how],
          getenv("ANSWERS"), card.fault, card.at, card.on ? " and on" : "");
    for (int again = 0; again < 2; again++) {
        int result = in_child(runs, NULL);
        card.fault = NO_FAULT;
        for (int i = 0; i < count; i++) {
            char in[500];
            const uint8_t *bytes = put_there[i].bytes;
            size_t n = put_there[i].size;
            snprintf(in, sizeof(in), "%s", put_there[i].path);
            *strrchr(in, '/') = 0;
            bool nothing = !n || ((!*bytes || *bytes == 255) && !memcmp(bytes, bytes + 1, n - 1)) ||
                (g == 2 && !*bytes);
            /* Every position here predates the switch. The old lists have no proof of a copy. */
            if (!nothing && !somewhere(in, bytes, n))
                bad("%s is gone after status %d, start %d", put_there[i].path + 19, result, again);
        }
        if (result >= 0 && result != GO_BACK && result != CARD_LOST && result)
            bad("status %d", result);
    }
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { saves_case, list_case };
    kinds[kind_of(2)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
