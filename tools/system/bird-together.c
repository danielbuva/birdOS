/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Play > Together (docs/NETPLAY.md): pick a game opened lately, host or join,
 * and leave with status 23 and the usual launch request. The supervisor starts
 * the game and takes the link down after it. bird-link does the radio work.
 * Installed as /usr/bin/bird-together, run only from its menu row. */
#include "bird-kit.h"
#include "bird-player.h"
#include <arpa/inet.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define START 23
#define MAX_GAMES 36
#define PATH_BYTES 1024
#define GUESSES 5        /* wrong codes on a shared network before A is asked for */
#define HELLO "BIRDLINK1 "
/* On A and C, right after joining, packets were lost or took seconds for a
 * while. The guest waits for this many answers in a row before its game. */
#define STEADY 40
/* The one line where the link is chosen. To be fitted to what two units measure. */
#define LINK_NOTE "Bluetooth: slower to connect, a bit more lag"
enum way { DIRECT, BLUE, SHARED };

/* What runs where. A folder that is not here can't be played together. */
enum kind { NETPLAY, CABLE, ADHOC };
static const char *const kind_word[] = {"netplay", "cable", "adhoc"};
static const struct system_kind {
    const char *folder, *core;
    enum kind kind;
} systems[] = {
    {"GB", "gambatte", CABLE}, {"GBC", "gambatte", CABLE},
    {"FC", "nestopia", NETPLAY}, {"SNES", "snes9x", NETPLAY},
    {"MD", "genesis_plus_gx", NETPLAY}, {"MS", "gearsystem", NETPLAY},
    {"SG1000", "gearsystem", NETPLAY}, {"PCE", "beetle_pce_fast", NETPLAY},
    {"A2600", "stella", NETPLAY}, {"NEOGEO", "fbneo", NETPLAY},
    {"CPS1", "fbneo", NETPLAY}, {"CPS2", "fbneo", NETPLAY}, {"FBNEO", "fbneo", NETPLAY},
    {"PSP", "ext-ppsspp", ADHOC},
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
    char log[128];
    FILE *file = fopen(env_or("BIRD_RECENT", player_file(log, sizeof(log), "recent.txt")), "re");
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

/* Runs bird-link while the screen still answers. B ends it: asked first, so that
 * a relay that made the handheld findable can take that back. */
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
            kill(-pid, SIGTERM);
            for (int i = 0; i < 100; i++) {
                if (waitpid(pid, &status, WNOHANG) == pid)
                    return false;
                usleep(10000);
            }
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
        kit_text_center(110, 3, KIT_TEXT, "ENTER THE CODE ON THE OTHER HANDHELD");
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

static void new_code(char code[5])
{
    unsigned number = 0;
    if (getrandom(&number, sizeof(number), GRND_NONBLOCK) != sizeof(number))
        number = (unsigned)kit_now() ^ (unsigned)getpid() * 7919u;
    snprintf(code, 5, "%04u", number % 10000);
}

/* A file bird-link leaves in its folder in RAM. */
static bool link_file(const char *name, char *text, size_t size)
{
    char path[PATH_BYTES];
    snprintf(path, sizeof(path), "%s/%s", env_or("BIRD_NETPLAY_DIR", "/run/bird/netplay"), name);
    if (!text)
        return !access(path, F_OK);
    FILE *file = fopen(path, "re");
    if (!file)
        return false;
    bool ok = fgets(text, (int)size, file) != NULL;
    fclose(file);
    if (ok)
        text[strcspn(text, "\n")] = 0;
    return ok;
}

/* On a shared network the two find each other by the code, sent to everyone. */
static int hello_socket(bool listen_too)
{
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0), one = 1;
    if (fd < 0)
        return -1;
    struct sockaddr_in here = {.sin_family = AF_INET,
                               .sin_port = htons((uint16_t)atoi(env_or("BIRD_LINK_PORT", "55437")))};
    setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &one, sizeof(one));
    if (listen_too && bind(fd, (struct sockaddr *)&here, sizeof(here))) {
        close(fd);
        return -1;
    }
    return fd;
}

