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
enum { FB = 10, PAD, SOCKET, LIGHT, RUN_DIRECTORY, DIRECTORY, GAME, CLOCK, FILES = 100, COLLECTIONS_DIRECTORY };

struct file {
    char name[40], data[65536];
    u32 size, synced, volatile_run;
};
static struct card {
    struct file file[16];
    /* What the last menu did to the card, by file operation. */
    u32 log_opens, log_reads, log_writes, renames, syncs, setting_reads;
    u32 picture_opens, picture_reads, language_opens;
    /* Datagrams: one letter each for bird-chime, the last command for bird-init. */
    char chimes[64], command[32];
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
static u32 clock_page[8]; /* the clock chip's words, for a start without the menu */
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

static void append(const char *name, const char *text) {
    struct file *f = find(name, 1);
    memcpy(f->data + f->size, text, strlen(text));
    f->size = f->synced = f->size + (u32)strlen(text);
}

static int changed(void) { return card->cut_at >= 0 && card->mutations++ == card->cut_at; }

/* How often the picture was another one at two waits in a row. */
static u32 seen[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT], pictures;
static int watching;
static void watch_picture(void) {
    if (!watching || !memcmp(seen, pixels, sizeof(seen))) return;
    memcpy(seen, pixels, sizeof(seen));
    pictures++;
}

static long wait_for_event(struct pollfd *polls, u64 count, const struct timespec *timeout) {
    watch_picture();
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

/* The collections folder lists the card's .txt files that are not the menu's
 * own two logs. */
static u32 listed_files;
static long list_collections(u8 *out, u64 size) {
    u64 used = 0;
    for (; listed_files < 16; listed_files++) {
        const char *name = card->file[listed_files].name;
        size_t length = strlen(name), record = (19U + length + 1U + 7U) & ~7UL;
        if (length <= 4 || strcmp(name + length - 4, ".txt") || !strcmp(name, "favorites.txt") ||
            !strcmp(name, LOG))
            continue;
        if (used + record > size) break;
        memset(out + used, 0, record);
        out[used + 16] = (u8)record;
        memcpy(out + used + 19, name, length);
        used += record;
    }
    return (long)used;
}

static long open_card(const char *path, long flags, int in_run) {
    const char *name = base(path);
    struct file *f;
    int is_log = !strcmp(name, LOG);
    if (is_log) card->log_opens++;
    if (!strcmp(name, "language")) card->language_opens++;
    if (!strcmp(name, "recent-games")) card->setting_reads += !(flags & O_CREAT);
    if (strstr(path, "/scraper/")) card->picture_opens++;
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

static unsigned haptic_uploads, haptic_ticks, haptic_power, haptic_length;
long bird_test_syscall6(long n, long a0, long a1, long a2, long a3, long a4, long a5) {
    const char *path = (const char *)a1;
    struct file *f = a0 >= FILES && a0 < FILES + 16 ? &card->file[a0 - FILES] : 0;
    (void)a4; (void)a5;
    switch (n) {
    case 34: return 0;
    case 56:
        if (!strcmp(base(path), "fb0")) return FB;
        if (!strcmp(base(path), "event4")) return PAD;
        if (!strcmp(path, "brightness")) return LIGHT;
        if (strstr(path, "7000000.rtc/nvmem1/nvmem")) return CLOCK; /* not the first probed */
        if (strstr(path, "7000000.rtc/")) return -ENOENT;
        if (!strcmp(path, "/run/bird")) return RUN_DIRECTORY;
        if (!strcmp(path, "/storage") || !strcmp(base(path), "roms") ||
            !strcmp(path, BIRD_DEVICE_BACKLIGHT_DIRECTORY) || !strcmp(base(path), "bird-data") ||
            !strcmp(base(path), "state")) return DIRECTORY;
        if (!strcmp(base(path), "collections")) { listed_files = 0; return COLLECTIONS_DIRECTORY; }
        if (strstr(path, "roms/") || strstr(path, "media/")) return GAME;
        return open_card(path, a2, a0 == RUN_DIRECTORY);
    case 61: return list_collections((u8 *)a1, (u64)a2);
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
        else if (a0 == PAD && (u64)a1 == EVIOCSFF_RUMBLE) {
            struct haptic_effect *effect = (void *)a2;
            expect(effect->type == 0x50U && effect->id == -1 && effect->length, "not a new rumble effect");
            effect->id = 3;
            haptic_uploads++;
            haptic_power = effect->strong;
            haptic_length = effect->length;
        }
        else return -22;
        return 0;
    case 222: return a4 == FB ? (long)pixels : -ENOENT;
    case 79: /* every saved state is 1234 bytes, written at 99 */
        memset((void *)a2, 0, 128);
        ((u64 *)a2)[6] = 1234;
        ((u64 *)a2)[11] = 99;
        return 0;
    case 198: return SOCKET;
    case 50: return 0;
    case 206:
        if ((u64)a2 == 1U) {
            size_t used = strlen(card->chimes);
            if (used + 1U < sizeof(card->chimes)) card->chimes[used] = *path;
        } else if ((u64)a2 < sizeof(card->command)) {
            memcpy(card->command, path, (size_t)a2);
        }
        return a2;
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
        if (a0 == CLOCK) {
            expect((u64)a2 + (u64)a3 <= sizeof(clock_page), "past the clock's words");
            memcpy((void *)a1, (char *)clock_page + a3, (size_t)a2);
            return a2;
        }
        if (a0 == LIGHT) return snprintf((char *)a1, (size_t)a2, "%d\n", brightness) > 0 ? 4 : 0;
        if (!f) return 0;
        if (!strcmp(f->name, LOG)) card->log_reads++;
        if (strstr(f->name, ".pix")) card->picture_reads++;
        left = (u64)a3 < f->size ? f->size - (u64)a3 : 0;
        if (left > (u64)a2) left = (u64)a2;
        memcpy((void *)a1, f->data + a3, left);
        if (n == 63) position[a0 - FILES] += left;
        return (long)left;
    }
    case 64: case 68: {
        if (n == 64 && a0 == PAD) {
            const struct input_event *event = (const void *)a1;
            expect((u64)a2 == sizeof(*event) && event->type == 0x15U && event->code == 3U && event->value == 1,
                   "not the uploaded effect played once");
            haptic_ticks++;
            return a2;
        }
        u32 keep = (u32)a2;
        u64 at;
        if (a0 == CLOCK) {
            expect(n == 68 && (u64)a2 + (u64)a3 <= sizeof(clock_page), "an odd write to the clock");
            memcpy((char *)clock_page + a3, path, (size_t)a2);
            return a2;
        }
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
    case 200: /* bind: the uevent socket only, so the menu has no level socket here */
        return *(const unsigned short *)a1 == 1 ? -22 : 0;
    case 57: case 215: case 233: case 101: return 0;
    }
    return -22;
}

static void key(u16 code, s32 value) {
    if (pad_at == pad_count) pad_at = pad_count = 0;
    pad[pad_count++] = (struct input_event){ .type = EV_KEY, .code = code, .value = value };
}
static void done(void) { _exit(0); }
static void press_a(void) { key(BTN_EAST, 1); key(BTN_EAST, 0); }
static void press_right(void) { key(BTN_DPAD_RIGHT, 1); key(BTN_DPAD_RIGHT, 0); }
static void press_left(void) { key(BTN_DPAD_LEFT, 1); key(BTN_DPAD_LEFT, 0); }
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

/* Recent, opened as its tile opens it and left as B leaves it. */
static void toggle_list(void) {
    if (view == VIEW_RECENT) return_from_recent();
    else if (menu_lock != MENU_LOCK_KIDS && recent_limit && (!recent_loaded || recent_shown())) open_recent();
    else return;
    show_view();
    preserve_early_handoff_state();
}
static void panel_open(void) { expect(saver == SAVER_PANEL, "the Menu button didn't open the quick panel"); }
static void panel_shut(void) {
    expect(!saver && view == VIEW_MENU && !menu_page && selection == 0U, "the panel didn't close onto Home");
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
/* The tips of < and > around the value of the selected row, which ends where every
 * value does, and nothing on a row that opens something. */
static int chevrons(u32 row, u32 value) {
    int y = MENU_CONTENT_Y + (int)row * MENU_ROW_SPACING + 5 + 10;
    u32 back = pixels[(u32)(y - 9) * RG34XX_FB_WIDTH + (u32)MENU_ROW_LEFT + 2U];
    return (pixels[(u32)y * RG34XX_FB_WIDTH + (u32)MENU_VALUE_RIGHT - value * 6U * MENU_VALUE_SCALE - 17U] != back) +
           (pixels[(u32)y * RG34XX_FB_WIDTH + (u32)MENU_VALUE_RIGHT + 10U] != back);
}
static void value_marked(void) {
    const char *text = item_name(item_on_row(selection));
    expect(chevrons(selection, (u32)(strlen(text) - strlen(menu_node[selected_node()].label)) - 2U) == 2,
           "no chevrons around the value");
}
static void on_page(void) {
    expect(view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_APPEARANCE, "not back on the page it was opened from");
}
static void on_hardware(void) {
    expect(view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_CONTROLS, "not back on the page of the app");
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
    (void)go_to_menu_page(MENU_NODE_MANAGE_APPEARANCE, MENU_NODE_MANAGE_GAMES_RECENT);
}
static void at_tester(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_CONTROLS, MENU_NODE_MANAGE_CONTROLS_TESTER);
}
static void at_licenses(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_SYSTEM_ABOUT, MENU_NODE_MANAGE_SYSTEM_ABOUT_LICENSES);
}
static void at_song(void) {
    view = VIEW_MEDIA_ENTRIES;
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    active_media_category = 0U;
    selection = 1U;
}
static void one_page(void) { expect(recent_shown() == 9U && !view_has_pages(), "not one screen"); }
static void two_pages(void) { expect(recent_shown() == 18U && view_has_pages(), "not two screens"); }
static void four_pages(void) { expect(recent_shown() == 36U, "not four screens"); }
static void label_off(void) { expect(!strcmp(item_name(item_on_row(selection)), "RECENT LIST  OFF"), "wrong label"); }
static void label_9(void) { expect(!strcmp(item_name(item_on_row(selection)), "RECENT LIST  9"), "wrong label"); }
static void label_18(void) { expect(!strcmp(item_name(item_on_row(selection)), "RECENT LIST  18"), "wrong label"); }
static void label_36(void) { expect(!strcmp(item_name(item_on_row(selection)), "RECENT LIST  36"), "wrong label"); }

#define RUN(want, ...) run((const struct step[]){ __VA_ARGS__, { (u64)-1, done } }, want)

/* One menu, from its start until it hands over. */
static void run(const struct step *script, int want) {
    int status;
    pid_t pid;
    card->log_opens = card->log_reads = card->log_writes = card->renames = 0;
    card->syncs = card->setting_reads = 0;
    card->picture_opens = card->picture_reads = card->language_opens = 0;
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
static void f_remove(const char *name) {
    struct file *f = find(name, 0);
    if (f) f->name[0] = 0;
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
    RUN(0, {6000, toggle_list}, {6001, at_home}, {6004, done});

    scenario = "playing";
    play(0);
    one_append();
    play(1);
    one_append();
    play(2);
    WANT(2, 1, 0);
    RUN(0, {5000, in_games}, {6000, toggle_list}, {6001, list_open}, {6002, nothing_read},
        {6003, press_b}, {6004, in_games}, {6005, done});

    scenario = "resuming from the list";
    play(2);
    not_touched(); /* already the newest */
    WANT(1, 2, 0);
    RUN(ACTION_LAUNCH, {6000, toggle_list}, {6001, press_down}, {6002, press_a});
    one_append();
    RUN(0, {5000, list_open}, {6001, nothing_read}, {6002, press_b}, {6003, on_recent_tile}, {6004, done});

    scenario = "after a restart";
    restart();
    RUN(0, {6000, read_once}, {6001, toggle_list}, {6002, list_open}, {6003, read_once}, {6004, done});

    scenario = "an app, a song and the games in one list";
    RUN(ACTION_INPUT_TESTER, {6000, at_recent_row}, {6001, toggle_list}, {6002, list_open},
        {6003, toggle_list}, {6004, on_page}, {6005, at_tester}, {6006, press_a});
    RUN(ACTION_LAUNCH, {6000, on_hardware}, {6001, at_song}, {6002, press_a});
    wanted_count = 5;
    wanted[0] = ITEM_MEDIA | 1U;
    wanted[1] = ITEM_NODE | MENU_NODE_MANAGE_CONTROLS_TESTER;
    for (u32 i = 0; i < 3U; i++) wanted[i + 2U] = games[(const u32[]){1, 2, 0}[i]];
    RUN(0, {6000, toggle_list}, {6001, list_open}, {6002, nothing_read}, {6003, done});
    restart();
    RUN(0, {6000, toggle_list}, {6001, list_open}, {6002, done});
    /* Opened from the list, the app moves up and is there once. */
    RUN(ACTION_INPUT_TESTER, {6000, list_open}, {6001, press_down}, {6002, press_a});
    wanted[0] = ITEM_NODE | MENU_NODE_MANAGE_CONTROLS_TESTER;
    wanted[1] = ITEM_MEDIA | 1U;
    RUN(0, {5000, list_open}, {6000, done});
    /* A settings screen is not activity. */
    RUN(ACTION_LICENSES, {6000, at_licenses}, {6001, press_a});
    restart();
    RUN(0, {6000, toggle_list}, {6001, list_open}, {6002, done});
    restart();
    put("recent-games", "2\n");
    wanted_count = 2;
    RUN(0, {6000, toggle_list}, {6001, list_open}, {6002, done});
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
    RUN(0, {6000, toggle_list}, {6001, one_page}, {6002, toggle_list}, {6003, at_recent_row},
        {6004, press_a}, {6005, label_18}, {6005, value_marked}, {6006, toggle_list}, {6007, two_pages}, {6008, toggle_list},
        {6009, on_page}, {6010, press_a}, {6011, label_36}, {6012, toggle_list}, {6013, four_pages},
        {6014, toggle_list}, {6015, press_a}, {6016, label_off}, {6017, toggle_list}, {6018, on_page},
        {6019, done});
    f = find("recent-games", 0);
    expect(f && f->size == 1 && f->data[0] == '0', "off was not saved");

    scenario = "hidden";
    restart();
    RUN(0, {6000, toggle_list}, {6001, at_home}, {6002, not_touched}, {6003, done});
    play(5);
    one_append();
    play(5);
    one_append(); /* it doesn't know the newest, and still reads nothing */
    RUN(0, {6000, at_recent_row}, {6001, press_a}, {6002, label_9}, {6003, toggle_list},
        {6004, one_page}, {6005, done});

    scenario = "a setting nobody can read";
    for (u32 i = 0; i < 5; i++) {
        put("recent-games", (const char *[]){ "", "ten", "-1", "100", "9 9" }[i]);
        restart();
        RUN(0, {6000, toggle_list}, {6001, one_page}, {6002, done});
    }
    put("recent-games", "99");
    restart();
    RUN(0, {6000, toggle_list}, {6001, four_pages}, {6002, done});
}

static void brightness_chord(void) {
    scenario = "Menu and a volume key";
    new_card();
    play(0);
    restart();
    WANT(0);
    RUN(0, {6000, hold_menu}, {6001, panel_open}, {6100, backlight_moved}, {6101, panel_shut},
        {6200, backlight_moved}, {6201, panel_shut}, {6300, release_menu}, {6301, panel_shut},
        {6400, press_menu}, {6401, panel_open}, {6500, backlight_moved}, {6501, panel_open},
        {6600, press_menu}, {6601, panel_shut}, {6602, done});
    scenario = "Menu wakes a dimmed panel";
    restart();
    RUN(0, {70000, hold_menu}, {70001, panel_open}, {70002, backlight_moved}, {70003, panel_open},
        {70004, done});
}

/* The quick panel's Search and Random game (docs/MENU.md, The quick panel). */
static void quick_rows_all(void) {
    expect(quick_count >= 2U && quick_row[0] == MENU_NODE_PLAY_SEARCH && quick_row[1] == QUICK_RANDOM,
           "Search and Random game don't lead the panel");
}
static void on_search(void) { expect(view == VIEW_SEARCH && !saver, "the panel's Search didn't open"); }
static void to_settings_row(void) {
    u32 i = 0U;
    while (i < quick_count && quick_row[i] != MENU_NODE_MANAGE) i++;
    expect(i < quick_count, "the panel has no Settings row");
    quick_at = i;
}
static void on_settings(void) {
    expect(view == VIEW_MENU && menu_page == MENU_NODE_MANAGE && !saver, "the panel's Settings didn't open");
}
static void home_on_settings(void) {
    expect(view == VIEW_MENU && !menu_page && menu_row[selection] == MENU_NODE_MANAGE,
           "B from Settings didn't go Home to its tile");
}
static void kid_locked(void) {
    menu_lock = MENU_LOCK_KIDS;
    set_favorite(games[1], 1);
    (void)go_to_menu_page(MENU_NODE_HOME, 0U);
    show_view();
}
static void kid_rows(void) {
    for (u32 i = 0U; i < quick_count; i++)
        expect(quick_row[i] == MENU_NODE_PLAY_SEARCH || quick_row[i] == QUICK_RANDOM ||
               quick_row[i] == QUICK_BRIGHTNESS, "a kid's panel has more than it should");
    quick_rows_all();
}
static void kid_finds_favorites_only(void) {
    for (u32 i = 0U; i < catalog.entry_count; i++)
        expect(kid_may_play(i) == (i == games[1]), "a kid's search looks past the favorites");
}
static void kid_favorites_arrive(void) {
    char lines[512];
    u32 single = catalog_system_first(1U);
    snprintf(lines, sizeof(lines), "%s\nsystem:%s\n", catalog_entry_path(single), catalog_system_name(2U));
    clear_favorites();
    favorites_loaded = 0;
    search_type(0U); /* A, before Favorites could be read */
    expect(!search_count, "a kid saw a result before Favorites loaded");
    put("favorites.txt", lines);
    load_favorites_and_update_view();
    expect(search_count && selection == SEARCH_KEYS, "a kid's open search missed the new favorites");
    search_type(12U); /* AM */
    u32 expected = 0U;
    for (u32 i = 0U; i < catalog.entry_count; i++)
        if ((i == single || catalog_entry_system(i) == 2U) && strstr(catalog_entry_name(i), "AM"))
            expected++;
    expect(expected > 1U && search_count == expected, "a kid's narrower search missed games");
    for (u32 i = 0U; i < search_count; i++)
        expect(search_result[i] == single || catalog_entry_system(search_result[i]) == 2U,
               "a kid saw a game outside the allowed lists");
}
static void on_the_favorite(void) {
    expect(view == VIEW_FAVORITES && item_on_row(selection) == games[1],
           "a kid's Random game didn't stay in Favorites");
}
static void kid_at_home(void) { expect(view == VIEW_MENU && !menu_page, "B led a kid out of Home"); }
static void quick_panel(void) {
    scenario = "the quick panel";
    new_card();
    play(0);
    restart();
    RUN(0, {6000, press_menu}, {6001, panel_open}, {6002, quick_rows_all}, {6003, press_a},
        {6004, on_search}, {6005, press_b}, {6006, at_home}, {6007, done});
    scenario = "Settings from the quick panel";
    restart();
    RUN(0, {6000, press_menu}, {6001, to_settings_row}, {6002, press_a}, {6003, on_settings},
        {6004, press_b}, {6005, home_on_settings}, {6006, done});
    scenario = "the quick panel in a kid's menu";
    restart();
    RUN(0, {6000, kid_locked}, {6001, press_menu}, {6002, kid_rows}, {6003, kid_finds_favorites_only},
        {6004, press_a}, {6005, on_search}, {6006, press_b}, {6007, kid_at_home},
        {6008, press_menu}, {6009, press_down}, {6010, press_a}, {6011, on_the_favorite}, {6012, done});
    scenario = "a kid searches before Favorites arrives";
    new_card();
    RUN(0, {6000, kid_locked}, {6001, press_menu}, {6002, press_a}, {6003, on_search},
        {6004, kid_favorites_arrive}, {6005, done});
}

/* A second press right after the panel opened (docs/GAME_SWITCH.md, A double tap). */
static void again(void) { press_menu(); }
static void too_late(void) { clock_ms += 500; press_menu(); }
static void double_tap_list(void) {
    expect(!saver && view == VIEW_RECENT && selection == 0U && item_on_row(0) == games[0],
           "a double tap didn't open Recent on the game left last");
}
static void card_not_ready(void) { storage_ready = 0; recent_loaded = 0; recent_count = 0U; }
static void list_waits(void) {
    expect(!saver && view == VIEW_RECENT && !recent_loaded, "a double tap before the card read the list");
}
/* The card wakes the menu, here with a release that means nothing. */
static void card_arrives(void) { storage_ready = 1; release_menu(); }
static void quick_twice_tap(void) {
    scenario = "a double tap on Menu";
    new_card();
    play(0);
    put("game-switch", "");
    restart();
    put("game-switch", "");
    RUN(0, {6000, press_menu}, {6001, panel_open}, {6100, again}, {6101, double_tap_list},
        {6102, press_b}, {6103, at_home}, {6104, done});
    RUN(ACTION_LAUNCH, {6000, press_menu}, {6100, again}, {6102, press_a});
    scenario = "a double tap before the card is ready";
    restart();
    put("game-switch", "");
    RUN(0, {6000, card_not_ready}, {6001, press_menu}, {6100, again}, {6101, list_waits},
        {6200, card_arrives}, {7000, double_tap_list}, {7001, done});
    scenario = "a slow second tap";
    restart();
    put("game-switch", "");
    RUN(0, {6000, press_menu}, {6001, too_late}, {6502, panel_shut}, {6503, done});
    scenario = "a double tap without the trial file";
    f_remove("game-switch");
    RUN(0, {6000, press_menu}, {6100, again}, {6101, panel_shut}, {6102, done});
    scenario = "a double tap in a kid's menu";
    put("game-switch", "");
    RUN(0, {6000, kid_locked}, {6001, press_menu}, {6100, again}, {6101, kid_at_home}, {6102, done});
    scenario = "a double tap with RECENT LIST off";
    put("recent-games", "0\n");
    RUN(0, {6000, press_menu}, {6100, again}, {6101, panel_shut}, {6102, done});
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
        RUN(0, {6000, toggle_list}, {6001, list_open}, {6002, done});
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
    RUN(0, {6000, toggle_list}, {6001, list_open}, {60000, no_compaction_yet}, {68000, compacted},
        {4000000, stays_quiet}, {4000001, done});
    restart();
    RUN(0, {6000, toggle_list}, {6001, list_open}, {4000000, no_compaction_yet}, {4000001, done});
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
            RUN(0, {6000, toggle_list}, {6001, list_open}, {6002, done});
            /* And the log goes on as if nothing happened. */
            play(4);
            if (kept) WANT(4, 3, 2, 1, 0);
            else WANT(4, 2, 1, 0);
            restart();
            RUN(0, {6000, toggle_list}, {6001, list_open}, {6002, done});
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
            RUN(0, {6000, toggle_list}, {6001, list_open},
                {68000, cut < 2 ? compacted : no_compaction_yet}, {68001, done});
            cuts++;
        }
    printf("ok - %u power cuts kept every earlier game\n", cuts);
}

/* The early menu does this when the card is ready, see
 * launcher-runtime-host.c. */
static void card_ready(void) { take_resume_note(); }
static void card_ready_while_held(void) { button_held = 1; take_resume_note(); }
#if BIRD_BATTERY_EMPTY
static void card_ready_empty(void) {
    battery_percent = EMPTY_PERCENT;
    charging_state = 0;
    take_resume_note();
}
static void card_ready_empty_charging(void) {
    battery_percent = EMPTY_PERCENT;
    charging_state = 1;
    take_resume_note();
}
#endif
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
        RUN(0, {5000, on_game}, {6000, toggle_list}, {6001, list_open}, {6002, done});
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
    scenario = "a start the cable made, with Start on charger on";
    snprintf(note, sizeof(note), "%s\n", catalog_entry_path(games[3]));
    put("power_reason", "on 0x04 off 0x02 fault 0x00\n");
    put("online", "1\n");
    put("resume", note);
    RUN(ACTION_LAUNCH, {6000, at_home}, {6001, card_ready});
    note_gone();
    restart();
    put("plug-in", "off");
    scenario = "a start the cable made";
    snprintf(note, sizeof(note), "%s\n", catalog_entry_path(games[3]));
    put("power_reason", "on 0x04 off 0x02 fault 0x00\n");
    put("online", "1\n");
    put("resume", note);
    RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
    expect(find("resume", 0) != 0, "a charger start took the note");
    /* The button as well: an ordinary start, and the game goes on. */
    put("power_reason", "on 0x05 off 0x02 fault 0x00\n");
    RUN(ACTION_LAUNCH, {6000, at_home}, {6001, card_ready});
    note_gone();
    restart();
    put("online", "0\n");

    scenario = "a restart after a start the cable made";
    snprintf(note, sizeof(note), "%s\n", catalog_entry_path(games[3]));
    put("power_reason", "on 0x04 off 0x02 fault 0x00\n");
    put("charger-start", "r\n");
    put("resume", note);
    RUN(ACTION_LAUNCH, {6000, at_home}, {6001, card_ready});
    note_gone();
    restart();
    put("charger-start", "");

    scenario = "another game after a start the cable made";
    put("resume", note);
    start_row = 2;
    RUN(ACTION_LAUNCH, {6000, card_ready}, {6001, at_game}, {6002, press_a});
    expect(find("resume", 0) == 0, "the waiting game outlived a later launch");
    restart();
    put("power_reason", "on 0x01 off 0x02 fault 0x00\n");
    put("plug-in", "");
#if BIRD_BATTERY_EMPTY
    scenario = "an empty battery at the start keeps the note";
    put("resume", note);
    RUN(0, {6000, card_ready_empty}, {6001, at_home}, {6002, done});
    expect(find("resume", 0) != 0, "the note was taken with an empty battery");
    /* On a charger it goes on. */
    RUN(ACTION_LAUNCH, {6000, at_home}, {6001, card_ready_empty_charging});
    note_gone();
    restart();
#endif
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

/* RESUME GAME on LAST: with no note, the newest game of the log. */
static void card_ready_after_a_freeze(void) { put("resume-tried", "1\n"); take_resume_note(); }
static void card_ready_locked(void) { menu_lock = MENU_LOCK_KIOSK; take_resume_note(); menu_lock = 0U; }
static void card_ready_second_player(void) { person_id[0] = '2'; take_resume_note(); person_id[0] = 0; }
static void start_marked(void) { expect(find("resume-tried", 0) != 0, "no mark before the game"); }

static void open_the_last_game(void) {
    char text[512];
    scenario = "open the last game";
    new_card();
    play(1);
    play(4);
    put("resume-game", "always");
    start_row = 4;
    restart();
    /* No note is needed, and the next menu, after the game, takes the mark away. */
    RUN(ACTION_LAUNCH, {6000, at_home}, {6001, card_ready});
    start_marked();
    RUN(0, {5000, on_game}, {6002, done});
    expect(!find("resume-tried", 0), "the mark outlived the game");
    restart();
    /* A game the handheld never came back from is not opened again. */
    RUN(0, {6000, card_ready_after_a_freeze}, {6001, at_home}, {6002, done});
    restart();
    RUN(0, {6000, card_ready_locked}, {6001, at_home}, {6002, done});
    RUN(0, {6000, card_ready_second_player}, {6001, at_home}, {6002, done});
    RUN(0, {6000, card_ready_while_held}, {6001, at_home}, {6002, done});
    put("recent-games", "0");
    RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
    put("recent-games", "9");
    /* A newest game that is gone ends in the menu, not in the one before. */
    snprintf(text, sizeof(text), "\n%s\n\n/storage/roms/GB/Gone.gb\n", catalog_entry_path(games[1]));
    put(LOG, text);
    RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
    /* Apps are passed over. */
    snprintf(text, sizeof(text), "\n%s\n\napp:clock\n", catalog_entry_path(games[4]));
    put(LOG, text);
    RUN(ACTION_LAUNCH, {6000, at_home}, {6001, card_ready});
    /* A start the cable made only charges: LAST opens nothing and leaves no mark. */
    put("plug-in", "off");
    restart();
    put("power_reason", "on 0x04 off 0x02 fault 0x00\n");
    put("online", "1\n");
    RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
    expect(!find("resume-tried", 0), "a charger start marked a game as tried");
    put("power_reason", "on 0x01 off 0x02 fault 0x00\n");
    put("online", "0\n");
    put("plug-in", "");
    /* ON keeps to the note. */
    put("resume-game", "");
    restart();
    RUN(0, {6000, card_ready}, {6001, at_home}, {6002, done});
    printf("ok - LAST opens the newest game, once after a freeze, and never for a locked menu\n");
}

/* A new card carries a mark: its first menu opens the welcome, once. */
static void welcome_ready(void) { take_welcome(); }
static void welcome_while_held(void) { button_held = 1; take_welcome(); }
static void welcome_locked(void) { menu_lock = MENU_LOCK_KIOSK; take_welcome(); menu_lock = 0U; }

static void welcome_opens_once(void) {
    scenario = "a new card";
    new_card();
    restart();
    put("welcome", "1\n");
    RUN(ACTION_OPEN_APP, {6000, at_home}, {6001, welcome_ready});
    expect(!find("welcome", 0), "the mark is still there");
    restart();
    RUN(0, {6000, welcome_ready}, {6001, at_home}, {6002, done});
    scenario = "a new card with someone at the buttons, or locked";
    put("welcome", "1\n");
    RUN(0, {6000, welcome_while_held}, {6001, at_home}, {6002, done});
    RUN(0, {6000, welcome_locked}, {6001, at_home}, {6002, done});
    expect(find("welcome", 0) != 0, "the mark went without a welcome");
    printf("ok - a new card's first menu opens the welcome once, and no other start does\n");
}

/* After games that followed each other without a menu, the menu gets the last
 * one's file (docs/GAME_SWITCH.md). The supervisor has noted it as opened. */
#ifndef HANDOFF_ACTION_PATH /* the start's menu follows no game */
static void on_switched(void) {
    expect(view == VIEW_GAMES && item_on_row(selection) == games[2], "not on the row of the game played last");
}
static void on_top_of_recent(void) { expect(view == VIEW_RECENT && !selection, "not on top of Recent"); }
static void from_game_to_game(void) {
    static char gone[] = "/storage/roms/GB/Gone.gb";
    char text[256];
    scenario = "from game to game";
    for (u32 from_recent = 0; from_recent < 2U; from_recent++) {
        new_card();
        play(1);
        play(0);
        if (from_recent)
            RUN(ACTION_LAUNCH, {6000, toggle_list}, {6001, on_top_of_recent}, {6002, press_a});
        snprintf(text, sizeof(text), "\n%s\n", catalog_entry_path(games[2]));
        append(LOG, text);
        switched_path = catalog_entry_path(games[2]);
        want(3, (const u32[]){ 2, 0, 1 });
        if (from_recent) RUN(0, {5000, on_top_of_recent}, {5001, list_open}, {6002, done});
        else RUN(0, {5000, on_switched}, {6000, toggle_list}, {6001, list_open}, {6002, done});
        switched_path = 0;
    }
    /* One that is gone by now: the menu opens where it was left. */
    new_card();
    play(0);
    start_row = 0;
    switched_path = gone;
    RUN(0, {5000, on_game}, {6002, done});
    switched_path = 0;
    printf("ok - after a switch the menu opens on the game played last\n");
}
#endif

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

/* Rows that installed apps bring (docs/MENU.md). */
#define APPS "installed.tsv"
static void on_row(u32 page, const char *label) {
    expect(view == VIEW_MENU && menu_page == page && !strcmp(item_name(item_on_row(selection)), label),
           label);
}
static u32 app(const char *address) {
    return find_item(address, (u32)strlen(address));
}
static void open_page(u32 page) { (void)go_to_menu_page(page, 0U); }
/* On the first app: PortMaster is above them. */
static void at_tools(void) { open_page(MENU_NODE_TOOLS); selection = 1U; }
static void top_of_tools(void) { open_page(MENU_NODE_TOOLS); }
static void at_music(void) { open_page(MENU_NODE_CREATE_MUSIC); }
static void at_favorites(void) { view = VIEW_FAVORITES; selection = 0U; }
static void press_y(void) { key(BTN_NORTH, 1); key(BTN_NORTH, 0); }
static void press_r1(void) { key(H700_BTN_TR, 1); key(H700_BTN_TR, 0); }
static void on_clock(void) {
    on_row(MENU_NODE_TOOLS, "CLOCK");
    expect(!chevrons(selection, 5U), "chevrons on a row that opens an app");
}
static void on_timer(void) { on_row(MENU_NODE_TOOLS, "TIMER"); }
static void on_kerf(void) { on_row(MENU_NODE_CREATE_MUSIC, "KERF"); }
static void music_gone(void) { expect(view == VIEW_MENU && !menu_page && !selection && menu_row_count == MENU_TILES - 1U,
                                      "an emptied Create did not leave Home without it"); }
static void no_apps(void) {
    expect(menu_node_count == MENU_NODE_COUNT, "a row without an app");
    expect(menu_node[MENU_NODE_TOOLS].count == 2U && !menu_node_leads_somewhere(MENU_NODE_CREATE) &&
               !menu_node_leads_somewhere(MENU_NODE_CREATE_MUSIC), "a page without anything on it");
    expect(view == VIEW_MENU && !menu_page && menu_row_count == MENU_TILES - 1U &&
               menu_row[4] == MENU_NODE_TOOLS && menu_row[5] == MENU_NODE_RECENT, "Home shows Create without an app");
}
static void rows_in_place(void) {
    u32 clock = app("app:clock"), radio = app("app:radio"), manager = app("app:manager");
    expect(menu_node_count == MENU_NODE_COUNT + 6U, "the wrong number of app rows");
    expect(app("app:clock/timer") != ITEM_NONE && app("app:broken") == ITEM_NONE, "the wrong rows");
    expect(menu_row_count == MENU_TILES && menu_row[4] == MENU_NODE_CREATE && menu_row[5] == MENU_NODE_TOOLS &&
               !(menu_row_muted >> 4 & 3U), "apps did not bring Create to Home");
    /* A page this build does not have, and one nothing may be put on. */
    expect(menu_node[app("app:kerf") & ITEM_INDEX].parent == MENU_NODE_CREATE_MUSIC &&
               menu_node[app("app:later") & ITEM_INDEX].parent == MENU_NODE_TOOLS &&
               menu_node[manager & ITEM_INDEX].parent == MENU_NODE_MANAGE_GAMES, "on the wrong page");
    expect(item_can_be_recent(clock) && item_can_be_favorite(clock) && item_can_be_favorite(radio) &&
               !item_can_be_recent(manager) && !item_can_be_favorite(manager), "wrong lists");
}
/* An app on Listen comes before the albums, and the albums still open. */
static void listen_starts_with_radio(void) {
    media_section = CATALOG_MEDIA_SECTION_LISTEN;
    view = VIEW_MEDIA_CATEGORIES;
    selection = 0U;
    expect(!strcmp(item_name(item_on_row(selection)), "RADIO") && current_count() == 1U + catalog.listen_count &&
               item_on_row(1U) == (ITEM_CATEGORY | catalog.listen_first) &&
               item_on_row(current_count()) == ITEM_NONE, "Listen has the wrong rows");
}
static void first_album(void) {
    expect(view == VIEW_MEDIA_CATEGORIES && selection == 1U, "not back on the album");
}
static void in_album(void) {
    expect(view == VIEW_MEDIA_ENTRIES && active_media_category == catalog.listen_first, "the wrong album opened");
}
static void on_radio(void) {
    expect(view == VIEW_MEDIA_CATEGORIES && selection == 0U, "not back on RADIO");
}
static void like_a_full_picture(void) {
    static u32 now[sizeof(pixels) / 4U];
    memcpy(now, pixels, sizeof(pixels));
    draw_screen();
    expect(!memcmp(now, pixels, sizeof(pixels)), "the screen differs from a full picture");
}
static void on_tenth(void) { on_row(MENU_NODE_TOOLS, "APP 9"); expect(view_has_pages(), "no second page"); }
static void on_last(void) { on_row(MENU_NODE_TOOLS, "APP 63"); } /* MENU_APPS rows fit */
_Static_assert(MENU_APPS == 64U, "on_last names the last row that fits");
static void favorite_clock(void) {
    expect(favorites_loaded && favorite_rows() == 1U && favorite_item(0U) == app("app:clock"), "CLOCK is no favorite");
}
static void press_up(void) { key(BTN_DPAD_UP, 1); key(BTN_DPAD_UP, 0); }
static void redraw(void) { draw_screen(); }
static void nothing_left_but_games(void) {
    expect(favorites_loaded && !favorite_rows() && recent_count == 2U, "a removed app is still in a list");
}
static void nothing_left(void) {
    expect(favorites_loaded && !favorite_rows() && recent_loaded && recent_count == 1U,
           "a removed app is still in a list");
}
static int holds(const char *name, const char *text) {
    struct file *f = find(name, 0);
    if (!f || f->size >= sizeof(f->data)) return 0;
    f->data[f->size] = 0;
    return strstr(f->data, text) != 0;
}
static void app_line(char *text, size_t size, const char *address, const char *page, const char *label) {
    size_t used = strlen(text);
    snprintf(text + used, size - used, "row\t%s\t%s\t%s\n", address, page, label);
}

static void installed_apps(void) {
    static const char apps[] =
        "bird-apps 1\n"
        "app\tclock\t1.0\tsomething the menu does not read\n"
        "row\tclock\ttools.clock\tCLOCK\n"
        "row\tclock/timer\ttools\tTIMER\n"
        "on\tboot\tclock\n"
        "row\tkerf\tcreate.music.trackers\tKERF\n"
        "row\tradio\tlisten\tRADIO\n"
        "row\tmanager\tmanage.games\tMANAGER\n"
        "row\tlater\tquit\tLATER\n";
    static const char *const broken[] = {
        "row\tclock\ttools\tTWICE\n", "row\tportmaster\ttools\tA FIXED NAME\n",
        "row\tBroken\ttools\tX\n", "row\tbroken\ttools\n", "row\tbroken\ttools\t\n",
        "row\tbroken\ttools\tsmall\n", "row\tbroken\ttools\tMORE THAN 18 LETTERS\n",
        "row\tbroken\ttools\tX\tY\n", "row\tbroken/\ttools\tX\n", "row\t/broken\ttools\tX\n",
        "row\tbroken/a/b\ttools\tX\n", "row\t\ttools\tX\n", "row\n", "\n",
        "row\tbroken-broken-broken-broken-broken-broken\ttools\tX\n",
    };
    static char text[8193];
    size_t used;
    u32 lines = 8U;

    scenario = "no app";
    new_card();
    RUN(0, {5000, no_apps}, {6000, no_apps}, {6001, done});

    scenario = "installed apps";
    snprintf(text, sizeof(text), "%s", apps);
    for (u32 i = 0; i < sizeof(broken) / sizeof(broken[0]); i++, lines++)
        strcat(text, broken[i]);
    used = strlen(text);
    snprintf(text + used, sizeof(text) - used, "end\t%u\n", lines);
    put(APPS, text);
    RUN(ACTION_OPEN_APP, {5000, rows_in_place}, {6000, at_tools}, {6001, on_clock}, {6002, press_y},
        {6002, press_down}, {6002, press_a}, {6003, favorite_clock}, {6004, press_down}, {6005, on_timer}, {6006, press_a});
    expect(holds("bird-launch-request", "clock/timer\n") && find("bird-launch-request", 0)->size == 12U,
           "the request does not say which app");
    expect(holds("favorites.txt", "app:clock\n") && holds(LOG, "app:clock/timer\n"), "not saved by address");
    RUN(ACTION_OPEN_APP, {5000, on_timer}, {5001, like_a_full_picture}, {5002, favorite_clock},
        {6000, at_music}, {6001, on_kerf}, {6002, press_a});
    expect(holds("bird-launch-request", "kerf\n"), "the wrong app was asked for");
    RUN(ACTION_OPEN_APP, {5000, on_kerf}, {6000, listen_starts_with_radio}, {6001, press_down},
        {6002, press_a}, {6003, in_album}, {6004, press_b}, {6005, first_album},
        {6006, listen_starts_with_radio}, {6007, press_a});
    RUN(0, {5000, on_radio}, {6000, press_b}, {6001, toggle_list}, {6002, done});
    play(0);

    scenario = "half a list of apps";
    text[used] = 0;
    for (u32 i = 0; i < 5U; i++) {
        text[used] = 0;
        strcat(text, (const char *[]){ "", "end\t", "end\t99\n", "end\t23", "end\t23\nrow\n" }[i]);
        put(APPS, text);
        restart();
        RUN(0, {6000, no_apps}, {6001, done});
    }

    /* The app is gone, and so are its row and entries. Its lines stay. */
    scenario = "a removed app";
    put(APPS, "bird-apps 1\nend\t0\n");
    restart();
    RUN(0, {6000, nothing_left}, {6001, at_favorites}, {6002, press_b}, {6003, done});
    play(1);
    expect(holds("favorites.txt", "app:clock\n") && holds(LOG, "app:clock/timer\n"), "a line of the person is lost");
    snprintf(text, sizeof(text), "%send\t8\n", apps);
    put(APPS, text);
    RUN(0, {6000, favorite_clock}, {6001, done});

    /* Removed while its menu was away, as the store does. */
    scenario = "an app removed from its own page";
    RUN(ACTION_OPEN_APP, {6000, at_music}, {6001, press_a});
    put(APPS, "bird-apps 1\nend\t0\n");
    RUN(0, {5000, music_gone}, {5001, like_a_full_picture}, {6000, no_apps}, {6001, nothing_left_but_games},
        {6002, done});
    put(APPS, text);
    RUN(ACTION_OPEN_APP, {6000, at_tools}, {6001, press_down}, {6002, press_a});
    put(APPS, "bird-apps 1\nrow\tkerf\tcreate.music\tKERF\nrow\tclock\ttools\tCLOCK\nend\t2\n");
    /* The star comes with the next move, as for every other row. */
    RUN(0, {5000, on_clock}, {6000, favorite_clock}, {6001, press_down}, {6002, like_a_full_picture},
        {6003, done});

    scenario = "more apps than fit a page";
    snprintf(text, sizeof(text), "bird-apps 1\n");
    for (u32 i = 0; i < MENU_APPS + 8U; i++) {
        char address[16], label[16];
        snprintf(address, sizeof(address), "app-%u", i);
        snprintf(label, sizeof(label), "APP %u", i);
        app_line(text, sizeof(text), address, "tools", label);
    }
    snprintf(text + strlen(text), sizeof(text) - strlen(text), "end\t%u\n", MENU_APPS + 8U);
    put(APPS, text);
    RUN(ACTION_OPEN_APP, {6000, at_tools}, {6001, press_r1}, {6002, on_tenth}, {6004, press_a});
    RUN(0, {5000, on_tenth}, {5001, like_a_full_picture}, {6000, press_down}, {6001, like_a_full_picture},
        {6002, at_tools}, {6003, redraw}, {6004, press_r1}, {6005, like_a_full_picture}, {6006, top_of_tools},
        {6007, redraw}, {6008, press_up}, {6009, on_last}, {6010, like_a_full_picture}, {6011, done});
    printf("ok - installed apps bring their rows, and leave nothing in the menu when they go\n");
}

/* A game's picture beside the list (docs/MENU.md). Four games in a row: a
 * large picture with details, none, a small one, and one that is not listed. */
static u32 shelf;
static u32 kept_screen[sizeof(pixels) / 4U];
static void on_shelf(u32 row) {
    view = VIEW_GAMES;
    active_system = catalog_entry_system(shelf);
    selection = shelf - catalog_system_first(active_system) + row;
    draw_interactive_screen();
    key(0x2ff, 1); /* no button of ours: only ends the wait */
}
static void at_shelf(void) { on_shelf(0U); }
static void at_shelf_none(void) { on_shelf(1U); }
static void keep_screen(void) { memcpy(kept_screen, pixels, sizeof(pixels)); }
static void same_screen(void) {
    expect(!memcmp(kept_screen, pixels, sizeof(pixels)), "the closed menu left something behind");
}
static void at_home_again(void) {
    view = VIEW_MENU;
    menu_page = 0U;
    selection = 0U;
    draw_interactive_screen();
}
static void closed(void) { expect(beside == BESIDE_CLOSED && frame_x == FRAME_HOME_X, "the list is not in the middle"); }
static void nothing_opened(void) { expect(!card->picture_opens, "a picture file was opened"); }
static void sliding(void) { expect(beside == BESIDE_SLIDING, "the list is not moving"); }
static u32 at_pixel(int x, int y) { return pixels[y * (int)RG34XX_FB_WIDTH + x]; }
static void open_large(void) {
    expect(beside == BESIDE_OPEN && picture_width == 288U && picture_height == 272U, "the large picture is not open");
    int w = SCREEN_W < 720 ? 208 : 288, h = SCREEN_W < 720 ? 196 : 272;
    expect(at_pixel(BESIDE_X + 8, PICTURE_TOP) == 0xff0000U &&
           at_pixel(BESIDE_X + 7 + w, PICTURE_TOP + h - 1) == 0xff0000U &&
           at_pixel(BESIDE_X + 8 + w, PICTURE_TOP + h - 1) != 0xff0000U &&
           at_pixel(BESIDE_X + 7 + w, PICTURE_TOP + h) != 0xff0000U,
           "the picture is not where it belongs");
    like_a_full_picture();
}
static void open_none(void) {
    expect(beside == BESIDE_OPEN && !picture_width && picture_item == shelf + 1U, "the list did not stay at the left");
    like_a_full_picture();
}
static void open_small(void) {
    expect(beside == BESIDE_OPEN && picture_width == 100U && picture_item == shelf + 2U, "the small picture is not open");
    like_a_full_picture();
}
static void still_large(void) { expect(picture_item == shelf, "a picture was read before the highlight rested"); }
static void open_empty(void) { expect(beside == BESIDE_OPEN && picture_item != shelf, "not open from its first picture"); }
static void cut_short(void) {
    expect(beside == BESIDE_OPEN && selection + catalog_system_first(active_system) == shelf + 1U,
           "a press did not end the slide and move at once");
}
static void one_read_each(void) { expect(card->picture_reads == 2U, "more than two reads for a picture"); }
static void quiet(void) { wakeups = 0; }
static void pictures_row(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_APPEARANCE, MENU_NODE_MANAGE_APPEARANCE_PICTURES);
    expect(!strncmp(item_name(item_on_row(selection)), "BOX ART  ", 9), "no row for the pictures");
}
static void no_pictures_row(void) {
    expect(node_is_hidden(MENU_NODE_MANAGE_APPEARANCE_PICTURES), "a setting without its app");
}
static void pictures_are_off(void) { expect(!strcmp(item_name(item_on_row(selection)), "BOX ART  OFF"), "not off"); }

static void pictures_behind(void) { expect(!strcmp(item_name(item_on_row(selection)), "BOX ART  BEHIND"), "not behind"); }
static void pictures_in_rows(void) { expect(!strcmp(item_name(item_on_row(selection)), "BOX ART  IN ROWS"), "not in rows"); }
static int is_red(int x, int y) { return (at_pixel(x, y) & 0xffffU) == 0U && at_pixel(x, y) >> 16 > 80U; }
static void large_behind(void) {
    expect(beside == BESIDE_CLOSED && behind && is_red(0, 0) && is_red(SCREEN_W - 1, (int)RG34XX_FB_HEIGHT - 1) && is_red(300, 90) &&
               is_red(FRAME_HOME_X - 1, 200) && is_red(FRAME_HOME_X + 5, MENU_HELP_Y) && !is_red(300, 200), "the picture is not behind the menu");
    like_a_full_picture();
}
static void none_behind(void) {
    expect(!behind && picture_item == shelf + 1U && !is_red(0, 0) && !is_red(FRAME_HOME_X + 5, MENU_HELP_Y), "the wallpaper is not back");
    like_a_full_picture();
}
static int thumbs(void) {
    int count = 0;
    for (u32 row = 0; row < MENU_PAGE_ROWS; row++)
        count += at_pixel(MENU_ROW_LEFT + ROW_PICTURE_X + ROW_PICTURE_WIDTH / 2,
                          MENU_CONTENT_Y + (int)row * MENU_ROW_SPACING + 16) == 0xff0000U;
    return count;
}
static void no_small_ones(void) { expect(!thumbs() && row_text_x(rows_have_pictures()) > MENU_TEXT_X, "small pictures before the rest"); }
static void two_small_ones(void) {
    expect(thumbs() == 2 && !beside && !behind, "not the two small pictures");
    like_a_full_picture();
}
static void read_no_more(void) { expect(card->picture_reads == 2U, "a small picture was read twice"); }

static void put_pictures(const char *system, u64 serial, int copy) {
    static u64 table[64];
    struct art_head *head = (struct art_head *)table;
    struct art_entry *entry = (struct art_entry *)(head + 1);
    struct art_about about = { .year = 2001, .players = 2, .genre = "Puzzle", .developer = "Somebody" };
    char name[48];
    struct file *f;
    memset(table, 0, sizeof(table));
    *head = (struct art_head){ .magic = ART_MAGIC, .serial = serial, .count = 3U };
    entry[0] = (struct art_entry){ .game = art_hash(catalog_entry_path(shelf)), .at = 1U, .width = 288U,
                                   .height = 272U, .about = 0x58U };
    entry[1] = (struct art_entry){ .game = art_hash(catalog_entry_path(shelf + 1U)) };
    entry[2] = (struct art_entry){ .game = art_hash(catalog_entry_path(shelf + 2U)), .at = 0x59U, .width = 100U,
                                   .height = 60U };
    for (u32 i = 0; i < 3U; i++)
        for (u32 k = i + 1U; k < 3U; k++)
            if (entry[k].game < entry[i].game) {
                struct art_entry other = entry[i];
                entry[i] = entry[k];
                entry[k] = other;
            }
    head->sum = art_sum(head);
    snprintf(name, sizeof(name), "%s.%c", system, copy ? 'b' : 'a');
    f = find(name, 1);
    f->size = f->synced = sizeof(*head) + 3U * sizeof(*entry);
    memcpy(f->data, table, f->size);
    snprintf(name, sizeof(name), "%s.pix", system);
    f = find(name, 1);
    f->size = f->synced = 60000U;
    memset(f->data, 0, f->size);
    for (u32 i = 512U; i < f->size; i += 8U) f->data[i + 1U] = (char)0xf8; /* red */
    memcpy(f->data + 0x58 * 512, &about, sizeof(about));
    expect(art_offset(&(struct art_entry){ .at = 0x59U, .width = 100U, .height = 60U }, 1) + 300U < f->size, "short");
}

static void check_details_pictures(void) {
    finished_read = finished_count = 1U;
    finished_items[0] = shelf;
    menu_word[WORD_PLAYERS] = "JUGADORES";
    details_open();
    expect(saver == SAVER_DETAILS, "the game page did not open");
    int middle = SCREEN_W < 720 ? SCREEN_W / 4 : 192;
    int right = SCREEN_W - middle;
    expect(at_pixel(middle - 144, 96) == 0xff0000U && at_pixel(middle + 143, 367) == 0xff0000U &&
           at_pixel(right - 144, 96) == 0xff0000U && at_pixel(right + 143, 367) == 0xff0000U &&
           at_pixel(SCREEN_W / 2, 200) == details_colour.back, "cover and screenshot overlap");
    int year = 0;
    for (int y = 384; y < 405; y++)
        for (int x = 24; x < 72; x++) year |= at_pixel(x, y) == details_colour.text;
    expect(year, "the cover hid the first line of facts");
    for (int y = 410; y < 432; y++)
        for (int x = DETAILS_RIGHT - 136; x < DETAILS_RIGHT - 122; x++)
            expect(at_pixel(x, y) == details_colour.back, "the player count ran into the tick");
    stop_saver();
}

static void game_pictures(void) {
    static const char scraper[] = "bird-apps 1\nrow\tscraper\ttools\tSCRAPER\nend\t1\n";
    char system[32], name[48];
    struct file *f;
    for (shelf = 0U; catalog_entry_system(shelf) != catalog_entry_system(shelf + 5U); shelf++) {}
    snprintf(system, sizeof(system), "%s", catalog_entry_path(shelf) + sizeof(CATALOG_GAME_ROOT));
    *strchr(system, '/') = 0;

    scenario = "pictures without the scraper";
    new_card();
    put_pictures(system, 1U, 0);
    RUN(0, {6000, at_shelf}, {6500, closed}, {6501, no_pictures_row}, {6502, nothing_opened}, {6503, done});

    scenario = "a card without pictures";
    new_card();
    put(APPS, scraper);
    RUN(0, {6000, at_home_again}, {6001, nothing_opened}, {6002, at_shelf}, {6003, keep_screen}, {6900, closed},
        {6901, same_screen}, {6902, press_down}, {8000, closed}, {8001, done});

    scenario = "two full pictures above the facts";
    new_card();
    put(APPS, scraper);
    put_pictures(system, 1U, 0);
    snprintf(name, sizeof(name), "%s.pix", system);
    f = find(name, 0);
    struct art_about facts = { .year = 2001, .players = 2, .genre = "ABCDEFGHIJKLMNOPQRSTUVWXYZ1" };
    memcpy(f->data + 0x58 * 512, &facts, sizeof(facts));
    snprintf(name, sizeof(name), "%s.snap", system);
    put_pictures(name, 1U, 0);
    RUN(0, {6000, at_shelf}, {6500, open_large}, {6501, check_details_pictures}, {6600, done});

    scenario = "the list slides";
    new_card();
    put(APPS, scraper);
    put_pictures(system, 1U, 0);
    RUN(0, {6000, at_home_again}, {6001, keep_screen}, {6002, at_shelf}, {6003, press_down},
        {6004, press_up}, {6100, nothing_opened}, {6101, closed}, {6200, sliding}, {6500, open_large},
        {6501, one_read_each}, {6502, press_down}, {6600, still_large}, {6700, open_none}, {6701, press_down},
        {6900, open_small}, {6901, press_down}, {7200, like_a_full_picture}, {7201, at_home_again}, {7202, closed},
        {7203, same_screen}, {7204, at_shelf}, {7205, press_down}, {7206, press_up}, {7400, sliding},
        {7401, press_down}, {7402, cut_short}, {7403, like_a_full_picture}, {7700, open_none}, {7701, quiet},
        {90000, press_down}, {90010, done});
    scenario = "back from a game with the list at the left";
    RUN(ACTION_LAUNCH, {6000, at_shelf}, {7000, open_large}, {7001, press_a});
    RUN(0, {5000, open_empty}, {5001, like_a_full_picture}, {6000, open_large}, {6001, at_home_again},
        {6002, keep_screen}, {6003, redraw}, {6004, same_screen}, {6005, closed}, {6006, done});

    scenario = "the newest whole table";
    put_pictures(system, 2U, 1);
    snprintf(name, sizeof(name), "%s.b", system);
    f = find(name, 0);
    f->data[60] ^= 1;
    restart();
    RUN(0, {6000, at_shelf}, {7000, open_large}, {7001, done});
    f->size = 40U;
    RUN(0, {6000, at_shelf}, {7000, open_large}, {7001, done});
    snprintf(name, sizeof(name), "%s.a", system);
    find(name, 0)->data[60] ^= 1;
    RUN(0, {6000, at_shelf}, {7000, closed}, {7001, done});
    put_pictures(system, 3U, 0);

    scenario = "pictures behind the menu";
    RUN(0, {6000, pictures_row}, {6001, press_a}, {6002, pictures_behind}, {6003, at_home_again},
        {6003, redraw}, {6004, keep_screen}, {6005, at_shelf}, {6100, closed}, {6300, large_behind}, {6301, press_down},
        {6350, like_a_full_picture}, {6500, none_behind}, {6501, press_up}, {6700, large_behind},
        {6701, at_home_again}, {6702, same_screen}, {6703, redraw}, {6704, same_screen}, {6705, done});
    RUN(ACTION_LAUNCH, {6000, at_shelf}, {7000, large_behind}, {7001, press_a});
    RUN(0, {5000, closed}, {6000, large_behind}, {6001, at_home_again}, {6002, keep_screen}, {6003, redraw},
        {6004, same_screen}, {6005, done});

    scenario = "small pictures in the rows";
    restart();
    RUN(0, {6000, pictures_row}, {6001, press_a}, {6002, pictures_in_rows}, {6003, at_shelf}, {6004, redraw}, {6004, no_small_ones},
        {6100, no_small_ones}, {6300, two_small_ones}, {6301, press_down}, {6302, two_small_ones}, {6303, press_down},
        {6304, press_down}, {6700, two_small_ones}, {6701, read_no_more}, {9500, like_a_full_picture},
        {9501, at_home_again}, {9502, closed}, {9503, done});
    RUN(ACTION_LAUNCH, {6000, at_shelf}, {7000, two_small_ones}, {7001, press_a});
    RUN(0, {5000, no_small_ones}, {5000, like_a_full_picture}, {6000, two_small_ones}, {6001, done});

    scenario = "pictures switched off";
    restart();
    RUN(0, {6000, pictures_row}, {6001, press_a}, {6002, pictures_are_off}, {6003, at_shelf_none},
        {6004, press_up}, {7000, closed}, {7001, nothing_opened}, {7002, done});
    restart();
    RUN(0, {6000, at_shelf}, {7000, closed}, {7001, nothing_opened}, {7002, done});
    printf("ok - a game's picture opens beside the list, and costs nothing without one\n");
}

static void shot(const char *name) {
    const char *directory = getenv("BIRD_SHOTS");
    char path[512];
    FILE *out;
    if (!directory) return;
    snprintf(path, sizeof(path), "%s/%s.ppm", directory, name);
    if (!(out = fopen(path, "wb"))) return;
    fprintf(out, "P6 %u %u 255\n", (u32)RG34XX_FB_WIDTH, (u32)RG34XX_FB_HEIGHT);
    for (u32 i = 0; i < RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT; i++)
        fputc(pixels[i] >> 16 & 255, out), fputc(pixels[i] >> 8 & 255, out), fputc(pixels[i] & 255, out);
    fclose(out);
}

static void press_x(void) { key(BTN_WEST, 1); key(BTN_WEST, 0); }
static void on_collections_row(void) {
    (void)go_to_menu_page(MENU_NODE_PLAY, MENU_NODE_COLLECTIONS);
    draw_interactive_screen();
    expect(selected_node() == MENU_NODE_COLLECTIONS, "no Collections row in Play");
    shot("play");
    key(0x2ff, 1);
}
static void on_systems_row(void) {
    (void)go_to_menu_page(MENU_NODE_PLAY, MENU_NODE_PLAY_SYSTEMS);
    draw_interactive_screen();
    key(0x2ff, 1);
}
static void in_names(void) {
    expect(view == VIEW_COLLECTIONS && collection_count == 1U && !strcmp(collection_label[0], "RPG"),
           "the names are not listed");
    shot("collections");
}
static void in_rpg(void) {
    expect(view == VIEW_COLLECTION && open_count == 2U && open_items[0] == games[1] &&
               open_items[1] == games[2] && !selection, "the collection did not open");
    shot("collection");
}
static void add_page_in_rpg(void) {
    expect(view == VIEW_ADD && add_item == games[1] && add_members == 2U && !selection &&
               add_rows() == 6U && !strcmp(collection_label[0], "FINISHED"), "Y did not open Add to");
    shot("add-to");
}
static void one_left(void) {
    expect(view == VIEW_COLLECTION && open_count == 1U && open_items[0] == games[2],
           "the game was not taken out");
    shot("removed");
}
static void marked(void) {
    expect(view == VIEW_COLLECTION && is_favorite(games[2]), "Y, Down, A did not mark a favorite");
}
static void added(void) {
    expect(view == VIEW_GAMES, "adding did not go back to the list");
}
static void ticked(void) {
    expect(view == VIEW_GAMES && is_finished(games[3]) && !is_finished(games[2]), "no tick");
    draw_screen();
    shot("finished");
}
static void unticked(void) {
    expect(view == VIEW_GAMES && !is_finished(games[3]), "the tick stayed");
}
static void on_new_row(void) {
    expect(view == VIEW_ADD && selection == 0U && add_item_on_row(0U) == ITEM_NEW_COLLECTION, "not on New collection");
    shot("add-to-new");
}
static void on_the_game(void) {
    expect(view == VIEW_GAMES && selected_game() == games[3], "did not come back to the game");
}
static void still_named(void) { expect(view == VIEW_COLLECTIONS && !selection, "not back on the name"); }
static void still_in_rpg(void) {
    expect(view == VIEW_COLLECTION && selection == 1U && open_count == 2U,
           "did not come back into the collection");
}
static u32 before_random;
static void remember_row(void) { before_random = selection; }
static void moved_at_random(void) {
    expect(view == VIEW_GAMES && selection != before_random &&
               selection < catalog_system_entry_count(active_system), "X picked no other game");
    shot("random");
}
static void any_game(void) {
    expect(view == VIEW_GAMES && selected_game() != ITEM_NONE, "X on Systems picked no game");
}
static void left_empty(void) {
    expect(view == VIEW_MENU && menu_page == MENU_NODE_PLAY, "an emptied collection stayed open");
}

static void press_up(void);
static void held_second(void) {
    expect(view == VIEW_COLLECTION && move_mode == MOVE_HOLDING && selection == 1U &&
               open_items[1] == games[1] && open_items[0] == games[2], "the game was not carried down");
    shot("moving");
}
static void put_down(void) {
    expect(view == VIEW_COLLECTION && !move_mode && selection == 1U && open_items[1] == games[1],
           "the game was not put down");
}
static void put_back(void) {
    expect(view == VIEW_COLLECTION && !move_mode && selection == 1U && open_items[1] == games[1] &&
               open_items[0] == games[2], "B did not put it back");
}
static void arranging(void) {
    expect(view == VIEW_MENU && !menu_page && move_mode == MOVE_ARRANGING && !selection,
           "Home tiles did not start arranging Home");
}
static void holding_tile(void) {
    expect(move_mode == MOVE_HOLDING && selection == 1U && menu_row[1] == MENU_NODE_PLAY &&
               !strcmp(menu_node_label(menu_row[1]), "> PLAY <"), "the tile is not shown held");
    shot("tile-held");
}
static void tile_down(void) {
    expect(move_mode == MOVE_ARRANGING && menu_row[1] == MENU_NODE_PLAY &&
               !strcmp(menu_node_label(MENU_NODE_PLAY), "PLAY"), "the tile was not put down");
}
static void left_arranging(void) {
    expect(!move_mode && view == VIEW_MENU && menu_page == MENU_NODE_MANAGE_APPEARANCE &&
               selected_node() == MENU_NODE_MANAGE_APPEARANCE_TILES, "B did not leave");
}
static void on_tiles_row(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_APPEARANCE, MENU_NODE_MANAGE_APPEARANCE_TILES);
    draw_screen();
}

