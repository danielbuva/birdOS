/* Host harness for the cartridge shelf theme. It includes the production
 * launcher (BIRD_HOST_TEST routes its syscalls here), maps a real pack built by
 * firmware/cart_theme.py, drives the shelf views and writes every frame plus
 * the carts it showed, so test-cart-theme.py can compare each frame, full
 * redraws and dirty moves alike, with the Python reference renderer. */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#define STORAGE_ANCHOR_MARKER "/run/bird/bird-storage-anchor-ready"
#define STORAGE_READY_SIGNAL "/run/bird/bird-storage-ready"
#define HANDOFF_ACTION_PATH "/run/bird/bird-launch-action"
#include "../../../launcher/slot-launcher.c"

/* POSIX calls declared by hand: the launcher defines its own Linux constants. */
extern int open(const char *path, int flags, ...);
extern int close(int fd);
extern long lseek(int fd, long offset, int whence);
extern void *mmap(void *address, unsigned long length, int prot, int flags, int fd, long offset);
extern int munmap(void *address, unsigned long length);

_Alignas(8) static u8 test_fb[RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT * 4U];
static const char *out_dir;
static unsigned pack_opens;
static int failures;

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3,
                        long a4, long a5) {
    (void)a5;
    switch (number) {
    case 56: /* openat */
        if (strcmp((const char *)a1, BIRD_CART_THEME_PATH) == 0) pack_opens++;
        {
            int fd = open((const char *)a1, (int)a2 & 3);
            return fd < 0 ? -2 : fd;
        }
    case 57:
        return close((int)a0);
    case 62:
        return lseek((int)a0, a1, (int)a2);
    case 222: {
        void *p = mmap(0, (size_t)a1, (int)a2, (int)a3, (int)a4, 0);
        return p == (void *)-1 ? -12 : (long)p;
    }
    case 215:
        return munmap((void *)a0, (size_t)a1);
    case 64:
        if (getenv("CART_HOST_LOG")) fwrite((const void *)a1, 1, (size_t)a2, stderr);
        return a2;
    case 113:
        return 0;
    default:
        return -38;
    }
}

static void expect(int ok, const char *what) {
    if (ok) return;
    fprintf(stderr, "cart theme host failure: %s\n", what);
    failures++;
}

static u32 system_with_folder(const char *folder) {
    u32 i;
    for (i = 0U; i < catalog.system_count; i++) {
        const char *path;
        u64 root = string_length(CATALOG_GAME_ROOT);
        if (!catalog_system_entry_count(i)) continue;
        path = catalog_entry_path(catalog_system_first(i));
        if (string_starts_with(path + root + 1U, folder) &&
            path[root + 1U + strlen(folder)] == '/')
            return i;
    }
    return catalog.system_count;
}

static void dump(const char *name) {
    char path[512];
    FILE *f;
    struct cart_slot slots[3];
    u32 shown = cart_layout(selection, slots);
    u32 i;
    snprintf(path, sizeof path, "%s/%s.fb", out_dir, name);
    f = fopen(path, "wb");
    fwrite(test_fb, 1, sizeof test_fb, f);
    fclose(f);
    snprintf(path, sizeof path, "%s/%s.slots", out_dir, name);
    f = fopen(path, "w");
    if (view == VIEW_TOOLS) {
        fprintf(f, "settings\t%u\n", selection);
        fclose(f);
        return;
    }
    fprintf(f, "title\t%s\n", slot_shelf_name());
    for (i = 0U; i < 3U; i++) {
        if (shown & (1U << i))
            fprintf(f, "%u\t%d\t%s\t%s\n", slots[i].shell, slots[i].favorite,
                    slots[i].path ? slots[i].path : "", slots[i].name);
        else
            fprintf(f, "-\n");
    }
    fclose(f);
}

static void move_to(u32 next) {
    u32 old = selection;
    selection = next;
    draw_selection_update(old, viewport_first(view, old));
}

