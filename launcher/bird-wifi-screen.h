/*
 * Tools > Wi-Fi: list nearby networks and join one (docs/WIFI.md).
 *
 * Included by bird-input-tester.c, so it shares that program's syscalls,
 * framebuffer and gamepad discovery and adds no binary, process or service
 * of its own. A build without Wi-Fi defines BIRD_NO_WIFI and carries none of
 * it. The list comes straight from the kernel (bird-wifi-radio.h) and grows
 * while the scan runs. bird-network.sh does the rest: "wifi-start" brings up
 * the services once a network is picked or the scan has ended, and "wifi-join"
 * saves and connects one profile, reading the password on stdin so it never
 * appears in a command line or a log. "wifi-scan" lists through the services
 * when the kernel can't be asked, as after a failed driver start. The
 * supervisor stops the network when this screen exits, so the radio is on
 * only while the screen is open. Nothing here runs at boot or in the menu.
 */

#ifndef BIRD_NO_WIFI

#define WIFI_SHELL "/bin/bash"
#define WIFI_HELPER "/flash/bird/bird-network.sh"
#define WIFI_MAX_NETWORKS 32
#define WIFI_SSID_MAX 32
#define WIFI_PASSWORD_MAX 64
#define WIFI_OUTPUT_MAX 4096
#define WIFI_LIST_ROWS 7

#define WIFI_OPEN 0
#define WIFI_PSK 1
#define WIFI_SAE 2
#define WIFI_OTHER 3

#define WIFI_COLOR_BACKGROUND 0x000a0e14U
#define WIFI_COLOR_BAR 0x00efe2d9U
#define WIFI_COLOR_BAR_TEXT 0x00240a12U
#define WIFI_COLOR_KEY 0x001b2530U

#define WIFI_KEY_W 56
#define WIFI_KEY_H 42
#define WIFI_KEY_GAP 6
#define WIFI_KEYS_X 53
#define WIFI_KEYS_Y 160
#define WIFI_ACTION_W 149
#define WIFI_ROW_Y 80
#define WIFI_ROW_H 44

struct wifi_network {
    u8 ssid[WIFI_SSID_MAX];
    u8 ssid_length;
    u8 signal;
    u8 security;
    u8 in_use;
    char hex[WIFI_SSID_MAX * 2 + 1];
};

/* Printable ASCII, 5x9: capitals, digits and punctuation from the birdOS
 * label face (themes/cart-bird/pixel_font.py, GPL-2.0-or-later), lower case and the last
 * five symbols drawn for this screen. Rows 7 and 8 are below the baseline. */
