/*
 * Nearby Wi-Fi networks straight from the kernel, for Tools > Wi-Fi
 * (docs/WIFI.md). Included by bird-wifi-screen.h.
 *
 * Ask once with common channels first. The kernel can return results as
 * they arrive. Starting separate scans made the driver wake repeatedly.
 * The services are only needed to join.
 */

#define NL_REQUEST 0x001
#define NL_ACK 0x004
#define NL_DUMP 0x300
#define NL_ERROR 2
#define NL_DONE 3
#define NL_CTRL 0x10
#define NL_ATTR_TYPE 0x3fffU
#define NL_HEADER 20 /* nlmsghdr and genlmsghdr */

#define CTRL_GETFAMILY 3
#define CTRL_FAMILY_ID 1
#define CTRL_FAMILY_NAME 2
#define CTRL_MCAST_GROUPS 7
#define CTRL_MCAST_NAME 1
#define CTRL_MCAST_ID 2

#define NL80211_NEW_INTERFACE 7
#define NL80211_GET_SCAN 32
#define NL80211_TRIGGER_SCAN 33
#define NL80211_NEW_SCAN_RESULTS 34
#define NL80211_SCAN_ABORTED 35
#define NL80211_WIPHY 1
#define NL80211_IFINDEX 3
#define NL80211_IFNAME 4
#define NL80211_IFTYPE 5
#define NL80211_SCAN_FREQUENCIES 44
#define NL80211_SCAN_SSIDS 45
#define NL80211_BSS 47
#define BSS_CAPABILITY 5
#define BSS_IES 6
#define BSS_SIGNAL_MBM 7
#define BSS_STATUS 9
#define BSS_SEEN_MS_AGO 10
#define BSS_BEACON_IES 11
#define BSS_LAST_SEEN_BOOTTIME 15

#define RADIO_BUFFER 16384
#define RADIO_SCAN_LIMIT_NS 6000000000UL
/* A first join after a start took 25 s on C, and a login that is tried again
 * can take over a minute. */
#define RADIO_LINK_LIMIT_NS 90000000000UL

struct wifi_radio {
    int command;
    int events;
    int family;
    int scanning;   /* waiting for or running a scan */
    int asked;      /* the kernel accepted our request */
    int started;    /* its start notification arrived */
    u32 interface;
    u64 accepted;   /* after the driver woke */
    u64 link_until; /* look for the joined network until then */
    u64 began;      /* for the network log: when this scan was asked for, */
    u32 ready_ms;   /* when the radio was on, and how long each stage took */
    u32 scan_ms;
};

/* Active answers come within 40 ms of a channel. Channels where the kernel
 * may only listen take about 110 ms each, so the rare ones go last. */
static const u16 radio_channels[] = {
    2412, 2437, 2462,
    2417, 2422, 2427, 2432, 2442, 2447, 2452, 2457,
    5180, 5200, 5220, 5240, 5745, 5765, 5785, 5805, 5825,
    2467, 2472, 5260, 5280, 5300, 5320, 5500, 5520, 5540, 5560,
    5580, 5600, 5620, 5640, 5660, 5680, 5700, 5720
};

static u8 radio_buffer[RADIO_BUFFER] __attribute__((aligned(8)));

static void radio_copy(void *to, const void *from, int size) {
    int index;
    for (index = 0; index < size; index++)
        ((volatile u8 *)to)[index] = ((const u8 *)from)[index];
}

static u32 radio_u16(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8; }
static u32 radio_u32(const u8 *p) { return radio_u16(p) | radio_u16(p + 2) << 16; }

static void radio_put(u8 *p, u32 value, int size) {
    int index;
    for (index = 0; index < size; index++) p[index] = (u8)(value >> (8 * index));
}

static u64 radio_now(void) {
    struct timespec now = {0, 0};
    (void)sys_clock_gettime(&now);
    return (u64)now.sec * 1000000000UL + (u64)now.nsec;
}

/* Find one attribute. Returns its payload, or 0. */
static const u8 *radio_attribute(const u8 *data, int length, u32 type, int *size) {
    while (length >= 4) {
        int whole = (int)radio_u16(data);
        int step;
        if (whole < 4 || whole > length) return 0;
        if ((radio_u16(data + 2) & NL_ATTR_TYPE) == type) {
            *size = whole - 4;
            return data + 4;
        }
        step = (whole + 3) & ~3;
        data += step;
        length -= step;
    }
    return 0;
}

