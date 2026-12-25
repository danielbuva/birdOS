// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only. Plays a game with a core that hands over its rows (patches/),
 * against the panel's own clock, and works out what a screen drawn just ahead
 * of the light would have shown. It draws nothing: the menu stays on screen and
 * the unit is as it was when this ends. docs/AHEAD_OF_LIGHT.md.
 *
 *   core-race CORE GAME                    ten minutes against the panel
 *   core-race CORE GAME --busy 4           the same with four busy loops
 *   core-race CORE GAME --panel model      on a computer: a panel made from the clock
 *
 * Each frame starts just early enough: the slowest of the last 17 seconds plus
 * --allow before the panel reads the first row. ahead-screen.h then decides as
 * a player would. With --screen there is a pretend screen as well: pictures
 * that a pretend light reads row by row at the panel's times. Every refresh it
 * read is compared with the core's finished pictures: its frame's picture if
 * the frame went on screen, else the last picture that did. Anything else is a
 * mix of two pictures, and must be one that the rules counted.
 *
 * --commit flip|copy  how a frame goes on screen: its rows are in a second picture
 *                     and the panel is told to read that one from the next blank
 *                     (flip), or they are written into the one picture the panel
 *                     reads (copy). ahead-screen.h says what each can promise.
 * --decide last|soon|MS  a frame goes on screen at the last moment only (last), as
 *                     soon as it has its rows (soon), or before the last moment only
 *                     with a lead of MS on the light (8: what ahead-screen.h calls far)
 * --seconds N (600)   --reach MS (4)   --allow MS (1.5)   --guard MS (0.2)
 * --edge MS           (flip: the blank and 0.3, copy: 0.4)  --ask MS (0.05): what
 *                     asking for a flip takes
 * --near MS (0.1)     --press N (13)   --strip N (0)
 * --cpus MASK (hex)   the processors to stay on
 * --stall MS/N        a stall of MS in every Nth frame, at a row that moves
 * --drag K            the core takes K times as long (a computer is no A53)
 * --options k=v,...   core options
 * Prints one JSON line. Build and use: README.md. */
#define _GNU_SOURCE
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <fcntl.h>
#include <poll.h>
#include <sched.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include "../lab-guard.h"
#include "ahead-core.h"
#include "ahead-screen.h"

#define MS 1000000ll
#define LEAD (1500000ll)                        /* late reading's spare before its flip (bird-pace.h) */
#define EARLY (100000ll)                        /* a call this long before the last moment may decide */
#define WARM 120                                /* frames before the head start is believed */
/* The panel's timing controller. Its debug word is said to hold the line it is
 * on. Only read, and only reported, as lines away from where the clock puts the
 * panel when lines are counted from the start of the blank. A counter that starts
 * at the sync pulse instead reads the front porch less: then the blank begins
 * where the interrupt says, which is what top_of() relies on. */
#define TCON_PAGE 0x06511000
#define TCON_DEBUG 0xfc
/* The RG34XX-SP's mode, for a panel made from the clock. */
#define MODEL_HTOTAL 813
#define MODEL_VTOTAL 533
#define MODEL_VDISPLAY 480
#define MODEL_KHZ 26000

enum { ROWS = 512, ROW_BYTES = 2048, SLOTS = 8 };

static int card = -1, busy;
static uint32_t crtc;
static struct drm_mode_modeinfo mode;
static bool model, screen_on, soon, flip = true;
static double seconds = 600;
static int64_t reach = 4 * MS, allow = 1500000, edge, guard = 200000, near = 100000, ask = 50000, stall_ns;
static int64_t far = 8 * MS;                    /* before the last moment: only with this lead. 0: never */
static unsigned strip, stall_every;
static double drag_by = 1;
static int64_t drag_from;
static const char *core_path, *game_path;
static uint64_t cpus;

/* When the panel is where, in CLOCK_MONOTONIC nanoseconds (as light-race.c). */
static double line_ns, period;
static double blank;                            /* the start of blank number 0 */
static uint64_t first_sequence;
static double slack = 1e18, drift;
static unsigned marks;

/* The frame in flight. */
static struct ahead_plan plan;
static struct ahead_frame frame;
static uint8_t (*held)[ROW_BYTES];              /* rows the core handed over */
static uint16_t held_width[ROWS];
static unsigned pictures_in_run, stall_row;
static bool stall_due, reshaped, too_large;
static int64_t picture_at, picture_cpu;
static unsigned picture_rows;                   /* of the last finished picture */
static uint64_t refresh;                        /* the refresh this frame aims for */

/* The pretend screen. */
struct picture {
    uint8_t rows[ROWS][ROW_BYTES];
    uint16_t width[ROWS];
};
struct slot {
    uint64_t n;                                 /* the refresh */
    bool used, lit_done, run_done, went_on, counted_bad, judged;
    struct picture *lit, *final;                /* what the light read, and the picture of the frame that aimed here */
};
static struct picture *scanned[2];              /* what the panel can read: one picture with a copy, two with a flip */
static struct picture *on_screen;               /* the last picture that went on, as the light should see it */
static struct picture *late_final;              /* one that the panel takes a refresh late */
static bool on_screen_known, late_due;
static uint64_t late_n;
/* With a flip. The panel: the picture it reads, one it was told to read next,
 * and the blank it takes that one at. The player: what it knows of that, and
 * the picture this frame draws into. */
static int front, flip_to = -1, reads, coming = -1, mine;
static uint64_t flip_n, coming_n;
static unsigned in_mine;                        /* rows of this frame that are in its picture */
static bool late_flip, late_mix;
static uint64_t late_flips, flip_faults;
static struct slot slots[SLOTS];
static uint64_t beam_n, beam_first;
static unsigned beam_row, screen_rows;
static bool beam_live;
static uint64_t shown_new, shown_old, shown_mixed, shown_counted, mixed_unexplained, shown_unjudged;

