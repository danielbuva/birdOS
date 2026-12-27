/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Wi-Fi and Bluetooth say how they stand beside their name, as a phone does:
 * Off, On or the network the handheld is on (docs/MENU.md). Read when their
 * page opens. Part of bird-launcher.c. */
#define LINK_NAME_MAX 15 /* letters of a network's name in its row */
#define LINK_ROW_SIZE 64
#define WIFI_PROFILES LIVE_STORAGE_ROOT "/.config/NetworkManager/system-connections/bird-wifi-"

static char link_text[2][LINK_ROW_SIZE];
static const char *link_plain[2]; /* the row's own name */
static u16 link_node[2];

/* The value after "key" at the start of a line, or 0. */
static const char *link_line(const char *text, const char *key) {
    while (*text) {
        const char *at = text;
        const char *want = key;
        while (*want && *at == *want) at++, want++;
        if (!*want) return at;
        while (*text && *text++ != '\n') {}
    }
    return 0;
}

/* The name of the network NetworkManager is on, from what it keeps about
 * wlan0 and the profile that names, without asking any program. Returns 0
 * when that can't be told. The profile holds the password too: only the name
 * leaves this function, and the copy of the file is cleared. */
static __attribute__((noinline, minsize)) u32 wifi_network_name(char *name) {
    static const char devices[] = LIVE_ROOT "/run/NetworkManager/devices/";
    char path[160], text[1024];
    const char *at;
    u32 length, out = 0U, letters = 0U, i;
    long count = read_small_file("/sys/class/net/wlan0/ifindex", text, 12U);
    if (count <= 0) return 0U;
    length = append_text(path, 0U, devices);
    for (i = 0U; text[i] >= '0' && text[i] <= '9'; i++) path[length++] = text[i];
    path[length] = 0;
    if (read_small_file(path, text, sizeof(text)) <= 0) return 0U;
    at = link_line(text, "connection-uuid=");
    if (!at) return 0U;
    length = append_text(path, 0U, WIFI_PROFILES);
    for (i = 0U; i < 36U && ((at[i] >= '0' && at[i] <= '9') ||
                             (at[i] >= 'a' && at[i] <= 'f') || at[i] == '-'); i++)
        path[length++] = at[i];
    (void)append_text(path, length, ".nmconnection");
    if (read_small_file(path, text, sizeof(text)) <= 0) return 0U;
    at = link_line(text, "ssid=");
    if (at) {
        /* "72;105;" is the name byte by byte; anything else is the name. */
        u8 bytes[32];
        u32 size = 0U, value = 0U, digits = 0U;
        for (i = 0U; at[i] && at[i] != '\n'; i++) {
            if (at[i] >= '0' && at[i] <= '9' && digits < 3U) {
                value = value * 10U + (u32)(at[i] - '0');
                digits++;
            } else if (at[i] == ';' && digits && value < 256U && size < sizeof(bytes)) {
                bytes[size++] = (u8)value;
                value = digits = 0U;
            } else {
                break;
            }
        }
        if ((at[i] && at[i] != '\n') || digits || !size)
            for (size = 0U; size < sizeof(bytes) && at[size] && at[size] != '\n'; size++)
                bytes[size] = (u8)at[size];
        /* One letter a character; "?" for what the face lacks. */
        for (i = 0U; i < size && letters < LINK_NAME_MAX; i++) {
            if ((bytes[i] & 0xc0U) == 0x80U) continue;
            u8 c = bytes[i] >= ' ' && bytes[i] < 127U ? bytes[i] : '?';
            /* The menu's face has capitals only. */
            name[out++] = (char)(c >= 'a' && c <= 'z' ? c - 32U : c);
            letters++;
        }
        while (i < size && (bytes[i] & 0xc0U) == 0x80U) i++;
        if (i < size) name[out - 1U] = name[out - 2U] = '.';
    }
    name[out] = 0;
    for (i = 0U; i < sizeof(text); i++) ((volatile char *)text)[i] = 0;
    return out;
}

/* Puts the rows' own names back, then adds how each stands to the ones on
 * this page. True if a row reads differently. */
static __attribute__((noinline, minsize)) int read_link_rows(void) {
    int changed = 0;
    for (u32 i = 0U; i < 2U; i++) {
        if (link_plain[i] && menu_node[link_node[i]].label == link_text[i])
            menu_node[link_node[i]].label = link_plain[i];
        link_plain[i] = 0;
    }
    for (u32 row = 0U; row < menu_row_count; row++) {
        u32 node = menu_row[row];
        u32 wifi, length;
        char value[LINK_NAME_MAX + 1];
        char before[LINK_ROW_SIZE];
        long fd;
        if (menu_node[node].kind != MENU_KIND_OPEN || menu_parent(node) != menu_page) continue;
        if (menu_node[node].target == ACTION_WIFI) wifi = 1U;
        else if (menu_node[node].target == ACTION_BLUETOOTH) wifi = 0U;
        else continue;
        value[0] = 0;
        if (wifi) {
            int state = wifi_link_state();
            if (state == WIFI_IS_UP) (void)wifi_network_name(value);
            if (!value[0])
                (void)append_text(value, 0U, menu_word[state == WIFI_IS_OFF ? WORD_OFF : WORD_ON]);
        } else {
            fd = fixed_open(BLUETOOTH_PATH, O_RDONLY | O_CLOEXEC);
            if (fd >= 0) sys_close((int)fd);
            (void)append_text(value, 0U, menu_word[fd >= 0 ? WORD_ON : WORD_OFF]);
        }
        for (length = 0U; length < LINK_ROW_SIZE; length++) before[length] = link_text[wifi][length];
        length = append_text(link_text[wifi], 0U, menu_node[node].label);
        length = append_text(link_text[wifi], length, "  ");
        (void)append_text(link_text[wifi], length, value);
        link_plain[wifi] = menu_node[node].label;
        link_node[wifi] = (u16)node;
        menu_node[node].label = link_text[wifi];
        for (length = 0U; link_text[wifi][length] && link_text[wifi][length] == before[length]; length++) {}
        changed |= link_text[wifi][length] != before[length];
    }
    return changed;
}