static const u8 wifi_font[95][9] = {
    { 0,  0,  0,  0,  0,  0,  0,  0,  0}, /*   */
    { 4,  4,  4,  4,  4,  0,  4,  0,  0}, /* ! */
    {10, 10,  0,  0,  0,  0,  0,  0,  0}, /* " */
    {10, 10, 31, 10, 31, 10, 10,  0,  0}, /* # */
    { 4, 15, 20, 14,  5, 30,  4,  0,  0}, /* $ */
    {25, 25,  2,  4,  8, 19, 19,  0,  0}, /* % */
    {12, 18, 20,  8, 21, 18, 13,  0,  0}, /* & */
    { 4,  4,  0,  0,  0,  0,  0,  0,  0}, /* ' */
    { 4,  8,  8,  8,  8,  8,  4,  0,  0}, /* ( */
    { 8,  4,  4,  4,  4,  4,  8,  0,  0}, /* ) */
    { 0, 21, 14, 31, 14, 21,  0,  0,  0}, /* 0x2a */
    { 0,  4,  4, 31,  4,  4,  0,  0,  0}, /* + */
    { 0,  0,  0,  0,  0,  0,  4,  8,  0}, /* , */
    { 0,  0,  0, 30,  0,  0,  0,  0,  0}, /* - */
    { 0,  0,  0,  0,  0,  0,  4,  0,  0}, /* . */
    { 1,  1,  2,  4,  8, 16, 16,  0,  0}, /* 0x2f */
    {14, 17, 19, 21, 25, 17, 14,  0,  0}, /* 0 */
    { 4, 12,  4,  4,  4,  4, 14,  0,  0}, /* 1 */
    {14, 17,  1,  6,  8, 16, 31,  0,  0}, /* 2 */
    {30,  1,  1, 14,  1,  1, 30,  0,  0}, /* 3 */
    { 2,  6, 10, 18, 31,  2,  2,  0,  0}, /* 4 */
    {31, 16, 30,  1,  1, 17, 14,  0,  0}, /* 5 */
    {14, 16, 16, 30, 17, 17, 14,  0,  0}, /* 6 */
    {31,  1,  2,  4,  8,  8,  8,  0,  0}, /* 7 */
    {14, 17, 17, 14, 17, 17, 14,  0,  0}, /* 8 */
    {14, 17, 17, 15,  1,  1, 14,  0,  0}, /* 9 */
    { 0,  0,  4,  0,  0,  4,  0,  0,  0}, /* : */
    { 0,  0,  0,  4,  0,  0,  4,  8,  0}, /* ; */
    { 2,  4,  8, 16,  8,  4,  2,  0,  0}, /* < */
    { 0,  0, 30,  0, 30,  0,  0,  0,  0}, /* = */
    {16,  8,  4,  2,  4,  8, 16,  0,  0}, /* > */
    {14, 17,  1,  6,  4,  0,  4,  0,  0}, /* ? */
    {14, 17, 23, 21, 23, 16, 15,  0,  0}, /* @ */
    {14, 17, 17, 31, 17, 17, 17,  0,  0}, /* A */
    {30, 17, 17, 30, 17, 17, 30,  0,  0}, /* B */
    {14, 17, 16, 16, 16, 17, 14,  0,  0}, /* C */
    {30, 17, 17, 17, 17, 17, 30,  0,  0}, /* D */
    {31, 16, 16, 30, 16, 16, 31,  0,  0}, /* E */
    {31, 16, 16, 30, 16, 16, 16,  0,  0}, /* F */
    {14, 17, 16, 23, 17, 17, 15,  0,  0}, /* G */
    {17, 17, 17, 31, 17, 17, 17,  0,  0}, /* H */
    {14,  4,  4,  4,  4,  4, 14,  0,  0}, /* I */
    { 7,  2,  2,  2,  2, 18, 12,  0,  0}, /* J */
    {17, 18, 20, 24, 20, 18, 17,  0,  0}, /* K */
    {16, 16, 16, 16, 16, 16, 31,  0,  0}, /* L */
    {17, 27, 21, 21, 17, 17, 17,  0,  0}, /* M */
    {17, 25, 21, 19, 17, 17, 17,  0,  0}, /* N */
    {14, 17, 17, 17, 17, 17, 14,  0,  0}, /* O */
    {30, 17, 17, 30, 16, 16, 16,  0,  0}, /* P */
    {14, 17, 17, 17, 21, 18, 13,  0,  0}, /* Q */
    {30, 17, 17, 30, 20, 18, 17,  0,  0}, /* R */
    {15, 16, 16, 14,  1,  1, 30,  0,  0}, /* S */
    {31,  4,  4,  4,  4,  4,  4,  0,  0}, /* T */
    {17, 17, 17, 17, 17, 17, 14,  0,  0}, /* U */
    {17, 17, 17, 17, 17, 10,  4,  0,  0}, /* V */
    {17, 17, 17, 21, 21, 27, 17,  0,  0}, /* W */
    {17, 17, 10,  4, 10, 17, 17,  0,  0}, /* X */
    {17, 17, 10,  4,  4,  4,  4,  0,  0}, /* Y */
    {31,  1,  2,  4,  8, 16, 31,  0,  0}, /* Z */
    {12,  8,  8,  8,  8,  8, 12,  0,  0}, /* [ */
    {16, 16,  8,  4,  2,  1,  1,  0,  0}, /* 0x5c */
    {12,  4,  4,  4,  4,  4, 12,  0,  0}, /* ] */
    { 4, 10,  0,  0,  0,  0,  0,  0,  0}, /* ^ */
    { 0,  0,  0,  0,  0,  0, 30,  0,  0}, /* _ */
    { 8,  4,  0,  0,  0,  0,  0,  0,  0}, /* ` */
    { 0,  0, 14,  1, 15, 17, 15,  0,  0}, /* a */
    {16, 16, 30, 17, 17, 17, 30,  0,  0}, /* b */
    { 0,  0, 15, 16, 16, 16, 15,  0,  0}, /* c */
    { 1,  1, 15, 17, 17, 17, 15,  0,  0}, /* d */
    { 0,  0, 14, 17, 31, 16, 15,  0,  0}, /* e */
    { 6,  8,  8, 30,  8,  8,  8,  0,  0}, /* f */
    { 0,  0, 15, 17, 17, 17, 15,  1, 14}, /* g */
    {16, 16, 30, 17, 17, 17, 17,  0,  0}, /* h */
    { 4,  0, 12,  4,  4,  4, 14,  0,  0}, /* i */
    { 2,  0,  6,  2,  2,  2,  2, 18, 12}, /* j */
    {16, 16, 18, 20, 24, 20, 18,  0,  0}, /* k */
    {12,  4,  4,  4,  4,  4, 14,  0,  0}, /* l */
    { 0,  0, 26, 21, 21, 21, 21,  0,  0}, /* m */
    { 0,  0, 30, 17, 17, 17, 17,  0,  0}, /* n */
    { 0,  0, 14, 17, 17, 17, 14,  0,  0}, /* o */
    { 0,  0, 30, 17, 17, 17, 30, 16, 16}, /* p */
    { 0,  0, 15, 17, 17, 17, 15,  1,  1}, /* q */
    { 0,  0, 22, 25, 16, 16, 16,  0,  0}, /* r */
    { 0,  0, 15, 16, 14,  1, 30,  0,  0}, /* s */
    { 8,  8, 30,  8,  8,  8,  6,  0,  0}, /* t */
    { 0,  0, 17, 17, 17, 17, 15,  0,  0}, /* u */
    { 0,  0, 17, 17, 17, 10,  4,  0,  0}, /* v */
    { 0,  0, 17, 17, 21, 21, 10,  0,  0}, /* w */
    { 0,  0, 17, 10,  4, 10, 17,  0,  0}, /* x */
    { 0,  0, 17, 17, 17, 17, 15,  1, 14}, /* y */
    { 0,  0, 31,  2,  4,  8, 31,  0,  0}, /* z */
    { 2,  4,  4,  8,  4,  4,  2,  0,  0}, /* { */
    { 4,  4,  4,  4,  4,  4,  4,  0,  0}, /* | */
    { 8,  4,  4,  2,  4,  4,  8,  0,  0}, /* } */
    { 0,  0,  8, 21,  2,  0,  0,  0,  0}, /* ~ */
};

/* Three pages of ten by four. The symbol page holds every printable symbol;
 * the space is a key of its own in the bottom row. */
