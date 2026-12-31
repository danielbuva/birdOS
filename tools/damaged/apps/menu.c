/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The menu itself (launcher/bird-launcher.c) on a damaged card: its real event
 * loop, compiled with the sanitizers, under buttons pressed at random. The
 * card's files are real ones below a folder of our own (card.h), the screen is
 * exactly as large as the handheld's, so a write beside it is seen, and the
 * clock is ours. Lists a person made are looked at after every change.
 * menu-early.c is the same as the first menu of a start, which gets the card
 * while it runs. */
#include "card.h"
#include <setjmp.h>

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#define BIRD_STRAIGHT
#define BIRD_STATIC_BASE_PATH "/flash/bird/launcher-base.xrgb"
#ifdef MENU_EARLY
#define STORAGE_ANCHOR_MARKER "/run/bird/bird-storage-anchor-ready"
#define STORAGE_READY_SIGNAL "/run/bird/bird-storage-ready"
#define HANDOFF_ACTION_PATH "/run/bird/bird-launch-action"
#endif
#include "../../../launcher/bird-launcher.c"

#define STATE "/storage/bird-data/Bird/state/"
#define ART "/storage/bird-data/Bird/app-files/scraper/"
/* Not files: numbers far above any open file's. */
enum { FB = 5000, PAD, WATCH, LIGHT, LIGHTS, CLOCK_WORDS, SOCKET, SIGNAL, INPUTS };

/* ---- the handheld ---- */

static jmp_buf over;
static u64 clock_ms;
static int wakeups;              /* waits that took no time, since time last went by */
static int presses_left, plays;  /* what a random walk still does */
static struct input_event pad[8];
static u32 pad_count, pad_at;
static int from_games;           /* a walk comes back to a list of games */
static int new_list;             /* library.catalog was replaced: tell the menu */
static int storage_told, shoulders;
static void (*act)(void);        /* a test of its own instead of a walk */
static void new_catalog(void);
static void game_list(u32 game);

static void press(u16 code)
{
    pad_at = pad_count = 0;
    pad[pad_count++] = (struct input_event){ .sec = (s64)(clock_ms / 1000), .usec = (s64)(clock_ms % 1000) * 1000,
                                             .type = EV_KEY, .code = code, .value = 1 };
    pad[pad_count] = pad[0];
    pad[pad_count++].value = 0;
}

static void walk(void)
{
    static const u16 code[] = { BTN_DPAD_DOWN, BTN_DPAD_DOWN, BTN_DPAD_DOWN, BTN_DPAD_UP, BTN_DPAD_RIGHT,
        BTN_DPAD_RIGHT, BTN_DPAD_LEFT, BTN_EAST, BTN_EAST, BTN_EAST, BTN_EAST, BTN_SOUTH, BTN_SOUTH, BTN_NORTH, BTN_WEST,
        BTN_WEST, BTN_START, BTN_SELECT, BTN_SELECT, BTN_MODE, H700_BTN_TL, H700_BTN_TR, H700_BTN_TL2, H700_BTN_TR2,
        BTN_THUMBR };
    presses_left--;
    if (from_games && storage_ready && catalog.entry_count && view != VIEW_GAMES && !saver && !move_mode && !code_state && !chance(3)) {
        game_list(chance(catalog.entry_count));
        show_view();
        press(BTN_DPAD_DOWN);
        return;
    }
    if (!chance(40))
        new_catalog(), new_list = 1;
    if (!chance(25) && !saver && !move_mode && !code_state && view != VIEW_CHOICES) { /* another page, as if walked to */
        u32 page = chance(MENU_NODE_COUNT);
        if (menu_node[page].kind == MENU_KIND_PAGE) {
            (void)go_to_menu_page(page, chance(menu_node_count));
            show_view();
        }
    }
    shoulders = !chance(12);
    press(shoulders ? BTN_SELECT : code[chance(sizeof(code) / sizeof(*code))]);
}

static long wait_for(struct pollfd *polls, u64 count, const struct timespec *timeout)
{
    u64 end = timeout ? clock_ms + (u64)timeout->sec * 1000 + (u64)timeout->nsec / 1000000 : (u64)-1;
    long ready = 0;
    if (end == clock_ms) {
        if (++wakeups > 20000) {
            fprintf(stderr, "the menu never waits: view %u, saver %u, message %u, dimmed %u, start's work done %d\n",
                    view, saver, toast_now.kind, menu_dim_level, storage_ready);
            too_long(0);
        }
    } else
        wakeups = 0;
    for (u64 i = 0; i < count; i++)
        if (polls[i].fd == SIGNAL && !storage_told && clock_ms > 5100) {
            polls[i].revents = POLLIN;
            ready++;
        } else if (polls[i].fd == WATCH && new_list) {
            polls[i].revents = POLLIN;
            ready++;
        }
    if (ready)
        return ready;
    if (pad_at == pad_count && end != clock_ms) {
        if (act && storage_ready && (favorites_loaded || next_favorites_retry) && recent_loaded) {
            act();
            longjmp(over, 1);
        }
        if (end > clock_ms + 20 && chance(4)) {
            u64 far = clock_ms + (chance(30) ? 30 + chance(500) : 70000);
            if (end > far)      /* somebody comes back after a while */
                clock_ms = far;
            else {
                clock_ms = end;
                return 0;
            }
        } else if (end != (u64)-1 && chance(2)) {
            clock_ms = end;
            return 0;
        }
        if (!presses_left)
            longjmp(over, 1);
        clock_ms += 1 + chance(60);
        walk();
    }
    for (u64 i = 0; i < count; i++)
        if (polls[i].fd == PAD && pad_at < pad_count) {
            polls[i].revents = POLLIN;
            ready++;
        }
    return ready;
}

static long result_of(long value) { return value < 0 ? -errno : value; }

