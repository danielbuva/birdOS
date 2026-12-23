/* The Recent list, end to end: the launcher's real event loop against a
 * pretend card, one process for each menu, as on the handheld. The card keeps
 * its files between menus, /run is lost at a restart, and the power can go at
 * any write. Docs: docs/RECENT_GAMES.md. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

/* The menus are separate processes and share the card. */
static void *shared_memory(size_t bytes) {
    void *memory = mmap(0, bytes, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    return memory == MAP_FAILED ? 0 : memory;
}
#undef PROT_READ
#undef PROT_WRITE
#undef MAP_SHARED
#undef MAP_PRIVATE
#undef MADV_DONTNEED

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#include "../../../launcher/bird-launcher.c"

#define LOG "recent.txt"
#define CUT 77 /* exit status of a run that lost power */
enum { FB = 10, PAD, SOCKET, LIGHT, RUN_DIRECTORY, DIRECTORY, GAME, FILES = 100 };

struct file {
    char name[40], data[65536];
    u32 size, synced, volatile_run;
};
static struct card {
    struct file file[16];
    /* What the last menu did to the card, by file operation. */
    u32 log_opens, log_reads, log_writes, renames, syncs, setting_reads;
    int cut_at, mutations; /* lose power after this many changes */
    u32 torn;              /* and keep only this much of the last write */
    int garbage;           /* fill the lost part with old card contents */
} *card;

struct step { u64 at; void (*act)(void); };
static const struct step *steps;
static const char *scenario = "";
static u64 clock_ms;
static struct input_event pad[8];
static u32 pad_count, pad_at, wakeups;
static char power[128];
static u64 power_bytes;
static u32 pixels[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT];
static int brightness, button_held;
static u64 position[16];
static int appending[16];

static void expect(int ok, const char *what) {
    if (ok) return;
    fprintf(stderr, "recent games: %s: %s (t=%lu view=%u selection=%u count=%u limit=%u)\n",
            scenario, what, (unsigned long)clock_ms, view, selection, recent_count, recent_limit);
    _exit(1);
}

static const char *base(const char *path) {
    const char *slash = strrchr(path, '/');
    return slash ? slash + 1 : path;
}

static struct file *find(const char *name, int create) {
    struct file *spare = 0;
    for (u32 i = 0; i < 16; i++) {
        if (!strcmp(card->file[i].name, name)) return &card->file[i];
        if (!spare && !card->file[i].name[0]) spare = &card->file[i];
    }
    if (!create) return 0;
    expect(spare != 0, "the pretend card is full");
    memset(spare, 0, sizeof(*spare));
    snprintf(spare->name, sizeof(spare->name), "%s", name);
    return spare;
}

static void put(const char *name, const char *text) {
    struct file *f = find(name, 1);
    f->size = f->synced = (u32)strlen(text);
    memcpy(f->data, text, f->size);
}

static int changed(void) { return card->cut_at >= 0 && card->mutations++ == card->cut_at; }

static long wait_for_event(struct pollfd *polls, u64 count, const struct timespec *timeout) {
    u64 end = timeout ? clock_ms + (u64)timeout->sec * 1000 + (u64)timeout->nsec / 1000000 : (u64)-1;
    long ready = 0;
    wakeups++;
    while (steps->at <= end && pad_at == pad_count && !power_bytes) {
        if (steps->at > clock_ms) clock_ms = steps->at;
        (steps++)->act();
    }
    if (pad_at == pad_count && !power_bytes) {
        clock_ms = end;
        return 0;
    }
    for (u64 i = 0; i < count; i++)
        if ((polls[i].fd == PAD && pad_at < pad_count) || (polls[i].fd == SOCKET && power_bytes)) {
            polls[i].revents = POLLIN;
            ready++;
        }
    return ready;
}

static long open_card(const char *path, long flags, int in_run) {
    const char *name = base(path);
    struct file *f;
    int is_log = !strcmp(name, LOG);
    if (is_log) card->log_opens++;
    if (!strcmp(name, "recent-games")) card->setting_reads += !(flags & O_CREAT);
    f = find(name, (flags & O_CREAT) != 0);
    if (!f) return -ENOENT;
    f->volatile_run = (u32)in_run;
    if (flags & O_TRUNC) {
        f->size = f->synced = 0;
        if (!in_run && changed()) _exit(CUT);
    }
    position[f - card->file] = 0;
    appending[f - card->file] = (flags & O_APPEND) != 0;
    return FILES + (f - card->file);
}

long bird_test_syscall6(long n, long a0, long a1, long a2, long a3, long a4, long a5) {
    const char *path = (const char *)a1;
    struct file *f = a0 >= FILES && a0 < FILES + 16 ? &card->file[a0 - FILES] : 0;
    (void)a4; (void)a5;
    switch (n) {
    case 56:
        if (!strcmp(base(path), "fb0")) return FB;
        if (!strcmp(base(path), "event4")) return PAD;
        if (!strcmp(path, "brightness")) return LIGHT;
        if (!strcmp(path, "/run/bird")) return RUN_DIRECTORY;
        if (!strcmp(path, "/storage") || !strcmp(base(path), "roms") ||
            !strcmp(path, BIRD_DEVICE_BACKLIGHT_DIRECTORY) || !strcmp(base(path), "bird-data") ||
            !strcmp(base(path), "state")) return DIRECTORY;
        if (strstr(path, "roms/") || strstr(path, "media/")) return GAME;
        return open_card(path, a2, a0 == RUN_DIRECTORY);
    case 35:
        f = find(base(path), 0);
        if (!f) return -ENOENT;
        f->name[0] = 0;
        return 0;
    case 38: {
        struct file *from = find(base(path), 0), *to = find(base((const char *)a3), 0);
        expect(from != 0, "renamed a file that isn't there");
        if (!from->volatile_run) {
            card->renames++;
            expect(from->synced == from->size, "renamed a file the card doesn't hold yet");
        }
        if (to) to->name[0] = 0;
        snprintf(from->name, sizeof(from->name), "%s", base((const char *)a3));
        if (!from->volatile_run && changed()) _exit(CUT);
        return 0;
    }
    case 29:
        if ((u64)a1 == FBIOGET_VSCREENINFO) *(struct fb_var_screeninfo *)a2 = fb_var;
        else if ((u64)a1 == FBIOGET_FSCREENINFO) *(struct fb_fix_screeninfo *)a2 = fb_fix;
        else if (a0 == PAD && (u64)a1 == EVIOCGKEY_HELD) memset((void *)a2, button_held, 96);
        else return -22;
        return 0;
    case 222: return a4 == FB ? (long)pixels : -ENOENT;
    case 198: return SOCKET;
    case 113:
        *(struct timespec *)a1 = (struct timespec){ (s64)(clock_ms / 1000), (s64)(clock_ms % 1000) * 1000000 };
        return 0;
    case 73: return wait_for_event((struct pollfd *)a0, (u64)a1, (const struct timespec *)a2);
    case 62:
        if (!f) return -22;
        expect(a1 == 0 && a2 == SEEK_END, "odd seek");
        return (long)f->size;
    case 63:
        if (a0 == PAD) {
            if (pad_at == pad_count) return -EAGAIN;
            *(struct input_event *)a1 = pad[pad_at++];
            return sizeof(struct input_event);
        }
        if (a0 == SOCKET) {
            long count = (long)power_bytes;
            if (!count) return -EAGAIN;
            memcpy((void *)a1, power, power_bytes);
            power_bytes = 0;
            return count;
        }
        if (!f) return 0;
        a3 = (long)position[a0 - FILES];
        /* fall through */
    case 67: {
        u64 left;
        if (a0 == LIGHT) return snprintf((char *)a1, (size_t)a2, "%d\n", brightness) > 0 ? 4 : 0;
        if (!f) return 0;
        if (!strcmp(f->name, LOG)) card->log_reads++;
        left = (u64)a3 < f->size ? f->size - (u64)a3 : 0;
        if (left > (u64)a2) left = (u64)a2;
        memcpy((void *)a1, f->data + a3, left);
        if (n == 63) position[a0 - FILES] += left;
        return (long)left;
    }
    case 64: case 68: {
        u32 keep = (u32)a2;
        u64 at;
        if (a0 == LIGHT) { brightness = atoi(path); return a2; }
        if (!f) return a2;
        if (!strcmp(f->name, LOG)) card->log_writes++;
        at = n == 68 ? (u64)a3 : appending[a0 - FILES] ? f->size : position[a0 - FILES];
        expect(at + (u64)a2 <= sizeof(f->data), "a file outgrew the pretend card");
        if (!f->volatile_run && changed()) {
            if (keep > card->torn) keep = card->torn;
            memcpy(f->data + at, path, keep);
            if (card->garbage) memset(f->data + at + keep, 0xe5, (size_t)a2 - keep);
            f->size = (u32)at + (card->garbage ? (u32)a2 : keep);
            _exit(CUT);
        }
        memcpy(f->data + at, path, keep);
        if (f->size < at + keep) f->size = (u32)at + keep;
        if (n == 64) position[a0 - FILES] = at + keep;
        return a2;
    }
    case 82:
        if (f) { f->synced = f->size; card->syncs++; }
        return 0;
    case 57: case 215: case 200: case 233: case 101: return 0;
    }
    return -22;
}

static void key(u16 code, s32 value) {
    if (pad_at == pad_count) pad_at = pad_count = 0;
    pad[pad_count++] = (struct input_event){ .type = EV_KEY, .code = code, .value = value };
}
static void done(void) { _exit(0); }
static void press_a(void) { key(BTN_EAST, 1); key(BTN_EAST, 0); }
static void press_b(void) { key(BTN_SOUTH, 1); key(BTN_SOUTH, 0); }
static void press_down(void) { key(BTN_DPAD_DOWN, 1); key(BTN_DPAD_DOWN, 0); }
static void press_menu(void) { key(BTN_MODE, 1); key(BTN_MODE, 0); }
static void hold_menu(void) { key(BTN_MODE, 1); }
static void release_menu(void) { key(BTN_MODE, 0); }
static void backlight_moved(void) {
    static const char text[] = "change@/x\0SUBSYSTEM=backlight";
    power_bytes = sizeof(text);
    memcpy(power, text, sizeof(text));
}

/* The games the scenarios play, and the list they expect, newest first. */
static u32 games[8], wanted_count, wanted[RECENT_MAX];
static u32 start_row; /* go straight to a game's row in Games */
static void at_game(void) {
    view = VIEW_GAMES;
    active_system = catalog_entry_system(games[start_row]);
    selection = games[start_row] - catalog_system_first(active_system);
    /* The menu has read the log by now. Count only what the launch does. */
    card->log_opens = card->log_reads = card->log_writes = card->renames = card->syncs = 0;
}
static void list_open(void) {
    expect(view == VIEW_RECENT && selection == 0U, "the list isn't open on its first game");
    expect(recent_loaded && recent_shown() == wanted_count, "the list has the wrong length");
    for (u32 i = 0; i < wanted_count; i++)
        expect(recent_items[i] == wanted[i], "the list has the wrong thing or order");
}
static void in_games(void) { expect(view == VIEW_GAMES, "not back in the game's own list"); }
static void at_home(void) { expect(view == VIEW_MENU && !menu_page && selection == 0U, "not at Home"); }
static void on_recent_tile(void) {
    expect(view == VIEW_MENU && !menu_page && selected_node() == MENU_NODE_RECENT, "not on the Recent tile");
}
static void on_page(void) {
    expect(view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_CONTENT, "not back on the page it was opened from");
}
static void on_hardware(void) {
    expect(view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_HARDWARE, "not back on the page of the app");
}
static void nothing_read(void) { expect(!card->log_opens, "the log was opened, although the list came along"); }
static void read_once(void) { expect(card->log_opens == 1 && card->log_reads == 1, "not one read of the log"); }
static void one_append(void) {
    expect(card->log_opens == 1 && card->log_writes == 1 && !card->log_reads && !card->renames &&
               !card->syncs, "a launch did more than one append");
}
static void not_touched(void) { expect(!card->log_opens && !card->renames, "the log was touched"); }
static void no_compaction_yet(void) { expect(!card->renames && !card->syncs, "tidied before the menu was idle"); }
static void compacted(void) {
    struct file *f = find(LOG, 0);
    expect(card->renames == 1 && f && f->size <= RECENT_KEEP_BYTES, "the long log was not tidied");
    wakeups = 0;
}
static void stays_quiet(void) { expect(wakeups <= 1, "the idle menu woke up"); }
static void at_recent_row(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_CONTENT, MENU_NODE_MANAGE_CONTENT_RECENT);
}
static void at_tester(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_HARDWARE, MENU_NODE_MANAGE_HARDWARE_TESTER);
}
static void at_wifi(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_NETWORK, MENU_NODE_MANAGE_NETWORK_WIFI);
}
static void at_song(void) {
    view = VIEW_MEDIA_ENTRIES;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    active_media_category = 0U;
    selection = 1U;
}
static void one_page(void) { expect(recent_shown() == 9U && !recent_pages(), "not one screen"); }
static void two_pages(void) { expect(recent_shown() == 18U && recent_pages(), "not two screens"); }
static void four_pages(void) { expect(recent_shown() == 36U, "not four screens"); }
static void label_off(void) { expect(!strcmp(current_selected_text(), "RECENT LIST: OFF"), "wrong label"); }
static void label_9(void) { expect(!strcmp(current_selected_text(), "RECENT LIST: 9"), "wrong label"); }
static void label_18(void) { expect(!strcmp(current_selected_text(), "RECENT LIST: 18"), "wrong label"); }
static void label_36(void) { expect(!strcmp(current_selected_text(), "RECENT LIST: 36"), "wrong label"); }

