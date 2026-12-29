/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "pc.h"

#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <linux/genetlink.h>
#include <linux/nl80211.h>
#include <net/if.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static int64_t now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

/* Text from the network: no control characters, no tabs. */
static void clean(char *s)
{
    for (; *s; s++)
        if ((unsigned char)*s < 0x20 || *s == 0x7f)
            *s = ' ';
}

static bool ipv4(const char *s)
{
    struct in_addr a;
    return inet_pton(AF_INET, s, &a) == 1;
}

/* ---- Files ---- */

static bool id_ok(const char *id)
{
    size_t n = strspn(id, "0123456789abcdefABCDEF-");
    return n > 0 && n < sizeof(((struct pc *)0)->id) && !id[n];
}

bool pc_save(const char *folder, const struct pc *pc)
{
    char path[512], tmp[520];
    if (!id_ok(pc->id))
        return false;
    snprintf(path, sizeof(path), "%s/%s", folder, pc->id);
    snprintf(tmp, sizeof(tmp), "%s.tmp", path);
    FILE *f = fopen(tmp, "we");
    if (!f)
        return false;
    fprintf(f, "pc\t%s\t%s\t%d\t%s\nlast\t%s\n", pc->address, pc->mac, pc->port, pc->name, pc->last);
    for (int i = 0; i < pc->apps; i++)
        fprintf(f, "app\t%d\t%s\n", pc->app[i].id, pc->app[i].name);
    bool ok = !fflush(f) && !ferror(f) && !fsync(fileno(f));
    ok = !fclose(f) && ok;
    if (ok && !rename(tmp, path))
        return true;
    unlink(tmp);
    return false;
}

bool pc_load(const char *path, struct pc *pc)
{
    char line[256];
    const char *id = strrchr(path, '/');
    FILE *f = fopen(path, "re");
    memset(pc, 0, sizeof(*pc));
    if (!f)
        return false;
    id = id ? id + 1 : path;
    while (id_ok(id) && fgets(line, sizeof(line), f)) {
        char *at = line, *word;
        line[strcspn(line, "\n")] = 0;
        word = strsep(&at, "\t");
        if (!strcmp(word, "pc") && at) {
            const char *address = strsep(&at, "\t"), *mac = at ? strsep(&at, "\t") : NULL;
            const char *port = at ? strsep(&at, "\t") : NULL;
            if (!at || !ipv4(address))
                break;
            snprintf(pc->address, sizeof(pc->address), "%s", address);
            snprintf(pc->mac, sizeof(pc->mac), "%s", mac);
            pc->port = atoi(port);
            snprintf(pc->name, sizeof(pc->name), "%s", at);
            snprintf(pc->id, sizeof(pc->id), "%s", id);
        } else if (!strcmp(word, "last") && at)
            snprintf(pc->last, sizeof(pc->last), "%s", at);
        else if (!strcmp(word, "app") && at && pc->apps < MAX_APPS) {
            const char *number = strsep(&at, "\t");
            if (at) {
                pc->app[pc->apps].id = atoi(number);
                snprintf(pc->app[pc->apps++].name, sizeof(pc->app[0].name), "%s", at);
            }
        }
    }
    fclose(f);
    if (pc->port <= 0 || pc->port > 65535 - 21)
        pc->port = PC_PORT;
    pc->known = *pc->id;
    return pc->known;
}

int pc_load_all(const char *folder, struct pc *list, int most)
{
    DIR *d = opendir(folder);
    struct dirent *e;
    int n = 0;
    while (d && n < most && (e = readdir(d))) {
        char path[768];
        snprintf(path, sizeof(path), "%s/%s", folder, e->d_name);
        if (id_ok(e->d_name) && pc_load(path, &list[n]))
            n++;
    }
    if (d)
        closedir(d);
    return n;
}

bool pc_forget(const char *folder, const struct pc *pc)
{
    char path[512];
    if (!id_ok(pc->id))
        return false;
    snprintf(path, sizeof(path), "%s/%s", folder, pc->id);
    return !unlink(path);
}

/* ---- What a PC says ---- */