/* What the menu asks of the handheld itself, or -1: a file of the card. */
static long device_open(const char *path, long folder)
{
    const char *name = strrchr(path, '/');
    name = name ? name + 1 : path;
    if (!strcmp(name, "fb0")) return FB;
    if (!strcmp(name, "event4")) return PAD;
    if (!strcmp(path, "/dev/input")) return INPUTS;
    if (folder == LIGHTS) return LIGHT;
    if (!strcmp(path, BIRD_DEVICE_BACKLIGHT_DIRECTORY)) return LIGHTS;
    if (strstr(path, "7000000.rtc/")) return CLOCK_WORDS;
#ifdef MENU_EARLY
    if (!strcmp(name, "bird-storage-ready")) return SIGNAL;
#endif
    if (!strncmp(path, "/sys/", 5) || !strncmp(path, "/proc/", 6) || !strncmp(path, "/dev/", 5) ||
        !strncmp(path, "/opt/", 5)) return -ENOENT;
    return -1;
}

/* The room for a list of games is far larger than the list. What lies behind the
 * list is out of bounds here, though the menu's own memory. */
static void mark_list(const void *to, size_t asked, long got)
{
#ifdef __SANITIZE_ADDRESS__
#define MENU_ASAN 1
#elif defined(__has_feature)
#if __has_feature(address_sanitizer)
#define MENU_ASAN 1
#endif
#endif
#ifdef MENU_ASAN
    void __asan_poison_memory_region(void const volatile *, size_t);
    void __asan_unpoison_memory_region(void const volatile *, size_t);
    for (int slot = 0; slot < 2; slot++) {
        const char *room = (const char *)catalog_runtime_storage[slot], *end = room + sizeof(catalog_runtime_storage[0]);
        if ((const char *)to < room || (const char *)to >= end) continue;
        __asan_unpoison_memory_region(to, asked);
        const char *after = (const char *)to + (got > 0 ? got : 0);
        after += -(uintptr_t)after & 7;
        if (got >= 0 && after < end) __asan_poison_memory_region(after, (size_t)(end - after));
    }
#endif
}

/* A bad place in a file: what lies before it, up to a page of memory, comes
 * without a word, and only the next read fails. */
static long card_read(int fd, void *to, size_t n, off_t at, bool moves)
{
    static int short_fd = -1;
    mark_list(to, n, -1);
    size_t page = 4096 - (size_t)at % 4096;
    if (n > page && short_fd != fd && card_next(READ_FAILS, card_name(fd))) {
        short_fd = fd;
        return result_of(moves ? __real_read(fd, to, page) : __real_pread(fd, to, page, at));
    }
    short_fd = -1;
    long got = result_of(moves ? __wrap_read(fd, to, n) : __wrap_pread(fd, to, n, at));
    mark_list(to, n, got);
    return got;
}

long bird_test_syscall6(long n, long a0, long a1, long a2, long a3, long a4, long a5)
{
    const char *path = (const char *)a1;
    int fd = (int)a0;
    errno = 0;
    switch (n) {
    case 56: {
        long device = device_open(path, a0);
        if (device != -1) return device;
        return result_of(__wrap_openat(fd, path, (int)a2, (int)a3));
    }
    case 57: return fd < FB ? result_of(__wrap_close(fd)) : 0;
    case 63:
        if (fd == PAD) {
            if (pad_at == pad_count) return -EAGAIN;
            *(struct input_event *)a1 = pad[pad_at++];
            return sizeof(struct input_event);
        }
        if (fd == SIGNAL) {
            storage_told = 1;
            *(char *)a1 = '\n';
            return 1;
        }
        if (fd == WATCH) {
            struct { struct inotify_event event; char name[16]; } note = { .event = { .mask = IN_MOVED_TO, .len = 16 },
                                                                          .name = "library.catalog" };
            if (!new_list) return -EAGAIN;
            new_list = 0;
            memcpy((void *)a1, &note, sizeof(note));
            return sizeof(note);
        }
        if (fd >= FB) return -EAGAIN;
        return card_read(fd, (void *)a1, (size_t)a2, lseek(fd, 0, SEEK_CUR), true);
    case 67:
        if (fd == LIGHT) return snprintf((char *)a1, (size_t)a2, "100\n");
        if (fd >= FB) { memset((void *)a1, 0, (size_t)a2); return a2; }
        return card_read(fd, (void *)a1, (size_t)a2, a3, false);
    case 64: return fd == 1 || fd >= FB ? a2 : result_of(__wrap_write(fd, (void *)a1, (size_t)a2));
    case 68: return fd >= FB ? a2 : result_of(__wrap_pwrite(fd, (void *)a1, (size_t)a2, a3));
    case 62: return result_of(lseek(fd, a1, (int)a2));
    case 82: return result_of(__wrap_fsync(fd));
    case 35: return result_of(__wrap_unlinkat(fd, path, (int)a2));
    case 34: return result_of(__wrap_mkdirat(fd, path, (mode_t)a2));
    case 38: case 276:
        if (n == 276 && a4) {
            int there = __real_openat((int)a2, card_path((const char *)a3), O_RDONLY | O_CLOEXEC);
            if (there >= 0) {
                __real_close(there);
                return -EEXIST;
            }
        }
        return result_of(__wrap_renameat(fd, path, (int)a2, (const char *)a3));
    case 61:
        if (card_fails(READ_FAILS, card_name(fd))) return -EIO;
        return result_of(syscall(SYS_getdents64, fd, a1, a2));
    case 29:
        if ((u64)a1 == FBIOGET_VSCREENINFO) *(struct fb_var_screeninfo *)a2 = (struct fb_var_screeninfo){
            .xres = RG34XX_FB_WIDTH, .yres = RG34XX_FB_HEIGHT, .xres_virtual = RG34XX_FB_WIDTH,
            .yres_virtual = RG34XX_FB_HEIGHT, .bits_per_pixel = 32, .red = { 16, 8, 0 }, .green = { 8, 8, 0 }, .blue = { 0, 8, 0 } };
        else if ((u64)a1 == FBIOGET_FSCREENINFO) *(struct fb_fix_screeninfo *)a2 = (struct fb_fix_screeninfo){
            .smem_len = RG34XX_FB_BYTES, .type = FB_TYPE_PACKED_PIXELS, .visual = FB_VISUAL_TRUECOLOR, .xpanstep = 1,
            .ypanstep = 1, .line_length = RG34XX_FB_WIDTH * 4 };
        else if ((u64)a1 == EVIOCGKEY_HELD) {
            memset((void *)a2, 0, 96);
            if (shoulders) ((u64 *)a2)[H700_BTN_TL / 64] = LOCK_SHOULDERS;
        } else return -22;
        return 0;
    case 222:
        {
            void *map;
            if (a4 == FB) return posix_memalign(&map, 4096, (size_t)a1) ? -ENOMEM : (long)map;
            map = __real_mmap(0, (size_t)a1, (int)a2, (int)a3, (int)a4, a5);
            return map == MAP_FAILED ? -errno : (long)map;
        }
    case 215: return 0;
    case 233:
        /* Pages that are given back read as zeros. */
        if (a2 == MADV_DONTNEED) mark_list((void *)a0, (size_t)a1, -1), memset((void *)a0, 0, (size_t)a1);
        else if (a2 == MADV_POPULATE_READ && card_fails(READ_FAILS, card_path(BIRD_STATIC_BASE_PATH))) return -EFAULT;
        return 0;
    case 113: *(struct timespec *)a1 = (struct timespec){ (s64)(clock_ms / 1000), (s64)(clock_ms % 1000) * 1000000 }; return 0;
    case 101: clock_ms += 1; return 0;
    case 73: return wait_for((struct pollfd *)a0, (u64)a1, (const struct timespec *)a2);
    case 26: return WATCH;
    case 27: return 1;
    case 198: return SOCKET;
    case 206: return a2;
    case 200: case 50: return 0;
    case 79: return -ENOENT;
    }
    return -22;
}

