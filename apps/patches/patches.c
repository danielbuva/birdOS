/* SPDX-License-Identifier: GPL-2.0-or-later */
/* See patches.h. A game is known by its content: the CRC32 of the file, of the
 * one file in a zip, or of a disc's first track. Only files whose size is in the
 * list are read. */
#define _GNU_SOURCE
#include "patches.h"

#include <ctype.h>
#include <dirent.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>

#include "bird-kit.h"

enum { KNOWN = 1024, FOUND = 256, PATH = 512 };

struct known {                  /* one line of the list */
    uint32_t crc, out_crc;
    long long size, out_size;
    char folder[8], kind[24], about[92], page[92];
};
struct row {
    char label[64], value[24], title[64], about[200], page[92];
};
static struct {
    struct known *known;
    int count;
    struct row *rows;
    int shown;
    bool menu_down, stop, to_game;
} p;

static const char *setting(const char *name, const char *otherwise)
{
    const char *value = getenv(name);
    return value ? value : otherwise;
}

#define INDEX setting("BIRD_PATCH_INDEX", "/storage/bird-data/Bird/patches/patch-index.tsv")
#define RECORDS setting("BIRD_PATCH_RECORDS", "/storage/bird-data/Bird/library/patches.tsv")
#define ROMS setting("BIRD_ROMS", "/storage/roms")

static void capitals(char *text)
{
    for (; *text; text++)
        *text = (char)toupper((unsigned char)*text);
}

/* "/storage/roms/SNES/a/b.sfc" is folder "SNES/a" and name "b.sfc". */
static bool split(const char *game, char *folder, size_t size, const char **name)
{
    size_t n = strlen(ROMS);
    const char *slash = strrchr(game, '/');
    if (strncmp(game, ROMS, n) || game[n] != '/' || !slash || slash <= game + n)
        return false;
    snprintf(folder, size, "%.*s", (int)(slash - game - (long)n - 1), game + n + 1);
    *name = slash + 1;
    return true;
}

/* The records of one folder (NULL: all), one line at a time. */
static bool records(const char *folder, void (*each)(char *const field[5]))
{
    FILE *file = fopen(RECORDS, "re");
    char line[2048], want[PATH];
    bool any = false;
    if (!file)
        return false;
    snprintf(want, sizeof(want), "ROMS/%s", folder ? folder : "");
    while (fgets(line, sizeof(line), file)) {
        char *rest = line, *field[5];
        line[strcspn(line, "\n")] = 0;
        for (int i = 0; i < 5; i++)
            field[i] = rest ? strsep(&rest, "\t") : "";
        if (folder && strcmp(field[0], want))
            continue;
        any = true;
        if (each)
            each(field);
    }
    fclose(file);
    return any;
}

bool patches_has(const char *game)
{
    char folder[PATH];
    const char *name;
    return !access(INDEX, F_OK) || (game && split(game, folder, sizeof(folder), &name) && records(folder, NULL));
}

static void load(void)
{
    FILE *file = fopen(INDEX, "re");
    char line[512];
    p.count = 0;
    if (!file)
        return;
    while (p.count < KNOWN && fgets(line, sizeof(line), file)) {
        char *rest = line, *field[8];
        struct known *k = p.known + p.count;
        line[strcspn(line, "\n")] = 0;
        for (int i = 0; i < 8; i++)
            field[i] = rest ? strsep(&rest, "\t") : "";
        if (!*field[7])
            continue;
        k->crc = (uint32_t)strtoul(field[0], NULL, 16);
        k->size = atoll(field[1]);
        snprintf(k->folder, sizeof(k->folder), "%s", field[2]);
        snprintf(k->kind, sizeof(k->kind), "%s", field[3]);
        snprintf(k->about, sizeof(k->about), "%s", field[4]);
        snprintf(k->page, sizeof(k->page), "%s", field[5]);
        k->out_crc = (uint32_t)strtoul(field[6], NULL, 16);
        k->out_size = atoll(field[7]);
        p.count++;
    }
    fclose(file);
}