static int radio_begin(u8 *message, int type, int flags, int command) {
    int index;
    for (index = 0; index < NL_HEADER; index++) ((volatile u8 *)message)[index] = 0;
    radio_put(message + 4, (u32)type, 2);
    radio_put(message + 6, (u32)(NL_REQUEST | flags), 2);
    radio_put(message + 8, 1U, 4);
    message[16] = (u8)command;
    message[17] = 1;
    return NL_HEADER;
}

static int radio_add(u8 *message, int length, u32 type, const void *data, int size) {
    radio_put(message + length, (u32)size + 4U, 2);
    radio_put(message + length + 2, type, 2);
    radio_copy(message + length + 4, data, size);
    length += 4 + size;
    while (length & 3) message[length++] = 0;
    return length;
}

static long radio_send(int fd, u8 *message, int length) {
    long result;
    radio_put(message, (u32)length, 4);
    result = sys_write(fd, message, (u64)length);
    return result == length ? 0 : (result < 0 ? result : -EAGAIN);
}

/* Send one request that ends in an acknowledgement. */
static long radio_request(int fd, u8 *message, int length) {
    long result = radio_send(fd, message, length);
    if (result < 0) return result;
    for (;;) {
        result = sys_read(fd, radio_buffer, RADIO_BUFFER);
        if (result == -EINTR) continue;
        if (result < NL_HEADER) return result < 0 ? result : -EAGAIN;
        if (radio_u16(radio_buffer + 4) == NL_ERROR) return (s32)radio_u32(radio_buffer + 16);
    }
}

static int radio_socket(void) {
    static const struct timespec limit = {1, 0};
    u32 address[3] = {16U /* AF_NETLINK */, 0U, 0U};
    long fd = syscall6(198, 16, 3 | O_CLOEXEC, 16, 0, 0, 0);
    if (fd < 0) return -1;
    if (syscall6(200, fd, (long)address, sizeof(address), 0, 0, 0) < 0 ||
        syscall6(208, fd, 1, 20 /* SO_RCVTIMEO */, (long)&limit, sizeof(limit), 0) < 0) {
        sys_close((int)fd);
        return -1;
    }
    return (int)fd;
}

/* The nl80211 family number, and join its "scan" event group. */
static int radio_open_family(struct wifi_radio *radio) {
    u8 message[64];
    const u8 *groups = 0;
    const u8 *value;
    int groups_length = 0;
    int size;
    int length = radio_begin(message, NL_CTRL, 0, CTRL_GETFAMILY);
    long got;
    length = radio_add(message, length, CTRL_FAMILY_NAME, "nl80211", 8);
    if (radio_send(radio->command, message, length) < 0) return 0;
    got = sys_read(radio->command, radio_buffer, RADIO_BUFFER);
    if (got < NL_HEADER || radio_u16(radio_buffer + 4) != NL_CTRL) return 0;
    if ((long)radio_u32(radio_buffer) < got) got = (long)radio_u32(radio_buffer);
    value = radio_attribute(radio_buffer + NL_HEADER, (int)got - NL_HEADER, CTRL_FAMILY_ID, &size);
    if (!value || size < 2) return 0;
    radio->family = (int)radio_u16(value);
    groups = radio_attribute(radio_buffer + NL_HEADER, (int)got - NL_HEADER, CTRL_MCAST_GROUPS,
                             &groups_length);
    while (groups && groups_length >= 4) {
        int whole = (int)radio_u16(groups);
        int name_size = 0;
        const u8 *name;
        if (whole < 4 || whole > groups_length) break;
        name = radio_attribute(groups + 4, whole - 4, CTRL_MCAST_NAME, &name_size);
        value = radio_attribute(groups + 4, whole - 4, CTRL_MCAST_ID, &size);
        if (name && value && size >= 4 && name_size == 5 && strings_equal((const char *)name, "scan")) {
            u32 group = radio_u32(value);
            return syscall6(208, radio->events, 270 /* SOL_NETLINK */, 1, (long)&group,
                            sizeof(group), 0) >= 0;
        }
        whole = (whole + 3) & ~3;
        groups += whole;
        groups_length -= whole;
    }
    return 0;
}

/* wlan0's number, or 0. It changes when iwd starts. */
static u32 radio_interface(int socket, u8 *request) {
    static const char name[16] = "wlan0";
    int index;
    for (index = 0; index < 40; index++) ((volatile u8 *)request)[index] = 0;
    radio_copy(request, name, 6);
    if (sys_ioctl(socket, 0x8933UL, request) < 0) return 0;
    return radio_u32(request + 16);
}

