/* SPDX-License-Identifier: GPL-2.0-or-later
 * Shape, size and sharpness of the picture for each system, and a frame and a
 * screen effect for all games, a system or one game (README.md). The first three
 * are lines of system.cfg that every game start already reads. The other two are
 * a file of their own that RetroArch reads (docs/PICTURE_FRAMES.md). */
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
#include "../kit/bird-kit.h"

/* Folder of the games, and the name of the system in system.cfg. The same as
 * rocknix_tuple() in run-content.sh for what plays in RetroArch; the test compares. */
static const struct { const char *folder, *name; } all[] = {
    {"32X", "sega32x"}, {"A2600", "atari2600"}, {"A5200", "atari5200"}, {"A7800", "atari7800"},
    {"AMIGA", "amiga"}, {"ARDUBOY", "arduboy"}, {"ATARI800", "atari800"}, {"ATARIST", "atarist"},
    {"ATOMISWAVE", "atomiswave"}, {"C64", "c64"}, {"CAVESTORY", "cavestory"}, {"SCUMMVM", "scummvm"}, {"EASYRPG", "easyrpg"},
    {"PC88", "pc88"}, {"PC98", "pc98"}, {"X1", "x1"}, {"VIC20", "vic20"}, {"PLUS4", "plus4"}, {"C128", "c128"}, {"PET", "pet"}, {"3DO", "3do"}, {"J2ME", "j2me"}, 
    {"WOLF", "wolf"}, {"OUTRUN", "outrun"}, {"ONSCRIPTER", "onscripter"}, {"APPLE2", "apple2"}, {"DAPHNE", "daphne"}, {"CHANNELF", "channelf"}, {"CHIP8", "chip8"}, {"COLECO", "colecovision"}, {"CPC", "amstradcpc"},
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
/* The rows of a system's page after those: the two looks, then one game. */
enum { FRAME = SETTINGS, EFFECT, ONE_GAME, ROWS };
static const char *const key[SETTINGS] = {"ratio", "integerscale", "smooth"};
static const char *const title[ROWS] = {"ASPECT RATIO", "INTEGER SCALING", "SMOOTHING", "BEZEL", "SCREEN EFFECT", "PER GAME"};
/* As bird-frame.h reads them. */
#define LOOKS 2
static const struct look { const char *word, *label, *note; } looks[LOOKS][4] = {
    {{"off", "OFF", "BLACK BORDERS"}, {"slate", "SLATE", "A DARK GRAY BEZEL"},
     {"shell", "SHELL", "A BEZEL IN THE CONSOLE'S COLOR"}, {"glow", "GLOW", "A SOFT GLOW AROUND THE PICTURE"}},
    {{"off", "OFF", "NO EFFECT ON THE PICTURE"}, {"scanlines", "SCANLINES", "ADDS DARK LINES. USES INTEGER SCALING"},
     {"grid", "LCD GRID", "LIKE A HANDHELD SCREEN. USES INTEGER SCALING"}, {NULL, NULL, NULL}},
};
/* What a row can say. The first is the usual one, whatever the file calls it. */
static const struct choice { const char *label, *value, *note; } choice[SETTINGS][3] = {
    {{"ORIGINAL", NULL, "THE CONSOLE'S ORIGINAL ASPECT RATIO"},
     {"FILL", "full", "STRETCHED TO FILL THE SCREEN"},
     {"SQUARE", "squarepixel", "SQUARE PIXELS"}},
    {{"OFF", "0", "AS LARGE AS THE SCREEN ALLOWS"},
     {"ON", "1", "ALL PIXELS THE SAME SIZE, OFTEN WITH A BORDER"}, {NULL, NULL, NULL}},
    {{"OFF", "0", "SHARP PIXELS"}, {"ON", "1", "SMOOTHED PIXELS"}, {NULL, NULL, NULL}},
};
#define OTHER 3 /* set by hand to something this app doesn't offer */
#define MIXED 4

struct text { char *data; char common[SETTINGS][32]; };
static char config[512], usual_config[512], folder_of[512];
static struct text now, usual;
static int shown[ALL], systems; /* those with games */
static int open_row = -1;       /* row of the open system; 0: all of them */
static struct kit_list list, page, games_list, game_page;
static char look_file[512];
static struct text look;
static char **games;            /* of the open system */
static int game_count;
static enum { SYSTEMS, PAGE, GAMES, GAME } at = SYSTEMS;

static bool read_text(const char *path, struct text *text, bool optional)
{
    struct stat st;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    char *data = NULL;
    size_t have = 0;
    if (fd < 0)
        return optional && errno == ENOENT;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size < 1 << 20 && (data = malloc(st.st_size + 1)))
        while (have < (size_t)st.st_size) {
            ssize_t n = read(fd, data + have, st.st_size - have);
            if (n <= 0)
                break;
            have += n;
        }
    close(fd);
    if (!data || have != (size_t)st.st_size) {
        free(data);
        return false;
    }
    data[have] = 0;
    /* A block that never reached the card reads as zeros. The line it cut ends there. */
    if (memchr(data, 0, have)) {
        size_t kept = 0;
        for (size_t i = 0; i < have; i++)
            if (data[i] || (kept && data[kept - 1] != '\n'))
                data[kept++] = data[i] ? data[i] : '\n';
        data[kept] = 0;
    }
    free(text->data);
    *text = (struct text){ .data = data };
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
static const char *value_of(struct text *text, int system, int setting, char value[32])
{
    static const char *const before[] = {"system.", "", "global."};
    char name[64];
    size_t length;
    snprintf(name, sizeof(name), "%s.%s", all[system].name, key[setting]);
    const char *found = line_of(text, name, &length);
    if (found && length) {
        snprintf(value, 32, "%.*s", (int)length, found);
        return value;
    }
    /* Every system falls back to the same three keys until this file changes. */
    char *common = text->common[setting];
    if (!*common) {
        for (int i = 0; i < 3; i++) {
            snprintf(name, sizeof(name), "%s%s", before[i], key[setting]);
            found = line_of(text, name, &length);
            if (found && length) {
                snprintf(common, 32, "%.*s", (int)length, found);
                return common;
            }
        }
        strcpy(common, setting == SHAPE ? "core" : "0");
    }
    return common;
}

static int chosen_for(int system, int setting)
{
    char local[32], first[32];
    const char *value = value_of(&now, system, setting, local);
    if (setting == SHAPE && (!strcmp(value, "core") || !strcmp(value, value_of(&usual, system, setting, first))))
        return 0;
    if (!strcmp(value, "false") || !strcmp(value, "none"))
        value = "0";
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
    /* A volume change can be writing. A stuck writer must not trap the screen. */
    int64_t until = kit_now() + 2000;
    while (flock(dir, LOCK_EX | LOCK_NB)) {
        if ((errno != EWOULDBLOCK && errno != EINTR) || kit_now() >= until)
            goto out;
        usleep(25000);
    }
    if (fstatat(dir, strrchr(config, '/') + 1, &st, AT_SYMLINK_NOFOLLOW) ||
        !read_text(config, &now, false))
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
    return read_text(config, &now, false) && ok;
}

/* ---- Frame and effect ---- */

/* "<frame> <effect> <scope>", "-" for what a wider line decides. */
static const char *look_scope(const char *line, size_t length, char words[LOOKS][16])
{
    const char *end = line + length;
    for (int i = 0; i < LOOKS; i++) {
        const char *space = memchr(line, ' ', end - line);
        if (!space || space - line >= 16)
            return NULL;
        memcpy(words[i], line, (size_t)(space - line));
        words[i][space - line] = 0;
        line = space + 1;
    }
    return line < end ? line : NULL;
}

/* -1: this scope says nothing about that half. */
static int look_of(const char *scope, int half)
{
    for (const char *p = look.data; p && *p;) {
        size_t length = strcspn(p, "\n");
        char words[LOOKS][16];
        const char *found = look_scope(p, length, words);
        if (found && strlen(scope) == length - (found - p) && !strncmp(found, scope, strlen(scope))) {
            for (int c = 0; c < 4 && looks[half][c].word; c++)
                if (!strcmp(words[half], looks[half][c].word))
                    return c;
            return -1;
        }
        p += length + (p[length] == '\n');
    }
    return -1;
}

/* choice < 0: as the wider one. Every game's line goes when it says off twice. */
static bool look_store(const char *scope, int half, int choice)
{
    int value[LOOKS] = {look_of(scope, 0), look_of(scope, 1)}, fd;
    char temp[560], folder[560];
    bool ok = true, keep;
    if (half < LOOKS)
        value[half] = choice;
    else
        value[0] = value[1] = -1;
    keep = !strcmp(scope, "*") ? value[0] > 0 || value[1] > 0 : value[0] >= 0 || value[1] >= 0;
    /* Nothing to say and nothing said: leave the file alone. */
    if (!keep && look_of(scope, 0) < 0 && look_of(scope, 1) < 0)
        return true;
    snprintf(temp, sizeof(temp), "%s.%d", look_file, (int)getpid());
    if ((fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644)) < 0)
        return false;
    for (const char *p = look.data; ok && p && *p;) {
        size_t length = strcspn(p, "\n");
        char words[LOOKS][16];
        const char *found = look_scope(p, length, words);
        if (!found || strlen(scope) != length - (found - p) || strncmp(found, scope, strlen(scope)))
            ok = write_all(fd, p, length) && write_all(fd, "\n", 1);
        p += length + (p[length] == '\n');
    }
    for (int i = 0; ok && keep && i < LOOKS; i++) {
        const char *word = value[i] < 0 ? "-" : looks[i][value[i]].word;
        ok = write_all(fd, word, strlen(word)) && write_all(fd, " ", 1);
    }
    if (ok && keep)
        ok = write_all(fd, scope, strlen(scope)) && write_all(fd, "\n", 1);
    ok = ok && !fsync(fd);
    ok &= !close(fd);
    if (!ok || rename(temp, look_file)) {
        unlink(temp);
        return false;
    }
    snprintf(folder, sizeof(folder), "%s", look_file);
    *strrchr(folder, '/') = 0;
    if ((fd = open(folder, O_RDONLY | O_DIRECTORY | O_CLOEXEC)) >= 0) {
        fsync(fd);
        close(fd);
    }
    return read_text(look_file, &look, false);
}

