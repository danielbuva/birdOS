// SPDX-License-Identifier: GPL-2.0-or-later
/* The welcome on a new card (apps/welcome/README.md): a short talk with the
 * quail. It says one thought at a time in a bubble, the person answers, and it
 * goes on from the answer.
 *
 *   welcome [--language] [--games] [--child] [--has PART,PART] [--wifi-screen COMMAND]
 *           [--again] [--flat]
 *
 * --language  nobody has asked yet: left and right on the first line change it
 * --games     the card has no games: offer to show how to add them
 * --child     the chosen look is for children: say how to lock the menu
 * --has       what this card holds: wifi, bluetooth, books, sharing, wifi-update.
 *             A part not named here is never mentioned
 * --wifi-screen  what opens the Wi-Fi screen, run by the shell. Exit 0: connected.
 *             With it and the part "wifi", the quail asks, and Yes opens it here
 * --again     no talk: the full lists of what it can do and what is being tested
 * --flat      the flat quail, for a look that draws it so, in place of the 3D one
 *
 * The words type in as it speaks. A press shows them all at once, the next one
 * answers. SELECT + START, the pair that leaves a game, skips the lot.
 *
 * A chosen language is printed as "language CODE" (no code: English); the caller
 * writes the setting. Exit 0: finished or skipped. 1: the person has not seen it
 * through, so show it again. */
#include "bird-kit.h"
#include "quail.h"
#include "quail3d.h"
#include "voice.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

/* The quail's name (dani: Tangi, said tan-jee), the same in every language. It introduces itself, and birdOS with it, in
 * the first line: the one place on the handheld that says the system's name. */
#define QUAIL_NAME "Tangi"

#define COUNT(a) ((int)(sizeof(a) / sizeof(*(a))))

struct card_line { const char *needs, *text; };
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
static bool flat;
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

/* Two letters open, two shut, while it speaks. */
static bool beak_open(void)
{
    return shown < told && (shown / 2 & 1);
}

/* The flat quail. The 3D one is drawn last, over the finished card. */
static void draw_bird(bool glad, int x, int y)
{
    bool moving = beak_open();
    if (!flat)
        return;
    if (glad && shown < told && !moving)
        BIRD(excited_shut, x, y);
    else if (glad)
        BIRD(excited, x, y);
    else if (moving)
        BIRD(hello_talk, x, y);
    else
        BIRD(hello, x, y);
}

/* What the buttons do, in the middle. */
static void help(const char *text)
{
    const char *words = kit_word(text);
    kit_hint((KIT_W - kit_text_width(words, 2)) / 2, 440, KIT_BAR, KIT_BACK, words);
}

/* ---- The talk ---- */

enum turn { HELLO, TRY, SEEN, UNSEEN, HOME, OFF, MEDIA, WIFI, ONLINE, OFFLINE, NO_WIFI, EGG, MOODY,
            SAVE, CHILD, GAMES, SHARE, CARD_OUT, COPY, CARD_IN, LATER, BYE, END };

struct said {
    const char *text, *answer, *other;      /* other: the No beside it, when the choice is real */
    enum quail_move move;
};

static bool games, child;
static const char *wifi_screen;     /* what opens the Wi-Fi screen, or 0 */