static void on_reset_row(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_APPEARANCE, MENU_NODE_MANAGE_APPEARANCE_RESET);
    draw_screen();
}
static void reset_asks(void) {
    expect(reset_armed && home_tile[0] == MENU_NODE_LISTEN, "Reset theme did not ask first");
}
static void reset_done(void) {
    u32 row = 0U;
    while (row < MENU_TILES && home_tile[row] == row + 1U) row++;
    expect(!reset_armed && home_count == MENU_TILES && row == MENU_TILES, "Reset theme did nothing");
}

static void moving(void) {
    char text[1024];
    const char *a, *b;
    scenario = "moving things";
    new_card();
    a = catalog_entry_path(games[1]);
    b = catalog_entry_path(games[2]);
    snprintf(text, sizeof(text), "%s\n/storage/roms/GB/Gone.gb\n%s\n", a, b);
    put("RPG.txt", text);
    RUN(0, {6000, on_collections_row}, {6001, press_a}, {6002, press_a}, {6003, press_y}, {6004, press_up},
        {6004, press_up}, {6005, press_a}, {6006, press_down}, {6007, held_second}, {6008, press_a},
        {6009, put_down}, {6010, press_y}, {6011, press_up}, {6011, press_up}, {6012, press_a},
        {6013, press_up}, {6014, press_b}, {6015, put_back}, {6016, done});
    snprintf(text, sizeof(text), "/storage/roms/GB/Gone.gb\n%s\n%s\n", b, a);
    expect(holds("RPG.txt", text), "the new order was not saved, or a line was lost");

    restart();
    RUN(0, {6000, on_tiles_row}, {6001, press_a}, {6002, arranging}, {6003, press_a}, {6004, press_down},
        {6005, holding_tile}, {6006, press_a}, {6007, tile_down}, {6008, press_b}, {6009, left_arranging},
        {6010, done});

    put("home-tiles", "listen play read watch create tools recent manage quit\n");
    restart();
    RUN(0, {6000, on_reset_row}, {6001, press_a}, {6002, reset_asks}, {6003, press_a}, {6004, reset_done},
        {6005, done});
    expect(!holds("home-tiles", "listen play read watch create tools recent manage quit\n"), "Reset theme left the old tiles on the card");
    printf("ok - moving: a tile and a row of a collection, put down and put back; Reset theme\n");
}

