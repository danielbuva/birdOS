/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Play > Multiplayer's two helpers that must stay while a game runs (docs/NETPLAY.md),
 * started and ended by bird-link. Nothing of them runs otherwise.
 *
 * "guard" watches who knocks at our access point: the image has no iw, so it
 * asks nl80211 itself.
 *
 * "host" and "guest" are the Bluetooth link. The games talk TCP as they
 * do over Wi-Fi: the guest's game connects to this handheld, this relay carries
 * the bytes over one L2CAP channel, and the host's relay connects to the host's
 * game. No kernel option, pairing or network stack.
 *
 *   bird-linkd guard DEVICE DIR  exit 0 once someone is let in, or note "locked"
 *                                and exit 3 after GUESSES tries with nobody
 *   bird-linkd host CODE DIR     be found, take one guest who knows the code
 *   bird-linkd guest CODE DIR    find that host, listen for our own game
 *
 * DIR, in RAM, gets one file per thing that happened: locked, up, refused,
 * none, ready-netplay, ready-cable. "linked" goes again when the guest is lost
 * before its game came: the host then waits for it as before.
 */
#define _GNU_SOURCE
#include "bird-mgmt.h"
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/genetlink.h>
#include <linux/netlink.h>
#include <linux/nl80211.h>
#include <net/if.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define GUESSES 5
#define CHUNK 600              /* under L2CAP's default 672 bytes */
#define PSM 0x1003
#define GAMES 2                /* RetroArch netplay, Gambatte's cable */

/* The kernel's own layouts: no BlueZ headers in the build. */
#define BLUETOOTH 31
#define HCIGETDEVINFO _IOR('H', 211, int)
struct l2 {
    uint16_t family, psm;
    uint8_t address[6];
    uint16_t cid;
    uint8_t type;
};

static const char *const game_name[GAMES] = {"netplay", "cable"};
static int ports[GAMES] = {55435, 56400};
static const char *folder, *test_path; /* a Unix socket stands in for the radio in tests */
static int adapter; /* hci0; tests with two adapters in one machine say otherwise */
static volatile sig_atomic_t ended;

/* Again every second: the first may come just before a wait without an end. */
static void end(int signal) { (void)signal; ended = 1; alarm(1); }

static int64_t now_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void note(const char *name)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/%s", folder, name);
    int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
    if (fd >= 0)
        close(fd);
}

static void unnote(const char *name)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/%s", folder, name);
    unlink(path);
}

static void read_ports(const char *name)
{
    const char *value = getenv(name);
    if (value)
        sscanf(value, "%d,%d", &ports[0], &ports[1]);
}

/* Found by others under our name, or back to how it was. 0 once it shows. */
static int visible(int on)
{
    static struct mgmt_info before;
    static int named;
    if (test_path)
        return 0;
    int status;
    if (on) {
        /* The name to put back afterwards, once the adapter can say it. */
        for (int tries = 0; !named && !ended && tries < 50; tries++, usleep(100000))
            named = !mgmt_info(adapter, &before) && (before.settings & MGMT_POWERED);
        status = mgmt_show(adapter, BIRD_LINK_NAME);
    } else {
        alarm(0);
        status = mgmt_visible(adapter, 0);
        if (named && strncmp(before.name, BIRD_LINK_NAME, MGMT_NAME))
            mgmt_name(adapter, before.name, before.short_name);
    }
    if (status)
        fprintf(stderr, "bird link visible=%d status=%d\n", on, status);
    return status;
}

/* The chosen adapter's own address: sockets bound to it use that radio. */
static void own_address(uint8_t *address)
{
    /* struct hci_dev_info: id, name, address. Left empty: any adapter. */
    uint8_t info[256] = {(uint8_t)adapter};
    int hci = socket(BLUETOOTH, SOCK_RAW | SOCK_CLOEXEC, 1);
    if (hci >= 0 && !ioctl(hci, HCIGETDEVINFO, info))
        memcpy(address, info + 10, 6);
    if (hci >= 0)
        close(hci);
}