static int fail(const char *what)
{
    fprintf(stderr, "core-race: %s\n", what);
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
                struct drm_mode_modeinfo first;
                struct drm_mode_get_connector c = {
                    .connector_id = ids[i], .modes_ptr = (uintptr_t)&first, .count_modes = 1 };
                if (ioctl(card, DRM_IOCTL_MODE_GETCONNECTOR, &c) || !c.encoder_id ||
                    (c.connector_type != DRM_MODE_CONNECTOR_DSI && c.connector_type != DRM_MODE_CONNECTOR_DPI))
                    continue;
                struct drm_mode_get_encoder e = { .encoder_id = c.encoder_id };
                if (ioctl(card, DRM_IOCTL_MODE_GETENCODER, &e) || !e.crtc_id)
                    continue;
                struct drm_mode_crtc lit = { .crtc_id = e.crtc_id };
                if (ioctl(card, DRM_IOCTL_MODE_GETCRTC, &lit) || !lit.mode_valid)
                    continue;
                crtc = e.crtc_id;
                mode = lit.mode;
                return true;
            }
        close(card);
        card = -1;
    }
    return false;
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
    if (model)
        return true;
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

static int64_t blank_at(uint64_t n)
{
    return (int64_t)(blank + (double)n * period);
}

/* The panel reads the first row of the refresh that follows blank number n. */
static int64_t top_of(uint64_t n)
{
    return (int64_t)(blank + (double)n * period + (mode.vtotal - mode.vdisplay) * line_ns);
}

static int64_t cpu_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return t.tv_sec * 1000000000ll + t.tv_nsec;
}

static struct slot *slot_of(uint64_t n)
{
    struct slot *s = &slots[n % SLOTS];
    if (s->used && s->n == n)
        return s;
    shown_unjudged += s->used && s->lit_done && !s->judged;
    if (!s->lit) {
        s->lit = calloc(1, sizeof(*s->lit));
        s->final = calloc(1, sizeof(*s->final));
    }
    s->n = n;
    s->used = true;
    s->lit_done = s->run_done = s->went_on = s->counted_bad = s->judged = false;
    return s;
}

static bool same_row(const struct picture *lit, const struct picture *want, unsigned row)
{
    unsigned n = core_pixel_bytes(), have = lit->width[row], width = want->width[row];
    const uint8_t *a = lit->rows[row], *b = want->rows[row];
    if (have == width)
        return !memcmp(a, b, (size_t)width * n);
    if (have * 2 != width)
        return false;
    for (unsigned x = 0; x < have; x++)            /* handed over at half the width */
        if (memcmp(a + x * n, b + 2 * x * n, n) || memcmp(a + x * n, b + (2 * x + 1) * n, n))
            return false;
    return true;
}

/* A refresh the light has read through, and the frame that aimed at it is over.
 * It should have shown that frame's picture if the frame went on screen, and
 * else the last picture that did. Anything else is rows of two pictures, and
 * the rules must have counted it. */
static void judge(struct slot *s)
{
    if (s->judged || !s->lit_done || !s->run_done)
        return;
    s->judged = true;
    if (late_due && late_n <= s->n) {           /* a flip that came too late for its refresh is taken at this one */
        memcpy(on_screen, late_final, sizeof(*on_screen));
        on_screen_known = true;
        late_due = false;
    }
    shown_counted += s->counted_bad;
    const struct picture *want = s->went_on ? s->final : on_screen;
    bool right = s->went_on || on_screen_known;
    for (unsigned row = 0; right && row < screen_rows; row++)
        right = same_row(s->lit, want, row);
    if (right && s->went_on)
        shown_new++;
    else if (right)
        shown_old++;
    else if (s->went_on || on_screen_known) {
        shown_mixed++;
        mixed_unexplained += !s->counted_bad;
    }
    if (s->went_on) {
        memcpy(on_screen, s->final, sizeof(*on_screen));
        on_screen_known = true;
    }
}

/* The frame that aimed at refresh n is over, or was never played. */
static void frame_over(uint64_t n, bool went_on, bool bad)
{
    if (!screen_on || !beam_live || n < beam_first)
        return;
    struct slot *s = slot_of(n);
    s->went_on = went_on;
    s->counted_bad |= bad;
    s->run_done = true;
    judge(s);
}

/* The pretend light reads every row whose time has come. */
static void beam_to(int64_t now)
{
    if (!screen_on || !beam_live)
        return;
    for (;;) {
        int64_t at = top_of(beam_n) + (int64_t)(mode.vdisplay * line_ns) * beam_row / screen_rows;
        if (at > now)
            return;
        struct slot *s = slot_of(beam_n);
        if (!beam_row && flip_to >= 0 && flip_n <= beam_n) {
            front = flip_to;                    /* taken in the blank before this refresh */
            flip_to = -1;
        }
        memcpy(s->lit->rows[beam_row], scanned[front]->rows[beam_row], ROW_BYTES);
        s->lit->width[beam_row] = scanned[front]->width[beam_row];
        if (++beam_row == screen_rows) {
            beam_row = 0;
            s->lit_done = true;
            judge(s);
            beam_n++;
        }
    }
}

/* A computer is several times faster than the handheld. With --drag K the core
 * takes K times as long from one call to the next, in the same proportions. */
static void drag(void)
{
    if (drag_by <= 1)
        return;
    int64_t now = now_ns(), until = now + (int64_t)((double)(now - drag_from) * (drag_by - 1));
    while (now_ns() < until)
        ;
    drag_from = now_ns();
}

/* Rows from..end-1 go on the screen, each from `pixels` or, without it, from the
 * rows kept back. The clock is read after every row, so a late one is counted. */
