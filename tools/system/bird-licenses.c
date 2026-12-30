// SPDX-License-Identifier: GPL-2.0-or-later
/* Settings > System > About > Licenses: the folder licenses.py wrote, one
 * file for each part, as a list and a page of text. Idle until it is opened.
 *
 *   bird-licenses [FOLDER]
 */
#include "bird-kit.h"
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <unistd.h>
#include "bird-about.h"

enum { PAGE_X = (KIT_W - 620) / 2 };
#define COLUMNS 51          /* 12 pixels a letter in 620 */
#define ROWS 15             /* 22 pixels a line, between the title and the help */
#define TOP 72

static char **names;
static int count;

static const char *label(void *data, int row)
{
    static char name[128];
    (void)data;
    /* "Name.txt", and the first one sorts itself there with "00 ". */
    const char *file = names[row];
    if (!strncmp(file, "00 ", 3))
        file += 3;
    snprintf(name, sizeof(name), "%.*s", (int)strlen(file) - 4, file);
    return name;
}

static int by_name(const void *a, const void *b)
{
    return strcasecmp(*(char *const *)a, *(char *const *)b);
}

static void load_names(const char *folder)
{
    DIR *dir = opendir(folder);
    struct dirent *entry;
    int room = 0;
    while (dir && (entry = readdir(dir))) {
        size_t n = strlen(entry->d_name);
        if (n < 5 || strcmp(entry->d_name + n - 4, ".txt"))
            continue;
        if (count == room) {
            char **more = realloc(names, (size_t)(room = room * 2 + 64) * sizeof(*names));
            if (!more)
                break;
            names = more;
        }
        if ((names[count] = strdup(entry->d_name)))
            count++;
    }
    if (dir)
        closedir(dir);
    if (count)
        qsort(names, (size_t)count, sizeof(*names), by_name);
}

static char *load(const char *folder, const char *name, long *length)
{
    char path[512], *text = NULL;
    snprintf(path, sizeof(path), "%s/%s", folder, name);
    FILE *file = fopen(path, "rb");
    if (file && !fseek(file, 0, SEEK_END) && (*length = ftell(file)) >= 0 &&
        !fseek(file, 0, SEEK_SET) && (text = malloc((size_t)*length + 1))) {
        *length = (long)fread(text, 1, (size_t)*length, file);
        text[*length] = 0;
    }
    if (file)
        fclose(file);
    return text;
}

/* Where the line that starts at `at` ends, and where the next one starts. A
 * letter beyond ASCII is one column, however many bytes it has. */
static long line_end(const char *text, long at, long *next)
{
    long end = at, space = -1;
    int width = 0;
    while (text[end] && text[end] != '\n' && width < COLUMNS) {
        if (text[end] == ' ' || text[end] == '\t')
            space = end;
        end++;
        while ((text[end] & 0xc0) == 0x80)
            end++;
        width++;
    }
    if (!text[end])
        *next = end;
    else if (text[end] == '\n' || text[end] == ' ')
        *next = end + 1;
    else if (space > at) {
        end = space;
        *next = space + 1;
    } else
        *next = end;
    return end;
}

static long *wrap(const char *text, long length, int *lines)
{
    long *start = NULL, next;
    int room = 0;
    *lines = 0;
    for (long at = 0; at < length; at = next) {
        if (*lines == room) {
            long *more = realloc(start, (size_t)(room = room * 2 + 256) * sizeof(*start));
            if (!more)
                break;
            start = more;
        }
        start[(*lines)++] = at;
        line_end(text, at, &next);
        if (next <= at)     /* a stray zero byte */
            next = at + 1;
    }
    return start;
}

static void page(const char *title, const char *text, const long *start, int lines, int top)
{
    char line[COLUMNS * 4 + 1], where[32];
    long next;
    kit_page(title);
    for (int row = 0; row < ROWS && top + row < lines; row++) {
        long at = start[top + row], n = line_end(text, at, &next) - at;
        if (n > (long)sizeof(line) - 1)
            n = sizeof(line) - 1;
        for (long i = 0; i < n; i++)
            line[i] = text[at + i] == '\t' ? ' ' : text[at + i];
        line[n] = 0;
        kit_text(PAGE_X, TOP + row * 22, 2, KIT_TEXT, line);
    }
    int last = top + ROWS < lines ? top + ROWS : lines;
    snprintf(where, sizeof(where), kit_word("%d OF %d"), last, lines);
    kit_status(where);
    kit_help("UP DOWN LINE   LEFT RIGHT PAGE   B BACK");
}

/* False: leave the program. */
static bool show(const char *folder, const char *name, const char *title)
{
    long length = 0;
    char *text = load(folder, name, &length);
    int lines = 0, top = 0, last;
    long *start = text ? wrap(text, length, &lines) : NULL;
    bool stay = true;
    if (!start) {
        kit_message(title, "This file could not be read.");
        free(text);
        return true;
    }
    last = lines > ROWS ? lines - ROWS : 0;
    for (;;) {
        page(title, text, start, lines, top);
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT) {
            stay = false;
            break;
        }
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (e.code == KIT_B)
            break;
        if (e.code == KIT_UP || e.code == KIT_STICK_UP)
            top--;
        else if (e.code == KIT_DOWN || e.code == KIT_STICK_DOWN)
            top++;
        else if (e.code == KIT_LEFT || e.code == KIT_L1 || e.code == KIT_STICK_LEFT)
            top -= ROWS;
        else if (e.code == KIT_RIGHT || e.code == KIT_R1 || e.code == KIT_STICK_RIGHT)
            top += ROWS;
        top = top > last ? last : top < 0 ? 0 : top;
    }
    free(start);
    free(text);
    return stay;
}

