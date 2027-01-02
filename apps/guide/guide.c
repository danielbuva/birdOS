/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Which guides belong to a game, reading them, and fetching one.
 * Text is drawn here. PDF, EPUB and pictures are drawn by bird-page, a program
 * of its own, started only for such a file. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bird-kit.h"
#include "../kit/bird-read.h"
#include "../kit/bird-write.h"
#include "../../tools/phone/bird-online.h"
#include "guide.h"
#include "guide-font.h"          /* made by build.sh from Spleen */
#include "../scraper/match.h"    /* a file name's title, as the scraper reads it */

#ifndef GUIDE_SHARE
#define GUIDE_SHARE "/usr/share/bird/guide"
#endif

#define PATH 1024
#define GUIDES 16
#define TEXT_MAX (8 << 20)

static const char *env(const char *name, const char *otherwise)
{
    const char *v = getenv(name);
    return v && *v ? v : otherwise;
}

static const char *media(void) { return env("BIRD_MEDIA", "/storage/media"); }
static const char *state_file(void) { return env("BIRD_GUIDE_STATE", "/storage/.config/bird-guide/places"); }

/* ---- which files are a game's guide ---- */

struct game {
    char folder[PATH], stem[256], system[64], key[MATCH_KEY];
};

static bool title_key(char *key, const char *name, int length)
{
    struct words w;
    if (!match_words(&w, name, length, 0) || !w.count)
        return false;
    match_key(key, &w);
    return true;
}

static bool game_of(struct game *g, const char *path)
{
    const char *slash = strrchr(path, '/'), *name = slash ? slash + 1 : path;
    const char *dot = strrchr(name, '.');
    size_t stem = dot && dot != name ? (size_t)(dot - name) : strlen(name);
    if (!stem || stem >= sizeof(g->stem) || strlen(path) >= PATH)
        return false;
    memcpy(g->stem, name, stem);
    g->stem[stem] = 0;
    snprintf(g->folder, sizeof(g->folder), "%.*s", slash ? (int)(slash - path) : 1, slash ? path : ".");
    const char *up = strrchr(g->folder, '/');
    snprintf(g->system, sizeof(g->system), "%s", up ? up + 1 : "");
    if (!title_key(g->key, g->stem, (int)stem))
        snprintf(g->key, sizeof(g->key), "%.*s", (int)sizeof(g->key) - 1, g->stem);
    return true;
}

static bool is_picture(const char *name)
{
    const char *dot = strrchr(name, '.');
    return dot && (!strcasecmp(dot, ".png") || !strcasecmp(dot, ".jpg") || !strcasecmp(dot, ".jpeg"));
}

static bool is_text(const char *name)
{
    const char *dot = strrchr(name, '.');
    return dot && (!strcasecmp(dot, ".txt") || !strcasecmp(dot, ".md"));
}

/* A build without the page drawer offers no file it couldn't show. */
static bool can_draw(void)
{
    char name[PATH];
    snprintf(name, sizeof(name), "%s/bird-page", env("BIRD_GUIDE_SHARE", GUIDE_SHARE));
    return !access(env("BIRD_PAGE", name), X_OK);
}

/* The menu only asks whether a guide exists. The reader needs all the
 * choices. Check for the optional page drawer at most once per search. */
struct found { int count, limit, drawer; char (*path)[PATH]; };

static bool is_guide(struct found *f, const char *name)
{
    const char *dot = strrchr(name, '.');
    if (is_text(name))
        return true;
    if (!is_picture(name) && (!dot || (strcasecmp(dot, ".pdf") && strcasecmp(dot, ".epub"))))
        return false;
    if (f->drawer < 0)
        f->drawer = can_draw();
    return f->drawer;
}

static void add(struct found *f, const char *path)
{
    if (!f->path) {
        f->count = 1;
        return;
    }
    for (int i = 0; i < f->count; i++)
        if (!strcmp(f->path[i], path))
            return;
    snprintf(f->path[f->count++], PATH, "%s", path);
}