static const char *scope_of(int game)
{
    static char scope[600];
    if (!open_row)
        return "*";
    if (game < 0)
        return all[shown[open_row - 1]].folder;
    snprintf(scope, sizeof(scope), "%s/%s", all[shown[open_row - 1]].folder, games[game]);
    return scope;
}

/* What a row of a page says: the choice here, or whose it takes. */
static const char *look_label(int game, int half)
{
    int c = look_of(scope_of(game), half);
    if (c >= 0)
        return looks[half][c].label;
    return !open_row ? "OFF" : game < 0 ? "SAME AS ALL SYSTEMS" : "SAME AS SYSTEM";
}

/* step through: as the wider one (not for all games), then the looks. */
static const char *look_change(int game, int half, int step)
{
    int count = 0, lowest = open_row ? -1 : 0, c = look_of(scope_of(game), half);
    while (count < 4 && looks[half][count].word)
        count++;
    if (c < lowest)
        c = lowest;
    c = (c - lowest + step + count - lowest) % (count - lowest) + lowest;
    return look_store(scope_of(game), half, c) ? "" : "COULDN'T WRITE TO THE CARD";
}

static const char *look_note(int game, int half)
{
    int c = look_of(scope_of(game), half);
    if (c >= 0)
        return looks[half][c].note;
    return !open_row ? looks[half][0].note : game < 0 ? "USE THE ALL SYSTEMS SETTING" : "USE THE SYSTEM'S SETTING";
}

