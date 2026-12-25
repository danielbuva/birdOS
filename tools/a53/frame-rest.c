/* Does a frame have power to give (docs/FRAME_POWER.md)? Lab only, never in
 * SYSTEM. As root, the menu on the screen, no game:
 *
 *   frame-rest --label b-cable         first: what an idle chip saves at the
 *                                      lowest voltage. 24 minutes, 12 step changes
 *   frame-rest --arms top,frame,rest   then, if that was enough: a step down and
 *                                      up in every frame. 24 minutes
 *   frame-rest --arms top,frame,cap    the lowest voltage all the time, beside it
 *   frame-rest --arms top,park,frame   what two switched-off cores save
 *
 * It plays a game's loop without a game: every refresh one thread on core 1
 * works for --work-us at full speed and then sleeps. Each arm is one window of
 * --seconds, the first --settle of them not counted:
 *
 *   top    nothing runs, the top step, as a game holds it today
 *   low    nothing runs, the fastest step of the lowest voltage
 *   park   nothing runs, the top step, cores 2 and 3 switched off
 *   frame  the loop at the top step: the known work, the yardstick for the rest
 *   rest   the loop, but after the work the lowest voltage, and the top step
 *          again --budget-us before the next frame's work is due
 *   cap    the loop at the lowest voltage all the time
 *
 * At most three arms in a run, in an order that favours none of them. With
 * three, A B and C, it is the six orders ABC BCA CAB ACB CBA BAC after one
 * window of C that is not kept. Every arm then follows each of the others
 * three times, stands in each place of an order twice, and has the same mean
 * time. So a meter that drifts, a case that warms slowly and the heat that the
 * arm before left behind all cancel out of every comparison between arms,
 * whether the thermometer had settled or not.
 *
 * The meters are the chip's own thermometers, the battery's voltage and the
 * cable's voltage: none reads milliwatts, all three are compared with what the
 * known work does to them (frame_power.py read). A thread of its own on core 0
 * reads them, four times a second at a moment that has nothing to do with the
 * frame, so that a voltage is as likely to be read during the work as the work
 * is long.
 *
 * Only steps the kernel offers, through its own `userspace` governor, whose
 * write returns when the voltage and the clock have arrived: that time is the
 * step change. A second process waits and puts the governor and the cores
 * back whatever ends the first. One JSON line. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>

/* The steps and their voltages have one home, the launch owner's. */
#define BIRD_RUN "/run/bird"
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "lab-guard.h"
#include "../system/bird-perf.h"
#pragma GCC diagnostic pop

#define CPU "/sys/devices/system/cpu/cpufreq/policy0/"
#define CORE "/sys/devices/system/cpu/cpu%d/online"
#define ZONE "/sys/class/thermal/thermal_zone%d/"
#define BATTERY "/sys/class/power_supply/battery/"
#define USB "/sys/class/power_supply/axp20x-usb/"
#define GAME BIRD_RUN "/content-session.pid"
#define PERIOD_NS (813ll * 533 * 1000000 / 26000)   /* the panel: 26 MHz over 813 x 533 */
#define SAMPLE_NS 250000000ll                        /* the thermometers renew this often */
#define VOLTS_EVERY 4                               /* the power chip's bus: once a second */
#define ZONES 4
#define MAX_WINDOWS 96
#define MAX_FRAMES 16384
#define STOP_MC 85000
#define START_MC 65000
#define MIN_CHARGE 20

#define MOST 3                                      /* arms in a run */

enum { TOP, LOW, PARK, FRAME, REST, CAP, ARMS };
static const char *const arm_names[ARMS] = { "top", "low", "park", "frame", "rest", "cap" };

/* The orders of a round for one, two and three arms (a Williams design). */
static const int orders_of[MOST] = { 1, 2, 6 };
static const signed char orders[MOST][6][MOST] = {
    { { 0 } },
    { { 0, 1 }, { 1, 0 } },
    { { 0, 1, 2 }, { 1, 2, 0 }, { 2, 0, 1 }, { 0, 2, 1 }, { 2, 1, 0 }, { 1, 0, 2 } },
};

