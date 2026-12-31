// Lab only. Shows a moving picture at another refresh of the built-in panel,
// then always goes back to the mode the panel had. Someone must watch it.
//
//   refresh-look                          one minute at 52 MHz (120 Hz)
//   refresh-look --home 26000:826x527 --look 52000:826x527 --swaps 20 --seconds 3
//   refresh-look --console                each console's rate, 8 seconds apiece
//   refresh-look --sp60 --seconds 3       RG35XX SP only, same 24 MHz pixel clock
//
// A mode is named by its pixel clock in kHz and its totals, never by its place
// in the list. A mode that isn't listed may be asked for if it only moves mode
// 0's front porches at 26 MHz: the kernel retimes to it with the panel on
// (h700-retime.patch), so no build with those modes in it is needed. Any button on the handheld ends it at once. So do a signal, an
// error, a crash of the drawing half and the time limit: one process draws,
// the other only waits and puts the old mode back.
//
// The menu must be on screen, with no game or app running. Prints one JSON
// line. Build and use: README.md, docs/HANDHELD_CHECKS.md B5, B5b and B5c.
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "bird-device-contract.h"

#define W BIRD_DEVICE_FB_WIDTH
#define H BIRD_DEVICE_FB_HEIGHT
#define ORIGINAL_PANEL "305201"
#define PANEL_ID "/sys/bus/spi/devices/spi0.0/panel_id"
#define MAX_MODES 64
#define MAX_FLIPS 40000
#define MAX_LOOKS 8
#define LIT_KHZ 26000
/* Mode 0 of the panel, and how far its front porches may move: the bounds
 * panel-timing.py picks a console's record within. */
#define LIT_HTOTAL 813
#define LIT_VTOTAL 533

struct want { unsigned khz, htotal, vtotal; };
/* panel-timing.py's record for each console rate kernel.sh matches: GB and GBA,
 * SNES, Mega Drive, DS, 50 Hz PAL and PAL Mega Drive. */
static const struct want console[] = {
    { LIT_KHZ, 826, 527 }, { LIT_KHZ, 824, 525 }, { LIT_KHZ, 811, 535 },
    { LIT_KHZ, 820, 530 }, { LIT_KHZ, 828, 628 }, { LIT_KHZ, 829, 631 } };
struct screen { struct drm_mode_create_dumb dumb; uint32_t fb, *pixels; };
/* What one stay at a mode looked like. */
struct stay { int flips, missed; double min, p50, p99, max, dark; };

static int card = -1, pad = -1;
static uint32_t connector, crtc;
static struct drm_mode_crtc before;             /* the panel as we found it */
static struct drm_mode_modeinfo modes[MAX_MODES];
static unsigned mode_count;
static struct screen screens[2][2];           /* two pictures for each mode */
static double gaps[MAX_FLIPS];
static struct drm_mode_modeinfo made[MAX_LOOKS + 1];
static unsigned made_count;
static bool made_a_mode;

static int fail(const char *what)
{
    fprintf(stderr, "refresh-look: %s\n", what);
    return 1;
}

static double now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static double hz(const struct drm_mode_modeinfo *m)
{
    return m->clock * 1000.0 / (m->htotal * m->vtotal);
}

static const struct drm_mode_modeinfo *find(struct want want)
{
    for (unsigned i = 0; i < mode_count; i++)
        if (modes[i].clock == want.khz && modes[i].htotal == want.htotal &&
            modes[i].vtotal == want.vtotal && modes[i].hdisplay == W && modes[i].vdisplay == H)
            return &modes[i];
    return NULL;
}

/* A listed mode, or mode 0 with only its front porches moved. */
static const struct drm_mode_modeinfo *find_or_make(struct want want)
{
    const struct drm_mode_modeinfo *listed = find(want);
    if (listed)
        return listed;
    const struct drm_mode_modeinfo *lit = find((struct want){ LIT_KHZ, LIT_HTOTAL, LIT_VTOTAL });
    int across = (int)want.htotal - LIT_HTOTAL, down = (int)want.vtotal - LIT_VTOTAL;
    if (!lit || want.khz != LIT_KHZ || across < -8 || across > 32 || down < -8 || down > 160 ||
        made_count >= MAX_LOOKS + 1)
        return NULL;
    struct drm_mode_modeinfo *m = &made[made_count++];
    *m = *lit;
    m->hsync_start += across;
    m->hsync_end += across;
    m->htotal += across;
    m->vsync_start += down;
    m->vsync_end += down;
    m->vtotal += down;
    m->vrefresh = (uint32_t)(hz(m) + 0.5);
    m->type = DRM_MODE_TYPE_USERDEF;
    made_a_mode = true;
    return m;
}

