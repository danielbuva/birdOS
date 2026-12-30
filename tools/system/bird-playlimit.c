/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The screen limits, enforced (docs/PLAYTIME.md). The supervisor runs this
 * only while the playtime app is installed and a limit is set.
 *
 *   gate   before something starts. Exit 10: it may not.
 *   watch  beside it: sleeps until the limit is near, says so, and ends.
 *   fold   after it: moves finished starts of the handheld into the totals.
 *
 * Nothing here closes a game or touches a save. */
#define PLAYTIME_LIBRARY
#include "playtime.c"
#include "bird-kit.h"
#include "code.h"
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/wait.h>

#define NEAR 300
#define MORE 900
#ifndef GRACE
#define GRACE 60
#endif

static const char *setting(const char *name, const char *fallback)
{
    const char *value = getenv(name);
    return value ? value : fallback;
}

/* A quarter of an hour more, from now. */
static bool allow_more(struct limits l)
{
    char text[64];
    int today = now_epoch >= PLAUSIBLE ? date_of(now_epoch, NULL) : 0;
    long used = today ? day_of(today)->screen : now_up;
    long seconds = l.daily > 0 ? used - l.daily * 60L + MORE : 0;
    if (seconds < extra().seconds)
        seconds = extra().seconds;
    int n = snprintf(text, sizeof(text), "%d %ld %lld\n", today, seconds,
                     today ? now_epoch + MORE : 0);
    return store("play-extra", text, n);
}

static int gate(void)
{
    struct limits l = limits();
    if (l.daily <= 0 && l.bedtime < 0)
        return 0;
    read_only = true;
    collect();
    if (seconds_left())
        return 0;
    /* A handheld that cannot show the question stays usable. */
    if (!kit_open(0))
        return 0;
    int result = TIME_UP;
    kit_page("TIME IS UP");
    kit_text_wrap((KIT_W - 620) / 2, 120, 620, 3, KIT_TEXT, "PLAY TIME IS UP. YOUR SAVES ARE SAFE.");
    kit_help("A 15 MORE MINUTES   B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (e.type != KIT_PRESS || e.code != KIT_A)
            continue;
        if (right_code("ENTER CODE", l.code)) {
            read_now();
            if (allow_more(l))
                result = 0;
            else
                kit_message("NOT SAVED", "COULDN'T WRITE TO THE CARD.");
        }
        break;
    }
    kit_close();
    return result;
}

/* RetroArch shows the words over its game. Everything else gets the light. */
static void notice(const char *words)
{
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(55355),
                              .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    char command[96];
    int n = snprintf(command, sizeof(command), "SHOW_MSG %s\n", words);
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd >= 0) {
        (void)!sendto(fd, command, n, 0, (const struct sockaddr *)&to, sizeof(to));
        close(fd);
    }
    const char *led = setting("BIRD_PLAY_LED", "/sys/class/leds/red:status/brightness");
    char old[8] = "";
    fd = open(led, O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return;
    ssize_t had = pread(fd, old, sizeof(old) - 1, 0);
    for (int i = 0; had > 0 && i < 6; i++) {
        (void)!pwrite(fd, i & 1 ? "0\n" : "1\n", 2, 0);
        usleep(150000);
    }
    if (had > 0)
        (void)!pwrite(fd, old, had, 0);
    close(fd);
}

static void sleep_now(void)
{
    const char *program = setting("BIRD_PLAY_SUSPEND", "/flash/bird/bird-suspend.sh");
    /* A second request while asleep would wake it. */
    if (!access(setting("BIRD_PLAY_ASLEEP", "/run/bird/standby.state"), F_OK))
        return;
    pid_t pid = fork();
    if (!pid) {
        execl(program, program, "power", (char *)NULL);
        _exit(127);
    }
    /* Standby itself stays until the handheld wakes. */
}

/* One long sleep to the next thing to say. Standby does not count as screen
 * time, so after a sleep the sum is simply made again. */
static int watch(void)
{
    bool warned = false, up = false;
    signal(SIGCHLD, SIG_IGN);
    read_only = true;
    for (;;) {
        read_now();
        collect();
        struct limits l = limits();
        long left = seconds_left();
        if (left < 0)
            return 0;
        if (left > NEAR) {
            warned = up = false;
            sleep(left - NEAR);
        } else if (left > 0) {
            if (!warned)
                notice("Five minutes left");
            warned = true;
            up = false;
            sleep(left);
        } else {
            if (!up)
                notice(l.sleep ? "Time is up. Save now. Sleeping in 1 minute" : "Time is up");
            if (!l.sleep)
                return 0;
            /* A minute to save, at the limit and after every waking. */
            sleep(GRACE);
            sleep_now();
            up = true;
        }
    }
}

int main(int argc, char **argv)
{
    const char *verb = argc == 2 ? argv[1] : "";
    read_now();
    if (!strcmp(verb, "gate"))
        return gate();
    if (!strcmp(verb, "watch"))
        return watch();
    if (!strcmp(verb, "fold")) {
        collect();
        return 0;
    }
    fputs("usage: bird-playlimit gate|watch|fold\n", stderr);
    return 2;
}