struct spread { unsigned n; long long p50, p99, max; };
struct window {
    int arm, round, block, after;                   /* after: the arm of the window before */
    unsigned samples, volts, frames, late;
    long long late_max, top_ms, low_ms, changes;
    double zone[ZONES], battery_uv, usb_uv, charge_ua;
    struct spread sprint, up, down, start;
    char status[24];
};
static struct shared {
    unsigned done;
    long long loops;
    char ended[128];
    struct window w[MAX_WINDOWS];
} *out;

static char root[160], governor[32], label[64] = "";
static unsigned top_khz, low_khz, top_uv, low_uv;
static int seconds = 75, settle = 25, rounds = 1, work_us = 2000, budget_us = 1500;
static int plan[MOST], planned, speed_fd = -1;
static bool parked;
static volatile unsigned long long sink;
static pthread_mutex_t meter_lock = PTHREAD_MUTEX_INITIALIZER;
static struct window *counted_in;                   /* the window the meters count for, if any */
static volatile bool metered;                       /* the meters have been read once */
static unsigned sprint_ns[MAX_FRAMES], up_ns[MAX_FRAMES], down_ns[MAX_FRAMES], start_ns[MAX_FRAMES];

static const char *at(const char *format, ...)
{
    static __thread char path[4][256];               /* the meters' thread asks too */
    static __thread unsigned turn;
    char *p = path[turn++ % 4];
    va_list args;
    size_t used = (size_t)snprintf(p, sizeof(path[0]), "%s", root);
    va_start(args, format);
    vsnprintf(p + used, sizeof(path[0]) - used, format, args);
    va_end(args);
    return p;
}

static bool get(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, text, size - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    text[n] = 0;
    text[strcspn(text, "\n")] = 0;
    return true;
}

static long long number(const char *path, long long or)
{
    char text[32];
    return get(path, text, sizeof(text)) ? atoll(text) : or;
}

static bool put(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    bool ok = fd >= 0 && write(fd, text, strlen(text)) == (ssize_t)strlen(text);
    if (fd >= 0)
        close(fd);
    return ok;
}

static _Noreturn void stop(const char *why)
{
    snprintf(out->ended, sizeof(out->ended), "%s", why);
    _exit(2);
}

/* One step change. The write returns when the voltage and the clock are there. */
static long long speed(unsigned khz)
{
    char text[16];
    int n = snprintf(text, sizeof(text), "%u\n", khz);
    long long start = now_ns();
    if (pwrite(speed_fd, text, (size_t)n, 0) != n)
        stop("the kernel refused a step");
    return now_ns() - start;
}

/* Work that touches no memory, so that its time follows the clock alone. */
static void spin(long long loops)
{
    unsigned long long x = 88172645463325252ull;
    for (long long i = 0; i < loops; i++) {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
    }
    sink = x;
}

static int by_size(const void *a, const void *b)
{
    unsigned x = *(const unsigned *)a, y = *(const unsigned *)b;
    return x < y ? -1 : x > y;
}

static struct spread spread_of(unsigned *values, unsigned n)
{
    struct spread s = { .n = n };
    if (!n)
        return s;
    qsort(values, n, sizeof(*values), by_size);
    s.p50 = values[n / 2];
    s.p99 = values[(unsigned long long)n * 99 / 100];
    s.max = values[n - 1];
    return s;
}

/* Milliseconds the policy spent at the two steps, and its changes so far. */
static void residency(long long *top_ms, long long *low_ms, long long *changes)
{
    char text[1024];                                /* a table: get() would stop at its first line */
    int fd = open(at(CPU "stats/time_in_state"), O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, text, sizeof(text) - 1);
    if (fd >= 0)
        close(fd);
    text[n > 0 ? n : 0] = 0;
    *top_ms = *low_ms = 0;
    *changes = number(at(CPU "stats/total_trans"), 0);
    for (char *line = strtok(text, "\n"); line; line = strtok(NULL, "\n")) {
        unsigned khz;
        long long ticks;
        if (sscanf(line, "%u %lld", &khz, &ticks) != 2)
            continue;
        if (khz == top_khz)
            *top_ms = ticks * 10;
        if (khz == low_khz)
            *low_ms = ticks * 10;
    }
}

