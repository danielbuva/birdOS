// SPDX-License-Identifier: GPL-2.0-or-later
/* The welcome on a new card (apps/welcome/README.md): a short talk with the
 * quail. It says one thought at a time, the person answers, and it goes on from
 * the answer. It flies from perch to perch near the top as it talks, and its
 * words stand on the background beside or below it, never over its head.
 *
 *   welcome [--language] [--child] [--has PART,PART] [--wifi-screen COMMAND]
 *           [--again] [--flat]
 *
 * --language  nobody has asked yet: before the quail comes, a list of the card's languages,
 *             each in its own name, when the card holds one besides English. A takes the one
 *             marked, English at first; B takes English
 * --child     the chosen look is for children: say how to lock the menu
 * --has       what was chosen for this card: wifi, bluetooth, books, store, sharing,
 *             wifi-update, scraper. A part not named here is never mentioned, and without wifi
 *             nothing that goes over it is either
 * --wifi-screen  what opens the Wi-Fi screen, run by the shell. Exit 0: connected.
 *             With it and the part "wifi", the quail asks, and Yes opens it here
 * --again     no talk: the full lists of what it can do and what is being tested
 * --landed    he has flown in already (launcher/bird-welcome-first.h): he sits on the first
 *             line's perch from the first picture. After a language list he flies in.
 * --flat      the flat quail, for a look that draws it so, in place of the 3D one
 *
 * The words type in as it speaks. A press shows them all at once, the next one
 * answers. Menu opens the menu's box over the talk, and B or Menu closes it.
 * SELECT + START, the pair that leaves a game, skips the lot.
 *
 * A chosen language is printed as "language CODE" (no code: English); the caller
 * writes the setting. Exit 0: finished or skipped. 1: the person has not seen it
 * through, so show it again. */
#include "bird-kit.h"
#include "../kit/bird-kit-layout.h"
#include "quail.h"
#include "quail3d.h"
#include "voice.h"
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

/* The quail's name (Tangi, said tan-jee), the same in every language. It introduces itself, and birdOS with it, in
 * the first line: the one place on the handheld that says the system's name. */
#define QUAIL_NAME "Tangi"

#define COUNT(a) ((int)(sizeof(a) / sizeof(*(a))))

struct card_line { const char *needs, *text; };
#include "cards.h"
#include "../../tools/system/language-names.generated.h"
#include "../scraper/auto-words.h"      /* SAY_PICTURES: one place for those lines */

static const char *parts = "";

/* Is this part of --has? A line that needs nothing is always shown. */
static bool listed(const char *part)
{
    size_t length = strlen(part);
    for (const char *at = parts; length && (at = strstr(at, part)); at += length)
        if ((at == parts || at[-1] == ',') && (!at[length] || at[length] == ','))
            return true;
    return !length;
}

/* What goes over Wi-Fi is not there on a card set up without it. */
static bool has(const char *part)
{
    bool needs_wifi = !strcmp(part, "sharing") || !strcmp(part, "wifi-update");
    return listed(part) && (!needs_wifi || listed("wifi"));
}

/* Each language in its own name, so nobody needs English to find theirs. */
static const struct { const char *code, *name; } languages[] = {
    { "", "ENGLISH" }, { "es", "ESPAÑOL" }, { "pt", "PORTUGUÊS" },
    { "fr", "FRANÇAIS" }, { "de", "DEUTSCH" }, { "it", "ITALIANO" },
    { "ru", "" }, { "zh", "" }, { "ja", "" }, { "ko", "" },    /* drawn as pictures of their names */
};
static int held[COUNT(languages)], holding;
/* Not 1, which is "taken away, show it again": a welcome that can never open must not come at every start. */
#define CANNOT_OPEN 3
static bool plain;              /* Tangi's lines are not in this language: one word of welcome */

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

/* A language's own name, centred: letters of ours, or the small picture of it. */
static void name_of(int i, int y, uint32_t color)
{
    for (size_t n = 0; n < COUNT(language_names); n++) {
        if (strcmp(languages[i].code, language_names[n].code))
            continue;
        unsigned long long used = 0;
        for (int row = 0; row < LANGUAGE_NAME_ROWS; row++)
            used |= language_names[n].row[row];
        int wide = 64;
        while (wide > 0 && !(used >> (64 - wide) & 1))
            wide--;
        for (int row = 0; row < LANGUAGE_NAME_ROWS; row++)
            for (int x = 0; x < wide; x++)
                if (language_names[n].row[row] >> (63 - x) & 1)
                    kit_fill((KIT_W - 2 * wide) / 2 + 2 * x, y + 2 * row, 2, 2, color);
        return;
    }
    kit_text_center(y + 1, 3, color, languages[i].name);
}

