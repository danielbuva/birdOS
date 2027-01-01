/* Host behavioral harness for Tools > Wi-Fi (launcher/bird-wifi-screen.h).
 *
 * Drives the real screen with scripted button presses and a fake
 * bird-network.sh, then checks what it ran, what it sent on stdin and what
 * it drew. With BIRD_WIFI_SCREENSHOTS=DIR it also writes each frame shown
 * before a press as DIR/frame-NN.ppm. */

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define timespec bird_timespec
#define pollfd bird_pollfd
#define BIRD_HOST_TEST 1
#include "../../../launcher/bird-input-tester.c"
#undef pollfd
#undef timespec

#define FD_INPUT 10
#define FD_FRAMEBUFFER 20
#define FD_NULL 30
#define FD_OUT_READ 40
#define FD_OUT_WRITE 41
#define FD_IN_READ 42
#define FD_IN_WRITE 43
#define PID 4242
#define FD_COMMAND 60
#define FD_EVENTS 61
#define FD_CONTROL 62
#define FD_RFKILL 63
#define FD_MENU 70 /* the menu's socket and what a page writes for it */
#define FD_WRITTEN 71
#define FD_ASK 72
#define FD_TURN 73
static int turn_held; /* tries until the page before has stopped its radio */
static int turn_asked;
static int turn_left;  /* the page is left in that time */

/* A small stand-in for the kernel's Wi-Fi side. One scan hears its
 * networks over nine waits, then reports its end. */
struct air {
    const char *name;
    int mbm;
    int kind;    /* WIFI_*, or 9 for WEP, 10 for enterprise */
    int status;  /* 1: joined */
    int when;    /* heard after this many waits */
};
static const struct air *air;
static int air_count;
static int radio_present;
static int waits;
static int stage_left;
static int scan_notice, other_device, old_finish, early_finish;
static int triggers;
static int busy_answers;
static u32 requested[64];
static int requested_count;
static int sockets;
static int interface_there;
static int interfaces_made;
static int start_count;
static int start_waited;
static int start_picked;
static char start_note[96];
static u8 reply[4][4096];
static int reply_size[4];
static int reply_count;
static int reply_next;
static u64 clock_ns;
static int press_after[128]; /* deliver this press only after so many waits */

static u32 host_frame[BIRD_DEVICE_FB_WIDTH * BIRD_DEVICE_FB_HEIGHT];
static u16 presses[128];
static int press_count;
static int press_next;
static int pipes_made;
static const char *scan_answer;
static int scan_status;
static int join_status;
static int join_count;
static int stop_during_join; /* the next press lands while the join runs */
static int stop_count;
static int scan_count;
static int list_before_request, keyboard_before_saved;
static const char *saved_answer = "";
static int forget_count;
static char last_action[16]; /* the last connect, join or switch */
static char forgot[80];
static int marked_off; /* the file that says Wi-Fi was turned off */
static int marked_on;  /* and the one that says it was left on */
static int want_count;
static char stdin_seen[256];
static int stdin_length;
static char argv_seen[8][80];
static char joined[8][80]; /* the arguments of the last join or switch */
static const char *answer;
static int answer_left;
static int exit_status;
static const char *shots;
static int shot_number;

/* On the menu's page (launcher/bird-wifi-page.h) a press is a message: "A Home" is A
 * on that row. With BIRD_WIFI_PAGES=DIR each page as it stood before a press is kept. */
static const char *const *page_script;
static struct { char text[PAGE_OUT_BYTES + 1]; int length; } written, page_there;
static char page_seen[24][PAGE_OUT_BYTES + 1]; /* its fields with | between, before each press */
static char ask_text[96];
static int page_stops;
static int page_quit, page_late; /* written after "Q": the next page's file */

/* Field number of the row with this label, or 0; its id is out. */
static int page_row(const char *label, const char **id) {
    const char *at = page_there.text, *end = at + page_there.length;
    const char *field[6];
    for (int index = 0; index < 3; index++) at += strlen(at) + 1;
    while (at < end && *at) {
        for (int index = 0; index < 6; index++) field[index] = at, at += strlen(at) + 1;
        if (field[0][2] && !strcmp(field[2], label)) {
            *id = field[0] + 2;
            return 1;
        }
    }
    return 0;
}

static long page_message(char *to, size_t size) {
    const char *said = page_script[press_next], *id = "";
    const char *directory = getenv("BIRD_WIFI_PAGES");
    int length = page_there.length;
    memcpy(page_seen[press_next], page_there.text, (size_t)length);
    page_seen[press_next][length] = 0;
    for (int index = 0; index < length; index++)
        if (!page_seen[press_next][index]) page_seen[press_next][index] = '|';
    if (directory) {
        char path[256];
        static int number;
        FILE *file;
        snprintf(path, sizeof(path), "%s/wifi-%02d", directory, number++);
        file = fopen(path, "w");
        if (file) fwrite(page_there.text, 1, (size_t)length, file), fclose(file);
    }
    press_next++;
    page_quit |= said[0] == 'Q';
    if (said[1] && !page_row(said + 2, &id)) {
        fprintf(stderr, "no row %s on %s\n", said + 2, page_seen[press_next - 1]);
        exit(1);
    }
    int n = snprintf(to, size, "%c%s", said[0], id);
    return n >= 0 && (size_t)n < size ? n : -22;
}

static void shot(void) {
    char path[512];
    FILE *file;
    u32 index;
    if (!shots) return;
    snprintf(path, sizeof(path), "%s/frame-%02d.ppm", shots, shot_number++);
    file = fopen(path, "wb");
    if (!file) return;
    fprintf(file, "P6\n%u %u\n255\n", BIRD_DEVICE_FB_WIDTH, BIRD_DEVICE_FB_HEIGHT);
    for (index = 0; index < BIRD_DEVICE_FB_WIDTH * BIRD_DEVICE_FB_HEIGHT; index++) {
        unsigned char rgb[3] = {(unsigned char)(host_frame[index] >> 16),
                                (unsigned char)(host_frame[index] >> 8),
                                (unsigned char)host_frame[index]};
        fwrite(rgb, 1, 3, file);
    }
    fclose(file);
}

static int put_ie(u8 *p, int id, const void *data, int size) {
    p[0] = (u8)id;
    p[1] = (u8)size;
    memcpy(p + 2, data, (size_t)size);
    return size + 2;
}