/* The meters, and the limits that end the run. */
static void sample(bool volts)
{
    char text[32];
    long long mc[ZONES], battery = 0, usb = 0, charge = 0;
    for (int i = 0; i < ZONES; i++)
        if ((mc[i] = number(at(ZONE "temp", i), 0)) >= STOP_MC)
            stop("a thermometer reached 85 degrees");
    if (!access(at(GAME), F_OK))
        stop("a game started");
    if (volts) {
        if (number(at(BATTERY "capacity"), 100) < MIN_CHARGE)
            stop("the battery is under 20%");
        if (get(at(BATTERY "health"), text, sizeof(text)) && strcmp(text, "Good"))
            stop("the battery does not report good health");
        battery = number(at(BATTERY "voltage_now"), 0);
        usb = number(at(USB "voltage_now"), 0);
        charge = number(at(BATTERY "current_now"), 0);
    }
    pthread_mutex_lock(&meter_lock);
    struct window *w = counted_in;
    if (w) {
        for (int i = 0; i < ZONES; i++)
            w->zone[i] += (double)mc[i];
        w->samples++;
        if (volts) {
            w->battery_uv += (double)battery;
            w->usb_uv += (double)usb;
            w->charge_ua += (double)charge;
            w->volts++;
        }
    }
    pthread_mutex_unlock(&meter_lock);
    metered = true;
}

static void *meter(void *unused)
{
    cpu_set_t set;
    unsigned long long x = 2463534242ull;
    (void)unused;
    CPU_ZERO(&set);
    CPU_SET(0, &set);
    sched_setaffinity(0, sizeof(set), &set);
    for (long long next = now_ns(), turn = 0;; turn++) {
        sleep_until(next);
        sample(turn % VOLTS_EVERY == 0);
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        next += SAMPLE_NS + (long long)(x % (unsigned long long)PERIOD_NS);
    }
    return NULL;
}

static void count_for(struct window *w)
{
    pthread_mutex_lock(&meter_lock);
    counted_in = w;
    pthread_mutex_unlock(&meter_lock);
}

static void cores(bool on)
{
    for (int core = 2; core <= 3; core++)
        if (!put(at(CORE, core), on ? "1\n" : "0\n") && !on)
            stop("a core would not switch off");
}

static void one_window(struct window *w, int arm, int round, int block, int after)
{
    long long begin = now_ns(), counted = begin + settle * 1000000000ll, end = begin + seconds * 1000000000ll;
    long long top0, low0, changes0, top1, low1, changes1;
    unsigned frames = 0, ups = 0, downs = 0;

    memset(w, 0, sizeof(*w));
    w->arm = arm;
    w->round = round;
    w->block = block;
    w->after = after;
    speed(arm == LOW || arm == CAP ? low_khz : top_khz);
    if (arm == PARK)
        cores(false);
    residency(&top0, &low0, &changes0);
    if (arm < FRAME) {                                  /* nothing runs: no wakeup of ours */
        sleep_until(counted);
        count_for(w);
        sleep_until(end);
    }
    for (long long next = begin; arm >= FRAME && next < end;) {
        sleep_until(next);
        long long started = now_ns();
        spin(out->loops);
        long long worked = now_ns();
        bool count = next >= counted && frames < MAX_FRAMES;
        if (count && !frames)
            count_for(w);
        if (count) {
            start_ns[frames] = (unsigned)(started - next);
            sprint_ns[frames] = (unsigned)(worked - started);
        }
        if (arm == REST) {
            long long took = speed(low_khz);
            if (count)
                down_ns[downs++] = (unsigned)took;
        }
        next += PERIOD_NS;
        if (arm == REST) {
            sleep_until(next - budget_us * 1000ll);
            long long took = speed(top_khz), back = now_ns();
            if (count) {
                up_ns[ups++] = (unsigned)took;
                if (back > next) {
                    w->late++;
                    if (back - next > w->late_max)
                        w->late_max = back - next;
                }
            }
        }
        frames += count;
    }
    count_for(NULL);
    residency(&top1, &low1, &changes1);
    speed(top_khz);
    if (arm == PARK)
        cores(true);
    w->frames = frames;
    w->top_ms = top1 - top0;
    w->low_ms = low1 - low0;
    w->changes = changes1 - changes0;
    w->sprint = spread_of(sprint_ns, frames);
    w->start = spread_of(start_ns, frames);
    w->up = spread_of(up_ns, ups);
    w->down = spread_of(down_ns, downs);
    for (int i = 0; i < ZONES && w->samples; i++)
        w->zone[i] /= w->samples;
    if (w->volts) {
        w->battery_uv /= w->volts;
        w->usb_uv /= w->volts;
        w->charge_ua /= w->volts;
    }
    if (!get(at(BATTERY "status"), w->status, sizeof(w->status)))
        strcpy(w->status, "unknown");
}

