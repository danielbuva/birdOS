// SPDX-License-Identifier: GPL-2.0-or-later
/* What the in-game menu and the program that shows it say to each other
 * (docs/GAME_MENU.md). One message is one packet of text on a socket, its
 * fields between tabs.
 *
 * The host starts MENU_PROGRAM with two files, MENU_PANEL_FD (one panel
 * of XRGB8888, no padding) and MENU_SOCKET_FD, then sends:
 *
 *   wait                                first of all: the person may be about to open the menu. Draw
 *                                       it, but take no button and start no clock before "now"
 *   game <path>                         the file under ROMS that is open
 *   guide                               go straight to the guide
 *   at <id>                             the row to open on, else the first
 *   paused <pid>                        a program that stands still for the menu. It goes on when
 *                                       the menu ends, also if the host is gone by then
 *   row <id> <label> <value> <flags> <note>
 *   go                                  that was all, draw it
 *   now                                 after "wait": the menu is open. Buttons from before don't count
 *
 * A note that begins with MENU_KEYS_NOTE says which buttons do what: "|" starts its
 * second line, the words M, R3 and L3 are drawn as buttons and dpad as a D-pad.
 *
 * and the menu answers:
 *
 *   show <x> <y> <w> <h>                this part of the picture is ready to be seen, at the
 *                                       same place of the panel. The game stays around it
 *   left <id>, right <id>               another value: the host sends all rows and "go" again
 *   pick <id>                           do it. The menu is gone, play goes on
 *   leaving                             another game was asked for: the game is about
 *                                       to be told to end, and the menu will end too
 *   quit                                the game is about to be ended with Select and Start, which
 *                                       the menu presses when its picture is done with. A host that
 *                                       knows this shows and plays nothing of the game any more
 *
 * When either side ends, the socket closes and the other one is done too. */
#ifndef BIRD_GAME_MENU_H
#define BIRD_GAME_MENU_H
#ifndef MENU_PROGRAM
#define MENU_PROGRAM "/usr/bin/bird-game-menu"
#endif
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#define MENU_PANEL_WIDTH ((int)BIRD_DEVICE_FB_WIDTH)
#else
#define MENU_PANEL_WIDTH 720
#endif
#define MENU_PANEL_FD 3
#define MENU_SOCKET_FD 4
#define MENU_MESSAGE 1024
/* Flags of a row. */
#define MENU_VALUES '<'   /* left and right change its value */
#define MENU_LOCKED 'k'   /* stays while the handheld is locked (docs/MENU.md) */
#define MENU_NOTHING 'x'  /* can't be picked now */
#define MENU_ASKS '!'     /* A has to be pressed twice */

#define MENU_KEYS_NOTE '@'
#define MENU_ZOOM_NOTE "@ZOOM M + R3 IN L3 OUT|PAN M + dpad"

/* The recorder of the last 30 seconds makes the first while it runs. While the second
 * is there it records nothing: a clip ends with the game and not with this menu. */
#define MENU_CLIP_RING "/run/bird/clip/ring"
#define MENU_CLIP_HOLD "/run/bird/clip/hold"
#define MENU_CLIP_SAVE "/usr/bin/bird-clip-save"

#ifdef MENU_HOST
/* RetroArch and bird-kiosk have no app kit and so no translations: they say it in
 * English. The mark still brings the text to tools/words.py. */