static void search_folder(struct found *f, const char *folder, const struct game *g)
{
    DIR *dir = opendir(folder);
    if (!dir)
        return;
    struct dirent *e;
    size_t folder_length = strlen(folder);
    while (f->count < f->limit && (e = readdir(dir))) {
        const char *name = e->d_name;
        if (name[0] == '.')
            continue;
        size_t name_length = strlen(name);
        char path[PATH], key[MATCH_KEY];
        /* Apply the same path bound before checking type/title, but only
         * construct a path when stat or a retained match actually needs it. */
        if (folder_length + 1 + name_length >= sizeof(path))
            continue;
        bool path_ready = e->d_type == DT_UNKNOWN;
        struct stat st;
        if (path_ready)
            snprintf(path, sizeof(path), "%s/%s", folder, name);
        bool directory = e->d_type == DT_DIR || (path_ready && !stat(path, &st) && S_ISDIR(st.st_mode));
        if (!directory && !is_guide(f, name))
            continue;
        const char *dot = directory ? NULL : strrchr(name, '.');
        if (!title_key(key, name, dot ? (int)(dot - name) : (int)name_length) || strcmp(key, g->key))
            continue;
        if (!f->path) {
            add(f, "");
            continue;
        }
        if (!path_ready)
            snprintf(path, sizeof(path), "%s/%s", folder, name);
        add(f, path);
    }
    closedir(dir);
}

static int by_path(const void *a, const void *b) { return strcasecmp(a, b); }

static void guides_of(struct found *f, const struct game *g)
{
    /* Beside the game, under its own name, as ROCKNIX does it. */
    static const char *const beside[] = {"txt", "pdf", "epub", "md"};
    char path[PATH];
    f->count = 0;
    f->limit = f->path ? GUIDES : 1;
    f->drawer = -1;
    for (unsigned i = 0; i < 4 && f->count < f->limit; i++)
        if (snprintf(path, sizeof(path), "%s/%s.%s", g->folder, g->stem, beside[i]) < (int)sizeof(path) &&
            !access(path, R_OK) && is_guide(f, path))
            add(f, path);
    if (f->count == f->limit)
        return;
    int first = f->count;
    snprintf(path, sizeof(path), "%s/READ/Guides", media());
    search_folder(f, path, g);
    if (f->count < f->limit && snprintf(path, sizeof(path), "%s/READ/Guides/%s", media(), g->system) < (int)sizeof(path))
        search_folder(f, path, g);
    if (f->count > first + 1)
        qsort(f->path + first, (size_t)(f->count - first), PATH, by_path);
}

bool guide_has(const char *path)
{
    struct game g;
    struct found f = {0};
    if (!game_of(&g, path))
        return false;
    guides_of(&f, &g);
    return f.count > 0;
}

/* ---- places: which guide a game had open, and where in each guide ---- */

struct place { long long at; int size; };
#define PLACES_MOST (4 << 20)   /* 400 lines are under 1 MB */

/* One line a fact, newest last: "G game guide" and "P guide at size". */
static void remember(char kind, const char *key, const char *value)
{
    const char *file = state_file();
    char temp[PATH], line[2 * PATH + 64], folder[PATH];
    snprintf(folder, sizeof(folder), "%s", file);
    char *slash = strrchr(folder, '/');
    if (slash) {
        *slash = 0;
        mkdir(folder, 0700);
    }
    if (snprintf(temp, sizeof(temp), "%s.new", file) >= (int)sizeof(temp))
        return;
    /* Older places that can't be read are not replaced by this one. */
    FILE *in = bird_read(file);
    if (!in && errno != ENOENT)
        return;
    FILE *out = bird_create(temp);
    if (!out) {
        if (in)
            fclose(in);
        return;
    }
    size_t length = strlen(key);
    int lines = 0, skip = 0;
    bool ok = true;
    if (in) {
        struct bird_lines all = { in, PLACES_MOST, false }, again = all;
        while (bird_line(&all, line, sizeof(line)))
            lines++;
        ok = !ferror(in);
        rewind(in);
        skip = lines > 400 ? lines - 400 : 0;
        while (bird_line(&again, line, sizeof(line))) {
            if (skip-- > 0)
                continue;
            if (line[0] == kind && line[1] == '\t' && !strncmp(line + 2, key, length) && line[2 + length] == '\t')
                continue;
            fprintf(out, "%s\n", line);
        }
        ok = ok && !ferror(in) && (!again.damaged || bird_keep_damaged(file));
        fclose(in);
    }
    fprintf(out, "%c\t%s\t%s\n", kind, key, value);
    ok = ok && !fflush(out) && !ferror(out) && !fdatasync(fileno(out));
    ok = !fclose(out) && ok;
    if (ok)
        rename(temp, file);
    else
        unlink(temp);
}