/* Unblock the radio, make wlan0 if iwd took it away, and switch it on. */
static int radio_power(struct wifi_radio *radio) {
    static const u8 unblock[8] = {0, 0, 0, 0, 1 /* WLAN */, 3 /* change all */, 0, 0};
    static const u32 phy = 0;
    static const u32 station = 2;
    u8 request[40] __attribute__((aligned(8)));
    u8 message[64];
    int length;
    int ok = 0;
    long socket;
    long fd = sys_open("/dev/rfkill", O_WRONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    if (sys_write((int)fd, unblock, sizeof(unblock)) >= 0) ok = 1;
    sys_close((int)fd);
    socket = ok ? syscall6(198, 2, 2 | O_CLOEXEC, 0, 0, 0, 0) : -1;
    if (socket < 0) return 0;
    if (!radio_interface((int)socket, request)) {
        length = radio_begin(message, radio->family, NL_ACK, NL80211_NEW_INTERFACE);
        length = radio_add(message, length, NL80211_WIPHY, &phy, 4);
        length = radio_add(message, length, NL80211_IFNAME, "wlan0", 6);
        length = radio_add(message, length, NL80211_IFTYPE, &station, 4);
        (void)radio_request(radio->command, message, length);
    }
    ok = 0;
    if (radio_interface((int)socket, request) &&
        sys_ioctl((int)socket, 0x8913UL /* get flags */, request) >= 0) {
        request[16] |= 1U; /* IFF_UP */
        ok = sys_ioctl((int)socket, 0x8914UL /* set flags */, request) >= 0;
    }
    sys_close((int)socket);
    return ok;
}

static u32 radio_index(void) {
    u8 request[40] __attribute__((aligned(8)));
    u32 index;
    long socket = syscall6(198, 2, 2 | O_CLOEXEC, 0, 0, 0, 0);
    if (socket < 0) return 0;
    index = radio_interface((int)socket, request);
    sys_close((int)socket);
    return index;
}

static void radio_close(struct wifi_radio *radio) {
    if (radio->command >= 0) sys_close(radio->command);
    if (radio->events >= 0) sys_close(radio->events);
    radio->command = -1;
    radio->events = -1;
    radio->scanning = 0;
    radio->link_until = 0;
}

/* Returns 0 when the kernel can't be asked; the helper's scan is then used. */
static int radio_open(struct wifi_radio *radio) {
    if (radio->command < 0) {
        radio->command = radio_socket();
        radio->events = radio_socket();
        if (radio->command < 0 || radio->events < 0 || !radio_open_family(radio)) {
            radio_close(radio);
            return 0;
        }
    }
    radio->began = radio_now();
    radio->scan_ms = 0;
    if (!radio_power(radio)) {
        radio_close(radio);
        return 0;
    }
    radio->scanning = 1;
    radio->asked = 0;
    radio->started = 0;
    radio->accepted = 0;
    radio->ready_ms = (u32)((radio_now() - radio->began) / 1000000UL);
    radio->link_until = 0;
    return 1;
}

/* A frequency is an 8-byte attribute. Allow for the header, interface,
 * nested list and one wildcard name. The kernel skips disabled channels. */
static void radio_ask(struct wifi_radio *radio) {
    enum { channels = sizeof(radio_channels) / sizeof(radio_channels[0]) };
    u8 list[channels * 8];
    u8 message[NL_HEADER + 8 + 4 + sizeof(list) + 8];
    u32 interface = radio_index();
    int size = 0;
    int length;
    for (int i = 0; i < channels; i++) {
        u32 channel = radio_channels[i];
        size = radio_add(list, size, (u32)i + 1U, &channel, 4);
    }
    length = radio_begin(message, radio->family, NL_ACK, NL80211_TRIGGER_SCAN);
    length = radio_add(message, length, NL80211_IFINDEX, &interface, 4);
    length = radio_add(message, length, NL80211_SCAN_FREQUENCIES | 0x8000U, list, size);
    size = radio_add(list, 0, 1U, list, 0); /* any name */
    length = radio_add(message, length, NL80211_SCAN_SSIDS | 0x8000U, list, size);
    /* A rescan may reuse these sockets. Discard complete old pairs before
     * asking. If a completion races the write, radio_event handles it. */
    static const struct timespec now = {0, 0};
    for (int i = 0; i < 8; i++) {
        struct pollfd poll = {radio->events, POLLIN, 0};
        if (sys_ppoll(&poll, 1, &now) <= 0 || !(poll.revents & POLLIN) ||
            sys_read(radio->events, radio_buffer, RADIO_BUFFER) <= 0) break;
    }
    if (radio_request(radio->command, message, length) == 0) {
        radio->interface = interface;
        radio->started = 0;
        radio->asked = 1;
        radio->accepted = radio_now();
    }
}

/* What it takes to join, from the network's own description. */
static int radio_security(const u8 *ies, int length, u32 capability) {
    int psk = 0;
    int sae = 0;
    int protected = (capability & 0x10U) != 0U;
    while (length >= 2 && ies[1] + 2 <= length) {
        const u8 *body = ies + 2;
        int size = ies[1];
        int wpa = ies[0] == 221 && size >= 4 && body[0] == 0 && body[1] == 0x50 &&
                  body[2] == 0xf2 && body[3] == 1;
        if (ies[0] == 48 || wpa) {
            int position = wpa ? 10 : 6; /* after the version and group cipher */
            int count;
            protected = 1;
            if (position + 2 <= size) {
                position += 2 + 4 * (int)radio_u16(body + position);
                if (position + 2 <= size) {
                    count = (int)radio_u16(body + position);
                    position += 2;
                    while (count-- > 0 && position + 4 <= size) {
                        u8 suite = body[position + 3];
                        if (suite == 2 || (!wpa && (suite == 4 || suite == 6))) psk = 1;
                        if (!wpa && (suite == 8 || suite == 9 || suite == 24)) sae = 1;
                        position += 4;
                    }
                }
            }
        }
        length -= size + 2;
        ies += size + 2;
    }
    if (psk) return WIFI_PSK;
    if (sae) return WIFI_SAE;
    return protected ? WIFI_OTHER : WIFI_OPEN;
}

/* Read one scan entry. Returns 0 for a hidden or damaged one. */
static int radio_parse(const u8 *bss, int length, struct wifi_network *network) {
    static const char digits[] = "0123456789ABCDEF";
    const u8 *ies;
    const u8 *value;
    int ies_length = 0;
    int size = 0;
    int index;
    int named = 0;
    int left;
    int quality;
    u32 capability = 0;
    ies = radio_attribute(bss, length, BSS_IES, &ies_length);
    if (!ies) ies = radio_attribute(bss, length, BSS_BEACON_IES, &ies_length);
    if (!ies) return 0;
    value = ies;
    left = ies_length;
    while (left >= 2 && value[1] + 2 <= left && value[0] != 0) {
        left -= value[1] + 2;
        value += value[1] + 2;
    }
    if (left < 2 || value[0] != 0 || value[1] + 2 > left || value[1] == 0 ||
        value[1] > WIFI_SSID_MAX)
        return 0;
    network->ssid_length = value[1];
    for (index = 0; index < value[1]; index++) {
        u8 c = value[2 + index];
        if (c) named = 1;
        network->ssid[index] = c;
        network->hex[index * 2] = digits[c >> 4];
        network->hex[index * 2 + 1] = digits[c & 15];
    }
    network->hex[index * 2] = '\0';
    if (!named) return 0;
    value = radio_attribute(bss, length, BSS_CAPABILITY, &size);
    if (value && size >= 2) capability = radio_u16(value);
    network->security = (u8)radio_security(ies, ies_length, capability);
    value = radio_attribute(bss, length, BSS_SIGNAL_MBM, &size);
    quality = value && size >= 4 ? ((s32)radio_u32(value) / 100 + 100) * 2 : 0;
    network->signal = (u8)(quality < 0 ? 0 : quality > 100 ? 100 : quality);
    value = radio_attribute(bss, length, BSS_STATUS, &size);
    network->in_use = value && size >= 4 && radio_u32(value) == 1U;
    return 1;
}

static int radio_same(const struct wifi_network *a, const struct wifi_network *b) {
    return strings_equal(a->hex, b->hex);
}

static int radio_before(const struct wifi_network *a, const struct wifi_network *b) {
    return a->in_use != b->in_use ? a->in_use > b->in_use : a->signal > b->signal;
}

/* Merge one entry: strongest per name. Returns 1 when the list changed. */
static int radio_merge(struct wifi_network *list, int *count, const struct wifi_network *found) {
    int index;
    for (index = 0; index < *count; index++) {
        if (!radio_same(&list[index], found)) continue;
        if (found->in_use > list[index].in_use) list[index].in_use = 1;
        else if (found->signal <= list[index].signal) return 0;
        if (found->signal > list[index].signal) {
            list[index].signal = found->signal;
            list[index].security = found->security;
        }
        return 1;
    }
    if (*count == WIFI_MAX_NETWORKS) {
        /* The current connection may arrive at the end of a crowded
         * dump. Keep it even before the first sort, replacing the
         * weakest other row without disturbing equal signals. */
        if (!found->in_use) return 0;
        index = *count - 1;
        for (int i = 0; i < *count - 1; i++)
            if (radio_before(&list[index], &list[i])) index = i;
    } else index = (*count)++;
    radio_copy(&list[index], found, sizeof(*found));
    return 1;
}

static void radio_sort(struct wifi_network *list, int count) {
    struct wifi_network moving;
    int index;
    for (index = 1; index < count; index++) {
        int place = index;
        radio_copy(&moving, &list[index], sizeof(moving));
        while (place > 0 && radio_before(&moving, &list[place - 1])) {
            radio_copy(&list[place], &list[place - 1], sizeof(moving));
            place--;
        }
        if (place != index) radio_copy(&list[place], &moving, sizeof(moving));
    }
}

/* A dump can still contain networks from another place. The radio and
 * this program both use CLOCK_BOOTTIME. Some drivers report only an age
 * in ms. Measure that against the time before the dump, not after a wait. */
static int radio_fresh(const u8 *bss, int length, u64 began, u64 before) {
    int n = 0;
    const u8 *stamp = radio_attribute(bss, length, BSS_LAST_SEEN_BOOTTIME, &n);
    if (stamp && n == 8) {
        u64 last = radio_u32(stamp) | (u64)radio_u32(stamp + 4) << 32;
        return last >= began;
    }
    const u8 *age = radio_attribute(bss, length, BSS_SEEN_MS_AGO, &n);
    return age && n == 4 && before >= began &&
           (u64)radio_u32(age) * 1000000UL <= before - began;
}

/* Add what the kernel has heard so far. Returns 1 when the list changed. */
static int radio_collect(struct wifi_radio *radio, struct wifi_network *list, int *count) {
    u8 message[32];
    struct wifi_network found;
    u32 interface = radio_index();
    int changed = 0;
    int length;
    if (!interface) return 0;
    u64 before = radio_now();
    length = radio_begin(message, radio->family, NL_DUMP, NL80211_GET_SCAN);
    length = radio_add(message, length, NL80211_IFINDEX, &interface, 4);
    if (radio_send(radio->command, message, length) < 0) return 0;
    for (;;) {
        long got = sys_read(radio->command, radio_buffer, RADIO_BUFFER);
        const u8 *part = radio_buffer;
        if (got == -EINTR) continue;
        if (got < 16) return changed;
        while (got >= 16) {
            long whole = (long)radio_u32(part);
            u32 type = radio_u16(part + 4);
            const u8 *bss;
            int size = 0;
            if (whole < 16 || whole > got || type == NL_DONE || type == NL_ERROR) return changed;
            if (whole > NL_HEADER) {
                bss = radio_attribute(part + NL_HEADER, (int)whole - NL_HEADER, NL80211_BSS, &size);
                if (bss && radio_parse(bss, size, &found) &&
                    (found.in_use || radio_fresh(bss, size, radio->began, before)))
                    changed |= radio_merge(list, count, &found);
            }
            whole = (whole + 3) & ~3L;
            part += whole;
            got -= whole;
        }
    }
}

/* The ACK and the notifications use different sockets. A previous scan
 * can finish while the request blocks in the driver. Wait for this start
 * on the event socket before accepting a completion on the same interface. */
static int radio_event(struct wifi_radio *radio) {
    long got = sys_read(radio->events, radio_buffer, RADIO_BUFFER);
    const u8 *id;
    int n;
    if (got < NL_HEADER || !radio->asked || radio_u16(radio_buffer + 4) != (u32)radio->family)
        return 0;
    id = radio_attribute(radio_buffer + NL_HEADER, (int)got - NL_HEADER, NL80211_IFINDEX, &n);
    if (!id || n != 4 || radio_u32(id) != radio->interface) return 0;
    if (radio_buffer[16] == NL80211_TRIGGER_SCAN) radio->started = 1;
    return radio->started && (radio_buffer[16] == NL80211_NEW_SCAN_RESULTS ||
                              radio_buffer[16] == NL80211_SCAN_ABORTED);
}

/* Bound the time waiting for a busy radio separately. Once the driver
 * accepts the request it still gets a whole scan to cover the slow channels. */
static void radio_step(struct wifi_radio *radio, int ended) {
    u64 now;
    if (!radio->scanning) return;
    now = radio_now();
    if (ended || now - (radio->asked ? radio->accepted : radio->began) > RADIO_SCAN_LIMIT_NS) {
        radio->scan_ms = (u32)((now - radio->began) / 1000000UL) - radio->ready_ms;
        radio->asked = 0;
        radio->scanning = 0;
    } else if (!radio->asked) radio_ask(radio);
}
