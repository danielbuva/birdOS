/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum { EMUMODE_DYNAREC = 2, R4300_JIT_ARI64 = 0 };
#ifndef MADV_POPULATE_WRITE
#define MADV_POPULATE_WRITE 23
#endif
struct machine {
    struct {
        unsigned emumode;
        struct { uintptr_t memory_map[1048576]; } new_dynarec_hot_state;
    } r4300;
};
static struct machine g_dev;
static unsigned r4300_jit_backend;
static int refuse_thread, refuse_pages, created, joined, requested, powered;

static void poweron_device(struct machine *dev)
{
    assert(dev == &g_dev);
    if (!powered && created)
        assert(!joined);
    powered++;
}

static int create(pthread_t *t, const pthread_attr_t *a, void *(*fn)(void *), void *arg)
{
    assert(!powered && !created);
    created++;
    return refuse_thread ? 1 : pthread_create(t, a, fn, arg);
}

static int join_worker(pthread_t t, void **out)
{
    assert(powered == 1 && !joined);
    joined++;
    int result = pthread_join(t, out);
    assert(!result);
    return result;
}

static int prepare(void *address, size_t size, int advice)
{
    uintptr_t first = (uintptr_t)g_dev.r4300.new_dynarec_hot_state.memory_map;
    uintptr_t last = first + sizeof(g_dev.r4300.new_dynarec_hot_state.memory_map);
    uintptr_t page = (uintptr_t)address;
    assert(advice == MADV_POPULATE_WRITE && size && !(size % 4096) && !(page % 4096));
    assert(page >= first && page - first < 4096);
    assert(page + size <= last && last - (page + size) < 4096);
    requested++;
    return refuse_pages ? -1 : 0;
}
#define pthread_create create
#define pthread_join join_worker
#define madvise prepare
#include "pages.inc"

int main(int argc, char **argv)
{
    assert(argc == 2);
    refuse_thread = !strcmp(argv[1], "no-thread");
    refuse_pages = !strcmp(argv[1], "no-pages");
    int eligible = refuse_thread || refuse_pages || !strcmp(argv[1], "ari64");
    r4300_jit_backend = !strcmp(argv[1], "classic");
    g_dev.r4300.emumode = !strcmp(argv[1], "cached") ? 1 :
                         (!strcmp(argv[1], "pure") ? 0 : EMUMODE_DYNAREC);
    uintptr_t *map = g_dev.r4300.new_dynarec_hot_state.memory_map;
    for (size_t i = 0; i < 1048576; i++)
        map[i] = i + 1;
    bird_poweron();
    assert(powered == 1 && created == eligible);
    assert(joined == (eligible && !refuse_thread) && requested == joined);
    g_dev.r4300.emumode = EMUMODE_DYNAREC;
    r4300_jit_backend = R4300_JIT_ARI64;
    bird_poweron();
    assert(powered == 2 && created == eligible && requested == joined);
    for (size_t i = 0; i < 1048576; i++)
        assert(map[i] == i + 1);
    printf("N64 first power-on and repeated call passed (%s)\n", argv[1]);
    return 0;
}