/* B stops a long look; Menu goes to the game. Looks without waiting. */
static void listen_stop(void)
{
    struct kit_event e = kit_wait(0);
    if (e.type == KIT_PRESS && e.code == KIT_B)
        p.stop = true;
    if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_MENU))
        p.stop = p.to_game = true;
}

static uint32_t crc_table[256];
static bool crc_file(const char *path, uint32_t *crc)
{
    static unsigned char block[1 << 18];
    int fd = open(path, O_RDONLY | O_CLOEXEC), times = 0;
    uint32_t c = 0xffffffffu;
    ssize_t n;
    if (fd < 0)
        return false;
    if (!crc_table[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t v = i;
            for (int bit = 0; bit < 8; bit++)
                v = v & 1 ? 0xedb88320u ^ v >> 1 : v >> 1;
            crc_table[i] = v;
        }
    while ((n = read(fd, block, sizeof(block))) > 0 && !p.stop) {
        for (ssize_t i = 0; i < n; i++)
            c = crc_table[(c ^ block[i]) & 255] ^ c >> 8;
        if (!(++times % 16))
            listen_stop();
    }
    close(fd);
    *crc = ~c;
    return !n && !p.stop;
}

static uint32_t le(const unsigned char *at, int bytes)
{
    uint32_t v = 0;
    while (bytes--)
        v = v << 8 | at[bytes];
    return v;
}

/* Size and CRC32 of each file a zip lists, from its directory: no unpacking. */
static int zip_facts(const char *path, long long size[8], uint32_t crc[8])
{
    static unsigned char tail[65536 + 22], list[65536];
    int fd = open(path, O_RDONLY | O_CLOEXEC), count = 0;
    off_t whole = fd < 0 ? -1 : lseek(fd, 0, SEEK_END);
    ssize_t n = whole < 22 ? 0 : pread(fd, tail, sizeof(tail), whole > (off_t)sizeof(tail) ? whole - (off_t)sizeof(tail) : 0);
    for (ssize_t at = n - 22; at >= 0; at--) {
        if (memcmp(tail + at, "PK\5\6", 4))
            continue;
        ssize_t got = pread(fd, list, sizeof(list), le(tail + at + 16, 4));
        for (ssize_t i = 0; count < 8 && i + 46 <= got && !memcmp(list + i, "PK\1\2", 4);
             i += 46 + le(list + i + 28, 2) + le(list + i + 30, 2) + le(list + i + 32, 2)) {
            crc[count] = le(list + i + 16, 4);
            size[count++] = le(list + i + 24, 4);
        }
        break;
    }
    if (fd >= 0)
        close(fd);
    return count;
}

/* A .cue stands for its first track. */
static void track_of(const char *cue, char *out, size_t size)
{
    FILE *file = fopen(cue, "re");
    char line[512];
    snprintf(out, size, "%s", cue);
    if (!file)
        return;
    while (fgets(line, sizeof(line), file)) {
        char *from = strstr(line, "FILE \""), *to = from ? strchr(from + 6, '"') : NULL;
        const char *slash = strrchr(cue, '/');
        if (to && slash && !memchr(from + 6, '/', (size_t)(to - from - 6))) {
            snprintf(out, size, "%.*s/%.*s", (int)(slash - cue), cue, (int)(to - from - 6), from + 6);
            break;
        }
    }
    fclose(file);
}

static void add(const char *label, const char *value, const char *title, const char *about, const char *page)
{
    if (p.shown == FOUND)
        return;
    struct row *r = p.rows + p.shown++;
    snprintf(r->label, sizeof(r->label), "%s", label);
    snprintf(r->value, sizeof(r->value), "%s", value);
    snprintf(r->title, sizeof(r->title), "%s", title);
    snprintf(r->about, sizeof(r->about), "%s", about);
    snprintf(r->page, sizeof(r->page), "%s", page);
    capitals(r->label);
}

/* "Tetris (World).gb" is Tetris. */
static void short_name(const char *file, char *out, size_t size)
{
    snprintf(out, size, "%s", file);
    char *dot = strrchr(out, '.');
    if (dot && dot != out)
        *dot = 0;
    size_t n = strcspn(out, "([");
    while (n && out[n - 1] == ' ')
        n--;
    if (n)
        out[n] = 0;
}

/* One game file: a row for each translation or hack its content is known for.
 * every: the row is named after the game. */
static void look_at(const char *path, const char *system, bool every)
{
    const char *name = strrchr(path, '/') + 1, *ending = strrchr(name, '.');
    long long size[8];
    uint32_t crc[8];
    char data[PATH];
    int facts = 0;
    if (!ending)
        return;
    if (!strcasecmp(ending, ".zip")) {
        facts = zip_facts(path, size, crc);
    } else {
        struct stat st;
        bool sized = false;
        snprintf(data, sizeof(data), "%s", path);
        if (!strcasecmp(ending, ".cue"))
            track_of(path, data, sizeof(data));
        if (stat(data, &st) || !S_ISREG(st.st_mode))
            return;
        for (int i = 0; i < p.count; i++)
            sized |= p.known[i].size == st.st_size && !strcmp(p.known[i].folder, system);
        if (!sized || !crc_file(data, crc))
            return;
        size[0] = st.st_size;
        facts = 1;
    }
    for (int f = 0; f < facts; f++)
        for (int i = 0; i < p.count; i++) {
            const struct known *k = p.known + i;
            char label[64], game[64];
            if (k->crc != crc[f] || k->size != size[f] || strcmp(k->folder, system))
                continue;
            short_name(name, game, sizeof(game));
            snprintf(label, sizeof(label), "%s", every ? game : k->kind);
            add(label, every ? (strstr(k->kind, "HACK") ? "HACK" : "TRANSLATION") : "", k->kind, k->about, k->page);
        }
}

static void walk(const char *folder, const char *system, int depth)
{
    DIR *dir = opendir(folder);
    struct dirent *entry;
    if (!dir)
        return;
    while (!p.stop && (entry = readdir(dir))) {
        char path[PATH];
        const char *ending = strrchr(entry->d_name, '.');
        struct stat st;
        if (entry->d_name[0] == '.' || !strcasecmp(entry->d_name, "patches") ||
            snprintf(path, sizeof(path), "%s/%s", folder, entry->d_name) >= PATH || stat(path, &st))
            continue;
        if (S_ISDIR(st.st_mode)) {
            if (depth < 3)
                walk(path, system, depth + 1);
        } else if (!ending || strcasecmp(ending, ".bin")) {      /* a track: the .cue stands for it */
            look_at(path, system, true);
        }
        listen_stop();
    }
    closedir(dir);
}

static void look_everywhere(void)
{
    for (int i = 0; i < p.count && !p.stop; i++) {
        char folder[PATH];
        bool seen = false;
        for (int j = 0; j < i; j++)
            seen |= !strcmp(p.known[j].folder, p.known[i].folder);
        if (seen)
            continue;
        snprintf(folder, sizeof(folder), "%s/%s", ROMS, p.known[i].folder);
        kit_page("TRANSLATIONS AND HACKS");
        kit_text_center(200, 3, KIT_TEXT, p.known[i].folder);
        kit_text_center(250, 2, KIT_QUIET, "Looking at your games");
        kit_help("B STOP");
        kit_show();
        walk(folder, p.known[i].folder, 0);
    }
}

/* What became of a patch file. */
static void one_record(char *const field[5])
{
    bool refused = !strcmp(field[2], "refused");
    char label[64], about[200];
    if (!refused) {             /* a game that was deleted since is not told of */
        char path[PATH];
        snprintf(path, sizeof(path), "%s/%s/%s", ROMS, field[0] + 5, field[3]);
        if (strlen(field[0]) < 6 || access(path, F_OK))
            return;
    }
    short_name(refused ? field[1] : field[3], label, sizeof(label));
    snprintf(about, sizeof(about), "%s. %s", field[1], field[4]);
    add(label, refused ? "NOT MADE" : "MADE", refused ? "NOT MADE" : "MADE FROM A PATCH", about, "");
}

static const char *label_of(void *data, int row)
{
    (void)data;
    return p.rows[row].label;
}

static const char *value_of(void *data, int row)
{
    (void)data;
    return p.rows[row].value;
}

static bool leaving(struct kit_event e)
{
    if (e.type == KIT_QUIT)
        return true;
    if (e.type == KIT_PRESS && e.code == KIT_MENU)
        p.menu_down = true;
    if (e.type == KIT_RELEASE && e.code == KIT_MENU && p.menu_down) {
        p.menu_down = false;
        return true;
    }
    return false;
}

/* One row whole, with the page as a code for a phone. True: on to the game. */
static bool details(const struct row *r)
{
    char address[120];
    int wide = *r->page ? KIT_W - 300 : KIT_W - 100, y;
    kit_page(r->title);
    y = kit_text_wrap(40, 80, wide, 2, KIT_TEXT, r->about) + 20;
    if (*r->page) {
        y = kit_text_wrap(40, y, wide, 2, KIT_QUIET, r->page) + 20;
        kit_text_wrap(40, y, wide, 2, KIT_QUIET,
                      "Get the patch there. Put it next to the game with the game's name, and it is added by itself.");
        snprintf(address, sizeof(address), "https://%s", r->page);
        kit_qr(KIT_W - 240, 90, 200, address);
    }
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait(-1);
        if (leaving(e))
            return true;
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return false;
    }
}

