/* bird-wait-tf1 [MARK]
 * Called only when PID 1 beats TF1 enumeration. The shell rechecks the
 * block node and validates the FAT label even if this helper succeeds.
 * MARK is the file that the reader ahead (tools/system/early-ahead.c) makes once
 * it has the partitions open. It waits for the same card, so it's a moment behind,
 * and the shell would end it without its mark. */
enum { SYS_inotify_init1 = 26, SYS_inotify_add_watch = 27, SYS_faccessat = 48,
       SYS_openat = 56, SYS_close = 57, SYS_read = 63, SYS_ppoll = 73, SYS_exit = 93 };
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

struct limit { long sec, nsec; };

/* Subscribe before checking. Linux's raw ppoll writes back the
 * remaining timeout, so unrelated events cannot restart it. */
enum { EVENT_BYTES = 512 };
struct listener { int fd; short events, revents; };
static inline int wait_change(int fd, struct listener *poll, struct limit *left, char events[static EVENT_BYTES]) {
    long n = left->nsec ? call(SYS_ppoll, (long)poll, 1, (long)left) : 0;
    return n > 0 && call(SYS_read, fd, (long)events, EVENT_BYTES) > 0;
}

#if defined(BIRD_WAIT_READER) || defined(BIRD_HOST)
/* bird-ahead. The node for BIRD can arrive before the one for data.
 * Watch only if needed. Look again after subscribing so a node created
 * just before the watch cannot leave us asleep. On failure the reader
 * exits without a mark and the kernel closes any open descriptors. */
static int open_partitions(int count, char **paths, long *bird, long *data) {
    char events[EVENT_BYTES];
    struct listener watch = { -1, POLLIN, 0 };
    struct limit left = { 0, 500000000 };
    for (;;) {
        if (*bird < 0) *bird = call(SYS_openat, AT_FDCWD, (long)paths[0], 0);
        if (*bird >= 0) {
            for (int i = 1; i < count && *data < 0; i++)
                *data = call(SYS_openat, AT_FDCWD, (long)paths[i], 0);
            if (*data >= 0) break;
        }
        if (watch.fd < 0) {
            watch.fd = (int)call(SYS_inotify_init1, IN_NONBLOCK, 0, 0);
            if (watch.fd < 0 || call(SYS_inotify_add_watch, watch.fd, (long)"/dev", IN_CREATE | IN_MOVED_TO) < 0)
                return 1;
        } else if (!wait_change(watch.fd, &watch, &left, events)) return 1;
    }
    if (watch.fd >= 0) call(SYS_close, watch.fd, 0, 0);
    return 0;
}
#endif

#ifndef BIRD_WAIT_READER
static int wait_file(int fd, const char *path, struct limit *left) {
    struct listener poll = { fd, POLLIN, 0 };
    char events[EVENT_BYTES];
    while (call(SYS_faccessat, AT_FDCWD, (long)path, 0))
        if (!wait_change(fd, &poll, left, events)) return 1;
    return 0;
}

static int wait_tf1(const char *mark) {
    int fd = (int)call(SYS_inotify_init1, IN_NONBLOCK, 0, 0);
    if (fd < 0 || call(SYS_inotify_add_watch, fd, (long)"/dev",
                       IN_CREATE | IN_MOVED_TO) < 0)
        return 1;

    /* Without TF1 there is no start, so a long limit costs a working card
     * nothing. A short one makes check_disks take its general path, 0.1 to 0.6 s
     * and a full check of BIRD, whenever Linux gets here well before the card. */
    struct limit card = { 0, 500000000 }, reader = { 0, 10000000 };
    if (wait_file(fd, "/dev/mmcblk0p1", &card))
        return 1;
    /* Two opens and two settings away. Without it the start is only slower. */
    return mark && (call(SYS_inotify_add_watch, fd, (long)"/run/bird", IN_CREATE) < 0 ||
                    wait_file(fd, mark, &reader));
}

#ifndef BIRD_HOST
static void start_c(long *stack) __attribute__((used, noinline, noreturn));
static void start_c(long *stack) {
    int status = wait_tf1(stack[0] > 1 ? (const char *)stack[2] : 0);
    for (;;) call(SYS_exit, status, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
#endif