/* ---- a card as it should be ---- */

static char text[1 << 20];
static u32 length;
static void __attribute__((format(printf, 1, 2))) say(const char *format, ...)
{
    va_list list;
    va_start(list, format);
    length += (u32)vsnprintf(text + length, sizeof(text) - length, format, list);
    va_end(list);
}

#define GAMES 60
static char game_path[GAMES][128], game_name[GAMES][64];
static int game_count;
static const struct { const char *name, *folder, *ending, *core; int kind, games; } consoles[] = {
    { "GAME BOY", "GB", "gb", "gambatte", CATALOG_LAUNCH_RETROARCH, 4 },
    { "GAME BOY ADVANCE", "GBA", "gba", "mgba", CATALOG_LAUNCH_RETROARCH, 25 },
    { "NINTENDO DS", "NDS", "nds", "drastic", CATALOG_LAUNCH_DRASTIC, 2 },
    { "PORTS", "PORTS", "sh", "-", CATALOG_LAUNCH_PORTMASTER, 3 },
    { "SNES", "SNES", "sfc", "snes9x", CATALOG_LAUNCH_RETROARCH, 20 },
};
static const struct { const char *name, *folder; int section, count; } albums[] = {
    { "MUSIC", "LISTEN/music", CATALOG_MEDIA_SECTION_LISTEN, 12 }, { "TALKS", "LISTEN/talks", CATALOG_MEDIA_SECTION_LISTEN, 2 },
    { "ALL", "READ", CATALOG_MEDIA_SECTION_READ, 2 }, { "MOVIES", "WATCH/movies", CATALOG_MEDIA_SECTION_WATCH, 3 },
};
#define CONSOLES ((int)(sizeof(consoles) / sizeof(*consoles)))
#define ALBUMS ((int)(sizeof(albums) / sizeof(*albums)))
#define MEDIA 24
static char media_path[MEDIA][128];
static int media_count;

static int by_path(const void *a, const void *b) { return strcmp(game_path[*(const int *)a], game_path[*(const int *)b]); }

static uint8_t catalog_file[1 << 16];
static u32 catalog_used, pool_used;
static char catalog_pool[1 << 15];
static void put32(u32 value) { memcpy(catalog_file + catalog_used, &value, 4), catalog_used += 4; }
static void put8(u32 value) { catalog_file[catalog_used++] = (uint8_t)value; }
static void align4(void) { while (catalog_used & 3U) put8(0); }
static u32 pooled(const char *word)
{
    u32 at = pool_used;
    strcpy(catalog_pool + at, word);
    pool_used += (u32)strlen(word) + 1U;
    return at;
}

/* library.catalog as generate-launcher-catalog.py writes it. Some games are
 * missing in some of them, as after a scan. */
