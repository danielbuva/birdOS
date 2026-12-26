// SPDX-License-Identifier: GPL-3.0-or-later
/* The first program of run.py's emulated machine: the menu, the person and the camera in
 * one. It shows a picture as the menu does, starts bird-play, looks at the display after
 * every refresh, presses buttons, and says what it saw. As bird-game-menu and as
 * retroarch it is a stand-in for these two. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/uinput.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define PTR(p) ((uint64_t)(uintptr_t)(p))
static int card, pad = -1;
static uint32_t crtc_id, menu_fb;
static char *args[8];

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}

static void need(bool ok, const char *what)
{
    printf("%s %s\n", ok ? "ok" : "NOT", what);
    fflush(stdout);
}

static void text(const char *path, char *to, size_t size)
{
    int fd = open(path, O_RDONLY);
    ssize_t n = fd < 0 ? 0 : read(fd, to, size - 1);
    to[n < 0 ? 0 : n] = 0;
    if (fd >= 0)
        close(fd);
}

/* ---- The display ---- */

static uint32_t picture(int w, int h, uint32_t color)
{
    struct drm_mode_create_dumb dumb = { .width = w, .height = h, .bpp = 32 };
    struct drm_mode_map_dumb map = {0};
    ioctl(card, DRM_IOCTL_MODE_CREATE_DUMB, &dumb);
    struct drm_mode_fb_cmd2 fb = { .width = w, .height = h, .pixel_format = DRM_FORMAT_XRGB8888,
                                   .handles = { dumb.handle }, .pitches = { dumb.pitch } };
    ioctl(card, DRM_IOCTL_MODE_ADDFB2, &fb);
    map.handle = dumb.handle;
    ioctl(card, DRM_IOCTL_MODE_MAP_DUMB, &map);
    uint32_t *p = mmap(NULL, dumb.size, PROT_WRITE, MAP_SHARED, card, map.offset);
    for (size_t i = 0; i < dumb.size / 4; i++)
        p[i] = color;
    return fb.fb_id;
}

static void menu_shown(void)
{
    static struct drm_mode_modeinfo modes[64];
    uint32_t crtcs[4], connectors[4];
    struct drm_mode_card_res res = { .count_crtcs = 4, .count_connectors = 4, .crtc_id_ptr = PTR(crtcs), .connector_id_ptr = PTR(connectors) };
    ioctl(card, DRM_IOCTL_MODE_GETRESOURCES, &res);
    struct drm_mode_get_connector c = { .connector_id = connectors[0] };
    ioctl(card, DRM_IOCTL_MODE_GETCONNECTOR, &c);
    c = (struct drm_mode_get_connector){ .connector_id = connectors[0], .count_modes = 64, .modes_ptr = PTR(modes) };
    ioctl(card, DRM_IOCTL_MODE_GETCONNECTOR, &c);
    crtc_id = crtcs[0];
    menu_fb = picture(modes[0].hdisplay, modes[0].vdisplay, 0x305070);
    struct drm_mode_crtc set = { .crtc_id = crtc_id, .fb_id = menu_fb, .set_connectors_ptr = PTR(connectors),
                                 .count_connectors = 1, .mode = modes[0], .mode_valid = 1 };
    need(!ioctl(card, DRM_IOCTL_MODE_SETCRTC, &set), "the menu's picture");
    printf("display %dx%d %d\n", modes[0].hdisplay, modes[0].vdisplay, modes[0].vrefresh);
    ioctl(card, DRM_IOCTL_DROP_MASTER, 0);
}

static uint32_t shown(void)
{
    struct drm_mode_crtc crtc = { .crtc_id = crtc_id };
    ioctl(card, DRM_IOCTL_MODE_GETCRTC, &crtc);
    return crtc.fb_id;
}

static struct { uint32_t fb; uint32_t *at; } known[8];

/* The color in the middle of what is lit, or of the game's first line where only that changes.
 * That one begins below the bar of a 3:2 game on the 4:3 display. */
