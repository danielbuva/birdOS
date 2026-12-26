/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The marks of the top bar, beside the battery (docs/MENU.md, The top bar).
 * One list and one function that draws it; a look may define LOOK_DRAWS_MARKS
 * and draw menu_marks its own way. Part of bird-launcher.c. Nothing is read
 * before the first frame: the marks are looked at when the battery is. */

#define MARK_WIFI 1U /* joined to a network */

#define WIFI_LINK_PATH "/sys/class/net/wlan0/operstate"
#define WIFI_SWITCH_PATH "/storage/bird-data/Bird/state/wifi-on"

#define WIFI_IS_OFF 0
#define WIFI_IS_WAITING 1 /* switched on, on no network yet */
#define WIFI_IS_UP 2

static void rectangle(int x, int y, int width, int height, u32 value);
static u32 menu_marks;
static __attribute__((unused)) u32 displayed_marks;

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

/* One open, taken when the battery is read. */
static __attribute__((noinline, minsize)) void read_menu_marks(void) {
    menu_marks = wifi_joined() ? MARK_WIFI : 0U;
}

#ifndef LOOK_DRAWS_MARKS
/* The marks end at right, and sit on the battery's baseline. */
static __attribute__((noinline, minsize)) void draw_menu_marks(int right, int y, u32 colour) {
    if (menu_marks & MARK_WIFI)
        for (int bar = 0; bar < 3; bar++)
            rectangle(right - 16 + bar * 6, y + 12 - bar * 6, 4, 6 + bar * 6, colour);
}
#endif
