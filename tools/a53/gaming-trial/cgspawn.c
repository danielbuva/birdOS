/* A new process in its own cgroup: moved there by a write, or born there.
 * Freestanding AArch64. clang --target=aarch64-linux-gnu -O2 -ffreestanding
 * -fno-stack-protector -nostdlib -static -fuse-ld=lld -o cgspawn cgspawn-a.c
 * ./cgspawn makes and removes /sys/fs/cgroup/cgspawn-0 and -1. Microseconds. */
typedef unsigned long u64; typedef long i64;
static i64 sys(i64 n, i64 a, i64 b, i64 c, i64 d, i64 e)
{
    register i64 x8 __asm__("x8") = n, x0 __asm__("x0") = a, x1 __asm__("x1") = b, x2 __asm__("x2") = c,
        x3 __asm__("x3") = d, x4 __asm__("x4") = e, x5 __asm__("x5") = 0;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5) : "memory", "cc");
    return x0;
}
#define AT (-100)
void *memset(void *p, int c, u64 n) { char *q = p; while (n--) { *q++ = c; __asm__ volatile("" ::: "memory"); } return p; }
static u64 us(void) { u64 t[2]; sys(113, 1, (i64)t, 0, 0, 0); return t[0] * 1000000 + t[1] / 1000; }
static void nap(u64 ms) { u64 t[2] = { ms / 1000, ms % 1000 * 1000000 }; sys(101, (i64)t, 0, 0, 0, 0); }
static void text(const char *s) { u64 n = 0; while (s[n]) n++; sys(64, 1, (i64)s, n, 0, 0); }
static void number(u64 v) { char b[24]; int i = 23; b[i] = 0; do b[--i] = '0' + v % 10; while (v /= 10); while (i > 14) b[--i] = ' '; text(b + i); }
static void show(const char *what, u64 *v, int n)
{
    for (int i = 1; i < n; i++)
        for (int j = i; j && v[j - 1] > v[j]; j--) { u64 t = v[j]; v[j] = v[j - 1]; v[j - 1] = t; }
    text(what); text(" median"); number(v[n / 2]); text("  p90"); number(v[n * 9 / 10]); text("  max"); number(v[n - 1]); text("\n");
}
static const char *const dir[2] = { "/sys/fs/cgroup/cgspawn-0", "/sys/fs/cgroup/cgspawn-1" };
static u64 v[5][256];
static int run(int rounds, int gap, volatile u64 *shared)
{
    for (int i = 0; i < rounds; i++) {
        for (int born = 0; born < 2; born++) {
            u64 a[11];
            memset(a, 0, sizeof(a));
            sys(34, AT, (i64)dir[born], 0755, 0, 0);
            if (gap)
                nap(gap);
            u64 t0 = us();
            i64 fd = -1, pid;
            a[4] = 17;                              /* exit_signal SIGCHLD */
            if (born) {
                fd = sys(56, AT, (i64)dir[1], 02000000 | 040000, 0, 0);
                a[0] = 0x200000000ul; a[10] = fd;   /* CLONE_INTO_CGROUP */
            }
            pid = born ? sys(435, (i64)a, sizeof(a), 0, 0, 0) : sys(220, 17, 0, 0, 0, 0);
            if (!pid) {
                u64 b = us();
                if (!born) {
                    i64 p = sys(56, AT, (i64)"/sys/fs/cgroup/cgspawn-0/cgroup.procs", 02000001, 0, 0);
                    if (sys(64, p, (i64)"0", 1, 0, 0) != 1)
                        sys(94, 1, 0, 0, 0, 0);
                }
                shared[0] = us();
                shared[1] = shared[0] - b;
                sys(94, 0, 0, 0, 0, 0);
            }
            u64 back = us() - t0;
            int st = 0;
            if (pid < 0 || sys(260, pid, (i64)&st, 0, 0, 0) != pid || st) { text("failed\n"); return 1; }
            if (fd >= 0)
                sys(57, fd, 0, 0, 0, 0);
            v[born ? 3 : 0][i] = shared[0] - t0;
            v[born ? 4 : 1][i] = back;
            if (!born)
                v[2][i] = shared[1];
            while (sys(35, AT, (i64)dir[born], 0x200, 0, 0) == -16)
                nap(1);
        }
    }
    text("rounds"); number(rounds); text("  pause ms"); number(gap); text("\n");
    show("moved: start to child in its group", v[0], rounds);
    show("moved: the write alone            ", v[2], rounds);
    show("moved: fork returns               ", v[1], rounds);
    show("born:  start to child in its group", v[3], rounds);
    show("born:  clone3 returns             ", v[4], rounds);
    return 0;
}
__attribute__((used)) void entry(void)
{
    volatile u64 *shared = (void *)sys(222, 0, 4096, 3, 0x21, -1);
    int bad = run(200, 0, shared) || run(60, 50, shared);
    sys(94, bad, 0, 0, 0, 0);
}
__asm__(".globl _start\n_start:\n mov x29, xzr\n mov x30, xzr\n bl entry\n");