static uint32_t middle(void)
{
    struct drm_mode_fb_cmd fb = { .fb_id = shown() };
    unsigned i = 0;
    for (; i < 8 && known[i].fb; i++)
        if (known[i].fb == fb.fb_id)
            return *(volatile uint32_t *)known[i].at;
    if (i == 8 || !fb.fb_id || ioctl(card, DRM_IOCTL_MODE_GETFB, &fb))
        return 1;
    struct drm_mode_map_dumb map = { .handle = fb.handle };
    ioctl(card, DRM_IOCTL_MODE_MAP_DUMB, &map);
    uint8_t *p = mmap(NULL, (size_t)fb.pitch * fb.height, PROT_READ, MAP_SHARED, card, map.offset);
    if (p == MAP_FAILED)
        return 2;
    known[i].fb = fb.fb_id;
    known[i].at = (uint32_t *)(p + (*getenv("ROW") == '0' ? fb.height / 18 + 1 : fb.height / 2) * fb.pitch + fb.width / 2 * 4);
    return *known[i].at;
}

/* Which overlay plane is lit, if any. */
static uint32_t overlay(void)
{
    uint32_t planes[16];
    struct drm_set_client_cap cap = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 };
    struct drm_mode_get_plane_res all = { .plane_id_ptr = PTR(planes), .count_planes = 16 };
    ioctl(card, DRM_IOCTL_SET_CLIENT_CAP, &cap);
    ioctl(card, DRM_IOCTL_MODE_GETPLANERESOURCES, &all);
    for (unsigned i = 0; i < all.count_planes && i < 16; i++) {
        struct drm_mode_get_plane p = { .plane_id = planes[i] };
        ioctl(card, DRM_IOCTL_MODE_GETPLANE, &p);
        if (p.fb_id && p.fb_id != shown())
            return p.fb_id;
    }
    return 0;
}

/* The color after every refresh for some seconds: run.py knows what the game counts. */
static void film(int refreshes)
{
    static struct { uint32_t sequence, color; } seen[2000];
    int n = 0;
    while (n < refreshes && n < 2000) {
        union drm_wait_vblank v = { .request = { .type = _DRM_VBLANK_RELATIVE, .sequence = 1 } };
        if (ioctl(card, DRM_IOCTL_WAIT_VBLANK, &v))
            break;
        seen[n].sequence = v.reply.sequence;
        seen[n++].color = middle();
    }
    printf("film");
    for (int i = 0; i < n; i++)
        printf(" %u:%06x", seen[i].sequence, seen[i].color & 0xffffff);
    puts("");
    fflush(stdout);
}

/* ---- The buttons ---- */

static int device(bool gamepad)
{
    static const short codes[] = { 304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318, 544, 545, 546, 547 };
    static const int axes[] = { ABS_X, ABS_Y, ABS_RX, ABS_RY };
    struct uinput_setup setup = { .id = { .bustype = BUS_HOST }, .name = "H700 Gamepad" };
    int fd = open("/dev/uinput", O_RDWR);
    ioctl(fd, UI_SET_EVBIT, EV_KEY);
    ioctl(fd, UI_SET_KEYBIT, KEY_POWER);
    if (gamepad) {
        ioctl(fd, UI_SET_EVBIT, EV_ABS);
        for (unsigned i = 0; i < sizeof(codes) / sizeof(*codes); i++)
            ioctl(fd, UI_SET_KEYBIT, codes[i]);
        for (int i = 0; i < 4; i++)
            ioctl(fd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = axes[i], .absinfo = { .minimum = -1800, .maximum = 1800 } });
    }
    ioctl(fd, UI_DEV_SETUP, &setup);
    ioctl(fd, UI_DEV_CREATE);
    return fd;
}

/* It is event4, as on the handheld, behind devices with a key or two. */
static void pad_make(void)
{
    while (access("/dev/input/event3", F_OK))
        device(false);
    pad = device(true);
    need(!access("/dev/input/event4", F_OK), "a pad");
}

