// SPDX-License-Identifier: GPL-2.0-or-later
/* The video of picture in picture (docs/PIP.md). MPV decodes it and draws it,
 * with its subtitles, at the window's size into memory that the game's program
 * copies onto the plane above the game (bird-pip.h). This program also reads the
 * buttons while the window has them.
 *
 * usage: bird-pip [video]     no video: the one watched last
 *
 * It ends when the game ends, when the window is closed, or when asked to
 * (SIGTERM). The video's place is saved by the same part that saves it for the
 * full-screen player. */
#define _GNU_SOURCE
#include <errno.h>
#include <linux/input.h>
#include <mpv/client.h>
#include <mpv/render.h>
#include <poll.h>
#include <stdarg.h>
#include <sys/eventfd.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/signalfd.h>
#include <time.h>

#include "bird-kit.h"
#include "bird-pip.h"
#if KIT_NARROW
#include "bird-pip-hints.h"
#endif
#include "bird-write.h"
#ifdef BIRD_DEVICE_NO_STICKS
#include "../../launcher/bird-dpad-mode.h"
static bool free_move, menu_tap;
static unsigned directions, tapped;
#endif

#ifndef BIRD_PIP_PLACE
#define BIRD_PIP_PLACE "/storage/bird-data/Bird/state/pip-window"
#endif
#ifndef BIRD_PIP_INPUT
#define BIRD_PIP_INPUT "/dev/input"
#endif
#ifndef BIRD_PIP_ASLEEP
#define BIRD_PIP_ASLEEP "/run/bird/standby.state"
#endif

enum { PANEL_W = KIT_NARROW ? KIT_W : 720, PANEL_H = KIT_NARROW ? KIT_H : 480,
       SIZES = 3, TICK_MS = 16, DEVICES = 4 };
static const int widths[SIZES] = { 220, 300, 400 };

static struct bird_pip_shared *shared;
static mpv_handle *mpv;
static mpv_render_context *render;
static uint32_t rgb[BIRD_PIP_MAX_W * BIRD_PIP_MAX_H];
static int picture_w = 16, picture_h = 9;
static int size = 1, place_x = -1, place_y = -1;
static bool moved, damaged_place, leave_place;
static bool paused, lid_shut, stopped_for_cover;

/* ---- The window ---- */

static void changed(void)
{
    __atomic_add_fetch(&shared->seq, 1, __ATOMIC_RELEASE);
}

static int bound(int value, int least, int most)
{
    return value < least ? least : value > most ? most : value;
}

/* The nearest the window's picture may come to the panel's edge. */
#define EDGE (BIRD_PIP_MARGIN + BIRD_PIP_BORDER)

static void window_size(int *w, int *h)
{
    int wide = widths[size], tall = wide * picture_h / picture_w;
    if (tall > BIRD_PIP_MAX_H * widths[size] / widths[SIZES - 1]) {
        tall = BIRD_PIP_MAX_H * widths[size] / widths[SIZES - 1];
        wide = tall * picture_w / picture_h;
    }
    *w = bound(wide, 64, BIRD_PIP_MAX_W) & ~1;
    *h = bound(tall, 36, BIRD_PIP_MAX_H) & ~1;
}

/* The window at place_x, place_y, kept on the panel. */
static void window_put(void)
{
    int w, h;
    window_size(&w, &h);
    if (place_x < 0) {
        place_x = PANEL_W - w - EDGE;
        place_y = EDGE;
    }
    place_x = bound(place_x, EDGE, PANEL_W - w - EDGE);
    place_y = bound(place_y, EDGE, PANEL_H - h - EDGE);
    shared->x = place_x;
    shared->y = place_y;
    /* The help lines go to the half the window is not in. */
    shared->bar_y = place_y + h / 2 > PANEL_H / 2 ? 4 : PANEL_H - BIRD_PIP_BAR_H - 4;
}

