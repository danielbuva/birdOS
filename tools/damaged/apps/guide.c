/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The guide reader: where each guide was left, in a damaged file or on a card
 * that fails, and a damaged guide under any buttons (apps/guide). */
#include "fingers.h"
#include "../../../apps/guide/guide.c"

#define PLACES "/storage/.config/bird-guide/places"
#define GAME "/storage/roms/SNES/Cave Quest (Europe).sfc"
#define BESIDE "/storage/roms/SNES/Cave Quest (Europe).txt"

static size_t make_places(char *out, int count)
{
    size_t n = 0;
    for (int i = 0; i < count; i++)
        n += (size_t)sprintf(out + n, "%c\t/storage/media/READ/Guides/Guide %d.txt\t%d\t%d\n", i % 4 ? 'P' : 'G', i, i * 977, i % 2);
    return n;
}

static int remembering(void *data)
{
    keep_place("/storage/media/READ/Guides/New.txt", 12345, 1);
    return 0;
}

static int recalling(void *data)
{
    struct place p = place_of("/storage/media/READ/Guides/New.txt");
    return p.at == 12345 && p.size == 1 ? 0 : 3;
}

static void places_case(void)
{
    static char text[60000];
    int count = 1 + (int)chance(300);
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    size_t size, now = 0, n = make_places(text, count);
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(PLACES, bytes, size);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 9 : 12);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    doing("places: %s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    bool failed = card.fault;
    in_child(remembering, NULL);
    card.fault = NO_FAULT;
    char *after = card_get(PLACES, &now), line[200];
    int lines = 0;      /* only the newest 400 are kept, on purpose */
    for (size_t i = 0; i < size; i++)
        lines += bytes[i] == '\n';
    for (int i = 0; lines <= 400 && i < count; i++) {
        size_t length = (size_t)sprintf(line, "%c\t/storage/media/READ/Guides/Guide %d.txt\t%d\t%d\n", i % 4 ? 'P' : 'G', i, i * 977, i % 2);
        const uint8_t *at = memmem(bytes, size, line, length);
        if (at && (at == bytes || at[-1] == '\n') && (!after || !memmem(after, now, line, length)))
            bad("place %d is gone", i);
    }
    if (memchr(bytes, 0, size) && !card_is(PLACES, bytes, size) && !card_is(PLACES ".damaged", bytes, size))
        bad("no copy of the damaged places");
    if (!failed && in_child(recalling, NULL) > 0)
        bad("the new place was not kept");
    free(after);
    free(bytes);
}

static int reading(void *data)
{
    presses_left = 60;
    kit_open(0);
    guide_open(GAME);
    guide_has(GAME);
    return 0;
}

static void reading_case(void)
{
    static char text[120000];
    size_t n = 0, size;
    int lines = 1 + (int)chance(600), wide = 20 + (int)chance(160);
    for (int i = 0; i < lines && n + 400 < sizeof(text); i++)
        n += (size_t)sprintf(text + n, i % 40 ? "%.*s\n" : "== Part %.*s ==\n", i % 40 ? (int)chance((uint32_t)wide) : 9,
                             "Go left at the \tstone, then up. Pok\xc3\xa9 balls | --- | \xe2\x98\x85 are behind the tree. "
                             "Take the key and come back; the door in the second room is open now, and the lift works again.");
    enum damage how = chance(DAMAGES);
    uint8_t *bytes = damaged(text, n, how, &size);
    card_put(BESIDE, bytes, size);
    free(bytes);
    snprintf(text, sizeof(text), "P\t" BESIDE "\t%s\t%s\n", chance(2) ? "5000" : "-400000", chance(2) ? "1" : "99999999999");
    bytes = damaged(text, strlen(text), chance(2) ? INTACT : chance(DAMAGES), &size);
    card_put(PLACES, bytes, size);
    free(bytes);
    doing("reading: %s, %d lines", damage_names[how], lines);
    in_child(reading, NULL);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { places_case, reading_case };
    kinds[kind_of(2)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
