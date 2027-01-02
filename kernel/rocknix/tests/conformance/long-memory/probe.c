/* Original ordinary bounded memory workload. Output is only fictional
 * progress frames in a caller-provided, disposable directory. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { BLOCK_WORDS = 4096, WIDTH = 42, HEIGHT = 15 };
static const uint32_t stride = UINT32_C(0x9e3779b1);
static const uint32_t delta = UINT32_C(0x85ebca77);
static const uint32_t initial = UINT32_C(0x31415926);
static const unsigned char glyph[16][5] = {
    {6,9,9,9,6}, {2,6,2,2,7}, {6,9,2,4,15}, {14,1,6,1,14},
    {2,6,10,15,2}, {15,8,14,1,14}, {6,8,14,9,6}, {15,1,2,4,4},
    {6,9,6,9,6}, {6,9,7,1,6}, {6,9,15,9,9}, {14,9,14,9,14},
    {7,8,8,8,7}, {14,9,9,9,14}, {15,8,14,8,15}, {15,8,14,8,8}
};

static void die(const char *what)
{
    fprintf(stderr, "memory workload: %s\n", what);
    exit(1);
}

static unsigned number(const char *s, unsigned low, unsigned high)
{
    char *end;
    errno = 0;
    unsigned long n = strtoul(s, &end, 10);
    if (errno || end == s || *end || n < low || n > high)
        die("argument outside documented range");
    return (unsigned)n;
}

static void draw_hex(unsigned char raster[HEIGHT][WIDTH], unsigned y,
                     uint32_t value, unsigned char ink)
{
    for (unsigned digit = 0; digit < 8; ++digit) {
        unsigned g = (value >> (28 - digit * 4)) & 15u;
        for (unsigned row = 0; row < 5; ++row)
            for (unsigned col = 0; col < 4; ++col)
                if (glyph[g][row] & (8u >> col))
                    raster[y + row][1 + digit * 5 + col] = ink;
    }
}

static void draw(const char *directory, unsigned step, uint32_t checksum)
{
    unsigned char raster[HEIGHT][WIDTH];
    memset(raster, 16, sizeof raster);
    draw_hex(raster, 1, step, 220);
    draw_hex(raster, 9, checksum, 170);
    char path[4096];
    int n = snprintf(path, sizeof path, "%s/progress-%04u.pgm", directory, step);
    if (n < 0 || (size_t)n >= sizeof path)
        die("output path too long");
    FILE *fp = fopen(path, "wbx");
    if (!fp)
        die("open new output frame");
    if (fprintf(fp, "P5\n%d %d\n255\n", WIDTH, HEIGHT) < 0 ||
        fwrite(raster, 1, sizeof raster, fp) != sizeof raster ||
        fclose(fp) != 0)
        die("write output frame");
}

static void pause_ms(unsigned ms)
{
    struct timespec request = { ms / 1000, (long)(ms % 1000) * 1000000L };
    while (nanosleep(&request, &request) != 0) {
        if (errno != EINTR)
            die("nanosleep");
    }
}

int main(int argc, char **argv)
{
    if (argc != 5)
        die("usage: probe PER_BUFFER_MIB STEPS DELAY_MS NEW_FRAME_DIR");
    unsigned mib = number(argv[1], 1, 32);
    unsigned steps = number(argv[2], 1, 512);
    unsigned delay = number(argv[3], 0, 200);
    const size_t n = (size_t)mib * 1024 * 1024 / sizeof(uint32_t);
    uint32_t *source = malloc(n * sizeof *source);
    uint32_t *target = malloc(n * sizeof *target);
    if (!source || !target)
        die("allocation");
    for (size_t i = 0; i < n; ++i)
        source[i] = initial + (uint32_t)i * stride;

    const size_t blocks = n / BLOCK_WORDS; /* Exact for every allowed MiB. */
    for (unsigned step = 1; step <= steps; ++step) {
        /* Update a retained source; visit every block starting at a
         * different position. Every copy uses distinct allocated ranges. */
        size_t start = (size_t)step % blocks;
        for (size_t k = 0; k < blocks; ++k) {
            size_t offset = ((start + k) % blocks) * BLOCK_WORDS;
            for (size_t j = 0; j < BLOCK_WORDS; ++j)
                source[offset + j] += delta;
            memcpy(target + offset, source + offset,
                   BLOCK_WORDS * sizeof *target);
        }
        uint32_t checksum = 0;
        for (size_t i = 0; i < n; ++i) {
            uint32_t expected = initial + (uint32_t)i * stride +
                                (uint32_t)step * delta;
            if (target[i] != expected || source[i] != expected)
                die("retained or copied word differs");
            checksum += target[i]; /* Defined modulo 2^32. */
        }
        draw(argv[4], step, checksum);
        printf("step=%u words=%zu checksum=%08" PRIx32 "\n", step, n, checksum);
        if (fflush(stdout) != 0)
            die("flush progress");
        if (delay)
            pause_ms(delay);
    }
    free(target);
    free(source);
    return 0;
}
