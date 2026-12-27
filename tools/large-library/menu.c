/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Run the launcher's list and drawing code against the files menu.py made.
 * No host path comes from the launcher. Its framebuffer is ordinary memory. */
#include <assert.h>
#include <libproc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#include "bird-launcher.c"

/* A synthetic directory descriptor outside the range of open files. */
enum { STATE_DIR = 32 };
static FILE *files[STATE_DIR];
static int edit_fd, file_synced, renamed, dir_synced;
static int bytes_left = -1, discarded;
static const char *catalog_file;
static struct { u64 opens, reads, bytes, writes, written; } io;
static u64 clock_ticks;
static u32 pixels[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT];

static long open_card(const char *path) {
    const char *name = 0, *mode = "rb";
    if (strncmp(path, "/storage/", 9)) return -ENOENT;
    io.opens++;
    if (!strcmp(path, LIBRARY_CATALOG_PATH)) name = catalog_file;
    else if (!strcmp(path, FAVORITES_PATH)) name = "favorites.txt";
    else if (!strcmp(path, FAVORITES_TEMP)) {
        name = bytes_left < 0 ? "edited.tmp" : "partial.tmp";
        mode = "wb";
    }
    else if (!strcmp(path, "/storage/bird-data/Bird/state/.")) return STATE_DIR;
    else if (!strcmp(path, RECENT_PATH)) name = "recent.txt";
    else if (!strcmp(path, COLLECTIONS_PATH "/Trip.txt")) name = "Trip.txt";
    else if (!strcmp(path, COLLECTIONS_PATH "/Finished.txt")) name = "Finished.txt";
    else if (!strncmp(path, PICTURE_FOLDER, sizeof(PICTURE_FOLDER) - 1U)) {
        name = path + sizeof(PICTURE_FOLDER) - 1U;
        assert(!strchr(name, '/') && name[0] != '.');
    }
    if (!name) return -ENOENT;
    for (int i = 3; i < STATE_DIR; i++)
        if (!files[i]) {
            files[i] = fopen(name, mode);
            if (files[i] && mode[0] == 'w') edit_fd = i;
            return files[i] ? i : -ENOENT;
        }
    abort();
}

long bird_test_syscall6(long n, long fd, long a1, long a2, long a3, long a4, long a5) {
    (void)a4;
    (void)a5;
    FILE *f = fd >= 3 && fd < STATE_DIR ? files[fd] : 0;
    if (n == 56) return open_card((const char *)a1);
    if (n == 113) {
        struct timespec *t = (void *)a1;
        t->sec = 10;
        t->nsec = (long)(++clock_ticks * 1009U % 1000000000U);
        return 0;
    }
    if (n == 35 && bytes_left == 0) {
        assert(!strcmp((const char *)a1, FAVORITES_TEMP) && !files[edit_fd]);
        discarded = 1;
        return 0;
    }
    if (n == 38) {  /* keep the fixture the same for the next process */
        assert(!strcmp((const char *)a1, FAVORITES_TEMP) && !strcmp((const char *)a3, FAVORITES_PATH));
        assert(file_synced && !files[edit_fd]);
        renamed = 1;
        return 0;
    }
    if (n == 233) return 0;  /* no page discard on the host */
    if (fd == STATE_DIR) {
        assert(renamed && (n == 82 || n == 57));
        if (n == 82) dir_synced = 1;
        else assert(dir_synced);
        return 0;
    }
    if (!f) return -ENOENT;
    if (n == 82) {  /* Check sync order without timing host disk durability. */
        assert(fd == edit_fd && io.writes && !renamed);
        file_synced = 1;
        return fflush(f);
    }
    if (n == 57) {
        files[fd] = 0;
        return fclose(f);
    }
    if (n == 62) {
        assert(!fseek(f, a1, (int)a2));
        return ftell(f);
    }
    if (n == 63 || n == 67) {
        if (n == 67) assert(!fseek(f, a3, SEEK_SET));
        size_t got = fread((void *)a1, 1, (size_t)a2, f);
        assert(!ferror(f));
        io.reads += got != 0;
        io.bytes += got;
        return (long)got;
    }
    if (n == 64) {
        assert(fd == edit_fd && !file_synced);
        if (!bytes_left) return -28;  /* Linux ENOSPC */
        if (bytes_left > 0 && a2 > bytes_left) a2 = bytes_left;
        size_t put = fwrite((const void *)a1, 1, (size_t)a2, f);
        assert(put == (size_t)a2);
        if (bytes_left > 0) bytes_left -= (int)put;
        io.writes += put != 0;
        io.written += put;
        return (long)put;
    }
    abort();
}