static bool tag(const char *text, const char *name, char *out, size_t size)
{
    char open[40], close[40];
    snprintf(open, sizeof(open), "<%s>", name);
    snprintf(close, sizeof(close), "</%s>", name);
    const char *from = strstr(text, open), *to = from ? strstr(from, close) : NULL;
    if (!to)
        return false;
    from += strlen(open);
    size_t n = 0;
    while (from < to && n + 1 < size) {
        static const struct { const char *code; char is; } marks[] = {
            { "&amp;", '&' }, { "&lt;", '<' }, { "&gt;", '>' }, { "&quot;", '"' }, { "&apos;", '\'' } };
        char c = *from;
        size_t step = 1;
        for (size_t i = 0; c == '&' && i < 5; i++)
            if (!strncmp(from, marks[i].code, strlen(marks[i].code))) {
                step = strlen(marks[i].code);
                c = marks[i].is;
                break;
            }
        out[n++] = c;
        from += step;
    }
    out[n] = 0;
    clean(out);
    return n > 0;
}

bool pc_parse_info(const char *text, struct pc *pc)
{
    if (!tag(text, "uniqueid", pc->id, sizeof(pc->id)) || !id_ok(pc->id))
        return false;
    if (!tag(text, "hostname", pc->name, sizeof(pc->name)))
        snprintf(pc->name, sizeof(pc->name), "PC");
    return strstr(text, "<appversion>") != NULL;
}

int pc_mdns_question(uint8_t *out)
{
    /* One question: PTR of _nvstream._tcp.local, answered to our own port */
    static const char q[] = "\0\0\0\0\0\1\0\0\0\0\0\0\11_nvstream\4_tcp\5local\0\0\14\0\1";
    memcpy(out, q, sizeof(q) - 1);
    return sizeof(q) - 1;
}

/* The name at *at as text. False: broken. */
static bool dns_name(const uint8_t *p, size_t size, size_t *at, char *out, size_t room)
{
    size_t pos = *at, n = 0;
    bool jumped = false;
    for (int hops = 0; hops < 64; hops++) {
        if (pos >= size)
            return false;
        uint8_t len = p[pos];
        if (len >= 0xc0) {
            if (pos + 2 > size)
                return false;
            if (!jumped)
                *at = pos + 2;
            jumped = true;
            pos = (size_t)(len & 0x3f) << 8 | p[pos + 1];
            continue;
        }
        if (len > 63 || pos + 1 + len > size)
            return false;
        if (!len) {
            if (!jumped)
                *at = pos + 1;
            out[n] = 0;
            return true;
        }
        if (n + len + 2 > room)
            return false;
        memcpy(out + n, p + pos + 1, len);
        n += len;
        out[n++] = '.';
        pos += 1 + len;
    }
    return false;
}

int pc_parse_mdns(const uint8_t *p, size_t size)
{
    static const char service[] = "_nvstream._tcp.local.";
    char name[300];
    size_t at = 12;
    int port = 0;
    if (size < 12 || !(p[2] & 0x80))
        return 0;
    int questions = p[4] << 8 | p[5];
    int records = (p[6] << 8 | p[7]) + (p[8] << 8 | p[9]) + (p[10] << 8 | p[11]);
    for (int i = 0; i < questions; i++) {
        if (!dns_name(p, size, &at, name, sizeof(name)) || (at += 4) > size)
            return 0;
    }
    for (int i = 0; i < records; i++) {
        if (!dns_name(p, size, &at, name, sizeof(name)) || at + 10 > size)
            return port;
        int type = p[at] << 8 | p[at + 1];
        uint32_t lives = (uint32_t)p[at + 4] << 24 | p[at + 5] << 16 | p[at + 6] << 8 | p[at + 7];
        size_t length = (size_t)p[at + 8] << 8 | p[at + 9];
        at += 10;
        if (at + length > size)
            return port;
        size_t n = strlen(name), s = sizeof(service) - 1;
        if (lives && n >= s && !strcasecmp(name + n - s, service)) {
            if (type == 33 && length >= 6)
                return p[at + 4] << 8 | p[at + 5];
            if (type == 12)
                port = PC_PORT;
        }
        at += length;
    }
    return port;
}

/* ---- Looking for them ---- */

#define TRIES 72                /* open at once */

struct try {
    int fd;
    struct in_addr address;
    int port;
    bool sent;
    int64_t until;
    size_t have;
    char text[4096];
};

static struct try tries[TRIES];

static bool ask(struct in_addr address, int port, int limit)
{
    struct try *t = NULL;
    for (int i = 0; i < TRIES; i++) {
        if (tries[i].fd < 0)
            t = &tries[i];
        else if (tries[i].address.s_addr == address.s_addr && tries[i].port == port)
            return true;        /* already asking */
    }
    if (!t)
        return false;
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons((uint16_t)port), .sin_addr = address };
    t->fd = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (t->fd < 0)
        return false;
    if (connect(t->fd, (struct sockaddr *)&to, sizeof(to)) && errno != EINPROGRESS) {
        close(t->fd);
        t->fd = -1;
        return true;
    }
    t->address = address;
    t->port = port;
    t->sent = false;
    t->have = 0;
    t->until = now() + limit;
    return true;
}

