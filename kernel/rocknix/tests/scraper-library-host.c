// SPDX-License-Identifier: GPL-2.0-or-later
/* Run the scraper's own planner and store one step at a time. No network,
 * worker threads or handheld. Only the generated files in this directory. */
#define _GNU_SOURCE
#include <assert.h>
#ifdef __APPLE__
/* Linux calls in the unused screen and service entry points. */
#define pipe2(a, b) pipe(a)
#define eventfd(a, b) (-1)
#define SYS_ioprio_set 0
#define sched_setscheduler(a, b, c) ((void)0)
#define st_mtim st_mtimespec
#define explicit_bzero(b, n) memset((b), 0, (n))
#define SOCK_NONBLOCK 0
#define SOCK_CLOEXEC 0
#endif
#include <unistd.h>
#include <errno.h>

static ssize_t bytes_left = -1;
static ssize_t card_pwrite(int fd, const void *data, size_t size, off_t offset)
{
    if (!bytes_left)
        return errno = ENOSPC, -1;
    if (bytes_left > 0 && size > (size_t)bytes_left)
        size = (size_t)bytes_left;
    ssize_t n = pwrite(fd, data, size, offset);
    if (bytes_left > 0 && n > 0)
        bytes_left -= n;
    return n;
}

#define pwrite card_pwrite
#define main scraper_main
#include "bird-scraper.c"
#undef main
#undef pwrite

static void sharing(void)
{
    enum { N = 5000 };
    game_count = N;
    system_count = 2;
    shots = true;
    games = calloc(2 * N, sizeof(*games));
    systems = calloc(4, sizeof(*systems));
    int *seen = calloc(wanted_buckets(), sizeof(*seen));
    assert(games && systems && seen);
    for (int s = 0; s < 4; s++) {
        char name[20];
        snprintf(name, sizeof(name), "system-%d", s);
        assert(store_open(&systems[s].store, ".", name));
    }
    for (int i = 0; i < 2 * N; i++)
        games[i] = (struct game){ .hash = (unsigned)i + 1, .next = -1, .place = -1, .system = (i & 1) + 2 * (i >= N) };

    /* A simple scan for each request. Some pictures collide in the lookup
     * table, some are the same across systems, and the queue grows twice. */
    unsigned seed = 123;
    for (int i = 0; i < 2 * N; i++) {
        seed = seed * 1664525u + 1013904223u;
        struct job j = { .system = games[i].system, .picture = (seed >> 8) % 800 + (i % 3) * wanted_buckets() };
        /* answer_wish can add a held fallback directly to the queue.
         * It must not move the links or become a shared request. */
        if (!(i % 71)) {
            struct job *held = malloc(sizeof(*held));
            assert(held);
            *held = j;
            held->set = -1;
            assert(push(&jobs, &job_count, &job_room, held));
        }
        int before = job_count, same = -1;
        for (int k = before - 1; k >= 0; k--)
            if (jobs[k]->set >= 0 && jobs[k]->picture == j.picture && jobs[k]->system == j.system) {
                same = k;
                break;
            }
        int previous = same < 0 ? -1 : jobs[same]->game;
        want(&j, i, seen);
        assert(job_count == before + (same < 0));
        assert(jobs[same < 0 ? before : same]->game == i && games[i].next == previous);
    }
    assert(job_count > 2048);
    free(seen);
}

