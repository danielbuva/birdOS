// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * Does a core ever add wrong? A stopped A's kernel on 2026-12-27: one add gave
 * a wrong sum from two right inputs, on a core a timer had just woken. This
 * repeats that shape of work on all four cores, between sleeps and bursts of
 * load, and writes down any result that differs: core, clock, voltage, heat and
 * the wrong bits. It changes no voltage and no table.
 *
 *   sum-check [--step] [--minutes N] [--log FILE]
 *   sum-check --regs        print the state once and end, also during a game
 *
 * Every state shows the power chip's own registers, which it only reads
 * (AXP717): r81 bit 2 set is forced PWM on the processor's rail (clear: it may
 * drop to PFM at light load), r82 bit 0 set is the slow voltage ramp, r83 bits
 * 0 to 6 the voltage asked for, 500 mV plus 10 mV steps.
 *
 * Without --step the clock stays where a game holds it (governor performance).
 * With it the highest clock allowed moves through Linux's own steps every few
 * milliseconds. It holds the chip's watchdog, so a hang restarts the unit after
 * 16 s, and it puts the governor and the clock back when it ends. It ends on a
 * game, a battery under 20%, 80 C, a signal or its time. A closed SSH session
 * does not end it: the cable is meant to be moved.
 *
 * Build:  clang --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -static
 *         -nostdlib -ffreestanding -fno-builtin -fuse-ld=lld -o sum-check sum-check.c
 * --root DIR (files under DIR), --inject (one expected value wrong) and
 * --no-watchdog are for its host test.
 */
#include <stdint.h>
#include <stddef.h>

typedef uint64_t u64;
typedef int64_t s64;

static long sys(long n, long a, long b, long c, long d, long e, long f)
{
    register long x8 __asm__("x8") = n;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = f;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5) : "memory");
    return x0;
}

#define SYS3(n, a, b, c) sys(n, (long)(a), (long)(b), (long)(c), 0, 0, 0)

enum {
    IOCTL = 29, OPENAT = 56, CLOSE = 57, GETDENTS = 61, READ = 63, WRITE = 64, EXIT = 93, NANOSLEEP = 101,
    CLOCK = 113, AFFINITY = 122, KILL = 129, SIGACTION = 134, PRCTL = 167, GETCPU = 168, CLONE = 220, MMAP = 222,
    WAIT4 = 260
};

#define CORES 4

struct shared {
    volatile int stop, cool;
    volatile u64 rounds[CORES], wrong[CORES];
};

static struct shared *shared;
static const char *root = "", *log_path = "/storage/bird-data/Bird/log/sum-check.txt";
static int log_fd = -1, inject;
static volatile int signalled;

/* Text */

static size_t length(const char *s)
{
    size_t n = 0;
    while (s[n])
        n++;
    return n;
}

static int same(const char *a, const char *b)
{
    while (*a && *a == *b)
        a++, b++;
    return *a == *b;
}

struct line {
    char text[320];
    size_t n;
};

static void add_text(struct line *l, const char *s)
{
    while (*s && l->n < sizeof l->text - 1)
        l->text[l->n++] = *s++;
}

static void add_number(struct line *l, const char *name, u64 v)
{
    char digits[24];
    int n = sizeof digits - 1;
    digits[n] = 0;
    do
        digits[--n] = (char)('0' + v % 10);
    while (v /= 10);
    add_text(l, name);
    add_text(l, digits + n);
}

static void add_hex(struct line *l, const char *name, u64 v)
{
    char digits[17];
    for (int i = 0; i < 16; i++)
        digits[i] = "0123456789abcdef"[v >> (60 - 4 * i) & 15];
    digits[16] = 0;
    add_text(l, name);
    add_text(l, digits);
}

/* The log is opened for synchronous writes: a line is on the card when the
 * write returns, because the next thing may be a restart. */
static void say(struct line *l)
{
    l->text[l->n++] = '\n';
    sys(WRITE, 1, (long)l->text, (long)l->n, 0, 0, 0);
    if (log_fd >= 0)
        sys(WRITE, log_fd, (long)l->text, (long)l->n, 0, 0, 0);
    l->n = 0;
}

static void say_text(const char *s)
{
    struct line l = { .n = 0 };
    add_text(&l, s);
    say(&l);
}

/* Files, all below --root */

