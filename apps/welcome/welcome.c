// SPDX-License-Identifier: GPL-2.0-or-later
/* The welcome on a new card: at most three cards, in the colours of the look in
 * use (apps/welcome/README.md).
 *
 *   welcome [--language] [--games] [--child]
 *
 * --language  nobody has asked yet: ask, if the card holds a language
 * --games     the card has no games: say how to add them
 * --child     the chosen look is for children: say how to lock the menu
 *
 * A chosen language is printed as "language CODE" (no code: English); the caller
 * writes the setting. Exit 0: finished or skipped. 1: the person has not seen it
 * through, so show it again. */
#include "bird-kit.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define COUNT(a) ((int)(sizeof(a) / sizeof(*(a))))

/* Each language in its own name, so nobody needs English to find theirs. */
static const struct { const char *code, *name; } languages[] = {
    { "", "ENGLISH" }, { "es", "ESPAÑOL" }, { "pt", "PORTUGUÊS" },
    { "fr", "FRANÇAIS" }, { "de", "DEUTSCH" }, { "it", "ITALIANO" },
};
static int held[COUNT(languages)], holding;

static void find_languages(void)
{
    const char *folder = getenv("KIT_WORDS");
    char path[256];
    if (!folder)
        folder = "/storage/bird-data/Bird/languages";
    held[holding++] = 0;
    for (int i = 1; i < COUNT(languages); i++) {
        snprintf(path, sizeof(path), "%s/%s.birdlang", folder, languages[i].code);
        if (!access(path, R_OK))
            held[holding++] = i;
    }
}

enum card { LANGUAGE, BUTTONS, GAMES };

/* A line at the menu's size, or small when a translation is too long for that. */
static void line(int x, int y, uint32_t color, const char *text)
{
    const char *words = kit_word(text);
    int room = 670 - x, scale = kit_text_width(words, 3) <= room ? 3 : 2;
    kit_text_cut(x, y + (scale == 2 ? 4 : 0), room, scale, color, words);
}

static void draw(enum card card, int at, int cards, int selected, bool child)
{
    bool last = at + 1 == cards;
    char place[16];
    snprintf(place, sizeof(place), "%d / %d", at + 1, cards);
    kit_page(card == LANGUAGE ? "LANGUAGE / IDIOMA" : card == BUTTONS ? "THE BUTTONS" : "ADD YOUR GAMES");
    if (cards > 1)
        kit_text_right(654, 26, 3, KIT_BAR_TEXT, place);
    if (card == LANGUAGE) {
        for (int i = 0; i < holding; i++) {
            int y = 120 + i * 52;
            if (i == selected)
                kit_fill(50, y - 10, 620, 46, KIT_ACTIVE);
            kit_text(110, y, 3, i == selected ? KIT_ACTIVE_TEXT : KIT_TEXT, languages[held[i]].name);
        }
        kit_help("A CHOOSE  START SKIP");
    } else if (card == BUTTONS) {
        static const char *const row[][2] = {
            { "A", "OPEN SOMETHING" }, { "B", "GO BACK" }, { "Y", "FAVORITE" }, { "MENU", "RECENT" },
            { "SELECT + START", "LEAVE A GAME" }, { "MENU + VOLUME", "BRIGHTNESS" },
        };
        for (int i = 0; i < COUNT(row); i++) {
            kit_text(60, 100 + i * 46, 3, KIT_QUIET, kit_word(row[i][0]));
            line(340, 100 + i * 46, KIT_TEXT, row[i][1]);
        }
        if (child) {
            kit_text_center(380, 2, KIT_QUIET, "FOR A CHILD, LOCK THE MENU:");
            kit_text_center(406, 2, KIT_TEXT, "L1 L2 R1 R2 + SELECT");
        }
        kit_help(last ? at ? "A DONE  B BACK" : "A DONE" : at ? "A NEXT  B BACK  START SKIP" : "A NEXT  START SKIP");
    } else {
        static const char *const step[] = {
            "QUIT, THEN SHUTDOWN", "PUT THE CARD IN A COMPUTER",
            "COPY GAMES INTO BIRD-DATA/ROMS", "CARD BACK, TURN IT ON",
        };
        for (int i = 0; i < COUNT(step); i++) {
            char number[2] = { (char)('1' + i), 0 };
            kit_text(60, 130 + i * 58, 3, KIT_QUIET, number);
            line(100, 130 + i * 58, KIT_TEXT, step[i]);
        }
        kit_help("A DONE  B BACK  START SKIP");
    }
}

int main(int argc, char **argv)
{
    bool ask = false, games = false, child = false;
    for (int i = 1; i < argc; i++) {
        ask |= !strcmp(argv[i], "--language");
        games |= !strcmp(argv[i], "--games");
        child |= !strcmp(argv[i], "--child");
    }
    if (!kit_open(0))
        return 1;
    enum card card[3];
    int cards = 0, at = 0, selected = 0, last = -1;
    if (ask)
        find_languages();
    if (holding > 1)
        card[cards++] = LANGUAGE;
    card[cards++] = BUTTONS;
    if (games)
        card[cards++] = GAMES;
    int status = 0;
    for (;;) {
        if (at != last || card[at] == LANGUAGE)
            draw(card[at], at, cards, selected, child);
        last = at;
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT) {
            status = 1;
            break;
        }
        if (e.type == KIT_POSTED || e.type == KIT_TIME)
            continue;
        if (e.code == KIT_START)
            break;
        if (card[at] == LANGUAGE && (e.code == KIT_UP || e.code == KIT_DOWN))
            selected = (selected + (e.code == KIT_UP ? holding - 1 : 1)) % holding;
        else if (e.type == KIT_PRESS && e.code == KIT_A) {
            if (card[at] == LANGUAGE) {
                kit_language(languages[held[selected]].code);
                printf("language %s\n", languages[held[selected]].code);
                fflush(stdout);
            }
            if (++at >= cards)
                break;
        } else if (e.type == KIT_PRESS && e.code == KIT_B && at)
            at--;
    }
    kit_close();
    return status;
}