static void drop(struct try *t)
{
    close(t->fd);
    t->fd = -1;
}

/* Returns true when a PC was told. */
static bool hear(struct try *t, int out)
{
    char address[INET_ADDRSTRLEN];
    inet_ntop(AF_INET, &t->address, address, sizeof(address));
    if (!t->sent) {
        char question[200];
        int n = snprintf(question, sizeof(question),
                         "GET /serverinfo?uniqueid=0123456789ABCDEF HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n", address);
        if (send(t->fd, question, (size_t)n, MSG_NOSIGNAL) != n)
            drop(t);
        t->sent = true;
        return false;
    }
    ssize_t n = recv(t->fd, t->text + t->have, sizeof(t->text) - 1 - t->have, 0);
    if (n < 0 && (errno == EAGAIN || errno == EINTR))
        return false;
    if (n > 0)
        t->have += (size_t)n;
    t->text[t->have] = 0;
    if (n > 0 && !strstr(t->text, "</root>") && t->have < sizeof(t->text) - 1)
        return false;
    struct pc pc = { 0 };
    drop(t);
    if (strlen(t->text) != t->have || !pc_parse_info(t->text, &pc))
        return false;
    char line[256];
    int length = snprintf(line, sizeof(line), "pc\t%s\t%s\t%d\t%s\n", pc.id, address, t->port, pc.name);
    if (write(out, line, (size_t)length) != length)
        _exit(0);
    return true;
}

/* Our own network, at most 254 addresses around ours. */
static bool own_network(uint32_t *from, uint32_t *to, uint32_t *self)
{
    struct ifaddrs *all, *i;
    bool found = false;
    if (getifaddrs(&all))
        return false;
    for (i = all; i && !found; i = i->ifa_next) {
        if (!i->ifa_addr || i->ifa_addr->sa_family != AF_INET || !i->ifa_netmask ||
            !(i->ifa_flags & IFF_UP) || i->ifa_flags & (IFF_LOOPBACK | IFF_POINTOPOINT))
            continue;
        uint32_t mask = ntohl(((struct sockaddr_in *)(void *)i->ifa_netmask)->sin_addr.s_addr) | 0xffffff00;
        *self = ntohl(((struct sockaddr_in *)(void *)i->ifa_addr)->sin_addr.s_addr);
        *from = (*self & mask) + 1;
        *to = (*self | ~mask) - 1;
        found = *from <= *to && *self >> 16 != 0xa9fe;
    }
    freeifaddrs(all);
    return found;
}

bool pc_parse_line(char *line, struct pc *pc)
{
    char *at = line, *part[4];
    memset(pc, 0, sizeof(*pc));
    if (strcmp(strsep(&at, "\t"), "pc"))
        return false;
    for (int i = 0; i < 3; i++)
        if (!(part[i] = strsep(&at, "\t")))
            return false;
    if (!at || !id_ok(part[0]) || !ipv4(part[1]))
        return false;
    snprintf(pc->id, sizeof(pc->id), "%s", part[0]);
    snprintf(pc->address, sizeof(pc->address), "%s", part[1]);
    pc->port = atoi(part[2]);
    snprintf(pc->name, sizeof(pc->name), "%s", at);
    pc->answers = true;
    return true;
}