/* The collection or Favorites stays open under the panel's Search.
 * Take a game out or insert a star before the game left highlighted. */
static void edit_below_search(void) {
    int collection = view == VIEW_COLLECTION;
    if (collection) {
        expect(open_count == 3U, "the test collection lost a game");
        selection = 1U;
    } else {
        view = VIEW_FAVORITES;
        selection = 0U;
    }
    expect(item_on_row(selection) == 2U, "wrong game under Search");
    quick_search();
    const char *letter = catalog_entry_name(1U);
    while (*letter && (*letter < 'A' || *letter > 'Z')) letter++;
    expect(*letter != 0, "no letter to search for");
    search_type((u32)(*letter - 'A'));
    for (selection = 0U; selection < search_count && item_on_row(selection) != 1U; selection++) {}
    expect(selection < search_count, "the game to edit is missing");
    if (!collection) {
        /* Recent can cover Search too. */
        recent_items[0] = 1U;
        recent_count = recent_loaded = 1;
        open_recent();
    }
    open_add();
    expect(view == VIEW_ADD, "could not edit a list from the panel");
    u32 choice = collection ? ITEM_COLLECTION | find_collection("Trip") : ITEM_NODE | MENU_NODE_FAVORITES;
    for (selection = 0U; selection < add_rows() && add_item_on_row(selection) != choice; selection++) {}
    expect(selection < add_rows(), "the edited list is missing");
    (void)choose_add();
    if (!collection) (void)go_back();
    expect(view == VIEW_SEARCH && item_on_row(selection) == 1U, "the edit lost the result");
    (void)go_back();
    expect(view == (collection ? VIEW_COLLECTION : VIEW_FAVORITES) && current_count() == 2U &&
           selection == (collection ? 0U : 1U) && item_on_row(selection) == 2U,
           "B after an edit showed stale rows or the wrong game");
}