int main(int argc, char **argv) {
    u32 snes, gba, md, count;
    if (argc != 2) return 2;
    out_dir = argv[1];
    fb = test_fb;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    battery_percent = -1;

    snes = system_with_folder("SNES");
    gba = system_with_folder("GBA");
    md = system_with_folder("MD");
    expect(snes < catalog.system_count && gba < catalog.system_count &&
           md < catalog.system_count, "fixture catalogue has SNES, GBA and MD");

#ifdef BIRD_CART_BOOT_PATH
    /* Early image carrying the pack: the shelf is the first frame, before
     * storage; label images wait for storage. */
    view = VIEW_GAMES;
    active_system = snes;
    selection = 5U;
    draw_screen();
    expect(cart_screen_shown == CART_SCREEN_SHELF, "boot pack shelf before storage");
    expect(pack_opens == 0U, "the BIRD-DATA pack is not opened before storage");
    expect(!cart_labels_tried, "labels wait for storage");
    dump("boot-games-full");
    cart_labels_when_storage(1);
    expect(cart_labels_tried, "labels open once storage is ready");
    return failures ? 1 : 0;
#endif
    /* Any other view lands on the first system shelf. */
    view = VIEW_MAIN;
    slot_home();
    expect(view == VIEW_GAMES && catalog_system_entry_count(active_system) &&
           selection == 0U, "slot starts on a system shelf");
    /* Settings shown only for lack of games gives way to a shelf as soon as
     * a catalogue with games arrives; Settings the user opened stays. */
    view = VIEW_TOOLS;
    selection = 2U;
    slot_settings_by_default = 1;
    slot_home();
    expect(view == VIEW_GAMES && !slot_settings_by_default, "default Settings yields to a shelf");
    view = VIEW_TOOLS;
    slot_home();
    expect(view == VIEW_TOOLS, "opened Settings stays");
    /* Before storage is ready a shelf view keeps the list layout, opens
     * nothing, and a move there is an ordinary list move. */
    view = VIEW_GAMES;
    active_system = snes;
    selection = 5U;
    draw_interactive_screen();
    expect(pack_opens == 0U && !cart_screen_shown, "no pack before storage is ready");
    move_to(6U);
    expect(!cart_screen_shown, "a list move stays a list move");
    storage_ready = 1;
    /* A system's games: full frame, then moves within one shell. */
    view = VIEW_GAMES;
    active_system = snes;
    selection = 5U;
    draw_interactive_screen();
    expect(pack_opens == 1U, "entering a shelf maps the pack once");
    expect(cart_screen_shown == CART_SCREEN_SHELF, "games view shows the shelf");
    dump("games-full");
    move_to(6U);
    dump("games-next");
    move_to(5U);
    dump("games-back");
    count = catalog_system_entry_count(snes);
    move_to(0U);
    dump("games-first");
    move_to(count - 1U);
    dump("games-wrap");

    /* Favourites across systems: neighbours change shell on every move. */
    favorite_indices[0] = catalog_system_first(snes);
    favorite_indices[1] = catalog_system_first(gba) + 1U;
    favorite_indices[2] = catalog_system_first(md) + 2U;
    favorite_indices[3] = catalog_system_first(gba);
    favorite_count = 4U;
    bitmap_set_favorite(favorites, favorite_indices[0], 1);
    bitmap_set_favorite(favorites, favorite_indices[1], 1);
    bitmap_set_favorite(favorites, favorite_indices[2], 1);
    bitmap_set_favorite(favorites, favorite_indices[3], 1);
    view = VIEW_FAVORITES;
    selection = 0U;
    draw_interactive_screen();
    dump("favorites-full");
    move_to(1U);
    dump("favorites-next");
    move_to(2U);
    dump("favorites-next2");
    move_to(1U);
    dump("favorites-back");

    /* Hearts in a games list: SNES's first game is a favourite. */
    view = VIEW_GAMES;
    active_system = snes;
    selection = 1U;
    draw_interactive_screen();
    dump("games-heart");

    /* L/R: Favorites sits before the first system shelf. */
    favorites_loaded = 1;
    view = VIEW_FAVORITES;
    selection = 2U;
    slot_switch_shelf(1);
    expect(view == VIEW_GAMES && selection == 0U &&
           active_system == slot_step_shelf(catalog.system_count, 1), "R goes to the first system");
    dump("shelf-right");
    slot_switch_shelf(-1);
    expect(view == VIEW_FAVORITES, "L goes back to Favorites");
    /* Settings: the Tools rows then the Quit rows, and back where it was. */
    view = VIEW_GAMES;
    active_system = gba;
    selection = 1U;
    slot_open_settings();
    expect(view == VIEW_TOOLS && selection == 0U, "Start opens Settings");
    dump("settings-full");
    move_to(1U);
    dump("settings-next");
    move_to(4U);
    dump("settings-quit");
    expect(current_count() == 6U, "Settings has six rows");
    slot_close_settings();
    expect(view == VIEW_GAMES && active_system == gba && selection == 1U,
           "closing Settings returns to the same cart");
    expect(cart_screen_shown == CART_SCREEN_SHELF, "the shelf is back");
    dump("settings-closed");
    expect(pack_opens == 1U, "the pack is mapped once per process");
    return failures ? 1 : 0;
}
