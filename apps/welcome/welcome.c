// SPDX-License-Identifier: GPL-2.0-or-later
/* The welcome on a new card: at most three cards, in the colours of the look in
 * use (apps/welcome/README.md).
 *
 *   welcome [--language] [--games] [--sharing] [--child] [--warm]
 *
 * --language  nobody has asked yet: ask, if the card holds a language
 * --games     the card has no games: say how to add them
 * --sharing   the card has File sharing: offer games over Wi-Fi first
 * --child     the chosen look is for children: say how to lock the menu
 * --warm      the other draft: the quail says hello, and one button to try
 *             (dani picks one of the two, then the other goes)
 *
 * A chosen language is printed as "language CODE" (no code: English); the caller
 * writes the setting. Exit 0: finished or skipped. 1: the person has not seen it
 * through, so show it again. */
#include "bird-kit.h"
#include "quail.h"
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

static bool sharing;

/* How games get onto the card, from y down. */
static void add_games(int y)
{
    if (sharing) {
        kit_text_center(y, 3, KIT_TEXT, "SEND THEM OVER WI-FI");
        kit_text_center(y + 38, 2, KIT_ACTIVE, "MANAGE > NETWORK > FILE SHARING");
        kit_text_center(y + 100, 2, KIT_QUIET, "OR PUT THE CARD IN A COMPUTER AND COPY THEM INTO");
        kit_text_center(y + 124, 2, KIT_QUIET, "BIRD-DATA/ROMS");
        return;
    }
    static const char *const step[] = {
        "QUIT, THEN SHUTDOWN", "PUT THE CARD IN A COMPUTER",
        "COPY GAMES INTO BIRD-DATA/ROMS", "CARD BACK, TURN IT ON",
    };
    for (int i = 0; i < COUNT(step); i++) {
        char number[2] = { (char)('1' + i), 0 };
        kit_text(60, y + i * 46, 3, KIT_QUIET, number);
        line(100, y + i * 46, KIT_TEXT, step[i]);
    }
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
            { "A", "OPEN SOMETHING" }, { "B", "GO BACK" }, { "Y", "FAVORITE" }, { "MENU", "QUICK PANEL" },
            { "SELECT + START", "LEAVE A GAME" },
        };
        for (int i = 0; i < COUNT(row); i++) {
            kit_text(60, 100 + i * 46, 3, KIT_QUIET, kit_word(row[i][0]));
            line(340, 100 + i * 46, KIT_TEXT, row[i][1]);
        }
        kit_text_center(340, 2, KIT_QUIET, "BRIGHTNESS, WI-FI AND SLEEP ARE IN THE QUICK PANEL");
        if (child) {
            kit_text_center(380, 2, KIT_QUIET, "FOR A CHILD, LOCK THE MENU:");
            kit_text_center(406, 2, KIT_TEXT, "L1 L2 R1 R2 + SELECT");
        }
        kit_help(last ? at ? "A DONE  B BACK" : "A DONE" : at ? "A NEXT  B BACK  START SKIP" : "A NEXT  START SKIP");
    } else {
        add_games(120);
        kit_help("A DONE  B BACK  START SKIP");
    }
}

/* ---- The warm draft ---- */

static void bird(const uint32_t *runs, int count, int x, int y)
{
    static uint32_t pixels[QUAIL_SIZE * QUAIL_SIZE];
    for (int i = 0, at = 0; i < count; i += 2)
        for (uint32_t n = 0; n < runs[i]; n++)
            pixels[at++] = runs[i + 1];
    kit_image(x, y, QUAIL_SIZE, QUAIL_SIZE, pixels, QUAIL_SIZE, 1);
}
#define BIRD(pose, x, y) bird(quail_##pose, COUNT(quail_##pose), x, y)

enum warm { HELLO, TRY, MORE };

static int warm(bool games, bool child)
{
    enum warm card[3] = { HELLO, TRY };
    int cards = 2, at = 0, chosen = 0;
    bool tried = false;
    if (games)
        card[cards++] = MORE;
    for (;;) {
        bool last = at + 1 == cards;
        kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
        if (card[at] == HELLO) {
            BIRD(hello, (KIT_W - QUAIL_SIZE) / 2, 50);
            kit_text_center(248, 5, KIT_TEXT, "HELLO!");
            kit_text_center(312, 3, KIT_QUIET, "THIS IS YOUR HANDHELD.");
            if (holding > 1) {
                char pick[64];
                snprintf(pick, sizeof(pick), "<  %s  >", languages[held[chosen]].name);
                kit_text_center(372, 3, KIT_ACTIVE, pick);
            }
            kit_help("A HELLO  START SKIP");
        } else if (card[at] == TRY) {
            if (tried) {
                BIRD(excited, (KIT_W - QUAIL_SIZE) / 2, 40);
                kit_text_center(232, 3, KIT_TEXT, "THAT'S THE QUICK PANEL.");
                kit_text_center(272, 2, KIT_QUIET, "SEARCH, RANDOM GAME, BRIGHTNESS, WI-FI, SLEEP");
                kit_text_center(334, 2, KIT_TEXT, "IN A GAME, SELECT + START BRINGS YOU HOME.");
            } else {
                BIRD(hello, (KIT_W - QUAIL_SIZE) / 2, 70);
                kit_text_center(284, 4, KIT_TEXT, "TRY IT: PRESS MENU");
            }
            if (child) {
                kit_text_center(372, 2, KIT_QUIET, "FOR A CHILD, LOCK THE MENU:");
                kit_text_center(398, 2, KIT_TEXT, "L1 L2 R1 R2 + SELECT");
            }
            kit_help(last ? "A DONE  B BACK" : "A NEXT  B BACK  START SKIP");
        } else {
            BIRD(excited, 34, 26);
            kit_text(228, 110, 4, KIT_TEXT, kit_word("NOW, SOME GAMES"));
            add_games(220);
            kit_help("A DONE  B BACK  START SKIP");
        }
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return 1;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (e.code == KIT_START)
            return 0;
        if (card[at] == HELLO && holding > 1 && (e.code == KIT_LEFT || e.code == KIT_RIGHT)) {
            chosen = (chosen + (e.code == KIT_LEFT ? holding - 1 : 1)) % holding;
            kit_language(languages[held[chosen]].code);
        } else if (card[at] == TRY && e.code == KIT_MENU)
            tried = true;
        else if (e.type == KIT_PRESS && e.code == KIT_A) {
            if (card[at] == HELLO && holding > 1) {
                printf("language %s\n", languages[held[chosen]].code);
                fflush(stdout);
            }
            if (++at >= cards)
                return 0;
        } else if (e.type == KIT_PRESS && e.code == KIT_B && at)
            at--;
    }
}

int main(int argc, char **argv)
{
    bool ask = false, games = false, child = false, warmly = false;
    for (int i = 1; i < argc; i++) {
        ask |= !strcmp(argv[i], "--language");
        games |= !strcmp(argv[i], "--games");
        child |= !strcmp(argv[i], "--child");
        sharing |= !strcmp(argv[i], "--sharing");
        warmly |= !strcmp(argv[i], "--warm");
    }
    if (!kit_open(0))
        return 1;
    enum card card[3];
    int cards = 0, at = 0, selected = 0, last = -1;
    if (ask)
        find_languages();
    if (warmly) {
        int status = warm(games, child);
        kit_close();
        return status;
    }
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