static bool recall(char kind, const char *key, char *value, size_t size)
{
    FILE *in = bird_read(state_file());
    if (!in)
        return false;
    char line[2 * PATH + 64];
    struct bird_lines all = { in, PLACES_MOST, false };
    size_t length = strlen(key);
    bool found = false;
    while (bird_line(&all, line, sizeof(line)))
        if (line[0] == kind && line[1] == '\t' && !strncmp(line + 2, key, length) && line[2 + length] == '\t') {
            snprintf(value, size, "%s", line + 3 + length);
            found = true;
        }
    fclose(in);
    return found;
}

static struct place place_of(const char *guide)
{
    struct place p = {0, -1};
    char value[64];
    if (recall('P', guide, value, sizeof(value)) &&
        (sscanf(value, "%lld\t%d", &p.at, &p.size) < 1 || p.at < 0 || p.at / 100000 > INT32_MAX))
        p = (struct place){0, -1};
    return p;
}

static void keep_place(const char *guide, long long at, int size)
{
    char value[64];
    snprintf(value, sizeof(value), "%lld\t%d", at, size);
    remember('P', guide, value);
}

/* ---- what both readers do with buttons ---- */

enum action { NOTHING, SAVE, UP, DOWN, LEFT, RIGHT, SMALLER, BIGGER, BACKWARD, FORWARD, CONTENTS, SEARCH, NEXT,
              OTHER, LEAVE_MENU, LEAVE_GAME };

/* Menu counts when it was pressed here: the chord that opened the guide is
 * still held, and letting it go must not close it again. */
static bool menu_down;
static bool leaving;            /* asked for the game while a list was up */
static const char reader_help[] = "X CONTENTS  Y SEARCH";

static enum action next_action(bool unsaved)
{
    if (leaving)
        return leaving = false, LEAVE_GAME;
    struct kit_event e = kit_wait(unsaved ? 600 : -1);
    if (e.type == KIT_TIME)
        return unsaved ? SAVE : NOTHING;
    if (e.type == KIT_QUIT)
        return LEAVE_GAME;
    if (e.type == KIT_RELEASE && e.code == KIT_MENU && menu_down)
        return menu_down = false, LEAVE_GAME;
    if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
        return NOTHING;
    switch (e.code) {
    case KIT_UP: case KIT_STICK_UP: return UP;
    case KIT_DOWN: case KIT_STICK_DOWN: return DOWN;
    case KIT_LEFT: case KIT_STICK_LEFT: return LEFT;
    case KIT_RIGHT: case KIT_STICK_RIGHT: return RIGHT;
    }
    if (e.type != KIT_PRESS)
        return NOTHING;
    switch (e.code) {
    case KIT_MENU: menu_down = true; return NOTHING;
    case KIT_A: return DOWN;
    case KIT_B: return LEAVE_MENU;
    case KIT_X: return CONTENTS;
    case KIT_Y: return kit_held(KIT_MENU) ? LEAVE_GAME : SEARCH;
    case KIT_SELECT: return NEXT;
    case KIT_START: return OTHER;
    case KIT_L1: return SMALLER;
    case KIT_R1: return BIGGER;
    case KIT_L2: return BACKWARD;
    case KIT_R2: return FORWARD;
    }
    return NOTHING;
}

/* ---- text ---- */

#define PAPER KIT_BACK
#define INK KIT_TEXT

struct line { int at, length; };

struct text {
    char *data;
    int size;
    struct line *line;
    int lines, room, columns, rows, big, top;
    int *head;      /* lines that are a section's name: "== Name ==" */
    int heads, head_room;
};

/* One character, UTF-8 or else the byte itself (old guides are Latin-1). */
static unsigned next_char(const unsigned char *s, int left, int *used)
{
    unsigned c = s[0];
    int more = c >= 0xf0 && c < 0xf5 ? 3 : c >= 0xe0 ? (c < 0xf0 ? 2 : 0) : c >= 0xc2 ? 1 : 0;
    *used = 1;
    if (!more || more >= left)
        return c;
    unsigned v = c & (0x3f >> more);
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80)
            return c;
        v = v << 6 | (s[i] & 0x3f);
    }
    *used = more + 1;
    return v;
}