static void put_rows(unsigned from, unsigned end, const uint8_t *pixels, unsigned width, size_t pitch)
{
    struct picture *to = scanned[mine];
    for (unsigned row = from; row < end && row < ROWS; row++) {
        unsigned wide = pixels ? width : held_width[row];
        if (screen_on)
            beam_to(now_ns());
        memcpy(to->rows[row], pixels ? pixels + row * pitch : held[row], (size_t)wide * core_pixel_bytes());
        to->width[row] = (uint16_t)wide;
        ahead_wrote(&frame, &plan, row, row + 1, now_ns());
    }
    if (end > in_mine)
        in_mine = end;
}

/* With a flip: rows of this frame go into its own picture, which the panel does
 * not read. Only a frame whose flip came too late for its refresh can write
 * into one that the panel has taken meanwhile: then what shows is not one
 * picture, and the frame after is told. */
static void stash_rows(unsigned end, const uint8_t *pixels, unsigned width, size_t pitch)
{
    struct picture *to = scanned[mine];
    for (; in_mine < end && in_mine < ROWS; in_mine++) {
        unsigned wide = pixels ? width : held_width[in_mine];
        if (screen_on) {
            int64_t now = now_ns();
            beam_to(now);
            if ((flip_to >= 0 && blank_at(flip_n) <= now ? flip_to : front) == mine) {
                flip_faults += !late_flip;
                late_mix = true;
            }
        }
        memcpy(to->rows[in_mine], pixels ? pixels + in_mine * pitch : held[in_mine], (size_t)wide * core_pixel_bytes());
        to->width[in_mine] = (uint16_t)wide;
    }
}

/* With a flip: the frame goes on screen by saying so. The panel takes it at
 * the first blank that begins after that. If that is not the blank before this
 * frame's refresh, a stall came between the rules' yes and here: the picture
 * shows a refresh late, whole, and the frame after it has no picture to draw
 * into. Nothing is drawn here: a real player learns which blank it was from the
 * flip's event, long before its next frame begins. */
static void ask_flip(void)
{
    int64_t until = now_ns() + ask;
    while (now_ns() < until)
        ;
    int64_t now = now_ns();
    if (screen_on)
        beam_to(now);
    double blanks = ((double)now - blank) / period;
    uint64_t n = blanks <= 0 ? 0 : (uint64_t)blanks;
    while (blank_at(n) < now)
        n++;
    flip_faults += coming >= 0;
    coming = mine;
    coming_n = n;
    if (screen_on) {
        flip_to = mine;
        flip_n = n;
    }
    if (n > refresh) {
        ahead_skip(&frame);
        late_flip = true;
    } else
        ahead_wrote(&frame, &plan, 0, frame.shown, now);
}

/* Does what the rules said with the rows up to `end`: from `pixels`, the
 * finished picture, or else from the rows kept back. */
static void act(enum ahead_do what, unsigned end, const uint8_t *pixels, unsigned width, size_t pitch)
{
    if (!flip) {
        if (what == AHEAD_SHOW)
            put_rows(0, end, pixels, width, pitch);
        else if (what == AHEAD_WRITE)
            put_rows(frame.from, end, pixels, width, pitch);
        return;
    }
    switch (what) {
    case AHEAD_SHOW:
        if (pixels && frame.broken)
            in_mine = 0;                        /* rows the core took back are not the picture */
        stash_rows(end, pixels, width, pitch);
        ask_flip();
        break;
    case AHEAD_WRITE:
        put_rows(frame.from, end, pixels, width, pitch);
        break;
    case AHEAD_KEEP:
        if (frame.state == AHEAD_OPEN && !frame.broken)
            stash_rows(end, pixels, width, pitch);
        else if (late_flip && pixels) {         /* it will be shown a refresh late: all of it */
            in_mine = 0;
            stash_rows(end, pixels, width, pitch);
        }
        break;
    default:
        break;
    }
}

static void on_rows(unsigned first, unsigned count, const void *pixels, unsigned width, size_t pitch)
{
    drag();
    if (stall_due && first >= stall_row) {
        stall_due = false;
        sleep_until(now_ns() + stall_ns);
    }
    if (!pictures_in_run && !count)             /* (rows of the picture after this one are not looked at) */
        ahead_void(&frame);
    else if (!pictures_in_run && ((size_t)width * core_pixel_bytes() > ROW_BYTES || first + count > ROWS)) {
        too_large = true;
        ahead_void(&frame);
    } else if (!pictures_in_run) {
        for (unsigned i = 0; i < count; i++) {
            memcpy(held[first + i], (const uint8_t *)pixels + i * pitch, (size_t)width * core_pixel_bytes());
            held_width[first + i] = (uint16_t)width;
        }
        enum ahead_do what = ahead_rows(&frame, &plan, first, count, now_ns());
        act(what, frame.drawn, NULL, 0, 0);
    }
    drag_from = now_ns();                       /* what was done in here is not the core's time */
}

static void on_picture(const void *data, unsigned width, unsigned height, size_t pitch)
{
    drag();
    int64_t now = now_ns();
    if (!data || pictures_in_run++)
        return;
    picture_at = now;
    picture_cpu = cpu_ns();
    if (!height || height > ROWS || (size_t)width * core_pixel_bytes() > ROW_BYTES) {
        too_large = true;
        ahead_void(&frame);
        return;
    }
    bool changed = height != plan.rows;
    picture_rows = height;
    if (changed) {                              /* a new shape starts with the next frame */
        reshaped = true;
        ahead_void(&frame);
        return;
    }
    struct slot *s = screen_on && beam_live && refresh >= beam_first ? slot_of(refresh) : NULL;
    for (unsigned row = 0; s && row < height; row++) {
        memcpy(s->final->rows[row], (const uint8_t *)data + row * pitch, (size_t)width * core_pixel_bytes());
        s->final->width[row] = (uint16_t)width;
    }
    enum ahead_do what = ahead_picture(&frame, &plan, now);
    while (what == AHEAD_WAIT) {                /* finished before the light left the picture before it */
        sleep_until(ahead_free(&plan));
        what = ahead_whole(&frame, &plan, now_ns());
    }
    act(what, height, data, width, pitch);
    drag_from = now_ns();
}