static int radio_socket(void)
{
    return socket(test_path ? AF_UNIX : BLUETOOTH, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
}

static int radio_listen(void)
{
    int fd = radio_socket();
    int failed;
    if (test_path) {
        struct sockaddr_un here = {.sun_family = AF_UNIX};
        snprintf(here.sun_path, sizeof(here.sun_path), "%s", test_path);
        unlink(test_path);
        failed = bind(fd, (struct sockaddr *)&here, sizeof(here));
    } else {
        struct l2 here = {.family = BLUETOOTH, .psm = PSM};
        own_address(here.address);
        failed = bind(fd, (struct sockaddr *)&here, sizeof(here));
    }
    return fd < 0 || failed || listen(fd, 1) ? -1 : fd;
}

static int radio_connect(const uint8_t *address)
{
    int fd = radio_socket();
    if (fd < 0)
        return -1;
    fcntl(fd, F_SETFL, O_NONBLOCK);
    int failed;
    if (test_path) {
        struct sockaddr_un there = {.sun_family = AF_UNIX};
        snprintf(there.sun_path, sizeof(there.sun_path), address ? "%s.%d" : "%s", test_path, address ? address[0] : 0);
        failed = connect(fd, (struct sockaddr *)&there, sizeof(there));
    } else {
        struct l2 here = {.family = BLUETOOTH}, there = {.family = BLUETOOTH, .psm = PSM};
        own_address(here.address);
        bind(fd, (struct sockaddr *)&here, sizeof(here));
        memcpy(there.address, address, 6);
        failed = connect(fd, (struct sockaddr *)&there, sizeof(there));
    }
    int error = failed ? errno : 0;
    if (error == EINPROGRESS) {
        struct pollfd out = {.fd = fd, .events = POLLOUT};
        socklen_t length = sizeof(error);
        if (poll(&out, 1, 6000) != 1)
            error = ETIMEDOUT;
        else if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &length))
            error = errno;
        failed = error != 0;
    }
    if (failed) {
        if (!test_path)
            fprintf(stderr, "bird link knock errno=%d\n", error);
        close(fd);
        return -1;
    }
    return fd;
}

/* One message within the time, or nothing. */
static ssize_t hear(int fd, uint8_t *data, size_t size, int limit)
{
    struct pollfd in = {.fd = fd, .events = POLLIN};
    return poll(&in, 1, limit) == 1 ? recv(fd, data, size, MSG_DONTWAIT) : -1;
}

/* Whether our own game listens, without taking its one connection. */
static int listening(int port)
{
    static const char *const tables[] = {"/proc/net/tcp", "/proc/net/tcp6"};
    for (int t = 0; t < 2; t++) {
        FILE *file = fopen(tables[t], "re");
        char line[256];
        while (file && fgets(line, sizeof(line), file)) {
            unsigned local, state;
            if (sscanf(line, " %*d: %*[0-9A-F]:%x %*[0-9A-F]:%*x %x", &local, &state) == 2 &&
                local == (unsigned)port && state == 10) {
                fclose(file);
                return 1;
            }
        }
        if (file)
            fclose(file);
    }
    return 0;
}

static struct sockaddr_in loopback(int port)
{
    struct sockaddr_in address = {.sin_family = AF_INET, .sin_port = htons((uint16_t)port)};
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    return address;
}

static int game_connect(int port)
{
    int fd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0), one = 1;
    struct sockaddr_in there = loopback(port);
    if (fd >= 0 && !connect(fd, (struct sockaddr *)&there, sizeof(there))) {
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
        return fd;
    }
    if (fd >= 0)
        close(fd);
    return -1;
}

