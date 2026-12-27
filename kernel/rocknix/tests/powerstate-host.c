/* Run the whole power worker against files, timers, cable events and a
 * standby worker that exist only in this process. Time is virtual. */
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static long syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5);
/* Keep the worker's syscall ABI tags distinct from host libc's
 * time types. Both sides of the simulated syscall use the worker types. */
#define timespec bird_worker_timespec
#define itimerspec bird_worker_itimerspec
#include "worker.inc"
#undef itimerspec
#undef timespec
#undef assert
#define assert(x) ((x) ? (void)0 : (fprintf(stderr, "%s:%d: t=%.1f %s\n", name, __LINE__, \
                                            (double)clock_ns / 1e9, #x), exit(1)))

#define SECOND 1000000000L
#define STEP 100000000L
#define STATUS BATTERY "status"
#define HEALTH BATTERY "health"
#define VOLTAGE USB "voltage_now"
#define ONLINE USB "online"
#define UDC GADGET "UDC"
#define LINK UDC_ROOT "musb/state"

static const char *name = "setup";
static s64 clock_ns;
static struct { char path[128], data[64]; int live; } files[40];
static struct { s64 at, every; } timers[2];
static int timer_count, stopped;
static char queue[8][256];
static int queue_len[8], queued;
static void (*script)(int tenth);
static jmp_buf done;
static int led_writes, polls, refused;
static int warnings, spawned;
static int notices, kiosk_says, no_kiosk;
/* The clone's child side, and what it did before and at its exec. */
static int as_child, execs, unblocked;
static char sent_words[64];

static int find(const char *path) {
    for (int i = 0; i < 40; i++)
        if (files[i].live && !strcmp(files[i].path, path)) return i;
    return -1;
}
static void put(const char *path, const char *data) {
    int i = find(path);
    for (int j = 0; i < 0 && j < 40; j++)
        if (!files[j].live) i = j;
    assert(i >= 0 && strlen(path) < 128 && strlen(data) < 64);
    files[i].live = 1;
    strcpy(files[i].path, path);
    strcpy(files[i].data, data);
}
static void drop(const char *path) {
    int i = find(path);
    if (i >= 0) files[i].live = 0;
}
static int is(const char *path, const char *data) {
    int i = find(path);
    size_t n = strlen(data);
    return i >= 0 && !strncmp(files[i].data, data, n) &&
           (!files[i].data[n] || files[i].data[n] == '\n');
}
static void event(const char *supply, const char *online) {
    assert(queued < 8);
    queue_len[queued] = snprintf(queue[queued], 256, "change@x%cSUBSYSTEM=power_supply%c"
        "POWER_SUPPLY_NAME=%s%c%s%s", 0, 0, supply, 0,
        online ? "POWER_SUPPLY_ONLINE=" : "", online ? online : "") + 1;
    queued++;
}

