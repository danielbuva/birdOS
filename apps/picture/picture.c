/* SPDX-License-Identifier: GPL-2.0-or-later
 * Shape, size and sharpness of the picture for each system (README.md).
 * It edits the lines of system.cfg that every game start already reads. */
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
#include "../kit/bird-kit.h"

/* Folder of the games, and the name of the system in system.cfg. The same as
 * rocknix_tuple() in run-content.sh for what plays in RetroArch; the test compares. */
static const struct { const char *folder, *name; } all[] = {
    {"32X", "sega32x"}, {"A2600", "atari2600"}, {"A5200", "atari5200"}, {"A7800", "atari7800"},
    {"AMIGA", "amiga"}, {"ARDUBOY", "arduboy"}, {"ATARI800", "atari800"}, {"ATARIST", "atarist"},
    {"ATOMISWAVE", "atomiswave"}, {"C64", "c64"}, {"CAVESTORY", "cavestory"},
    {"CHANNELF", "channelf"}, {"CHIP8", "chip8"}, {"COLECO", "colecovision"}, {"CPC", "amstradcpc"},
    {"CPS1", "cps1"}, {"CPS2", "cps2"}, {"CPS3", "cps3"}, {"DOOM", "doom"}, {"DOS", "pc"},
    {"DREAMCAST", "dreamcast"}, {"FBNEO", "fbneo"}, {"FC", "famicom"}, {"GB", "gb"}, {"GBA", "gba"},
    {"GBC", "gbc"}, {"GG", "gamegear"}, {"GW", "gameandwatch"}, {"HBMAME", "arcade"},
    {"INTV", "intellivision"}, {"LYNX", "atarilynx"}, {"MAME", "mame"}, {"MD", "megadrive"},
    {"MEGADUCK", "megaduck"}, {"MS", "mastersystem"}, {"MSX", "msx"}, {"N64", "n64"},
    {"NAOMI", "naomi"}, {"NEOCD", "neocd"}, {"NEOGEO", "neogeo"}, {"NGP", "ngpc"},
    {"ODYSSEY2", "odyssey2"}, {"PCE", "pcengine"}, {"PCECD", "pcenginecd"}, {"PICO", "pico-8"},
    {"POKEMINI", "pokemini"}, {"PS", "psx"}, {"QUAKE", "quake"}, {"SATURN", "saturn"},
    {"SEGACD", "segacd"}, {"SEGAPICO", "segapico"}, {"SG1000", "sg-1000"}, {"SGB", "sgb"},
    {"SNES", "snes"}, {"SUPERGRAFX", "supergrafx"}, {"SUPERVISION", "supervision"},
    {"TIC80", "tic-80"}, {"UZEBOX", "uzebox"}, {"VB", "virtualboy"}, {"VECTREX", "vectrex"},
    {"VIRCON32", "vircon32"}, {"WASM4", "wasm4"}, {"WS", "wonderswancolor"}, {"X68000", "x68000"},
    {"ZX81", "zx81"}, {"ZXS", "zxspectrum"},
};
#define ALL (int)(sizeof(all) / sizeof(*all))

enum { SHAPE, STEPS, SOFT, SETTINGS };
static const char *const key[SETTINGS] = {"ratio", "integerscale", "smooth"};
static const char *const title[SETTINGS] = {"SHAPE", "WHOLE STEPS", "SOFT EDGES"};
/* What a row can say. The first is the usual one, whatever the file calls it. */
static const struct choice { const char *label, *value, *note; } choice[SETTINGS][3] = {
    {{"ORIGINAL", NULL, "AS THE SYSTEM SHOWED IT"},
     {"FILL", "full", "STRETCHED OVER THE WHOLE SCREEN"},
     {"SQUARE", "squarepixel", "EVERY PIXEL AS WIDE AS IT IS HIGH"}},
    {{"OFF", "0", "AS LARGE AS THE SCREEN ALLOWS"},
     {"ON", "1", "ALL PIXELS THE SAME SIZE, OFTEN WITH A BORDER"}, {NULL, NULL, NULL}},
    {{"OFF", "0", "SHARP PIXELS"}, {"ON", "1", "SMOOTHED PIXELS"}, {NULL, NULL, NULL}},
};
#define OTHER 3 /* set by hand to something this app doesn't offer */
#define MIXED 4

struct text { char *data; size_t size; };
static char config[512], usual_config[512], folder_of[512];
static struct text now, usual;
static int shown[ALL], systems; /* those with games */
static int open_row = -1;       /* row of the open system; 0: all of them */
static struct kit_list list, page;

static bool read_text(const char *path, struct text *text)
{
    struct stat st;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    char *data = NULL;
    size_t have = 0;
    if (fd < 0)
        return false;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size < 1 << 20 && (data = malloc(st.st_size + 1)))
        while (have < (size_t)st.st_size) {
            ssize_t n = read(fd, data + have, st.st_size - have);
            if (n <= 0)
                break;
            have += n;
        }
    close(fd);
    if (!data || have != (size_t)st.st_size || memchr(data, 0, have)) {
        free(data);
        return false;
    }
    data[have] = 0;
    free(text->data);
    *text = (struct text){ data, have };
    return true;
}