/* ---- The games of a system ---- */

static bool ends(const char *name, const char *end)
{
    size_t n = strlen(name), e = strlen(end);
    return n > e && !strcasecmp(name + n - e, end);
}

static int by_name(const void *a, const void *b)
{
    return strcasecmp(*(char *const *)a, *(char *const *)b);
}

static void free_games(void)
{
    while (game_count)
        free(games[--game_count]);
    free(games);
    games = NULL;
}

/* Files in the system's folder that can be a game. */
static void read_games(void)
{
    char path[600];
    bool cue = false;
    struct dirent *e;
    DIR *dir;
    size_t capacity = 0;
    snprintf(path, sizeof(path), "%s/%s", folder_of, all[shown[open_row - 1]].folder);
    if (!(dir = opendir(path)))
        return;
    while ((e = readdir(dir))) {
        bool skip = e->d_name[0] == '.' || e->d_type == DT_DIR || strchr(e->d_name, '\n');
        /* All sidecar extensions are one dot followed by a word. Find the
         * suffix once, not the end of the whole filename for every one. */
        const char *suffix = skip ? NULL : strrchr(e->d_name, '.');
        int initial = suffix ? tolower((unsigned char)suffix[1]) : 0;
        switch (initial) {
        case 's':
            skip = !strcasecmp(suffix, ".srm") || !strcasecmp(suffix, ".sav") || !strcasecmp(suffix, ".state");
            break;
        case 'a': skip = !strcasecmp(suffix, ".auto"); break;
        case 'p': skip = !strcasecmp(suffix, ".png"); break;
        case 'j': skip = !strcasecmp(suffix, ".jpg"); break;
        case 't': skip = !strcasecmp(suffix, ".txt"); break;
        case 'x': skip = !strcasecmp(suffix, ".xml"); break;
        case 'c': skip = !strcasecmp(suffix, ".cfg"); break;
        case 'b': skip = !strcasecmp(suffix, ".bak"); break;
        }
        if (skip)
            continue;
        if ((size_t)game_count == capacity) {
            capacity = capacity ? 2 * capacity : 64;
            games = realloc(games, capacity * sizeof(*games));
            if (!games)
                exit(1);
        }
        games[game_count] = strdup(e->d_name);
        if (!games[game_count])
            exit(1);
        game_count++;
        cue |= initial == 'c' && !strcasecmp(suffix, ".cue");
    }
    closedir(dir);
    /* A disc is its .cue, not its tracks. */
    for (int i = 0; cue && i < game_count;)
        if (ends(games[i], ".bin")) {
            free(games[i]);
            games[i] = games[--game_count];
        } else {
            i++;
        }
    if (game_count)
        qsort(games, game_count, sizeof(*games), by_name);
}

