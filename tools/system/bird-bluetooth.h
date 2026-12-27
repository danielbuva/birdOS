/* The parts of bird-bluetooth that need no bus. test-bird-bluetooth.py runs
 * them on the host. */
#ifndef BIRD_BLUETOOTH_H
#define BIRD_BLUETOOTH_H
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>

#ifndef BIRD_SETTINGS
#define BIRD_SETTINGS "/storage/.config/system/configs/system.cfg"
#endif
#define BIRD_DEVICES 64

enum bird_kind { BIRD_OTHER, BIRD_CONTROLLER, BIRD_INPUT, BIRD_AUDIO };

struct bird_device {
    char path[96], address[18], name[64], icon[32];
    bool paired, trusted, connected, seen, shown;
};

/* Names come over the air. Keep one line, one column and no escapes. */
static inline void bird_clean(char *to, size_t size, const char *from)
{
    size_t n = 0;
    for (; *from && n + 1 < size; from++)
        to[n++] = (unsigned char)*from < 0x20 || *from == 0x7f ? ' ' : *from;
    /* Do not cut a UTF-8 character in half. */
    if (*from)
        while (n && ((unsigned char)*from & 0xc0) == 0x80)
            from = &to[--n];
    to[n] = 0;
}

static inline bool bird_address(const char *s)
{
    for (int i = 0; i < 17; i++)
        if (i % 3 == 2 ? s[i] != ':' : !s[i] || !strchr("0123456789abcdefABCDEF", s[i]))
            return false;
    return !s[17];
}

/* BlueZ derives the icon from the device class or appearance. */
static inline enum bird_kind bird_device_kind(const struct bird_device *d)
{
    if (!strcmp(d->icon, "input-gaming"))
        return BIRD_CONTROLLER;
    if (!strncmp(d->icon, "input-", 6))
        return BIRD_INPUT;
    return !strncmp(d->icon, "audio-", 6) ? BIRD_AUDIO : BIRD_OTHER;
}

static inline const char *bird_kind_name(enum bird_kind kind)
{
    static const char *const names[] = { "other", "controller", "input", "audio" };
    return names[kind];
}

/* Only a device heard in this search is in pairing mode. */
static inline bool bird_wanted(const struct bird_device *d, const char *what)
{
    enum bird_kind kind = bird_device_kind(d);
    if (!d->path[0] || !d->seen)
        return false;
    if (!what)
        return kind == BIRD_CONTROLLER || kind == BIRD_INPUT;
    return !strcmp(what, "audio") ? kind == BIRD_AUDIO : !strcasecmp(d->address, what);
}

static inline bool bird_enabled(const char *settings)
{
    char line[4096];
    bool on = false;
    FILE *f = fopen(settings, "re");
    if (!f)
        return false;
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "controllers.bluetooth.enabled=", 30))
            on = !strcmp(line + 30, "1");
    }
    fclose(f);
    return on;
}

/* A bond's info file names the services the device offered. 110b is an
 * audio sink. */
static inline bool bird_bond_audio(const char *info)
{
    char line[4096];
    bool audio = false;
    FILE *f = fopen(info, "re");
    if (!f)
        return false;
    while (!audio && fgets(line, sizeof(line), f))
        audio = !strncmp(line, "Services=", 9) && strcasestr(line, "0000110b-");
    fclose(f);
    return audio;
}

/* A paired device as BlueZ wrote it down, for the screen while the daemon is
 * stopped: its info file, in a folder named by its address. Only a device
 * with a key is paired. */
static inline bool bird_read_bond(const char *info, struct bird_device *d)
{
    char line[4096];
    bool keyed = false;
    size_t n = strlen(info);
    FILE *f;
    memset(d, 0, sizeof(*d));
    if (n < 23 || strcmp(info + n - 5, "/info") || n - 5 >= sizeof(d->path))
        return false;
    memcpy(d->address, info + n - 22, 17);
    if (!bird_address(d->address) || !(f = fopen(info, "re")))
        return false;
    memcpy(d->path, info, n - 5);   /* its folder */
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "Name=", 5))
            bird_clean(d->name, sizeof(d->name), line + 5);
        else if (!strncmp(line, "Services=", 9) && strcasestr(line, "0000110b-"))
            strcpy(d->icon, "audio-headset");
        else if (line[0] == '[' && (strstr(line, "LinkKey]") || strstr(line, "LongTermKey]")))
            keyed = true;
    }
    fclose(f);
    d->paired = keyed;
    if (!keyed)
        d->path[0] = 0;
    return keyed;
}

/* ---- Tools > Bluetooth: what the screen shows, without a bus or a panel ----
 * Text is the launcher's 5x7 face at three times its size, so a 544-pixel row
 * with 20 pixels of margin each side holds 28 characters. */
#define BIRD_SCREEN_COLUMNS 28