static void key(int code, int value)
{
    struct input_event e[2] = { { .type = EV_KEY, .code = code, .value = value }, { .type = EV_SYN } };
    if (write(pad, e, sizeof(e)) != sizeof(e))
        perror("pad");
}

static void chord(int code)
{
    key(316, 1);
    usleep(100000);
    key(code, 1);
    usleep(100000);
    key(code, 0);
    key(316, 0);
}

static void say(const char *words)
{
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(55355), .sin_addr.s_addr = htonl(INADDR_LOOPBACK) };
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    sendto(s, words, strlen(words), 0, (struct sockaddr *)&to, sizeof(to));
    close(s);
}

/* ---- The game ---- */

static pid_t start(bool late)
{
    char id[64];
    static int n;
    int word = open("/storage/bird-data/Bird/dev/small-player", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (write(word, late ? "log late\n" : "log\n", late ? 9 : 4) < 0)
        perror("word");
    close(word);
    memset(known, 0, sizeof(known));
    snprintf(id, sizeof(id), "%032x", ++n);
    setenv("INVOCATION_ID", id, 1);
    printf("start %.3f\n", now());
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        execv("/usr/bin/bird-play", args);
        _exit(127);
    }
    return pid;
}

static void stop(pid_t pid, int signal, const char *what)
{
    int status = -1;
    double from = now();
    if (signal)
        kill(pid, signal);
    while (!waitpid(pid, &status, WNOHANG) && now() < from + 5)
        usleep(2000);
    if (now() >= from + 5) {
        char path[64], where[1024];
        snprintf(path, sizeof(path), "/proc/%d/stack", pid);
        text(path, where, sizeof(where));
        printf("stuck %s\n", where);
        kill(pid, SIGKILL);
        waitpid(pid, &status, 0);
    }
    printf("end %.3f\n", now() - from);
    need(WIFEXITED(status) && !WEXITSTATUS(status), what);
    need(shown() == menu_fb, "the menu's picture is back");
}

static bool sound_open(void)
{
    char state[256];
    text("/proc/asound/card0/pcm0p/sub0/status", state, sizeof(state));
    return strstr(state, "RUNNING") != NULL;
}

static bool there(const char *ending)
{
    char path[512];
    struct stat st;
    snprintf(path, sizeof(path), "%s/%s%s", args[6], getenv("STEM"), ending);
    return !stat(path, &st) && st.st_size > 0;
}

static bool wait_for(const char *ending)
{
    for (int i = 0; i < 50 && !there(ending); i++)
        usleep(100000);
    return there(ending);
}

static void wait_game(void)
{
    for (int i = 0; i < 1000 && shown() == menu_fb; i++)
        usleep(10000);
    printf("game's picture %.3f\n", now());
}

/* ---- The other two programs ---- */

static int menu_program(void)
{
    char m[1024];
    ssize_t n;
    uint32_t *p = mmap(NULL, 720 * 480 * 4, PROT_WRITE, MAP_SHARED, 3, 0);
    printf("menu's panel %s\n", p == MAP_FAILED ? strerror(errno) : "mapped");
    for (int i = 0; p != MAP_FAILED && i < 720 * 480; i++)
        p[i] = 0xff0000;
    while ((n = recv(4, m, sizeof(m) - 1, 0)) > 0) {
        m[n] = 0;
        printf("menu: %s\n", m);
        if (!strcmp(m, "go"))
            break;
    }
    fflush(stdout);
    send(4, "show\t100\t60\t520\t360", 19, 0);
    sleep(1);
    if (!access("/run/pick-settings", F_OK))
        send(4, "pick\tsettings", 13, 0);
    else
        send(4, "pick\tsave", 9, 0);
    close(4);
    return 0;
}