static bool has_games(int root, const char *folder)
{
    struct dirent *e;
    bool found = false;
    int fd = openat(root, folder, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd < 0)
        return false;
    DIR *dir = fdopendir(fd);
    if (!dir) {
        close(fd);
        return false;
    }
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
    for (int half = 0; half < LOOKS; half++) {
        int c = look_of(all[shown[row - 1]].folder, half);
        if (c >= 0)
            snprintf(text + strlen(text), sizeof(text) - strlen(text), "%s%s", *text ? ", " : "",
                     c ? looks[half][c].label : half ? "NO EFFECT" : "NO BEZEL");
    }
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
    (void)data;
    if (row == ONE_GAME)
        return NULL;
    if (row >= SETTINGS)
        return look_label(-1, row - SETTINGS);
    int c = chosen(open_row, row);
    return c == MIXED ? "MIXED" : c == OTHER ? "OTHER" : choice[row][c].label;
}

static const char *note(void)
{
    if (page.selected == ONE_GAME)
        return "A BEZEL OR EFFECT FOR ONE GAME";
    if (page.selected >= SETTINGS)
        return look_note(-1, page.selected - SETTINGS);
    int c = chosen(open_row, page.selected);
    return c == MIXED ? "DIFFERS BETWEEN SYSTEMS" : c == OTHER ? "CUSTOM" : choice[page.selected][c].note;
}

static const char *game_label(void *data, int row)
{
    (void)data;
    return games[row];
}

