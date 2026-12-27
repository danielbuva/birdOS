/* Lab only: what a game and the hotkeys see of scripted pads, keyboards and mice.
 *
 * Built plain it is a preload that stands for udev and evdev. Built with -DCORE it is
 * the libretro core that writes down what it reads. check-input.py runs two RetroArch builds with the
 * same script and compares what each wrote. A device is a named pipe in BIRD_INPUT_DIR.
 * The script moves on once per frame that RetroArch polls, also in its menu or paused.
 * BIRD_INPUT_SCRIPT plays set presses instead: "frame unit button down;" and so on, where button -1 plugs the unit in.
 * With BIRD_INPUT_PORT it also asks RetroArch's command port something now and then and
 * writes down how many frames the answer took. */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <time.h>
#include <unistd.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <libudev.h>
#include <libretro.h>

extern FILE *bird_out;
extern unsigned bird_tick, bird_runs;
void bird_open(void);

#ifndef CORE
enum kind { PAD, KEYS, MOUSE };
static struct unit {
    const char *name;
    enum kind kind;
    bool there;
    int feed;
    ino_t inode;
    char path[256];
} units[] = {
    {"H700 Gamepad", PAD, true, -1, 0, ""}, {"gpio-keys-volume", KEYS, true, -1, 0, ""},
    {"Second pad", PAD, false, -1, 0, ""}, {"Third pad", PAD, false, -1, 0, ""},
    {"Fourth pad", PAD, false, -1, 0, ""}, {"USB keyboard", KEYS, false, -1, 0, ""},
    {"USB mouse", MOUSE, false, -1, 0, ""},
};
enum { UNITS = sizeof(units) / sizeof(*units) };
static const int buttons[] = {304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318, 544, 545, 546, 547};
enum { BUTTONS = sizeof(buttons) / sizeof(*buttons) };
static const int typed[] = {KEY_X, KEY_Z, KEY_UP, KEY_ENTER, KEY_L, KEY_SPACE, KEY_F1, KEY_SCROLLLOCK, KEY_RIGHTSHIFT, KEY_M};

FILE *bird_out;
unsigned bird_tick, bird_runs;
static unsigned last, seed, modifier;

static unsigned roll(unsigned n)
{
    seed = seed * 1103515245u + 12345u;
    return (seed >> 16) % n;
}

static bool is(const struct unit *u, const char *property)
{
    return !strcmp(property, u->kind == PAD ? "ID_INPUT_JOYSTICK" : u->kind == KEYS ? "ID_INPUT_KEY" : "ID_INPUT_MOUSE");
}

/* What /run/udev/data says about a unit. bird-udev.h reads that instead of asking libudev. */
static void record(const struct unit *u)
{
    static const char *const kinds[] = {"ID_INPUT_JOYSTICK", "ID_INPUT_KEY", "ID_INPUT_MOUSE"};
    char path[300];
    snprintf(path, sizeof(path), "%s/c13:%u", getenv("BIRD_INPUT_DIR"), 64 + (unsigned)(u - units));
    if (!u->there) { unlink(path); return; }
    FILE *f = fopen(path, "w");
    if (!f) abort();
    fprintf(f, "S:input/by-path/check\nE:ID_INPUT=1\nE:%s=1\nV:1\n", kinds[u->kind]);
    fclose(f);
}

void bird_open(void)
{
    if (bird_out) return;
    bird_out = fopen(getenv("BIRD_INPUT_LOG"), "w");
    seed = (unsigned)atoi(getenv("BIRD_INPUT_SEED"));
    last = (unsigned)atoi(getenv("BIRD_INPUT_TICKS"));
    modifier = (unsigned)atoi(getenv("BIRD_INPUT_MODIFIER"));
    for (unsigned i = 0; i < UNITS; i++) {
        struct stat st;
        snprintf(units[i].path, sizeof(units[i].path), "%s/event%u", getenv("BIRD_INPUT_DIR"), i);
        unlink(units[i].path);
        if (mkfifo(units[i].path, 0600) || lstat(units[i].path, &st)) abort();
        units[i].inode = st.st_ino;
        units[i].feed = open(units[i].path, O_RDWR | O_NONBLOCK);
        record(&units[i]);
    }
    setvbuf(bird_out, NULL, _IOLBF, 0);
}

