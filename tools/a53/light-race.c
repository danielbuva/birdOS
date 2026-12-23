// Lab only. Draws a moving picture into the one buffer the panel is reading,
// a set time ahead of its light, and never flips. Step 0 of docs/PLAYING_GAMES.md.
//
//   light-race                            ten minutes, 1.5 ms spare, 11 ms of work
//   light-race --busy 4                   the same with four busy loops
//   light-race --sweep                    the spare time of the middle band
//                                         shrinks from 2 to -1 ms. Press a button
//                                         when the bar breaks
//
// It plays a core that draws 160 lines from top to bottom and needs --work
// milliseconds of processor time for them. Every line's finish is compared
// with the moment the panel lights it. "late" counts lines that lost.
//
// The game's own layer is used when the kernel can scale it (h700-plane.patch),
// else the ordinary one with each line written three times. The menu must be on
// screen, with no game or app running. Any button ends it. The menu's picture
// always comes back. Prints one JSON line. Build and use: README.md.
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include "bird-device-contract.h"
#include "lab-guard.h"

#define W BIRD_DEVICE_FB_WIDTH
#define H BIRD_DEVICE_FB_HEIGHT
#define SCALE 3
#define COLS (W / SCALE)
#define LINES (H / SCALE)
#define MS 1000000ll
#define SAFE (3 * MS)                           /* the sweep's other lines */
#define SWEEP_FROM 20                           /* tenths of a millisecond */
#define SWEEP_TO (-10)
#define SWEEP_FRAMES 120
/* The panel's timing controller. Its debug word is said to hold the line it is
 * on. Only read, and only reported, never used for the timing. */
#define TCON_PAGE 0x06511000
#define TCON_DEBUG 0xfc

/* The kernel's own numbers, in none of its headers for programs. */
enum { OVERLAY, PRIMARY };
#define NEAREST 1

enum { P_FB, P_CRTC, P_SX, P_SY, P_SW, P_SH, P_X, P_Y, P_W, P_H, P_FILTER, P_TYPE, PROPS };
static const char *const prop_names[PROPS] = { "FB_ID", "CRTC_ID", "SRC_X", "SRC_Y", "SRC_W", "SRC_H",
    "CRTC_X", "CRTC_Y", "CRTC_W", "CRTC_H", "SCALING_FILTER", "type" };
struct plane { uint32_t id, prop[PROPS]; uint64_t value[PROPS]; };

static int card = -1, pad = -1, busy;
static uint32_t connector, crtc, crtc_index;
static struct drm_mode_crtc before;             /* the panel as we found it */
static struct plane game, page;                 /* game.id 0: no layer that scales */
static bool plain, sweep;
static double seconds = 600, work_ms = 11, spare_ms = 1.5;
static uint8_t *pixels;
static uint32_t pitch;

/* When the panel is where, in CLOCK_MONOTONIC nanoseconds. */
static double line_ns, period;
static double blank;                            /* the start of blank number 0 */
static uint64_t first_sequence;
static double slack = 1e18, drift;
static unsigned marks;

static int fail(const char *what)
{
    fprintf(stderr, "light-race: %s\n", what);
    return 1;
}

static bool open_panel(void)
{
    static uint32_t ids[16], crtcs[16];
    for (int n = 0; n < 4; n++) {
        char path[32];
        snprintf(path, sizeof(path), "/dev/dri/card%d", n);
        card = open(path, O_RDWR | O_CLOEXEC);
        if (card < 0)
            continue;
        struct drm_mode_card_res res = { .connector_id_ptr = (uintptr_t)ids, .count_connectors = 16,
                                         .crtc_id_ptr = (uintptr_t)crtcs, .count_crtcs = 16 };
        if (!ioctl(card, DRM_IOCTL_MODE_GETRESOURCES, &res) && res.count_connectors <= 16 && res.count_crtcs <= 16)
            for (unsigned i = 0; i < res.count_connectors; i++) {
                struct drm_mode_modeinfo mode;
                struct drm_mode_get_connector c = {
                    .connector_id = ids[i], .modes_ptr = (uintptr_t)&mode, .count_modes = 1 };
                if (ioctl(card, DRM_IOCTL_MODE_GETCONNECTOR, &c) || !c.encoder_id ||
                    (c.connector_type != DRM_MODE_CONNECTOR_DSI && c.connector_type != DRM_MODE_CONNECTOR_DPI))
                    continue;
                struct drm_mode_get_encoder e = { .encoder_id = c.encoder_id };
                if (ioctl(card, DRM_IOCTL_MODE_GETENCODER, &e) || !e.crtc_id)
                    continue;
                connector = ids[i];
                crtc = before.crtc_id = e.crtc_id;
                while (crtc_index < res.count_crtcs && crtcs[crtc_index] != crtc)
                    crtc_index++;
                return !ioctl(card, DRM_IOCTL_MODE_GETCRTC, &before) && before.mode_valid &&
                       before.mode.hdisplay == W && before.mode.vdisplay == H;
            }
        close(card);
        card = -1;
    }
    return false;
}

