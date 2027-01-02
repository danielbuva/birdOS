/* Original, ordinary 32-bit arithmetic and raster diagnostic. */
_Static_assert(sizeof(unsigned int) == 4 && sizeof(unsigned long) == 4 &&
               sizeof(void *) == 4 && __CHAR_BIT__ == 8, "32-bit build required");

#ifndef CHECKPOINTS
#define CHECKPOINTS 32
#endif
#ifndef UPDATES
#define UPDATES 65536
#endif

typedef unsigned int u32;
typedef unsigned char byte;
#define A 1664525u
#define C 1013904223u
#define SEED 0x12345678u
#define W 32
#define H 14

/* Only stdout/stderr and process exit; no files, networking, or hardware. */
static long linux_write(unsigned fd, const void *buf, unsigned n)
{
#if defined(__arm__) && !defined(__aarch64__)
    register long r0 __asm__("r0") = fd;
    register const void *r1 __asm__("r1") = buf;
    register unsigned r2 __asm__("r2") = n;
    register unsigned r7 __asm__("r7") = 4;
    __asm__ volatile("svc 0" : "+r"(r0)
        : "r"(r1), "r"(r2), "r"(r7) : "memory", "cc");
    return r0;
#elif defined(__i386__)
    long result;
    __asm__ volatile("int $0x80" : "=a"(result)
        : "0"(4), "b"(fd), "c"(buf), "d"(n) : "memory", "cc");
    return result;
#else
#error supported targets: Linux ARM EABI or i386
#endif
}

static __attribute__((noreturn)) void linux_exit(unsigned code)
{
#if defined(__arm__) && !defined(__aarch64__)
    register unsigned r0 __asm__("r0") = code;
    register unsigned r7 __asm__("r7") = 1;
    __asm__ volatile("svc 0" : : "r"(r0), "r"(r7) : "memory", "cc");
#elif defined(__i386__)
    __asm__ volatile("int $0x80" : : "a"(1), "b"(code) : "memory", "cc");
#endif
    __builtin_unreachable();
}

static void emit(unsigned fd, const void *buf, unsigned count)
{
    const byte *p = buf;
    while (count) {
        const long n = linux_write(fd, p, count);
        if (n <= 0 || (unsigned)n > count)
            linux_exit(2);
        p += (unsigned)n;
        count -= (unsigned)n;
    }
}

static const char hex[] = "0123456789abcdef";
static const byte glyph[16][5] = {
    {7,5,5,5,7}, {2,6,2,2,7}, {7,1,7,4,7}, {7,1,7,1,7},
    {5,5,7,1,1}, {7,4,7,1,7}, {7,4,7,5,7}, {7,1,2,2,2},
    {7,5,7,5,7}, {7,5,7,1,7}, {2,5,7,5,5}, {6,5,6,5,6},
    {7,4,4,4,7}, {6,5,5,5,6}, {7,4,6,4,7}, {7,4,6,4,4}
};
static byte image[W * H];

static void word_text(char *s, u32 x)
{
    for (unsigned j = 0; j < 8; ++j)
        s[j] = hex[(x >> (28u - j * 4u)) & 15u];
}

static void word_pixels(unsigned y, u32 x)
{
    for (unsigned j = 0; j < 8; ++j) {
        const byte *g = glyph[(x >> (28u - j * 4u)) & 15u];
        for (unsigned yy = 0; yy < 5; ++yy)
            for (unsigned xx = 0; xx < 3; ++xx)
                if (g[yy] & (4u >> xx))
                    image[(y + yy) * W + 4u * j + xx] = 255;
    }
}

static void show(u32 step, u32 sum)
{
    char line[] = "position=00000000 checksum=00000000\n";
    word_text(line + 9, step);
    word_text(line + 27, sum);
    emit(2, line, sizeof line - 1);

    for (unsigned i = 0; i < sizeof image; ++i)
        image[i] = 0;
    word_pixels(0, step);
    word_pixels(7, sum);
    image[13 * W + (step & (W - 1))] = 255;
    const char header[] = "P5\n32 14\n255\n";
    emit(1, header, sizeof header - 1);
    emit(1, image, sizeof image);
}

/* Independent in-program jump over the slow per-update loop, by composing
 * affine maps modulo 2^32. The external Python oracle uses a geometric sum. */
static void jump_constants(u32 n, u32 *multiplier, u32 *offset)
{
    u32 m = 1, b = 0, p = A, q = C;
    while (n) {
        if (n & 1u) {
            m = p * m;
            b = p * b + q;
        }
        q = p * q + q;
        p = p * p;
        n >>= 1;
    }
    *multiplier = m;
    *offset = b;
}

void __attribute__((noreturn)) _start(void)
{
    u32 m, b;
    jump_constants(UPDATES, &m, &b);
    u32 expected = SEED;
    volatile u32 state = SEED;
    for (u32 step = 1; step <= CHECKPOINTS; ++step) {
        for (u32 j = 0; j < UPDATES; ++j)
            state = A * state + C;
        expected = m * expected + b;
        if (state != expected) {
            const char failure[] = "arithmetic self-check failed\n";
            emit(2, failure, sizeof failure - 1);
            linux_exit(1);
        }
        show(step, state);
    }
    linux_exit(0);
}
