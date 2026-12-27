/* Runs the launcher's real event loop against a pretend console whose clock
 * only moves inside ppoll. Each case is a list of things that happen at given
 * times. It checks when the menu dims, what the first press does and how
 * often the launcher wakes up. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

/* System headers may define these too, on macOS always. The launcher's own
 * have other members, so give them other names from here on. */
#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#include "../../../launcher/bird-launcher.c"

_Static_assert(BIRD_DEVICE_INPUT_PREFERRED_EVENT == 4U, "the pad below is event4");

enum { FB = 10, PAD, RUN, PANEL, LIGHT, RECORD, SETTING, SOCKET, OTHER, STORE, STATE, WATCH, LIST, SLEEP_SETTING, USB, STANDBY };
struct step { u64 at; void (*act)(void); };

static u64 clock_ms = 5000;
static int brightness = 250;
static char record[16], setting[16], power[128], auto_sleep[4], usb[4] = "0\n";
static u64 sleeps_at;
static int asleep; /* bird-standby's record is there */
static u64 power_bytes;
static struct input_event pad[8];
static u32 pad_count, pad_at;
static const struct step *steps;
static u32 wakeups, light_writes, unlinks;
static int drawn_before_light;
static u32 pixels[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT], reference[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT];
static int broken;
/* The card's folder and the list the index puts there. */
static int card, list_there, list_events;
static u64 list_at, list_read_ms;
static const char *scenario;

static void expect(int ok, const char *what) {
    if (ok) return;
    fprintf(stderr, "menu dim: %s: %s (t=%lu light=%d record=%s wakeups=%u)\n", scenario, what,
            (unsigned long)clock_ms, brightness, record, wakeups);
    _exit(1);
}

static long give(const char *from, char *to, u64 room) {
    u64 length = strlen(from);
    if (length > room) length = room;
    memcpy(to, from, length);
    return (long)length;
}

static int ends(const char *path, const char *name) {
    u64 a = strlen(path), b = strlen(name);
    return a >= b && !strcmp(path + a - b, name) && (a == b || path[a - b - 1] == '/');
}

static long wait_for_event(struct pollfd *polls, u64 count, const struct timespec *timeout) {
    u64 end = timeout ? clock_ms + (u64)timeout->sec * 1000 + (u64)timeout->nsec / 1000000 : (u64)-1;
    u64 i;
    long ready = 0;
    if (broken) return -22;
    wakeups++;
    while (steps->at <= end && !(pad_at < pad_count) && !power_bytes && !list_events) {
        if (steps->at > clock_ms) clock_ms = steps->at;
        (steps++)->act();
    }
    if (pad_at == pad_count && !power_bytes && !list_events) {
        clock_ms = end;
        return 0;
    }
    for (i = 0; i < count; i++)
        if ((polls[i].fd == PAD && pad_at < pad_count) || (polls[i].fd == SOCKET && power_bytes) ||
            (polls[i].fd == WATCH && list_events)) {
            polls[i].revents = POLLIN;
            ready++;
        }
    return ready;
}

