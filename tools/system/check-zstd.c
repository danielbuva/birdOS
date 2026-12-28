/* Two builds of the kernel's zstd decoder must agree on every frame, good or damaged:
 * the same size or error code, the same bytes, and nothing read or written outside the
 * buffers. Both buffers lie against unmapped pages, at their start or at their end.
 * Frames with a dictionary of 700 KB, and those above 512 KB, take another loop (zstd-ahead.patch), which carries
 * out several sequences at once: there a damaged one has to be refused by both, but how is left to them.
 * check-zstd.sh builds it. usage: check-zstd FRAMES SEED TRIES */
#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

struct in { const void *src; size_t size, pos; };
struct out { void *dst; size_t size, pos; };
#define DECODER(p) \
    void *p##_ZSTD_initStaticDCtx(void *, size_t); \
    size_t p##_ZSTD_decompressDCtx(void *, void *, size_t, const void *, size_t); \
    size_t p##_ZSTD_decompress_usingDict(void *, void *, size_t, const void *, size_t, const void *, size_t); \
    void *p##_ZSTD_initStaticDStream(void *, size_t); \
    size_t p##_ZSTD_decompressStream(void *, struct out *, struct in *); \
    size_t p##_ZSTD_estimateDStreamSize(size_t);
DECODER(old)
DECODER(new)
#define ROW(p) { #p, p##_ZSTD_initStaticDCtx, p##_ZSTD_decompressDCtx, p##_ZSTD_decompress_usingDict, \
    p##_ZSTD_initStaticDStream, p##_ZSTD_decompressStream }
static const struct {
    const char *name;
    void *(*start)(void *, size_t);
    size_t (*whole)(void *, void *, size_t, const void *, size_t);
    size_t (*with)(void *, void *, size_t, const void *, size_t, const void *, size_t);
    void *(*start_stream)(void *, size_t);
    size_t (*stream)(void *, struct out *, struct in *);
} decoders[2] = { ROW(old), ROW(new) };

enum { LARGEST = 1 << 20, WHOLE = 0, PIECES = 1, WITH = 2 };
static uint64_t state;
static unsigned long long seed, try;
static int mode;
static const char *running = "nothing";

static uint64_t next(void)
{
    state ^= state << 13;
    state ^= state >> 7;
    state ^= state << 17;
    return state;
}

static int failed(size_t code)
{
    return code > (size_t)-200;
}

static void outside(int number)
{
    char text[160];
    int n = snprintf(text, sizeof(text), "FAIL: %s decoder, signal %d, mode %d, seed %llu, try %llu\n",
                     running, number, mode, seed, try);
    _exit(write(1, text, (size_t)n) == n ? 3 : 4);
}

/* n bytes with an unmapped page on each side */
static uint8_t *guarded(size_t n)
{
    n = (n + 4095) & ~(size_t)4095;
    uint8_t *p = mmap(NULL, n + 8192, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED || mprotect(p + 4096, n, PROT_READ | PROT_WRITE))
        exit(1);
    return p + 4096;
}

/* Damage the frame in one of six ways and return its new size. */
static size_t damage(uint8_t **frame, size_t size, int at_end)
{
    unsigned kind = next() % 6;
    if (kind >= 1 && kind <= 3)
        for (unsigned i = 0; i < kind; i++) {
            size_t at = next() % size;
            if (next() & 1)
                (*frame)[at] ^= (uint8_t)(1u << (next() & 7));
            else
                (*frame)[at] = (uint8_t)next();
        }
    if (kind == 4) {
        size_t at = next() % size, n = 1 + next() % 16;
        for (size_t i = at; i < at + n && i < size; i++)
            (*frame)[i] = (uint8_t)next();
    }
    if (kind == 5) {
        size_t kept = next() % size;
        if (at_end) {
            memmove(*frame + size - kept, *frame, kept);
            *frame += size - kept;
        }
        size = kept;
    }
    return size;
}

static size_t pieces(int i, void *work, size_t work_size, const uint8_t *frame, size_t size,
                     uint8_t *to, size_t room, size_t in_step, size_t out_step)
{
    void *stream = decoders[i].start_stream(work, work_size);
    struct in in = { frame, 0, 0 };
    struct out out = { to, 0, 0 };
    unsigned stuck = 0;
    for (;;) {
        size_t read_before = in.pos, written_before = out.pos;
        if (in.pos == in.size)
            in.size = size - in.size < in_step ? size : in.size + in_step;
        if (out.pos == out.size)
            out.size = room - out.size < out_step ? room : out.size + out_step;
        size_t code = decoders[i].stream(stream, &out, &in);
        if (failed(code))
            return code;
        if (!code)
            return out.pos;
        if (in.pos == read_before && out.pos == written_before && ++stuck > 2)
            return out.pos;
    }
}

