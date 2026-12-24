/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Round trip between two handhelds, over Wi-Fi (UDP) and over Bluetooth
 * (L2CAP, which needs no kernel option or pairing of its own). One small packet
 * each frame, as a linked game would send. A measuring tool: it is in no build.
 *
 *   bird-linkprobe serve udp|bt
 *   bird-linkprobe scan            who answers a Bluetooth search
 *   bird-linkprobe ping udp 10.42.42.1 [PACKETS]
 *   bird-linkprobe ping bt AA:BB:CC:DD:EE:FF [PACKETS]
 */
#include <arpa/inet.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#define BYTES 64
#define FRAME_US 16667
#define PORT 55439
#define PSM 0x1001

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

static int64_t now_us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

static int fail(const char *what)
{
    perror(what);
    return 1;
}

static void own_address(int fd)
{
    /* struct hci_dev_info: id, name, address, flags. */
    uint8_t info[256] = {0};
    if (ioctl(fd, _IOR('H', 211, int), info)) {
        perror("adapter");
        return;
    }
    uint32_t flags;
    memcpy(&flags, info + 16, sizeof(flags));
    printf("this handheld: %02X:%02X:%02X:%02X:%02X:%02X up=%u page_scan=%u inquiry_scan=%u\n", info[15],
           info[14], info[13], info[12], info[11], info[10], flags & 1, flags >> 3 & 1, flags >> 4 & 1);
}

/* A powered adapter need not answer anyone: the first run on A and C got
 * "Host is down" seven times. Say so to the controller, then show its state. */
static void visible(void)
{
    int hci = socket(BLUETOOTH, SOCK_RAW, 1);
    if (hci < 0) {
        perror("hci");
        return;
    }
    struct { uint16_t device; uint32_t scan; } request = {0, 3};
    if (ioctl(hci, HCISETSCAN, &request))
        perror("scan");
    usleep(200000);
    own_address(hci);
    close(hci);
}

static int search(void)
{
    static struct {
        uint16_t device, flags;
        uint8_t lap[3], length, most;
        uint8_t found[64][14];
    } ask = {0, 1, {0x33, 0x8b, 0x9e}, 8, 64, {{0}}};
    int hci = socket(BLUETOOTH, SOCK_RAW, 1);
    if (hci < 0 || ioctl(hci, HCIINQUIRY, &ask))
        return fail("search");
    printf("found %d\n", ask.most);
    for (int i = 0; i < ask.most && i < 64; i++) {
        const uint8_t *a = ask.found[i];
        printf("%02X:%02X:%02X:%02X:%02X:%02X\n", a[5], a[4], a[3], a[2], a[1], a[0]);
    }
    close(hci);
    return 0;
}

static int serve(int bt)
{
    int fd;
    if (bt) {
        fd = socket(BLUETOOTH, SOCK_SEQPACKET, 0);
        struct l2 here = {.family = BLUETOOTH, .psm = PSM};
        if (fd < 0 || bind(fd, (struct sockaddr *)&here, sizeof(here)) || listen(fd, 1))
            return fail("bluetooth");
        visible();
    } else {
        fd = socket(AF_INET, SOCK_DGRAM, 0);
        struct sockaddr_in here = {.sin_family = AF_INET, .sin_port = htons(PORT)};
        if (fd < 0 || bind(fd, (struct sockaddr *)&here, sizeof(here)))
            return fail("udp");
    }
    puts("serving, Ctrl-C to stop");
    fflush(stdout);
    for (;;) {
        char packet[BYTES];
        struct sockaddr_in from;
        socklen_t length = sizeof(from);
        int peer = bt ? accept(fd, NULL, NULL) : fd;
        if (peer < 0)
            return fail("accept");
        for (;;) {
            ssize_t n = recvfrom(peer, packet, sizeof(packet), 0, bt ? NULL : (struct sockaddr *)&from,
                                 bt ? NULL : &length);
            if (n <= 0)
                break;
            sendto(peer, packet, (size_t)n, 0, bt ? NULL : (struct sockaddr *)&from, bt ? 0 : length);
        }
        if (bt)
            close(peer);
    }
}