void pc_find(int out, const struct pc *known, int count, bool everywhere)
{
    struct sockaddr_in group = { .sin_family = AF_INET, .sin_port = htons(5353) };
    uint8_t packet[9000];
    int size = pc_mdns_question(packet), found = 0;
    int mdns = socket(AF_INET, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    uint8_t question[64];
    uint32_t next = 0, last = 0, self = 0;
    int64_t start = now(), look = start, ask_again = start, told_none = 0;
    int pause = 1000, again = 5000;

    memcpy(question, packet, (size_t)size);
    inet_pton(AF_INET, "224.0.0.251", &group.sin_addr);
    for (int i = 0; i < TRIES; i++)
        tries[i].fd = -1;
    for (;;) {
        struct pollfd files[TRIES + 2];
        int64_t t = now();
        if (t >= look) {
            /* Lost packets are normal on Wi-Fi: 0, 1, 3, 7, 15 s... */
            sendto(mdns, question, (size_t)size, MSG_NOSIGNAL, (struct sockaddr *)&group, sizeof(group));
            look = t + pause;
            pause = pause < 30000 ? pause * 2 : pause;
        }
        if (t >= ask_again) {
            for (int i = 0; i < count; i++) {
                struct in_addr a;
                if (inet_pton(AF_INET, known[i].address, &a) == 1)
                    ask(a, known[i].port, 1500);
            }
            ask_again = t + again;
            again = again < 30000 ? again * 3 / 2 : again;
        }
        /* Some networks and firewalls swallow mDNS. Then every address is asked, once. */
        if (!next && (everywhere || (!found && t > start + 1500))) {
            if (!own_network(&next, &last, &self))
                next = 1, last = 0;
            everywhere = false;
        }
        while (next && next <= last) {
            struct in_addr a = { htonl(next) };
            if (next != self && !ask(a, PC_PORT, 700))
                break;
            next++;
        }
        int busy = 0;
        int64_t until = look < ask_again ? look : ask_again;
        if (!next && !found && until > start + 1501)
            until = start + 1501;
        for (int i = 0; i < TRIES; i++) {
            if (tries[i].fd >= 0 && t >= tries[i].until)
                drop(&tries[i]);
            if (tries[i].fd >= 0) {
                busy++;
                if (tries[i].until < until)
                    until = tries[i].until;
            }
            files[i] = (struct pollfd){ tries[i].fd, tries[i].sent ? POLLIN : POLLOUT, 0 };
        }
        if (next > last && !busy && !found && !told_none) {
            told_none = 1;
            if (write(out, "none\n", 5) != 5)
                _exit(0);
        }
        files[TRIES] = (struct pollfd){ mdns, POLLIN, 0 };
        files[TRIES + 1] = (struct pollfd){ out, 0, 0 };
        if (next && next <= last && busy < TRIES)
            until = t;
        if (poll(files, TRIES + 2, until > t ? (int)(until - t) : 0) < 0 && errno != EINTR)
            _exit(1);
        if (files[TRIES + 1].revents)
            _exit(0);
        if (files[TRIES].revents) {
            struct sockaddr_in from;
            socklen_t length = sizeof(from);
            ssize_t n = recvfrom(mdns, packet, sizeof(packet), 0, (struct sockaddr *)&from, &length);
            int port = n > 0 ? pc_parse_mdns(packet, (size_t)n) : 0;
            /* The answer's sender is an address that reaches us, whichever others it names. */
            if (port)
                ask(from.sin_addr, port, 1500);
        }
        for (int i = 0; i < TRIES; i++)
            if (tries[i].fd >= 0 && files[i].fd == tries[i].fd && files[i].revents)
                found += hear(&tries[i], out);
    }
}

/* ---- Waking one ---- */

bool pc_mac(const char *address, char mac[18])
{
    char line[256], ip[64], hw[64];
    unsigned flags;
    bool found = false;
    FILE *f = fopen("/proc/net/arp", "re");
    while (f && !found && fgets(line, sizeof(line), f))
        if (sscanf(line, "%63s %*s %x %63s", ip, &flags, hw) == 3 && !strcmp(ip, address) && flags & 2 &&
            strlen(hw) == 17 && strcmp(hw, "00:00:00:00:00:00")) {
            memcpy(mac, hw, 18);
            found = true;
        }
    if (f)
        fclose(f);
    return found;
}

bool pc_wake(const char *mac)
{
    unsigned m[6];
    uint8_t packet[102];
    int yes = 1;
    if (sscanf(mac, "%2x:%2x:%2x:%2x:%2x:%2x", m, m + 1, m + 2, m + 3, m + 4, m + 5) != 6)
        return false;
    memset(packet, 0xff, 6);
    for (int i = 6; i < 102; i++)
        packet[i] = (uint8_t)m[i % 6];
    struct sockaddr_in to = { .sin_family = AF_INET, .sin_port = htons(9), .sin_addr.s_addr = INADDR_BROADCAST };
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0)
        return false;
    setsockopt(fd, SOL_SOCKET, SO_BROADCAST, &yes, sizeof(yes));
    bool ok = sendto(fd, packet, sizeof(packet), 0, (struct sockaddr *)&to, sizeof(to)) == sizeof(packet);
    close(fd);
    return ok;
}

/* ---- The radio, over nl80211 ---- */