/* udev. Two monitors, the joypad driver's and the input driver's. */
struct udev_monitor { bool made; int fd[2]; bool given; struct { struct unit *unit; bool add; } wait[8]; unsigned waiting; };
static struct udev_monitor monitors[2];
struct udev_device { struct unit *unit; const char *action; };
struct udev_list_entry { unsigned at; };
struct udev_enumerate { char property[64]; struct udev_list_entry items[UNITS]; unsigned count; };

static void tell(struct unit *u, int type, int code, int value)
{
    struct input_event e = {.type = type, .code = code, .value = value};
    if (u->there && write(u->feed, &e, sizeof(e)) != sizeof(e)) abort();
}

static void plug(struct unit *u, bool add)
{
    if (u->there == add) return;
    if (!add) {     /* what was held is let go with the unit */
        char left[4096];
        while (read(u->feed, left, sizeof(left)) > 0) {}
    }
    u->there = add;
    record(u);
    fprintf(bird_out, "%u %s %s\n", bird_tick, add ? "add" : "remove", u->name);
    for (int i = 0; i < 2; i++) {
        if (!monitors[i].made || monitors[i].waiting == 8) continue;
        monitors[i].wait[monitors[i].waiting].unit = u;
        monitors[i].wait[monitors[i].waiting++].add = add;
        if (write(monitors[i].fd[1], "x", 1) != 1) abort();
    }
}

/* One question at a time: the next goes out 20 frames after the last answer. */
static void ask(bool modified)
{
    static int line = -1;
    static unsigned asked, next = 40;
    static bool during;
    const char *port = getenv("BIRD_INPUT_PORT");
    struct sockaddr_in to = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    char answer[64];
    if (!port) return;
    if (line < 0) line = socket(AF_INET, SOCK_DGRAM | SOCK_NONBLOCK, 0);
    to.sin_port = htons((uint16_t)atoi(port));
    if (asked && recv(line, answer, sizeof(answer), 0) > 0) {
        fprintf(bird_out, "%u answer after %u%s\n", bird_tick, bird_tick - asked, during ? ", modifier held" : "");
        asked = 0;
        next = bird_tick + 20;
    } else if (!asked && bird_tick >= next && sendto(line, "VERSION", 7, 0, (void *)&to, sizeof(to)) == 7) {
        asked = bird_tick;
        during = modified;
    }
}

static bool held[UNITS][BUTTONS], down[UNITS][16];

/* A hotkey button counts only after its modifier (check-input.py --order), so here everything is let
 * go two frames before that goes down and nothing pressed for two after it. Pads are read a frame after keys. */
static struct { unsigned at; struct unit *unit; int code; } soon;

static void let_go(struct unit *u, int code)
{
    soon.at = bird_tick + 2;
    soon.unit = u;
    soon.code = code;
    for (unsigned n = 0; n < UNITS; n++) {
        for (unsigned b = 0; b < BUTTONS; b++) if (held[n][b]) tell(&units[n], EV_KEY, buttons[b], held[n][b] = false);
        for (unsigned k = 0; k < sizeof(typed) / sizeof(*typed); k++)
            if (down[n][k] && units[n].kind == KEYS) tell(&units[n], EV_KEY, n == 1 ? (int[]){KEY_VOLUMEUP, KEY_VOLUMEDOWN}[k] : typed[k], down[n][k] = false);
    }
}

static void play(const char *script)
{
    unsigned at, unit;
    int button, value, used;
    for (; sscanf(script, "%u %u %d %d;%n", &at, &unit, &button, &value, &used) == 4; script += used) {
        struct unit *u = &units[unit];
        if (at != bird_tick) continue;
        if (button < 0) plug(u, value);
        else tell(u, EV_KEY, u->kind == PAD ? buttons[button] : typed[button], value);
    }
}