static int put_bss(u8 *m, const struct air *a) {
    static const u8 psk[] = {1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 2, 0, 0};
    static const u8 mixed[] = {1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 4, 2, 0, 0, 15, 172, 2, 0, 15, 172, 8, 0, 0};
    static const u8 sae[] = {1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 8, 0, 0};
    static const u8 eap[] = {1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 4, 1, 0, 0, 15, 172, 1, 0, 0};
    u8 ies[256];
    u8 bss[512];
    u16 capability = a->kind == WIFI_OPEN ? 0x401 : 0x411;
    u32 status = 1;
    int n = put_ie(ies, 0, a->name, (int)strlen(a->name));
    int b = 0;
    int length;
    n += put_ie(ies + n, 1, "\x82\x84\x8b\x96", 4);
    if (a->kind == WIFI_PSK) n += put_ie(ies + n, 48, psk, sizeof(psk));
    if (a->kind == 11) n += put_ie(ies + n, 48, mixed, sizeof(mixed));
    if (a->kind == WIFI_SAE) n += put_ie(ies + n, 48, sae, sizeof(sae));
    if (a->kind == 10) n += put_ie(ies + n, 48, eap, sizeof(eap));
    b = radio_add(bss, b, 1, "\1\2\3\4\5\6", 6);
    b = radio_add(bss, b, BSS_CAPABILITY, &capability, 2);
    u32 age = a->when < 0 ? 30000U + (u32)(clock_ns / 1000000UL) : 0U;
    b = radio_add(bss, b, BSS_SEEN_MS_AGO, &age, 4);
    b = radio_add(bss, b, BSS_IES, ies, n);
    b = radio_add(bss, b, BSS_SIGNAL_MBM, &a->mbm, 4);
    if (a->status) b = radio_add(bss, b, BSS_STATUS, &status, 4);
    length = radio_begin(m, 28, 2, NL80211_NEW_SCAN_RESULTS);
    length = radio_add(m, length, NL80211_BSS | 0x8000U, bss, b);
    radio_put(m, (u32)length, 4);
    return length;
}

static void answer_ack(int error) {
    memset(reply[0], 0, 36);
    radio_put(reply[0], 36, 4);
    radio_put(reply[0] + 4, NL_ERROR, 2);
    radio_put(reply[0] + 16, (u32)error, 4);
    reply_size[0] = 36;
    reply_count = 1;
    reply_next = 0;
}

