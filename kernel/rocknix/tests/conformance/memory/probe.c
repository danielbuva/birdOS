// Original normal-operation diagnostic; Linux/POSIX public interfaces only.
#define _GNU_SOURCE
#include <fcntl.h>
#include <inttypes.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

enum { ANON_PAGES = 32, MAX_PAGE = 65536, ALIGN = 64,
       ROUNDS = 128, WORDS = 257, FILE_BYTES = 3 * MAX_PAGE };

static void require(int condition, const char *stage)
{
    if (!condition) {
        fprintf(stderr, "memory diagnostic: %s\n", stage);
        exit(1);
    }
}

static void anonymous_pages(size_t page)
{
    size_t n = page * ANON_PAGES;
    void *mapping = mmap(NULL, n, PROT_READ | PROT_WRITE,
                         MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    require(mapping != MAP_FAILED, "anonymous mmap");
    volatile unsigned char *p = mapping;
    // Only touch valid mapped bytes, without forcing any particular fault path.
    for (size_t i = 0; i < n; ++i)
        require(p[i] == 0, "anonymous initial zero");
    // Alternate the order of pages and write the entire page.
    for (size_t k = 0; k < ANON_PAGES; ++k) {
        size_t j = k % 2 ? ANON_PAGES - 1 - k / 2 : k / 2;
        for (size_t o = 0; o < page; ++o)
            p[j * page + o] = (unsigned char)(o * 13 + j * 19 + 7);
    }
    uint64_t sum = 0;
    for (size_t i = 0; i < n; ++i) {
        unsigned char got = p[i];
        require(got == (unsigned char)((i % page) * 13 + (i / page) * 19 + 7),
                "anonymous readback");
        sum += got;
    }
    require(munmap(mapping, n) == 0, "anonymous unmap");
    printf("anonymous_bytes=%zu\nanonymous_sum=%" PRIu64 "\n", n, sum);
}

static unsigned char source_byte(size_t i)
{
    return (unsigned char)(i * 37 + i / 7 + 11);
}

static void copies(void)
{
    static const size_t sizes[] = {1, 2, 3, 7, 8, 15, 16, 17,
        31, 32, 33, 63, 64, 65, 127, 128, 129, 257, 1023,
        4095, 4096, 4097, 8193};
    const size_t cap = 8193 + 3 * ALIGN;
    void *source = NULL, *target = NULL;
    require(posix_memalign(&source, ALIGN, cap) == 0, "source allocation");
    require(posix_memalign(&target, ALIGN, cap) == 0, "target allocation");
    unsigned char *src = source, *dst = target;
    for (size_t i = 0; i < cap; ++i)
        src[i] = source_byte(i);
    uint64_t sum = 0, cases = 0, copied_bytes = 0;
    for (size_t k = 0; k < sizeof sizes / sizeof sizes[0]; ++k) {
        size_t n = sizes[k];
        for (size_t s = 0; s < ALIGN; ++s) {
            for (size_t d = 0; d < ALIGN; ++d) {
                unsigned char *p = dst + ALIGN + d;
                const unsigned char *q = src + ALIGN + s;
                memset(p - ALIGN, 0xA5, n + 2 * ALIGN);
                require(memcpy(p, q, n) == p, "copy return");
                for (size_t i = 0; i < n; ++i) {
                    require(p[i] == source_byte(ALIGN + s + i), "copy bytes");
                    sum += p[i];
                }
                for (size_t i = 0; i < ALIGN; ++i)
                    require((p - ALIGN)[i] == 0xA5 && p[n + i] == 0xA5,
                            "adjacent copy bytes");
                ++cases;
                copied_bytes += n;
            }
        }
    }
    for (size_t i = 0; i < cap; ++i)
        require(src[i] == source_byte(i), "source retained");
    free(target);
    free(source);
    printf("copy_cases=%" PRIu64 "\ncopy_bytes=%" PRIu64 "\ncopy_sum=%" PRIu64 "\n",
           cases, copied_bytes, sum);
}

struct sharing {
    pthread_barrier_t barrier;
    uint32_t lanes[2][WORDS];
    uint64_t sums[2];
    int pinned[2], cpu[2];
};

struct worker {
    struct sharing *shared;
    unsigned id;
};

static void synchronize(pthread_barrier_t *barrier)
{
    int rc = pthread_barrier_wait(barrier);
    require(rc == 0 || rc == PTHREAD_BARRIER_SERIAL_THREAD, "barrier wait");
}

static uint32_t word(unsigned id, unsigned round, unsigned index)
{
    return 1 + id * 1000000u + round * 1009u + index * 17u;
}

static void *share_worker(void *arg)
{
    struct worker *w = arg;
    struct sharing *s = w->shared;
    unsigned id = w->id;
    if (s->cpu[id] >= 0) {
        cpu_set_t set;
        CPU_ZERO(&set);
        CPU_SET(s->cpu[id], &set);
        if (pthread_setaffinity_np(pthread_self(), sizeof set, &set) == 0) {
            cpu_set_t actual;
            CPU_ZERO(&actual);
            s->pinned[id] = pthread_getaffinity_np(pthread_self(), sizeof actual,
                    &actual) == 0 && CPU_COUNT(&actual) == 1 &&
                CPU_ISSET(s->cpu[id], &actual);
        }
    }
    uint64_t seen = 0;
    for (unsigned r = 0; r < ROUNDS; ++r) {
        for (unsigned i = 0; i < WORDS; ++i)
            s->lanes[id][i] = word(id, r, i);
        synchronize(&s->barrier);
        // Publish the whole lane before its peer reads. The second barrier
        // keeps each producer from rewriting its lane during a peer read.
        for (unsigned i = 0; i < WORDS; ++i) {
            uint32_t got = s->lanes[1 - id][i];
            require(got == word(1 - id, r, i), "peer payload order");
            seen += got;
        }
        synchronize(&s->barrier);
    }
    s->sums[id] = seen;
    return NULL;
}

static void sharing(void)
{
    struct sharing s = {0};
    s.cpu[0] = s.cpu[1] = -1;
    cpu_set_t eligible;
    CPU_ZERO(&eligible);
    // Optional: use two distinct eligible logical CPUs. A restricted runner
    // may permit just one; then still test synchronization but don't claim
    // cross-CPU placement.
    if (sched_getaffinity(0, sizeof eligible, &eligible) == 0) {
        unsigned n = 0;
        for (int i = 0; i < CPU_SETSIZE && n < 2; ++i)
            if (CPU_ISSET(i, &eligible))
                s.cpu[n++] = i;
    }
    require(pthread_barrier_init(&s.barrier, NULL, 2) == 0, "barrier initialization");
    pthread_t threads[2];
    struct worker workers[2] = {{&s, 0}, {&s, 1}};
    for (unsigned i = 0; i < 2; ++i)
        require(pthread_create(&threads[i], NULL, share_worker, &workers[i]) == 0,
                "worker creation");
    for (unsigned i = 0; i < 2; ++i)
        require(pthread_join(threads[i], NULL) == 0, "worker join");
    require(pthread_barrier_destroy(&s.barrier) == 0, "barrier destruction");
    printf("peer_reads=%u\npeer0_sum=%" PRIu64 "\npeer1_sum=%" PRIu64
           "\ndistinct_cpu_affinity=%d\n",
           2u * ROUNDS * WORDS, s.sums[0], s.sums[1],
           s.pinned[0] && s.pinned[1] && s.cpu[0] != s.cpu[1]);
}

static void file_pages(size_t page, const char *path)
{
    // Caller supplies a new disposable *regular file* of fixed known length.
    int fd = open(path, O_RDWR | O_NOFOLLOW);
    require(fd >= 0, "fixture open");
    struct stat st;
    require(fstat(fd, &st) == 0 && S_ISREG(st.st_mode) &&
            st.st_size == FILE_BYTES, "fixture kind/size");
    const size_t n = 3 * page;
    void *mapping = mmap(NULL, n, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    require(mapping != MAP_FAILED, "fixture mmap");
    volatile unsigned char *p = mapping;
    for (size_t i = 0; i < n; ++i)
        require(p[i] == 0x3c, "fixture initial bytes");
    for (size_t i = 0; i < n; ++i)
        p[i] = (unsigned char)(17 * i + 31 * (i / page) + 0x4d);
    require(msync(mapping, n, MS_SYNC) == 0, "completed mapped-file sync");
    require(munmap(mapping, n) == 0, "fixture unmap");
    require(fsync(fd) == 0, "completed fixture fsync");
    require(close(fd) == 0, "fixture close");
    printf("mapped_bytes=%zu\n", n);
}

int main(int argc, char **argv)
{
    require(argc == 2, "expected disposable fixture path");
    long page = sysconf(_SC_PAGESIZE);
    require(page > 0 && page <= MAX_PAGE, "supported page size");
    printf("page_bytes=%ld\n", page);
    anonymous_pages((size_t)page);
    copies();
    sharing();
    file_pages((size_t)page, argv[1]);
    return 0;
}
