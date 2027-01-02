/* The birdOS app kit (bird-kit.h, apps/kit/README.md).
 *
 * It draws the way birdOS's own screens do: straight to the panel's memory,
 * with the letters of launcher/bird-label.h and the keyboard of the Wi-Fi
 * screen. An app has no compositor under it, so there is nothing to start. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#define BIRD_LOOK_READER
#include "bird-held.h"
#include "bird-kit-layout.h"
#include "qrcodegen.h"
#include "../../launcher/bird-device-contract.h"
#include "../../launcher/bird-menu-dim.h"
#ifdef BIRD_DEVICE_NO_STICKS
#include "../../launcher/bird-dpad-mode.h"
#ifndef BIRD_DPAD_OSD
#define BIRD_DPAD_OSD "/run/bird/osd-target"
#endif
#endif
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/stat.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

/* A test build takes a file and a pipe instead of the panel and the pad. */
#ifndef KIT_FB
#define KIT_FB (getenv("KIT_FB") ? getenv("KIT_FB") : BIRD_DEVICE_FRAMEBUFFER_NODE)
#endif
#ifndef KIT_RUN
#define KIT_RUN (getenv("KIT_RUN") ? getenv("KIT_RUN") : "/run/bird")
#endif
#ifndef KIT_LIGHT               /* the panel's brightness */
#define KIT_LIGHT (getenv("KIT_LIGHT") ? getenv("KIT_LIGHT") : BIRD_DEVICE_BACKLIGHT_DIRECTORY "/brightness")
#endif
#ifndef KIT_DIMMING             /* the person's choice, Settings > Screen & sound */
#define KIT_DIMMING (getenv("KIT_DIMMING") ? getenv("KIT_DIMMING") : MENU_DIM_SETTING)
#endif
#ifndef KIT_DIM_AFTER
#define KIT_DIM_AFTER (getenv("KIT_DIM_AFTER") ? atoi(getenv("KIT_DIM_AFTER")) : (int)MENU_DIM_AFTER_MS)
#endif
#ifndef KIT_LANGUAGE_FILE
#define KIT_LANGUAGE_FILE "/storage/bird-data/Bird/state/language"
#endif
#ifndef KIT_LOOK
#define KIT_LOOK (getenv("KIT_LOOK") ? getenv("KIT_LOOK") : BIRD_LOOK_FILE)
#endif
#define QR_DIM_AFTER 5          /* times that: a phone reads it from a lit panel */
#define PAD_NAME BIRD_DEVICE_INPUT_NAME
#define PAD_EVENT ((int)BIRD_DEVICE_INPUT_PREFERRED_EVENT)
#define PAD_SCAN_COUNT ((int)BIRD_DEVICE_INPUT_SCAN_COUNT)
#define REPEAT_DELAY 350
#define REPEAT_EVERY 70
#define KEYBOARDS 4

/* Standalone apps use one neutral look regardless of the menu theme. */
#define BIRD_LOOK_APPS { \
    .back = 0x111111, .bar = 0xd0d0d0, .bar_text = 0x161616, .text = 0xf1f1f1, .quiet = 0xa6a6a6, \
    .panel = 0x272727, .active = 0xd9d9d9, .active_text = 0x161616, .good = 0x56d38a, .bad = 0xf47784, \
    .edge = 0xd9d9d9, .x = 1, .y = 1, .width = 440, .rows = 7, .border = 4 }
struct bird_look kit_look = BIRD_LOOK_APPS;
static bool themed;
static uint32_t canvas[KIT_W * KIT_H];
static volatile uint32_t *panel;
/* Most of a list is plain background. All those rows share one line until
 * something draws on them. Never read back from the panel. */
static uint32_t background[KIT_W];
static bool plain[KIT_H], exposed;
static short dirty_from[KIT_H], dirty_to[KIT_H];
static bool full_damage, qr_shown;
static int dirty_top = KIT_H, dirty_bottom;
static void (*on_show)(void);
static bool grab_wanted, grabbed;
#ifdef BIRD_DEVICE_NO_STICKS
static void (*dpad_change)(void);
void kit_on_dpad(void (*change)(void))
{
    dpad_change = change;
}
#endif

#ifndef KIT_PAGE
#define paged false             /* and the compiler leaves the rest out */
#define page_wait(limit) ((struct kit_event){ KIT_QUIT, 0 })
#define page_box(title, text, items, count, first) (-1)
#define page_text(text) ((void)0)
#define page_clear() ((void)0)
#else
static bool paged;
static struct kit_event page_wait(int limit_ms);
static int page_box(const char *title, const char *text, const char *const *items, int count, int first);
static int page_box_rows(const char *title, const char *text, const char *note, struct kit_list *list,
                         const char *help);
static void page_text(const char *text);
static void page_clear(void);
static void page_line(int which, const char *text);
static void page_list(struct kit_list *list);
#endif

/* A full-width row: 50 pixels stay free on each side of the panel. */
#define WIDE (KIT_W - 100)

/* ---- Drawing ---- */

/* Test-only logical canvas writes. Panel copies and app-owned direct canvas
 * writes are separate; this counts the actual shared paint/materialize work. */
#ifdef KIT_FIRST_PICTURE_PIXELS
uint64_t kit_first_picture_pixels;
#define KIT_COUNT_PIXELS(n) (kit_first_picture_pixels += (uint64_t)(n))
#else
#define KIT_COUNT_PIXELS(n) ((void)0)
#endif

static uint32_t *write_row(int y)
{
    uint32_t *row = canvas + y * KIT_W;
    if (plain[y]) {
        memcpy(row, background, sizeof(background));
        KIT_COUNT_PIXELS(KIT_W);
        plain[y] = false;
    }
    return row;
}

const uint32_t *kit_read_row(int y)
{
    if (y < 0 || y >= KIT_H)
        return NULL;
    return plain[y] ? background : canvas + y * KIT_W;
}

uint32_t *kit_rows(int y, int height)
{
    if (y < 0 || y >= KIT_H || height < 1 || height > KIT_H - y)
        return NULL;
    for (int i = y; i < y + height; i++)
        write_row(i);
    return canvas + y * KIT_W;
}

uint32_t *kit_replace_rows(int y, int height)
{
    if (y < 0 || y >= KIT_H || height < 1 || height > KIT_H - y)
        return NULL;
    memset(plain + y, 0, (size_t)height);
    return canvas + y * KIT_W;
}

uint32_t *kit_canvas(void)
{
    /* The caller can keep this pointer across a clear. */
    if (!exposed) {
        kit_rows(0, KIT_H);
        exposed = true;
    }
    return canvas;
}

void kit_changed(int x, int y, int w, int h)
{
    if (full_damage)
        return;
    int right = x + w, bottom = y + h;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (right > KIT_W) right = KIT_W;
    if (bottom > KIT_H) bottom = KIT_H;
    if (x >= right || y >= bottom)
        return;
    /* A full clear includes all later drawing until the picture is taken.
     * Discard earlier partial marks so none can leak into the next one. */
    if (!x && !y && right == KIT_W && bottom == KIT_H) {
        if (dirty_bottom) {
            memset(dirty_from, 0, sizeof(dirty_from));
            memset(dirty_to, 0, sizeof(dirty_to));
            dirty_top = KIT_H;
            dirty_bottom = 0;
        }
        full_damage = true;
        return;
    }
    if (y < dirty_top) dirty_top = y;
    if (bottom > dirty_bottom) dirty_bottom = bottom;
    for (; y < bottom; y++) {
        if (dirty_from[y] >= dirty_to[y]) {
            dirty_from[y] = (short)x;
            dirty_to[y] = (short)right;
        } else {
            if (x < dirty_from[y]) dirty_from[y] = (short)x;
            if (right > dirty_to[y]) dirty_to[y] = (short)right;
        }
    }
}

void kit_show(void)
{
    if (!panel || (!full_damage && !dirty_bottom))
        return;
    if (full_damage) {
        for (int y = 0; y < KIT_H; y++) {
            const uint32_t *row = plain[y] ? background : canvas + y * KIT_W;
            memcpy((uint32_t *)panel + y * KIT_W, row, sizeof(background));
        }
        full_damage = false;
    } else {
        for (int y = dirty_top; y < dirty_bottom; y++) {
            int from = dirty_from[y], n = dirty_to[y] - from;
            if (n > 0) {
                const uint32_t *row = plain[y] ? background : canvas + y * KIT_W;
                memcpy((uint32_t *)panel + y * KIT_W + from, row + from, (size_t)n * 4);
            }
            dirty_from[y] = dirty_to[y] = 0;
        }
        dirty_top = KIT_H;
        dirty_bottom = 0;
    }
    __sync_synchronize();
    if (on_show)
        on_show();
}

void kit_on_show(void (*shown)(void))
{
    on_show = shown;
}

bool kit_damage(int *x, int *y, int *w, int *h)
{
    if (full_damage) {
        full_damage = false;
        *x = *y = 0;
        *w = KIT_W, *h = KIT_H;
        return true;
    }
    if (!dirty_bottom)
        return false;
    int left = KIT_W, right = 0;
    for (int row = dirty_top; row < dirty_bottom; row++) {
        if (dirty_from[row] < dirty_to[row]) {
            if (dirty_from[row] < left) left = dirty_from[row];
            if (dirty_to[row] > right) right = dirty_to[row];
        }
        dirty_from[row] = dirty_to[row] = 0;
    }
    *x = left, *y = dirty_top, *w = right - left, *h = dirty_bottom - dirty_top;
    dirty_top = KIT_H;
    dirty_bottom = 0;
    return true;
}

#ifdef KIT_TEXT_AUDIT
#include "bird-kit-audit.h"
#endif

