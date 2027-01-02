// SPDX-License-Identifier: GPL-3.0-or-later
/* The panel, for the small player: whole pictures drawn by the processor into two or
 * three buffers of the display's own size, and shown at the next refresh. No GPU, no
 * driver library. The kernel's calls are the ones RetroArch's KMS context ends in.
 *
 * Two pictures: one is lit, the next is made, and the game waits for the flip. A third
 * lets it work one picture ahead while the core's slowest frames need that, and no
 * longer (bird-pace.h). */
#ifndef PLAY_SCREEN_H
#define PLAY_SCREEN_H
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include <math.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include "bird-pace.h"
#include "bird-zoom.h"
#include "play-core.h"
#include "play-fit.h"

#ifndef PLAY_CARD
#define PLAY_CARD "/dev/dri/card1"
#endif

typedef uint8_t u8;
typedef uint32_t u32;
enum { SCREEN_MOST = 1024, SAY_W = MENU_PANEL_WIDTH, SAY_H = 48 };

#include "play-row.h"

struct picture { uint32_t handle, fb; uint8_t *map; size_t bytes; unsigned shape; };
static struct {
    int fd;
    uint32_t crtc, connector, width, height, pitch;
    struct drm_mode_modeinfo modes[64], mode, before;
    unsigned mode_count;
    uint32_t before_fb;
    struct picture of[3];
    int count, lit, queued;             /* pictures, by place in of. -1: none */
    bool set;                           /* our own mode and picture are up */
    double hz;
    /* where the game's picture goes */
    double ratio;                       /* 0: the core's own */
    unsigned shape, w, h;
    float aspect;
    int x, y, vw, vh;                   /* zoomed it can be larger than the panel */
    int left, top, right, bottom;       /* the part of that which is on it */
    struct play_row row;
    struct bird_zoom zoom;
    int zoomed;                         /* what the numbers above were made for: level, right, up */
    uint32_t *around;                   /* a bezel, the size of the panel. Made once for a place */
    struct bird_view around_for;
    /* one or two lines of text over it */
    int say_w, say_h;
    int64_t say_until;
    /* what a trial wants to know */
    uint32_t sequence;
    uint64_t shown, late, first_ns;
    int64_t made;                       /* when the queued picture was finished */
    struct bird_pace pace;
} screen = { .fd = -1, .lit = -1, .queued = -1 };

static uint32_t screen_say[SAY_W * SAY_H];      /* its text. Out here it takes no room in the file */