static void step(void)
{
    if (++bird_tick >= last) { fprintf(bird_out, "\nend after %u frames of the core\n", bird_runs); fflush(bird_out); _exit(0); }
    if (getenv("BIRD_INPUT_SCRIPT")) { play(getenv("BIRD_INPUT_SCRIPT")); return; }
    if (bird_tick < 30) return;
    ask(held[0][modifier]);
    if (soon.at) {
        if (bird_tick == soon.at) tell(soon.unit, EV_KEY, soon.code, 1);
        if (bird_tick < soon.at + 2) return;
        soon.at = 0;
    }
    if (!roll(150)) { struct unit *u = &units[2 + roll(UNITS - 2)]; plug(u, !u->there); if (!u->there) memset(held[u - units], 0, sizeof(held[0])), memset(down[u - units], 0, sizeof(down[0])); }
    for (unsigned n = 0; n < UNITS; n++) {
        struct unit *u = &units[n];
        if (!u->there || roll(3)) continue;
        if (u->kind == PAD) {
            unsigned b = roll(BUTTONS);
            /* Leaving the game ends the run, so the modifier and Start never meet. */
            if ((b == 9 && held[n][modifier]) || (b == modifier && (held[n][9] || (!held[n][b] && roll(4))))) continue;
            if (b == modifier && !held[n][b]) { let_go(u, buttons[b]); held[n][b] = true; return; }
            held[n][b] = !held[n][b];
            tell(u, EV_KEY, buttons[b], held[n][b]);
            if (!roll(6)) tell(u, EV_ABS, (int[]){ABS_X, ABS_Y, ABS_RX, ABS_RY}[roll(4)], (int)roll(65535) - 32767);
        } else if (u->kind == KEYS) {
            unsigned k = roll(n == 1 ? 2 : sizeof(typed) / sizeof(*typed));
            if (n == 1 && roll(8)) continue;
            /* Game Focus takes a keyboard's modifier away and gives it back. */
            if (n != 1 && (typed[k] == KEY_RIGHTSHIFT || typed[k] == KEY_SCROLLLOCK) && !down[n][k]) { let_go(u, typed[k]); down[n][k] = true; return; }
            down[n][k] = !down[n][k];
            tell(u, EV_KEY, n == 1 ? (int[]){KEY_VOLUMEUP, KEY_VOLUMEDOWN}[k] : typed[k], down[n][k]);
        } else {
            tell(u, EV_REL, roll(2) ? REL_X : REL_Y, (int)roll(21) - 10);
            if (!roll(4)) { down[n][0] = !down[n][0]; tell(u, EV_KEY, BTN_LEFT, down[n][0]); }
        }
    }
}

struct udev *udev_new(void) { bird_open(); return (struct udev *)units; }
struct udev *udev_unref(struct udev *u) { (void)u; return NULL; }

struct udev_monitor *udev_monitor_new_from_netlink(struct udev *u, const char *name)
{
    /* The joypad driver's functions are the ones that ask for the pads. */
    struct udev_monitor *m = &monitors[monitors[0].made];
    (void)u; (void)name;
    if (m->made || pipe2(m->fd, O_NONBLOCK)) return NULL;
    m->made = true;
    return m;
}

int udev_monitor_filter_add_match_subsystem_devtype(struct udev_monitor *m, const char *s, const char *t) { (void)m; (void)s; (void)t; return 0; }
int udev_monitor_enable_receiving(struct udev_monitor *m) { (void)m; return 0; }
struct udev_monitor *udev_monitor_unref(struct udev_monitor *m) { if (m) { close(m->fd[0]); close(m->fd[1]); memset(m, 0, sizeof(*m)); } return NULL; }

int udev_monitor_get_fd(struct udev_monitor *m)
{
    /* Asked once per poll, and once more after each device that came or went. */
    if (m == monitors && !m->waiting && !m->given) step();
    m->given = false;
    return m->fd[0];
}

struct udev_device *udev_monitor_receive_device(struct udev_monitor *m)
{
    char x;
    struct udev_device *d;
    if (!m->waiting || read(m->fd[0], &x, 1) != 1) return NULL;
    d = calloc(1, sizeof(*d));
    d->unit = m->wait[0].unit;
    d->action = m->wait[0].add ? "add" : "remove";
    memmove(m->wait, m->wait + 1, --m->waiting * sizeof(*m->wait));
    m->given = true;
    return d;
}

