// SPDX-License-Identifier: GPL-2.0-or-later
/* The menu inside a game (docs/GAME_MENU.md). It is started when Menu is tapped
 * and ends when it closes, so nothing of it is there while a game runs. The
 * program that shows the game has paused it and lends this one a picture. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include "bird-kit.h"
#include "game-menu.h"
#include "bird-music.h"
#ifdef BIRD_DEVICE_NO_STICKS
#include "../../launcher/bird-dpad-mode.h"
#endif
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#if !defined(MENU_NO_GUIDE) && __has_include("../guide/guide.h")
#include "../guide/guide.h"
#define HAS_GUIDE 1
#else
#define HAS_GUIDE 0
#endif
#if __has_include("../notes/notes.h")
#include "../notes/notes.h"
#define HAS_NOTES 1
#else
#define HAS_NOTES 0
#endif
#if __has_include("../patches/patches.h")
#include "../patches/patches.h"
#define HAS_PATCHES 1
#else
#define HAS_PATCHES 0
#endif
#include "power.h"

#ifndef MENU_LOCK
#define MENU_LOCK (getenv("BIRD_LOCK") ? getenv("BIRD_LOCK") : "/storage/bird-data/Bird/state/lock")
#endif
#define BATTERY (getenv("MENU_BATTERY") ? getenv("MENU_BATTERY") : "/sys/class/power_supply/battery/capacity")
#define BATTERY_LEFT (getenv("MENU_LEFT") ? getenv("MENU_LEFT") : "/run/bird/battery-left") /* minutes */

/* The box on the panel, from the frontend's look. Everything below is inside it. */
#define ROW 36
#define BAR 42
#define NOTE 46
#define FOOT 34
#define GAP 12
#define ROWS 24
struct box { int x, y, w, h; };
static struct box box;
static const struct box whole = { 0, 0, KIT_W, KIT_H };
static int left, right, list_y, note_y, foot_y, shown_rows;

static struct row { char id[16], label[24], value[24], flags[8], note[64]; } rows[ROWS];
static int count, theirs, selected, top, asked = -1;
static char game[MENU_MESSAGE], name[MENU_MESSAGE];
static bool straight, gone, locked, waits;
static struct box told, seen;

static void say(const char *what, const char *id)
{
    char text[64];
    int n = snprintf(text, sizeof(text), "%s\t%s", what, id);
    if (send(MENU_SOCKET_FD, text, (size_t)n, MSG_NOSIGNAL) != n)
        gone = true;
}

/* The picture is in the panel's memory by now. */
static void shown(void)
{
    char part[40];
    if (!memcmp(&told, &seen, sizeof(told)))
        return;
    told = seen;
    snprintf(part, sizeof(part), "%d\t%d\t%d\t%d", told.x, told.y, told.w, told.h);
    say("show", part);
}

static bool has(const struct row *r, char flag)
{
    return strchr(r->flags, flag) != NULL;
}

static void capitals(char *text)
{
    for (; *text; text++)
        if (*text >= 'a' && *text <= 'z')
            *text -= 32;
}

static void add(const char *id, const char *label, const char *value, const char *flags, const char *note)
{
    if (count == ROWS || (locked && !strchr(flags, MENU_LOCKED)))
        return;
    struct row *r = rows + count++;
    snprintf(r->id, sizeof(r->id), "%s", id);
    snprintf(r->label, sizeof(r->label), "%s", label);
    snprintf(r->value, sizeof(r->value), "%s", value);
    capitals(r->value);
    snprintf(r->flags, sizeof(r->flags), "%s", flags);
#ifdef BIRD_DEVICE_NO_STICKS
    /* The player supplies the row. Show the controls on this handheld
     * even when a player sends the stick-click shortcut. */
    if (*note == MENU_KEYS_NOTE && !strcmp(id, "zoom"))
        note = "@ZOOM LEFT OR RIGHT|PAN M + dpad";
#endif
#ifdef BIRD_DEVICE_MENU_M
    /* The player and the app share note keys. Adapt only button prompts,
     * before translation, when the list is received. */
    if (*note == 'G') {
        if (!strcmp(note, "GAME SHORTCUT: MENU + R2"))
            note = "GAME SHORTCUT: M + R2";
        else if (!strcmp(note, "GAME SHORTCUT: MENU + X"))
            note = "GAME SHORTCUT: M + X";
    } else if (*note == 'P' && !strcmp(note, "PRESS MENU + Y TO OPEN IT IN GAME"))
        note = "PRESS M + Y TO OPEN IT IN GAME";
    else if (*note == 'M' && !strcmp(note, "MENU + A MOVES IT. A HERE CLOSES IT"))
        note = "M + A MOVES IT. A HERE CLOSES IT";
#endif
    snprintf(r->note, sizeof(r->note), "%s", note);
}