int main(int argc, char **argv)
{
    if (argc != 4)
        return 2;
    seed = strtoull(argv[2], NULL, 10);
    state = seed * 0x9e3779b97f4a7c15u + 1;
    unsigned long long tries = strtoull(argv[3], NULL, 10);
    signal(SIGSEGV, outside);
    signal(SIGBUS, outside);
    FILE *file = fopen(argv[1], "rb");
    if (!file || fseek(file, 0, SEEK_END))
        return 1;
    size_t bytes = (size_t)ftell(file);
    uint8_t *all = malloc(bytes);
    rewind(file);
    if (!all || fread(all, 1, bytes, file) != bytes)
        return 1;
    /* frames without and with the dictionary, its offset and size, then offset, packed size and size of each frame */
    const uint32_t *table = (const uint32_t *)(void *)all;
    uint32_t plain = table[0], count = plain + table[1], known_size = table[3];
    const uint8_t *known = all + table[2];
    table += 4;
    size_t work_size = new_ZSTD_estimateDStreamSize(LARGEST) + 4096;
    uint8_t *work = guarded(work_size), *input = guarded(LARGEST + 4096);
    uint8_t *output[2] = { guarded(LARGEST), guarded(LARGEST) };
    /* against the unmapped page behind it, and against the one in front */
    size_t known_room = (known_size + 4095) & ~(size_t)4095;
    uint8_t *behind = guarded(known_room) + known_room - known_size, *front = guarded(known_size);
    memcpy(behind, known, known_size);
    memcpy(front, known, known_size);
    unsigned long long decoded = 0, refused = 0;
    for (try = 0; try < tries; try++) {
        uint32_t which = try < count ? (uint32_t)try : next() % count;
        const uint32_t *row = table + 3 * which;
        size_t size = row[1], room = row[2];
        int at_end = next() & 1;
        uint8_t *frame = at_end ? input + LARGEST + 4096 - size : input;
        memcpy(frame, all + row[0], size);
        /* First every frame as it is. They must decode. */
        if (try >= count) {
            size = damage(&frame, size, at_end);
            if (!(next() & 7))
                room = next() % (room + 1);
        }
        for (mode = which < plain ? WHOLE : WITH; mode <= (which < plain ? PIECES : WITH); mode++) {
            size_t in_step = 1 + next() % (next() & 1 ? 4096 : 64), out_step = 1 + next() % (next() & 1 ? 4096 : 300);
            int far_end = next() & 1;
            size_t code[2];
            uint8_t *to[2];
            for (int i = 0; i < 2; i++) {
                running = decoders[i].name;
                to[i] = at_end ? output[i] + LARGEST - room : output[i];
                memset(to[i], 0xa5, room);
                code[i] = mode == WITH
                    ? decoders[i].with(decoders[i].start(work, work_size), to[i], room, frame, size, far_end ? behind : front, known_size)
                    : mode == PIECES
                    ? pieces(i, work, work_size, frame, size, to[i], room, in_step, out_step)
                    : decoders[i].whole(decoders[i].start(work, work_size), to[i], room, frame, size);
            }
            /* Both write a few bytes too many after a match and overwrite them with the next
             * one. Those of the last match before the damage stay, and may differ. */
            size_t same = 0, last = room;
            while (same < room && to[0][same] == to[1][same])
                same++;
            while (last > same && to[0][last - 1] == to[1][last - 1])
                last--;
            int several = mode == WITH || row[2] > 1 << 19;
            int alike = several && failed(code[0]) ? failed(code[1])
                : code[0] == code[1] && (failed(code[0]) ? last - same <= 32 : same >= code[0]);
            if (!alike ||
                (try < count && code[0] != row[2])) {
                printf("FAIL: seed %llu, try %llu, mode %d: old %zd, new %zd\n", seed, try, mode,
                       (ssize_t)code[0], (ssize_t)code[1]);
                return 1;
            }
            if (failed(code[0]))
                refused++;
            else
                decoded++;
        }
    }
    printf("seed %llu: both decoded %llu and refused %llu alike\n", seed, decoded, refused);
    return fflush(stdout) ? 1 : 0;
}