/* On the 640-wide kit the panel does not return an ID. Accept one
 * front-porch change on the SP's exact live and advertised timing only.
 * 24 MHz / (738 * 542) == 26 MHz / (813 * 533). */
static bool compatible(const char *path, const char *name)
{
    char data[128];
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, data, sizeof(data));
    close(fd);
    return n > (ssize_t)strlen(name) && !memcmp(data, name, strlen(name) + 1);
}

static bool sp_stock(const struct drm_mode_modeinfo *m)
{
    return m && m->clock == 24000 && m->flags == (DRM_MODE_FLAG_PHSYNC | DRM_MODE_FLAG_PVSYNC) &&
           m->hdisplay == 640 && m->hsync_start == 664 && m->hsync_end == 672 && m->htotal == 720 &&
           m->vdisplay == 480 && m->vsync_start == 512 && m->vsync_end == 516 && m->vtotal == 560 &&
           !m->hskew && !m->vscan;
}

static bool sp_rate(const struct drm_mode_modeinfo **home, const struct drm_mode_modeinfo **look)
{
    if (W != 640 || H != 480 || !before.fb_id || !sp_stock(&before.mode) ||
        strcmp(BIRD_DEVICE_DTB_COMPATIBLE, "anbernic,rg35xx-sp") ||
        strcmp(BIRD_DEVICE_PANEL_COMPATIBLE, "anbernic,rg35xx-sp-v2-panel") ||
        !compatible("/proc/device-tree/compatible", BIRD_DEVICE_DTB_COMPATIBLE) ||
        !compatible("/proc/device-tree/spi/panel@0/compatible", BIRD_DEVICE_PANEL_COMPATIBLE))
        return false;
    *home = find((struct want){ 24000, 720, 560 });
    if (!sp_stock(*home))
        return false;
    struct drm_mode_modeinfo *m = &made[0];
    *m = **home;
    m->hsync_start += 18;
    m->hsync_end += 18;
    m->htotal += 18;
    m->vsync_start -= 18;
    m->vsync_end -= 18;
    m->vtotal -= 18;
    m->type = DRM_MODE_TYPE_USERDEF;
    *look = m;
    return true;
}

/* The display tree lists 120 Hz whatever panel is fitted, so the list proves
 * nothing. Only the panel's own answer does: from the file, or on a kernel
 * that still logged it, from the log. */
static bool original_panel(void)
{
    static char log[1 << 20];
    char id[16] = {0};
    int fd = open(PANEL_ID, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        ssize_t n = read(fd, id, sizeof(id) - 1);
        close(fd);
        return n > 0 && !strncmp(id, ORIGINAL_PANEL, 6);
    }
    int n = klogctl(3, log, sizeof(log) - 1);
    return n > 0 && strstr(log, "MIPI Display ID: " ORIGINAL_PANEL);
}

static bool open_panel(void)
{
    static uint32_t ids[16];
    for (int n = 0; n < 4; n++) {
        char path[32];
        snprintf(path, sizeof(path), "/dev/dri/card%d", n);
        card = open(path, O_RDWR | O_CLOEXEC);
        if (card < 0)
            continue;
        struct drm_mode_card_res res = { .connector_id_ptr = (uintptr_t)ids, .count_connectors = 16 };
        if (!ioctl(card, DRM_IOCTL_MODE_GETRESOURCES, &res) && res.count_connectors <= 16)
            for (unsigned i = 0; i < res.count_connectors; i++) {
                struct drm_mode_get_connector c = {
                    .connector_id = ids[i], .modes_ptr = (uintptr_t)modes, .count_modes = MAX_MODES };
                if (ioctl(card, DRM_IOCTL_MODE_GETCONNECTOR, &c) || !c.encoder_id ||
                    (c.connector_type != DRM_MODE_CONNECTOR_DSI && c.connector_type != DRM_MODE_CONNECTOR_DPI))
                    continue;
                struct drm_mode_get_encoder e = { .encoder_id = c.encoder_id };
                if (c.count_modes > MAX_MODES || ioctl(card, DRM_IOCTL_MODE_GETENCODER, &e) || !e.crtc_id)
                    continue;
                if (W == 640 && e.encoder_type != DRM_MODE_ENCODER_NONE)
                    continue;
                connector = ids[i];
                crtc = before.crtc_id = e.crtc_id;
                mode_count = c.count_modes;
                return !ioctl(card, DRM_IOCTL_MODE_GETCRTC, &before) && before.mode_valid;
            }
        close(card);
        card = -1;
    }
    return false;
}

