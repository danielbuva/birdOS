/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The cartridge menu (launcher/slot-launcher.c) and the files that it alone
 * reads: a pack of drawings and the games' labels, damaged, and the favorites
 * as it writes them. The list of games is the compiled one, made here. */
#include "card.h"

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#define PERSIST_UI_STATE 1
#define BIRD_CATALOG_HEADER "cartridge-games.h"
#include "../../../launcher/slot-launcher.c"

#define FAVORITES "/storage/bird-data/Bird/state/favorites.txt"
static u8 *screen;

static long result_of(long value) { return value < 0 ? -errno : value; }

long bird_test_syscall6(long n, long a0, long a1, long a2, long a3, long a4, long a5)
{
    int fd = (int)a0;
    errno = 0;
    switch (n) {
    case 56: return result_of(__wrap_openat(fd, (const char *)a1, (int)a2, (int)a3));
    case 57: return result_of(__wrap_close(fd));
    case 62: return result_of(lseek(fd, a1, (int)a2));
    case 63: return result_of(__wrap_read(fd, (void *)a1, (size_t)a2));
    case 64: return fd == 1 ? a2 : result_of(__wrap_write(fd, (void *)a1, (size_t)a2));
    case 82: return result_of(__wrap_fsync(fd));
    case 35: return result_of(__wrap_unlinkat(fd, (const char *)a1, 0));
    case 38: return result_of(__wrap_renameat(fd, (const char *)a1, (int)a2, (const char *)a3));
    case 222: { /* memory of exactly the file's size, so that a step past it is seen */
        void *copy;
        if (posix_memalign(&copy, 4096, (size_t)a1) || __real_pread((int)a4, copy, (size_t)a1, a5) != a1) return -EIO;
        return (long)copy;
    }
    case 113: *(struct timespec *)a1 = (struct timespec){ 100, 0 }; return 0;
    }
    return 0;
}

static uint8_t pack[40000];
static u32 used;
static u32 room(u32 bytes) { u32 at = used; used += (bytes + 3) & ~3U; return at; }
static void put32(u32 at, u32 value) { memcpy(pack + at, &value, 4); }
static void put16(u32 at, int value) { int16_t v = (int16_t)value; memcpy(pack + at, &v, 2); }

/* One color, as rows of runs that all rows share. */
static u32 image(u32 width, u32 height, u32 color)
{
    u32 count = (width + 254) / 255, at = room(height * 4 + 4 + count * 4), row = height * 4;
    for (u32 y = 0; y < height; y++) put32(at + y * 4, row);
    put32(at + row, count);
    for (u32 i = 0; i < count; i++) put32(at + row + 4 + i * 4, (i + 1 < count ? 255U : width - 255 * i) << 24 | color);
    return at | CART_RUNS;
}

/* A small pack as firmware/cart_theme.py writes one: two carts, one font. */
static void make_pack(void)
{
    static const int cells[CART_CELLS][4] = { { 240, 80, 240, 300 }, { 0, 100, 150, 240 }, { 570, 100, 150, 240 },
                                              { 0, 110, 140, 220 }, { 580, 110, 140, 220 } };
    memset(pack, 0, sizeof(pack));
    used = CART_HEADER_BYTES;
    u32 shells = room(2 * CART_SHELL_BYTES), systems = room(2 * CART_SYSTEM_BYTES), lut = room(64), font = room(3 * 8);
    u32 glyphs = room(CART_GLYPHS * 12), dots = room(64);
    u32 head[] = { CART_MAGIC_A, CART_MAGIC_B, CART_VERSION, CART_HEADER_BYTES, 0, 2, shells, systems, 2, 0,
                   image(CART_SCREEN_W, CART_SCREEN_H, 0x102030), font, 14, 16, lut, 0xeeeeee, 4, 3, 0, 1, 1 };
    memset(pack + dots, 0x5a, 64);
    for (u32 i = 0; i < 16; i++) put32(lut + i * 4, i * 0x0f0f0f);
    for (u32 i = 0; i < 3; i++) put16(font + i * 8, 700), put16(font + i * 8 + 2, 900), put32(font + i * 8 + 4, glyphs);
    for (u32 i = 0; i < CART_GLYPHS; i++) put16(glyphs + i * 12, 512), pack[glyphs + i * 12 + 4] = 7, pack[glyphs + i * 12 + 5] = 9, put32(glyphs + i * 12 + 8, dots);
    memcpy(pack + systems, "GBA", 3), memcpy(pack + systems + CART_SYSTEM_BYTES, "SNES", 4), put32(systems + CART_SYSTEM_BYTES + 16, 1);
    for (u32 s = 0; s < 2; s++) {
        put16(shells + s * CART_SHELL_BYTES + 16, 240 + (int)s);
        for (u32 c = 0; c < CART_CELLS; c++) {
            const int *at = cells[c];
            u32 o = shells + s * CART_SHELL_BYTES + 20 + c * CART_CELL_BYTES;
            for (u32 i = 0; i < 4; i++) put16(o + i * 2, at[i]), put16(o + 12 + i * 2, at[i] + (i < 2 ? 20 : -40));
            put32(o + 8, image((u32)at[2], (u32)at[3], 0x406080 + s));
            for (u32 i = 0; i < 4; i++) put16(o + 20 + i * 2, at[i] + (i < 2 ? 20 : -40));
            /* A side cart is partly off the screen: its label begins before it. */
            if (c == 1) put16(o + 20, -20), put16(o + 24, 150);
            put16(o + 28, 16 * 64);
        }
    }
    memcpy(pack, head, sizeof(head));
    put32(16, used);
}

