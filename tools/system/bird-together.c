/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Play > Together (docs/NETPLAY.md): pick a game opened lately, host or join,
 * and leave with status 23 and the usual launch request. The supervisor starts
 * the game and takes the link down after it. bird-link does the radio work.
 * Installed as /usr/bin/bird-together, run only from its menu row. */
#include "bird-kit.h"
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define START 23
#define MAX_GAMES 36
#define PATH_BYTES 1024

/* What runs where. A folder that is not here can't be played together. */
static const struct system_kind {
    const char *folder, *core;
    bool cable;
} systems[] = {
    {"GB", "gambatte", true}, {"GBC", "gambatte", true},
    {"FC", "nestopia", false}, {"SNES", "snes9x", false},
    {"MD", "genesis_plus_gx", false}, {"MS", "gearsystem", false},
    {"SG1000", "gearsystem", false}, {"PCE", "beetle_pce_fast", false},
    {"A2600", "stella", false}, {"NEOGEO", "fbneo", false},
    {"CPS1", "fbneo", false}, {"CPS2", "fbneo", false}, {"FBNEO", "fbneo", false},
};

struct game {
    char path[PATH_BYTES], name[96];
    const struct system_kind *system;
};

static struct game games[MAX_GAMES];
static int game_count;

static const char *env_or(const char *name, const char *fallback)
{
    const char *value = getenv(name);
    return value && *value ? value : fallback;
}

static const struct system_kind *system_of(const char *path)
{
    const char *roms = env_or("BIRD_ROMS", "/storage/roms/");
    size_t n = strlen(roms);
    if (strncmp(path, roms, n))
        return NULL;
    const char *folder = path + n;
    if (!strncmp(folder, ".sd2/", 5))
        folder += 5;
    for (size_t i = 0; i < sizeof(systems) / sizeof(*systems); i++) {
        size_t length = strlen(systems[i].folder);
        if (!strncmp(folder, systems[i].folder, length) && folder[length] == '/')
            return &systems[i];
    }
    return NULL;
}

static void add_game(const char *path)
{
    const struct system_kind *system = system_of(path);
    struct stat st;
    if (!system || stat(path, &st) || !S_ISREG(st.st_mode))
        return;
    /* The log is oldest first: a repeat moves to the front. */
    int at = 0;
    while (at < game_count && strcmp(games[at].path, path))
        at++;
    if (at == game_count && game_count < MAX_GAMES)
        game_count++;
    if (at == MAX_GAMES)
        at--;
    memmove(games + 1, games, (size_t)at * sizeof(*games));
    games->system = system;
    snprintf(games->path, sizeof(games->path), "%s", path);
    const char *leaf = strrchr(path, '/') + 1;
    snprintf(games->name, sizeof(games->name), "%s", leaf);
    char *dot = strrchr(games->name, '.');
    if (dot && dot != games->name)
        *dot = 0;
}

static void read_games(void)
{
    char line[PATH_BYTES];
    FILE *file = fopen(env_or("BIRD_RECENT", "/storage/bird-data/Bird/state/recent.txt"), "re");
    if (!file)
        return;
    while (fgets(line, sizeof(line), file)) {
        size_t n = strlen(line);
        if (!n || line[n - 1] != '\n')
            continue;
        line[n - 1] = 0;
        add_game(line);
    }
    fclose(file);
}

/* Runs bird-link while the screen still answers. B ends it. */
static bool work(const char *title, const char *text, char *const args[])
{
    kit_page(title);
    kit_text_wrap(60, 160, 600, 3, KIT_TEXT, text);
    kit_help("B CANCEL");
    kit_show();
    pid_t pid = fork();
    if (pid < 0)
        return false;
    if (!pid) {
        setpgid(0, 0);
        execv(env_or("BIRD_LINK", "/usr/bin/bird-link"), args);
        _exit(127);
    }
    setpgid(pid, pid);
    for (;;) {
        int status;
        if (waitpid(pid, &status, WNOHANG) == pid)
            return WIFEXITED(status) && !WEXITSTATUS(status);
        struct kit_event event = kit_wait_press(100);
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B)) {
            kill(-pid, SIGKILL);
            waitpid(pid, &status, 0);
            return false;
        }
    }
}

#define WORK(title, text, ...) \
    work(title, text, (char *const[]){ "bird-link", __VA_ARGS__, NULL })

static bool request(const struct game *g)
{
    const char *path = env_or("BIRD_REQUEST", "/run/bird/bird-launch-request");
    FILE *file = fopen(path, "we");
    if (!file)
        return false;
    bool ok = fprintf(file, "1\n%s\n%s\n%s\n", g->system->core, g->name, g->path) > 0;
    return !fclose(file) && ok;
}