static int open_at(const char *path, int flags)
{
    char full[512];
    size_t n = 0;
    for (const char *p = root; *p && n < sizeof full - 1; p++)
        full[n++] = *p;
    for (const char *p = path; *p && n < sizeof full - 1; p++)
        full[n++] = *p;
    full[n] = 0;
    return (int)sys(OPENAT, -100, (long)full, flags, 0644, 0, 0);
}

static int read_text(const char *path, char *text, size_t size)
{
    int fd = open_at(path, 0);
    if (fd < 0)
        return -1;
    long n = SYS3(READ, fd, text, size - 1);
    SYS3(CLOSE, fd, 0, 0);
    if (n < 0)
        return -1;
    while (n && (text[n - 1] == '\n' || text[n - 1] == ' '))
        n--;
    text[n] = 0;
    return (int)n;
}

static u64 number(const char **p)
{
    u64 v = 0;
    while (**p >= '0' && **p <= '9')
        v = v * 10 + (u64)(*(*p)++ - '0');
    return v;
}

static u64 read_number(const char *path)
{
    char text[32];
    const char *p = text;
    return read_text(path, text, sizeof text) > 0 ? number(&p) : 0;
}

static int write_text(const char *path, const char *text)
{
    int fd = open_at(path, 1 | 01000);
    if (fd < 0)
        return 0;
    long n = SYS3(WRITE, fd, text, length(text));
    SYS3(CLOSE, fd, 0, 0);
    return n == (long)length(text);
}

#define POLICY "/sys/devices/system/cpu/cpufreq/policy0/"
#define HEAT "/sys/class/thermal/thermal_zone0/temp"

static char voltage_path[64];

static void find_voltage(void)
{
    for (int i = 0; i < 40; i++) {
        struct line l = { .n = 0 };
        char name[32];
        add_number(&l, "/sys/class/regulator/regulator.", (u64)i);
        size_t stem = l.n;
        add_text(&l, "/name");
        l.text[l.n] = 0;
        if (read_text(l.text, name, sizeof name) > 0 && same(name, "vdd-cpu")) {
            l.n = stem;
            add_text(&l, "/microvolts");
            for (size_t k = 0; k < l.n && k < sizeof voltage_path - 1; k++)
                voltage_path[k] = l.text[k];
            return;
        }
    }
}

/* One register of the power chip, address 0x34 on the first bus: written
 * register number and read back in one transfer, which the kernel's own driver
 * can't come between. -1 when it can't be read. */
static int power_register(uint8_t reg)
{
    uint8_t value = 0;
    struct {
        uint16_t address, flags, length;
        uint8_t *data;
    } message[2] = { { 0x34, 0, 1, &reg }, { 0x34, 1, 1, &value } };
    struct {
        void *messages;
        uint32_t count;
    } transfer = { message, 2 };
    int fd = open_at("/dev/i2c-0", 2);
    if (fd < 0)
        return -1;
    long n = SYS3(IOCTL, fd, 0x0707, &transfer);
    SYS3(CLOSE, fd, 0, 0);
    return n == 2 ? value : -1;
}

static void add_state(struct line *l)
{
    add_number(l, " khz=", read_number(POLICY "scaling_cur_freq"));
    add_number(l, " uv=", voltage_path[0] ? read_number(voltage_path) : 0);
    add_number(l, " mC=", read_number(HEAT));
    static const struct { const char *name; uint8_t reg; } registers[] = {
        { " r81=", 0x81 }, { " r82=", 0x82 }, { " r83=", 0x83 }
    };
    for (int i = 0; i < 3; i++) {
        int value = power_register(registers[i].reg);
        if (value >= 0)
            add_number(l, registers[i].name, (u64)value);
    }
}

/* Time */

struct when {
    s64 s, ns;
};

static u64 now_ms(void)
{
    struct when t;
    SYS3(CLOCK, 1, &t, 0);
    return (u64)t.s * 1000 + (u64)t.ns / 1000000;
}

static void sleep_us(u64 us)
{
    struct when t = { (s64)(us / 1000000), (s64)(us % 1000000) * 1000 };
    SYS3(NANOSLEEP, &t, 0, 0);
}

/* The work */

#define PAIRS 64

struct pair {
    u64 base, offset, sum;
};

static u64 next(u64 *seed)
{
    u64 x = *seed;
    x ^= x << 13;
    x ^= x >> 7;
    x ^= x << 17;
    return *seed = x;
}