static int64_t now_ns(clockid_t clock)
{
    struct timespec t;
    clock_gettime(clock, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static int drm(unsigned long request, void *data)
{
    int n;
    do
        n = ioctl(screen.fd, request, data);
    while (n && (errno == EINTR || errno == EAGAIN));
    return n;
}
#define PTR(p) ((uint64_t)(uintptr_t)(p))

/* ---- Text ---- */

static void rectangle(int x, int y, int w, int h, u32 color)
{
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++)
            if (i >= 0 && j >= 0 && i < SAY_W && j < SAY_H)
                screen_say[j * SAY_W + i] = color;
}
#include "bird-label.h"

static void play_say(const char *text, unsigned ms)
{
    enum { LINE = (SAY_W - 80) / 12 };
    int n = (int)strcspn(text, "\n"), first = n;
    if (n > LINE)
        for (first = LINE; first > LINE / 2 && text[first] != ' '; first--) {}
    int second = n - first > LINE ? LINE : n - first;
    screen.say_w = (first > second ? first : second) * 12 + 16;
    screen.say_h = second > 0 ? SAY_H : 26;
    rectangle(0, 0, SAY_W, SAY_H, 0);
    label_bytes(8, 5, (const u8 *)text, first, 2, 0xffffff);
    if (second > 0)
        label_bytes(8, 27, (const u8 *)text + first + 1, second - 1, 2, 0xffffff);
    if (play_talks)
        fprintf(stderr, "said: %s\n", text);
    screen.say_until = now_ns(CLOCK_MONOTONIC) + (ms ? ms : 1000) * 1000000LL;
}

/* ---- Modes ---- */

static double mode_hz(const struct drm_mode_modeinfo *m)
{
    return m->htotal && m->vtotal ? m->clock * 1000.0 / ((double)m->htotal * m->vtotal) : 0;
}

/* bird_content_mode() of bird-refresh.patch, without the doubled rates. */
static const struct drm_mode_modeinfo *mode_for(double fps)
{
    const struct drm_mode_modeinfo *first = screen.modes, *best = first;
    double base = mode_hz(first), least;
    if (fps <= 0 || base <= 0)
        return first;
    least = fabs(base / fps - 1);
    for (unsigned i = 1; i < screen.mode_count; i++) {
        const struct drm_mode_modeinfo *m = screen.modes + i;
        double hz = mode_hz(m), off = fabs(hz / fps - 1);
        if (m->hdisplay == first->hdisplay && m->vdisplay == first->vdisplay && m->flags == first->flags &&
            hz / base >= 0.8 && hz / base <= 1.01 && off <= 0.0005 && off < least) {
            best = m;
            least = off;
        }
    }
    return best;
}

static bool same_mode(const struct drm_mode_modeinfo *a, const struct drm_mode_modeinfo *b)
{
    return a->clock == b->clock && a->hdisplay == b->hdisplay && a->hsync_start == b->hsync_start &&
           a->hsync_end == b->hsync_end && a->htotal == b->htotal && a->vdisplay == b->vdisplay &&
           a->vsync_start == b->vsync_start && a->vsync_end == b->vsync_end && a->vtotal == b->vtotal &&
           a->flags == b->flags;
}

/* ---- Opening. Nothing on the panel changes ---- */

static bool connector_read(uint32_t id, struct drm_mode_get_connector *c, bool modes)
{
    static struct drm_mode_modeinfo one;
    /* Room for one mode asks what is known. No room would probe the panel. */
    *c = (struct drm_mode_get_connector){ .connector_id = id, .count_modes = 1, .modes_ptr = PTR(&one) };
    if (drm(DRM_IOCTL_MODE_GETCONNECTOR, c))
        return false;
    if (!modes)
        return true;
    if (!c->count_modes) {
        *c = (struct drm_mode_get_connector){ .connector_id = id };
        if (drm(DRM_IOCTL_MODE_GETCONNECTOR, c))
            return false;
    }
    if (!c->count_modes)
        return false;
    *c = (struct drm_mode_get_connector){ .connector_id = id, .count_modes = (sizeof(screen.modes) / sizeof(*screen.modes)), .modes_ptr = PTR(screen.modes) };
    if (drm(DRM_IOCTL_MODE_GETCONNECTOR, c) || !c->count_modes || c->count_modes > (sizeof(screen.modes) / sizeof(*screen.modes)))
        return false;
    screen.mode_count = c->count_modes;
    return true;
}

static bool picture_make(struct picture *p)
{
    struct drm_mode_create_dumb dumb = { .width = screen.width, .height = screen.height, .bpp = 32 };
    if (drm(DRM_IOCTL_MODE_CREATE_DUMB, &dumb))
        return false;
    struct drm_mode_fb_cmd2 fb = { .width = screen.width, .height = screen.height, .pixel_format = DRM_FORMAT_XRGB8888,
                                   .handles = { dumb.handle }, .pitches = { dumb.pitch } };
    struct drm_mode_map_dumb map = { .handle = dumb.handle };
    if (drm(DRM_IOCTL_MODE_ADDFB2, &fb) || drm(DRM_IOCTL_MODE_MAP_DUMB, &map))
        return false;
    p->map = mmap(NULL, dumb.size, PROT_READ | PROT_WRITE, MAP_SHARED, screen.fd, (off_t)map.offset);
    if (p->map == MAP_FAILED)
        return false;
    p->handle = dumb.handle;
    p->fb = fb.fb_id;
    p->bytes = dumb.size;
    screen.pitch = dumb.pitch;
    return true;
}

/* false: a TV, another display or no display. RetroArch knows them all. */
static bool screen_open(int pictures)
{
    uint32_t crtcs[8], connectors[8];
    struct drm_mode_card_res res = { .count_crtcs = 8, .count_connectors = 8, .crtc_id_ptr = PTR(crtcs), .connector_id_ptr = PTR(connectors) };
    struct drm_mode_get_connector c;
    struct drm_mode_get_encoder encoder = {0};
    struct drm_mode_crtc crtc = {0};
    if ((screen.fd = open(PLAY_CARD, O_RDWR | O_CLOEXEC)) < 0 || drm(DRM_IOCTL_MODE_GETRESOURCES, &res) ||
        res.count_crtcs > 8 || res.count_connectors > 8)
        return false;
    for (unsigned i = 0; i < res.count_connectors; i++) {
        if (!connector_read(connectors[i], &c, false))
            return false;
        if (c.connection != 1 /* connected */)
            continue;
        if (screen.connector || !connector_read(connectors[i], &c, true))
            return false;
        screen.connector = connectors[i];
        encoder.encoder_id = c.encoder_id;
    }
    if (!screen.connector || !encoder.encoder_id || drm(DRM_IOCTL_MODE_GETENCODER, &encoder) || !encoder.crtc_id)
        return false;
    screen.crtc = crtc.crtc_id = encoder.crtc_id;
    if (drm(DRM_IOCTL_MODE_GETCRTC, &crtc) || !crtc.mode_valid)
        return false;
    screen.before = crtc.mode;
    screen.before_fb = crtc.fb_id;
    screen.width = screen.modes[0].hdisplay;
    screen.height = screen.modes[0].vdisplay;
    if (screen.width > SCREEN_MOST)
        return false;
    screen.count = pictures;
    for (int i = 0; i < pictures; i++)
        if (!picture_make(screen.of + i))
            return false;
    return true;
}

/* ---- Drawing ---- */

/* The bezel somebody chose (docs/PICTURE_FRAMES.md), into the black around the picture.
 * RetroArch has the display engine lay it over the game. Here it is part of the picture
 * and costs nothing after the first ones. */
static void around(void)
{
    const struct bird_view v = { screen.x, screen.y, screen.vw, screen.vh, (int)screen.width, (int)screen.height, 1, 1 };
    const size_t pixels = (size_t)screen.width * screen.height;
    if (screen.around && !memcmp(&v, &screen.around_for, sizeof(v)))
        return;
    char folder[64], title[512];
    uint16_t *drawn = malloc(pixels * 2);
    if (!screen.around)
        screen.around = malloc(pixels * 4);
    if (!drawn || !screen.around || !bird_frame_title(play_content, folder, sizeof(folder), title, sizeof(title))) {
        free(drawn);
        free(screen.around);
        screen.around = NULL;
        fit.frame = 0;
        return;
    }
    bird_frame_draw(drawn, screen.width, &v, fit.frame, BIRD_EFFECT_NONE, bird_frame_tint(folder), &(struct bird_box){0});
    for (size_t i = 0; i < pixels; i++) {       /* four bits a colour, already darkened by its alpha */
        const uint32_t c = drawn[i];
        screen.around[i] = ((c >> 12) << 16 | (c >> 8 & 15) << 8 | (c >> 4 & 15)) * 17;
    }
    screen.around_for = v;
    free(drawn);
}

/* RetroArch's video_viewport_get_scaled_aspect2(), counted from the bottom as GL does,
 * so that every pixel lies where it lies there. */
static void shape(unsigned w, unsigned h)
{
    const struct retro_game_geometry *g = &core.av.geometry;
    const float full = (float)screen.width / screen.height;
    float want = screen.ratio > 0 ? (float)screen.ratio : g->aspect_ratio > 0 ? g->aspect_ratio :
                 (float)g->base_width / (g->base_height ? g->base_height : 1);
    if (screen.ratio < 0)
        want = full;
    const int zoomed = screen.zoom.level * 256 + (screen.zoom.right + 8) * 16 + screen.zoom.up + 8;
    if (w == screen.w && h == screen.h && want == screen.aspect && zoomed == screen.zoomed && screen.shape)
        return;
    int x = 0, y = 0, vw = (int)screen.width, vh = (int)screen.height;
    if (fabsf(full - want) < 0.0001f)
        ;
    else if (full > want) {
        float delta = (want / full - 1.0f) / 2.0f + 0.5f;
        x = (int)roundf(vw * (0.5f - delta));
        vw = (int)roundf(2.0f * vw * delta);
    } else {
        float delta = (full / want - 1.0f) / 2.0f + 0.5f;
        y = (int)roundf(vh * (0.5f - delta));
        vh = (int)roundf(2.0f * vh * delta);
    }
    unsigned width = (unsigned)vw, height = (unsigned)vh;
    bird_zoom_place(&screen.zoom, &x, &y, &width, &height, screen.width, screen.height, false);
    y = (int)screen.height - y - (int)height;
    vw = (int)width;
    vh = (int)height;
    /* A console that only changes how fine its picture is leaves the rest of the panel alone. */
    if (!screen.shape || x != screen.x || y != screen.y || vw != screen.vw || vh != screen.vh)
        screen.shape++;
    screen.w = w;
    screen.h = h;
    screen.aspect = want;
    screen.zoomed = zoomed;
    screen.x = x;
    screen.y = y;
    screen.vw = vw;
    screen.vh = vh;
    screen.left = x > 0 ? x : 0;
    screen.top = y > 0 ? y : 0;
    screen.right = x + vw < (int)screen.width ? x + vw : (int)screen.width;
    screen.bottom = y + vh < (int)screen.height ? y + vh : (int)screen.height;
    if (screen.right > screen.left)
        play_row_plan(&screen.row, w, (unsigned)vw, screen.left - x, screen.right - screen.left);
}

static void row_pixels(uint32_t *to, const uint8_t *from, unsigned w, enum retro_pixel_format format)
{
    const uint16_t *s = (const uint16_t *)from;
    if (format == RETRO_PIXEL_FORMAT_XRGB8888)
        memcpy(to, from, w * 4);
    else if (format == RETRO_PIXEL_FORMAT_RGB565)
        for (unsigned i = 0; i < w; i++) {
            uint32_t c = s[i], r = c >> 11, g = c >> 5 & 63, b = c & 31;
            to[i] = (r << 3 | r >> 2) << 16 | (g << 2 | g >> 4) << 8 | (b << 3 | b >> 2);
        }
    else
        for (unsigned i = 0; i < w; i++) {
            uint32_t c = s[i], r = c >> 10 & 31, g = c >> 5 & 31, b = c & 31;
            to[i] = (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2);
        }
}

/* Each row is made in ordinary memory and copied out once for every line it fills: the
 * picture's own memory is slow to read and quick to write in one go. */
static void draw(struct picture *p, const uint8_t *frame, unsigned w, unsigned h, size_t pitch, enum retro_pixel_format format)
{
    static uint32_t line[4096 + 3], row[SCREEN_MOST];
    unsigned last = UINT32_MAX;
    if (!w || !h || w > 4096)
        return;
    shape(w, h);
    if (p->shape != screen.shape) {
        if (fit.frame && !screen.zoom.level)
            around();
        if (fit.frame && !screen.zoom.level)    /* around() had the memory for it */
            for (unsigned y = 0; y < screen.height; y++)
                memcpy(p->map + (size_t)y * screen.pitch, screen.around + (size_t)y * screen.width, screen.width * 4);
        else
            memset(p->map, 0, p->bytes);
        p->shape = screen.shape;
    }
    if (screen.right <= screen.left || screen.bottom <= screen.top)
        return;
    uint8_t *to = p->map + (size_t)screen.top * screen.pitch + screen.left * 4;
    for (int y = screen.top; y < screen.bottom; y++, to += screen.pitch) {
        unsigned from = (unsigned)((2 * (y - screen.y) + 1) * (uint64_t)h / (2 * (unsigned)screen.vh));
        if (from != last) {
            row_pixels(line, frame + from * pitch, w, format);
            play_row_copy(&screen.row, row, line, screen.right - screen.left);
            last = from;
        }
        memcpy(to, row, (size_t)(screen.right - screen.left) * 4);
    }
    if (screen.say_until) {
        if (now_ns(CLOCK_MONOTONIC) > screen.say_until)
            screen.say_until = 0;
        else {
            p->shape = 0;       /* clean next time */
            for (int y = 0; y < screen.say_h; y++)
                memcpy(p->map + (screen.height - 20 - screen.say_h + y) * screen.pitch + 32 * 4,
                       screen_say + y * SAY_W, (size_t)screen.say_w * 4);
        }
    }
}

/* ---- Showing ---- */

static void screen_flip(int which)
{
    struct drm_mode_crtc_page_flip flip = { .crtc_id = screen.crtc, .fb_id = screen.of[which].fb, .flags = DRM_MODE_PAGE_FLIP_EVENT };
    if (screen.set || same_mode(&screen.mode, &screen.before)) {
        if (!drm(DRM_IOCTL_MODE_PAGE_FLIP, &flip)) {
            screen.queued = which;
            screen.set = true;
            bird_pace_sent(&screen.pace);
            return;
        }
    }
    /* A new refresh rate, or a kernel that won't flip from the menu's picture. */
    struct drm_mode_crtc set = { .crtc_id = screen.crtc, .fb_id = screen.of[which].fb, .set_connectors_ptr = PTR(&screen.connector),
                                 .count_connectors = 1, .mode = screen.mode, .mode_valid = 1 };
    if (drm(DRM_IOCTL_MODE_SETCRTC, &set))
        perror("bird-play: display");
    screen.set = true;
    screen.lit = which;
    screen.sequence = 0;
    bird_pace_idle(&screen.pace);
    if (!screen.first_ns)
        screen.first_ns = now_ns(CLOCK_BOOTTIME);
}

/* What the kernel says about pictures on their way. */
static void screen_events(void)
{
    char data[256];
    ssize_t n = read(screen.fd, data, sizeof(data));
    for (ssize_t at = 0; at + (ssize_t)sizeof(struct drm_event) <= n;) {
        struct drm_event_vblank *e = (struct drm_event_vblank *)(data + at);
        if (e->base.length < sizeof(struct drm_event))
            break;
        at += e->base.length;
        if (e->base.type != DRM_EVENT_FLIP_COMPLETE || screen.queued < 0)
            continue;
        screen.lit = screen.queued;
        screen.queued = -1;
        screen.shown++;
        if (!screen.first_ns)
            screen.first_ns = now_ns(CLOCK_BOOTTIME);
        if (screen.sequence && e->sequence - screen.sequence > 1) {
            screen.late += e->sequence - screen.sequence - 1;
            if (play_talks)
                fprintf(stderr, "late picture at %.3f\n", now_ns(CLOCK_BOOTTIME) / 1e9);
        }
        screen.sequence = e->sequence;
        bird_pace_flip(&screen.pace, (e->tv_sec * 1000000LL + e->tv_usec) * 1000);
        bird_pace_shown(&screen.pace, screen.made);
    }
}

static int screen_free(void)
{
    for (int i = 0; i < screen.count; i++)
        if (i != screen.lit && i != screen.queued)
            return i;
    return -1;
}

/* false after a second without a refresh: a display that is off or gone. */
static bool screen_wait(void)
{
    struct pollfd p = { screen.fd, POLLIN, 0 };
    int n = poll(&p, 1, 1000);
    if (n > 0)
        screen_events();
    if (!n) {
        fputs("bird-play: no refresh for a second\n", stderr);
        screen.lit = screen.queued;
        screen.queued = -1;
        screen.set = false;
        screen.before.clock = 0;    /* and so the next one sets the mode */
    }
    return n != 0;
}

/* NULL shows the picture before once more, which keeps the pace. */
static void screen_show(const void *frame, unsigned w, unsigned h, size_t pitch, enum retro_pixel_format format)
{
    int to;
    if (!frame && screen.lit < 0 && screen.queued < 0)
        return;
    if (!frame) {
        to = screen.queued >= 0 ? screen.queued : screen.lit;
    } else {
        while ((to = screen_free()) < 0)
            screen_wait();
        draw(screen.of + to, frame, w, h, pitch, format);
    }
    int64_t made = now_ns(CLOCK_MONOTONIC);
    while (screen.queued >= 0)
        screen_wait();
    screen.made = made;
    screen_flip(to);
}

/* After a picture: until the next one may begin. late lets it begin so late that the
 * slowest recent picture would still be in time: less wait from press to light. */
static void screen_turn(bool late)
{
    if (screen.count < 3 && !late) {
        while (screen.queued >= 0)
            screen_wait();
        return;
    }
    while (screen.queued >= 0 && !bird_pace_ahead(&screen.pace))
        screen_wait();
    /* No measured sound reserve here. Never approve an extra wait. */
    int64_t until = bird_pace_read(&screen.pace, now_ns(CLOCK_MONOTONIC), screen.count < 3 ? 0 : -1, late ? -1 : 0, 0);
    /* Without a picture to wait for ahead of time, the flip is the time. */
    struct timespec t = { until / 1000000000LL, until % 1000000000LL };
    while (until && clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL) == EINTR) {}
}

