/* What a sleeping core costs to wake, with and without its power-down state
 * (docs/IDLE_POWER.md). Lab only, never in SYSTEM, never on unit C.
 *
 *   core-wake [--core 1|2|3] [--wakes N]
 *
 * A thread on core 0 wakes one on the chosen core every 10 to 20 ms, then the
 * chosen core's own timer does. Three arms, in the order a b c c b a:
 *
 *   off    the power-down state off, as on every card today
 *   rest   the state on
 *   held   the state on while a zero latency request is held, as for a game
 *
 * One JSON line: per arm the time from the wake to the first instruction, the
 * time of the same small job right after it (cold caches show there), and the
 * instructions the core ran per wake, sleep and wake paths included. The state
 * is put back at the end. A kernel or loader without it gets only "off". */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/perf_event.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/eventfd.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

#define MAX_WAKES 2000
#define JOB_BYTES 16384
enum { OFF, REST, HELD, ARMS };
static const char *const names[ARMS] = { "off", "rest", "held" };

struct result {
    uint32_t wake[MAX_WAKES * 2], timer[MAX_WAKES * 2], job[MAX_WAKES * 4];
    unsigned wakes, timers, jobs;
    uint64_t instructions, entered, slept_ns, window_ns;
};
static struct result results[ARMS];
static struct result *now_in;
static int core = 1, wakes = 200, door = -1, back = -1;
static _Atomic uint64_t rung;
static _Atomic bool finished;
static char state_file[96], had[8];
static volatile sig_atomic_t stopped;
static unsigned char job_bytes[JOB_BYTES] __attribute__((aligned(64)));

static void put_back(void)
{
    int fd;
    if (*had && (fd = open(state_file, O_WRONLY)) >= 0) {
        if (write(fd, had, strlen(had)) < 0)
            perror(state_file);
        close(fd);
    }
}

static _Noreturn void die(const char *what)
{
    perror(what);
    put_back();
    exit(1);
}

static void on_signal(int number)
{
    (void)number;
    stopped = 1;
}

static uint64_t now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
}

static void sleep_until(uint64_t at)
{
    struct timespec t = { (time_t)(at / 1000000000ull), (long)(at % 1000000000ull) };
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL) == EINTR)
        ;
}

static uint64_t number(const char *name)
{
    char path[96], text[32] = "";
    snprintf(path, sizeof(path), "/sys/devices/system/cpu/cpu%d/cpuidle/state1/%s", core, name);
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return 0;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    return n > 0 ? strtoull(text, NULL, 10) : 0;
}

static void pin(int cpu)
{
    cpu_set_t set;
    struct sched_param p = { .sched_priority = 60 };
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    if (sched_setaffinity(0, sizeof(set), &set) || sched_setscheduler(0, SCHED_FIFO, &p))
        die("pin");
}

static uint32_t since(uint64_t start)
{
    uint64_t t = now() - start;
    return t > UINT32_MAX ? UINT32_MAX : (uint32_t)t;
}

/* The same reads after every wake. Whatever the caches lost shows as time. */
static void work(void)
{
    uint64_t start = now();
    unsigned sum = 0;
    for (int i = 0; i < JOB_BYTES; i += 64)
        sum += *(volatile unsigned char *)&job_bytes[i];
    job_bytes[0] = (unsigned char)sum;
    now_in->job[now_in->jobs++] = since(start);
}

static void *sleeper(void *unused)
{
    uint64_t one;
    pin(core);
    while (read(door, &one, sizeof(one)) == sizeof(one) && !finished) {
        if (one == 1) {
            now_in->wake[now_in->wakes++] = since(rung);
            work();
        } else {
            /* This core's own timer, which its power-down state hands to
             * another core. */
            for (int i = 0; i < wakes && !stopped; i++) {
                uint64_t at = now() + 10000000ull + (uint64_t)(i * 7919 % 10000) * 1000;
                sleep_until(at);
                now_in->timer[now_in->timers++] = since(at);
                work();
            }
        }
        one = 1;
        if (write(back, &one, sizeof(one)) != sizeof(one))
            die("back");
    }
    return unused;
}

static void ring(uint64_t what)
{
    uint64_t answer;
    rung = now();
    if (write(door, &what, sizeof(what)) != sizeof(what) || read(back, &answer, sizeof(answer)) != sizeof(answer))
        die("eventfd");
}

static int by_size(const void *a, const void *b)
{
    uint32_t x = *(const uint32_t *)a, y = *(const uint32_t *)b;
    return (x > y) - (x < y);
}

