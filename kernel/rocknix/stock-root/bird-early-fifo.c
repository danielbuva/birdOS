/* PID 1 invokes this once, before opening /dev/console. Mount the four
 * initramfs filesystems and create the storage-ready FIFO on fresh tmpfs.
 * On failure unwind our mounts before the BusyBox fstab fallback. */
#define AT_FDCWD (-100)
#define SYS_mknodat 33
#define SYS_mkdirat 34
#define SYS_umount2 39
#define SYS_mount 40
#define SYS_exit 93
#define MS_NOSUID 2
#define MS_NODEV 4
#define MS_STRICTATIME (1UL << 24)
#define MNT_DETACH 2
#define S_IFIFO 0010000

static long call(long nr, long a, long b, long c, long flags, const char *data) {
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = flags;
    register const char *x4 __asm__("x4") = data;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
                     : "memory", "cc");
    return x0;
}

static __attribute__((noreturn)) void finish(int status) {
    for (;;) call(SYS_exit, status, 0, 0, 0, 0);
}

static const struct {
    const char *type, *path;
    long flags;
    const char *options;
} mounts[] = {
    { "devtmpfs", "/dev", 0, 0 },
    { "proc", "/proc", 0, 0 },
    { "sysfs", "/sys", 0, 0 },
    { "tmpfs", "/run", MS_NOSUID | MS_NODEV | MS_STRICTATIME,
      "mode=755,size=20%,nr_inodes=800k" },
};

void _start(void) {
    unsigned n = 0;
    for (; n < sizeof(mounts) / sizeof(mounts[0]); ++n) {
        long type = (long)mounts[n].type;
        if (call(SYS_mount, type, (long)mounts[n].path, type,
                 mounts[n].flags, mounts[n].options))
            goto fallback;
    }
    if (!call(SYS_mkdirat, AT_FDCWD, (long)"/run/bird", 0777, 0, 0) &&
        !call(SYS_mknodat, AT_FDCWD, (long)"/run/bird/bird-storage-ready",
              S_IFIFO | 0600, 0, 0))
        finish(0);

fallback:
    while (n)
        call(SYS_umount2, (long)mounts[--n].path, MNT_DETACH, 0, 0, 0);
    finish(1);
}