static void collections(void) {
    char text[1024];
    const char *a, *b;
    scenario = "collections";
    new_card();
    a = catalog_entry_path(games[1]);
    b = catalog_entry_path(games[2]);
    snprintf(text, sizeof(text), "%s\n%s\n/storage/roms/GB/Gone.gb\n", a, b);
    put("RPG.txt", text);
    RUN(0, {6000, on_collections_row}, {6001, press_a}, {6002, in_names}, {6003, press_a}, {6004, in_rpg},
        {6005, press_y}, {6006, add_page_in_rpg}, {6007, press_down}, {6007, press_down}, {6007, press_down}, {6008, press_a}, {6009, one_left},
        {6010, press_y}, {6011, press_down}, {6011, press_a}, {6012, marked}, {6013, press_b}, {6014, in_names},
        {6015, press_b}, {6016, done});
    snprintf(text, sizeof(text), "%s\n/storage/roms/GB/Gone.gb\n", b);
    expect(holds("RPG.txt", text), "removing lost another line");
    snprintf(text, sizeof(text), "%s\n", b);
    expect(holds("favorites.txt", text), "the favorite was not saved");

    restart();
    start_row = 1;
    RUN(0, {6000, at_game}, {6001, press_y}, {6002, press_down}, {6002, press_down}, {6002, press_down}, {6003, press_a}, {6004, added}, {6005, done});
    snprintf(text, sizeof(text), "%s\n/storage/roms/GB/Gone.gb\n%s\n", b, a);
    expect(holds("RPG.txt", text), "a game was not added at the end");

    start_row = 3;
    RUN(ACTION_COLLECTIONS, {6000, at_game}, {6001, press_y}, {6002, on_new_row}, {6003, press_a});
    snprintf(text, sizeof(text), "new\n%s\n", catalog_entry_path(games[3]));
    expect(holds("bird-launch-request", text), "the keyboard was not asked for a new one");
    RUN(0, {5000, on_the_game}, {5001, done});

    restart();
    RUN(ACTION_COLLECTIONS, {6000, on_collections_row}, {6001, press_a}, {6002, press_y});
    expect(holds("bird-launch-request", "edit\nRPG\n"), "the keyboard was not asked to edit");
    RUN(0, {5000, still_named}, {5001, done});

    scenario = "a finished game";
    restart();
    start_row = 3;
    RUN(0, {6000, at_game}, {6001, press_y}, {6002, press_down}, {6002, press_down}, {6003, press_a}, {6004, ticked}, {6005, done});
    snprintf(text, sizeof(text), "%s\n", catalog_entry_path(games[3]));
    expect(holds("Finished.txt", text), "the finished game was not written");
    restart();
    RUN(0, {6000, at_game}, {6001, ticked}, {6002, press_y}, {6003, press_down}, {6003, press_down}, {6004, press_a},
        {6005, unticked}, {6006, done});
    expect(!find("Finished.txt", 0), "an empty list was kept");

    scenario = "playing from a collection";
    restart();
    snprintf(text, sizeof(text), "%s\n%s\n", a, b);
    put("RPG.txt", text);
    RUN(ACTION_LAUNCH, {6000, on_collections_row}, {6001, press_a}, {6002, press_a}, {6003, press_down},
        {6004, press_a});
    RUN(0, {5000, still_in_rpg}, {5001, done});

    scenario = "a random game";
    restart();
    start_row = 0;
    RUN(0, {6000, at_game}, {6001, remember_row}, {6002, press_x}, {6003, moved_at_random}, {6004, done});
    restart();
    RUN(0, {6000, on_systems_row}, {6001, press_x}, {6002, any_game}, {6003, done});

    scenario = "taking the last game out";
    restart();
    snprintf(text, sizeof(text), "%s\n", a);
    put("RPG.txt", text);
    RUN(0, {6000, on_collections_row}, {6001, press_a}, {6002, press_a}, {6003, press_y},
        {6004, press_down}, {6004, press_down}, {6004, press_down}, {6005, press_a}, {6006, left_empty},
        {6007, done});
    expect(!find("RPG.txt", 0), "an empty collection was kept");
    scenario = "removing a game from the collection under Search";
    new_card();
    snprintf(text, sizeof(text), "%s\n%s\n%s\n", catalog_entry_path(1U), catalog_entry_path(2U),
             catalog_entry_path(3U));
    put("Trip.txt", text);
    RUN(0, {6000, on_collections_row}, {6001, press_a}, {6002, press_a}, {6003, edit_below_search}, {6004, done});
    scenario = "adding a game to Favorites under Search and Recent";
    new_card();
    snprintf(text, sizeof(text), "%s\n", catalog_entry_path(2U));
    put("favorites.txt", text);
    RUN(0, {6000, edit_below_search}, {6001, done});
    printf("ok - collections: open, add, remove, new, edit, play and a random game\n");
}