static int work(void)
{
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(1, &set);
    if (sched_setaffinity(0, sizeof(set), &set))
        stop("core 1 is not there");
    if (!put(at(CPU "scaling_governor"), "userspace\n"))
        stop("the kernel has no userspace governor");
    speed_fd = open(at(CPU "scaling_setspeed"), O_WRONLY | O_CLOEXEC);
    if (speed_fd < 0)
        stop("no scaling_setspeed");
    speed(top_khz);
    /* How many turns of the loop are --work-us at the top step: the fastest of
     * five, so that an interrupt does not shorten the work. */
    long long turns = 2000000, best = 0;
    for (int i = 0; i < 5; i++) {
        long long start = now_ns();
        spin(turns);
        long long took = now_ns() - start;
        if (!best || took < best)
            best = took;
    }
    out->loops = turns * work_us * 1000 / (best ? best : 1);
    pthread_t thread;
    if (pthread_create(&thread, NULL, meter, NULL))
        stop("no thread for the meters");
    while (!metered)                                /* and its limits hold before the first window */
        sleep_until(now_ns() + 1000000);
    /* The window that is not kept: the last order's last arm, so that the first
     * window follows an arm as every other window does. */
    const signed char (*order)[MOST] = orders[planned - 1];
    int count = orders_of[planned - 1], after = plan[order[count - 1][planned - 1]];
    struct window unkept;
    one_window(&unkept, after, 0, 0, after);
    for (int round = 0; round < rounds; round++)
        for (int block = 0; block < count; block++)
            for (int place = 0; place < planned; place++) {
                int arm = plan[order[block][place]];
                one_window(&out->w[out->done], arm, round, round * count + block, after);
                after = arm;
                out->done++;
            }
    strcpy(out->ended, "ok");
    return 0;
}

/* The unit's steps, and their voltages from the table we ship: the bin whose
 * steps are exactly the offered ones, as bird-perf.h finds it. */
static bool steps(void)
{
    char offered[192];
    unsigned have = 0;
    if (!get(at(CPU "scaling_available_frequencies"), offered, sizeof(offered)))
        return false;
    top_khz = (unsigned)number(at(CPU "scaling_max_freq"), 0);
    low_khz = perf_step(offered, 0);
    for (const char *p = offered; *p; p += strcspn(p, " "), p += strspn(p, " ")) {
        unsigned long khz = strtoul(p, NULL, 10);
        for (size_t i = 0; i < PERF_STEPS; i++)
            if (perf_steps[i].khz == khz)
                have |= 1u << i;
    }
    for (unsigned bin = 0; bin < 6 && !top_uv; bin++) {
        unsigned listed = 0, uv_top = 0, uv_low = 0;
        for (size_t i = 0; i < PERF_STEPS; i++) {
            if (!(perf_steps[i].bins >> bin & 1))
                continue;
            listed |= 1u << i;
            if (perf_steps[i].khz == top_khz)
                uv_top = perf_steps[i].uv[bin];
            if (perf_steps[i].khz == low_khz)
                uv_low = perf_steps[i].uv[bin];
        }
        if (listed == have && uv_top && uv_low) {
            top_uv = uv_top;
            low_uv = uv_low;
        }
    }
    return top_khz && low_khz && low_khz < top_khz && top_uv > low_uv;
}