/* The refresh for this game. The display changes with the next picture. */
static void screen_rate(double fps)
{
    const struct drm_mode_modeinfo *m = mode_for(fps);
    screen.hz = mode_hz(m);
    if (screen.set && !same_mode(m, &screen.mode)) {
        while (screen.queued >= 0)
            screen_wait();
        screen.set = false;
        screen.before.clock = 0;
    }
    screen.mode = *m;
    bird_pace_start(&screen.pace, (int64_t)(1e9 / screen.hz), 1);
}

/* The menu's picture first, then the rest goes with the process. */
static void screen_close(void)
{
    struct drm_mode_crtc set = { .crtc_id = screen.crtc, .fb_id = screen.before_fb, .set_connectors_ptr = PTR(&screen.connector),
                                 .count_connectors = 1, .mode = screen.modes[0], .mode_valid = 1 };
    if (screen.fd < 0)
        return;
    if (screen.lit >= 0 && screen.before_fb)
        drm(DRM_IOCTL_MODE_SETCRTC, &set);
    close(screen.fd);
    screen.fd = -1;
}

/* ---- The in-game menu's panel (docs/GAME_MENU.md): a plane above the game ---- */

static struct { uint32_t plane, fb, handle; } panel;

static uint64_t plane_property(uint32_t plane, const char *name, uint64_t without)
{
    uint32_t ids[64];
    uint64_t values[64];
    struct drm_mode_obj_get_properties all = { .props_ptr = PTR(ids), .prop_values_ptr = PTR(values), .count_props = 64,
                                               .obj_id = plane, .obj_type = DRM_MODE_OBJECT_PLANE };
    if (drm(DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &all) || all.count_props > 64)
        return without;
    for (unsigned i = 0; i < all.count_props; i++) {
        struct drm_mode_get_property p = { .prop_id = ids[i] };
        if (!drm(DRM_IOCTL_MODE_GETPROPERTY, &p) && !strcmp(p.name, name))
            return values[i];
    }
    return without;
}

