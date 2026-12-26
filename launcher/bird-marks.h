/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The marks of the top bar, beside the battery (docs/MENU.md, The top bar).
 * One list and one function that draws it; a look may define LOOK_DRAWS_MARKS
 * and draw menu_marks its own way. Part of bird-launcher.c. Nothing is read
 * before the first frame: the marks are looked at when the battery is. */

/* The bits of menu_marks. All clear is the bar as it comes: the battery as an
 * icon and a percent, and no mark. */
#define MARK_WIFI 1U      /* joined to a network */
#define MARK_BLUETOOTH 2U /* on */
#define MARK_NO_ICON 4U   /* Settings, Top bar: the battery without its icon */
#define MARK_NO_PERCENT 8U
#define MARK_NO_CLOCK 16U  /* only looks that show one have the row */
#define MARK_DOWNLOAD 32U  /* something is downloading now */
#define MARK_QUARTER 64U   /* times 0 to 3: how far it is */
#define MARK_SHOWN (MARK_WIFI | MARK_BLUETOOTH | MARK_DOWNLOAD) /* each takes room */

#define BAR_LOW_PERCENT 15 /* a hidden battery shows again from here down */
#define BLUETOOTH_PATH "/sys/class/bluetooth/hci0"

#define WIFI_LINK_PATH "/sys/class/net/wlan0/operstate"
#define WIFI_SWITCH_PATH "/storage/bird-data/Bird/state/wifi-on"

#define WIFI_IS_OFF 0
#define WIFI_IS_WAITING 1 /* switched on, on no network yet */
#define WIFI_IS_UP 2

static void rectangle(int x, int y, int width, int height, u32 value);
static u32 read_setting(u32 index);
static u32 menu_marks;
static __attribute__((unused)) u32 displayed_marks;
/* A look draws with its own, which may go to a picture of its own. */
typedef void (*bar_fill_fn)(int x, int y, int width, int height, u32 value);

static __attribute__((unused)) int bar_battery_low(void) {
    return battery_percent >= 0 && battery_percent <= BAR_LOW_PERCENT && charging_state != 1;
}
static __attribute__((unused)) int bar_battery_icon(void) {
    return !(menu_marks & MARK_NO_ICON) || bar_battery_low();
}
static __attribute__((unused)) int bar_battery_percent(void) {
    return !(menu_marks & MARK_NO_PERCENT) || bar_battery_low();
}
/* For a look whose battery is one thing only: hidden or not. */
static __attribute__((unused)) int bar_battery(void) { return bar_battery_icon() || bar_battery_percent(); }
/* How wide the marks come out, for a look that draws a frame around them. */
static __attribute__((unused)) int bar_marks_wide(void) {
    return !!(menu_marks & MARK_WIFI) * 28 + !!(menu_marks & MARK_BLUETOOTH) * 18 +
           !!(menu_marks & MARK_DOWNLOAD) * 24;
}
static __attribute__((unused)) int bar_clock(void) { return !(menu_marks & MARK_NO_CLOCK); }

