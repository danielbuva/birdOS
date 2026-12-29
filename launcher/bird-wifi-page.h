/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The Wi-Fi page as rows of the menu (docs/WIFI.md, On the menu's page). The same
 * list, session and helper as the screen in bird-wifi-screen.h, which includes
 * this: only what it shows goes to the menu, and what is pressed comes from there.
 * A password or a hidden name needs the keyboard, which has the whole screen: the
 * page leaves what to ask in a file and the menu makes way for "--wifi". */
#define WIFI_ASK_FILE "/run/bird/wifi-ask"
#define WIFI_LOOK_MS 10000U /* how often it looks whether the menu is still there */

#include "bird-page-out.h"

static int wifi_page_asks;  /* it ends for the keyboard */
static struct wifi_screen *wifi_page_screen;
static struct page_out wifi_page, wifi_page_sent;

static long wifi_abstract(char *address, const char *name) {
    int length = 0;
    address[0] = 1; /* AF_UNIX */
    address[1] = address[2] = 0;
    while (name[length]) {
        address[3 + length] = name[length];
        length++;
    }
    return 3 + length;
}

/* False: the menu has gone. Without text it is only asked for. */
static int wifi_tell_menu(const char *text) {
    char address[32];
    long size = wifi_abstract(address, PAGE_OUT_MENU);
    long fd = syscall6(198, 1, 2 | O_CLOEXEC | 04000 /* SOCK_NONBLOCK */, 0, 0, 0, 0);
    long result;
    if (fd < 0) return 1;
    result = text ? syscall6(206, fd, (long)text, string_length(text), 0, (long)address, size)
                  : syscall6(203 /* connect */, fd, (long)address, size, 0, 0, 0);
    sys_close((int)fd);
    return result >= 0 || result == -EAGAIN;
}

static int wifi_page_listen(void) {
    char address[32];
    long size = wifi_abstract(address, PAGE_OUT_SOCKET "wifi");
    long fd = syscall6(198, 1, 2 | O_CLOEXEC, 0, 0, 0, 0);
    if (fd < 0) return -1;
    if (syscall6(200, fd, (long)address, size, 0, 0, 0) < 0) {
        sys_close((int)fd);
        return -1;
    }
    return (int)fd;
}

static void wifi_page_waits(void);

/* Its turn at the radio (bird-page-radio.h). One call when nobody else has it. False: the page
 * was left while it waited, and nothing is to be put away. */
static int wifi_page_turn(int input) {
    static const struct timespec moment = {0, 50000000L};
    long fd = syscall6(56, -100, (long)PAGE_OUT_RADIO, O_WRONLY | O_CREAT | O_CLOEXEC, 0600, 0, 0);
    int waited;
    if (fd < 0) return 1;
    for (waited = 0; waited < PAGE_OUT_RADIO_MS; waited += 50) {
        struct pollfd poll = {input, POLLIN, 0};
        long result = syscall6(32 /* flock */, fd, 2 | 4 /* LOCK_EX | LOCK_NB */, 0, 0, 0, 0);
        if (result != -EAGAIN && result != -EINTR) return 1;
        if (!waited) wifi_page_waits();
        if (sys_ppoll(&poll, 1, &moment) > 0 && wifi_page_press(input) == 0xffffU) return 0;
    }
    return 1;
}

static int wifi_put_file(const char *temp, const char *path, const char *text, unsigned length) {
    long fd = syscall6(56, -100, (long)temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600, 0, 0);
    int ok;
    if (fd < 0) return 0;
    ok = sys_write((int)fd, text, length) == (long)length;
    sys_close((int)fd);
    return ok && syscall6(38, -100, (long)temp, -100, (long)path, 0, 0) == 0;
}

/* Whole, and only when it reads differently. */
static void wifi_page_send(void) {
    struct page_out *page = &wifi_page, *sent = &wifi_page_sent;
    unsigned at = 0U;
    if (wifi_page_left) return; /* the file is the next page's now */
    while (at < page->length && page->text[at] == sent->text[at]) at++;
    if (at == page->length && at == sent->length) return;
    if (!wifi_put_file(PAGE_OUT_TEMP, PAGE_OUT_FILE, page->text, page->length)) return;
    radio_copy(sent->text, page->text, page->length);
    sent->length = page->length;
    (void)wifi_tell_menu("Page");
}

static const char *wifi_page_name(const struct wifi_network *network) {
    static char name[WIFI_SSID_MAX + 1];
    int index;
    for (index = 0; index < network->ssid_length; index++)
        name[index] = network->ssid[index] < 0x20U ? '?' : (char)network->ssid[index];
    name[index] = 0;
    return name;
}

/* A row's own mark, which comes back with a press: the kind, and of a network a
 * number made from its name. */
static const char *wifi_page_id(const struct wifi_item *item) {
    static char id[10];
    const struct wifi_network *network = wifi_item_network(item);
    u32 sum = 2166136261U;
    int index;
    id[0] = item->kind == WIFI_ITEM_SWITCH ? 's' : item->kind == WIFI_ITEM_HIDDEN ? 'o' : 'n';
    id[1] = 0;
    if (!network) return id;
    for (const char *at = network->hex; *at; at++) sum = (sum ^ (u8)*at) * 16777619U;
    for (index = 0; index < 8; index++) id[1 + index] = "0123456789abcdef"[sum >> (4 * index) & 15U];
    id[9] = 0;
    return id;
}

/* What a hint says a button does: "A CONNECT   X FORGET   B BACK". */
static const char *wifi_page_word(const char *hint, char button, char *out) {
    int length = 0;
    while (*hint && !(hint[0] == button && hint[1] == ' ')) {
        while (*hint && !(hint[0] == ' ' && hint[1] == ' ')) hint++;
        while (*hint == ' ') hint++;
    }
    if (*hint) hint += 2;
    while (*hint && !(hint[0] == ' ' && hint[1] == ' ') && length < 23) out[length++] = *hint++;
    out[length] = 0;
    return out;
}

static const char *wifi_page_busy; /* a slow step, said under the list */

static void wifi_page_list(struct wifi_screen *screen) {
    int index, selected;
    wifi_build(screen);
    selected = wifi_selection(screen);
    page_out_start(&wifi_page, "wifi", screen->trying == WIFI_TRY_CONNECTING ? "b" : "", wifi_page_busy);
    for (index = 0; index < wifi_item_count; index++) {
        const struct wifi_item *item = &wifi_items[index];
        const struct wifi_network *network = wifi_item_network(item);
        const struct wifi_network *heard = network ? wifi_heard(screen, network) : 0;
        const char *hint = wifi_list_hint(screen, index), *note = wifi_list_note(screen, index);
        const char *tag = wifi_item_selectable(item) ? wifi_item_tag(screen, item, network, heard)
                                                     : wifi_head_tag(screen, item);
        char a[24], x[24];
        int flags = index == selected ? PAGE_SELECT : 0;
        int bars = !heard ? 0 : heard->signal >= 75 ? 4 : heard->signal >= 50 ? 3
                   : heard->signal >= 25 ? 2 : 1;
        if (!wifi_item_selectable(item)) {
            page_out_row(&wifi_page, PAGE_HEADING, 0, "",
                         item->kind == WIFI_ITEM_HEAD_MINE ? "KNOWN NETWORKS" : "OTHER NETWORKS", 0,
                         tag, 0, 0, 0);
            continue;
        }
        (void)wifi_page_word(hint, 'A', a);
        (void)wifi_page_word(hint, 'X', x);
        /* The menu has no room for a third button: it is on X where that is free. */
        if (!x[0]) (void)wifi_page_word(hint, 'Y', x);
        if (item->kind == WIFI_ITEM_SWITCH)
            page_out_row(&wifi_page, flags | PAGE_CHANGES, 0, "s", "WI-FI", 1,
                         screen->trying != WIFI_TRY_NONE || wifi_switched_on() ? "ON" : "OFF", a, x,
                         wifi_page_busy ? 0 : note);
        else if (item->kind == WIFI_ITEM_HIDDEN)
            page_out_row(&wifi_page, flags | PAGE_SMALL, 0, "o", "OTHER...", 0, tag, a, x,
                         wifi_page_busy ? 0 : note);
        else {
            if (network->security == WIFI_OTHER || (!heard && screen->view != WIFI_VIEW_OFF))
                flags |= PAGE_MUTED;
            page_out_row(&wifi_page, flags | PAGE_SMALL, bars, wifi_page_id(item),
                         wifi_page_name(network), 1, tag, a, x, wifi_page_busy ? 0 : note);
        }
    }
    wifi_page_send();
}

/* Said while the page before this one stops its radio, so that the menu doesn't ask again. */
static void wifi_page_waits(void) {
    page_out_start(&wifi_page, "wifi", "", 0);
    page_out_lines(&wifi_page, "Getting ready...");
    wifi_page_send();
}

/* A question or an answer, with what can be done about it as rows. */
static void wifi_page_message(const char *first, const struct wifi_network *network,
                              const char *second, const char *help) {
    static const char button[3] = {'A', 'Y', 'B'};
    char word[24];
    if (!help) { /* a step that takes a moment: the list stays */
        wifi_page_busy = first;
        wifi_page_list(wifi_page_screen);
        wifi_page_busy = 0;
        return;
    }
    page_out_start(&wifi_page, "wifi", "b", 0);
    page_out_lines(&wifi_page, first);
    if (network) page_out_row(&wifi_page, PAGE_MUTED | PAGE_HEADING, 0, "", wifi_page_name(network), 1,
                              0, 0, 0, 0);
    if (second) page_out_lines(&wifi_page, second);
    for (int index = 0; index < 3; index++) {
        char id[3] = {'=', button[index], 0};
        if (*wifi_page_word(help, button[index], word))
            page_out_row(&wifi_page, index == 2 ? PAGE_SELECT : 0, 0, id, word, 0, 0, "CHOOSE", 0, 0);
    }
    wifi_page_send();
}

/* The keyboard is a screen of its own: what to ask, for the run that has it. */
static void wifi_page_ask(struct wifi_screen *screen, const struct wifi_network *network) {
    char line[WIFI_SSID_MAX * 2 + 8];
    int length = 0;
    if (wifi_page_left) return;
    line[length++] = screen->naming ? 'n' : 'p';
    line[length++] = (char)('0' + (screen->naming ? WIFI_PSK : network->security));
    line[length++] = ' ';
    if (!screen->naming)
        for (const char *at = network->hex; *at; at++) line[length++] = *at;
    line[length++] = '\n';
    if (!wifi_put_file(WIFI_ASK_FILE ".new", WIFI_ASK_FILE, line, (unsigned)length)) return;
    wifi_page_asks = 1;
    page_out_start(&wifi_page, "wifi", "e", 0);
    wifi_page_send();
}

/* One message of the menu as the button the screen knows, with the highlight on
 * the row it was about. 0: nothing to do; 0xffff: the page was left. */
static u16 wifi_page_press(int fd) {
    char text[24];
    long count = sys_read(fd, text, sizeof(text) - 1U);
    struct wifi_screen *screen = wifi_page_screen;
    if (count == -EINTR || count == -EAGAIN) return 0U;
    if (count > 0) text[count] = 0;
    if (count <= 0 || text[0] == 'Q') {
        wifi_page_left = 1;
        return 0xffffU;
    }
    if (text[0] == 'B') return BIRD_BUTTON_B;
    if (text[1] == '=')
        return text[2] == 'A' ? BIRD_BUTTON_A : text[2] == 'Y' ? BIRD_BUTTON_Y : BIRD_BUTTON_B;
    wifi_build(screen);
    for (int index = 0; index < wifi_item_count; index++) {
        const struct wifi_network *network = wifi_item_network(&wifi_items[index]);
        if (!wifi_item_selectable(&wifi_items[index]) ||
            !strings_equal(wifi_page_id(&wifi_items[index]), text + 1)) continue;
        wifi_hold(screen, index);
        if (text[0] == '<' || text[0] == '>') return BTN_DPAD_RIGHT;
        if (text[0] == 'X') return network && wifi_is_saved(screen, network) ? BIRD_BUTTON_X : BIRD_BUTTON_Y;
        return BIRD_BUTTON_A;
    }
    return 0U; /* that network has gone meanwhile */
}

/* What to ask, left by the page. 0: nothing. */
static int wifi_take_ask(struct wifi_screen *screen) {
    char line[WIFI_SSID_MAX * 2 + 8];
    struct wifi_network *chosen = &screen->chosen;
    long fd = sys_open(WIFI_ASK_FILE, O_RDONLY | O_CLOEXEC), count;
    int length = 0;
    if (fd < 0) return 0;
    count = sys_read((int)fd, line, sizeof(line) - 1U);
    sys_close((int)fd);
    (void)syscall6(35, -100, (long)WIFI_ASK_FILE, 0, 0, 0, 0);
    if (count < 4 || (line[0] != 'n' && line[0] != 'p') || line[1] < '0' || line[1] > '2') return 0;
    screen->naming = screen->unseen = line[0] == 'n';
    chosen->security = (u8)(line[1] - '0');
    chosen->in_use = 0;
    while (3 + length < count && wifi_hex_value(line[3 + length]) >= 0 && length < WIFI_SSID_MAX * 2) {
        chosen->hex[length] = line[3 + length];
        length++;
    }
    chosen->hex[length] = 0;
    if (length & 1 || (!length && !screen->naming)) return 0;
    chosen->ssid_length = (u8)(length / 2);
    for (int index = 0; index < length; index += 2)
        chosen->ssid[index / 2] = (u8)(wifi_hex_value(chosen->hex[index]) * 16 +
                                       wifi_hex_value(chosen->hex[index + 1]));
    return 1;
}