static void paint(int x, int y, int w, int h, uint32_t color)
{
#ifdef KIT_TEXT_AUDIT
    kit_audit_paint(x, y, w, h);
#endif
    int right = x + w, bottom = y + h;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (right > KIT_W) right = KIT_W;
    if (bottom > KIT_H) bottom = KIT_H;
    if (x >= right || y >= bottom)
        return;
    if (!x && right == KIT_W && !exposed && color == background[0]) {
        memset(plain + y, 1, (size_t)(bottom - y));
        return;
    }
    /* A bar or a key repeats the same stretch of color. Make one, then
     * copy it. A full row need not be painted with the background first. */
    if (right - x >= 32 && bottom - y > 1) {
        const uint32_t *sample = NULL;
        for (; y < bottom; y++) {
            if (plain[y] && color == background[0])
                continue;
            if (!x && right == KIT_W)
                plain[y] = false;
            uint32_t *row = write_row(y);
            KIT_COUNT_PIXELS(right - x);
            if (sample)
                memcpy(row + x, sample, (size_t)(right - x) * sizeof(*row));
            else {
                for (int i = x; i < right; i++)
                    row[i] = color;
                sample = row + x;
            }
        }
        return;
    }
    for (; y < bottom; y++) {
        if (plain[y] && color == background[0])
            continue;
        uint32_t *row = write_row(y);
        KIT_COUNT_PIXELS(right - x);
        /* A large clock digit fills many short rows. Store four pixels
         * at a time without touching the start of the next stroke. */
        int i = x;
        for (; i + 4 <= right; i += 4)
            row[i] = row[i + 1] = row[i + 2] = row[i + 3] = color;
        for (; i < right; i++)
            row[i] = color;
    }
}

void kit_fill(int x, int y, int w, int h, uint32_t color)
{
    if (paged)
        return;
    paint(x, y, w, h, color);
    kit_changed(x, y, w, h);
}

/* Most text is made of one-, two- or three-pixel squares. Write the
 * common case directly when all the rows already have their background.
 * Keep clipping and untouched rows on the ordinary paint path. */
static void paint_square(int x, int y, int w, int h, uint32_t color)
{
    if (w != h || w < 1 || w > 3 || x < 0 || x > KIT_W - w || y < 0 || y > KIT_H - h ||
        plain[y] || (w > 1 && plain[y + 1]) || (w > 2 && plain[y + 2])) {
        paint(x, y, w, h, color);
        return;
    }
#ifdef KIT_TEXT_AUDIT
    kit_audit_paint(x, y, w, h);
#endif
    KIT_COUNT_PIXELS(w * h);
    uint32_t *p = canvas + y * KIT_W + x;
    p[0] = color;
    if (w > 1)
        p[1] = p[KIT_W] = p[KIT_W + 1] = color;
    if (w > 2) {
        p[2] = p[KIT_W + 2] = color;
        p[2 * KIT_W] = p[2 * KIT_W + 1] = p[2 * KIT_W + 2] = color;
    }
}

/* The letters, shared with the Wi-Fi screen. */
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define rectangle paint_square
#define string_length(s) ((int)strlen(s))
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "../../launcher/bird-label.h"
#ifdef KIT_TEXT_AUDIT
#define BIRD_WORDS_AUDIT_FALLBACK kit_audit_fallback
#endif
#define BIRD_WORDS_MEMCHR
#include "../../launcher/bird-words.h"
#undef BIRD_WORDS_MEMCHR
#ifdef KIT_TEXT_AUDIT
#undef BIRD_WORDS_AUDIT_FALLBACK
#endif
#pragma GCC diagnostic pop
#undef rectangle
#undef string_length

/* ---- The person's language (docs/LANGUAGES.md) ---- */

/* The setting and an explicit language switch use the same loader.
 * A successful file owns the strings already handed to an app. */
static bool words_done;

static bool words_read(int fd, char *out, size_t size, off_t at)
{
    while (size) {
        ssize_t n = pread(fd, out, size, at);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        size -= (size_t)n;
        out += n;
        at += n;
    }
    return true;
}

void kit_language(const char *code)
{
    words_done = true;
    words_text = words_end = words_glyphs = NULL;
    if (!*code || strchr(code, '/') || strchr(code, '.'))
        return;
    const char *folder = getenv("KIT_WORDS");
    if (!folder)
        folder = "/storage/bird-data/Bird/languages";
    char path[256];
    int n = snprintf(path, sizeof(path), "%s/%s.birdlang", folder, code);
    if (n < 0 || (size_t)n >= sizeof(path))
        return;

    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return;
    /* An app uses only the words and glyphs. Leave the menu on the card. */
    struct stat st;
    char header[20];
    u32 part[3];
    if (!fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size >= 20 && st.st_size < 1 << 20 &&
        words_read(fd, header, sizeof(header), 0) && words_header(header, (long)st.st_size, part)) {
        size_t size = part[1] + part[2];
        char *data = malloc(size);
        if (data && (!words_read(fd, data, size, 20 + part[0]) || !words_sections(data, part)))
            free(data);
    }
    close(fd);
}

static long read_text(const char *path, char *text, size_t size);

static void words_start(void)
{
    if (words_done)
        return;
    char code[8] = "";
    const char *chosen = getenv("KIT_LANGUAGE");
    if (chosen)
        memcpy(code, chosen, strnlen(chosen, sizeof(code) - 1));
    else
        read_text(KIT_LANGUAGE_FILE, code, sizeof(code));
    code[strcspn(code, "\r\n ")] = 0;
    kit_language(code);
}

const char *kit_word(const char *english)
{
    words_start();              /* also for a message without the screen */
    return english ? words_of(english) : NULL;
}

static int letters(const char *text)
{
    int n = 0;
    while (*text)
        n += words_columns(words_decode(&text));
    return n;
}

int kit_text_width(const char *text, int scale)
{
    return letters(words_of(text)) * 6 * scale;
}

/* At most n letters. Returns the x after them. */
static int draw_letters(int x, int y, int scale, uint32_t color, const char *text, int n)
{
    int from = x;
    if (paged)
        return x;
#ifdef KIT_TEXT_AUDIT
    kit_audit_begin(x, y, scale, text, n);
#endif
    while (*text && n > 0) {
        uint32_t c = words_decode(&text);
        int cells = words_columns(c);
        if (!cells)
            continue;
        if (cells > n)
            break;
        words_character(x, y, c, scale, color);
        x += cells * 6 * scale;
        n -= cells;
    }
    /* A mark stands above the letters, a wide one reaches below them. */
    kit_changed(from, y - scale, x - from, 13 * scale);
#ifdef KIT_TEXT_AUDIT
    kit_audit_end();
#endif
    return x;
}

void kit_text(int x, int y, int scale, uint32_t color, const char *text)
{
    draw_letters(x, y, scale, color, words_of(text), KIT_W);
}

int kit_text_typed(int x, int y, int scale, uint32_t color, const char *text, int n)
{
    text = words_of(text);
    draw_letters(x, y, scale, color, text, n);
    return letters(text);
}

void kit_text_cut(int x, int y, int w, int scale, uint32_t color, const char *text)
{
    text = words_of(text);
    int room = (w + scale) / (6 * scale), all = letters(text);
#ifdef KIT_TEXT_AUDIT
    if (all > room)
        kit_audit_cut(text, room > 3 ? room - 3 : 0, all);
#endif
    if (all <= room) {
        draw_letters(x, y, scale, color, text, all);
    } else if (room > 3) {
        x = draw_letters(x, y, scale, color, text, room - 3);
        draw_letters(x, y, scale, color, "...", 3);
    }
}

/* A list value also reserves this measured width for its label. Keep
 * the translated text and column count from the right-aligned draw. */
static inline __attribute__((always_inline)) int text_right_width(int right, int y, int scale,
                                                                    uint32_t color, const char *text)
{
    text = words_of(text);
    int width = letters(text) * 6 * scale;
    draw_letters(right - width + scale, y, scale, color, text, KIT_W);
    return width;
}

void kit_text_right(int right, int y, int scale, uint32_t color, const char *text)
{
    (void)text_right_width(right, y, scale, color, text);
}

void kit_text_center(int y, int scale, uint32_t color, const char *text)
{
    if (paged)
        page_text(text);
    text = words_of(text);
    draw_letters((KIT_W - letters(text) * 6 * scale + scale) / 2, y, scale, color, text, KIT_W);
}

static int hint_letters(int x, int y, uint32_t color, const char *text, int bytes)
{
    char part[128];
    snprintf(part, sizeof(part), "%.*s", bytes, text);
#if (KIT_NARROW || KIT_TALL) && defined(KIT_COMPACT_HINTS)
    /* PiP has two 26px rows. Align 24px wide glyphs with the button
     * above the ordinary baseline, keeping both inside the same row. */
    const char *at = part;
    while (*at)
        if (words_columns(words_decode(&at)) == 2) {
            y -= 3;
            break;
        }
#endif
    return draw_letters(x, y, 2, color, part, letters(part));
}
static int hint_measure(const char *text, int bytes)
{
    char part[128];
    snprintf(part, sizeof(part), "%.*s", bytes, text);
    return letters(part) * 12;
}
#define HINT_PIXEL(x, y, color) paint_square(x, y, 1, 1, color)
#define HINT_LETTERS hint_letters
#define HINT_MEASURE hint_measure
#include "../../launcher/bird-hint.h"

/* The person's button layout (bird-layout.h), read as the app opens. */
static void read_layout(void)
{
    const char *path[2] = { getenv("KIT_LAYOUT"), getenv("KIT_LAYOUT_STYLE") };
    const char *record = getenv("KIT_CONTROLS");
    if (record || (!path[0] && !path[1])) {
        char chosen[LAYOUT_RECORD_BYTES];
        int fd = open(record ? record : LAYOUT_CONTROLS_SETTING, O_RDONLY | O_CLOEXEC);
        ssize_t n = fd < 0 ? 0 : read(fd, chosen, sizeof(chosen));
        if (fd >= 0) close(fd);
        hint_layout = layout_controls(chosen, n);
        if (hint_layout) return;
    }
    char text[2][16];
    ssize_t count[2];
    for (int i = 0; i < 2; i++) {
        const char *file = path[i] ? path[i] : i ? LAYOUT_STYLE_SETTING : LAYOUT_SETTING;
        int fd = open(file, O_RDONLY | O_CLOEXEC);
        count[i] = fd < 0 ? 0 : read(fd, text[i], sizeof(text[i]));
        if (fd >= 0)
            close(fd);
    }
    hint_layout = layout_named(text[0], count[0], text[1], count[1]);
}

void kit_hint(int x, int y, uint32_t color, uint32_t behind, const char *text)
{
    text = words_of(text);
    hint_draw(x, y, color, behind, kit_look.buttons ? kit_look.button : hint_mix(color, behind, 5),
              kit_look.buttons ? kit_look.button_text : color, text);
    /* "PS" is a letter wider than the M it stands for. */
    kit_changed(x - 7, y - 5, letters(text) * 12 + 26, HINT_BUTTON);
}

