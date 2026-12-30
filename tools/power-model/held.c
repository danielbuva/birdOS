// SPDX-License-Identifier: GPL-2.0-or-later
/* PID 1 of held.py's guest: a pad that only pretends, a game that listens to it, the real bird-fixed-controls, and
 * the real part of bird-standby that takes the pad (standby.h). As any other program it says what it was started as. */
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <net/if.h>
#include <netinet/in.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bird-device-contract.h"
#define INPUT "/dev/input"
static int grabs[64], pad_index = -1; static bool pad_only;
static bool get(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY);
    ssize_t n = fd < 0 ? -1 : read(fd, text, size - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    text[n] = 0;
    text[strcspn(text, "\n")] = 0;
    return true;
}

static int number(const char *text, int otherwise)
{
    char *end;
    long n = strtol(text, &end, 10);
    return *text && !*end ? n : otherwise;
}

static bool internal_pad(int fd)
{
    return fd >= 0;
}

#include "standby.h"

enum kind { FILLER, LID, PAD };
static int make(const char *name, enum kind kind)
{
    int fd = open("/dev/uinput", O_WRONLY);
    struct uinput_setup setup = { .id = { .bustype = BUS_USB } };
    ioctl(fd, UI_SET_EVBIT, EV_KEY);
    for (int k = 0; k < 15; k++)
        ioctl(fd, UI_SET_KEYBIT, kind == PAD ? BTN_SOUTH + k : KEY_1 + k);
    if (kind == LID) {
        ioctl(fd, UI_SET_EVBIT, EV_SW);
        ioctl(fd, UI_SET_SWBIT, SW_LID);
    }
    if (kind == PAD) {
        struct uinput_abs_setup axis = { .code = ABS_X, .absinfo = { .minimum = -1800, .maximum = 1800 } };
        for (int k = BTN_DPAD_UP; k <= BTN_DPAD_RIGHT; k++)
            ioctl(fd, UI_SET_KEYBIT, k);
        ioctl(fd, UI_SET_EVBIT, EV_ABS);
        ioctl(fd, UI_ABS_SETUP, &axis);
        axis.code = ABS_Y;
        ioctl(fd, UI_ABS_SETUP, &axis);
    }
    strcpy(setup.name, name);
    if (ioctl(fd, UI_DEV_SETUP, &setup) || ioctl(fd, UI_DEV_CREATE))
        perror("uinput");
    usleep(200000);
    return fd;
}

static void send_event(int device, int type, int code, int value)
{
    struct input_event e[2] = {{ .type = type, .code = code, .value = value }};
    if (write(device, e, sizeof(e)) != sizeof(e))
        perror("write");
    usleep(100000);
}

static void key(int pad, int code, int value)
{
    send_event(pad, EV_KEY, code, value);
}

static void lid_opens(void)
{
    for (int i = 0; i < 64; i++) {
        if (grabs[i])
            close(grabs[i] - 1);
        grabs[i] = 0;
    }
}

/* RetroArch's port, where bird-fixed-controls asks for the in-game menu. */
static int listen_here(void)
{
    struct sockaddr_in here = { .sin_family = AF_INET, .sin_port = htons(55355), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    struct ifreq lo = { .ifr_name = "lo", .ifr_flags = IFF_UP };
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_NONBLOCK, 0);
    FILE *f = fopen("/run/bird/osd-target", "w");
    if (ioctl(fd, SIOCSIFFLAGS, &lo) || bind(fd, (void *)&here, sizeof(here)) || !f)
        perror("lo");
    fputs("retroarch\n", f);
    fclose(f);
    return fd;
}

static void menu_asked(int fd, const char *when)
{
    char text[64];
    ssize_t n;
    usleep(200000);
    printf("HELD menu %s", when);
    while ((n = read(fd, text, sizeof(text) - 1)) > 0) {
        text[n] = 0;
        printf(" %s", strrchr(text, ' ') ? strrchr(text, ' ') + 1 : text);
    }
    puts("");
}

static void heard(int game)
{
    struct input_event e;
    while (read(game, &e, sizeof(e)) == sizeof(e))
        if (e.type == EV_ABS)
            printf("HELD game stick %d\n", e.value);
        else if (e.type == EV_KEY)
            printf("HELD game %s %s\n", e.code == BTN_DPAD_RIGHT ? "right" : e.code == BTN_MODE ? "menu" :
                   e.code == BTN_SELECT ? "select" : "start", e.value ? "down" : "up");
}

int main(int argc, char **argv)
{
    struct stat st;
    char path[64];
    if (getpid() != 1) {
        FILE *f = fopen("/dev/console", "w");
        if (f && !fprintf(f, "HELD runs %s %s\n", strrchr(argv[0], '/') + 1, argc > 1 ? argv[1] : "-"))
            return 1;
        return 0;
    }
    mount("d", "/dev", "devtmpfs", 0, "");
    mount("s", "/sys", "sysfs", 0, "");
    mount("p", "/proc", "proc", 0, "");
    int lid = -1;
    for (int i = 0; i < 4; i++) { /* the lid is event3, the pad event4 */
        snprintf(path, sizeof(path), INPUT "/event%d", i);
        if (stat(path, &st))
            lid = make(i == 3 ? "gpio-keys-lid" : "filler", i == 3 ? LID : FILLER);
    }
    int pad = make(BIRD_DEVICE_INPUT_NAME, PAD), retroarch = listen_here();
    if (!fork()) {
        execl("/controls", "controls", NULL);
        _exit(1);
    }
    usleep(500000);
    key(pad, BTN_MODE, 1);
    key(pad, BTN_MODE, 0);
    menu_asked(retroarch, "tapped");
    key(pad, BTN_MODE, 1);
    send_event(lid, EV_SW, SW_LID, 1);
    grab_inputs();
    key(pad, BTN_MODE, 0);
    lid_opens();
    send_event(lid, EV_SW, SW_LID, 0);
    menu_asked(retroarch, "lid");
    int game = open(BIRD_DEVICE_INPUT_NODE, O_RDONLY | O_NONBLOCK);
    key(pad, BTN_DPAD_RIGHT, 1);
    send_event(pad, EV_ABS, ABS_X, 1800); /* the D-pad as a stick */
    key(pad, BTN_MODE, 1);
    send_event(lid, EV_SW, SW_LID, 1);
    grab_inputs();
    key(pad, BTN_DPAD_RIGHT, 0);
    send_event(pad, EV_ABS, ABS_X, 0);
    key(pad, BTN_MODE, 0);
    lid_opens();
    send_event(lid, EV_SW, SW_LID, 0);
    key(pad, BTN_SELECT, 1);
    key(pad, BTN_START, 1);
    usleep(500000);
    heard(game);
    reboot(RB_POWER_OFF);
    return 0;
}