static const char *language_file, *pictures_file;

/* An answer goes to its setting the moment it is given, so that a power cut
 * later in the talk loses nothing: a new file, then renamed over the old one. */
static void keep(const char *path, const char *text)
{
    char temp[512];
    size_t length = strlen(text);
    if (!path || !length || (size_t)snprintf(temp, sizeof(temp), "%s.new", path) >= sizeof(temp))
        return;
    int fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return;
    bool ok = write(fd, text, length) == (ssize_t)length && !fsync(fd);
    if (close(fd) || !ok || rename(temp, path)) {
        unlink(temp);
        return;
    }
    *strrchr(temp, '/') = 0;    /* the rename itself */
    int folder = open(temp, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (folder >= 0) {
        fsync(folder);
        close(folder);
    }
}

/* The question before the first word, where nobody has answered it. Nothing of any language is
 * read until one is taken. False: the person left, with *status to say how. */
static inline void language_picture(int at, int step)
{
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    int top = (KIT_H - 56 - holding * step) / 2 + 8;
    for (int i = 0; i < holding; i++) {
        name_of(held[i], top + i * step, i == at ? KIT_ACTIVE : KIT_QUIET);
        if (i == at)
            kit_text(KIT_W / 2 - 160, top + i * step + 1, 3, KIT_ACTIVE, ">");
    }
    kit_hint_center(0, KIT_W, KIT_H - 40, KIT_BAR, KIT_BACK, "A OK");
}

static bool pick_language(int *status)
{
    int at = 0, step = holding > 8 ? 36 : 44;
    for (;;) {
        language_picture(at, step);
        struct kit_event e = kit_wait_press(-1);
        *status = 1;
        if (e.type == KIT_QUIT)
            return false;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        *status = 0;
        if ((e.code == KIT_START && kit_held(KIT_SELECT)) || (e.code == KIT_SELECT && kit_held(KIT_START)))
            return false;
        if (e.code == KIT_UP || e.code == KIT_DOWN)
            at = (at + (e.code == KIT_UP ? holding - 1 : 1)) % holding;
        else if (e.type == KIT_PRESS && (e.code == KIT_A || e.code == KIT_B)) {
            int taken = e.code == KIT_A ? held[at] : 0;
            keep(language_file, languages[taken].code);
            printf("language %s\n", languages[taken].code);
            fflush(stdout);
            kit_language(languages[taken].code);
            return true;
        }
    }
}

static void bird(const uint32_t *runs, int count, int x, int y)
{
    /* The compiled artwork is already in paint order. Skip transparent
     * runs and paint each opaque span within a row; do not expand a second
     * copy of the image. The same complete rectangle remains damaged. */
    for (int i = 0, at = 0; i < count; i += 2) {
        int left = (int)runs[i];
        uint32_t pixel = runs[i + 1];
        if (!(pixel >> 24)) {
            at += left;
            continue;
        }
        while (left) {
            int column = at % QUAIL_SIZE;
            int span = QUAIL_SIZE - column;
            if (span > left) span = left;
            kit_fill(x + column, y + at / QUAIL_SIZE, span, 1,
                     pixel & 0xffffffU);
            at += span;
            left -= span;
        }
    }
    kit_changed(x, y, QUAIL_SIZE, QUAIL_SIZE);
}
#define BIRD(pose, x, y) bird(quail_##pose, COUNT(quail_##pose), x, y)

/* ---- The quail talking: its words type in, its beak moves ---- */

static int shown;               /* letters on the screen, INT_MAX: all */
static bool flat;
static bool landed;     /* --landed */
static int told;                /* letters of the card so far, while drawing it */
static char speech[512];        /* the same words, a line each, for the voice */

/* The round key behind a letter, in the colour of the hints' buttons. */
static void round_key(int cx, int cy, int radius)
{
    uint32_t odd = 0xff00ff, green = 0xff00, back = KIT_BACK, text = KIT_TEXT;
    uint32_t color = (((text & odd) * 5 + (back & odd) * 11) >> 4 & odd) |
                     (((text & green) * 5 + (back & green) * 11) >> 4 & green);
    for (int row = -radius; row < radius; row++) {
        int half = 0;
        while ((2 * half + 1) * (2 * half + 1) + (2 * row + 1) * (2 * row + 1) <= 4 * radius * radius)
            half++;
        kit_fill(cx - half, cy + row, 2 * half, 1, color);
    }
}

/* A line of the quail's own. centred, or from x. */
static void say(int x, int y, int scale, uint32_t color, const char *text)
{
    const char *words = kit_word(text);
    size_t at = strlen(speech);
    if (x < 0)
        x = (KIT_W - kit_text_width(words, scale) + scale) / 2;
    int left = shown == INT_MAX ? INT_MAX : shown - told;
    char plain_words[192];
    snprintf(plain_words, sizeof(plain_words), "%s", words);
    char *key = strstr(plain_words, "(M)");
    if (key) {
        key[0] = 'M';
        memmove(key + 1, key + 3, strlen(key + 3) + 1);
        int before = 0;
        for (const char *c = plain_words; c < key; c++)
            before += (*c & 0xc0) != 0x80;
        char upto[192];
        snprintf(upto, sizeof(upto), "%.*s", (int)(key - plain_words), plain_words);
        if (left > before)
            round_key(x + kit_text_width(upto, scale) + 5 * scale / 2, y + 7 * scale / 2, 5 * scale);
    }
    words = plain_words;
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
#if KIT_NARROW
    if (kit_hint_two_lines_gap(0, KIT_W, KIT_H - 49, 27, KIT_BAR, KIT_BACK, words))
        return;
#endif
    kit_hint_center(0, KIT_W, KIT_H - 40, KIT_BAR, KIT_BACK, words);
}

/* ---- The talk ---- */

enum turn { HELLO, TRY, SEEN, HOME, OFF, MEDIA, WIFI, ONLINE, OFFLINE, NO_WIFI, PICTURES, STORE, EGG, SAVE,
            CHILD, GAMES, STEPS, BYE, END };

struct said {
    const char *text, *answer, *other;      /* replies, only where the answer changes something */
    enum quail_move move;
};

static bool child;
static const char *wifi_screen;     /* what opens the Wi-Fi screen, or 0 */

/* How many games the menu's own list of this card holds, -1: there is no list yet. The indexer
 * writes it behind the menu (docs/LIBRARY_INDEX.md), so it is read when the talk gets that far,
 * not at the start, and nothing is scanned here. Its header: the count of games is at byte 24. */
static long games_on_card(void)
{
    const char *path = getenv("WELCOME_CATALOG");
    FILE *file = fopen(path ? path : "/storage/bird-data/Bird/state/library.catalog", "rb");
    unsigned char head[28];
    long games = -1;
    if (!file)
        return games;
    if (fread(head, 1, sizeof(head), file) == sizeof(head) && !memcmp(head, "BIRDCAT", 8))
        games = head[24] | head[25] << 8 | head[26] << 16 | (long)head[27] << 24;
    fclose(file);
    return games;
}

/* What the quail says, and the replies to it, on this card. The words are in talk.tsv. */
static struct said words_of_turn(enum turn turn)
{
    if (plain)
        return (struct said){ "Hello there!", NULL, NULL, QUAIL_GLAD };
    switch (turn) {
    case HELLO:  return (struct said){ SAY_HELLO, NULL, NULL, QUAIL_GLAD };
    case TRY:    return (struct said){ SAY_TRY, NULL, NULL, QUAIL_LOOK };
    case SEEN:   return (struct said){ SAY_SEEN, NULL, NULL, QUAIL_SURPRISED };
    case HOME:   return (struct said){ SAY_HOME, NULL, NULL, QUAIL_LOOK };
    case OFF:    return (struct said){ SAY_OFF, NULL, NULL, QUAIL_TALK };
    case MEDIA:  return (struct said){ has("books") ? SAY_MEDIA_BOOKS : SAY_MEDIA, NULL, NULL, QUAIL_GLAD };
    case WIFI:   return (struct said){ SAY_WIFI, SAY_YES, SAY_NO, QUAIL_LOOK };
    case ONLINE: return (struct said){ SAY_ONLINE, NULL, NULL, QUAIL_GLAD };
    case OFFLINE: return (struct said){ SAY_OFFLINE, NULL, NULL, QUAIL_TALK };
    case NO_WIFI: return (struct said){ SAY_NO_WIFI, NULL, NULL, QUAIL_TALK };
    case PICTURES: return (struct said){ SAY_PICTURES, SAY_YES, SAY_NO, QUAIL_LOOK };
    case STORE:  return (struct said){ has("wifi") ? SAY_STORE_WIFI : SAY_STORE_CARD, NULL, NULL, QUAIL_SURPRISED };
    case EGG:    return (struct said){ SAY_EGG, NULL, NULL, QUAIL_TALK };
    case SAVE:   return (struct said){ SAY_SAVE, NULL, NULL, QUAIL_TALK };
    case CHILD:  return (struct said){ SAY_CHILD, NULL, NULL, QUAIL_TALK };
    case GAMES:  return (struct said){ SAY_GAMES, NULL, NULL, QUAIL_GLAD };
    case STEPS:  return (struct said){ SAY_NO_GAMES, NULL, NULL, QUAIL_LOOK };
    default:     return (struct said){ SAY_BYE, NULL, NULL, QUAIL_GLAD };
    }
}

/* Where the talk goes on. MENU on TRY and a Yes to Wi-Fi go elsewhere. A turn this card has
 * nothing for is passed over. About the games it says nothing until the list of them is there. */
static enum turn after(enum turn turn, int reply)
{
    enum turn next = turn + 1;
    if (plain)
        return END;
    switch (turn) {
    case TRY:    return HOME;
    case MEDIA:  next = WIFI; break;
    case WIFI:   next = reply ? NO_WIFI : PICTURES; break;
    case ONLINE: case OFFLINE: case NO_WIFI: next = PICTURES; break;
    case GAMES: case STEPS: return BYE;
    case BYE:    return END;
    default:     break;
    }
    if (next == WIFI && !(wifi_screen && has("wifi")))
        next = PICTURES;
    /* Only with the app that does it, and only where there is a Wi-Fi to wait for. */
    if (next == PICTURES && !(has("scraper") && has("wifi")))
        next = STORE;
    if (next == STORE && !has("store"))
        next = EGG;
    if (next == CHILD && !child)
        next = GAMES;
    if (next == GAMES) {
        long games = games_on_card();
        next = games > 0 ? GAMES : games == 0 ? STEPS : BYE;
    }
    return next;
}

/* The place a line names, in the person's language. */
static const char *named(enum turn turn)
{
    if (turn == HELLO)
        return QUAIL_NAME;
    return kit_word(turn == STORE ? TRAIL_STORE : TRAIL_WIFI);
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
    kit_keep_pair();
    *lost = !kit_open(0);
    return pid > 0 && WIFEXITED(status) && !WEXITSTATUS(status);
}

/* One letter's bytes, how many columns it takes, and whether a line may break beside it: a wide
 * one of Chinese or Japanese, which write without spaces (Korean has them). */
static int letter(const char *at, int *columns, bool *free_break)
{
    const unsigned char *u = (const unsigned char *)at;
    int bytes = *u < 0x80 ? 1 : *u < 0xe0 ? 2 : *u < 0xf0 ? 3 : 4;
    char one[5] = { 0 };
    for (int i = 0; i < bytes && at[i]; i++)
        one[i] = at[i];
    *columns = kit_text_width(one, 1) / 6;
    unsigned c = bytes == 3 ? (u[0] & 15u) << 12 | (u[1] & 63u) << 6 | (u[2] & 63u) : 0;
    *free_break = *columns == 2 && (c < 0xac00 || c > 0xd7af);
    return bytes;
}

/* No line begins with one of these. */
static bool closes(const char *at)
{
    static const char *const marks[] = { "。", "、", "！", "？", "，", "：", "）", "」", "っ", "ー" };
    for (int i = 0; i < COUNT(marks); i++)
        if (!strncmp(at, marks[i], strlen(marks[i])))
            return true;
    return false;
}

/* The words broken into lines of at most `room` columns. Returns how many. */
static int wrap(const char *text, int room, char line[][192], int most)
{
    int lines = 0;
    while (*text && lines < most) {
        const char *at = text, *cut = NULL;
        int used = 0;
        bool before_wide = false;
        while (*at) {
            int columns;
            bool free_break;
            int bytes = letter(at, &columns, &free_break);
            if (at > text && (*at == ' ' || ((free_break || before_wide) && !closes(at))))
                cut = at;
            if (used + columns > room)
                break;
            used += columns;
            before_wide = free_break;
            at += bytes;
        }
        const char *end = !*at || !cut ? at : cut;
        snprintf(line[lines++], sizeof(line[0]), "%.*s", (int)(end - text), text);
        for (text = end; *text == ' '; text++) {}
    }
    return lines;
}

/* The perches nobody sees, and where each leaves the words and the replies. The quail is
 * 192 wide and about 230 high; its words stand beside or below it, never over its head. */
struct spot {
    int x, y;               /* its feet */
    int words, middle;      /* the words: centre, and the middle of the block (0: top at 272) */
    int room;               /* letters to a line at the large size */
    int two[2], reply;      /* centres of a pair of replies, and their line */
};
enum { CENTRE, LEFT, RIGHT, CORNER };
#define BODY_Y ((KIT_H - 480) / 2)
static const struct spot spots[] = {
    [CENTRE] = { QUAIL_HOME_X, QUAIL_HOME_Y, KIT_W / 2, 0, (KIT_W - 120) / 24, { KIT_W / 6, 5 * KIT_W / 6 }, 160 + BODY_Y },
    [LEFT]   = { 104, 240 + BODY_Y, (KIT_W + 204) / 2, 230 + BODY_Y, (KIT_W - 240) / 24, { 354 + ((int)KIT_W - 720) / 4, 576 + 3 * ((int)KIT_W - 720) / 4 }, 320 + BODY_Y },
    [RIGHT]  = { KIT_W - 104, 240 + BODY_Y, (KIT_W - 204) / 2, 230 + BODY_Y, (KIT_W - 240) / 24, { 144 + ((int)KIT_W - 720) / 4, 366 + 3 * ((int)KIT_W - 720) / 4 }, 320 + BODY_Y },
    [CORNER] = { 104, 216 + BODY_Y, (KIT_W + 204) / 2, 134 + BODY_Y, (KIT_W - 240) / 24, { 354 + ((int)KIT_W - 720) / 4, 576 + 3 * ((int)KIT_W - 720) / 4 }, 320 + BODY_Y },
};
/* The talk's way round: it flies when the perch changes, and stays for the next line. */
static const uint8_t stands[END] = {
    [HELLO] = CENTRE, [TRY] = LEFT, [SEEN] = LEFT, [HOME] = RIGHT, [OFF] = RIGHT, [MEDIA] = CENTRE,
    [WIFI] = CENTRE, [ONLINE] = LEFT, [OFFLINE] = LEFT, [NO_WIFI] = LEFT, [PICTURES] = CENTRE, [STORE] = RIGHT,
    [EGG] = CENTRE, [SAVE] = CENTRE, [CHILD] = LEFT, [GAMES] = RIGHT, [STEPS] = CORNER, [BYE] = CENTRE,
};

struct state { enum turn turn; int pick; };

/* A line of the list, small when a translation is too long for the menu's size. */
static void step(int x, int y, uint32_t color, const char *text)
{
    const char *words = kit_word(text);
    int scale = KIT_W < 720 ? 2 : x + kit_text_width(words, 3) <= KIT_W - 12 ? 3 : 2;
    kit_text(x, y + (scale == 2 ? 4 : 0), scale, color, words);
}

static int fade;                /* sixteenths of the list that show */

static uint32_t faded(uint32_t color)
{
    uint32_t odd = 0xff00ff, green = 0xff00, back = KIT_BACK;
    return (((color & odd) * fade + (back & odd) * (16 - fade)) >> 4 & odd) |
           (((color & green) * fade + (back & green) * (16 - fade)) >> 4 & green);
}

/* Adding games is the one thing to do at a computer, so it stands on one screen. */
static void steps(void)
{
    static const char *const todo[] = {
        SAY_STEP_OUT, SAY_STEP_PUT, SAY_STEP_COPY, SAY_STEP_BACK,
    };
    for (int i = 0; i < COUNT(todo); i++) {
        char number[4];
        snprintf(number, sizeof(number), "%d", i + 1);
        kit_text(36, 246 + BODY_Y + i * 32, 3, faded(KIT_ACTIVE), number);
        step(78, 246 + BODY_Y + i * 32, faded(KIT_TEXT), todo[i]);
    }
    if (has("sharing")) {
        step(78, (KIT_W < 720 ? 374 : 384) + BODY_Y, faded(KIT_QUIET), SAY_OR_WIFI);
        step(78, (KIT_W < 720 ? 398 : 414) + BODY_Y, faded(KIT_QUIET), TRAIL_SHARING);
    }
}

__attribute__((unused)) static inline int card_lines(const char *words, const struct spot *at, char line[][192], int *scale)
{
    *scale = 4;
    int lines = wrap(words, at->room, line, 6);
    if (lines > (at->middle ? 4 : 3))
        *scale = 3, lines = wrap(words, at->room * 4 / 3, line, 6);
    if (KIT_W < 720 && lines > 4)
        *scale = 2, lines = wrap(words, at->room * 2, line, 6);
    return lines;
}

static void draw(const struct state *st, bool flying)
{
    struct said now = words_of_turn(st->turn);
    char words[256], line[6][192];
    /* The format is ours or its translation, which holds the same one %s or none. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wformat-security"
#pragma GCC diagnostic ignored "-Wformat-nonliteral"
    snprintf(words, sizeof(words), kit_word(now.text), named(st->turn));
#pragma GCC diagnostic pop
    const struct spot *at = &spots[stands[st->turn]];
    int reply_y = at->reply;
#if KIT_NARROW
    int scale, lines = card_lines(words, at, line, &scale);
#else
    int scale = 4, lines = wrap(words, at->room, line, 6);
    if (lines > (at->middle ? 4 : 3))
        scale = 3, lines = wrap(words, at->room * 4 / 3, line, 6);
#endif
    int top = at->middle ? at->middle - lines * scale * 11 / 2 + 2 : 272 + BODY_Y;
    told = 0;
    *speech = 0;
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    for (int i = 0; i < lines; i++) {
        const char *word = kit_word(line[i]);
        say(at->words - (kit_text_width(word, scale) - scale) / 2, top + i * scale * 11, scale, KIT_TEXT, line[i]);
    }
    if (st->turn == STEPS && shown >= told && !flying)
        steps();
    draw_bird(now.move == QUAIL_GLAD, at->x - QUAIL_SIZE / 2, at->y - QUAIL_SIZE);
    if (shown >= told && now.other && !flying) {
        const char *reply[2] = { now.answer, now.other };
        for (int i = 0; i < 2 && reply[i]; i++) {
            const char *said = kit_word(reply[i]);
            bool lit = i == st->pick;
            int x = at->two[i] - kit_text_width(said, 3) / 2;
            if (lit)
                kit_text(x - 36, reply_y, 3, KIT_ACTIVE, ">");
            kit_text(x, reply_y, 3, lit ? KIT_ACTIVE : KIT_QUIET, said);
        }
    }
    help(plain ? "A OK"
         : st->turn == HELLO ? "A NEXT  SELECT + START SKIP INTRODUCTION"
                  : now.other ? "A ANSWER  B BACK  SELECT + START SKIP INTRODUCTION"
                              : "A NEXT  B BACK  SELECT + START SKIP INTRODUCTION");
}

/* ---- The Menu button ---- */

/* The box Menu opens, as the menu draws it (launcher/bird-quick.h), over the talk. Nothing
 * behind its rows is running yet, so it says so, and they only move. */
static void panel(int at)
{
    const char *rows[] = { "SEARCH", "RANDOM GAME", "BRIGHTNESS", has("wifi") ? "WI-FI" : NULL,
                           "SETTINGS", "SLEEP" };
    int count = has("wifi") ? 6 : 5;
    int height = 16 + 40 + count * 32 + 28 + 44, top = (KIT_H - height) / 2, left = (KIT_W - 440) / 2;
    kit_fill(0, KIT_H - (KIT_W < 720 ? 54 : 48), KIT_W, KIT_W < 720 ? 54 : 48, KIT_BACK);     /* the talk's hints */
    kit_fill(left, top, 440, height, KIT_ACTIVE);
    kit_fill(left + 4, top + 4, 432, height - 8, KIT_BACK);
    kit_fill(left + 8, top + 8, 424, 40, KIT_BAR);
    kit_text(left + 20, top + 15, 3, KIT_BAR_TEXT, "MENU");
    int y = top + 54;
    for (int i = 0, row = 0; i < COUNT(rows); i++) {
        if (!rows[i])
            continue;
        if (row == at)
            kit_fill(left + 8, y, 424, 30, KIT_ACTIVE);
        kit_text(left + 24, y + 2, 3, row == at ? KIT_ACTIVE_TEXT : KIT_TEXT, rows[i]);
        row++;
        y += 32;
    }
    const char *later = kit_word(SAY_PANEL), *back = kit_word("B BACK");
    kit_text((KIT_W - kit_text_width(later, 2)) / 2, y + 6, 2, KIT_QUIET, later);
    kit_hint_center(0, KIT_W, top + height - 34, KIT_BAR, KIT_BACK, back);
}

/* Until B or Menu closes it. -1: on with the talk; else how the welcome ends. */
static int menu_panel(void)
{
    int at = 0, count = has("wifi") ? 6 : 5;
    voice_hush();
    for (;;) {
        panel(at);
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT)
            return 1;
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if ((e.code == KIT_START && kit_held(KIT_SELECT)) || (e.code == KIT_SELECT && kit_held(KIT_START)))
            return 0;
        if (e.code == KIT_UP || e.code == KIT_DOWN)
            at = (at + (e.code == KIT_UP ? count - 1 : 1)) % count;
        else if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_MENU))
            return -1;
    }
}

