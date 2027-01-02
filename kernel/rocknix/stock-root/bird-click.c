// SPDX-License-Identifier: GPL-2.0-or-later
/* The menu's clicks before there is a sound service (docs/MENU.md, The first
 * press). post-flash.sh starts it from a copy in /run when the card has
 * Bird/state/click-level, which bird-chime keeps only while clicks are on.
 *
 *   bird-click /birddata/Bird/state
 *
 * Or a path from /run on, started in /run: then it doesn't matter if the hand-over to PID 1 takes /run away meanwhile.
 *
 * It takes bird-chime's socket, so presses queue while the codec powers up,
 * sets the mixer as it was left, and writes to the codec itself. A press that
 * came meanwhile sounds as soon as the codec takes samples. It is also the job
 * the sound process waits for before it opens the card (BIRD_CODEC_JOB).
 *
 * It lets go: at once for a game or an app ('g' from the menu, or a launch the
 * menu published); at the first half second without a press once bird-chime
 * asks ('r'), 3 seconds after asking at the latest; and after 8 seconds in any
 * case. It holds nothing on the card. No libc. */
#include <stdint.h>
#include "../../../tools/system/bird-look-sounds.h"

#ifdef BIRD_HOST
long click_call(long n, long a, long b, long c, long d, long e, long f); /* the test's */
#define call6 click_call
#else
static long call6(long n, long a, long b, long c, long d, long e, long f)
{
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = f;
    register long x8 __asm__("x8") = n;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8)
                     : "memory", "cc");
    return x0;
}
#endif
#define call(n, a, b, c, d) call6(n, (long)(a), (long)(b), (long)(c), (long)(d), 0, 0)
#define MIXER_IOCTL(fd, request, argument) call(29, fd, request, argument, 0)
#include "../../../tools/system/bird-mixer.h"

/* AArch64 numbers. */
enum { SYS_unlinkat = 35, SYS_openat = 56, SYS_close = 57, SYS_read = 63,
       SYS_faccessat = 48, SYS_exit = 93, SYS_clock_gettime = 113, SYS_socket = 198, SYS_bind = 200,
       SYS_recvfrom = 207, SYS_fcntl = 25 };
enum { HERE = -100, READ = 0, RDWR = 2, CLOSE_ON_EXEC = 02000000,
       DONT_WAIT = 0x40, BROKEN_PIPE = -32, NO_WAIT = 04000, SET_FLAGS = 4 };

#define PERIOD 240U /* 5 ms: a click is heard within 20 of its press */
#define PERIODS 4U
#define QUIET_MS 500U
#define ASKED_MS 3000U
#define MOST_MS 8000U

/* The PCM structures, the kernel's. test-bird-click.sh checks them. */
struct mask { uint32_t bits[8]; };
struct interval { uint32_t min, max, flags; };
struct hw_params {
    uint32_t flags;
    struct mask masks[3], spare_masks[5];
    struct interval intervals[12], spare_intervals[9];
    uint32_t rmask, cmask, info, msbits, rate_num, rate_den;
    unsigned long fifo_size;
    uint8_t reserved[64];
};
struct sw_params {
    int32_t tstamp_mode; uint32_t period_step, sleep_min;
    unsigned long avail_min, xfer_align, start_threshold, stop_threshold, silence_threshold, silence_size, boundary;
    uint32_t proto, tstamp_type;
    uint8_t reserved[56];
};
struct transfer { long result; const void *samples; unsigned long frames; };
struct card_info { int32_t card, pad; uint8_t id[16], rest[352]; };
_Static_assert(sizeof(struct hw_params) == 608 && sizeof(struct sw_params) == 136 &&
               sizeof(struct transfer) == 24 && sizeof(struct card_info) == 376, "the kernel's ALSA ABI");
#define PCM(direction, number, bytes) ((uint32_t)(direction) << 30 | (uint32_t)(bytes) << 16 | (uint32_t)'A' << 8 | (number))
#define PCM_HW_PARAMS PCM(3, 0x11, sizeof(struct hw_params))
#define PCM_SW_PARAMS PCM(3, 0x13, sizeof(struct sw_params))
#define PCM_PREPARE PCM(0, 0x40, 0)
#define PCM_DROP PCM(0, 0x43, 0)
#define PCM_WRITE PCM(1, 0x50, sizeof(struct transfer))
#define CARD_INFO ((uint32_t)2 << 30 | (uint32_t)sizeof(struct card_info) << 16 | (uint32_t)'U' << 8 | 1U)

static unsigned long now_ms(void)
{
    struct { long seconds, nanoseconds; } t = { 0, 0 };
    call(SYS_clock_gettime, 1, &t, 0, 0);
    return (unsigned long)t.seconds * 1000UL + (unsigned long)t.nanoseconds / 1000000UL;
}