int kit_hint_width(const char *text)
{
    int left, right;
    hint_span(words_of(text), &left, &right);
    return right - left;
}

void kit_hint_center(int left, int width, int y, uint32_t color, uint32_t behind, const char *text)
{
    int low, high;
    text = words_of(text);
    hint_span(text, &low, &high);
    int gap = width - (high - low);
    int x = left + (gap > 0 ? gap / 2 : 0) - low;
    hint_draw(x, y, color, behind, kit_look.buttons ? kit_look.button : hint_mix(color, behind, 5),
              kit_look.buttons ? kit_look.button_text : color, text);
    kit_changed(x + low, y - 5, high - low, 27);
}

#if KIT_NARROW || KIT_TALL
/* Draw in two rows only if one does not fit and there is a complete
 * button-group split. The caller owns its background and vertical space. */
bool kit_hint_two_lines_gap(int left, int width, int y, int gap, uint32_t color, uint32_t behind, const char *text)
{
    const char *words = words_of(text);
    if (kit_hint_width(words) <= width)
        return false;
    char first[256];
    const char *best = NULL;
    int best_width = width + 1;
    for (const char *split = words; (split = strstr(split, "  ")); ) {
        const char *right = split;
        while (*right == ' ') right++;
        size_t n = (size_t)(split - words);
        if (n < sizeof(first) && *right) {
            memcpy(first, words, n);
            first[n] = 0;
            int a = kit_hint_width(first), b = kit_hint_width(right);
            int span = a > b ? a : b;
            if (span < best_width) {
                best_width = span;
                best = split;
            }
        }
        split = right;
    }
    if (!best)
        return false;
    size_t n = (size_t)(best - words);
    memcpy(first, words, n);
    first[n] = 0;
    while (*best == ' ') best++;
    kit_hint_center(left, width, y, color, behind, first);
    kit_hint_center(left, width, y + gap, color, behind, best);
    return true;
}

bool kit_hint_two_lines(int left, int width, int y, uint32_t color, uint32_t behind, const char *text)
{
    return kit_hint_two_lines_gap(left, width, y, 24, color, behind, text);
}
#endif

int kit_button(int x, int y, uint32_t color, uint32_t behind, const char *name)
{
    int n = (int)strlen(name), w = n * 12 - 2 + (n == 1 ? 14 : 10);
    hint_button(x, y - 5, w, kit_look.buttons ? kit_look.button : hint_mix(color, behind, 5), behind);
    hint_letters(x + (w - n * 12 + 2) / 2, y, kit_look.buttons ? kit_look.button_text : color, name, n);
    kit_changed(x, y - 5, w, HINT_BUTTON);
    return x + w;
}

/* Bytes and letters of the line that starts at text and has room for n letters. */
static int line_end(const char *text, int room, int *shown)
{
    const char *at = text, *word = NULL;
    int n = 0, at_word = 0;
    while (*at && *at != '\n') {
        const char *before = at;
        bool space = *at == ' ';
        u32 c = words_decode(&at);
        int one = words_columns(c);
        /* Chinese and Japanese have no spaces: a line may also end before any
         * of their characters but a closing mark. Korean keeps its words. */
        if (one == 2 && n && c < 0xac00U && c != 0x3001U && c != 0x3002U && c != 0xff0cU &&
            c != 0xff01U && c != 0xff1fU && c != 0xff1aU && c != 0xff09U) {
            word = before;
            at_word = n;
        }
        if (space) {
            word = at;
            at_word = n;
        }
        if (n + one > room) {
            if (space) {        /* the space falls off the edge */
                *shown = n;
                return (int)(at - text);
            }
            if (word) {
                *shown = at_word;
                return (int)(word - text);
            }
            *shown = n;
            return (int)(before - text);
        }
        n += one;
    }
    *shown = n;
    return (int)(at - text) + (*at == '\n');
}

