/* Host behavioral harness for Tools > Wi-Fi (launcher/bird-wifi-screen.h).
 *
 * Drives the real screen with scripted button presses and a fake
 * bird-network.sh, then checks what it ran, what it sent on stdin and what
 * it drew. With BIRD_WIFI_SCREENSHOTS=DIR it also writes each frame shown
 * before a press as DIR/frame-NN.ppm. */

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

static u32 host_frame[BIRD_DEVICE_FB_WIDTH * BIRD_DEVICE_FB_HEIGHT];
static u16 presses[128];
static int press_count;
static int press_next;
static int pipes_made;
static const char *scan_answer;
static int scan_status;
static int join_status;
static int join_count;
static int scan_count;
static char stdin_seen[256];
static int stdin_length;
static char argv_seen[8][80];
static const char *answer;
static int answer_left;
static int exit_status;
static const char *shots;
static int shot_number;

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

long bird_test_syscall6(long number, long a0, long a1, long a2, long a3,
                        long a4, long a5) {
    (void)a4;
    (void)a5;
    if (number == 56) {
        const char *path = (const char *)a1;
        if (strings_equal(path, BIRD_DEVICE_FRAMEBUFFER_NODE)) return FD_FRAMEBUFFER;
        if (strings_equal(path, "/dev/null")) return FD_NULL;
        if (!strncmp(path, "/dev/input/event", 16)) return FD_INPUT;
        return -ENOENT;
    }
    if (number == 29 && a0 == FD_INPUT) {
        static const u64 expected_key[BIRD_DEVICE_INPUT_KEY_BITMAP_WORD_COUNT] =
            BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS;
        static const u64 expected_ff[BIRD_DEVICE_INPUT_FF_BITMAP_WORD_COUNT] =
            BIRD_DEVICE_INPUT_FF_BITMAP_WORDS;
        if ((u64)a1 == EVIOCGNAME_128)
            snprintf((char *)a2, 128U, "%s", BIRD_DEVICE_INPUT_NAME);
        else if ((u64)a1 == EVIOCGID) {
            struct input_id *id = (struct input_id *)a2;
            id->bus = BIRD_DEVICE_INPUT_BUS;
            id->vendor = BIRD_DEVICE_INPUT_VENDOR;
            id->product = BIRD_DEVICE_INPUT_PRODUCT;
            id->version = BIRD_DEVICE_INPUT_VERSION;
        } else if ((u64)a1 == EVIOCGBIT_EV)
            *(u64 *)a2 = BIRD_DEVICE_INPUT_EV_BITMAP;
        else if ((u64)a1 == EVIOCGBIT_KEY)
            memcpy((void *)a2, expected_key, sizeof(expected_key));
        else if ((u64)a1 == EVIOCGBIT_ABS)
            *(u64 *)a2 = BIRD_DEVICE_INPUT_ABS_BITMAP;
        else if ((u64)a1 == EVIOCGBIT_FF)
            memcpy((void *)a2, expected_ff, sizeof(expected_ff));
        else
            return -22;
        return 0;
    }
    if (number == 222) return (long)host_frame;
    if (number == 215 || number == 57 || number == 134 || number == 24) return 0;
    if (number == 73) {
        struct bird_pollfd *poll = (struct bird_pollfd *)a0;
        /* A zero timeout is the drain after a slow step: nothing queued. */
        if (a2) return 0;
        if (press_next >= press_count) return -22;
        poll->revents = POLLIN;
        return 1;
    }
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
        for (index = 0; index < 6 && wifi_argv[index]; index++)
            snprintf(argv_seen[index], sizeof(argv_seen[index]), "%s", wifi_argv[index]);
        argv_seen[index][0] = '\0';
        if (!strcmp(wifi_argv[2], "wifi-scan")) {
            scan_count++;
            answer = scan_answer;
            exit_status = scan_status;
        } else {
            join_count++;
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
    memcpy(presses, codes, (size_t)count * sizeof(codes[0]));
    press_count = count;
    press_next = 0;
    scan_count = 0;
    join_count = 0;
    stdin_length = 0;
    stdin_seen[0] = '\0';
}

static u32 at(int x, int y) {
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
    ok &= check(wifi_password_ok("a", 1, WIFI_SAE), "sae of 1 accepted");
    ok &= check(wifi_password_ok("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
                                 64, WIFI_PSK),
                "64 hex digits accepted for psk");
    ok &= check(!wifi_password_ok("0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdeg",
                                  64, WIFI_PSK),
                "64 characters that are not hex refused");
    ok &= check(wifi_password_ok("", 0, WIFI_OPEN), "open needs nothing");

    {
        int page;
        int index;
        int seen[128] = {0};
        for (page = 0; page < 3; page++)
            for (index = 0; index < 40; index++)
                seen[(unsigned char)wifi_keys[page][index]] = 1;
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
            BIRD_BUTTON_A,                                      /* done */
        };
        scan_answer = three_networks;
        scan_status = 0;
        join_status = 0;
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        wifi_application(envp);
        ok &= check(scan_count == 1 && join_count == 1, "one scan and one join");
        ok &= check(!strcmp(argv_seen[0], "bash") && !strcmp(argv_seen[1], WIFI_HELPER) &&
                        !strcmp(argv_seen[2], "wifi-join") && !strcmp(argv_seen[3], "486F6D65") &&
                        !strcmp(argv_seen[4], "psk") && argv_seen[5][0] == '\0',
                    "join arguments are the name in hex and the kind");
        ok &= check(!strcmp(stdin_seen, "aA1 &&&&&\n"), "password on stdin");
        ok &= check(press_next == press_count, "every press used, then exit on A");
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
            BIRD_BUTTON_B,                                      /* back to list */
            BIRD_BUTTON_B,                                      /* leave */
        };
        script(codes, (int)(sizeof(codes) / sizeof(codes[0])));
        join_status = 1;
        wifi_application(envp);
        ok &= check(join_count == 2 && !strcmp(stdin_seen, "111111111\n"),
                    "second try keeps the first eight characters");
        ok &= check(press_next == press_count, "B leaves from the list");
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
        wifi_application(envp);
        ok &= check(join_count == 1 && !strcmp(argv_seen[4], "open") && stdin_length == 0,
                    "open join sends no password");
    }

    /* Nothing found and no radio are messages; Y scans again, B leaves. */
    {
        static const u16 codes[] = {BIRD_BUTTON_Y, BIRD_BUTTON_A, BIRD_BUTTON_B};
        scan_answer = "";
        scan_status = 69;
        script(codes, 3);
        wifi_application(envp);
        ok &= check(scan_count == 2 && join_count == 0, "Y scans again after a failure");
        ok &= check(at(52, 165) == COLOR_DANGER, "the failure is drawn in the warning colour");
    }

    /* The list scrolls past seven rows and wraps. */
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
        wifi_application(envp);
        ok &= check(scan_count == 1, "twelve networks listed");
    }

    if (!ok) return 1;
    puts("wifi screen C tests: ok");
    return 0;
}