static void window_read(void)
{
    char text[16], usual[16];
    struct stat st;
    int s, x, y;
    int fd = open(BIRD_PIP_PLACE, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) {
        leave_place = errno != ENOENT;
        return;
    }
    /* Never copy an unbounded file for a setting that fits in one line. */
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size > 4096) {
        leave_place = true;
        close(fd);
        return;
    }
    off_t expected = st.st_size < (off_t)sizeof(text) ? st.st_size : (off_t)sizeof(text) - 1;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    if (close(fd) || n < 0 || n != expected) {
        leave_place = true;
        return;
    }
    text[n] = 0;
    if (sscanf(text, "%1d %3d %3d", &s, &x, &y) != 3 || s < 0 || s >= SIZES ||
        x < EDGE || x > PANEL_W || y < EDGE || y > PANEL_H ||
        snprintf(usual, sizeof(usual), "%d %d %d\n", s, x, y) != n || memcmp(text, usual, (size_t)n)) {
        damaged_place = true;
        return;
    }
    size = s;
    place_x = x;
    place_y = y;
}

static void window_write(void)
{
    if (!moved || leave_place || (damaged_place && !bird_keep_damaged(BIRD_PIP_PLACE)))
        return;
    damaged_place = false;
    char fresh[] = BIRD_PIP_PLACE ".new.XXXXXX", text[32];
    int fd = mkstemp(fresh);
    if (fd < 0)
        return;
    int n = snprintf(text, sizeof(text), "%d %d %d\n", size, place_x, place_y);
    bool ok = n > 0 && n < (int)sizeof(text) && write(fd, text, (size_t)n) == n;
    if (close(fd) || !ok || rename(fresh, BIRD_PIP_PLACE))
        unlink(fresh);
    else
        moved = false;
}

/* ---- The picture ---- */

/* 8 bits a colour to the plane's 4, with the error spread over 4 x 4 pixels so
 * that a sky doesn't fall into bands. */
static uint16_t dithered(uint32_t pixel, int x, int y)
{
    static const uint8_t order[4][4] = { {0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5} };
    unsigned add = order[y & 3][x & 3];
    unsigned r = (pixel & 255) + add, g = (pixel >> 8 & 255) + add, b = (pixel >> 16 & 255) + add;
    r = r > 255 ? 15 : r >> 4;
    g = g > 255 ? 15 : g >> 4;
    b = b > 255 ? 15 : b >> 4;
    return (uint16_t)(r << 12 | g << 8 | b << 4 | 15);
}

/* MPV's picture at the window's size, into the buffer that isn't shown. */
static void draw(void)
{
    int w, h, x, y, back = !shared->front;
    window_size(&w, &h);
    int dims[2] = { w, h };
    size_t stride = (size_t)w * 4;
    char format[] = "rgb0";
    mpv_render_param params[] = {
        { MPV_RENDER_PARAM_SW_SIZE, dims },
        { MPV_RENDER_PARAM_SW_FORMAT, format },
        { MPV_RENDER_PARAM_SW_STRIDE, &stride },
        { MPV_RENDER_PARAM_SW_POINTER, rgb },
        { MPV_RENDER_PARAM_INVALID, NULL },
    };
    if (mpv_render_context_render(render, params) < 0)
        return;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++)
            shared->px[back][y * w + x] = dithered(rgb[y * w + x], x, y);
    __atomic_store_n(&shared->front, (uint32_t)back, __ATOMIC_RELEASE);
    /* A new size is taken only together with a picture of that size. */
    shared->w = w;
    shared->h = h;
    changed();
}

/* The window shrinks to nothing until a picture of the new size is there. */
static void resize(int to)
{
    int w, h, old_w, old_h;
    if (to < 0 || to >= SIZES)
        return;
    window_size(&old_w, &old_h);
    bool right = place_x + old_w / 2 > PANEL_W / 2, low = place_y + old_h / 2 > PANEL_H / 2;
    size = to;
    moved = true;
    window_size(&w, &h);
    /* The corner nearest the panel's edge stays where it is. */
    if (right)
        place_x += old_w - w;
    if (low)
        place_y += old_h - h;
    shared->w = 0;
    window_put();
    changed();
    draw();
}

/* Subtitles are sized by the window's height, which makes plain text too small
 * to read in a small one, so that is enlarged. A file that brings its own look
 * (ASS styles and signs, pictures) is drawn as it is: enlarged, its signs run
 * out of the window. */
static void subtitle_size(void)
{
    static const char *const plain[] = { "subrip", "webvtt", "mov_text", "text" };
    char *codec = mpv_get_property_string(mpv, "current-tracks/sub/codec");
    int w, h;
    double scale = 1;
    size_t i;
    window_size(&w, &h);
    for (i = 0; codec && i < sizeof(plain) / sizeof(*plain); i++)
        if (!strcmp(codec, plain[i]))
            scale = 360.0 / h;
    mpv_free(codec);
    scale = scale < 1 ? 1 : scale > 2.2 ? 2.2 : scale;
    mpv_set_property(mpv, "sub-scale", MPV_FORMAT_DOUBLE, &scale);
}

