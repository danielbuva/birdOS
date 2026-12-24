// SPDX-License-Identifier: GPL-2.0-or-later
/* How long does a kernel take to unpack while the card sends it? docs/BOOT_TECHNIQUES.md#brotli
 *
 *   unpack-race ZSTD BROTLI0 BROTLI1 [MB/s [RUNS]]
 *
 * All three hold the same Image (after branch.py): one zstd frame, or two Brotli
 * halves for two cores. Bytes become readable at the card's pace, the two
 * halves taking turns in 64 KiB pieces, as a file laid out for it would. Prints
 * for each way the time to the last byte unpacked and how long after the last
 * byte from the card that was, and the time with everything in memory. Writes nothing.
 */
#define _GNU_SOURCE
#define ZSTD_STATIC_LINKING_ONLY
#include <brotli/decode.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <zstd.h>

#define PIECE 65536u
#define ROOM (24u << 20)

struct job {
    unsigned char *in, *out;
    size_t size, done;
    int core, lane, lanes, brotli, bad;
    double end;
};

static double rate, start; /* bytes for each second (0: all there), seconds */

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

static unsigned char *load(const char *name, size_t *size)
{
    FILE *file = fopen(name, "rb");
    unsigned char *data = malloc(ROOM);
    if (!file || !data) { perror(name); exit(1); }
    *size = fread(data, 1, ROOM, file);
    fclose(file);
    return data;
}

/* Bytes of this lane that the card has sent. Lanes take turns, one piece each. */
static size_t arrived(const struct job *job)
{
    if (rate == 0) return job->size;
    size_t all = (size_t)((now() - start) * rate), turn = (size_t)job->lanes * PIECE;
    size_t rest = all % turn, before = (size_t)job->lane * PIECE, mine = all / turn * PIECE;
    if (rest > before) mine += rest - before < PIECE ? rest - before : PIECE;
    return mine < job->size ? mine : job->size;
}

static void *unpack(void *argument)
{
    struct job *job = argument;
    cpu_set_t set;
    size_t used = 0;
    CPU_ZERO(&set);
    CPU_SET(job->core, &set);
    sched_setaffinity(0, sizeof set, &set);
    BrotliDecoderState *b = job->brotli ? BrotliDecoderCreateInstance(NULL, NULL, NULL) : NULL;
    ZSTD_DStream *z = job->brotli ? NULL : ZSTD_createDStream();
    ZSTD_outBuffer to = {job->out, ROOM, 0};
    if (z) ZSTD_DCtx_setParameter(z, ZSTD_d_stableOutBuffer, 1), ZSTD_DCtx_setParameter(z, ZSTD_d_windowLogMax, 27);
    while (used < job->size) {
        size_t have = arrived(job);
        /* A block at a time, as the loader takes the card's reads. */
        if (have - used < PIECE && have != job->size) { sched_yield(); continue; }
        if (job->brotli) {
            size_t in = have - used, left = ROOM - job->done;
            const unsigned char *next = job->in + used;
            unsigned char *o = job->out + job->done;
            BrotliDecoderResult r = BrotliDecoderDecompressStream(b, &in, &next, &left, &o, NULL);
            used = have - in;
            job->done = ROOM - left;
            if (r == BROTLI_DECODER_RESULT_SUCCESS) break;
            if (r != BROTLI_DECODER_RESULT_NEEDS_MORE_INPUT) { job->bad = 1; break; }
        } else {
            ZSTD_inBuffer from = {job->in, have, used};
            size_t r = ZSTD_decompressStream(z, &to, &from);
            used = from.pos;
            if (ZSTD_isError(r)) { job->bad = 1; break; }
            if (!r) break;
        }
    }
    if (z) job->done = to.pos;
    job->end = now();
    if (b) BrotliDecoderDestroyInstance(b);
    ZSTD_freeDStream(z);
    return NULL;
}

/* Both halves go one after the other when there is only one core for them. */
static double run(struct job *jobs, int count, int cores)
{
    pthread_t threads[2];
    double end = 0;
    start = now();
    for (int i = 0; i < count; i++) {
        jobs[i].done = 0, jobs[i].core = 1 + i % cores, jobs[i].lane = i, jobs[i].lanes = count;
        if (cores == 1) unpack(&jobs[i]);
        else pthread_create(&threads[i], NULL, unpack, &jobs[i]);
    }
    for (int i = 0; i < count; i++) {
        if (cores > 1) pthread_join(threads[i], NULL);
        if (jobs[i].bad) { puts("a file does not unpack"); exit(1); }
        if (jobs[i].end > end) end = jobs[i].end;
    }
    return (end - start) * 1e3;
}

static int up(const void *a, const void *b) { return (*(double *)a > *(double *)b) - (*(double *)a < *(double *)b); }

int main(int count, char **names)
{
    struct job z = {.brotli = 0}, b[2] = {{.brotli = 1}, {.brotli = 1}};
    double pace = count > 4 ? atof(names[4]) * 1e6 : 23.8e6, times[64];
    int runs = count > 5 ? atoi(names[5]) : 9;
    if (count < 4 || runs < 1 || runs > 64) { fputs("unpack-race ZSTD BROTLI0 BROTLI1 [MB/s [RUNS]]\n", stderr); return 2; }
    z.in = load(names[1], &z.size), b[0].in = load(names[2], &b[0].size), b[1].in = load(names[3], &b[1].size);
    /* Touch every page now, so no run pays for them. */
    z.out = malloc(ROOM), b[0].out = malloc(ROOM), b[1].out = malloc(ROOM);
    memset(z.out, 1, ROOM), memset(b[0].out, 1, ROOM), memset(b[1].out, 1, ROOM);
    static const char *const names_of[] = {"zstd, one core", "Brotli, one core", "Brotli, two cores"};
    for (int paced = 0; paced < 2; paced++)
        for (int way = 0; way < 3; way++) {
            if (paced && way == 1) continue; /* lanes that take turns need both cores */
            rate = paced ? pace : 0;
            double read = (way ? b[0].size + b[1].size : z.size) / pace * 1e3;
            for (int i = 0; i < runs; i++) times[i] = way ? run(b, 2, way) : run(&z, 1, 1);
            qsort(times, runs, sizeof *times, up);
            printf("%-18s %s median %.1f ms (%.1f to %.1f)", names_of[way], paced ? "while reading" : "in memory    ",
                times[runs / 2], times[0], times[runs - 1]);
            if (paced) printf(", read %.1f, waits %.1f after it", read, times[runs / 2] - read);
            putchar('\n');
        }
    if (z.done != b[0].done + b[1].done || memcmp(z.out, b[0].out, b[0].done) || memcmp(z.out + b[0].done, b[1].out, b[1].done)) {
        puts("the ways differ");
        return 1;
    }
    puts("same bytes from every way");
    return 0;
}