/* The launcher's glyphs, by byte from ' ' to 'Z'. Unset ones are blank. */
static const unsigned char bird_font['Z' - ' ' + 1][7] = {
    ['&' - ' '] = {12, 18, 20, 8, 21, 18, 13}, ['\'' - ' '] = {4, 4, 0, 0, 0, 0, 0},
    ['(' - ' '] = {2, 4, 8, 8, 8, 4, 2},       [')' - ' '] = {8, 4, 2, 2, 2, 4, 8},
    ['+' - ' '] = {0, 4, 4, 31, 4, 4, 0},      [',' - ' '] = {0, 0, 0, 0, 0, 4, 8},
    ['-' - ' '] = {0, 0, 0, 31, 0, 0, 0},
    ['.' - ' '] = {0, 0, 0, 0, 0, 0, 4},       ['/' - ' '] = {1, 2, 4, 8, 16, 0, 0},
    ['0' - ' '] = {14, 17, 19, 21, 25, 17, 14}, ['1' - ' '] = {4, 12, 4, 4, 4, 4, 14},
    ['2' - ' '] = {14, 17, 1, 2, 4, 8, 31},    ['3' - ' '] = {30, 1, 1, 14, 1, 1, 30},
    ['4' - ' '] = {2, 6, 10, 18, 31, 2, 2},    ['5' - ' '] = {31, 16, 16, 30, 1, 1, 30},
    ['6' - ' '] = {14, 16, 16, 30, 17, 17, 14}, ['7' - ' '] = {31, 1, 2, 4, 8, 8, 8},
    ['8' - ' '] = {14, 17, 17, 14, 17, 17, 14}, ['9' - ' '] = {14, 17, 17, 15, 1, 1, 14},
    [':' - ' '] = {0, 4, 0, 0, 4, 0, 0},       ['?' - ' '] = {14, 17, 1, 2, 4, 0, 4},
    ['A' - ' '] = {14, 17, 17, 31, 17, 17, 17}, ['B' - ' '] = {30, 17, 17, 30, 17, 17, 30},
    ['C' - ' '] = {14, 17, 16, 16, 16, 17, 14}, ['D' - ' '] = {30, 17, 17, 17, 17, 17, 30},
    ['E' - ' '] = {31, 16, 16, 30, 16, 16, 31}, ['F' - ' '] = {31, 16, 16, 30, 16, 16, 16},
    ['G' - ' '] = {14, 17, 16, 23, 17, 17, 15}, ['H' - ' '] = {17, 17, 17, 31, 17, 17, 17},
    ['I' - ' '] = {14, 4, 4, 4, 4, 4, 14},     ['J' - ' '] = {7, 2, 2, 2, 2, 18, 12},
    ['K' - ' '] = {17, 18, 20, 24, 20, 18, 17}, ['L' - ' '] = {16, 16, 16, 16, 16, 16, 31},
    ['M' - ' '] = {17, 27, 21, 21, 17, 17, 17}, ['N' - ' '] = {17, 25, 21, 19, 17, 17, 17},
    ['O' - ' '] = {14, 17, 17, 17, 17, 17, 14}, ['P' - ' '] = {30, 17, 17, 30, 16, 16, 16},
    ['Q' - ' '] = {14, 17, 17, 17, 21, 18, 13}, ['R' - ' '] = {30, 17, 17, 30, 20, 18, 17},
    ['S' - ' '] = {15, 16, 16, 14, 1, 1, 30},  ['T' - ' '] = {31, 4, 4, 4, 4, 4, 4},
    ['U' - ' '] = {17, 17, 17, 17, 17, 17, 14}, ['V' - ' '] = {17, 17, 17, 17, 17, 10, 4},
    ['W' - ' '] = {17, 17, 17, 21, 21, 21, 10}, ['X' - ' '] = {17, 17, 10, 4, 10, 17, 17},
    ['Y' - ' '] = {17, 17, 10, 4, 4, 4, 4},    ['Z' - ' '] = {31, 1, 2, 4, 8, 16, 31},
};

/* A name heard over the air, in the face's capitals: one '?' for each
 * character it lacks, a UTF-8 sequence counting once. */
static inline void bird_screen_text(char *to, size_t size, const char *from)
{
    size_t n = 0;
    for (const unsigned char *s = (const unsigned char *)from; *s && n + 1 < size; s++) {
        unsigned char c = *s >= 'a' && *s <= 'z' ? *s - 32 : *s;
        if ((c & 0xc0) == 0x80)
            continue;
        to[n++] = c == ' ' || (c > ' ' && c <= 'Z' && bird_font[c - ' '][0] | bird_font[c - ' '][1] |
                               bird_font[c - ' '][2] | bird_font[c - ' '][3] | bird_font[c - ' '][4] |
                               bird_font[c - ' '][5] | bird_font[c - ' '][6]) ? (char)c : '?';
    }
    to[n] = 0;
}

