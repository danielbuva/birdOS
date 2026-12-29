/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Battery history (apps/battery): damaged journals, a journal that is trimmed on
 * a card that fails, and its pages under any buttons. */
#include "fingers.h"
#define main battery_main
#include "../../../apps/battery/battery.c"
#undef main

#define STATE "/storage/bird-data/Bird/state/"

static char marks_text[400000], plays_text[60000];

static size_t make_marks(int count)
{
    size_t n = 0;
    long up = 100;
    int left = 100;
    for (int i = 0; i < count; i++) {
        static const char types[] = "aaaaaaasw";
        up += 60 + chance(900);
        left = left ? left - (int)chance(2) : 100;
        n += (size_t)sprintf(marks_text + n, "%c %08x %ld %lld %d %c\n", types[i % 9], 0x1a2b3c4d + i / 200, up, 1750000000LL + up, left, chance(9) ? 'd' : 'c');
    }
    return n;
}

static size_t make_plays(int count)
{
    size_t n = 0;
    long up = 200;
    for (int i = 0; i < count; i++) {
        up += 500 + chance(3000);
        n += (size_t)sprintf(plays_text + n, "g %08x %ld %lld /storage/roms/SNES/Game %d.sfc\n", 0x1a2b3c4d + i / 20, up, 1750000000LL + up, i % 30);
        up += 400 + chance(5000);
        n += (size_t)sprintf(plays_text + n, "e %08x %ld %lld\n", 0x1a2b3c4d + i / 20, up, 1750000000LL + up);
    }
    return n;
}

/* Marks whose numbers are whole and mean nothing. */
static size_t make_nonsense(void)
{
    static const char *const numbers[] = { "0", "1", "100", "1750000000", "4102444799", "4102444800", "9223372036854775807", "99999999999999999999999", "-9223372036854775808" };
    size_t n = 0;
    for (int i = 0; i < 12; i++)
        n += (size_t)sprintf(marks_text + n, "%c 1a2b3c4d %s %s %d d\n", "asw"[chance(3)], numbers[chance(9)], numbers[chance(9)], 100 - (int)chance(20));
    return n;
}

static int showing(void *data)
{
    presses_left = 12;
    return battery_main(1, (char *[]){ "battery", NULL });
}

static void pages_case(void)
{
    enum damage how = chance(3) ? chance(DAMAGES) : NUMBER;
    int which = (int)chance(4);
    struct { const char *path; const void *bytes; size_t size; } files[] = {
        { STATE "battery-log", marks_text, make_marks(1 + (int)chance(chance(3) ? 9 : 600)) },
        { STATE "play-log", plays_text, make_plays(1 + (int)chance(60)) },
        { "/run/bird/battery/capacity", "57\n", 3 }, { "/run/bird/battery/status", "Discharging\n", 12 } };
    size_t size;
    if (!chance(5))
        which = -1, files[0].size = make_nonsense();
    setenv("BIRD_BATTERY_SYS", "/run/bird/battery", 1);
    setenv("BIRD_BATTERY_EPOCH", "1750040000", 1);
    for (int i = 0; i < 4; i++) {
        uint8_t *bytes = damaged(files[i].bytes, files[i].size, i == which ? how : INTACT, &size);
        for (int more = (int)chance(6); i == which && how == NUMBER && more--;) {
            uint8_t *again = damaged(bytes, size, how, &size);
            free(bytes);
            bytes = again;
        }
        card_put(files[i].path, bytes, size);
        free(bytes);
    }
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(2);
        card.at = 1 + (int)chance(9);
        card.on = chance(2);
    }
    doing("pages: file %d %s, fault %d at call %d", which, damage_names[how], card.fault, card.at);
    in_child(showing, NULL);
}

static int trimming(void *data)
{
    history_marks(&history, STATE "battery-log", TRIM_BYTES);
    return 0;
}

/* The newer half stays, or all of it. */
static void trim_case(void)
{
    size_t n = make_marks(8200 + (int)chance(1500)), now = 0;
    card_put(STATE "battery-log", marks_text, n);
    card.fault = READ_FAILS + chance(POWER_CUT);
    if (chance(2))
        card.fault = POWER_CUT;
    card.at = 1 + (int)chance(card.fault == POWER_CUT ? 40 : 60);
    card.on = card.fault != POWER_CUT && chance(2);
    bool to_the_end = card.fault == POWER_CUT && chance(2);
    if (to_the_end)
        card.at = 1000;         /* just after the last call */
    doing("trim of %zu bytes, fault %d at call %d%s", n, card.fault, card.at, card.on ? " and on" : "");
    in_child(trimming, NULL);
    card.fault = NO_FAULT;
    char *after = card_get(STATE "battery-log", &now);
    if (!after || now < TRIM_BYTES / 2 - 300 || memcmp(after + now - 20000, marks_text + n - 20000, 20000) || memchr(after, 0, now))
        bad("the newer marks are gone, %zu bytes are left", after ? now : 0);
    free(after);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { pages_case, trim_case };
    kinds[kind_of(2)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