#define RUN(want, ...) run((const struct step[]){ __VA_ARGS__, { (u64)-1, done } }, want)

/* One menu, from its start until it hands over. */
static void run(const struct step *script, int want) {
    int status;
    pid_t pid;
    card->log_opens = card->log_reads = card->log_writes = card->renames = 0;
    card->syncs = card->setting_reads = 0;
    card->mutations = 0;
    fflush(stdout);
    pid = fork();
    if (!pid) {
        steps = script;
        brightness = 250;
        clock_ms = 5000;
        fb_var = (struct fb_var_screeninfo){ .xres = RG34XX_FB_WIDTH, .yres = RG34XX_FB_HEIGHT,
            .xres_virtual = RG34XX_FB_WIDTH, .yres_virtual = RG34XX_FB_HEIGHT, .bits_per_pixel = 32,
            .red = { 16, 8, 0 }, .green = { 8, 8, 0 }, .blue = { 0, 8, 0 } };
        fb_fix = (struct fb_fix_screeninfo){ .smem_len = sizeof(pixels), .type = FB_TYPE_PACKED_PIXELS,
            .visual = FB_VISUAL_TRUECOLOR, .xpanstep = 1, .ypanstep = 1, .line_length = RG34XX_FB_WIDTH * 4 };
        _exit(application());
    }
    if (waitpid(pid, &status, 0) != pid || !WIFEXITED(status) || WEXITSTATUS(status) != want) {
        fprintf(stderr, "recent games: %s: ended with %x, not %d\n", scenario, status, want);
        exit(1);
    }
}

