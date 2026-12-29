/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The Files app (apps/files): copying and moving on a card that fails. What it
 * calls done is done, whole, and nothing is ever lost. Also its screens under
 * any buttons. */
#include "fingers.h"
#define main files_main
#include "../../../apps/files/files.c"
#undef main

#define ROOT "/storage/bird-data"
#define PARTS 9
static const char *const parts[PARTS] = { "a.txt", "b.bin", "deep/c.txt", "deep/d.txt", "deep/er/e.txt", "deep/er/f \xc3\xa9.txt", "last/g.txt", "h.txt", "last/i.txt" };
static bool moving;

static size_t content(char *out, int i)
{
    size_t n = i == 1 ? 300000 : 40 + (size_t)i * 900;
    for (size_t k = 0; k < n; k++)
        out[k] = (char)('a' + (k + (size_t)i) % 23);
    return n;
}

static int job_of(void *data)
{
    char *args[] = { moving ? "move" : "copy", "ROMS/GBA", "MEDIA/Set", "MEDIA/One.txt", NULL };
    return job(4, args);
}

static bool part_is(const char *folder, int i)
{
    static char text[300000];
    char path[600];
    size_t n = content(text, i);
    snprintf(path, sizeof(path), ROOT "/%s/%s", folder, parts[i]);
    return card_is(path, text, n);
}

static void job_case(void)
{
    static char text[300000];
    char path[600];
    bool one_there = chance(2);
    moving = !chance(3);
    card_put_folder("/run/bird");
    card_put_folder(ROOT "/ROMS/GBA");
    for (int i = 0; i < PARTS; i++) {
        size_t n = content(text, i);
        snprintf(path, sizeof(path), ROOT "/MEDIA/Set/%s", parts[i]);
        card_put(path, text, n);
    }
    card_put_text(ROOT "/MEDIA/One.txt", "one");
    if (one_there)
        card_put_text(ROOT "/ROMS/GBA/One.txt", "another");
    if (!chance(6)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault == READ_FAILS ? 45 : card.fault == OPEN_FAILS ? 30 : 60);
        card.on = card.fault != POWER_CUT && chance(2);
        if (card.fault < WRITE_FAILS && chance(3) == 0)
            card.only = chance(2) ? "/deep" : "/er";
    }
    const char *only = card.only;
    doing("%s, fault %d at call %d%s%s%s", moving ? "move" : "copy", card.fault, card.at, card.on ? " and on" : "", only ? " in " : "", only ? only : "");
    int result = in_child(job_of, NULL);
    card.fault = NO_FAULT, card.only = NULL;
    for (int i = 0; i < PARTS; i++) {
        bool here = part_is("MEDIA/Set", i), there = part_is("ROMS/GBA/Set", i);
        if (moving ? !here && !there : !here)
            bad("%s is gone", parts[i]);
        if (!result && !there)
            bad("said to be done, but %s is missing", parts[i]);
    }
    if (!card_is(ROOT "/MEDIA/One.txt", "one", 3) && !(moving && card_is(one_there ? ROOT "/ROMS/GBA/One (2).txt" : ROOT "/ROMS/GBA/One.txt", "one", 3)))
        bad("One.txt is gone");
    if (one_there && !card_is(ROOT "/ROMS/GBA/One.txt", "another", 7))
        bad("the other One.txt is gone");
}

static int looking(void *data)
{
    presses_left = 80;
    return files_main(1, (char *[]){ "files", NULL });
}

static void looking_case(void)
{
    for (int i = 0; i < 30; i++) {
        char path[600];
        snprintf(path, sizeof(path), ROOT "/%s%d%s", chance(2) ? "ROMS/GBA/" : "Saves/", i, chance(2) ? " \xff\xfe name.gba" : ".bird-3");
        card_put_text(path, "x");
    }
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(20);
        card.on = chance(2);
    }
    doing("screens, fault %d at call %d", card.fault, card.at);
    in_child(looking, NULL);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { job_case, looking_case };
    kinds[kind_of(2)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
