/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Play > Together over Bluetooth (docs/NETPLAY.md). The games talk TCP as they
 * do over Wi-Fi: the guest's game connects to this handheld, this relay carries
 * the bytes over one L2CAP channel, and the host's relay connects to the host's
 * game. No kernel option, pairing or network stack. Started and ended by
 * bird-link; nothing of it runs otherwise.
 *
 *   bird-btlink host CODE DIR     be found, take one guest who knows the code
 *   bird-btlink guest CODE DIR    find that host, listen for our own game
 *
 * DIR, in RAM, gets one file per thing that happened: locked, up, refused,
 * none, ready-netplay, ready-cable.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define GUESSES 5
#define CHUNK 600              /* under L2CAP's default 672 bytes */
#define PSM 0x1003
#define GAMES 2                /* RetroArch netplay, Gambatte's cable */

/* The kernel's own layouts: no BlueZ headers in the build. */
#define BLUETOOTH 31
#define HCISETSCAN _IOW('H', 221, int)
#define HCIINQUIRY _IOR('H', 240, int)
struct l2 {
    uint16_t family, psm;
    uint8_t address[6];
    uint16_t cid;
    uint8_t type;
};

static const char *const game_name[GAMES] = {"netplay", "cable"};
static int ports[GAMES] = {55435, 56400};
static const char *folder, *test_path; /* a Unix socket stands in for the radio in tests */
static volatile sig_atomic_t ended;

static void end(int signal) { (void)signal; ended = 1; }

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

static void read_ports(const char *name)
{
    const char *value = getenv(name);
    if (value)
        sscanf(value, "%d,%d", &ports[0], &ports[1]);
}

/* Found by others, or only reachable by those who know our address. */
static void visible(int on)
{
    int hci = test_path ? -1 : socket(BLUETOOTH, SOCK_RAW | SOCK_CLOEXEC, 1);
    if (hci < 0)
        return;
    struct { uint16_t device; uint32_t scan; } request = {0, on ? 3u : 2u};
    if (ioctl(hci, HCISETSCAN, &request))
        perror("scan");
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
        snprintf(there.sun_path, sizeof(there.sun_path), "%s", test_path);
        failed = connect(fd, (struct sockaddr *)&there, sizeof(there));
    } else {
        struct l2 there = {.family = BLUETOOTH, .psm = PSM};
        memcpy(there.address, address, 6);
        failed = connect(fd, (struct sockaddr *)&there, sizeof(there));
    }
    if (failed && errno == EINPROGRESS) {
        struct pollfd out = {.fd = fd, .events = POLLOUT};
        int error = 1;
        socklen_t length = sizeof(error);
        failed = poll(&out, 1, 6000) != 1 || getsockopt(fd, SOL_SOCKET, SO_ERROR, &error, &length) || error;
    }
    if (failed) {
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
 * One message waits in each direction at most, so neither can hold up the other. */
static void carry(int radio, const int *listeners)
{
    int game = -1;
    uint8_t out[CHUNK + 1], in[CHUNK + 1];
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
                out[0] = 'O', out[1] = i, out_size = 2;
            }
        if (files[0].revents & (POLLIN | POLLHUP | POLLERR) && !in_size) {
            ssize_t n = recv(radio, in, sizeof(in), MSG_DONTWAIT);
            if (n == 0 || (n < 0 && errno != EAGAIN && errno != EINTR))
                break;
            if (n >= 2 && in[0] == 'D') {
                if (game >= 0)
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
            } else if (n == 2 && in[0] == 'O' && !listeners && in[1] < GAMES) {
                if (game >= 0)
                    close(game);
                if ((game = game_connect(ports[in[1]])) < 0)
                    out[0] = 'X', out_size = 1;
                else
                    out_size = 0;
            } else if (n == 1 && in[0] == 'X' && game >= 0) {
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
}

static int host(const char *code)
{
    int server = radio_listen(), wrong = 0;
    if (server < 0) {
        perror("bluetooth");
        return 1;
    }
    visible(1);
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
        if (right) {
            /* One guest: nobody else gets in while it plays. */
            visible(0);
            close(server);
            server = -1;
            carry(guest, NULL);
            close(guest);
            break;
        }
        wrong += n > 0;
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
    if (send(fd, ask, 5, MSG_NOSIGNAL) == 5 && hear(fd, &answer, 1, 5000) == 1 && answer == 'Y') {
        *radio = fd;
        return 1;
    }
    close(fd);
    return answer == 'N' ? -1 : 0;
}

/* Asks the air who is there and knocks at each. */
static int find(const char *code, int *radio)
{
    if (test_path)
        return knock(NULL, code, radio);
    int hci = socket(BLUETOOTH, SOCK_RAW | SOCK_CLOEXEC, 1);
    if (hci < 0)
        return 0;
    for (int round = 0; round < 4 && !ended; round++) {
        /* struct hci_inquiry_req, then 14 bytes for each that answered. */
        static struct {
            uint16_t device, flags;
            uint8_t lap[3], length, most;
            uint8_t found[64][14];
        } ask;
        ask.device = 0;
        ask.flags = 1;
        ask.lap[0] = 0x33, ask.lap[1] = 0x8b, ask.lap[2] = 0x9e;
        ask.length = 4; /* 5 s */
        ask.most = 64;
        if (ioctl(hci, HCIINQUIRY, &ask)) {
            perror("inquiry");
            continue;
        }
        for (int i = 0; i < ask.most && i < 64 && !ended; i++) {
            int result = knock(ask.found[i], code, radio);
            if (result) {
                close(hci);
                return result;
            }
        }
    }
    close(hci);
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
    if (argc != 4 || strlen(argv[2]) != 4) {
        fputs("usage: bird-btlink host|guest CODE DIR\n", stderr);
        return 2;
    }
    folder = argv[3];
    test_path = getenv("BIRD_BTLINK_UNIX");
    struct sigaction stop = {.sa_handler = end};
    sigaction(SIGTERM, &stop, NULL);
    sigaction(SIGINT, &stop, NULL);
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
