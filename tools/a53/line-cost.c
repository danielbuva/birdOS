// SPDX-License-Identifier: GPL-2.0-or-later
/* What does the next line of memory cost, once the one before it has been fetched? For data and for code, each step waiting
 * for the last. Blocks of 512 bytes, visited in a random ring, so nothing but the lines inside a block follow each other.
 *    cc -O2 line-cost.c -o line-cost && ./line-cost [MHZ [MEGABYTES]]      about 10 s, at a fixed clock, nothing else running
 * Prints cycles for a whole block by number and order of its lines; the difference between two rows is the price of a line. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>

enum { BLOCK = 512, LINE = 64 };
static double mhz;
static unsigned blocks;
static uint32_t *order, state = 2463534242u;

static uint32_t any(uint32_t below) { state ^= state << 13; state ^= state >> 17; state ^= state << 5; return state % below; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e6 + t.tv_nsec / 1e3; }

static char *memory(size_t size, int exec)
{
    char *p = mmap(NULL, size + (2 << 20), PROT_READ | PROT_WRITE | (exec ? PROT_EXEC : 0), MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) { perror("memory"); exit(1); }
    p = (char *)(((uintptr_t)p + (2 << 20) - 1) & -(uintptr_t)(2 << 20));
    madvise(p, size, MADV_HUGEPAGE);
    return p;
}

/* The lines of a block in the order of `at`, then the next block of the ring. */
static double data(char *p, const int *at, int n)
{
    for (unsigned i = 0; i < blocks; i++) {
        char *b = p + (size_t)order[i] * BLOCK, *next = p + (size_t)order[(i + 1) % blocks] * BLOCK;
        for (int k = 0; k < n; k++) *(char **)(b + at[k] * LINE) = k + 1 < n ? b + at[k + 1] * LINE : next + at[0] * LINE;
    }
    char *x = p + (size_t)order[0] * BLOCK + at[0] * LINE;
    double best = 1e30;
    for (int r = 0; r < 5; r++) {
        double t = now();
        for (unsigned i = 0; i < blocks * (unsigned)n; i++) x = *(char *volatile *)x;
        t = now() - t;
        if (t < best) best = t;
    }
    return best * mhz / blocks;
}

/* n lines of code run in order, then a jump to the next block. The last block returns. */
static double code(uint32_t *p, int n)
{
    for (unsigned i = 0; i < blocks; i++) {
        uint32_t *b = p + (size_t)order[i] * (BLOCK / 4), *next = p + (size_t)order[(i + 1) % blocks] * (BLOCK / 4);
        int last = (n - 1) * (LINE / 4) + 1;
        for (int k = 0; k < last; k++) b[k] = 0xd503201f; /* nop */
        b[last] = i + 1 < blocks ? 0x14000000 | ((uint32_t)(next - (b + last)) & 0x3ffffff) : 0xd65f03c0;
    }
    __builtin___clear_cache((char *)p, (char *)p + (size_t)blocks * BLOCK);
    double best = 1e30;
    for (int r = 0; r < 5; r++) {
        double t = now();
        ((void (*)(void))(p + (size_t)order[0] * (BLOCK / 4)))();
        t = now() - t;
        if (t < best) best = t;
    }
    return best * mhz / blocks;
}

int main(int argc, char **argv)
{
    static const struct { const char *name; int n, at[8]; } ways[] = {
        {"one line", 1, {0}}, {"and the next", 2, {0, 1}}, {"and the one before", 2, {1, 0}}, {"and the next but one", 2, {0, 2}},
        {"and one 5 away", 2, {0, 5}}, {"3 in order", 3, {0, 1, 2}}, {"4 in order", 4, {0, 1, 2, 3}}, {"8 in order", 8, {0, 1, 2, 3, 4, 5, 6, 7}}};
    mhz = argc > 1 ? atof(argv[1]) : 1416;
    size_t size = (size_t)(argc > 2 ? atoi(argv[2]) : 16) << 20;
    blocks = size / BLOCK;
    order = malloc(blocks * sizeof *order);
    if (!order) return 1;
    for (unsigned i = 0; i < blocks; i++) order[i] = i;
    for (unsigned i = blocks - 1; i; i--) { unsigned j = any(i + 1), t = order[i]; order[i] = order[j]; order[j] = t; }
    char *p = memory(size, 0);
    for (unsigned w = 0; w < sizeof ways / sizeof *ways; w++) printf("data, %s: %.0f cycles\n", ways[w].name, data(p, ways[w].at, ways[w].n));
    uint32_t *c = (uint32_t *)memory(size, 1);
    for (int n = 1; n <= 8; n++) printf("code, %d lines in order: %.0f cycles\n", n, code(c, n));
    return 0;
}
