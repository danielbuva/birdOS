/* The real power service (launcher/bird-powerstate.c) through random cables, gauges, faults and edits of the
 * limit. Prints each run as a Blood test that asks model.blood for the same. Used by replay.py. */
/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static long syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5);
#define timespec bird_worker_timespec
#define itimerspec bird_worker_itimerspec
#include "worker.inc"
#undef itimerspec
#undef timespec

enum { LOG = 9, EVENTS = 11, LIGHT = 12, TICK = 13, WATCH = 14, STOPPED = 15, FILES = 100 };
static struct { char path[128], data[64]; } files[48];
static int timers, left_steps, refuses, edited, looked;
static s64 now;                 /* seconds */
static char event[256];
static int event_len;
static jmp_buf done;
static const char *what;        /* the event as the model names it */
static int cable, gate, percent, fault, input, charger, healthy, limit, through;
static const char *wrote;

static int find(const char *path) {
    for (int i = 0; i < 48; i++) if (!strcmp(files[i].path, path)) return i;
    return -1;
}
static void put(const char *path, const char *data) {
    int i = find(path);
    for (int j = 0; i < 0; j++) if (!files[j].path[0]) i = j;
    strcpy(files[i].path, path);
    strcpy(files[i].data, data);
}
static void number(const char *path, int value) {
    char text[16];
    snprintf(text, sizeof(text), "%d\n", value);
    put(path, text);
}
static void drop(const char *path) {
    int i = find(path);
    if (i >= 0) files[i].path[0] = 0;
}
static int one_of(int n) { return rand() / 7 % n; }

static const char *const cables[] = {"Out", "Unknown", "Configured", "Powered", "NoGadget", "Negotiating"};
static const char *const gates[] = {"Unknown", "Auto", "Inhibit"};
static const char *const states[] = {"Unknown", "Auto", "Inhibit"};

/* A fresh reading of everything the driver shows. */
static void readings(int first) {
    static const int budgets[] = {100, 100, 500, 1500, 3000};
    int old = percent;
    if (first || !one_of(4)) cable = one_of(6);
    if (first || one_of(2)) percent = one_of(5) ? limit - 4 + one_of(9) : 30 + one_of(71);
    if (percent > 100) percent = 100;
    if (what && !strcmp(what, "Health")) percent = old;
    gate = one_of(12) ? 1 + one_of(2) : 0;
    fault = !one_of(6);
    refuses = !one_of(6);
    if (first || !one_of(3)) input = budgets[one_of(5)];
    charger = one_of(2);
    healthy = one_of(5) > 0;
    if (cable == 1) put(USB "online", "?\n"); else put(USB "online", cable ? "1\n" : "0\n");
    drop(GADGET "UDC");
    drop(GADGET);
    if (cable != 4) {
        put(GADGET, "");
        put(GADGET "UDC", "musb\n");
        put(UDC_ROOT "musb/state", cable == 2 ? "configured\n" : cable == 3 ? "powered\n" : "default\n");
    }
    number(BATTERY_CAPACITY, percent);
    put(CHARGE_BEHAVIOUR, gate == 1 ? "[auto] inhibit-charge\n" : gate ? "auto [inhibit-charge]\n" : "?\n");
    put(CHARGE_FAULTS, fault ? "8\n" : "0\n");
    number(INPUT_LIMIT, input * 1000);
    put(USB "usb_type", charger ? "Unknown SDP [DCP] CDP\n" : "Unknown [SDP] DCP CDP\n");
    put(USB "voltage_now", healthy ? "5100000\n" : "4500000\n");
    wrote = "Unknown";
    looked = 0;
}
static void setting(void) {
    char *record = files[find(BATTERY_POLICY_PATH)].data;
    record[0] = 'B'; record[1] = '1'; record[2] = (char)limit; record[3] = (char)through;
}

/* The step before is over: say what it was given and where the service stands. */
static void told(void) {
    int i = find(INPUT_LIMIT);
    printf("    s = step(s, .%s, .{ cable: .%s, percent: %d, observed: .%s, fault: %s, driver_ready: %s, input: %d,\n"
           "        charger_detected: %s, healthy_input: %s }, %lld)\n", what, cables[cable], percent, gates[gate],
           fault ? "true" : "false", refuses ? "false" : "true", input, charger ? "true" : "false",
           healthy ? "true" : "false", now);
    printf("    assert s.online == %s && s.timer == %s && s.ready == %s\n", charge.online ? "true" : "false",
           charge.armed ? "true" : "false", charge.ready ? "true" : "false");
    printf("    assert s.decision == .%s && s.write == .%s && s.saved == %d\n",
           states[charge.enabled < 0 ? 0 : charge.enabled ? 1 : 2], wrote, charge.saved_input / 1000);
    printf("    assert s.initial == %s && s.policy.limit == %d && s.policy.passthrough == %s && s.low == %s\n",
           charge.check_initial ? "true" : "false", limit, through ? "true" : "false", low_state ? "true" : "false");
    printf("    assert s.checked == %s\n", looked ? "true" : "false");
    if (looked && cable > 1) printf("    assert s.input == %d\n", atoi(files[i].data) / 1000);
}
static void next(struct pollfd *p, int count) {
    int kind;
    told();
    if (!left_steps--) longjmp(done, 1);
    now += one_of(3) ? 1 + one_of(6) : 10;
    kind = one_of(8);
    if (kind == 7 && !charge.armed) kind = 0;
    what = kind < 2 ? "CableChange" : kind < 4 ? "Gauge" : kind < 5 ? "Health" :
        kind == 5 ? (one_of(2) ? "Higher" : "Lower") : kind == 6 ? "Passthrough" : "TenSeconds";
    readings(0);
    for (int i = 0; i < count; i++) p[i].revents = 0;
    if (kind < 5) {
        int usb = kind < 2;
        const char *more = usb && !cable ? "POWER_SUPPLY_ONLINE=0" : kind == 4 ? "POWER_SUPPLY_HEALTH=Overheat" : "";
        event_len = snprintf(event, sizeof(event), "change@x%cSUBSYSTEM=power_supply%cPOWER_SUPPLY_NAME=%s%c%s",
                             0, 0, usb ? "axp20x-usb" : "battery", 0, more) + 1;
        p[0].revents = POLLIN;
    } else if (kind == 7) {
        p[3].revents = POLLIN;
    } else {
        if (kind == 6) through = !through;
        else if (!strcmp(what, "Higher")) limit = limit == 100 ? 50 : limit + 5;
        else limit = limit == 50 ? 100 : limit - 5;
        setting();
        edited = 1;
        p[2].revents = POLLIN;
    }
}