/* Music that plays on its own (tools/music): state, name, volume, in games. */
static struct { bool on, paused; char title[64], volume[8], games[16]; } music;

static void music_read(void)
{
    char text[200] = "", *rest = text, *field[4];
    int fd = open(BIRD_MUSIC_NOW, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, text, sizeof(text) - 1);
    if (fd >= 0)
        close(fd);
    text[n > 0 ? n : 0] = 0;
    music.on = n > 0;
    for (int i = 0; i < 4; i++)
        field[i] = rest ? strsep(&rest, "\n") : "";
    music.paused = !strcmp(field[0], "paused");
    snprintf(music.title, sizeof(music.title), "%s", field[1]);
    snprintf(music.volume, sizeof(music.volume), "%s", field[2]);
    snprintf(music.games, sizeof(music.games), "%s", field[3]);
    capitals(music.title);
}

static const char *games_word(void)
{
    return !strcmp(music.games, "keep") ? "AS LOUD" : !strcmp(music.games, "pause") ? "PAUSE" : "QUIETER";
}

static void music_rows(void)
{
    if (!music.on)
        return;
    char volume[16];
    snprintf(volume, sizeof(volume), "%s%%", music.volume);
    add("music", music.paused ? "PLAY MUSIC" : "PAUSE MUSIC", "", "k", music.title);
    add("music-next", "NEXT TRACK", "", "k", music.title);
    add("music-volume", "MUSIC VOLUME", volume, "k<", "");
    add("music-games", "IN GAMES", games_word(), "<", "MUSIC WHILE A GAME PLAYS");
}

/* The keeper does it; the row shows at once what it was told to do. */
static void music_press(struct row *r, int by)
{
    if (!strcmp(r->id, "music")) {
        bird_music_tell("toggle");
        music.paused = !music.paused;
        snprintf(r->label, sizeof(r->label), "%s", music.paused ? "PLAY MUSIC" : "PAUSE MUSIC");
    } else if (!strcmp(r->id, "music-next")) {
        bird_music_tell("next");
    } else if (!strcmp(r->id, "music-volume")) {
        int volume = atoi(music.volume) + 10 * by;
        volume = volume < 0 ? 0 : volume > 100 ? 100 : volume;
        bird_music_tell(by > 0 ? "up-volume" : "down-volume");
        snprintf(music.volume, sizeof(music.volume), "%d", volume);
        snprintf(r->value, sizeof(r->value), "%d%%", volume);
    } else {
        /* The keeper's order, both ways round. */
        static const char *const order[] = { "quieter", "keep", "pause" };
        int at = !strcmp(music.games, "keep") ? 1 : !strcmp(music.games, "pause") ? 2 : 0;
        at = (at + (by > 0 ? 1 : 2)) % 3;
        for (int i = 0; i < (by > 0 ? 1 : 2); i++)
            bird_music_tell("games");
        snprintf(music.games, sizeof(music.games), "%s", order[at]);
        snprintf(r->value, sizeof(r->value), "%s", games_word());
    }
}

/* The D-pad as the left stick (docs/DPAD_STICK.md). While this menu has the
 * buttons the pad driver reports them as ever, so the mode needs no change here. */
#define DPAD_STICK (getenv("MENU_DPAD") ? getenv("MENU_DPAD") : \
                    "/sys/devices/platform/rocknix-singleadc-joypad/dpad_stick")

