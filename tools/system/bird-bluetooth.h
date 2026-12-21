/* The parts of bird-bluetooth that need no bus. test-bird-bluetooth.py runs
 * them on the host. */
#ifndef BIRD_BLUETOOTH_H
#define BIRD_BLUETOOTH_H
#include <errno.h>
#include <net/if.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

#ifndef BIRD_SETTINGS
#define BIRD_SETTINGS "/storage/.config/system/configs/system.cfg"
#endif
#define BIRD_DEVICES 64

enum bird_kind { BIRD_OTHER, BIRD_CONTROLLER, BIRD_INPUT, BIRD_AUDIO };

struct bird_device {
    char path[96], address[18], name[64], icon[32];
    bool paired, trusted, connected, seen, shown;
};

/* Set a network interface up or down. Returns 1 if that changed it, 0 if it
 * already was that way, -1 with errno if it cannot be. */
static inline int bird_link(const char *name, bool up)
{
    struct ifreq r = { 0 };
    int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0), result = -1;
    if (fd < 0)
        return -1;
    snprintf(r.ifr_name, sizeof(r.ifr_name), "%s", name);
    if (!ioctl(fd, SIOCGIFFLAGS, &r)) {
        result = !!(r.ifr_flags & IFF_UP) != up;
        if (result) {
            r.ifr_flags ^= IFF_UP;
            if (ioctl(fd, SIOCSIFFLAGS, &r))
                result = -1;
        }
    }
    int error = errno;
    close(fd);
    errno = error;
    return result;
}

/* Names come over the air. Keep one line, one column and no escapes. */
static inline void bird_clean(char *to, size_t size, const char *from)
{
    size_t n = 0;
    for (; *from && n + 1 < size; from++)
        to[n++] = (unsigned char)*from < 0x20 || *from == 0x7f ? ' ' : *from;
    /* Do not cut a UTF-8 character in half. */
    if (*from)
        while (n && ((unsigned char)*from & 0xc0) == 0x80)
            from = &to[--n];
    to[n] = 0;
}

static inline bool bird_address(const char *s)
{
    for (int i = 0; i < 17; i++)
        if (i % 3 == 2 ? s[i] != ':' : !s[i] || !strchr("0123456789abcdefABCDEF", s[i]))
            return false;
    return !s[17];
}

/* BlueZ derives the icon from the device class or appearance. */
static inline enum bird_kind bird_device_kind(const struct bird_device *d)
{
    if (!strcmp(d->icon, "input-gaming"))
        return BIRD_CONTROLLER;
    if (!strncmp(d->icon, "input-", 6))
        return BIRD_INPUT;
    return !strncmp(d->icon, "audio-", 6) ? BIRD_AUDIO : BIRD_OTHER;
}

static inline const char *bird_kind_name(enum bird_kind kind)
{
    static const char *const names[] = { "other", "controller", "input", "audio" };
    return names[kind];
}

/* Only a device heard in this search is in pairing mode. */
static inline bool bird_wanted(const struct bird_device *d, const char *what)
{
    enum bird_kind kind = bird_device_kind(d);
    if (!d->path[0] || !d->seen)
        return false;
    if (!what)
        return kind == BIRD_CONTROLLER || kind == BIRD_INPUT;
    return !strcmp(what, "audio") ? kind == BIRD_AUDIO : !strcasecmp(d->address, what);
}

static inline bool bird_enabled(const char *settings)
{
    char line[4096];
    bool on = false;
    FILE *f = fopen(settings, "re");
    if (!f)
        return false;
    while (fgets(line, sizeof(line), f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!strncmp(line, "controllers.bluetooth.enabled=", 30))
            on = !strcmp(line + 30, "1");
    }
    fclose(f);
    return on;
}

/* A bond's info file names the services the device offered. 110b is an
 * audio sink. */
static inline bool bird_bond_audio(const char *info)
{
    char line[4096];
    bool audio = false;
    FILE *f = fopen(info, "re");
    if (!f)
        return false;
    while (!audio && fgets(line, sizeof(line), f))
        audio = !strncmp(line, "Services=", 9) && strcasestr(line, "0000110b-");
    fclose(f);
    return audio;
}
#endif