/* The first line that sets it counts, as for the readers. */
static const char *line_of(const struct text *text, const char *name, size_t *length)
{
    size_t n = strlen(name);
    for (const char *p = text->data; p && *p;) {
        size_t line = strcspn(p, "\n");
        if (line > n && !strncmp(p, name, n) && p[n] == '=') {
            *length = line - n - 1;
            return p + n + 1;
        }
        p += line + (p[line] == '\n');
    }
    return NULL;
}

/* A game start asks for these in this order and takes the first that isn't empty. */
static void value_of(const struct text *text, int system, int setting, char *value, size_t size)
{
    static const char *const before[] = {NULL, "system.", "", "global."};
    char name[64];
    size_t length;
    for (int i = 0; i < 4; i++) {
        snprintf(name, sizeof(name), "%s%s%s", i ? before[i] : all[system].name, i ? "" : ".", key[setting]);
        const char *found = line_of(text, name, &length);
        if (found && length) {
            snprintf(value, size, "%.*s", (int)length, found);
            return;
        }
    }
    snprintf(value, size, "%s", setting == SHAPE ? "core" : "0");
}

static int chosen_for(int system, int setting)
{
    char value[32], first[32];
    value_of(&now, system, setting, value, sizeof(value));
    value_of(&usual, system, setting, first, sizeof(first));
    if (setting == SHAPE && (!strcmp(value, first) || !strcmp(value, "core")))
        return 0;
    if (!strcmp(value, "false") || !strcmp(value, "none"))
        strcpy(value, "0");
    for (int i = 0; i < 3 && choice[setting][i].label; i++)
        if (choice[setting][i].value && !strcmp(value, choice[setting][i].value))
            return i;
    return OTHER;
}

/* For a row of the first list. Row 0 is every system in it. */
static int chosen(int row, int setting)
{
    if (row)
        return chosen_for(shown[row - 1], setting);
    int first = systems ? chosen_for(shown[0], setting) : 0;
    for (int i = 1; i < systems; i++)
        if (chosen_for(shown[i], setting) != first)
            return MIXED;
    return first;
}

static bool write_all(int fd, const char *data, size_t size)
{
    while (size) {
        ssize_t n = write(fd, data, size);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        data += n;
        size -= n;
    }
    return true;
}

/* True if this line sets one of the settings that are about to change. */
static bool replaced(const char *line, size_t length, int from, int to, const bool *change)
{
    char name[64];
    for (int i = from; i < to; i++)
        for (int s = 0; s < SETTINGS; s++) {
            int n = snprintf(name, sizeof(name), "%s.%s=", all[shown[i]].name, key[s]);
            if (change[s] && length >= (size_t)n && !strncmp(line, name, n))
                return true;
        }
    return false;
}

/* value < 0: the usual one, by its own line or by none. The volume keys and the
 * charge limit edit this file too, under the same lock and with the same rename. */
static bool store(int row, const bool *change, const int *value)
{
    int from = row ? row - 1 : 0, to = row ? row : systems, dir, fd = -1;
    char temp[560], name[64];
    struct stat st;
    bool ok = false;
    snprintf(temp, sizeof(temp), "%s", config);
    *strrchr(temp, '/') = 0;
    if ((dir = open(temp, O_RDONLY | O_DIRECTORY | O_CLOEXEC)) < 0)
        return false;
    if (flock(dir, LOCK_EX) || fstatat(dir, strrchr(config, '/') + 1, &st, AT_SYMLINK_NOFOLLOW) ||
        !read_text(config, &now))
        goto out;
    snprintf(temp + strlen(temp), sizeof(temp) - strlen(temp), "/.bird-settings.picture.%d", (int)getpid());
    if ((fd = open(temp, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600)) < 0)
        goto out;
    ok = true;
    for (const char *p = now.data; ok && *p;) {
        size_t line = strcspn(p, "\n"), whole = line + (p[line] == '\n');
        if (!replaced(p, line, from, to, change))
            ok = write_all(fd, p, line) && write_all(fd, "\n", 1);
        p += whole;
    }
    for (int i = from; ok && i < to; i++)
        for (int s = 0; ok && s < SETTINGS; s++) {
            const char *word = value[s] < 0 ? NULL : choice[s][value[s]].value;
            size_t length = word ? strlen(word) : 0;
            if (!change[s])
                continue;
            snprintf(name, sizeof(name), "%s.%s", all[shown[i]].name, key[s]);
            if (!word)
                word = line_of(&usual, name, &length);
            if (word)
                ok = write_all(fd, name, strlen(name)) && write_all(fd, "=", 1) &&
                     write_all(fd, word, length) && write_all(fd, "\n", 1);
        }
    ok = ok && !fchown(fd, st.st_uid, st.st_gid) && !fchmod(fd, st.st_mode & 07777) && !fsync(fd);
    ok &= !close(fd);
    if (!ok || rename(temp, config)) {
        unlink(temp);
        ok = false;
    } else {
        fsync(dir);
    }
out:
    close(dir); /* and with it the lock */
    return read_text(config, &now) && ok;
}