/* Sounds, the screensaver and clips (docs/MENU.md). */
static void still(void) { expect(!haptic_uploads && !haptic_ticks && haptic_fd < 0, "the motor was touched while off"); }
static void buzzed_move(void) {
    expect(haptic_uploads == 1U && haptic_ticks == 1U && haptic_length == 22U && haptic_power == 0xffffU, "no medium tick");
    expect(!card->chimes[0], "a sound datagram with only haptics on");
}
static void buzzed_open_and_back(void) { expect(haptic_ticks == 3U, "not one tick for each press"); }
static void at_haptics_row(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_SCREEN, MENU_NODE_MANAGE_SCREEN_HAPTICS);
    draw_screen();
}
static void haptics_started(void) {
    expect(chime_mode == CHIME_HAPTICS && haptic_uploads == 1U && haptic_ticks == 1U && haptic_length == 16U,
           "step 1, the old Light, was not tried as it was chosen");
    expect(!card->command[0], "a service was restarted for haptics");
    expect(find("haptics", 0) && !memcmp(find("haptics", 0)->data, "1", 1), "the choice was not kept");
}
static void haptics_at_top(void) {
    expect(haptic_length == 40U && haptic_power == 0xffffU, "step 10 is not the old Strong");
    expect(!memcmp(find("haptics", 0)->data, "strong", 6), "Right did not stop at 10");
}
static void haptics_down_to_off(void) {
    expect(haptic_fd < 0 && !find("haptics", 0), "Left did not stop at off, which keeps no file");
}
static void silent(void) { expect(!card->chimes[0] && !card->command[0], "a datagram without sounds"); }
static void before_the_card(void) {
    chime_known = 0;
    chime('m');
    expect(!strcmp(card->chimes, "m"), "a press before the card was not offered to bird-click");
}
static void heard_move(void) { expect(!strcmp(card->chimes, "hm"), "not the start and one move"); }
static void heard_open_and_back(void) { expect(!strcmp(card->chimes, "hmsb"), "not select and back"); }
static void heard_gone(void) { size_t n = strlen(card->chimes); expect(n && card->chimes[n - 1U] == 'g', "not told to stop"); }
static void at_sound_row(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_SCREEN, MENU_NODE_MANAGE_SCREEN_SOUND);
    draw_screen();
}
static void chime_started(void) {
    expect(chime_mode == 1U && !strcmp(card->command, "restart bird-chime"), "bird-chime was not started");
    expect(find("menu-sound", 0) && !memcmp(find("menu-sound", 0)->data, "clicks", 6), "the choice was not kept");
}
static u32 saved_selection;
static void saver_shows(void) {
    u32 lit = 0U;
    expect(saver, "no screensaver after a minute");
    for (u32 i = 0U; i < sizeof(pixels) / 4U; i++) lit += pixels[i] != 0U;
    expect(lit && lit < sizeof(pixels) / 16U, "the screensaver is not a few things on black");
    saved_selection = selection;
}
static void saver_gone(void) {
    expect(!saver && selection == saved_selection && view == VIEW_MENU, "the press did more than end the screensaver");
    expect(!memcmp(kept_screen, pixels, sizeof(pixels)), "the menu did not come back as it was");
}
static void saver_dimmed(void) { expect(saver && brightness == (int)MENU_DIM_RAW, "no dimming behind the screensaver"); }
static void not_dimmed(void) { expect(brightness != (int)MENU_DIM_RAW, "dimmed before the screensaver had its time"); }
static void press_stays(void) { expect(selection == saved_selection + 1U, "the next press did not move"); }
static void kids_saver(void) {
    expect(saver && menu_lock == MENU_LOCK_KIDS, "no screensaver in the locked menu");
    expect(!card->picture_opens && !card->picture_reads, "a child was shown a random game");
}

