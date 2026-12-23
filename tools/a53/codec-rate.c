// Lab only. Plays a tone straight into the built-in codec's own ring, with no
// sound server, and moves the sound clock to an emulator's own rate.
// Step 0 of docs/PLAYING_GAMES.md.
//
//   codec-rate                            five rates, about four minutes
//   codec-rate --seconds 60 --busy 4      longer, with four busy loops
//   codec-rate --rate 32040               only that one
//
// For each rate it plays 440 Hz three times, with half a second of silence
// between: "steady" leaves the clock alone, "nudge" moves its fraction twice a
// second by one step, 0.1% and 0.5%, and "jump" goes to the kernel's own
// setting and back, which makes the clock lock again. Listen for clicks, or
// record it and let codec_rate.py look.
//
// The kernel only opens the codec at its usual rates. So this opens the usual
// rate nearest to the wanted one and then writes the two words of the sound
// PLL, which feeds nothing but sound. It refuses unless they hold exactly what
// the kernel sets, and always puts them back. Like a game it wakes once a
// refresh and writes one refresh of sound, with --spare milliseconds left over.
//
// Prints one JSON line. The menu must be on screen and silent for five
// seconds, or the sound server still has the codec. Build and use: README.md.
#define _GNU_SOURCE
#include <fcntl.h>
#include <math.h>
#include <sound/asound.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include "lab-guard.h"

#define MS 1000000ll
#define CCU_PAGE 0x03001000
#define PLL (0x078 / 4)
#define FRACTION (0x178 / 4)
#define LOCKED (1u << 28)
#define PARTS 0x003fff00u                       /* N - 1 at bit 8, M - 1 at bit 16 */
#define STEPS 131072                            /* of the fraction, bits 0 to 16 */
#define REFRESH (813 * 533 / 26e6)              /* seconds */
#define PERIOD 256
#define PERIODS 16
#define RING (PERIOD * PERIODS)

/* What ccu-sun50i-h616.c sets for the two families, and how fast that is. */
struct clock { unsigned n, m, fraction; };
static const struct clock usual[] = { { 40, 5, 0x1eb85 }, { 22, 3, 0x1288d } };
static const struct { unsigned rate, carrier, family; } rates[] = {
    { 32040, 32000, 0 }, { 32768, 32000, 0 }, { 44100, 44100, 1 }, { 48000, 48000, 0 }, { 65536, 96000, 0 } };
#define RATES (sizeof(rates) / sizeof(*rates))
static const char *const tests[] = { "steady", "nudge", "jump" };

/* Shared, so the waiting half can put the clock back. */
static struct { uint32_t pll, fraction; bool moved; } *kept;
static volatile uint32_t *ccu;
static const char *device = "/dev/snd/pcmC0D0p";
static int pcm = -1, busy;
static unsigned only;
static double seconds = 15, spare_ms = 4, level = 0.1;
static int16_t *ring;

static int fail(const char *what)
{
    fprintf(stderr, "codec-rate: %s\n", what);
    return 1;
}

static double mhz(struct clock c)
{
    return 24.0 * (c.n + c.fraction / (double)STEPS) / c.m;
}

/* The setting for a wanted speed: N within what the kernel itself uses, and
 * room for half a percent either way without touching N. */
static bool nearest(double want, struct clock *c)
{
    for (c->m = 1; c->m <= 63; c->m++) {
        double n = want * c->m / 24, part = n - floor(n);
        if (n < 22.57 || n > 41 || part < n * 0.0055 || part > 1 - n * 0.0055)
            continue;
        c->n = (unsigned)n;
        c->fraction = (unsigned)lround(part * STEPS);
        return true;
    }
    return false;
}

static void write_word(int word, uint32_t value)
{
    ccu[word] = value;
    (void)ccu[word];                            /* wait until it is there */
}

/* Milliseconds until the PLL says it is locked, -1 if it never does. */
static double set_clock(uint32_t parts, uint32_t fraction)
{
    int64_t start = now_ns();
    kept->moved = true;
    write_word(FRACTION, (ccu[FRACTION] & ~(uint32_t)(STEPS - 1)) | fraction);
    if ((ccu[PLL] & PARTS) != parts)
        write_word(PLL, (ccu[PLL] & ~PARTS) | parts);
    while (!(ccu[PLL] & LOCKED))
        if (now_ns() - start > 100 * MS)
            return -1;
    return (double)(now_ns() - start) / MS;
}

