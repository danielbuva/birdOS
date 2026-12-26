/* Free games: pick one, it is fetched from its collection onto the card
 * (apps/games/README.md).
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "bird-kit.h"
#include "../../tools/phone/bird-wifi-ask.h"

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

#define MAX_GAMES 1000
#define MAX_SYSTEMS 24

struct game {
    char *system, *file, *size, *sha256, *license, *title, *author, *url, *member;
    bool here;
};
static struct game games[MAX_GAMES];
static int total;

struct shelf { const char *system; int first, count; };
static struct shelf shelves[MAX_SYSTEMS];
static int shelf_count;

static const char *roms, *changed;

/* The one child waited for, and Wi-Fi, held while this input stays open. */
static struct pollfd watched = { -1, POLLIN, 0 };
static bool child_done;
static pid_t wifi;
static int wifi_in = -1;

static const char *names(const char *system)
{
    static const char *const known[][2] = {
        { "CHIP8", "CHIP-8" }, { "DOOM", "Doom" }, { "GB", "Game Boy" },
        { "GBC", "Game Boy Color" }, { "WASM4", "WASM-4" },
    };
    for (size_t i = 0; i < sizeof(known) / sizeof(*known); i++)
        if (!strcmp(system, known[i][0]))
            return known[i][1];
    return system;
}

/* One line a game, tabs between, sorted by system. */
static bool load(const char *path)
{
    static char text[1 << 19];
    FILE *file = fopen(path, "re");
    if (!file)
        return false;
    size_t n = fread(text, 1, sizeof(text) - 1, file);
    fclose(file);
    text[n] = 0;
    char *rest = text;
    for (char *line; total < MAX_GAMES && (line = strsep(&rest, "\n"));) {
        struct game *g = &games[total];
        char **field[] = { &g->system, &g->file, &g->size, &g->sha256, &g->license,
                           &g->title, &g->author, &g->url, &g->member };
        size_t i = 0;
        if (!*line || *line == '#')
            continue;
        for (; i < sizeof(field) / sizeof(*field) && line; i++)
            *field[i] = strsep(&line, "\t");
        /* A name is a file in its folder, never a way out of it. */
        if (i < sizeof(field) / sizeof(*field) || strchr(g->system, '/') || *g->system == '.' ||
            strchr(g->file, '/') || *g->file == '.' || !*g->file)
            continue;
        if (!shelf_count || strcmp(shelves[shelf_count - 1].system, g->system)) {
            if (shelf_count == MAX_SYSTEMS)
                break;
            shelves[shelf_count++] = (struct shelf){ g->system, total, 0 };
        }
        shelves[shelf_count - 1].count++;
        total++;
    }
    return total > 0;
}

static void target(const struct game *g, char *path, size_t size, const char *suffix)
{
    snprintf(path, size, "%s/%s/%s%s", roms, g->system, g->file, suffix);
}

static bool present(const struct game *g)
{
    char path[600];
    target(g, path, sizeof(path), "");
    return !access(path, F_OK);
}

static void ready(void *data)
{
    (void)data;
    child_done = true;
    kit_post();
}

static pid_t start(const char *const argv[], int in, int out)
{
    pid_t pid = fork();
    if (!pid) {
        if (in >= 0)
            dup2(in, 0);
        if (out >= 0)
            dup2(out, 1);
        execvp(argv[0], (char *const *)argv);
        _exit(127);
    }
    return pid;
}

/* Waits for a readable descriptor while the buttons stay live. False: B. */
static bool wait_for(int fd)
{
    watched.fd = fd;
    child_done = false;
    kit_watch(&watched, 1, ready, NULL);
    while (!child_done) {
        struct kit_event event = kit_wait_press(-1);
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B))
            break;
    }
    kit_watch(&watched, 0, ready, NULL);
    return child_done;
}

/* 0 done, -1 cancelled with B, else the exit status. */
static int run(const char *const argv[], int out)
{
    pid_t pid = start(argv, -1, out);
    int fd = pid > 0 ? (int)syscall(SYS_pidfd_open, pid, 0) : -1, status = 0;
    bool finished = fd >= 0 && wait_for(fd);
    if (pid > 0 && !finished && fd >= 0)
        kill(pid, SIGTERM);
    if (pid <= 0 || waitpid(pid, &status, 0) != pid)
        status = 0x100;
    if (fd >= 0)
        close(fd);
    return !finished && fd >= 0 ? -1 : WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}