/* What the quail says, and the replies to it, on this card. */
static struct said words_of_turn(enum turn turn)
{
    switch (turn) {
    case HELLO:  return (struct said){ "Oh, hi! I'm %s, and this is birdOS.", "Hi!", NULL, QUAIL_HOP_IN };
    case TRY:    return (struct said){ "Press MENU for a second. I'll wait.", "Later", NULL, QUAIL_POINT };
    case SEEN:   return (struct said){ "See? The quick stuff lives there.", "Nice!", NULL, QUAIL_SURPRISED };
    case UNSEEN: return (struct said){ "No worries. It'll be there.", "OK", NULL, QUAIL_TALK };
    case HOME:   return (struct said){ "In a game, Select and Start bring you back to me.", "Got it", NULL, QUAIL_TALK };
    case OFF:    return (struct said){ "Done playing? Just switch me off. I'll remember where you were.", "Sweet", NULL, QUAIL_TALK };
    case MEDIA:  return (struct said){ has("books") ? "I can do music, films and bedtime books, too."
                                                    : "I do music and films, too.", "Cool", NULL, QUAIL_GLAD };
    case WIFI:   return (struct said){ "Want to connect to Wi-Fi?", "Yes", "No", QUAIL_LOOK };
    case ONLINE: return (struct said){ "We're online! Nice one.", "Great", NULL, QUAIL_GLAD };
    case OFFLINE: return (struct said){ "No luck this time. It's under %s whenever you like.", "OK", NULL, QUAIL_TALK };
    case NO_WIFI: return (struct said){ "No worries. It's under %s when you want it.", "OK", NULL, QUAIL_TALK };
    case EGG:    return (struct said){ "Honestly? I'm fresh out of the egg.", "Go on", NULL, QUAIL_TALK };
    case MOODY:  return (struct said){ has("wifi") ? "Wi-Fi can be moody, and I might restart on you."
                                                   : "Now and then I might restart on you.", "Okay", NULL, QUAIL_TALK };
    case SAVE:   return (struct said){ "So save inside your games too, okay?", "Will do", NULL, QUAIL_TALK };
    case CHILD:  return (struct said){ "Is this for a little one? Hold L1 L2 R1 R2 and press Select.", "Got it", NULL, QUAIL_TALK };
    case GAMES:  return (struct said){ "Alright. Shall we get you some games?", "Show me", "Later", QUAIL_LOOK };
    case SHARE:  return (struct said){ "Send them over Wi-Fi! Open %s.", "Got it", NULL, QUAIL_TALK };
    case CARD_OUT: return (struct said){ "Switch me off and put my card in a computer.", "Then?", NULL, QUAIL_TALK };
    case COPY:   return (struct said){ "Copy your games to BIRD-DATA, in the ROMS folder.", "And then?", NULL, QUAIL_TALK };
    case CARD_IN: return (struct said){ "Card back in, switch me on, and we play!", "Got it", NULL, QUAIL_GLAD };
    case LATER:  return (struct said){ "No rush. BIRD-DATA/ROMS is where they go.", "OK", NULL, QUAIL_TALK };
    default:     return (struct said){ "Have fun!", "Bye!", NULL, QUAIL_GLAD };
    }
}

/* Where the talk goes on from a reply. MENU on TRY and a Yes to Wi-Fi go
 * elsewhere. A turn this card has nothing for is passed over. */
static enum turn after(enum turn turn, int reply)
{
    enum turn next = turn + 1;
    switch (turn) {
    case TRY:    return UNSEEN;
    case SEEN: case UNSEEN: return HOME;
    case MEDIA:  next = WIFI; break;
    case WIFI:   return reply ? NO_WIFI : EGG;
    case ONLINE: case OFFLINE: case NO_WIFI: return EGG;
    case SAVE:   next = CHILD; break;
    case CHILD:  next = GAMES; break;
    case GAMES:  return reply ? LATER : has("sharing") ? SHARE : CARD_OUT;
    case SHARE: case CARD_IN: case LATER: return BYE;
    case BYE:    return END;
    default:     return next;
    }
    if (next == WIFI && !(wifi_screen && has("wifi")))
        next = EGG;
    if (next == CHILD && !child)
        next = GAMES;
    return next == GAMES && !games ? BYE : next;
}

/* The place a line names, in the person's language. */
static const char *named(enum turn turn)
{
    if (turn == HELLO)
        return QUAIL_NAME;
    return kit_word(turn == SHARE ? TRAIL_SHARING : TRAIL_WIFI);
}

/* The Wi-Fi screen, with the panel and the buttons handed over to it. True: connected.
 * False also when the welcome could not come back, which shows it again another time. */
static bool connect_wifi(bool *lost)
{
    int status = -1;
    voice_hush();
    kit_close();
    pid_t pid = fork();
    if (!pid) {
        execl("/bin/sh", "sh", "-c", wifi_screen, (char *)NULL);
        _exit(127);
    }
    while (pid > 0 && waitpid(pid, &status, 0) < 0) {}
    *lost = !kit_open(0);
    return pid > 0 && WIFEXITED(status) && !WEXITSTATUS(status);
}

/* The bubble the words stand in: blocky corners, and a tail down to the bird. */
static void bubble(void)
{
    kit_fill(40, 32, 640, 148, KIT_BAR);
    kit_fill(48, 24, 624, 164, KIT_BAR);
    for (int i = 0; i < 3; i++)
        kit_fill(168, 188 + i * 8, 48 - i * 16, 8, KIT_BAR);
}