/* Carries until the radio link ends. The guest has listeners, the host none.
 * A game may leave and connect again: Gambatte does after two silent seconds.
 * What the other side sent before it heard of that belongs to the old
 * connection. One such byte would put every later one a place too late, in a
 * trade too, so the guest numbers its 'O's and drops all until the host has
 * answered the last one.
 * One message waits in each direction at most, so neither can hold up the other.
 * Returns whether the games ever met. */
static int carry(int radio, const int *listeners)
{
    int game = -1, answered = 1, met = 0;
    uint8_t number = 0, out[CHUNK + 1], in[CHUNK + 1];
    ssize_t out_size = 0, in_size = 0, in_done = 0;
    int64_t asked = 0;
    while (!ended) {
        /* The guest asks until its game is here: has yours started? */
        if (listeners && game < 0 && now_ms() - asked >= 300) {
            for (uint8_t i = 0; i < GAMES; i++) {
                uint8_t ask[2] = {'W', i};
                send(radio, ask, 2, MSG_DONTWAIT | MSG_NOSIGNAL);
            }
            asked = now_ms();
        }
        struct pollfd files[2 + GAMES] = {
            {.fd = radio, .events = (short)((in_size ? 0 : POLLIN) | (out_size ? POLLOUT : 0))},
            {.fd = game, .events = (short)((out_size ? 0 : POLLIN) | (in_size ? POLLOUT : 0))},
            {.fd = listeners && game < 0 ? listeners[0] : -1, .events = POLLIN},
            {.fd = listeners && game < 0 ? listeners[1] : -1, .events = POLLIN},
        };
        if (poll(files, 2 + GAMES, listeners && game < 0 ? 300 : -1) < 0)
            continue;
        for (uint8_t i = 0; i < GAMES && game < 0; i++)
            if (files[2 + i].revents & POLLIN) {
                int one = 1;
                game = accept(listeners[i], NULL, NULL);
                setsockopt(game, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
                out[0] = 'O', out[1] = i, out[2] = ++number, out_size = 3, answered = 0;
            }
        if (files[0].revents & (POLLIN | POLLHUP | POLLERR) && !in_size) {
            ssize_t n = recv(radio, in, sizeof(in), MSG_DONTWAIT);
            if (n == 0 || (n < 0 && errno != EAGAIN && errno != EINTR))
                break;
            if (n >= 2 && in[0] == 'D') {
                if (game >= 0 && answered)
                    in_size = n, in_done = 1;
            } else if (n == 2 && in[0] == 'W' && !listeners && in[1] < GAMES) {
                if (listening(ports[in[1]])) {
                    uint8_t ready[2] = {'R', in[1]};
                    send(radio, ready, 2, MSG_DONTWAIT | MSG_NOSIGNAL);
                }
            } else if (n == 2 && in[0] == 'R' && listeners && in[1] < GAMES) {
                char name[16];
                snprintf(name, sizeof(name), "ready-%s", game_name[in[1]]);
                note(name);
            } else if (n == 3 && in[0] == 'O' && !listeners && in[1] < GAMES) {
                if (game >= 0)
                    close(game);
                game = game_connect(ports[in[1]]);
                met |= game >= 0;
                out[0] = 'O', out[1] = game < 0 ? GAMES : in[1], out[2] = in[2], out_size = 3;
            } else if (n == 3 && in[0] == 'O' && listeners && game >= 0 && in[2] == number) {
                answered = 1;
                if (in[1] >= GAMES) {
                    close(game);
                    game = -1, out_size = 0;
                }
            } else if (n == 1 && in[0] == 'X' && game >= 0 && answered) {
                close(game);
                game = -1, out_size = 0;
            }
        }
        if (game >= 0 && in_size && files[1].revents & (POLLOUT | POLLERR)) {
            ssize_t n = send(game, in + in_done, (size_t)(in_size - in_done), MSG_DONTWAIT | MSG_NOSIGNAL);
            if (n > 0 && (in_done += n) == in_size)
                in_size = 0;
        }
        if (game >= 0 && !out_size && files[1].revents & (POLLIN | POLLHUP | POLLERR)) {
            ssize_t n = recv(game, out + 1, CHUNK, MSG_DONTWAIT);
            if (n > 0) {
                out[0] = 'D', out_size = n + 1;
            } else if (n == 0 || (errno != EAGAIN && errno != EINTR)) {
                close(game);
                game = -1, in_size = 0;
                out[0] = 'X', out_size = 1;
            }
        }
        if (out_size && send(radio, out, (size_t)out_size, MSG_DONTWAIT | MSG_NOSIGNAL) == out_size)
            out_size = 0;
        if (game < 0)
            in_size = 0;
    }
    if (game >= 0)
        close(game);
    return met;
}

/* nl80211, by hand. In tests a Unix socket stands in for the kernel. */
static const char *guard_test;
static int family = 0x20;
static unsigned device_index = 1;

static const struct nlattr *attribute(const void *data, size_t length, int type)
{
    const uint8_t *at = data;
    while (length >= NLA_HDRLEN) {
        const struct nlattr *a = (const void *)at;
        if (a->nla_len < NLA_HDRLEN || a->nla_len > length)
            break;
        if ((a->nla_type & NLA_TYPE_MASK) == type)
            return a;
        size_t step = NLA_ALIGN(a->nla_len);
        if (step >= length)
            break;
        at += step, length -= step;
    }
    return NULL;
}

#define VALUE(a) ((const uint8_t *)(a) + NLA_HDRLEN)
#define SIZE(a) ((size_t)(a)->nla_len - NLA_HDRLEN)

static int ask_kernel(int fd, int type, int flags, int command, int what, const void *data, size_t size)
{
    struct {
        struct nlmsghdr header;
        struct genlmsghdr general;
        uint8_t attributes[64];
    } message = {.header = {.nlmsg_type = (uint16_t)type, .nlmsg_flags = (uint16_t)(NLM_F_REQUEST | flags)},
                 .general = {.cmd = (uint8_t)command, .version = 1}};
    struct nlattr *a = (void *)message.attributes;
    a->nla_type = (uint16_t)what;
    a->nla_len = (uint16_t)(NLA_HDRLEN + size);
    memcpy(message.attributes + NLA_HDRLEN, data, size);
    message.header.nlmsg_len = (uint32_t)(NLMSG_HDRLEN + GENL_HDRLEN + NLA_ALIGN(a->nla_len));
    return send(fd, &message, message.header.nlmsg_len, 0) < 0;
}

/* The attributes of a general netlink message, or NULL. */
static const uint8_t *payload(const struct nlmsghdr *h, int type, int *command, size_t *length)
{
    if (h->nlmsg_type != type || h->nlmsg_len < NLMSG_HDRLEN + GENL_HDRLEN)
        return NULL;
    const struct genlmsghdr *g = NLMSG_DATA(h);
    *command = g->cmd;
    *length = h->nlmsg_len - NLMSG_HDRLEN - GENL_HDRLEN;
    return (const uint8_t *)g + GENL_HDRLEN;
}

static uint8_t netlink[16384] __attribute__((aligned(8)));

/* The family's number, and its "mlme" events joined. */
static int subscribe(int fd)
{
    if (ask_kernel(fd, GENL_ID_CTRL, 0, CTRL_CMD_GETFAMILY, CTRL_ATTR_FAMILY_NAME, "nl80211", 8))
        return 1;
    ssize_t n = recv(fd, netlink, sizeof(netlink), 0);
    int command, group = 0;
    size_t length;
    const uint8_t *data = n > 0 && NLMSG_OK((struct nlmsghdr *)netlink, (size_t)n)
                              ? payload((void *)netlink, GENL_ID_CTRL, &command, &length)
                              : NULL;
    if (!data)
        return 1;
    const struct nlattr *id = attribute(data, length, CTRL_ATTR_FAMILY_ID),
                        *groups = attribute(data, length, CTRL_ATTR_MCAST_GROUPS);
    if (!id || !groups)
        return 1;
    memcpy(&family, VALUE(id), 2);
    for (size_t at = 0; at + NLA_HDRLEN <= SIZE(groups);) {
        const struct nlattr *one = (const void *)(VALUE(groups) + at);
        if (one->nla_len < NLA_HDRLEN || at + one->nla_len > SIZE(groups))
            break;
        const struct nlattr *name = attribute(VALUE(one), SIZE(one), CTRL_ATTR_MCAST_GRP_NAME),
                            *number = attribute(VALUE(one), SIZE(one), CTRL_ATTR_MCAST_GRP_ID);
        if (name && number && SIZE(name) == 5 && !memcmp(VALUE(name), "mlme", 5))
            memcpy(&group, VALUE(number), 4);
        at += NLA_ALIGN(one->nla_len);
    }
    return !group || setsockopt(fd, SOL_NETLINK, NETLINK_ADD_MEMBERSHIP, &group, sizeof(group));
}

/* Whether any station finished its handshake. */
static int someone_in(int fd)
{
    uint32_t index = device_index;
    if (ask_kernel(fd, family, NLM_F_DUMP, NL80211_CMD_GET_STATION, NL80211_ATTR_IFINDEX, &index, 4))
        return 0;
    struct pollfd in = {.fd = fd, .events = POLLIN};
    int found = 0;
    while (poll(&in, 1, 1000) == 1) {
        ssize_t n = recv(fd, netlink, sizeof(netlink), 0);
        if (n <= 0)
            break;
        unsigned left = (unsigned)n;
        for (struct nlmsghdr *h = (void *)netlink; NLMSG_OK(h, left); h = NLMSG_NEXT(h, left)) {
            if (h->nlmsg_type == NLMSG_DONE || h->nlmsg_type == NLMSG_ERROR)
                return found;
            int command;
            size_t length;
            const uint8_t *data = payload(h, family, &command, &length);
            const struct nlattr *info = data ? attribute(data, length, NL80211_ATTR_STA_INFO) : NULL;
            const struct nlattr *flags = info ? attribute(VALUE(info), SIZE(info), NL80211_STA_INFO_STA_FLAGS)
                                              : NULL;
            struct nl80211_sta_flag_update update;
            if (flags && SIZE(flags) >= sizeof(update)) {
                memcpy(&update, VALUE(flags), sizeof(update));
                found |= (update.set >> NL80211_STA_FLAG_AUTHORIZED) & 1;
            }
        }
    }
    return found;
}

/* Sleeps on the kernel's events, so it costs a running game nothing. */
static int guard(const char *device)
{
    int fd;
    if (guard_test) {
        struct sockaddr_un there = {.sun_family = AF_UNIX};
        snprintf(there.sun_path, sizeof(there.sun_path), "%s", guard_test);
        fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
        if (fd < 0 || connect(fd, (struct sockaddr *)&there, sizeof(there)))
            return 1;
    } else {
        fd = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_GENERIC);
        device_index = if_nametoindex(device);
        if (fd < 0 || !device_index || subscribe(fd)) {
            perror("nl80211");
            return 1;
        }
    }
    note("guarding");
    int tries = 0;
    while (tries < GUESSES && !ended) {
        ssize_t n = recv(fd, netlink, sizeof(netlink), 0);
        if (n <= 0)
            return 1;
        unsigned left = (unsigned)n;
        for (struct nlmsghdr *h = (void *)netlink; NLMSG_OK(h, left); h = NLMSG_NEXT(h, left)) {
            int command;
            size_t length;
            const uint8_t *data = payload(h, family, &command, &length);
            if (!data || command != NL80211_CMD_NEW_STATION)
                continue;
            const struct nlattr *index = attribute(data, length, NL80211_ATTR_IFINDEX);
            tries += index && SIZE(index) == 4 && !memcmp(VALUE(index), &device_index, 4);
        }
    }
    /* The last may be the right one, still shaking hands. */
    const char *grace = getenv("BIRD_LINK_GRACE");
    sleep(grace ? (unsigned)atoi(grace) : 3);
    if (someone_in(fd))
        return 0;
    note("locked");
    return 3;
}

