// SPDX-License-Identifier: GPL-2.0-or-later
/* The guide and the drawing portions of the video overlays, with no devices. */
#include "guide.c"
#include <assert.h>

struct bird_look kit_look = {.active = 1};
static uint32_t canvas[KIT_W * KIT_H];
static int limit = KIT_H, paged;
uint32_t *kit_canvas(void) { return canvas; }
uint32_t *kit_rows(int y, int h)
{
    assert(y >= 0 && y + h <= KIT_H);
    return canvas + y * KIT_W;
}
void kit_changed(int x, int y, int w, int h) {}
void kit_fill(int x, int y, int w, int h, uint32_t color)
{
    assert(x >= 0 && x + w <= KIT_W && y >= 0 && y + h <= KIT_H);
    for (int row = y; row < y + h; row++)
        for (int i = x; i < x + w; i++)
            canvas[row * KIT_W + i] = color;
}
/* This fixture already has a background in every row. */
static bool plain[KIT_H];
#define KIT_COUNT_PIXELS(n) ((void)0)
static void kit_audit_paint(int x, int y, int w, int h)
{
    assert(x >= 0 && x + w <= KIT_W && y >= 0 && y + h <= limit);
}
static void paint(int x, int y, int w, int h, uint32_t color)
{
    kit_audit_paint(x, y, w, h);
    kit_fill(x, y, w, h, color);
}
static void page_text(const char *text) { abort(); }
static int job_fd;
static struct { int fd; } job;
#define memfd_create(name, flags) job_fd
#include "drawing.h"

static void guide_check(void)
{
    struct text t = {.data = malloc(81), .size = 55};
    memset(t.data, 'M', 80);
    t.data[80] = 0;
    assert(fitting_size(&t) == (KIT_W == 720));
    t.size = 80;
    assert(wrap(&t, 0) && t.lines == 1 && t.columns == (KIT_W == 640 ? 80 : 88));
    draw_text(&t, "map", "M", "");
    int edge = KIT_W == 640 ? 0 : 8;
    assert(canvas[2 * KIT_W + edge] && canvas[2 * KIT_W + edge + 639]);
    assert(!canvas[17 * KIT_W + edge + 640]);
    free_text(&t);
    for (int i = 0; i < 3; i++) {
        struct pages p = {.zoom = i, .width = zoom_width[i], .height = VIEW + 1, .x = 9999};
        assert(p.width == KIT_W * (2 + i) / 2);
        p.y = search_row(720, i);
        assert(p.y == p.width - 40);
        assert(search_row(9000, 0) == (KIT_W == 640 ? 7960 : 8192));
        p.pixels = calloc(p.width * p.height, 4);
        p.pixels[p.width * p.height - 1] = 42;
        pages_clamp(&p);
        pages_draw(&p, "page", "");
        assert(canvas[VIEW * KIT_W - 1] == 42);
        free(p.pixels);
    }
}

static void video_check(void)
{
    const char *args[4];
    int n = 0;
#include "stream.h"
    assert(n == 4 && atoi(args[1]) == KIT_W && atoi(args[3]) == KIT_H);
    FILE *commands = tmpfile();
    assert(commands);
    job.fd = fileno(commands);
    char text[256];
    snprintf(text, sizeof(text), kit_word("%u MS   %u FPS   NET %u   DECODE %u.%u   LOST %u   %d DBM"),
             123u, 60u, 123u, 12u, 3u, 123u, -60);
    notice(text);
    notice("OK");
    rewind(commands);
    int w, h;
    assert(fscanf(commands, "notice %d %d %*[^\n]\n", &w, &h) == 2);
    assert(w <= KIT_W && h == (KIT_W == 640 && kit_text_width(text, 2) + 32 > 640 ? 56 : 34));
    if (h == 56) {
        unsigned char row[640];
        int ink = 0;
        for (int i = 34; i < h; i++) {
            assert(pread(job_fd, row, w, i * w) == w);
            for (int x = 0; x < w; x++)
                ink |= row[x];
        }
        assert(ink);
    }
    assert(fscanf(commands, "notice %d %d", &w, &h) == 2 && h == 34 && w < KIT_W);
    fclose(commands);
}

int main(int argc, char **argv)
{
    _Static_assert(KIT_W == EXPECTED_WIDTH, "selected panel");
    guide_check();
    FILE *mask = tmpfile();
    assert(mask);
    job_fd = fileno(mask);
    static char words[1024 * 1024];
    for (int i = 0; i < argc; i++) {
        if (i) {
            FILE *file = fopen(argv[i], "r");
            assert(file);
            size_t size = fread(words, 1, sizeof(words) - 1, file);
            assert(size && feof(file));
            fclose(file);
            words_use(words, size);
        }
        limit = KIT_H;
        video_check();
    }
    fclose(mask);
    return 0;
}