/* The crash's three instructions: the offset is loaded with the index register,
 * the add writes its result over that index, and a pair load follows. */
static inline u64 crash_shape(const u64 *offsets, u64 index, u64 base, const u64 *memory)
{
    register u64 x0 __asm__("x0") = index;
    u64 offset, a, b;
    __asm__ volatile("ldr %1, [%4, %w0, sxtw #3]\n\t"
                     "add %0, %5, %1\n\t"
                     "ldp %2, %3, [%6, #16]"
                     : "+r"(x0), "=&r"(offset), "=&r"(a), "=&r"(b)
                     : "r"(offsets), "r"(base), "r"(memory)
                     : "memory");
    return x0;
}

/* Integer vector work that draws current, with one right answer. */
static u64 burn(unsigned times)
{
    u64 low, high;
    __asm__ volatile("movi v0.4s, #1\n\t"
                     "movi v1.4s, #3\n\t"
                     "movi v2.4s, #5\n\t"
                     "movi v3.4s, #7\n\t"
                     "movi v4.4s, #11\n\t"
                     "movi v5.4s, #13\n\t"
                     "1:\n\t"
                     "mla v0.4s, v1.4s, v2.4s\n\t"
                     "mla v3.4s, v4.4s, v5.4s\n\t"
                     "mla v1.4s, v0.4s, v4.4s\n\t"
                     "mla v4.4s, v3.4s, v2.4s\n\t"
                     "subs %w2, %w2, #1\n\t"
                     "b.ne 1b\n\t"
                     "eor v0.16b, v0.16b, v1.16b\n\t"
                     "eor v0.16b, v0.16b, v3.16b\n\t"
                     "eor v0.16b, v0.16b, v4.16b\n\t"
                     "fmov %0, d0\n\t"
                     "fmov %1, v0.d[1]"
                     : "=r"(low), "=r"(high), "+r"(times)
                     :
                     : "v0", "v1", "v2", "v3", "v4", "v5", "cc");
    return low ^ (high << 1);
}

static void report(int core, const char *what, u64 got, u64 want, u64 base, u64 offset)
{
    struct line l = { .n = 0 };
    unsigned cpu = 0;
    SYS3(GETCPU, &cpu, 0, 0);
    shared->wrong[core]++;
    if (shared->wrong[core] > 50)
        return;
    add_text(&l, "WRONG ");
    add_text(&l, what);
    add_number(&l, " core=", cpu);
    add_number(&l, " ms=", now_ms());
    add_hex(&l, " got=", got);
    add_hex(&l, " want=", want);
    add_hex(&l, " bits=", got ^ want);
    add_hex(&l, " base=", base);
    add_hex(&l, " offset=", offset);
    add_state(&l);
    say(&l);
}

#define BURN 2000

static __attribute__((noreturn)) void work(int core)
{
    static struct pair pairs[PAIRS];
    static u64 offsets[PAIRS], memory[512];
    unsigned long mask = 1ul << core;
    SYS3(AFFINITY, 0, sizeof mask, &mask);
    SYS3(PRCTL, 1, 9, 0); /* the watcher gone, however it went: end */

    u64 seed = 0x9e3779b97f4a7c15u * (u64)(core + 1);
    for (int i = 0; i < PAIRS; i++) {
        /* The first four are the kernel's own numbers: runqueues and each
         * core's offset to them. The others are alike in their upper halves. */
        pairs[i].base = i < 4 ? 0xffff80008097dc00u : 0xffff800080000000u | (next(&seed) & 0xffffff8u);
        pairs[i].offset = i < 4 ? 0xffff7fffff618000u - (u64)(3 - i) * 0x1b000 : 0xffff7fffff000000u | (next(&seed) & 0xfffff8u);
        offsets[i] = pairs[i].offset;
        pairs[i].sum = pairs[i].base + pairs[i].offset;
    }
    if (inject && !core)
        pairs[3].sum ^= 1ull << 32;
    u64 burnt = burn(BURN);

    while (!shared->stop) {
        if (shared->cool) {
            sleep_us(200000);
            continue;
        }
        /* Sleep, so that a timer wakes the core and the sums start at once. */
        sleep_us(100 + next(&seed) % 3000);
        for (int n = 0; n < 512; n++) {
            int i = n % PAIRS;
            u64 got = crash_shape(offsets, (u64)i, pairs[i].base, memory);
            if (__builtin_expect(got != pairs[i].sum, 0))
                report(core, "sum", got, pairs[i].sum, pairs[i].base, pairs[i].offset);
        }
        for (unsigned n = next(&seed) % 40; n; n--) {
            u64 got = burn(BURN);
            if (got != burnt)
                report(core, "vector", got, burnt, 0, 0);
        }
        shared->rounds[core]++;
    }
    SYS3(EXIT, 0, 0, 0);
    __builtin_unreachable();
}