static long syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    (void)a4; (void)a5;
    switch (number) {
    case 56: {
        int i = find((const char *)a1);
        if (i >= 0 && (a2 & O_CREAT) && (a2 & 0200)) return -17; /* O_EXCL */
        if (i < 0 && (a2 & O_CREAT)) { put((const char *)a1, ""); i = find((const char *)a1); }
        return i < 0 ? -2 : 100 + i;
    }
    case 57: return 0;
    case 63:
        if (a0 == 12 || a0 == 13) {
            u64 one = 1;
            memcpy((void *)a1, &one, 8);
            return 8;
        }
        if (a0 >= 100) {
            /* The settings record is four bytes, one of them a zero. */
            long n = strcmp(files[a0 - 100].path, BATTERY_POLICY_PATH) ?
                     (long)strlen(files[a0 - 100].data) : 4;
            if (n > a2) n = a2;
            memcpy((void *)a1, files[a0 - 100].data, (size_t)n);
            return n;
        }
        return -11;
    case 64:
        if (a0 < 100) return a2;
        if (strstr(files[a0 - 100].path, "/log/")) return a2;
        if (strstr(files[a0 - 100].path, "/leds/")) led_writes++;
        if (refused && !strcmp(files[a0 - 100].path, BATTERY "voltage_max")) {
            refused--;
            return -5;
        }
        assert(a2 < 64);
        memcpy(files[a0 - 100].data, (void *)a1, (size_t)a2);
        files[a0 - 100].data[a2] = 0;
        return a2;
    case 73: {
        struct pollfd *p = (struct pollfd *)a0;
        polls++;
        for (;;) {
            int ready = 0;
            for (int i = 0; i < a1; i++) {
                p[i].revents = 0;
                if (p[i].fd == 11 && queued) p[i].revents = POLLIN;
                if (p[i].fd >= 12 && p[i].fd <= 13) {
                    s64 *at = &timers[p[i].fd - 12].at, every = timers[p[i].fd - 12].every;
                    if (*at && *at <= clock_ns) {
                        p[i].revents = POLLIN;
                        *at = every ? *at + every : 0;
                    }
                }
                if (p[i].fd == 15 && stopped) p[i].revents = POLLIN;
                ready += p[i].revents != 0;
            }
            if (ready) return ready;
            clock_ns += STEP;
            script((int)(clock_ns / STEP));
        }
    }
    case 85: return 12 + timer_count++;
    case 86: {
        const struct bird_worker_itimerspec *t = (const struct bird_worker_itimerspec *)a2;
        s64 after = t->value.sec * SECOND + t->value.nsec;
        timers[a0 - 12].at = after ? clock_ns + after : 0;
        timers[a0 - 12].every = t->interval.sec * SECOND + t->interval.nsec;
        return 0;
    }
    case 113: {
        struct bird_worker_timespec *t = (struct bird_worker_timespec *)a1;
        t->sec = clock_ns / SECOND;
        t->nsec = clock_ns % SECOND;
        return 0;
    }
    case 198: return 11;
    case 206:
        if (a2 == 6 && !memcmp((void *)a1, "Notice", 6)) { notices++; return a2; }
        if (!memcmp((void *)a1, "WARN ", 5)) {
            if (no_kiosk) return -111;
            kiosk_says++;
        } else
            warnings++;
        snprintf(sent_words, sizeof(sent_words), "%.*s", (int)a2, (const char *)a1);
        return a2;
    case 220: spawned++; return as_child ? 0 : 42;
    case 221: execs++; return -2; /* the program is not there */
    case 207:
        if (!queued) return -11;
        {
            int n = queue_len[0];
            memcpy((void *)a1, queue[0], (size_t)n);
            ((struct sockaddr_nl *)a4)->family = AF_NETLINK;
            ((struct sockaddr_nl *)a4)->pid = 0;
            queued--;
            memmove(queue, queue + 1, sizeof(queue) - sizeof(*queue));
            memmove(queue_len, queue_len + 1, sizeof(queue_len) - sizeof(*queue_len));
            return n;
        }
    case 26: return 14;
    case 74: return 15;
    case 135:
        if (a0 == 2 /* SIG_SETMASK */ && !*(const u64 *)a1) unblocked = 1;
        return 0;
    case 200: case 27: case 34: return 0;
    case 35: drop((const char *)a1); return 0;
    case 38: {
        int i = find((const char *)a1);
        if (i < 0) return -2;
        drop((const char *)a3);
        strcpy(files[i].path, (const char *)a3);
        return 0;
    }
    case 267: return 0;
    case 93: longjmp(done, (int)a0 + 1);
    }
    fprintf(stderr, "unexpected syscall %ld\n", number);
    exit(1);
}