static int host(const char *code)
{
    int server = radio_listen(), wrong = 0;
    if (server < 0) {
        perror("bluetooth");
        note("none");
        return 1;
    }
    if (visible(1)) {
        visible(0);
        close(server);
        note("none");
        return 1;
    }
    note("up");
    while (!ended && wrong < GUESSES) {
        struct pollfd in = {.fd = server, .events = POLLIN};
        if (poll(&in, 1, -1) != 1)
            continue;
        int guest = accept(server, NULL, NULL);
        uint8_t said[16];
        ssize_t n = guest < 0 ? -1 : hear(guest, said, sizeof(said), 3000);
        int right = n == 5 && said[0] == 'C' && !memcmp(said + 1, code, 4);
        if (n > 0)
            send(guest, right ? "Y" : "N", 1, MSG_NOSIGNAL);
        /* The other side must say it heard us: else one player would see a
         * link that the other does not have. */
        if (right && hear(guest, said, sizeof(said), 3000) == 1 && said[0] == 'K') {
            note("linked");
            /* One guest: nobody else gets in while it plays. */
            visible(0);
            close(server);
            server = -1;
            int met = carry(guest, NULL);
            close(guest);
            if (met || ended)
                break;
            /* Lost before its game came. The code still stands on the screen,
             * and perhaps the host's game runs already: let it come again. */
            unnote("linked");
            if ((server = radio_listen()) < 0 || visible(1)) {
                note("locked");
                break;
            }
            continue;
        }
        wrong += n > 0 && !right;
        if (guest >= 0)
            close(guest);
    }
    if (wrong >= GUESSES)
        note("locked");
    visible(0);
    if (server >= 0)
        close(server);
    return 0;
}