static void restart(void) {
    for (u32 i = 0; i < 16; i++)
        if (card->file[i].volatile_run) card->file[i].name[0] = 0;
}
static void new_card(void) {
    memset(card, 0, sizeof(*card));
    card->cut_at = -1;
}
static void play(u32 which) {
    start_row = which;
    RUN(ACTION_LAUNCH, {6000, at_game}, {6001, press_a});
}
static void want(u32 count, const u32 *list) {
    wanted_count = count;
    for (u32 i = 0; i < count; i++) wanted[i] = games[list[i]];
}
#define WANT(...) want(sizeof((u32[]){ __VA_ARGS__ }) / 4U, (u32[]){ __VA_ARGS__ })

static void from_play_to_resume(void) {
    scenario = "a new card";
    new_card();
    /* Nothing was opened yet, so there is no list to show. */
    RUN(0, {6000, press_menu}, {6001, at_home}, {6004, done});

    scenario = "playing";
    play(0);
    one_append();
    play(1);
    one_append();
    play(2);
    WANT(2, 1, 0);
    RUN(0, {5000, in_games}, {6000, press_menu}, {6001, list_open}, {6002, nothing_read},
        {6003, press_b}, {6004, in_games}, {6005, done});

    scenario = "resuming from the list";
    play(2);
    not_touched(); /* already the newest */
    WANT(1, 2, 0);
    RUN(ACTION_LAUNCH, {6000, press_menu}, {6001, press_down}, {6002, press_a});
    one_append();
    RUN(0, {5000, list_open}, {6001, nothing_read}, {6002, press_b}, {6003, on_recent_tile}, {6004, done});

    scenario = "after a restart";
    restart();
    RUN(0, {6000, read_once}, {6001, press_menu}, {6002, list_open}, {6003, read_once}, {6004, done});

    scenario = "an app, a song and the games in one list";
    RUN(ACTION_INPUT_TESTER, {6000, at_recent_row}, {6001, press_menu}, {6002, list_open},
        {6003, press_menu}, {6004, on_page}, {6005, at_tester}, {6006, press_a});
    RUN(ACTION_LAUNCH, {6000, on_hardware}, {6001, at_song}, {6002, press_a});
    wanted_count = 5;
    wanted[0] = ITEM_MEDIA | 1U;
    wanted[1] = ITEM_NODE | MENU_NODE_MANAGE_HARDWARE_TESTER;
    for (u32 i = 0; i < 3U; i++) wanted[i + 2U] = games[(const u32[]){1, 2, 0}[i]];
    RUN(0, {6000, press_menu}, {6001, list_open}, {6002, nothing_read}, {6003, done});
    restart();
    RUN(0, {6000, press_menu}, {6001, list_open}, {6002, done});
    /* Opened from the list, the app moves up and is there once. */
    RUN(ACTION_INPUT_TESTER, {6000, list_open}, {6001, press_down}, {6002, press_a});
    wanted[0] = ITEM_NODE | MENU_NODE_MANAGE_HARDWARE_TESTER;
    wanted[1] = ITEM_MEDIA | 1U;
    RUN(0, {5000, list_open}, {6000, done});
    /* A settings screen is not activity. */
    RUN(ACTION_WIFI, {6000, at_wifi}, {6001, press_a});
    restart();
    RUN(0, {6000, press_menu}, {6001, list_open}, {6002, done});
    restart();
    put("recent-games", "2\n");
    wanted_count = 2;
    RUN(0, {6000, press_menu}, {6001, list_open}, {6002, done});
}

