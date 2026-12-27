/* Performance modes for one game, owned by the launch owner (bird-run.h).
 *
 * The mode is a three-word choice in Bird/state/power-mode on BIRD-DATA:
 * "performance", "balanced" or "saver". The file is absent by default and
 * absent means balanced. Balanced is today's measured behaviour (CPU fixed
 * at its top step by the frontends, GPU automatic), so the default launch
 * opens one missing file and writes nothing. See docs/GAMING_STACK.md#modes.
 *
 * performance  holds the GPU at its top step (all steps share 0.90 V, so
 *              this removes ramp time for no added voltage) once the game
 *              runs. Before that the GPU sleeps with its PLL off, and the
 *              write waits 72 ms for a lock that cannot come (seen on C).
 * saver        caps the CPU for the cores and apps that the table below
 *              names, after the game has started, at the fastest step of
 *              the lowest voltage at or above 1008 MHz for this unit's bin.
 *              Everything else keeps full speed.
 *
 * The in-game menu changes the mode of a running game (bird_perf_now below,
 * docs/GAMING_STACK.md#modes). It writes the same record first, marked live=1,
 * so the owner restores it like any other and drops a mode that still waits.
 *
 * Launch and return always run at full speed: both start a few seconds
 * after the provider runs, and the owner lifts them before the menu returns.
 * Heat limits stay in the kernel (cpu-cooling.dtso) and still apply on top.
 *
 * Nothing is changed unless a record of what to restore exists first. The
 * record is /run/bird/perf.state, and whoever finds it restores and then
 * removes it: the owner after a game, or recover() after a dead owner. */

#include <sys/file.h>

#ifndef BIRD_PERF_ROOT
#define BIRD_PERF_ROOT ""
#endif
#define PERF_CPU BIRD_PERF_ROOT "/sys/devices/system/cpu/cpufreq/policy0/"
#define PERF_GPU BIRD_PERF_ROOT "/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu/governor"
#define PERF_MODE BIRD_PERF_ROOT "/storage/bird-data/Bird/state/power-mode"
#define PERF_RECORD BIRD_RUN "/perf.state"
#define PERF_SETTLE_MS 3000
/* The owner and the in-game menu are two programs and both write. One at a time. */
#define PERF_LOCK BIRD_RUN "/perf.lock"
/* While it is there a game is closing behind the menu (bird-behind.h, CLOSING). */
#define PERF_CLOSING BIRD_RUN "/content-runner-closing.state"
#ifndef PERF_SETTLE_HOOK
#define PERF_SETTLE_HOOK() /* a test's: between the settle's reading and writing */
#endif
/* Vagrant Story held about 60 fps at 1008 MHz on B and drew less than at
 * 1416 (IDLE_POWER.md, first unplugged run). No cap goes below it. */
#define PERF_FLOOR_KHZ 1008000

enum perf_mode { PERF_BALANCED, PERF_PERFORMANCE, PERF_SAVER };

/* The CPU table of the board tree we ship (Linux 7.0.11 with ROCKNIX's
 * H700 patches, which drop 1032 MHz and add 1320 to bin 5, and the maker's
 * voltages for bin 5 from cpu-volts.dtso): each step, the speed
 * bins it exists on (opp-supported-hw) and its voltage per bin. 1512 MHz is
 * left out: it is off by default and its owner is the turbo setting. */
static const struct perf_step {
    unsigned khz, bins, uv[6];
} perf_steps[] = {
    {  480000, 0x3f, { 900000, 900000, 900000, 900000, 900000, 900000 } },
    {  600000, 0x12, { 900000, 900000, 900000, 900000, 900000, 900000 } },
    {  720000, 0x2d, { 900000, 900000, 900000, 900000, 900000, 900000 } },
    {  792000, 0x12, { 0, 900000, 0, 0, 940000, 0 } },
    {  936000, 0x0d, { 900000, 900000, 900000, 900000, 900000, 900000 } },
    { 1008000, 0x3f, { 950000, 940000, 950000, 950000, 1020000, 950000 } },
    { 1104000, 0x2d, { 1000000, 0, 1000000, 1000000, 0, 1000000 } },
    { 1200000, 0x3f, { 1050000, 1020000, 1050000, 1050000, 1100000, 1050000 } },
    { 1320000, 0x3d, { 1100000, 1100000, 1100000, 1100000, 1100000, 1100000 } },
    { 1416000, 0x2d, { 1100000, 1100000, 1100000, 1100000, 1100000, 1150000 } },
};
#define PERF_STEPS (sizeof(perf_steps) / sizeof(*perf_steps))