static void read_plane(struct plane *p, uint32_t id)
{
    uint32_t ids[64];
    uint64_t values[64];
    struct drm_mode_obj_get_properties all = { .props_ptr = (uintptr_t)ids, .prop_values_ptr = (uintptr_t)values,
        .count_props = 64, .obj_id = id, .obj_type = DRM_MODE_OBJECT_PLANE };
    memset(p, 0, sizeof(*p));
    if (ioctl(card, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &all) || all.count_props > 64)
        return;
    p->id = id;
    for (unsigned i = 0; i < all.count_props; i++) {
        struct drm_mode_get_property one = { .prop_id = ids[i] };
        if (ioctl(card, DRM_IOCTL_MODE_GETPROPERTY, &one))
            continue;
        for (int k = 0; k < PROPS; k++)
            if (!strcmp(one.name, prop_names[k])) {
                p->prop[k] = ids[i];
                p->value[k] = values[i];
            }
    }
}

/* The layer that scales, and the one with the menu on it. */
static void find_layers(void)
{
    uint32_t ids[32];
    struct drm_set_client_cap planes = { DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1 }, atomic = { DRM_CLIENT_CAP_ATOMIC, 1 };
    struct drm_mode_get_plane_res res = { .plane_id_ptr = (uintptr_t)ids, .count_planes = 32 };
    if (plain || ioctl(card, DRM_IOCTL_SET_CLIENT_CAP, &planes) || ioctl(card, DRM_IOCTL_SET_CLIENT_CAP, &atomic) ||
        ioctl(card, DRM_IOCTL_MODE_GETPLANERESOURCES, &res) || res.count_planes > 32)
        return;
    for (unsigned i = 0; i < res.count_planes; i++) {
        struct drm_mode_get_plane one = { .plane_id = ids[i] };
        struct plane p;
        if (ioctl(card, DRM_IOCTL_MODE_GETPLANE, &one) || !(one.possible_crtcs >> crtc_index & 1))
            continue;
        read_plane(&p, ids[i]);
        if (p.id && p.prop[P_FILTER] && p.value[P_TYPE] == OVERLAY && !p.value[P_FB])
            game = p;
        if (p.id && p.value[P_TYPE] == PRIMARY && p.value[P_CRTC] == crtc)
            page = p;
    }
    if (!page.id)
        game.id = 0;
}

static int show_page(uint32_t fb)
{
    struct drm_mode_crtc c = { .set_connectors_ptr = (uintptr_t)&connector, .count_connectors = 1,
                               .crtc_id = crtc, .fb_id = fb, .mode_valid = 1, .mode = before.mode };
    return ioctl(card, DRM_IOCTL_MODE_SETCRTC, &c);
}

static bool make_buffer(uint32_t *fb)
{
    uint32_t w = game.id ? COLS : W, h = game.id ? LINES : H;
    struct drm_mode_create_dumb dumb = { .width = w, .height = h, .bpp = game.id ? 16 : 32 };
    if (ioctl(card, DRM_IOCTL_MODE_CREATE_DUMB, &dumb))
        return false;
    struct drm_mode_fb_cmd2 add = { .width = w, .height = h,
        .pixel_format = game.id ? DRM_FORMAT_RGB565 : DRM_FORMAT_XRGB8888,
        .handles = { dumb.handle }, .pitches = { dumb.pitch } };
    struct drm_mode_map_dumb map = { .handle = dumb.handle };
    if (ioctl(card, DRM_IOCTL_MODE_ADDFB2, &add) || ioctl(card, DRM_IOCTL_MODE_MAP_DUMB, &map))
        return false;
    pixels = mmap(NULL, dumb.size, PROT_READ | PROT_WRITE, MAP_SHARED, card, (off_t)map.offset);
    pitch = dumb.pitch;
    *fb = add.fb_id;
    return pixels != MAP_FAILED;
}