long bird_test_syscall6(long n, long a0, long a1, long a2, long a3, long a4, long a5) {
    const char *path = (const char *)a1;
    (void)a3; (void)a4; (void)a5;
#ifdef BIRD_TEST_LIST
    if (card && n == 26) return WATCH;
    if (card && n == 27) {
        expect(a0 == WATCH && !strcmp(path, "/storage/bird-data/Bird/state"), "wrong folder watched");
        return 1;
    }
    if (n == 63 && a0 == WATCH) {
        struct inotify_event *moved_in = (struct inotify_event *)a1;
        if (!list_events) return -EAGAIN;
        list_events = 0;
        memset(moved_in, 0, sizeof(*moved_in) + 16);
        moved_in->mask = IN_MOVED_TO;
        moved_in->len = 16;
        strcpy(moved_in->name, "library.catalog");
        return (long)sizeof(*moved_in) + 16;
    }
    if (card && n == 56) {
        if (!strcmp(path, "/storage")) return STORE;
        if (!strcmp(path, "/storage/bird-data/Bird/state")) return STATE;
        if (a0 == STORE && !strcmp(path, "roms")) return OTHER;
        if (ends(path, "library.catalog") && list_there) {
            list_at = 0;
            list_read_ms = clock_ms;
            return LIST;
        }
    }
    if (n == 63 && a0 == LIST) {
        FILE *file = fopen(BIRD_TEST_LIST, "rb");
        long count;
        expect(file && !fseek(file, (long)list_at, SEEK_SET), "no list fixture");
        count = (long)fread((void *)a1, 1, (size_t)a2, file);
        fclose(file);
        list_at += (u64)count;
        return count;
    }
    if (n == 233) return 0;
#endif
    if (n == 56) {
        if (ends(path, "fb0")) return FB;
        if (ends(path, "event4")) return PAD;
        if (!strcmp(path, "/run/bird")) return RUN;
        if (!strcmp(path, BIRD_DEVICE_BACKLIGHT_DIRECTORY)) return PANEL;
        if (a0 == PANEL && !strcmp(path, "brightness")) return LIGHT;
        if (ends(path, "bird-data/Bird/state/menu-dim")) return setting[0] ? SETTING : -ENOENT;
        if (ends(path, "bird-data/Bird/state/auto-sleep")) return auto_sleep[0] ? SLEEP_SETTING : -ENOENT;
        if (ends(path, "axp20x-usb/online")) return USB;
        if (ends(path, "run/bird/standby.state")) return asleep ? STANDBY : -ENOENT;
        if (a0 == RUN && !strcmp(path, MENU_DIM_NAME)) {
            if (a2 & O_CREAT) strcpy(record, "?");
            return record[0] ? RECORD : -ENOENT;
        }
        return a2 & O_CREAT ? OTHER : -ENOENT;
    }
    if (n == 35 && a0 == RUN && !strcmp(path, MENU_DIM_NAME)) {
        if (!record[0]) return -ENOENT;
        record[0] = 0;
        unlinks++;
        return 0;
    }
    if (n == 29) {
        switch ((u64)a1) {
        case FBIOGET_VSCREENINFO: *(struct fb_var_screeninfo *)a2 = fb_var; return 0;
        case FBIOGET_FSCREENINFO: *(struct fb_fix_screeninfo *)a2 = fb_fix; return 0;
        }
        return -22;
    }
    if (n == 222) return a4 == FB ? (long)pixels : -ENOENT;
    if (n == 198) return SOCKET;
    if (n == 113) {
        *(struct timespec *)a1 = (struct timespec){ (s64)(clock_ms / 1000), (s64)(clock_ms % 1000) * 1000000 };
        return 0;
    }
    if (n == 101) { clock_ms += 100; return 0; }
    if (n == 73) return wait_for_event((struct pollfd *)a0, (u64)a1, (const struct timespec *)a2);
    if (n == 63 && a0 == PAD) {
        if (pad_at == pad_count) return -EAGAIN;
        *(struct input_event *)a1 = pad[pad_at++];
        return sizeof(struct input_event);
    }
    if (n == 63 && a0 == SOCKET) {
        long count = (long)power_bytes;
        if (!count) return -EAGAIN;
        memcpy((void *)a1, power, power_bytes);
        power_bytes = 0;
        return count;
    }
    if ((n == 63 || n == 67) && a0 == RECORD) return give(record, (char *)a1, (u64)a2);
    if (n == 63 && a0 == SLEEP_SETTING) return give(auto_sleep, (char *)a1, (u64)a2);
    if (n == 63 && a0 == USB) return give(usb, (char *)a1, (u64)a2);
    if (n == 63 && a0 == SETTING) return give(setting, (char *)a1, (u64)a2);
    if (n == 67 && a0 == LIGHT) {
        char text[16];
        snprintf(text, sizeof(text), "%d\n", brightness);
        return give(text, (char *)a1, (u64)a2);
    }
    if (n == 68 && (a0 == LIGHT || a0 == RECORD)) {
        char text[16] = "";
        expect(a2 < 16 && a3 == 0, "odd write");
        memcpy(text, (const void *)a1, (size_t)a2);
        if (a0 == RECORD) strcpy(record, text);
        else {
            brightness = atoi(text);
            light_writes++;
            drawn_before_light = memcmp(pixels, reference, sizeof(pixels)) != 0;
            /* The kernel reports every brightness write, also our own. */
            power_bytes = sizeof("change@/x\0SUBSYSTEM=backlight");
            memcpy(power, "change@/x\0SUBSYSTEM=backlight", power_bytes);
        }
        return a2;
    }
    if (n == 64 || n == 68) return a2;
    if (n == 63 || n == 67) return 0;
    /* bind: the uevent socket only, so the menu has no level socket here. */
    if (n == 200) return *(const unsigned short *)a1 == 1 ? -22 : 0;
    return n == 57 || n == 215 || n == 35 || n == 38 || n == 82 ? 0 : -22;
}