/* Once a line is wider than 100 columns its exact width does not matter. */
static int columns_in(const char *s, int length)
{
    int n = 0, used;
    for (int i = 0; i < length && n <= 100; i += used, n++)
        next_char((const unsigned char *)s + i, length - i, &used);
    return n;
}

/* Guides are drawn for 80 columns, and their maps and tables need them. Prose
 * without line breaks, as ours is, reads best large. */
static int fitting_size(const struct text *t)
{
    int narrow = 0, wide = 0, all = 0;
    for (int i = 0, start = 0; i <= t->size; i++)
        if (i == t->size || t->data[i] == '\n') {
            int n = columns_in(t->data + start, i - start);
            start = i + 1;
            if (!n)
                continue;
            all++;
            narrow += n <= (KIT_W - 16) / 12;
            wide += n > 100;
        }
    return !all || narrow * 100 >= all * 95 || wide * 20 >= all;
}

/* An 80-column map fits edge to edge in the small font on the SP. */
static inline int text_margin(int big)
{
    return KIT_W == 640 && !big ? 0 : 8;
}

static bool wrap(struct text *t, int big)
{
    t->big = big;
    t->columns = (KIT_W - 2 * text_margin(big)) / (big ? 12 : 8);
    t->rows = (KIT_H - 28) / (big ? 24 : 16);
    t->lines = t->heads = 0;
    for (int start = 0; start <= t->size;) {
        int end = start;
        while (end < t->size && t->data[end] != '\n')
            end++;
        bool head = end - start > 6 && !memcmp(t->data + start, "== ", 3) && !memcmp(t->data + end - 3, " ==", 3);
        int at = start;
        do {
            int i = at, used, column = 0, space = -1;
            while (i < end && column < t->columns) {
                next_char((const unsigned char *)t->data + i, end - i, &used);
                if (t->data[i] == ' ')
                    space = i;
                i += used;
                column++;
            }
            int cut = i;
            if (i < end && t->data[i] != ' ' && space > at + (i - at) / 2)
                cut = space;
            if (t->lines == t->room) {
                int room = t->room ? t->room * 2 : 1024;
                if (room > t->size + 1)
                    room = t->size + 1;
                struct line *lines = realloc(t->line, (size_t)room * sizeof(*lines));
                if (!lines)
                    return false;
                t->room = room;
                t->line = lines;
            }
            if (head && at == start) {
                if (t->heads == t->head_room) {
                    int room = t->head_room ? t->head_room * 2 : 64;
                    int *heads = realloc(t->head, (size_t)room * sizeof(*heads));
                    if (!heads)
                        return false;
                    t->head_room = room;
                    t->head = heads;
                }
                t->head[t->heads++] = t->lines;
            }
            t->line[t->lines++] = (struct line){at, cut - at};
            at = cut;
            while (at < end && at > start && t->data[at] == ' ')
                at++;
        } while (at < end);
        start = end + 1;
    }
    return true;
}

static bool load_text(struct text *t, const char *path)
{
    memset(t, 0, sizeof(*t));
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return false;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size < 0) {
        close(fd);
        return false;
    }
    int size = st.st_size > TEXT_MAX ? TEXT_MAX : (int)st.st_size;
    char *data = malloc((size_t)size + 1);
    if (!data) {
        close(fd);
        return false;
    }
    for (int at = 0; at < size;) {
        ssize_t got = read(fd, data + at, (size_t)(size - at));
        if (got < 0 && errno == EINTR)
            continue;
        if (got <= 0) {
            close(fd);
            free(data);
            return false;
        }
        at += (int)got;
    }
    close(fd);

    /* Strip control bytes in place. A tab that needs more than one space
     * leaves its width (2 to 8) in a byte no other character can occupy.
     * Expand from the end only when the file actually needs extra room. */
    int n = 0, column = 0, extra = 0;
    int i = size >= 3 && !memcmp(data, "\xef\xbb\xbf", 3) ? 3 : 0;
    for (; i < size; i++) {
        unsigned char c = (unsigned char)data[i];
        if (c == '\t') {
            int width = 8 - column % 8;
            data[n++] = width == 1 ? ' ' : (char)width;
            column += width;
            extra += width - 1;
        } else if (c == '\n') {
            data[n++] = '\n';
            column = 0;
        } else if (c >= 32) {
            data[n++] = (char)c;
            column += (c & 0xc0) != 0x80;
        }
    }
    while (n && data[n - 1] == '\n')
        n--;
    if (extra) {
        char *more = realloc(data, (size_t)(n + extra) + 1);
        if (!more) {
            free(data);
            return false;
        }
        data = more;
        int to = n + extra;
        for (int from = n; to > from;) {
            unsigned char c = (unsigned char)data[--from];
            if (c <= 8) {
                to -= c;
                memset(data + to, ' ', c);
            } else
                data[--to] = (char)c;
        }
    }
    t->size = n + extra;
    t->data = data;
    data[t->size] = 0;
    return true;
}