static u32 make_catalog(int whole)
{
    struct catalog_file_header head = { .version = CATALOG_BINARY_VERSION, .header_bytes = CATALOG_BINARY_HEADER_BYTES };
    int order[GAMES], system[GAMES], first[CONSOLES], count[CONSOLES], rank[GAMES];
    static u32 name_at[GAMES], path_at[GAMES], media_name[MEDIA], media_at[MEDIA];
    int album_first[ALBUMS], album_count[ALBUMS], album_of[MEDIA];
    u32 names[CONSOLES], cores[CONSOLES], album_names[ALBUMS], album_core;
    game_count = media_count = 0;
    pool_used = catalog_used = 0;
    pooled("-");
    for (int s = 0; s < CONSOLES; s++) {
        first[s] = game_count;
        for (int i = 0; i < consoles[s].games; i++) {
            if (!whole && !chance(6)) continue;
            system[game_count] = s;
            snprintf(game_name[game_count], sizeof(*game_name), i % 7 == 3 ?
                     "%c%02d A RATHER LONG NAME THAT HAS TO SCROLL (EUROPE)" : "%c%02d GAME (USA)", 'A' + i, i);
            snprintf(game_path[game_count], sizeof(*game_path), "/storage/roms/%s/%s%02d.%s", consoles[s].folder,
                     i % 5 == 2 ? "Folder/Game " : "Game ", i, consoles[s].ending);
            game_count++;
        }
        count[s] = game_count - first[s];
        names[s] = pooled(consoles[s].name);
        cores[s] = pooled(consoles[s].core);
    }
    for (int i = 0; i < game_count; i++)
        name_at[i] = pooled(game_name[i]), path_at[i] = pooled(game_path[i]), order[i] = i;
    qsort(order, (size_t)game_count, sizeof(*order), by_path);
    for (int i = 0; i < game_count; i++) rank[i] = order[i] ^ i;
    album_core = pooled("mpv");
    for (int a = 0; a < ALBUMS; a++) {
        album_first[a] = media_count;
        for (int i = 0; i < albums[a].count; i++) {
            char name[40];
            snprintf(name, sizeof(name), "TRACK %02d", i);
            snprintf(media_path[media_count], sizeof(*media_path), "/storage/media/%s/track %02d.mp3", albums[a].folder, i);
            media_name[media_count] = pooled(name);
            media_at[media_count] = pooled(media_path[media_count]);
            album_of[media_count++] = a;
        }
        album_count[a] = media_count - album_first[a];
        album_names[a] = pooled(albums[a].name);
    }
    memcpy(head.magic, "BIRDCAT", 8);
    head.system_count = CONSOLES, head.entry_count = (u32)game_count, head.media_category_count = ALBUMS;
    head.media_entry_count = (u32)media_count, head.pool_bytes = pool_used;
    head.listen_first = 0, head.listen_count = 2, head.read_first = 2, head.read_count = 1, head.watch_first = 3, head.watch_count = 1;
    head.id_a = 1 + chance(1000000), head.id_b = chance(1000000), head.reserved[0] = (u8)chance(2);
    catalog_used = CATALOG_BINARY_HEADER_BYTES;
    for (int s = 0; s < CONSOLES; s++) put32(names[s]);
    for (int s = 0; s < CONSOLES; s++) put32(cores[s]);
    for (int s = 0; s < CONSOLES; s++) put32((u32)first[s]);
    for (int s = 0; s < CONSOLES; s++) put32((u32)count[s]);
    for (int s = 0; s < CONSOLES; s++) put8((u32)consoles[s].kind);
    align4();
    for (int i = 0; i < game_count; i++) put32(name_at[i]);
    for (int i = 0; i < game_count; i++) put32(path_at[i]);
    for (int i = 0; i < game_count; i++) put8((u32)system[i]);
    align4();
    for (int i = 0; i < game_count; i++) put8((u32)rank[i]), put8((u32)rank[i] >> 8);
    align4();
    for (int a = 0; a < ALBUMS; a++) put32(album_names[a]);
    for (int a = 0; a < ALBUMS; a++) put32(album_core);
    for (int a = 0; a < ALBUMS; a++) put32((u32)album_first[a]);
    for (int a = 0; a < ALBUMS; a++) put32((u32)album_count[a]);
    for (int a = 0; a < ALBUMS; a++) put8((u32)albums[a].section);
    align4();
    for (int a = 0; a < ALBUMS; a++) put8(CATALOG_LAUNCH_MPV);
    align4();
    for (int i = 0; i < media_count; i++) put32(media_name[i]);
    for (int i = 0; i < media_count; i++) put32(media_at[i]);
    for (int i = 0; i < media_count; i++) put8((u32)album_of[i]);
    align4();
    head.file_bytes = catalog_used + pool_used;
    memcpy(catalog_file, &head, sizeof(head));
    memcpy(catalog_file + catalog_used, catalog_pool, pool_used);
    return head.file_bytes;
}

/* Damage that is close to right, and often passes the menu's checks: a word of the tables is
 * another one that may stand there, or the texts lost their ends. */
static void bend_catalog(u32 size)
{
    struct catalog_file_header *head = (void *)catalog_file;
    u32 tables = size - head->pool_bytes;
    for (u32 n = 1 + chance(12); n--;) {
        u32 at = CATALOG_BINARY_HEADER_BYTES + chance((tables - CATALOG_BINARY_HEADER_BYTES) / 4) * 4, value = chance(head->pool_bytes);
        switch (chance(7)) {
        case 6: value += head->pool_bytes; memcpy(catalog_file + at, &value, 4); break;
        case 0: case 1: memcpy(catalog_file + at, &value, 4); break;
        case 2: catalog_file[at + chance(4)] = (uint8_t)chance(head->system_count); break;
        case 3: for (u32 i = tables + chance(head->pool_bytes), k = chance(600); k-- && i + 1 < size; i++)
                    if (!catalog_file[i]) catalog_file[i] = 'X';
                break;
        case 4: for (u32 i = tables + chance(head->pool_bytes), k = 1 + chance(60); k-- && i + 1 < size; i++)
                    catalog_file[i] = (uint8_t)(1 + chance(255));
                break;
        default: ((uint8_t *)head)[40 + chance(24)] = (uint8_t)chance(5); break;
        }
    }
}

static int catalog_damage; /* one new list in so many is a damaged one, 0: none */
static void new_catalog(void)
{
    u32 size = make_catalog(0);
    rmdir(card_path(STATE "library.catalog"));
    if (catalog_damage && !chance((uint32_t)catalog_damage)) {
        size_t now;
        if (chance(2)) bend_catalog(size);
        else {
            uint8_t *bytes = damaged(catalog_file, size, chance(DAMAGES), &now);
            card_put(STATE "library.catalog", bytes, now);
            free(bytes);
            return;
        }
    }
    card_put(STATE "library.catalog", catalog_file, size);
}

/* One language file whose texts are the English ones, some up to `more` letters
 * longer, or for -1 as long as a text may be, some with letters of the file's own. */
static u32 make_language(int more, int glyphs)
{
    static const char **slot[MENU_TEXT_COUNT];
    static u32 order[MENU_TEXT_COUNT];
    u32 used = 24, count = 0, n = 0, narrow = glyphs ? 3 : 0, wide = glyphs ? 130 : 0;
    uint8_t *out = (uint8_t *)text;
    menu_text_slots(slot);
    for (u32 i = 0; i < MENU_TEXT_COUNT; i++) {
        if (!menu_text_key[i]) continue;
        for (n = count++; n && menu_text_key[order[n - 1]] > menu_text_key[i]; n--) order[n] = order[n - 1];
        order[n] = i;
    }
    for (u32 i = 0; i < count; i++) memcpy(out + used, &menu_text_key[order[i]], 4), used += 4;
    for (u32 i = 0; i < count; i++) {
        const char *said = *slot[order[i]];
        u32 size = (u32)strlen(said);
        for (u32 k = 0; k < size; k++) out[used++] = !glyphs || chance(4) ? (uint8_t)said[k] : (uint8_t)(1 + chance(3));
        if (glyphs && size > 2 && chance(2)) out[used - 2] = (uint8_t)(4 + chance(2)), out[used - 1] = (uint8_t)(0x80 + chance(128));
        if (more > 0 && !chance(3)) for (int k = (int)chance((uint32_t)more); k--;) out[used++] = 'M';
        if (more < 0) for (u32 k = size; k < menu_text_room(order[i], said); k++) out[used++] = 'M';
        out[used++] = 0;
    }
    if (glyphs) {
        out[used++] = (uint8_t)narrow;
        for (u32 i = 0; i < narrow * 8 + wide * 24; i++) out[used++] = (uint8_t)(chance(256) & (i & 1 ? 15 : 31));
    }
    memcpy(out, "BIRDLANG", 8);
    u32 part[3] = { used - 20, 9, 25 };
    memcpy(out + 8, part, 12);
    memcpy(out + 20, &count, 4);
    memcpy(out + used, "PLAY\tJA\n", 9), used += 9;
    memcpy(out + used, "U+0416 1 2 3 4 5 6 7 8 9\n", 25), out[used + 24] = 0, used += 25;
    return used;
}