static void kernel_request(const u8 *m, int length) {
    int size;
    int index;
    const u8 *value;
    if (radio_u16(m + 4) == NL_CTRL) {
        u8 group[64];
        u8 groups[128];
        u16 family = 28;
        u32 id = 7;
        int n = radio_begin(reply[0], NL_CTRL, 0, 1);
        int g = radio_add(group, 0, CTRL_MCAST_NAME, "config", 7);
        int all;
        g = radio_add(group, g, CTRL_MCAST_ID, &id, 4);
        all = radio_add(groups, 0, 1, group, g);
        g = radio_add(group, 0, CTRL_MCAST_NAME, "scan", 5);
        g = radio_add(group, g, CTRL_MCAST_ID, &id, 4);
        all = radio_add(groups, all, 2, group, g);
        n = radio_add(reply[0], n, CTRL_FAMILY_NAME, "nl80211", 8);
        n = radio_add(reply[0], n, CTRL_FAMILY_ID, &family, 2);
        n = radio_add(reply[0], n, CTRL_MCAST_GROUPS, groups, all);
        radio_put(reply[0], (u32)n, 4);
        reply_size[0] = n;
        reply_count = 1;
        reply_next = 0;
    } else if (m[16] == NL80211_NEW_INTERFACE) {
        interface_there = 1;
        interfaces_made++;
        answer_ack(0);
    } else if (m[16] == NL80211_TRIGGER_SCAN) {
        if (wifi_paged && !triggers) {
            const char *id;
            list_before_request = wifi_page_sent.length && !page_row("KITCHEN", &id);
        }
        if (stage_left || busy_answers) {
            if (busy_answers) busy_answers--;
            answer_ack(-16);
            return;
        }
        value = radio_attribute(m + NL_HEADER, length - NL_HEADER, NL80211_SCAN_FREQUENCIES, &size);
        requested_count = 0;
        assert(value && size > 0 && !(size % 8) && size <= (int)sizeof(requested) * 2);
        for (int i = 1; i <= size / 8; i++) {
            int bytes = 0;
            const u8 *entry = radio_attribute(value, size, (u32)i, &bytes);
            assert(entry && bytes == 4);
            requested[requested_count++] = radio_u32(entry);
        }
        triggers++;
        stage_left = 9;
        answer_ack(0);
    } else if (m[16] == NL80211_GET_SCAN) {
        int n = 0;
        for (index = 0; index < air_count; index++)
            if (air[index].when <= waits) {
                n += put_bss(reply[0] + n, &air[index]);
                while (n & 3) reply[0][n++] = 0;
            }
        reply_size[0] = n;
        reply_count = 0;
        if (n) reply_count = 1;
        radio_begin(reply[reply_count], NL_DONE, 2, 0);
        radio_put(reply[reply_count], NL_HEADER, 4);
        reply_size[reply_count++] = NL_HEADER;
        reply_next = 0;
    }
}

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3,
                        long a4, long a5) {
    (void)a4;
    (void)a5;
    if (number == 56) {
        const char *path = (const char *)a1;
        if (strings_equal(path, BIRD_DEVICE_FRAMEBUFFER_NODE)) return FD_FRAMEBUFFER;
        if (strings_equal(path, "/dev/null")) return FD_NULL;
        if (strings_equal(path, "/dev/input/event4")) return FD_INPUT;
        if (strings_equal(path, "/dev/rfkill") && radio_present) return FD_RFKILL;
        if (strings_equal(path, WIFI_OFF_MARK) && marked_off) return FD_NULL;
        if (strings_equal(path, WIFI_ON_MARK) && marked_on) return FD_NULL;
        if (strings_equal(path, PAGE_OUT_TEMP)) return written.length = 0, FD_WRITTEN;
        if (strings_equal(path, PAGE_OUT_RADIO)) return FD_TURN;
        if (strings_equal(path, WIFI_ASK_FILE ".new")) return FD_ASK;
        if (strings_equal(path, WIFI_ASK_FILE) && ask_text[0]) return FD_ASK;
        return -ENOENT;
    }
    if (number == 222) return (long)host_frame;
    if (number == 32 && a0 == FD_TURN) return turn_asked++ < turn_held ? -EAGAIN : 0;
    if (number == 35) {
        if (strings_equal((const char *)a1, WIFI_ASK_FILE)) ask_text[0] = 0;
        return 0;
    }
    if (number == 38) {
        if (strings_equal((const char *)a3, PAGE_OUT_FILE)) page_there = written, page_late += page_quit;
        return 0;
    }
    if (number == 64 && a0 == FD_WRITTEN) {
        memcpy(written.text, (const void *)a1, (size_t)a2);
        written.length = (int)a2;
        return a2;
    }
    if (number == 64 && a0 == FD_ASK) {
        memcpy(ask_text, (const void *)a1, (size_t)a2);
        ask_text[a2] = 0;
        return a2;
    }
    if (number == 63 && a0 == FD_ASK) {
        memcpy((void *)a1, ask_text, strlen(ask_text));
        return (long)strlen(ask_text);
    }
    if (number == 198 && a0 == 1) return a1 & 04000 ? FD_MENU : FD_INPUT;
    if ((number == 206 || number == 203) && a0 == FD_MENU) return 0;
    if (number == 135) return 0;
    if (number == 215 || number == 57 || number == 134 || number == 24) return 0;
    if (number == 198) {
        if (!radio_present) return -97;
        if (a0 == 2) return FD_CONTROL;
        return sockets++ & 1 ? FD_EVENTS : FD_COMMAND;
    }
    if (number == 200 || number == 208) return 0;
    if (number == 113) {
        struct bird_timespec *now = (struct bird_timespec *)a1;
        clock_ns += 50000000UL;
        now->sec = (s64)(clock_ns / 1000000000UL);
        now->nsec = (s64)(clock_ns % 1000000000UL);
        return 0;
    }
    if (number == 29 && a0 == FD_CONTROL) {
        if (!interface_there) return -19;
        if (a1 == 0x8933) radio_put((u8 *)a2 + 16, 3, 4);
        return 0;
    }
    if (number == 64 && a0 == FD_RFKILL) return a2;
    if (number == 64 && a0 == FD_COMMAND) {
        kernel_request((const u8 *)a1, (int)a2);
        return a2;
    }
    if (number == 63 && a0 == FD_COMMAND) {
        if (reply_next >= reply_count) return -EAGAIN;
        memcpy((void *)a1, reply[reply_next], (size_t)reply_size[reply_next]);
        return reply_size[reply_next++];
    }
    if (number == 63 && a0 == FD_EVENTS) {
        u32 interface = other_device ? 4U : 3U;
        int n = radio_begin((u8 *)a1, 28, 0, scan_notice);
        return radio_add((u8 *)a1, n, NL80211_IFINDEX, &interface, 4);
    }
    if (number == 73 && a1 == 2 && ((struct bird_pollfd *)a0)[1].fd == FD_OUT_READ) {
        /* The join runs: the pad and its answer. */
        struct bird_pollfd *poll = (struct bird_pollfd *)a0;
        if (stop_during_join && press_next < press_count) {
            stop_during_join--;
            poll[0].revents = POLLIN;
        } else {
            poll[1].revents = POLLIN;
        }
        return 1;
    }
    if (number == 73 && a1 == 2) {
        struct bird_pollfd *poll = (struct bird_pollfd *)a0;
        if (press_next >= press_count) return -22;
        if (waits >= press_after[press_next]) {
            poll[0].revents = POLLIN;
            return 1;
        }
        waits++;
        /* A wait that ends with nothing takes its whole time. */
        clock_ns += (u64)((struct bird_timespec *)a2)->nsec;
        other_device = 0;
        if (stage_left) {
            stage_left--;
            /* Exactly the cross-socket race: an old finish, our start, a
             * different interface's finish, and finally our completion. */
            if (old_finish && stage_left == 8) scan_notice = NL80211_NEW_SCAN_RESULTS;
            else if (stage_left == (old_finish ? 7 : 8)) scan_notice = NL80211_TRIGGER_SCAN;
            else if (old_finish && stage_left == 6)
                other_device = 1, scan_notice = NL80211_NEW_SCAN_RESULTS;
            else if (!stage_left) scan_notice = NL80211_NEW_SCAN_RESULTS;
            else return 0;
            poll[1].revents = POLLIN;
            return 1;
        }
        return 0;
    }
    if (number == 73) {
        struct bird_pollfd *poll = (struct bird_pollfd *)a0;
        /* A zero timeout is the drain after a slow step: nothing queued. */
        if (a2 && !((struct bird_timespec *)a2)->sec && !(turn_left && turn_asked)) return 0;
        if (press_next >= press_count) return -22;
        poll->revents = POLLIN;
        return 1;
    }
    if (number == 63 && a0 == FD_INPUT && page_script)
        return press_next < press_count ? page_message((char *)a1, (size_t)a2) : -22;
    if (number == 63 && a0 == FD_INPUT) {
        struct input_event *event = (struct input_event *)a1;
        if (press_next >= press_count || (u64)a2 != sizeof(*event)) return -22;
        shot();
        memset(event, 0, sizeof(*event));
        event->type = EV_KEY;
        event->code = presses[press_next++];
        event->value = 1;
        return sizeof(*event);
    }
    if (number == 59) {
        int *fds = (int *)a0;
        fds[0] = pipes_made == 0 ? FD_OUT_READ : FD_IN_READ;
        fds[1] = pipes_made == 0 ? FD_OUT_WRITE : FD_IN_WRITE;
        pipes_made++;
        return 0;
    }
    if (number == 220) {
        int index;
        if (a0 != 17) return -22;
        for (index = 0; index < 7 && wifi_argv[index]; index++)
            snprintf(argv_seen[index], sizeof(argv_seen[index]), "%s", wifi_argv[index]);
        argv_seen[index][0] = '\0';
        if (!strcmp(wifi_argv[2], "wifi-stop-join")) {
            stop_count++;
            return PID;
        }
        if (!strcmp(wifi_argv[2], "stop") && !strcmp(argv_seen[3], "page")) {
            page_stops++;
            return PID;
        }
        if (!strcmp(wifi_argv[2], "wifi-start")) {
            if (old_finish && stage_left) early_finish = 1;
            start_count++;
            start_picked = argv_seen[3][0] && !strcmp(argv_seen[3], "picked");
            snprintf(start_note, sizeof(start_note), "%s", argv_seen[4]);
            return PID;
        }
        if (!strcmp(wifi_argv[2], "wifi-scan")) {
            scan_count++;
            answer = scan_answer;
            exit_status = scan_status;
        } else if (!strcmp(wifi_argv[2], "wifi-saved")) {
            if (!keyboard_before_saved)
                keyboard_before_saved = wifi_page_screen->view == WIFI_VIEW_KEYBOARD &&
                                        host_frame[0] == WIFI_COLOR_BACKGROUND ? 1 : -1;
            answer = saved_answer;
            exit_status = 0;
        } else if (!strcmp(wifi_argv[2], "want")) {
            want_count++;
            answer = "";
            exit_status = 0;
        } else if (!strcmp(wifi_argv[2], "wifi-forget")) {
            snprintf(forgot, sizeof(forgot), "%s", wifi_argv[3]);
            forget_count++;
            answer = saved_answer = "0\t0\tpsk\t43616665\n";
            answer = "";
            exit_status = 0;
        } else {
            join_count++;
            memcpy(joined, argv_seen, sizeof(joined));
            snprintf(last_action, sizeof(last_action), "%s", wifi_argv[2]);
            if (page_script && !strcmp(last_action, "off")) marked_off = 1; /* as the helper does */
            answer = join_status == 0 ? "connected\n" : "";
            exit_status = join_status;
        }
        answer_left = (int)strlen(answer);
        stdin_length = 0;
        return PID;
    }
    if (number == 64 && a0 == FD_IN_WRITE) {
        memcpy(stdin_seen + stdin_length, (const void *)a1, (size_t)a2);
        stdin_length += (int)a2;
        stdin_seen[stdin_length] = '\0';
        return a2;
    }
    if (number == 63 && a0 == FD_OUT_READ) {
        int length = answer_left < (int)a2 ? answer_left : (int)a2;
        memcpy((void *)a1, answer, (size_t)length);
        answer += length;
        answer_left -= length;
        return length;
    }
    if (number == 260) {
        if (start_count > start_waited) {
            start_waited++;
            *(int *)a1 = 0;
            return PID;
        }
        pipes_made = 0;
        if (a0 != PID) return -10;
        *(int *)a1 = exit_status << 8;
        return PID;
    }
    (void)a3;
    return -9;
}