static void free_text(struct text *t)
{
    free(t->data);
    free(t->line);
    free(t->head);
}

static int line_at(const struct text *t, long long offset)
{
    int low = 0, high = t->lines - 1;
    while (low < high) {
        int middle = (low + high + 1) / 2;
        if (t->line[middle].at <= offset)
            low = middle;
        else
            high = middle - 1;
    }
    return low;
}

#ifdef KIT_FIRST_PICTURE_PIXELS
static uint64_t guide_text_first_picture_direct_pixels;
#endif

static void glyph(uint32_t *to, int big, unsigned c, uint32_t color)
{
    const uint16_t *codes = big ? code_12x24 : code_8x16;
    int count = (int)(big ? sizeof(code_12x24) : sizeof(code_8x16)) / 2;
    int at = c >= 32 && c < 127 ? (int)c - 32 : -1;
    for (int low = 0, high = count - 1; at < 0 && low <= high;) {
        int middle = (low + high) / 2;
        if (codes[middle] == c)
            at = middle;
        else if (codes[middle] < c)
            low = middle + 1;
        else
            high = middle - 1;
    }
    if (at < 0)
        at = '?' - 32;
    int width = big ? 12 : 8, height = big ? 24 : 16, first = big ? 15 : 7;
    for (int row = 0; row < height; row++, to += KIT_W) {
        unsigned bits = big ? glyph_12x24[at][row] : glyph_8x16[at][row];
        for (int column = 0; column < width; column++)
            if (bits & 1u << (first - column)) {
                to[column] = color;
#ifdef KIT_FIRST_PICTURE_PIXELS
                guide_text_first_picture_direct_pixels++;
#endif
            }
    }
}

static const char *name_of(const char *path)
{
    const char *slash = strrchr(path, '/');
    return slash ? slash + 1 : path;
}

static void status(const char *path, int percent, const char *note)
{
    char right[64];
    snprintf(right, sizeof(right), "%s  %d%%", note, percent);
    kit_fill(0, KIT_H - 24, KIT_W, 24, KIT_BAR);
    int hint_room = kit_hint_width(right) + 16;
    if (hint_room < KIT_W / 2) hint_room = KIT_W / 2;
    if (hint_room > KIT_W - 16) hint_room = KIT_W - 16;
    kit_hint_center(KIT_W - hint_room, hint_room, KIT_H - 19, KIT_BAR_TEXT, KIT_BAR, right);
    kit_text_cut(8, KIT_H - 19, KIT_W - hint_room - 16, 2, KIT_BAR_TEXT, name_of(path));
}

