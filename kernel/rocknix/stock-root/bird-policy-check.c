/*
 * Compare a verified FAT policy with its writable ext4 copy before
 * switch_root. Zero means the regular target has exactly the right bytes
 * and mode. Any uncertainty takes the existing setup/repair path.
 * The one-shot process owns at most two descriptors until exit.
 */
#define POLICY_LIMIT 512

#ifdef BIRD_POLICY_CHECK_HOST
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
static int open_policy(const char *path) {
    return open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_NOCTTY);
}
#else
/* AArch64 Linux fstat ABI. Only mode and size are needed. */
struct stat {
    unsigned long dev, ino;
    unsigned int st_mode, nlink, uid, gid;
    unsigned long rdev, pad;
    long st_size;
    unsigned long rest[9];
};
_Static_assert(sizeof(struct stat) == 128, "AArch64 stat size");
_Static_assert(__builtin_offsetof(struct stat, st_size) == 48, "AArch64 size offset");

static long call(long nr, long a, long b, long c, long d) {
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x8)
                     : "memory", "cc");
    return x0;
}

static int open_policy(const char *path) {
    /* openat(AT_FDCWD, path, O_NOFOLLOW | O_NONBLOCK | O_NOCTTY) */
    return (int)call(56, -100, (long)path, 0100000 | 04000 | 0400, 0);
}

static long fstat(int fd, struct stat *st) {
    return call(80, fd, (long)st, 0, 0);
}

static long read(int fd, void *buf, long bytes) {
    return call(63, fd, (long)buf, bytes, 0);
}
#endif

static int matches(const char *source, const char *target) {
    unsigned char a[POLICY_LIMIT + 1], b[POLICY_LIMIT + 1];
    struct stat st;
    int dst = open_policy(target);
    if (dst < 0 || fstat(dst, &st) != 0 || st.st_mode != 0100644 ||
        st.st_size <= 0 || st.st_size > POLICY_LIMIT)
        return 0;
    long size = st.st_size;
    int src = open_policy(source);
    if (src < 0 || fstat(src, &st) != 0 || (st.st_mode & 0170000) != 0100000 ||
        st.st_size != size || read(src, a, sizeof(a)) != size ||
        read(dst, b, sizeof(b)) != size)
        return 0;
    for (long i = 0; i < size; ++i)
        if (a[i] != b[i]) return 0;
    return 1;
}

#ifdef BIRD_POLICY_CHECK_HOST
int main(int argc, char **argv) {
    return !(argc == 3 && matches(argv[1], argv[2]));
}
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int ok = stack[0] == 3 && matches((const char *)stack[2], (const char *)stack[3]);
    for (;;) call(93, !ok, 0, 0, 0);
}
__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c");
}
#endif