int patches_open(const char *game)
{
    static struct known known[KNOWN];
    static struct row rows[FOUND];
    struct kit_list list = { .label = label_of, .value = value_of, .scale = 3 };
    char folder[PATH], system[8];
    const char *name;
    int to = PATCHES_TO_MENU;
    memset(&p, 0, sizeof(p));
    p.known = known;
    p.rows = rows;
    load();
    if (game) {
        if (split(game, folder, sizeof(folder), &name)) {
            snprintf(system, sizeof(system), "%.*s", (int)strcspn(folder, "/"), folder);
            records(folder, one_record);
            kit_page("TRANSLATIONS AND HACKS");
            kit_text_center(220, 2, KIT_QUIET, "Looking at your game");
            kit_show();
            look_at(game, system, false);
        }
    } else {
        records(NULL, one_record);
        look_everywhere();
    }
    if (p.to_game)
        return PATCHES_TO_GAME;
    list.count = p.shown;
    for (;;) {
        kit_page("TRANSLATIONS AND HACKS");
        if (p.shown)
            kit_list_draw(&list);
        else
            kit_text_wrap(50, 180, KIT_W - 100, 2, KIT_TEXT,
                          !p.count ? "There is no list on this card yet. Start Patches from the menu once." :
                          game ? "None is known for this version of the game." : "None is known for your games.");
        kit_status("Looked up on the handheld. Nothing is sent.");
        kit_help(p.shown ? "A OPEN   B BACK" : "B BACK");
        for (;;) {
            struct kit_event e = kit_wait(-1);
            if (leaving(e)) {
                to = PATCHES_TO_GAME;
                goto out;
            }
            if (p.shown && kit_list_event(&list, e))
                continue;
            if (e.type != KIT_PRESS)
                continue;
            if (e.code == KIT_B)
                goto out;
            if (e.code == KIT_A && p.shown) {
                if (details(p.rows + list.selected)) {
                    to = PATCHES_TO_GAME;
                    goto out;
                }
                break;
            }
        }
    }
out:
    return to;
}