/* Saver caps only what has measured headroom: the busiest thread stayed at
 * or under 49% of one core at 1416 MHz (GAMING_STACK.md, first baselines),
 * so about 69% at 1008. Every other core and app keeps full speed. */
static const char *const perf_light[] = { "gambatte", "mgba", "snes9x", "genesis_plus_gx", "pcsx_rearmed" };

/* The mode chosen for this game or its system (bird-choice.h), over the file. */
static const char *perf_override;

static struct {
    unsigned cap_khz;  /* waiting for the settle timer; 0 when none */
    bool hold;         /* the GPU hold waits for it too */
} bird_perf;

static int perf_read(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return -1;
    ssize_t n = read(fd, text, size - 1);
    close(fd);
    if (n <= 0)
        return -1;
    text[n] = 0;
    text[strcspn(text, "\n")] = 0;
    return (int)strlen(text);
}

static bool perf_write(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return false;
    size_t n = strlen(text);
    bool ok = write(fd, text, n) == (ssize_t)n;
    return !close(fd) && ok;
}

static enum perf_mode perf_mode(void)
{
    char text[16] = "";
    if (perf_override)
        snprintf(text, sizeof(text), "%s", perf_override);
    else if (perf_read(PERF_MODE, text, sizeof(text)) < 0)
        return PERF_BALANCED;
    if (!strcmp(text, "performance"))
        return PERF_PERFORMANCE;
    if (!strcmp(text, "saver"))
        return PERF_SAVER;
    return PERF_BALANCED;
}

/* The unit's speed bin, from the steps the kernel offers it, then the
 * fastest step at the lowest voltage at or above floor_khz. Bins 0 and 2
 * offer the same steps; they agree on every answer. 0 when the offered
 * steps match no bin, or matching bins disagree: then nothing is capped. */
static unsigned perf_step(const char *offered, unsigned floor_khz)
{
    unsigned have = 0, answer = 0;
    bool any = false;
    for (const char *p = offered; *p;) {
        char *end;
        unsigned long khz = strtoul(p, &end, 10);
        if (end == p)
            return 0;
        size_t i = 0;
        while (i < PERF_STEPS && perf_steps[i].khz != khz)
            i++;
        if (i < PERF_STEPS)
            have |= 1u << i;
        else if (khz <= 1416000)
            return 0;  /* a step this table does not know */
        p = end + strspn(end, " ");
    }
    for (unsigned bin = 0; bin < 6; bin++) {
        unsigned steps = 0, best = 0, low = ~0u;
        for (size_t i = 0; i < PERF_STEPS; i++)
            if (perf_steps[i].bins >> bin & 1)
                steps |= 1u << i;
        if (steps != have)
            continue;
        for (size_t i = 0; i < PERF_STEPS; i++)
            if (steps >> i & 1 && perf_steps[i].khz >= floor_khz &&
                perf_steps[i].uv[bin] <= low) {
                low = perf_steps[i].uv[bin];
                best = perf_steps[i].khz;
            }
        if (any && best != answer)
            return 0;
        any = true;
        answer = best;
    }
    return answer;
}

