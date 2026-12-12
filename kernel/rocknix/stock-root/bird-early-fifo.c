/* Fresh initramfs /run only. Leave repeated starts and cleanup to bird-early.sh. */
#define AT_FDCWD (-100)
#define SYS_mknodat 33
#define SYS_mkdirat 34
#define SYS_exit 93
#define S_IFIFO 0010000

/* Freestanding Linux AArch64. The fourth mknodat argument is the device
 * number, always zero for a FIFO. */
static long call(long nr, long arg, const char *path, long mode) {
    register long x0 __asm__("x0") = arg;
    register const char *x1 __asm__("x1") = path;
    register long x2 __asm__("x2") = mode;
    register long x3 __asm__("x3") = 0;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x8)
                     : "memory", "cc");
    return x0;
}

void _start(void) {
    int failed = call(SYS_mkdirat, AT_FDCWD, "/run/bird", 0777) != 0 ||
                 call(SYS_mknodat, AT_FDCWD, "/run/bird/bird-storage-ready",
                      S_IFIFO | 0600) != 0;
    for (;;) call(SYS_exit, failed, 0, 0);
}