struct message {
    struct nlmsghdr n;
    struct genlmsghdr g;
    uint8_t data[8192];
};

static void put(struct message *m, int type, const void *data, size_t size)
{
    struct nlattr *a = (void *)((uint8_t *)m + NLMSG_ALIGN(m->n.nlmsg_len));
    a->nla_type = (uint16_t)type;
    a->nla_len = (uint16_t)(NLA_HDRLEN + size);
    memcpy((uint8_t *)a + NLA_HDRLEN, data, size);
    m->n.nlmsg_len = NLMSG_ALIGN(m->n.nlmsg_len) + NLA_ALIGN(a->nla_len);
}

static const void *get(const void *from, size_t size, int type, size_t *length)
{
    const uint8_t *p = from;
    while (size >= NLA_HDRLEN) {
        const struct nlattr *a = (const void *)p;
        if (a->nla_len < NLA_HDRLEN || a->nla_len > size)
            break;
        if ((a->nla_type & NLA_TYPE_MASK) == type) {
            *length = a->nla_len - NLA_HDRLEN;
            return p + NLA_HDRLEN;
        }
        size_t step = NLA_ALIGN(a->nla_len);
        if (step > size)
            break;
        p += step;
        size -= step;
    }
    return NULL;
}

/* One question and its first answer. 0, or a negative errno. */
static int talk(int fd, struct message *m, int family, int command, int flags, const void *extra, size_t extra_size, int extra_type)
{
    unsigned index = if_nametoindex("wlan0");
    if (family != GENL_ID_CTRL && !index)
        return -ENODEV;
    memset(m, 0, 64);
    m->n.nlmsg_len = NLMSG_LENGTH(GENL_HDRLEN);
    m->n.nlmsg_type = (uint16_t)family;
    m->n.nlmsg_flags = (uint16_t)(NLM_F_REQUEST | flags);
    m->g.cmd = (uint8_t)command;
    m->g.version = 1;
    if (family != GENL_ID_CTRL)
        put(m, NL80211_ATTR_IFINDEX, &index, 4);
    if (extra)
        put(m, extra_type, extra, extra_size);
    if (send(fd, m, m->n.nlmsg_len, 0) < 0)
        return -errno;
    ssize_t n = recv(fd, m, sizeof(*m), 0);
    if (n < (ssize_t)sizeof(m->n) || m->n.nlmsg_len > (size_t)n)
        return -EIO;
    if (m->n.nlmsg_type == NLMSG_ERROR)
        return *(int *)(void *)&m->g;
    return m->n.nlmsg_type == NLMSG_DONE || m->n.nlmsg_len < NLMSG_LENGTH(GENL_HDRLEN) ? -ENODATA : 0;
}

static const void *answer(const struct message *m, int type, size_t *length)
{
    return get(m->data, m->n.nlmsg_len - offsetof(struct message, data), type, length);
}

static int radio(struct message *m, int *family)
{
    struct timeval limit = { .tv_usec = 200000 };
    size_t length;
    int fd = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_GENERIC);
    if (fd < 0)
        return -1;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof(limit));
    const uint16_t *id = NULL;
    if (!talk(fd, m, GENL_ID_CTRL, CTRL_CMD_GETFAMILY, 0, "nl80211", 8, CTRL_ATTR_FAMILY_NAME))
        id = answer(m, CTRL_ATTR_FAMILY_ID, &length);
    if (!id) {
        close(fd);
        return -1;
    }
    *family = *id;
    return fd;
}

bool wifi_power_save(bool on)
{
    static struct message m;
    uint32_t state = on ? NL80211_PS_ENABLED : NL80211_PS_DISABLED;
    int family, fd = radio(&m, &family);
    if (fd < 0)
        return false;
    int result = talk(fd, &m, family, NL80211_CMD_SET_POWER_SAVE, NLM_F_ACK, &state, 4, NL80211_ATTR_PS_STATE);
    close(fd);
    return !result;
}

bool wifi_signal(int *dbm, int *mhz)
{
    static struct message m;
    size_t length, inner;
    int family, fd = radio(&m, &family);
    *dbm = *mhz = 0;
    if (fd < 0)
        return false;
    if (!talk(fd, &m, family, NL80211_CMD_GET_INTERFACE, 0, NULL, 0, 0)) {
        const uint32_t *f = answer(&m, NL80211_ATTR_WIPHY_FREQ, &length);
        if (f && length == 4)
            memcpy(mhz, f, 4);
    }
    if (!talk(fd, &m, family, NL80211_CMD_GET_STATION, NLM_F_DUMP, NULL, 0, 0)) {
        const void *info = answer(&m, NL80211_ATTR_STA_INFO, &length);
        const int8_t *s = info ? get(info, length, NL80211_STA_INFO_SIGNAL, &inner) : NULL;
        if (s && inner == 1)
            *dbm = *s;
    }
    close(fd);
    return *dbm != 0;
}