static const char wifi_keys[3][41] = {
    "1234567890qwertyuiopasdfghjkl-zxcvbnm_.@",
    "1234567890QWERTYUIOPASDFGHJKL-ZXCVBNM_.@",
    "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~        ",
};
static const char *const wifi_page_names[3] = {"ABC", "#+=", "abc"};
static const char *const wifi_action_names[4] = {"", "SPACE", "DELETE", "JOIN"};

static char *const *wifi_envp;
static const char *wifi_argv[6];
static struct wifi_network wifi_networks[WIFI_MAX_NETWORKS];
static char wifi_output[WIFI_OUTPUT_MAX];

#include "bird-wifi-radio.h"

static void wifi_draw_character(int x, int y, u8 c, int scale, u32 color) {
    const u8 *rows = wifi_font[(c >= 0x20U && c < 0x7fU ? c : '?') - 0x20U];
    int row;
    int column;
    for (row = 0; row < 9; row++)
        for (column = 0; column < 5; column++)
            if (rows[row] & (1U << (4 - column)))
                rectangle(x + column * scale, y + row * scale, scale, scale, color);
}

static void wifi_draw_bytes(int x, int y, const u8 *text, int length, int scale,
                            u32 color) {
    int index;
    for (index = 0; index < length; index++)
        wifi_draw_character(x + index * 6 * scale, y, text[index], scale, color);
}

static void wifi_draw_text(int x, int y, const char *text, int scale, u32 color) {
    wifi_draw_bytes(x, y, (const u8 *)text, string_length(text), scale, color);
}