static void on_the_handheld(void) {
    char line[256];
    struct file *f;
    scenario = "the setting";
    new_card();
    f = find(LOG, 1);
    for (u32 i = 0; i < 40; i++) {
        snprintf(line, sizeof(line), "%s\n", catalog_entry_path(40U - i));
        memcpy(f->data + f->size, line, strlen(line));
        f->size += (u32)strlen(line);
    }
    RUN(0, {6000, press_menu}, {6001, one_page}, {6002, press_menu}, {6003, at_recent_row},
        {6004, press_a}, {6005, label_18}, {6006, press_menu}, {6007, two_pages}, {6008, press_menu},
        {6009, on_page}, {6010, press_a}, {6011, label_36}, {6012, press_menu}, {6013, four_pages},
        {6014, press_menu}, {6015, press_a}, {6016, label_off}, {6017, press_menu}, {6018, on_page},
        {6019, done});
    f = find("recent-games", 0);
    expect(f && f->size == 1 && f->data[0] == '0', "off was not saved");

    scenario = "hidden";
    restart();
    RUN(0, {6000, press_menu}, {6001, at_home}, {6002, not_touched}, {6003, done});
    play(5);
    one_append();
    play(5);
    one_append(); /* it doesn't know the newest, and still reads nothing */
    RUN(0, {6000, at_recent_row}, {6001, press_a}, {6002, label_9}, {6003, press_menu},
        {6004, one_page}, {6005, done});

    scenario = "a setting nobody can read";
    for (u32 i = 0; i < 5; i++) {
        put("recent-games", (const char *[]){ "", "ten", "-1", "100", "9 9" }[i]);
        restart();
        RUN(0, {6000, press_menu}, {6001, one_page}, {6002, done});
    }
    put("recent-games", "99");
    restart();
    RUN(0, {6000, press_menu}, {6001, four_pages}, {6002, done});
}

