/* Emit one lowercase SHA-256 per argument, in manifest order. AF_ALG uses
 * the kernel's SHA-256 implementation without a second crypto library.
 * Exit 77 only before opening any file, when the kernel lacks this API. */
enum { SYS_openat = 56, SYS_close = 57, SYS_read = 63, SYS_write = 64,
       SYS_exit = 93, SYS_socket = 198, SYS_bind = 200, SYS_accept = 202,
       SYS_sendto = 206, SYS_readahead = 213 };
enum { AF_ALG = 38, SOCK_SEQPACKET = 5, MSG_MORE = 0x8000, AT_FDCWD = -100 };
static const struct {
    unsigned short family;
    char type[14];
    unsigned int feature, mask;
    char name[64];
} address = { AF_ALG, "hash", 0, 0, "sha256" };
static unsigned char buffer[32768];

static long call(long nr, long a, long b, long c, long d) {
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = 0;
    register long x5 __asm__("x5") = 0;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8)
                     : "memory", "cc");
    return x0;
}

/* One file ahead keeps TF1 busy during hashing. The hint covers the
 * largest stock asset. Reads to EOF below remain authoritative even
 * when a hint is ignored, fails, or covers only part of the file. */
static long queue_file(long path) {
    long fd = call(SYS_openat, AT_FDCWD, path, 0, 0);
    if (fd >= 0) (void)call(SYS_readahead, fd, 0, 1024 * 1024, 0);
    return fd;
}

static int batch(const long *stack) {
    if (stack[0] < 2) return 1;
    long alg = call(SYS_socket, AF_ALG, SOCK_SEQPACKET, 0, 0);
    if (alg < 0 || call(SYS_bind, alg, (long)&address, sizeof(address), 0))
        return 77;
    long op = call(SYS_accept, alg, 0, 0, 0);
    if (op < 0) return 77;

    long fd = queue_file(stack[2]);
    if (fd < 0) return 1;
    for (long i = 2; i <= stack[0]; ++i) {
        long next = -1;
        if (i < stack[0]) {
            next = queue_file(stack[i + 1]);
            if (next < 0) return 1;
        }
        for (;;) {
            long n = call(SYS_read, fd, (long)buffer, sizeof(buffer), 0);
            if (n < 0) return 1;
            if (!n) break;
            if (call(SYS_sendto, op, (long)buffer, n, MSG_MORE) != n) return 1;
        }
        /* Reading finalizes even an empty message and resets the operation. */
        unsigned char digest[32];
        if (call(SYS_close, fd, 0, 0, 0) ||
            call(SYS_read, op, (long)digest, sizeof(digest), 0) != sizeof(digest))
            return 1;
        static const char hex[] = "0123456789abcdef";
        char line[65];
        for (unsigned j = 0; j < sizeof(digest); ++j) {
            line[2*j] = hex[digest[j] >> 4];
            line[2*j+1] = hex[digest[j] & 15];
        }
        line[64] = '\n';
        if (call(SYS_write, 1, (long)line, sizeof(line), 0) != sizeof(line)) return 1;
        fd = next;
    }
    return 0;
}

static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status = batch(stack);
    for (;;) call(SYS_exit, status, 0, 0, 0);
}
__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c");
}