static int wifi_hex_value(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

/* Lines of "in-use<TAB>signal<TAB>open|psk|sae|other<TAB>SSID hex". A line
 * that does not fit exactly is skipped, never half-read. */
static int wifi_parse_scan(const char *text, int length,
                           struct wifi_network *networks, int limit) {
    int count = 0;
    int position = 0;
    while (position < length && count < limit) {
        struct wifi_network *network = &networks[count];
        int end = position;
        int field = 0;
        int value = 0;
        int digits = 0;
        int hex_length = 0;
        int valid = 1;
        int index;
        char kind[6];
        int kind_length = 0;
        while (end < length && text[end] != '\n') end++;
        network->in_use = 0U;
        for (index = position; index < end && valid; index++) {
            char c = text[index];
            if (c == '\t') {
                if (field == 0 && digits != 1) valid = 0;
                if (field == 1 && (digits < 1 || value > 100)) valid = 0;
                if (field == 0) network->in_use = (u8)value;
                if (field == 1) network->signal = (u8)value;
                field++;
                value = 0;
                digits = 0;
                if (field > 3) valid = 0;
            } else if (field == 0) {
                if (c != '0' && c != '1') valid = 0;
                value = c - '0';
                digits++;
            } else if (field == 1) {
                if (c < '0' || c > '9' || digits >= 3) valid = 0;
                else value = value * 10 + (c - '0');
                digits++;
            } else if (field == 2) {
                if (kind_length >= 5) valid = 0;
                else kind[kind_length++] = c;
            } else {
                if (wifi_hex_value(c) < 0 || hex_length >= WIFI_SSID_MAX * 2) valid = 0;
                else network->hex[hex_length++] = c;
            }
        }
        kind[kind_length] = '\0';
        if (valid && field == 3 && hex_length >= 2 && (hex_length & 1) == 0) {
            network->hex[hex_length] = '\0';
            network->ssid_length = (u8)(hex_length / 2);
            for (index = 0; index < hex_length; index += 2)
                network->ssid[index / 2] =
                    (u8)(wifi_hex_value(network->hex[index]) * 16 +
                         wifi_hex_value(network->hex[index + 1]));
            if (strings_equal(kind, "open")) network->security = WIFI_OPEN;
            else if (strings_equal(kind, "psk")) network->security = WIFI_PSK;
            else if (strings_equal(kind, "sae")) network->security = WIFI_SAE;
            else if (strings_equal(kind, "other")) network->security = WIFI_OTHER;
            else valid = 0;
            if (valid) count++;
        }
        position = end + 1;
    }
    return count;
}

/* WPA-PSK takes 8 to 63 characters, or 64 hex digits. SAE takes 1 to 63. */
static int wifi_password_ok(const char *password, int length, int security) {
    int index;
    if (security == WIFI_OPEN) return 1;
    if (length == 64 && security == WIFI_PSK) {
        for (index = 0; index < 64; index++)
            if (wifi_hex_value(password[index]) < 0) return 0;
        return 1;
    }
    return length >= (security == WIFI_PSK ? 8 : 1) && length <= 63;
}

/* Run bird-network.sh with one command. Returns its exit status, or -1 if it
 * could not run or was killed. Its answer is in wifi_output. */
static int wifi_helper(const char *command, const char *hex, const char *kind,
                       const char *input, int input_length) {
    int out_pipe[2];
    int in_pipe[2] = {-1, -1};
    int status = 0;
    int length = 0;
    long pid;
    long result;
    wifi_output[0] = '\0';
    wifi_argv[0] = "bash";
    wifi_argv[1] = WIFI_HELPER;
    wifi_argv[2] = command;
    wifi_argv[3] = hex;
    wifi_argv[4] = hex ? kind : 0;
    wifi_argv[5] = 0;
    if (syscall6(59, (long)out_pipe, O_CLOEXEC, 0, 0, 0, 0) < 0) return -1;
    if (input && syscall6(59, (long)in_pipe, O_CLOEXEC, 0, 0, 0, 0) < 0) {
        sys_close(out_pipe[0]);
        sys_close(out_pipe[1]);
        return -1;
    }
    pid = syscall6(220, 17 /* SIGCHLD */, 0, 0, 0, 0, 0);
    if (pid == 0) {
        static const u64 default_action[4] = {0U, 0U, 0U, 0U};
        long null = sys_open("/dev/null", O_RDWR);
        (void)syscall6(134, 13 /* SIGPIPE */, (long)default_action, 0, 8, 0, 0);
        (void)syscall6(24, input ? in_pipe[0] : null, 0, 0, 0, 0, 0);
        (void)syscall6(24, out_pipe[1], 1, 0, 0, 0, 0);
        (void)syscall6(24, null, 2, 0, 0, 0, 0);
        (void)syscall6(221, (long)WIFI_SHELL, (long)wifi_argv, (long)wifi_envp, 0, 0, 0);
        sys_exit(127);
    }
    sys_close(out_pipe[1]);
    if (input) sys_close(in_pipe[0]);
    if (pid < 0) {
        sys_close(out_pipe[0]);
        if (input) sys_close(in_pipe[1]);
        return -1;
    }
    if (input) {
        int written = 0;
        while (written < input_length) {
            result = sys_write(in_pipe[1], input + written, (u64)(input_length - written));
            if (result == -EINTR) continue;
            if (result <= 0) break;
            written += (int)result;
        }
        (void)sys_write(in_pipe[1], "\n", 1U);
        sys_close(in_pipe[1]);
    }
    for (;;) {
        char drain[256];
        char *target = length < WIFI_OUTPUT_MAX - 1 ? wifi_output + length : drain;
        u64 room = length < WIFI_OUTPUT_MAX - 1 ? (u64)(WIFI_OUTPUT_MAX - 1 - length)
                                                 : sizeof(drain);
        result = sys_read(out_pipe[0], target, room);
        if (result == -EINTR) continue;
        if (result <= 0) break;
        if (target != drain) length += (int)result;
    }
    wifi_output[length] = '\0';
    sys_close(out_pipe[0]);
    do {
        result = syscall6(260, pid, (long)&status, 0, 0, 0, 0);
    } while (result == -EINTR);
    if (result != pid || (status & 0x7f) != 0) return -1;
    return (status >> 8) & 0xff;
}

struct wifi_screen {
    int input;
    int view;
    int count;
    int selected;
    int top;
    int page;
    int key_row;
    int key_column;
    int hidden;
    int message_looking; /* "LOOKING FOR NETWORKS" is on screen */
    long services;       /* the running wifi-start, or 0 */
    int services_up;
    struct wifi_radio radio;
    struct wifi_network chosen; /* the list may move while a password is typed */
    int password_length;
    char password[WIFI_PASSWORD_MAX + 1];
};

#define WIFI_VIEW_LIST 0
#define WIFI_VIEW_KEYBOARD 1
#define WIFI_VIEW_MESSAGE 2

/* Bring up what joining needs, beside the screen. */
static void wifi_services_start(struct wifi_screen *screen, int picked) {
    long pid;
    if (screen->services || screen->services_up) return;
    wifi_argv[0] = "bash";
    wifi_argv[1] = WIFI_HELPER;
    wifi_argv[2] = "wifi-start";
    wifi_argv[3] = picked ? "picked" : 0;
    wifi_argv[4] = 0;
    pid = syscall6(220, 17 /* SIGCHLD */, 0, 0, 0, 0, 0);
    if (pid == 0) {
        long null = sys_open("/dev/null", O_RDWR);
        (void)syscall6(24, null, 0, 0, 0, 0, 0);
        (void)syscall6(24, null, 1, 0, 0, 0, 0);
        (void)syscall6(24, null, 2, 0, 0, 0, 0);
        (void)syscall6(221, (long)WIFI_SHELL, (long)wifi_argv, (long)wifi_envp, 0, 0, 0);
        sys_exit(127);
    }
    if (pid > 0) screen->services = pid;
}

/* The start must have ended before a join, a new scan or the stop on exit. */
static void wifi_services_wait(struct wifi_screen *screen) {
    int status = 0;
    long result;
    if (!screen->services) return;
    do {
        result = syscall6(260, screen->services, (long)&status, 0, 0, 0, 0);
    } while (result == -EINTR);
    screen->services = 0;
    screen->services_up = result > 0 && status == 0;
}

static void wifi_clear(void) {
    rectangle(0, 0, BIRD_DEVICE_FB_WIDTH, BIRD_DEVICE_FB_HEIGHT, WIFI_COLOR_BACKGROUND);
    rectangle(50, 18, 620, 46, WIFI_COLOR_BAR);
    wifi_draw_text(66, 26, "TOOLS / WI-FI", 3, WIFI_COLOR_BAR_TEXT);
}

static void wifi_line(int y, const char *text, int scale, u32 color) {
    rectangle(0, y - 4, BIRD_DEVICE_FB_WIDTH, 9 * scale + 8, WIFI_COLOR_BACKGROUND);
    wifi_draw_text(50, y, text, scale, color);
}

/* The name as far as it fits in columns of 6 * scale, ending in "..." when cut. */
static void wifi_draw_name(int x, int y, const struct wifi_network *network,
                           int columns, int scale, u32 color) {
    if (network->ssid_length <= columns) {
        wifi_draw_bytes(x, y, network->ssid, network->ssid_length, scale, color);
        return;
    }
    wifi_draw_bytes(x, y, network->ssid, columns - 3, scale, color);
    wifi_draw_text(x + (columns - 3) * 6 * scale, y, "...", scale, color);
}

static void wifi_message(const char *first, const struct wifi_network *network,
                         const char *second, const char *help, u32 color) {
    wifi_clear();
    wifi_draw_text(50, 150, first, 3, color);
    if (network) wifi_draw_name(50, 200, network, 34, 3, COLOR_TEXT);
    if (second) wifi_draw_text(50, 260, second, 2, COLOR_MUTED);
    if (help) wifi_draw_text(50, 440, help, 2, WIFI_COLOR_BAR);
}

static void wifi_draw_row(const struct wifi_screen *screen, int index) {
    const struct wifi_network *network = &wifi_networks[index];
    int y = WIFI_ROW_Y + (index - screen->top) * WIFI_ROW_H;
    int selected = index == screen->selected;
    u32 back = selected ? COLOR_ACTIVE : WIFI_COLOR_BACKGROUND;
    u32 text = selected ? WIFI_COLOR_BAR_TEXT
                        : (network->security == WIFI_OTHER ? COLOR_MUTED : COLOR_TEXT);
    const char *tag = network->in_use ? "CONNECTED" : (network->security == WIFI_OPEN ? "OPEN" : "");
    int tag_width = string_length(tag) * 12;
    int bars = network->signal >= 75 ? 4 : network->signal >= 50 ? 3 : network->signal >= 25 ? 2 : 1;
    int bar;
    rectangle(50, y, 620, WIFI_ROW_H - 4, back);
    wifi_draw_name(62, y + 7, network, (560 - 62 - tag_width - (tag_width ? 12 : 0)) / 18,
                   3, text);
    if (tag_width)
        wifi_draw_text(560 - tag_width, y + 12, tag, 2,
                       selected ? WIFI_COLOR_BAR_TEXT
                                : (network->in_use ? COLOR_TESTED : COLOR_MUTED));
    for (bar = 0; bar < 4; bar++) {
        int height = 8 + bar * 6;
        rectangle(580 + bar * 11, y + 32 - height, 8, height,
                  bar < bars ? text : (selected ? 0x00b89a3aU : COLOR_UNTESTED));
    }
}

static void wifi_list_status(const struct wifi_screen *screen) {
    const struct wifi_network *network = &wifi_networks[screen->selected];
    wifi_line(400, network->security == WIFI_OTHER
                       ? "THIS ONE NEEDS A SIGN-IN BIRDOS CAN'T DO YET"
                       : (network->security == WIFI_OPEN
                              ? "OPEN NETWORK, NO PASSWORD"
                              : (screen->radio.scanning ? "STILL LOOKING..." : "")),
              2, COLOR_MUTED);
}

/* What each row shows, so a growing list redraws only the rows that changed. */
static struct wifi_network wifi_shown[WIFI_LIST_ROWS];
static int wifi_shown_selected[WIFI_LIST_ROWS];

static void wifi_show_row(const struct wifi_screen *screen, int index) {
    int row = index - screen->top;
    radio_copy(&wifi_shown[row], &wifi_networks[index], sizeof(wifi_shown[row]));
    wifi_shown_selected[row] = index == screen->selected;
    wifi_draw_row(screen, index);
}

static void wifi_draw_list(struct wifi_screen *screen) {
    int index;
    screen->view = WIFI_VIEW_LIST;
    wifi_clear();
    for (index = screen->top; index < screen->count && index < screen->top + WIFI_LIST_ROWS; index++)
        wifi_show_row(screen, index);
    wifi_list_status(screen);
    wifi_draw_text(50, 440, "A JOIN   Y SCAN AGAIN   B BACK", 2, WIFI_COLOR_BAR);
}

static void wifi_list_move(struct wifi_screen *screen, int step) {
    int previous = screen->selected;
    int top = screen->top;
    screen->selected = (screen->selected + step + screen->count) % screen->count;
    if (screen->selected < screen->top) screen->top = screen->selected;
    if (screen->selected >= screen->top + WIFI_LIST_ROWS)
        screen->top = screen->selected - WIFI_LIST_ROWS + 1;
    if (screen->top != top) {
        wifi_draw_list(screen);
        return;
    }
    wifi_show_row(screen, previous);
    wifi_show_row(screen, screen->selected);
    wifi_list_status(screen);
}

static void wifi_update_rows(struct wifi_screen *screen, int shown) {
    int index;
    for (index = screen->top; index < screen->count && index < screen->top + WIFI_LIST_ROWS; index++) {
        int row = index - screen->top;
        if (row < shown && radio_same(&wifi_shown[row], &wifi_networks[index]) &&
            wifi_shown[row].signal == wifi_networks[index].signal &&
            wifi_shown[row].in_use == wifi_networks[index].in_use &&
            wifi_shown[row].security == wifi_networks[index].security &&
            wifi_shown_selected[row] == (index == screen->selected))
            continue;
        wifi_show_row(screen, index);
    }
    wifi_list_status(screen);
}

/* Take in what the radio heard. The highlight stays on its network, so a
 * press always means the name the person was looking at. */
static void wifi_grow_list(struct wifi_screen *screen) {
    struct wifi_network held;
    int before = screen->count;
    int top = screen->top;
    int index;
    if (before) radio_copy(&held, &wifi_networks[screen->selected], sizeof(held));
    if (!radio_collect(&screen->radio, wifi_networks, &screen->count)) return;
    radio_sort(wifi_networks, screen->count);
    if (before)
        for (index = 0; index < screen->count; index++)
            if (radio_same(&held, &wifi_networks[index])) screen->selected = index;
    if (screen->selected < screen->top) screen->top = screen->selected;
    if (screen->selected >= screen->top + WIFI_LIST_ROWS)
        screen->top = screen->selected - WIFI_LIST_ROWS + 1;
    if (screen->message_looking) {
        screen->message_looking = 0;
        wifi_draw_list(screen);
    } else if (screen->view == WIFI_VIEW_LIST) {
        if (screen->top != top) wifi_draw_list(screen);
        else wifi_update_rows(screen, before - top < WIFI_LIST_ROWS ? before - top : WIFI_LIST_ROWS);
    }
}

static void wifi_key_box(int row, int column, int *x, int *y, int *width) {
    *y = WIFI_KEYS_Y + row * (WIFI_KEY_H + WIFI_KEY_GAP);
    if (row < 4) {
        *x = WIFI_KEYS_X + column * (WIFI_KEY_W + WIFI_KEY_GAP);
        *width = WIFI_KEY_W;
    } else {
        *x = WIFI_KEYS_X + column * (WIFI_ACTION_W + WIFI_KEY_GAP);
        *width = WIFI_ACTION_W;
    }
}

static void wifi_draw_key(const struct wifi_screen *screen, int row, int column) {
    int x;
    int y;
    int width;
    int selected = row == screen->key_row && column == screen->key_column;
    u32 text = selected ? WIFI_COLOR_BAR_TEXT : COLOR_TEXT;
    wifi_key_box(row, column, &x, &y, &width);
    rectangle(x, y, width, WIFI_KEY_H, selected ? COLOR_ACTIVE : WIFI_COLOR_KEY);
    if (row < 4) {
        char c = wifi_keys[screen->page][row * 10 + column];
        if (c != ' ') wifi_draw_character(x + (width - 15) / 2, y + 7, (u8)c, 3, text);
    } else {
        const char *name = column == 0 ? wifi_page_names[screen->page] : wifi_action_names[column];
        wifi_draw_text(x + (width - string_length(name) * 12) / 2, y + 14, name, 2, text);
    }
}

static void wifi_draw_password(const struct wifi_screen *screen) {
    int visible = screen->password_length < 33 ? screen->password_length : 33;
    int first = screen->password_length - visible;
    int index;
    rectangle(50, 104, 620, 46, WIFI_COLOR_KEY);
    for (index = 0; index < visible; index++)
        wifi_draw_character(62 + index * 18, 112,
                            screen->hidden ? (u8)'*' : (u8)screen->password[first + index],
                            3, COLOR_TEXT);
    rectangle(62 + visible * 18, 112, 3, 27, COLOR_ACTIVE);
}

static void wifi_keyboard_status(const struct wifi_screen *screen, const char *text) {
    char count[24];
    if (!text) {
        int digits = decimal_text(count, screen->password_length);
        const char *suffix = screen->password_length == 1 ? " CHARACTER" : " CHARACTERS";
        int index = 0;
        while (suffix[index]) {
            count[digits + index] = suffix[index];
            index++;
        }
        count[digits + index] = '\0';
        text = count;
    }
    wifi_line(404, text, 2, COLOR_MUTED);
}

static void wifi_draw_keyboard(struct wifi_screen *screen, const struct wifi_network *network) {
    int row;
    int column;
    screen->view = WIFI_VIEW_KEYBOARD;
    wifi_clear();
    wifi_draw_text(50, 76, "PASSWORD FOR", 2, COLOR_MUTED);
    wifi_draw_name(50 + 13 * 12, 76, network, 38, 2, COLOR_TEXT);
    wifi_draw_password(screen);
    for (row = 0; row < 5; row++)
        for (column = 0; column < (row < 4 ? 10 : 4); column++)
            wifi_draw_key(screen, row, column);
    wifi_keyboard_status(screen, 0);
    wifi_draw_text(50, 440, "A TYPE  B DELETE  Y PAGE  X HIDE  START JOIN", 2, WIFI_COLOR_BAR);
}

static void wifi_redraw_keys(const struct wifi_screen *screen) {
    int row;
    int column;
    for (row = 0; row < 5; row++)
        for (column = 0; column < (row < 4 ? 10 : 4); column++)
            if (row < 4 || column == 0) wifi_draw_key(screen, row, column);
}

static void wifi_key_move(struct wifi_screen *screen, u16 code) {
    int row = screen->key_row;
    int column = screen->key_column;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        int width = row < 4 ? 10 : 4;
        screen->key_column = (column + (code == BTN_DPAD_LEFT ? width - 1 : 1)) % width;
    } else {
        int next = (row + (code == BTN_DPAD_UP ? 4 : 1)) % 5;
        if (row == 4) screen->key_column = column * 5 / 2 + 1;
        else if (next == 4) screen->key_column = column * 4 / 10;
        screen->key_row = next;
    }
    wifi_draw_key(screen, row, column);
    wifi_draw_key(screen, screen->key_row, screen->key_column);
}