struct udev_enumerate *udev_enumerate_new(struct udev *u) { (void)u; return calloc(1, sizeof(struct udev_enumerate)); }
struct udev_enumerate *udev_enumerate_unref(struct udev_enumerate *e) { free(e); return NULL; }
int udev_enumerate_add_match_subsystem(struct udev_enumerate *e, const char *s) { (void)e; (void)s; return 0; }
int udev_enumerate_add_match_property(struct udev_enumerate *e, const char *name, const char *v) { (void)v; snprintf(e->property, sizeof(e->property), "%s", name); return 0; }

int udev_enumerate_scan_devices(struct udev_enumerate *e)
{
    for (unsigned i = 0; i < UNITS; i++)
        if (units[i].there && is(&units[i], e->property)) e->items[e->count++].at = i;
    if (e->count < UNITS) e->items[e->count].at = UNITS;
    return 0;
}

struct udev_list_entry *udev_enumerate_get_list_entry(struct udev_enumerate *e) { return e->count ? e->items : NULL; }
struct udev_list_entry *udev_list_entry_get_next(struct udev_list_entry *i) { return i[1].at < UNITS ? i + 1 : NULL; }
const char *udev_list_entry_get_name(struct udev_list_entry *i) { return units[i->at].path; }

struct udev_device *udev_device_new_from_syspath(struct udev *u, const char *path)
{
    (void)u;
    for (unsigned i = 0; i < UNITS; i++)
        if (!strcmp(units[i].path, path)) {
            struct udev_device *d = calloc(1, sizeof(*d));
            d->unit = &units[i];
            return d;
        }
    return NULL;
}

struct udev_device *udev_device_new_from_devnum(struct udev *u, char t, dev_t n)
{
    unsigned i = minor(n) - 64;
    return t == 'c' && major(n) == 13 && i < UNITS && units[i].there ? udev_device_new_from_syspath(u, units[i].path) : NULL;
}
struct udev_device *udev_device_unref(struct udev_device *d) { free(d); return NULL; }
const char *udev_device_get_devnode(struct udev_device *d) { return d->unit->path; }
const char *udev_device_get_syspath(struct udev_device *d) { return d->unit->path; }
const char *udev_device_get_action(struct udev_device *d) { return d->action; }
const char *udev_device_get_property_value(struct udev_device *d, const char *name) { return is(d->unit, name) ? "1" : NULL; }
struct udev_device *udev_device_get_parent_with_subsystem_devtype(struct udev_device *d, const char *s, const char *t) { (void)d; (void)s; (void)t; return NULL; }

/* evdev */
static struct unit *unit_of(const struct stat *st)
{
    for (unsigned i = 0; S_ISFIFO(st->st_mode) && i < UNITS; i++)
        if (units[i].inode && units[i].inode == st->st_ino) return &units[i];
    return NULL;
}

/* The units and their records stand at the system's paths. */
static const char *moved(const char *path, char *to, size_t size)
{
    const char *name = !strncmp(path, "/dev/input/event", 16) ? path + 11 : !strncmp(path, "/run/udev/data/", 15) ? path + 15 : NULL;
    if (!name) return path;
    snprintf(to, size, "%s/%s", getenv("BIRD_INPUT_DIR"), name);
    return to;
}

DIR *opendir(const char *path)
{
    static DIR *(*next)(const char *);
    if (!next) next = dlsym(RTLD_NEXT, "opendir");
    return next(strcmp(path, "/dev/input") ? path : getenv("BIRD_INPUT_DIR"));
}

int open64(const char *path, int flags, ...)
{
    static int (*next)(const char *, int, ...);
    char to[300];
    va_list args;
    va_start(args, flags);
    mode_t mode = flags & (O_CREAT | __O_TMPFILE) ? va_arg(args, mode_t) : 0;
    va_end(args);
    if (!next) next = dlsym(RTLD_NEXT, "open64");
    return next(moved(path, to, sizeof(to)), flags, mode);
}

int fstat64(int fd, struct stat64 *st)
{
    static int (*next)(int, struct stat64 *);
    if (!next) next = dlsym(RTLD_NEXT, "fstat64");
    int result = next(fd, st);
    struct unit *u = result ? NULL : unit_of((struct stat *)st);
    if (u) st->st_rdev = makedev(13, 64 + (u - units));
    return result;
}

