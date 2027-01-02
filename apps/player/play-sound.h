// SPDX-License-Identifier: GPL-3.0-or-later
/* Sound straight into the speaker's codec, for the small player. One conversion from
 * the core's rate to 48 kHz, one buffer of 53 ms kept half full, and no other program
 * in between. The sound service holds the codec otherwise. It lets go of it when asked
 * (bird-gain release), once it is there and has set the volume, so a game right after
 * power on shows its picture first and is heard as soon as that is true.
 * It holds SOUND_HELD locked beside the codec. A service that died and starts again
 * waits for that lock (bird-init.h), or it would find the codec taken and stay silent.
 *
 * The same rate control as RetroArch's: up to 0.5% more or fewer samples keep the
 * buffer half full, and no step can be heard. */
#ifndef PLAY_SOUND_H
#define PLAY_SOUND_H
#include <math.h>
#include <pthread.h>
#include <signal.h>
#include <sound/asound.h>
#include <spawn.h>
#include <stdatomic.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <time.h>
#include "play-core.h"

enum { SOUND_RATE = 48000, SOUND_PERIOD = 256, SOUND_PERIODS = 10, SOUND_ROOM = SOUND_PERIOD * SOUND_PERIODS,
       TAPS = 16, PHASES = 256, SOUND_MOST = 4096 };

#define SOUND_HELD PLAY_ROOT "/run/bird-player.sound"
typedef float four __attribute__((vector_size(16)));
static struct {
    pthread_t thread;
    bool running;                       /* the thread */
    atomic_int fd;                      /* the open codec, or -1 */
    int lock;
    atomic_bool stop;
    int64_t away, stepped;              /* CLOCK_MONOTONIC, ns: somebody else plays until then */
    bool paused, fresh;                 /* fresh: open, and silent until the next sound */
    /* conversion */
    double rate, position;              /* the core's rate as the display runs it; place between two samples */
    unsigned held;                      /* samples in left and right */
    unsigned single;
    /* what a trial wants to know */
    uint64_t breaks, first_ns;
} sound = { .fd = -1, .lock = -1 };
/* Out here they take no room in the file. */
static struct {
    float table[PHASES + 1][TAPS] __attribute__((aligned(16)));
    float left[TAPS + SOUND_MOST], right[TAPS + SOUND_MOST];
    int16_t out[SOUND_MOST * 2], singles[1024];
} samples;

/* RetroArch's "normal" sinc: 16 samples, Kaiser 5.5, cut at 0.825. */
static double bessel(double x)
{
    double sum = 1, term = 1;
    for (int i = 1; i < 25; i++) {
        term *= (x / 2 / i) * (x / 2 / i);
        sum += term;
    }
    return sum;
}

static void sound_table(void)
{
    const double cut = 0.825, whole = bessel(5.5);
    for (int p = 0; p <= PHASES; p++)
        for (int t = 0; t < TAPS; t++) {
            /* Sample t lies this far from the point asked for. */
            const double x = t - (TAPS / 2 - 1) - (double)p / PHASES, w = x / (TAPS / 2), a = M_PI * x * cut;
            samples.table[p][t] = fabs(w) >= 1 ? 0 :
                (float)(cut * (fabs(a) < 1e-9 ? 1 : sin(a) / a) * bessel(5.5 * sqrt(1 - w * w)) / whole);
        }
}

static int16_t loud(four v)
{
    float f = (v[0] + v[1] + v[2] + v[3]) * 32768.0f;
    return (int16_t)(f >= 32767 ? 32767 : f <= -32768 ? -32768 : lrintf(f));
}

/* Turns the samples held into 48 kHz. Returns the frames made. */
static unsigned convert(double step)
{
    unsigned made = 0, at = (unsigned)sound.position;
    double place = sound.position;
    for (; at + TAPS <= sound.held && made < SOUND_MOST; at = (unsigned)(place += step)) {
        const float phase = (float)(place - at) * PHASES;
        const int p = (int)phase;
        const float part = phase - p;
        const four mix = { part, part, part, part };
        four l = {0}, r = {0};
        for (int t = 0; t < TAPS; t += 4) {
            four a, b, x, y;
            memcpy(&a, samples.table[p] + t, 16);
            memcpy(&b, samples.table[p + 1] + t, 16);
            memcpy(&x, samples.left + at + t, 16);
            memcpy(&y, samples.right + at + t, 16);
            a += (b - a) * mix;
            l += a * x;
            r += a * y;
        }
        samples.out[made * 2] = loud(l);
        samples.out[made * 2 + 1] = loud(r);
        made++;
    }
    if (at > sound.held)
        at = sound.held;
    sound.held -= at;
    memmove(samples.left, samples.left + at, sound.held * sizeof(float));
    memmove(samples.right, samples.right + at, sound.held * sizeof(float));
    sound.position = place - at;
    return made;
}