#ifndef kit_word
#define kit_word(english) (english)
#endif
/* The host's half: start it, tell it, hear it, end it. Needs _GNU_SOURCE. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct menu_host { int socket; pid_t pid; };

static void menu_send(const struct menu_host *m, const char *text)
{
    (void)!send(m->socket, text, strlen(text), MSG_NOSIGNAL);
}

static void menu_row(const struct menu_host *m, const char *id, const char *label,
                     const char *value, const char *flags, const char *note)
{
    char text[256];
    snprintf(text, sizeof(text), "row\t%s\t%s\t%s\t%s\t%s", id, label, value, flags, note);
    menu_send(m, text);
}

/* panel is the picture. It stays the caller's. */
static bool menu_start(struct menu_host *m, int panel)
{
    extern char **environ;
    char *const arguments[] = { (char *)"bird-game-menu", NULL };
    int ends[2], theirs = -1, picture = -1;
    posix_spawn_file_actions_t files;
    posix_spawnattr_t how;
    sigset_t none, all;
    bool ok = false;
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, ends))
        return false;
    /* Out of the way of the two numbers they get. */
    theirs = fcntl(ends[1], F_DUPFD_CLOEXEC, 10);
    picture = fcntl(panel, F_DUPFD_CLOEXEC, 10);
    close(ends[1]);
    sigemptyset(&none);
    sigfillset(&all);
    if (theirs >= 0 && picture >= 0 && !posix_spawn_file_actions_init(&files)) {
        if (!posix_spawnattr_init(&how)) {
            ok = !posix_spawn_file_actions_adddup2(&files, picture, MENU_PANEL_FD) &&
                 !posix_spawn_file_actions_adddup2(&files, theirs, MENU_SOCKET_FD) &&
                 !posix_spawn_file_actions_addclosefrom_np(&files, MENU_SOCKET_FD + 1) &&
                 !posix_spawnattr_setsigmask(&how, &none) && !posix_spawnattr_setsigdefault(&how, &all) &&
                 !posix_spawnattr_setflags(&how, POSIX_SPAWN_SETSIGMASK | POSIX_SPAWN_SETSIGDEF) &&
                 !posix_spawn(&m->pid, MENU_PROGRAM, &files, &how, arguments, environ);
            posix_spawnattr_destroy(&how);
        }
        posix_spawn_file_actions_destroy(&files);
    }
    if (theirs >= 0)
        close(theirs);
    if (picture >= 0)
        close(picture);
    if (ok)
        m->socket = ends[0];
    else
        close(ends[0]);
    return ok;
}

/* true before the first picture of the menu, false after the last. */
static void menu_hold(bool hold)
{
    int fd;
    if (!hold)
        unlink(MENU_CLIP_HOLD);
    else if (!access(MENU_CLIP_RING, F_OK) &&
             (fd = open(MENU_CLIP_HOLD, O_CREAT | O_WRONLY | O_CLOEXEC, 0644)) >= 0)
        close(fd);
}

/* "SAVED 5 MIN AGO", or nothing for a file from the future: the clock was set since. */
static void menu_age(char *text, size_t size, const char *before, time_t when)
{
    long long s = (long long)time(NULL) - (long long)when;
    if (s < 0)
        snprintf(text, size, "%s", kit_word(before));
    else if (s < 60)
        snprintf(text, size, kit_word("%s JUST NOW"), kit_word(before));
    else if (s < 3600)
        snprintf(text, size, kit_word("%s %lld MIN AGO"), kit_word(before), s / 60);
    else if (s < 86400)
        snprintf(text, size, kit_word("%s %lld H AGO"), kit_word(before), s / 3600);
    else
        snprintf(text, size, kit_word("%s %lld %s AGO"), kit_word(before), s / 86400, kit_word(s < 172800 ? "DAY" : "DAYS"));
}

/* What saving here does. The age reads on from "FROM"; without one the sentence
 * has to end some other way. */
static void menu_replaces(char *text, size_t size, time_t when)
{
    if (time(NULL) < when)
        snprintf(text, size, "%s", kit_word("REPLACES THE CURRENT SAVE"));
    else
        menu_age(text, size, "REPLACES THE SAVE FROM", when);
}

/* One answer, split at its tab. False: the menu is gone. */
static bool menu_hear(const struct menu_host *m, char *text, size_t size, char **id)
{
    ssize_t n;
    do
        n = recv(m->socket, text, size - 1, 0);
    while (n < 0 && errno == EINTR);
    if (n <= 0)
        return false;
    text[n] = 0;
    *id = strchr(text, '\t');
    if (*id)
        *(*id)++ = 0;
    else
        *id = text + n;
    return true;
}

/* The numbers of a "show". False: not a part of the picture. */
static bool menu_part(const char *text, int part[4])
{
    return sscanf(text, "%d\t%d\t%d\t%d", part, part + 1, part + 2, part + 3) == 4 &&
           part[0] >= 0 && part[1] >= 0 && part[2] > 0 && part[3] > 0 &&
           part[0] <= MENU_PANEL_WIDTH - part[2] && part[1] <= 480 - part[3];
}

/* It ends by itself within a moment, a guide or a download when it is asked to. One
 * that doesn't still holds the buttons. */
static void menu_end(struct menu_host *m)
{
    int status;
    close(m->socket);
    kill(m->pid, SIGTERM);
    for (int i = 0; i < 200; i++) {
        pid_t pid = waitpid(m->pid, &status, WNOHANG);
        if (pid == m->pid || (pid < 0 && errno == ECHILD))
            return;
        usleep(1000);
    }
    kill(m->pid, SIGKILL);
    waitpid(m->pid, &status, 0);
}
#endif
#endif