static void busy(const char *title, const char *line)
{
    kit_page(title);
    kit_text_center(220, 3, KIT_TEXT, line);
    kit_help("B CANCEL");
    kit_show();
}

/* Joins once, on the first download. NULL: online. Else what to tell. */
static const char *online(void)
{
    if (wifi > 0 || getenv("BIRD_GAMES_ONLINE"))
        return NULL;
    int in[2], out[2];
    if (pipe2(in, O_CLOEXEC) || pipe2(out, O_CLOEXEC))
        return "Couldn't start Wi-Fi";
    const char *const argv[] = { "bird-phone", "online", NULL };
    wifi_ask_on("FREE GAMES");
    busy("FREE GAMES", "Joining Wi-Fi...");
    wifi = start(argv, in[0], out[1]);
    close(in[0]);
    close(out[1]);
    char reply[64] = "";
    bool answered = wifi > 0 && wait_for(out[0]) && read(out[0], reply, sizeof(reply) - 1) > 0;
    close(out[0]);
    if (answered && !strncmp(reply, "ready ", 6)) {
        wifi_in = in[1];
        return NULL;
    }
    close(in[1]);
    int status = 0;
    if (wifi > 0 && !answered)
        kill(wifi, SIGTERM);
    if (wifi > 0)
        waitpid(wifi, &status, 0);
    wifi = 0;
    status = WIFEXITED(status) ? WEXITSTATUS(status) : 0;
    return status == 78 ? "Set up Wi-Fi in Settings > Network > Wi-Fi" :
           status == 69 ? "This card has no Wi-Fi" : "Couldn't join Wi-Fi";
}

static bool same_sum(const char *path, const char *want)
{
    int out[2];
    if (pipe2(out, O_CLOEXEC))
        return false;
    const char *const argv[] = { "sha256sum", path, NULL };
    char got[65] = "";
    pid_t pid = start(argv, -1, out[1]);
    close(out[1]);
    bool read_all = pid > 0 && read(out[0], got, 64) == 64;
    close(out[0]);
    if (pid > 0)
        waitpid(pid, NULL, 0);
    return read_all && !strcmp(got, want);
}

/* One member of an archive into a file. */
static int unpack(const char *archive, const char *member, const char *path)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return 1;
    const char *const argv[] = { "unzip", "-p", archive, member, NULL };
    int status = run(argv, fd);
    if (close(fd) && !status)
        status = 1;
    return status;
}