static int set_mode(const struct drm_mode_modeinfo *mode, uint32_t fb)
{
    struct drm_mode_crtc c = { .set_connectors_ptr = (uintptr_t)&connector, .count_connectors = 1,
                               .crtc_id = crtc, .fb_id = fb, .mode_valid = 1, .mode = *mode };
    return ioctl(card, DRM_IOCTL_MODE_SETCRTC, &c);
}

static bool make_screen(struct screen *s)
{
    s->dumb = (struct drm_mode_create_dumb){ .width = W, .height = H, .bpp = 32 };
    if (ioctl(card, DRM_IOCTL_MODE_CREATE_DUMB, &s->dumb))
        return false;
    struct drm_mode_fb_cmd fb = { .width = W, .height = H, .pitch = s->dumb.pitch, .bpp = 32,
                                  .depth = 24, .handle = s->dumb.handle };
    struct drm_mode_map_dumb map = { .handle = s->dumb.handle };
    if (ioctl(card, DRM_IOCTL_MODE_ADDFB, &fb) || ioctl(card, DRM_IOCTL_MODE_MAP_DUMB, &map))
        return false;
    s->fb = fb.fb_id;
    s->pixels = mmap(NULL, s->dumb.size, PROT_READ | PROT_WRITE, MAP_SHARED, card, (off_t)map.offset);
    return s->pixels != MAP_FAILED;
}

static void box(struct screen *s, int x, int y, int w, int h, uint32_t color)
{
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++)
            s->pixels[j * (int)(s->dumb.pitch / 4) + i] = color;
}

/* Four digits: the refresh in hundredths of a hertz, so 5973 is 59.73 Hz. */
static void number(struct screen *s, int x, int y, unsigned value)
{
    static const uint16_t digit[] = { 075557, 026227, 071747, 071717, 055711,
                                      074717, 074757, 071111, 075757, 075717 };
    for (int place = 3; place >= 0; place--, value /= 10)
        for (int bit = 0; bit < 15; bit++)
            box(s, x + place * 64 + bit % 3 * 16, y + bit / 3 * 16, 16, 16,
                digit[value % 10] >> (14 - bit) & 1 ? 0xffffff : 0);
}

/* Fixed parts: a one-pixel frame (a shifted picture loses an edge), eight
 * colors, a gray ramp and the refresh this picture is meant to have. */
static void draw_still(struct screen *s, unsigned rate)
{
    static const uint32_t color[] = { 0xffffff, 0xffff00, 0x00ffff, 0x00ff00,
                                      0xff00ff, 0xff0000, 0x0000ff, 0x000000 };
    box(s, 0, 0, W, H, 0xffffff);
    box(s, 1, 1, W - 2, H - 2, 0);
    const int span = W - 80;
    for (int i = 0; i < 8; i++)
        box(s, 40 + i * (span / 8), 20, span / 8, 60, color[i]);
    for (int i = 0; i < span; i++)
        box(s, 40 + i, 80, 1, 30, (uint32_t)(i * 255 / (span - 1)) * 0x010101);
    box(s, 40, 130, 4 * 64, 5 * 16, 0);
    number(s, 40, 130, rate);
}

/* Moving parts. The upper block moves on every refresh, the lower one on every
 * second refresh at the same speed. At a real 120 Hz the upper one is clearly
 * smoother. The twelve cells light one per refresh, for a slow-motion film. */