static void sound_one(int16_t left, int16_t right)
{
    (void)left, (void)right;
}

static size_t sound_batch(const int16_t *data, size_t frames)
{
    (void)data;
    return frames;
}

static int by_value(const void *a, const void *b)
{
    int32_t x = *(const int32_t *)a, y = *(const int32_t *)b;
    return (x > y) - (x < y);
}

static double middle(const int32_t *sorted, unsigned count)
{
    return count ? sorted[count / 2] / 1000.0 : 0;
}

/* Least, 1 in 1000, 1 in 100, half, 99 in 100, most: in ms from microseconds. */
static void spread(const char *name, int32_t *values, unsigned count)
{
    static const double share[] = { 0.001, 0.01, 0.5, 0.99 };
    qsort(values, count, sizeof(*values), by_value);
    printf("\"%s\":{\"n\":%u,\"least\":%.3f", name, count, count ? values[0] / 1000.0 : 0);
    for (int i = 0; i < 4; i++)
        printf(",\"p%g\":%.3f", share[i] * 100, count ? values[(unsigned)(share[i] * (count - 1))] / 1000.0 : 0);
    printf(",\"most\":%.3f},", count ? values[count - 1] / 1000.0 : 0);
}

/* What the small player does to every picture today (draw() in
 * apps/player/play-screen.h): each row turned into the panel's pixels,
 * stretched, and written once for every line it fills. Timed here with the last
 * rows the core handed over, into ordinary memory, so nothing is seen. Late
 * reading pays all of it before its flip. A picture drawn ahead pays before it
 * goes on screen only the share of the rows it needs by then. */
static bool size_cost(unsigned rows, double *usual_ms, double *most_ms, unsigned *wide, unsigned *high)
{
    enum { TIMES = 64, MOST = 1920 };
    static uint32_t line[ROW_BYTES / 2], row[MOST];
    static uint16_t column[MOST];
    unsigned w = 0, panel_w = mode.hdisplay ? mode.hdisplay : 720, panel_h = mode.vdisplay;
    for (unsigned i = 0; i < rows && !w; i++)
        w = held_width[i];
    if (!w || !rows || !panel_h || panel_w > MOST)
        return false;
    double aspect = core.av.geometry.aspect_ratio > 0 ? core.av.geometry.aspect_ratio : (double)w / rows;
    unsigned vw = (unsigned)(panel_h * aspect + 0.5), vh = panel_h;
    if (vw > panel_w) {
        vw = panel_w;
        vh = (unsigned)(panel_w / aspect + 0.5);
    }
    if (!vw || !vh || vh > panel_h)
        return false;
    uint32_t *to = malloc((size_t)panel_w * panel_h * 4);
    if (!to)
        return false;
    memset(to, 0, (size_t)panel_w * panel_h * 4);
    for (unsigned x = 0; x < vw; x++)
        column[x] = (uint16_t)((2 * x + 1) * (uint64_t)w / (2 * vw));
    int32_t took[TIMES];
    for (int n = 0; n < TIMES; n++) {
        int64_t from_ns = now_ns();
        unsigned last = UINT32_MAX;
        for (unsigned y = 0; y < vh; y++) {
            unsigned from = (unsigned)((2 * y + 1) * (uint64_t)rows / (2 * vh));
            if (from != last) {
                const uint16_t *pixels = (const uint16_t *)held[from];
                if (core.format == RETRO_PIXEL_FORMAT_XRGB8888)
                    memcpy(line, held[from], (size_t)w * 4);
                else if (core.format == RETRO_PIXEL_FORMAT_RGB565)
                    for (unsigned i = 0; i < w; i++) {
                        uint32_t c = pixels[i], r = c >> 11, g = c >> 5 & 63, b = c & 31;
                        line[i] = (r << 3 | r >> 2) << 16 | (g << 2 | g >> 4) << 8 | (b << 3 | b >> 2);
                    }
                else
                    for (unsigned i = 0; i < w; i++) {
                        uint32_t c = pixels[i], r = c >> 10 & 31, g = c >> 5 & 31, b = c & 31;
                        line[i] = (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2);
                    }
                for (unsigned x = 0; x < vw; x++)
                    row[x] = line[column[x]];
                last = from;
            }
            memcpy(to + (size_t)y * panel_w + (panel_w - vw) / 2, row, (size_t)vw * 4);
        }
        __asm__ volatile("" : : "r"(to) : "memory");    /* the writes are the work: keep them */
        took[n] = (int32_t)((now_ns() - from_ns) / 1000);
    }
    free(to);
    qsort(took, TIMES, sizeof(*took), by_value);
    *usual_ms = took[TIMES / 2] / 1000.0;
    *most_ms = took[TIMES - 1] / 1000.0;
    *wide = vw;
    *high = vh;
    return true;
}

static uint32_t khz_now(void)
{
    char text[32] = {0};
    int f = open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", O_RDONLY | O_CLOEXEC);
    if (f < 0)
        return 0;
    ssize_t n = read(f, text, sizeof(text) - 1);
    close(f);
    return n > 0 ? (uint32_t)atoi(text) : 0;
}