static int check(int condition, const char *message) {
    if (condition) return 1;
    fprintf(stderr, "wifi screen C test failure: %s\n", message);
    return 0;
}

static void script(const u16 *codes, int count) {
    if (codes) memcpy(presses, codes, (size_t)count * sizeof(codes[0]));
    press_count = count;
    press_next = 0;
    scan_count = 0;
    join_count = 0;
    stop_during_join = stop_count = 0;
    stdin_length = 0;
    stdin_seen[0] = '\0';
    memset(press_after, 0, sizeof(press_after));
    wifi_page_left = wifi_page_asks = 0; /* a new process has them so */
    wifi_page_sent.length = 0;
    waits = stage_left = triggers = interfaces_made = start_count = start_waited = 0;
    sockets = busy_answers = old_finish = early_finish = 0;
    list_before_request = keyboard_before_saved = 0;
}

static u32 at(int x, int y) {
    /* The checks use the coordinates of the 720-wide layout. */
    x -= (720 - (int)BIRD_DEVICE_FB_WIDTH) / 2;
    assert((unsigned)x < BIRD_DEVICE_FB_WIDTH && (unsigned)y < BIRD_DEVICE_FB_HEIGHT);
    return host_frame[y * BIRD_DEVICE_FB_WIDTH + x];
}

/* Two networks, connected one first, a WPA2 one, an open one, enterprise. */
static const char three_networks[] =
    "1\t52\tpsk\t43616665\n"
    "0\t88\tpsk\t486F6D65\n"
    "0\t71\topen\t467265652057693A4669\n"
    "0\t60\tother\t4F6666696365\n"
    "0\t5x\tpsk\t4261640A\n";