int stat64(const char *path, struct stat64 *st)
{
    static int (*next)(const char *, struct stat64 *);
    char to[300];
    if (!next) next = dlsym(RTLD_NEXT, "stat64");
    int result = next(moved(path, to, sizeof(to)), st);
    struct unit *u = result ? NULL : unit_of((struct stat *)st);
    if (u) st->st_rdev = makedev(13, 64 + (u - units));
    return result;
}

static void set(unsigned char *bits, unsigned size, int bit) { if ((unsigned)bit / 8 < size) bits[bit / 8] |= 1 << bit % 8; }

int ioctl(int fd, unsigned long request, ...)
{
    static int (*next)(int, unsigned long, ...);
    struct stat64 st;
    va_list args;
    va_start(args, request);
    void *data = va_arg(args, void *);
    va_end(args);
    struct unit *u = _IOC_TYPE(request) != 'E' || fstat64(fd, &st) ? NULL : unit_of((struct stat *)&st);
    if (!u) {
        if (!next) next = dlsym(RTLD_NEXT, "ioctl");
        return next(fd, request, data);
    }
    unsigned number = _IOC_NR(request), size = _IOC_SIZE(request);
    if (number == _IOC_NR(EVIOCGNAME(0))) return snprintf(data, size, "%s", u->name);
    if (number == _IOC_NR(EVIOCGID)) {
        *(struct input_id *)data = (struct input_id){0x19, 0x484b, u == units ? 0x14df : 0x2000 + (u - units), 0x100};
        return 0;
    }
    if (number >= 0x20 && number < 0x40) {
        memset(data, 0, size);
        if (number == 0x20) {
            set(data, size, EV_KEY);
            if (u->kind != KEYS) set(data, size, u->kind == PAD ? EV_ABS : EV_REL);
        } else if (number == 0x20 + EV_KEY && u->kind == PAD) for (unsigned i = 0; i < BUTTONS; i++) set(data, size, buttons[i]);
        else if (number == 0x20 + EV_KEY && u->kind == MOUSE) set(data, size, BTN_LEFT);
        else if (number == 0x20 + EV_KEY) for (unsigned i = 0; i < 128; i++) set(data, size, i);
        else if (number == 0x20 + EV_ABS && u->kind == PAD) { set(data, size, ABS_X); set(data, size, ABS_Y); set(data, size, ABS_RX); set(data, size, ABS_RY); }
        else if (number == 0x20 + EV_REL && u->kind == MOUSE) { set(data, size, REL_X); set(data, size, REL_Y); }
        return size;
    }
    if (number >= 0x40 && number < 0x80) {
        *(struct input_absinfo *)data = (struct input_absinfo){.minimum = -32767, .maximum = 32767};
        return 0;
    }
    errno = EINVAL;
    return -1;
}

/* Time moves by frames and by what RetroArch sleeps, so every run is the same. */
static int64_t slept;

int clock_gettime(clockid_t id, struct timespec *t)
{
    int64_t now = 1000000000000 + bird_tick * INT64_C(16666667) + slept;
    (void)id;
    *t = (struct timespec){.tv_sec = now / 1000000000, .tv_nsec = now % 1000000000};
    return 0;
}

int nanosleep(const struct timespec *t, struct timespec *left)
{
    (void)left;
    __atomic_add_fetch(&slept, t->tv_sec * INT64_C(1000000000) + t->tv_nsec, __ATOMIC_RELAXED);
    return 0;
}

#else
/* The core: it draws nothing and writes down every kind of answer for five players. */
static retro_environment_t environment;
static retro_input_poll_t poll_input;
static retro_input_state_t state;
static retro_video_refresh_t video;
static retro_audio_sample_batch_t sound;
static uint16_t picture[64 * 48];