#if BIRD_DEVICE_FB_WIDTH < 720U
/* A clip made on a wider screen. Three frames fit the test card's file. */
#define CLIP_W 256U
#define CLIP_H 160U
#else
#define CLIP_W 32U
#define CLIP_H 24U
#endif
static void put_clip(void) {
    static const u16 colors[3] = {0xf800U, 0x07e0U, 0x001fU};
    struct clip_head head = {CLIP_MAGIC, CLIP_W, CLIP_H, 10U, 3U};
    char name[40];
    u32 bytes = art_bytes(CLIP_W, CLIP_H);
    struct file *f;
    snprintf(name, sizeof(name), "%016llx.clp", (unsigned long long)art_hash(catalog_entry_path(shelf)));
    f = find(name, 1);
    f->size = f->synced = ART_UNIT + 3U * bytes;
    memset(f->data, 0, f->size);
    memcpy(f->data, &head, sizeof(head));
    for (u32 frame = 0U; frame < 3U; frame++)
        for (u32 at = 0U; at < bytes; at += 8U) memcpy(f->data + ART_UNIT + frame * bytes + at, &colors[frame], 2U);
}
static u32 seen_colors;
static void look_at_clip(void) {
    u32 pixel = at_pixel(BESIDE_X + BESIDE_WIDTH / 2, PICTURE_TOP + 4);
#if BIRD_DEVICE_FB_WIDTH < 720U
    expect(at_pixel(BESIDE_X + 8, PICTURE_TOP) == pixel &&
           at_pixel(BESIDE_X + 215, PICTURE_TOP + 129) == pixel &&
           at_pixel(BESIDE_X + 216, PICTURE_TOP + 129) != pixel &&
           at_pixel(BESIDE_X + 215, PICTURE_TOP + 130) != pixel,
           "the video changed size or wrote over its edge");
#endif
    seen_colors |= pixel == 0xff0000U ? 1U : pixel == 0x00ff00U ? 2U : pixel == 0x0000ffU ? 4U : 0U;
}
static void clip_runs(void) {
    expect(clip_fd >= 0 && picture_width == CLIP_W && picture_height == CLIP_H, "the clip does not play");
    look_at_clip();
}
static void all_frames(void) { expect(seen_colors == 7U, "not every frame was shown"); }
static void clip_waits(void) { expect(clip_fd < 0 && picture_width == 288U, "a clip before the highlight rested"); }
static void clip_stopped(void) { expect(clip_fd < 0, "the clip went on after a press"); }

