/* Wi-Fi for a job, from a C program: start "bird-phone online", read its lines,
 * and draw the screen with the code. Used by bird-phone itself and by the
 * file-transfer app (docs/TRANSFER.md#wi-fi-for-a-job). */
#ifndef BIRD_ONLINE_H
#define BIRD_ONLINE_H
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <spawn.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include "bird-kit.h"
#include "bird-wifi-ask.h"

#define ONLINE_NO_WIFI 69
#define ONLINE_NOT_CONNECTED 75
#define ONLINE_NO_NETWORK 78
#define ONLINE_OFF 77 /* turned off by hand (bird-network.sh) */

#ifndef BIRD_PHONE
#define BIRD_PHONE "/usr/bin/bird-phone"
#endif

extern char **environ;

struct online {
    pid_t pid;
    int hold; /* its input: closing it lets Wi-Fi go */
    int out;
    char line[128];
    size_t size;
    char address[48];
    bool ready, open;
    int status; /* how it ended */
};

/* A program with a pipe on both ends. Nothing of ours leaks into it. */
static pid_t online_spawn(const char *const argv[], int *in, int *out)
{
    int to[2], from[2];
    pid_t pid = -1;
    if (pipe2(to, O_CLOEXEC))
        return -1;
    if (pipe2(from, O_CLOEXEC)) {
        close(to[0]);
        close(to[1]);
        return -1;
    }
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, to[0], 0);
    posix_spawn_file_actions_adddup2(&actions, from[1], 1);
    if (posix_spawn(&pid, argv[0], &actions, NULL, (char *const *)argv, environ))
        pid = -1;
    posix_spawn_file_actions_destroy(&actions);
    close(to[0]);
    close(from[1]);
    if (pid < 0) {
        close(to[1]);
        close(from[0]);
        return -1;
    }
    *in = to[1];
    *out = from[0];
    fcntl(*out, F_SETFL, O_NONBLOCK);
    return pid;
}

static bool online_start(struct online *online)
{
    const char *const argv[] = {BIRD_PHONE, "online", NULL};
    memset(online, 0, sizeof(*online));
    online->pid = online_spawn(argv, &online->hold, &online->out);
    if (online->pid < 0) {
        online->status = ONLINE_NO_WIFI;
        online->pid = 0; /* nothing runs: a caller must not wait for it */
    }
    return online->pid > 0;
}

static void online_end(struct online *online)
{
    int status;
    if (online->pid <= 0)
        return;
    close(online->hold);
    close(online->out);
    while (waitpid(online->pid, &status, 0) < 0 && errno == EINTR)
        ;
    online->status = WIFEXITED(status) ? WEXITSTATUS(status) : ONLINE_NOT_CONNECTED;
    online->pid = 0;
    online->out = -1;
}

/* Take in what it said. True when something changed. */
__attribute__((unused)) static bool online_read(struct online *online)
{
    bool changed = false;
    for (;;) {
        char c;
        ssize_t n = read(online->out, &c, 1);
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0)
            return changed;
        if (!n) {
            online->ready = false;
            online_end(online);
            return true;
        }
        if (c != '\n') {
            if (online->size < sizeof(online->line) - 1)
                online->line[online->size++] = c;
            continue;
        }
        char kind[8] = "";
        online->line[online->size] = 0;
        online->size = 0;
        online->ready = sscanf(online->line, "ready %47s %7s", online->address, kind) == 2;
        online->open = !strcmp(kind, "open");
        changed = true;
    }
}

/* What went wrong, in words, until A or B. */
__attribute__((unused)) static void online_trouble(const char *title, int status)
{
    if (status == ONLINE_OFF)
        return; /* wifi_ask_on has said so, and B was pressed */
    if (status == ONLINE_NOT_CONNECTED) {
        char message[512];
        snprintf(message, sizeof(message), "%s\n%s", kit_word("Couldn't join Wi-Fi"),
                 kit_word("Set up Wi-Fi in Settings > Network > Wi-Fi"));
        kit_message(title, message);
        return;
    }
    kit_message(title, status == ONLINE_NO_NETWORK ? "No Wi-Fi network is saved yet. Connect in Settings > Network > Wi-Fi."
                       : status == ONLINE_NO_WIFI  ? "This system has no Wi-Fi"
                                                   : "Couldn't connect to Wi-Fi. Is the handheld near the router?");
}

/* The code to scan on the left, what to do on the right. */
__attribute__((unused)) static void online_draw(const char *title, const char *host, const char *code, bool open, const char *text)
{
    char link[96], shown[16];
    snprintf(link, sizeof(link), "http://%s/#%s", host, code);
    snprintf(shown, sizeof(shown), "%.4s-%.4s", code, code + 4);
    kit_page(title);
    kit_qr(50, 84, 300, link);
    int y = kit_text_wrap(374, 84, 296, 2, KIT_TEXT, text);
    kit_text(374, y + 12, 2, KIT_QUIET, "Or open");
    kit_text_cut(374, y + 34, 296, 2, KIT_ACTIVE, host);
    kit_text(374, y + 62, 2, KIT_QUIET, "and type");
    kit_text(374, y + 84, 3, KIT_ACTIVE, shown);
    if (open)
        kit_text_wrap(374, y + 122, 296, 2, KIT_BAD, "This Wi-Fi has no password. Others on it could watch.");
}
#endif
