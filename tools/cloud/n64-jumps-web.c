// Runs a web of small pieces of code on 64 pages (check-n64-jumps.py puts it on the cartridge), reached by address and through
// the address table, and rewrites and remaps pages of it by dice. The sum it keeps depends on every step and on the time.
typedef unsigned u;
typedef volatile unsigned vu;
#define SUM (*(vu *)0xA00FF000)
#define AT (*(vu *)0xA00FF004)
#define SW (*(vu *)0xA00FF008)
#define ROUNDS (*(vu *)0xA00FF00C)
#define LOG ((vu *)0xA0100000)
static u dice = DICE;
static u roll(void) {
    dice ^= dice << 13;
    dice ^= dice >> 17;
    dice ^= dice << 5;
    return dice;
}
static void dma(u to, u from, u n) {
    vu *p = (vu *)0xA4600000;
    while (p[4] & 3);
    p[0] = to & 0x1fffffff;
    p[1] = 0x10000000 + from;
    p[3] = n - 1;
    while (p[4] & 3);
    p[4] = 2;
}
static u reg9(void) {
    u v;
    __asm__ volatile("mfc0 %0,$9" : "=r"(v));
    return v;
}
__attribute__((noinline)) static u go(u where, u fuel, u *s) {
    register u a __asm__("$8") = s[0];
    register u b __asm__("$9") = s[1];
    register u c __asm__("$10") = s[2];
    register u d __asm__("$11") = s[3];
    register u f __asm__("$12") = fuel;
    register u x __asm__("$13") = s[4];
    register u w __asm__("$25") = where;
    __asm__ volatile(".set push\n.set noreorder\njalr $25\nnop\n.set pop"
                     : "+r"(a), "+r"(b), "+r"(c), "+r"(d), "+r"(f), "+r"(x), "+r"(w)::"$31", "memory");
    s[0] = a;
    s[1] = b;
    s[2] = c;
    s[3] = d;
    s[4] = x;
    return f;
}
static void inval(u at, u n) {
    for (u i = 0; i < n; i += 32) __asm__ volatile("cache 0x15,0(%0)" ::"r"(at + i));
    for (u i = 0; i < n; i += 32) __asm__ volatile("cache 0x10,0(%0)" ::"r"(at + i));
}
static void map(u i, u va, u pa) {
    __asm__ volatile(".set push\n.set noreorder\nmtc0 %0,$0\nmtc0 %1,$10\nmtc0 %2,$2\nmtc0 %3,$3\nmtc0 "
                     "$0,$5\nnop\ntlbwi\nnop\nnop\n.set pop" ::"r"(i),
                     "r"(va), "r"(pa >> 6 | 0x1f), "r"((pa + 4096) >> 6 | 0x1f));
}
void trap(u *s) {
    u c, e, b;
    __asm__ volatile("mfc0 %0,$13\nmfc0 %1,$14\nmfc0 %2,$8" : "=r"(c), "=r"(e), "=r"(b));
    if ((c & 0x7c) == 8 && b - 0x0f000000u < 0x12000000u) {
        e = ((vu *)s)[31 * 2 + 1];
        SUM = (SUM ^ b) * 0x9E3779B1u;
        __asm__ volatile("mtc0 %0,$14" ::"r"(e));
        return;
    }
    LOG[0] = 0xdead;
    LOG[1] = c;
    LOG[2] = e;
    LOG[3] = b;
    AT |= 0x80000000;
    for (;;);
}
void start(void) {
    SUM = 1;
    AT = 0;
    SW = 0;
    ROUNDS = 0;
    u s[5] = {1, 2, 3, 4, 5};
    static unsigned char ver[64];
    vu *vi = (vu *)0xA4400000;
    static const u V[] = {0x3002, 0x200000,   320,        2,          0,          0x03E52239, 0x20D,
                          0xC15,  0x0C150C15, 0x006C02EC, 0x002501FF, 0x000E0204, 0x200,      0x400};
    for (int i = 0; i < 14; i++) vi[i] = V[i];
    for (u p = 0; p < 64; p++) dma(0x40000 + p * 4096, 0x10000 + p * 4096, 4096);
    for (u p = 0; p < 32; p++) map(p, 0x10000000 + p * 8192, 0x40000 + p * 8192);
    for (;;) {
        u n = ROUNDS + 1;
        ROUNDS = n;
        u d = roll();
        u base = (d >> 28) < 4 ? 0x10000000 : 0x80040000;
        u left = go(base + (d & 63) * 4096 + (d >> 6 & 31) * 128, 50 + (d >> 11 & 1023), s);
        u h = (SUM ^ s[0] ^ s[1] * 3 ^ s[2] * 5 ^ s[3] * 7 ^ left) * 0x9E3779B1u;
        h ^= h >> 15;
        h ^= reg9();
        SUM = h;
        LOG[AT & 0xffff] = h;
        AT = AT + 1;
        if ((d >> 22 & 3) == 0) {
            d = roll();
            u p = d & 63;
            u v = d >> 8 & 3;
            ver[p] = v;
            SW = SW + 1;
            if (d & 0x1000000) {
                inval(0x80040000 + p * 4096, 4096);
                dma(0x40000 + p * 4096, 0x10000 + (v * 64 + p) * 4096, 4096);
                inval(0x80040000 + p * 4096, 4096);
            } else {
                dma(0x90000, 0x10000 + (v * 64 + p) * 4096, 4096);
                u o = d >> 12 & 3, q = (d >> 14 & 31) * 32;
                u l = o ? 32 * (1 + (d >> 19 & 7)) : 1024;
                if (!o) q = 0;
                if (q + l > 1024) l = 1024 - q;
                vu *t = (vu *)(0x80040000 + p * 4096);
                u *f = (u *)0xA0090000;
                for (u i = q; i < q + l; i++) t[i] = f[i];
                inval(0x80040000 + p * 4096, 4096);
            }
        }
        if ((d & 0xfff) == 7) {
            u i = roll() & 31, j = roll() & 31;
            map(i, 0x10000000 + i * 8192, 0x40000 + j * 8192);
        }
    }
}