static int open_to(int bt, const char *address)
{
    if (bt) {
        struct l2 there = {.family = BLUETOOTH, .psm = PSM};
        unsigned v[6];
        if (sscanf(address, "%x:%x:%x:%x:%x:%x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6)
            return -1;
        for (int i = 0; i < 6; i++)
            there.address[i] = (uint8_t)v[5 - i];
        int fd = socket(BLUETOOTH, SOCK_SEQPACKET, 0);
        return fd < 0 || connect(fd, (struct sockaddr *)&there, sizeof(there)) ? -1 : fd;
    }
    struct sockaddr_in there = {.sin_family = AF_INET, .sin_port = htons(PORT)};
    if (inet_pton(AF_INET, address, &there.sin_addr) != 1)
        return -1;
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    return fd < 0 || connect(fd, (struct sockaddr *)&there, sizeof(there)) ? -1 : fd;
}

static int by_value(const void *a, const void *b)
{
    int32_t x = *(const int32_t *)a, y = *(const int32_t *)b;
    return (x > y) - (x < y);
}

static int ping(int bt, const char *address, int count)
{
    int fd = open_to(bt, address);
    if (fd < 0)
        return fail("connect");
    int64_t *sent = calloc((size_t)count, sizeof(*sent));
    int32_t *took = calloc((size_t)count, sizeof(*took));
    if (!sent || !took)
        return fail("memory");
    int next = 0, back = 0;
    int64_t at = now_us(), end = at + (int64_t)count * FRAME_US + 1000000;
    while (now_us() < end && back < count) {
        if (next < count && now_us() >= at) {
            char packet[BYTES] = {0};
            memcpy(packet, &next, sizeof(next));
            sent[next++] = now_us();
            send(fd, packet, sizeof(packet), MSG_DONTWAIT);
            at += FRAME_US;
        }
        int64_t wait = (next < count ? at : end) - now_us();
        struct pollfd in = {.fd = fd, .events = POLLIN};
        if (poll(&in, 1, wait > 0 ? (int)((wait + 999) / 1000) : 0) <= 0)
            continue;
        char packet[BYTES];
        int number;
        if (recv(fd, packet, sizeof(packet), MSG_DONTWAIT) != BYTES) {
            usleep(1000);
            continue;
        }
        memcpy(&number, packet, sizeof(number));
        if (number >= 0 && number < next)
            took[back++] = (int32_t)(now_us() - sent[number]);
    }
    if (!back) {
        printf("%s sent=%d answered=0\n", bt ? "bluetooth" : "wifi", next);
        return 1;
    }
    qsort(took, (size_t)back, sizeof(*took), by_value);
    int late = 0;
    for (int i = 0; i < back; i++)
        late += took[i] > 2 * FRAME_US;
    printf("%s sent=%d answered=%d p50=%.1f p95=%.1f p99=%.1f max=%.1f ms over_two_frames=%d\n",
           bt ? "bluetooth" : "wifi", next, back, took[back / 2] / 1000.0, took[back * 95 / 100] / 1000.0,
           took[back * 99 / 100] / 1000.0, took[back - 1] / 1000.0, late);
    return 0;
}

int main(int argc, char **argv)
{
    int bt = argc > 2 && !strcmp(argv[2], "bt");
    if (argc == 2 && !strcmp(argv[1], "scan"))
        return search();
    if (argc == 3 && !strcmp(argv[1], "serve") && (bt || !strcmp(argv[2], "udp")))
        return serve(bt);
    if ((argc == 4 || argc == 5) && !strcmp(argv[1], "ping") && (bt || !strcmp(argv[2], "udp"))) {
        int count = argc == 5 ? atoi(argv[4]) : 1800;  /* half a minute */
        if (count > 0 && count <= 360000)
            return ping(bt, argv[3], count);
    }
    fputs("usage: bird-linkprobe serve udp|bt | scan | ping udp|bt ADDRESS [PACKETS]\n", stderr);
    return 2;
}