/* Answers whoever asks. Returns the wrong codes heard so far. */
static int hello_answer(int fd, const char *code, int wrong, int *right_ones)
{
    char text[32];
    struct sockaddr_in from;
    socklen_t length = sizeof(from);
    ssize_t n;
    while (wrong < GUESSES &&
           (n = recvfrom(fd, text, sizeof(text) - 1, 0, (struct sockaddr *)&from, &length)) > 0) {
        text[n] = 0;
        if (strncmp(text, HELLO, sizeof(HELLO) - 1))
            continue;
        bool right = !strcmp(text + sizeof(HELLO) - 1, code);
        const char *answer = right ? HELLO "OK" : HELLO "NO";
        sendto(fd, answer, strlen(answer), 0, (struct sockaddr *)&from, length);
        wrong += !right;
        *right_ones += right;
        length = sizeof(from);
    }
    return wrong;
}

/* Asks the host every 50 ms until STEADY answers came back in a row, or gives
 * up after a while and lets the game try. False: B. */
static bool steady(const char *code, const char *address)
{
    int fd = hello_socket(false);
    if (fd < 0)
        return true;
    struct sockaddr_in there = {.sin_family = AF_INET,
                                .sin_port = htons((uint16_t)atoi(env_or("BIRD_LINK_PORT", "55437")))};
    inet_pton(AF_INET, env_or("BIRD_LINK_PEER", address), &there.sin_addr);
    char ask[32], text[32];
    snprintf(ask, sizeof(ask), HELLO "%s", code);
    kit_page("JOIN");
    kit_text_wrap(60, 160, 600, 3, KIT_TEXT, "Connected. Getting ready...");
    kit_help("B CANCEL");
    kit_show();
    bool on = true;
    int64_t end = kit_now() + atoi(env_or("BIRD_LINK_STEADY_MS", "20000"));
    for (int row = 0, silent = 0; on && row < STEADY && kit_now() < end;) {
        sendto(fd, ask, strlen(ask), 0, (struct sockaddr *)&there, sizeof(there));
        struct kit_event event = kit_wait_press(50);
        on = event.type != KIT_QUIT && !(event.type == KIT_PRESS && event.code == KIT_B);
        int heard = 0;
        while (recv(fd, text, sizeof(text), 0) > 0)
            heard++;
        silent = heard ? 0 : silent + 1;
        /* Four asks unanswered is 200 ms: start counting again. */
        row = silent >= 4 ? 0 : row + (heard > 0);
    }
    close(fd);
    return on;
}

/* The host's address, or false: not found, refused or B. */
static bool hello_find(const char *code, char *address, size_t size)
{
    int fd = hello_socket(false);
    if (fd < 0)
        return false;
    struct sockaddr_in all = {.sin_family = AF_INET,
                              .sin_port = htons((uint16_t)atoi(env_or("BIRD_LINK_PORT", "55437")))};
    inet_pton(AF_INET, env_or("BIRD_LINK_PEER", "255.255.255.255"), &all.sin_addr);
    char ask[32];
    snprintf(ask, sizeof(ask), HELLO "%s", code);
    kit_page("JOIN");
    kit_text_wrap(60, 160, 600, 3, KIT_TEXT, "Looking for the other handheld...");
    kit_help("B CANCEL");
    kit_show();
    bool found = false;
    for (int turn = 0; turn < 100 && !found; turn++) {
        if (turn % 5 == 0)
            sendto(fd, ask, strlen(ask), 0, (struct sockaddr *)&all, sizeof(all));
        struct kit_event event = kit_wait_press(100);
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B))
            break;
        char text[32];
        struct sockaddr_in from;
        socklen_t length = sizeof(from);
        ssize_t n = recvfrom(fd, text, sizeof(text) - 1, 0, (struct sockaddr *)&from, &length);
        if (n <= 0)
            continue;
        text[n] = 0;
        if (!strcmp(text, HELLO "NO"))
            break;
        if (!strcmp(text, HELLO "OK"))
            found = inet_ntop(AF_INET, &from.sin_addr, address, (socklen_t)size) != NULL;
    }
    close(fd);
    return found;
}