static void draw_text(const struct text *t, const char *path, const char *find, const char *note)
{
    int width = t->big ? 12 : 8, height = t->big ? 24 : 16;
    int margin = text_margin(t->big);
    size_t length = find ? strlen(find) : 0;
    /* wrap() keeps all text above the opaque status footer. The paper
     * fill already marks the entire text area, including direct glyphs. */
    kit_fill(0, 0, KIT_W, KIT_H - 24, PAPER);
    for (int row = 0; row < t->rows && t->top + row < t->lines; row++) {
        struct line l = t->line[t->top + row];
        if (!l.length)
            continue;
        int y = 2 + row * height;
        uint32_t *pixels = kit_rows(y, height);
        if (!pixels)
            break;
        const char *s = t->data + l.at;
        bool head = l.length > 6 && !memcmp(s, "== ", 3);
        for (int i = 0, column = 0, used, marked = 0; i < l.length && column < t->columns; i += used, column++) {
            unsigned c = next_char((const unsigned char *)s + i, l.length - i, &used);
            if (length && !strncasecmp(s + i, find, length))
                marked = i + (int)length;
            uint32_t *cell = pixels + margin + column * width;
            if (i < marked) {
#ifdef KIT_FIRST_PICTURE_PIXELS
                guide_text_first_picture_direct_pixels += (uint64_t)width * height;
#endif
                for (int h = 0; h < height; h++)
                    for (int w = 0; w < width; w++)
                        cell[h * KIT_W + w] = KIT_ACTIVE;
            }
            if (c != ' ')
                glyph(cell, t->big, c, i < marked ? PAPER : head ? KIT_ACTIVE : INK);
        }
    }
    int last = t->lines - t->rows;
    status(path, last > 0 ? (t->top * 100 + last / 2) / last : 100, note);
}

static void clamp(struct text *t)
{
    if (t->top > t->lines - t->rows)
        t->top = t->lines - t->rows;
    if (t->top < 0)
        t->top = 0;
}

/* The next line from `from` on that holds the words, around the end. -1: none. */
static int find_line(const struct text *t, const char *find, int from)
{
    size_t length = strlen(find);
    for (int n = 0; n < t->lines; n++) {
        int i = (from + n) % t->lines;
        const char *s = t->data + t->line[i].at;
        for (int at = 0; at < t->line[i].length; at++)
            if (!strncasecmp(s + at, find, length))
                return i;
    }
    return -1;
}

static const char *section_name(void *data, int row)
{
    static char name[96];
    const struct text *t = data;
    struct line l = t->line[t->head[row]];
    int n = l.length > 6 ? l.length - 6 : l.length;
    const char *text = t->data + l.at + 3;
    size_t length = strnlen(text, (size_t)(n > 90 ? 90 : n));
    memcpy(name, text, length);
    name[length] = 0;
    return name;
}

static const char *percent_name(void *data, int row)
{
    static const char *const names[] = {
        "0%", "10%", "20%", "30%", "40%", "50%",
        "60%", "70%", "80%", "90%", "100%"
    };
    (void)data;
    return names[row];
}

/* A list over the whole screen. -1: B. */
static int pick(const char *title, int count, int selected, const char *(*label)(void *, int), void *data)
{
    struct kit_list list = {.count = count, .selected = selected, .label = label, .data = data, .scale = 2};
    kit_page(title);
    kit_help("A OPEN   B BACK");
    kit_list_draw(&list);
    for (;;) {
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_PRESS && e.code == KIT_MENU)
            menu_down = true;
        if (e.type == KIT_QUIT || (e.type == KIT_RELEASE && e.code == KIT_MENU && menu_down) ||
            (e.type == KIT_PRESS && e.code == KIT_Y && kit_held(KIT_MENU))) {
            leaving = true;
            menu_down = false;
            return -1;
        }
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return -1;
        if (kit_list_event(&list, e))
            continue;
        if (e.type == KIT_PRESS && e.code == KIT_A)
            return list.selected;
    }
}

static void contents(struct text *t)
{
    if (t->heads) {
        int here = 0;
        while (here + 1 < t->heads && t->head[here + 1] <= t->top)
            here++;
        int row = pick("Contents", t->heads, here, section_name, t);
        if (row >= 0)
            t->top = t->head[row];
    } else {
        int last = t->lines > t->rows ? t->lines - t->rows : 0;
        int row = pick("Jump to", 11, last ? t->top * 10 / last : 0, percent_name, NULL);
        if (row >= 0)
            t->top = (int)((long long)last * row / 10);
    }
}