/* One update: the game's layer on, the menu's off. */
static int show_game(uint32_t fb)
{
    uint32_t planes[] = { game.id, page.id }, counts[] = { P_TYPE, 2 }, props[P_TYPE + 2];
    uint64_t values[P_TYPE + 2] = { fb, crtc, 0, 0, COLS << 16, LINES << 16, 0, 0, W, H, NEAREST };
    for (int i = 0; i < P_TYPE; i++)
        props[i] = game.prop[i];
    props[P_TYPE] = page.prop[P_FB];
    props[P_TYPE + 1] = page.prop[P_CRTC];
    struct drm_mode_atomic a = { .count_objs = 2, .objs_ptr = (uintptr_t)planes, .count_props_ptr = (uintptr_t)counts,
                                 .props_ptr = (uintptr_t)props, .prop_values_ptr = (uintptr_t)values };
    return ioctl(card, DRM_IOCTL_MODE_ATOMIC, &a);
}

/* The interrupt can be handled late, never early. So of every 64 blanks the
 * earliest one says where the panel really is. */
static void blank_seen(int64_t at, uint64_t sequence)
{
    if (!marks++) {
        blank = (double)at;
        first_sequence = sequence;
        return;
    }
    double off = (double)at - (blank + (double)(sequence - first_sequence) * period);
    slack = off < slack ? off : slack;
    if (slack < 0 || !(marks % 64)) {
        blank += slack;
        if (marks > 256)
            drift += slack;
        slack = 1e18;
    }
}

static bool ask_blank(void)
{
    struct drm_crtc_queue_sequence q = { .crtc_id = crtc, .flags = DRM_CRTC_SEQUENCE_RELATIVE, .sequence = 1 };
    return !ioctl(card, DRM_IOCTL_CRTC_QUEUE_SEQUENCE, &q);
}

/* Takes what has come. A blank asks for the next one. */
static bool take_blanks(int wait_ms)
{
    struct pollfd p = { .fd = card, .events = POLLIN };
    while (poll(&p, 1, wait_ms) > 0) {
        struct drm_event_crtc_sequence e;
        if (read(card, &e, sizeof(e)) != sizeof(e) || e.base.type != DRM_EVENT_CRTC_SEQUENCE)
            return false;
        blank_seen(e.time_ns, e.sequence);
        if (!ask_blank())
            return false;
        if (wait_ms)
            return true;
    }
    return !wait_ms;
}

/* The light reaches a screen row in the refresh that follows a blank. */
static double light(double start, int row)
{
    return start + (before.mode.vtotal - before.mode.vdisplay + row) * line_ns;
}

static int64_t cpu_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return t.tv_sec * 1000000000ll + t.tv_nsec;
}

/* A bar that moves twelve screen pixels a refresh over the whole height, and
 * the spare time in tenths of a millisecond, red below zero. A late line shows
 * as a break in the bar. */