static int by_game(const void *a, const void *b)
{
    u64 x = ((const struct art_entry *)a)->game, y = ((const struct art_entry *)b)->game;
    return x < y ? -1 : x > y;
}

static int art_bend; /* entries that say something else, under a right sum */
static void make_art(const char *system, const char *ending)
{
    static struct { struct art_head head; struct art_entry entry[GAMES]; } table;
    static uint8_t pictures[GAMES + 70][ART_UNIT * 2]; /* and room behind them for a large one */
    char path[200], folder[60];
    u32 count = 0;
    memset(&table, 0, sizeof(table));
    snprintf(folder, sizeof(folder), "/storage/roms/%s/", system);
    for (u32 i = 0; i < sizeof(pictures); i++) ((uint8_t *)pictures)[i] = (uint8_t)(i * 37 >> 3);
    for (int i = 0; i < game_count; i++) {
        struct art_entry *entry = &table.entry[count];
        struct art_about *about = (void *)pictures[count];
        if (strncmp(game_path[i], folder, strlen(folder)) || !chance(5)) continue;
        *entry = (struct art_entry){ .game = art_hash(game_path[i]), .picture = i, .at = count * 2 + 1, .width = (u16)(4 * (1 + chance(14))),
                                     .height = (u16)(4 * (1 + chance(12))), .about = count * 2 };
        *about = (struct art_about){ .year = 1995, .players = (u8)chance(256), .genre = "Platform", .developer = "Somebody" };
        if (art_bend && chance(3)) {
            entry->width = (u16)chance(400), entry->height = (u16)chance(400);
            entry->at = chance(5) ? chance(60) : chance(2) ? 0xffffffffU : 0;
            memset(chance(2) ? about->genre : about->developer, 'W', chance(2) ? 40 : 28);
        }
        if (++count == GAMES) break;
    }
    qsort(table.entry, count, sizeof(*table.entry), by_game);
    for (int side = 0; side < 2; side++) {
        table.head = (struct art_head){ .magic = ART_MAGIC, .serial = 6 + (u64)side, .count = count };
        table.head.sum = art_sum(&table.head);
        snprintf(path, sizeof(path), ART "%s%s.%c", system, ending, 'a' + side);
        card_put(path, &table, sizeof(table.head) + count * sizeof(*table.entry));
    }
    snprintf(path, sizeof(path), ART "%s%s.pix", system, ending);
    card_put(path, pictures, sizeof(pictures));
}

/* The files that say something about the menu, and what a person made. */
static const char *const card_files[] = {
    STATE "favorites.txt", STATE "recent.txt", STATE "home-tiles", STATE "play-choices", STATE "lock", STATE "player",
    STATE "collections/Role play.txt", STATE "collections/Finished.txt", STATE "play-log", STATE "library.catalog",
    "/storage/.config/bird-apps/playtime/playtime-totals", "/storage/bird-data/Bird/apps/installed.tsv",
    "/storage/bird-data/Bird/choices.txt", "/storage/bird-data/Bird/languages/de.birdlang", ART "GBA.a", ART "GBA.b",
    ART "GBA.pix", ART "GBA.snap.a", ART "GBA.snap.pix", STATE "resume", STATE "resume-tried", "/run/bird/menu-notice",
    "/run/bird/second-card.txt", "/run/bird/battery-left", "/run/bird/bird-launcher-ui-resume",
    "/run/bird/bird-launcher-frame-resume", STATE "pictures", STATE "language", STATE "charge-limit", STATE "lock-code",
    BIRD_STATIC_BASE_PATH };
#define CARD_FILES ((int)(sizeof(card_files) / sizeof(*card_files)))

static void put_text(const char *path) { card_put(path, text, length); }