static void print_spread(const char *name, const struct spread *s)
{
    printf(",\"%s\":{\"n\":%u,\"p50\":%lld,\"p99\":%lld,\"max\":%lld}", name, s->n, s->p50, s->p99, s->max);
}

static void report(const char *ended, bool restored)
{
    char zone[ZONES][32], online[16] = "", after[32] = "";
    get(at("/sys/devices/system/cpu/online"), online, sizeof(online));
    get(at(CPU "scaling_governor"), after, sizeof(after));
    printf("{\"tool\":\"frame-rest\",\"version\":2,\"label\":\"%s\",\"unit\":{\"top_khz\":%u,\"top_uv\":%u,"
           "\"low_khz\":%u,\"low_uv\":%u,\"governor\":\"%s\",\"online\":\"%s\",\"usb\":%lld,\"capacity\":%lld,\"zones\":[",
           label, top_khz, top_uv, low_khz, low_uv, governor, online, number(at(USB "online"), -1),
           number(at(BATTERY "capacity"), -1));
    for (int i = 0; i < ZONES; i++) {
        if (!get(at(ZONE "type", i), zone[i], sizeof(zone[i])))
            strcpy(zone[i], "");
        printf("%s\"%s\"", i ? "," : "", zone[i]);
    }
    printf("]},\"plan\":{\"seconds\":%d,\"settle\":%d,\"rounds\":%d,\"period_ns\":%lld,\"work_us\":%d,"
           "\"budget_us\":%d,\"loops\":%lld},\"windows\":[",
           seconds, settle, rounds, PERIOD_NS, work_us, budget_us, out->loops);
    for (unsigned i = 0; i < out->done; i++) {
        const struct window *w = &out->w[i];
        printf("%s{\"arm\":\"%s\",\"after\":\"%s\",\"round\":%d,\"block\":%d,\"samples\":%u,\"volts\":%u,\"zone_mc\":[%.1f,%.1f,%.1f,%.1f],\"battery_uv\":%.1f,"
               "\"usb_uv\":%.1f,\"charge_ua\":%.1f,\"status\":\"%s\",\"top_ms\":%lld,\"low_ms\":%lld,\"changes\":%lld,"
               "\"frames\":%u,\"late\":%u,\"late_max_ns\":%lld",
               i ? "," : "", arm_names[w->arm], arm_names[w->after], w->round, w->block, w->samples, w->volts, w->zone[0], w->zone[1], w->zone[2], w->zone[3],
               w->battery_uv, w->usb_uv, w->charge_ua, w->status, w->top_ms, w->low_ms, w->changes,
               w->frames, w->late, w->late_max);
        print_spread("sprint_ns", &w->sprint);
        print_spread("start_ns", &w->start);
        print_spread("up_ns", &w->up);
        print_spread("down_ns", &w->down);
        printf("}");
    }
    printf("],\"ended\":\"%s\",\"restored\":%s,\"governor_after\":\"%s\"}\n", ended, restored ? "true" : "false", after);
}

static int usage(void)
{
    fputs("usage: frame-rest [--seconds N] [--settle N] [--rounds N] [--work-us N] [--budget-us N]\n"
          "                  [--arms A[,B[,C]] of top low park frame rest cap] [--label TEXT] [--root DIR]\n", stderr);
    return 2;
}

