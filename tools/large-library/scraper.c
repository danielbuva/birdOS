/* SPDX-License-Identifier: GPL-2.0-or-later */
/* One stage per process. The planner, maker and keeper run in order on
 * this thread. No service, screen, network transfer or other thread runs. */
#include <assert.h>
#include <libproc.h>
#include <pthread.h>
#include <stdint.h>
#include <sys/resource.h>
#include <unistd.h>
#include "../../kernel/rocknix/tests/scraper-host.h"

struct traffic { uint64_t calls, bytes; };
static struct traffic reads, writes;

static ssize_t count(struct traffic *t, ssize_t bytes)
{
    if (bytes > 0)
        t->calls++, t->bytes += (uint64_t)bytes;
    return bytes;
}

/* Count bytes actually transferred. The screen notification has no
 * descriptor here. End the maker loop on its first empty queue. */
#define read(fd, data, n) count(&reads, read(fd, data, n))
#define pread(fd, data, n, at) count(&reads, pread(fd, data, n, at))
#define write(fd, data, n) count(&writes, (fd) < 0 ? -1 : write(fd, data, n))
#define pwrite(fd, data, n, at) count(&writes, pwrite(fd, data, n, at))
#define pthread_cond_wait(cond, mutex) ((void)(stop = true))
#define main scraper_main
#include "bird-scraper.c"
#undef main
#undef pthread_cond_wait
#undef pwrite
#undef write
#undef pread
#undef read

/* Take one look at the rows the app would show, then leave. */
const char *kit_word(const char *english) { return english; }
void kit_page(const char *text) { (void)text; }
void kit_status(const char *text) { (void)text; }
void kit_help(const char *text) { (void)text; }
struct kit_event kit_wait_press(int ms) { (void)ms; return (struct kit_event){ .type = KIT_QUIT }; }
bool kit_list_event(struct kit_list *l, struct kit_event e) { (void)l; (void)e; abort(); }
static uint64_t instructions(void)
{
    struct rusage_info_v4 info;
    assert(!proc_pid_rusage(getpid(), RUSAGE_INFO_V4, (rusage_info_t *)&info));
    return info.ri_instructions;
}

static void report(const char *phase, uint64_t start)
{
    uint64_t end = instructions();
    struct rusage r;
    assert(end > start && !getrusage(RUSAGE_SELF, &r));
    printf("%s %llu %ld %llu %llu %llu %llu %u\n", phase, end - start, r.ru_maxrss / 1024,
           reads.calls, reads.bytes, writes.calls, writes.bytes, list.head->size);
    reads = writes = (struct traffic){0};
}

/* Stop counting when the list reaches the screen, before checking rows. */
static uint64_t missing_start;
static const char *missing_phase;
void kit_list_draw(struct kit_list *l)
{
    report(missing_phase, missing_start);
    assert(l->count == game_count / 10);
    for (int i = 0; i < l->count; i++)
        assert(((int *)l->data)[i] == i * 10);
}

/* Swap two words, and give half the queries a number outside the index. */
static void likeness(int n)
{
    const struct match_system *system = match_system("GBA");
    struct match_answer *answers = calloc((size_t)n, sizeof(*answers));
    assert(system && answers);
    uint64_t start = instructions();
    for (int i = 0; i < n; i++) {
        char query[64];
        snprintf(query, sizeof(query), "Trail Amber %05d", i + (i % 2 ? 50000 : 0));
        answers[i] = match_game(&list, system, query, NULL, NULL);
    }
    report("likeness", start);
    for (int i = 0; i < n; i++) {
        char expected[64];
        snprintf(expected, sizeof(expected), "Amber Trail %05d", i);
        assert(i % 2 ? !answers[i].how : answers[i].how == 'l' &&
               !strcmp(match_name(&list, answers[i].picture), expected));
    }
    free(answers);
}

int main(int argc, char **argv)
{
    assert(argc == 4 && !setenv("HOME", ".", 1));
    const char *phase = argv[1];
    int n = atoi(argv[2]);
    bool requests = !strcmp(phase, "requests"), reopen = !strcmp(phase, "reopen");
    int fd = open("../picture-index.bin", O_RDONLY);
    struct stat st;
    assert(fd >= 0 && !fstat(fd, &st));
    size_t size = (size_t)st.st_size;
    void *data = mmap(NULL, size, PROT_READ, MAP_PRIVATE, fd, 0);
    assert(data != MAP_FAILED && match_open(&list, data, size));
    close(fd);
    if (!strcmp(phase, "likeness")) {
        likeness(n);
        return 0;
    }
    state = ".";
    files = argv[3];
    roms = requests ? "empty" : "local";
    chosen.boxart = chosen.on[S_LIBRETRO] = true;
    for (int i = 0; i < SOURCES; i++)
        chosen.order[i] = i;
    uint64_t start = instructions();
    assert(read_catalog());
    plan(NULL);
    assert(planned && !full && game_count == n);
    if (requests) {
        report(phase, start);
        assert(job_count == n && open_jobs == n && !ready_count);
        int job = 0;
        for (int first = 1; first >= 0; first--)
            for (int i = 0; i < n; i++)
                if ((i % 10 == 0 || i >= n - 36) == first) {
                    char expected[64];
                    snprintf(expected, sizeof(expected), "Amber Trail %05d", i);
                    assert(jobs[job]->game == i && !strcmp(match_name(&list, jobs[job]->name), expected));
                    job++;
                }
        assert(job == n);
        return 0;
    }
    assert(!network_jobs && ready_count == (reopen ? 0 : n));
    if (ready_count)
        maker(NULL);
    made = true;
    keeper(NULL);
    report(phase, start);
    assert(!full && !given_up && !open_jobs && have == n - n / 10 && none == n / 10);
    missing_phase = reopen ? "missing-old" : "missing-new";
    missing_start = instructions();
    assert(show_missing());
    return 0;
}
