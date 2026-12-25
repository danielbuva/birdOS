/* Deep sleep for bird-standby (docs/DEEP_SLEEP.md): RAM refreshes itself and
 * the CPU is stopped until the lid, power key, a cable or the clock wakes it.
 *
 * It takes the place of the timed shutdown, never of the first minutes of
 * standby, so a lid that opens before the timer runs out is exactly as fast
 * as before. Without a loader that offers deep sleep this file does nothing.
 *
 * Off switch: system.suspend.deep=0. To remove deep sleep, delete this file and
 * what the compiler then complains about in bird-standby.c. */
#define DEEP "/sys/power"
#define DEEP_CHARGER POWER "/battery/charge_behaviour"
#define DEEP_CHECK 3600           /* seconds between looks at the battery */
#define DEEP_LIMIT (12 * 3600)    /* then save the game and power off */
#define DEEP_RESERVE 10           /* percent left for that save */
#define DEEP_SETTLE 3000          /* ms for a lid or key press to reach us */

static struct {
    unsigned count;
    int64_t slept, woke;
    unsigned long long tick;
} deep;

static bool deep_alarm(int seconds)
{
    glob_t matches = {0};
    char text[16], armed[32];
    bool ok = false;
    /* Only a clock that can raise an interrupt has this file. */
    if (!glob("/sys/class/rtc/rtc*/wakealarm", 0, NULL, &matches)) {
        /* A pending alarm refuses a new one. */
        ok = put(matches.gl_pathv[0], "0\n");
        if (ok && seconds) {
            snprintf(text, sizeof(text), "+%d\n", seconds);
            ok = put(matches.gl_pathv[0], text) && get(matches.gl_pathv[0], armed, sizeof(armed));
        }
    }
    globfree(&matches);
    return ok;
}

/* A cable keeps us in software standby, where bird-powerstate holds the
 * charge limit. Without that owner nothing would hold it after a wake. */
static bool deep_allowed(enum policy policy)
{
    char modes[64];
    return policy == NATIVE && exists("/run/bird-powerstate/charge-ready") &&
           get(DEEP "/mem_sleep", modes, sizeof(modes)) && strstr(modes, "deep") &&
           value(POWER "/axp20x-usb/online") == 0 && !protected(policy) && !hdmi() &&
           value(POWER "/battery/capacity") > DEEP_RESERVE;
}

/* The last look. A cable that came after the checks above, before it could
 * wake us, may have left bird-powerstate charging again. */
static bool deep_unwatched(void)
{
    char charger[64];
    return value(POWER "/axp20x-usb/online") == 0 && get(DEEP_CHARGER, charger, sizeof(charger)) &&
           !strstr(charger, "[auto]");
}

/* Returns true if the unit slept, whatever woke it. */
static bool deep_sleep(enum policy policy, int seconds)
{
    char events[32], charger[64];
    /* From here on any wake event makes the kernel refuse to sleep. */
    if (!get(DEEP "/wakeup_count", events, sizeof(events)) || !deep_allowed(policy) ||
        !put(POWER "/axp20x-usb/power/wakeup", "enabled\n"))
        return false;
    /* A cable wakes the unit and bird-powerstate then decides about charging.
     * If that wake ever failed, the battery would charge past the limit with
     * nobody watching. So stop the charger first. It cannot be allowed again
     * without a cable, and bird-powerstate does that when one arrives. */
    if (!put(DEEP_CHARGER, "inhibit-charge\n") || !get(DEEP_CHARGER, charger, sizeof(charger)) ||
        strstr(charger, "[auto]"))
        return false;
    int64_t start = now();
    bool ok = put(DEEP "/mem_sleep", "deep\n") &&
              deep_alarm(seconds < DEEP_CHECK ? seconds : DEEP_CHECK) && !waking() &&
              put(DEEP "/wakeup_count", events) && deep_unwatched() &&
              put(DEEP "/state", "mem\n");
    if (ok) {
#ifdef __aarch64__
        __asm__ volatile("isb; mrs %0, cntvct_el0" : "=r"(deep.tick));
#endif
        deep.woke = now();
        deep.slept += deep.woke - start;
        deep.count++;
    }
    deep_alarm(0);
    return ok;
}

/* The stub leaves the clock tick of the wake in an RTC word. With this
 * line that gives the time from the interrupt to here. */
static void deep_report(FILE *f)
{
    if (deep.count)
        fprintf(f, "bird-suspend deep=%u slept_ms=%lld woke_boottime_ms=%lld woke_tick=%llu\n",
                deep.count, (long long)deep.slept, (long long)deep.woke, deep.tick);
}