static void whole_card(void)
{
    length = 0;
    card_put_folder("/run/bird");
    card_put_folder("/storage/bird-data/Bird/state/collections");
    card_put(STATE "library.catalog", catalog_file, make_catalog(1));
    for (int i = 0; i < game_count; i++) card_put(game_path[i], "", 0);
    for (int i = 0; i < media_count; i++) card_put(media_path[i], "", 0);
    for (int i = 0; i < 9; i++) say("%s\n", game_path[i * 5 + 1]);
    say("menu-play\nsystem:SNES\nlisten:MUSIC\napp:jukebox\n%s\n/storage/roms/GBA/Not here.gba\nsystem:NOT HERE\n", media_path[3]);
    put_text(STATE "favorites.txt");
    length = 0;
    for (int i = 0; i < 30; i++) say("\n%s\n", i % 9 == 4 ? media_path[i % media_count] : game_path[i * 7 % game_count]);
    say("\napp:jukebox\n");
    put_text(STATE "recent.txt");
    length = 0;
    say("play listen read recent\n%s\tA GAME\nsystem:SNES\tSNES\n/storage/roms/GBA/Not here.gba\tGONE\nmanage quit\n", game_path[7]);
    put_text(STATE "home-tiles");
    length = 0;
    say("%s\t-\tperformance\nsystem:GBA\tmgba\tsaver\textras\n/storage/roms/GBA/Not here.gba\tgpsp\t-\n", game_path[6]);
    put_text(STATE "play-choices");
    length = 0;
    for (int i = 0; i < 12; i++) say("%s\n", i == 5 ? media_path[2] : game_path[(i * 11 + 3) % game_count]);
    say("/storage/roms/SNES/Not here.sfc\nsystem:GBA\n");
    put_text(STATE "collections/Role play.txt");
    length = 0;
    say("%s\n%s\n", game_path[2], game_path[8]);
    put_text(STATE "collections/Finished.txt");
    length = 0;
    say("bird-apps 1\nrow\tscraper\tmanage.applications\tBOX ART\nrow\tjukebox\tlisten\tJUKEBOX\n"
        "row\tpaint/two\tcreate\tPAINT TWO\nrow\tnowhere\tno.such.page\tNOWHERE\nuse\tplay-log\nend\t5\n");
    put_text("/storage/bird-data/Bird/apps/installed.tsv");
    length = 0;
    say("bird-choices 1\n-menu-tools   \n-remote-access\n");
    put_text("/storage/bird-data/Bird/choices.txt");
    length = 0;
    say("b 01234567\nt 7200 3 1700000000 %s\nt 60 1 1700000000 %s\n", game_path[7], game_path[9]);
    put_text("/storage/.config/bird-apps/playtime/playtime-totals");
    length = 0;
    say("\ng 89abcdef 100 1700000100 %s\n\ns 89abcdef 200 1700000200\n\nw 89abcdef 300 1700000300\n\ne 89abcdef 900 1700000900\n", game_path[7]);
    put_text(STATE "play-log");
    for (u32 i = 0; i < SETTING_COUNT; i++)
        if (menu_setting[i].count > 1 && menu_setting[i].path && !chance(3) && i != SETTING_LANGUAGE)
            card_put_text(menu_setting[i].path, menu_setting[i].choice[chance(menu_setting[i].count)].value);
    if (chance(4)) card_put_text(menu_setting[SETTING_PICTURES].path, menu_setting[SETTING_PICTURES].choice[chance(menu_setting[SETTING_PICTURES].count)].value);
    if (!chance(8)) card_put_text(STATE "lock", chance(2) ? "kids" : "kiosk"), card_put_text(menu_setting[SETTING_LOCK_CODE].path, "ABCD");
    if (!chance(6)) card_put_text(STATE "player", "ann\n"), card_put_text("/storage/bird-data/Bird/players/ann/favorites.txt", game_path[3]);
    card_put(menu_setting[SETTING_CHARGE_LIMIT].path, "B1\x50\0", 4);
    card_put_text("/run/bird/menu-notice", chance(2) ? "notice 3000 update-available\n" : "warning 3000 unknown-folder WEIRD THINGS\n");
    card_put_text("/run/bird/application-contract-ready", "");
    card_put_text("/run/bird/second-card.txt", "files 128\n");
    card_put_text("/run/bird/battery-left", "193\n");
    if (!chance(3)) length = 0, say("%s\n", game_path[4]), put_text(STATE "resume");
}

/* What only some handhelds have: a background in the start files, clips, more
 * emulators, and the battery's own settings. */
static void with_extras(void)
{
    static u32 background[(STATIC_BASE_BYTES + sizeof(picture_colors)) / 4];
    static uint8_t clip[ART_UNIT + 3 * 48 * 48 / 2];
    struct clip_head head = { .magic = CLIP_MAGIC, .width = 48, .height = 48, .fps = 12, .frames = 3 };
    char path[200];
    u64 colors = PICTURE_COLORS;
    for (u32 i = 0; i < sizeof(background) / 4; i++) background[i] = i * 77;
    memcpy((char *)background + STATIC_BASE_BYTES, &colors, 8);
    if (chance(2)) card_put(BIRD_STATIC_BASE_PATH, background, STATIC_BASE_BYTES + (chance(2) ? sizeof(picture_colors) : 0));
    if (chance(2)) card_put_text("/storage/.." BATTERY_NATIVE_READY, "");
    if (chance(2)) card_put_text("/storage/../usr/lib/libretro/arqgba_libretro.so", ""), card_put_text(SMALL_PLAYER_ON, "");
    memcpy(clip, &head, sizeof(head));
    for (int i = 0; i < game_count; i += 1 + (int)chance(8)) {
        size_t size;
        enum damage how = chance(2) ? INTACT : chance(DAMAGES);
        snprintf(path, sizeof(path), ART "clips/%016llx.clp", art_hash(game_path[i]));
        uint8_t *bytes = damaged(clip, sizeof(clip), how, &size);
        card_put(path, bytes, size);
        free(bytes);
    }
}

static void with_language(int more)
{
    u32 size = make_language(more, (int)chance(2));
    card_put("/storage/bird-data/Bird/languages/de.birdlang", text, size);
    for (u32 i = 0; i < menu_setting[SETTING_LANGUAGE].count; i++)
        if (!strcmp(menu_setting[SETTING_LANGUAGE].choice[i].value, "de"))
            card_put_text(menu_setting[SETTING_LANGUAGE].path, "de");
}

static void with_art(void)
{
    make_art("GBA", ""), make_art("SNES", ""), make_art("GBA", ".snap");
}

/* ---- runs ---- */

static int one_menu(void *steps)
{
    int left = 0;
    presses_left = steps ? *(int *)steps : 0;
    clock_ms = 5000;
    if (!setjmp(over)) left = application();
    return left > 90 ? 90 : left;
}

/* Two or three menus in a row, as around games, with /run kept. */
static void menus(int steps)
{
    int count = 1 + (int)chance(3);
    for (int i = 0; i < count && card_wrong < 12; i++) {
        int status = in_child(one_menu, &steps);
        if (status < 0 || status == CARD_LOST) return;
        chance(0);
    }
}

static void damage_file(const char *path, enum damage how)
{
    size_t size, now;
    char *bytes = card_get(path, &size);
    if (!bytes) return;
    if (how == DAMAGES) {
        __real_unlink(card_path(path));
        card_put_folder(path);
    } else {
        uint8_t *worse = damaged(bytes, size, how, &now);
        card_put(path, worse, now);
        free(worse);
    }
    free(bytes);
}