static u64 instructions(void) {
    struct rusage_info_v4 r;
    assert(!proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&r));
    return r.ri_instructions;
}

static u64 start;
static void begin(void) {
    memset(&io, 0, sizeof(io));
    start = instructions();
}

static void report(const char *phase) {
    u64 end = instructions();
    struct rusage r;
    assert(end > start && !getrusage(RUSAGE_SELF, &r));
    printf("%s %lu %ld %lu %lu %lu %lu %lu\n", phase, end - start, r.ru_maxrss / 1024,
           io.opens, io.reads, io.bytes, io.writes, io.written);
}

static void screen(void) {
    fb_var = (struct fb_var_screeninfo){
        .xres = RG34XX_FB_WIDTH, .yres = RG34XX_FB_HEIGHT,
        .xres_virtual = RG34XX_FB_WIDTH, .yres_virtual = RG34XX_FB_HEIGHT,
        .bits_per_pixel = 32, .red = {16, 8, 0}, .green = {8, 8, 0}, .blue = {0, 8, 0}
    };
    fb_fix = (struct fb_fix_screeninfo){
        .smem_len = sizeof(pixels), .type = FB_TYPE_PACKED_PIXELS, .visual = FB_VISUAL_TRUECOLOR,
        .xpanstep = 1, .ypanstep = 1, .line_length = RG34XX_FB_STRIDE
    };
    fb = (u8 *)pixels;
    configure_framebuffer_path();
    assert(framebuffer_path == FRAMEBUFFER_PATH_RG34XX_XRGB8888);
}

static void type_text(const char *text) {
    search_open();
    for (; *text; text++)
        search_type(*text == ' ' ? SEARCH_KEY_SPACE :
                    *text >= 'A' ? (u32)(*text - 'A') : 26U + (u32)(*text - '0'));
}

static void navigation(u32 amber) {
    view = VIEW_GAMES;
    active_system = 1;
    selection = 0;
    begin();
    show_view();
    report("first-list");
    assert(!io.opens && !io.reads && !io.writes);
    begin();
    for (int i = 0; i < 16; i++) show_view();
    report("list-16");
    begin();
    for (int i = 0; i < 36; i++) move_selection(1, 1);
    report("down-36");
    assert(selection == 36U && !io.opens && !io.reads && !io.writes);
    selection = 0;
    show_view();
    begin();
    for (int i = 0; i < 32; i++) {
        move_selection(1, letter_steps(1));
        assert(selection == amber);
        move_selection(-1, letter_steps(-1));
        assert(!selection);
    }
    report("letter-64");
    assert(!io.opens && !io.reads && !io.writes);
    begin();
    for (int i = 0; i < 32; i++) {
        u32 previous = selection;
        random_pick(RANDOM_HERE);
        assert(selection != previous && selection < current_count());
    }
    report("random-32");
    view = VIEW_SEARCH;
    begin();
    type_text("AMBER");
    report("amber");
    assert(search_count == amber);
    begin();
    type_text("TRAIL 00");
    report("two-words");
    u32 row = 0;
    for (u32 i = 0; i < catalog.entry_count; i++) {
        const char *name = catalog_entry_name(i);
        if (strstr(name, "TRAIL") && strstr(name, "00")) {
            assert(row < search_count && search_result[row] == i);
            row++;
        }
    }
    assert(search_count == row);
    begin();
    type_text("TWIN");
    report("twins");
    assert(search_count == 2U && catalog_entry_system(search_result[0]) == 0 &&
           catalog_entry_system(search_result[1]) == 1);
    begin();
    type_text("NEEDLE");
    report("long-name");
    assert(search_count == 1 && strstr(catalog_entry_name(search_result[0]), "NEEDLE"));
    begin();
    type_text("ZZZ");
    report("no-results");
    assert(!search_count);
}