static void modules(void)
{
    char list[1024], *line, *rest = list;
    text("/modules/list", list, sizeof(list));
    while ((line = strsep(&rest, "\n")) && *line) {
        char *options = strchr(line, ' ');
        if (options)
            *options++ = 0;
        int fd = open(line, O_RDONLY);
        if (syscall(SYS_finit_module, fd, options ? options : "", 4 /* packed */))
            printf("%s: %s\n", line, strerror(errno));
        close(fd);
    }
}

int main(int argc, char **argv)
{
    static char words[1024];
    char *rest = words, log[256];
    const char *name = strrchr(argv[0], '/') ? strrchr(argv[0], '/') + 1 : argv[0];
    if (!strcmp(name, "bird-game-menu"))
        return menu_program();
    if (!strcmp(name, "retroarch")) {
        printf("RetroArch:");
        for (int i = 1; i < argc; i++)
            printf(" %s", argv[i]);
        puts(getenv("BIRD_SAVE_WRITER") ? " with the writer" : " alone");
        return 0;
    }
    mount("none", "/proc", "proc", 0, NULL);
    mount("none", "/sys", "sysfs", 0, NULL);
    mount("none", "/dev", "devtmpfs", 0, NULL);
    mount("none", "/run", "tmpfs", 0, NULL);
    mount("none", "/tmp", "tmpfs", 0, NULL);
    mkdir("/run/bird", 0755);
    /* loopback up */
    struct { char name[16]; short flags; char pad[22]; } lo = { "lo", 1, "" };
    ioctl(socket(AF_INET, SOCK_DGRAM, 0), 0x8914, &lo);
    modules();
    text("/args", words, sizeof(words));
    for (int i = 0; i < 7; i++)
        args[i] = strsep(&rest, "\n");
    for (char *line; (line = strsep(&rest, "\n")) && *line;)
        putenv(line);
    card = open("/dev/dri/card0", O_RDWR | O_CLOEXEC);
    menu_shown();
    pad_make();

    /* Without bird-scope's writer the player writes to the card itself, before it ends. */
    unsetenv("BIRD_SAVE_WRITER");
    pid_t game = start(false);
    wait_game();
    sleep(2);
    film(480);
    need(sound_open(), "sound runs");
    chord(311);
    need(wait_for(".state"), "Menu and R1 save a state");
    chord(310);
    say("SHOW_MSG hello");
    sleep(1);
    say("BIRD_MENU game");
    usleep(700000);
    need(overlay() != 0, "the menu's panel lies over the game");
    need(!sound_open(), "the game is silent meanwhile");
    sleep(2);
    need(!overlay(), "the panel is gone");
    need(sound_open(), "sound is back");
    /* What the start line of a sound service that died in the game does (bird-init.h). */
    int service = open("/run/bird-player.sound", O_RDWR | O_CLOEXEC);
    need(service >= 0 && flock(service, LOCK_EX | LOCK_NB) && errno == EWOULDBLOCK, "a sound service that starts again has to wait");
    say("BIRD_SOUND_AWAY");
    usleep(300000);
    text("/proc/asound/card0/pcm0p/sub0/status", log, sizeof(log));
    need(!strncmp(log, "closed", 6), "an alarm gets the sound");
    need(!flock(service, LOCK_EX | LOCK_NB), "and so does the sound service that waited");
    sleep(7);
    need(!sound_open(), "the game waits for the service in turn");
    close(service);
    for (int i = 0; i < 30 && !sound_open(); i++)
        usleep(100000);
    need(sound_open(), "then the game is heard again");
    stop(game, SIGTERM, "the exit chord ends it");
    need(wait_for(".state.auto"), "the place is kept");

    setenv("BIRD_SAVE_WRITER", "1", 1);
    game = start(true);
    wait_game();
    sleep(2);
    film(480);
    close(open("/run/pick-settings", O_CREAT | O_WRONLY, 0644));
    say("BIRD_MENU game");
    stop(game, 0, "All settings goes to RetroArch");
    puts("done");
    fflush(stdout);
    sync();
    reboot(RB_POWER_OFF);
    return 0;
}