static void simulate(const char *label, int native, void (*steps)(int),
                     void (*begin)(void)) {
    static u64 stack[4];
    name = label;
    memset(files, 0, sizeof(files));
    memset(timers, 0, sizeof(timers));
    clock_ns = timer_count = stopped = queued = led_writes = polls = 0;
    discharging = capacity = -1;
    warnings = spawned = execs = unblocked = 0;
    notices = kiosk_says = 0;
#if BIRD_BATTERY_EMPTY
    battery_empty = (struct battery_empty){0};
#endif
    low_state = low_said = green_off = red_off = 0;
    left = (struct bird_left){.percent = -1};
    left_shown = -2;
    restore_owed = 1;
    refused = 0;
    charge = (struct charger){ .settings = {80, 0}, .enabled = -1, .last_capacity = -1,
        .check_initial = 1, .configured_ns = -1, .cable_ns = -1 };
    put(GREEN_LED, "1\n"); put(RED_LED, "0\n");
    put(ONLINE, "1\n"); put(HEALTH, "Good\n"); put(BATTERY "present", "1\n");
    put(USB "health", "Good\n"); put(VOLTAGE, "5100000\n"); put(STATUS, "Charging\n");
    put(BATTERY_CAPACITY, "50\n"); put(INPUT_LIMIT, "500000\n"); put(BATTERY "uevent", "");
    put(BATTERY_POLICY_PATH, "");
    memcpy(files[find(BATTERY_POLICY_PATH)].data, "B1\x46\0", 4);
    drop(BATTERY_POLICY_PATH); /* strings only here, use the 80% default */
    put(CHARGE_BEHAVIOUR, "[auto] inhibit-charge\n"); put(CHARGE_FAULTS, "0\n");
    put(UDC, "musb\n"); put(UDC_ROOT "musb/function", "birdlink\n"); put(LINK, "configured\n");
    put(GADGET "configs/c.1/MaxPower", "500\n");
    if (begin) begin();
    script = steps;
    stack[0] = native ? 2 : 1;
    stack[1] = (u64) "power";
    stack[2] = (u64) "--charge-policy";
    if (!setjmp(done)) run(stack);
}
static void finish(void) { longjmp(done, 1); }

/* The reconnect is shorter than the notification. Both packets say the
 * cable is online while the new attachment starts at the minimum. */
static void replug(int t) {
    if (t == 300) {
        put(INPUT_LIMIT, "100000\n");
        event("axp20x-usb", "1");
        event("axp20x-usb", "1");
    }
    if (t == 390) assert(is(INPUT_LIMIT, "100000"));
    if (t == 520) { assert(is(INPUT_LIMIT, "500000")); finish(); }
}
/* Detection lowers the default after the attach event was handled. */
static void late_detection(int t) {
    if (t == 300) { event("axp20x-usb", "0"); put(ONLINE, "0\n"); }
    if (t == 310) { put(ONLINE, "1\n"); event("axp20x-usb", "1"); }
    if (t == 320) put(INPUT_LIMIT, "100000\n");
    if (t == 550) { assert(is(INPUT_LIMIT, "500000")); finish(); }
}
/* Without a new cable event a later reduction still stands. */
static void reduction(int t) {
    if (t == 300) put(INPUT_LIMIT, "100000\n");
    if (t == 1500) { assert(is(INPUT_LIMIT, "100000")); finish(); }
}
/* An enumerating or suspended host never gets more than the minimum. */
static void no_host(int t) {
    if (t == 300) {
        put(LINK, "suspended\n");
        put(INPUT_LIMIT, "100000\n");
        event("axp20x-usb", "1");
    }
    if (t == 900) put(LINK, "default\n");
    if (t == 1500) { assert(is(INPUT_LIMIT, "100000")); finish(); }
}
/* A start that finds the minimum, left by a crash, on a charger: no host
 * ever comes, and after the wait the input is 500 mA. */
static void left_low(void) {
    put(INPUT_LIMIT, "100000\n"); put(LINK, "not attached\n"); put(USB "usb_type", "Unknown SDP [DCP] CDP\n");
}
/* Lowered above the limit on a charger whose port reads "powered", the input
 * comes back once the battery is under the limit. */