/* The one that watches */

static void on_signal(int number_)
{
    (void)number_;
    signalled = 1;
}

static void catch_signals(void)
{
    struct {
        void *handler;
        unsigned long flags;
        void *restorer;
        u64 mask;
    } stop = { (void *)on_signal, 0, 0, 0 }, ignore = { (void *)1, 0, 0, 0 };
    sys(SIGACTION, 2, (long)&stop, 0, 8, 0, 0);
    sys(SIGACTION, 15, (long)&stop, 0, 8, 0, 0);
    sys(SIGACTION, 1, (long)&ignore, 0, 8, 0, 0);
    sys(SIGACTION, 13, (long)&ignore, 0, 8, 0, 0);
}

static int game_runs(void)
{
    char buffer[2048];
    int fd = open_at("/run/bird", 040000);
    if (fd < 0)
        return 0;
    int found = 0;
    long n;
    while (!found && (n = SYS3(GETDENTS, fd, buffer, sizeof buffer)) > 0)
        for (long at = 0; at < n; at += *(unsigned short *)(buffer + at + 16)) {
            const char *name = buffer + at + 19, *start = "content-runner-";
            while (*start && *name == *start)
                name++, start++;
            found |= !*start;
        }
    SYS3(CLOSE, fd, 0, 0);
    return found;
}

#define STEPS 16