static int run(void)
{
    if (cpus) {
        cpu_set_t set;
        CPU_ZERO(&set);
        for (int i = 0; i < 64; i++)
            if (cpus >> i & 1)
                CPU_SET(i, &set);
        if (sched_setaffinity(0, sizeof(set), &set))
            return fail("can't stay on those processors");
    }
    held = calloc(ROWS, ROW_BYTES);
    scanned[0] = calloc(1, sizeof(*scanned[0]));
    scanned[1] = flip ? calloc(1, sizeof(*scanned[1])) : scanned[0];
    on_screen = screen_on ? calloc(1, sizeof(*on_screen)) : NULL;
    late_final = screen_on && flip ? calloc(1, sizeof(*late_final)) : NULL;
    const char *wrong = core_load(core_path, game_path, strip, on_picture, sound_one, sound_batch);
    if (wrong || !held || !scanned[0] || !scanned[1] || (screen_on && !on_screen) || (screen_on && flip && !late_final))
        return fail(wrong ? wrong : "no memory");
    if (!core.set_line)
        return fail("this core does not hand over rows (patches/)");

    line_ns = mode.htotal * 1e6 / mode.clock;
    period = line_ns * mode.vtotal;
    int mem = model ? -1 : open("/dev/mem", O_RDONLY | O_SYNC | O_CLOEXEC);
    volatile uint32_t *tcon = mem < 0 ? MAP_FAILED : mmap(NULL, 4096, PROT_READ, MAP_SHARED, mem, TCON_PAGE);
    if (model)
        blank = (double)now_ns();
    else {
        if (!ask_blank())
            return fail("the kernel gives no blank times");
        while (marks < 128)
            if (!take_blanks(1000))
                return fail("the panel does not refresh");
    }
    if (!start_busy(busy))
        return fail("could not start the busy loops");

    uint64_t total = (uint64_t)(seconds * 1e9 / period);
    enum { HEAD, NEED, LATE, GAIN, COST, LEAST, CHASE, GAP, WOKE, HELD, LISTS };
    static const char *const names[LISTS] = { "head_ms", "need_ms", "late_reading_ms", "gain_ms", "picture_ms",
                                              "least_ms", "chase_ms", "call_gap_ms", "woke_late_ms", "held_ms" };
    static const int64_t held_marks[] = { 300000, 1000000, 2000000, 4000000 };
    uint64_t held_over[4] = {0};
    int32_t *list[LISTS];
    unsigned count[LISTS] = {0};
    for (int i = 0; i < LISTS; i++)
        if (!(list[i] = calloc(total + 1, sizeof(int32_t))))
            return fail("no memory");
    struct ahead_memory needs = {0}, pictures = {0}, gaps = {0};
    uint64_t frames = 0, on = 0, on_whole = 0, off_late = 0, off_short = 0, torn = 0, caught = 0, spoiled = 0,
             shapes = 0, quiet = 0, lost = 0, line_reads = 0, late_waits = 0, ready_waits = 0, skipped = 0;
    double off_least = 1e18, off_most = -1e18;
    int64_t between = (int64_t)((mode.vtotal - mode.vdisplay) * line_ns);
    uint32_t khz_first = khz_now(), seed = 12345;
    bool ok = true, mixed = false;

    picture_rows = core.av.geometry.base_height;
    core.set_line(on_rows);
    uint64_t next = (uint64_t)(((double)now_ns() - blank) / period) + 3, end = next + total;
    for (; ok && !too_large && next < end; next++, core_frame++) {
        ok = take_blanks(0);
        int64_t top = top_of(next);
        int64_t head = frames < WARM ? (int64_t)period / 2 : ahead_slowest(&needs) + allow;
        if (head > (int64_t)period - MS)
            head = (int64_t)period - MS;
        int64_t begin = top - head;
        if (now_ns() > begin + (int64_t)period) {   /* a whole picture behind: this one is not played */
            beam_to(now_ns());
            frame_over(next, false, mixed);
            lost++;
            continue;
        }
        /* A frame goes on screen in a call of its core, so the calls must not be
         * further apart than the time there is to decide in. */
        int64_t early = ahead_slowest(&gaps) + 50000 - (flip ? 0 : edge - guard);
        refresh = next;
        beam_to(now_ns());
        sleep_until(begin);
        if (screen_on && (!beam_live || screen_rows != picture_rows)) {
            screen_rows = picture_rows;             /* the light starts over on a new shape */
            beam_n = beam_first = next + 1;
            beam_row = 0;
            beam_live = screen_rows && screen_rows <= ROWS;
            on_screen_known = mixed = late_due = false;
            front = reads = 0;
            flip_to = coming = -1;
        }
        plan = (struct ahead_plan){ .began = now_ns(), .top = top, .active = (int64_t)(mode.vdisplay * line_ns),
                                    .blank = between, .edge = edge,
                                    .early = soon ? (flip ? (int64_t)period : between) : early > EARLY ? early : EARLY,
                                    .far = soon ? 0 : far, .reach = reach, .guard = guard,
                                    .near = near,
                                    .rows = picture_rows ? picture_rows : 1, .flip = flip };
        ahead_begin(&frame, mixed);
        bool skip = false;
        if (flip) {
            if (coming >= 0 && plan.began >= blank_at(coming_n)) {
                reads = coming;                 /* the panel has taken it */
                coming = -1;
            }
            skip = coming >= 0;                 /* the picture that is not read is on its way to the panel */
            mine = !reads;
            if (skip)
                ahead_skip(&frame);
        }
        in_mine = 0;
        late_flip = late_mix = false;
        pictures_in_run = 0;
        reshaped = false;
        int64_t cpu_began = cpu_ns();
        drag_from = now_ns();
        if (stall_every && frames % stall_every == stall_every - 1) {
            seed = seed * 1664525u + 1013904223u;
            stall_row = (seed >> 8) % (plan.rows + plan.rows / 4) % plan.rows;
            stall_due = true;
        }
        if (tcon != MAP_FAILED) {
            double expect = ((double)now_ns() - (blank + (double)next * period)) / line_ns;
            double off = (tcon[TCON_DEBUG / 4] >> 16 & 0xfff) - expect;
            off -= mode.vtotal * (double)(long)(off / mode.vtotal + (off < 0 ? -0.5 : 0.5));
            off_least = off < off_least ? off : off_least;
            off_most = off > off_most ? off : off_most;
            line_reads++;
        }
        core.run();
        stall_due = false;
        bool picture = pictures_in_run != 0 && !reshaped;
        /* Late reading starts a frame its slowest picture and LEAD before the
         * flip. Woken as late as this one and as slow, it would have missed it. */
        int64_t late_head = ahead_slowest(&pictures) + LEAD;
        if (late_head > (int64_t)period)        /* it cannot start before the picture before is shown */
            late_head = (int64_t)period;
        bool late_too = picture && picture_at - begin > late_head;
        mixed = ahead_end(&frame, picture);
        if (late_flip) {                        /* the panel shows this frame's picture a refresh late */
            late_flips++;
            struct slot *own = screen_on && beam_live && next >= beam_first ? slot_of(next) : NULL;
            if (late_mix || !picture)
                mixed = true;                   /* and it is not one picture */
            else if (own) {
                flip_faults += late_due;
                memcpy(late_final, own->final, sizeof(*late_final));
                late_n = coming_n;
                late_due = true;
            }
        }
        beam_to(now_ns());
        for (unsigned i = 1; screen_on && beam_live && i < frame.hit && i < SLOTS - 2; i++)
            if (next + i >= beam_first)             /* so late that later refreshes read old rows too */
                slot_of(next + i)->counted_bad = true;
        frame_over(next, frame.state == AHEAD_ON && picture, frame.caught || frame.spoiled);
        if (pictures_in_run && !reshaped) {
            ahead_learn(&needs, frame.need);
            ahead_learn(&pictures, picture_at - plan.began);
            ahead_learn(&gaps, frame.gap);
        }
        if (++frames <= WARM)
            continue;
        late_waits += late_too;
        torn += frame.hit;
        caught += frame.caught;
        spoiled += frame.spoiled;
        quiet += !pictures_in_run;
        shapes += reshaped;
        if (!pictures_in_run || reshaped)
            continue;
        int64_t late = late_head + between;
        int64_t held_for = picture_at - plan.began - (picture_cpu - cpu_began);
        list[HELD][count[HELD]++] = (int32_t)(held_for / 1000);
        skipped += skip;
        list[HEAD][count[HEAD]++] = (int32_t)(head / 1000);
        list[NEED][count[NEED]++] = (int32_t)(frame.need / 1000);
        list[LATE][count[LATE]++] = (int32_t)(late / 1000);
        list[GAIN][count[GAIN]++] = (int32_t)((late - head) / 1000);
        list[COST][count[COST]++] = (int32_t)((picture_at - plan.began) / 1000);
        list[WOKE][count[WOKE]++] = (int32_t)((plan.began - begin) / 1000);
        list[GAP][count[GAP]++] = (int32_t)(frame.gap / 1000);
        on += frame.state == AHEAD_ON;
        on_whole += frame.state == AHEAD_ON && frame.shown == plan.rows;
        off_late += frame.state != AHEAD_ON && frame.late;
        off_short += frame.state != AHEAD_ON && !frame.late;
        ready_waits += frame.state != AHEAD_ON && frame.could;
        if (frame.state == AHEAD_ON && frame.least != INT64_MAX)
            list[LEAST][count[LEAST]++] = (int32_t)(frame.least / 1000);
        if (frame.state == AHEAD_ON && frame.chase != INT64_MAX)
            list[CHASE][count[CHASE]++] = (int32_t)(frame.chase / 1000);
    }
    beam_to(now_ns());
    for (int i = 0; i < SLOTS; i++)
        shown_unjudged += slots[i].used && slots[i].lit_done && !slots[i].judged && slots[i].n < refresh;
    if (shown_unjudged)
        fprintf(stderr, "core-race: %llu refreshes were never looked at\n", (unsigned long long)shown_unjudged);
    if (too_large)
        return fail("the picture is larger than this lab holds");

    /* How far a frame fell behind: the time its thread was kept from running, or how
     * much longer than in the run's middle frame its longest wait for rows was,
     * whichever is more. To the kernel an interrupt's time is the thread's own, so
     * only the second sees it. The second also sees a piece that is heavy to
     * emulate, and the rules do not care which of the two made a row late. */
    uint64_t behind_over[4] = {0};
    int32_t usual_gap = 0, *gaps_sorted = count[GAP] ? malloc(count[GAP] * sizeof(int32_t)) : NULL;
    if (gaps_sorted) {
        memcpy(gaps_sorted, list[GAP], count[GAP] * sizeof(int32_t));
        qsort(gaps_sorted, count[GAP], sizeof(int32_t), by_value);
        usual_gap = gaps_sorted[count[GAP] / 2];
        free(gaps_sorted);
    }
    for (unsigned i = 0; i < count[HELD] && i < count[GAP]; i++) {
        int32_t over = list[GAP][i] - usual_gap, most = list[HELD][i] > over ? list[HELD][i] : over;
        for (int m = 0; m < 4; m++) {
            held_over[m] += list[HELD][i] > held_marks[m] / 1000;
            behind_over[m] += most > held_marks[m] / 1000;
        }
    }

    double size_usual = 0, size_most = 0;
    unsigned size_w = 0, size_h = 0;
    bool sized = size_cost(picture_rows, &size_usual, &size_most, &size_w, &size_h);

    core_result();
    printf("{\"core\":\"%s\",\"panel\":\"%s\",\"hz\":%.4f,\"rows\":%u,\"commit\":\"%s\",\"decide\":\"%s\","
           "\"reach_ms\":%.2f,\"allow_ms\":%.2f,\"far_ms\":%.2f,\"edge_ms\":%.3f,\"ask_ms\":%.3f,\"guard_ms\":%.2f,\"near_ms\":%.2f,"
           "\"busy\":%d,\"khz\":[%u,%u],"
           "\"frames\":%llu,\"on\":%llu,\"on_finished\":%llu,\"waited_late\":%llu,\"waited_short\":%llu,"
           "\"waited_ready\":%llu,\"late_reading_waits\":%llu,\"torn\":%llu,\"rows_caught\":%llu,\"spoiled\":%llu,"
           "\"late_flips\":%llu,\"no_picture_free\":%llu,\"flip_faults\":%llu,"
           "\"new_shape\":%llu,\"no_picture\":%llu,\"lost\":%llu,",
           core.info.library_name ? core.info.library_name : "?", model ? "model" : "drm", 1e9 / period, picture_rows,
           flip ? "flip" : "copy", soon ? "soon" : far ? "far" : "last",
           reach / 1e6, allow / 1e6, far / 1e6, edge / 1e6, flip ? ask / 1e6 : 0, guard / 1e6, near / 1e6, busy, khz_first,
           khz_now(), (unsigned long long)(frames > WARM ? frames - WARM : 0), (unsigned long long)on,
           (unsigned long long)on_whole, (unsigned long long)off_late, (unsigned long long)off_short,
           (unsigned long long)ready_waits, (unsigned long long)late_waits, (unsigned long long)torn,
           (unsigned long long)caught, (unsigned long long)spoiled, (unsigned long long)late_flips,
           (unsigned long long)skipped, (unsigned long long)flip_faults,
           (unsigned long long)shapes, (unsigned long long)quiet,
           (unsigned long long)lost);
    for (int i = 0; i < LISTS; i++)
        spread(names[i], list[i], count[i]);
    /* Frames that fell behind by more than this, and those among them whose thread was kept from running that long. */
    printf("\"behind_over\":{\"0.3\":%llu,\"1\":%llu,\"2\":%llu,\"4\":%llu},", (unsigned long long)behind_over[0],
           (unsigned long long)behind_over[1], (unsigned long long)behind_over[2], (unsigned long long)behind_over[3]);
    printf("\"held_over\":{\"0.3\":%llu,\"1\":%llu,\"2\":%llu,\"4\":%llu},", (unsigned long long)held_over[0],
           (unsigned long long)held_over[1], (unsigned long long)held_over[2], (unsigned long long)held_over[3]);
    if (screen_on)
        printf("\"screen\":{\"new\":%llu,\"old\":%llu,\"mixed\":%llu,\"counted\":%llu,\"mixed_unexplained\":%llu,"
               "\"unjudged\":%llu},",
               (unsigned long long)shown_new, (unsigned long long)shown_old, (unsigned long long)shown_mixed,
               (unsigned long long)shown_counted, (unsigned long long)mixed_unexplained,
               (unsigned long long)shown_unjudged);
    if (sized)
        printf("\"size\":{\"wide\":%u,\"high\":%u,\"usual_ms\":%.3f,\"most_ms\":%.3f},", size_w, size_h, size_usual,
               size_most);
    if (line_reads)
        printf("\"panel_line\":{\"reads\":%llu,\"off_least\":%.1f,\"off_most\":%.1f},",
               (unsigned long long)line_reads, off_least, off_most);
    printf("\"mode\":{\"khz\":%u,\"htotal\":%u,\"vdisplay\":%u,\"vsync_start\":%u,\"vsync_end\":%u,\"vtotal\":%u},",
           mode.clock, mode.htotal, mode.vdisplay, mode.vsync_start, mode.vsync_end, mode.vtotal);
    printf("\"drift_ppm\":%.3f,\"end\":\"%s\"}\n", frames ? drift / ((double)frames * period) * 1e6 : 0,
           ok ? "done" : "error");
    fflush(stdout);
    /* The same for a person. */
    char way[48] = "at the last moment";
    if (soon)
        snprintf(way, sizeof(way), "as soon as it can");
    else if (far)
        snprintf(way, sizeof(way), "with %g ms in hand", far / 1e6);
    fprintf(stderr, "core-race: %s, %llu frames%s, on screen with a %s %s: %llu on screen (%llu of them finished "
                    "first), %llu waited a refresh (%llu of them had their rows in time; with late reading alone: "
                    "%llu), %llu torn, %llu spoiled, %llu not played. Buttons to "
                    "top row %.2f ms, late reading %.2f, gain %.2f. Rows drawn after going on screen were at least "
                    "%.2f ms ahead of the light (%u frames). Woke at most %.2f ms late. Fell behind by more "
                    "than 0.3 ms in %llu frames, 1 ms in %llu, 2 ms in %llu, 4 ms in %llu (kept from running, by the "
                    "scheduler's count: %llu, %llu, %llu, %llu).\n",
            core.info.library_name ? core.info.library_name : "?", (unsigned long long)(frames > WARM ? frames - WARM : 0),
            busy ? " under load" : "", flip ? "flip" : "copy", way,
            (unsigned long long)on,
            (unsigned long long)on_whole, (unsigned long long)(off_late + off_short), (unsigned long long)ready_waits,
            (unsigned long long)late_waits, (unsigned long long)torn,
            (unsigned long long)spoiled, (unsigned long long)lost, middle(list[HEAD], count[HEAD]),
            middle(list[LATE], count[LATE]),
            middle(list[GAIN], count[GAIN]), count[CHASE] ? list[CHASE][0] / 1000.0 : 0, count[CHASE],
            count[WOKE] ? list[WOKE][count[WOKE] - 1] / 1000.0 : 0, (unsigned long long)behind_over[0],
            (unsigned long long)behind_over[1], (unsigned long long)behind_over[2],
            (unsigned long long)behind_over[3], (unsigned long long)held_over[0],
            (unsigned long long)held_over[1], (unsigned long long)held_over[2], (unsigned long long)held_over[3]);
    if (sized)
        fprintf(stderr, "core-race: bringing a picture to the panel's size as the small player does today, %u by %u "
                        "with the processor, took %.2f ms (%.2f at most, into ordinary memory). Late reading pays "
                        "all of it before its flip, and none of it is in the times above.\n",
                size_w, size_h, size_usual, size_most);
    if (flip)
        fprintf(stderr, "core-race: %llu flips came too late for their refresh and showed a refresh late, whole; "
                        "%llu frames after such a one had no picture to draw into.\n",
                (unsigned long long)late_flips, (unsigned long long)skipped);
    if (flip_faults)
        fprintf(stderr, "core-race: %llu times the two pictures were not used as the flip needs them\n",
                (unsigned long long)flip_faults);
    if (line_reads)
        fprintf(stderr, "core-race: the panel's line counter was %.1f to %.1f lines from where the clock put it "
                        "(front porch: %d lines).\n",
                off_least, off_most, (int)mode.vsync_start - (int)mode.vdisplay);
    if (screen_on)
        fprintf(stderr, "core-race: the pretend screen showed %llu new pictures, %llu old ones again, %llu mixed. "
                        "The rules had counted %llu refreshes, and %llu mixed ones they had not.\n",
                (unsigned long long)shown_new, (unsigned long long)shown_old, (unsigned long long)shown_mixed,
                (unsigned long long)shown_counted, (unsigned long long)mixed_unexplained);
    return ok && !mixed_unexplained && !shown_unjudged && !flip_faults ? 0 : 1;
}