static void draw_line(int y, unsigned frame, int tenths)
{
    static const uint16_t digit[] = { 075557, 026227, 071747, 071717, 055711,
                                      074717, 074757, 071111, 075757, 075717 };
    uint32_t row[COLS], ink = tenths < 0 ? 0xff0000 : 0xffffff, wide[W];
    int bar = (int)(frame * 4 % COLS), value = abs(tenths);
    for (int x = 0; x < COLS; x++)
        row[x] = (x - bar + COLS) % COLS < 20 ? 0xffffff : y % 16 ? 0x202830 : 0x404850;
    if (y >= 8 && y < 28)
        for (int place = 1; place >= 0; place--, value /= 10)
            for (int x = 0; x < 12; x++)
                if (digit[value % 10] >> (14 - (y - 8) / 4 * 3 - x / 4) & 1)
                    row[8 + place * 16 + x] = ink;
    if (game.id) {
        uint16_t small[COLS];
        for (int x = 0; x < COLS; x++)
            small[x] = (uint16_t)(row[x] >> 8 & 0xf800) | (uint16_t)(row[x] >> 5 & 0x7e0) | (uint16_t)(row[x] >> 3 & 31);
        memcpy(pixels + (uint32_t)y * pitch, small, sizeof(small));
    } else {
        for (int x = 0; x < W; x++)
            wide[x] = row[x / SCALE];
        for (int i = 0; i < SCALE; i++)
            memcpy(pixels + (uint32_t)(y * SCALE + i) * pitch, wide, sizeof(wide));
    }
    /* Out of the write buffers, to where the display reads. */
#ifdef __aarch64__
    __asm__ volatile("dsb st" ::: "memory");
#else
    __sync_synchronize();
#endif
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

static int run(void)
{
    static uint32_t spread[3000];               /* time ahead, 10 us a step */
    uint64_t lines = 0, late_lines = 0, early_lines = 0;
    unsigned frames = 0, late_frames = 0, lost = 0, reads = 0;
    double least = 1e18, wake_worst = 0, off_least = 1e18, off_most = -1e18;
    bool pressed = false, ok = true;
    uint32_t fb;

    line_ns = before.mode.htotal * 1e6 / before.mode.clock;
    period = line_ns * before.mode.vtotal;
    if (!make_buffer(&fb))
        return fail("no memory for the picture");
    int tenths = sweep ? SWEEP_FROM : (int)(spare_ms * 10 + (spare_ms < 0 ? -0.5 : 0.5));
    for (int y = 0; y < LINES; y++)
        draw_line(y, 0, tenths);
    if (game.id ? show_game(fb) : show_page(fb))
        return fail("the kernel refused the picture");
    int mem = open("/dev/mem", O_RDONLY | O_SYNC | O_CLOEXEC);
    volatile uint32_t *tcon = mem < 0 ? MAP_FAILED : mmap(NULL, 4096, PROT_READ, MAP_SHARED, mem, TCON_PAGE);
    if (!ask_blank())
        return fail("the kernel gives no blank times");
    while (marks < 128)
        if (!take_blanks(1000))
            return fail("the panel does not refresh");
    if (!start_busy(busy))
        return fail("could not start the busy loops");

    /* A core runs flat out. Its first line decides the start when it is
     * faster than the light, its last one when it is slower. */
    double work = work_ms * MS, scan = H * line_ns;
    double head = work / LINES;
    if (work - scan * (LINES - 1) / LINES > head)
        head = work - scan * (LINES - 1) / LINES;
    double lead = sweep ? SAFE : spare_ms * MS + head;
    uint64_t total = sweep ? (SWEEP_FROM - SWEEP_TO + 1) * SWEEP_FRAMES : (uint64_t)(seconds * 1e9 / period);
    uint64_t next = (uint64_t)(((double)now_ns() - blank) / period) + 3, end = next + total;

    for (; next < end && !pressed; next++) {
        double start = blank + (double)next * period, begin = light(start, 0) - lead;
        if ((double)now_ns() > begin + period) {        /* a whole picture behind */
            lost++;
            continue;
        }
        sleep_until((int64_t)begin);
        double woke = (double)now_ns() - begin;
        wake_worst = woke > wake_worst ? woke : wake_worst;
        if (sweep)
            tenths = SWEEP_FROM - (int)(frames / SWEEP_FRAMES);
        int64_t spent = cpu_ns();
        bool late = false;
        for (int y = 0; y < LINES; y++) {
            double lit = light(start, y * SCALE);
            if (sweep) {
                /* Only a band in the middle runs late. A picture that is late
                 * as a whole would look fine, one refresh old. */
                bool band = y >= LINES / 3 && y < LINES * 2 / 3;
                double due = lit - (band ? tenths * (MS / 10.0) : SAFE);
                if (due - (double)now_ns() > 0.3 * MS)
                    sleep_until((int64_t)(due - 0.2 * MS));
                while ((double)now_ns() < due)
                    ;
            } else
                while (cpu_ns() - spent < (int64_t)(work * (y + 1) / LINES))
                    ;
            draw_line(y, frames, tenths);
            double done = (double)now_ns(), ahead = lit - done;
            lines++;
            least = ahead < least ? ahead : least;
            late_lines += ahead < 0;
            late |= ahead < 0;
            /* The panel still had to show the line this one replaced. */
            early_lines += done < light(start, y * SCALE + SCALE) - period;
            int step = ahead < 0 ? 0 : (int)(ahead / 10000);
            spread[step < 2999 ? step : 2999]++;
            if (y == LINES / 2 && tcon != MAP_FAILED) {
                double expect = ((double)now_ns() - start) / line_ns;
                double off = (tcon[TCON_DEBUG / 4] >> 16 & 0xfff) - expect;
                off -= before.mode.vtotal * (double)(long)(off / before.mode.vtotal + (off < 0 ? -0.5 : 0.5));
                off_least = off < off_least ? off : off_least;
                off_most = off > off_most ? off : off_most;
                reads++;
            }
        }
        late_frames += late;
        frames++;
        ok = take_blanks(0);
        if (!ok)
            break;
        pressed = button_pressed();
    }

    double at[3];                               /* the least 1 in 1000, 1 in 100, half */
    static const double share[3] = { 0.001, 0.01, 0.5 };
    for (int i = 0; i < 3; i++) {
        uint64_t sum = 0;
        int step = 0;
        while (step < 2999 && (sum += spread[step]) <= (uint64_t)((double)lines * share[i]))
            step++;
        at[i] = step / 100.0;
    }
    printf("{\"layer\":\"%s\",\"test\":\"%s\",\"work_ms\":%.2f,\"spare_ms\":%.2f,\"busy\":%d,\"hz\":%.4f,"
           "\"pictures\":%u,\"late_pictures\":%u,\"lost_pictures\":%u,\"lines\":%llu,\"late\":%llu,\"early\":%llu,"
           "\"ahead_ms\":{\"least\":%.3f,\"p0.1\":%.2f,\"p1\":%.2f,\"p50\":%.2f},\"woke_late_ms\":%.3f,"
           "\"drift_ppm\":%.3f,",
           game.id ? "scaled" : "plain", sweep ? "sweep" : "race", work_ms, sweep ? tenths / 10.0 : spare_ms, busy,
           1e9 / period, frames, late_frames, lost, (unsigned long long)lines, (unsigned long long)late_lines,
           (unsigned long long)early_lines, frames ? least / MS : 0, at[0], at[1], at[2], wake_worst / MS,
           frames ? drift / (frames * period) * 1e6 : 0);
    if (reads)
        printf("\"panel_line\":{\"reads\":%u,\"off_least\":%.1f,\"off_most\":%.1f},", reads, off_least, off_most);
    printf("\"end\":\"%s\"", !ok ? "error" : pressed ? "button" : "done");
    fflush(stdout);
    return ok ? 0 : 1;
}

int main(int argc, char **argv)
{
    char fixed_pad[32], name[64] = {0};
    const char *pad_path = fixed_pad;
    snprintf(fixed_pad, sizeof(fixed_pad), "/dev/input/event%u", BIRD_DEVICE_INPUT_PREFERRED_EVENT);
    for (int i = 1; i < argc; i++) {
        bool ok = true;
        if (!strcmp(argv[i], "--sweep")) { sweep = true; continue; }
        if (!strcmp(argv[i], "--plain")) { plain = true; continue; }
        const char *option = argv[i], *value = i + 1 < argc ? argv[++i] : "";
        if (!strcmp(option, "--seconds")) ok = (seconds = atof(value)) >= 0.1 && seconds <= 1800;
        else if (!strcmp(option, "--work")) ok = (work_ms = atof(value)) > 0 && work_ms <= 15.5;
        else if (!strcmp(option, "--spare")) ok = *value && (spare_ms = atof(value)) >= -2 && spare_ms <= 5;
        else if (!strcmp(option, "--busy")) ok = *value && (busy = atoi(value)) >= 0 && busy <= 8;
        else if (!strcmp(option, "--pad")) ok = *(pad_path = value) != 0;
        else ok = false;
        if (!ok)
            return fail("usage: light-race [--sweep] [--plain] [--seconds N] [--work MS] [--spare MS] [--busy N] [--pad DEVICE]"), 2;
    }
    pad = open(pad_path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (pad < 0 || ioctl(pad, EVIOCGNAME(sizeof(name) - 1), name) < 0 || strcmp(name, BIRD_DEVICE_INPUT_NAME))
        return fail("the built-in buttons are not there, so nobody could stop it");
    if (!open_panel())
        return fail("the built-in panel is not showing a picture");
    if (ioctl(card, DRM_IOCTL_SET_MASTER, 0))
        return fail("another program has the screen. Go back to the menu first");
    if (ioctl(pad, EVIOCGRAB, 1)) {
        ioctl(card, DRM_IOCTL_DROP_MASTER, 0);
        return fail("another program has the buttons");
    }
    find_layers();

    double length = sweep ? (SWEEP_FROM - SWEEP_TO + 1) * SWEEP_FRAMES / 50.0 : seconds;
    const char *stopped = guarded(run, length * 1.01 + 8);

    /* The menu's page first, then the game's layer off, so nothing is dark in between. */
    int back = -1;
    for (int i = 0; back && i < 50; i++) {
        if (i)
            sleep_until(now_ns() + 20 * MS);
        back = show_page(before.fb_id);
    }
    if (game.id) {
        struct drm_mode_set_plane off = { .plane_id = game.id };
        back |= ioctl(card, DRM_IOCTL_MODE_SETPLANE, &off);
    }
    struct drm_mode_crtc after = { .crtc_id = crtc };
    bool restored = !back && !ioctl(card, DRM_IOCTL_MODE_GETCRTC, &after) && after.fb_id == before.fb_id;
    ioctl(card, DRM_IOCTL_DROP_MASTER, 0);
    ioctl(pad, EVIOCGRAB, 0);
    if (stopped)
        printf("\n{\"stopped\":\"%s\",\"restored\":%s}\n", stopped, restored ? "true" : "false");
    else
        printf(",\"restored\":%s}\n", restored ? "true" : "false");
    if (!restored)
        fail("the menu's picture did not come back. Restart the handheld");
    return !stopped && restored ? 0 : 1;
}