static void extras(void) {
    static const char scraper[] = "bird-apps 1\nrow\tscraper\ttools\tSCRAPER\nend\t1\n";
    char system[32];

    scenario = "a silent menu";
    new_card();
    RUN(0, {6000, press_down}, {6001, press_a}, {6002, press_b}, {6003, silent}, {6003, still}, {6004, done});

    scenario = "haptics";
    new_card();
    put("haptics", "medium");
    RUN(0, {6000, press_down}, {6001, buzzed_move}, {6002, press_a}, {6003, press_b}, {6004, buzzed_open_and_back},
        {6005, done});

    scenario = "switching haptics on";
    new_card();
    RUN(0, {6000, at_haptics_row}, {6001, press_a}, {6002, haptics_started}, {6003, done});

    scenario = "vibration steps with Left and Right and stops at the ends";
    new_card();
    put("haptics", "strong");
    RUN(0, {6000, at_haptics_row}, {6001, press_right}, {6002, haptics_at_top}, {6003, press_left},
        {6004, press_left}, {6004, press_left}, {6005, press_left}, {6006, press_left}, {6007, press_left},
        {6008, press_left}, {6009, press_left}, {6010, press_left}, {6011, press_left}, {6012, press_left},
        {6013, haptics_down_to_off}, {6014, done});

    scenario = "a press before the card is read";
    new_card();
    RUN(0, {6000, before_the_card}, {6001, done});

    scenario = "clicks";
    new_card();
    put("menu-sound", "clicks");
    RUN(0, {6000, press_down}, {6001, heard_move}, {6002, press_a}, {6003, press_b}, {6004, heard_open_and_back},
        {6005, done});
    new_card();
    put("menu-sound", "clicks");
    start_row = 0U;
    RUN(ACTION_LAUNCH, {6000, at_game}, {6001, press_a});
    heard_gone();

    scenario = "switching sounds on";
    new_card();
    RUN(0, {6000, at_sound_row}, {6001, press_a}, {6002, chime_started}, {6003, done});

    scenario = "the screensaver";
    new_card();
    put("screensaver", "on");
    brightness = 1000;
    RUN(0, {6000, keep_screen}, {30000, not_dimmed}, {70000, saver_shows}, {71000, press_down}, {71001, saver_gone},
        {71002, press_down}, {71003, press_stays}, {71004, done});
    brightness = 1000;
    RUN(0, {70000, saver_shows}, {200000, not_dimmed}, {320000, saver_dimmed}, {320001, done});

    for (shelf = 0U; catalog_entry_system(shelf) != catalog_entry_system(shelf + 5U); shelf++) {}
    snprintf(system, sizeof(system), "%s", catalog_entry_path(shelf) + sizeof(CATALOG_GAME_ROOT));
    *strchr(system, '/') = 0;
    scenario = "the screensaver for kids";
    new_card();
    put("screensaver", "on");
    put("lock", "kids");
    put(APPS, scraper);
    put_pictures(system, 1U, 0);
    brightness = 1000;
    RUN(0, {70000, kids_saver}, {70001, done});

    scenario = "a clip beside the list";
    new_card();
    put(APPS, scraper);
    put("pictures", "video");
    put_pictures(system, 1U, 0);
    put_clip();
    RUN(0, {6000, at_shelf}, {6600, clip_waits}, {7500, clip_runs}, {7600, clip_runs}, {7700, clip_runs},
        {7800, clip_runs}, {7801, all_frames}, {7802, press_down}, {7803, clip_stopped}, {9000, done});
    printf("ok - menu sounds, screensaver and clips, and nothing without them\n");
}

/* The menu in another language (docs/LANGUAGES.md). */
static void put_languages(void) {
    static const char *const names[] = {"es.birdlang", "pt.birdlang"};
    for (u32 i = 0U; i < 2U; i++) {
        char path[512];
        struct file *f = find(names[i], 1);
        FILE *file;
        snprintf(path, sizeof(path), "%s/%s", BIRD_TEST_LANGUAGES, names[i]);
        file = fopen(path, "rb");
        expect(file != 0, "no language file");
        f->size = f->synced = (u32)fread(f->data, 1, sizeof(f->data), file);
        fclose(file);
    }
}
static void at_language(void) { (void)go_to_menu_page(MENU_NODE_MANAGE_SYSTEM, MENU_NODE_MANAGE_SYSTEM_LANGUAGE); draw_screen(); }
static void at_dimming(void) { (void)go_to_menu_page(MENU_NODE_MANAGE_SCREEN, MENU_NODE_MANAGE_SCREEN_DIMMING); draw_screen(); }
static void speaks(const char *play, const char *back) {
    expect(!strcmp(menu_node[MENU_NODE_PLAY].label, play) && !strcmp(menu_word[WORD_BACK], back), "the wrong language");
    like_a_full_picture();
}
static void in_english(void) { speaks("PLAY", "BACK"); }
static void in_spanish(void) { speaks("JUGAR", "VOLVER"); }
static void in_brazil(void) { speaks("JOGAR", "VOLTAR"); }
static void english_row(void) { expect(!strcmp(item_name(item_on_row(selection)), "LANGUAGE  ENGLISH"), "wrong label"); }
static void spanish_row(void) { expect(!strcmp(item_name(item_on_row(selection)), "IDIOMA  ESPA" "lOL"), "wrong label"); }
static void spanish_off(void) { expect(!strcmp(item_name(item_on_row(selection)), "ATENUAR MENk  NO"), "wrong value"); }
static void saved_spanish(void) { expect(holds("language", "es"), "the language was not saved"); }
static void nothing_saved(void) { expect(!find("language", 0), "English needs no file"); }
static void no_language_read(void) { expect(!card->language_opens, "a menu after an app asked for its language"); }
static void languages(void) {
    struct file *f;
    scenario = "languages";
    new_card();
    put_languages();
    RUN(0, {6000, in_english}, {6001, at_language}, {6002, english_row}, {6003, press_right}, {6004, spanish_row},
        {6005, in_spanish}, {6006, saved_spanish}, {6007, press_b}, {6008, in_spanish}, {6009, press_b}, {6010, in_spanish},
        {6011, at_dimming}, {6012, press_a}, {6013, spanish_off}, {6014, in_spanish}, {6015, done});
    /* After an app it is right from the first picture, without asking the card. */
    RUN(ACTION_INPUT_TESTER, {6000, at_tester}, {6001, press_a});
    RUN(0, {0, in_spanish}, {6000, in_spanish}, {6001, no_language_read}, {6002, at_language}, {6003, press_right},
        {6004, in_brazil}, {6005, press_right}, {6006, in_english}, {6007, english_row}, {6008, nothing_saved}, {6009, done});
    RUN(ACTION_INPUT_TESTER, {6000, at_tester}, {6001, press_a});
    RUN(0, {0, in_english}, {6000, no_language_read}, {6001, done});
    /* A cold start draws first and asks the card behind the picture. */
    put("language", "pt     \n");
    restart();
    RUN(0, {0, in_english}, {6000, in_brazil}, {6001, done});
    restart();
    RUN(0, {0, at_dimming}, {6000, in_brazil}, {6001, done});
    /* A word nobody knows, a file of another build, half a file and none. */
    put("language", "xx");
    restart();
    RUN(0, {6000, in_english}, {6001, done});
    for (u32 damage = 0U; damage < 3U; damage++) {
        put_languages();
        put("language", "es");
        f = find("es.birdlang", 0);
        if (damage == 0U) f->data[0] ^= 1;
        else if (damage == 1U) f->size = 100U; /* cut inside the menu.s part */
        else f->name[0] = 0;
        restart();
        RUN(0, {6000, in_english}, {6001, at_language}, {6003, press_right}, {6004, in_brazil}, {6005, done});
    }
    /* With no file on the card there is only English. */
    f = find("language", 0);
    f->name[0] = 0;
    find("pt.birdlang", 0)->name[0] = 0;
    restart();
    RUN(0, {6000, at_language}, {6001, press_right}, {6002, english_row}, {6003, in_english},
        {6004, nothing_saved}, {6005, done});
    /* A opens the screen (bird-store languages); whatever it chose is read on
     * the way back. */
    put_languages();
    restart();
    RUN(ACTION_OPEN_APP, {6000, at_language}, {6001, press_a});
    expect(holds("bird-launch-request", "languages\n"), "not the Language screen");
    put("language", "pt");
    RUN(0, {0, in_brazil}, {6000, in_brazil}, {6001, done});
    printf("ok - the menu changes its language at once, and an odd language file changes nothing\n");
}

/* What somebody rests on is named for bird-ahead (bird-ahead.h): a console once, a game each time. */
static u32 ahead_games[2]; /* of two consoles */
static void expect_wish(u32 game, int rested) {
    struct file *f = find("ahead", 0);
    const char *path = catalog_entry_path(game);
    size_t size = strlen(path), word = rested ? 5U : 0U;
    expect(!strcmp(card->command, "restart bird-ahead"), "bird-ahead was not started");
    expect(f && f->size == size + word && !memcmp(f->data, path, size) &&
           !memcmp(f->data + size, "\ngame", word), "not what was rested on");
    memset(card->command, 0, sizeof(card->command));
}
static void ahead_game_first(void) { expect_wish(ahead_games[0], 1); wakeups = 0; }
static void ahead_game_next(void) { expect_wish(ahead_games[0] + 1U, 1); }
static void ahead_game_second(void) { expect_wish(ahead_games[1], 1); }
static void ahead_quiet(void) { expect(!card->command[0], "bird-ahead was started"); }
static void ahead_gone(void) { ahead_quiet(); expect(!find("ahead", 0), "the wish stayed after the cursor moved on"); }
static void ahead_still(void) { ahead_quiet(); expect(wakeups <= 1, "the menu woke for something it had asked for"); }
static void ahead_reset(void) { wakeups = 0; }
static void at_console(u32 which) {
    view = VIEW_GAMES;
    active_system = catalog_entry_system(ahead_games[which]);
    selection = 0U;
    draw_screen();
    key(317 /* a stick, which the menu ignores */, 0); /* so the menu looks at where it is */
}
static void at_first_console(void) { at_console(0U); }
static void at_second_console(void) { at_console(1U); }
static void at_consoles(void) {
    view = VIEW_SYSTEMS;
    selection = 0U;
    draw_screen();
    key(317 /* a stick, which the menu ignores */, 0);
}
static void ahead_console(void) { expect_wish(catalog_system_first(system_on_row(&catalog, 0U)), 0); wakeups = 0; }
static void ahead_flicked(void) { expect_wish(catalog_system_first(system_on_row(&catalog, 3U)), 0); wakeups = 0; }
static void no_console(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_GAMES, 0U);
    key(317 /* a stick, which the menu ignores */, 0);
}
static void at_ahead_setting(void) {
    (void)go_to_menu_page(MENU_NODE_MANAGE_GAMES, MENU_NODE_MANAGE_GAMES_AHEAD);
    draw_screen();
}
static void ahead_marked(void) { expect(find("ahead-on", 0) != NULL, "turning it on left no mark"); }
static void ahead_unmarked(void) { expect(!find("ahead-on", 0), "turning it off left the mark"); }
static void ahead(void) {
    ahead_games[0] = 0U;
    ahead_games[1] = catalog_system_first(catalog_entry_system(0U) + 1U);
    scenario = "an emulator got ready";
    new_card();
    /* Without the mark in /run nothing is asked, and each rest looks once. */
    RUN(0, {6000, at_consoles}, {6500, ahead_quiet}, {6501, ahead_reset}, {9000, ahead_still},
        {9001, at_second_console}, {9900, ahead_quiet}, {9901, done});
    new_card();
    put("ahead-on", "");
    /* A game is asked for after a short rest; moving on takes the wish back, and resting asks for the next. */
    RUN(ACTION_LAUNCH, {6000, at_first_console}, {6190, ahead_quiet}, {6210, ahead_game_first}, {6500, ahead_still},
        {6501, press_down}, {6502, ahead_gone}, {6690, ahead_quiet}, {6710, ahead_game_next},
        {7000, no_console}, {7001, ahead_gone},
        {9000, at_second_console}, {9210, ahead_game_second}, {11000, press_a});
    expect(!find("ahead", 0), "the wish outlived the menu");
    /* A console is asked for once, however often it is looked at. */
    restart();
    put("ahead-on", "");
    memset(card->command, 0, sizeof(card->command));
    RUN(0, {6000, at_consoles}, {6390, ahead_quiet}, {6410, ahead_console}, {9000, ahead_still},
        {9001, done});
    /* Flicking through the consoles asks only for the one where it ends. */
    restart();
    put("ahead-on", "");
    memset(card->command, 0, sizeof(card->command));
    RUN(0, {6000, at_consoles}, {6300, press_down}, {6600, press_down}, {6900, press_down}, {7290, ahead_quiet},
        {7310, ahead_flicked}, {9000, ahead_still}, {9001, done});
    /* Pages without games never ask. */
    restart();
    put("ahead-on", "");
    RUN(0, {6000, no_console}, {9000, ahead_quiet}, {9001, done});
    /* The setting in the menu holds from its press on, both ways. */
    restart();
    RUN(0, {6000, at_ahead_setting}, {6100, press_right}, {6200, ahead_marked}, {6300, at_consoles},
        {6710, ahead_console}, {7000, at_ahead_setting}, {7100, press_right}, {7200, ahead_unmarked},
        {7300, at_second_console}, {8000, ahead_quiet}, {8001, done});
    printf("ok - a game or an emulator is asked for after a rest, and the wish goes with the menu\n");
}