static void event(u16 type, u16 code, s32 value) {
    if (pad_at == pad_count) pad_at = pad_count = 0;
    pad[pad_count++] = (struct input_event){ .type = type, .code = code, .value = value };
}
static void done(void) { expect(!sleeps_at, "never slept"); _exit(0); }
static void lit(void) { expect(brightness == 250 && !record[0], "not lit"); }
static void dimmed(void) {
    expect(brightness == (int)MENU_DIM_RAW && !strcmp(record, "250\n"), "not dimmed");
    memcpy(reference, pixels, sizeof(pixels));
    wakeups = 0;
}
static void quiet(void) { expect(wakeups == 0, "woke up while dimmed"); }
static void press_down(void) { event(EV_KEY, BTN_DPAD_DOWN, 1); event(0, 0, 0); }
static void press_ignored(void) { event(EV_KEY, 0x13d, 1); event(0, 0, 0); }
static void release(void) { event(EV_KEY, BTN_DPAD_DOWN, 0); event(0, 0, 0); }
static void stick(void) { event(3 /* EV_ABS */, 3, 7); event(0, 0, 0); }
static void moved(void) {
    lit();
    expect(selection == 1U, "the press that woke the screen was swallowed");
    expect(!drawn_before_light, "the light came back after drawing");
    expect(light_writes == 2 && unlinks == 1, "wrong number of writes");
}
static void still_first(void) { lit(); expect(selection == 0U, "an unused button moved the selection"); }
/* What the volume keys, standby and bird-dim do. */
static void light_elsewhere(void) {
    record[0] = 0;
    brightness = 300;
    power_bytes = sizeof("change@/x\0SUBSYSTEM=backlight");
    memcpy(power, "change@/x\0SUBSYSTEM=backlight", power_bytes);
}
static void race(void) { light_elsewhere(); press_down(); }
static void left_alone(void) { expect(brightness == 300 && !record[0], "overwrote the new level"); }
static void dimmed_again(void) { expect(brightness == (int)MENU_DIM_RAW && !strcmp(record, "300\n"), "did not dim again"); }
static void turn_off(void) { strcpy(setting, "D10"); }
static void turn_on(void) { strcpy(setting, "D11"); }
static void long_title(void) {
    view = VIEW_GAMES; active_system = 0; selection = 0;
    expect(string_length(current_selected_text()) > MENU_LIST_TEXT_LIMIT, "fixture title is short");
    stick();
}
static void sleep_after_5(void) { strcpy(auto_sleep, "5"); sleeps_at = 65000 + 5 * 60000; }
static void chose_off(void) { strcpy(auto_sleep, "0"); }
static void sleep_after_10(void) { sleeps_at = 65000 + 10 * 60000; }
static void later(void) { sleeps_at = clock_ms + 6 * 60000; press_down(); }
static void open_panel(void) {
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888; /* only this screen has one */
    event(EV_KEY, BTN_MODE, 1); event(0, 0, 0);
    event(EV_KEY, BTN_MODE, 0); event(0, 0, 0);
    sleeps_at = clock_ms + 6 * 60000;
}
static void panel_open(void) { expect(saver == SAVER_PANEL, "no panel"); }
static void on_cable(void) { strcpy(usb, "1\n"); sleeps_at = 0; }
static void off_cable(void) { strcpy(usb, "0\n"); sleeps_at = 65000 + 15 * 60000; }
/* The lid or the power button, which the menu doesn't see. Asking for sleep
 * now would wake the handheld. */
static void fall_asleep(void) { asleep = 1; sleeps_at = 0; }
static void wake_up(void) { asleep = 0; light_elsewhere(); sleeps_at = 760000 + 5 * 60000; }
static void looked_twice(void) { expect(wakeups <= 2, "a cable keeps the menu busy"); }
static void break_waiting(void) { broken = 1; stick(); }

#ifdef BIRD_TEST_LIST
static void new_list(void) {
    expect(storage_ready && catalog.pool == catalog_string_pool, "the card was not ready");
    list_there = list_events = 1;
}
static void old_list(void) { expect(catalog.pool == catalog_string_pool, "the new list came under a press"); }
static void took_list(void) {
    expect(catalog.pool != catalog_string_pool && list_read_ms == 10900, "the new list did not follow 0.5 s of quiet");
    expect(selection == 1U, "the new list moved the selection");
    wakeups = 0;
}
#endif

