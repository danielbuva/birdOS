/* SPDX-License-Identifier: GPL-2.0-or-later
 * Stand-ins for check-game-switch-guest.sh, one program under several names:
 *   retroarch, ppsspp  a game that counts how often it was played. TERM leaves
 *                      its count in the claim, as docs/RETURN_PATH.md says.
 *                      Asked for the menu, it (the kiosk, for ppsspp) starts
 *                      the real bird-game-menu on a picture nobody sees
 *   retroarch --bird-write-save ID   brings a count to the card, slowly
 *   bird-kiosk         opens the door for ppsspp and shows what it is told
 *   pad                the buttons, and somebody who uses them */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/uinput.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MENU_HOST
#include "../../apps/game-menu/game-menu.h"

#define RUN "/run/bird"
#define CARD "/storage/bird-data/count-"

static volatile sig_atomic_t over;
static void term(int sig) { (void)sig; over = 1; }

static long now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void say(const char *format, ...)
{
    char text[512];
    va_list more;
    int n = snprintf(text, sizeof(text), "GUEST %6ld ", now());
    va_start(more, format);
    n += vsnprintf(text + n, sizeof(text) - n - 1, format, more);
    va_end(more);
    text[n++] = '\n';
    int fd = open("/dev/console", O_WRONLY | O_NOCTTY);
    (void)!write(fd, text, n);
    close(fd);
}

static int number(const char *path)
{
    int n = -1;
    FILE *f = fopen(path, "r");
    if (f && fscanf(f, "%d", &n) != 1)
        n = -1;
    if (f)
        fclose(f);
    return n;
}

static void keep(const char *path, int n)
{
    char next[512];
    snprintf(next, sizeof(next), "%s.new", path);
    FILE *f = fopen(next, "w");
    fprintf(f, "%d\n", n);
    fclose(f);
    rename(next, path);
}

/* What the last run left, on the card or still on its way there. */
static int played(const char *name, const char **from)
{
    char path[1024];
    snprintf(path, sizeof(path), CARD "%s", name);
    int best = number(path);
    *from = best < 0 ? "none" : "card";
    DIR *dir = opendir(RUN);
    for (struct dirent *e; dir && (e = readdir(dir));) {
        snprintf(path, sizeof(path), RUN "/%s/%s", e->d_name, name);
        if (!strncmp(e->d_name, "unsaved-", 8) && number(path) > best) {
            best = number(path);
            *from = "claim";
        }
    }
    if (dir)
        closedir(dir);
    return best < 0 ? 0 : best;
}