static void draw_moving(struct screen *s, unsigned n)
{
    box(s, 1, 240, W - 2, 160, 0);
    box(s, 1 + (int)(n * 4 % (W - 62)), 245, 60, 70, 0xffffff);
    box(s, 1 + (int)(n / 2 * 8 % (W - 62)), 325, 60, 70, 0xffffff);
    for (unsigned i = 0; i < 12; i++)
        box(s, (W - 600) / 2 + (int)i * 50, 420, 40, 40, i == n % 12 ? 0xffffff : 0x202020);
}

static int by_size(const void *a, const void *b)
{
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static bool button_pressed(void)
{
    struct input_event e[32];
    ssize_t n = read(pad, e, sizeof(e));
    for (int i = 0; i < n / (ssize_t)sizeof(*e); i++)
        if (e[i].type == EV_KEY && e[i].value == 1)
            return true;
    return false;
}

/* 0 stayed the whole time, 1 a button ended it, -1 the screen failed */
static int stay(const struct drm_mode_modeinfo *mode, struct screen pair[2], double seconds, struct stay *result)
{
    static unsigned n;
    static double last;                         /* the last flip of any stay */
    unsigned total = (unsigned)(seconds * hz(mode)) + 1, sequence = 0;
    int flips = 0, answer = 0;

    memset(result, 0, sizeof(*result));
    draw_moving(&pair[n & 1], n);
    if (set_mode(mode, pair[n & 1].fb))
        return -1;
    while ((unsigned)flips < total && flips < MAX_FLIPS) {
        struct screen *next = &pair[++n & 1];
        draw_moving(next, n);
        struct drm_mode_crtc_page_flip flip = { .crtc_id = crtc, .fb_id = next->fb,
                                                .flags = DRM_MODE_PAGE_FLIP_EVENT };
        if (ioctl(card, DRM_IOCTL_MODE_PAGE_FLIP, &flip))
            return -1;
        for (bool shown = false; !shown;) {
            struct pollfd wait[] = { { .fd = card, .events = POLLIN }, { .fd = pad, .events = POLLIN } };
            if (poll(wait, 2, 1000) <= 0)
                return -1;                      /* no refresh for a second */
            if (wait[1].revents & POLLIN && button_pressed())
                answer = 1;
            if (!(wait[0].revents & POLLIN))
                continue;
            struct drm_event_vblank e;
            if (read(card, &e, sizeof(e)) != sizeof(e) || e.base.type != DRM_EVENT_FLIP_COMPLETE)
                return -1;
            double at = e.tv_sec * 1e3 + e.tv_usec / 1e3;
            if (!flips)
                result->dark = last ? at - last : 0;
            else {
                gaps[flips - 1] = at - last;
                result->missed += (int)(e.sequence - sequence) - 1;
            }
            last = at;
            sequence = e.sequence;
            flips++;
            shown = true;
        }
        if (answer)
            break;
    }
    result->flips = flips;
    if (flips > 1) {
        qsort(gaps, (size_t)flips - 1, sizeof(*gaps), by_size);
        result->min = gaps[0];
        result->p50 = gaps[(flips - 1) / 2];
        result->p99 = gaps[(flips - 1) * 99 / 100];
        result->max = gaps[flips - 2];
    }
    return answer;
}

static void print_stay(const char *name, const struct drm_mode_modeinfo *mode, const struct stay *s)
{
    printf("{\"mode\":\"%s\",\"khz\":%u,\"totals\":\"%ux%u\",\"hz\":%.3f,\"flips\":%d,\"missed\":%d,"
           "\"ms\":{\"min\":%.3f,\"p50\":%.3f,\"p99\":%.3f,\"max\":%.3f},\"switch_ms\":%.1f}",
           name, mode->clock, mode->htotal, mode->vtotal, hz(mode),
           s->flips, s->missed, s->min, s->p50, s->p99, s->max, s->dark);
}

static int draw(const struct drm_mode_modeinfo *home, const struct drm_mode_modeinfo *const looks[],
                unsigned count, double seconds, int swaps)
{
    struct stay s;
    int end = 0;
    for (int i = 0; i < 4; i++) {
        struct screen *one = &screens[i / 2][i % 2];
        if (!make_screen(one))
            return fail("no memory for the picture");
        draw_still(one, (unsigned)(hz(i / 2 ? looks[0] : home) * 100 + 0.5));
    }
    printf("{\"stays\":[");
    for (int i = 0; !end && i <= swaps * (int)count * 2; i++) {
        const struct drm_mode_modeinfo *mode = i & 1 ? looks[i / 2 % count] : home;
        /* The other pair is on the screen, so these two can be drawn again. */
        for (int k = 0; count > 1 && i & 1 && k < 2; k++)
            draw_still(&screens[1][k], (unsigned)(hz(mode) * 100 + 0.5));
        end = stay(mode, screens[i & 1], i & 1 ? seconds : seconds < 3 ? seconds : 3, &s);
        if (i)
            putchar(',');
        print_stay(i & 1 ? "look" : "home", mode, &s);
        fflush(stdout);
    }
    printf("],\"end\":\"%s\"", end < 0 ? "error" : end ? "button" : "done");
    fflush(stdout);
    return end < 0 ? 1 : 0;
}

static bool parse(const char *text, struct want *want)
{
    char extra;
    int n = sscanf(text, "%u:%ux%u%c", &want->khz, &want->htotal, &want->vtotal, &extra);
    return n == 3 || (n == 1 && !strchr(text, ':'));
}

int main(int argc, char **argv)
{
    struct want home = { 26000, 813, 533 }, look = { 52000, 813, 533 };
    char fixed_pad[32];
    const char *pad_path = fixed_pad;
    double seconds = 0;
    int swaps = 1;
    bool consoles = false, sp60 = false, requested = false;
    snprintf(fixed_pad, sizeof(fixed_pad), "/dev/input/event%u", BIRD_DEVICE_INPUT_PREFERRED_EVENT);
    for (int i = 1; i < argc; i += 2) {
        const char *value = i + 1 < argc ? argv[i + 1] : "";
        bool ok = false;
        if (!strcmp(argv[i], "--sp60")) {
            sp60 = true;
            i--;
            continue;
        }
        if (!strcmp(argv[i], "--console")) {
            consoles = true;
            i--;                                /* it takes no value */
            continue;
        }
        if (!strcmp(argv[i], "--home") || !strcmp(argv[i], "--look"))
            requested = true;
        if (!strcmp(argv[i], "--home")) ok = parse(value, &home);
        else if (!strcmp(argv[i], "--look")) ok = parse(value, &look);
        else if (!strcmp(argv[i], "--seconds")) ok = (seconds = atof(value)) >= 0.1 && seconds <= 300;
        else if (!strcmp(argv[i], "--swaps")) ok = (swaps = atoi(value)) >= 1 && swaps <= 100;
        else if (!strcmp(argv[i], "--pad")) ok = *(pad_path = value) != 0;
        if (!ok)
            return fail("usage: refresh-look [--home KHZ:HxV] [--look KHZ:HxV] [--console | --sp60] [--seconds N] [--swaps N] [--pad DEVICE]"), 2;
    }
    if (sp60 != (W == 640 && H == 480) ||
        (sp60 && (consoles || requested || swaps != 1 || seconds > 8)))
        return fail("the 640-wide trial takes only --sp60 and up to eight seconds");
    if (!seconds)
        seconds = sp60 ? 3 : consoles ? 8 : 60;

    char name[64] = {0};
    pad = open(pad_path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (pad < 0 || ioctl(pad, EVIOCGNAME(sizeof(name) - 1), name) < 0 || strcmp(name, BIRD_DEVICE_INPUT_NAME))
        return fail("the built-in buttons are not there, so nobody could stop it");
    if (!open_panel())
        return fail("the built-in panel is not showing a picture");
    const struct drm_mode_modeinfo *home_mode, *looks[MAX_LOOKS];
    unsigned count = consoles ? sizeof(console) / sizeof(*console) : 1;
    if (sp60) {
        if (!sp_rate(&home_mode, &looks[0]))
            return fail("not the RG35XX SP with its original 24 MHz timing");
    } else {
        home_mode = find_or_make(home);
        for (unsigned i = 0; i < count; i++)
            looks[i] = find_or_make(consoles ? console[i] : look);
        for (unsigned i = 0; i < count; i++)
            if (!home_mode || !looks[i])
                return fail("this build does not list that mode, and it is no retime of mode 0");
        bool fast = home_mode->clock > LIT_KHZ;
        for (unsigned i = 0; i < count; i++)
            fast |= looks[i]->clock > LIT_KHZ;
        if ((fast || made_a_mode) && !original_panel())
            return fail("this unit did not say it has the original panel, the only one with 120 Hz"
                        " and the only one this may retime");
    }
    if (ioctl(card, DRM_IOCTL_SET_MASTER, 0))
        return fail("another program has the screen. Go back to the menu first");
    if (ioctl(pad, EVIOCGRAB, 1)) {
        ioctl(card, DRM_IOCTL_DROP_MASTER, 0);
        return fail("another program has the buttons");
    }

    sigset_t ends, old;
    sigemptyset(&ends);
    sigaddset(&ends, SIGCHLD);
    sigaddset(&ends, SIGINT);
    sigaddset(&ends, SIGTERM);
    sigaddset(&ends, SIGHUP);
    sigprocmask(SIG_BLOCK, &ends, &old);
    signal(SIGPIPE, SIG_IGN);
    pid_t parent = getpid(), child = fork();
    if (!child) {
        /* If the waiting half dies, this half must too: closing the last use
         * of the screen makes the kernel bring back the menu's mode. */
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        if (getppid() != parent)
            _exit(1);
        sigprocmask(SIG_SETMASK, &old, NULL);
        signal(SIGINT, SIG_IGN);                /* Ctrl-C is the parent's */
        _exit(draw(home_mode, looks, count, seconds, swaps));
    }
    int status = -1, signal_number = 0;
    if (child > 0) {
        /* Every stay, and time for the switches. */
        double limit = now_ms() + (seconds * swaps * count + (seconds < 3 ? seconds : 3) * (swaps * count + 1) +
                                   swaps * count + 5) * 1000;
        for (;;) {
            double left = limit - now_ms();
            struct timespec t = { .tv_sec = (time_t)(left / 1000), .tv_nsec = (long)(left - (long)(left / 1000) * 1000) * 1000000 };
            signal_number = left <= 0 ? -1 : sigtimedwait(&ends, NULL, &t);
            if (signal_number < 0 && left > 0 && errno == EINTR)
                continue;
            if (signal_number == SIGCHLD && waitpid(child, &status, WNOHANG) != child)
                continue;
            break;
        }
        if (signal_number != SIGCHLD) {
            kill(child, SIGKILL);
            waitpid(child, &status, 0);
        }
    }

    /* Back to what was there, with the menu's own picture if we may. A flip
     * that is still pending makes the kernel say busy, so ask for a while. */
    int back = -1;
    for (int i = 0; back && i < 50; i++) {
        if (i)
            nanosleep(&(struct timespec){ .tv_nsec = 20000000 }, NULL);
        back = set_mode(&before.mode, before.fb_id);
    }
    struct drm_mode_crtc after = { .crtc_id = crtc };
    bool restored = !back && !ioctl(card, DRM_IOCTL_MODE_GETCRTC, &after) &&
                    after.mode.clock == before.mode.clock && after.mode.htotal == before.mode.htotal &&
                    after.mode.vtotal == before.mode.vtotal &&
                    (!sp60 || (after.fb_id == before.fb_id && sp_stock(&after.mode)));
    ioctl(card, DRM_IOCTL_DROP_MASTER, 0);
    ioctl(pad, EVIOCGRAB, 0);
    bool good = child > 0 && signal_number == SIGCHLD && WIFEXITED(status) && !WEXITSTATUS(status);
    if (good)
        printf(",\"restored\":%s}\n", restored ? "true" : "false");
    else
        printf("\n{\"stopped\":\"%s\",\"restored\":%s}\n",
               child < 0 ? "could not start" : signal_number < 0 ? "time limit" :
               signal_number == SIGCHLD ? "drawing failed" : "signal", restored ? "true" : "false");
    if (!restored)
        fail("the old mode did not come back. Restart the handheld");
    return good && restored ? 0 : 1;
}