/* The words broken into lines of at most `room` letters. Returns how many. */
static int wrap(const char *text, int room, char line[][96], int most)
{
    int lines = 0;
    while (*text && lines < most) {
        const char *at = text, *space = NULL;
        int letters = 0;
        for (; *at && letters <= room; at++) {
            if (*at == ' ')
                space = at;
            letters += (*at & 0xc0) != 0x80;
        }
        const char *end = !*at && letters <= room ? at : space ? space : at;
        snprintf(line[lines++], sizeof(line[0]), "%.*s", (int)(end - text), text);
        for (text = end; *text == ' '; text++) {}
    }
    return lines;
}

struct state { enum turn turn; int chosen, pick; };

static void draw(const struct state *st)
{
    struct said now = words_of_turn(st->turn);
    char words[256], line[6][96];
    /* The format is ours or its translation, which holds the same one %s or none. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wformat-security"
#pragma GCC diagnostic ignored "-Wformat-nonliteral"
    snprintf(words, sizeof(words), kit_word(now.text), named(st->turn));
#pragma GCC diagnostic pop
    int scale = 4, lines = wrap(words, 25, line, 6);
    if (lines > 3)
        scale = 3, lines = wrap(words, 33, line, 6);
    told = 0;
    *speech = 0;
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    bubble();
    for (int i = 0; i < lines; i++)
        say(-1, 106 - lines * scale * 11 / 2 + i * scale * 11 + 2, scale, KIT_BAR_TEXT, line[i]);
    draw_bird(now.move == QUAIL_GLAD, 106, 240);
    if (st->turn == HELLO && holding > 1) {
        char name[64];
        snprintf(name, sizeof(name), "<  %s  >", languages[held[st->chosen]].name);
        kit_text(360 + (300 - kit_text_width(name, 3)) / 2, 236, 3, KIT_ACTIVE, name);
    }
    if (shown >= told) {
        const char *reply[2] = { now.answer, now.other };
        for (int i = 0; i < 2 && reply[i]; i++) {
            const char *said = kit_word(reply[i]);
            bool lit = i == st->pick;
            int width = now.other ? 172 : 300, x = now.other ? 336 + i * 184 : 360, y = 300;
            uint32_t back = lit ? KIT_ACTIVE : KIT_PANEL;
            kit_fill(x + 8, y, width - 16, 56, back);
            kit_fill(x, y + 8, width, 40, back);
            kit_text(x + (width - kit_text_width(said, 3)) / 2, y + 15, 3, lit ? KIT_ACTIVE_TEXT : KIT_TEXT, said);
        }
    }
    help(st->turn == HELLO ? "A ANSWER  SELECT + START SKIP INTRODUCTION"
                           : "A ANSWER  B BACK  SELECT + START SKIP INTRODUCTION");
}

/* The 3D quail on each line: it stays in its place and acts. */
static void move_bird(enum quail_move move, int64_t now)
{
    int x = 190, y = 410;
    if (move == QUAIL_POINT)
        x = 360, y = 100;           /* at the words */
    else if (move == QUAIL_LOOK)
        x = 520, y = 320;           /* at the replies */
    /* A press can come while it is still hopping in, and only a walk or a hop-in
     * takes it anywhere: without this it would act where it was, half off the screen. */
    if (move != QUAIL_HOP_IN && q.here && fabsf(q.x - 190) > 4)
        move = QUAIL_WALK, x = 190, y = 410;
    quail_do(move, x, y, now);
}

static int talk(void)
{
    const char *pace = getenv("WELCOME_STILL");     /* tests: no typing, and the flat quail */
    struct state st = { HELLO, 0, 0 };
    enum turn past[32];
    int said = 0;
    int64_t began = 0;
    bool speak = true;          /* the words are new to the person */
    bool repaint = true;        /* the screen changed, not only the bird */
    bool move = true;
    flat |= pace != NULL;
    shown = INT_MAX;
    for (;;) {
        struct said now = words_of_turn(st.turn);
        if (speak) {
            speak = false;
            shown = pace ? INT_MAX : 0;
            draw(&st);              /* learns the words */
            voice_say(now.move == QUAIL_GLAD || st.turn == HELLO ? VOICE_GLAD : VOICE_CALM, speech);
            began = kit_now();
            repaint = true;
        }
        int wait = -1;
        if (shown != INT_MAX) {
            int64_t gone = kit_now() - began;
            int before = shown;
            while (shown < told && voice_time(speech, shown + 1) <= gone)
                shown++;
            if (shown < told)
                wait = (int)(voice_time(speech, shown + 1) - gone);
            else
                shown = INT_MAX;
            repaint |= shown != before;
        }
        if (repaint) {
            draw(&st);
            quail_forget();
            repaint = false;
        }
        if (!flat) {
            int64_t at = kit_now();
            if (move)
                move_bird(now.move, at);
            move = false;
            quail_beak(beak_open() ? 70 : 0);
            int bird = quail_draw(at);
            if (bird >= 0 && (wait < 0 || bird < wait))
                wait = bird;
        }
        struct kit_event e = kit_wait_press(wait);
        if (e.type == KIT_QUIT)
            return 1;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        /* Skip is two at once. Alone they do nothing. */
        if (e.code == KIT_START || e.code == KIT_SELECT) {
            if (kit_held(KIT_START) && kit_held(KIT_SELECT))
                return 0;
            continue;
        }
        enum turn next = st.turn;
        if (st.turn == HELLO && holding > 1 && (e.code == KIT_LEFT || e.code == KIT_RIGHT)) {
            st.chosen = (st.chosen + (e.code == KIT_LEFT ? holding - 1 : 1)) % holding;
            kit_language(languages[held[st.chosen]].code);
            speak = move = true;
        } else if (st.turn == TRY && e.code == KIT_MENU) {
            next = SEEN;
        } else if (shown != INT_MAX) {
            shown = INT_MAX;            /* this press only shows it all */
            voice_hush();
            repaint = true;
        } else if (now.other && (e.code == KIT_LEFT || e.code == KIT_RIGHT)) {
            st.pick = e.code == KIT_RIGHT;
            repaint = true;
        } else if (e.type == KIT_PRESS && e.code == KIT_A) {
            if (st.turn == HELLO && holding > 1) {
                printf("language %s\n", languages[held[st.chosen]].code);
                fflush(stdout);
            }
            next = after(st.turn, st.pick);
            if (st.turn == WIFI && !st.pick) {
                bool lost;
                next = connect_wifi(&lost) ? ONLINE : OFFLINE;
                if (lost)
                    return 1;
                repaint = true;
            }
            if (next == END)
                return 0;
        } else if (e.type == KIT_PRESS && e.code == KIT_B && said) {
            st.turn = next = past[--said];  /* heard already: all there, and quiet */
            st.pick = 0;
            voice_hush();
            repaint = move = true;
        }
        if (next != st.turn) {
            if (said < (int)COUNT(past))
                past[said++] = st.turn;
            st.turn = next;
            st.pick = 0;
            speak = move = true;
        }
    }
}

/* ---- Read it again, under Manage: the two full lists ---- */

/* A line at the menu's size, or small when a translation is too long for that. */
static void line(int y, uint32_t color, const char *text)
{
    const char *words = kit_word(text);
    int scale = kit_text_width(words, 3) <= KIT_W - 40 ? 3 : 2;
    kit_text_center(y + (scale == 2 ? 4 : 0), scale, color, words);
}

static int list(const struct card_line *lines, int count, int y, uint32_t color)
{
    for (int i = 0; i < count; i++)
        if (has(lines[i].needs)) {
            line(y, color, lines[i].text);
            y += 34;
        }
    return y;
}

static int again(void)
{
    int at = 0;
    for (;;) {
        kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
        kit_text_center(48, 4, KIT_ACTIVE, at ? "STILL BEING TESTED" : "WHAT YOU CAN DO");
        if (at) {
            int y = list(new_lines, COUNT(new_lines), 130, KIT_TEXT);
            list(foot_lines, COUNT(foot_lines), y + 14, KIT_ACTIVE);
        } else
            list(can_lines, COUNT(can_lines), 130, KIT_TEXT);
        help(at ? "A DONE  B BACK" : "A NEXT  B BACK");
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return 0;
        if (e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_A && at++)
            return 0;
        if (e.code == KIT_B && !at--)
            return 0;
    }
}

int main(int argc, char **argv)
{
    bool ask = false, read = false;
    for (int i = 1; i < argc; i++) {
        ask |= !strcmp(argv[i], "--language");
        games |= !strcmp(argv[i], "--games");
        child |= !strcmp(argv[i], "--child");
        read |= !strcmp(argv[i], "--again");
        if (!strcmp(argv[i], "--has") && i + 1 < argc)
            parts = argv[++i];
        flat |= !strcmp(argv[i], "--flat");
        if (!strcmp(argv[i], "--wifi-screen") && i + 1 < argc)
            wifi_screen = argv[i + 1];
    }
    if (!kit_open(0))
        return 1;
    if (ask)
        find_languages();
    int status = read ? again() : talk();
    kit_close();
    return status;
}