/* ---- What the numbers mean ---- */

bool second_parse(struct second *s, const char *line)
{
    if (!strncmp(line, "network ", 8)) {
        memset(s, 0, sizeof(*s));
        sscanf(line, "network rtt_ms=%u jitter_ms=%u packets=%u repaired=%u lost=%u bytes=%u", &s->rtt_ms, &s->jitter_ms,
               &s->packets, &s->repaired, &s->lost, &s->bytes);
        return false;
    }
    return sscanf(line, "video shown=%u dropped=%u host_us=%u receive_us=%u wait_us=%u decode_us=%u display_us=%u "
                  "total_us=%u worst_us=%u", &s->shown, &s->dropped, &s->host_us, &s->receive_us, &s->wait_us, &s->decode_us,
                  &s->display_us, &s->total_us, &s->worst_us) == 9;
}

const char *const verdict_text[] = {
    [WIFI_WEAK] = "WEAK WI-FI. MOVE CLOSER TO THE ROUTER",
    [WIFI_CROWDED] = "2.4 GHZ WI-FI IS CROWDED. TRY 5 GHZ",
    [WIFI_SLOW] = "SLOW NETWORK. IS THE PC ON A CABLE?",
    [PC_SLOW] = "THE PC IS SLOW. CLOSE OTHER APPS ON IT",
    [DECODER_SLOW] = "TOO DEMANDING. TRY A LOWER PICTURE QUALITY",
};

enum verdict judge(struct judge *j, const struct second *s, int dbm, int mhz, int fps)
{
    enum verdict v = ALL_WELL;
    unsigned budget = 1000000u / (unsigned)fps;
    /* Repaired packets cost nothing visible, but many of them come before lost ones. */
    bool network = s->lost > 0 || s->rtt_ms > 40 || s->jitter_ms > 15 || s->receive_us > budget ||
                   s->repaired * 20 > s->packets;
    if (network)
        v = dbm < -67 ? WIFI_WEAK : mhz && mhz < 3000 ? WIFI_CROWDED : WIFI_SLOW;
    else if (s->shown && (s->decode_us > budget || s->wait_us > budget))
        v = DECODER_SLOW;
    else if (s->shown && s->host_us > 25000)
        v = PC_SLOW;

    /* Three seconds out of about five make a problem, five quiet ones end it. */
    for (int i = 1; i <= DECODER_SLOW; i++) {
        if (i == (int)v)
            j->bad[i] += j->bad[i] < 6 ? 2 : 0;
        else if (j->bad[i])
            j->bad[i]--;
    }
    j->good = v == ALL_WELL ? j->good + 1 : 0;
    if (v != ALL_WELL && j->bad[v] >= 5)
        j->said = v;
    else if (j->good >= 5)
        j->said = ALL_WELL;
    return j->said;
}

/* ---- Buttons ---- */

#define PAD "190000004b480000df14000000010000,H700 Gamepad,"
#define REST "leftshoulder:b4,rightshoulder:b5,back:b8,start:b9,guide:b10,leftstick:b11,rightstick:b12," \
             "dpup:b13,dpdown:b14,dpleft:b15,dpright:b16,leftx:a0,lefty:a1,"
#define CAMERA "lefttrigger:b6,righttrigger:b7,rightx:a2,righty:a3,"

/* b0 is the bottom button (B on the handheld), b1 the right one (A), b2 the left
 * one (Y) and b3 the top one (X). The names in front are an Xbox pad's. */
const char *controls_mapping(enum controls c)
{
    static const char *const maps[CONTROLS] = {
        [BY_LETTER] = PAD "a:b1,b:b0,x:b3,y:b2," CAMERA REST,
        [BY_PLACE] = PAD "a:b0,b:b1,x:b2,y:b3," CAMERA REST,
        /* L2 and R2 only know on and off. The right stick has a way in between. */
        [RACING] = PAD "a:b1,b:b0,x:b3,y:b2,righttrigger:-a3,lefttrigger:+a3," REST,
    };
    return maps[c < CONTROLS ? c : BY_LETTER];
}
