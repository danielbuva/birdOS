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
/* There while Wi-Fi is switched on (bird-network.sh). */
/* There once Wi-Fi was turned off by hand. */
#define WIFI_OFF_MARK "/storage/bird-data/Bird/state/wifi-off"
#define WIFI_ON_MARK "/storage/bird-data/Bird/state/wifi-on"
#define WIFI_MAX_NETWORKS 32
#define WIFI_SSID_MAX 32
#define WIFI_PASSWORD_MAX 64
#define WIFI_OUTPUT_MAX 4096
#define WIFI_LIST_ROWS 6

#define WIFI_OPEN 0
#define WIFI_PSK 1
#define WIFI_SAE 2
#define WIFI_OTHER 3

#define WIFI_ROW_Y 124
#define WIFI_ROW_H 44

struct wifi_network {
    u8 ssid[WIFI_SSID_MAX];
    u8 ssid_length;
    u8 signal;
    u8 security;
    u8 in_use;
    char hex[WIFI_SSID_MAX * 2 + 1];
};

static char *const *wifi_envp;
static const char *wifi_argv[7];
static struct wifi_network wifi_networks[WIFI_MAX_NETWORKS];
static struct wifi_network wifi_saved[WIFI_MAX_NETWORKS];
static char wifi_output[WIFI_OUTPUT_MAX];

#include "bird-wifi-radio.h"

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

/* 8 to 63 characters, or for WPA-PSK 64 hex digits. iwd takes no shorter
 * passphrase for WPA3 either. */
static int wifi_password_ok(const char *password, int length, int security) {
    int index;
    if (security == WIFI_OPEN) return 1;
    if (length == 64 && security == WIFI_PSK) {
        for (index = 0; index < 64; index++)
            if (wifi_hex_value(password[index]) < 0) return 0;
        return 1;
    }
    return length >= 8 && length <= 63;
}

/* Run bird-network.sh with one command. Returns its exit status, or -1 if it
 * could not run or was killed. Its answer is in wifi_output. */
static int wifi_helper(const char *command, const char *hex, const char *kind,
                       const char *extra, const char *input, int input_length) {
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
    wifi_argv[5] = hex && kind ? extra : 0;
    wifi_argv[6] = 0;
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
    int hidden;          /* the password shows as stars */
    int unseen;          /* the chosen network hides its name */
    int naming;          /* the keyboard asks for that name */
    int more_count;      /* rows on the MORE page: one, and the saved networks */
    int more_selected;
    int more_top;
    int message_looking; /* "LOOKING FOR NETWORKS" is on screen */
    int saved_count;     /* networks in wifi_saved */
    int info;            /* the message only tells, and B goes back */
    long services;       /* the running wifi-start, or 0 */
    int services_up;
    struct wifi_radio radio;
    struct wifi_network chosen; /* the list may move while a password is typed */
    struct keyboard keys;
};

#define WIFI_VIEW_LIST 0
#define WIFI_VIEW_KEYBOARD 1
#define WIFI_VIEW_MESSAGE 2
#define WIFI_VIEW_MORE 3
#define WIFI_VIEW_ASK 4
#define WIFI_VIEW_OFF 5

/* The on/off row above the networks: the selection one above the first. */
#define WIFI_SWITCH_ROW (-1)
#define WIFI_SWITCH_Y (WIFI_ROW_Y - WIFI_ROW_H)

/* MORE: the switch, a hidden network, then the saved ones. */
#define WIFI_MORE_SWITCH 0
#define WIFI_MORE_HIDDEN 1
#define WIFI_MORE_SAVED 2