/* Fetch, check, then give it its name. NULL: on the card. */
static const char *fetch(struct game *g)
{
    char folder[600], path[600], part[620], archive[620];
    const char *wrong = online();
    if (wrong)
        return wrong;
    snprintf(folder, sizeof(folder), "%s/%s", roms, g->system);
    mkdir(roms, 0755);
    mkdir(folder, 0755);
    target(g, path, sizeof(path), "");
    target(g, part, sizeof(part), ".part");
    bool packed = strcmp(g->member, "-");
    /* Two games of one archive fetch it once. */
    snprintf(archive, sizeof(archive), "%s/.games-download", roms);
    const char *download = packed ? archive : part;
    busy(g->title, "Downloading...");
    if (!packed || access(archive, F_OK) || !same_sum(archive, g->sha256)) {
        const char *const argv[] = { "curl", "--silent", "--fail", "--location", "--proto", "=https",
                                     "--connect-timeout", "15", "--speed-limit", "500",
                                     "--speed-time", "20", "--output", download, g->url, NULL };
        const char *const test[] = { "curl", "--silent", "--fail", "--output", download,
                                     g->url, NULL };
        int status = run(getenv("BIRD_GAMES_ONLINE") ? test : argv, -1);
        if (status || !same_sum(download, g->sha256)) {
            unlink(download);
            /* A full card looks like a failed download to curl: say which. */
            struct statvfs room;
            if (status > 0 && !statvfs(folder, &room) &&
                (unsigned long long)room.f_bavail * room.f_frsize < strtoull(g->size, NULL, 10))
                return "The card is full.";
            return status < 0 ? "Canceled" : status ? "The download didn't work" :
                   "The download doesn't match. Try again";
        }
    }
    if (packed && unpack(archive, g->member, part)) {
        unlink(part);
        return "Couldn't unpack it. Is the card full?";
    }
    int fd = open(part, O_RDONLY | O_CLOEXEC);
    bool kept = fd >= 0 && !fsync(fd);
    if (fd >= 0)
        close(fd);
    if (!kept || rename(part, path)) {
        unlink(part);
        return "Couldn't write to the card";
    }
    g->here = true;
    if (changed) {
        int mark = open(changed, O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
        if (mark >= 0)
            close(mark);
    }
    return NULL;
}

/* ---- Screens ---- */

static const char *shelf_label(void *data, int row)
{
    (void)data;
    return names(shelves[row].system);
}

static const char *shelf_value(void *data, int row)
{
    static char text[16];
    (void)data;
    snprintf(text, sizeof(text), "%d", shelves[row].count);
    return text;
}

static const char *game_label(void *data, int row)
{
    return games[((struct shelf *)data)->first + row].title;
}

static const char *game_value(void *data, int row)
{
    return games[((struct shelf *)data)->first + row].here ? "ON CARD" : NULL;
}

static void shelf_screen(struct shelf *shelf)
{
    struct kit_list list = { .count = shelf->count, .label = game_label, .value = game_value,
                             .data = shelf };
    for (int i = 0; i < shelf->count; i++)
        games[shelf->first + i].here = present(&games[shelf->first + i]);
    const char *note = NULL;
    for (;;) {
        struct game *g = &games[shelf->first + list.selected];
        char by[200];
        snprintf(by, sizeof(by), "%s%s%s", g->author, strcmp(g->author, "-") ? ", " : "", g->license);
        kit_page(names(shelf->system));
        kit_list_draw(&list);
        kit_status(note ? note : strcmp(g->author, "-") ? by : g->license);
        kit_help("A GET   X GET ALL   B BACK");
        struct kit_event event = kit_wait_press(-1);
        if (kit_list_event(&list, event)) {
            note = NULL;
            continue;
        }
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B))
            return;
        if (event.type != KIT_PRESS)
            continue;
        if (event.code == KIT_A) {
            note = g->here ? "Already on your card" : fetch(g);
            if (!note)
                note = "Saved. Find it in Play";
        } else if (event.code == KIT_X &&
                   kit_confirm("GET ALL", "Download every game of this system?", "GET", "NO")) {
            int got = 0;
            note = NULL;
            for (int i = 0; i < shelf->count && !note; i++)
                if (!games[shelf->first + i].here && !(note = fetch(&games[shelf->first + i])))
                    got++;
            static char text[80];
            if (!note) {
                snprintf(text, sizeof(text), "%d saved. They are in Play", got);
                note = text;
            }
        }
    }
}

int main(void)
{
    roms = getenv("BIRD_ROMS");
    changed = getenv("BIRD_CHANGED");
    if (!roms || !kit_open(0))
        return 1;
    if (!load("catalog.tsv")) {
        kit_message("FREE GAMES", "The list of games is missing.");
        kit_close();
        return 1;
    }
    struct kit_list list = { .count = shelf_count, .label = shelf_label, .value = shelf_value };
    for (;;) {
        kit_page("FREE GAMES");
        kit_list_draw(&list);
        kit_status("Free games their makers let anyone share");
        kit_help("A OPEN   B EXIT");
        struct kit_event event = kit_wait_press(-1);
        if (kit_list_event(&list, event))
            continue;
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B))
            break;
        if (event.type == KIT_PRESS && event.code == KIT_A)
            shelf_screen(&shelves[list.selected]);
    }
    char leftover[600];
    snprintf(leftover, sizeof(leftover), "%s/.games-download", roms);
    unlink(leftover);
    kit_close();
    /* Closing its input is how bird-phone is told to turn Wi-Fi off. */
    if (wifi_in >= 0)
        close(wifi_in);
    if (wifi > 0)
        waitpid(wifi, NULL, 0);
    return 0;
}