/* One row: the label cut so that the value fits after it with a space. */
static inline void bird_screen_line(char *to, const char *label, const char *value)
{
    size_t room = BIRD_SCREEN_COLUMNS, v = strlen(value), l = strlen(label);
    if (v > room)
        v = room;
    room -= v;
    if (l + (v ? 1 : 0) > room)
        l = room > (v ? 1 : 0) ? room - (v ? 1 : 0) : 0;
    memset(to, ' ', BIRD_SCREEN_COLUMNS);
    memcpy(to, label, l);
    memcpy(to + BIRD_SCREEN_COLUMNS - v, value, v);
    to[BIRD_SCREEN_COLUMNS] = 0;
}

/* XRGB8888 rows of `stride` pixels. Characters outside the face draw blank. */
static inline void bird_screen_fill(unsigned *fb, unsigned stride, int x, int y, int w, int h,
                                    unsigned color)
{
    for (int yy = y; yy < y + h; yy++)
        for (int xx = x; xx < x + w; xx++)
            fb[(unsigned)yy * stride + (unsigned)xx] = color;
}

static inline void bird_screen_draw(unsigned *fb, unsigned stride, int x, int y, const char *text,
                                    int scale, unsigned color)
{
    for (; *text; text++, x += 6 * scale) {
        unsigned char c = (unsigned char)*text;
        if (c < ' ' || c > 'Z')
            continue;
        for (int row = 0; row < 7; row++)
            for (int col = 0; col < 5; col++)
                if (bird_font[c - ' '][row] & (16 >> col))
                    bird_screen_fill(fb, stride, x + col * scale, y + row * scale, scale, scale, color);
    }
}

/* The page's rows, in a phone's order: the switch, what is connected, the
 * other paired devices under their heading, then what a search has heard. */
enum bird_row_kind { BIRD_ROW_SWITCH, BIRD_ROW_DEVICE, BIRD_ROW_KNOWN, BIRD_ROW_OTHER,
                     BIRD_ROW_NOTE };
struct bird_row {
    enum bird_row_kind kind;
    int device;             /* for BIRD_ROW_DEVICE */
};
#define BIRD_ROWS (BIRD_DEVICES + 4)

/* Connected, paired or heard: the three parts of the page. A device with no
 * name, or one that nothing here could use, is not offered. */
static inline int bird_section(const struct bird_device *d)
{
    if (!d->path[0])
        return -1;
    if (d->paired)
        return d->connected ? 0 : 1;
    return d->seen && d->name[0] && bird_device_kind(d) != BIRD_OTHER ? 2 : -1;
}

/* One section's devices by address, so a row keeps its place. */
static inline int bird_add_section(const struct bird_device *d, int section, struct bird_row *rows,
                                   int n)
{
    int start = n;
    for (int i = 0; i < BIRD_DEVICES && n < BIRD_ROWS; i++) {
        int at;
        if (bird_section(&d[i]) != section)
            continue;
        for (at = n; at > start && strcasecmp(d[rows[at - 1].device].address, d[i].address) > 0; at--)
            rows[at] = rows[at - 1];
        rows[at] = (struct bird_row){ BIRD_ROW_DEVICE, i };
        n++;
    }
    return n;
}

static inline int bird_page_rows(const struct bird_device *d, bool on, struct bird_row *rows)
{
    int n = 0, before;
    rows[n++] = (struct bird_row){ BIRD_ROW_SWITCH, -1 };
    if (on)
        n = bird_add_section(d, 0, rows, n);
    before = n;
    rows[n] = (struct bird_row){ BIRD_ROW_KNOWN, -1 };
    n = bird_add_section(d, 1, rows, before + 1);
    if (n == before + 1)
        n = before;         /* no other known device, no section */
    if (!on)
        return n;           /* off, the known ones stay, to be used or forgotten */
    rows[n++] = (struct bird_row){ BIRD_ROW_OTHER, -1 };
    before = n;
    n = bird_add_section(d, 2, rows, n);
    if (n == before)
        rows[n++] = (struct bird_row){ BIRD_ROW_NOTE, -1 };
    return n;
}

static inline bool bird_selectable(const struct bird_row *row)
{
    return row->kind == BIRD_ROW_SWITCH || row->kind == BIRD_ROW_DEVICE;
}

static inline int bird_row_height(const struct bird_row *row)
{
    return bird_selectable(row) ? 50 : 30;
}

/* The first row shown: from the top whenever that shows the selected row,
 * else as little down as keeps it in `room` pixels. */
static inline int bird_first_shown(const struct bird_row *rows, int first, int selected, int room)
{
    int high = 0;
    for (int i = 0; i <= selected; i++)
        high += bird_row_height(&rows[i]);
    if (high <= room)
        return 0;
    if (first >= selected)
        return selected && !bird_selectable(&rows[selected - 1]) ? selected - 1 : selected;
    for (;; first++) {
        high = 0;
        for (int i = first; i <= selected; i++)
            high += bird_row_height(&rows[i]);
        if (high <= room)
            return first;
    }
}
#endif
