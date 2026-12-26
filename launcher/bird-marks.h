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
#define MARK_STRENGTH 5U   /* bits 5 and 6: the signal, 1 to 3 arcs */

#define BAR_LOW_PERCENT 15 /* a hidden battery shows again from here down */
#define BLUETOOTH_PATH "/sys/class/bluetooth/hci0"

#define WIFI_LINK_PATH "/sys/class/net/wlan0/operstate"
#define WIFI_SIGNAL_PATH LIVE_STORAGE_ROOT "/../proc/net/wireless"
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
    return !!(menu_marks & MARK_WIFI) * 28 + !!(menu_marks & MARK_BLUETOOTH) * 18;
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

/* 1 to 3 arcs, from the level in dBm that the kernel gives for wlan0:
 * " wlan0: 0000   52.  -58.  -256 ...". Without it, all three. */
static __attribute__((noinline, minsize)) u32 wifi_strength(void) {
    char text[256];
    int dashes = 0;
    u32 level = 0U;
    if (read_small_file(WIFI_SIGNAL_PATH, text, sizeof(text)) <= 0) return 3U;
    /* The first minus sign after the interface's colon is the level. */
    for (const char *at = text; *at; at++) {
        if (*at == ':') dashes = 1;
        else if (dashes && *at == '-') {
            while (*++at >= '0' && *at <= '9') level = level * 10U + (u32)(*at - '0');
            break;
        }
    }
    return !level || level <= 55U ? 3U : level <= 70U ? 2U : 1U;
}

/* A few opens, taken when the battery is read and when a setting changes. A
 * hidden mark is not looked for. */
static __attribute__((noinline, minsize)) void read_menu_marks(void) {
    /* bar-battery's choices: both, percent, icon, hidden. */
    static const u8 battery[4] = {0U, MARK_NO_ICON, MARK_NO_PERCENT, MARK_NO_ICON | MARK_NO_PERCENT};
    u32 marks = battery[read_setting(SETTING_BAR_BATTERY) & 3U];
    long fd;
    if (!read_setting(SETTING_BAR_WIFI) && wifi_joined()) marks |= MARK_WIFI | wifi_strength() << MARK_STRENGTH;
    if (read_setting(SETTING_BAR_CLOCK)) marks |= MARK_NO_CLOCK;
    if (!read_setting(SETTING_BAR_BLUETOOTH)) {
        fd = fixed_open(BLUETOOTH_PATH, O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            sys_close((int)fd);
            marks |= MARK_BLUETOOTH;
        }
    }
    menu_marks = marks;
}

/* The marks, ending at right, 18 high from y. Returns where they begin. */
static __attribute__((noinline, minsize, unused)) int draw_bar_marks(bar_fill_fn fill, int right, int y, u32 colour) {
    if (menu_marks & MARK_WIFI) {
        /* The fan, in cells of two pixels: the dot is 0, the arcs 1 to 3. As
         * many arcs as the signal is strong. */
        static const char fan[7][11] = {"  333333  ", "33      33", "   2222   ", "  22  22  ",
                                        "    11    ", "    00    ", "    00    "};
        char strength = (char)('0' + (menu_marks >> MARK_STRENGTH & 3U));
        right -= 20;
        for (int row = 0; row < 7; row++)
            for (int cell = 0; cell < 10; cell++)
                if (fan[row][cell] != ' ' && fan[row][cell] <= strength)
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
    return right;
}

#ifndef LOOK_DRAWS_MARKS
/* The marks end at right, and sit on the battery's baseline. */
static __attribute__((noinline, minsize)) void draw_menu_marks(int right, int y, u32 colour) {
    (void)draw_bar_marks(rectangle, right, y - 2, colour); /* y: the battery's body */
}
#endif