static int run(int step, u64 minutes, int watchdog)
{
    char governor[32] = "", list[256] = "", top[16] = "";
    u64 steps[STEPS];
    char texts[STEPS][16];
    int count = 0;

    find_voltage();
    read_text(POLICY "scaling_governor", governor, sizeof governor);
    read_text(POLICY "scaling_max_freq", top, sizeof top);
    const char *at = top;
    u64 highest = number(&at);
    /* Linux's own list, which leaves the boost step out, and nothing above what
     * is allowed now. */
    read_text(POLICY "scaling_available_frequencies", list, sizeof list);
    for (at = list; *at && count < STEPS;) {
        const char *start = at;
        u64 khz = number(&at);
        if (at == start)
            break;
        if (khz <= highest) {
            int n = 0;
            while (start < at && n < 15)
                texts[count][n++] = *start++;
            texts[count][n] = 0;
            steps[count++] = khz;
        }
        while (*at == ' ')
            at++;
    }
    if (step && count < 2) {
        say_text("stopped: no clock steps to move through");
        return 2;
    }
    if (!governor[0] || !write_text(POLICY "scaling_governor", "performance")) {
        say_text("stopped: the governor can't be set");
        return 2;
    }

    int dog = watchdog ? open_at("/dev/watchdog", 1) : -1;
    struct line l = { .n = 0 };
    add_text(&l, "start");
    add_text(&l, step ? " stepping" : " steady");
    add_number(&l, " minutes=", minutes);
    add_number(&l, " watchdog=", dog >= 0);
    add_state(&l);
    say(&l);

    long child[CORES];
    for (int i = 0; i < CORES; i++) {
        child[i] = sys(CLONE, 17, 0, 0, 0, 0, 0);
        if (!child[i])
            work(i);
    }

    const char *why = "time";
    u64 began = now_ms(), checked = 0, told = began, seed = began | 1, died = 0;
    int moved = 0;
    for (;;) {
        u64 now = now_ms();
        if (now - began >= minutes * 60000)
            break;
        if (signalled) {
            why = "signal";
            break;
        }
        if (step) {
            moved = (int)(next(&seed) % (u64)count);
            write_text(POLICY "scaling_max_freq", texts[moved]);
        }
        if (now - checked >= 1000) {
            checked = now;
            if (dog >= 0)
                SYS3(WRITE, dog, "1", 1);
            int status;
            for (int i = 0; i < CORES; i++)
                if (child[i] > 0 && sys(WAIT4, child[i], (long)&status, 1, 0, 0, 0) == child[i]) {
                    struct line dead = { .n = 0 };
                    add_number(&dead, "WRONG a worker died, core=", (u64)i);
                    add_number(&dead, " status=", (u64)status);
                    add_state(&dead);
                    say(&dead);
                    child[i] = 0;
                    died++;
                }
            char text[32];
            if (game_runs()) {
                why = "a game is running";
                break;
            }
            if (read_text("/sys/class/power_supply/battery/capacity", text, sizeof text) > 0) {
                at = text;
                if (number(&at) < 20) {
                    why = "battery";
                    break;
                }
            }
            u64 heat = read_number(HEAT);
            if (heat > 80000) {
                why = "heat";
                break;
            }
            shared->cool = heat > 72000 ? 1 : heat < 68000 ? 0 : shared->cool;
        }
        if (now - told >= 60000) {
            told = now;
            struct line beat = { .n = 0 };
            add_number(&beat, "running minutes=", (now - began) / 60000);
            add_number(&beat, " rounds=", shared->rounds[0] + shared->rounds[1] + shared->rounds[2] + shared->rounds[3]);
            add_number(&beat, " wrong=", shared->wrong[0] + shared->wrong[1] + shared->wrong[2] + shared->wrong[3]);
            add_state(&beat);
            say(&beat);
        }
        sleep_us(step ? 3000 + next(&seed) % 5000 : 100000);
    }

    shared->stop = 1;
    for (int i = 0; i < CORES; i++)
        if (child[i] > 0)
            sys(WAIT4, child[i], 0, 0, 0, 0, 0);
    if (step)
        write_text(POLICY "scaling_max_freq", top);
    write_text(POLICY "scaling_governor", governor);
    if (dog >= 0) {
        SYS3(WRITE, dog, "V", 1); /* without it, closing leaves the watchdog running */
        SYS3(CLOSE, dog, 0, 0);
    }

    u64 wrong = died, rounds = 0;
    for (int i = 0; i < CORES; i++) {
        wrong += shared->wrong[i];
        rounds += shared->rounds[i];
    }
    struct line end = { .n = 0 };
    add_text(&end, "end: ");
    add_text(&end, why);
    add_number(&end, " seconds=", (now_ms() - began) / 1000);
    add_number(&end, " rounds=", rounds);
    add_number(&end, " wrong=", wrong);
    add_state(&end);
    say(&end);
    return wrong ? 1 : 0;
}

__attribute__((used)) static void start(long *stack)
{
    int argc = (int)stack[0], step = 0, watchdog = 1, result = 2;
    char **argv = (char **)(stack + 1);
    u64 minutes = 30;
    int regs = 0;
    for (int i = 1; i < argc; i++) {
        if (same(argv[i], "--step"))
            step = 1;
        else if (same(argv[i], "--regs"))
            regs = 1;
        else if (same(argv[i], "--inject"))
            inject = 1;
        else if (same(argv[i], "--no-watchdog"))
            watchdog = 0;
        else if (same(argv[i], "--root") && i + 1 < argc)
            root = argv[++i];
        else if (same(argv[i], "--log") && i + 1 < argc)
            log_path = argv[++i];
        else if (same(argv[i], "--minutes") && i + 1 < argc) {
            const char *p = argv[++i];
            minutes = number(&p);
        } else {
            say_text("sum-check [--step] [--minutes N] [--log FILE] | --regs");
            goto out;
        }
    }
    if (regs) {
        struct line l = { .n = 0 };
        find_voltage();
        add_text(&l, "state");
        add_state(&l);
        say(&l);
        result = 0;
        goto out;
    }
    /* append, synchronous */
    log_fd = open_at(log_path, 1 | 0100 | 02000 | 04010000);
    if (log_fd < 0) {
        say_text("stopped: the log can't be opened");
        goto out;
    }
    shared = (struct shared *)sys(MMAP, 0, 4096, 3, 0x21, -1, 0);
    catch_signals();
    result = run(step, minutes, watchdog);
out:
    SYS3(EXIT, result, 0, 0);
}

__asm__(".globl _start\n"
        "_start:\n\t"
        "mov x0, sp\n\t"
        "and sp, x0, #-16\n\t"
        "b start\n");