/* Held until the descriptor is closed. -1 goes on without: no worse than no lock. */
static int perf_lock(void)
{
    int fd = open(PERF_LOCK, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    while (fd >= 0 && flock(fd, LOCK_EX) && errno == EINTR) {}
    return fd;
}

static void perf_unlock(int fd)
{
    if (fd >= 0)
        close(fd);
}

/* Put things back as the menu expects them. scaling_max_freq reads back
 * the effective limit, heat included, so the record never stores it: the
 * menu has no user ceiling, and the hardware maximum lifts ours. */
static void perf_restore(void)
{
    char text[128], top[16], gpu[32] = "";
    int n = perf_read(PERF_RECORD, text, sizeof(text));
    bird_perf.cap_khz = 0;
    bird_perf.hold = false;
    if (n < 0 && access(PERF_RECORD, F_OK))
        return;
    /* A damaged record still means a game may have capped the CPU. Its GPU
     * value is unknown, so that stays as it is. */
    if (n < 0 || strncmp(text, "version=1 ", 10))
        strcpy(text, "version=1 cpu=1");
    char *g = strstr(text, "gpu=");
    if (g) {
        g += 4;
        size_t length = strcspn(g, " ");
        if (length && length < sizeof(gpu) && strspn(g, "abcdefghijklmnopqrstuvwxyz_") == length) {
            memcpy(gpu, g, length);
            gpu[length] = 0;
        }
    }
    bool cpu = strstr(text, "cpu=1") != NULL;
    if (cpu && perf_read(PERF_CPU "cpuinfo_max_freq", top, sizeof(top)) > 0) {
        strcat(top, "\n");
        if (!perf_write(PERF_CPU "scaling_max_freq", top))
            puts("Bird power mode CPU ceiling not lifted");
    }
    if (*gpu) {
        strcat(gpu, "\n");
        if (!perf_write(PERF_GPU, gpu))
            puts("Bird power mode GPU governor not restored");
    }
    unlink(PERF_RECORD);
    puts("Bird power mode restored");
}

static void bird_perf_end(void)
{
    /* No record: nothing to do, and no lock. */
    if (access(PERF_RECORD, F_OK)) {
        bird_perf.cap_khz = 0;
        bird_perf.hold = false;
        return;
    }
    int lock = perf_lock();
    perf_restore();
    perf_unlock(lock);
}

/* Whether Saver slows this one down. */
static bool perf_caps(const char *core)
{
    for (size_t i = 0; i < sizeof(perf_light) / sizeof(*perf_light); i++)
        if (!strcmp(core, perf_light[i]))
            return true;
    return false;
}

/* Before the provider starts. The default mode returns at once. */
static void bird_perf_begin(const char *core, bool reader)
{
    char gpu[32], text[192], temp[sizeof(PERF_RECORD) + 4];
    enum perf_mode mode = perf_mode();
    bool hold = mode == PERF_PERFORMANCE, cap = false;
    bird_perf.cap_khz = 0;
    bird_perf.hold = false;
    if (mode == PERF_SAVER)
        cap = reader || perf_caps(core);
    if ((!hold && !cap) || (hold && perf_read(PERF_GPU, gpu, sizeof(gpu)) <= 0))
        return;
    /* Write the record whole, then link it into place. One left by an owner
     * nobody recovered is restored first, so it cannot hide a new change. */
    snprintf(text, sizeof(text), "version=1 cpu=%d gpu=%s\n", cap, hold ? gpu : "");
    snprintf(temp, sizeof(temp), "%s.new", PERF_RECORD);
    unlink(temp);
    int fd = open(temp, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644);
    if (fd < 0)
        return;
    bool written = write(fd, text, strlen(text)) == (ssize_t)strlen(text);
    if (!close(fd) && written && link(temp, PERF_RECORD) && errno == EEXIST) {
        bird_perf_end();
        written = !link(temp, PERF_RECORD);
    } else if (written) {
        written = !access(PERF_RECORD, F_OK);
    }
    unlink(temp);
    if (!written)
        return;
    bird_perf.hold = hold;
    if (cap && perf_read(PERF_CPU "scaling_available_frequencies", text, sizeof(text)) > 0)
        bird_perf.cap_khz = perf_step(text, PERF_FLOOR_KHZ);
    printf("Bird power mode=%s gpu_hold=%d cap_khz=%u\n",
           hold ? "performance" : "saver", hold, bird_perf.cap_khz);
    fflush(stdout);
}

static void bird_perf_settle(void)
{
    char text[192];
    if (!bird_perf.cap_khz && !bird_perf.hold)
        return;
    int lock = perf_lock();
    /* A mode chosen in the game since the start counts, not the one that waited. */
    if (perf_read(PERF_RECORD, text, sizeof(text)) > 0 && strstr(text, " live=1")) {
        bird_perf.cap_khz = 0;
        bird_perf.hold = false;
    }
    PERF_SETTLE_HOOK();
    snprintf(text, sizeof(text), "%u\n", bird_perf.cap_khz);
    if (bird_perf.cap_khz && !perf_write(PERF_CPU "scaling_max_freq", text))
        puts("Bird power mode CPU cap unavailable");
    if (bird_perf.hold && !perf_write(PERF_GPU, "performance\n"))
        puts("Bird power mode GPU hold unavailable");
    perf_unlock(lock);
    bird_perf.cap_khz = 0;
    bird_perf.hold = false;
}

/* The mode of the running game, for the in-game menu, which is another program than
 * the owner: the record says what to restore, and the owner does it after the game.
 * It comes in two halves. The CPU ceiling changes at once. The GPU's governor waits
 * until the game goes on (bird_perf_gpu): with the menu open the GPU sleeps, and a
 * write to it then takes 70 ms. A new mode is a new word in enum perf_mode and a
 * line in the menu's power_modes. */

/* The record's GPU governor from before anything changed it, else the one in force. */
static void perf_gpu_before(char *gpu, size_t size)
{
    char record[192];
    char *g = perf_read(PERF_RECORD, record, sizeof(record)) > 0 ? strstr(record, "gpu=") : NULL;
    size_t length = g ? strspn(g + 4, "abcdefghijklmnopqrstuvwxyz_") : 0;
    if (length && length < size)
        snprintf(gpu, size, "%.*s", (int)length, g + 4);
    else if (perf_read(PERF_GPU, gpu, size) <= 0)
        gpu[0] = 0;
}

/* lives says whether the game is still there to be changed. False: the speed is as
 * it was, because the game is ending or a file could not be written. */
__attribute__((unused)) static bool bird_perf_now(const char *core, const char *mode, bool (*lives)(void))
{
    char record[192], gpu[32], offered[192], cpu[16] = "";
    int lock = perf_lock();
    bool had = !access(PERF_RECORD, F_OK), ok = false;
    perf_gpu_before(gpu, sizeof(gpu));
    snprintf(record, sizeof(record), "version=1 cpu=1 gpu=%s live=1\n", gpu);
    int fd = open(PERF_RECORD ".now", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        goto out;
    bool written = write(fd, record, strlen(record)) == (ssize_t)strlen(record);
    if (close(fd) || !written || rename(PERF_RECORD ".now", PERF_RECORD))
        goto out;
    /* Asked only now: an owner that saw no record had seen the game end. */
    if (!lives() || !access(PERF_CLOSING, F_OK)) {
        if (!had)
            unlink(PERF_RECORD);
        goto out;
    }
    const char *before = perf_override;
    perf_override = mode;
    unsigned cap = 0;
    if (perf_mode() == PERF_SAVER && perf_caps(core) &&
        perf_read(PERF_CPU "scaling_available_frequencies", offered, sizeof(offered)) > 0)
        cap = perf_step(offered, PERF_FLOOR_KHZ);
    if (cap)
        snprintf(cpu, sizeof(cpu), "%u", cap);
    else if (perf_read(PERF_CPU "cpuinfo_max_freq", cpu, sizeof(cpu)) <= 0)
        cpu[0] = 0;
    ok = true;
    if (*cpu) {
        strcat(cpu, "\n");
        ok = perf_write(PERF_CPU "scaling_max_freq", cpu);
    }
    if (!ok)
        perf_override = before;
out:
    perf_unlock(lock);
    return ok;
}

/* The GPU's half of the mode last given to bird_perf_now, once the game goes on. */
__attribute__((unused)) static void bird_perf_gpu(const char *mode, bool (*lives)(void))
{
    char gpu[32], now[32], want[40], record[192];
    int lock = perf_lock();
    perf_override = mode;
    if (perf_read(PERF_RECORD, record, sizeof(record)) > 0 && strstr(record, " live=1") &&
        lives() && access(PERF_CLOSING, F_OK)) {
        perf_gpu_before(gpu, sizeof(gpu));
        snprintf(want, sizeof(want), "%s", perf_mode() == PERF_PERFORMANCE ? "performance" : gpu);
        if (*want && perf_read(PERF_GPU, now, sizeof(now)) > 0 && strcmp(now, want)) {
            strcat(want, "\n");
            if (!perf_write(PERF_GPU, want))
                puts("Bird power mode GPU governor unchanged");
        }
    }
    perf_unlock(lock);
}