static void brightness_chord(void) {
    scenario = "Menu and a volume key";
    new_card();
    play(0);
    restart();
    WANT(0);
    RUN(0, {6000, hold_menu}, {6001, list_open}, {6100, backlight_moved}, {6101, at_home},
        {6200, backlight_moved}, {6201, at_home}, {6300, release_menu}, {6301, at_home},
        {6400, press_menu}, {6401, list_open}, {6500, backlight_moved}, {6501, list_open},
        {6600, hold_menu}, {6601, at_home}, {6602, backlight_moved}, {6603, list_open}, {6604, done});
    scenario = "Menu wakes a dimmed panel";
    restart();
    RUN(0, {70000, hold_menu}, {70001, list_open}, {70002, backlight_moved}, {70003, list_open},
        {70004, done});
}

static void damaged_logs(void) {
    static char text[RECENT_WINDOW];
    const char *a = catalog_entry_path(games[0]), *b = catalog_entry_path(games[1]);
    struct { const char *format; u32 count; } log[] = {
        {"%s\n\n%s\n", 2}, {"%s\r\n%s\r\n", 2}, {"%s\n%s", 2}, {"%s\n%s\n/storage/roms/GB/Gone.gb\n", 2},
        {"\x01\x02\xff\n%s\n%s\n\xe5\xe5\xe5\xe5", 2}, {"%s\n%s\nnot a path\n/\n", 2},
        {"%s\n%s\n/storage/roms/GB", 2},
    };
    scenario = "a damaged log";
    WANT(1, 0);
    for (u32 i = 0; i < sizeof(log) / sizeof(log[0]); i++) {
        new_card();
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wformat-nonliteral"
        snprintf(text, sizeof(text), log[i].format, a, b);
#pragma clang diagnostic pop
        put(LOG, text);
        RUN(0, {6000, press_menu}, {6001, list_open}, {6002, done});
    }
}

