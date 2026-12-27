// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only: when the display engine's registers for the top plane (channel 7) change, against the
 * refreshes. Reads, writes nothing.
 *
 *   plane-regs SECONDS     one line for each change:
 *   refresh, microseconds into it, attributes, size, place on the panel (blender pipe 1), line length, address, pipes, route
 *
 * attributes bit 0 is "on", bits 31 to 24 are how solid it is. Its last address stays there while it is off:
 * where the line before "on" has another address than the lines after it, the old address was still in
 * use when the plane came up. */
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <xf86drm.h>

enum { PLANE = 0x011e1000, BLENDER = 0x01281000 };

static volatile int64_t began;
static volatile unsigned count;
static volatile int done;

static int64_t now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

static void *refreshes(void *card)
{
    while (!done) {
        drmVBlank v = { .request = { .type = DRM_VBLANK_RELATIVE, .sequence = 1 } };
        if (drmWaitVBlank(*(int *)card, &v))
            break;
        began = (int64_t)v.reply.tval_sec * 1000000 + v.reply.tval_usec;
        count = v.reply.sequence;
    }
    return NULL;
}

int main(int argc, char **argv)
{
    int memory = open("/dev/mem", O_RDONLY | O_SYNC | O_CLOEXEC);
    int card = open(argc > 2 ? argv[2] : "/dev/dri/card1", O_RDWR | O_CLOEXEC);
    int64_t end = now() + (int64_t)(argc > 1 ? atoi(argv[1]) : 10) * 1000000;
    uint32_t last[8] = { 1 }, seen[8];
    pthread_t thread;
    if (memory < 0 || card < 0)
        return perror("open"), 1;
    volatile uint32_t *plane = mmap(NULL, 4096, PROT_READ, MAP_SHARED, memory, PLANE);
    volatile uint32_t *blender = mmap(NULL, 4096, PROT_READ, MAP_SHARED, memory, BLENDER);
    if (plane == MAP_FAILED || blender == MAP_FAILED)
        return perror("mmap"), 1;
    drmDropMaster(card); /* never in the way of the game */
    pthread_create(&thread, NULL, refreshes, &card);
    while (now() < end) {
        seen[0] = plane[0], seen[1] = plane[1], seen[2] = blender[0x1c / 4], seen[3] = plane[3];
        seen[4] = plane[4], seen[5] = blender[0], seen[6] = blender[0x80 / 4], seen[7] = plane[0x88 / 4];
        if (memcmp(seen, last, sizeof(seen))) {
            int64_t t = now();
            printf("%u %6lld attr %08x size %08x at %08x line %u address %08x pipes %08x route %08x window %08x\n",
                   count, (long long)(t - began), seen[0], seen[1], seen[2], seen[3], seen[4], seen[5], seen[6], seen[7]);
            fflush(stdout);
            memcpy(last, seen, sizeof(last));
        }
        nanosleep(&(struct timespec){ 0, 30000 }, NULL);
    }
    done = 1;
    return 0;
}