static void spread(const char *name, uint32_t *values, unsigned n)
{
    qsort(values, n, sizeof(*values), by_size);
    printf("\"%s\":{\"p50\":%.1f,\"p99\":%.1f,\"max\":%.1f}", name, values[n / 2] / 1e3,
           values[(size_t)n * 99 / 100] / 1e3, values[n - 1] / 1e3);
}

int main(int argc, char **argv)
{
    static const int order[] = { OFF, REST, HELD, HELD, REST, OFF };
    pthread_t thread;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--core") && ++i < argc)
            core = atoi(argv[i]);
        else if (!strcmp(argv[i], "--wakes") && ++i < argc)
            wakes = atoi(argv[i]);
        else
            core = 0;
    }
    /* Core 0 takes every device interrupt and never uses the state. */
    if (core < 1 || core > 3 || wakes < 1 || wakes > MAX_WAKES) {
        fprintf(stderr, "usage: core-wake [--core 1|2|3] [--wakes 1..%d]\n", MAX_WAKES);
        return 2;
    }
    snprintf(state_file, sizeof(state_file), "/sys/devices/system/cpu/cpu%d/cpuidle/state1/disable", core);
    int fd = open(state_file, O_RDONLY);
    bool state = fd >= 0;
    if (state) {
        if (read(fd, had, sizeof(had) - 1) <= 0)
            die(state_file);
        close(fd);
    }
    struct sigaction action = { .sa_handler = on_signal };
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
    struct perf_event_attr a = { .type = PERF_TYPE_HARDWARE, .size = sizeof(a),
                                 .config = PERF_COUNT_HW_INSTRUCTIONS };
    int counter = (int)syscall(SYS_perf_event_open, &a, -1, core, -1, PERF_FLAG_FD_CLOEXEC);
    door = eventfd(0, EFD_CLOEXEC);
    back = eventfd(0, EFD_CLOEXEC);
    if (door < 0 || back < 0 || (errno = pthread_create(&thread, NULL, sleeper, NULL)))
        die("start");
    pin(0);
    for (size_t step = 0; step < sizeof(order) / sizeof(*order) && !stopped; step++) {
        int arm = order[step], hold = -1;
        const int32_t none = 0;
        uint64_t before = 0, after = 0;
        if (arm != OFF && !state)
            continue;
        if (state) {
            if ((fd = open(state_file, O_WRONLY)) < 0 || write(fd, arm == OFF ? "1" : "0", 1) != 1)
                die(state_file);
            close(fd);
        }
        if (arm == HELD && ((hold = open("/dev/cpu_dma_latency", O_WRONLY | O_CLOEXEC)) < 0 ||
                            write(hold, &none, sizeof(none)) != sizeof(none)))
            die("/dev/cpu_dma_latency");
        sleep_until(now() + 200000000ull);
        now_in = &results[arm];
        if (counter >= 0 && read(counter, &before, sizeof(before)) != sizeof(before))
            before = 0;
        uint64_t entered = number("usage"), slept = number("time"), start = now();
        for (int i = 0; i < wakes && !stopped; i++) {
            sleep_until(now() + 10000000ull + (uint64_t)(i * 7919 % 10000) * 1000);
            ring(1);
        }
        ring(2);
        now_in->window_ns += now() - start;
        now_in->entered += number("usage") - entered;
        now_in->slept_ns += (number("time") - slept) * 1000;
        if (counter >= 0 && read(counter, &after, sizeof(after)) == sizeof(after))
            now_in->instructions += after - before;
        if (hold >= 0)
            close(hold);
    }
    finished = true;
    rung = 1;
    if (write(door, &(uint64_t){ 1 }, 8) == 8)
        pthread_join(thread, NULL);
    put_back();
    if (stopped)
        return 1;
    printf("{\"core_wake\":1,\"core\":%d,\"wakes\":%d,\"arms\":{", core, wakes);
    for (int i = 0; i < (state ? ARMS : 1); i++) {
        struct result *r = &results[i];
        printf("%s\"%s\":{\"powered_down_pct\":%.1f,\"power_downs\":%llu,\"instructions_per_wake\":%.0f,", i ? "," : "",
               names[i], 100.0 * (double)r->slept_ns / (double)r->window_ns, (unsigned long long)r->entered,
               (double)r->instructions / (r->wakes + r->timers));
        spread("wake_us", r->wake, r->wakes);
        putchar(',');
        spread("timer_us", r->timer, r->timers);
        putchar(',');
        spread("job_us", r->job, r->jobs);
        putchar('}');
    }
    printf("}}\n");
    return 0;
}