static void powered_charger(void) {
    left_low(); put(LINK, "powered\n"); put(INPUT_LIMIT, "1500000\n");
}
static void comes_back(int t) {
    if (t == 300) { assert(is(INPUT_LIMIT, "1500000")); put(BATTERY_CAPACITY, "90\n"); event("battery", 0); }
    if (t > 300 && t < 600) put(CHARGE_BEHAVIOUR, "auto [inhibit-charge]\n");
    if (t == 600) { assert(is(INPUT_LIMIT, "100000")); put(BATTERY_CAPACITY, "70\n"); event("battery", 0); }
    if (t > 600) put(CHARGE_BEHAVIOUR, "[auto] inhibit-charge\n");
    if (t == 900) { assert(is(INPUT_LIMIT, "1500000")); finish(); }
}
/* An ordinary port with no host gets the minimum, as USB says. */
static void left_low_port(void) { left_low(); put(USB "usb_type", "Unknown [SDP] DCP CDP\n"); }
static void port_stays(int t) {
    if (t == 900) { assert(is(INPUT_LIMIT, "100000")); finish(); }
}
static void left_low_powered(void) { left_low(); put(LINK, "powered\n"); }
static void charger_raises(int t) {
    if (t == 50) assert(is(INPUT_LIMIT, "100000"));
    if (t == 300) { assert(is(INPUT_LIMIT, "500000")); finish(); }
}
/* Above the limit it stays low, and comes back once the battery is under it. */
static void left_low_full(void) { left_low(); put(BATTERY_CAPACITY, "90\n"); }
static void after_the_limit(int t) {
    if (t == 300) { assert(is(INPUT_LIMIT, "100000")); put(BATTERY_CAPACITY, "70\n"); event("battery", 0); }
    /* The kernel's own reading once charging is allowed again. */
    if (t > 300) put(CHARGE_BEHAVIOUR, "[auto] inhibit-charge\n");
    if (t == 700) { assert(is(INPUT_LIMIT, "500000")); finish(); }
}

static void unplugged(void) {
    put(ONLINE, "0\n"); put(STATUS, "Discharging\n"); put(BATTERY_CAPACITY, "30\n");
}
static void sleep_worker(int on) {
    static char green[64], red[64];
    if (on) {
        put(STANDBY_STATE, "x");
        strcpy(green, files[find(GREEN_LED)].data);
        strcpy(red, files[find(RED_LED)].data);
        put(GREEN_LED, "0\n"); put(RED_LED, "0\n");
    } else {
        put(GREEN_LED, green); put(RED_LED, red);
        drop(STANDBY_STATE);
    }
}
static int red(void) { return is(RED_LED, "1") && is(GREEN_LED, "0"); }
static int green(void) { return is(RED_LED, "0") && is(GREEN_LED, "1"); }