static void completed(void)
{
    game_count = 9;
    games = calloc((size_t)game_count, sizeof(*games));
    systems = calloc(1, sizeof(*systems));
    int *seen = calloc(wanted_buckets(), sizeof(*seen));
    assert(games && systems && seen && store_open(&systems[0].store, ".", "completed"));
    for (int g = 0; g < game_count; g++)
        games[g] = (struct game){ .hash = (unsigned)g + 1, .next = -1, .place = -1 };
    for (int i = 0; i < 3; i++) {
        struct job j = { .picture = 100u + (unsigned)i };
        struct art_entry image = { .picture = j.picture, .width = 4, .height = 4 };
        want(&j, i * 3, seen);
        struct job *first = jobs[job_count - 1];
        if (i == 1)
            image.width = 0;
        finish(first, &image, i == 2);
        int before = job_count;
        want(&j, i * 3 + 1, seen);
        want(&j, i * 3 + 2, seen);
        /* Successful jobs can be shared after the fact. Missing and failed
         * pictures are tried again and the two callers share that retry. */
        assert(job_count == before + (i != 0));
        if (i) {
            assert(games[i * 3 + 2].next == i * 3 + 1);
            image.width = 4;
            finish(jobs[job_count - 1], &image, false);
        }
        assert(games[i * 3 + 1].settled && games[i * 3 + 2].settled);
    }
    assert(!open_jobs && have == 7 && none == 1 && given_up == 1);
    free(seen);
}

static void waiting_pictures(void)
{
    enum { N = 10000 };
    struct job *line = calloc(N, sizeof(*line));
    assert(line);
    int head = 0;
    for (int i = 0; i < N; i++) {
        queue_ready(&line[i]);
        if (i % 3 == 0)
            assert(take_ready() == &line[head++]);
        assert(ready_count == i + 1 - head);
    }
    while (head < N)
        assert(take_ready() == &line[head++]);
    assert(!ready && !ready_count);
    free(line);

    /* After an empty queue, a local picture from the planner still arrives
     * first. The next maker can take a downloaded picture while it works. */
    game_count = 1;
    games = calloc(1, sizeof(*games));
    systems = calloc(1, sizeof(*systems));
    int *seen = calloc(wanted_buckets(), sizeof(*seen));
    assert(games && systems && seen && store_open(&systems[0].store, ".", "local"));
    struct job local = { .file = strdup("own.png") }, downloaded = { 0 };
    assert(local.file);
    want(&local, 0, seen);
    queue_ready(&downloaded);
    assert(ready_count == 2 && open_jobs == 1 && !network_jobs);
    struct job *first = take_ready();
    assert(first->file && !strcmp(first->file, "own.png"));
    assert(take_ready() == &downloaded && !ready_count && !ready);
    free(seen);
}

static void missing(void)
{
    enum { N = 3600 };
    game_count = 2 * N;
    system_count = 2;
    games = calloc(2 * N, sizeof(*games));
    systems = calloc(2, sizeof(*systems));
    assert(games && systems);
    for (int i = 0; i < 2; i++) {
        struct store *s = &systems[i].store;
        systems[i].first = i * N, systems[i].count = N;
        assert(store_open(s, ".", i ? "second" : "first"));
        /* Old sorted entries, including a game that has left the card. */
        for (int k = 0; k <= N; k += 2) {
            struct art_entry e = { .game = (unsigned)k + 1, .width = k % 8 ? 4 : 0 };
            int at = -1;
            assert(store_set(s, &e, &at));
        }
        s->old = s->count;
        /* Some old entries now have a picture, some are missing, and
         * others were added this run, in an order unrelated to the hash. */
        for (int k = 0; k < N; k++) {
            int g = i * N + k;
            unsigned key = ((unsigned)k * 703 + (unsigned)i) % N + 1;
            games[g] = (struct game){ .hash = key, .system = i, .place = -1 };
            if (k % 5)
                continue;
            struct art_entry e = { .game = key, .width = k % 3 ? 4 : 0 };
            assert(store_set(s, &e, &games[g].place));
        }
    }
    int rows[2 * N], count = missing_rows(rows), n = 0;
    for (int g = 0; g < game_count; g++) {
        struct store *s = &systems[games[g].system].store;
        unsigned i = 0;
        while (i < s->count && (s->entry[i].game != games[g].hash || !s->entry[i].width))
            i++;
        if (i == s->count)
            assert(n < count && rows[n++] == g);
    }
    assert(n && n == count && n < game_count);
}