static void set_flag(const char *name, bool on)
{
    int flag = on;
    mpv_set_property(mpv, name, MPV_FORMAT_FLAG, &flag);
}

static void pause_as_wanted(void)
{
    set_flag("pause", paused || lid_shut || stopped_for_cover);
}

/* ---- The help lines ---- */

/* Drawn with the app kit, then copied into the shared file in the plane's format. */
static void help_draw(void)
{
#ifdef BIRD_DEVICE_NO_STICKS
    /* This help changes while PiP holds the pad. Draw into the kit's
     * own canvas without opening another input or framebuffer. */
    pip_hint_picture(free_move);
    const uint32_t *canvas = kit_canvas();
    int x, y;
#else
    size_t bytes = (size_t)KIT_W * KIT_H * 4;
    int fd = memfd_create("pip-help", MFD_CLOEXEC);
    uint32_t *canvas;
    int x, y;
    if (fd < 0 || ftruncate(fd, (off_t)bytes) || !kit_open_on(fd, 0)) {
        if (fd >= 0)
            close(fd);
        return;
    }
#if KIT_NARROW
    pip_hint_picture(0);
#else
    kit_fill(0, 0, KIT_W, KIT_H, 0x101018);
    kit_hint_center(0, KIT_W, 7, 0xffffff, 0x101018, "STICK MOVE  DPAD CORNER  L1 R1 SIZE  A PAUSE");
    kit_hint_center(0, KIT_W, 31, 0xffffff, 0x101018, "L2 R2 SEEK  Y SWITCH AUDIO  X CLOSE  B BACK");
#endif
    kit_show();
    canvas = mmap(NULL, bytes, PROT_READ, MAP_SHARED, fd, 0);
#endif
    if (canvas != MAP_FAILED) {
        for (y = 0; y < BIRD_PIP_BAR_H; y++)
            for (x = 0; x < BIRD_PIP_BAR_W; x++) {
                uint32_t p = canvas[y * KIT_W + x];
                shared->bar[y * BIRD_PIP_BAR_W + x] = (uint16_t)((p >> 20 & 15) << 12 |
                    (p >> 12 & 15) << 8 | (p >> 4 & 15) << 4 | 15);
            }
#ifndef BIRD_DEVICE_NO_STICKS
        munmap(canvas, bytes);
#endif
    }
#ifndef BIRD_DEVICE_NO_STICKS
    kit_close();
    close(fd);
#endif
}

/* ---- The buttons ---- */

static struct device {
    int fd;
    int low[2], high[2], value[2];   /* left stick */
} devices[DEVICES];
static int device_count;
static uint8_t down[KEY_MAX / 8 + 1];
static bool grabbed, leaving_focus;

static bool is_down(int code) { return down[code / 8] >> (code % 8) & 1; }

static bool any_down(void)
{
    static const int codes[] = { BTN_SOUTH, BTN_EAST, BTN_NORTH, BTN_WEST, BTN_TL, BTN_TR, BTN_TL2, BTN_TR2,
                                 BTN_SELECT, BTN_START, BTN_MODE, BTN_DPAD_UP, BTN_DPAD_DOWN,
                                 BTN_DPAD_LEFT, BTN_DPAD_RIGHT };
    size_t i;
    for (i = 0; i < sizeof(codes) / sizeof(*codes); i++)
        if (is_down(codes[i]))
            return true;
    return false;
}

/* What is held on it, and where its stick is, right now. */
static void device_look(struct device *d)
{
    uint8_t keys[sizeof(down)] = {0};
    size_t i;
    int axis;
    for (axis = 0; axis < 2; axis++) {
        struct input_absinfo info = { .minimum = -32768, .maximum = 32767 };
        ioctl(d->fd, EVIOCGABS(axis ? ABS_Y : ABS_X), &info);
        d->low[axis] = info.minimum;
        d->high[axis] = info.maximum;
        d->value[axis] = info.value;
    }
    if (ioctl(d->fd, EVIOCGKEY(sizeof(keys)), keys) >= 0)
        for (i = 0; i < sizeof(down); i++)
            down[i] |= keys[i];
}

