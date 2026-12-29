/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * PSP saves (tools/system/bird-psp.h): cut in the middle, with a damaged note,
 * on a card that fails or is full. The files of one save are all old or all
 * new, or the note that can make them so is still there. */
#include "card.h"

int psp_saves(const char *saves, int mark);
int psp_starts(const char *saves);

#define SAVES "/storage/roms/PSP/PSP/SAVEDATA"
#define NOTE SAVES "/.bird-save-note"
#define LOST SAVES "/.bird-save-lost"
static const char *const names[] = { "PARAM.SFO", "ICON0.PNG", "DATA.BIN" };
static int mark;

static int saves(void *unused) { return psp_saves(card_path(SAVES), mark) ? 0 : 1; }
static int starts(void *unused) { return psp_starts(card_path(SAVES)) ? 0 : 1; }

/* The mark that all files have, 0 when there is none, -1 when they differ. */
static int all(void)
{
    int found = -2;
    for (int i = 0; i < 3; i++) {
        char path[200];
        size_t size = 0;
        snprintf(path, sizeof(path), SAVES "/GAME01/%s", names[i]);
        char *text = card_get(path, &size);
        int now = text && size ? (uint8_t)*text : 0;
        for (size_t k = 1; k < size; k++)
            if ((uint8_t)text[k] != now)
                now = 255;
        free(text);
        if (found != -2 && now != found)
            return -1;
        found = now;
    }
    return found;
}

static void one_case(void)
{
    card_put_folder(SAVES "/GAME01");
    mark = 1;
    if (in_child(saves, NULL) || all() != 1) {
        bad("the first save failed");
        return;
    }
    bool earlier = !chance(6);
    if (earlier)
        card_put_text(LOST, "an earlier one\n");
    mark = 2;
    card.fault = chance(3) ? POWER_CUT : READ_FAILS + chance(4);
    card.at = 1 + (int)chance(80);
    card.on = card.fault != POWER_CUT && chance(2);
    enum fault fault = card.fault;
    int result = in_child(saves, NULL);
    card.fault = NO_FAULT;
    int after = all();
    size_t size = 0, note_size = 0;
    char *note = card_get(NOTE, &note_size);
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    char *bytes = note ? (char *)damaged(note, note_size, how, &size) : NULL;
    if (note)
        card_put(NOTE, bytes, size);
    doing("fault %d at call %d%s, status %d, then %s, note %s", fault, card.at, card.on ? " and on" : "", result,
          after < 0 ? "a mixture" : after == 2 ? "new" : "old", note ? damage_names[how] : "none");
    if (after == 0 || after == 255)
        bad("the save is gone");
    if (!result && after != 2)
        bad("said saved and is not");
    if (after < 0 && !note)
        bad("two halves and no note");
    /* A folder read by a card that fails now and then. */
    if (chance(2)) {
        card.seen = 0, card.hit = false;
        card.fault = chance(2) ? POWER_CUT : READ_FAILS + chance(4), card.at = 1 + (int)chance(60), card.on = false;
        in_child(starts, NULL);
        card.fault = NO_FAULT, card.hit = false;
    }
    result = in_child(starts, NULL);
    int last = all();
    bool same = bytes && note_size == size && !memcmp(note, bytes, size);
    if (after < 0 && last < 0) {
        /* Nothing could make it whole. The note has all the bytes, but for the damaged ones. */
        if (same)
            bad("a whole note did not help");
        else if (size > 24 && memcmp(bytes, (char[24]){0}, 24) &&
                 !card_is(earlier ? LOST "-2" : LOST, bytes, size) && !card_is(NOTE, bytes, size))
            bad("two halves, and the note is gone");
    } else if (after >= 0 && last < 0)
        bad("the next start mixed two saves");
    if (earlier && !card_is(LOST, "an earlier one\n", 15))
        bad("an earlier note was replaced");
    mark = 3;
    if (!result && (in_child(saves, NULL) || all() != 3))
        bad("the save after it failed");
    free(note), free(bytes);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