static const char *game_value(void *data, int row)
{
    static char text[40];
    const char *scope = scope_of(row);
    (void)data;
    text[0] = 0;
    for (int half = 0; half < LOOKS; half++) {
        int c = look_of(scope, half);
        if (c >= 0)
            snprintf(text + strlen(text), sizeof(text) - strlen(text), "%s%s", *text ? ", " : "",
                     c ? looks[half][c].label : half ? "NO EFFECT" : "NO BEZEL");
    }
    return text;
}

static const char *one_label(void *data, int row)
{
    (void)data;
    return title[FRAME + row];
}

static const char *one_value(void *data, int row)
{
    (void)data;
    return look_label(games_list.selected, row);
}

/* A translated value may be much longer than its English label. The
 * narrow renderer can keep both at ordinary proportions on two lines. */
__attribute__((unused)) static inline struct kit_list picture_options(void)
{
    struct kit_list options = { .count = open_row ? ROWS : ONE_GAME, .label = page_label, .value = page_value };
#if KIT_NARROW || KIT_TALL
    options.stack_long_value = true;
#endif
    return options;
}

__attribute__((unused)) static inline struct kit_list picture_game_options(void)
{
    struct kit_list options = { .count = LOOKS, .label = one_label, .value = one_value };
#if KIT_NARROW || KIT_TALL
    options.stack_long_value = true;
#endif
    return options;
}

static void draw(const char *failed)
{
    char head[80];
    if (at == SYSTEMS) {
        kit_page("GAME PICTURE");
        kit_list_draw(&list);
        if (*failed)
            kit_status(failed);
        kit_help("A OPEN  B BACK");
    } else if (at == PAGE) {
        snprintf(head, sizeof(head), kit_word("PICTURE: %s"), list_label(NULL, open_row));
        kit_page(head);
        kit_list_draw(&page);
        kit_status(*failed ? failed : note());
        kit_help(page.selected == ONE_GAME ? "A OPEN  B BACK" : "A CHANGE  Y RESET  B BACK");
    } else if (at == GAMES) {
        snprintf(head, sizeof(head), kit_word("PER GAME: %s"), list_label(NULL, open_row));
        kit_page(head);
        kit_list_draw(&games_list);
        kit_status(failed);
        kit_help("A OPEN  B BACK");
    } else {
        kit_page(games[games_list.selected]);
        kit_list_draw(&game_page);
        kit_status(*failed ? failed : look_note(games_list.selected, game_page.selected));
        kit_help("A CHANGE  Y RESET  B BACK");
    }
}

/* List movement already draws the changed rows (or the scrolled list).
 * Only the option note and its action hints depend on the selected row. */
static bool picture_move(struct kit_list *here, struct kit_event e)
{
    int previous = here->selected;
    if (!kit_list_event(here, e))
        return false;
    if (at == PAGE) {
        /* A movement clears any write error, even at the end of the list.
         * The buttons change only when entering or leaving the game list row. */
        kit_status(note());
        if ((previous == ONE_GAME) != (page.selected == ONE_GAME))
            kit_help(page.selected == ONE_GAME ? "A OPEN  B BACK" : "A CHANGE  Y RESET  B BACK");
    } else if (at == GAME) {
        kit_status(look_note(games_list.selected, game_page.selected));
    }
    return true;
}

static const char *change(int step)
{
    int s = page.selected, count = 0, value[SETTINGS] = {-1, -1, -1};
    bool which[SETTINGS] = {false, false, false};
    if (step && s >= SETTINGS)
        return look_change(-1, s - SETTINGS, step);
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
    bool ok = store(open_row, which, value);
    if (ok && !step)
        ok = look_store(scope_of(-1), LOOKS, -1);
    return ok ? "" : "COULDN'T WRITE TO THE CARD";
}