static void device_add(int fd)
{
    struct device *d = &devices[device_count++];
    *d = (struct device){ .fd = fd };
    device_look(d);
}

/* The gamepad and the lid. A test gives one pipe instead of the folder. */
static void devices_open(void)
{
    struct stat st;
    int i;
    if (!stat(BIRD_PIP_INPUT, &st) && !S_ISDIR(st.st_mode)) {
        int fd = open(BIRD_PIP_INPUT, O_RDWR | O_NONBLOCK | O_CLOEXEC);
        if (fd >= 0)
            device_add(fd);
        return;
    }
    for (i = 0; i < 32 && device_count < DEVICES; i++) {
        char path[sizeof(BIRD_PIP_INPUT) + 24];
        uint8_t keys[KEY_MAX / 8 + 1] = {0}, switches[SW_MAX / 8 + 1] = {0};
        snprintf(path, sizeof(path), BIRD_PIP_INPUT "/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0)
            continue;
        ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keys)), keys);
        ioctl(fd, EVIOCGBIT(EV_SW, sizeof(switches)), switches);
        if (keys[BTN_SOUTH / 8] >> (BTN_SOUTH % 8) & 1)
            device_add(fd);
        else if (switches[SW_LID / 8] >> (SW_LID % 8) & 1) {
            uint8_t state[SW_MAX / 8 + 1] = {0};
            if (ioctl(fd, EVIOCGSW(sizeof(state)), state) >= 0)
                lid_shut = state[SW_LID / 8] >> (SW_LID % 8) & 1;
            device_add(fd);
        } else
            close(fd);
    }
}

static void grab(bool on)
{
    int i;
    for (i = 0; i < device_count; i++)
        ioctl(devices[i].fd, EVIOCGRAB, (void *)(long)on);
    grabbed = on;
#ifdef BIRD_DEVICE_NO_STICKS
    directions = tapped = 0;
    menu_tap = false;
    if (on) {
        int mode = pad_live(BIRD_DPAD_DEVICE);
        if (mode >= 0 && free_move != (mode == PAD_STICK)) {
            free_move = mode == PAD_STICK;
            help_draw();
            changed();
        }
    }
#endif
}

/* How far a stick is pushed, -256 to 256, nothing within a quarter of the middle. */
static int push(int axis)
{
    int i, most = 0;
    for (i = 0; i < device_count; i++) {
        const struct device *d = &devices[i];
        int center = (d->low[axis] + d->high[axis]) / 2, reach = (d->high[axis] - d->low[axis]) / 2;
        int by = reach ? (d->value[axis] - center) * 256 / reach : 0;
        by = bound(by, -256, 256);
        by = by > 64 ? (by - 64) * 4 / 3 : by < -64 ? (by + 64) * 4 / 3 : 0;
        if (abs(by) > abs(most))
            most = by;
    }
    return most;
}

static void forget_sticks(void)
{
#ifdef BIRD_DEVICE_NO_STICKS
    directions = tapped = 0;
    menu_tap = false;
#endif
    for (int i = 0; i < device_count; i++)
        for (int axis = 0; axis < 2; axis++)
            devices[i].value[axis] = (devices[i].low[axis] + devices[i].high[axis]) / 2;
}

/* Move at once, then once per tick. A button report or a video frame can wake
 * the player at any time and must not make the window travel faster. */
static int64_t stick_move(int64_t next)
{
    int x = push(0), y = push(1), old_x = place_x, old_y = place_y;
#ifdef BIRD_DEVICE_NO_STICKS
    /* EVIOCGRAB deliberately gives us buttons. Follow the same circle
     * as the pad driver. Keep even a short tap until its first tick. */
    unsigned held = directions | tapped;
    if (held) {
        int dx = !!(held & 8) - !!(held & 4), dy = !!(held & 2) - !!(held & 1);
        int by = dx && dy ? 181 : 256;
        x = dx * by;
        y = dy * by;
        if (!x && !y)
            tapped = 0;
    }
#endif
    if (!x && !y)
        return 0;
    int64_t now = kit_now();
    if (now < next)
        return next;
    /* The power button can put us to sleep without another stick report. */
    if (lid_shut || !access(BIRD_PIP_ASLEEP, F_OK)) {
        forget_sticks();
        return 0;
    }
#ifdef BIRD_DEVICE_NO_STICKS
    tapped = 0;
#endif
    place_x += x * abs(x) * 12 / 65536 + (x > 0) - (x < 0);
    place_y += y * abs(y) * 12 / 65536 + (y > 0) - (y < 0);
    window_put();
    if (old_x == place_x && old_y == place_y)
        return 0;
    moved = true;
    changed();
    return now + TICK_MS;
}