static void check_ticks(void) {
    struct launcher_palette palette;
    load_launcher_palette(&palette);
    u32 first = viewport_first(view, selection);
    for (u32 i = 0; i < MENU_PAGE_ROWS; i++) {
        u32 item = item_on_row(first + i);
        assert(item == catalog_system_first(1) + first + i && is_finished(item));
        /* The first stroke of each tick, including the highlighted row. */
        u32 y = MENU_CONTENT_Y + i * MENU_ROW_SPACING + 5 + 6;
        u32 color = first + i == selection ? palette.ink : palette.primary;
        assert(pixels[y * RG34XX_FB_WIDTH + MENU_CONTENT_RIGHT - 36] == color);
    }
}

static void lists(void) {
    view = VIEW_FAVORITES;
    selection = 0;
    begin();
    load_favorites();
    report("favorites");
    assert(favorites_loaded && favorite_count == 9U && !favorites_unresolved);
    begin();
    set_favorite(10, 1);
    assert(favorite_count == 10U && save_favorites() == 0);
    report("save-star");
    assert(io.writes && !io.reads && dir_synced);
    begin();
    load_recent();
    report("recent");
    assert(recent_count == RECENT_MAX && recent_items[0] == 35U && recent_items[35] == 0U);
    strcpy(open_name, "Trip");
    begin();
    load_open_collection();
    report("collection");
    u32 shown = catalog.entry_count < COLLECTION_ROWS_MAX ? catalog.entry_count : COLLECTION_ROWS_MAX;
    assert(open_count == shown);
    for (u32 i = 0; i < shown; i++) assert(open_items[i] == i);
    begin();
    assert(collection_holds(open_name, catalog_entry_path(0)));
    report("membership");
    assert(io.reads == 1 && io.bytes == 512 && !io.writes);
    begin();
    assert(collection_holds(open_name, catalog_entry_path(catalog.entry_count - 1)));
    report("membership-last");
    assert(io.bytes > 512 && !io.writes);
    begin();
    read_finished();
    report("finished");
    assert(finished_count == shown);
    for (u32 i = 0; i < 36 + MENU_PAGE_ROWS; i++)
        assert(is_finished(catalog_system_first(1) + i));
    view = VIEW_GAMES;
    active_system = 1;
    selection = 0;
    show_view();
    check_ticks();
    begin();
    for (int i = 0; i < 36; i++) move_selection(1, 1);
    report("ticks-down-36");
    assert(selection == 36U && !io.opens && !io.reads && !io.writes);
    check_ticks();
    menu_lock = MENU_LOCK_KIDS;
    assert(set_item_favorite(ITEM_SYSTEM | 2U, 1));
    begin();
    for (int i = 0; i < 24; i++) {
        quick_kid_random();
        assert(selected_game() != ITEM_NONE && kid_may_play(selected_game()));
    }
    report("kids-random-24");
    begin();
    type_text("TRIAL");
    report("kids-search");
    assert(search_count == 3U);
    menu_lock = 0;
}

/* Each generated cover has a distinct solid RGB565 color. */
static u32 expected_color(u32 id) {
    u32 r = ((id >> 11) * 255U + 15U) / 31U;
    u32 g = (((id >> 5) & 63U) * 255U + 31U) / 63U;
    u32 b = ((id & 31U) * 255U + 15U) / 31U;
    return (r << 16) | (g << 8) | b;
}