/* The labels: some games in each size that a cart has. */
static void make_labels(void)
{
    static uint8_t labels[1 << 21];
    static const int sizes[][2] = { { 200, 260 }, { 150, 200 }, { 110, 200 } };
    u32 count = 0, at;
    struct entry { u64 hash; u16 w, h; u32 offset; } entry[12];
    memset(labels, 0, sizeof(labels));
    for (u32 game = 0; game < 4; game++) {
        u64 hash = 0xCBF29CE484222325ULL;
        for (const char *c = catalog_entry_path(game) + sizeof(CATALOG_GAME_ROOT); *c; c++) hash = (hash ^ (u8)*c) * 0x100000001B3ULL;
        for (int i = 0; i < 3; i++) entry[count++] = (struct entry){ hash, (u16)sizes[i][0], (u16)sizes[i][1], 0 };
    }
    for (u32 i = 0; i < count; i++) for (u32 j = i; j && entry[j].hash < entry[j - 1].hash; j--) { struct entry t = entry[j]; entry[j] = entry[j - 1]; entry[j - 1] = t; }
    at = CART_LABELS_HEADER + count * CART_LABELS_ENTRY;
    for (u32 i = 0; i < count; i++) entry[i].offset = at, at += entry[i].w * entry[i].h * 2U;
    u32 head[] = { 0x44524942, 0x004C424C, 1, CART_LABELS_HEADER, at, 0, count, CART_LABELS_HEADER };
    memcpy(labels, head, sizeof(head));
    memcpy(labels + CART_LABELS_HEADER, entry, count * sizeof(*entry));
    card_put(BIRD_CART_LABELS_PATH, labels, at);
}

static int draws(void *unused)
{
    storage_ready = 1;
    if (!cart_pack_ready()) return 7;
    for (int i = 0; i < 25; i++) {
        view = chance(8) ? VIEW_GAMES : VIEW_TOOLS;
        active_system = chance(catalog.system_count);
        u32 count = current_count();
        selection = chance(count);
        draw_interactive_screen();
        for (int k = 0; k < 3; k++) {
            u32 was = selection;
            selection = chance(count);
            draw_selection_update(was, viewport_first(view, was));
        }
    }
    return 0;
}

static int changes(void *unused)
{
    storage_ready = 1;
    load_favorites();
    set_favorite(5, 1);
    (void)save_favorites();
    return 0;
}

static bool has(const char *in, size_t size, const char *line, size_t n)
{
    for (const char *at = in; at < in + size;) {
        const char *end = memchr(at, '\n', (size_t)(in + size - at));
        size_t have = (size_t)((end ? end : in + size) - at);
        if (have - (have && at[have - 1] == '\r') == n && !memcmp(at, line, n)) return true;
        at += have + 1;
    }
    return false;
}

static void one_case(void)
{
    static int drawn;
    size_t size, now_size;
    screen = malloc(RG34XX_FB_BYTES);
    fb = screen;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    if (kind_of(2) == 0) {
        make_pack();
        /* A number that is wrong but near, or any damage. */
        if (chance(3)) for (u32 n = 1 + chance(2); n--;)
            put16(CART_HEADER_BYTES + chance(2) * CART_SHELL_BYTES + 20 + chance(CART_CELLS) * CART_CELL_BYTES + chance(16) * 2, (int)chance(900) - 100);
        uint8_t *bytes = damaged(pack, used, chance(2) ? INTACT : chance(DAMAGES), &size);
        card_put(BIRD_CART_THEME_PATH, bytes, size);
        free(bytes);
        make_labels();
        if (!chance(3)) {
            char *labels = card_get(BIRD_CART_LABELS_PATH, &size);
            bytes = damaged(labels, 256, chance(DAMAGES), &now_size);
            memcpy(labels, bytes, now_size < 256 ? now_size : 256);
            card_put(BIRD_CART_LABELS_PATH, labels, size);
            free(labels), free(bytes);
        }
        doing("a pack and labels");
        drawn += in_child(draws, NULL) == 0;
        if (card_now->number == 40 && drawn < 5) bad("only %d of 40 packs were good enough to draw", drawn);
    } else {
        char text[2000] = "/storage/roms/GBA/Not here.gba\nsystem:SNES\n";
        for (u32 i = 0; i < 4; i++) strcat(text, catalog_entry_path(i)), strcat(text, "\n");
        enum damage how = chance(DAMAGES);
        uint8_t *was = damaged(text, strlen(text), how, &size);
        card_put(FAVORITES, was, size);
        if (!chance(3)) card.fault = (enum fault[]){ READ_FAILS, OPEN_FAILS, WRITE_FAILS, CARD_FULL, POWER_CUT }[chance(5)], card.at = 1 + (int)chance(6), card.on = chance(2);
        doing("a favorite is added: %s, fault %d at %d", damage_names[how], card.fault, card.at);
        long before = card_wrong;
        in_child(changes, NULL);
        card.fault = NO_FAULT;
        char *now = card_get(FAVORITES, &now_size);
        for (size_t at = 0; at < size && card_wrong == before;) {
            const char *start = (const char *)was + at, *end = memchr(start, '\n', size - at);
            size_t n = end ? (size_t)(end - start) : size - at;
            at += n + 1;
            n -= n && start[n - 1] == '\r';
            if (n && !(now && has(now, now_size, start, n))) bad("a line of %zu bytes is gone: %.50s", n, start);
        }
        free(now), free(was);
    }
    free(screen);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
