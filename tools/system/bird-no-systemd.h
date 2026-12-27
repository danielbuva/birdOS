/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What bird-scope takes from libsystemd, for the build that ships. PID 1 is bird-init,
 * which has no D-Bus, so a bus never opens here and the calls on one are never made. The
 * host tests keep the real library, whose replies they play. A library of 1 MB, loaded and
 * linked before every game, held six small functions we need: ids and one name. */
#ifndef BIRD_NO_SYSTEMD_H
#define BIRD_NO_SYSTEMD_H

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define BIRD_UNUSED __attribute__((unused)) static

/* ---- sd-id128 ---- */

typedef union { uint8_t bytes[16]; uint64_t qwords[2]; } sd_id128_t;
#define SD_ID128_STRING_MAX 33U
#define SD_ID128_FORMAT_STR "%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x"
#define SD_ID128_FORMAT_VAL(x) (x).bytes[0], (x).bytes[1], (x).bytes[2], (x).bytes[3], (x).bytes[4], \
    (x).bytes[5], (x).bytes[6], (x).bytes[7], (x).bytes[8], (x).bytes[9], (x).bytes[10], (x).bytes[11], \
    (x).bytes[12], (x).bytes[13], (x).bytes[14], (x).bytes[15]

BIRD_UNUSED char *sd_id128_to_string(sd_id128_t id, char s[static SD_ID128_STRING_MAX])
{
    snprintf(s, SD_ID128_STRING_MAX, SD_ID128_FORMAT_STR, SD_ID128_FORMAT_VAL(id));
    return s;
}

/* 32 hexadecimal digits, or a UUID with its four dashes, and nothing else. */
BIRD_UNUSED int sd_id128_from_string(const char *s, sd_id128_t *id)
{
    sd_id128_t made;
    size_t length = strlen(s), at = 0;
    if (length != 32 && length != 36)
        return -EINVAL;
    for (int i = 0; i < 16; i++) {
        if (length == 36 && (i == 4 || i == 6 || i == 8 || i == 10) && s[at++] != '-')
            return -EINVAL;
        int byte = 0;
        for (int k = 0; k < 2; k++, at++) {
            static const char digits[] = "0123456789abcdefABCDEF";
            const char *digit = s[at] ? strchr(digits, s[at]) : NULL;
            if (!digit)
                return -EINVAL;
            byte = byte << 4 | (int)(digit - digits - (digit - digits > 15 ? 6 : 0));
        }
        made.bytes[i] = (uint8_t)byte;
    }
    if (id)
        *id = made;
    return 0;
}

BIRD_UNUSED int sd_id128_equal(sd_id128_t a, sd_id128_t b) { return !memcmp(&a, &b, sizeof(a)); }
BIRD_UNUSED int sd_id128_is_null(sd_id128_t a) { return !a.qwords[0] && !a.qwords[1]; }

BIRD_UNUSED int sd_id128_get_boot(sd_id128_t *id)
{
    char text[64];
    int fd = open("/proc/sys/kernel/random/boot_id", O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return -EIO;
    text[n] = 0;
    text[strcspn(text, "\n")] = 0;
    return sd_id128_from_string(text, id) < 0 || sd_id128_is_null(*id) ? -EIO : 0;
}

/* ---- sd-bus ---- */

typedef struct sd_bus sd_bus;
typedef struct sd_bus_message sd_bus_message;
typedef struct sd_bus_slot sd_bus_slot;
typedef struct { const char *name, *message; int _need_free; } sd_bus_error;
typedef int (*sd_bus_message_handler_t)(sd_bus_message *, void *, sd_bus_error *);
#define SD_BUS_ERROR_NULL ((const sd_bus_error) { NULL, NULL, 0 })

/* Letters and digits stay, but not a digit in front; the rest becomes _xx. */
BIRD_UNUSED int sd_bus_path_encode(const char *prefix, const char *name, char **path)
{
    size_t length = strlen(prefix);
    char *made = malloc(length + 3 * strlen(name) + 3), *p = made;
    if (!made)
        return -ENOMEM;
    p += sprintf(p, "%s/", prefix);
    for (const char *s = name; *s; s++) {
        bool letter = (*s >= 'a' && *s <= 'z') || (*s >= 'A' && *s <= 'Z');
        if (letter || (*s >= '0' && *s <= '9' && s > name))
            *p++ = *s;
        else
            p += sprintf(p, "_%02x", (unsigned char)*s);
    }
    strcpy(p, *name ? "" : "_");
    *path = made;
    return 0;
}

BIRD_UNUSED int sd_bus_open_system(sd_bus **bus) { *bus = NULL; return -ENOTSUP; }
BIRD_UNUSED sd_bus *sd_bus_flush_close_unref(sd_bus *bus) { (void)bus; return NULL; }
BIRD_UNUSED sd_bus_message *sd_bus_message_unref(sd_bus_message *m) { (void)m; return NULL; }
BIRD_UNUSED void sd_bus_error_free(sd_bus_error *e) { (void)e; }
BIRD_UNUSED int sd_bus_error_has_name(const sd_bus_error *e, const char *n) { return e->name && !strcmp(e->name, n); }
BIRD_UNUSED int bird_no_bus(const void *first, ...) { (void)first; return -ENOTSUP; }
#define sd_bus_set_method_call_timeout(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_call_method(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_get_property_string(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_message_read(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_message_read_array(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_match_signal(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_process(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_wait(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_get_events(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_get_fd(...) bird_no_bus(__VA_ARGS__)
#define sd_bus_get_timeout(...) bird_no_bus(__VA_ARGS__)

#endif