int main(int argc, char **argv)
{
    const char *panel = "drm";
    core_press_every = 13;
    for (int i = 1; i < argc; i++) {
        const char *value = i + 1 < argc ? argv[i + 1] : NULL;
        if (!strcmp(argv[i], "--screen")) { screen_on = true; continue; }
        if (argv[i][0] != '-') {
            if (!core_path) core_path = argv[i];
            else if (!game_path) game_path = argv[i];
            else return fail("one core and one game");
            continue;
        }
        if (!value)
            return fail("an option needs a value");
        if (!strcmp(argv[i], "--seconds")) seconds = atof(value);
        else if (!strcmp(argv[i], "--reach")) reach = (int64_t)(atof(value) * 1e6);
        else if (!strcmp(argv[i], "--allow")) allow = (int64_t)(atof(value) * 1e6);
        else if (!strcmp(argv[i], "--edge")) edge = (int64_t)(atof(value) * 1e6);
        else if (!strcmp(argv[i], "--guard")) guard = (int64_t)(atof(value) * 1e6);
        else if (!strcmp(argv[i], "--near")) near = (int64_t)(atof(value) * 1e6);
        else if (!strcmp(argv[i], "--press")) core_press_every = (unsigned)atoi(value);
        else if (!strcmp(argv[i], "--strip")) strip = (unsigned)atoi(value);
        else if (!strcmp(argv[i], "--busy")) busy = atoi(value);
        else if (!strcmp(argv[i], "--cpus")) cpus = strtoull(value, NULL, 16);
        else if (!strcmp(argv[i], "--panel")) panel = value;
        else if (!strcmp(argv[i], "--drag")) drag_by = atof(value);
        else if (!strcmp(argv[i], "--decide") && (!strcmp(value, "soon") || !strcmp(value, "last"))) {
            soon = value[0] == 's';
            far = 0;
        } else if (!strcmp(argv[i], "--decide") && atof(value) > 0)
            far = (int64_t)(atof(value) * 1e6);
        else if (!strcmp(argv[i], "--commit") && (!strcmp(value, "flip") || !strcmp(value, "copy")))
            flip = value[0] == 'f';
        else if (!strcmp(argv[i], "--ask")) ask = (int64_t)(atof(value) * 1e6);
        else if (!strcmp(argv[i], "--options")) core_options = value;
        else if (!strcmp(argv[i], "--stall")) {
            stall_ns = (int64_t)(atof(value) * 1e6);
            stall_every = strchr(value, '/') ? (unsigned)atoi(strchr(value, '/') + 1) : 60;
        } else
            return fail("unknown option");
        i++;
    }
    if (!core_path || !game_path || seconds < 3 || seconds > 3600 || busy < 0 || busy > 8 || edge < 0 || ask < 0 ||
        near < 0 || guard < near || reach < 0 || allow < 0 || drag_by < 1 || drag_by > 100 || (strcmp(panel, "drm") && strcmp(panel, "model"))) {
        fprintf(stderr, "usage: core-race CORE GAME [--seconds N] [--panel drm|model] [--screen] [--commit flip|copy] "
                        "[--decide last|soon|MS] [--reach MS] [--allow MS] [--edge MS] [--ask MS] [--guard MS] [--near MS] "
                        "[--press N] [--strip N] [--busy N] [--cpus MASK] [--stall MS/N] [--drag K] "
                        "[--options k=v,...]\n");
        return 2;
    }
    model = !strcmp(panel, "model");
    if (model)
        mode = (struct drm_mode_modeinfo){ .clock = MODEL_KHZ, .htotal = MODEL_HTOTAL, .vtotal = MODEL_VTOTAL,
                                           .vdisplay = MODEL_VDISPLAY };
    else if (!open_panel())
        return fail("no lit panel: --panel model plays against the clock alone");
    /* A copy is decided on 0.4 ms before the first row is read. A flip has to be
     * asked for before the blank begins: 0.3 ms before it. */
    int64_t blank_ns = (int64_t)((mode.vtotal - mode.vdisplay) * (mode.htotal * 1e6 / mode.clock));
    if (!edge)
        edge = flip ? blank_ns + 300000 : 400000;
    if (edge <= guard || (flip && edge < blank_ns + ask))
        return fail(flip ? "with a flip, --edge is at least the blank and --ask" : "--edge is longer than --guard");
    const char *stopped = guarded(run, seconds + 60);
    if (stopped)
        fprintf(stderr, "core-race: %s\n", stopped);
    return stopped ? 1 : 0;
}