static void long_log(void) {
    static char text[65536];
    u32 used = 0;
    struct file *f;
    scenario = "a long log";
    for (u32 i = 0; used < 20000U; i++)
        used += (u32)snprintf(text + used, sizeof(text) - used, "\n%s\n",
                              catalog_entry_path(games[(i * 5U) % 8U]));
    new_card();
    put(LOG, text);
    put("recent-games", "36");
    RUN(ACTION_LAUNCH, {6000, no_compaction_yet}, {30000, at_game}, {30001, press_a});
    f = find(LOG, 0);
    f->data[f->size] = 0;
    /* The next menu got the list from the last one, and still tidies. */
    {
        u32 seen = 0;
        wanted[seen++] = games[start_row];
        for (char *end = f->data + strlen(text); end > f->data && seen < 8U; end--) {
            char *start = end;
            if (*end != '\n') continue;
            while (start > f->data && start[-1] != '\n') start--;
            for (u32 g = 0; g < 8U && start < end; g++) {
                const char *path = catalog_entry_path(games[g]);
                u32 known = 0;
                if (strlen(path) != (size_t)(end - start) || memcmp(path, start, strlen(path))) continue;
                for (u32 k = 0; k < seen; k++) known |= wanted[k] == games[g];
                if (!known) wanted[seen++] = games[g];
            }
        }
        wanted_count = seen;
        expect(seen == 8U, "the fixture is short");
    }
    RUN(0, {6000, press_menu}, {6001, list_open}, {60000, no_compaction_yet}, {68000, compacted},
        {4000000, stays_quiet}, {4000001, done});
    restart();
    RUN(0, {6000, press_menu}, {6001, list_open}, {4000000, no_compaction_yet}, {4000001, done});
}