/* 30% is under the default 35: red at the start, and nothing written after. */
static void awake(int t) {
    if (t == 2) { assert(red()); led_writes = 0; }
    if (t == 2000) { assert(red() && !led_writes); finish(); }
}
/* The level falls while awake: red from 35, green again only from 37. */
static void healthy(void) { unplugged(); put(BATTERY_CAPACITY, "36\n"); }
static void crossing(int t) {
    if (t == 2) assert(green());
    if (t == 3) put(BATTERY_CAPACITY, "35\n");
    if (t == 420) { assert(red()); put(BATTERY_CAPACITY, "36\n"); }
    if (t == 840) { assert(red()); put(BATTERY_CAPACITY, "37\n"); }
    if (t == 1260) { assert(green()); finish(); }
}
/* The menu's choice, and an odd file. */
static void chosen(void) { unplugged(); put(LOW_LIGHT_PATH, "20\n"); }
static void stays_green(int t) { if (t == 500) { assert(green()); finish(); } }
static void odd(void) { unplugged(); put(LOW_LIGHT_PATH, "x\n"); }
static void stays_red(int t) { if (t == 500) { assert(red()); finish(); } }
/* The cable doesn't turn it green. The level does. */
static void charging(int t) {
    if (t == 100) {
        put(ONLINE, "1\n"); put(STATUS, "Charging\n");
        event("axp20x-usb", "1");
    }
    if (t == 600) { assert(red()); put(BATTERY_CAPACITY, "60\n"); }
    if (t == 900) { assert(green()); finish(); }
}
/* POWER LIGHT off: no green. The red one has its own row. */
static void dark(void) { unplugged(); put(POWER_LIGHT_PATH, "off\n"); }
static void green_turned_off(int t) {
    if (t == 2) { assert(red()); put(BATTERY_CAPACITY, "60\n"); }
    if (t == 420) { assert(is(RED_LED, "0") && is(GREEN_LED, "0")); put(LOW_LIGHT_PATH, "off\n"); put(BATTERY_CAPACITY, "30\n"); }
    if (t == 840) { assert(is(RED_LED, "0") && is(GREEN_LED, "0")); drop(POWER_LIGHT_PATH); }
    if (t == 1260) { assert(green()); finish(); }
}
/* BATTERY LIGHT off: green all the way down, and still the message. */
static void no_red(void) { unplugged(); put(LOW_LIGHT_PATH, "off\n"); }
static void stays_green_and_says(int t) {
    if (t == 2) { assert(green()); assert(notices == 1); assert(!warnings); }
    if (t == 1000) { assert(green() && notices == 1 && is("/run/bird/menu-notice", "warning 5000 battery-low")); finish(); }
}
/* Once until the cable comes, to whoever has the screen, never while asleep. */
static void in_retroarch(void) { unplugged(); put(OSD_TARGET, "retroarch\n"); put(BATTERY_CAPACITY, "36\n"); }
static void said_once(int t) {
    if (t == 2) { assert(!warnings && !notices); put(BATTERY_CAPACITY, "35\n"); }
    if (t == 420) { assert(warnings == 1 && !notices && !strcmp(sent_words, "SHOW_MSG Battery low. Plug in.\n")); }
    if (t == 1260) { assert(warnings == 1); put(ONLINE, "1\n"); put(STATUS, "Charging\n"); event("axp20x-usb", "1"); }
    if (t == 1300) { assert(warnings == 1); put(ONLINE, "0\n"); put(STATUS, "Discharging\n"); event("axp20x-usb", "0"); }
    if (t == 1400) { assert(warnings == 2); finish(); }
}
/* A warning about saves that waits for the menu is not replaced. */
static void save_waits(void) { unplugged(); put("/run/bird/menu-notice", "warning 10000 saves-may-be-lost\n"); }
static void waits_its_turn(int t) {
    if (t == 420) {
        assert(!notices && is("/run/bird/menu-notice", "warning 10000 saves-may-be-lost"));
        drop("/run/bird/menu-notice"); /* the menu has shown it */
    }
    if (t == 1260) { assert(notices == 1 && is("/run/bird/menu-notice", "warning 5000 battery-low")); finish(); }
}
static void on_kiosk(void) { unplugged(); no_kiosk = 0; put(OSD_TARGET, "kiosk\n"); }
static void said_on_kiosk(int t) { if (t == 5) { assert(kiosk_says == 1 && !notices && !warnings); finish(); } }
static void kiosk_gone(void) { on_kiosk(); no_kiosk = 1; }
static void said_in_menu(int t) { if (t == 5) { assert(!kiosk_says && notices == 1); no_kiosk = 0; finish(); } }
/* Standby keeps them dark and puts back what it found. */
static void asleep(int t) {
    if (t == 2) { sleep_worker(1); led_writes = 0; put(BATTERY_CAPACITY, "60\n"); }
    if (t > 2 && t < 6000) assert(is(RED_LED, "0") && is(GREEN_LED, "0"));
    if (t == 6000) { assert(!led_writes); sleep_worker(0); assert(red()); }
    if (t == 6420) { assert(green()); finish(); }
}