static void priorities(const char *which)
{
    state = ".";
    if (!strcmp(which, "invalid")) {
        assert(!read_catalog());
        return;
    }
    if (!strcmp(which, "one"))
        strcpy(chosen.system, "GBA");
    assert(read_catalog());
    mark_first("favorites.txt");
    mark_first("recent.txt");
    for (int i = 0; i < game_count; i++)
        if (games[i].first)
            puts(games[i].path);
}

static void selected(const char *wanted)
{
    state = ".";
    strcpy(chosen.system, wanted);
    assert(read_catalog());
    assert(every_count == 4 && !strcmp(every[0], "A2600") && !strcmp(every[1], "GB") &&
           !strcmp(every[2], "GBA") && !strcmp(every[3], "GG"));
    assert(!strcmp(wanted, "GB") ? !strcmp(chosen.system, "GB") : !*chosen.system);
    for (int s = 0, at = 0; s < system_count; s++) {
        assert(systems[s].first == at);
        for (int i = 0; i < systems[s].count; i++, at++) {
            assert(games[at].system == s && games[at].hash == art_hash(games[at].path));
            puts(games[at].path);
        }
    }
}

static void blocked(void)
{
    files = state = ".";
    system_count = 3;
    systems = calloc(3, sizeof(*systems));
    assert(systems);
    strcpy(systems[0].directory, "ok");
    strcpy(systems[1].directory, "blocked");
    strcpy(systems[2].directory, "later");
    assert(!mkdir("blocked.pix", 0755));
    plan(NULL);
    assert(systems[0].open && !systems[1].open && !systems[2].open);
    assert(planned && !open_jobs && full && stop);
}

static void short_write(void)
{
    unsigned char blocks[16] = { 0 };
    struct art_entry e = { .game = 101, .picture = 102, .width = 4, .height = 4 };
    int place = -1;
    system_count = 1;
    systems = calloc(1, sizeof(*systems));
    assert(systems);
    struct store *s = &systems[0].store;
    assert(store_open(s, ".", "short"));
    systems[0].open = true;
    assert(store_add(s, blocks, sizeof(blocks), &e));
    assert(store_set(s, &e, &place) && store_keep(s));
    assert(s->serial == 1);

    /* Hit the last few bytes of free space halfway through a picture. */
    bytes_left = 3;
    e.game = 201, e.picture = 202;
    assert(!store_add(s, blocks, sizeof(blocks), &e) && errno == ENOSPC);
    assert(!s->dirty);
    bytes_left = -1;
    assert(store_add(s, blocks, sizeof(blocks), &e));
    place = -1;
    assert(store_set(s, &e, &place));

    /* The last write of a run can also fail inside the next table. */
    bytes_left = sizeof(struct art_head) + 3;
    made = true;
    keeper(NULL);
    assert(full && stop && s->dirty && s->serial == 1);
    store_close(s);

    struct store retry;
    bytes_left = -1;
    assert(store_open(&retry, ".", "short") && retry.count == 1);
    assert(store_find(&retry, 101) && !store_find(&retry, 201));
    place = -1;
    assert(store_add(&retry, blocks, sizeof(blocks), &e));
    assert(store_set(&retry, &e, &place) && store_keep(&retry) && retry.serial == 2);
    store_close(&retry);
    struct store check;
    assert(store_open(&check, ".", "short") && check.count == 2);
    assert(store_find(&check, 101) && store_find(&check, 201));
    store_close(&check);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "sharing"))
        sharing();
    else if (!strcmp(argv[1], "completed"))
        completed();
    else if (!strcmp(argv[1], "queue"))
        waiting_pictures();
    else if (!strcmp(argv[1], "missing"))
        missing();
    else if (!strcmp(argv[1], "all") || !strcmp(argv[1], "one") || !strcmp(argv[1], "invalid"))
        priorities(argv[1]);
    else if (!strcmp(argv[1], "GB") || !strcmp(argv[1], "gone"))
        selected(argv[1]);
    else if (!strcmp(argv[1], "blocked"))
        blocked();
    else if (!strcmp(argv[1], "short"))
        short_write();
    else
        return 2;
    return 0;
}