enum waited { BACK, GO, CLOSED };

/* The code on the screen, until A, B, or too many wrong tries. */
static enum waited show_code(const struct game *g, const char *code, bool shared, int fd)
{
    int wrong = 0, heard = 0;
    bool told = false;
    kit_page("HOST");
    kit_text_center(100, 3, KIT_QUIET, "CODE");
    kit_text_center(135, 8, KIT_ACTIVE, code);
    int y = kit_text_wrap(60, 240, 600, 2, KIT_TEXT, shared
        ? "On the other handheld, open Play > Together, choose the same game and Join on shared Wi-Fi, and enter this code. Then press A here. Use a Wi-Fi network you trust."
        : "On the other handheld, open Play > Together, choose the same game and Join, and enter this code. Then press A here.");
    if (g->system->kind == ADHOC)
        kit_text_wrap(60, y + 12, 600, 2, KIT_QUIET, "In the game, open the ad hoc multiplayer menu.");
    kit_help("A START THE GAME   B CANCEL");
    for (;;) {
        struct kit_event event = kit_wait_press(100);
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B))
            return BACK;
        if (event.type == KIT_PRESS && event.code == KIT_A)
            return GO;
        if (fd >= 0)
            wrong = hello_answer(fd, code, wrong, &heard);
        /* Over Bluetooth the relay says so, after the other side confirmed. */
        if (fd < 0 ? link_file("linked", NULL, 0) != told : heard >= STEADY && !told) {
            told = !told;
            kit_text_center(380, 2, told ? KIT_ACTIVE : KIT_BACK, "The other handheld is connected.");
        }
        if (wrong >= GUESSES || link_file("locked", NULL, 0))
            return CLOSED;
    }
}

static bool host(struct game *g, enum way way)
{
    bool shared = way == SHARED;
    for (;;) {
        char code[5], address[20] = "10.42.42.1";
        new_code(code);
        if (shared) {
            if (!WORK("HOST", "Connecting to your Wi-Fi...", "lan") ||
                !link_file("address", address, sizeof(address))) {
                kit_message("HOST", "No Wi-Fi. Set it up in Settings > Network > Wi-Fi first.");
                return false;
            }
        } else if (way == BLUE) {
            snprintf(address, sizeof(address), "127.0.0.1");
            if (!WORK("HOST", "Turning Bluetooth on...", "bt-host", code)) {
                kit_message("HOST", "Bluetooth did not start.");
                return false;
            }
        } else if (!WORK("HOST", "Connecting...", "host", code)) {
            kit_message("HOST", "Couldn't connect. Try Host on shared Wi-Fi.");
            return false;
        }
        if (!WORK("HOST", "Getting the game ready...", "session", "host",
                  (char *)kind_word[g->system->kind], g->path, address)) {
            kit_message("HOST", "Couldn't get the game ready. Open it once from Play.");
            return false;
        }
        /* Bluetooth carries in order by itself; the others are asked how they are. */
        int fd = way == BLUE ? -1 : hello_socket(true);
        if (shared && fd < 0)
            return false;
        enum waited waited = show_code(g, code, shared, fd);
        if (fd >= 0)
            close(fd);
        if (waited == GO)
            return request(g);
        if (waited == BACK ||
            !kit_confirm("HOST", "Too many wrong codes. The connection was closed.", "NEW CODE", "BACK"))
            return false;
        WORK("HOST", "Disconnecting...", "stop");
    }
}