/* 1: in. 0: not the host. -1: the host, and the wrong code. */
static int knock(const uint8_t *address, const char *code, int *radio)
{
    int fd = radio_connect(address);
    if (fd < 0)
        return 0;
    uint8_t ask[5] = {'C'}, answer = 0;
    memcpy(ask + 1, code, 4);
    if (send(fd, ask, 5, MSG_NOSIGNAL) == 5 && hear(fd, &answer, 1, 5000) == 1 && answer == 'Y' &&
        send(fd, "K", 1, MSG_NOSIGNAL) == 1) {
        *radio = fd;
        return 1;
    }
    close(fd);
    return answer == 'N' ? -1 : 0;
}

/* "bird-bluetooth scan 12", read line by line. It cannot outlive 25 s. BlueZ
 * shares the time between two kinds of radio; 8 s missed the host. */
static FILE *search(const char *program, pid_t *child)
{
    int pipes[2];
    if (pipe2(pipes, O_CLOEXEC))
        return NULL;
    if (!(*child = fork())) {
        dup2(pipes[1], 1);
        alarm(25);
        execl(program, program, "scan", "12", (char *)NULL);
        _exit(127);
    }
    close(pipes[1]);
    FILE *out = *child > 0 ? fdopen(pipes[0], "r") : NULL;
    if (!out)
        close(pipes[0]);
    return out;
}