#ifdef PLAY_GUEST
#define PLANE_PLACE (type == 0)     /* its display has fixed places and doesn't say them */
#else
#define PLANE_PLACE 0
#endif

/* bird_frame_find() of bird-plane-find.h, without the driver library. */
static uint32_t plane_find(void)
{
    uint32_t crtcs[8], planes[32], found = 0;
    uint64_t height = 0, primary = 0;
    struct drm_mode_card_res res = { .count_crtcs = 8, .crtc_id_ptr = PTR(crtcs) };
    struct drm_mode_get_plane_res all = { .plane_id_ptr = PTR(planes), .count_planes = 32 };
    struct drm_set_client_cap cap = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 };
    unsigned bit = 0;
    if (drm(DRM_IOCTL_SET_CLIENT_CAP, &cap) || drm(DRM_IOCTL_MODE_GETRESOURCES, &res) || res.count_crtcs > 8 ||
        drm(DRM_IOCTL_MODE_GETPLANERESOURCES, &all) || all.count_planes > 32)
        return 0;
    for (unsigned i = 0; i < res.count_crtcs; i++)
        if (crtcs[i] == screen.crtc)
            bit = 1u << i;
    for (unsigned i = 0; i < all.count_planes; i++) {
        uint32_t formats[128];
        struct drm_mode_get_plane p = { .plane_id = planes[i], .count_format_types = 128, .format_type_ptr = PTR(formats) };
        bool shows = false;
        if (drm(DRM_IOCTL_MODE_GETPLANE, &p) || p.count_format_types > 128 || !(p.possible_crtcs & bit))
            continue;
        for (unsigned j = 0; j < p.count_format_types; j++)
            shows |= formats[j] == DRM_FORMAT_XRGB8888;
        uint64_t type = plane_property(planes[i], "type", 0), place = plane_property(planes[i], "zpos", PLANE_PLACE);
        if (type == 1)
            primary = place;
        else if (type == 0 && shows && !p.fb_id && place > height) {
            height = place;
            found = planes[i];
        }
    }
    return height > primary ? found : 0;
}