static uint32_t parts(struct clock c) { return (c.n - 1) << 8 | (c.m - 1) << 16; }

static void put_back(void)
{
    if (kept->moved) {
        set_clock(kept->pll & PARTS, kept->fraction & (STEPS - 1));
        kept->moved = false;
    }
}

static void only_value(struct snd_pcm_hw_params *p, int which, unsigned value)
{
    p->intervals[which - SNDRV_PCM_HW_PARAM_FIRST_INTERVAL] = (struct snd_interval){ .min = value, .max = value, .integer = 1 };
}

static void only_bit(struct snd_pcm_hw_params *p, int which, unsigned bit)
{
    struct snd_mask *m = &p->masks[which - SNDRV_PCM_HW_PARAM_FIRST_MASK];
    memset(m, 0, sizeof(*m));
    m->bits[bit / 32] = 1u << bit % 32;
}

static bool sync_ring(struct snd_pcm_sync_ptr *s, unsigned flags)
{
    s->flags = flags;
    return !ioctl(pcm, SNDRV_PCM_IOCTL_SYNC_PTR, s);
}

static const char *open_codec(unsigned rate, unsigned long *boundary)
{
    struct snd_pcm_hw_params hw;
    int version = SNDRV_PCM_VERSION;
    pcm = open(device, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (pcm < 0)
        return errno == EBUSY ? "something has the codec. Wait five silent seconds in the menu" : "no codec";
    memset(&hw, 0, sizeof(hw));
    memset(hw.masks, 0xff, sizeof(hw.masks));
    for (unsigned i = 0; i < sizeof(hw.intervals) / sizeof(*hw.intervals); i++)
        hw.intervals[i].max = ~0u;
    hw.rmask = ~0u;
    hw.info = ~0u;
    only_bit(&hw, SNDRV_PCM_HW_PARAM_ACCESS, SNDRV_PCM_ACCESS_MMAP_INTERLEAVED);
    only_bit(&hw, SNDRV_PCM_HW_PARAM_FORMAT, SNDRV_PCM_FORMAT_S16_LE);
    only_bit(&hw, SNDRV_PCM_HW_PARAM_SUBFORMAT, SNDRV_PCM_SUBFORMAT_STD);
    only_value(&hw, SNDRV_PCM_HW_PARAM_CHANNELS, 2);
    only_value(&hw, SNDRV_PCM_HW_PARAM_RATE, rate);
    only_value(&hw, SNDRV_PCM_HW_PARAM_PERIOD_SIZE, PERIOD);
    only_value(&hw, SNDRV_PCM_HW_PARAM_PERIODS, PERIODS);
    ioctl(pcm, SNDRV_PCM_IOCTL_USER_PVERSION, &version);
    if (ioctl(pcm, SNDRV_PCM_IOCTL_HW_PARAMS, &hw))
        return "the codec refused the rate or the ring";
    /* It never stops by itself. A late write is counted here instead. */
    *boundary = RING;
    while (*boundary * 2 <= 0x7fffffffffffffffUL - RING)
        *boundary *= 2;
    struct snd_pcm_sw_params sw = { .tstamp_mode = SNDRV_PCM_TSTAMP_ENABLE, .tstamp_type = SNDRV_PCM_TSTAMP_TYPE_MONOTONIC,
        .proto = SNDRV_PCM_VERSION, .period_step = 1, .avail_min = PERIOD, .xfer_align = 1,
        .start_threshold = *boundary, .stop_threshold = *boundary, .boundary = *boundary };
    if (ioctl(pcm, SNDRV_PCM_IOCTL_SW_PARAMS, &sw))
        return "the codec refused its settings";
    *boundary = sw.boundary;
    ring = mmap(NULL, RING * 4, PROT_READ | PROT_WRITE, MAP_SHARED, pcm, SNDRV_PCM_MMAP_OFFSET_DATA);
    if (ring == MAP_FAILED)
        return "the codec's ring can't be mapped";
    memset(ring, 0, RING * 4);
    return ioctl(pcm, SNDRV_PCM_IOCTL_PREPARE) ? "the codec did not get ready" : NULL;
}

static void close_codec(void)
{
    ioctl(pcm, SNDRV_PCM_IOCTL_DROP);
    munmap(ring, RING * 4);
    close(pcm);
    pcm = -1;
}

/* One rate, one test: half a second of silence, the tone, silence again. */
static const char *play(unsigned index, unsigned test, bool *comma)
{
    unsigned rate = rates[index].rate, carrier = rates[index].carrier;
    struct clock own = usual[rates[index].family], want;
    struct snd_pcm_sync_ptr s;
    unsigned long boundary;
    const char *wrong = open_codec(carrier, &boundary);
    if (wrong)
        return wrong;

    uint32_t pll = ccu[PLL], fraction = ccu[FRACTION];
    if ((pll & PARTS) != parts(own) || (fraction & (STEPS - 1)) != own.fraction || !(pll >> 24 & 1) || !(fraction >> 31))
        return "the sound clock is not as the kernel sets it. Nothing was changed";
    if (!nearest(mhz(own) * rate / carrier, &want))
        return "no setting for that rate";
    kept->pll = pll;
    kept->fraction = fraction;
    double lock = set_clock(parts(want), want.fraction), worst_lock = lock;
    if (lock < 0)
        return "the sound clock did not lock";
    double exact = carrier * mhz(want) / mhz(own);

    long tone = lround(seconds * rate), silence = rate / 2, all = tone + silence * 2, written = 0;
    long fade = rate / 100, quantum = (long)ceil(REFRESH * rate), spare = lround(spare_ms * rate / 1000);
    long gaps = 0, least = RING, moves = 0, first_at = 0, last_at = 0, heard = 0;
    int64_t first_time = 0, last_time = 0, start = 0;
    double phase = 0, turn = 2 * M_PI * 440 / rate, late = 0;
    unsigned long last_pointer = 0;
    memset(&s, 0, sizeof(s));
    if (!sync_ring(&s, SNDRV_PCM_SYNC_PTR_APPL | SNDRV_PCM_SYNC_PTR_AVAIL_MIN))
        return "the codec gives no position";
    unsigned long base = s.c.control.appl_ptr;

    for (long tick = 0; heard < all; tick++) {
        if (tick) {
            int64_t due = start + (int64_t)((double)tick * REFRESH * 1e9);
            sleep_until(due);
            double over = (double)(now_ns() - due) / MS;
            late = over > late ? over : late;
            if (!sync_ring(&s, SNDRV_PCM_SYNC_PTR_HWSYNC | SNDRV_PCM_SYNC_PTR_APPL | SNDRV_PCM_SYNC_PTR_AVAIL_MIN) ||
                s.s.status.state != SNDRV_PCM_STATE_RUNNING)
                return "the codec stopped";
            heard += (long)((s.s.status.hw_ptr + boundary - last_pointer) % boundary);
            last_pointer = s.s.status.hw_ptr;
            /* The clock test. Leave out the start, where the DMA fills the codec. */
            last_time = s.s.status.tstamp.tv_sec * 1000000000ll + s.s.status.tstamp.tv_nsec;
            last_at = heard;
            if (!first_time && heard > silence / 2)
                first_time = last_time, first_at = heard;
            long left = written - heard;
            if (heard < silence + tone) {
                least = left < least ? left : least;
                if (left < 0) {                 /* old sound was heard */
                    gaps++;
                    written = heard;
                }
            }
            if (test && heard > silence + rate / 4 && heard < silence + tone - rate / 4 && tick % 30 == 0) {
                /* One step first, then parts of the whole. Every second move goes home. */
                static const double by[] = { 0, 0, 0.001, 0, -0.001, 0, 0.005, 0, -0.005, 0 };
                double step = moves % 10 ? (want.n * (double)STEPS + want.fraction) * by[moves % 10] : 1;
                if (test == 1)
                    lock = set_clock(parts(want), (uint32_t)lround(want.fraction + step));
                else
                    lock = moves & 1 ? set_clock(parts(want), want.fraction) : set_clock(parts(own), own.fraction);
                if (lock < 0)
                    return "the sound clock did not lock";
                worst_lock = lock > worst_lock ? lock : worst_lock;
                moves++;
            }
        }
        for (long until = heard + quantum + spare; written < until; written++) {
            long t = written - silence;
            double v = 0;
            if (t >= 0 && t < tone) {
                double soft = t < fade ? (double)t / (double)fade : tone - t < fade ? (double)(tone - t) / (double)fade : 1;
                v = sin(phase) * soft * level * 32767;
                phase += turn;
                phase -= phase > 2 * M_PI ? 2 * M_PI : 0;
            }
            ring[written % RING * 2] = ring[written % RING * 2 + 1] = (int16_t)lround(v);
        }
        __sync_synchronize();
        s.c.control.appl_ptr = (base + (unsigned long)written) % boundary;
        if (!sync_ring(&s, SNDRV_PCM_SYNC_PTR_AVAIL_MIN))
            return "the codec took no sound";
        if (!tick) {
            last_pointer = s.s.status.hw_ptr;
            if (ioctl(pcm, SNDRV_PCM_IOCTL_START))
                return "the codec did not start";
            start = now_ns();
        }
    }
    put_back();
    close_codec();
    double measured = last_time > first_time ? (double)(last_at - first_at) * 1e9 / (double)(last_time - first_time) : 0;
    printf("%s{\"rate\":%u,\"test\":\"%s\",\"opened\":%u,\"n\":%u,\"m\":%u,\"fraction\":%u,\"set_hz\":%.4f,"
           "\"measured_hz\":%.2f,\"moves\":%ld,\"lock_ms\":%.3f,\"gaps\":%ld,\"least_left_ms\":%.2f,\"woke_late_ms\":%.3f}",
           *comma ? "," : "", rate, tests[test], carrier, want.n, want.m, want.fraction, exact, measured, moves,
           worst_lock, gaps, (double)least * 1000 / rate, late);
    *comma = true;
    return NULL;
}

static int run(void)
{
    bool comma = false;
    if (!start_busy(busy))
        return fail("could not start the busy loops");
    printf("{\"spare_ms\":%.1f,\"busy\":%d,\"plays\":[", spare_ms, busy);
    for (unsigned i = 0; i < RATES; i++)
        for (unsigned test = 0; test < 3 && (!only || only == rates[i].rate); test++) {
            const char *wrong = play(i, test, &comma);
            if (wrong)
                return fail(wrong);
        }
    printf("]");
    fflush(stdout);
    return 0;
}

int main(int argc, char **argv)
{
    const char *memory = "/dev/mem";
    int plays = 0;
    for (int i = 1; i < argc; i += 2) {
        const char *value = i + 1 < argc ? argv[i + 1] : "";
        bool ok = false;
        if (!strcmp(argv[i], "--seconds")) ok = (seconds = atof(value)) >= 1 && seconds <= 600;
        else if (!strcmp(argv[i], "--spare")) ok = (spare_ms = atof(value)) >= 0.5 && spare_ms <= 20;
        else if (!strcmp(argv[i], "--level")) ok = (level = atof(value)) > 0 && level <= 0.5;
        else if (!strcmp(argv[i], "--busy")) ok = *value && (busy = atoi(value)) >= 0 && busy <= 8;
        else if (!strcmp(argv[i], "--rate")) only = (unsigned)atoi(value), ok = only != 0;
        else if (!strcmp(argv[i], "--device")) ok = *(device = value) != 0;
        else if (!strcmp(argv[i], "--memory")) ok = *(memory = value) != 0;
        if (!ok)
            return fail("usage: codec-rate [--rate HZ] [--seconds N] [--spare MS] [--level 0..0.5] [--busy N]"), 2;
    }
    for (unsigned i = 0; i < RATES; i++)
        plays += !only || only == rates[i].rate ? 3 : 0;
    if (!plays)
        return fail("the rates are 32040, 32768, 44100, 48000 and 65536"), 2;
    int mem = open(memory, O_RDWR | O_SYNC | O_CLOEXEC);
    ccu = mem < 0 ? MAP_FAILED : mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, mem, strcmp(memory, "/dev/mem") ? 0 : CCU_PAGE);
    kept = mmap(NULL, sizeof(*kept), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (ccu == MAP_FAILED || kept == MAP_FAILED)
        return fail("no access to the sound clock. Run it as root");

    const char *stopped = guarded(run, plays * (seconds + 2) + 10);
    put_back();
    bool restored = !kept->pll || ((ccu[PLL] & PARTS) == (kept->pll & PARTS) && ccu[FRACTION] == kept->fraction);
    if (stopped)
        printf("\n{\"stopped\":\"%s\",\"restored\":%s}\n", stopped, restored ? "true" : "false");
    else
        printf(",\"restored\":%s}\n", restored ? "true" : "false");
    if (!restored)
        fail("the sound clock did not come back. Restart the handheld");
    return !stopped && restored ? 0 : 1;
}