static __attribute__((noinline, minsize)) int wifi_joined(void) {
    char value[2] = {0, 0};
    long count, fd = fixed_open(WIFI_LINK_PATH, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 0;
    count = sys_read((int)fd, value, sizeof(value));
    sys_close((int)fd);
    return count == 2 && value[0] == 'u' && value[1] == 'p';
}

/* For the Menu panel, which says more than the mark: off, or still waiting. */
static __attribute__((noinline, minsize)) int wifi_link_state(void) {
    long fd;
    if (wifi_joined()) return WIFI_IS_UP;
    fd = fixed_open(WIFI_SWITCH_PATH, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return WIFI_IS_OFF;
    sys_close((int)fd);
    return WIFI_IS_WAITING;
}

#define JOBS_STATUS_PATH LIVE_ROOT "/run/bird/jobs"

static __attribute__((noinline, minsize)) void read_jobs_state(void) {
    char text[1025];
    long count = read_small_file(JOBS_STATUS_PATH, text, sizeof(text));
    u32 seen = JOBS_READ;
    for (long at = 0; at < count; at++) {
        u32 percent = 0U;
        while (at < count && text[at] != '\t') at++;
        const char *state = text + ++at;
        while (at < count && text[at] != '\t') at++;
        if (at >= count) break;
        for (at++; at < count && text[at] >= '0' && text[at] <= '9'; at++)
            percent = percent * 10U + (u32)(text[at] - '0');
        if (*state == 'r' && state[1] == 'u') /* running */
            seen |= JOBS_LISTED | JOBS_RUNNING | (percent > 99U ? 3U : percent / 25U) * JOBS_QUARTER;
        else if (*state != 'r') /* "ready": downloaded, nothing left to list */
            seen |= JOBS_LISTED;
        while (at < count && text[at] != '\n') at++;
    }
    jobs_seen = (u8)seen;
}

/* A few opens, taken when the battery is read and when a setting changes. A
 * hidden mark is not looked for. */
static __attribute__((noinline, minsize)) void read_menu_marks(void) {
    /* bar-battery's choices: both, percent, icon, hidden. */
    static const u8 battery[4] = {0U, MARK_NO_ICON, MARK_NO_PERCENT, MARK_NO_ICON | MARK_NO_PERCENT};
    u32 marks = battery[read_setting(SETTING_BAR_BATTERY) & 3U];
    long fd;
    if (!read_setting(SETTING_BAR_WIFI) && wifi_joined()) marks |= MARK_WIFI;
    if (read_setting(SETTING_BAR_CLOCK)) marks |= MARK_NO_CLOCK;
    if (!read_setting(SETTING_BAR_BLUETOOTH)) {
        fd = fixed_open(BLUETOOTH_PATH, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            sys_close((int)fd);
            marks |= MARK_BLUETOOTH;
        }
    }
    read_jobs_state();
    if (jobs_seen & JOBS_RUNNING)
        marks |= MARK_DOWNLOAD | (u32)(jobs_seen / JOBS_QUARTER & 3U) * MARK_QUARTER;
    menu_marks = marks;
}

/* A download: an arrow, and under it a bar that fills by quarters. 16 by 18. */
static __attribute__((noinline, minsize, unused)) void download_shape(bar_fill_fn fill, int x, int y, u32 colour) {
    int done = 4 * (int)(menu_marks / MARK_QUARTER & 3U) + 4;
    fill(x + 6, y, 4, 7, colour);
    for (int step = 0; step < 5; step++)
        fill(x + 3 + step, y + 6 + step, 10 - 2 * step, 1, colour);
    fill(x, y + 17, 16, 1, colour);
    fill(x, y + 13, done, 4, colour);
}

/* The marks, ending at right, 18 high from y. Returns where they begin. */
static __attribute__((noinline, minsize, unused)) int draw_bar_marks(bar_fill_fn fill, int right, int y, u32 colour) {
    if (menu_marks & MARK_WIFI) {
        /* The fan, in cells of two pixels: the dot is 0, the arcs 1 to 3. No
         * signal strength: the kernel holds a lock for it while it connects. */
        static const char fan[7][11] = {"  333333  ", "33      33", "   2222   ", "  22  22  ",
                                        "    11    ", "    00    ", "    00    "};
        right -= 20;
        for (int row = 0; row < 7; row++)
            for (int cell = 0; cell < 10; cell++)
                if (fan[row][cell] != ' ')
                    fill(right + cell * 2, y + 2 + row * 2, 2, 2, colour);
        right -= 8;
    }
    if (menu_marks & MARK_BLUETOOTH) {
        /* The rune: a stem, and two points to its right that cross to the left. */
        right -= 10;
        fill(right + 4, y, 2, 18, colour);
        for (int step = 0; step < 4; step++) {
            fill(right + 6 + (step < 2 ? step : 3 - step) * 2, y + 1 + step * 2, 2, 2, colour);
            fill(right + 6 + (step < 2 ? step : 3 - step) * 2, y + 9 + step * 2, 2, 2, colour);
        }
        for (int step = 0; step < 2; step++) {
            fill(right + step * 2, y + 5 + step * 2, 2, 2, colour);
            fill(right + step * 2, y + 11 - step * 2, 2, 2, colour);
        }
        right -= 8;
    }
    if (menu_marks & MARK_DOWNLOAD) {
        right -= 16;
        download_shape(fill, right, y, colour);
        right -= 8;
    }
    return right;
}

#ifndef LOOK_DRAWS_MARKS
/* The marks end at right, and sit on the battery's baseline. */
/* The same marks, smooth, for a look whose text is smooth: the shapes are made
 * beforehand (tools/mark-icons.py), so a look only blends them. put lays one
 * mask of wide by high points, 0 to 15, at x, y. */
#include "bird-mark-icons.generated.h"
typedef void (*bar_put_fn)(int x, int y, const u8 *mask, int wide, int high, u32 colour);

/* put for a look that can lay one point: dot sees x, y, colour and share, 1 to 256. */
#define BAR_PUT(name, dot) \
    static void name(int left, int top, const u8 *mask, int wide, int high, u32 colour) { \
        for (int row = 0; row < high; row++) \
            for (int column = 0; column < wide; column++) { \
                u32 share = mask[row * wide + column] * 17U; \
                int x = left + column, y = top + row; \
                share += share >> 7; \
                if (share) dot; \
            } \
    }

/* One row of a mask over pixels, for a look that draws from a list. */
static inline __attribute__((unused)) void bar_blend_row(u32 *to, const u8 *mask, int count, u32 colour) {
    for (int at = 0; at < count; at++) {
        u32 share = mask[at] * 17U;
        if (!share) continue;
        share += share >> 7;
        u32 keep = 256U - share;
        u32 rb = ((to[at] & 0xff00ffU) * keep + (colour & 0xff00ffU) * share) >> 8;
        u32 g = ((to[at] & 0x00ff00U) * keep + (colour & 0x00ff00U) * share) >> 8;
        to[at] = (to[at] & 0xff000000U) | (rb & 0xff00ffU) | (g & 0x00ff00U);
    }
}

/* The download's shape as a mask, for put. */
static u8 download_points[16 * 18];
static __attribute__((unused)) void download_dots(int x, int y, int width, int height, u32 value) {
    (void)value;
    for (int row = y; row < y + height; row++)
        for (int column = x; column < x + width; column++) download_points[row * 16 + column] = 15;
}

/* As draw_bar_marks: ends at right, y is the top of an 18 point row, and what
 * each mark takes of the line is the same. style: BAR_REGULAR, BAR_BOLD, or
 * BAR_LARGE for large text, which takes a little more. */
static __attribute__((noinline, unused)) int draw_bar_smooth(bar_put_fn put, int right, int y,
                                                             u32 colour, u32 style) {
    int wide = bar_icons[style].wide, high = bar_icons[style].high;
    int narrow = bar_icons[style].narrow;
    y -= (high - 18) / 2;
    if (menu_marks & MARK_WIFI) {
        right -= wide;
        put(right, y, bar_icons[style].fan, wide, high, colour);
        right -= 8;
    }
    if (menu_marks & MARK_BLUETOOTH) {
        right -= narrow;
        put(right, y, bar_icons[style].rune, narrow, high, colour);
        right -= 8;
    }
    if (menu_marks & MARK_DOWNLOAD) {
        right -= 16;
        for (u32 at = 0U; at < sizeof(download_points); at++) download_points[at] = 0;
        download_shape(download_dots, 0, 0, 0U);
        put(right, y + (high - 18) / 2, download_points, 16, 18, colour);
        right -= 8;
    }
    return right;
}

static __attribute__((noinline, minsize)) void draw_menu_marks(int right, int y, u32 colour) {
    (void)draw_bar_marks(rectangle, right, y - 2, colour); /* y: the battery's body */
}
#endif