int main(int argc, char **argv)
{
    char arms[96] = "top,low,frame", text[192];
    if (argc % 2 == 0)
        return usage();
    for (int i = 1; i < argc; i += 2) {
        const char *value = argv[i + 1];
        if (!strcmp(argv[i], "--seconds")) seconds = atoi(value);
        else if (!strcmp(argv[i], "--settle")) settle = atoi(value);
        else if (!strcmp(argv[i], "--rounds")) rounds = atoi(value);
        else if (!strcmp(argv[i], "--work-us")) work_us = atoi(value);
        else if (!strcmp(argv[i], "--budget-us")) budget_us = atoi(value);
        else if (!strcmp(argv[i], "--arms")) snprintf(arms, sizeof(arms), "%s", value);
        else if (!strcmp(argv[i], "--label")) snprintf(label, sizeof(label), "%s", value);
        else if (!strcmp(argv[i], "--root")) snprintf(root, sizeof(root), "%s", value);
        else return usage();
    }
    for (char *name = strtok(arms, ","); name; name = strtok(NULL, ",")) {
        int arm = 0;
        while (arm < ARMS && strcmp(name, arm_names[arm]))
            arm++;
        for (int i = 0; i < planned; i++)
            if (plan[i] == arm)
                return usage();
        if (arm == ARMS || planned == MOST)
            return usage();
        plan[planned++] = arm;
        parked |= arm == PARK;
    }
    int windows = planned ? rounds * orders_of[planned - 1] * planned : 0;
    if (strspn(label, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.") != strlen(label))
        return usage();
    if (!planned || rounds < 1 || rounds > MAX_WINDOWS || windows > MAX_WINDOWS || settle < 0 || seconds <= settle ||
        (seconds - settle) * 61 > MAX_FRAMES || work_us < 100 || work_us > 12000 || budget_us < 0 ||
        budget_us * 1000ll + work_us * 1000ll > PERIOD_NS - 1000000)
        return usage();

    /* Everything that could refuse does so before anything is changed. */
    if (!get(at(CPU "scaling_governor"), governor, sizeof(governor)) || !steps()) {
        fputs("frame-rest: no CPU steps that bird-perf.h knows\n", stderr);
        return 1;
    }
    if (!get(at(CPU "scaling_available_governors"), text, sizeof(text)) || !strstr(text, "userspace")) {
        fputs("frame-rest: the kernel has no userspace governor\n", stderr);
        return 1;
    }
    if (!access(at(GAME), F_OK)) {
        fputs("frame-rest: a game is running\n", stderr);
        return 1;
    }
    for (int i = 0; i < ZONES; i++)
        if (number(at(ZONE "temp", i), 0) >= START_MC) {
            fputs("frame-rest: too warm to start (65 degrees)\n", stderr);
            return 1;
        }
    if (number(at(BATTERY "capacity"), 100) < MIN_CHARGE) {
        fputs("frame-rest: the battery is under 20%\n", stderr);
        return 1;
    }
    out = mmap(NULL, sizeof(*out), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (out == MAP_FAILED)
        return 1;

    const char *ended = guarded(work, (windows + 1.0) * seconds + 30);
    /* Back as it was, whatever happened: the governor takes the clock again.
     * Unless somebody has taken it meanwhile: a game that starts sets its own
     * governor, and putting the menu's back would slow that game. */
    bool restored = true;
    if (parked)
        for (int core = 2; core <= 3; core++)
            restored &= put(at(CORE, core), "1\n");
    if (!get(at(CPU "scaling_governor"), text, sizeof(text)) || !strcmp(text, "userspace")) {
        if (!strcmp(governor, "userspace"))
            restored &= put(at(CPU "scaling_setspeed"), (snprintf(text, sizeof(text), "%u\n", top_khz), text));
        snprintf(text, sizeof(text), "%s\n", governor);
        restored &= put(at(CPU "scaling_governor"), text);
    }
    report(ended ? (*out->ended && strcmp(out->ended, "ok") ? out->ended : ended) : "ok", restored);
    return ended || !restored;
}
