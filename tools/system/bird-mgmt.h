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

#define MGMT_INFO 4
#define MGMT_SET_DISCOVERABLE 6
#define MGMT_SET_CONNECTABLE 7
#define MGMT_SET_NAME 15
/* Settings bits of the information answer. */
#define MGMT_POWERED 1u
#define MGMT_CONNECTABLE 2u
#define MGMT_DISCOVERABLE 8u
#define MGMT_NAME 249
#define MGMT_SHORT 11

/* A hosting handheld answers searches under this name, so the other one knocks
 * at it and at nobody else's devices. */
#define BIRD_LINK_NAME "birdOS-link"

/* One command for one adapter. 0, or the kernel's status, or -1. What the
 * answer carries goes to reply, if asked for. */
static int mgmt_command(int adapter, uint16_t command, const void *value, uint16_t size,
                        void *reply, size_t wanted)
{
    struct { uint16_t family, device, channel; } control = {31, 0xffff, 3};
    int fd = socket(31, SOCK_RAW | SOCK_CLOEXEC, 1), status = -1;
    if (fd < 0)
        return -1;
    uint8_t message[512] = {0};
    uint16_t header[3] = {command, (uint16_t)adapter, size};
    memcpy(message, header, sizeof(header));
    if (size)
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
            if (n >= 9 && (header[0] == 1 || header[0] == 2) && header[1] == adapter && answered == command) {
                status = message[8];
                if (!status && reply) {
                    if ((size_t)n >= 9 + wanted)
                        memcpy(reply, message + 9, wanted);
                    else
                        status = -1;
                }
            }
        }
    }
    close(fd);
    return status;
}

struct mgmt_info {
    uint32_t settings;
    char name[MGMT_NAME], short_name[MGMT_SHORT];
};

static int mgmt_info(int adapter, struct mgmt_info *info)
{
    /* address, version, maker, supported, current, class, name, short name */
    uint8_t raw[6 + 1 + 2 + 4 + 4 + 3 + MGMT_NAME + MGMT_SHORT];
    int status = mgmt_command(adapter, MGMT_INFO, NULL, 0, raw, sizeof(raw));
    if (!status) {
        memcpy(&info->settings, raw + 13, sizeof(info->settings));
        memcpy(info->name, raw + 20, MGMT_NAME);
        memcpy(info->short_name, raw + 20 + MGMT_NAME, MGMT_SHORT);
    }
    return status;
}

static int mgmt_name(int adapter, const char *name, const char *short_name)
{
    char value[MGMT_NAME + MGMT_SHORT] = {0};
    memcpy(value, name, strnlen(name, MGMT_NAME - 1));
    memcpy(value + MGMT_NAME, short_name, strnlen(short_name, MGMT_SHORT - 1));
    return mgmt_command(adapter, MGMT_SET_NAME, value, sizeof(value), NULL, 0);
}

/* Findable and reachable by those who do not know us yet, or neither. */
static int mgmt_visible(int adapter, int on)
{
    uint8_t connectable = 1, discoverable[3] = {(uint8_t)on, 0, 0};
    int status = on ? mgmt_command(adapter, MGMT_SET_CONNECTABLE, &connectable, 1, NULL, 0) : 0;
    return status ? status : mgmt_command(adapter, MGMT_SET_DISCOVERABLE, discoverable, 3, NULL, 0);
}

/* "bird-bluetooth on" returns about 1.5 s before the adapter is awake, and the
 * daemon sets its own modes while it wakes. Ask until the adapter shows that it
 * is powered, reachable, findable and, if one is given, named so. */
static int mgmt_show(int adapter, const char *name)
{
    int status = -1;
    for (int tries = 0; tries < 50; tries++, usleep(100000)) {
        struct mgmt_info info;
        unsigned wanted = MGMT_POWERED | MGMT_CONNECTABLE | MGMT_DISCOVERABLE;
        if (mgmt_info(adapter, &info) || !(info.settings & MGMT_POWERED))
            continue;
        if ((info.settings & wanted) == wanted && (!name || !strncmp(info.name, name, MGMT_NAME)))
            return 0;
        if (name)
            mgmt_name(adapter, name, name);
        status = mgmt_visible(adapter, 1);
    }
    return status ? status : -1;
}