static void command(const char *first, const char *second)
{
    const char *words[] = { first, second, NULL };
    mpv_command(mpv, words);
}

/* A press while the window has the buttons. False: close it. */
static bool pressed(int code)
{
    int w, h, old_x = place_x, old_y = place_y;
#ifdef BIRD_DEVICE_NO_STICKS
    if (code == BTN_MODE) {
        menu_tap = true;
        return true;
    }
    menu_tap = false;
    if (code == BTN_WEST && is_down(BTN_MODE)) {
        if (pad_choice() != PAD_BAD && pad_choose(!free_move, BIRD_DPAD_DEVICE)) {
            free_move = !free_move;
            directions = tapped = 0;
            help_draw();
            changed();
        }
        return true;
    }
    if (free_move && code >= BTN_DPAD_UP && code <= BTN_DPAD_RIGHT) {
        unsigned bit = 1u << (code - BTN_DPAD_UP);
        directions |= bit;
        tapped |= bit;
        return true;
    }
#endif
    window_size(&w, &h);
    switch (code) {
    case BTN_DPAD_LEFT: place_x = EDGE; break;
    case BTN_DPAD_RIGHT: place_x = PANEL_W - w - EDGE; break;
    case BTN_DPAD_UP: place_y = EDGE; break;
    case BTN_DPAD_DOWN: place_y = PANEL_H - h - EDGE; break;
    case BTN_TL: resize(size - 1); subtitle_size(); return true;
    case BTN_TR: resize(size + 1); subtitle_size(); return true;
    case BTN_EAST:  /* A */
        paused = !paused;
        pause_as_wanted();
        return true;
    case BTN_TL2: command("seek", "-10"); return true;
    case BTN_TR2: command("seek", "10"); return true;
    case BTN_NORTH: /* Y */
        shared->game_sound = !shared->game_sound;
        set_flag("mute", shared->game_sound);
        changed();
        return true;
    case BTN_WEST:  /* X */
        return false;
    case BTN_SOUTH: /* B */
    case BTN_MODE:
        leaving_focus = true;
        return true;
    default:
        return true;
    }
    window_put();
    moved |= old_x != place_x || old_y != place_y;
    changed();
    return true;
}

/* False: close the window. */
static bool device_read(struct device *d)
{
    struct input_event e[32];
    ssize_t n;
    size_t i;
    /* Standby takes the buttons from everybody, but not from who has them alone:
     * what was pressed in a bag does nothing here. */
    bool stay = true, bag = !access(BIRD_PIP_ASLEEP, F_OK);
    while ((n = read(d->fd, e, sizeof(e))) > 0)
        for (i = 0; i < (size_t)n / sizeof(*e); i++) {
            if (e[i].type == EV_ABS && (e[i].code == ABS_X || e[i].code == ABS_Y)) {
                if (!bag && !lid_shut)
                    d->value[e[i].code == ABS_Y] = e[i].value;
            } else if (e[i].type == EV_SW && e[i].code == SW_LID) {
                lid_shut = e[i].value;
                if (lid_shut)
                    forget_sticks();
                pause_as_wanted();
            } else if (e[i].type == EV_KEY && e[i].code <= KEY_MAX) {
                if (e[i].value)
                    down[e[i].code / 8] |= (uint8_t)(1 << (e[i].code % 8));
                else
                    down[e[i].code / 8] &= (uint8_t)~(1 << (e[i].code % 8));
#ifdef BIRD_DEVICE_NO_STICKS
                if (!e[i].value && e[i].code >= BTN_DPAD_UP && e[i].code <= BTN_DPAD_RIGHT)
                    directions &= ~(1u << (e[i].code - BTN_DPAD_UP));
                if (!e[i].value && e[i].code == BTN_MODE) {
                    if (menu_tap && grabbed && !bag && !lid_shut)
                        leaving_focus = true;
                    menu_tap = false;
                }
#endif
                /* Only presses made after the buttons became the window's. */
                if (e[i].value == 1 && grabbed && !leaving_focus && !bag && !lid_shut && !pressed(e[i].code))
                    stay = false;
            } else if (e[i].type == EV_SYN && e[i].code == SYN_DROPPED) {
                /* Too many came to keep them all. A button that came up among them would
                 * count as held for good, and the game would never get the buttons back. */
                int j;
#ifdef BIRD_DEVICE_NO_STICKS
                forget_sticks();
#endif
                memset(down, 0, sizeof(down));
                for (j = 0; j < device_count; j++)
                    device_look(&devices[j]);
            }
        }
    /* Looking again after a flood can bring back a push from the bag. */
    if (bag || lid_shut)
        forget_sticks();
    return stay;
}

