/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The playtime pages and the page of the limits (apps/playtime/screen.c) under
 * any buttons, with damaged totals, pictures, names and limits. */
#include "fingers.h"
#define main screen_main
#include "../../../apps/playtime/screen.c"
#undef main

#define STATE "/storage/bird-data/Bird/state/"
#define TOTALS HOME_DIR "/playtime-totals"
#define ART "/storage/bird-data/Bird/app-files/scraper/SNES"
#define NAMES "/storage/bird-data/Bird/players/names"
#define LIMIT STATE "play-limit"
#define NOON 1797940800LL       /* 2026-12-22 12:00 UTC */

static struct { struct art_head head; struct art_entry entry[12]; } table;
static uint8_t blocks[200000];

static void make_art(void)
{
    char path[100];
    memset(&table, 0, sizeof(table));
    table.head.magic = ART_MAGIC, table.head.serial = 1 + chance(5), table.head.count = 12;
    for (int i = 0; i < 12; i++) {
        struct art_entry *e = &table.entry[i];
        sprintf(path, ROMS "SNES/Game %d.sfc", i);
        e->game = art_hash(path);
        e->width = (art_u16)(1 + chance(ART_WIDTH)), e->height = (art_u16)(1 + chance(ART_HEIGHT));
        e->at = chance(200);
        if (!chance(4)) {       /* a whole table with numbers that mean nothing */
            static const art_u32 wide[] = { 0, 1, 2, 65535, 289, 273, 0xffffffff, 0x80000000 };
            *(chance(2) ? &e->width : &e->height) = (art_u16)wide[chance(8)];
            e->at = wide[chance(8)];
        }
    }
    for (int i = 1; i < 12; i++)
        for (int k = i; k && table.entry[k].game < table.entry[k - 1].game; k--) {
            struct art_entry other = table.entry[k];
            table.entry[k] = table.entry[k - 1], table.entry[k - 1] = other;
        }
    table.head.sum = art_sum(&table.head);
}

static size_t make_totals(char *out)
{
    /* Numbers that a whole line can hold and no day, game or handheld has. */
    static const char *const numbers[] = { "0", "-1", "00000001", "20261399", "20260231", "99991231", "20261200",
                                           "2147483647", "9223372036854775807", "-9223372036854775808" };
    size_t n = (size_t)sprintf(out, "bird-playtime 1\nb c0000001\n");
    const char *who = chance(3) ? "" : "@2 ";
    for (int i = 0; i < 12; i++) {
        int day = 20261201 + (int)chance(22);
        n += (size_t)sprintf(out + n, "d %d %d %d\n", day, 4000 + i, 2000 + i);
        n += (size_t)sprintf(out + n, "t %d %d %lld %s" ROMS "SNES/Game %d.sfc\nf %lld %s" ROMS "SNES/Game %d.sfc\n",
                             5000 + i, i + 1, NOON - 900000 + i, who, i, NOON - 9900000 + i, who, i);
        n += (size_t)sprintf(out + n, "p %d %d %s" ROMS "SNES/Game %d.sfc\n", day, 500 + i, who, i);
        if (!chance(3))
            n += (size_t)sprintf(out + n, "p %s %s " ROMS "SNES/Game %d.sfc\n", numbers[chance(10)], numbers[chance(10)], i);
        if (!chance(3))
            n += (size_t)sprintf(out + n, "t %s %s %s " ROMS "%s\n", numbers[chance(10)], numbers[chance(10)],
                                 numbers[chance(10)], chance(2) ? "x" : "/");
        if (!chance(5))
            n += (size_t)sprintf(out + n, "p 20261220 100 %s\n", chance(2) ? "x" : "@2 ");
        if (!chance(5))
            n += (size_t)sprintf(out + n, "d %s %s %s\n", numbers[chance(10)], numbers[chance(10)], numbers[chance(10)]);
    }
    return n;
}

static int showing(void *page)
{
    presses_left = page ? 40 : 60;
    return screen_main(page ? 2 : 1, (char *[]){ "playtime", page, NULL });
}

static void surroundings(void)
{
    setenv("BIRD_PLAYTIME_BOOT", "ffffffff", 1);
    setenv("BIRD_PLAYTIME_UPTIME", "50", 1);
    card_put_folder(HOME_DIR);
    setenv("BIRD_PLAYTIME_EPOCH", chance(8) ? "1797941000" : "100", 1);
}