/* Returns GUIDE_TO_*, or -1 for "another guide". */
static int read_text(const char *path)
{
    static char find[64];
    struct text t;
    if (!load_text(&t, path))
        goto failed;
    struct place p = place_of(path);
    if (!wrap(&t, p.size == 0 || p.size == 1 ? p.size : fitting_size(&t)))
        goto failed;
    t.top = line_at(&t, p.at);
    bool unsaved = false, marking = false, redraw = true;
    const char *note = reader_help;
    int result;
    for (;;) {
        clamp(&t);
        if (redraw)
            draw_text(&t, path, marking ? find : NULL, note);
        enum action a = next_action(unsaved);
        int old = t.top;
        /* A release or a saved place can clear a search hint. Otherwise
         * the reader is still looking at the same picture. */
        redraw = note != reader_help || (a != NOTHING && a != SAVE);
        note = reader_help;
        if (a == LEAVE_MENU || a == LEAVE_GAME || a == OTHER) {
            result = a == OTHER ? -1 : a == LEAVE_GAME ? GUIDE_TO_GAME : GUIDE_TO_MENU;
            break;
        }
        switch (a) {
        case SAVE:
            keep_place(path, t.line[t.top].at, t.big);
            unsaved = false;
            continue;
        case UP: t.top--; break;
        case DOWN: t.top++; break;
        case LEFT: t.top -= t.rows - 1; break;
        case RIGHT: t.top += t.rows - 1; break;
        case SMALLER:
        case BIGGER: {
            int at = t.line[t.top].at;
            if (!wrap(&t, a == BIGGER))
                goto failed;
            t.top = line_at(&t, at);
            unsaved = true;
            continue;
        }
        case BACKWARD:
        case FORWARD:
            if (!t.heads)
                t.top += (a == FORWARD ? 1 : -1) * (t.lines / 10 + 1);
            for (int i = 0; i < t.heads; i++) {
                int h = a == FORWARD ? t.head[i] : t.head[t.heads - 1 - i];
                if (a == FORWARD ? h > t.top : h < t.top) {
                    t.top = h;
                    break;
                }
            }
            break;
        case CONTENTS: contents(&t); break;
        case SEARCH:
        case NEXT: {
            if ((a == SEARCH || !*find) && !kit_ask("Search", "Search this guide", find, sizeof(find), 0))
                break;
            if (!*find)
                break;
            int hit = find_line(&t, find, (t.top + 1) % t.lines);
            marking = hit >= 0;
            if (hit >= 0)
                t.top = hit;
            note = hit >= 0 ? "SELECT NEXT" : "NOT FOUND";
            break;
        }
        default: break;
        }
        clamp(&t);
        unsaved |= t.top != old;
    }
    clamp(&t);
    keep_place(path, t.lines ? t.line[t.top].at : 0, t.big);
    free_text(&t);
    return result;
failed:
    free_text(&t);
    kit_message("Guide", "This file can't be read.");
    return GUIDE_TO_MENU;
}

#include "guide-pages.h"
#include "guide-find.h"

/* ---- opening ---- */

static const char *found_name(void *data, int row) { return name_of(((struct found *)data)->path[row]); }
static const char *other_name(void *data, int row)
{
    struct found *f = data;
    return row < f->count ? name_of(f->path[row]) : "Download a guide...";
}

int guide_open(const char *path)
{
    static char paths[GUIDES][PATH];
    struct found f = {.path = paths};
    struct game g;
    char chosen[PATH] = "";
    if (!game_of(&g, path))
        return GUIDE_TO_MENU;
    menu_down = leaving = false;
    guides_of(&f, &g);
    if (!f.count)
        return guide_find(path);
    recall('G', path, chosen, sizeof(chosen));
    int which = -1;
    for (int i = 0; i < f.count; i++)
        if (!strcmp(f.path[i], chosen))
            which = i;
    for (;;) {
        if (which < 0 && f.count > 1)
            which = pick("Guides", f.count, 0, found_name, &f);
        else if (which < 0)
            which = 0;
        if (which < 0)
            return leaving ? GUIDE_TO_GAME : GUIDE_TO_MENU;
        if (strcmp(chosen, f.path[which])) {
            snprintf(chosen, sizeof(chosen), "%s", f.path[which]);
            remember('G', path, chosen);
        }
        int result = is_text(chosen) ? read_text(chosen) : read_pages(chosen);
        if (result >= 0)
            return result;
        /* START: another one, or fetch one */
        int row = pick("Guides", f.count + 1, which, other_name, &f);
        if (leaving)
            return GUIDE_TO_GAME;
        if (row == f.count)
            return guide_find(path);
        if (row >= 0)
            which = row;
    }
}