static bool licenses(const char *folder)
{
    if (!names) load_names(folder);
    struct kit_list list = { .count = count, .label = label, .scale = 2 };
    for (;;) {
        kit_page("LICENSES");
        if (count)
            kit_list_draw(&list);
        else
            kit_text(PAGE_X, 100, 2, KIT_QUIET, "No license files on this system.");
        kit_help(count ? "A READ   B BACK" : "B BACK");
        struct kit_event e = kit_wait_press(-1);
        while (count && kit_list_event(&list, e))
            e = kit_wait_press(-1);
        if (e.type == KIT_QUIT) return false;
        if (e.type == KIT_PRESS && e.code == KIT_B) break;
        if (count && e.type == KIT_PRESS && e.code == KIT_A &&
            !show(folder, names[list.selected], label(NULL, list.selected)))
            return false;
    }
    return true;
}

struct about_rows {
    struct about_snapshot snapshot;
    int row[65], count;
};
static const char *about_label(void *data, int row)
{
    struct about_rows *a = data;
    int n = a->row[row];
    if (n == 63) return "LICENSES";
    if (n < 0) return a->snapshot.facts[-n-1].value;
    return a->snapshot.facts[n].key;
}
static const char *about_value(void *data, int row)
{
    struct about_rows *a = data;
    int n = a->row[row];
    if (n == 63 || n < 0 || (row+1 < a->count && a->row[row+1] == -n-1)) return NULL;
    return a->snapshot.facts[n].value;
}
static void about_prepare(struct about_rows *a)
{
    for (int i=0;i<a->snapshot.count;i++) {
        struct about_fact *f=&a->snapshot.facts[i];
        a->row[a->count++]=i;
        if (kit_text_width(f->key,2)+kit_text_width(f->value,2)+12>596)
            a->row[a->count++]=-i-1;
    }
    a->row[a->count++]=63;
}
/* A wide glyph is 24 pixels at scale two; start it at y+3 so it
 * stays inside its own 28-pixel highlight instead of touching the next row. */
static void about_draw(struct about_rows *a, int selected, int top)
{
    enum { ABOUT_ROWS=9 };
    kit_page("ABOUT");
    for (int row=0;row<ABOUT_ROWS && top+row<a->count;row++) {
        int n=top+row, y=80+32*row, on=n==selected;
        const char *name=about_label(a,n), *value=about_value(a,n);
        kit_fill(PAGE_X,y,620,28,on?KIT_ACTIVE:KIT_BACK);
        kit_text(PAGE_X + 12,y+3,2,on?KIT_ACTIVE_TEXT:KIT_TEXT,name);
        if (value) kit_text_right(PAGE_X + 608,y+3,2,on?KIT_ACTIVE_TEXT:KIT_QUIET,value);
    }
    if (a->count>ABOUT_ROWS) {
        int height=ABOUT_ROWS*32-4, size=height*ABOUT_ROWS/a->count;
        kit_fill(PAGE_X + 626,80,6,height,KIT_PANEL);
        kit_fill(PAGE_X + 626,80+(height-size)*top/(a->count-ABOUT_ROWS),6,size,KIT_QUIET);
    }
    kit_help(selected==a->count-1 ? "A READ   B BACK" : "B BACK");
}
static void about_screen(const char *root, const char *folder, about_free_reader read_free)
{
    struct about_rows a={0};
    int selected=0, top=0;
    about_collect(&a.snapshot,root,read_free);
    about_prepare(&a);
    for (;;) {
        about_draw(&a,selected,top);
        struct kit_event e=kit_wait_press(-1);
        if (e.type==KIT_QUIT || (e.type==KIT_PRESS && e.code==KIT_B)) break;
        if (e.type!=KIT_PRESS && e.type!=KIT_REPEAT) continue;
        if (e.type==KIT_PRESS && e.code==KIT_A && selected==a.count-1) {
            if (!licenses(folder)) break;
            continue;
        }
        int move=0;
        switch(e.code) {
        case KIT_UP: case KIT_STICK_UP: move=-1; break;
        case KIT_DOWN: case KIT_STICK_DOWN: move=1; break;
        case KIT_LEFT: case KIT_STICK_LEFT: move=-9; break;
        case KIT_RIGHT: case KIT_STICK_RIGHT: move=9; break;
        default: continue;
        }
        selected+=move;
        if (selected<0) selected=move==-1 && e.type==KIT_PRESS ? a.count-1 : 0;
        if (selected>=a.count) selected=move==1 && e.type==KIT_PRESS ? 0 : a.count-1;
        if (selected<top) top=selected;
        if (selected>=top+9) top=selected-8;
    }
}

int main(int argc, char **argv)
{
    bool about=argc>1 && !strcmp(argv[1],"--about");
    const char *folder = !about && argc>1 ? argv[1] : "/usr/share/bird-licenses";
    if (!kit_open(0)) {
        fputs("no panel or no buttons\n", stderr);
        return 1;
    }
    if (about) about_screen("",folder,about_space);
    else licenses(folder);
    kit_close();
    return 0;
}
