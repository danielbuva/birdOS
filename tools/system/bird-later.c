/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The other half of later-libs.py: find a function when it is first called. Several threads may get here at once.
 * They find the same address, so the last one to write it changes nothing. */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

extern const int32_t bird_later_name[][2] __attribute__((visibility("hidden")));
extern void *bird_later_at[] __attribute__((visibility("hidden")));

__attribute__((visibility("hidden"), cold)) void *bird_later(unsigned long n)
{
    const char *base = (const char *)bird_later_name;
    /* Never closed: the program would have kept it to the end, too. */
    void *lib = dlopen(base + bird_later_name[n][1], RTLD_NOW | RTLD_GLOBAL);
    void *at = lib ? dlsym(lib, base + bird_later_name[n][0]) : NULL;
    if (!at) {
        fprintf(stderr, "%s\n", dlerror());
        abort();
    }
    __atomic_store_n(&bird_later_at[n], at, __ATOMIC_RELEASE);
    return at;
}