static void wifi_type(struct wifi_screen *screen, char c) {
    if (screen->password_length >= WIFI_PASSWORD_MAX) {
        wifi_keyboard_status(screen, "THAT'S THE LONGEST A PASSWORD CAN BE");
        return;
    }
    screen->password[screen->password_length++] = c;
    screen->password[screen->password_length] = '\0';
    wifi_draw_password(screen);
    wifi_keyboard_status(screen, 0);
}

static void wifi_delete(struct wifi_screen *screen) {
    if (screen->password_length == 0) return;
    screen->password[--screen->password_length] = '\0';
    wifi_draw_password(screen);
    wifi_keyboard_status(screen, 0);
}

/* Presses made while a slow step ran were aimed at the old screen. */
static void wifi_drain_input(int input) {
    static const struct timespec now = {0, 0};
    struct pollfd poll;
    struct input_event event;
    for (;;) {
        poll.fd = input;
        poll.events = POLLIN;
        poll.revents = 0;
        if (sys_ppoll(&poll, 1, &now) <= 0 || !(poll.revents & POLLIN)) return;
        if (sys_read(input, &event, sizeof(event)) != sizeof(event)) return;
    }
}

/* Next key press, or 0 when the gamepad is gone. */
static u16 wifi_next_press(int input) {
    struct pollfd poll;
    struct input_event event;
    long result;
    for (;;) {
        poll.fd = input;
        poll.events = POLLIN;
        poll.revents = 0;
        result = sys_ppoll(&poll, 1, 0);
        if (result == -EINTR) continue;
        if (result < 0 || !(poll.revents & POLLIN)) return 0;
        result = sys_read(input, &event, sizeof(event));
        if (result == -EINTR || result == -EAGAIN) continue;
        if (result != sizeof(event)) return 0;
        if (event.type == EV_KEY && event.value == 1) return event.code;
    }
}

