// SPDX-License-Identifier: GPL-2.0-or-later
// AArch64 Linux lab builds only. Publish the loaded images once before
// the first measured picture. No copy is intercepted or redirected.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <dlfcn.h>
#include <link.h>

namespace BirdTraffic {
static long address(const char *name) {
    void *p = dlsym(RTLD_DEFAULT, name);
    if (!p)
        std::abort();
    return (long)p;
}

static int text(dl_phdr_info *info, size_t, void *data) {
    const uintptr_t copy = *(const uintptr_t *)data;
    for (int i = 0; i < info->dlpi_phnum; ++i) {
        const auto &h = info->dlpi_phdr[i];
        if (h.p_type != PT_LOAD || !(h.p_flags & PF_X))
            continue;
        const uintptr_t lo = info->dlpi_addr + h.p_vaddr;
        const uintptr_t hi = lo + h.p_filesz;
        if (!*info->dlpi_name)
            birdMark(4, lo, hi, info->dlpi_addr);
        if (lo <= copy && copy < hi)
            birdMark(5, lo, hi, info->dlpi_addr);
    }
    return 0;
}

static void publish() {
    static const bool done = []() {
        if (std::getenv("BIRD_TRAFFIC")) {
            uintptr_t copy = address("memcpy");
            dl_iterate_phdr(text, &copy);
            birdMark(6, copy, address("memmove"), address("memset"));
        }
        return true;
    }();
    (void)done;
}
}