static void panel_close(void)
{
    struct drm_mode_set_plane off = { .plane_id = panel.plane };
    if (panel.plane)
        drm(DRM_IOCTL_MODE_SETPLANE, &off);
    if (panel.fb)
        drm(DRM_IOCTL_MODE_RMFB, &panel.fb);
    if (panel.handle)
        drm(DRM_IOCTL_MODE_DESTROY_DUMB, &(struct drm_mode_destroy_dumb){ .handle = panel.handle });
    memset(&panel, 0, sizeof(panel));
}

/* A panel-sized picture for the menu's program, as a file, or -1. Nothing is seen yet. */
static int panel_open(void)
{
    struct drm_mode_create_dumb dumb = { .width = MENU_PANEL_WIDTH, .height = 480, .bpp = 32 };
#ifdef PLAY_GUEST       /* its display is larger */
    const bool ours = screen.width >= MENU_PANEL_WIDTH && screen.height >= 480;
#else
    const bool ours = screen.width == MENU_PANEL_WIDTH && screen.height == 480;
#endif
    if (!ours || !(panel.plane = plane_find()) || drm(DRM_IOCTL_MODE_CREATE_DUMB, &dumb)) {
        panel.plane = 0;
        return -1;
    }
    panel.handle = dumb.handle;
    struct drm_mode_fb_cmd2 fb = { .width = MENU_PANEL_WIDTH, .height = 480, .pixel_format = DRM_FORMAT_XRGB8888,
                                   .handles = { dumb.handle }, .pitches = { dumb.pitch } };
    struct drm_prime_handle file = { .handle = dumb.handle, .flags = DRM_CLOEXEC | DRM_RDWR };
    if (dumb.pitch == MENU_PANEL_WIDTH * 4 && !drm(DRM_IOCTL_MODE_ADDFB2, &fb)) {
        panel.fb = fb.fb_id;
        if (!drm(DRM_IOCTL_PRIME_HANDLE_TO_FD, &file))
            return file.fd;
    }
    panel_close();
    return -1;
}

static bool panel_show(int x, int y, int w, int h)
{
    struct drm_mode_set_plane at = { .plane_id = panel.plane, .crtc_id = screen.crtc, .fb_id = panel.fb,
        .crtc_x = x, .crtc_y = y, .crtc_w = (uint32_t)w, .crtc_h = (uint32_t)h,
        .src_x = (uint32_t)x << 16, .src_y = (uint32_t)y << 16, .src_w = (uint32_t)w << 16, .src_h = (uint32_t)h << 16 };
    return !drm(DRM_IOCTL_MODE_SETPLANE, &at);
}
#endif