/* The four digits, changed with the D-pad. */
static bool ask_code(char code[5])
{
    int at = 0;
    for (;;) {
        kit_page("JOIN");
        kit_text_center(110, 3, KIT_TEXT, "THE CODE ON THE OTHER SCREEN");
        for (int i = 0; i < 4; i++) {
            char digit[2] = {code[i], 0};
            kit_fill(196 + i * 86, 190, 70, 90, i == at ? KIT_ACTIVE : KIT_PANEL);
            kit_text(216 + i * 86, 212, 6, i == at ? KIT_BACK : KIT_TEXT, digit);
        }
        kit_help("UP DOWN DIGIT   A JOIN   B BACK");
        struct kit_event event = kit_wait_press(-1);
        if (event.type == KIT_QUIT)
            return false;
        if (event.type != KIT_PRESS && event.type != KIT_REPEAT)
            continue;
        if (event.code == KIT_B)
            return false;
        if (event.code == KIT_A)
            return true;
        if (event.code == KIT_UP)
            code[at] = code[at] == '9' ? '0' : code[at] + 1;
        else if (event.code == KIT_DOWN)
            code[at] = code[at] == '0' ? '9' : code[at] - 1;
        else if (event.code == KIT_LEFT)
            at = (at + 3) % 4;
        else if (event.code == KIT_RIGHT)
            at = (at + 1) % 4;
    }
}

static bool host(struct game *g)
{
    unsigned number = 0;
    char code[5];
    if (getrandom(&number, sizeof(number), GRND_NONBLOCK) != sizeof(number))
        number = (unsigned)kit_now() ^ (unsigned)getpid() * 7919u;
    snprintf(code, sizeof(code), "%04u", number % 10000);
    if (!WORK("HOST", "Opening the link...", "host", code)) {
        kit_message("HOST", "The link did not open.");
        return false;
    }
    if (!WORK("HOST", "Getting the game ready...", "session", "host",
              g->system->cable ? "cable" : "netplay", g->path))
        return false;
    for (;;) {
        kit_page("HOST");
        kit_text_center(110, 3, KIT_QUIET, "CODE");
        kit_text_center(150, 8, KIT_ACTIVE, code);
        kit_text_wrap(60, 260, 600, 2, KIT_TEXT,
                      "On the other handheld: Play > Together, the same game, Join, this code. "
                      "Then start yours.");
        kit_help("A START THE GAME   B CANCEL");
        struct kit_event event = kit_wait_press(-1);
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B))
            return false;
        if (event.type == KIT_PRESS && event.code == KIT_A)
            return request(g);
    }
}

static bool join(struct game *g)
{
    char code[5] = "0000";
    if (!ask_code(code))
        return false;
    if (!WORK("JOIN", "Looking for the other handheld...", "join", code)) {
        kit_message("JOIN", "Not found. Check the code, and that the other screen still shows it.");
        return false;
    }
    /* A cable's client tries again by itself, netplay's does not. */
    if (!g->system->cable &&
        !WORK("JOIN", "Linked. Waiting for the other game to start...", "wait")) {
        kit_message("JOIN", "The other game did not start.");
        return false;
    }
    return WORK("JOIN", "Starting...", "session", "join",
                g->system->cable ? "cable" : "netplay", g->path) && request(g);
}

static const char *label(void *data, int row) { (void)data; return games[row].name; }
static const char *value(void *data, int row)
{
    (void)data;
    return games[row].system->cable ? "LINK CABLE" : "2 PLAYERS";
}

int main(void)
{
    read_games();
    if (!kit_open(0))
        return 1;
    int result = 0;
    if (!game_count) {
        kit_message("PLAY TOGETHER",
                    "Open the game once from Play, then come back. It works with Game Boy, "
                    "Game Boy Color, NES, SNES, Mega Drive, Master System, PC Engine, Atari 2600 "
                    "and arcade games.");
    } else {
        struct kit_list list = {.count = game_count, .label = label, .value = value, .scale = 2};
        for (;;) {
            kit_page("PLAY TOGETHER");
            kit_list_draw(&list);
            kit_help("A CHOOSE   B BACK");
            struct kit_event event = kit_wait_press(-1);
            if (event.type == KIT_QUIT)
                break;
            if (kit_list_event(&list, event) || event.type != KIT_PRESS)
                continue;
            if (event.code == KIT_B)
                break;
            if (event.code != KIT_A)
                continue;
            struct game *g = &games[list.selected];
            static const char *const roles[] = {"Host", "Join"};
            int role = kit_choose(g->name, roles, 2);
            if (role < 0)
                continue;
            if (role == 0 ? host(g) : join(g)) {
                result = START;
                break;
            }
            /* Left half way: the radio goes off again. */
            WORK("PLAY TOGETHER", "Closing the link...", "stop");
        }
    }
    kit_close();
    return result;
}