static void pages_case(void)
{
    static char totals_text[20000];
    enum damage how = chance(6) ? chance(DAMAGES) : NUMBER;
    int which = (int)chance(6);
    make_art();
    for (size_t i = 0; i < sizeof(blocks); i++)
        blocks[i] = (uint8_t)chance(256);
    static const char names[] = "1\tAna\tface\n2\tBen/\xc3\xa9\tface\n";
    struct { const char *path; const void *bytes; size_t size; } files[] = {
        { TOTALS, totals_text, make_totals(totals_text) }, { ART ".a", &table, sizeof(table) },
        { ART ".pix", blocks, sizeof(blocks) }, { NAMES, names, sizeof(names) - 1 },
        { STATE "player", "2\n", chance(2) ? 2 : 0 } };
    for (int i = 0; i < 5; i++) {
        size_t size;
        uint8_t *bytes = damaged(files[i].bytes, files[i].size, i == which || (i == 0 && which == 5) ? how : INTACT, &size);
        card_put(files[i].path, bytes, size);
        free(bytes);
    }
    surroundings();
    if (!chance(4)) {
        card.fault = READ_FAILS + chance(4);
        card.at = 1 + (int)chance(12);
        card.on = chance(2);
    }
    doing("pages: file %d %s, fault %d at call %d", which, damage_names[how], card.fault, card.at);
    in_child(showing, NULL);
}

/* Every line is one that the page writes, and so is their order: nothing is lost with it. */
static bool plain(const uint8_t *bytes, size_t n)
{
    char text[200], again[200], code[8] = "";
    int daily = -1, bedtime = -1, morning = -1, sleep = -1;
    if (n >= sizeof(text) || memchr(bytes, 0, n))
        return false;
    memcpy(text, bytes, n), text[n] = 0;
    char *bed = strstr(text, "bedtime=");
    if (sscanf(text, "daily=%d", &daily) != 1 || (bed && sscanf(bed, "bedtime=%d", &bedtime) != 1))
        return false;
    char *rest = strstr(text, "morning=");
    if (!rest || sscanf(rest, "morning=%d\nsleep=%d\ncode=%7[A-Z]", &morning, &sleep, code) < 2)
        return false;
    int at = snprintf(again, sizeof(again), "daily=%d\n", daily);
    if (bed)
        at += snprintf(again + at, sizeof(again) - at, "bedtime=%04d\n", bedtime);
    snprintf(again + at, sizeof(again) - at, "morning=%04d\nsleep=%d\ncode=%s\n", morning, sleep, code);
    return !strcmp(again, text) && (!*code || strlen(code) == 4) && bedtime / 100 < 24 &&
           bedtime % 100 < 60 && morning >= 0 && morning / 100 < 24 && morning % 100 < 60;
}

static void limits_case(void)
{
    static const char *const good[] = { "daily=60\nbedtime=2230\nmorning=0700\nsleep=1\ncode=\n",
                                        "daily=0\nbedtime=2230\nmorning=0700\nsleep=0\ncode=\n",
                                        "daily=60\nmorning=0700\nsleep=0\ncode=BCDE\n" };
    const char *text = good[chance(5) % 3];
    enum damage how = chance(DAMAGES);
    size_t size;
    uint8_t *bytes = damaged(text, strlen(text), how, &size);
    int first = (int)chance(5);
    card_put(LIMIT, bytes, size);
    if (first == 1)
        card_put_text(LIMIT ".damaged", "an earlier one\n");
    surroundings();
    if (first == 2) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(10);
        card.on = chance(2);
        card.only = card.fault <= OPEN_FAILS ? "/play-limit" : NULL;
    }
    doing("limits: %s, fault %d at call %d", damage_names[how], card.fault, card.at);
    in_child(showing, "limits");
    if (card.fault && card.fault <= OPEN_FAILS && card.at == 1 && card.on && !card_is(LIMIT, bytes, size))
        bad("a file that could not be read was changed");
    card.fault = NO_FAULT;
    if (size && !card_is(LIMIT, bytes, size) && !plain(bytes, size) && first != 1 && !card_is(LIMIT ".damaged", bytes, size))
        bad("what was not understood is gone: %.*s", (int)size, (char *)bytes);
    if (first == 1 && !card_is(LIMIT ".damaged", "an earlier one\n", 15))
        bad("the copy of an earlier damage is gone");
    free(bytes);
}

/* A code that no buttons make must not lock the page for good. */
static int opening(void *data)
{
    kit_open(0);
    read_now();
    return right_code("ENTER CODE", limits().code) ? 0 : 1;
}

static void code_case(void)
{
    static const char *const codes[] = { "AB", "ZZZZ", "B", "BCDEF", "BC\x01" "D", "bcde", "@@@@", "BCDE" };
    char text[80];
    int which = (int)chance(8);
    sprintf(text, "daily=60\ncode=%s\n", codes[which]);
    card_put_text(LIMIT, text);
    surroundings();
    doing("code %s", codes[which]);
    presses_left = 0;           /* nothing is pressed */
    if (in_child(opening, NULL) != (which == 7))
        bad("the page is %s", which == 7 ? "open to anyone" : "closed for good");
}

static void one_case(void)
{
    void (*const kinds[])(void) = { pages_case, limits_case, code_case };
    kinds[kind_of(3)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