/* On unless someone turned it off: the page looks for networks either way. */
static int wifi_switched_on(void) {
    long fd = sys_open(WIFI_OFF_MARK, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 1;
    sys_close((int)fd);
    return 0;
}

/* A card with neither mark, such as one whose networks an older build saved,
 * reads "ON" here but would not keep Wi-Fi on or join after a restart. With a
 * network to join, opening the page makes the row true. */
static void wifi_keep_saved(const struct wifi_screen *screen) {
    long fd;
    if (!screen->saved_count) return;
    fd = sys_open(WIFI_ON_MARK, O_RDONLY | O_CLOEXEC);
    if (fd >= 0) sys_close((int)fd);
    else (void)wifi_helper("want", 0, 0, 0, 0, 0);
}

static void wifi_read_saved(struct wifi_screen *screen) {
    int status = wifi_helper("wifi-saved", 0, 0, 0, 0, 0);
    screen->saved_count = status == 0 ? wifi_parse_scan(wifi_output, string_length(wifi_output),
                                                        wifi_saved, WIFI_MAX_NETWORKS) : 0;
}

static int wifi_is_saved(const struct wifi_screen *screen, const struct wifi_network *network) {
    int index;
    for (index = 0; index < screen->saved_count; index++)
        if (radio_same(network, &wifi_saved[index])) return 1;
    return 0;
}

static int wifi_note_number(char *out, int length, const char *before, u32 value) {
    char digits[10];
    int count = 0;
    while (*before) out[length++] = *before++;
    do digits[count++] = (char)('0' + value % 10U);
    while (value /= 10U);
    while (count) out[length++] = digits[--count];
    return length;
}

/* Where the time went before the services were asked for, in milliseconds,
 * for the network log: the radio, each stage of the scan, and all of it. */
static const char *wifi_scan_note(const struct wifi_radio *radio) {
    static char note[96];
    int length, stage;
    if (!radio->began) return 0;
    length = wifi_note_number(note, 0, "radio_ms=", radio->ready_ms);
    for (stage = 0; stage < RADIO_STAGES; stage++)
        length = wifi_note_number(note, length, stage ? "," : " stage_ms=", radio->stage_ms[stage]);
    length = wifi_note_number(note, length, " since_scan_ms=",
                              (u32)((radio_now() - radio->began) / 1000000UL));
    note[length] = '\0';
    return note;
}

/* Bring up what joining needs, beside the screen. */
static void wifi_services_start(struct wifi_screen *screen, int picked) {
    long pid;
    if (screen->services || screen->services_up) return;
    wifi_argv[0] = "bash";
    wifi_argv[1] = WIFI_HELPER;
    wifi_argv[2] = "wifi-start";
    wifi_argv[3] = picked ? "picked" : "";
    wifi_argv[4] = wifi_scan_note(&screen->radio);
    wifi_argv[5] = 0;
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

/* A name is UTF-8, or whatever bytes a router sends: one cell for an accented
 * letter, none for a joining mark, "?" for what the face lacks. */
static void wifi_draw_name(int x, int y, const struct wifi_network *network,
                           int columns, int scale, u32 color) {
    char name[WIFI_SSID_MAX + 4];
    const char *at = name;
    const char *end = name + network->ssid_length;
    int cells = 0;
    int used = 0;
    radio_copy(name, network->ssid, network->ssid_length);
    for (int index = network->ssid_length; index < (int)sizeof(name); index++) name[index] = '\0';
    while (at < end) cells += words_columns(words_decode(&at));
    if (cells > columns) columns -= 3;
    for (at = name; at < end;) {
        u32 c = words_decode(&at);
        if (used + words_columns(c) > columns) break;
        words_character(x + used * 6 * scale, y, c < 0x20U ? '?' : c, scale, color);
        used += words_columns(c);
    }
    if (cells > used) label_text(x + used * 6 * scale, y, "...", scale, color);
}

static int wifi_hint_letters(int x, int y, u32 color, const char *text, int bytes) {
    const char *end = text + bytes;
    while (text < end) {
        u32 c = words_decode(&text);
        words_character(x, y, c, 2, color);
        x += words_columns(c) * 12;
    }
    return x;
}
#define HINT_PIXEL pixel
#define HINT_LETTERS wifi_hint_letters
#include "bird-hint.h"

static void wifi_hint(const char *help) {
    hint_layout = press_layout;
    hint_draw(50, 440, WIFI_COLOR_BAR, WIFI_COLOR_BACKGROUND,
              hint_mix(WIFI_COLOR_BAR, WIFI_COLOR_BACKGROUND, 5U), WIFI_COLOR_BAR, words_of(help));
}

static void wifi_message(const char *first, const struct wifi_network *network,
                         const char *second, const char *help, u32 color) {
    screen_clear();
    label_text(50, 150, first, 3, color);
    if (network) wifi_draw_name(50, 200, network, 34, 3, COLOR_TEXT);
    if (second) label_text(50, 260, second, 2, COLOR_MUTED);
    if (help) wifi_hint(help);
}

static void wifi_draw_row(const struct wifi_screen *screen, int index) {
    const struct wifi_network *network = &wifi_networks[index];
    int y = WIFI_ROW_Y + (index - screen->top) * WIFI_ROW_H;
    int selected = index == screen->selected;
    u32 back = selected ? COLOR_ACTIVE : WIFI_COLOR_BACKGROUND;
    u32 text = selected ? WIFI_COLOR_BAR_TEXT
                        : (network->security == WIFI_OTHER ? COLOR_MUTED : COLOR_TEXT);
    const char *tag = network->in_use ? "CONNECTED" : wifi_is_saved(screen, network) ? "SAVED"
                      : (network->security == WIFI_OPEN ? "OPEN" : "");
    int tag_width = words_length(tag) * 12;
    int bars = network->signal >= 75 ? 4 : network->signal >= 50 ? 3 : network->signal >= 25 ? 2 : 1;
    int bar;
    rectangle(50, y, 620, WIFI_ROW_H - 4, back);
    wifi_draw_name(62, y + 7, network, (560 - 62 - tag_width - (tag_width ? 12 : 0)) / 18,
                   3, text);
    if (tag_width)
        label_text(560 - tag_width, y + 12, tag, 2,
                       selected ? WIFI_COLOR_BAR_TEXT
                                : (network->in_use ? COLOR_TESTED : COLOR_MUTED));
    for (bar = 0; bar < 4; bar++) {
        int height = 8 + bar * 6;
        rectangle(580 + bar * 11, y + 32 - height, 8, height,
                  bar < bars ? text : (selected ? 0x00b89a3aU : COLOR_UNTESTED));
    }
}

static void wifi_draw_switch(int selected) {
    rectangle(50, WIFI_SWITCH_Y, 620, WIFI_ROW_H - 4, selected ? COLOR_ACTIVE : WIFI_COLOR_BACKGROUND);
    label_text(62, WIFI_SWITCH_Y + 7, wifi_switched_on() ? "WI-FI: ON" : "WI-FI: OFF", 3,
               selected ? WIFI_COLOR_BAR_TEXT : COLOR_TEXT);
}

/* What the handheld is on right now, above the list. */
static void wifi_draw_state(const struct wifi_screen *screen) {
    int index, joining = 0;
    rectangle(50, 30, 620, 34, WIFI_COLOR_BACKGROUND);
    for (index = 0; index < screen->count; index++) {
        const struct wifi_network *network = &wifi_networks[index];
        if (network->in_use) {
            label_text(50, 40, "CONNECTED TO", 2, COLOR_TESTED);
            wifi_draw_name(50 + (words_length("CONNECTED TO") + 1) * 12, 40, network, 30, 2,
                           COLOR_TEXT);
            return;
        }
        joining |= wifi_is_saved(screen, network);
    }
    /* A saved network in range connects by itself, once the services are up. */
    label_text(50, 40, joining && (screen->radio.scanning || screen->radio.link_until)
                           ? "CONNECTING..." : "NOT CONNECTED", 2, COLOR_MUTED);
}

static void wifi_list_status(const struct wifi_screen *screen) {
    const struct wifi_network *network;
    wifi_draw_state(screen);
    wifi_draw_switch(screen->selected == WIFI_SWITCH_ROW);
    if (screen->selected == WIFI_SWITCH_ROW) {
        screen_line(400, "SAVED NETWORKS ARE KEPT", 2, COLOR_MUTED);
        return;
    }
    network = &wifi_networks[screen->selected];
    screen_line(400, network->security == WIFI_OTHER
                       ? "THIS KIND OF SIGN-IN ISN'T SUPPORTED YET"
                       : (network->security == WIFI_OPEN
                              ? "OPEN NETWORK, NO PASSWORD"
                              : (screen->radio.scanning ? "STILL SEARCHING..." : "")),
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
    screen_clear();
    for (index = screen->top; index < screen->count && index < screen->top + WIFI_LIST_ROWS; index++)
        wifi_show_row(screen, index);
    wifi_list_status(screen);
    wifi_hint("A JOIN  X MORE  Y SCAN AGAIN  B BACK");
}

static void wifi_list_move(struct wifi_screen *screen, int step) {
    int previous = screen->selected;
    int top = screen->top;
    /* count networks and the switch above them. */
    screen->selected = (screen->selected + step + screen->count + 2) % (screen->count + 1) - 1;
    if (screen->selected == WIFI_SWITCH_ROW) screen->top = 0;
    else if (screen->selected < screen->top) screen->top = screen->selected;
    if (screen->selected >= screen->top + WIFI_LIST_ROWS)
        screen->top = screen->selected - WIFI_LIST_ROWS + 1;
    if (screen->top != top) {
        wifi_draw_list(screen);
        return;
    }
    if (previous != WIFI_SWITCH_ROW) wifi_show_row(screen, previous);
    if (screen->selected != WIFI_SWITCH_ROW) wifi_show_row(screen, screen->selected);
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
    if (screen->selected == WIFI_SWITCH_ROW) before = 0;
    if (before) radio_copy(&held, &wifi_networks[screen->selected], sizeof(held));
    if (!radio_collect(&screen->radio, wifi_networks, &screen->count)) return;
    radio_sort(wifi_networks, screen->count);
    if (before)
        for (index = 0; index < screen->count; index++)
            if (radio_same(&held, &wifi_networks[index])) screen->selected = index;
    if (screen->selected != WIFI_SWITCH_ROW && screen->selected < screen->top) screen->top = screen->selected;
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

/* The MORE page: the switch, a network that hides its name, the saved ones. */
static void wifi_draw_more_row(const struct wifi_screen *screen, int index) {
    int y = WIFI_ROW_Y + (index - screen->more_top) * WIFI_ROW_H;
    int selected = index == screen->more_selected;
    u32 text = selected ? WIFI_COLOR_BAR_TEXT : COLOR_TEXT;
    rectangle(50, y, 620, WIFI_ROW_H - 4, selected ? COLOR_ACTIVE : WIFI_COLOR_BACKGROUND);
    if (index == WIFI_MORE_SWITCH) {
        label_text(62, y + 7, wifi_switched_on() ? "TURN WI-FI OFF" : "TURN WI-FI ON", 3, text);
        return;
    }
    if (index == WIFI_MORE_HIDDEN) {
        label_text(62, y + 7, "JOIN A HIDDEN NETWORK", 3, text);
        return;
    }
    wifi_draw_name(62, y + 7, &wifi_saved[index - WIFI_MORE_SAVED], 27, 3, text);
    label_text(658 - 5 * 12, y + 12, "SAVED", 2, selected ? WIFI_COLOR_BAR_TEXT : COLOR_MUTED);
}

static void wifi_draw_more(struct wifi_screen *screen) {
    int index;
    screen->view = WIFI_VIEW_MORE;
    screen_clear();
    for (index = screen->more_top;
         index < screen->more_count && index < screen->more_top + WIFI_LIST_ROWS; index++)
        wifi_draw_more_row(screen, index);
    wifi_hint(screen->more_selected == WIFI_MORE_HIDDEN ? "A JOIN   B BACK"
              : screen->more_selected >= WIFI_MORE_SAVED ? "A FORGET   B BACK" : "A CHOOSE   B BACK");
}

static void wifi_more_move(struct wifi_screen *screen, int step) {
    int count = screen->more_count;
    screen->more_selected = (screen->more_selected + step + count) % count;
    if (screen->more_selected < screen->more_top) screen->more_top = screen->more_selected;
    if (screen->more_selected >= screen->more_top + WIFI_LIST_ROWS)
        screen->more_top = screen->more_selected - WIFI_LIST_ROWS + 1;
    wifi_draw_more(screen);
}

static void wifi_open_more(struct wifi_screen *screen) {
    screen->message_looking = 0;
    wifi_read_saved(screen);
    screen->more_count = WIFI_MORE_SAVED + screen->saved_count;
    if (screen->more_selected >= screen->more_count) screen->more_selected = screen->more_count - 1;
    screen->more_top = screen->more_selected < WIFI_LIST_ROWS
        ? 0 : screen->more_selected - WIFI_LIST_ROWS + 1;
    wifi_draw_more(screen);
}

/* Back from a page of its own: the list, or what stands in for it. */
static void wifi_back_to_list(struct wifi_screen *screen) {
    if (screen->count) {
        wifi_draw_list(screen);
        return;
    }
    screen->view = WIFI_VIEW_MESSAGE;
    screen->message_looking = screen->radio.scanning;
    if (screen->radio.scanning)
        wifi_message("LOOKING FOR NETWORKS", 0, 0, "X MORE   B BACK", COLOR_TEXT);
    else
        wifi_message("NO NETWORKS FOUND", 0, "MOVE CLOSER TO THE ROUTER", "X MORE   Y SCAN AGAIN   B BACK", COLOR_TEXT);
}

static void wifi_draw_password(struct wifi_screen *screen) {
    screen->keys.stars = screen->hidden && !screen->naming;
    keyboard_draw_field(&screen->keys);
}

static void wifi_draw_keyboard(struct wifi_screen *screen, const struct wifi_network *network) {
    screen->view = WIFI_VIEW_KEYBOARD;
    screen_clear();
    if (screen->naming) {
        label_text(50, 76, "THE NAME OF THE HIDDEN NETWORK", 2, COLOR_MUTED);
    } else {
        label_text(50, 76, "PASSWORD FOR", 2, COLOR_MUTED);
        wifi_draw_name(50 + 13 * 12, 76, network, 38, 2, COLOR_TEXT);
    }
    screen->keys.stars = screen->hidden && !screen->naming;
    screen->keys.done = screen->naming ? "NEXT" : "JOIN";
    keyboard_draw(&screen->keys);
    keyboard_status(&screen->keys, screen->naming ? "CAPITAL LETTERS AND SPACES MATTER"
                                 : screen->unseen && !screen->keys.length
                                       ? "LEAVE IT EMPTY FOR AN OPEN NETWORK" : 0);
    wifi_hint(screen->naming ? "A TYPE  B DELETE  Y PAGE  START NEXT"
                             : "A TYPE  B DELETE  Y PAGE  X HIDE  START JOIN");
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

/* The next press, while the list grows by itself. */
static u16 wifi_wait_press(struct wifi_screen *screen) {
    struct wifi_radio *radio = &screen->radio;
    for (;;) {
        static const struct timespec often = {0, 100000000L};
        static const struct timespec seldom = {0, 500000000L};
        struct pollfd poll[2];
        long result;
        int ended = 0;
        if (!radio->scanning && !radio->link_until) return input_next_press(screen->input);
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
            if (event.type == EV_KEY && event.value == 1)
                return (u16)layout_code(press_layout, event.code);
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
                wifi_message("NO NETWORKS FOUND", 0, "MOVE CLOSER TO THE ROUTER", "X MORE   Y SCAN AGAIN   B BACK", COLOR_TEXT);
            } else if (screen->view == WIFI_VIEW_LIST) {
                wifi_list_status(screen);
            }
        } else {
            wifi_grow_list(screen);
            if (screen->count && wifi_networks[0].in_use) radio->link_until = 0;
            if (radio->link_until && radio_now() > radio->link_until) {
                /* Given up: the line stops saying that it is connecting. */
                radio->link_until = 0;
                if (screen->view == WIFI_VIEW_LIST) wifi_list_status(screen);
            }
        }
    }
}

/* A network was picked: its password comes first, the services meanwhile. */
static const struct wifi_network *wifi_choose(struct wifi_screen *screen) {
    radio_copy(&screen->chosen, &wifi_networks[screen->selected], sizeof(screen->chosen));
    if (screen->chosen.security == WIFI_OTHER) return 0;
    screen->radio.scanning = 0;
    screen->radio.link_until = 0;
    /* On it already: there is nothing to start or to type. */
    if (screen->chosen.in_use) return &screen->chosen;
    wifi_services_start(screen, 1);
    return &screen->chosen;
}

static void wifi_show_connected(struct wifi_screen *screen, const struct wifi_network *network) {
    screen->view = WIFI_VIEW_MESSAGE;
    screen->info = 1;
    wifi_message("CONNECTED TO", network,
                 network->signal >= 67 ? "SIGNAL: STRONG"
                 : network->signal >= 34 ? "SIGNAL: FAIR" : "SIGNAL: WEAK",
                 "B BACK", COLOR_TESTED);
}

/* A saved network needs no password. Returns 1 when connected. */
static int wifi_connect(struct wifi_screen *screen, const struct wifi_network *network) {
    int status;
    /* A login that fails is tried once more. */
    wifi_message("CONNECTING TO", network, "THIS CAN TAKE OVER A MINUTE", 0, COLOR_TEXT);
    wifi_services_wait(screen);
    status = wifi_helper("wifi-connect", network->hex, 0, 0, 0, 0);
    wifi_drain_input(screen->input);
    screen->view = WIFI_VIEW_MESSAGE;
    if (status == 0) {
        wifi_message("CONNECTED TO", network, "WI-FI STAYS ON UNTIL YOU TURN IT OFF",
                     "A DONE", COLOR_TESTED);
        return 1;
    }
    if (status == 69) {
        wifi_message("WI-FI DIDN'T START", 0, "CLOSE THIS SCREEN AND OPEN IT AGAIN",
                     "B BACK", COLOR_DANGER);
        return 0;
    }
    if (status == 70) {
        wifi_message("CAN'T FIND", network, "MOVE CLOSER TO THE ROUTER, THEN TRY AGAIN",
                     "B BACK", COLOR_DANGER);
        return 0;
    }
    wifi_message("COULDN'T CONNECT TO", network,
                 network->security == WIFI_OPEN ? "THE NETWORK REJECTED THE CONNECTION"
                                                : "IF THE PASSWORD CHANGED, ENTER THE NEW ONE",
                 network->security == WIFI_OPEN ? "B BACK" : "A TYPE PASSWORD   B BACK",
                 COLOR_DANGER);
    return 0;
}

static int wifi_scan(struct wifi_screen *screen);

/* Off: nothing is scanned or started until it is turned on. */
static void wifi_draw_off(struct wifi_screen *screen) {
    screen->view = WIFI_VIEW_OFF;
    screen->message_looking = 0;
    screen_clear();
    wifi_draw_switch(1);
    screen_line(400, "SAVED NETWORKS ARE KEPT", 2, COLOR_MUTED);
    wifi_hint("A TURN ON   B BACK");
}

/* The switch: off takes the radio and its services down, and they stay down. */
static void wifi_switch(struct wifi_screen *screen) {
    int off = wifi_switched_on();
    wifi_message(off ? "TURNING WI-FI OFF" : "TURNING WI-FI ON", 0, 0, 0, COLOR_TEXT);
    wifi_services_wait(screen);
    radio_close(&screen->radio);
    screen->radio.scanning = 0;
    screen->radio.link_until = 0;
    screen->services_up = 0;
    (void)wifi_helper(off ? "off" : "on", 0, 0, 0, 0, 0);
    wifi_drain_input(screen->input);
    if (off) wifi_draw_off(screen);
    else (void)wifi_scan(screen);
}

static int wifi_scan(struct wifi_screen *screen) {
    int status;
    wifi_services_wait(screen);
    screen->count = 0;
    screen->selected = 0;
    screen->top = 0;
    screen->view = WIFI_VIEW_MESSAGE;
    wifi_message("LOOKING FOR NETWORKS", 0, 0, "X MORE   B BACK", COLOR_TEXT);
    if (radio_open(&screen->radio)) {
        screen->message_looking = 1;
        radio_ask(&screen->radio);
        return 0;
    }
    wifi_message("LOOKING FOR NETWORKS", 0, "TURNING WI-FI ON", 0, COLOR_TEXT);
    status = wifi_helper("wifi-scan", 0, 0, 0, 0, 0);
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
                     "SEE BIRD/LOG/NETWORK-LATEST.LOG FOR DETAILS",
                     "Y TRY AGAIN   B BACK", COLOR_DANGER);
        return 0;
    }
    if (screen->count == 0) {
        wifi_message("NO NETWORKS FOUND", 0, "MOVE CLOSER TO THE ROUTER", "X MORE   Y SCAN AGAIN   B BACK", COLOR_TEXT);
        return 0;
    }
    wifi_draw_list(screen);
    return 1;
}

/* Returns 1 when connected. */
static int wifi_join(struct wifi_screen *screen, const struct wifi_network *network) {
    static const char *const kinds[3] = {"open", "psk", "sae"};
    int status;
    int security = screen->unseen && !screen->keys.length ? WIFI_OPEN : network->security;
    wifi_message("CONNECTING TO", network, "THIS CAN TAKE UP TO 30 SECONDS", 0, COLOR_TEXT);
    wifi_services_wait(screen);
    status = wifi_helper("wifi-join", network->hex, kinds[security], screen->unseen ? "hidden" : 0,
                         security == WIFI_OPEN ? 0 : screen->keys.text, screen->keys.length);
    wifi_drain_input(screen->input);
    screen->view = WIFI_VIEW_MESSAGE;
    if (status == 0) {
        wifi_message("CONNECTED TO", network, "WI-FI STAYS ON UNTIL YOU TURN IT OFF",
                     "A DONE", COLOR_TESTED);
        return 1;
    }
    if (status == 69) {
        wifi_message("WI-FI DIDN'T START", 0, "CLOSE THIS SCREEN AND OPEN IT AGAIN",
                     "A TRY AGAIN   B BACK", COLOR_DANGER);
        return 0;
    }
    if (status == 70) {
        wifi_message("CAN'T FIND", network, "MOVE CLOSER TO THE ROUTER, THEN TRY AGAIN",
                     "A TRY AGAIN   B BACK", COLOR_DANGER);
        return 0;
    }
    wifi_message("COULDN'T CONNECT TO", network,
                 screen->unseen ? "CHECK THE NAME AND THE PASSWORD"
                 : network->security == WIFI_OPEN ? "THE NETWORK REJECTED THE CONNECTION"
                                                : "CHECK THE PASSWORD, OR MOVE CLOSER TO THE ROUTER",
                 network->security == WIFI_OPEN ? "B BACK" : "A TRY AGAIN   B BACK",
                 COLOR_DANGER);
    return 0;
}

static void wifi_ask_text(struct wifi_screen *screen, const struct wifi_network *network) {
    keyboard_start(&screen->keys, "");
    wifi_draw_keyboard(screen, network);
}

/* The typed name becomes the chosen network, and its password is next. */
static void wifi_take_name(struct wifi_screen *screen) {
    static const char digits[] = "0123456789ABCDEF";
    struct wifi_network *chosen = &screen->chosen;
    int index;
    for (index = 0; index < screen->keys.length; index++) {
        u8 c = (u8)screen->keys.text[index];
        chosen->ssid[index] = c;
        chosen->hex[index * 2] = digits[c >> 4];
        chosen->hex[index * 2 + 1] = digits[c & 15];
    }
    chosen->hex[index * 2] = '\0';
    chosen->ssid_length = (u8)index;
    chosen->security = WIFI_PSK;
    chosen->in_use = 0;
    screen->naming = 0;
    screen->radio.scanning = 0;
    screen->radio.link_until = 0;
    wifi_services_start(screen, 1);
    wifi_ask_text(screen, chosen);
}

static void wifi_forget(struct wifi_screen *screen) {
    const struct wifi_network *network = &wifi_saved[screen->more_selected - WIFI_MORE_SAVED];
    int index;
    int status;
    wifi_message("FORGETTING", network, 0, 0, COLOR_TEXT);
    wifi_services_wait(screen);
    status = wifi_helper("wifi-forget", network->hex, 0, 0, 0, 0);
    wifi_drain_input(screen->input);
    if (status) {
        screen->view = WIFI_VIEW_ASK;
        wifi_message("COULDN'T FORGET", network, 0, "A TRY AGAIN   B BACK", COLOR_DANGER);
        return;
    }
    for (index = 0; index < screen->count; index++)
        if (radio_same(network, &wifi_networks[index])) wifi_networks[index].in_use = 0;
    wifi_open_more(screen);
}

static void wifi_session(struct wifi_screen *screen) {
    const struct wifi_network *network = 0;
    int connected = 0;
    wifi_read_saved(screen);
    if (wifi_switched_on()) {
        wifi_keep_saved(screen);
        (void)wifi_scan(screen);
    } else wifi_draw_off(screen);
    for (;;) {
        u16 code = wifi_wait_press(screen);
        if (!code) return;
        if (screen->view == WIFI_VIEW_OFF) {
            if (code == BIRD_BUTTON_B) return;
            if (code == BIRD_BUTTON_A) wifi_switch(screen);
            continue;
        }
        if (screen->view == WIFI_VIEW_MESSAGE) {
            if (connected) {
                if (code == BIRD_BUTTON_A || code == BIRD_BUTTON_B) return;
            } else if (code == BIRD_BUTTON_B) {
                if (!network && !screen->info) return;
                wifi_back_to_list(screen);
                screen->info = 0;
                network = 0;
            } else if (screen->info) {
                continue;
            } else if (code == BIRD_BUTTON_X && !network) {
                screen->more_selected = 0;
                wifi_open_more(screen);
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
            else if (code == BIRD_BUTTON_X) {
                screen->more_selected = 0;
                wifi_open_more(screen);
            }
            else if (code == BIRD_BUTTON_A && screen->selected == WIFI_SWITCH_ROW) {
                network = 0;
                wifi_switch(screen);
            }
            else if (code == BIRD_BUTTON_A) {
                network = wifi_choose(screen);
                if (!network) continue;
                screen->unseen = 0;
                if (network->in_use) {
                    wifi_show_connected(screen, network);
                    network = 0;
                } else if (wifi_is_saved(screen, network)) connected = wifi_connect(screen, network);
                else if (network->security == WIFI_OPEN) connected = wifi_join(screen, network);
                else wifi_ask_text(screen, network);
            }
        } else if (screen->view == WIFI_VIEW_MORE) {
            if (code == BIRD_BUTTON_B) {
                wifi_back_to_list(screen);
            } else if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
                wifi_more_move(screen, code == BTN_DPAD_UP ? -1 : 1);
            } else if (code == BIRD_BUTTON_A && screen->more_selected >= WIFI_MORE_SAVED) {
                screen->view = WIFI_VIEW_ASK;
                wifi_message("FORGET", &wifi_saved[screen->more_selected - WIFI_MORE_SAVED],
                             "THE PASSWORD MUST BE ENTERED AGAIN", "A FORGET   B KEEP", COLOR_TEXT);
            } else if (code == BIRD_BUTTON_A && screen->more_selected == WIFI_MORE_SWITCH) {
                wifi_switch(screen);
                network = 0;
            } else if (code == BIRD_BUTTON_A) {
                screen->unseen = 1;
                screen->naming = 1;
                network = &screen->chosen;
                wifi_ask_text(screen, network);
            }
        } else if (screen->view == WIFI_VIEW_ASK) {
            if (code == BIRD_BUTTON_B) wifi_draw_more(screen);
            else if (code == BIRD_BUTTON_A) wifi_forget(screen);
        } else {
            int limit = screen->naming ? WIFI_SSID_MAX : WIFI_PASSWORD_MAX;
            int result;
            if (code == BIRD_BUTTON_X && !screen->naming) {
                screen->hidden ^= 1;
                wifi_draw_password(screen);
                continue;
            }
            result = keyboard_press(&screen->keys, code, limit);
            if (result == KEYBOARD_TYPED) {
                keyboard_status(&screen->keys, 0);
            } else if (result == KEYBOARD_FULL) {
                keyboard_status(&screen->keys, screen->naming ? "MAXIMUM NAME LENGTH REACHED"
                                                              : "MAXIMUM PASSWORD LENGTH REACHED");
            } else if (result == KEYBOARD_LEAVE) {
                network = 0;
                screen->naming = 0;
                wifi_back_to_list(screen);
            } else if (result == KEYBOARD_DONE) {
                if (screen->naming) {
                    if (screen->keys.length) wifi_take_name(screen);
                } else if (!(screen->unseen && !screen->keys.length) &&
                           !wifi_password_ok(screen->keys.text, screen->keys.length,
                                             network->security))
                    keyboard_status(&screen->keys, "USE 8 TO 63 CHARACTERS");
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