/* The next press, while the list grows by itself. */
static u16 wifi_wait_press(struct wifi_screen *screen) {
    struct wifi_radio *radio = &screen->radio;
    for (;;) {
        static const struct timespec often = {0, 100000000L};
        static const struct timespec seldom = {0, 500000000L};
        struct pollfd poll[2];
        long result;
        int ended = 0;
        if (!radio->scanning && !radio->link_until) return wifi_next_press(screen->input);
        poll[0].fd = screen->input;
        poll[1].fd = radio->events;
        poll[0].events = poll[1].events = POLLIN;
        poll[0].revents = poll[1].revents = 0;
        result = sys_ppoll(poll, 2, radio->scanning ? &often : &seldom);
        if (result == -EINTR) continue;
        if (result < 0) return 0;
        if (poll[0].revents) {
            struct input_event event;
            if (!(poll[0].revents & POLLIN)) return 0;
            result = sys_read(screen->input, &event, sizeof(event));
            if (result == -EINTR || result == -EAGAIN) continue;
            if (result != sizeof(event)) return 0;
            if (event.type == EV_KEY && event.value == 1) return event.code;
            continue;
        }
        if (poll[1].revents) ended = radio_event(radio);
        if (radio->scanning) {
            wifi_grow_list(screen);
            radio_step(radio, ended);
            if (radio->scanning) continue;
            /* Everything was heard. A saved network now connects by itself. */
            wifi_services_start(screen, 0);
            radio->link_until = radio_now() + RADIO_LINK_LIMIT_NS;
            if (screen->message_looking) {
                screen->message_looking = 0;
                wifi_message("NO NETWORKS FOUND", 0, 0, "Y SCAN AGAIN   B BACK", COLOR_TEXT);
            } else if (screen->view == WIFI_VIEW_LIST) {
                wifi_list_status(screen);
            }
        } else {
            wifi_grow_list(screen);
            if (screen->count && wifi_networks[0].in_use) radio->link_until = 0;
            if (radio_now() > radio->link_until) radio->link_until = 0;
        }
    }
}