/* ---- MPV ---- */

static int wake = -1;

static void woken(void *unused)
{
    (void)unused;
    uint64_t one = 1;
    if (write(wake, &one, 8) < 0)
        return;
}

static bool player_start(const char *video)
{
    static const char *const options[][2] = {
        { "config", "no" }, { "terminal", "no" }, { "vo", "libmpv" }, { "hwdec", "no" },
        { "osd-level", "0" }, { "input-default-bindings", "no" }, { "input-gamepad", "no" },
        { "keep-open", "yes" }, { "watch-later-dir", "/dev/null" }, { "load-scripts", "no" },
        /* The game comes first: fewer threads, a cheaper scaler and filter. */
        { "vd-lavc-threads", "2" }, { "vd-lavc-skiploopfilter", "nonref" }, { "sws-scaler", "fast-bilinear" },
        { "audio-display", "no" },
#ifdef BIRD_DEVICE_NO_STICKS
        /* Rendering waits for the presentation time on the input thread.
         * Leave time to scale without tying up a D-pad for a whole frame. */
        { "video-timing-offset", "0.012" },
#endif
    };
    size_t i;
    mpv = mpv_create();
    if (!mpv)
        return false;
    for (i = 0; i < sizeof(options) / sizeof(*options); i++)
        mpv_set_option_string(mpv, options[i][0], options[i][1]);
    /* Where the video was left, in the same record as the full-screen player's
     * (bird-mpv.patch). An MPV without that patch keeps none. */
    mpv_set_option_string(mpv, "bird-positions", "yes");
    if (mpv_initialize(mpv) < 0)
        return false;
    char api[] = MPV_RENDER_API_TYPE_SW;
    mpv_render_param params[] = { { MPV_RENDER_PARAM_API_TYPE, api }, { MPV_RENDER_PARAM_INVALID, NULL } };
    if (mpv_render_context_create(&render, mpv, params) < 0)
        return false;
    mpv_render_context_set_update_callback(render, woken, NULL);
    mpv_set_wakeup_callback(mpv, woken, NULL);
    mpv_observe_property(mpv, 0, "video-params", MPV_FORMAT_NONE);
    mpv_observe_property(mpv, 1, "current-tracks/sub/codec", MPV_FORMAT_NONE);
    const char *load[] = { "loadfile", video, NULL };
    return mpv_command(mpv, load) >= 0;
}

/* False: nothing to show any more. */
static bool player_events(void)
{
    for (;;) {
        mpv_event *event = mpv_wait_event(mpv, 0);
        if (event->event_id == MPV_EVENT_NONE)
            return true;
        if (event->event_id == MPV_EVENT_SHUTDOWN)
            return false;
        if (event->event_id == MPV_EVENT_END_FILE) {
            const mpv_event_end_file *end = event->data;
            if (end->reason == MPV_END_FILE_REASON_ERROR)
                return false;
        }
        if (event->event_id == MPV_EVENT_PROPERTY_CHANGE) {
            int64_t w = 0, h = 0;
            if (event->reply_userdata) { /* another kind of subtitles */
                subtitle_size();
                changed();
            }
            if (!mpv_get_property(mpv, "video-params/dw", MPV_FORMAT_INT64, &w) &&
                !mpv_get_property(mpv, "video-params/dh", MPV_FORMAT_INT64, &h) && w > 0 && h > 0 &&
                w < 100000 && h < 100000 && (w != picture_w || h != picture_h)) {
                picture_w = (int)w;
                picture_h = (int)h;
                shared->w = 0;
                window_put();
                subtitle_size();
                changed();
            }
        }
    }
}

/* Its place is saved on the way out. The picture is let go only after that: a
 * video without its picture is no longer playing, and mpv saves no place. */
