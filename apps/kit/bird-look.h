// SPDX-License-Identifier: GPL-2.0-or-later
/* The colours of birdOS's own screens, and where the in-game menu stands. A frontend
 * brings its own in one small text file (docs/FRONTENDS.md, "Its look on our screens").
 * With ours there is no file, and looking for it is all this costs.
 *
 * Standalone: the app kit uses it, and so can a program that draws by itself, such as
 * a display over a game. BIRD_LOOK_READER brings the code (C only). */
#ifndef BIRD_LOOK_H
#define BIRD_LOOK_H
#include <stdint.h>

#define BIRD_LOOK_FILE "/run/bird/look"

struct bird_look {
    /* 0xRRGGBB */
    uint32_t back, bar, bar_text, text, quiet, panel, active, active_text, good, bad;
    uint32_t button, button_text;   /* only with buttons: else the hint's own, dimmed */
    int buttons;
    /* the in-game menu */
    uint32_t edge;
    int x, y;                   /* 0 left or top, 1 the middle, 2 right or bottom */
    int width, rows, border;
};

#define BIRD_LOOK_OURS { \
    .back = 0x0a0e14, .bar = 0xefe2d9, .bar_text = 0x240a12, .text = 0xf4f7fa, .quiet = 0x95a3b3, \
    .panel = 0x1b2530, .active = 0xffd24a, .active_text = 0x240a12, .good = 0x36d17d, .bad = 0xff6677, \
    .edge = 0xffd24a, .x = 1, .y = 1, .width = 440, .rows = 7, .border = 4 }

#ifdef BIRD_LOOK_READER
#include <fcntl.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static bool bird_look_number(const char *text, int base, long low, long high, long *value)
{
    char *end;
    *value = strtol(text, &end, base);
    return *text && !*end && *value >= low && *value <= high;
}

/* Bright against dark, as a person sees it: 3 is the least that letters this size need. */
static bool bird_look_readable(uint32_t a, uint32_t b)
{
    uint32_t color[2] = { a, b };
    double light[2];
    for (int i = 0; i < 2; i++) {
        double r = (color[i] >> 16 & 255) / 255.0, g = (color[i] >> 8 & 255) / 255.0, l = (color[i] & 255) / 255.0;
        light[i] = 0.2126 * r * r + 0.7152 * g * g + 0.0722 * l * l + 0.05;
    }
    return light[0] > light[1] ? light[0] >= 3 * light[1] : light[1] >= 3 * light[0];
}

/* "name value" a line, # starts a remark. A name nobody knows is for a later birdOS and
 * is passed over. One wrong value, or text nobody could read, refuses the whole file: a
 * half-applied look is worse than ours. */
static bool bird_look_parse(struct bird_look *look, char *text)
{
    static const struct { const char *name; size_t at; } colors[] = {
        { "back", offsetof(struct bird_look, back) }, { "bar", offsetof(struct bird_look, bar) },
        { "bar-text", offsetof(struct bird_look, bar_text) }, { "text", offsetof(struct bird_look, text) },
        { "quiet", offsetof(struct bird_look, quiet) }, { "panel", offsetof(struct bird_look, panel) },
        { "active", offsetof(struct bird_look, active) }, { "active-text", offsetof(struct bird_look, active_text) },
        { "good", offsetof(struct bird_look, good) }, { "bad", offsetof(struct bird_look, bad) },
        { "button", offsetof(struct bird_look, button) }, { "button-text", offsetof(struct bird_look, button_text) },
        { "game-menu-edge", offsetof(struct bird_look, edge) },
    };
    static const struct { const char *name; size_t at; long low, high; } numbers[] = {
        { "game-menu-width", offsetof(struct bird_look, width), 380, 720 },
        { "game-menu-rows", offsetof(struct bird_look, rows), 4, 8 },
        { "game-menu-border", offsetof(struct bird_look, border), 0, 12 },
    };
    static const char *const places[][3] = { { "left", "center", "right" }, { "top", "center", "bottom" } };
    struct bird_look l = BIRD_LOOK_OURS;
    bool edge = false;
    for (char *line; (line = strsep(&text, "\n"));) {
        line[strcspn(line, "\r")] = 0;
        size_t n = strcspn(line, " \t");
        char *value = line + n;
        long v;
        if (*line == '#' || !*line)
            continue;
        while (*value == ' ' || *value == '\t')
            *value++ = 0;
        for (size_t i = 0; i < sizeof(colors) / sizeof(*colors); i++)
            if (!strcmp(line, colors[i].name)) {
                if (strlen(value) != 6 || strspn(value, "0123456789abcdefABCDEF") != 6)
                    return false;
                v = strtol(value, NULL, 16);
                *(uint32_t *)((char *)&l + colors[i].at) = (uint32_t)v;
                l.buttons |= colors[i].at == offsetof(struct bird_look, button) ? 1 :
                             colors[i].at == offsetof(struct bird_look, button_text) ? 2 : 0;
                edge |= colors[i].at == offsetof(struct bird_look, edge);
            }
        for (size_t i = 0; i < sizeof(numbers) / sizeof(*numbers); i++)
            if (!strcmp(line, numbers[i].name)) {
                if (!bird_look_number(value, 10, numbers[i].low, numbers[i].high, &v))
                    return false;
                *(int *)((char *)&l + numbers[i].at) = (int)v;
            }
        if (!strcmp(line, "game-menu-place")) {         /* "left", "right bottom" */
            for (char *word; (word = strsep(&value, " \t"));) {
                bool known = !*word || !strcmp(word, "center");
                for (int i = 0; i < 3; i += 2) {
                    if (!strcmp(word, places[0][i]))
                        l.x = i, known = true;
                    if (!strcmp(word, places[1][i]))
                        l.y = i, known = true;
                }
                if (!known)
                    return false;
            }
        }
    }
    if (!edge)
        l.edge = l.active;
    if (l.buttons && (l.buttons != 3 || !bird_look_readable(l.button_text, l.button)))
        return false;
    if (!bird_look_readable(l.text, l.back) || !bird_look_readable(l.quiet, l.back) ||
        !bird_look_readable(l.text, l.panel) || !bird_look_readable(l.bar_text, l.bar) || !bird_look_readable(l.bar, l.back) ||
        !bird_look_readable(l.active_text, l.active) || !bird_look_readable(l.active, l.back) ||
        !bird_look_readable(l.active_text, l.bad))
        return false;
    *look = l;
    return true;
}

/* The frontend's look, or ours when it has none or a broken one. */
static void bird_look_read(struct bird_look *look, const char *path)
{
    char text[4096];
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text));
    if (fd >= 0)
        close(fd);
    *look = (struct bird_look)BIRD_LOOK_OURS;
    if (n <= 0 || n == sizeof(text))
        return;
    text[n] = 0;
    bird_look_parse(look, text);
}
#endif
#endif