int main(void) {
    static char *const envp[] = {"PATH=/usr/bin:/bin", 0};
    struct wifi_network networks[WIFI_MAX_NETWORKS];
    int ok = 1;
    int count;
    shots = getenv("BIRD_WIFI_SCREENSHOTS");

    count = wifi_parse_scan(three_networks, (int)strlen(three_networks), networks,
                            WIFI_MAX_NETWORKS);
    ok &= check(count == 4, "malformed line skipped, four networks kept");
    ok &= check(networks[0].in_use && networks[0].signal == 52 &&
                    networks[0].security == WIFI_PSK && networks[0].ssid_length == 4 &&
                    !memcmp(networks[0].ssid, "Cafe", 4) && !strcmp(networks[0].hex, "43616665"),
                "first network decoded");
    ok &= check(networks[2].security == WIFI_OPEN && networks[2].ssid_length == 10 &&
                    !memcmp(networks[2].ssid, "Free Wi:Fi", 10),
                "a colon in a name survives");
    ok &= check(networks[3].security == WIFI_OTHER, "enterprise is other");
    ok &= check(wifi_parse_scan("0\t10\tpsk\t4\n", 11, networks, 4) == 0, "odd hex refused");
    ok &= check(wifi_parse_scan("2\t10\tpsk\t41\n", 12, networks, 4) == 0, "bad in-use refused");
    ok &= check(wifi_parse_scan("0\t101\tpsk\t41\n", 13, networks, 4) == 0, "bad signal refused");
    ok &= check(wifi_parse_scan("0\t10\twep\t41\n", 12, networks, 4) == 0, "bad kind refused");
    ok &= check(wifi_parse_scan(three_networks, (int)strlen(three_networks), networks, 2) == 2,
                "limit respected");

    ok &= check(!wifi_password_ok("1234567", 7, WIFI_PSK), "psk under 8 refused");
    ok &= check(wifi_password_ok("12345678", 8, WIFI_PSK), "psk of 8 accepted");
    ok &= check(!wifi_password_ok("1234567", 7, WIFI_SAE), "sae under 8 refused");
    ok &= check(wifi_password_ok("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
                                 64, WIFI_PSK),
                "64 hex digits accepted for psk");
    ok &= check(!wifi_password_ok("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdeg",
                                  64, WIFI_PSK),
                "64 characters that are not hex refused");
    ok &= check(wifi_password_ok("", 0, WIFI_OPEN), "open needs nothing");

    {
        /* An accented letter takes one cell, not one for each of its bytes. */
        static const struct wifi_network accented = {.ssid = "\xc3\xa9", .ssid_length = 2};
        int x, y, first = 0, second = 0;
        framebuffer = host_frame;
        for (y = 0; y < (int)(sizeof(host_frame) / sizeof(host_frame[0])); y++) host_frame[y] = 0;
        wifi_draw_name(100, 100, &accented, 20, 1, 0xffffffU);
        for (y = 90; y < 112; y++)
            for (x = 0; x < 5; x++) {
                first += at(100 + x, y) != 0;
                second += at(106 + x, y) != 0;
            }
        ok &= check(first > 0 && second == 0, "an accented name draws one cell a letter");
    }

    {
        int page;
        int index;
        int seen[128] = {0};
        for (page = 0; page < 3; page++)
            for (index = 0; index < 40; index++)
                seen[(unsigned char)keyboard_keys[page][index]] = 1;
        for (index = 0x21; index < 0x7f; index++)
            ok &= check(seen[index], "every printable character has a key");
    }

    /* Join the WPA2 network "Home": down to it, A, type "aA1 &", too short,
     * then more and START. The password goes on stdin, never in argv. */
    {
        static const u16 codes[] = {
            BTN_DPAD_DOWN, BIRD_BUTTON_A,
            BTN_DPAD_DOWN, BTN_DPAD_DOWN, BIRD_BUTTON_A,        /* a */
            BIRD_BUTTON_Y, BIRD_BUTTON_A,                       /* A */
            BIRD_BUTTON_Y, BIRD_BUTTON_Y,                       /* back to abc */
            BTN_DPAD_UP, BTN_DPAD_UP, BIRD_BUTTON_A,            /* 1 */
            BTN_DPAD_UP, BTN_DPAD_RIGHT, BIRD_BUTTON_A,         /* SPACE */
            BIRD_BUTTON_Y, BIRD_BUTTON_Y, BTN_DPAD_DOWN, BTN_DPAD_RIGHT,
            BTN_DPAD_RIGHT, BIRD_BUTTON_A,                      /* & */
            BTN_START,                                          /* too short */
            BIRD_BUTTON_X, BIRD_BUTTON_X,
            BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A,        /* &&& */
            BIRD_BUTTON_B,                                      /* delete one */
            BIRD_BUTTON_A, BIRD_BUTTON_A,                       /* && */
            BTN_START,                                          /* join */
            BIRD_BUTTON_B,                                      /* leave the list */
        };
        scan_answer = three_networks;
        scan_status = 0;
        join_status = 0;
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        wifi_application(envp, 0);
        ok &= check(scan_count == 1 && join_count == 1, "one scan and one join");
        ok &= check(!strcmp(joined[0], "bash") && !strcmp(joined[1], WIFI_HELPER) &&
                        !strcmp(joined[2], "wifi-join") && !strcmp(joined[3], "486F6D65") &&
                        !strcmp(joined[4], "psk") && joined[5][0] == '\0',
                    "join arguments are the name in hex and the kind");
        ok &= check(!strcmp(stdin_seen, "aA1 &&&&&\n"), "password on stdin");
        ok &= check(press_next == press_count, "every press used, then exit on B");
        ok &= check(wifi_envp == envp, "the helper gets this process's environment");
    }

    /* A failed join keeps the password for another try. B on an empty
     * keyboard goes back to the list, B there leaves. */
    {
        static const u16 codes[] = {
            BTN_DPAD_DOWN, BIRD_BUTTON_A,
            BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A,
            BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, /* 11111111 */
            BTN_START,
            BIRD_BUTTON_A,                                      /* try again */
            BIRD_BUTTON_A, BTN_START,                           /* 9 chars */
            BIRD_BUTTON_B,                                      /* leave */
        };
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        join_status = 1;
        wifi_application(envp, 0);
        ok &= check(join_count == 2 && !strcmp(stdin_seen, "111111111\n"),
                    "second try keeps the first eight characters");
        ok &= check(press_next == press_count, "B leaves from the list");
    }

    /* B while it connects stops the join, on the page; the next B leaves. */
    {
        static const u16 codes[] = {
            BTN_DPAD_DOWN, BTN_DPAD_DOWN, BIRD_BUTTON_A,        /* the open one */
            BIRD_BUTTON_B,                                      /* stop */
            BIRD_BUTTON_B,                                      /* leave */
        };
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        stop_during_join = 1;
        join_status = 1;
        wifi_application(envp, 0);
        ok &= check(join_count == 1 && stop_count == 1, "B stops the join, once");
        ok &= check(press_next == press_count, "still on the page after stopping");
    }

    /* Open networks join without a keyboard; enterprise ones do nothing. */
    {
        static const u16 codes[] = {
            BTN_DPAD_DOWN, BTN_DPAD_DOWN, BTN_DPAD_DOWN, BIRD_BUTTON_A, /* other */
            BTN_DPAD_UP, BIRD_BUTTON_A,                         /* open */
            BIRD_BUTTON_B,
        };
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        join_status = 0;
        wifi_application(envp, 0);
        ok &= check(join_count == 1 && !strcmp(joined[4], "open") && stdin_length == 0,
                    "open join sends no password");
    }

    /* Nothing found and no radio are messages; Y scans again, B leaves. */
    {
        static const u16 codes[] = {BIRD_BUTTON_Y, BIRD_BUTTON_A, BIRD_BUTTON_B};
        scan_answer = "";
        scan_status = 69;
        script(codes, 3);
        wifi_application(envp, 0);
        ok &= check(scan_count == 2 && join_count == 0, "Y scans again after a failure");
        ok &= check(at(52, 165) == COLOR_DANGER, "the failure is drawn in the warning colour");
    }

    /* Straight from the kernel: the list grows, the highlight stays with its
     * network, and a press takes the name it was on. */
    {
        static const struct air sky[] = {
            {"Weak", -80 * 100, WIFI_PSK, 0, 1},
            {"Near", -45 * 100, WIFI_PSK, 0, 2},
            {"Weak", -60 * 100, WIFI_PSK, 0, 5},
            {"", -30 * 100, WIFI_PSK, 0, 1},
            {"Office", -50 * 100, 10, 0, 6},
            {"Old", -52 * 100, 9, 0, 6},
            {"Cafe", -55 * 100, WIFI_OPEN, 0, 6},
            {"Both", -58 * 100, 11, 0, 6},
            {"New", -59 * 100, WIFI_SAE, 0, 6},
            {"Mine", -70 * 100, WIFI_PSK, 1, 11},
        };
        static const u16 codes[] = {BIRD_BUTTON_A,
            BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A,
            BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A,
            BTN_START, BIRD_BUTTON_A};
        struct wifi_network list[WIFI_MAX_NETWORKS];
        struct wifi_radio radio = {.command = -1, .events = -1};
        int heard = 0;
        air = sky;
        air_count = 10;
        radio_present = 1;
        interface_there = 0;
        scan_answer = three_networks;
        script(codes, 11);
        press_after[0] = 3; /* first Weak, then Near was heard above it */
        join_status = 0;
        wifi_application(envp, 0);
        ok &= check(scan_count == 0 && join_count == 1, "no helper scan when the kernel answers");
        ok &= check(!strcmp(joined[3], "5765616B"), "the highlight stayed on the first network");
        ok &= check(!strcmp(stdin_seen, "11111111\n"), "password typed for it");
        ok &= check(start_count == 1 && start_waited == 1, "services started once and waited for");
        ok &= check(start_picked, "a pick keeps the saved network from connecting first");
        ok &= check(interfaces_made == 1, "wlan0 made when it was missing");

        /* A whole scan: one request, busy answers retried, then the
         * services start and the joined network moves up. */
        {
            static const u16 leave[] = {BIRD_BUTTON_B};
            script(leave, 1);
            busy_answers = 2;
            old_finish = 1;
            press_after[0] = 16;
            wifi_application(envp, 0);
            static const u32 channels[] = {
                2412, 2437, 2462, 2417, 2422, 2427, 2432, 2442, 2447, 2452, 2457,
                5180, 5200, 5220, 5240, 5745, 5765, 5785, 5805, 5825, 2467, 2472,
                5260, 5280, 5300, 5320, 5500, 5520, 5540, 5560, 5580, 5600, 5620,
                5640, 5660, 5680, 5700, 5720
            };
            ok &= check(triggers == 1 && !busy_answers && requested_count == 38 &&
                            !memcmp(requested, channels, sizeof(channels)),
                        "all channels once in one request, common channels first");
            ok &= check(!early_finish && !stage_left, "old and unrelated finishes cannot end our scan");
            ok &= check(!start_picked, "without a pick the saved network may connect");
            ok &= check(!strncmp(start_note, "radio_ms=", 9) && strstr(start_note, " stage_ms=") &&
                            strstr(start_note, " since_scan_ms="),
                        "the log is told where the time went");
            ok &= check(start_count == 1 && start_waited == 1, "services after the scan, ended before leaving");
            ok &= check(wifi_networks[0].in_use && !strcmp(wifi_networks[0].hex, "4D696E65"),
                        "the joined network comes first");
        }
        /* C, build 23: the link came up 17 s after the join began, past the
         * time the page watched for, and it went on saying "Not connected". */
        {
            static const u16 leave[] = {BIRD_BUTTON_B};
            static const struct air late[] = {{"Mine", -60, WIFI_PSK, 0, 0},
                                              {"Mine", -60, WIFI_PSK, 1, 60}};
            air = late;
            air_count = 2;
            script(leave, 1);
            press_after[0] = 90;
            wifi_application(envp, 0);
            ok &= check(wifi_networks[0].in_use, "a link that comes up late is still seen");
            air = sky;
            air_count = 10;
        }
        {
            static const u16 leave[] = {BIRD_BUTTON_B};
            script(leave, 1);
            press_after[0] = 0;
            wifi_application(envp, 0);
            ok &= check(start_count == 0 && join_count == 0, "leaving at once starts no service");
        }
        /* Open the first row before another channel answers. Going back
         * must neither freeze a partial list nor start a second search. */
        {
            static const u16 open_back[] = {BIRD_BUTTON_A, BIRD_BUTTON_B, BIRD_BUTTON_B};
            struct air nearby[] = {{"First", -50 * 100, WIFI_PSK, 0, 1},
                                   {"Later", -40 * 100, WIFI_PSK, 0, 6}};
            air = nearby;
            air_count = 2;
            for (int attempt = 0; attempt < 4; attempt++) {
                int connected = attempt & 1;
                nearby[0].status = connected;
                script(open_back, 3);
                press_after[0] = 2;
                press_after[1] = attempt < 2 ? 3 : 14;
                press_after[2] = 16;
                wifi_application(envp, 0);
                ok &= check(press_next == 3 && !join_count && triggers == 1 &&
                            wifi_page_screen->count == 2 && !stage_left,
                            connected ? "more networks after closing connection details"
                                      : "more networks after cancelling the keyboard");
            }
            air = sky;
            air_count = 10;
        }
        /* A late association and a hidden join both need room at capacity.
         * Before a sort the weakest row can be anywhere. */
        {
            struct wifi_screen full = {.count = WIFI_MAX_NETWORKS};
            struct wifi_network active = {.ssid = "Late", .hex = "4C617465",
                                          .ssid_length = 4, .signal = 11, .in_use = 1};
            memset(wifi_networks, 0, sizeof(wifi_networks));
            for (int i = 0; i < WIFI_MAX_NETWORKS; i++) {
                snprintf(wifi_networks[i].hex, sizeof(wifi_networks[i].hex), "%02X", 64 + i);
                wifi_networks[i].signal = (u8)(i == 3 ? 2 : 80);
            }
            ok &= check(radio_merge(wifi_networks, &full.count, &active) &&
                        full.count == WIFI_MAX_NETWORKS && wifi_networks[3].in_use &&
                        radio_same(&wifi_networks[3], &active), "last association fits a full dump");
            full.chosen = (struct wifi_network){.ssid = "New", .hex = "4E6577", .ssid_length = 3};
            wifi_now_on(&full);
            ok &= check(full.count == WIFI_MAX_NETWORKS && wifi_networks[0].in_use &&
                        radio_same(&wifi_networks[0], &full.chosen), "a hidden join is current");
            for (int i = 1; i < full.count; i++)
                ok &= check(!wifi_networks[i].in_use && wifi_networks[i].signal == 80,
                            "only the previous weakest row was replaced");
        }
        /* Only what is actually in range now. Stale entries from the
         * kernel must not become nearby rows after a move. */
        {
            static const u16 leave[] = {BIRD_BUTTON_B};
            static const struct air later[] = {{"Previous", -42 * 100, WIFI_PSK, 0, -1},
                                               {"Near", -45 * 100, WIFI_PSK, 0, 2},
                                               {"Mine", -60 * 100, WIFI_PSK, 0, 2},
                                               {"Mine", -60 * 100, WIFI_PSK, 1, 60}};
            air = later;
            air_count = 4;
            script(leave, 1);
            press_after[0] = 1;
            wifi_application(envp, 0);
            ok &= check(!wifi_page_screen->count, "no nearby rows from the previous place");
            script(leave, 1);
            press_after[0] = 160;
            wifi_application(envp, 0);
            ok &= check(wifi_page_screen->count == 2 && wifi_networks[0].in_use && waits < 90,
                        "only new rows, and the page rests when a later row joins");
            air = sky;
            air_count = 10;
        }
        {
            u8 bss[32];
            u64 start = 5000000000ULL, stamp = start - 1;
            u32 age = 1;
            int b = radio_add(bss, 0, BSS_SEEN_MS_AGO, &age, 4);
            ok &= check(!radio_fresh(bss, 0, start, start) &&
                        !radio_fresh(bss, b, start, start + 999999) &&
                        radio_fresh(bss, b, start, start + 1000000),
                        "check the age against the beginning of the search");
            int full = radio_add(bss, b, BSS_LAST_SEEN_BOOTTIME, &stamp, 8);
            ok &= check(!radio_fresh(bss, full, start, start + 2000000),
                        "an older timestamp takes precedence over a rounded age");
            stamp++;
            full = radio_add(bss, b, BSS_LAST_SEEN_BOOTTIME, &stamp, 8);
            ok &= check(radio_fresh(bss, full, start, start), "64-bit timestamp at the boundary");
        }
        waits = 99;
        ok &= check(radio_open(&radio) && radio_collect(&radio, list, &heard) && heard == 8,
                    "one entry per name, hidden left out");
        radio_sort(list, heard);
        for (count = 0; count < heard; count++) {
            const char *name = (const char *)list[count].ssid;
            int kind = list[count].security;
            if (!memcmp(name, "Weak", 4)) ok &= check(list[count].signal == 80, "strongest signal kept");
            if (!memcmp(name, "Office", 6) || !memcmp(name, "Old", 3))
                ok &= check(kind == WIFI_OTHER, "enterprise and WEP are other");
            if (!memcmp(name, "Cafe", 4)) ok &= check(kind == WIFI_OPEN, "open");
            if (!memcmp(name, "Both", 4)) ok &= check(kind == WIFI_PSK, "WPA2 and WPA3 together is psk");
            if (!memcmp(name, "New", 3)) ok &= check(kind == WIFI_SAE, "WPA3 alone is sae");
        }
        /* Damaged entries never read past their end. */
        {
            u8 message[600];
            struct wifi_network one;
            int whole = put_bss(message, &sky[1]);
            int cut;
            for (cut = 0; cut <= whole - NL_HEADER - 4; cut++) {
                u8 *copy = malloc((size_t)cut + 1);
                memcpy(copy, message + NL_HEADER + 4, (size_t)cut);
                (void)radio_parse(copy, cut, &one);
                free(copy);
            }
        }
        radio_present = 0;
    }

    /* Forgetting, with X on the row: B keeps it, A forgets it, and the page no
     * longer calls it connected. */
    {
        static const u16 codes[] = {
            BTN_DPAD_DOWN, BIRD_BUTTON_X, BIRD_BUTTON_B, /* a known one, kept */
            BTN_DPAD_UP, BIRD_BUTTON_X, BIRD_BUTTON_A,   /* forget the current one */
            BIRD_BUTTON_B,
        };
        scan_answer = "1\t52\tpsk\t486F6D65\n0\t50\tpsk\t43616665\n";
        scan_status = 0;
        saved_answer = "0\t0\tpsk\t43616665\n0\t0\tpsk\t486F6D65\n";
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        wifi_application(envp, 0);
        ok &= check(forget_count == 1 && !strcmp(forgot, "486F6D65"), "the asked one is forgotten, once");
        ok &= check(!wifi_networks[0].in_use, "and no longer shown as connected");
        ok &= check(press_next == press_count && join_count == 0, "back through the list");
    }

    /* A saved network needs no password, and the one it is on only tells. */
    {
        static const u16 codes[] = {
            BIRD_BUTTON_A, BIRD_BUTTON_B,              /* connected: told, back */
            BTN_DPAD_DOWN, BIRD_BUTTON_A, BIRD_BUTTON_B, /* saved: joins, leave */
        };
        scan_answer = "1\t80\tpsk\t486F6D65\n0\t50\tpsk\t43616665\n";
        saved_answer = "0\t0\tpsk\t43616665\n0\t0\tpsk\t486F6D65\n";
        join_status = 0;
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        wifi_application(envp, 0);
        ok &= check(join_count == 1 && !strcmp(joined[2], "wifi-connect") &&
                        !strcmp(joined[3], "43616665") && stdin_length == 0,
                    "a saved network connects without its password");
        ok &= check(press_next == press_count, "told, back, joined, left");
    }

    /* The page's rows, in a phone's order: the switch, the current network,
     * the other known ones, then the rest. A network is on it once. */
    {
        static const u16 codes[] = {BIRD_BUTTON_B};
        static const u8 both[] = {WIFI_ITEM_SWITCH, WIFI_ITEM_CURRENT, WIFI_ITEM_HEAD_MINE,
                                  WIFI_ITEM_MINE, WIFI_ITEM_HEAD_OTHER, WIFI_ITEM_HIDDEN};
        static const u8 alone[] = {WIFI_ITEM_SWITCH, WIFI_ITEM_CURRENT, WIFI_ITEM_HEAD_OTHER,
                                   WIFI_ITEM_OTHER, WIFI_ITEM_HIDDEN};
        script(codes, 1);
        wifi_application(envp, 0);
        count = wifi_item_count == (int)sizeof(both);
        for (int i = 0; count && i < wifi_item_count; i++) count = wifi_items[i].kind == both[i];
        ok &= check(count, "current, known, others");
        saved_answer = "0\t0\tpsk\t486F6D65\n";
        script(codes, 1);
        wifi_application(envp, 0);
        count = wifi_item_count == (int)sizeof(alone);
        for (int i = 0; count && i < wifi_item_count; i++) count = wifi_items[i].kind == alone[i];
        ok &= check(count, "no other known network, no section for them");
        saved_answer = "0\t0\tpsk\t43616665\n0\t0\tpsk\t486F6D65\n";
    }

    /* The row above the networks is the switch: up from the first, then A. It
     * turns Wi-Fi off, and the page says so until it is left. */
    {
        static const u16 codes[] = {BTN_DPAD_UP, BIRD_BUTTON_A, BIRD_BUTTON_B};
        saved_answer = "";
        script(codes, 3);
        wifi_application(envp, 0);
        ok &= check(join_count == 1 && !strcmp(last_action, "off"), "the row turns Wi-Fi off");
        ok &= check(press_next == press_count, "B leaves the off page");
        static const u16 sideways[] = {BTN_DPAD_UP, BTN_DPAD_RIGHT, BIRD_BUTTON_B};
        script(sideways, 3);
        wifi_application(envp, 0);
        ok &= check(!strcmp(last_action, "off"), "right on the switch changes it too");
    }

    /* A saved network and neither mark: the page's "ON" is made true. */
    {
        static const u16 codes[] = {BIRD_BUTTON_B};
        saved_answer = "0\t0\tpsk\t43616665\n";
        want_count = 0;
        script(codes, 1);
        wifi_application(envp, 0);
        ok &= check(want_count == 1, "a saved network keeps Wi-Fi on");
        marked_on = 1;
        script(codes, 1);
        wifi_application(envp, 0);
        marked_on = 0;
        ok &= check(want_count == 1, "left on already: nothing to say");
        saved_answer = "";
        script(codes, 1);
        wifi_application(envp, 0);
        ok &= check(want_count == 1, "no saved network, nothing to keep on");
        marked_off = 1;
        saved_answer = "0\t0\tpsk\t43616665\n";
        script(codes, 1);
        wifi_application(envp, 0);
        marked_off = 0;
        ok &= check(want_count == 1, "turned off stays off");
    }

    /* Off: nothing is looked for until A turns it on. */
    {
        static const u16 codes[] = {BIRD_BUTTON_B};
        marked_off = 1;
        script(codes, 1);
        wifi_application(envp, 0);
        ok &= check(scan_count == 0 && join_count == 0, "off stays off");
        static const u16 on[] = {BIRD_BUTTON_A, BIRD_BUTTON_B};
        script(on, 2);
        wifi_application(envp, 0);
        ok &= check(!strcmp(last_action, "on") && scan_count == 1, "A turns it on and lists");
        /* Off, the known networks stay: X forgets one, and Wi-Fi stays off. A
         * on one turns it on and joins that one. */
        saved_answer = "0\t0\tpsk\t43616665\n0\t0\tpsk\t486F6D65\n";
        static const u16 forget[] = {BTN_DPAD_DOWN, BIRD_BUTTON_X, BIRD_BUTTON_A, BIRD_BUTTON_B};
        forget_count = 0;
        script(forget, 4);
        wifi_application(envp, 0);
        ok &= check(forget_count == 1 && !strcmp(forgot, "43616665") && scan_count == 0 &&
                        join_count == 0 && press_next == press_count,
                    "a known network is forgotten while off");
        saved_answer = "0\t0\tpsk\t43616665\n";
        static const u16 join[] = {BTN_DPAD_DOWN, BIRD_BUTTON_A, BIRD_BUTTON_B};
        script(join, 3);
        join_status = 0;
        wifi_application(envp, 0);
        ok &= check(join_count == 2 && !strcmp(last_action, "wifi-connect") &&
                        !strcmp(joined[3], "43616665") && press_next == press_count,
                    "picked while off: on, then joined");
        saved_answer = "";
        marked_off = 0;
    }

    /* A hidden network: its name, then its password. */
    {
        static const u16 codes[] = {
            BTN_DPAD_UP, BTN_DPAD_UP, BIRD_BUTTON_A,            /* Other... */
            BTN_START,                                          /* no name yet */
            BIRD_BUTTON_X, BIRD_BUTTON_A, BTN_DPAD_RIGHT, BIRD_BUTTON_A, /* 12 */
            BTN_START,
            BIRD_BUTTON_A, BTN_START,                           /* too short */
            BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A,
            BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A,
            BTN_START, BIRD_BUTTON_B,
        };
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        join_status = 0;
        wifi_application(envp, 0);
        ok &= check(join_count == 1 && !strcmp(joined[3], "3132") && !strcmp(joined[4], "psk") &&
                        !strcmp(joined[5], "hidden") && !joined[6][0], "joined by its name, marked hidden");
        ok &= check(!strcmp(stdin_seen, "11111111\n"), "its password on stdin");
    }

    /* A hidden open network that says no, with nothing in the list: B goes
     * back to what the list says, then leaves. */
    {
        static const u16 codes[] = {
            BTN_DPAD_DOWN, BIRD_BUTTON_A, BIRD_BUTTON_A, BTN_START, BTN_START,
            BIRD_BUTTON_B,
        };
        scan_answer = "";
        saved_answer = "";
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        join_status = 1;
        wifi_application(envp, 0);
        ok &= check(join_count == 1 && !strcmp(joined[4], "open") && !strcmp(joined[5], "hidden") &&
                        stdin_length == 0, "no password means open");
        ok &= check(press_next == press_count, "failed on its line, then out");
    }

    /* The list scrolls past the panel and wraps. */
    {
        static char many[2048];
        static const u16 codes[] = {BTN_DPAD_UP, BIRD_BUTTON_B};
        int index;
        int length = 0;
        for (index = 0; index < 12; index++)
            length += snprintf(many + length, sizeof(many) - (size_t)length,
                               "0\t%d\tpsk\t4E6574776F726B%02X\n", 90 - index, 0x41 + index);
        scan_answer = many;
        scan_status = 0;
        script(codes, 2);
        wifi_application(envp, 0);
        ok &= check(scan_count == 1, "twelve networks listed");
    }

    /* On the menu's page: the same list and steps, with the menu's messages. */
    {
#define PAGE_RUN(...) do { \
        static const char *const said[] = {__VA_ARGS__}; \
        script(0, (int)(sizeof(said) / sizeof(said[0]))); \
        page_script = said; \
        page_stops = page_quit = 0; \
        press_after[0] = 16; \
        wifi_application(envp, 1); \
        page_script = 0; } while (0)
        static const struct air home[] = {
            {"Home", -48 * 100, WIFI_SAE, 1, 0}, {"Kitchen", -71 * 100, WIFI_PSK, 0, 0},
            {"Cafe Milano", -64 * 100, WIFI_OPEN, 0, 1}, {"Office", -80 * 100, 10, 0, 2},
        };
        air = home;
        air_count = 4;
        radio_present = 1;
        interface_there = 1;
        saved_answer = "0\t0\tsae\t486F6D65\n0\t0\tpsk\t436162696E\n";
        join_status = 0;
        PAGE_RUN("A HOME", "B", "Q");
        ok &= check(press_next == 3 && page_stops == 1, "left: the network's stop runs once");
        ok &= check(!page_late, "a page that was left was written again");
        ok &= check(!strncmp(page_seen[0], "wifi|", 5) && strstr(page_seen[0], "WI-FI  ON|WI-FI|TURN OFF|SCAN AGAIN|") &&
                        strstr(page_seen[0], "KNOWN NETWORKS") && strstr(page_seen[0], "OTHER NETWORKS") &&
                        strstr(page_seen[0], "|HOME  CONNECTED|HOME|DETAILS|FORGET|"), page_seen[0]);
        ok &= check(strstr(page_seen[0], "|OFFICE") != 0 && strstr(page_seen[0], "|OTHER...") != 0, page_seen[0]);
        ok &= check(turn_asked == 1, "one look when nobody else has the radio");
        /* The page before still stops its radio: this one says so and touches nothing.
         * One that hangs is not waited for for ever. */
        turn_asked = 0;
        turn_held = 5;
        PAGE_RUN("Q");
        ok &= check(turn_asked == 6 && page_stops == 1 && strstr(page_seen[0], "WI-FI"), "it waits for its turn");
        turn_asked = 0;
        turn_held = 1 << 30;
        PAGE_RUN("Q");
        ok &= check(turn_asked == PAGE_OUT_RADIO_MS / 50 && page_stops == 1, "but not for ever");
        turn_asked = 0;
        turn_left = 1;
        PAGE_RUN("Q");
        ok &= check(turn_asked == 1 && !page_stops && !scan_count && strstr(page_seen[0], "GETTING") != 0, "left while it waits: the radio is not its own");
        turn_held = turn_left = 0;
        /* A new network with a password: the menu makes way for the keyboard. */
        saved_answer = "";
        PAGE_RUN("A KITCHEN");
        ok &= check(list_before_request, "publish the switch without any old nearby results");
        ok &= check(!strcmp(ask_text, "p1 4B69746368656E\n") && !strncmp(page_there.text + 5, "e", 1) && !page_stops,
                    "a password is asked for on the whole screen, with the radio left on");
        {
            static const u16 codes[] = {
                BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A,
                BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BIRD_BUTTON_A, BTN_START};
            script(codes, 9);
            host_frame[0] = 0;
            wifi_application(envp, 0);
            ok &= check(keyboard_before_saved == 1, "password drawn before reading saved networks");
            ok &= check(press_next == 9 && join_count == 1 && !strcmp(joined[3], "4B69746368656E") &&
                            !strcmp(stdin_seen, "11111111\n") && !ask_text[0],
                        "the keyboard opens at once for it, and connected it goes back to the menu");
        }
        PAGE_RUN("A OTHER...");
        ok &= check(!strcmp(ask_text, "n1 \n"), "a hidden name too");
        {
            static const u16 codes[] = {BIRD_BUTTON_B};
            script(codes, 1);
            host_frame[0] = 0;
            wifi_application(envp, 0);
            ok &= check(keyboard_before_saved == 1, "hidden name drawn before reading saved networks");
            ok &= check(press_next == 1 && !join_count, "nothing typed: back to the menu's page");
        }
        /* An open network needs no keyboard; forgetting asks on the page. */
        PAGE_RUN("A CAFE MILANO", "Q");
        ok &= check(join_count == 1 && !strcmp(joined[3], "43616665204D696C616E6F"), "an open one joins from the page");
        saved_answer = "0\t0\tpsk\t4B69746368656E\n";
        forget_count = 0;
        PAGE_RUN("X KITCHEN", "A FORGET", "Q");
        ok &= check(forget_count == 1 && !strcmp(forgot, "4B69746368656E"), page_seen[1]);
        /* Off, the known networks stay in the list, and nothing else. */
        marked_off = 0;
        saved_answer = "0\t0\tpsk\t43616665\n";
        PAGE_RUN("> WI-FI", "Q");
        ok &= check(!strcmp(last_action, "off") && marked_off, "the page's switch turns Wi-Fi off");
        ok &= check(strstr(page_seen[1], "|WI-FI  OFF|WI-FI|TURN ON|") != 0 &&
                        strstr(page_seen[1], "KNOWN NETWORKS") != 0 &&
                        strstr(page_seen[1], "|CAFE|CAFE|CONNECT|FORGET|") != 0 &&
                        !strstr(page_seen[1], "OTHER NETWORKS"), page_seen[1]);
        /* The same when the page is opened with Wi-Fi off, and one can be forgotten there. */
        forget_count = 0;
        PAGE_RUN("X CAFE", "A FORGET", "Q");
        ok &= check(strstr(page_seen[0], "|WI-FI  OFF|WI-FI|TURN ON|") != 0 && !scan_count &&
                        strstr(page_seen[0], "|CAFE|CAFE|CONNECT|FORGET|") != 0 &&
                        !strstr(page_seen[0], "OTHER NETWORKS"), page_seen[0]);
        ok &= check(forget_count == 1 && marked_off, "forgotten while off");
        marked_off = 0;
        radio_present = 0;
    }

    if (!ok) return 1;
    puts("wifi screen C tests: ok");
    return 0;
}