#if KIT_NARROW && defined(KIT_STATUS_SPACING)
int kit_text_wrap_spacing(int x, int y, int w, int scale, int step, uint32_t color, const char *text)
{
#else
int kit_text_wrap(int x, int y, int w, int scale, uint32_t color, const char *text)
{
/* The plain expression: the 720 build's picture-in-picture program stays byte for byte. */
#define step (11 * scale)
#endif
    int room = (w + scale) / (6 * scale);
    if (room < 2)
        room = 2;
    if (paged) {
        page_text(text);
        return y;
    }
    text = words_of(text);
    while (*text) {
        int shown, bytes = line_end(text, room, &shown);
        draw_letters(x, y, scale, color, text, shown);
        text += bytes;
        y += step;
    }
    return y;
}
#undef step

#if KIT_NARROW && defined(KIT_STATUS_SPACING)
int kit_text_wrap(int x, int y, int w, int scale, uint32_t color, const char *text)
{
    return kit_text_wrap_spacing(x, y, w, scale, 11 * scale, color, text);
}
#endif

void kit_image(int x, int y, int w, int h, const uint32_t *pixels, int stride, int scale)
{
    if (scale < 1)
        scale = 1;
    for (int row = 0; row < h; row++)
        for (int column = 0; column < w; column++) {
            uint32_t p = pixels[row * stride + column];
            if (p >> 24)
                paint(x + column * scale, y + row * scale, scale, scale, p & 0xffffff);
        }
    kit_changed(x, y, w * scale, h * scale);
}

bool kit_qr(int x, int y, int size, const char *text)
{
    static uint8_t code[qrcodegen_BUFFER_LEN_FOR_VERSION(20)];
    uint8_t work[sizeof(code)];
    /* A phone reads this from a bright panel: spend no room on repair. */
    if (!qrcodegen_encodeText(text, work, code, qrcodegen_Ecc_LOW, 1, 20, qrcodegen_Mask_AUTO, true))
        return false;
    int n = qrcodegen_getSize(code), dot = size / (n + 8);
    if (dot < 2)
        return false;
    int edge = (size - n * dot) / 2;
    paint(x, y, size, size, 0xffffff);
    for (int row = 0; row < n; row++)
        for (int column = 0; column < n; column++)
            if (qrcodegen_getModule(code, column, row))
                paint(x + edge + column * dot, y + edge + row * dot, dot, dot, 0);
    kit_changed(x, y, size, size);
    qr_shown = true;
    return true;
}

/* ---- Light ----
 *
 * After a quiet minute the panel goes to the lowest level, by the menu's own rules
 * (bird-menu-dim.h): the record holds the level to go back to, and whoever unlinks it
 * writes that level. So the volume keys, standby, bird-dim and the menu, when it comes
 * back after a crash, all know what to do with a panel that an app has dimmed. */

static enum { LIT, DIMMED, RESTING } light;     /* RESTING: nothing to do before a press */
static int64_t quiet_since;

static const char *dim_record(void)
{
    static char path[256];
    snprintf(path, sizeof(path), "%s/" MENU_DIM_NAME, KIT_RUN);
    return path;
}

static long read_text(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    long n = fd < 0 ? -1 : read(fd, text, size - 1);
    if (fd >= 0)
        close(fd);
    text[n > 0 ? n : 0] = 0;
    return n;
}

static bool write_level(const char *path, int flags, int level)
{
    char text[16];
    int fd = open(path, O_WRONLY | O_CLOEXEC | O_NOFOLLOW | flags, 0600);
    int n = snprintf(text, sizeof(text), "%d\n", level);
    bool ok = fd >= 0 && write(fd, text, (size_t)n) == n;
    if (fd >= 0)
        close(fd);
    return ok;
}

static void dim(void)
{
    char text[16];
    light = RESTING;
    if (menu_dim_turned_off(text, read_text(KIT_DIMMING, text, sizeof(text))) ||
        read_text(KIT_LIGHT, text, sizeof(text)) <= 0)
        return;
    int level = atoi(text);
    /* The record first: a killed app must not leave a dark panel nobody can explain. */
    if (level <= (int)MENU_DIM_RAW || !write_level(dim_record(), O_CREAT | O_EXCL, level))
        return;
    if (write_level(KIT_LIGHT, 0, MENU_DIM_RAW))
        light = DIMMED;
    else
        unlink(dim_record());
}

void kit_light(void)
{
    char text[16];
    if (light == DIMMED && read_text(dim_record(), text, sizeof(text)) > 0 &&
        atoi(text) > 0 && !unlink(dim_record()))
        write_level(KIT_LIGHT, 0, atoi(text));
    light = LIT;
    quiet_since = kit_now();
}

/* ---- Buttons ---- */

static int pad = -1, keyboards[KEYBOARDS], plugs = -1, standby_watch = -1;
static bool wants_keyboard, held[KIT_BUTTONS], shift, ctrl, caps, dropped;
static int repeat_code, center[4], reach[4];
#define MENU_TAP_MS 500     /* as in the menu and in games */
static int volume = -2;     /* the volume keys, from the first press of Menu */
static bool menu_tap;
static int64_t menu_up_at;
static bool repeat_char;
static int64_t repeat_at;
static volatile sig_atomic_t quit, posted;
static bool own_pair, left_by_pair;
static struct pollfd *watched;
static int watched_count;
static void (*watched_ready)(void *);
static void *watched_data;
static struct input_event queue[64];
static int queued, queue_at, queue_source;
static struct kit_event pending[8];     /* one input event can mean several */
static bool stamped;
static int64_t menu_at;
static int pendings;

static struct kit_event (*outer_wait)(int, void *);
static void *outer_data;

static void open_window(struct kit_event (*wait)(int, void *), void *data)
{
    words_start();
    themed = false;
    kit_look = (struct bird_look)BIRD_LOOK_APPS;
    read_layout();
    outer_wait = wait;
    outer_data = data;
    /* A window can copy rows straight to its surface. Keep a previously
     * exposed canvas valid across a reopen, just as across a clear. */
    if (!exposed)
        for (int x = 0; x < KIT_W; x++)
            background[x] = KIT_BACK;
}

void kit_open_inside(struct kit_event (*wait)(int, void *), void *data)
{
    open_window(wait, data);
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
}

void kit_open_inside_page(struct kit_event (*wait)(int, void *), void *data, const char *title)
{
    open_window(wait, data);
    kit_page(title);
}

int64_t kit_menu_at(void)
{
    return menu_at;
}

int64_t kit_now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void on_signal(int number)
{
    (void)number;
    quit = 1;
}

static bool device_name(int event, char *name, size_t size)
{
    char path[64];
    snprintf(path, sizeof(path), "/sys/class/input/event%d/device/name", event);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, name, size - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    name[n - (name[n - 1] == '\n')] = 0;
    return true;
}

static int open_event(int event)
{
    char path[32];
    snprintf(path, sizeof(path), "/dev/input/event%d", event);
    return open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
}

/* Names come from sysfs: opening and closing a device waits for its readers. */
static int open_pad(void)
{
    const char *test = getenv("KIT_PAD");
    char name[128];
    if (test)
        return open(test, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    for (int i = -1; i < PAD_SCAN_COUNT; i++) {
        int event = i < 0 ? PAD_EVENT : i;
        if (device_name(event, name, sizeof(name)) && !strcmp(name, PAD_NAME))
            return open_event(event);
    }
    return -1;
}

static bool volume_pressed(void)
{
    struct input_event events[16];
    bool pressed = false;
    ssize_t n;
    if (volume == -2) {
        const char *test = getenv("KIT_VOLUME");
        char name[128];
        volume = test ? open(test, O_RDWR | O_NONBLOCK | O_CLOEXEC) : -1;
        for (int event = 0; !test && volume < 0 && event < PAD_SCAN_COUNT; event++)
            if (device_name(event, name, sizeof(name)) && !strcmp(name, "gpio-keys-volume"))
                volume = open_event(event);
    }
    while (volume >= 0 && (n = read(volume, events, sizeof(events))) > 0)
        for (size_t i = 0; i < (size_t)n / sizeof(*events); i++)
            pressed |= events[i].type == EV_KEY && events[i].value == 1;
    return pressed;
}

/* A keyboard has the letters. Its key bits are words of hex, highest first. */
static bool is_keyboard(int event)
{
    char path[80], bits[512];
    snprintf(path, sizeof(path), "/sys/class/input/event%d/device/capabilities/key", event);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, bits, sizeof(bits) - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    bits[n] = 0;
    char *last = strrchr(bits, ' ');
    unsigned long low = strtoul(last ? last + 1 : bits, NULL, 16);
    return low >> KEY_Q & 1 && low >> KEY_A & 1 && low >> KEY_ENTER & 1;
}

static void open_keyboards(void)
{
    int n = 0;
    for (int i = 0; i < KEYBOARDS; i++) {
        if (keyboards[i] >= 0)
            close(keyboards[i]);
        keyboards[i] = -1;
    }
    for (int event = 0; event < PAD_SCAN_COUNT && n < KEYBOARDS; event++)
        if (is_keyboard(event) && (keyboards[n] = open_event(event)) >= 0)
            n++;
    shift = ctrl = false;
}

bool kit_open(int flags)
{
    int fd = open(KIT_FB, O_RDWR | O_CLOEXEC);
    if (fd < 0)
        return false;
    bool ok = kit_open_on(fd, flags);
    close(fd);
    return ok;
}

bool kit_open_on(int fd, int flags)
{
    struct sigaction action = { .sa_handler = on_signal };
    void *map = mmap(NULL, sizeof(canvas), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (map == MAP_FAILED)
        return false;
    pad = open_pad();
    /* Presses stamped by the clock of kit_now (kit_menu_at). At once: changing it
     * drops what already waits. */
    int clock = CLOCK_BOOTTIME;
    stamped = pad >= 0 && !ioctl(pad, EVIOCSCLOCKID, &clock);
    if (pad < 0) {
        munmap(map, sizeof(canvas));
        return false;
    }
    panel = map;
    themed = (flags & KIT_THEMED) != 0;
    if (themed)
        bird_look_read(&kit_look, KIT_LOOK);
    else
        kit_look = (struct bird_look)BIRD_LOOK_APPS;
    read_layout();
    for (int i = 0; i < 4; i++) {
        static const int axis[4] = { ABS_X, ABS_Y, ABS_RX, ABS_RY };
        struct input_absinfo info = { .minimum = -32768, .maximum = 32767 };
        ioctl(pad, EVIOCGABS(axis[i]), &info);
        center[i] = (info.minimum + info.maximum) / 2;
        reach[i] = (info.maximum - info.minimum) / 2;
    }
    for (int i = 0; i < KEYBOARDS; i++)
        keyboards[i] = -1;
    wants_keyboard = flags & KIT_KEYBOARD;
    if (wants_keyboard) {
        plugs = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
        if (plugs >= 0)
            inotify_add_watch(plugs, "/dev/input", IN_CREATE | IN_DELETE);
        open_keyboards();
    }
    light = access(dim_record(), F_OK) ? LIT : DIMMED;
    quiet_since = kit_now();
    quit = posted = 0;
    left_by_pair = false;
    /* Opened again after another program had the buttons: nobody told us what was let go. */
    memset(held, 0, sizeof(held));
    repeat_code = 0;
    dropped = false;
    words_start();
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGHUP, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
    exposed = false;
    for (int x = 0; x < KIT_W; x++)
        background[x] = KIT_BACK;
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    return true;
}

void kit_close(void)
{
    kit_show();
    if (panel)
        kit_light();
    grab_wanted = grabbed = false;
#ifdef BIRD_DEVICE_NO_STICKS
    dpad_change = NULL;
#endif
    outer_wait = NULL;
    if (panel)
        munmap((void *)panel, sizeof(canvas));
    panel = NULL;
    for (int i = 0; i < KEYBOARDS && wants_keyboard; i++)
        if (keyboards[i] >= 0)
            close(keyboards[i]);
    wants_keyboard = false;
    int *all[] = { &pad, &plugs, &standby_watch };
    for (int i = 0; i < 3; i++) {
        if (*all[i] >= 0)
            close(*all[i]);
        *all[i] = -1;
    }
}

bool kit_held(enum kit_button button)
{
    return held[button];
}

void kit_post(void)
{
    posted = 1;
}

void kit_watch(struct pollfd *files, int count, void (*ready)(void *), void *data)
{
    watched = files;
    watched_count = files && ready ? count : 0;
    watched_ready = ready;
    watched_data = data;
}

static void push(enum kit_type type, int code)
{
    if (type != KIT_RELEASE)
        kit_light();
    if (pendings < (int)(sizeof(pending) / sizeof(*pending)))
        pending[pendings++] = (struct kit_event){ (int)type, code };
}

static bool volume_pressed(void);

/* Menu is told as pressed when it is let go after a tap: not when it was held
 * longer, and not when another button or a volume key came while it was down.
 * With a volume key it changes the brightness, and nothing else may happen. */
static void menu_button(bool down)
{
    if (down) {
        menu_tap = true;
        for (int i = 0; i < KIT_BUTTONS; i++)
            menu_tap &= i == KIT_MENU || !held[i] || i >= KIT_STICK_UP;
        (void)volume_pressed();     /* what came before does not count */
        kit_light();
    } else if (menu_tap && menu_up_at - menu_at <= MENU_TAP_MS && !volume_pressed()) {
        push(KIT_PRESS, KIT_MENU);
        push(KIT_RELEASE, KIT_MENU);
    }
}

static void set_button(int button, bool down)
{
    if (held[button] == down)
        return;
    held[button] = down;
    if (button == KIT_MENU) {
        menu_button(down);
        return;
    }
    if (down && button < KIT_STICK_UP)
        menu_tap = false;
    push(down ? KIT_PRESS : KIT_RELEASE, button);
    if (down) {
        repeat_code = button;
        repeat_char = false;
        repeat_at = kit_now() + REPEAT_DELAY;
    } else if (!repeat_char && repeat_code == button)
        repeat_code = 0;
}

int kit_button_of(int code)
{
    switch (layout_code(hint_layout, code)) {
    case BTN_DPAD_UP: return KIT_UP;
    case BTN_DPAD_DOWN: return KIT_DOWN;
    case BTN_DPAD_LEFT: return KIT_LEFT;
    case BTN_DPAD_RIGHT: return KIT_RIGHT;
    case BTN_EAST: return KIT_A;
    case BTN_SOUTH: return KIT_B;
    /* Printed letters, not the kernel's idea of them (REGRESSION_BASELINES.md, Favorites).
     * The input tester says the opposite: HANDHELD_CHECKS.md, app kit. */
    case BTN_WEST: return KIT_X;
    case BTN_NORTH: return KIT_Y;
    case BTN_TL: return KIT_L1;
    case BTN_TR: return KIT_R1;
    case BTN_TL2: return KIT_L2;
    case BTN_TR2: return KIT_R2;
    case BTN_THUMBL: return KIT_L3;
    case BTN_THUMBR: return KIT_R3;
    case BTN_SELECT: return KIT_SELECT;
    case BTN_START: return KIT_START;
    case BTN_MODE: return KIT_MENU;
    }
    return KIT_NO_BUTTON;
}

/* A stick is a button past two thirds of its way, until it is back at half. */
static void stick(int axis, int value)
{
    static const int less[4] = { KIT_STICK_LEFT, KIT_STICK_UP, KIT_STICK2_LEFT, KIT_STICK2_UP };
    static const int more[4] = { KIT_STICK_RIGHT, KIT_STICK_DOWN, KIT_STICK2_RIGHT, KIT_STICK2_DOWN };
    int64_t far = (int64_t)(value - center[axis]) * 6;
    set_button(less[axis], far < -(int64_t)reach[axis] * (held[less[axis]] ? 3 : 4));
    set_button(more[axis], far > (int64_t)reach[axis] * (held[more[axis]] ? 3 : 4));
}

/* A US keyboard. The kernel's codes for the main block are in rows. */
static int character_of(int code)
{
    static const char plain[] = "\0\0331234567890-=\b\tqwertyuiop[]\n\0asdfghjkl;'`\0\\zxcvbnm,./";
    static const char shifted[] = "\0\033!@#$%^&*()_+\b\tQWERTYUIOP{}\n\0ASDFGHJKL:\"~\0|ZXCVBNM<>?";
    switch (code) {
    case KEY_BACKSPACE: return KIT_KEY_DELETE;
    case KEY_ENTER: case KEY_KPENTER: return KIT_KEY_ENTER;
    case KEY_TAB: return KIT_KEY_TAB;
    case KEY_ESC: return KIT_KEY_ESCAPE;
    case KEY_SPACE: return ' ';
    case KEY_UP: return KIT_KEY_UP;
    case KEY_DOWN: return KIT_KEY_DOWN;
    case KEY_LEFT: return KIT_KEY_LEFT;
    case KEY_RIGHT: return KIT_KEY_RIGHT;
    case KEY_HOME: return KIT_KEY_HOME;
    case KEY_END: return KIT_KEY_END;
    case KEY_PAGEUP: return KIT_KEY_PAGE_UP;
    case KEY_PAGEDOWN: return KIT_KEY_PAGE_DOWN;
    case KEY_DELETE: return KIT_KEY_FORWARD_DELETE;
    }
    if (code <= 0 || code >= (int)sizeof(plain) - 1)
        return 0;
    int c = plain[code];
    bool letter_key = c >= 'a' && c <= 'z';
    if (ctrl)
        return letter_key ? c - 'a' + 1 : c == '[' ? 27 : c == '\\' ? 28 : c;
    return shift != (caps && letter_key) ? shifted[code] : c;
}

static void keyboard_event(const struct input_event *e)
{
    if (e->type != EV_KEY)
        return;
    switch (e->code) {
    case KEY_LEFTSHIFT: case KEY_RIGHTSHIFT: shift = e->value; return;
    case KEY_LEFTCTRL: case KEY_RIGHTCTRL: ctrl = e->value; return;
    case KEY_CAPSLOCK: caps ^= e->value == 1; return;
    }
    if (e->value == 2)
        return;                 /* the kit repeats by itself */
    int c = character_of(e->code);
    if (e->value && c) {
        push(KIT_CHAR, c);
        repeat_code = c;
        repeat_char = true;
        repeat_at = kit_now() + REPEAT_DELAY;
    } else if (!e->value && repeat_char)
        repeat_code = 0;
}

/* Who saw a button go down has to see it come up, so only between two presses. */
static void try_grab(void)
{
    if (!nothing_held(pad) || ioctl(pad, EVIOCGRAB, 1))
        return;
    if (nothing_held(pad)) {
        grab_wanted = false;
        grabbed = true;
    } else
        ioctl(pad, EVIOCGRAB, 0);
}

void kit_keep_pair(void)
{
    own_pair = true;
}

bool kit_left_by_pair(void)
{
    return left_by_pair;
}

void kit_grab(void)
{
    grab_wanted = true;
    try_grab();
}

void kit_forget(void)
{
    struct input_event events[32];
    while (read(pad, events, sizeof(events)) > 0) {}
    memset(held, 0, sizeof(held));
    repeat_code = 0;
    menu_tap = dropped = false;
    quiet_since = kit_now();
}

static bool in_standby(void)
{
    char path[256];
    snprintf(path, sizeof(path), "%s/standby.state", KIT_RUN);
    return !access(path, F_OK);
}

int kit_ungrab(int *codes, int most)
{
    unsigned char keys[KEY_CNT / 8] = {0};
    int n = 0;
    if (!grabbed) {
        grab_wanted = false;
        return 0;
    }
    bool bag = in_standby();
    /* Nothing between these two: what goes down there would be told to nobody. */
    bool known = ioctl(pad, EVIOCGKEY(sizeof(keys)), keys) >= 0;
    ioctl(pad, EVIOCGRAB, 0);
    grabbed = false;
    for (int code = 0; known && !bag && code < KEY_CNT && n < most; code++) {
        int button = keys[code / 8] >> code % 8 & 1 ? kit_button_of(code) : KIT_NO_BUTTON;
        if (button != KIT_NO_BUTTON && (!held[button] || button == KIT_SELECT || button == KIT_START))
            codes[n++] = code;
    }
    return n;
}

static void pad_event(const struct input_event *e)
{
    if (e->type == EV_SYN && grab_wanted)
        try_grab();
    if (e->type == EV_SYN && e->code == SYN_DROPPED) {
        dropped = true;         /* events were lost: let go of everything */
        menu_tap = false;
        for (int i = 0; i < KIT_BUTTONS; i++)
            held[i] = false;
        repeat_code = 0;
    } else if (e->type == EV_SYN)
        dropped = false;
    else if (dropped)
        return;
    else if (e->type == EV_KEY && e->value != 2) {
        int button = kit_button_of(e->code);
#ifdef BIRD_DEVICE_NO_STICKS
        /* A native screen owns the shortcut here. A game menu that has
         * grabbed the pad, or a window under the kiosk, has its own owner.
         * Ignore the chord's X instead of editing the current text. */
        if (e->code == BTN_WEST && e->value && held[KIT_MENU]) {
            menu_tap = false;
            if (grabbed && dpad_change) {
                dpad_change();
                /* Stop here even when the entire chord came in a single read. */
                push(KIT_POSTED, 0);
            } else if (!grabbed && !grab_wanted && access(BIRD_DPAD_OSD, F_OK) && errno == ENOENT) {
                (void)pad_update(PAD_TOGGLE, NULL);
            }
            return;
        }
#endif
        if (button == KIT_MENU) {       /* by the kernel's stamps: the app may be late */
            int64_t at = stamped && !queue_source ?
                         (int64_t)e->input_event_sec * 1000 + e->input_event_usec / 1000 : kit_now();
            if (e->value)
                menu_at = at;
            else
                menu_up_at = at;
        }
        if (button)
            set_button(button, e->value);
        /* Every screen leaves with the two buttons that leave a game. */
        if (e->value && !own_pair && held[KIT_SELECT] && held[KIT_START])
            quit = 1, left_by_pair = true;
    } else if (e->type == EV_ABS) {
        int axis = e->code == ABS_X ? 0 : e->code == ABS_Y ? 1 : e->code == ABS_RX ? 2 :
                   e->code == ABS_RY ? 3 : -1;
        if (axis >= 0)
            stick(axis, e->value);
    }
}

/* Reads one device's next events. False: it is gone. */
static bool fill_queue(int fd, int source)
{
    ssize_t n = read(fd, queue, sizeof(queue));
    if (n < 0)
        return errno == EAGAIN || errno == EINTR;
    if (n == 0)
        return false;
    queued = (int)(n / (ssize_t)sizeof(*queue));
    queue_at = 0;
    /* Standby takes the buttons from everybody, but not from who has them alone:
     * what is pressed in a bag does nothing here. */
    if (!source && grabbed && in_standby()) {
        queue[0] = (struct input_event){ .type = EV_SYN, .code = SYN_DROPPED };
        queue[1] = (struct input_event){ .type = EV_SYN, .code = SYN_REPORT };
        queued = 2;
    }
    queue_source = source;
    return true;
}

/* Tells when standby ends, or when something else lit the panel. */
static bool watch_run(void)
{
    if (standby_watch < 0) {
        standby_watch = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
        inotify_add_watch(standby_watch, KIT_RUN, IN_DELETE | IN_MOVED_FROM);
    }
    return standby_watch >= 0;
}

/* Milliseconds until the panel dims, or -1. Dims it when that is now. */
static int rest_light(void)
{
    if (light != LIT)
        return -1;
    int64_t left = quiet_since + (int64_t)KIT_DIM_AFTER * (qr_shown ? QR_DIM_AFTER : 1) - kit_now();
    if (left > 0)
        return (int)left;
    /* Watch first, so that nobody can light it unseen. Standby owns the light
     * while it lasts, and its end starts a new minute. */
    if (watch_run() && in_standby())
        light = RESTING;
    else
        dim();
    return -1;
}

struct kit_event kit_wait(int limit_ms)
{
    int64_t end = limit_ms < 0 ? INT64_MAX : kit_now() + limit_ms;
    bool asleep = false;
    if (outer_wait)
        return outer_wait(limit_ms, outer_data);
    if (paged)
        return page_wait(limit_ms);
    kit_show();
    for (;;) {
        if (quit)
            return (struct kit_event){ KIT_QUIT, 0 };
        if (posted) {
            posted = 0;
            return (struct kit_event){ KIT_POSTED, 0 };
        }
        while (!pendings && queue_at < queued) {
            const struct input_event *e = &queue[queue_at++];
            queue_source ? keyboard_event(e) : pad_event(e);
        }
        if (pendings) {
            struct kit_event event = pending[0];
            memmove(pending, pending + 1, (size_t)--pendings * sizeof(*pending));
            return event;
        }
        int rest = asleep ? -1 : rest_light();
        int64_t now = kit_now();
        int64_t until = repeat_code && repeat_at < end ? repeat_at : end;
        struct pollfd files[3 + KEYBOARDS + 32];
        int n = 0, extra = watched_count > 32 ? 32 : watched_count;
        files[n++] = (struct pollfd){ .fd = pad, .events = POLLIN };
        files[n++] = (struct pollfd){ .fd = (asleep || light != LIT) && watch_run() ? standby_watch : -1, .events = POLLIN };
        files[n++] = (struct pollfd){ .fd = plugs, .events = POLLIN };
        for (int i = 0; i < KEYBOARDS; i++)
            files[n++] = (struct pollfd){ .fd = wants_keyboard ? keyboards[i] : -1, .events = POLLIN };
        for (int i = 0; i < extra; i++) {
            files[n] = watched[i];
            files[n++].revents = 0;
        }
        int wait = asleep || until == INT64_MAX ? -1 : until <= now ? 0 :
                   until - now > 1000000000 ? 1000000000 : (int)(until - now);
        bool for_light = rest >= 0 && (wait < 0 || rest < wait);
        if (for_light)
            wait = rest;
        int ready = poll(files, (nfds_t)n, wait);
        if (ready < 0) {
            if (errno == EINTR)
                continue;
            return (struct kit_event){ KIT_QUIT, 0 };
        }
        if (files[0].revents && !fill_queue(pad, 0))
            return (struct kit_event){ KIT_QUIT, 0 };
        if (files[1].revents) {
            char drop[1024];
            while (read(standby_watch, drop, sizeof(drop)) > 0) {}
            asleep = asleep && in_standby();
            if (light != LIT && !in_standby() && access(dim_record(), F_OK)) {
                light = LIT;
                quiet_since = kit_now();
            }
        }
        if (files[2].revents) {
            char drop[1024];
            while (read(plugs, drop, sizeof(drop)) > 0) {}
            usleep(100000);     /* sysfs and the node's rights */
            open_keyboards();
            continue;
        }
        for (int i = 0; i < KEYBOARDS && queue_at >= queued; i++)
            if (files[3 + i].revents && !fill_queue(keyboards[i], 1)) {
                close(keyboards[i]);
                keyboards[i] = -1;
            }
        if (extra) {
            bool any = false;
            for (int i = 0; i < extra && i < watched_count; i++) {
                watched[i].revents = files[3 + KEYBOARDS + i].revents;
                any |= watched[i].revents != 0;
            }
            if (any) {
                watched_ready(watched_data);
                kit_show();
            }
        }
        if (asleep || queue_at < queued)
            continue;
        /* A file that is ready all the time may not hold up a repeat or a time limit. */
        now = kit_now();
        if (repeat_code && now >= repeat_at && repeat_at < end) {
            repeat_at = now + REPEAT_EVERY;
            quiet_since = now;
            return (struct kit_event){ repeat_char ? KIT_CHAR : KIT_REPEAT, repeat_code };
        }
        if (now >= end) {
            /* Nobody sees a clock that ticks with the lid closed. */
            if (!in_standby())
                return (struct kit_event){ KIT_TIME, 0 };
            /* It may have ended between the look and the watch. */
            asleep = watch_run() && in_standby();
            if (!asleep)
                return (struct kit_event){ KIT_TIME, 0 };
        }
    }
}

struct kit_event kit_wait_press(int limit_ms)
{
    int64_t end = kit_now() + limit_ms;
    for (;;) {
        int left = limit_ms;
        if (limit_ms > 0) {
            int64_t rest = end - kit_now();
            left = rest > 0 ? (int)rest : 0;
        }
        struct kit_event e = kit_wait(left);
        bool direction = (e.code >= KIT_UP && e.code <= KIT_RIGHT) || e.code >= KIT_STICK_UP;
        if (e.type != KIT_RELEASE && (e.type != KIT_REPEAT || direction))
            return e;
    }
}

/* ---- The usual screen ---- */

void kit_page(const char *title)
{
    if (paged) {                /* the menu says where it is */
        page_clear();
        return;
    }
    kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
    qr_shown = false;
    if (themed)
        kit_fill(50, 18, WIDE, 46, KIT_BAR);
    kit_text_cut(66, 26, WIDE - 30, 3, themed ? KIT_BAR_TEXT : KIT_TEXT, words_of(title));
}

static void one_line(int y, uint32_t color, const char *text)
{
    kit_fill(0, y - 4, KIT_W, 26, KIT_BACK);
    kit_text_cut(50, y, WIDE, 2, color, words_of(text));
}

#if KIT_NARROW
void kit_status_margin(const char *text, int margin)
{
#ifdef KIT_PAGE
    page_line(0, text);
#endif
    kit_fill(0, 400, KIT_W, 26, KIT_BACK);
    kit_text_cut(margin, 404, KIT_W - 2 * margin, 2, KIT_QUIET, words_of(text));
}
#endif

void kit_status(const char *text)
{
#ifdef KIT_PAGE
    page_line(0, text);
#endif
    one_line(KIT_H - 76, KIT_QUIET, text);
}

/* For two complete lines of single-cell text, only paint the runs of
 * changed characters. Use the ordinary painter for clipping, translation
 * and glyphs that can cross a cell boundary. */
void kit_status_change(const char *before, const char *text)
{
    if (paged || words_of(before) != before || words_of(text) != text) {
        kit_status(text);
        return;
    }
    int n = 0;
    while (before[n] >= ' ' && before[n] <= '~' && text[n] >= ' ' && text[n] <= '~')
        n++;
    if (before[n] || text[n] || n > (WIDE + 2) / 12) {
        kit_status(text);
        return;
    }
    for (int i = 0; i < n;) {
        if (before[i] == text[i]) {
            i++;
            continue;
        }
        int start = i;
        while (i < n && before[i] != text[i])
            i++;
        int x = 50 + start * 12;
        kit_fill(x, KIT_H - 80, (i - start) * 12, 26, KIT_BACK);
        draw_letters(x, KIT_H - 76, 2, KIT_QUIET, text + start, i - start);
    }
}

void kit_help(const char *text)
{
#ifdef KIT_PAGE
    page_line(1, text);
#endif
#if BIRD_DEVICE_FB_WIDTH < 720U
    /* Clear both rows even when the next hint fits one. */
    kit_fill(0, KIT_H - 54, KIT_W, 54, KIT_BACK);
    if (kit_hint_two_lines(0, KIT_W, KIT_H - 49, KIT_BAR, KIT_BACK, text))
        return;
#else
    kit_fill(0, KIT_H - 45, KIT_W, 27, KIT_BACK);
#endif
    kit_hint_center(0, KIT_W, KIT_H - 40, KIT_BAR, KIT_BACK, text);
}

void kit_progress(int y, int done, int all)
{
    int w = all > 0 ? (int)((int64_t)WIDE * (done < 0 ? 0 : done > all ? all : done) / all) : 0;
    kit_fill(50, y, w, 20, KIT_ACTIVE);
    kit_fill(50 + w, y, WIDE - w, 20, KIT_PANEL);
}

static void list_defaults(struct kit_list *l)
{
    if (!l->y) l->y = 80;
    if (!l->scale) l->scale = 3;
    if (!l->rows) l->rows = (KIT_H - 84 - l->y) / (l->scale == 3 ? 44 : 32);
    if (l->selected >= l->count) l->selected = l->count - 1;
    if (l->selected < 0) l->selected = 0;
    if (l->top > l->count - l->rows) l->top = l->count - l->rows;
    if (l->top < 0) l->top = 0;
    if (l->selected < l->top) l->top = l->selected;
    if (l->selected >= l->top + l->rows) l->top = l->selected - l->rows + 1;
}

void kit_list_row(struct kit_list *l, int row)
{
    list_defaults(l);
    if (row < l->top || row >= l->top + l->rows)
        return;
    int height = l->scale == 3 ? 44 : 32, y = l->y + (row - l->top) * height;
#if KIT_NARROW && defined(KIT_PROFILE_LIST)
    int margin = l->margin ? l->margin : 50;
#else
    const int margin = 50;
#endif
    int wide = KIT_W - 2 * margin;
    if (row >= l->count) {
        kit_fill(margin, y, wide + 12, height, KIT_BACK);
        return;
    }
    bool on = row == l->selected;
    int room = wide - 24, text_y = y + (height - 4 - 7 * l->scale) / 2;
    kit_fill(margin, y, wide, height - 4, on ? KIT_ACTIVE : KIT_BACK);
    const char *value = l->value ? l->value(l->data, row) : NULL;
    if (value && *value) {
        char copy[64];          /* label() may reuse value()'s buffer */
        size_t n = strnlen(value, sizeof(copy) - 1);
        memcpy(copy, value, n);
        copy[n] = 0;
#if (KIT_NARROW || KIT_TALL) && defined(KIT_PICTURE_LIST)
        if (l->stack_long_value && height == 44 &&
            kit_text_width(l->label(l->data, row), l->scale) +
                kit_text_width(copy, l->scale) + 6 * l->scale > room) {
            /* Two complete lines, still ordinary glyph proportions. */
            kit_text_cut(margin + 12, y + 2, room, 2, on ? KIT_ACTIVE_TEXT : KIT_TEXT,
                         l->label(l->data, row));
            kit_text_right(KIT_W - margin - 12, y + 18, 2, on ? KIT_ACTIVE_TEXT : KIT_QUIET, copy);
            return;
        }
#endif
        room -= text_right_width(KIT_W - margin - 12, text_y, l->scale,
                                 on ? KIT_ACTIVE_TEXT : KIT_QUIET, copy) + 6 * l->scale;
    }
    kit_text_cut(margin + 12, text_y, room, l->scale, on ? KIT_ACTIVE_TEXT : KIT_TEXT, l->label(l->data, row));
}

void kit_list_draw(struct kit_list *l)
{
#ifdef KIT_PAGE
    page_list(l);
#endif
    if (paged)
        return;
    list_defaults(l);
    for (int i = 0; i < l->rows; i++)
        kit_list_row(l, l->top + i);
    /* Where this page is in a longer list. */
    int height = l->rows * (l->scale == 3 ? 44 : 32) - 4;
#if KIT_NARROW && defined(KIT_PROFILE_LIST)
    int margin = l->margin ? l->margin : 50;
#else
    const int margin = 50;
#endif
    kit_fill(KIT_W - margin + 6, l->y, 6, height, l->count > l->rows ? KIT_PANEL : KIT_BACK);
    if (l->count > l->rows) {
        int size = height * l->rows / l->count;
        if (size < 12)
            size = 12;
        kit_fill(KIT_W - margin + 6, l->y + (height - size) * l->top / (l->count - l->rows), 6, size, KIT_QUIET);
    }
}

bool kit_list_event(struct kit_list *l, struct kit_event e)
{
    if (paged || (e.type != KIT_PRESS && e.type != KIT_REPEAT) || l->count < 1)
        return false;
    list_defaults(l);
    int was = l->selected, top = l->top, now = was;
    switch (e.code) {
    case KIT_UP: case KIT_STICK_UP: now--; break;
    case KIT_DOWN: case KIT_STICK_DOWN: now++; break;
    case KIT_LEFT: case KIT_STICK_LEFT: now -= l->rows; break;
    case KIT_RIGHT: case KIT_STICK_RIGHT: now += l->rows; break;
    default: return false;
    }
    /* A new press at an end goes round. Holding stops there. */
    bool step = e.code == KIT_UP || e.code == KIT_DOWN || e.code == KIT_STICK_UP || e.code == KIT_STICK_DOWN;
    if (now < 0)
        now = step && e.type == KIT_PRESS ? l->count - 1 : 0;
    if (now >= l->count)
        now = step && e.type == KIT_PRESS ? 0 : l->count - 1;
    if (!step && now / l->rows != was / l->rows)
        l->top = now / l->rows * l->rows;
    l->selected = now;
    list_defaults(l);
    if (l->top != top)
        kit_list_draw(l);
    else if (now != was) {
        kit_list_row(l, was);
        kit_list_row(l, now);
    }
    return true;
}

/* ---- Text that grows ---- */

#define LOG_BYTES 65536
#define LOG_LINES 8192

static int log_rows(const struct kit_log *l)
{
    return l->h / (11 * l->scale);
}

static int log_room(const struct kit_log *l)
{
    int room = (l->w + l->scale) / (6 * l->scale);
    return room < 1 ? 1 : room;
}

/* Finds the lines again from one on, which is where new text went. */
static void log_wrap(struct kit_log *l, int from)
{
    int at = l->line[from], shown;
    l->lines = from;
    while (l->lines < LOG_LINES - 1) {
        l->line[l->lines++] = at;
        int n = line_end(l->text + at, log_room(l), &shown);
        at += n;
        if (at >= l->length && (n == 0 || l->text[at - 1] != '\n'))
            break;
    }
    l->line[l->lines] = l->length;
}

static void log_line(struct kit_log *l, int row, int line)
{
    int y = l->y + row * 11 * l->scale, shown;
    kit_fill(l->x, y, l->w, 11 * l->scale, KIT_BACK);
    if (line >= l->lines)
        return;
    line_end(l->text + l->line[line], log_room(l), &shown);
    draw_letters(l->x, y, l->scale, l->color, l->text + l->line[line], shown);
}

static int log_top(struct kit_log *l)
{
    int most = l->lines - log_rows(l);
    if (most < 0)
        most = 0;
    if (l->back > most)
        l->back = most;
    return most - l->back;
}

void kit_log_draw(struct kit_log *l)
{
    l->shown = l->text ? log_top(l) : 0;
    for (int row = 0; row < log_rows(l); row++)
        log_line(l, row, l->shown + row);
}

void kit_log_add(struct kit_log *l, const char *text)
{
    int more = (int)strlen(text);
    if (!l->scale) l->scale = 2;
    if (!l->color) l->color = KIT_TEXT;
    if (!l->text) {
        l->text = malloc(LOG_BYTES + 1);
        l->line = malloc(LOG_LINES * sizeof(int));
        if (!l->text || !l->line) {
            kit_log_free(l);
            return;
        }
        l->text[0] = 0;
        l->length = l->lines = l->line[0] = 0;
    }
    if (more > LOG_BYTES / 2) {
        text += more - LOG_BYTES / 2;
        more = LOG_BYTES / 2;
    }
    bool moved = false;
    if (l->length + more > LOG_BYTES || l->lines > LOG_LINES - 1024) {
        /* Forget the older half, from the start of a line. */
        int cut = l->line[l->lines / 2];
        memmove(l->text, l->text + cut, (size_t)(l->length - cut + 1));
        l->length -= cut;
        l->line[0] = 0;
        l->lines = 0;
        moved = true;
    }
    memcpy(l->text + l->length, text, (size_t)more + 1);
    l->length += more;
    int from = moved || !l->lines ? 0 : l->lines - 1, before = l->lines;
    log_wrap(l, from);
    if (l->back) {              /* the person is reading further up */
        l->back += l->lines - before;
        if (moved)
            kit_log_draw(l);
        return;
    }
    int top = log_top(l), rows = log_rows(l), up = top - l->shown;
    if (moved || up >= rows || up < 0) {
        kit_log_draw(l);
        return;
    }
    if (up > 0) {               /* move what stays, draw what is new */
        int step = up * 11 * l->scale, height = rows * 11 * l->scale;
        kit_rows(l->y, height);
        for (int y = l->y; y < l->y + height - step; y++)
            memmove(canvas + y * KIT_W + l->x, canvas + (y + step) * KIT_W + l->x, (size_t)l->w * 4);
        kit_changed(l->x, l->y, l->w, height);
    }
    l->shown = top;
    for (int line = from; line < l->lines || line - top < rows; line++) {
        if (line - top >= rows)
            break;
        if (line >= top && (line < l->lines || line - top >= rows - up))
            log_line(l, line - top, line);
        else if (line >= l->lines)
            break;
    }
}

bool kit_log_event(struct kit_log *l, struct kit_event e)
{
    if ((e.type != KIT_PRESS && e.type != KIT_REPEAT) || !l->text)
        return false;
    int step = e.code == KIT_UP || e.code == KIT_STICK_UP ? 1 :
               e.code == KIT_DOWN || e.code == KIT_STICK_DOWN ? -1 :
               e.code == KIT_LEFT ? log_rows(l) - 1 : e.code == KIT_RIGHT ? 1 - log_rows(l) : 0;
    if (!step)
        return false;
    l->back += step;
    if (l->back < 0)
        l->back = 0;
    if (log_top(l) != l->shown)
        kit_log_draw(l);
    return true;
}

void kit_log_free(struct kit_log *l)
{
    free(l->text);
    free(l->line);
    l->text = NULL;
    l->line = NULL;
    l->length = l->lines = l->back = l->shown = 0;
}

/* ---- Boxes ---- */

#define BOX_X ((KIT_W - BOX_W) / 2)
#define BOX_W 540

/* A watched file can change the picture outside a question, even opening
 * another one. Save every drawn row, but no copies of the background. */
struct saved_screen {
    bool plain[KIT_H];
    uint32_t rows[][KIT_W];
};

static struct saved_screen *box_open(int y, int h)
{
    size_t rows = 0;
    for (int i = 0; i < KIT_H; i++)
        rows += !plain[i];
    struct saved_screen *under = malloc(sizeof(*under) + rows * sizeof(background));
    if (under) {
        memcpy(under->plain, plain, sizeof(plain));
        int n = 0;
        for (int i = 0; i < KIT_H; i++)
            if (!plain[i])
                memcpy(under->rows[n++], canvas + i * KIT_W, sizeof(background));
    }
    kit_fill(BOX_X - 4, y - 4, BOX_W + 8, h + 8, KIT_BAR);
    kit_fill(BOX_X, y, BOX_W, h, KIT_PANEL);
    return under;
}

static void box_close(struct saved_screen *under)
{
    if (!under)
        return;
    int n = 0;
    for (int i = 0; i < KIT_H; i++) {
        /* A callback might have asked to keep a pointer to the canvas. */
        plain[i] = under->plain[i] && !exposed;
        if (!plain[i])
            memcpy(canvas + i * KIT_W, under->plain[i] ? background : under->rows[n++], sizeof(background));
    }
    kit_changed(0, 0, KIT_W, KIT_H);
    free(under);
}

/* KIT_QUIT must reach the app's own wait as well. */
static bool leave(struct kit_event e)
{
    return e.type == KIT_QUIT;
}

static int text_height(const char *text, int w, int scale)
{
    int h = 0, shown;
    while (*text) {
        text += line_end(text, (w + scale) / (6 * scale), &shown);
        h += 11 * scale;
    }
    return h;
}

#if KIT_NARROW || KIT_TALL
int kit_text_height(int w, int scale, const char *text)
{
    return text_height(words_of(text), w < 12 * scale ? 12 * scale : w, scale);
}
#endif

#if KIT_NARROW
void kit_text_wrap_fit(int x, int y, int w, int scale, int height, uint32_t color, const char *text)
{
    /* Keep the existing page representation and unusual caller contracts. */
    if (paged || height > KIT_H) {
        while (scale > 1 && kit_text_height(w, scale, text) > height)
            scale--;
        kit_text_wrap(x, y, w, scale, color, text);
        return;
    }
    const char *words = words_of(text);
    /* At scale >= 2 every fitting line takes at least 22 pixels. */
    struct { int bytes, shown; } lines[KIT_H / 22 + 1];
    for (; scale > 1; scale--) {
        const char *at = words;
        int n = 0, room = (w + scale) / (6 * scale), limit = height / (11 * scale);
        if (room < 2)
            room = 2;
        while (*at && n < limit) {
            lines[n].bytes = line_end(at, room, &lines[n].shown);
            at += lines[n++].bytes;
        }
        if (*at)
            continue;
        at = words;
        for (int i = 0; i < n; i++) {
            draw_letters(x, y, scale, color, at, lines[i].shown);
            at += lines[i].bytes;
            y += 11 * scale;
        }
        return;
    }
    kit_text_wrap(x, y, w, scale, color, text);
}
#endif

static bool box_ask(const char *title, const char *text, const char *yes, const char *no)
{
    char line[128];
#ifdef KIT_PAGE
    if (paged) {
        /* What does nothing comes first: an A too many is harmless. */
        const char *const both[] = { no ? no : "OK", yes };
        return page_box(title, text, both, no ? 2 : 1, 0) == (no ? 1 : 0);
    }
#endif
    title = words_of(title);
    text = words_of(text);
    yes = words_of(yes);
    no = no ? words_of(no) : NULL;
    int h = 46 + text_height(title, BOX_W - 48, 3) + text_height(text, BOX_W - 48, 2) + 46;
    int y = h < KIT_H - 20 ? (KIT_H - h) / 2 : 10;
    struct saved_screen *under = box_open(y, h);
    if (!under && no) {
        kit_message(title, "Couldn't open it.");
        return false;
    }
    int at = kit_text_wrap(BOX_X + 24, y + 24, BOX_W - 48, 3, KIT_TEXT, title) + 6;
    kit_text_wrap(BOX_X + 24, at, BOX_W - 48, 2, KIT_QUIET, text);
    if (no)
        snprintf(line, sizeof(line), "A %s   B %s", yes, no);
    else
        snprintf(line, sizeof(line), "%s", kit_word("A OK"));
    kit_text(BOX_X + 24, y + h - 34, 2, KIT_ACTIVE, line);
    bool answer = false;
    for (;;) {
        struct kit_event e = kit_wait(-1);
        if (leave(e) || (e.type == KIT_PRESS && e.code == KIT_B) || (e.type == KIT_CHAR && e.code == KIT_KEY_ESCAPE))
            break;
        if ((e.type == KIT_PRESS && e.code == KIT_A) || (e.type == KIT_CHAR && e.code == KIT_KEY_ENTER)) {
            answer = true;
            break;
        }
    }
    box_close(under);
    return answer;
}

bool kit_confirm(const char *title, const char *text, const char *yes, const char *no)
{
    return box_ask(title, text, yes, no);
}

void kit_message(const char *title, const char *text)
{
    box_ask(title, text, "OK", NULL);
}

int kit_choose_rows(const char *title, const char *note, struct kit_list *list)
{
    const char *help = "A SELECT   B BACK";
#ifdef KIT_PAGE
    if (paged)
        return page_box_rows(title, NULL, note, list, help);
#endif
    kit_page(title);
    kit_list_draw(list);
    if (note)
        kit_text_wrap(50, 300, WIDE, 2, KIT_QUIET, words_of(note));
    kit_help(help);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (kit_list_event(list, e))
            continue;
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return -1;
        if (e.type == KIT_PRESS && e.code == KIT_A)
            return list->selected;
    }
}

int kit_choose(const char *title, const char *const *items, int count)
{
    int rows = count < 8 ? count : 8, selected = 0, top = 0, h = 66 + rows * 36 + 10;
    int y = (KIT_H - h) / 2;
    if (paged)
        return page_box(title, NULL, items, count, 0);
    struct saved_screen *under = box_open(y, h);
    if (!under) {
        kit_message(title, "Couldn't open it.");
        return -1;
    }
    kit_text_cut(BOX_X + 24, y + 20, BOX_W - 48, 3, KIT_QUIET, words_of(title));
    for (;;) {
        for (int i = 0; i < rows; i++) {
            bool on = top + i == selected;
            kit_fill(BOX_X + 12, y + 60 + i * 36, BOX_W - 24, 34, on ? KIT_ACTIVE : KIT_PANEL);
            kit_text_cut(BOX_X + 24, y + 66 + i * 36, BOX_W - 48, 3, on ? KIT_ACTIVE_TEXT : KIT_TEXT,
                         words_of(items[top + i]));
        }
        struct kit_event e = kit_wait_press(-1);
        if (leave(e) || (e.type == KIT_PRESS && e.code == KIT_B)) {
            selected = -1;
            break;
        }
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        if (e.code == KIT_A && count)
            break;
        if (e.code == KIT_UP && count)
            selected = (selected + count - 1) % count;
        if (e.code == KIT_DOWN && count)
            selected = (selected + 1) % count;
        if (e.code == KIT_LEFT && count)
            selected = selected > rows ? selected - rows : 0;
        if (e.code == KIT_RIGHT && count)
            selected = selected + rows < count ? selected + rows : count - 1;
        if (selected < top) top = selected;
        if (selected >= top + rows) top = selected - rows + 1;
    }
    box_close(under);
    return selected;
}

/* ---- The keyboard: the Wi-Fi screen's ---- */

#define KEY_WIDE 56
#define KEY_GAP 6
#define KEYS_W 614
#define KEYS_X ((KIT_W - KEYS_W) / 2)

static const char key_page[3][41] = {
    "1234567890qwertyuiopasdfghjkl-zxcvbnm_.@",
    "1234567890QWERTYUIOPASDFGHJKL-ZXCVBNM_.@",
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~        ",
};
static const char *const next_page[3] = { "ABC", "#+=", "abc" };

static char key_of(const struct kit_keys *k, int row, int column)
{
    return (k->pages ? k->pages[k->page] : key_page[k->page])[row * 10 + column];
}

static int key_height(const struct kit_keys *k)
{
    return k->row_height ? k->row_height : 42;
}

void kit_keys_key(struct kit_keys *k, int row, int column)
{
    int h = key_height(k), y = k->y + row * (h + KEY_GAP), x, w;
    bool on = row == k->row && column == k->column;
    uint32_t ink = on ? KIT_ACTIVE_TEXT : KIT_TEXT;
    if (row < 4) {
        w = KEY_WIDE;
        x = KEYS_X + column * (w + KEY_GAP);
    } else {
        w = (KEYS_W - k->actions * KEY_GAP) / (k->actions + 1);
        x = KEYS_X + column * (w + KEY_GAP);
    }
    kit_fill(x, y, w, h, on ? KIT_ACTIVE : KIT_PANEL);
    if (row < 4) {
        char c[2] = { key_of(k, row, column), 0 };
        int scale = h < 34 ? 2 : 3;
        kit_text(x + (w - 5 * scale) / 2, y + (h - 9 * scale) / 2 + scale / 2, scale, ink, c);
    } else {
        const char *name = column ? k->action[column - 1] : next_page[k->page];
        kit_text(x + (w - kit_text_width(name, 2)) / 2, y + (h - 14) / 2, 2, ink, name);
    }
}

void kit_keys_draw(struct kit_keys *k)
{
    for (int row = 0; row < 5; row++)
        for (int column = 0; column < (row < 4 ? 10 : k->actions + 1); column++)
            kit_keys_key(k, row, column);
}

int kit_keys_event(struct kit_keys *k, struct kit_event e)
{
    if (e.type == KIT_CHAR)
        return e.code;
    if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
        return 0;
    int row = k->row, column = k->column, wide = row < 4 ? 10 : k->actions + 1;
    switch (e.code) {
    case KIT_LEFT: k->column = (column + wide - 1) % wide; break;
    case KIT_RIGHT: k->column = (column + 1) % wide; break;
    case KIT_UP: case KIT_DOWN:
        k->row = (row + (e.code == KIT_UP ? 4 : 1)) % 5;
        /* Keep the place on the screen between ten keys and a few wide ones. */
        if (row == 4)
            k->column = (2 * column + 1) * 10 / (2 * wide);
        else if (k->row == 4)
            k->column = (2 * column + 1) * (k->actions + 1) / 20;
        break;
    case KIT_A:
        if (row < 4) {
            int c = key_of(k, row, column);
            return c == ' ' ? KIT_KEY_MOVED : c;
        }
        if (e.type == KIT_REPEAT && (!column || k->code[column - 1] != KIT_KEY_DELETE))
            return KIT_KEY_MOVED;
        if (column)
            return k->code[column - 1];
        /* fall through */
    case KIT_Y:
        if (e.type == KIT_REPEAT)
            return KIT_KEY_MOVED;
        k->page = (k->page + 1) % 3;
        kit_keys_draw(k);
        return KIT_KEY_PAGE;
    case KIT_B:
        return KIT_KEY_DELETE;
    default:
        return 0;
    }
    kit_keys_key(k, row, column);
    kit_keys_key(k, k->row, k->column);
    return KIT_KEY_MOVED;
}

/* Bytes of the character before and at a place. */
static int before(const char *text, int at)
{
    int n = 0;
    while (at - n > 0 && (n == 0 || (text[at - n] & 0xc0) == 0x80))
        n++;
    return n;
}

static int after(const char *text, int at)
{
    int n = text[at] != 0;
    while (n && (text[at + n] & 0xc0) == 0x80)
        n++;
    return n;
}

static void draw_field(const char *text, int at, bool hidden)
{
    enum { ROOM = (WIDE - 26) / 18 };
    char shown[ROOM * 4 + 1];
    int first = 0, letters_before = 0, n = 0, count = 0;
    for (int i = 0; i < at; i += after(text, i))
        letters_before++;
    for (; letters_before - count > ROOM - 1; count++)
        first += after(text, first);
    letters_before -= count;
    for (int i = first, k = 0; text[i] && k < ROOM; k++) {
        int bytes = after(text, i);
        if (hidden)
            shown[n++] = '*';
        else {
            memcpy(shown + n, text + i, (size_t)bytes);
            n += bytes;
        }
        i += bytes;
    }
    shown[n] = 0;
    kit_fill(50, 104, WIDE, 46, KIT_PANEL);
    kit_text(62, 112, 3, KIT_TEXT, shown);
    kit_fill(60 + letters_before * 18, 110, 3, 31, KIT_ACTIVE);
}

bool kit_ask(const char *title, const char *hint, char *text, size_t size, int flags)
{
    struct kit_keys keys = { .y = 160, .action = { "SPACE", "DELETE", "DONE" },
                             .code = { ' ', KIT_KEY_DELETE, KIT_KEY_ENTER }, .actions = 3 };
    int length = (int)strlen(text), at = length;
    bool hidden = false, full = false;
    kit_page(title);
    kit_text_cut(50, 76, WIDE, 2, KIT_QUIET, hint ? words_of(hint) : "");
    kit_keys_draw(&keys);
    kit_help(flags & KIT_SECRET ? "A TYPE  B DELETE  Y PAGE  X HIDE  START DONE"
                                : "A TYPE  B DELETE  Y PAGE  X SPACE  START DONE");
    for (;;) {
        draw_field(text, at, hidden);
        kit_status(full ? "NO ROOM FOR MORE" : length ? "L1 R1 MOVE THE CURSOR" : "B BACK");
        full = false;
        struct kit_event e = kit_wait(-1);
        int c = kit_keys_event(&keys, e);
        if (leave(e))
            return false;
        if (e.type == KIT_PRESS || e.type == KIT_REPEAT) {
            if (e.code == KIT_L1)
                c = KIT_KEY_LEFT;
            if (e.code == KIT_R1)
                c = KIT_KEY_RIGHT;
            if (e.code == KIT_X && !(flags & KIT_SECRET))
                c = ' ';
        }
        if (e.type == KIT_PRESS) {
            if (e.code == KIT_START)
                c = KIT_KEY_ENTER;
            if (e.code == KIT_SELECT || (e.code == KIT_B && !length))
                return false;
            if (e.code == KIT_X && flags & KIT_SECRET)
                hidden = !hidden;
        }
        int bytes = 0;
        if (c == KIT_KEY_ENTER)
            return true;
        if (c == KIT_KEY_ESCAPE)
            return false;
        if (c == KIT_KEY_LEFT)
            at -= before(text, at);
        else if (c == KIT_KEY_RIGHT)
            at += after(text, at);
        else if (c == KIT_KEY_HOME)
            at = 0;
        else if (c == KIT_KEY_END)
            at = length;
        else if (c == KIT_KEY_DELETE && (bytes = before(text, at))) {
            memmove(text + at - bytes, text + at, (size_t)(length - at + 1));
            at -= bytes;
            length -= bytes;
        } else if (c >= ' ' && c < 127) {
            if ((size_t)length + 1 >= size) {
                full = true;
                continue;
            }
            memmove(text + at + 1, text + at, (size_t)(length - at + 1));
            text[at++] = (char)c;
            length++;
        }
    }
}

#ifdef KIT_PAGE
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "bird-kit-page.h"
#pragma GCC diagnostic pop
#endif