#ifdef BIRD_STRAIGHT
/* A start straight into a game (bird-straight.h): the menu program of the
 * start, so the card becomes ready while it runs. */
#define BLACK 0xff000000U
static const char cmdline[] = "quiet bird_release=v0.1.0-test panic=0\n";
static int panel_is_black(void) {
    for (u32 i = 0; i < RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT; i += 7)
        if (pixels[i] != BLACK) return 0;
    return 1;
}
static void black(void) {
    expect(panel_is_black(), "something was drawn");
    expect(!find("bird-first-frame-ready", 0), "black counted as a drawn menu");
    expect(find("bird-black-ready", 0) != 0, "no mark for the black start");
    expect(!clock_page[BIRD_STRAIGHT_AT / 4], "the word outlived the start");
}
static void menu_shown(void) {
    expect(!panel_is_black() && find("bird-first-frame-ready", 0), "no menu");
    expect(!find("bird-black-ready", 0), "the black start's mark stayed under its menu");
}
/* The signal interrupts the wait, so the loop's own check runs next. */
static void card_comes(void) { receive_storage_handoff_signal(); probe_storage(); straight_check(); }
/* The panel shows the name or the picture and not the menu. */
static void game_shown(void) {
    u32 ink = 0;
    for (u32 i = 0; i < RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT; i++) ink += pixels[i] != BLACK;
    expect(ink && ink < sizeof(pixels) / 4 / 3 && !find("bird-first-frame-ready", 0), "not the game alone");
}
static void card_comes_to_game(void) { card_comes(); game_shown(); }
static void card_comes_to_picture(void) {
    card_comes();
    expect(pixels[240 * RG34XX_FB_WIDTH + 360] == 0xffbabdbaU && pixels[0] == BLACK,
           "not the picture, dimmed and centred");
}
static void arm(u32 game) {
    char note[600];
    new_card();
    put("cmdline", cmdline);
    snprintf(note, sizeof(note), "%s\n", catalog_entry_path(games[game]));
    put("resume", note);
    memset(clock_page, 0, sizeof(clock_page));
    memset(pixels, 0x55, sizeof(pixels));
    clock_page[BIRD_STRAIGHT_AT / 4] = bird_straight_word(cmdline);
}
static void straight_starts(void) {
    u32 i, found = 0;
    for (i = 0; i < catalog.entry_count && found < 1; i++)
        if (!strncmp(catalog_entry_path(i), "/storage/roms/GB/", 17)) games[found++] = i;
    expect(found == 1, "no game in the compiled catalogue");

    scenario = "the card comes and the game starts";
    arm(0);
    RUN(ACTION_LAUNCH, {5100, black}, {5400, card_comes_to_game});
    expect(!find("resume", 0), "the note stayed");

    scenario = "a button";
    arm(0);
    RUN(0, {5100, black}, {5200, press_a}, {5201, menu_shown}, {5400, card_comes}, {5401, at_home}, {5402, done});

    scenario = "a slow card";
    arm(0);
    RUN(ACTION_LAUNCH, {5900, black}, {6100, menu_shown}, {6200, card_comes});

    scenario = "nothing to open";
    arm(0);
    find("resume", 0)->name[0] = 0;
    RUN(0, {5100, black}, {5400, card_comes}, {5401, menu_shown}, {5402, done});

    for (i = 0; i < 4; i++) {
        scenario = (const char *[]){ "another build's word", "a new build's try",
            "starts that did not finish", "no word" }[i];
        arm(0);
        if (i == 0) clock_page[BIRD_STRAIGHT_AT / 4] ^= 1;
        if (i == 1) clock_page[BIRD_TRIAL_AT / 4] = 0x42545232;
        if (i == 2) put("bird,boot-safe", "\1\1\1\1");
        if (i == 3) clock_page[BIRD_STRAIGHT_AT / 4] = 0;
        RUN(0, {5100, menu_shown}, {5101, done});
    }

    scenario = "its picture";
    arm(0);
    {
        struct file *f = find("resume-picture", 1);
        struct straight_picture head = { .magic = 0x32504742U, .width = 160, .height = 144,
                                         .state_size = 1234, .state_time = 99 };
        const char *path = catalog_entry_path(games[0]), *stem = strrchr(path, '/') + 1;
        snprintf(head.state, sizeof(head.state), "/storage/states/%.*s.state.auto",
                 (int)(strrchr(stem, '.') - stem), stem);
        memcpy(f->data, &head, sizeof(head));
        memset(f->data + sizeof(head), 0xff, 160 * 144 * 2);
        f->size = f->synced = sizeof(head) + 160 * 144 * 2;
    }
    RUN(ACTION_LAUNCH, {5100, black}, {5400, card_comes_to_picture});
    printf("ok - a start into a game: black, picture or name, button, slow card, and every case for the menu\n");
}
#endif

#ifdef BIRD_FIRST_HOME
/* The start's own menu, whose card becomes ready while it runs: Home before and
 * after (docs/MENU.md, Home in the first picture). */
#define FIRST_APPS "bird-apps 1\nrow\tfiles\ttools\tFILES\nrow\tkerf\tcreate.music\tKERF\nend\t2\n"
static const char *on_card_apps, *on_card_tiles;
static u32 first_rows[MENU_ROWS_MAX], first_count;
static void first_picture(void) {
    watching = 1;
    watch_picture();
    pictures = 0;
    first_count = menu_row_count;
    for (u32 i = 0; i < first_count; i++) first_rows[i] = menu_row[i];
}
static void home_card_comes(void) {
    if (on_card_apps) put("installed.tsv", on_card_apps);
    if (on_card_tiles) put("home-tiles", on_card_tiles);
    receive_storage_handoff_signal();
    probe_storage();
    /* The signal comes through a descriptor, which ends the wait. */
    pad[pad_count++] = (struct input_event){ .type = 0 };
}
static int home_is(const char *names) {
    char text[256] = "";
    for (u32 i = 0; i < menu_row_count; i++) {
        if (i) strcat(text, " ");
        strcat(text, menu_node[menu_row[i]].key + 5);
        if (menu_row_muted >> i & 1U) strcat(text, "-");
    }
    if (!strcmp(text, names)) return 1;
    fprintf(stderr, "Home: %s\n", text);
    return 0;
}
static const char *want_first, *want_last;
static void home_first(void) { expect(home_is(want_first), "not that Home in the first picture"); first_picture(); }
static void home_last(void) { expect(view == VIEW_MENU && !menu_page && home_is(want_last), "not that Home once the card is read"); }
static void home_still(void) { home_last(); expect(!pictures, "Home changed under the person's eyes"); }
static void home_once(void) { home_last(); expect(pictures == 1U, "Home did not change just once"); }
static void in_create(void) { expect(view == VIEW_MENU && menu_page == MENU_NODE_CREATE && menu_row_count, "the kept press did not open Create"); }
static void dock_first(void) {
    u32 roots = 0;
    for (u32 i = 0; i < menu_row_count; i++)
        if (menu_row[i] <= MENU_ROOTS) roots |= 1U << menu_row[i];
    expect(home_made && !(roots >> MENU_NODE_READ & 1U) && (roots >> MENU_NODE_TOOLS & 1U), "not the dock the start was told of");
}
static void still_home(void) { expect(view == VIEW_MENU && !menu_page && held_press, "the press was not kept"); }
static const char *note(const char *name) {
    static char text[256];
    struct file *f = find(name, 0);
    if (!f) return "";
    memcpy(text, f->data, f->size);
    text[f->size] = 0;
    return text;
}
static void home_start(const char *built, const char *tiles, const char *apps) {
    restart();
    f_remove("home-quiet");
    f_remove("home");
    f_remove("home-tiles");
    f_remove("installed.tsv");
    if (built) put("home", built);
    on_card_tiles = tiles;
    on_card_apps = apps;
}
static void first_homes(void) {
    static const char usual[] = "play listen read watch create tools recent- manage quit";
    static const char own[] = "create watch play listen read tools recent manage quit\n";
    char built[512], quiet[128];
    new_card();
    scenario = "a start that knows nothing of the apps";
    home_start(0, 0, FIRST_APPS);
    want_first = "play listen read watch tools recent manage quit", want_last = usual;
    RUN(0, {5100, home_first}, {5400, home_card_comes}, {5600, home_last}, {5601, done});
    snprintf(quiet, sizeof(quiet), "%s", note("home-quiet"));
    expect(!strcmp(quiet, "recent\n"), "the next start is not told");

    scenario = "the start after it";
    snprintf(built, sizeof(built), "-%s", quiet);
    home_start(built, 0, FIRST_APPS);
    want_first = usual;
    RUN(0, {5100, home_first}, {5400, home_card_comes}, {5600, home_still}, {5601, done});
    expect(!find("home-quiet", 0), "told again what is known");

    scenario = "tiles of one's own, Create first";
    snprintf(built, sizeof(built), "%s-%s", own, quiet);
    home_start(built, own, FIRST_APPS);
    want_first = want_last = "create watch play listen read tools recent- manage quit";
    RUN(0, {5100, home_first}, {5400, home_card_comes}, {5600, home_still}, {5601, done});
    expect(!find("home-quiet", 0), "told again what is known");

    scenario = "A on Create before its apps are read";
    home_start(built, own, FIRST_APPS);
    RUN(0, {5100, home_first}, {5200, press_a}, {5300, still_home}, {5400, home_card_comes}, {5600, in_create}, {5601, done});

    scenario = "the last app under Create is gone";
    home_start(built, own, "bird-apps 1\nrow\tfiles\ttools\tFILES\nend\t1\n");
    want_last = "watch play listen read tools recent- manage quit";
    RUN(0, {5100, home_first}, {5400, home_card_comes}, {5600, home_once}, {5601, done});
    expect(!strcmp(note("home-quiet"), "create recent\n"), "the next start is not told of an app that went");
    home_start(built, own, "bird-apps 1\nrow\tfiles\ttools\tFILES\nend\t1\n");
    RUN(0, {5100, home_first}, {5200, press_a}, {5400, home_card_comes}, {5600, home_last}, {5601, done});

    scenario = "everything there, and a note without tiles or roots";
    home_start("-\n", 0, FIRST_APPS);
    want_first = "play listen read watch create tools recent manage quit", want_last = usual;
    RUN(0, {5100, home_first}, {5400, home_card_comes}, {5600, home_once}, {5601, done});

    scenario = "Games first";
    home_start("games\n-read\n", 0, FIRST_APPS);
    RUN(0, {5100, dock_first}, {5101, done});

    scenario = "a card locked meanwhile";
    home_start(0, 0, FIRST_APPS);
    want_first = "play listen read watch tools recent manage quit";
    put("lock", "kiosk");
    RUN(0, {5100, home_first}, {5400, home_card_comes}, {5601, done});
    f_remove("lock");
    expect(!find("home-quiet", 0), "a locked Home was taken for the usual one");
    printf("ok - the start's first Home is the one that stays, and a press on it is kept\n");
}
#endif

int main(void) {
    u32 i;
    card = shared_memory(sizeof(*card));
    if (!card) return 1;
    /* Spread over the library, with paths of different lengths. */
    for (i = 0; i < 8U; i++) games[i] = (i * 397U + 3U) % catalog.entry_count;
#ifdef BIRD_FIRST_HOME
    first_homes();
    return 0;
#endif
#ifdef BIRD_STRAIGHT
    straight_starts();
    return 0;
#endif
    from_play_to_resume();
    on_the_handheld();
    brightness_chord();
    quick_panel();
    quick_twice_tap();
    damaged_logs();
    long_log();
    installed_apps();
    game_pictures();
    extras();
    languages();
    collections();
    moving();
    moving();
    power_cuts();
    go_on_after_power_off();
    welcome_opens_once();
    open_the_last_game();
#ifndef HANDOFF_ACTION_PATH
    from_game_to_game();
#endif
    by_letter();
    ahead();
    printf("ok - goes on with the game saved at power off, and jumps by letter\n");
    printf("ok - recent games: one write at a launch, none twice, no read after a game\n");
    return 0;
}