static bool join(struct game *g, enum way way)
{
    bool shared = way == SHARED;
    char code[5] = "0000", address[20] = "10.42.42.1";
    if (!ask_code(code))
        return false;
    if (shared) {
        if (!WORK("JOIN", "Connecting to your Wi-Fi...", "lan")) {
            kit_message("JOIN", "No Wi-Fi. Set it up in Settings > Network > Wi-Fi first.");
            return false;
        }
        if (!hello_find(code, address, sizeof(address))) {
            kit_message("JOIN", "Not found. Check the code, and that both are on the same Wi-Fi.");
            return false;
        }
    } else if (way == BLUE) {
        snprintf(address, sizeof(address), "127.0.0.1");
        if (!WORK("JOIN", "Looking for the other handheld over Bluetooth...", "bt-join", code)) {
            kit_message("JOIN", "Not found. Check the code, and that the other handheld still shows it.");
            return false;
        }
    } else if (!WORK("JOIN", "Looking for the other handheld...", "join", code)) {
        kit_message("JOIN", "Not found. Check the code, and that the other handheld still shows it.");
        return false;
    }
    /* A cable's client tries again by itself and ad hoc asks from the game;
     * netplay does neither. */
    if (way != BLUE && !steady(code, address))
        return false;
    /* Over Bluetooth both do: the other game must be there to carry to. */
    bool waited = true;
    if (way == BLUE)
        waited = WORK("JOIN", "Connected. Waiting for the other handheld...", "bt-wait",
                      (char *)kind_word[g->system->kind]);
    else if (g->system->kind == NETPLAY)
        waited = WORK("JOIN", "Connected. Waiting for the other handheld...", "wait", address);
    if (!waited) {
        kit_message("JOIN", "The game didn't start on the other handheld.");
        return false;
    }
    if (!WORK("JOIN", "Starting...", "session", "join", (char *)kind_word[g->system->kind], g->path, address)) {
        kit_message("JOIN", "Couldn't get the game ready. Open it once from Play.");
        return false;
    }
    return request(g);
}

static const char *label(void *data, int row) { (void)data; return games[row].name; }
static const char *link_label(void *data, int row) { return ((const char *const *)data)[row]; }
static const char *value(void *data, int row)
{
    (void)data;
    static const char *const names[] = {"2 PLAYERS", "LINK CABLE", "AD HOC"};
    return names[games[row].system->kind];
}

/* Host or join, and over what. Wi-Fi first. -1: B. */
static int choose_link(const struct game *g)
{
    static const char *const all[] = {"Host", "Join", "Host on Bluetooth", "Join on Bluetooth",
                                      "Host on shared Wi-Fi", "Join on shared Wi-Fi"};
    static const char *const no_blue[] = {"Host", "Join", "Host on shared Wi-Fi", "Join on shared Wi-Fi"};
    static const int way_of[] = {0, 1, 4, 5};
    /* PSP's local play needs a network of its own, which the relay is not. */
    bool blue = g->system->kind != ADHOC;
    struct kit_list list = {.count = blue ? 6 : 4, .label = link_label,
                            .data = (void *)(blue ? all : no_blue), .scale = 2};
    for (;;) {
        kit_page(g->name);
        kit_list_draw(&list);
        if (blue)
            kit_status(LINK_NOTE);
        kit_help("A CHOOSE   B BACK");
        struct kit_event event = kit_wait_press(-1);
        if (event.type == KIT_QUIT || (event.type == KIT_PRESS && event.code == KIT_B))
            return -1;
        if (!kit_list_event(&list, event) && event.type == KIT_PRESS && event.code == KIT_A)
            return blue ? list.selected : way_of[list.selected];
    }
}

int main(void)
{
    read_games();
    if (!kit_open(0))
        return 1;
    WORK("PLAY TOGETHER", "Getting ready...", "tidy");
    int result = 0;
    if (!game_count) {
        kit_message("PLAY TOGETHER",
                    "Open the game once from Play, then come back. It works with Game Boy, "
                    "Game Boy Color, NES, SNES, Mega Drive, Master System, PC Engine, Atari 2600, "
                    "arcade and PSP games.");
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
            int role = choose_link(g);
            if (role < 0)
                continue;
            if (role % 2 == 0 ? host(g, (enum way)(role / 2)) : join(g, (enum way)(role / 2))) {
                result = START;
                break;
            }
            /* Left half way: the radio goes off again. */
            WORK("PLAY TOGETHER", "Disconnecting...", "stop");
        }
    }
    kit_close();
    return result;
}