/* Lose power at every change, whole, torn or with old card contents in place
 * of the lost part. The games before it are always there, in order. */
static void power_cuts(void) {
    static struct card saved;
    static char text[65536];
    u32 used = 0, cuts = 0;
    scenario = "a power cut during a launch";
    new_card();
    play(0);
    play(1);
    play(2);
    saved = *card;
    for (int garbage = 0; garbage < 2; garbage++)
        for (u32 torn = 0; torn < strlen(catalog_entry_path(games[3])) + 2U; torn++) {
            /* A whole path is enough, unless old contents follow it. */
            int kept = torn > strlen(catalog_entry_path(games[3])) + (u32)garbage;
            *card = saved;
            card->cut_at = 0;
            card->torn = torn;
            card->garbage = garbage;
            start_row = 3;
            RUN(CUT, {6000, at_game}, {6001, press_a});
            card->cut_at = -1;
            restart();
            if (kept) WANT(3, 2, 1, 0);
            else WANT(2, 1, 0);
            RUN(0, {6000, press_menu}, {6001, list_open}, {6002, done});
            /* And the log goes on as if nothing happened. */
            play(4);
            if (kept) WANT(4, 3, 2, 1, 0);
            else WANT(4, 2, 1, 0);
            restart();
            RUN(0, {6000, press_menu}, {6001, list_open}, {6002, done});
            cuts++;
        }
    scenario = "a power cut while tidying";
    new_card();
    for (u32 i = 0; used < 9000U; i++)
        used += (u32)snprintf(text + used, sizeof(text) - used, "\n%s\n", catalog_entry_path(games[i % 8U]));
    used += (u32)snprintf(text + used, sizeof(text) - used, "\n%s\n\n%s\n\n%s\n",
                          catalog_entry_path(games[2]), catalog_entry_path(games[1]),
                          catalog_entry_path(games[0]));
    put(LOG, text);
    put("recent-games", "3");
    WANT(0, 1, 2);
    saved = *card;
    for (int cut = 0; cut < 3; cut++)
        for (u32 torn = 0; torn < 2U; torn++) {
            *card = saved;
            card->cut_at = cut; /* open, write, rename */
            card->torn = torn * 100U;
            RUN(CUT, {4000000, done});
            card->cut_at = -1;
            restart();
            /* After the rename the short log is already in place. */
            RUN(0, {6000, press_menu}, {6001, list_open},
                {68000, cut < 2 ? compacted : no_compaction_yet}, {68001, done});
            cuts++;
        }
    printf("ok - %u power cuts kept every earlier game\n", cuts);
}

/* The early menu does this when the card is ready, see
 * launcher-runtime-host.c. */
static void card_ready(void) { take_resume_note(); }
static void card_ready_while_held(void) { button_held = 1; take_resume_note(); }
static void note_gone(void) { expect(!find("resume", 0), "the note is still there"); }
static void on_game(void) {
    expect(view == VIEW_GAMES && item_on_row(selection) == games[start_row], "not on the game's row");
}