/* A press on a page or a list of the looks. False: leave the app. */
static bool press(struct kit_event e)
{
    bool side = e.code == KIT_LEFT || e.code == KIT_RIGHT, act = side || e.code == KIT_A;
    if (e.code == KIT_B) {
        if (at == SYSTEMS)
            return false;
        bool leaving_games = at == GAMES;
        at = at == GAME ? GAMES : at == GAMES ? PAGE : SYSTEMS;
        draw("");
        if (leaving_games) {
            kit_show();
            free_games();
        }
    } else if (at == SYSTEMS && e.code == KIT_A) {
        open_row = list.selected;
        /* All systems have no games of their own. */
#if KIT_NARROW || KIT_TALL
        page = picture_options();
#else
        /* The 720 build's program stays byte for byte. */
        page = (struct kit_list){ .count = open_row ? ROWS : ONE_GAME, .label = page_label, .value = page_value };
#endif
        at = PAGE;
        draw("");
    } else if (at == PAGE && page.selected == ONE_GAME && e.code == KIT_A) {
        read_games();
        games_list = (struct kit_list){ .count = game_count, .label = game_label, .value = game_value };
        at = GAMES;
        draw(game_count ? "" : "NO GAMES IN THIS FOLDER");
    } else if (at == PAGE && page.selected != ONE_GAME && (act || e.code == KIT_Y)) {
        draw(change(e.code == KIT_Y ? 0 : e.code == KIT_LEFT ? -1 : 1));
    } else if (at == GAMES && e.code == KIT_A && game_count) {
#if KIT_NARROW || KIT_TALL
        game_page = picture_game_options();
#else
        game_page = (struct kit_list){ .count = LOOKS, .label = one_label, .value = one_value };
#endif
        at = GAME;
        draw("");
    } else if (at == GAME && act) {
        draw(look_change(games_list.selected, game_page.selected, e.code == KIT_LEFT ? -1 : 1));
    } else if (at == GAME && e.code == KIT_Y) {
        draw(look_store(scope_of(games_list.selected), LOOKS, -1) ? "" : "COULDN'T WRITE TO THE CARD");
    }
    return true;
}

int main(void)
{
    const char *games = getenv("BIRD_ROMS"), *cfg = getenv("BIRD_CONFIG"), *first = getenv("BIRD_CONFIG_USUAL");
    snprintf(folder_of, sizeof(folder_of), "%s", games ? games : "/storage/roms");
    snprintf(config, sizeof(config), "%s", cfg ? cfg : "/storage/.config/system/configs/system.cfg");
    snprintf(usual_config, sizeof(usual_config), "%s", first ? first : "/usr/config/system/configs/system.cfg");
    const char *looks_at = getenv("BIRD_LOOK");
    snprintf(look_file, sizeof(look_file), "%s", looks_at ? looks_at : "/storage/bird-data/Bird/state/picture-look");
    if (!strchr(config, '/') || !strchr(look_file, '/') || !kit_open(0))
        return 1;
    /* Looking up a known folder needs search permission, not a directory listing. */
    int root = open(folder_of, O_PATH | O_DIRECTORY | O_CLOEXEC);
    if (root >= 0) {
        for (int i = 0; i < ALL; i++)
            if (has_games(root, all[i].folder))
                shown[systems++] = i;
        close(root);
    }
    if (!systems || !read_text(config, &now, false) || !read_text(usual_config, &usual, false) ||
        !read_text(look_file, &look, true)) {
        kit_message("GAME PICTURE", systems ? "The settings could not be read." : "There are no games on the card yet.");
        kit_close();
        return 0;
    }
    list = (struct kit_list){ .count = systems + 1, .label = list_label, .value = list_value };
#if KIT_NARROW || KIT_TALL
    list.stack_long_value = true;
#endif
    draw("");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        struct kit_list *here = at == SYSTEMS ? &list : at == PAGE ? &page : at == GAMES ? &games_list : &game_page;
        bool side = (at == PAGE || at == GAME) && (e.code == KIT_LEFT || e.code == KIT_RIGHT);
        if (e.type == KIT_QUIT)
            break;
        if (e.type == KIT_PRESS && (side || e.code == KIT_B || e.code == KIT_A || e.code == KIT_Y)) {
            if (!press(e))
                break;
        } else if (!side) {
            picture_move(here, e);
        }
    }
    kit_close();
    return 0;
}