/* Start-up and launches own the policy, before and after the contract. */
static void restarted(void) {
    put(CPU_GOVERNOR, "performance\n");
    put(GPU_GOVERNOR, "performance\n");
    put("/run/bird/application-contract-ready", "bird-application-v1\n");
}
static void keeps_governor(int tenth) {
    if (tenth == 5) assert(is(CPU_GOVERNOR, "performance") && is(GPU_GOVERNOR, "performance"));
    if (tenth == 6) stopped = 1;
}
static void first_start(void) {
    put(CPU_GOVERNOR, "performance\n");
    put(GPU_GOVERNOR, "performance\n");
}

static void keeps_governor_end(int tenth) { if (tenth == 5) finish(); }
/* What is left in the chip at power off. The stop's exit skips `finish`, so
 * the cases below are judged after the run. */
static const char *off_record;
static const char *off_cell;
static void off_setup(void) {
    put(BATTERY "voltage_max", "4200000\n");
    put(BATTERY "voltage_now", off_cell);
    if (off_record) {
        put(BATTERY_POLICY_PATH, "");
        memcpy(files[find(BATTERY_POLICY_PATH)].data, off_record, 4);
    }
}
static void off_steps(int tenth) { if (tenth == 5) stopped = 1; }
/* A service restarted after a lowered voltage puts the full one back. */
static void lowered(void) { put(BATTERY "voltage_max", "4000000\n"); }
static void restored(int tenth) { if (tenth == 5) { assert(is(BATTERY "voltage_max", "4200000")); finish(); } }
/* The chip refuses twice: the next powered ticks put it back anyway. */
static void refusing(void) { lowered(); refused = 2; }
static void retried(int tenth) {
    if (tenth == 5) assert(is(BATTERY "voltage_max", "4000000"));
    if (tenth == 300) { assert(is(BATTERY "voltage_max", "4200000") && !refused); finish(); }
}

/* Time left (bird-timeleft.h): a percent every two minutes, a number after
 * five of them, none on the cable, and a sleep between two isn't counted. */
static void left_percent(int percent) {
    char text[8];
    snprintf(text, sizeof(text), "%d\n", percent);
    put(BATTERY_CAPACITY, text);
    event("battery", 0);
}
static void time_left(int t) {
    if (t % 1200 == 0 && t <= 7200) left_percent(30 - t / 1200);
    if (t == 6100) assert(find("/run/bird/battery-left") < 0);
    /* 24 percent at two minutes each is 48 minutes, shown to the ten. */
    if (t == 7300) { assert(is("/run/bird/battery-left", "50")); assert(is(RATE_PATH, "120 5")); }
    if (t == 7400) put("/run/bird/slept", "");
    if (t == 9000) left_percent(23);
    if (t == 9100) { assert(is(RATE_PATH, "120 5")); put(STATUS, "Charging\n"); put(ONLINE, "1\n"); event("axp20x-usb", "1"); }
    if (t == 9200) { assert(find("/run/bird/battery-left") < 0); finish(); }
}
static void kept_rate(void) { unplugged(); put(RATE_PATH, "300 8\n"); }
static void from_the_start(int t) { if (t == 5) { assert(is("/run/bird/battery-left", "150")); finish(); } }

