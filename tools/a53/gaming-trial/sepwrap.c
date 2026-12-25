/* Trial only, in memory on C: stands in front of PPSSPP. The file "way" beside it says where PPSSPP comes from: t = SYSTEM (its tree is bound at sys),
 * s = an image of its own, mounted here at part when it is not there yet, as bird-part.h does. Then its assets are laid over the settings' and it starts.
 * Build: clang --target=aarch64-linux-gnu -O2 -Wall -Wextra -ffreestanding -fno-stack-protector -nostdlib -static -fuse-ld=lld -o sepwrap sepwrap.c
 * "took" gets: way, mounted now or not, ns at entry, after the image, after the assets (CLOCK_MONOTONIC). */
typedef unsigned long u64; typedef unsigned u32;
static long sys(long n, long a, long b, long c, long d, long e) {
    register long x8 __asm__("x8") = n, x0 __asm__("x0") = a, x1 __asm__("x1") = b, x2 __asm__("x2") = c, x3 __asm__("x3") = d, x4 __asm__("x4") = e;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory", "cc"); return x0; }
#define L "/run/bird-lab/sep/"
#define ASSETS "/usr/config/ppsspp/assets"
#define CONF "/storage/.config/ppsspp/assets"
#define open(p, f) sys(56, -100, (long)(p), (f) | 02000000, 0644, 0)
#define close(f) sys(57, f, 0, 0, 0, 0)
#define write(f, p, n) sys(64, f, (long)(p), n, 0, 0)
#define mount(a, b, t, f) sys(40, (long)(a), (long)(b), (long)(t), f, 0)
static u64 now(void) { u64 t[2]; sys(113, 1, (long)t, 0, 0, 0); return t[0] * 1000000000 + t[1]; }
static char *num(char *p, u64 v) { char b[24]; int n = 0; do b[n++] = '0' + v % 10; while (v /= 10); while (n) *p++ = b[--n]; return p; }
static char *text(char *p, const char *s) { while (*s) *p++ = *s++; return p; }
static void die(int step) { char b[40], *p = num(text(b, "failed at "), step); *p++ = '\n'; write(2, b, p - b); long f = open(L "took", 01 | 0100 | 01000); write(f, b, p - b); sys(94, 9, 0, 0, 0, 0); }
void *memset(void *d, int c, u64 n) { char *p = d; while (n--) { *p++ = c; __asm__ volatile("" ::: "memory"); } return d; }
void begin(long *sp) {
    long argc = sp[0]; char **argv = (char **)(sp + 1), **env = argv + argc + 1, way = 0; u64 t0 = now(), t1; int fresh = 0;
    long f = open(L "way", 0); sys(63, f, (long)&way, 1, 0, 0); close(f);
    if (way == 's') {
        long there = open(L "part/usr/bin/ppsspp", 0);
        if (there >= 0) close(there);
        else {
            char path[48], *p; struct { u32 fd, block; u64 a[5]; u32 number, type, key, flags; char rest[64 + 64 + 32 + 16]; u64 r[8]; } c;
            _Static_assert(sizeof(c) == 304, "loop_config"); memset(&c, 0, sizeof c); fresh = 1;
            long image = open("/storage/roms/bird-sep/ppsspp.sq", 0), control = open("/dev/loop-control", 2); if (image < 0 || control < 0) die(1);
            long n = sys(29, control, 0x4C82, 0, 0, 0); if (n < 0) die(2);
            p = num(text(path, "/dev/loop"), n); *p = 0; long loop = open(path, 0); if (loop < 0) die(3);
            c.fd = image; c.flags = 1 | 4; if (sys(29, loop, 0x4C0A, (long)&c, 0, 0) < 0) die(4);
            if (mount(path, L "part", "squashfs", 1 | 2 | 4) < 0) die(5);
            p = text(num(text(path, "/sys/block/loop"), n), "/queue/read_ahead_kb"); *p = 0; f = open(path, 1); if (f < 0 || write(f, "0", 1) != 1) die(6);
            close(f); close(loop); close(image); close(control);
        }
    } else if (way != 't') die(7);
    t1 = now();
    if (mount(way == 's' ? L "part" ASSETS : L "sys" ASSETS, CONF, "", 4096) < 0) die(8);
    char b[120], *p = b; *p++ = way; *p++ = ' '; p = num(p, fresh); *p++ = ' '; p = num(p, t0); *p++ = ' '; p = num(p, t1); *p++ = ' '; p = num(p, now()); *p++ = '\n';
    f = open(L "took", 01 | 0100 | 01000); write(f, b, p - b); close(f);
    argv[0] = way == 's' ? L "part/usr/bin/ppsspp" : L "sys/usr/bin/ppsspp"; sys(221, (long)argv[0], (long)argv, (long)env, 0, 0); die(10);
}
__asm__(".globl _start\n_start: mov x0, sp\n and sp, x0, #-16\n b begin\n");