static int listen_at(int kiosk)
{
    struct sockaddr_in udp = { .sin_family = AF_INET, .sin_port = htons(55355), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    struct sockaddr_un box = { .sun_family = AF_UNIX, .sun_path = "\0bird-kiosk-osd" };
    int fd = socket(kiosk ? AF_UNIX : AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (bind(fd, kiosk ? (void *)&box : (void *)&udp,
             kiosk ? offsetof(struct sockaddr_un, sun_path) + 15 : sizeof(udp)))
        say("FAIL no place to listen: %s", strerror(errno));
    return fd;
}

static int told_to_end(int pid)
{
    char path[40], line[128];
    unsigned long long waits = 0, all;
    snprintf(path, sizeof(path), "/proc/%d/status", pid);
    FILE *f = fopen(path, "r");
    if (!f)
        return 1;
    while (fgets(line, sizeof(line), f))
        if (sscanf(line, "SigPnd: %llx", &all) == 1 || sscanf(line, "ShdPnd: %llx", &all) == 1)
            waits |= all;
    fclose(f);
    return !!(waits & 1ull << (SIGTERM - 1));
}

/* What a program that shows a game does for its menu (apps/game-menu), with the
 * host's half of game-menu.h. As RetroArch (tools/system/bird-menu.h): a signal
 * to end breaks the wait. As bird-kiosk: the game is stopped meanwhile, and
 * only a look now and then finds that it was told to end. */
static void menu(const char *path, int stopped)
{
    struct menu_host m;
    int panel = memfd_create("panel", MFD_CLOEXEC);
    if (ftruncate(panel, 720 * 480 * 4) || (stopped && kill(stopped, SIGSTOP)) || !menu_start(&m, panel)) {
        say("FAIL no menu");
        return;
    }
    close(panel);
    char text[1100], *id;
    snprintf(text, sizeof(text), "game\t%s", path);
    menu_send(&m, text);
    menu_send(&m, "go");
    int up = 0, switcher = 0, every = stopped ? 100 : 500;
    long look = now() + every;
    while (stopped || !over) {
        struct pollfd p = { m.socket, POLLIN, 0 };
        int ready = poll(&p, 1, stopped ? (int)(look > now() ? look - now() : 0) : every);
        if (stopped && now() >= look) {
            if (told_to_end(stopped))
                break;
            look = now() + every;
        }
        if (ready <= 0)
            continue;
        if (!menu_hear(&m, text, sizeof(text), &id))
            break;
        if (stopped && !strcmp(text, "leaving"))
            look = now() + (every = 4);
        if (strcmp(text, "show"))
            continue;
        if (!up++)
            keep(RUN "/menu-up", 1);
        int part[4];
        if (menu_part(id, part) && part[2] == 720 && !switcher++)
            say("switcher up");
    }
    long ending = now();
    menu_end(&m);
    say("step menu_end took %ld", now() - ending);
    if (stopped)
        kill(stopped, SIGCONT);
    unlink(RUN "/menu-up");
}

static void show_until_term(int fd, const char *path)
{
    char text[128];
    while (!over) {
        ssize_t n = recv(fd, text, sizeof(text) - 1, 0);
        if (n > 0) {
            text[n - (text[n - 1] == '\n')] = 0;
            if (!strcmp(text, "BIRD_MENU game") || !strcmp(text, "MENU"))
                menu(path, strcmp(text, "MENU") ? 0 : number(RUN "/psp-pid"));
            else
                say("shows %s", text);
        }
    }
    close(fd);
}

static int game(const char *path)
{
    char name[256], claim[128], file[512];
    const char *id = getenv("INVOCATION_ID"), *from, *base = strrchr(path, '/') + 1;
    snprintf(name, sizeof(name), "%.*s", (int)strcspn(base, "."), base);
    snprintf(claim, sizeof(claim), RUN "/unsaved-%s", id ? id : "none");
    mkdir(claim, 0700);
    int count = played(name, &from), fd = strstr(path, "/PSP/") ? -1 : listen_at(0);
    say("game %s played=%d from=%s", name, count, from);
    if (fd < 0)
        keep(RUN "/psp-pid", getpid());
    if (fd >= 0)
        show_until_term(fd, path);
    while (!over)
        pause();
    snprintf(file, sizeof(file), "%s/%s", claim, name);
    keep(file, count + 1);
    snprintf(file, sizeof(file), "%s/job", claim);
    keep(file, 1);
    say("end %s", name);
    return 0;
}

static int write_save(const char *id)
{
    char claim[128], path[640], card[512];
    snprintf(claim, sizeof(claim), RUN "/unsaved-%s", id);
    usleep(1500000);
    DIR *dir = opendir(claim);
    for (struct dirent *e; dir && (e = readdir(dir));) {
        if (*e->d_name == '.' || !strcmp(e->d_name, "job"))
            continue;
        snprintf(path, sizeof(path), "%s/%s", claim, e->d_name);
        snprintf(card, sizeof(card), CARD "%s", e->d_name);
        int n = number(path);
        if (n < number(card))
            say("FAIL an older count after a newer one");
        keep(card, n);
        say("saved %s %d", e->d_name, n);
        unlink(path);
    }
    snprintf(path, sizeof(path), "%s/job", claim);
    unlink(path);
    return rmdir(claim) ? 1 : 0;
}

static int kiosk(void)
{
    int fd = listen_at(1);
    keep(RUN "/kiosk-ready", 1);
    show_until_term(fd, "/storage/roms/PSP/Three.iso"); /* its only game */
    unlink(RUN "/kiosk-ready");
    return 0;
}

/* The pad has to become event4, so others take the numbers before it. */
static int button_device(const char *name)
{
    static const int keys[] = { BTN_SOUTH, BTN_EAST, BTN_SELECT, BTN_START, BTN_MODE,
                                BTN_DPAD_LEFT, BTN_DPAD_RIGHT };
    struct uinput_setup setup = { .id = { .bustype = BUS_VIRTUAL, .vendor = 1, .product = 1 } };
    int fd = open("/dev/uinput", O_WRONLY | O_CLOEXEC);
    snprintf(setup.name, sizeof(setup.name), "%s", name);
    ioctl(fd, UI_SET_EVBIT, EV_KEY);
    for (size_t i = 0; i < sizeof(keys) / sizeof(*keys); i++)
        ioctl(fd, UI_SET_KEYBIT, keys[i]);
    if (ioctl(fd, UI_DEV_SETUP, &setup) || ioctl(fd, UI_DEV_CREATE))
        say("FAIL no buttons: %s", strerror(errno));
    return fd;
}

static int pad = -1;
static void button(int code, int value)
{
    struct input_event e[2] = { { .type = EV_KEY, .code = code, .value = value }, { .type = EV_SYN } };
    (void)!write(pad, e, sizeof(e));
    say("button %s %s", code == BTN_MODE ? "menu" : code == BTN_SELECT ? "select" :
        code == BTN_START ? "start" : code == BTN_EAST ? "a" : code == BTN_SOUTH ? "b" : "right",
        value ? "down" : "up");
    usleep(60000);
}
static void tap(int code) { button(code, 1); button(code, 0); }

/* Two taps on Menu and time for the switcher to be there. Fast: the second is
 * before the menu has the buttons, so bird-fixed-controls tells it. Else it is
 * pressed once the menu is on the screen, and the menu hears it itself. */
static void twice(int fast)
{
    tap(BTN_MODE);
    if (!fast)
        for (int i = 0; i < 300 && access(RUN "/menu-up", F_OK); i++)
            usleep(5000);
    tap(BTN_MODE);
    sleep(2);
}

/* The driver may go on once this game is the running one. */
static void in_game(const char *name)
{
    char text[512];
    for (int i = 0; i < 1500; i++, usleep(20000)) {
        FILE *f = fopen(RUN "/playing-now", "r");
        text[0] = 0;
        if (f) {
            (void)!fgets(text, sizeof(text), f);
            fclose(f);
        }
        if (strcmp(text, name))
            continue;
        f = fopen(RUN "/content-session.pid", "r");
        size_t n = f ? fread(text, 1, sizeof(text) - 1, f) : 0;
        if (f)
            fclose(f);
        text[n] = 0;
        if (strstr(text, "state=active")) {
            usleep(700000);
            return;
        }
    }
    say("FAIL never got to %s", name);
}

static int somebody(void)
{
    char node[32];
    for (int n = 0; n < 4; n++) {
        snprintf(node, sizeof(node), "/dev/input/event%d", n);
        if (access(node, F_OK))
            button_device("other");
    }
    pad = button_device("H700 Gamepad");
    keep(RUN "/pad-ready", 1);

    in_game("One");
    say("step off, so nothing may happen");
    button(BTN_MODE, 1); tap(BTN_SELECT); button(BTN_MODE, 0);
    sleep(1);
    keep(RUN "/game-switch", 1);
    say("step to the game before");
    button(BTN_MODE, 1); tap(BTN_SELECT); usleep(400000); button(BTN_MODE, 0);
    in_game("Two");
    say("step back at once, its save still on the way");
    button(BTN_MODE, 1); tap(BTN_SELECT); button(BTN_MODE, 0);
    in_game("One");
    say("step two taps, into the kiosk");
    button(BTN_MODE, 1); tap(BTN_SELECT); tap(BTN_SELECT); usleep(300000); button(BTN_MODE, 0);
    in_game("Three");
    say("step thinks again");
    button(BTN_MODE, 1); tap(BTN_SELECT); usleep(300000); tap(BTN_SOUTH); button(BTN_MODE, 0);
    sleep(1);
    say("step out to the menu");
    button(BTN_SELECT, 1); button(BTN_START, 1); button(BTN_START, 0); button(BTN_SELECT, 0);
    in_game("Two");
    say("step two taps, then B stays");
    twice(1);
    tap(BTN_SOUTH);
    sleep(1);
    say("step two taps and A");
    twice(1);
    tap(BTN_EAST);
    in_game("Three");
    say("step two taps the menu hears, right and A");
    twice(0);
    tap(BTN_DPAD_RIGHT);
    tap(BTN_EAST);
    in_game("One");
    say("step a switch while the power goes off");
    if (!fork()) {
        execl("/usr/bin/systemctl", "systemctl", "--no-block", "start", "poweroff.target", (char *)0);
        _exit(127);
    }
    button(BTN_MODE, 1); tap(BTN_SELECT); button(BTN_MODE, 0);
    for (;;)
        pause();
}

int main(int argc, char **argv)
{
    const char *me = strrchr(argv[0], '/') ? strrchr(argv[0], '/') + 1 : argv[0];
    struct sigaction action = { .sa_handler = term };
    if (!strcmp(me, "pad"))
        return somebody();
    if (argc > 2 && !strcmp(argv[1], "--bird-write-save"))
        return write_save(argv[2]);
    sigaction(SIGTERM, &action, NULL);
    if (!strcmp(me, "bird-kiosk"))
        return kiosk();
    const char *path = argc > 4 ? argv[4] : argv[argc - 1];
    char name[256];
    const char *base = strrchr(path, '/') + 1;
    snprintf(name, sizeof(name), "%.*s", (int)strcspn(base, "."), base);
    FILE *f = fopen(RUN "/playing-now", "w");
    fputs(name, f);
    fclose(f);
    return game(path);
}
