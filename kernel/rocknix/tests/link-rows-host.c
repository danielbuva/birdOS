/* launcher/bird-link-rows.h on the host: the rows that say how Wi-Fi and
 * Bluetooth stand, over made-up files, and the levels. */
#include <stdio.h>
#include <string.h>

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;

#define LIVE_STORAGE_ROOT "/storage"
#define LIVE_ROOT LIVE_STORAGE_ROOT "/.."
#define BLUETOOTH_PATH "/sys/class/bluetooth/hci0"
#define WIFI_IS_OFF 0
#define WIFI_IS_WAITING 1
#define WIFI_IS_UP 2
#define MENU_KIND_OPEN 3
#define ACTION_WIFI 21
#define ACTION_BLUETOOTH 18
#define MENU_NODE_MANAGE_SCREEN_BRIGHTNESS 5
#define MENU_NODE_MANAGE_SCREEN_VOLUME 6
#define WORD_ON 0
#define WORD_OFF 1
#define O_RDONLY 0
#define O_CLOEXEC 0

struct menu_node { const char *label; u8 kind; u8 target; u32 parent; };
static struct menu_node menu_node[8] = {
    {"HOME", 0, 0, 0}, {"NETWORK", 0, 0, 0},
    {"WI-FI", MENU_KIND_OPEN, ACTION_WIFI, 1}, {"BLUETOOTH", MENU_KIND_OPEN, ACTION_BLUETOOTH, 1},
    {"SCREEN", 0, 0, 0}, {"BRIGHTNESS", MENU_KIND_OPEN, 30, 4}, {"VOLUME", MENU_KIND_OPEN, 31, 4},
    {"TESTER", MENU_KIND_OPEN, 13, 4},
};
static const char *menu_word[2] = {"ON", "OFF"};
static u32 menu_row[3] = {2, 3};
static u32 menu_row_count = 2;
static u32 menu_page = 1;
static int link_state;
static int adapter;
static const char *profile;

static u32 menu_parent(u32 node) { return menu_node[node].parent; }
static int wifi_link_state(void) { return link_state; }
static long fixed_open(const char *path, int flags) {
    (void)flags;
    return adapter && !strcmp(path, BLUETOOTH_PATH) ? 5 : -2;
}
static void sys_close(int fd) { (void)fd; }
static u32 append_text(char *out, u32 length, const char *text) {
    while (*text) out[length++] = *text++;
    out[length] = 0;
    return length;
}
static long read_small_file(const char *path, char *text, u64 size) {
    const char *found = 0;
    if (!strcmp(path, "/sys/class/net/wlan0/ifindex")) found = "3\n";
    else if (!strcmp(path, "/storage/../run/NetworkManager/devices/3"))
        found = "[device]\nmanaged=1\nconnection-uuid=0a1b-2c\n";
    else if (!strcmp(path, "/storage/.config/NetworkManager/system-connections/"
                           "bird-wifi-0a1b-2c.nmconnection"))
        found = profile;
    if (!found) return -2;
    snprintf(text, (size_t)size, "%s", found);
    return (long)strlen(text);
}

static int string_equal(const char *a, const char *b) { return !strcmp(a, b); }

#include "bird-link-rows.h"

static const char *volume; /* 0: the program that has it said nothing yet */
static int level_of_row(u32 link, char *value) {
    if (link == LINK_VOLUME && !volume) return 0;
    (void)append_text(value, 0U, link == LINK_VOLUME ? volume : "65%");
    return 1;
}

static int failed;
static void reads(const char *wifi, const char *bluetooth, const char *message) {
    (void)read_link_rows();
    if (strcmp(menu_node[2].label, wifi) || strcmp(menu_node[3].label, bluetooth)) {
        fprintf(stderr, "link rows: %s: \"%s\" \"%s\"\n", message, menu_node[2].label,
                menu_node[3].label);
        failed = 1;
    }
}

int main(void) {
    link_state = WIFI_IS_OFF;
    reads("WI-FI  OFF", "BLUETOOTH  OFF", "both off");
    link_state = WIFI_IS_WAITING;
    adapter = 1;
    reads("WI-FI  ON", "BLUETOOTH  ON", "on, on no network");
    link_state = WIFI_IS_UP;
    profile = "[wifi]\nssid=72;111;109;101;\n\n[wifi-security]\npsk=hidden\n";
    reads("WI-FI  HOME", "BLUETOOTH  ON", "the name as bytes");
    profile = "[wifi]\nssid=Cafe 5;G\n";
    reads("WI-FI  CAFE 5;G", "BLUETOOTH  ON", "the name as text");
    profile = "[wifi]\nssid=74;111;115;195;169;\n";
    reads("WI-FI  JOS?", "BLUETOOTH  ON", "one ? for a letter the face lacks");
    profile = "[wifi]\nssid=A very long network name\n";
    reads("WI-FI  A VERY LONG N..", "BLUETOOTH  ON", "a long name is cut");
    profile = 0;
    reads("WI-FI  ON", "BLUETOOTH  ON", "no name to be had");
    if (read_link_rows()) {
        fprintf(stderr, "link rows: nothing changed, yet said so\n");
        failed = 1;
    }
    /* Off its own page a row, on Home say, has its own name. */
    menu_page = 0;
    reads("WI-FI", "BLUETOOTH", "another page");
    /* The levels, and nothing on a row that has none. */
    menu_page = 4;
    menu_row_count = 3;
    for (u32 i = 0; i < 3; i++) menu_row[i] = 5 + i;
    (void)read_link_rows();
    failed |= strcmp(menu_node[5].label, "BRIGHTNESS  65%") || strcmp(menu_node[6].label, "VOLUME");
    volume = "40%";
    failed |= !read_link_rows() || strcmp(menu_node[6].label, "VOLUME  40%");
    failed |= read_link_rows() || strcmp(menu_node[7].label, "TESTER");
    menu_page = 0;
    (void)read_link_rows();
    failed |= strcmp(menu_node[5].label, "BRIGHTNESS") || strcmp(menu_node[6].label, "VOLUME");
    puts(failed ? "link rows: failed" : "link rows: ok");
    return failed;
}
