/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The codec's mixer as the person last heard it, kept so that bird-click can
 * set it before the sound process is there. bird-chime saves it, bird-click
 * restores it. The structures are the kernel's (sound/asound.h), written out
 * because the early helpers build without any headers but the compiler's;
 * test-bird-click.py checks them against the kernel's. The includer defines
 * MIXER_IOCTL(fd, request, argument), negative on failure. */
#ifndef BIRD_MIXER_H
#define BIRD_MIXER_H
#include <stdint.h>

#define MIXER_MAGIC 0x3158494d44524942ULL /* "BIRDMIX1" */
#define MIXER_MOST 64U

struct mixer_id { uint32_t numid; int32_t iface; uint32_t device, subdevice; char name[44]; uint32_t index; };
struct mixer_list { uint32_t offset, space, used, count; struct mixer_id *ids; uint8_t reserved[50]; };
struct mixer_info {
    struct mixer_id id; int32_t type; uint32_t access, count; int32_t owner;
    union { long integer[16]; uint8_t bytes[128]; } value; uint8_t reserved[64];
};
struct mixer_value {
    struct mixer_id id; uint32_t indirect;
    union { long integer[128]; uint32_t enumerated[128]; uint8_t bytes[512]; } value; uint8_t reserved[128];
};
/* One control: a switch, a number or a choice of up to two values. */
struct mixer_saved { struct mixer_id id; int32_t type; uint32_t count; long value[2]; };
struct mixer_file { uint64_t magic; uint32_t count, spare; struct mixer_saved saved[MIXER_MOST]; };
_Static_assert(sizeof(struct mixer_id) == 64 && sizeof(struct mixer_list) == 80 &&
               sizeof(struct mixer_info) == 272 && sizeof(struct mixer_value) == 1224, "the kernel's ALSA control ABI");

#define MIXER_REQUEST(direction, number, type) \
    ((uint32_t)(direction) << 30 | (uint32_t)sizeof(type) << 16 | (uint32_t)'U' << 8 | (number))
#define MIXER_LIST MIXER_REQUEST(3, 0x10, struct mixer_list)
#define MIXER_INFO MIXER_REQUEST(3, 0x11, struct mixer_info)
#define MIXER_READ MIXER_REQUEST(3, 0x12, struct mixer_value)
#define MIXER_WRITE MIXER_REQUEST(3, 0x13, struct mixer_value)

static inline void mixer_clear(void *what, unsigned long bytes)
{
    volatile uint8_t *at = what; /* volatile: no memset without a libc */
    while (bytes--)
        *at++ = 0;
}

/* 1 for a whole file of this shape. */
static inline int mixer_file_good(const struct mixer_file *file, long bytes)
{
    return bytes >= 16 && file->magic == MIXER_MAGIC && file->count && file->count <= MIXER_MOST &&
           bytes == (long)(16U + file->count * sizeof(struct mixer_saved));
}

/* How many bytes of `file` to keep, or 0. */
static inline long mixer_save(int card, struct mixer_file *file)
{
    struct mixer_id ids[MIXER_MOST];
    struct mixer_list list;
    mixer_clear(&list, sizeof(list));
    list.space = MIXER_MOST;
    list.ids = ids;
    if (MIXER_IOCTL(card, MIXER_LIST, &list) < 0 || list.used > MIXER_MOST)
        return 0;
    file->magic = MIXER_MAGIC;
    file->count = file->spare = 0;
    for (uint32_t i = 0; i < list.used; i++) {
        struct mixer_info info;
        struct mixer_value value;
        struct mixer_saved *saved = &file->saved[file->count];
        mixer_clear(&info, sizeof(info));
        mixer_clear(&value, sizeof(value));
        info.id.numid = value.id.numid = ids[i].numid;
        /* The card's own mixer, readable and writable, switch, number or choice. */
        if (ids[i].iface != 2 || MIXER_IOCTL(card, MIXER_INFO, &info) < 0 || (info.access & 3U) != 3U ||
            info.type < 1 || info.type > 3 || !info.count || info.count > 2U ||
            MIXER_IOCTL(card, MIXER_READ, &value) < 0)
            continue;
        saved->id = ids[i];
        saved->id.numid = 0; /* found again by name */
        saved->type = info.type;
        saved->count = info.count;
        saved->value[0] = saved->value[1] = 0;
        for (uint32_t v = 0; v < info.count; v++)
            saved->value[v] = info.type == 3 ? (long)value.value.enumerated[v] : value.value.integer[v];
        file->count++;
    }
    return file->count ? (long)(16U + file->count * sizeof(struct mixer_saved)) : 0;
}

/* A control the kernel no longer has is passed over. */
static inline void mixer_restore(int card, const struct mixer_file *file)
{
    for (uint32_t i = 0; i < file->count; i++) {
        const struct mixer_saved *saved = &file->saved[i];
        struct mixer_value value;
        mixer_clear(&value, sizeof(value));
        value.id = saved->id;
        for (uint32_t v = 0; v < saved->count && v < 2U; v++)
            if (saved->type == 3)
                value.value.enumerated[v] = (uint32_t)saved->value[v];
            else
                value.value.integer[v] = saved->value[v];
        (void)MIXER_IOCTL(card, MIXER_WRITE, &value);
    }
}
#endif