/* A file of the folder, read whole into `to`. Its bytes, or -1. */
static long read_file(long folder, const char *name, void *to, long size)
{
    long fd = call(SYS_openat, folder, name, READ | CLOSE_ON_EXEC, 0), n = 0, got = 0;
    if (fd < 0)
        return -1;
    while (got < size && (n = call(SYS_read, fd, (char *)to + got, size - got, 0)) > 0)
        got += n;
    call(SYS_close, fd, 0, 0, 0);
    return n < 0 ? -1 : got;
}

/* "clicks" or "both" (the menu's words). */
static int clicks_chosen(long folder)
{
    char text[8] = { 0 };
    long n = read_file(folder, "menu-sound", text, sizeof(text));
    return (n >= 6 && text[0] == 'c' && text[1] == 'l') || (n >= 4 && text[0] == 'b' && text[1] == 'o');
}

/* Only the native start can pass /dev. The script still uses absolute names. */
static long sound_open(long device_dir, const char *path, long flags)
{
    if (device_dir != HERE)
        path += sizeof("/dev/") - 1;
    return call(SYS_openat, device_dir, path, flags | CLOSE_ON_EXEC, 0);
}

/* The built-in codec among the cards: HDMI is one too. */
static long codec(long device_dir)
{
    char control[] = "/dev/snd/controlC0";
    for (char card = '0'; card < '3'; card++) {
        control[sizeof(control) - 2] = card;
        long fd = sound_open(device_dir, control, RDWR);
        struct card_info info;
        if (fd < 0)
            continue;
        mixer_clear(&info, sizeof(info));
        if (call(29, fd, CARD_INFO, &info, 0) >= 0 && info.id[0] == 'C' && info.id[1] == 'o' &&
            info.id[2] == 'd' && info.id[3] == 'e' && info.id[4] == 'c' && !info.id[5])
            return fd << 8 | (card - '0');
        call(SYS_close, fd, 0, 0, 0);
    }
    return -1;
}

static void pick(struct hw_params *p, unsigned mask, unsigned value)
{
    for (unsigned i = 0; i < 8; i++)
        p->masks[mask].bits[i] = i == value / 32U ? 1U << (value % 32U) : 0U;
}

static void exactly(struct hw_params *p, unsigned parameter, uint32_t value)
{
    struct interval *at = &p->intervals[parameter - 8U];
    at->min = at->max = value;
    at->flags = 4U; /* an integer */
}

/* The playback side, or -1 when somebody else has it: never waited for. The
 * sound service may have opened the card already, and then it is left alone. */
static long claim_codec(long device_dir, unsigned card)
{
    char path[] = "/dev/snd/pcmC0D0p";
    path[sizeof("/dev/snd/pcmC") - 1] = (char)('0' + card);
    long fd = sound_open(device_dir, path, RDWR | NO_WAIT);
    if (fd >= 0 && call(SYS_fcntl, fd, SET_FLAGS, RDWR, 0) < 0) { /* writes do wait */
        call(SYS_close, fd, 0, 0, 0);
        return -1;
    }
    return fd < 0 ? -1 : fd;
}

/* 0 when the codec is set up to be written to. */
static long set_up(long fd)
{
    static struct hw_params hw;
    static struct sw_params sw;
    for (unsigned i = 0; i < 3; i++)
        for (unsigned w = 0; w < 8; w++)
            hw.masks[i].bits[w] = ~0U;
    for (unsigned i = 0; i < 12; i++)
        hw.intervals[i].max = ~0U;
    hw.rmask = hw.info = ~0U;
    pick(&hw, 0, 3); /* interleaved, written */
    pick(&hw, 1, 2); /* S16_LE */
    pick(&hw, 2, 0);
    exactly(&hw, 10, 2);
    exactly(&hw, 11, TUNE_RATE);
    exactly(&hw, 13, PERIOD);
    exactly(&hw, 15, PERIODS);
    sw.period_step = 1;
    sw.avail_min = sw.start_threshold = PERIOD;
    sw.stop_threshold = 1UL << 62; /* a late period is silence, not a stop */
    if (call(29, fd, PCM_HW_PARAMS, &hw, 0) < 0 || call(29, fd, PCM_SW_PARAMS, &sw, 0) < 0 ||
        call(29, fd, PCM_PREPARE, 0, 0) < 0)
        return -1;
    return 0;
}

struct presses { struct click click; unsigned long pressed, asked; const struct look_sounds *look; };

/* 1: a game or an app takes the screen. */
static int listen(long socket, struct presses *p)
{
    char what;
    while (call6(SYS_recvfrom, socket, (long)&what, 1, DONT_WAIT, 0, 0) == 1) {
        if (what == 'g')
            return 1;
        if (what == 'r' && !p->asked)
            p->asked = now_ms();
        if (look_slot(what) >= 0) {
            press_start(&p->click, what, p->look); /* only the latest: no queue of clicks */
            p->pressed = now_ms();
        }
    }
    return 0;
}