static const char *start_reason, *start_cable, *start_setting;
static int start_marked;
static void from_the_cable(void) {
    unplugged();
    put(ONLINE, start_cable);
    put(STATUS, "Charging\n");
    put(CHARGER_START_REASON, start_reason);
    if (start_setting) put(CHARGER_START_SETTING, start_setting);
    if (start_marked) put(CHARGER_START_MARK, "");
}
static void looked(int t) { if (t == 5) finish(); }
static void charger_cases(void) {
    static const char cable[] = "on 0x04 off 0x02 fault 0x00\n";
    static const struct { const char *name, *setting, *reason, *cable; int marked, native, sleeps, mark; } all[] = {
        {"charger start", "off\n", cable, "1\n", 0, 1, 1, 1},
        {"charger start: nobody chose, so on in this build", 0, cable, "1\n", 0, 1, 0, 1},
        {"charger start: chosen on", "on\n", cable, "1\n", 0, 1, 0, 1},
        {"charger start: a restart after one", "off\n", cable, "1\n", 1, 1, 0, 1},
        {"charger start: the button too", "off\n", "on 0x05 off 0x02 fault 0x00\n", "1\n", 0, 1, 0, 0},
        {"charger start: the button", "off\n", "on 0x01 off 0x02 fault 0x00\n", "1\n", 0, 1, 0, 0},
        {"charger start: cable already out", "off\n", cable, "0\n", 0, 1, 0, 1},
        {"charger start: reference worker", "off\n", cable, "1\n", 0, 0, 0, 0},
    };
    for (unsigned i = 0; i < sizeof(all) / sizeof(*all); i++) {
        start_setting = all[i].setting;
        start_reason = all[i].reason;
        start_cable = all[i].cable;
        start_marked = all[i].marked;
        simulate(all[i].name, all[i].native, looked, from_the_cable);
        assert(spawned == all[i].sleeps);
        assert((find(CHARGER_START_MARK) >= 0) == all[i].mark);
        printf("ok - %s\n", all[i].name);
    }
    /* A release build follows the row's file the same way. */
    assert(charger_stays_dark("", -2, 1) && !charger_stays_dark("", -2, 0));
    assert(!charger_stays_dark("on\n", 3, 1) && charger_stays_dark("off   ", 6, 0));
}

#if BIRD_BATTERY_EMPTY
/* Readings 20 s apart once the first one hits: a warning at the second, "power
 * empty" at the third. bird-standby removes the file when it stays on, and then
 * one reading is enough. */
static void run_down(int t) {
    if (t == 100) {
        put(BATTERY_CAPACITY, "4\n"); put(BATTERY "voltage_now", "3500000\n");
        event("battery", 0);
    }
    if (t == 90) assert(find("/run/bird/battery-empty") < 0);
    /* No game starts from the first reading that says empty. */
    if (t == 250) assert(!warnings && !spawned && find("/run/bird/battery-empty") >= 0);
    if (t == 350) assert(warnings == 1 && !spawned && !strcmp(sent_words, "SHOW_MSG Battery low. Plug in.\n"));
    if (t == 550) {
        assert(spawned == 1 && find(EMPTY_ASKED) >= 0);
        assert(!strcmp(empty_argv[0], "/flash/bird/bird-suspend.sh") && !strcmp(empty_argv[2], "empty"));
    }
    if (t == 2000) { assert(spawned == 1); drop(EMPTY_ASKED); }
    if (t == 2500) {
        assert(spawned == 2 && warnings == 1);
        put(STATUS, "Charging\n"); put(ONLINE, "1\n"); event("axp20x-usb", "1");
    }
    if (t == 2600) { assert(find("/run/bird/battery-empty") < 0); finish(); }
}
/* One bad reading, then a good one: nothing. */
static void one_dip(int t) {
    if (t == 100) { put(BATTERY_CAPACITY, "0\n"); event("battery", 0); }
    if (t == 150) { put(BATTERY_CAPACITY, "60\n"); event("battery", 0); }
    if (t == 3000) { assert(!warnings && !spawned); finish(); }
}
static void high_cell(void) { unplugged(); put(BATTERY "voltage_now", "3900000\n"); }
/* The child that speaks: bird-standby must not inherit the blocked SIGTERM,
 * and a program that cannot start is asked again. */
static void the_child(int t) {
    if (t == 100) {
        put(BATTERY_CAPACITY, "4\n"); put(BATTERY "voltage_now", "3500000\n");
        event("battery", 0);
    }
    assert(t < 1000);
}
#endif

