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

#define WIFI_OPEN 0
#define WIFI_PSK 1
#define WIFI_SAE 2
#define WIFI_OTHER 3

/* The page's list, under its title and above the hint. */
#define WIFI_LIST_Y 28
#define WIFI_LIST_END 396
#define WIFI_NOTE_Y 404
#define WIFI_ROW_H 44
#define WIFI_HEAD_H 34
/* Rows that can be on the panel at once: the shortest is a heading. */
#define WIFI_SLOTS ((WIFI_LIST_END - WIFI_LIST_Y) / WIFI_HEAD_H + 1)
/* The switch, two headings, the hidden network and every network. */
#define WIFI_MAX_ITEMS (2 * WIFI_MAX_NETWORKS + 4)

struct wifi_network {
    u8 ssid[WIFI_SSID_MAX];
    u8 ssid_length;
    u8 signal;
    u8 security;
    u8 in_use;
    u8 remembered; /* from the last search, not heard in this one */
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
            network->remembered = 0;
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

/* While a network is being joined: the pad, on which B stops it, else -1. */
static int wifi_stop_pad = -1;
static int wifi_stop_asked;
static void wifi_show_stopping(void);
/* While it is there, the join that runs gives up (bird-network.sh). */
#define WIFI_STOP_FLAG "/run/bird/wifi-join-stop"
static int wifi_helper(const char *command, const char *hex, const char *kind,
                       const char *extra, const char *input, int input_length);
static void wifi_stop_join(void);

static int wifi_paged;     /* the menu shows it as a page of its own (bird-wifi-page.h) */
static int wifi_page_left; /* and has left it */
static u16 wifi_page_press(int fd);

/* Whether what the pad has to say includes B. */
static int wifi_heard_stop(void) {
    struct input_event event;
    if (wifi_paged) {
        u16 code = wifi_page_press(wifi_stop_pad);
        return wifi_page_left || code == BIRD_BUTTON_B;
    }
    if (sys_read(wifi_stop_pad, &event, sizeof(event)) != sizeof(event)) {
        wifi_stop_pad = -1;
        return 0;
    }
    return event.type == EV_KEY && event.value == 1 &&
           (u16)layout_code(press_layout, event.code) == BIRD_BUTTON_B;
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
        if (wifi_stop_pad >= 0 && !wifi_stop_asked) {
            struct pollfd poll[2];
            poll[0].fd = wifi_stop_pad;
            poll[1].fd = out_pipe[0];
            poll[0].events = poll[1].events = POLLIN;
            poll[0].revents = poll[1].revents = 0;
            result = sys_ppoll(poll, 2, 0);
            if (result == -EINTR) continue;
            if (result > 0 && poll[0].revents) {
                if (wifi_heard_stop()) {
                    wifi_stop_asked = 1;
                    wifi_show_stopping();
                    wifi_stop_join();
                }
                continue;
            }
        }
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

/* Runs beside the join, and leaves its answer alone. */
static void wifi_stop_join(void) {
    int status = 0;
    long result;
    long pid;
    wifi_argv[0] = "bash";
    wifi_argv[1] = WIFI_HELPER;
    wifi_argv[2] = "wifi-stop-join";
    wifi_argv[3] = 0;
    pid = syscall6(220, 17 /* SIGCHLD */, 0, 0, 0, 0, 0);
    if (pid == 0) {
        long null = sys_open("/dev/null", O_RDWR);
        (void)syscall6(24, null, 0, 0, 0, 0, 0);
        (void)syscall6(24, null, 1, 0, 0, 0, 0);
        (void)syscall6(24, null, 2, 0, 0, 0, 0);
        (void)syscall6(221, (long)WIFI_SHELL, (long)wifi_argv, (long)wifi_envp, 0, 0, 0);
        sys_exit(127);
    }
    if (pid < 0) return;
    do {
        result = syscall6(260, pid, (long)&status, 0, 0, 0, 0);
    } while (result == -EINTR);
}

struct wifi_screen {
    int input;
    int view;
    int count;
    int top;             /* the first row on the panel */
    int hidden;          /* the password shows as stars */
    int unseen;          /* the chosen network hides its name */
    int naming;          /* the keyboard asks for that name */
    int saved_count;     /* networks in wifi_saved */
    int info;            /* the message only tells, and B goes back */
    int stale;           /* Wi-Fi came on for one network: the list is not searched yet */
    int recalled;        /* the list began as the last one: rows keep their order */
    int trying;          /* what the line of the chosen network says, WIFI_TRY_* */
    int failed;          /* what the helper answered when that is WIFI_TRY_FAILED */
    long services;       /* the running wifi-start, or 0 */
    int services_up;
    struct wifi_radio radio;
    struct wifi_network chosen; /* the list may move while a password is typed */
    struct wifi_network held;   /* the network under the highlight */
    u8 held_kind;               /* the row under the highlight */
    struct keyboard keys;
};

#define WIFI_VIEW_LIST 0
#define WIFI_VIEW_KEYBOARD 1
#define WIFI_VIEW_MESSAGE 2
#define WIFI_VIEW_ASK 4
#define WIFI_VIEW_OFF 5

#define WIFI_TRY_NONE 0
#define WIFI_TRY_CONNECTING 1
#define WIFI_TRY_STOPPING 2
#define WIFI_TRY_FAILED 3

/* The rows, top to bottom, as on a phone: the switch, the network the
 * handheld is on, the other known ones under their heading, then the rest. */
#define WIFI_ITEM_NONE 0
#define WIFI_ITEM_SWITCH 1
#define WIFI_ITEM_CURRENT 2 /* index into wifi_networks */
#define WIFI_ITEM_MINE 3    /* index into wifi_saved */
#define WIFI_ITEM_OTHER 4   /* index into wifi_networks */
#define WIFI_ITEM_HIDDEN 5  /* a network that hides its name */
#define WIFI_ITEM_HEAD_MINE 6
#define WIFI_ITEM_HEAD_OTHER 7

struct wifi_item {
    u8 kind;
    u8 index;
};

static struct wifi_item wifi_items[WIFI_MAX_ITEMS];
static int wifi_item_count;
/* What each place on the panel shows, so only what changed is drawn. */
static u32 wifi_drawn[WIFI_SLOTS];
static int wifi_drawn_end;
static const char *wifi_drawn_hint;
static const char *wifi_drawn_note;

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
    int index, place;
    screen->saved_count = status == 0 ? wifi_parse_scan(wifi_output, string_length(wifi_output),
                                                        wifi_saved, WIFI_MAX_NETWORKS) : 0;
    /* By name, so that a known network keeps its place. */
    for (index = 1; index < screen->saved_count; index++) {
        struct wifi_network moving;
        radio_copy(&moving, &wifi_saved[index], sizeof(moving));
        for (place = index; place > 0; place--) {
            const char *a = moving.hex, *b = wifi_saved[place - 1].hex;
            while (*a && *a == *b) a++, b++;
            if (*a >= *b) break;
            radio_copy(&wifi_saved[place], &wifi_saved[place - 1], sizeof(moving));
        }
        radio_copy(&wifi_saved[place], &moving, sizeof(moving));
    }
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

static void wifi_page_message(const char *first, const struct wifi_network *network,
                              const char *second, const char *help);

static void wifi_message(const char *first, const struct wifi_network *network,
                         const char *second, const char *help, u32 color) {
    if (wifi_paged) {
        wifi_page_message(first, network, second, help);
        return;
    }
    screen_clear();
    label_text(50, 150, first, 3, color);
    if (network) wifi_draw_name(50, 200, network, 34, 3, COLOR_TEXT);
    if (second) label_text(50, 260, second, 2, COLOR_MUTED);
    if (help) wifi_hint(help);
}

/* The entry the radio heard for a network, or 0. */
static const struct wifi_network *wifi_heard(const struct wifi_screen *screen,
                                             const struct wifi_network *network) {
    int index;
    for (index = 0; index < screen->count; index++)
        if (radio_same(network, &wifi_networks[index])) return &wifi_networks[index];
    return 0;
}

static const struct wifi_network *wifi_item_network(const struct wifi_item *item) {
    if (item->kind == WIFI_ITEM_MINE) return &wifi_saved[item->index];
    if (item->kind == WIFI_ITEM_CURRENT || item->kind == WIFI_ITEM_OTHER)
        return &wifi_networks[item->index];
    return 0;
}

static void wifi_add_item(int kind, int index) {
    if (wifi_item_count == WIFI_MAX_ITEMS) return;
    wifi_items[wifi_item_count].kind = (u8)kind;
    wifi_items[wifi_item_count++].index = (u8)index;
}

static void wifi_build(const struct wifi_screen *screen) {
    const struct wifi_network *current = 0;
    int index, mine = 0;
    wifi_item_count = 0;
    wifi_add_item(WIFI_ITEM_SWITCH, 0);
    /* Off, the known networks stay, to be joined or forgotten. */
    if (screen->view == WIFI_VIEW_OFF) {
        for (index = 0; index < screen->saved_count; index++) {
            if (!index) wifi_add_item(WIFI_ITEM_HEAD_MINE, 0);
            wifi_add_item(WIFI_ITEM_MINE, index);
        }
        return;
    }
    for (index = 0; index < screen->count && !current; index++)
        if (wifi_networks[index].in_use) {
            current = &wifi_networks[index];
            wifi_add_item(WIFI_ITEM_CURRENT, index);
        }
    for (index = 0; index < screen->saved_count; index++) {
        if (current && radio_same(current, &wifi_saved[index])) continue;
        if (!mine++) wifi_add_item(WIFI_ITEM_HEAD_MINE, 0);
        wifi_add_item(WIFI_ITEM_MINE, index);
    }
    wifi_add_item(WIFI_ITEM_HEAD_OTHER, 0);
    for (index = 0; index < screen->count; index++)
        if (&wifi_networks[index] != current && !wifi_is_saved(screen, &wifi_networks[index]))
            wifi_add_item(WIFI_ITEM_OTHER, index);
    wifi_add_item(WIFI_ITEM_HIDDEN, 0);
}

static int wifi_item_selectable(const struct wifi_item *item) {
    return item->kind != WIFI_ITEM_HEAD_MINE && item->kind != WIFI_ITEM_HEAD_OTHER;
}

/* Where the highlight is now. It stays with its network as the list moves,
 * so a press always means the name the person was looking at. Before anyone
 * moved it, it takes the first network there is, never the switch. */
static int wifi_selection(struct wifi_screen *screen) {
    const struct wifi_network *network;
    int index;
    for (index = 0; index < wifi_item_count; index++) {
        network = wifi_item_network(&wifi_items[index]);
        if (network ? screen->held_kind == WIFI_ITEM_CURRENT && radio_same(network, &screen->held)
                    : wifi_items[index].kind == screen->held_kind)
            return index;
    }
    /* Off, the highlight starts on the switch. */
    if (screen->view == WIFI_VIEW_OFF) return 0;
    for (index = 0; index < wifi_item_count; index++)
        if (wifi_item_network(&wifi_items[index])) return index;
    return -1;
}

static void wifi_hold(struct wifi_screen *screen, int index) {
    const struct wifi_network *network = wifi_item_network(&wifi_items[index]);
    screen->held_kind = network ? WIFI_ITEM_CURRENT : wifi_items[index].kind;
    if (network) radio_copy(&screen->held, network, sizeof(screen->held));
}

static int wifi_item_height(const struct wifi_item *item) {
    return wifi_item_selectable(item) ? WIFI_ROW_H : WIFI_HEAD_H;
}

/* Scroll just far enough to show the highlight, with its heading. */
static void wifi_scroll(struct wifi_screen *screen, int selected) {
    int index, high;
    if (screen->top >= wifi_item_count) screen->top = 0;
    if (selected < 0) return;
    if (selected <= screen->top) {
        screen->top = selected;
        if (selected && !wifi_item_selectable(&wifi_items[selected - 1])) screen->top--;
    }
    /* From the switch down, whenever that shows the highlight. */
    for (high = 0, index = 0; index <= selected; index++)
        high += wifi_item_height(&wifi_items[index]);
    if (high <= WIFI_LIST_END - WIFI_LIST_Y) {
        screen->top = 0;
        return;
    }
    for (;;) {
        for (high = 0, index = screen->top; index <= selected; index++)
            high += wifi_item_height(&wifi_items[index]);
        if (high <= WIFI_LIST_END - WIFI_LIST_Y || screen->top >= selected) return;
        screen->top++;
    }
}

/* The switch's state at the right of its row, "< ON >", with the arrows the
 * menu puts around a setting's value. */
static void wifi_value(int y, const char *value, u32 tone) {
    int x = 640 - words_length(value) * 18, row;
    label_text(x, y, value, 3, tone);
    for (row = 0; row < 5; row++) {
        int in = 3 * (row < 3 ? row : 4 - row);
        rectangle(x - 15 - in, y + 3 + row * 3, 3, 3, tone);
        rectangle(649 + in, y + 3 + row * 3, 3, 3, tone);
    }
}

/* Whether a join was tried, or runs, on this row. A network that hides its
 * name has no row of its own until it is joined: "Other..." stands for it. */
static int wifi_item_tried(const struct wifi_screen *screen, const struct wifi_item *item) {
    const struct wifi_network *network = wifi_item_network(item);
    if (screen->trying == WIFI_TRY_NONE) return 0;
    if (screen->unseen) return item->kind == WIFI_ITEM_HIDDEN;
    return network && radio_same(network, &screen->chosen);
}

/* The word at the right of a network's row. */
static const char *wifi_item_tag(const struct wifi_screen *screen, const struct wifi_item *item,
                                 const struct wifi_network *network,
                                 const struct wifi_network *heard) {
    int index;
    if (wifi_item_tried(screen, item))
        return screen->trying == WIFI_TRY_CONNECTING ? "CONNECTING..."
               : screen->trying == WIFI_TRY_STOPPING ? "STOPPING..."
               : screen->failed == 70 ? "NOT FOUND" : "FAILED";
    if (!network) return "";
    if (item->kind == WIFI_ITEM_CURRENT) return "CONNECTED";
    if (item->kind == WIFI_ITEM_OTHER) return network->security == WIFI_OPEN ? "OPEN" : "";
    /* A saved network in range joins by itself, once the services are up:
     * the first of them says so. */
    if (!heard || heard->remembered || !(screen->radio.scanning || screen->radio.link_until)) return "";
    for (index = 0; index < screen->count; index++)
        if (wifi_networks[index].in_use) return "";
    for (index = 0; index < item->index; index++)
        if (wifi_heard(screen, &wifi_saved[index])) return "";
    return "CONNECTING...";
}

static void wifi_draw_item(const struct wifi_item *item, int y, int selected, int off, int on,
                           u32 mark, const char *tag,
                           const struct wifi_network *network,
                           const struct wifi_network *heard) {
    u32 back = selected ? COLOR_ACTIVE : WIFI_COLOR_BACKGROUND;
    u32 text = selected ? WIFI_COLOR_BAR_TEXT : COLOR_TEXT;
    int height = wifi_item_height(item);
    int tag_width = words_length(tag) * 12;
    int bar, bars;
    rectangle(50, y, 620, height, WIFI_COLOR_BACKGROUND);
    if (!wifi_item_selectable(item)) {
        label_text(62, y + 12, item->kind == WIFI_ITEM_HEAD_MINE ? "KNOWN NETWORKS"
                                                                 : "OTHER NETWORKS",
                   2, COLOR_MUTED);
        if (tag_width) label_text(658 - tag_width, y + 12, tag, 2, COLOR_MUTED);
        return;
    }
    rectangle(50, y, 620, height - 4, back);
    if (item->kind == WIFI_ITEM_SWITCH) {
        label_text(62, y + 7, "WI-FI", 3, text);
        wifi_value(y + 7, on ? "ON" : "OFF", text);
        return;
    }
    if (item->kind == WIFI_ITEM_HIDDEN) {
        label_text(62, y + 7, "OTHER...", 3, text);
        if (tag_width) label_text(560 - tag_width, y + 12, tag, 2, selected ? text : mark);
        return;
    }
    /* Gray: nothing here can join it, or the search did not hear it. */
    if (!selected && (network->security == WIFI_OTHER || (!heard && !off))) text = COLOR_MUTED;
    wifi_draw_name(62, y + 7, network, (560 - 62 - tag_width - (tag_width ? 12 : 0)) / 18, 3, text);
    if (tag_width)
        label_text(560 - tag_width, y + 12, tag, 2, selected ? WIFI_COLOR_BAR_TEXT : mark);
    if (!heard) return;
    bars = heard->signal >= 75 ? 4 : heard->signal >= 50 ? 3 : heard->signal >= 25 ? 2 : 1;
    for (bar = 0; bar < 4; bar++) {
        int high = 8 + bar * 6;
        rectangle(580 + bar * 11, y + 32 - high, 8, high,
                  bar < bars ? text : (selected ? 0x00b89a3aU : COLOR_UNTESTED));
    }
}

/* Whether the search ended with no network at all. */
static const char *wifi_head_tag(const struct wifi_screen *screen, const struct wifi_item *item) {
    if (item->kind != WIFI_ITEM_HEAD_OTHER) return "";
    if (screen->radio.scanning) return "SEARCHING...";
    return screen->count ? "" : "NONE FOUND";
}

/* Everything a row shows, so that it is drawn again only when that changed. */
static u32 wifi_item_look(const struct wifi_item *item, int y, int selected, int on, const char *tag,
                          const struct wifi_network *network, const struct wifi_network *heard) {
    u32 look = 2166136261U;
    const char *at;
    u32 parts[5];
    int index;
    parts[0] = item->kind;
    parts[1] = (u32)y;
    parts[2] = (u32)selected;
    parts[3] = heard ? (u32)(heard->signal / 25U) * 8U + heard->security + 1U : 0U;
    parts[4] = item->kind == WIFI_ITEM_SWITCH ? (u32)on : 0U;
    for (index = 0; index < 5; index++) look = (look ^ parts[index]) * 16777619U;
    for (at = network ? network->hex : ""; *at; at++) look = (look ^ (u8)*at) * 16777619U;
    for (at = tag; *at; at++) look = (look ^ (u8)*at) * 16777619U;
    return look | 1U;
}

/* The line above the hint, about the row under the highlight. */
static const char *wifi_list_note(const struct wifi_screen *screen, int selected) {
    const struct wifi_network *network;
    if (screen->trying == WIFI_TRY_CONNECTING) return "THIS CAN TAKE OVER A MINUTE";
    if (screen->trying == WIFI_TRY_STOPPING) return "";
    if (selected >= 0 && wifi_item_tried(screen, &wifi_items[selected])) {
        if (screen->failed == 69) return "WI-FI DIDN'T START";
        if (screen->failed == 70) return "MOVE CLOSER TO THE ROUTER, THEN TRY AGAIN";
        if (screen->unseen) return "CHECK THE NAME AND THE PASSWORD";
        if (screen->chosen.security == WIFI_OPEN) return "THE NETWORK REJECTED THE CONNECTION";
        return wifi_is_saved(screen, &screen->chosen)
                   ? "IF THE PASSWORD CHANGED, ENTER THE NEW ONE"
                   : "CHECK THE PASSWORD, OR MOVE CLOSER TO THE ROUTER";
    }
    if (selected >= 0 && wifi_items[selected].kind == WIFI_ITEM_SWITCH)
        return "SAVED NETWORKS ARE KEPT";
    if (selected < 0 || screen->view == WIFI_VIEW_OFF) return "";
    network = wifi_item_network(&wifi_items[selected]);
    if (!network) return "A NETWORK THAT HIDES ITS NAME";
    if (wifi_items[selected].kind == WIFI_ITEM_MINE && !wifi_heard(screen, network))
        return screen->radio.scanning ? "" : "NOT IN RANGE";
    if (network->security == WIFI_OTHER) return "THIS KIND OF SIGN-IN ISN'T SUPPORTED YET";
    return wifi_items[selected].kind == WIFI_ITEM_OTHER && network->security == WIFI_OPEN
               ? "OPEN NETWORK, NO PASSWORD" : "";
}

static const char *wifi_list_hint(const struct wifi_screen *screen, int selected) {
    if (screen->trying == WIFI_TRY_CONNECTING) return "B STOP";
    if (screen->trying == WIFI_TRY_STOPPING) return "";
    if (selected >= 0 && wifi_item_tried(screen, &wifi_items[selected])) {
        const struct wifi_network *network = wifi_item_network(&wifi_items[selected]);
        int saved = network && wifi_is_saved(screen, network);
        if (screen->failed != 70 && screen->chosen.security != WIFI_OPEN)
            return saved ? "A TYPE PASSWORD   X FORGET   B BACK" : "A TRY AGAIN   B BACK";
        return saved ? "A TRY AGAIN   X FORGET   B BACK" : "A TRY AGAIN   B BACK";
    }
    if (screen->view == WIFI_VIEW_OFF)
        return selected > 0 ? "A CONNECT   X FORGET   B BACK" : "A TURN ON   B BACK";
    if (selected < 0) return "B BACK";
    switch (wifi_items[selected].kind) {
    case WIFI_ITEM_SWITCH: return "A TURN OFF   Y SCAN AGAIN   B BACK";
    case WIFI_ITEM_CURRENT:
        return wifi_is_saved(screen, wifi_item_network(&wifi_items[selected]))
                   ? "A DETAILS   X FORGET   B BACK" : "A DETAILS   B BACK";
    case WIFI_ITEM_MINE: return "A CONNECT   X FORGET   Y SCAN AGAIN   B BACK";
    default: return "A JOIN   Y SCAN AGAIN   B BACK";
    }
}

#include "bird-wifi-page.h"

/* The page, or what changed on it. whole: the panel shows something else. */
static void wifi_draw_page(struct wifi_screen *screen, int whole) {
    int selected, index, slot, y = WIFI_LIST_Y;
    const char *hint, *note;
    if (wifi_paged) {
        wifi_page_list(screen);
        return;
    }
    if (whole) {
        screen_clear();
        for (slot = 0; slot < WIFI_SLOTS; slot++) wifi_drawn[slot] = 0;
        wifi_drawn_end = WIFI_LIST_Y;
        wifi_drawn_hint = 0;
        wifi_drawn_note = 0;
    }
    wifi_build(screen);
    selected = wifi_selection(screen);
    wifi_scroll(screen, selected);
    for (index = screen->top, slot = 0; index < wifi_item_count && slot < WIFI_SLOTS;
         index++, slot++) {
        const struct wifi_item *item = &wifi_items[index];
        const struct wifi_network *network = wifi_item_network(item);
        const struct wifi_network *heard = network ? wifi_heard(screen, network) : 0;
        const char *tag = wifi_item_selectable(item)
                              ? wifi_item_tag(screen, item, network, heard)
                              : wifi_head_tag(screen, item);
        int on = screen->trying != WIFI_TRY_NONE || wifi_switched_on();
        u32 mark = wifi_item_tried(screen, item) && screen->trying == WIFI_TRY_FAILED
                       ? COLOR_DANGER
                       : item->kind == WIFI_ITEM_CURRENT ? COLOR_TESTED : COLOR_MUTED;
        u32 look = wifi_item_look(item, y, index == selected, on, tag, network, heard);
        if (y + wifi_item_height(item) > WIFI_LIST_END) break;
        /* A network shown under the highlight keeps it while the list grows,
         * so that a press means the name the person was looking at. */
        if (index == selected && heard) wifi_hold(screen, index);
        if (wifi_drawn[slot] != look) {
            wifi_draw_item(item, y, index == selected, screen->view == WIFI_VIEW_OFF, on, mark,
                           tag, network, heard);
            wifi_drawn[slot] = look;
        }
        y += wifi_item_height(item);
    }
    for (; slot < WIFI_SLOTS; slot++) wifi_drawn[slot] = 0;
    if (y < wifi_drawn_end) rectangle(50, y, 620, wifi_drawn_end - y, WIFI_COLOR_BACKGROUND);
    wifi_drawn_end = y;
    note = wifi_list_note(screen, selected);
    if (note != wifi_drawn_note) {
        screen_line(WIFI_NOTE_Y, note, 2, COLOR_MUTED);
        wifi_drawn_note = note;
    }
    hint = wifi_list_hint(screen, selected);
    if (hint != wifi_drawn_hint) {
        rectangle(40, 430, 660, 40, WIFI_COLOR_BACKGROUND);
        wifi_hint(hint);
        wifi_drawn_hint = hint;
    }
}

/* The last whole list, so that the next one is there at once. In RAM only: the
 * names of the networks around are never written to the card. */
#define WIFI_HEARD_FILE "/run/bird/wifi-heard"

static void wifi_remember(const struct wifi_screen *screen) {
    if (screen->count)
        (void)wifi_put_file(WIFI_HEARD_FILE ".new", WIFI_HEARD_FILE, (const char *)wifi_networks,
                            (unsigned)screen->count * sizeof(wifi_networks[0]));
    else (void)syscall6(35, -100, (long)WIFI_HEARD_FILE, 0, 0, 0, 0);
}

/* Fills the list with the last one, each entry marked as not heard yet. */
static int wifi_recall(void) {
    static const char digits[] = "0123456789ABCDEF";
    long fd = sys_open(WIFI_HEARD_FILE, O_RDONLY | O_CLOEXEC), got;
    int count, index, at;
    if (fd < 0) return 0;
    got = sys_read((int)fd, wifi_networks, sizeof(wifi_networks));
    sys_close((int)fd);
    if (got <= 0 || got % (long)sizeof(wifi_networks[0])) return 0;
    count = (int)(got / (long)sizeof(wifi_networks[0]));
    for (index = 0; index < count; index++) {
        struct wifi_network *network = &wifi_networks[index];
        if (!network->ssid_length || network->ssid_length > WIFI_SSID_MAX) return 0;
        for (at = 0; at < network->ssid_length; at++) {
            network->hex[at * 2] = digits[network->ssid[at] >> 4];
            network->hex[at * 2 + 1] = digits[network->ssid[at] & 15];
        }
        network->hex[at * 2] = '\0';
        network->in_use = 0;
        network->remembered = 1;
    }
    return count;
}

static int wifi_unconfirmed(const struct wifi_screen *screen) {
    int index;
    for (index = 0; index < screen->count; index++)
        if (wifi_networks[index].remembered) return 1;
    return 0;
}

/* The search ended: what it did not hear goes. A highlight on such a network
 * moves to the nearest one that stays, not back to the top. */
static void wifi_prune(struct wifi_screen *screen) {
    int index, kept = 0, held = -1;
    for (index = 0; index < screen->count; index++) {
        if (screen->held_kind == WIFI_ITEM_CURRENT && wifi_networks[index].remembered &&
            screen->trying == WIFI_TRY_NONE && radio_same(&wifi_networks[index], &screen->held) &&
            !wifi_is_saved(screen, &wifi_networks[index]))
            held = kept;
        /* The one a join failed on stays, to say so, until the next search. */
        if (wifi_networks[index].remembered &&
            !(screen->trying != WIFI_TRY_NONE && radio_same(&wifi_networks[index], &screen->chosen)))
            continue;
        if (kept != index) radio_copy(&wifi_networks[kept], &wifi_networks[index], sizeof(wifi_networks[0]));
        kept++;
    }
    screen->count = kept;
    if (held < 0) return;
    for (index = held; index < kept; index++)
        if (!wifi_is_saved(screen, &wifi_networks[index])) break;
    if (index == kept)
        for (index = held - 1; index >= 0; index--)
            if (!wifi_is_saved(screen, &wifi_networks[index])) break;
    if (index >= 0 && index < kept) radio_copy(&screen->held, &wifi_networks[index], sizeof(screen->held));
}

static int wifi_scan(struct wifi_screen *screen);

static void wifi_back_to_list(struct wifi_screen *screen) {
    screen->view = wifi_switched_on() ? WIFI_VIEW_LIST : WIFI_VIEW_OFF;
    if (screen->view == WIFI_VIEW_LIST && screen->stale) {
        (void)wifi_scan(screen);
        return;
    }
    /* A pick stopped the search: finish it, so that a network that has gone leaves. */
    if (screen->view == WIFI_VIEW_LIST && !screen->radio.scanning && wifi_unconfirmed(screen) &&
        radio_open(&screen->radio))
        radio_ask(&screen->radio);
    wifi_draw_page(screen, 1);
}

static void wifi_list_move(struct wifi_screen *screen, int step) {
    int index, at;
    wifi_build(screen);
    at = wifi_selection(screen);
    /* With no network yet, down goes past the switch and up goes to it. */
    index = at >= 0 ? at : step > 0 ? 0 : 1;
    do index = (index + step + wifi_item_count) % wifi_item_count;
    while (!wifi_item_selectable(&wifi_items[index]));
    wifi_hold(screen, index);
    wifi_draw_page(screen, 0);
}

/* Take in what the radio heard. The highlight stays on its network. */
static void wifi_grow_list(struct wifi_screen *screen) {
    if (!radio_collect(&screen->radio, wifi_networks, &screen->count)) return;
    if (!screen->recalled) radio_sort(wifi_networks, screen->count);
    /* Heard after the search ended, while the page waits for the join. */
    if (!screen->radio.scanning) wifi_remember(screen);
    if (screen->view == WIFI_VIEW_LIST) wifi_draw_page(screen, 0);
}

static void wifi_draw_password(struct wifi_screen *screen) {
    screen->keys.stars = screen->hidden && !screen->naming;
    keyboard_draw_field(&screen->keys);
}

static void wifi_draw_keyboard(struct wifi_screen *screen, const struct wifi_network *network) {
    if (wifi_paged) {
        wifi_page_ask(screen, network);
        return;
    }
    screen->view = WIFI_VIEW_KEYBOARD;
    screen_clear();
    if (screen->naming) {
        label_text(50, 76, "THE NAME OF THE HIDDEN NETWORK", 2, COLOR_MUTED);
    } else {
#if BIRD_DEVICE_FB_WIDTH < 720
        /* A translated label may be wider than thirteen Latin cells. Keep
         * the full name on its own line before the keyboard field. */
        label_text(50, 50, "PASSWORD FOR", 2, COLOR_MUTED);
        wifi_draw_name(50, 76, network, 51, 2, COLOR_TEXT);
#else
        label_text(50, 76, "PASSWORD FOR", 2, COLOR_MUTED);
        wifi_draw_name(50 + 13 * 12, 76, network, 38, 2, COLOR_TEXT);
#endif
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
        if (wifi_paged) {
            (void)wifi_page_press(input);
            continue;
        }
        if (sys_read(input, &event, sizeof(event)) != sizeof(event)) return;
    }
}

/* The next press, while the list grows by itself. */
static u16 wifi_wait_press(struct wifi_screen *screen) {
    struct wifi_radio *radio = &screen->radio;
    for (;;) {
        static const struct timespec often = {0, 100000000L};
        static const struct timespec seldom = {0, 500000000L};
        static const struct timespec idle = {WIFI_LOOK_MS / 1000U, 0};
        int rests = !radio->scanning && !radio->link_until;
        struct pollfd poll[2];
        long result;
        int ended = 0;
        if (wifi_page_left || wifi_page_asks) return 0;
        if (rests && !wifi_paged) return input_next_press(screen->input);
        poll[0].fd = screen->input;
        poll[1].fd = radio->events;
        poll[0].events = poll[1].events = POLLIN;
        poll[0].revents = poll[1].revents = 0;
        result = sys_ppoll(poll, rests ? 1 : 2, rests ? &idle : radio->scanning ? &often : &seldom);
        if (result == -EINTR) continue;
        if (result < 0) return 0;
        if (rests && !result && !wifi_tell_menu(0)) return 0;
        if (poll[0].revents) {
            struct input_event event;
            if (!(poll[0].revents & POLLIN)) return 0;
            if (wifi_paged) {
                u16 code = wifi_page_press(screen->input);
                if (code == 0xffffU) return 0;
                if (code) return code;
                continue;
            }
            result = sys_read(screen->input, &event, sizeof(event));
            if (result == -EINTR || result == -EAGAIN) continue;
            if (result != sizeof(event) || input_leaves(&event)) return 0;
            if (event.type == EV_KEY && event.value == 1)
                return (u16)layout_code(press_layout, event.code);
            continue;
        }
        if (rests) continue;
        if (poll[1].revents) ended = radio_event(radio);
        if (radio->scanning) {
            wifi_grow_list(screen);
            radio_step(radio, ended);
            if (radio->scanning) continue;
            /* Everything was heard. A saved network now connects by itself. */
            wifi_prune(screen);
            wifi_remember(screen);
            wifi_services_start(screen, 0);
            radio->link_until = radio_now() + RADIO_LINK_LIMIT_NS;
            if (screen->view == WIFI_VIEW_LIST) wifi_draw_page(screen, 0);
        } else {
            wifi_grow_list(screen);
            /* A list that began as the last one is not sorted: it may stand anywhere. */
            for (int index = 0; index < screen->count; index++)
                if (wifi_networks[index].in_use) radio->link_until = 0;
            if (radio->link_until && radio_now() > radio->link_until) {
                /* Given up: the line stops saying that it is connecting. */
                radio->link_until = 0;
                if (screen->view == WIFI_VIEW_LIST) wifi_draw_page(screen, 0);
            }
        }
    }
}

/* A network was picked: its password comes first, the services meanwhile. */
static const struct wifi_network *wifi_choose(struct wifi_screen *screen,
                                              const struct wifi_network *network) {
    const struct wifi_network *heard = wifi_heard(screen, network);
    radio_copy(&screen->chosen, heard ? heard : network, sizeof(screen->chosen));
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

/* The screen and its pad, for the line that changes while the helper runs. */
static struct wifi_screen *wifi_shown_screen;

static void wifi_show_stopping(void) {
    wifi_shown_screen->trying = WIFI_TRY_STOPPING;
    wifi_draw_page(wifi_shown_screen, 0);
}

/* The network is the one the handheld is on: it moves to the top. */
static void wifi_now_on(struct wifi_screen *screen) {
    int index, found = -1;
    for (index = 0; index < screen->count; index++) {
        wifi_networks[index].in_use = 0;
        if (radio_same(&screen->chosen, &wifi_networks[index])) found = index;
    }
    if (found < 0 && screen->count < WIFI_MAX_NETWORKS) {
        found = screen->count++;
        radio_copy(&wifi_networks[found], &screen->chosen, sizeof(screen->chosen));
    }
    if (found >= 0) wifi_networks[found].in_use = 1;
    radio_sort(wifi_networks, screen->count);
}

/* Runs one join with its state on the network's line: B stops it. What the
 * pad said before this was aimed at another screen and is gone already. */
static void wifi_attempt(struct wifi_screen *screen, const char *command, const char *kind,
                         const char *extra, const char *password, int length, int turn_on) {
    int status = 1; /* stopped before the join: it did not happen */
    int index;
    /* Joining leaves the network it was on; the radio says which it is after. */
    for (index = 0; index < screen->count; index++) wifi_networks[index].in_use = 0;
    screen->view = WIFI_VIEW_LIST;
    screen->trying = WIFI_TRY_CONNECTING;
    screen->held_kind = screen->unseen ? WIFI_ITEM_HIDDEN : WIFI_ITEM_CURRENT;
    radio_copy(&screen->held, &screen->chosen, sizeof(screen->held));
    wifi_draw_page(screen, 1);
    wifi_shown_screen = screen;
    (void)syscall6(35 /* unlinkat */, -100, (long)WIFI_STOP_FLAG, 0, 0, 0, 0);
    wifi_stop_asked = 0;
    wifi_stop_pad = screen->input;
    if (turn_on) {
        screen->stale = 1;
        (void)wifi_helper("on", 0, 0, 0, 0, 0);
    }
    if (!wifi_stop_asked) {
        wifi_services_wait(screen);
        status = wifi_helper(command, screen->chosen.hex, kind, extra, password, length);
    }
    wifi_stop_pad = -1;
    if (wifi_stop_asked && status != 0) {
        screen->trying = WIFI_TRY_NONE;
    } else if (status == 0) {
        screen->trying = WIFI_TRY_NONE;
        screen->unseen = 0;
        wifi_read_saved(screen);
        wifi_now_on(screen);
        screen->held_kind = WIFI_ITEM_CURRENT;
    } else {
        screen->trying = WIFI_TRY_FAILED;
        screen->failed = status;
    }
    wifi_drain_input(screen->input);
    /* Look again: for the others after Wi-Fi came on for this one, and for
     * what the radio is on now after a join that did not happen. */
    if ((screen->stale || screen->trying == WIFI_TRY_FAILED || wifi_stop_asked ||
         wifi_unconfirmed(screen)) &&
        radio_open(&screen->radio)) {
        screen->stale = 0;
        radio_ask(&screen->radio);
    }
    wifi_draw_page(screen, 0);
}

/* A saved network needs no password. */
static void wifi_connect(struct wifi_screen *screen, int turn_on) {
    wifi_attempt(screen, "wifi-connect", 0, 0, 0, 0, turn_on);
}

/* Off: nothing is scanned or started until it is turned on. */
static void wifi_draw_off(struct wifi_screen *screen) {
    screen->view = WIFI_VIEW_OFF;
    screen->trying = WIFI_TRY_NONE;
    screen->top = 0;
    screen->count = 0;
    screen->held_kind = WIFI_ITEM_NONE;
    wifi_draw_page(screen, 1);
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
    screen->trying = WIFI_TRY_NONE;
    screen->unseen = 0;
    screen->stale = 0;
    screen->count = 0;
    screen->top = 0;
    screen->held_kind = WIFI_ITEM_NONE;
    screen->view = WIFI_VIEW_LIST;
    screen->recalled = 0;
    if (radio_open(&screen->radio)) {
        screen->count = wifi_recall();
        screen->recalled = screen->count != 0;
        radio_ask(&screen->radio);
        wifi_draw_page(screen, 1);
        return 0;
    }
    /* The radio is down: the helper brings it up, and the page says so. */
    screen->radio.scanning = 1;
    wifi_draw_page(screen, 1);
    if (wifi_paged) wifi_message("TURNING WI-FI ON", 0, 0, 0, COLOR_TEXT);
    else screen_line(WIFI_NOTE_Y, "TURNING WI-FI ON", 2, COLOR_MUTED);
    wifi_drawn_note = 0;
    status = wifi_helper("wifi-scan", 0, 0, 0, 0, 0);
    screen->radio.scanning = 0;
    wifi_drain_input(screen->input);
    screen->count = status == 0
        ? wifi_parse_scan(wifi_output, string_length(wifi_output), wifi_networks, WIFI_MAX_NETWORKS)
        : 0;
    screen->services_up = status == 0;
    if (status != 0) {
        screen->view = WIFI_VIEW_MESSAGE;
        wifi_message(status == 69 ? "WI-FI DIDN'T START" : "COULDN'T LOOK FOR NETWORKS", 0,
                     "SEE BIRD/LOG/NETWORK-LATEST.LOG FOR DETAILS",
                     "Y TRY AGAIN   B BACK", COLOR_DANGER);
        return 0;
    }
    wifi_draw_page(screen, 0);
    return 1;
}

static void wifi_join(struct wifi_screen *screen) {
    static const char *const kinds[3] = {"open", "psk", "sae"};
    int security = screen->unseen && !screen->keys.length ? WIFI_OPEN : screen->chosen.security;
    wifi_attempt(screen, "wifi-join", kinds[security], screen->unseen ? "hidden" : 0,
                 security == WIFI_OPEN ? 0 : screen->keys.text, screen->keys.length, 0);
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
    const struct wifi_network *network = &screen->chosen;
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
    wifi_read_saved(screen);
    screen->held_kind = WIFI_ITEM_NONE;
    screen->trying = WIFI_TRY_NONE;
    wifi_back_to_list(screen);
}

static void wifi_session(struct wifi_screen *screen) {
    const struct wifi_network *network = 0;
    int asked = !wifi_paged && wifi_take_ask(screen);
    wifi_read_saved(screen);
    if (asked) { /* the menu's page came here for the keyboard */
        network = &screen->chosen;
        if (!screen->naming) wifi_services_start(screen, 1);
        wifi_ask_text(screen, network);
    } else if (wifi_switched_on()) {
        wifi_keep_saved(screen);
        (void)wifi_scan(screen);
    } else wifi_draw_off(screen);
    for (;;) {
        u16 code;
        /* Back to the menu's page: connected, or nothing was typed after all. */
        if (asked && screen->trying == WIFI_TRY_NONE &&
            (screen->view == WIFI_VIEW_LIST || screen->view == WIFI_VIEW_OFF)) return;
        code = wifi_wait_press(screen);
        if (!code) return;
        if (screen->view == WIFI_VIEW_MESSAGE) {
            if (code == BIRD_BUTTON_B) {
                if (!network && !screen->info) return;
                wifi_back_to_list(screen);
                screen->info = 0;
                network = 0;
            } else if (screen->info) {
                continue;
            } else if (code == BIRD_BUTTON_Y && !network) {
                (void)wifi_scan(screen);
            }
        } else if (screen->view == WIFI_VIEW_LIST || screen->view == WIFI_VIEW_OFF) {
            int selected;
            const struct wifi_network *picked;
            if (code == BIRD_BUTTON_B) return;
            if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
                wifi_list_move(screen, code == BTN_DPAD_UP ? -1 : 1);
                continue;
            }
            if (code == BIRD_BUTTON_Y && screen->view == WIFI_VIEW_LIST) {
                (void)wifi_scan(screen);
                continue;
            }
            wifi_build(screen);
            selected = wifi_selection(screen);
            if (selected < 0) continue;
            /* Left and right change the switch, as they change a setting. */
            if ((code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) &&
                wifi_items[selected].kind == WIFI_ITEM_SWITCH) {
                network = 0;
                wifi_switch(screen);
                continue;
            }
            if (code != BIRD_BUTTON_A && code != BIRD_BUTTON_X) continue;
            wifi_hold(screen, selected);
            picked = wifi_item_network(&wifi_items[selected]);
            if (code == BIRD_BUTTON_X) {
                if (!picked || !wifi_is_saved(screen, picked)) continue;
                radio_copy(&screen->chosen, picked, sizeof(screen->chosen));
                screen->view = WIFI_VIEW_ASK;
                wifi_message("FORGET THIS NETWORK?", &screen->chosen, "THE PASSWORD MUST BE ENTERED AGAIN",
                             "A FORGET   B CANCEL", COLOR_TEXT);
            } else if (wifi_items[selected].kind == WIFI_ITEM_SWITCH) {
                network = 0;
                wifi_switch(screen);
            } else if (!screen->unseen && wifi_item_tried(screen, &wifi_items[selected])) {
                /* Again: with the password, or a new one, or as it was. */
                network = &screen->chosen;
                if (screen->failed != 70 && screen->failed != 69 &&
                    screen->chosen.security != WIFI_OPEN) {
                    if (picked && wifi_is_saved(screen, picked)) wifi_ask_text(screen, network);
                    else wifi_draw_keyboard(screen, network);
                } else if (picked && wifi_is_saved(screen, picked)) {
                    wifi_connect(screen, 0);
                } else {
                    wifi_join(screen);
                }
            } else if (wifi_items[selected].kind == WIFI_ITEM_HIDDEN) {
                screen->trying = WIFI_TRY_NONE;
                screen->unseen = 1;
                screen->naming = 1;
                network = &screen->chosen;
                wifi_ask_text(screen, network);
            } else if (screen->view == WIFI_VIEW_OFF) {
                radio_copy(&screen->chosen, picked, sizeof(screen->chosen));
                network = &screen->chosen;
                screen->unseen = 0;
                wifi_connect(screen, 1);
            } else {
                screen->trying = WIFI_TRY_NONE;
                screen->unseen = 0;
                network = wifi_choose(screen, picked);
                if (!network) continue;
                if (network->in_use) {
                    wifi_show_connected(screen, network);
                    network = 0;
                } else if (wifi_is_saved(screen, network)) wifi_connect(screen, 0);
                else if (network->security == WIFI_OPEN) wifi_join(screen);
                else wifi_ask_text(screen, network);
            }
        } else if (screen->view == WIFI_VIEW_ASK) {
            if (code == BIRD_BUTTON_B) wifi_back_to_list(screen);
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
                    wifi_join(screen);
            }
        }
    }
}

/* A download behind the menu makes way for the page, as it does for the screen, and
 * goes on after it (docs/BACKGROUND_JOBS.md). Without one this is a file that isn't
 * there. True: there was one. */
#define WIFI_JOBS "/usr/bin/bird-scope"
static int wifi_page_jobs(char *what) {
    char may;
    int status, fd = (int)sys_open("/run/bird/jobs-may", O_RDONLY | O_CLOEXEC);
    long pid, result;
    if (fd < 0) return 0;
    result = sys_read(fd, &may, 1);
    sys_close(fd);
    /* Empty: it rests, and only "again" has something to do. */
    if ((result == 1) == (what[0] == 'a')) return 0;
    wifi_argv[0] = "bird-scope";
    wifi_argv[1] = "jobs";
    wifi_argv[2] = what;
    wifi_argv[3] = 0;
    pid = syscall6(220, 17 /* SIGCHLD */, 0, 0, 0, 0, 0);
    if (pid == 0) {
        (void)syscall6(221, (long)WIFI_JOBS, (long)wifi_argv, (long)wifi_envp, 0, 0, 0);
        sys_exit(127);
    }
    if (pid < 0) return 0;
    if (what[0] == 'a') return 1; /* that one stays with the jobs */
    do result = syscall6(260, pid, (long)&status, 0, 0, 0, 0);
    while (result == -EINTR);
    return 1;
}

/* Leaving takes down what the page brought up, as the supervisor does after the
 * screen. A new page waits for that: bird-init asks this one to end, which it hears
 * once it is done. */
static void wifi_page_stop(void) {
    static const u64 asked = 1UL << (15 - 1); /* SIGTERM */
    long pid, result;
    int status;
    wifi_argv[0] = "bash";
    wifi_argv[1] = WIFI_HELPER;
    wifi_argv[2] = "stop";
    wifi_argv[3] = "page";
    wifi_argv[4] = 0;
    (void)syscall6(135, 0 /* SIG_BLOCK */, (long)&asked, 0, 8, 0, 0);
    pid = syscall6(220, 17 /* SIGCHLD */, 0, 0, 0, 0, 0);
    if (pid == 0) {
        (void)syscall6(135, 1 /* SIG_UNBLOCK */, (long)&asked, 0, 8, 0, 0);
        (void)syscall6(221, (long)WIFI_SHELL, (long)wifi_argv, (long)wifi_envp, 0, 0, 0);
        sys_exit(127);
    }
    if (pid < 0) return;
    do result = syscall6(260, pid, (long)&status, 0, 0, 0, 0);
    while (result == -EINTR);
}

static void wifi_application(char *const *envp, int paged) {
    static struct wifi_screen screen;
    wifi_envp = envp;
    screen.radio.command = -1;
    screen.radio.events = -1;
    screen.services = 0;
    screen.services_up = 0;
    screen.stale = 0;
    screen.recalled = 0;
    screen.trying = WIFI_TRY_NONE;
    screen.unseen = 0;
    wifi_paged = paged;
    wifi_page_screen = &screen;
    screen.input = paged ? wifi_page_listen() : open_gamepad();
    if (screen.input < 0) return;
    if (paged) {
        int rested;
        if (!wifi_page_turn(screen.input)) return;
        rested = wifi_page_jobs("rest");
        (void)syscall6(35, -100, (long)WIFI_ASK_FILE, 0, 0, 0, 0);
        wifi_session(&screen);
        wifi_services_wait(&screen);
        radio_close(&screen.radio);
        if (rested && !wifi_page_asks) (void)wifi_page_jobs("again");
        if (!wifi_page_asks) wifi_page_stop();
        return;
    }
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