/* 0 or 1, or -1 where the kernel has no such thing. */
static int dpad_stick(void)
{
    char c = 0;
    int fd = open(DPAD_STICK, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    ssize_t n = read(fd, &c, 1);
    close(fd);
    return n == 1 ? c == '1' : -1;
}

#ifdef BIRD_DEVICE_NO_STICKS
static bool dpad_changed;
static void dpad_chord(void)
{
    int on = dpad_stick();
    if (on >= 0 && !locked && pad_choose(!on, DPAD_STICK))
        dpad_changed = true;
}
#endif

static void change_dpad(void)
{
    int on = dpad_stick();
#ifdef BIRD_DEVICE_NO_STICKS
    int mode = pad_choice();
    if (mode != PAD_PER_GAME) {
        if (mode != PAD_BAD && on >= 0)
            (void)pad_choose(!on, DPAD_STICK);
        return;
    }
#endif
    int fd = open(DPAD_STICK, O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    (void)!write(fd, on == 1 ? "0\n" : "1\n", 2);
    close(fd);
}

/* BIRD_PROVIDER_CORE is there for RetroArch's cores, the only ones Saver slows. */
static const char *power_core(void)
{
    const char *core = getenv("BIRD_PROVIDER_CORE");
    return core ? core : "";
}

static void power_row(struct row *r)
{
    enum perf_mode now = power_now(game, power_core());
    snprintf(r->value, sizeof(r->value), "%s", power_modes[now].label);
    snprintf(r->note, sizeof(r->note), "%s", power_modes[now].note);
}

/* What this program can do by itself, below the host's rows. */
static void own_rows(void)
{
    count = theirs;
    if (*game && getenv("BIRD_PERF_CHOICE")) {
        int before = count;
        add("power", "POWER MODE", "", "<", "");
        if (count > before)
            power_row(rows + before);
    }
    music_read();
    music_rows();
    int stick = dpad_stick();
    if (stick >= 0)
#ifdef BIRD_DEVICE_NO_STICKS
        add("dpad", "D-PAD AS STICK", stick ? "ON" : "OFF", "k<",
            pad_choice() == PAD_PER_GAME ? "PER GAME" : "GAME SHORTCUT: MENU + X");
#else
        add("dpad", "D-PAD AS STICK", stick ? "ON" : "OFF", "k<", "GAME SHORTCUT: MENU + X");
#endif
    if (!access(MENU_CLIP_RING, F_OK))
        add("clip", "SAVE LAST 30 SECONDS", "", "k", "SAVES A VIDEO TO WATCH");
#if HAS_GUIDE
    bool there = *game && guide_has(game);
    if (*game)
        add("guide", there ? "GUIDE" : "DOWNLOAD GUIDE", "", "k",
            there ? "PRESS MENU + Y TO OPEN IT IN GAME" : "SEARCHES ONLINE");
#endif
#if HAS_NOTES
    if (*game)
        add("notes", "NOTES", "", "k", notes_has(game) ? "YOUR NOTES FOR THIS GAME" : "");
#endif
#if HAS_PATCHES
    if (*game && patches_has(game))     /* a list or a patch is on the card */
        add("patches", "PATCHES", "", "", "TRANSLATIONS AND HACKS FOR THIS GAME");
#endif
    add("quit", "QUIT GAME", "", "k", "");
}

/* The kiosk's game stands still. If the kiosk crashed nobody else would wake it. */
static pid_t paused;
static void go_on(void)
{
    if (paused > 1)
        kill(paused, SIGCONT);
}

/* All rows, up to "go". The menu's own ones stand around the host's. */
static bool listen_to_host(void)
{
    char text[MENU_MESSAGE], old[sizeof(rows[0].id)] = "";
    if (count)
        snprintf(old, sizeof(old), "%s", rows[selected].id);
    count = 0;
    asked = -1;
    add("resume", "RESUME GAME", "", "k", "");
    for (;;) {
        ssize_t n = recv(MENU_SOCKET_FD, text, sizeof(text) - 1, 0);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        text[n] = 0;
        if (!strncmp(text, "paused\t", 7)) {
            if (!paused)
                atexit(go_on);
            paused = atoi(text + 7);
            power_game = paused;
            continue;
        }
        if (!strncmp(text, "game\t", 5)) {      /* any name is allowed in a path */
            snprintf(game, sizeof(game), "%s", text + 5);
            continue;
        }
        if (!strcmp(text, "wait")) {
            waits = true;
            continue;
        }
        if (!strncmp(text, "at\t", 3)) {        /* the row to open on */
            snprintf(old, sizeof(old), "%.*s", (int)sizeof(old) - 1, text + 3);
            continue;
        }
        char *rest = text, *field[6];
        for (int i = 0; i < 6; i++)
            field[i] = rest ? strsep(&rest, "\t") : "";
        if (!strcmp(field[0], "row"))
            add(field[1], field[2], field[3], field[4], field[5]);
        else if (!strcmp(field[0], "guide"))
            straight = true;
        else if (!strcmp(field[0], "go"))
            break;
    }
    theirs = count;
    own_rows();
    for (selected = count - 1; selected > 0 && strcmp(rows[selected].id, old); selected--) {}
    return true;
}

/* "Tetris (World) (Rev 1).gb" is TETRIS. */
static void name_game(void)
{
    const char *base = strrchr(game, '/');
    snprintf(name, sizeof(name), "%s", base ? base + 1 : game);
    char *end = strrchr(name, '.');
    if (end && end != name)
        *end = 0;
    size_t n = strcspn(name, "([");
    while (n && name[n - 1] == ' ')
        n--;
    if (n)
        name[n] = 0;
    capitals(name);
}

/* A small number from a file, or -1. */
static int number_in(const char *path)
{
    char text[8] = "";
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
    if (fd >= 0)
        close(fd);
    return n > 0 ? atoi(text) : -1;
}

/* "62%  3 H": what is left, and about how long that lasts when somebody worked it out. */
static void battery(char *text, size_t size)
{
    int percent = number_in(BATTERY), minutes = number_in(BATTERY_LEFT);
    *text = 0;
    if (percent >= 0 && minutes >= 60)
        snprintf(text, size, "%d%%  %d H", percent, (minutes + 30) / 60);
    else if (percent >= 0 && minutes > 0)
        snprintf(text, size, "%d%%  %d MIN", percent, minutes);
    else if (percent >= 0)
        snprintf(text, size, "%d%%", percent);
}

/* As high as its rows need, and where the frontend wants it. */
static void measure(void)
{
    const struct bird_look *l = &kit_look;
    int edge = l->border, inside = edge + GAP;
    int room = (KIT_H - 2 * edge - 3 * GAP - BAR - NOTE - FOOT) / ROW;
    shown_rows = l->rows < room ? l->rows : room;
    if (shown_rows > count)
        shown_rows = count;
    box.w = l->width;
#if KIT_NARROW
    if (box.w > KIT_W)
        box.w = KIT_W;
#endif
    box.h = 2 * edge + 3 * GAP + BAR + shown_rows * ROW + NOTE + FOOT;
    box.x = (KIT_W - box.w) / 2 * l->x;
    box.y = (KIT_H - box.h) / 2 * l->y;
    left = box.x + inside;
    right = box.x + box.w - inside;
    list_y = box.y + inside + BAR + GAP;
    note_y = list_y + shown_rows * ROW + GAP;
    foot_y = note_y + NOTE;
}

static void draw_row(int i)
{
    if (i < top || i >= top + shown_rows || i >= count)
        return;
    const struct row *r = rows + i;
    bool on = i == selected, ask = i == asked, values = has(r, MENU_VALUES);
    int y = list_y + (i - top) * ROW;
    uint32_t back = !on ? KIT_BACK : ask ? KIT_BAD : KIT_ACTIVE;
    uint32_t text = on ? KIT_ACTIVE_TEXT : has(r, MENU_NOTHING) ? KIT_QUIET : KIT_TEXT;
    char value[32];
    kit_fill(left, y, right - left, ROW - 2, back);
    snprintf(value, sizeof(value), values ? "< %s >" : "%s", ask ? "" : r->value);
    if (*value && !ask)
        kit_text_right(right - 12, y + 5, 3, on ? KIT_ACTIVE_TEXT : KIT_QUIET, value);
    kit_text_cut(left + 12, y + 5, right - left - 24 - (ask ? 0 : kit_text_width(value, 3)), 3,
                 text, ask ? "PRESS A AGAIN TO CONFIRM" : r->label);
}

/* The D-pad, small: a cross, with the middle marked. */
static void draw_pad(int x, int y)
{
    kit_fill(x + 7, y - 4, 8, 22, KIT_QUIET);
    kit_fill(x, y + 3, 22, 8, KIT_QUIET);
    kit_fill(x + 9, y + 5, 4, 4, KIT_BACK);
}

/* "ZOOM M + R3 IN" with the buttons as they look (MENU_KEYS_NOTE). */
static void draw_keys(const char *text)
{
    int x = left + 12, y = note_y + 2;
    while (*text) {
        char word[12];
        size_t n = strcspn(text, " |");
        snprintf(word, sizeof(word), "%.*s", (int)n, text);
        if (!strcmp(word, "M") || !strcmp(word, "R3") || !strcmp(word, "L3"))
            x = kit_button(x, y, KIT_QUIET, KIT_BACK, word) + 6;
        else if (!strcmp(word, "dpad")) {
            draw_pad(x, y);
            x += 28;
        } else if (n) {
            kit_text(x, y, 2, KIT_QUIET, word);
            x += kit_text_width(word, 2) + 8;
        }
        text += n;
        if (*text == '|') {
            x = left + 12;
            y += 24;
        }
        if (*text)
            text++;
    }
}

static void draw_note(void)
{
    const struct row *r = rows + selected;
    kit_fill(left, note_y, right - left, NOTE, KIT_BACK);
    if (*r->note == MENU_KEYS_NOTE)
        draw_keys(r->note + 1);
    else
        kit_text_wrap(left + 12, note_y, right - left - 24, 2, KIT_QUIET, r->note);
}

/* The speed first, then what the person sees, then the card. */
static void change_power(struct row *r, int by)
{
    const char *core = power_core();
    int most = perf_caps(core) ? 3 : 2;
    int mode = ((int)power_now(game, core) + by + most) % most;
    const char *word = power_modes[mode].word;
    snprintf(r->value, sizeof(r->value), "%s", power_modes[mode].label);
    snprintf(r->note, sizeof(r->note), "%s", power_modes[mode].note);
    draw_row(selected);
    draw_note();
    kit_show();
    if (!bird_perf_now(core, word, power_lives)) {
        r->value[0] = 0;
        snprintf(r->note, sizeof(r->note), "COULDN'T CHANGE IT");
    } else {
        power_later(mode);
        if (power_keep(game, word))
            return;
        snprintf(r->note, sizeof(r->note), "COULDN'T SAVE IT FOR THIS GAME");
    }
    draw_row(selected);
    draw_note();
}

static void draw(void)
{
    char text[32];
    int edge = kit_look.border;
    measure();
    seen = box;
    if (selected < top)
        top = selected;
    if (selected >= top + shown_rows)
        top = selected - shown_rows + 1;
    if (top > count - shown_rows)
        top = count - shown_rows;
    kit_fill(box.x, box.y, box.w, box.h, kit_look.edge);
    kit_fill(box.x + edge, box.y + edge, box.w - 2 * edge, box.h - 2 * edge, KIT_BACK);
    kit_fill(left, box.y + edge + GAP, right - left, BAR, KIT_BAR);
    battery(text, sizeof(text));
    kit_text_right(right - 12, box.y + edge + GAP + 13, 2, KIT_BAR_TEXT, text);
    kit_text_cut(left + 12, box.y + edge + GAP + 8, right - left - 36 - kit_text_width(text, 2), 3,
                 KIT_BAR_TEXT, *name ? name : "GAME");
    for (int i = top; i < count; i++)
        draw_row(i);
    if (top > 0)
        kit_text(right - 1, list_y, 2, KIT_QUIET, "^");
    if (top + shown_rows < count)
        kit_text(right - 1, list_y + shown_rows * ROW - 22, 2, KIT_QUIET, "v");
    draw_note();
    /* Small and centred at the bottom, no part of the list. */
    const char *help = kit_word("A SELECT   B BACK");
    kit_hint_center(box.x, box.w, foot_y + 5, KIT_QUIET, KIT_BACK, help);
}

static void move(int by)
{
    int before = selected;
    selected = (selected + by + count) % count;
    asked = -1;
    if (selected < top || selected >= top + shown_rows) {
        draw();
        return;
    }
    draw_row(before);
    draw_row(selected);
    draw_note();
}

/* The host went away, or it has nothing to say: this ends. */
static struct pollfd host = { .fd = MENU_SOCKET_FD, .events = POLLIN };
static void host_ready(void *unused)
{
    char text[MENU_MESSAGE];
    (void)unused;
    ssize_t n = recv(MENU_SOCKET_FD, text, sizeof(text), MSG_DONTWAIT);
    if (n == 0 || (n < 0 && errno != EAGAIN && errno != EINTR)) {
        gone = true;
        host.fd = -1;
        kit_post();
    }
}

/* Says that buttons came up and went down, to everybody who listens. The kernel
 * passes on changes only: one that is down already has to come up first or nobody
 * hears that it was pressed. */
struct key { int code, value; };
static void say_keys(const struct key *keys, size_t count)
{
    const char *test = getenv("MENU_KEYS");
    struct input_event e[2 * 2 * KIT_BUTTONS] = {0};
    if (!count || count > sizeof(e) / sizeof(*e) / 2)
        return;
    for (size_t i = 0; i < count; i++) {
        e[2 * i] = (struct input_event){ .type = EV_KEY, .code = (uint16_t)keys[i].code, .value = keys[i].value };
        e[2 * i + 1] = (struct input_event){ .type = EV_SYN, .code = SYN_REPORT };
    }
    int fd = open(test ? test : "/dev/input/event4", O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    if (write(fd, e, 2 * count * sizeof(*e)) < 0) {}   /* one call: a finger may not come in between */
    close(fd);
}

/* Select+Start, which ends any game (docs/RETURN_PATH.md). The buttons are said to be
 * pressed once more, so there is one way out of a game and one owner of its saves. */
static void quit_game(void)
{
    static const struct key chord[] = {
        { BTN_SELECT, 0 }, { BTN_START, 0 },
        { BTN_SELECT, 1 }, { BTN_START, 1 }, { BTN_START, 0 }, { BTN_SELECT, 0 },
    };
    say_keys(chord, sizeof(chord) / sizeof(*chord));
}

/* What was pressed while this was on its way out belongs to the game. */
static void press_again(const int *codes, int count)
{
    struct key keys[2 * KIT_BUTTONS];
    for (int i = 0; i < count; i++) {
        keys[i] = (struct key){ codes[i], 0 };
        keys[count + i] = (struct key){ codes[i], 1 };
    }
    say_keys(keys, 2 * (size_t)count);
}

static void give_back(void)
{
    int codes[KIT_BUTTONS], count = kit_ungrab(codes, KIT_BUTTONS);
    press_again(codes, count);
}

static bool save_clip(void)
{
    extern char **environ;
    char *const arguments[] = { "bird-clip-save", NULL };
    pid_t pid;
    int status;
    return !posix_spawn(&pid, MENU_CLIP_SAVE, NULL, NULL, arguments, environ) &&
           waitpid(pid, &status, 0) == pid && !status;
}

/* A screen of its own, as big as the panel. It says with GUIDE_TO_GAME or
 * NOTES_TO_GAME, both 1, that the person wants the game and not this menu. */
static bool visit(int (*screen)(const char *game))
{
    alarm(0);                   /* reading takes as long as it takes */
    seen = whole;
    bool to_game = screen(game) == 1;
    kit_watch(&host, 1, host_ready, NULL);      /* it may have watched files of its own */
    alarm(10);
    return to_game || gone;
}

/* Drawn, but the person may still want something else: Menu is down and not let go yet
 * (docs/GAME_MENU.md, "Ready before the release"). False: it was something else. */
static bool wait_for_now(void)
{
    char text[8];
    kit_show();
    return recv(MENU_SOCKET_FD, text, sizeof(text), 0) == 3 && !memcmp(text, "now", 3);
}

#include "switcher.h"

int main(void)
{
    bool quit = false, twice;
    bool gone_on = false; /* to another game */
    /* A menu that hangs would keep the buttons. The kernel gives them back when it dies. */
    signal(SIGALRM, SIG_DFL);
    alarm(10);
    power_host = getppid();
    locked = !access(MENU_LOCK, F_OK) || errno != ENOENT;
    kit_keep_pair();        /* they are Quit, which the host does */
    if (!listen_to_host() || !kit_open_on(MENU_PANEL_FD, KIT_THEMED))
        return 1;
    close(MENU_PANEL_FD);
    name_game();
    kit_on_show(shown);
    if (waits) {
        draw();
        if (!wait_for_now())
            return 0;
        kit_forget();
    }
    /* Only now: a tap from here on waits in the pad's queue for this program. */
    twice = told_twice();
    int64_t opened = kit_now();
#ifdef BIRD_DEVICE_NO_STICKS
    kit_on_dpad(dpad_chord);
#endif
    kit_grab();
    kit_watch(&host, 1, host_ready, NULL);
#if HAS_GUIDE
    if (straight && *game && visit(guide_open))
        goto out;
#endif
    if (twice && !straight && read_cards()) {
        gone_on = switcher(&quit);
        goto out;
    }
    if (!waits)
        draw();
    /* A busy button program may say "twice" only after this one looked: it looks
     * once more when the time for a second tap is over. */
    bool late = !twice && !straight;
    while (!gone) {
        const struct row *r = rows + selected;
        int64_t rest = opened + TWICE_MS - kit_now();
        alarm(0);
        struct kit_event e = kit_wait(!late ? -1 : rest > 0 ? (int)rest : 0);
        alarm(10);
        if (e.type == KIT_QUIT)
            break;
#ifdef BIRD_DEVICE_NO_STICKS
        if (dpad_changed) {
            dpad_changed = false;
            own_rows();
            draw();
        }
#endif
        if (e.type == KIT_TIME && late) {
            late = false;
            if (told_twice() && read_cards()) {
                gone_on = switcher(&quit);
                break;
            }
        }
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        bool first = e.type == KIT_PRESS;
        if (kit_held(KIT_SELECT) && kit_held(KIT_START)) {
            quit = true;
            break;
        }
        if (e.code == KIT_UP || e.code == KIT_STICK_UP)
            move(first || selected > 0 ? -1 : 0);
        else if (e.code == KIT_DOWN || e.code == KIT_STICK_DOWN)
            move(first || selected < count - 1 ? 1 : 0);
        else if ((e.code == KIT_LEFT || e.code == KIT_RIGHT || e.code == KIT_A) && !strncmp(r->id, "music-", 6) &&
                 has(r, MENU_VALUES)) {
            music_press(rows + selected, e.code == KIT_LEFT ? -1 : 1);
            draw_row(selected);
        } else if ((e.code == KIT_LEFT || e.code == KIT_RIGHT || (first && e.code == KIT_A)) &&
                 !strcmp(r->id, "dpad")) {
            change_dpad();
            own_rows();
            draw();
        } else if ((e.code == KIT_LEFT || e.code == KIT_RIGHT || (first && e.code == KIT_A)) &&
                 !strcmp(r->id, "power")) {
            change_power(rows + selected, e.code == KIT_LEFT ? -1 : 1);
        } else if ((e.code == KIT_LEFT || e.code == KIT_RIGHT) && has(r, MENU_VALUES)) {
            say(e.code == KIT_LEFT ? "left" : "right", r->id);
            if (!gone && listen_to_host())
                draw();
            else
                break;
        } else if (first && e.code == KIT_MENU && kit_menu_at() - opened < TWICE_MS /* when pressed, not when seen */ && read_cards()) {
            gone_on = switcher(&quit);
            break;
        } else if (first && (e.code == KIT_B || e.code == KIT_MENU))
            break;
        else if (first && e.code == KIT_A && !has(r, MENU_NOTHING)) {
            if (has(r, MENU_ASKS) && asked != selected) {
                asked = selected;
                draw_row(selected);
                continue;
            }
            if (!strcmp(r->id, "resume"))
                break;
            if (!strncmp(r->id, "music", 5)) {
                music_press(rows + selected, 1);
                draw_row(selected);
                continue;
            }
            if (!strcmp(r->id, "quit")) {
                quit = true;
                break;
            }
            int (*screen)(const char *) = NULL;
#if HAS_GUIDE
            if (!strcmp(r->id, "guide"))
                screen = guide_open;
#endif
#if HAS_NOTES
            if (!strcmp(r->id, "notes"))
                screen = notes_open;
#endif
#if HAS_PATCHES
            if (!strcmp(r->id, "patches"))
                screen = patches_open;
#endif
            if (!strcmp(r->id, "clip")) {
                bool ok = save_clip();
                snprintf(rows[selected].note, sizeof(rows[selected].note), "%s",
                         ok ? "SAVED" : "COULDN'T SAVE");
                draw_note();
                continue;
            }
            if (screen) {
                if (visit(screen))
                    break;
                own_rows();     /* there may be a guide now */
                draw();
                continue;
            }
            say("pick", r->id);
            break;
        }
    }
out:
    told_twice(); /* a word for this menu is not for the next one */
    if (quit || gone_on)
        power_forget();
    if (quit)
        say("quit", "");        /* so that no sound and no picture of the game comes back for a moment */
    else if (!gone_on)
        give_back(); /* a choice that failed has given back already */
    kit_on_show(NULL);
    kit_close();
    if (quit)
        quit_game();
    return 0;
}