static void player_end(void)
{
    const char *quit[] = { "quit-watch-later", NULL };
    int tries;
    mpv_set_wakeup_callback(mpv, NULL, NULL);
    mpv_command(mpv, quit);
    for (tries = 0; tries < 100; tries++)
        if (mpv_wait_event(mpv, 0.02)->event_id == MPV_EVENT_SHUTDOWN)
            break;
    mpv_render_context_free(render);
    mpv_terminate_destroy(mpv);
}

int main(int argc, char **argv)
{
    char last[2048];
    const char *video = argc > 1 ? argv[1] : NULL;
    pid_t parent = getppid();
    sigset_t stop;
    struct bird_pip_shared *other;
    if (!video && !bird_pip_last(last, sizeof(last)))
        return 1;
    video = video ? video : last;
    /* One window at a time. */
    other = bird_pip_map(false);
    if (other && bird_pip_alive(other))
        return 0;
    bird_pip_unmap(other);

    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() != parent)
        return 0;
    sigemptyset(&stop);
    sigaddset(&stop, SIGTERM);
    sigaddset(&stop, SIGINT);
    sigaddset(&stop, SIGHUP);
    sigprocmask(SIG_BLOCK, &stop, NULL);
    int signals = signalfd(-1, &stop, SFD_CLOEXEC);
    wake = eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK);
    shared = bird_pip_map(true);
    if (signals < 0 || wake < 0 || !shared)
        return 1;
    memset(shared, 0, sizeof(*shared));
    shared->pid = getpid();
    __atomic_store_n(&shared->magic, BIRD_PIP_MAGIC, __ATOMIC_RELEASE);
#ifdef BIRD_DEVICE_NO_STICKS
    kit_open_inside(NULL, NULL);
    free_move = pad_live(BIRD_DPAD_DEVICE) == PAD_STICK;
#endif
    help_draw();
    devices_open();
    window_read();
    window_put();
    if (!player_start(video)) {
        fprintf(stderr, "Bird picture in picture: the video did not start.\n");
        shared->leaving = 1;
        unlink(BIRD_PIP_FILE);
        return 1;
    }
    pause_as_wanted();
    subtitle_size();
    /* The game has the processor first. */
    setpriority(PRIO_PROCESS, 0, 5);

    bool open = true;
    int64_t next_move = 0;
    while (open) {
        struct pollfd files[2 + DEVICES] = { { wake, POLLIN, 0 }, { signals, POLLIN, 0 } };
        int i;
        for (i = 0; i < device_count; i++)
            files[2 + i] = (struct pollfd){ devices[i].fd, POLLIN, 0 };
        /* The game's program changes focus and covered without a sound. */
        int64_t wait = next_move ? next_move - kit_now() : 100;
        poll(files, (nfds_t)(2 + device_count), wait > 0 ? (int)wait : 0);
        if (files[1].revents)
            break;
        for (i = 0; i < device_count; i++)
            if (files[2 + i].revents && !device_read(&devices[i]))
                open = false;
        if (shared->focus && !grabbed && !any_down()
#ifdef BIRD_DEVICE_NO_STICKS
            && !push(0) && !push(1) /* A direction sent as a stick must reach the game on release. */
#endif
        ) {
            grab(true);
            leaving_focus = false;
        }
        next_move = shared->focus && grabbed && !leaving_focus ? stick_move(next_move) : 0;
        /* Back to the game only with nothing held, or the game would keep it held. */
        if (grabbed && leaving_focus && !any_down()) {
            grab(false);
            leaving_focus = false;
            shared->focus = 0;
            changed();
            window_write();
        }
        if (!shared->focus && grabbed)
            grab(false);
        if ((shared->covered != 0) != stopped_for_cover) {
            stopped_for_cover = shared->covered != 0;
            pause_as_wanted();
        }
        uint64_t count;
        if (read(wake, &count, 8) == 8) {
            if (!player_events())
                open = false;
            else if (mpv_render_context_update(render) & MPV_RENDER_UPDATE_FRAME)
                draw();
        }
        /* The game's program is gone without ending us. */
        if (getppid() != parent)
            break;
    }
    /* Whoever waits for the buttons gets them back. */
    shared->leaving = 1;
    shared->w = 0;
    shared->game_sound = 0;
    shared->focus = 0;
    changed();
    if (grabbed)
        grab(false);
    /* Before the video's place is saved: a window opened meanwhile has a file of its own. */
    unlink(BIRD_PIP_FILE);
    window_write();
    player_end();
    return 0;
}