#define CASE(name, ...) { name, (const struct step[]){ __VA_ARGS__, { (u64)-1, done } } }
static const struct { const char *name; const struct step *steps; } cases[] = {
#if BIRD_RELEASE_BUILD
    CASE("a release build sleeps by itself", {6000, sleep_after_10}, {66000, dimmed}, {664000, quiet}),
    CASE("a release build someone keeps awake", {6000, chose_off}, {66000, dimmed}, {4000000, quiet}, {4000001, done}),
#else
    CASE("a minute after start", {64000, lit}, {66000, dimmed}, {4000000, quiet}, {4000001, done}),
    CASE("input postpones it", {30000, press_down}, {30100, release}, {89000, lit}, {90200, dimmed}, {90201, done}),
    CASE("first press", {66000, dimmed}, {70000, press_down}, {70001, moved}, {129000, lit}, {131000, dimmed}, {131001, done}),
    CASE("a button the menu ignores", {66000, dimmed}, {70000, press_ignored}, {70001, still_first}, {70002, done}),
    CASE("a release or a stick", {66000, dimmed}, {70000, release}, {70001, stick}, {70002, dimmed}, {70003, done}),
    CASE("stick noise does not postpone it", {60000, stick}, {66000, dimmed}, {66001, done}),
    CASE("lit by someone else", {66000, dimmed}, {70000, light_elsewhere}, {70001, left_alone},
         {129000, left_alone}, {131000, dimmed_again}, {131001, done}),
    CASE("a press just after someone else", {66000, dimmed}, {70000, race},
         {70001, left_alone}, {70002, done}),
    CASE("turned off", {6000, turn_off}, {4000000, lit}, {4000001, turn_on}, {4000002, press_down},
         {4060000, lit}, {4060100, dimmed}, {4060101, done}),
    CASE("a long title rests too", {6000, long_title}, {66100, dimmed}, {4000000, quiet}, {4000001, done}),
#ifdef BIRD_TEST_LIST
    CASE("a new list on the card", {10000, new_list}, {10400, press_down}, {10899, old_list},
         {11000, took_list}, {60000, quiet}, {60001, done}),
#endif
    CASE("auto sleep", {6000, sleep_after_5}, {66000, dimmed}, {364000, quiet}),
    CASE("auto sleep starts over with a press", {6000, sleep_after_5}, {300000, later}, {370000, dimmed}),
    CASE("auto sleep without dimming", {6000, sleep_after_5}, {6001, turn_off}, {364000, lit}),
    CASE("auto sleep with the panel left open", {6000, sleep_after_5}, {10000, open_panel}, {69000, panel_open},
         {71000, dimmed}, {369000, panel_open}),
    CASE("auto sleep waits for the cable to go", {6000, sleep_after_5}, {6001, on_cable},
         {66000, dimmed}, {800000, looked_twice}, {800001, off_cable}),
    CASE("auto sleep leaves a sleeping handheld alone", {6000, sleep_after_5}, {30000, fall_asleep},
         {700000, wake_up}),
    CASE("a menu that has to give up", {66000, dimmed}, {70000, break_waiting}),
    CASE("auto sleep turned off by hand", {6000, chose_off}, {66000, dimmed}, {4000000, quiet}, {4000001, done}),
#endif
};

int main(void) {
    u32 i, failed = 0;
    for (i = 0; i <= sizeof(cases) / sizeof(cases[0]); i++) {
        int status;
        pid_t pid = fork();
        if (!pid) {
            int crashed = i == sizeof(cases) / sizeof(cases[0]);
            static const struct step after_crash[] = { {6000, lit}, {6001, done} };
#ifdef BIRD_TEST_LIST
            card = !crashed && !strcmp(cases[i].name, "a new list on the card");
#endif
            scenario = crashed ? "a launcher that died dimmed" : cases[i].name;
            steps = crashed ? after_crash : cases[i].steps;
            if (crashed) { brightness = MENU_DIM_RAW; strcpy(record, "250\n"); }
            fb_var = (struct fb_var_screeninfo){ .xres = RG34XX_FB_WIDTH, .yres = RG34XX_FB_HEIGHT,
                .xres_virtual = RG34XX_FB_WIDTH, .yres_virtual = RG34XX_FB_HEIGHT, .bits_per_pixel = 32,
                .red = { 16, 8, 0 }, .green = { 8, 8, 0 }, .blue = { 0, 8, 0 } };
            fb_fix = (struct fb_fix_screeninfo){ .smem_len = sizeof(pixels), .type = FB_TYPE_PACKED_PIXELS,
                .visual = FB_VISUAL_TRUECOLOR, .line_length = RG34XX_FB_WIDTH * 4 };
            if (application() == ACTION_SLEEP) {
                /* bird-standby turns the light off and knows the level. */
                expect(clock_ms == sleeps_at, "slept at the wrong time");
                expect(setting[0] ? !light_writes : brightness == (int)MENU_DIM_RAW, "the light flashed before sleep");
                _exit(0);
            }
            expect(broken, "the menu ended early");
            lit(); /* whatever comes next needs the light */
            _exit(0);
        }
        if (waitpid(pid, &status, 0) != pid || status) {
            fprintf(stderr, "menu dim: case %u failed, status %x\n", i, status);
            failed++;
        }
    }
    if (failed) return 1;
    printf("ok - menu dims once, wakes on the first press and rests while dimmed\n");
    return 0;
}