static void play(long pcm, long socket, long run, const struct look_sounds *look)
{
    static int16_t samples[2 * PERIOD];
    struct presses p = { .click = { 0 }, .look = look };
    unsigned long started = now_ms();
    for (unsigned period = 0;; period++) {
        unsigned long now;
        if (listen(socket, &p))
            return;
        now = now_ms();
        if (p.asked && p.click.at >= p.click.length &&
            (!p.pressed || now - p.pressed >= QUIET_MS || now - p.asked >= ASKED_MS))
            return;
        if (now - started >= MOST_MS || (period % 20U == 19U && run >= 0 &&
                                         !call(SYS_faccessat, run, "bird/bird-launch-action", 0, 0)))
            return;
        for (unsigned i = 0; i < PERIOD; i++)
            samples[2 * i] = samples[2 * i + 1] = (int16_t)click_sample(&p.click);
        struct transfer t = { 0, samples, PERIOD };
        long r = call(29, pcm, PCM_WRITE, &t, 0);
        if (r < 0 && (r != BROKEN_PIPE || call(29, pcm, PCM_PREPARE, 0, 0) < 0))
            return;
    }
}

static void run_clicks(const char *state, long run)
{
    static const struct { uint16_t family; char path[11]; } address = {
        1, { 0, 'b', 'i', 'r', 'd', '-', 'c', 'h', 'i', 'm', 'e' } };
    static struct mixer_file level;
    static struct look_sounds look;
    const struct look_sounds *chosen = 0;
    char marker[32];
    long folder, socket, card, pcm, bytes;
    folder = call(SYS_openat, HERE, state, 040000 /* a folder */ | CLOSE_ON_EXEC, 0);
    if (folder < 0 || !clicks_chosen(folder))
        return;
    bytes = read_file(folder, "click-level", &level, sizeof(level));
    /* Without the level it was last heard at, nothing is played. */
    if (!mixer_file_good(&level, bytes)) {
        call(SYS_close, folder, 0, 0, 0);
        return;
    }
    /* The socket first: what is pressed from here on is kept for us. */
    socket = call(SYS_socket, 1, 2 /* datagram */ | CLOSE_ON_EXEC, 0, 0);
    if (socket < 0 || call(SYS_bind, socket, &address, sizeof(address.family) + sizeof(address.path), 0) < 0)
        return;
    /* A look's sounds, if its menu is the one up. After the socket, so that no
     * press is lost while they are read. */
    long length = run >= 0 ? read_file(run, "bird/bird-first-frame-ready", marker, sizeof(marker)) : -1;
    if (length > 1 && look_sounds_good(&look, read_file(folder, "menu-sounds", &look, sizeof(look)), marker, length))
        chosen = &look;
    call(SYS_close, folder, 0, 0, 0); /* nothing on the card stays open */
    /* Native startup passes a relative state path with /run as cwd
     * and an open /dev on fd 0. Both mounts may already have moved.
     * The recovery script passes an absolute path and uses /dev. */
    long device_dir = state[0] != '/' ? 0 : HERE;
    card = codec(device_dir);
    if (card < 0)
        return;
    /* The speaker before its mixer: a card somebody else plays on is not touched. */
    pcm = claim_codec(device_dir, (unsigned)(card & 255));
    if (pcm >= 0) {
        mixer_restore((int)(card >> 8), &level);
        if (!set_up(pcm)) {
            play(pcm, socket, run, chosen);
            call(29, pcm, PCM_DROP, 0, 0);
        }
        call(SYS_close, pcm, 0, 0, 0);
    }
    call(SYS_close, card >> 8, 0, 0, 0);
}

int click_main(int argc, char **argv)
{
    if (argc != 2)
        return 2;
    /* Held: this program's own root goes away at the hand-over to PID 1. */
    long run = call(SYS_openat, HERE, argv[1][0] == '/' ? "/run" : ".", 040000 | CLOSE_ON_EXEC, 0);
    run_clicks(argv[1], run);
    /* post-flash.sh wrote it. However this ends, the codec is free again. */
    if (run >= 0)
        call(SYS_unlinkat, run, "bird-click.pid", 0, 0);
    return 0;
}

#ifndef BIRD_HOST
__attribute__((used)) static void start(long *stack)
{
    int status = click_main((int)stack[0], (char **)(stack + 1));
    for (;;)
        call(SYS_exit, status, 0, 0, 0);
}
__asm__(".globl _start\n_start:\n mov x0, sp\n mov x29, xzr\n b start\n");
#endif
