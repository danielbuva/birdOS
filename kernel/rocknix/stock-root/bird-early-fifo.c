/* PID 1 invokes this once, before opening /dev/console. Mount the four
 * initramfs filesystems and create the storage-ready FIFO on fresh tmpfs.
 * On failure unwind our mounts before the BusyBox fstab fallback. */
#define SYS_exit 93

static long call(long nr, long a, long b, long c, long flags, long data) {
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = flags;
    register long x4 __asm__("x4") = data;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
                     : "memory", "cc");
    return x0;
}

static __attribute__((noreturn)) void finish(int status) {
    for (;;) call(SYS_exit, status, 0, 0, 0, 0);
}

#include "bird-early-mounts.h"

void _start(void) {
    finish(early_mount_and_fifo() ? 1 : 0);
}
