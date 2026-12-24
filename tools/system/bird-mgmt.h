/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Being found over Bluetooth, asked of the kernel's management socket, the one
 * BlueZ's daemon itself uses, so the daemon learns of it and keeps it. Setting
 * the scan mode behind its back (HCISETSCAN) did nothing on A. */
#include <poll.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define MGMT_SET_DISCOVERABLE 6
#define MGMT_SET_CONNECTABLE 7

/* One command for one adapter. 0, or the kernel's status, or -1. */
static int mgmt_set(int adapter, uint16_t command, const void *value, uint16_t size)
{
    struct { uint16_t family, device, channel; } control = {31, 0xffff, 3};
    int fd = socket(31, SOCK_RAW | SOCK_CLOEXEC, 1), status = -1;
    if (fd < 0)
        return -1;
    uint8_t message[64] = {0};
    uint16_t header[3] = {command, (uint16_t)adapter, size};
    memcpy(message, header, sizeof(header));
    memcpy(message + sizeof(header), value, size);
    if (!bind(fd, (struct sockaddr *)&control, sizeof(control)) &&
        write(fd, message, sizeof(header) + size) == (ssize_t)(sizeof(header) + size)) {
        struct pollfd in = {.fd = fd, .events = POLLIN};
        /* Other events pass by; wait for our command's answer. */
        while (status < 0 && poll(&in, 1, 2000) == 1) {
            ssize_t n = read(fd, message, sizeof(message));
            if (n < 0)
                break;
            memcpy(header, message, sizeof(header));
            uint16_t answered;
            memcpy(&answered, message + 6, sizeof(answered));
            if (n >= 9 && (header[0] == 1 || header[0] == 2) && header[1] == adapter && answered == command)
                status = message[8];
        }
    }
    close(fd);
    return status;
}

/* Findable and reachable by those who do not know us yet, or neither. */
static int mgmt_visible(int adapter, int on)
{
    uint8_t connectable = 1, discoverable[3] = {(uint8_t)on, 0, 0};
    int status = on ? mgmt_set(adapter, MGMT_SET_CONNECTABLE, &connectable, 1) : 0;
    return status ? status : mgmt_set(adapter, MGMT_SET_DISCOVERABLE, discoverable, 3);
}