/* What the quail does once it sits where this line is said from. */
static void act(const struct state *st, int64_t now)
{
    const struct spot *at = &spots[stands[st->turn]];
    enum quail_move move = words_of_turn(st->turn).move;
    int x = at->x, y = at->y;
    if (move == QUAIL_LOOK)
        x = at->words, y = at->middle ? at->middle : 300 + BODY_Y;
    quail_do(move, x, y, now);
}

/* Off to the perch this line is said from. True: it has a way to fly and speaks when
 * it gets there. A press can come on the way, and the next flight starts from there. */
static bool move_bird(const struct state *st, int64_t now)
{
    const struct spot *at = &spots[stands[st->turn]];
    bool first = !q.here;
    if (first || fabsf(q.x - at->x) > 4 || fabsf(q.y - at->y) > 4) {
        quail_do(first ? QUAIL_FLY_IN : QUAIL_FLY, at->x, at->y, now);
        return true;
    }
    act(st, now);
    return false;
}

static int talk(void)
{
    const char *pace = getenv("WELCOME_STILL");     /* tests: no typing, and the flat quail */
    struct state st = { HELLO, 0 };
    enum turn past[32];
    int said = 0;
    int64_t began = 0;
    bool speak = true;          /* the words are new to the person */
    bool repaint = true;        /* the screen changed, not only the bird */
    bool move = true;
    bool acting = false;        /* it is in the air, and acts when it has landed */
    bool unsaid = false;        /* the voice waits for that too */
    flat |= pace != NULL;
    shown = INT_MAX;
    if (landed && !flat) {
        const struct spot *at = &spots[stands[HELLO]];
        quail_landed(at->x, at->y, kit_now());
    }
    for (;;) {
        struct said now = words_of_turn(st.turn);
        if (speak) {
            speak = false;
            shown = pace ? INT_MAX : 0;
            fade = pace ? 16 : 0;
            draw(&st, true);        /* learns the words */
            unsaid = true;
            repaint = true;
        }
        if (move && !flat) {
            acting = move_bird(&st, kit_now());
            repaint = true;
        }
        move = false;
        /* The words begin as it comes in to land. */
        bool arriving = acting && q.flying && q.flight < q.length * 0.6f;
        if (unsaid && !arriving) {
            unsaid = false;
            voice_say(now.move == QUAIL_GLAD || st.turn == HELLO ? VOICE_GLAD : VOICE_CALM, speech);
            began = kit_now();
        }
        int wait = -1;
        if (shown != INT_MAX && !arriving) {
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
        if (st.turn == STEPS && shown == INT_MAX && !acting && fade < 16) {
            fade += 2;
            repaint = true;
            if (fade < 16)
                wait = 30;
        }
        if (repaint) {
            draw(&st, acting);
            quail_forget();
            repaint = false;
        }
        if (!flat) {
            int64_t at = kit_now();
            quail_beak(beak_open() ? 70 : 0);
            int bird = quail_draw(at);
            if (acting && !q.flying) {
                act(&st, at);
                acting = false;
                repaint = true;
                bird = 0;
            }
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
        /* Nobody waits for the quail: A while he flies puts him there at once. With words
         * still to come it shows them too, and the next press goes on. */
        if (acting && q.flying && e.type == KIT_PRESS && e.code == KIT_A) {
            int64_t at = kit_now();
            quail_arrive(at);
            act(&st, at);
            acting = false;
            repaint = true;
            if (shown != INT_MAX || (st.turn == STEPS && fade < 16)) {  /* a list is not passed unseen */
                shown = INT_MAX;
                fade = 16;
                unsaid = false;
                voice_hush();
                continue;
            }
        }
        enum turn next = st.turn;
        if (e.code == KIT_MENU && !plain) {
            /* Never "next": the panel opens. Closing it goes back to the line, all of it
             * there, or from "try it" on to what he says about it. */
            int status = menu_panel();
            if (status >= 0)
                return status;
            shown = INT_MAX;
            fade = 16;
            unsaid = false;
            repaint = true;
            if (st.turn == TRY)
                next = SEEN;
        } else if (shown != INT_MAX) {
            shown = INT_MAX;            /* this press only shows it all */
            fade = 16;
            unsaid = false;
            voice_hush();
            repaint = true;
        } else if (now.other && (e.code == KIT_LEFT || e.code == KIT_RIGHT)) {
            st.pick = e.code == KIT_RIGHT;
            repaint = true;
        } else if (e.type == KIT_PRESS && e.code == KIT_A) {
            if (st.turn == PICTURES) {     /* the scraper's own word for it */
                keep(pictures_file, st.pick ? "off\n" : "on\n");
                printf("pictures %s\n", st.pick ? "off" : "on");
                fflush(stdout);
            }
            next = after(st.turn, st.pick);
            if (st.turn == WIFI && !st.pick) {
                bool lost;
                next = connect_wifi(&lost) ? ONLINE : OFFLINE;
                if (lost)
                    return CANNOT_OPEN;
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
            y += KIT_W < 720 ? 36 : 34;
        }
    return y;
}

static inline void again_picture(int at)
{
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    kit_text_center(48 + BODY_Y, 4, KIT_ACTIVE, at ? "STILL BEING TESTED" : "WHAT YOU CAN DO");
    if (at) {
        int y = list(new_lines, COUNT(new_lines), 130 + BODY_Y, KIT_TEXT);
        list(foot_lines, COUNT(foot_lines), y + 14, KIT_ACTIVE);
    } else
        list(can_lines, COUNT(can_lines), 130 + BODY_Y, KIT_TEXT);
    help(at ? "A DONE  B BACK" : "A NEXT  B BACK");
}

static int again(void)
{
    int at = 0;
    for (;;) {
        again_picture(at);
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
        child |= !strcmp(argv[i], "--child");
        read |= !strcmp(argv[i], "--again");
        if (!strcmp(argv[i], "--has") && i + 1 < argc)
            parts = argv[++i];
        flat |= !strcmp(argv[i], "--flat");
        landed |= !strcmp(argv[i], "--landed");
        if (!strcmp(argv[i], "--wifi-screen") && i + 1 < argc)
            wifi_screen = argv[i + 1];
        if (!strcmp(argv[i], "--language-file") && i + 1 < argc)
            language_file = argv[i + 1];
        if (!strcmp(argv[i], "--pictures-file") && i + 1 < argc)
            pictures_file = argv[i + 1];
    }
    kit_keep_pair();    /* they skip it here */
    if (!kit_open(0))
        return CANNOT_OPEN;
    if (ask)
        find_languages();
    int status = 0;
    bool listed_languages = ask && !read && holding >= 2;
    landed &= !listed_languages && !read;
    if (!listed_languages || pick_language(&status)) {
        /* In a language Tangi's lines are not filed in, but a welcome is: that, not English. */
        plain = strcmp(kit_word("Hello there!"), "Hello there!") && !strcmp(kit_word(SAY_HELLO), SAY_HELLO);
        status = read ? again() : talk();
    }
    kit_close();
    return status;
}