/* ---- The codec ---- */

static void sound_mask(struct snd_pcm_hw_params *p, int which, unsigned value)
{
    struct snd_mask *m = &p->masks[which - SNDRV_PCM_HW_PARAM_FIRST_MASK];
    memset(m, 0, sizeof(*m));
    m->bits[value / 32] = 1u << value % 32;
}

static void sound_number(struct snd_pcm_hw_params *p, int which, unsigned value)
{
    struct snd_interval *i = &p->intervals[which - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL];
    i->min = i->max = value;
    i->integer = 1;
}

/* A new start. The silence in front is what the game's first late sample may use up. */
static bool sound_ready(int fd, unsigned padding)
{
    static const int16_t silence[SOUND_ROOM];
    struct snd_xferi t = { .buf = (void *)silence, .frames = padding };
    if (ioctl(fd, SNDRV_PCM_IOCTL_PREPARE))
        return false;
    while (t.frames) {
        if (ioctl(fd, SNDRV_PCM_IOCTL_WRITEI_FRAMES, &t)) {
            if (errno == EINTR)
                continue;
            return false;
        }
        if (t.result <= 0)
            return false;
        t.frames -= t.result;
    }
    return true;
}

static int sound_codec(void)
{
    char path[32];
    for (int card = 0; card < 3; card++) {
        struct snd_ctl_card_info info = {0};
        snprintf(path, sizeof(path), "/dev/snd/controlC%d", card);
        int fd = open(path, O_RDWR | O_CLOEXEC);
        bool ours = fd >= 0 && !ioctl(fd, SNDRV_CTL_IOCTL_CARD_INFO, &info) &&
#ifdef PLAY_GUEST   /* a test's sound card */
                    true;
#else
                    !strcmp((char *)info.id, "Codec");
#endif
        if (fd >= 0)
            close(fd);
        if (!ours)
            continue;
        snprintf(path, sizeof(path), "/dev/snd/pcmC%dD0p", card);
        return open(path, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    }
    errno = ENODEV;
    return -1;
}

static int sound_open(void)
{
    struct snd_pcm_hw_params hw = { .rmask = ~0u, .info = ~0u };
    /* A partial period of leading silence can be only one frame. Starting
     * the codec on that alone runs it dry before the first conversion. */
    struct snd_pcm_sw_params sw = { .period_step = 1, .avail_min = SOUND_PERIOD, .start_threshold = SOUND_PERIOD,
                                    .stop_threshold = SOUND_ROOM, .boundary = SOUND_ROOM };
    int fd = sound_codec();
    if (fd < 0)
        return -1;
    memset(hw.masks, 0xff, sizeof(hw.masks));
    for (unsigned i = 0; i < sizeof(hw.intervals) / sizeof(*hw.intervals); i++)
        hw.intervals[i].max = ~0u;
    sound_mask(&hw, SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_RW_INTERLEAVED);
    sound_mask(&hw, SNDRV_PCM_HW_PARAM_FORMAT, SNDRV_PCM_FORMAT_S16_LE);
    sound_mask(&hw, SNDRV_PCM_HW_PARAM_SUBFORMAT, SNDRV_PCM_SUBFORMAT_STD);
    sound_number(&hw, SNDRV_PCM_HW_PARAM_CHANNELS, 2);
    sound_number(&hw, SNDRV_PCM_HW_PARAM_RATE, SOUND_RATE);
    sound_number(&hw, SNDRV_PCM_HW_PARAM_PERIOD_SIZE, SOUND_PERIOD);
    sound_number(&hw, SNDRV_PCM_HW_PARAM_PERIODS, SOUND_PERIODS);
    while (sw.boundary * 2 <= LONG_MAX - SOUND_ROOM)
        sw.boundary *= 2;
    /* Writes wait for room from here on: they keep a game in time that the display can't. */
    if (!fcntl(fd, F_SETFL, O_RDWR) && !ioctl(fd, SNDRV_PCM_IOCTL_HW_PARAMS, &hw) &&
        !ioctl(fd, SNDRV_PCM_IOCTL_SW_PARAMS, &sw)) {
        sound.fresh = true;         /* it runs from the game's first sound on */
        return fd;
    }
    int why = errno;
    close(fd);
    errno = why == EBUSY ? EINVAL : why;
    return -1;
}

/* The service's half: its volume is set and its hands are off. */
static bool sound_released(void)
{
#ifdef PLAY_GUEST
    return true;
#else
    extern char **environ;
    char *const args[] = { "bird-gain", "release", NULL };
    int status = 1;
    pid_t pid;
    return !posix_spawn(&pid, "/usr/bin/bird-gain", NULL, NULL, args, environ) &&
           waitpid(pid, &status, 0) == pid && !status;
#endif
}

static void sound_let_go(void)
{
    if (sound.lock >= 0)
        close(sound.lock);
    sound.lock = -1;
}

/* Standby takes the other side of this lock before it asks the kernel to
 * freeze us. A thread might still run briefly after that request. */
static bool sound_hold(void)
{
    sound.lock = open(SOUND_HELD, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (sound.lock >= 0 && !flock(sound.lock, LOCK_EX | LOCK_NB) &&
        access(PLAY_ROOT "/run/bird/standby.scope", F_OK) && errno == ENOENT)
        return true;
    sound_let_go();
    return false;
}

static void *sound_wait(void *unused)
{
    sigset_t all;
    (void)unused;
    sigfillset(&all);
    pthread_sigmask(SIG_BLOCK, &all, NULL);
    /* Publish the filter with the descriptor. The game can collect its
     * first samples meanwhile, but never converts with an empty table. */
    if (!sound.first_ns)
        sound_table();
    /* 30 seconds, then the game stays silent. The pauses are short while power on is recent. */
    for (int i = 0; i < 400 && !atomic_load(&sound.stop); i++) {
        if (sound_released() && sound_hold()) {
            int fd = sound_open();
            if (fd >= 0) {
                if (!sound.first_ns) {
                    struct timespec t;
                    clock_gettime(CLOCK_BOOTTIME, &t);
                    sound.first_ns = t.tv_sec * 1000000000ULL + t.tv_nsec;
                }
                atomic_store(&sound.fd, fd);
                return NULL;
            }
            const bool wait = errno == EBUSY || errno == ENODEV;
            if (!wait)
                perror("bird-play: sound");
            sound_let_go();
            if (!wait)
                return NULL;
        }
        usleep(i < 100 ? 20000 : 100000);
    }
    return NULL;
}

/* The main thread uses fd as soon as it is there. Only it closes one. */
static void sound_start(void)
{
    if (sound.running)
        pthread_join(sound.thread, NULL);
    atomic_store(&sound.stop, false);
    sound.running = !pthread_create(&sound.thread, NULL, sound_wait, NULL);
}

static void sound_end(void)
{
    atomic_store(&sound.stop, true);
    if (sound.running)
        pthread_join(sound.thread, NULL);
    sound.running = false;
    int fd = atomic_exchange(&sound.fd, -1);
    if (fd >= 0) {
        ioctl(fd, SNDRV_PCM_IOCTL_DROP);
        close(fd);
    }
    sound_let_go();
    sound.held = sound.single = 0;
    sound.position = 0;
}

/* The menu is open: nothing of the game is heard, and it goes on with a fresh buffer. */
static void sound_pause(bool pause)
{
    int fd = atomic_load(&sound.fd);
    if (fd >= 0 && pause)
        ioctl(fd, SNDRV_PCM_IOCTL_DROP);
    else if (fd >= 0 && sound.paused)
        sound.fresh = true;
    if (pause) {
        sound.held = sound.single = 0;
        sound.position = 0;
    }
    sound.paused = pause;
}

/* An alarm needs the speaker. It asks again every three seconds while it rings. */
static void sound_away(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    if (!sound.away)
        sound_end();
    sound.stepped = t.tv_sec * 1000000000LL + t.tv_nsec;
    sound.away = sound.stepped + 5000000000LL;
}

static void sound_step(void)
{
    struct timespec t;
    if (!sound.away)
        return;
    clock_gettime(CLOCK_MONOTONIC, &t);
    const int64_t now = t.tv_sec * 1000000000LL + t.tv_nsec, gap = now - sound.stepped;
    sound.stepped = now;
    /* Or this program stood still: the handheld slept, and is awake again. */
    if (now > sound.away || gap > 1000000000LL) {
        sound.away = 0;
        sound_start();
    }
}

/* ---- What the core plays ---- */

static void sound_broke(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    sound.breaks++;
    if (play_talks)
        fprintf(stderr, "sound break at %.3f\n", t.tv_sec + t.tv_nsec / 1e9);
}

/* rate: the core's own, times how much faster than it wants the display runs. */
static void sound_rate(double rate)
{
    if (sound.rate != rate) {
        sound.held = sound.single = 0;
        sound.position = 0;
    }
    sound.rate = rate > 0 && isfinite(rate) ? rate : SOUND_RATE;
}

static void sound_add(const int16_t *data, unsigned n)
{
    for (unsigned i = 0; i < n; i++) {
        samples.left[sound.held + i] = data[i * 2] * (1 / 32768.0f);
        samples.right[sound.held + i] = data[i * 2 + 1] * (1 / 32768.0f);
    }
    sound.held += n;
}

/* The game can run twice before the first flip. Retain up to two
 * pictures of sound in the converter's own input space. Use that sound
 * in place of the leading silence. Keep room for the next picture. */
static void sound_collect(const int16_t *data, size_t frames)
{
    unsigned room = (unsigned)fmin(SOUND_MOST, sound.rate * (SOUND_ROOM * 2 / 3) / SOUND_RATE);
    unsigned n = frames > room ? room : (unsigned)frames;
    if (sound.held > room - n) {
        unsigned skip = sound.held - (room - n);
        sound.held -= skip;
        memmove(samples.left, samples.left + skip, sound.held * sizeof(float));
        memmove(samples.right, samples.right + skip, sound.held * sizeof(float));
    }
    sound_add(data + (frames - n) * 2, n);
}

static size_t sound_batch(const int16_t *data, size_t frames)
{
    const int fd = atomic_load(&sound.fd);
    if (sound.paused || !frames)
        return frames;
    if (fd < 0) {
        if (!sound.away && !core.fast)
            sound_collect(data, frames);
        return frames;
    }
    for (size_t left = frames; left;) {
        unsigned n = SOUND_MOST / 2 - 64;       /* 48 kHz of these fit into out */
        snd_pcm_sframes_t delay = 0;
        n = left < n ? (unsigned)left : n;
        n = n > SOUND_MOST * (sound.rate / SOUND_RATE) - 64 ? (unsigned)(SOUND_MOST * (sound.rate / SOUND_RATE) - 64) : n;
        /* The collected samples get one conversion of their own. */
        if (sound.fresh && sound.held)
            n = 0;
        sound_add(data, n);
        data += n * 2;
        left -= n;
        if (sound.fresh) {
            sound.fresh = false;
            unsigned lead = !n ? (unsigned)(sound.held * SOUND_RATE / sound.rate) : 0;
            if (!sound_ready(fd, lead < SOUND_ROOM / 2 ? SOUND_ROOM / 2 - lead : 0))
                return frames;
            delay = SOUND_ROOM / 2;
        } else if (ioctl(fd, SNDRV_PCM_IOCTL_DELAY, &delay) < 0) {
            /* It ran dry, or the handheld slept. */
            sound_broke();
            if (!sound_ready(fd, SOUND_ROOM / 2))
                return frames;
            delay = SOUND_ROOM / 2;
        }
        double room = SOUND_ROOM - (double)delay, off = (room - SOUND_ROOM / 2) / (SOUND_ROOM / 2);
        off = off > 1 ? 1 : off < -1 ? -1 : off;
        const unsigned made = convert(sound.rate / (SOUND_RATE * (1 + 0.005 * off)));
        struct snd_xferi t = { .buf = samples.out, .frames = made };
        /* Fast forward: what fits is heard, and nothing waits. */
        if (core.fast && t.frames > room)
            t.frames = room > 0 ? (snd_pcm_uframes_t)room : 0;
        while (t.frames) {
            if (!ioctl(fd, SNDRV_PCM_IOCTL_WRITEI_FRAMES, &t) && t.result > 0) {
                t.buf = (int16_t *)t.buf + t.result * 2;        /* a signal can cut it short */
                t.frames -= (snd_pcm_uframes_t)t.result;
                continue;
            }
            if (errno == EINTR)
                continue;
            sound_broke();
            if ((errno != EPIPE && errno != ESTRPIPE) || !sound_ready(fd, SOUND_ROOM / 2))
                break;
        }
    }
    return frames;
}

/* A core that hands them over one by one. They go out with the picture's end. */
static void sound_flush(void)
{
    if (sound.single)
        sound_batch(samples.singles, sound.single / 2);
    sound.single = 0;
}

static void sound_single(int16_t left, int16_t right)
{
    samples.singles[sound.single++] = left;
    samples.singles[sound.single++] = right;
    if (sound.single == sizeof(samples.singles) / sizeof(*samples.singles))
        sound_flush();
}
#endif