void retro_set_environment(retro_environment_t f) { bool yes = true; environment = f; f(RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME, &yes); }
void retro_set_video_refresh(retro_video_refresh_t f) { video = f; }
void retro_set_audio_sample(retro_audio_sample_t f) { (void)f; }
void retro_set_audio_sample_batch(retro_audio_sample_batch_t f) { sound = f; }
void retro_set_input_poll(retro_input_poll_t f) { poll_input = f; }
void retro_set_input_state(retro_input_state_t f) { state = f; }
void retro_init(void) { bird_open(); }
void retro_deinit(void) {}
unsigned retro_api_version(void) { return RETRO_API_VERSION; }
void retro_get_system_info(struct retro_system_info *i) { *i = (struct retro_system_info){"Input check", "1", "bin", false, false}; }
void retro_get_system_av_info(struct retro_system_av_info *i) { *i = (struct retro_system_av_info){{64, 48, 64, 48, 0}, {60, 48000}}; }
void retro_set_controller_port_device(unsigned port, unsigned device) { fprintf(bird_out, "%u port %u is a %u\n", bird_tick, port, device); }
void retro_reset(void) { fprintf(bird_out, "%u reset\n", bird_tick); }
size_t retro_serialize_size(void) { return 16; }
bool retro_serialize(void *p, size_t n) { memset(p, 0, n); fprintf(bird_out, "%u saved\n", bird_tick); return true; }
bool retro_unserialize(const void *p, size_t n) { (void)p; (void)n; fprintf(bird_out, "%u loaded\n", bird_tick); return true; }
void retro_cheat_reset(void) {}
void retro_cheat_set(unsigned i, bool on, const char *code) { (void)i; (void)on; (void)code; }
bool retro_load_game(const struct retro_game_info *g) { (void)g; enum retro_pixel_format f = RETRO_PIXEL_FORMAT_RGB565; return environment(RETRO_ENVIRONMENT_SET_PIXEL_FORMAT, &f); }
bool retro_load_game_special(unsigned t, const struct retro_game_info *g, size_t n) { (void)t; (void)g; (void)n; return false; }
void retro_unload_game(void) {}
unsigned retro_get_region(void) { return RETRO_REGION_NTSC; }
void *retro_get_memory_data(unsigned id) { (void)id; return NULL; }
size_t retro_get_memory_size(unsigned id) { (void)id; return 0; }

void retro_run(void)
{
    static int16_t quiet[800 * 2];
    bool fast = false;
    poll_input();
    bird_runs++;
    environment(RETRO_ENVIRONMENT_GET_FASTFORWARDING, &fast);
    fprintf(bird_out, "%u run %d", bird_tick, fast);
    for (unsigned p = 0; p < 5; p++) {
        unsigned one = 0;
        for (unsigned b = 0; b < 16; b++) one |= (unsigned)!!state(p, RETRO_DEVICE_JOYPAD, 0, b) << b;
        fprintf(bird_out, " |%x %x %d %d %d %d", one, (uint16_t)state(p, RETRO_DEVICE_JOYPAD, 0, RETRO_DEVICE_ID_JOYPAD_MASK),
                state(p, RETRO_DEVICE_ANALOG, 0, 0), state(p, RETRO_DEVICE_ANALOG, 0, 1), state(p, RETRO_DEVICE_ANALOG, 1, 0),
                state(p, RETRO_DEVICE_ANALOG, 2, RETRO_DEVICE_ID_JOYPAD_R2));
        fprintf(bird_out, " %d %d %d %d %d", state(p, RETRO_DEVICE_MOUSE, 0, 0), state(p, RETRO_DEVICE_MOUSE, 0, 2),
                state(p, RETRO_DEVICE_POINTER, 0, 2), state(p, RETRO_DEVICE_LIGHTGUN, 0, RETRO_DEVICE_ID_LIGHTGUN_TRIGGER),
                state(p, RETRO_DEVICE_LIGHTGUN, 0, RETRO_DEVICE_ID_LIGHTGUN_AUX_A));
    }
    for (unsigned k = 0; k < 4; k++) fprintf(bird_out, " %d", state(0, RETRO_DEVICE_KEYBOARD, 0, (unsigned[]){RETROK_x, RETROK_l, RETROK_SPACE, RETROK_UP}[k]));
    fputc('\n', bird_out);
    video(picture, 64, 48, 128);
    sound(quiet, 800);
}
#endif