/* A network was picked: its password comes first, the services meanwhile. */
static const struct wifi_network *wifi_choose(struct wifi_screen *screen) {
    radio_copy(&screen->chosen, &wifi_networks[screen->selected], sizeof(screen->chosen));
    if (screen->chosen.security == WIFI_OTHER) return 0;
    screen->radio.scanning = 0;
    screen->radio.link_until = 0;
    wifi_services_start(screen, 1);
    return &screen->chosen;
}

static int wifi_scan(struct wifi_screen *screen) {
    int status;
    wifi_services_wait(screen);
    screen->count = 0;
    screen->selected = 0;
    screen->top = 0;
    screen->view = WIFI_VIEW_MESSAGE;
    wifi_message("LOOKING FOR NETWORKS", 0, 0, "B BACK", COLOR_TEXT);
    if (radio_open(&screen->radio)) {
        screen->message_looking = 1;
        radio_ask(&screen->radio);
        return 0;
    }
    wifi_message("LOOKING FOR NETWORKS", 0, "TURNING WI-FI ON", 0, COLOR_TEXT);
    status = wifi_helper("wifi-scan", 0, 0, 0, 0);
    wifi_drain_input(screen->input);
    screen->count = status == 0
        ? wifi_parse_scan(wifi_output, string_length(wifi_output), wifi_networks, WIFI_MAX_NETWORKS)
        : 0;
    screen->selected = 0;
    screen->top = 0;
    screen->services_up = status == 0;
    screen->view = WIFI_VIEW_MESSAGE;
    if (status != 0) {
        wifi_message(status == 69 ? "WI-FI DIDN'T START" : "COULDN'T LOOK FOR NETWORKS", 0,
                     "THE DETAILS ARE IN BIRD/LOG/NETWORK-LATEST.LOG",
                     "Y TRY AGAIN   B BACK", COLOR_DANGER);
        return 0;
    }
    if (screen->count == 0) {
        wifi_message("NO NETWORKS FOUND", 0, 0, "Y SCAN AGAIN   B BACK", COLOR_TEXT);
        return 0;
    }
    wifi_draw_list(screen);
    return 1;
}