/* ---- lists that a person made ---- */

static const char *list_path;
static char list_gone[200]; /* the line that the test itself took out */

static bool has_line(const char *in, size_t size, const char *line, size_t n)
{
    for (size_t at = 0; at < size;) {
        const char *end = memchr(in + at, '\n', size - at);
        size_t have = end ? (size_t)(end - in) - at : size - at, step = have + 1;
        if (have && in[at + have - 1] == '\r') have--;
        if (have == n && !memcmp(in + at, line, n)) return true;
        at += step;
    }
    return false;
}

/* Every line of the list as it was is there still, or the whole list as it
 * was lies beside it. */
static void nothing_lost(const char *was, size_t size)
{
    char kept[300];
    size_t now_size = 0;
    char *now = card_get(list_path, &now_size);
    snprintf(kept, sizeof(kept), "%s.damaged", list_path);
    if (!card_is(kept, was, size))
        for (size_t at = 0; at < size;) {
            const char *end = memchr(was + at, '\n', size - at);
            size_t have = end ? (size_t)(end - was) - at : size - at, step = have + 1;
            if (have && was[at + have - 1] == '\r') have--;
            /* A tile is its address. Its name may be written another way. */
            const char *tab = !strcmp(list_path, STATE "home-tiles") ? memchr(was + at, '\t', have) : NULL;
            if (tab && now && memmem(now, now_size, was + at, (size_t)(tab + 1 - was) - at)) have = 0;
            /* The game's own line in play-choices is written anew. */
            size_t own = strlen(list_gone);
            if (!strcmp(list_path, STATE "play-choices") && have > own && was[at + own] == '\t' && !memcmp(was + at, list_gone, own))
                have = 0;
            if (have && !(have == own && !memcmp(list_gone, was + at, have)) &&
                !(now && has_line(now, now_size, was + at, have))) {
                bad("%s: a line of %zu bytes is gone: %.60s", list_path, have, was + at);
                break;
            }
            at += step;
        }
    free(now);
}

static void game_list(u32 game)
{
    view = VIEW_GAMES;
    active_system = catalog_entry_system(game);
    selection = game - catalog_system_first(active_system);
}

/* Every row that is put together from texts, each as long as it may be. */
static void all_rows(void)
{
    char line[sizeof(info_text[0]) + 8U];
    for (u32 node = 1; node < MENU_NODE_COUNT; node++) {
        u32 index = menu_node[node].target;
        if (menu_node[node].kind != MENU_KIND_SETTING) continue;
        for (u32 value = 0; value < menu_setting[index].count; value++) (void)set_setting_value(node, value);
        if (index == SETTING_CHARGE_LIMIT || index == SETTING_RECENT_GAMES) (void)set_setting_value(node, 100);
    }
    for (u32 i = 0; i < sizeof(card_states) / sizeof(card_states[0]); i++) {
        length = 0;
        say("%s 12345\n", card_states[i].name);
        put_text("/run/bird/" SECOND_CARD_STATE);
        read_second_card(line, append_text(line, append_text(line, 0U, menu_node[MENU_NODE_MANAGE_SYSTEM_STORAGE_CARDS].label), ": "));
    }
    start_code(CODE_NEW);
}

static u32 chosen;
static void change_favorites(void)
{
    if (!catalog.entry_count) return;
    game_list(chosen % catalog.entry_count);
    toggle_current_favorite();
    game_list((chosen + 9) % catalog.entry_count);
    if (!is_item_favorite(item_on_row(selection))) toggle_current_favorite();
}
static void change_home_tiles(void)
{
    if (!catalog.entry_count) return;
    game_list(chosen % catalog.entry_count);
    add_item = item_on_row(selection);
    add_tile = HOME_MAX;
    if (home_place_of(add_item) == HOME_MAX) (void)change_home();
}
static void change_collection(void)
{
    if (!catalog.entry_count) return;
    const char *line = catalog_entry_path(chosen % catalog.entry_count);
    if (chance(2)) (void)write_collection("Role play", line, !collection_holds("Role play", line));
    else (void)move_in_collection("Role play", line, 0);
}
static void change_choice(void)
{
    if (!catalog.entry_count) return;
    game_list(chosen % catalog.entry_count);
    choices_open();
    if (view != VIEW_CHOICES) return;
    selection = 1;
    choices_change(1);
}
static void tidy_recent(void)
{
    if (recent_compact_due) compact_recent();
    if (catalog.entry_count) save_recent(chosen % catalog.entry_count);
}

