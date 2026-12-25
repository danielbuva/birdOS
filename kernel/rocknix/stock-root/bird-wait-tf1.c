/* Called only when PID 1 beats TF1 enumeration. The shell rechecks the
 * block node and validates the FAT label even if this helper succeeds. */
enum { SYS_inotify_init1 = 26, SYS_inotify_add_watch = 27, SYS_faccessat = 48,
       SYS_read = 63, SYS_ppoll = 73, SYS_exit = 93 };
enum { IN_NONBLOCK = 04000, IN_CREATE = 0x100, IN_MOVED_TO = 0x80,
       AT_FDCWD = -100, POLLIN = 1 };

#ifdef BIRD_HOST
static long call(long number, long a, long b, long c);
#else
static long call(long number, long a, long b, long c) {
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = 0;
    register long x4 __asm__("x4") = 0;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
                     : "memory", "cc");
    return x0;
}
#endif

static int wait_tf1(void) {
    int fd = (int)call(SYS_inotify_init1, IN_NONBLOCK, 0, 0);
    if (fd < 0 || call(SYS_inotify_add_watch, fd, (long)"/dev",
                       IN_CREATE | IN_MOVED_TO) < 0)
        return 1;

    /* Subscribe before checking. Linux's raw ppoll writes back the
     * remaining timeout, so unrelated /dev events cannot restart it.
     * Without TF1 there is no start, so a long limit costs a working card
     * nothing. A short one makes check_disks take its general path, 0.1 to 0.6 s
     * and a full check of BIRD, whenever Linux gets here well before the card. */
    struct { int fd; short events, revents; } poll = { fd, POLLIN, 0 };
    struct { long sec, nsec; } left = { 0, 500000000 };
    char events[512];
    while (call(SYS_faccessat, AT_FDCWD, (long)"/dev/mmcblk0p1", 0)) {
        long n = left.nsec ? call(SYS_ppoll, (long)&poll, 1, (long)&left) : 0;
        if (n <= 0 || call(SYS_read, fd, (long)events, sizeof(events)) <= 0)
            return 1;
    }
    return 0;
}

#ifndef BIRD_HOST
void _start(void) {
    int status = wait_tf1();
    for (;;) call(SYS_exit, status, 0, 0);
}
#endif