static bool has_games(const char *folder)
{
    char path[600];
    struct dirent *e;
    bool found = false;
    snprintf(path, sizeof(path), "%s/%s", folder_of, folder);
    DIR *dir = opendir(path);
    if (!dir)
        return false;
    while (!found && (e = readdir(dir)))
        found = e->d_name[0] != '.';
    closedir(dir);
    return found;
}

static const char *list_label(void *data, int row)
{
    (void)data;
    return row ? all[shown[row - 1]].folder : "ALL SYSTEMS";
}

/* Only what differs from the usual picture. */
static const char *list_value(void *data, int row)
{
    static char text[40];
    (void)data;
    text[0] = 0;
    if (!row)
        return NULL;
    for (int s = 0; s < SETTINGS; s++) {
        int c = chosen(row, s);
        if (c)
            snprintf(text + strlen(text), sizeof(text) - strlen(text), "%s%s", *text ? ", " : "",
                     c == OTHER ? "OTHER" : s == SHAPE ? choice[s][c].label : s == STEPS ? "STEPS" : "SOFT");
    }
    return text;
}

static const char *page_label(void *data, int row)
{
    (void)data;
    return title[row];
}

static const char *page_value(void *data, int row)
{
    int c = chosen(open_row, row);
    (void)data;
    return c == MIXED ? "MIXED" : c == OTHER ? "OTHER" : choice[row][c].label;
}

static const char *note(void)
{
    int c = chosen(open_row, page.selected);
    return c == MIXED ? "NOT THE SAME IN ALL SYSTEMS" : c == OTHER ? "SET BY HAND" : choice[page.selected][c].note;
}

static void draw(const char *failed)
{
    char head[40];
    if (open_row < 0) {
        kit_page("GAME PICTURE");
        kit_list_draw(&list);
        kit_status(failed);
        kit_help("A OPEN  B BACK");
        return;
    }
    snprintf(head, sizeof(head), "PICTURE: %s", list_label(NULL, open_row));
    kit_page(head);
    kit_list_draw(&page);
    kit_status(*failed ? failed : note());
    kit_help("A CHANGE  Y RESET  B BACK");
}

static const char *change(int step)
{
    int s = page.selected, count = 0, value[SETTINGS] = {-1, -1, -1};
    bool which[SETTINGS] = {false, false, false};
    if (step) {
        int c = chosen(open_row, s);
        while (count < 3 && choice[s][count].label)
            count++;
        which[s] = true;
        c = c >= OTHER ? 0 : (c + step + count) % count;
        value[s] = c ? c : -1;
    } else {
        which[SHAPE] = which[STEPS] = which[SOFT] = true;
    }
    return store(open_row, which, value) ? "" : "THE CARD COULD NOT BE WRITTEN";
}

int main(void)
{
    const char *games = getenv("BIRD_ROMS"), *cfg = getenv("BIRD_CONFIG"), *first = getenv("BIRD_CONFIG_USUAL");
    snprintf(folder_of, sizeof(folder_of), "%s", games ? games : "/storage/roms");
    snprintf(config, sizeof(config), "%s", cfg ? cfg : "/storage/.config/system/configs/system.cfg");
    snprintf(usual_config, sizeof(usual_config), "%s", first ? first : "/usr/config/system/configs/system.cfg");
    if (!strchr(config, '/') || !kit_open(0))
        return 1;
    for (int i = 0; i < ALL; i++)
        if (has_games(all[i].folder))
            shown[systems++] = i;
    if (!systems || !read_text(config, &now) || !read_text(usual_config, &usual)) {
        kit_message("GAME PICTURE", systems ? "The settings could not be read." : "There are no games on the card yet.");
        kit_close();
        return 0;
    }
    list = (struct kit_list){ .count = systems + 1, .label = list_label, .value = list_value };
    page = (struct kit_list){ .count = SETTINGS, .label = page_label, .value = page_value };
    draw("");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        bool side = open_row >= 0 && (e.code == KIT_LEFT || e.code == KIT_RIGHT);
        if (e.type == KIT_QUIT)
            break;
        if (e.type == KIT_PRESS && e.code == KIT_B) {
            if (open_row < 0)
                break;
            open_row = -1;
            draw("");
        } else if (e.type == KIT_PRESS && open_row < 0 && e.code == KIT_A) {
            open_row = list.selected;
            page.selected = 0;
            draw("");
        } else if (e.type == KIT_PRESS && open_row >= 0 && (side || e.code == KIT_A || e.code == KIT_Y)) {
            draw(change(e.code == KIT_Y ? 0 : e.code == KIT_LEFT ? -1 : 1));
        } else if (!side && kit_list_event(open_row < 0 ? &list : &page, e) && open_row >= 0) {
            kit_status(note());
        }
    }
    kit_close();
    return 0;
}
