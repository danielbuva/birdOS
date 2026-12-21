/* Wake a dimmed or sleeping console without touching it, and turn menu
 * dimming on or off. Runs over SSH; nothing on the device calls it.
 *
 *   bird-dim wake     light the screen, also out of standby
 *   bird-dim off      light it and keep it lit, across restarts too
 *   bird-dim on       dim after a minute again
 *   bird-dim status   "on lit", "off lit", "on dimmed" or "on standby"
 *
 * The launcher reads the choice when a minute has passed, so it needs no
 * restart. Turning it on counts from the next press. */
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include "bird-device-contract.h"
#include "bird-menu-dim.h"

#ifndef ROOT /* tests only */
#define ROOT ""
#endif
#define RECORD ROOT MENU_DIM_RECORD
#define SETTING ROOT MENU_DIM_SETTING
#define LIGHT ROOT BIRD_DEVICE_BACKLIGHT_DIRECTORY "/brightness"
#define STANDBY_STATE ROOT "/run/bird/standby.state"
#define STANDBY ROOT "/usr/bin/bird-standby"

static long load(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return -1;
    long n = read(fd, text, size - 1);
    close(fd);
    text[n > 0 ? n : 0] = 0;
    return n;
}

static bool store(const char *path, int flags, const char *text)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW | flags, 0600);
    if (fd < 0)
        return false;
    bool ok = write(fd, text, strlen(text)) == (ssize_t)strlen(text);
    if (flags && fsync(fd))
        ok = false;
    return !close(fd) && ok;
}

static bool turned_off(void)
{
    char text[8];
    return menu_dim_turned_off(text, load(SETTING, text, sizeof(text)));
}

static bool choose(bool on)
{
    int dir;
    bool ok = store(SETTING ".new", O_CREAT | O_TRUNC, on ? "D11" : "D10") &&
              !rename(SETTING ".new", SETTING) &&
              (dir = open(ROOT MENU_DIM_SETTING_DIRECTORY, O_RDONLY | O_DIRECTORY | O_CLOEXEC)) >= 0;
    if (!ok)
        return false;
    ok = !fsync(dir);
    close(dir);
    return ok;
}

/* "lid open" ends either kind of standby and can never start one. */
static bool leave_standby(void)
{
    if (access(STANDBY_STATE, F_OK))
        return errno == ENOENT;
    pid_t pid = fork();
    if (!pid) {
        execl(STANDBY, "bird-standby", "stock", "lid", "open", (char *)NULL);
        _exit(127);
    }
    int status;
    return pid > 0 && waitpid(pid, &status, 0) == pid && !status;
}

static bool light(void)
{
    char text[16];
    if (!leave_standby())
        return false;
    if (load(RECORD, text, sizeof(text)) <= 0)
        return true;
    /* Only the one who removes the record writes the level. */
    if (atoi(text) <= 0 || unlink(RECORD))
        return errno == ENOENT;
    return store(LIGHT, 0, text);
}

int main(int argc, char **argv)
{
    const char *verb = argc == 2 ? argv[1] : "";
    bool ok = true;
    if (!strcmp(verb, "wake"))
        ok = light();
    else if (!strcmp(verb, "off")) {
        ok = choose(false);
        ok = light() && ok;  /* Light the panel even if the choice failed. */
    } else if (!strcmp(verb, "on"))
        ok = choose(true);
    else if (strcmp(verb, "status")) {
        fputs("usage: bird-dim wake|on|off|status\n", stderr);
        return 2;
    }
    if (!ok)
        perror("bird-dim");
    printf("%s %s\n", turned_off() ? "off" : "on",
           !access(STANDBY_STATE, F_OK) ? "standby" :
           !access(RECORD, F_OK) ? "dimmed" : "lit");
    return !ok;
}