/* "address, kind, state, name" per line. Only a hosting birdOS handheld is
 * knocked at: a stranger costs seconds, and it is theirs. */
static int hosting(const char *line, uint8_t *address)
{
    unsigned v[6];
    const char *name = line;
    for (int tabs = 0; tabs < 3 && name; tabs++)
        name = (name = strchr(name, '\t')) ? name + 1 : NULL;
    if (!name || strncmp(name, BIRD_LINK_NAME, strlen(BIRD_LINK_NAME)) ||
        sscanf(line, "%x:%x:%x:%x:%x:%x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6)
        return 0;
    for (int i = 0; i < 6; i++)
        address[i] = (uint8_t)v[5 - i];
    return 1;
}

/* Asks the air who is there, through BlueZ as pairing does, and knocks at a
 * hosting one as soon as it is heard: the search takes 12 s, the knock under
 * one. One that does not answer then is tried again once the air is quiet.
 * One with another code may be of two other players: it is not asked twice, and
 * the search goes on to its end before the code is called wrong.
 * The kernel's own inquiry call hung for minutes beside the daemon. */
static int find(const char *code, int *radio)
{
    const char *program = getenv("BIRD_BLUETOOTH_PROGRAM");
    if (test_path && !program)
        return knock(NULL, code, radio);
    for (int round = 0; round < 3 && !ended; round++) {
        static uint8_t found[64][6], no[64];
        int count = 0, result = 0, refused = 0;
        char line[512];
        pid_t child = 0;  /* Set whenever there is a stream; the SDK's compiler can't tell. */
        FILE *scan = search(program ? program : "/usr/bin/bird-bluetooth", &child);
        while (result != 1 && !ended && scan && fgets(line, sizeof(line), scan))
            if (count < 64 && hosting(line, found[count])) {
                int known = 0;
                for (int i = 0; i < count; i++)
                    known |= !memcmp(found[i], found[count], 6);
                if (known)
                    continue;
                result = knock(found[count], code, radio);
                no[count++] = result < 0;
                refused |= result < 0;
            }
        if (scan) {
            if (result == 1 || ended)
                kill(child, SIGTERM);
            fclose(scan);
            waitpid(child, NULL, 0);
        }
        fprintf(stderr, "bird link heard=%d\n", count);
        for (int i = 0; i < count && result != 1 && !ended; i++)
            if (!no[i] && (result = knock(found[i], code, radio)) < 0)
                refused = 1;
        if (result == 1 || refused)
            return result == 1 ? 1 : -1;
    }
    return 0;
}

static int guest(const char *code)
{
    int listeners[GAMES], one = 1;
    for (int i = 0; i < GAMES; i++) {
        listeners[i] = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
        struct sockaddr_in here = loopback(ports[i]);
        setsockopt(listeners[i], SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
        if (bind(listeners[i], (struct sockaddr *)&here, sizeof(here)) || listen(listeners[i], 1)) {
            perror("listen");
            note("none");
            return 1;
        }
    }
    int radio = -1, result = find(code, &radio);
    if (result != 1) {
        note(result ? "refused" : "none");
        return 1;
    }
    note("up");
    carry(radio, listeners);
    close(radio);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 4 || (strcmp(argv[1], "guard") && strlen(argv[2]) != 4)) {
        fputs("usage: bird-linkd guard DEVICE DIR | host|guest CODE DIR\n", stderr);
        return 2;
    }
    folder = argv[3];
    if (getenv("BIRD_BT_DEVICE"))
        adapter = atoi(getenv("BIRD_BT_DEVICE"));
    if (!strcmp(argv[1], "guard")) {
        guard_test = getenv("BIRD_GUARD_UNIX");
        return guard(argv[2]);
    }
    test_path = getenv("BIRD_BTLINK_UNIX");
    struct sigaction stop = {.sa_handler = end};
    sigaction(SIGTERM, &stop, NULL);
    sigaction(SIGINT, &stop, NULL);
    sigaction(SIGALRM, &stop, NULL);
    if (!strcmp(argv[1], "host")) {
        read_ports("BIRD_BTLINK_GAME");
        return host(argv[2]);
    }
    if (!strcmp(argv[1], "guest")) {
        read_ports("BIRD_BTLINK_LOCAL");
        return guest(argv[2]);
    }
    return 2;
}
