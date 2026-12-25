// SPDX-License-Identifier: GPL-2.0-or-later
/* The welcome on a new card (apps/welcome/README.md): the quail says hello, one
 * button to try, what the handheld can do, what is still being tested, and how
 * to add games.
 *
 *   welcome [--language] [--games] [--child] [--has PART,PART] [--again] [--voice N]
 *
 * --language  nobody has asked yet: ask, if the card holds a language
 * --games     the card has no games: say how to add them
 * --child     the chosen look is for children: say how to lock the menu
 * --has       what this card holds: wifi, bluetooth, books, sharing, wifi-update.
 *             A part not named here is never mentioned
 * --again     read it again: only what it can do and what is being tested, in
 *             full (the welcome itself shows a few lines of each)
 * --voice     which of the three voices (1 to 3), until one is picked
 *
 * The quail's words type in as it speaks. A press shows them all at once, the
 * next one goes on.
 *
 * A chosen language is printed as "language CODE" (no code: English); the caller
 * writes the setting. Exit 0: finished or skipped. 1: the person has not seen it
 * through, so show it again. */
#include "bird-kit.h"
#include "quail.h"
#include "voice.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define COUNT(a) ((int)(sizeof(a) / sizeof(*(a))))

struct card_line { const char *needs; bool first; const char *text; };
#include "cards.h"

static const char *parts = "";

/* Is this part of --has? A line that needs nothing is always shown. */
static bool has(const char *part)
{
    size_t length = strlen(part);
    for (const char *at = parts; length && (at = strstr(at, part)); at += length)
        if ((at == parts || at[-1] == ',') && (!at[length] || at[length] == ','))
            return true;
    return !length;
}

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

/* A line at the menu's size, or small when a translation is too long for that.
 * left < 0: centred. */
static void line(int left, int y, uint32_t color, const char *text)
{
    const char *words = kit_word(text);
    int room = left < 0 ? KIT_W - 40 : KIT_W - 50 - left, width = kit_text_width(words, 3);
    int scale = width <= room ? 3 : 2;
    if (scale == 2)
        width = kit_text_width(words, 2);
    int x = left >= 0 ? left : width < room ? (KIT_W - width) / 2 : 20;
    kit_text_cut(x, y + (scale == 2 ? 4 : 0), room, scale, color, words);
}