static long syscall6(long number, long a0, long a1, long a2, long a3, long a4, long a5) {
    (void)a3; (void)a4; (void)a5;
    int i;
    switch (number) {
    case 56:
        if (strstr((const char *)a1, "/log/")) return LOG;
        if (!strcmp((const char *)a1, USB "online")) looked = 1;
        i = find((const char *)a1);
        if (i < 0 && (a2 & O_CREAT)) { put((const char *)a1, ""); i = find((const char *)a1); }
        return i < 0 ? -2 : FILES + i;
    case 63: {
        long n;
        if (a0 == LIGHT || a0 == TICK) { u64 one = 1; memcpy((void *)a1, &one, 8); return 8; }
        if (a0 == WATCH) {
            struct { struct watch_record head; char name[16]; } record = {{0, 8, 0, 16}, BATTERY_POLICY_NAME};
            if (!edited) return -11;
            edited = 0;
            memcpy((void *)a1, &record, sizeof(record));
            return sizeof(record);
        }
        if (a0 < FILES) return -11;
        n = strcmp(files[a0 - FILES].path, BATTERY_POLICY_PATH) ? (long)strlen(files[a0 - FILES].data) : 4;
        if (n > a2) n = a2;
        memcpy((void *)a1, files[a0 - FILES].data, (size_t)n);
        return n;
    }
    case 64:
        if (a0 < FILES) return a2;
        if (!strcmp(files[a0 - FILES].path, CHARGE_BEHAVIOUR)) {
            int on = !strncmp((const char *)a1, "auto", 4);
            if (on && refuses) return -16;
            wrote = on ? "Auto" : "Inhibit";
        }
        memcpy(files[a0 - FILES].data, (void *)a1, (size_t)a2);
        files[a0 - FILES].data[a2] = 0;
        return a2;
    case 73: next((struct pollfd *)a0, (int)a1); return 1;
    case 85: return LIGHT + timers++;
    case 113: {
        struct bird_worker_timespec *t = (struct bird_worker_timespec *)a1;
        t->sec = now; t->nsec = 0;
        return 0;
    }
    case 198: return EVENTS;
    case 206: return a2;
    case 207:
        if (!event_len) return -11;
        memcpy((void *)a1, event, (size_t)event_len);
        ((struct sockaddr_nl *)a4)->family = AF_NETLINK;
        ((struct sockaddr_nl *)a4)->pid = 0;
        i = event_len;
        event_len = 0;
        return i;
    case 26: return WATCH;
    case 74: return STOPPED;
    case 35: drop((const char *)a1); return 0;
    case 57: case 86: case 200: case 27: case 34: case 38: case 135: case 267: return 0;
    }
    fprintf(stderr, "unexpected syscall %ld\n", number);
    exit(1);
}

int main(int argc, char **argv) {
    static u64 stack[3];
    const struct charger fresh = charge;
    (void)argc;
    srand((unsigned)atoi(argv[2]));
    puts("// SPDX-License-Identifier: GPL-2.0-or-later\nnamespace charging");
    for (int run_no = 0; run_no < atoi(argv[1]); run_no++) {
        memset(files, 0, sizeof(files));
        timers = event_len = edited = 0;
        discharging = capacity = -1;
        low_state = 0;
        charge = fresh;
        now = 0;
        left_steps = 12;
        what = 0;
        limit = 50 + 5 * one_of(11);
        through = !one_of(6);
        put(BATTERY_POLICY_PATH, "");
        setting();
        put(BATTERY "present", "1\n"); put(BATTERY "health", "Good\n"); put(USB "health", "Good\n");
        put(BATTERY_STATUS, "Charging\n"); put(GREEN_LED, "1\n"); put(RED_LED, "0\n");
        put(UDC_ROOT "musb/function", "birdlink\n"); put(GADGET "configs/c.1/MaxPower", "500\n");
        put(CHARGE_VOLTAGE, "4200000\n"); put(BATTERY "uevent", "");
        printf("test \"run %d\" {\n    let s = State { policy: .{ limit: %d, passthrough: %s } }\n", run_no, limit,
               through ? "true" : "false");
        readings(1);
        what = "Start";
        stack[0] = 2; stack[1] = (u64)"power"; stack[2] = (u64)"--charge-policy";
        if (!setjmp(done)) run(stack);
        puts("}");
    }
    return 0;
}