static void pictures(void) {
    pictures_installed = 1;
    pictures_mode = PICTURES_ROWS;
    view = VIEW_COLLECTION;
    selection = 0;
    open_count = MENU_PAGE_ROWS;
    for (u32 i = 0; i < 3; i++) {
        open_items[i * 3] = i * 2;
        open_items[i * 3 + 1] = catalog_system_first(2) + i;
        open_items[i * 3 + 2] = i * 2 + 1;
    }
    show_view();
    begin();
    for (u32 i = 0; i < MENU_PAGE_ROWS; i++) {
        read_row_picture(i);
        assert(row_picture[i].item == open_items[i] + 1 && row_picture[i].width);
    }
    report("mixed-covers");
    for (u32 i = 0; i < MENU_PAGE_ROWS; i++)
        assert(row_picture[i].pixel[0] == expected_color(open_items[i] + 1U));
    assert(row_without_picture() == MENU_PAGE_ROWS);
    close_art();
    pictures_mode = PICTURES_BESIDE;
    view = VIEW_GAMES;
    active_system = 0;
    selection = 0;
    show_view();
    begin();
    details_open();
    assert(saver == SAVER_DETAILS);
    for (int i = 0; i < 5; i++) details_step(1);
    report("details-6");
    assert(selection == 5);
    assert(pixels[232U * RG34XX_FB_WIDTH + 192U] == expected_color(6U));
    assert(pixels[232U * RG34XX_FB_WIDTH + 528U] == expected_color(32768U + 6U));
    stop_saver();
    close_art();
    u32 first = catalog_system_first(1), count = catalog_system_entry_count(1);
    begin();
    read_picture(first);
    report("first-cover");
    assert(picture_width && (picture_blocks[0] | (u32)picture_blocks[1] << 8) == first + 1U);
    begin();
    read_picture(first + count - 1);
    report("last-cover");
    assert(picture_width && (picture_blocks[0] | (u32)picture_blocks[1] << 8) == first + count);
    read_picture(first + 11);
    assert(!picture_width);
    read_picture(first + 12);
    assert(!picture_width);
    close_art();
}

static void change_list(u32 count) {
    const char *original = catalog_file;
    char kept[CATALOG_PATH_MAX_BYTES + 1U];
    view = VIEW_SEARCH;
    type_text("UNTITLED");
    assert(search_count == 4U);
    selection = search_count - 1U;
    u32 game = item_on_row(selection);
    assert(catalog_entry_system(game) == 0 && !strcmp(catalog_entry_name(game), "UNTITLED"));
    strcpy(kept, catalog_entry_path(game));
    show_view();
    catalog_file = "grown.catalog";
    begin();
    refresh_card_catalog();
    report("search-reload");
    assert(catalog.entry_count == count + 1U && !io.writes);
    assert(view == VIEW_SEARCH && search_count == 5U && selection == 4U);
    assert(item_on_row(selection) == game + 1U && !strcmp(catalog_entry_path(game + 1U), kept));

    view = VIEW_GAMES;
    active_system = 0;
    selection = game + 1U - catalog_system_first(0);
    show_view();
    catalog_file = original;
    begin();
    refresh_card_catalog();
    report("list-reload");
    assert(catalog.entry_count == count && !io.writes);
    assert(view == VIEW_GAMES && item_on_row(selection) == game && !strcmp(catalog_entry_path(game), kept));
}

static void almost_full(void) {
    /* The reload read the nine original stars. Leave just enough room
     * for part of the first address in the replacement file. */
    view = VIEW_FAVORITES;
    selection = 2U;
    show_view();
    u32 game = item_on_row(selection);
    assert(favorites_loaded && favorite_count == 9U && is_favorite(game));
    file_synced = renamed = dir_synced = 0;
    bytes_left = 3;
    toggle_current_favorite();
    assert(!bytes_left && discarded && !file_synced && !renamed && !dir_synced);
    assert(favorite_count == 9U && is_favorite(game));
    assert(selection == 2U && item_on_row(selection) == game);
}

int main(int argc, char **argv) {
    assert(argc == 3);
    u32 count = (u32)atoi(argv[1]);
    if (!strcmp(argv[2], "legacy")) catalog_file = "legacy.catalog";
    else catalog_file = !strcmp(argv[2], "old") ? "old.catalog" : "new.catalog";
    screen();
    (void)instructions();
    begin();
    report("counter");
    begin();
    (void)go_to_menu_page(MENU_NODE_HOME, 0);
    show_view();
    report("home");
    assert(!io.opens && !io.writes && !io.reads);
    storage_ready = 1;
    begin();
    assert(catalog_load_runtime_once() == CATALOG_LOAD_ADOPTED);
    report("catalog");
    assert(catalog.system_count == 3 && catalog.entry_count == count && catalog_system_entry_count(1) == count * 4 / 5);
    begin();
    refresh_card_catalog();
    report("same-catalog");
    assert(io.bytes == CATALOG_BINARY_HEADER_BYTES);
    navigation(count < 20000 ? count / 2 : 10000);
    lists();
    pictures();
    change_list(count);
    almost_full();
    for (u32 i = 0; i < count; i++) {
        const char *path = catalog_entry_path(i);
        assert(catalog_find_entry_by_path(path, (u32)strlen(path)) == i);
    }
    return 0;
}