/* How games get onto the card, from y down. */
static void add_games(int y)
{
    if (has("sharing")) {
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

static void bird(const uint32_t *runs, int count, int x, int y)
{
    static uint32_t pixels[QUAIL_SIZE * QUAIL_SIZE];
    for (int i = 0, at = 0; i < count; i += 2)
        for (uint32_t n = 0; n < runs[i]; n++)
            pixels[at++] = runs[i + 1];
    kit_image(x, y, QUAIL_SIZE, QUAIL_SIZE, pixels, QUAIL_SIZE, 1);
}
#define BIRD(pose, x, y) bird(quail_##pose, COUNT(quail_##pose), x, y)

/* ---- The quail talking: its words type in, its beak moves ---- */

static int shown;               /* letters on the screen, INT_MAX: all */
static int told;                /* letters of the card so far, while drawing it */
static char speech[512];        /* the same words, a line each, for the voice */

/* A line of the quail's own. centred, or from x. */
static void say(int x, int y, int scale, uint32_t color, const char *text)
{
    const char *words = kit_word(text);
    size_t at = strlen(speech);
    if (x < 0)
        x = (KIT_W - kit_text_width(words, scale) + scale) / 2;
    int left = shown == INT_MAX ? INT_MAX : shown - told;
    told += kit_text_typed(x, y, scale, color, words, left > 0 ? left : 0);
    snprintf(speech + at, sizeof(speech) - at, "%s\n", words);
}

static void draw_bird(bool glad, int x, int y)
{
    /* Two letters open, two shut, while it speaks. */
    bool moving = shown < told && (shown / 2 & 1);
    if (glad && shown < told && !moving)
        BIRD(excited_shut, x, y);
    else if (glad)
        BIRD(excited, x, y);
    else if (moving)
        BIRD(hello_talk, x, y);
    else
        BIRD(hello, x, y);
}

/* The lines of one list that are true of this card: the first few on the
 * welcome, all of them when it is read again. */
static int list(const struct card_line *lines, int count, int y, bool all, uint32_t color)
{
    for (int i = 0; i < count; i++)
        if ((all || lines[i].first) && has(lines[i].needs)) {
            line(-1, y, color, lines[i].text);
            y += all ? 30 : 38;
        }
    return y;
}

enum card { HELLO, TRY, CAN, NEW, GAMES };

struct state { bool tried, child, again, last; int chosen; };

/* What the buttons do, in the middle. */
static void help(const char *text)
{
    const char *words = kit_word(text);
    kit_hint((KIT_W - kit_text_width(words, 2)) / 2, 440, KIT_BAR, KIT_BACK, words);
}

/* The quail's words first: the rest of a card comes when they are all there. */
static void draw(enum card card, const struct state *st)
{
    told = 0;
    *speech = 0;
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    if (card == HELLO) {
        say(-1, 248, 5, KIT_TEXT, "HELLO!");
        say(-1, 312, 3, KIT_QUIET, "THIS IS YOUR HANDHELD.");
        draw_bird(false, (KIT_W - QUAIL_SIZE) / 2, 50);
        if (holding > 1) {
            char pick[64];
            snprintf(pick, sizeof(pick), "<  %s  >", languages[held[st->chosen]].name);
            kit_text_center(372, 3, KIT_ACTIVE, pick);
        }
        help("A HELLO  SELECT + START SKIP INTRODUCTION");
        return;
    }
    if (card == TRY && st->tried) {
        say(-1, 232, 3, KIT_TEXT, "THAT'S THE QUICK PANEL.");
        say(-1, 334, 2, KIT_TEXT, "IN A GAME, SELECT + START BRINGS YOU HOME.");
        draw_bird(true, (KIT_W - QUAIL_SIZE) / 2, 40);
    } else if (card == TRY) {
        say(-1, 284, 4, KIT_TEXT, "TRY IT: PRESS MENU");
        draw_bird(false, (KIT_W - QUAIL_SIZE) / 2, 70);
    } else {
        say(228, 110, 4, KIT_TEXT, card == CAN ? "WHAT YOU CAN DO" : card == NEW ? "STILL BEING TESTED" : "NOW, SOME GAMES");
        draw_bird(card != NEW, 34, 26);
    }
    if (shown >= told) {
        if (card == TRY && st->tried)
            kit_text_center(272, 2, KIT_QUIET, has("wifi") ? "SEARCH, RANDOM GAME, BRIGHTNESS, WI-FI, SLEEP"
                                                          : "SEARCH, RANDOM GAME, BRIGHTNESS, SLEEP");
        if (card == TRY && st->child) {
            kit_text_center(372, 2, KIT_QUIET, "FOR A CHILD, LOCK THE MENU:");
            kit_text_center(398, 2, KIT_TEXT, "L1 L2 R1 R2 + SELECT");
        } else if (card == CAN) {
            list(can_lines, COUNT(can_lines), 214, st->again, KIT_TEXT);
        } else if (card == NEW) {
            int y = list(new_lines, COUNT(new_lines), st->again ? 204 : 214, st->again, KIT_TEXT);
            list(foot_lines, COUNT(foot_lines), y + 6, st->again, KIT_ACTIVE);
            if (!st->again)
                kit_text_center(410, 2, KIT_QUIET, "THE REST: MANAGE > SYSTEM > WELCOME");
        } else if (card == GAMES) {
            add_games(220);
        }
    }
    help(st->last ? "A DONE  B BACK" : st->again ? "A NEXT  B BACK" : "A NEXT  B BACK  SELECT + START SKIP INTRODUCTION");
}

static int welcome(bool games, bool child, bool again, int voice)
{
    const char *pace = getenv("WELCOME_STILL");     /* tests: no typing */
    enum card card[5];
    struct state st = { .child = child, .again = again };
    int cards = 0, at = 0;
    int64_t began = 0;
    bool speak = true;          /* the card is new to the person */
    if (!again) {
        card[cards++] = HELLO;
        card[cards++] = TRY;
    }
    card[cards++] = CAN;
    card[cards++] = NEW;
    if (games && !again)
        card[cards++] = GAMES;
    shown = INT_MAX;
    for (;;) {
        st.last = at + 1 == cards;
        if (speak) {
            speak = false;
            shown = pace ? INT_MAX : 0;
            draw(card[at], &st);        /* learns the words */
            voice_say(voice, card[at] == CAN || card[at] == GAMES || st.tried ? VOICE_GLAD : VOICE_CALM, speech);
            began = kit_now();
        }
        int wait = -1;
        if (shown != INT_MAX) {
            int64_t gone = kit_now() - began;
            while (shown < told && voice_time(speech, shown + 1) <= gone)
                shown++;
            if (shown < told)
                wait = (int)(voice_time(speech, shown + 1) - gone);
            else
                shown = INT_MAX;
        }
        draw(card[at], &st);
        struct kit_event e = kit_wait_press(wait);
        if (e.type == KIT_QUIT)
            return 1;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        /* Skip is two at once, the pair that also leaves a game. Alone they do nothing. */
        if (e.code == KIT_START || e.code == KIT_SELECT) {
            if (!again && kit_held(KIT_START) && kit_held(KIT_SELECT))
                return 0;
            continue;
        }
        if (card[at] == HELLO && holding > 1 && (e.code == KIT_LEFT || e.code == KIT_RIGHT)) {
            st.chosen = (st.chosen + (e.code == KIT_LEFT ? holding - 1 : 1)) % holding;
            kit_language(languages[held[st.chosen]].code);
            speak = true;
        } else if (card[at] == TRY && e.code == KIT_MENU && !st.tried) {
            st.tried = speak = true;
        } else if (shown != INT_MAX) {
            shown = INT_MAX;            /* this press only shows it all */
            voice_hush();
        } else if (e.type == KIT_PRESS && e.code == KIT_A) {
            if (card[at] == HELLO && holding > 1) {
                printf("language %s\n", languages[held[st.chosen]].code);
                fflush(stdout);
            }
            if (++at >= cards)
                return 0;
            speak = true;
        } else if (e.type == KIT_PRESS && e.code == KIT_B) {
            if (at)
                at--;           /* seen already: all there, and quiet */
            else if (again)
                return 0;
        }
    }
}

int main(int argc, char **argv)
{
    bool ask = false, games = false, child = false, again = false;
    int voice = 1;
    for (int i = 1; i < argc; i++) {
        ask |= !strcmp(argv[i], "--language");
        games |= !strcmp(argv[i], "--games");
        child |= !strcmp(argv[i], "--child");
        again |= !strcmp(argv[i], "--again");
        if (!strcmp(argv[i], "--has") && i + 1 < argc)
            parts = argv[++i];
        else if (!strcmp(argv[i], "--voice") && i + 1 < argc)
            voice = atoi(argv[++i]);
    }
    if (!kit_open(0))
        return 1;
    if (ask && !again)
        find_languages();
    int status = welcome(games, child, again, voice);
    kit_close();
    return status;
}