static void go_on_after_power_off(void) {
    char note[256];
    scenario = "a game saved at power off";
    for (u32 i = 0; i < 8U; i++) {
        new_card();
        play(i ? 0 : 1);
        restart();
        start_row = i;
        snprintf(note, sizeof(note), "%s\n", catalog_entry_path(games[i]));
        put("resume", note);
        RUN(ACTION_LAUNCH, {6000, at_home}, {6001, card_ready});
        note_gone();
        /* Leaving it ends on its row, and it was opened like any other. */
        want(2, (const u32[]){ i, i ? 0 : 1 });
        RUN(0, {5000, on_game}, {6000, press_menu}, {6001, list_open}, {6002, done});
        restart();
        RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
    }
    scenario = "someone is at the buttons";
    put("resume", note);
    RUN(0, {6000, press_a}, {6001, press_b}, {6002, card_ready}, {6003, at_home}, {6004, done});
    note_gone();
    put("resume", note);
    RUN(0, {6000, card_ready_while_held}, {6001, at_home}, {6002, done});
    note_gone();
    scenario = "a note cut short by a power cut";
    snprintf(note, sizeof(note), "%s\n", catalog_entry_path(games[3]));
    for (size_t length = strlen(note) - 1U; length; length--) {
        note[length] = 0;
        put("resume", note);
        RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
        note_gone();
    }
    scenario = "a note nobody can use";
    for (u32 i = 0; i < 5; i++) {
        put("resume", (const char *[]){ "", "\n", "/storage/roms/GB/Gone.gb\n", "system:GB\n", "menu-quit-sleep\n" }[i]);
        RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
        note_gone();
    }
}

static void jump_next(void) { key(H700_BTN_TR2, 1); key(H700_BTN_TR2, 0); }
static void jump_back(void) { key(H700_BTN_TL2, 1); key(H700_BTN_TL2, 0); }
static u32 row_before;
static void list_top(void) {
    view = VIEW_GAMES;
    selection = row_before = 0U;
    for (u32 i = 0; i < catalog.system_count; i++)
        if (catalog_system_entry_count(i) > catalog_system_entry_count(active_system)) active_system = i;
}
static int starts_group(u32 row) { return !row || letter_on_row(row) != letter_on_row(row - 1U); }
static void jumped_next(void) {
    expect(starts_group(selection), "not on the first game of a letter");
    for (u32 row = row_before + 1U; row < (selection ? selection : current_count()); row++)
        expect(!starts_group(row), "a letter was skipped");
    row_before = selection;
}
static void jumped_back(void) {
    expect(starts_group(selection), "not back on the first game of a letter");
    for (u32 row = selection + 1U; row < (row_before ? row_before : current_count()); row++)
        expect(!starts_group(row), "a letter was skipped on the way back");
    row_before = selection;
}
static void inside_letter(void) {
    while (starts_group(selection)) selection++;
    row_before = selection;
}
static void menu_stays(void) { expect(view == VIEW_MENU && !selection, "the shoulder button moved the menu"); }

static void by_letter(void) {
    static struct step script[140];
    u32 n = 0;
    scenario = "by letter";
    new_card();
    RUN(0, {6000, jump_next}, {6001, menu_stays}, {6002, jump_back}, {6003, menu_stays}, {6004, done});
    script[n++] = (struct step){6000, list_top};
    for (u32 i = 0; i < 60; i++) {
        script[n] = (struct step){6001 + n, i < 30 ? jump_next : jump_back}; n++;
        script[n] = (struct step){6001 + n, i < 30 ? jumped_next : jumped_back}; n++;
    }
    script[n] = (struct step){6001 + n, inside_letter}; n++;
    script[n] = (struct step){6001 + n, jump_back}; n++;
    script[n] = (struct step){6001 + n, jumped_back}; n++;
    script[n] = (struct step){6001 + n, done};
    run(script, 0);
}

int main(void) {
    u32 i;
    card = shared_memory(sizeof(*card));
    if (!card) return 1;
    /* Spread over the library, with paths of different lengths. */
    for (i = 0; i < 8U; i++) games[i] = (i * 397U + 3U) % catalog.entry_count;
    from_play_to_resume();
    on_the_handheld();
    brightness_chord();
    damaged_logs();
    long_log();
    power_cuts();
    go_on_after_power_off();
    by_letter();
    printf("ok - goes on with the game saved at power off, and jumps by letter\n");
    printf("ok - recent games: one write at a launch, none twice, no read after a game\n");
    return 0;
}