/* Returns 1 when connected. */
static int wifi_join(struct wifi_screen *screen, const struct wifi_network *network) {
    static const char *const kinds[3] = {"open", "psk", "sae"};
    int status;
    wifi_message("CONNECTING TO", network, "THIS CAN TAKE UP TO 30 SECONDS", 0, COLOR_TEXT);
    wifi_services_wait(screen);
    status = wifi_helper("wifi-join", network->hex, kinds[network->security],
                         network->security == WIFI_OPEN ? 0 : screen->password,
                         screen->password_length);
    wifi_drain_input(screen->input);
    screen->view = WIFI_VIEW_MESSAGE;
    if (status == 0) {
        wifi_message("CONNECTED TO", network, "SAVED. PORTMASTER WILL USE IT FROM NOW ON.",
                     "A DONE", COLOR_TESTED);
        return 1;
    }
    wifi_message("COULDN'T CONNECT TO", network,
                 network->security == WIFI_OPEN ? "THE NETWORK DIDN'T LET BIRDOS IN"
                                                : "CHECK THE PASSWORD, OR MOVE CLOSER TO THE ROUTER",
                 network->security == WIFI_OPEN ? "B BACK" : "A TRY AGAIN   B BACK",
                 COLOR_DANGER);
    return 0;
}

static void wifi_session(struct wifi_screen *screen) {
    const struct wifi_network *network = 0;
    int connected = 0;
    (void)wifi_scan(screen);
    for (;;) {
        u16 code = wifi_wait_press(screen);
        if (!code) return;
        if (screen->view == WIFI_VIEW_MESSAGE) {
            if (connected) {
                if (code == BIRD_BUTTON_A || code == BIRD_BUTTON_B) return;
            } else if (code == BIRD_BUTTON_B) {
                if (network && screen->count) wifi_draw_list(screen);
                else return;
                network = 0;
            } else if (code == BIRD_BUTTON_Y && !network) {
                (void)wifi_scan(screen);
            } else if (code == BIRD_BUTTON_A && network && network->security != WIFI_OPEN) {
                wifi_draw_keyboard(screen, network);
            }
        } else if (screen->view == WIFI_VIEW_LIST) {
            if (code == BIRD_BUTTON_B) return;
            if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN)
                wifi_list_move(screen, code == BTN_DPAD_UP ? -1 : 1);
            else if (code == BIRD_BUTTON_Y)
                (void)wifi_scan(screen);
            else if (code == BIRD_BUTTON_A) {
                network = wifi_choose(screen);
                if (!network) continue;
                if (network->security == WIFI_OPEN) {
                    connected = wifi_join(screen, network);
                } else {
                    screen->password_length = 0;
                    screen->password[0] = '\0';
                    screen->page = 0;
                    screen->key_row = 0;
                    screen->key_column = 0;
                    wifi_draw_keyboard(screen, network);
                }
            }
        } else {
            if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN || code == BTN_DPAD_LEFT ||
                code == BTN_DPAD_RIGHT) {
                wifi_key_move(screen, code);
            } else if (code == BIRD_BUTTON_Y ||
                       (code == BIRD_BUTTON_A && screen->key_row == 4 && screen->key_column == 0)) {
                screen->page = (screen->page + 1) % 3;
                wifi_redraw_keys(screen);
            } else if (code == BIRD_BUTTON_X) {
                screen->hidden ^= 1;
                wifi_draw_password(screen);
            } else if (code == BIRD_BUTTON_B) {
                if (screen->password_length) wifi_delete(screen);
                else {
                    network = 0;
                    wifi_draw_list(screen);
                }
            } else if (code == BIRD_BUTTON_A && screen->key_row < 4) {
                char c = wifi_keys[screen->page][screen->key_row * 10 + screen->key_column];
                if (c != ' ') wifi_type(screen, c);
            } else if (code == BIRD_BUTTON_A && screen->key_column == 1) {
                wifi_type(screen, ' ');
            } else if (code == BIRD_BUTTON_A && screen->key_column == 2) {
                wifi_delete(screen);
            } else if (code == BTN_START || (code == BIRD_BUTTON_A && screen->key_column == 3)) {
                if (!wifi_password_ok(screen->password, screen->password_length,
                                      network->security))
                    wifi_keyboard_status(screen, network->security == WIFI_PSK
                                                     ? "USE 8 TO 63 CHARACTERS"
                                                     : "USE 1 TO 63 CHARACTERS");
                else
                    connected = wifi_join(screen, network);
            }
        }
    }
}

static void wifi_application(char *const *envp) {
    static struct wifi_screen screen;
    wifi_envp = envp;
    screen.radio.command = -1;
    screen.radio.events = -1;
    screen.services = 0;
    screen.services_up = 0;
    screen.input = open_gamepad();
    if (screen.input < 0) return;
    framebuffer_fd = (int)sys_open(BIRD_DEVICE_FRAMEBUFFER_NODE, O_RDWR | O_CLOEXEC);
    if (framebuffer_fd < 0) {
        sys_close(screen.input);
        return;
    }
    framebuffer = sys_mmap(framebuffer_fd, BIRD_DEVICE_FB_MAPPING_BYTES);
    if ((long)framebuffer >= 0) {
        wifi_session(&screen);
        wifi_services_wait(&screen);
        radio_close(&screen.radio);
        (void)sys_munmap((void *)framebuffer, BIRD_DEVICE_FB_MAPPING_BYTES);
    }
    sys_close(framebuffer_fd);
    sys_close(screen.input);
}

#endif