static void a_list_changes(int which)
{
    static const struct { const char *path; void (*change)(void); } lists[] = {
        { STATE "favorites.txt", change_favorites }, { STATE "home-tiles", change_home_tiles },
        { STATE "collections/Role play.txt", change_collection }, { STATE "play-choices", change_choice },
        { STATE "recent.txt", tidy_recent } };
    int fault = (int)chance(3);
    size_t size;
    enum damage how = chance(3) ? chance(DAMAGES + 1) : INTACT;
    whole_card();
    __real_unlink(card_path(STATE "player"));
    __real_unlink(card_path(STATE "resume"));
    __real_unlink(card_path(menu_setting[SETTING_HOME_STYLE].path));
    bool middle = which >= 3 && !chance(3); /* a long file with a bad place in it */
    if (middle) how = INTACT;
    if (which == 4 && (middle || chance(2))) { /* longer than one read */
        length = 0;
        for (int i = 0; i < 400; i++) say("\n%s\n", game_path[i % 7 * 5]);
        for (int i = 0; i < 20; i++) say("\n%s\n", game_path[i]);
        put_text(STATE "recent.txt");
    }
    if (which == 3 && (middle || chance(2))) { /* longer than a page of the card */
        length = 0;
        for (int i = 0; i < 300; i++) say("/storage/roms/GBA/Another %03d.gba\tmgba\tperformance\n", i);
        put_text(STATE "play-choices");
    }
    if (which == 2 && !chance(3)) how = LONG_LINE;
    list_path = lists[which].path;
    chosen = chance((uint32_t)game_count);
    snprintf(list_gone, sizeof(list_gone), "%s", game_path[chosen]);
    if ((which == 0 || which == 2) && card_now->number % 40 == 7) { /* a wrong length, zeros behind the end */
        char *was = card_get(list_path, &size);
        struct stat st;
        doing("%s changed: 5 GB long", strrchr(list_path, '/') + 1);
        (void)!truncate(card_path(list_path), 5LL << 30);
        act = lists[which].change;
        in_child(one_menu, NULL);
        act = NULL;
        int fd = __real_open(card_path(list_path), O_RDONLY | O_CLOEXEC);
        char *now = malloc(size);
        if (fd < 0 || fstat(fd, &st) || st.st_size != 5LL << 30 || pread(fd, now, size, 0) != (ssize_t)size || memcmp(was, now, size))
            bad("%s was written over", list_path);
        if (fd >= 0) close(fd);
        free(now), free(was);
        return;
    }
    damage_file(list_path, how);
    char *was = card_get(list_path, &size);
    /* Reads that end early give what was read first. */
    if (fault) {
        card.fault = (enum fault[]){ READ_FAILS, OPEN_FAILS, WRITE_FAILS, CARD_FULL, POWER_CUT }[chance(5)];
        card.at = 1 + (int)chance(card.fault <= OPEN_FAILS ? 4 : 12);
        card.on = chance(2);
        card.only = card.fault <= OPEN_FAILS ? strrchr(list_path, '/') : NULL;
    }
    if (middle) card.fault = READ_FAILS, card.at = 1 + (int)chance(3), card.on = true, card.only = strrchr(list_path, '/');
    act = lists[which].change;
    doing("%s changed: %s, fault %d at %d%s", strrchr(list_path, '/') + 1, how == DAMAGES ? "a folder" : damage_names[how],
          card.fault, card.at, card.on ? " and on" : "");
    int before = (int)card_wrong;
    in_child(one_menu, NULL);
    act = NULL;
    card.fault = NO_FAULT;
    if (!was || card_wrong != before) { free(was); return; }
    if (which < 4) nothing_lost(was, size);
    else {
        /* The log keeps its newest lines: the last whole game in it. */
        size_t now_size = 0;
        char *now = card_get(list_path, &now_size);
        const char *end = was + size, *line = NULL;
        size_t n = 0;
        while (end > was && !line) {
            const char *start = end;
            while (start > was && start[-1] != '\n') start--;
            n = (size_t)(end - start);
            if (end < was + size && n > 14 && n <= CATALOG_PATH_MAX_BYTES && !memcmp(start, "/storage/roms/", 14) && !memchr(start, 0, n) && start[n - 1] != '\r') line = start;
            end = start > was ? start - 1 : was;
        }
        for (size_t i = 0; line && i < n; i++) if ((uint8_t)line[i] < 32 || line[i] == 127) line = NULL;
        if (line && !(now && has_line(now, now_size, line, n))) bad("recent.txt lost its newest game");
        free(now);
    }
    free(was);
}

/* A message whose time is over while something hides it asks for no work. */
static int hidden_message(void *unused)
{
    int busy = 0;
    clock_ms = 9000;
    toast_now.kind = TOAST_NOTICE, toast_now.stay_ms = 3000, toast_since_ms = 5000;
    for (int i = 0; i < 6; i++) {
        toast_phase = i & 1 ? TOAST_STANDS : TOAST_GONE;
        saver = i < 2, menu_dim_level = i / 2 == 1, beside = i / 2 == 2 ? BESIDE_SLIDING : BESIDE_CLOSED;
        busy += toast_poll_timeout((u64)-1) != (u64)-1;
    }
    return busy;
}

/* ---- the kinds ---- */

static void one_case(void)
{
    int kind = kind_of(10);
    catalog_damage = art_bend = from_games = 0;
    if (!card_now->number && in_child(hidden_message, NULL)) bad("a hidden message keeps the menu busy");
    if (kind >= 5) { a_list_changes(kind - 5); return; }
    whole_card();
    if (!chance(3) || kind == 2) with_language(0);
    if (!chance(2) || kind == 3) with_art();
    if (!chance(4) || (kind == 3 && chance(2))) with_extras();
    if (kind == 0) {                    /* any files, any damage */
        char what[200] = "";
        for (int n = 1 + (int)chance(3); n--;) {
            const char *path = card_files[chance(CARD_FILES)];
            enum damage how = chance(DAMAGES + 1);
            damage_file(path, how);
            snprintf(what + strlen(what), sizeof(what) - strlen(what), "%s %s, ", strrchr(path, '/') + 1,
                     how == DAMAGES ? "a folder" : damage_names[how]);
        }
        doing("%s", what);
    } else if (kind == 1) {             /* the list of games */
        catalog_damage = 1 + (int)chance(2);
        from_games = (int)chance(2);
        new_catalog();
        doing("the list of games");
    } else if (kind == 2) {             /* a language */
        int more = chance(2) ? 1 + (int)chance(400) : 0;
        if (!chance(8)) {
            with_language(-1);
            doing("a language of long texts");
            act = all_rows;
            in_child(one_menu, NULL);
            act = NULL;
            return;
        }
        with_language(more);
        if (!more) damage_file("/storage/bird-data/Bird/languages/de.birdlang", chance(DAMAGES));
        doing("a language, texts up to %d longer", more);
    } else if (kind == 3) {             /* pictures */
        card_put_text(menu_setting[SETTING_PICTURES].path, menu_setting[SETTING_PICTURES].choice[chance(menu_setting[SETTING_PICTURES].count)].value);
        art_bend = (int)chance(2);
        from_games = 1;
        with_art();
        if (!art_bend) for (int i = 14; i < 19; i++) if (chance(2)) damage_file(card_files[i], chance(DAMAGES));
        doing("pictures, %s", art_bend ? "strange entries" : "damaged files");
    } else {                            /* a card that fails under a menu in use */
        card.fault = (enum fault[]){ READ_FAILS, OPEN_FAILS, WRITE_FAILS, CARD_FULL, POWER_CUT }[chance(5)];
        card.at = 1 + (int)chance(60);
        card.on = chance(2);
        doing("fault %d at %d%s", card.fault, card.at, card.on ? " and on" : "");
    }
    menus(20 + (int)chance(80));
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
