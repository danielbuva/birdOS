/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Warbler Deck (apps/warbler-deck): what it keeps for the next time, damaged or
 * on a card that fails, its skin, and what the player says of a damaged song,
 * under any buttons. */
#include "fingers.h"
#define main deck_main
#include "../../../apps/warbler-deck/deck.c"
#undef main

#define HOME "/storage/.config/bird-apps/warbler"
#define STATE HOME "/state"
#define SKIN "/storage/media/LISTEN/Warbler/Night.wsz"
static const char state_text[] = "volume 35\nrepeat 1\nshuffle 0\neq 1\ngain 2 -4 6 -8 10 -12 2 4 6 8 10\nskin " SKIN "\n";

static void folders(void)
{
    strcpy(home, HOME), strcpy(app, "/storage/app"), strcpy(media, "/storage/media"), strcpy(run_folder, "/run/bird");
}

static int keeping(void *data)
{
    char chosen[PATH_SIZE];
    folders();
    read_state(chosen, sizeof(chosen));
    find_skins();
    for (int i = 0; i < skin_count; i++)
        if (!strcmp(chosen, skins[i]))
            skin_now = i;
    if (data)
        volume = 50;
    save_state();
    return 0;
}

/* Opened and left: what the person set stays, or the file as it was does. */
static void keeping_case(void)
{
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    size_t size, now_size = 0;
    uint8_t *bytes = damaged(state_text, sizeof(state_text) - 1, how, &size);
    card_put(STATE, bytes, size);
    card_put_text(SKIN, "x");
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(card.fault < WRITE_FAILS ? 3 : 6);
        card.on = card.fault != POWER_CUT && chance(2);
        card.only = chance(2) && card.fault < WRITE_FAILS ? "/state" : NULL;
    }
    doing("kept: %s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    bool folder_fails = card.fault && card.fault < WRITE_FAILS && !card.only;
    in_child(keeping, NULL);
    card.fault = NO_FAULT, card.only = NULL;
    char *after = card_get(STATE, &now_size);
    static const char *const lines[] = { "volume 35\n", "repeat 1\n", "eq 1\n", "gain 2 -4 6 -8 10 -12 2 4 6 8 10\n", "skin " SKIN "\n" };
    for (int i = 0; i < 5 - folder_fails; i++) {
        /* No more than 64 KB is read. What lies behind that is in the copy. */
        const uint8_t *was = memmem(bytes, size < 1 << 16 ? size : 1 << 16, lines[i], strlen(lines[i]));
        if (was && (was == bytes || was[-1] == '\n') && how != TWICE && (!after || !memmem(after, now_size, lines[i], strlen(lines[i]))))
            bad("gone: %.8s", lines[i]);
    }
    bool same = after && now_size == size && !memcmp(after, bytes, size);
    if ((size > 1 << 16 || memchr(bytes, 0, size)) && !same && !card_is(STATE ".damaged", bytes, size))
        bad("no copy of the damaged file");
    free(after);
    free(bytes);
}

static const char *heard;
static size_t heard_size;
static int playing_it(void *data)
{
    presses_left = 40;
    folders();
    if (!own_skin())
        return 3;
    char chosen[PATH_SIZE];
    read_state(chosen, sizeof(chosen));
    find_skins();
    kit_open(0);
    cursor = gather("/storage/media/LISTEN/Set/Song 2.mp3");
    playing = cursor, idle = 0;
    char *text = strndup(heard, heard_size), *rest = text, *one;
    while ((one = strsep(&rest, "\n")))
        take_line(one);
    draw();
    for (int i = 0; i < 40 && !leaving; i++) {
        press((int)chance(KIT_BUTTONS));
        tick();
        draw();
    }
    return 0;
}

static void playing_case(void)
{
    static struct wb_skin whole;
    static const char lines[] =
        "{\"event\":\"property-change\",\"name\":\"metadata/by-key/title\",\"data\":\"A \\u00e9 \\\"song\\\"\"}\n"
        "{\"event\":\"property-change\",\"name\":\"media-title\",\"data\":\"Song\"}\n"
        "{\"event\":\"property-change\",\"name\":\"duration\",\"data\":212.4}\n"
        "{\"event\":\"property-change\",\"name\":\"audio-bitrate\",\"data\":320000}\n"
        "{\"event\":\"property-change\",\"name\":\"audio-params/samplerate\",\"data\":44100}\n"
        "{\"event\":\"property-change\",\"name\":\"audio-params/channel-count\",\"data\":2}\n"
        "{\"data\":61.2,\"request_id\":11,\"error\":\"success\"}\n";
    size_t size;
    whole.magic = WB_MAGIC, whole.pixels = WB_PIXELS;
    enum damage how = chance(DAMAGES);
    int which = (int)chance(3);
    uint8_t *bytes = damaged(&whole, sizeof(whole), which == 0 ? how : INTACT, &size);
    card_put("/storage/app/own.skin", bytes, size);
    free(bytes);
    bytes = damaged(state_text, sizeof(state_text) - 1, which == 1 ? how : INTACT, &size);
    card_put(STATE, bytes, size);
    free(bytes);
    for (int i = 0; i < 5; i++) {
        char path[100];
        sprintf(path, "/storage/media/LISTEN/Set/Song %d\xc3.mp3", i);
        card_put_text(path, "x");
    }
    heard = (char *)damaged(lines, sizeof(lines) - 1, which == 2 ? chance(2) ? NUMBER : how : INTACT, &heard_size);
    doing("playing: %d %s", which, damage_names[how]);
    in_child(playing_it, NULL);
    free((void *)heard);
}

static void one_case(void)
{
    static void (*const kinds[])(void) = { keeping_case, playing_case };
    kinds[kind_of(2)]();
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