int main(int argc, char **argv) {
    charger_cases();
#if BIRD_BATTERY_EMPTY
    simulate("run down", 1, run_down, high_cell);
    simulate("one dip", 1, one_dip, high_cell);
    as_child = 1;
    simulate("the child", 1, the_child, high_cell);
    assert(execs == 1 && unblocked && find(EMPTY_ASKED) < 0);
    as_child = 0;
    printf("ok - empty battery\n");
    (void)argc; (void)argv;
    return 0;
#endif
    static const struct {
        const char *name;
        int native;
        void (*steps)(int);
        void (*begin)(void);
    } cases[] = {
        {"quick replug", 1, replug, 0},
        {"late detection", 1, late_detection, 0},
        {"later reduction", 1, reduction, 0},
        {"no configured host", 1, no_host, 0},
        {"left at the minimum, then a charger", 1, charger_raises, left_low},
        {"left at the minimum, the port only powered", 1, charger_raises, left_low_powered},
        {"left at the minimum above the limit", 1, after_the_limit, left_low_full},
        {"left at the minimum on a port with no host", 1, port_stays, left_low_port},
        {"a powered charger gets its input back under the limit", 1, comes_back, powered_charger},
        {"red below the default", 1, awake, unplugged},
        {"crossing the level", 1, crossing, healthy},
        {"the menu's level", 1, stays_green, chosen},
        {"the power light turned off", 1, green_turned_off, dark},
        {"the low battery light turned off", 1, stays_green_and_says, no_red},
        {"low is said once until the cable", 1, said_once, in_retroarch},
        {"low waits behind a warning about saves", 1, waits_its_turn, save_waits},
        {"low is said on the kiosk", 1, said_on_kiosk, on_kiosk},
        {"no kiosk: the menu says it", 1, said_in_menu, kiosk_gone},
        {"an odd level file", 1, stays_red, odd},
        {"charging while red", 1, charging, unplugged},
        {"standby", 1, asleep, unplugged},
        {"reference worker, standby", 0, asleep, unplugged},
        {"first start leaves the policy alone", 1, keeps_governor, first_start},
        {"restart leaves the policy alone", 1, keeps_governor, restarted},
        {"time left is learned", 1, time_left, unplugged},
        {"a kept rate shows at once", 1, from_the_start, kept_rate},
    };
    for (unsigned i = 0; i < sizeof(cases) / sizeof(*cases); i++) {
        if (argc > 1 && strcmp(argv[1], cases[i].name)) continue;
        simulate(cases[i].name, cases[i].native, cases[i].steps, cases[i].begin);
        printf("ok - %s\n", cases[i].name);
    }
    static const struct { const char *name, *record, *cell, *left; int native; } off[] = {
        {"off at the default 80", 0, "3900000\n", "4000000", 1},
        {"off at 70", "B1\x46\0", "4100000\n", "4000000", 1},
        {"off at 90", "B1\x5a\0", "3900000\n", "4100000", 1},
        {"off at 100", "B1\x64\0", "3900000\n", "4200000", 1},
        {"off with passthrough", "B1\x64\1", "3900000\n", "4000000", 1},
        {"off with a full cell", "B1\x46\0", "4180000\n", "4100000", 1},
        {"off with a cell at the top", "B1\x46\0", "4250000\n", "4200000", 1},
        {"off, cell unreadable", "B1\x46\0", "x\n", "4200000", 1},
        {"off, reference worker", "B1\x46\0", "3900000\n", "4200000", 0},
    };
    for (unsigned i = 0; i < sizeof(off) / sizeof(*off); i++) {
        if (argc > 1 && strcmp(argv[1], off[i].name)) continue;
        off_record = off[i].record;
        off_cell = off[i].cell;
        /* The reference worker has no stop descriptor: it runs, then ends here. */
        simulate(off[i].name, off[i].native, off[i].native ? off_steps : keeps_governor_end, off_setup);
        assert(is(BATTERY "voltage_max", off[i].left));
        printf("ok - %s\n", off[i].name);
    }
    if (argc < 2 || !strcmp(argv[1], "restart restores the charge voltage")) {
        simulate("restart restores the charge voltage", 1, restored, lowered);
        printf("ok - restart restores the charge voltage\n");
    }
    if (argc < 2 || !strcmp(argv[1], "a refused restore is tried again")) {
        simulate("a refused restore is tried again", 1, retried, refusing);
        printf("ok - a refused restore is tried again\n");
    }
}
