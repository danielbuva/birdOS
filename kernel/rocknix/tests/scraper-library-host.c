// SPDX-License-Identifier: GPL-2.0-or-later
/* Run the scraper's own planner and store one step at a time. No network,
 * worker threads or handheld. Only the generated files in this directory. */
#define _GNU_SOURCE
#include <assert.h>
#include "scraper-host.h"
#include <unistd.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

static size_t fail_allocation, watch_allocation;
static void *watched_job;
static void card_free(void *data)
{
    if (data == watched_job)
        watched_job = NULL;
    free(data);
}

static void *card_calloc(size_t count, size_t size)
{
    if (fail_allocation && count * size == fail_allocation)
        return errno = ENOMEM, NULL;
    return calloc(count, size);
}

static void *card_malloc(size_t size)
{
    if (fail_allocation && size == fail_allocation)
        return errno = ENOMEM, NULL;
    void *memory = malloc(size);
    if (watch_allocation && size == watch_allocation)
        watched_job = memory;
    return memory;
}

static void *card_realloc(void *p, size_t size)
{
    if (fail_allocation && size == fail_allocation)
        return errno = ENOMEM, NULL;
    return realloc(p, size);
}

static char *card_strdup(const char *s)
{
    if (fail_allocation && strlen(s) + 1 == fail_allocation)
        return errno = ENOMEM, NULL;
    return strdup(s);
}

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

#define calloc card_calloc
#define free card_free
#define malloc card_malloc
#define realloc card_realloc
#define strdup card_strdup
#define pwrite card_pwrite
#define pthread_cond_wait(cond, mutex) ((void)(stop = true)) /* one maker, no other producer */
#ifdef __APPLE__
/* Darwin has no monotonic condition attributes. Only scraper_main
 * starts the lock keeper. Fail loudly if a library test starts it. */
#define pthread_condattr_setclock(attr, clock) (abort(), ENOTSUP)
#endif
#define main scraper_main
#include "bird-scraper.c"

/* The screen is not built here; a word is itself. */
const char *kit_word(const char *english) { return english; }
#undef main
#ifdef __APPLE__
#undef pthread_condattr_setclock
#endif
#undef pthread_cond_wait
#undef pwrite
#undef strdup
#undef realloc
#undef malloc
#undef free
#undef calloc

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

static void allocations(void)
{
    system_count = 1;
    game_count = 6;
    games = calloc(7, sizeof(*games));
    systems = calloc(1, sizeof(*systems));
    int *seen = calloc(wanted_buckets(), sizeof(*seen));
    assert(games && systems && seen && store_open(&systems[0].store, ".", "allocations"));
    for (int i = 0; i < 7; i++)
        games[i] = (struct game){ .hash = (unsigned)i + 1, .next = -1, .place = -1 };
    struct job request = { .picture = 12 };
    fail_allocation = sizeof(request);
    want(&request, 0, seen);
    assert(given_up == 1 && !open_jobs && !job_count);
    /* The job fits, but adding it to the download queue does not. */
    watch_allocation = sizeof(request);
    fail_allocation = 32 * sizeof(*jobs);
    want(&request, 1, seen);
    assert(given_up == 2 && !watched_job && !job_count && !open_jobs);
    assert(!seen[request.picture % wanted_buckets()]);
    watch_allocation = 0;

    /* Do not treat a failed local request as a network request. */
    char file[] = "own.png";
    struct job local = { .picture = 99, .file = file, .set = -1 };
    fail_allocation = sizeof(local) + sizeof(file);
    want(&local, 2, seen);
    assert(given_up == 3 && !network_jobs && !ready_count && !open_jobs);
    fail_allocation = sizeof(request);
    wish_for(3, &request, true, false);
    assert(given_up == 4 && !wishes && !wishes_left && !open_jobs);
    fail_allocation = sizeof(struct wish);
    wish_for(4, NULL, true, false);
    assert(given_up == 5 && !wishes && !open_jobs);
    /* Missing details or a screenshot must not count the same game twice. */
    wish_for(4, NULL, false, true);
    fail_allocation = sizeof(request);
    want(&request, 6, seen);
    fail_allocation = 3 * sizeof(*systems);
    assert(!add_shots() && extras_failed == 3 && given_up == 5);
    /* A later request for the same picture can still succeed. */
    fail_allocation = 0;
    want(&request, 5, seen);
    assert(job_count == 1 && open_jobs == 1 && jobs[0]->game == 5);
    finish(jobs[0], &(struct art_entry){ .picture = 12, .width = 4, .height = 4 }, false);
    assert(have == 1 && given_up == 5 && !open_jobs);
    wish_for(0, &request, true, false);
    request.picture = 42;
    assert(wishes && wishes->libretro->picture == 12 && open_jobs == 1 && wishes_left == 1);
    free(seen);
}

static void local_memory(void)
{
    files = state = roms = ".";
    struct locals local = {0};
    fail_allocation = sizeof("own.png");
    local_add(&local, 1, "own.png", 0);
    assert(local.failed && !local.count);
    free(local.item);

    /* An incomplete list should never cause downloads over local art. */
    assert(!mkdir("local-test", 0755) && !mkdir("local-test/images", 0755));
    const char *path = "local-test/images/own.png";
    int fd = open(path, O_WRONLY | O_CREAT | O_EXCL, 0644);
    assert(fd >= 0 && write(fd, "test pixels", 11) == 11 && !close(fd));
    system_count = game_count = 1;
    systems = calloc(1, sizeof(*systems));
    games = calloc(1, sizeof(*games));
    assert(systems && games);
    strcpy(systems[0].directory, "local-test");
    systems[0].count = 1;
    games[0] = (struct game){ .path = "/storage/roms/local-test/own.zip", .hash = 1, .place = -1, .next = -1 };
    fail_allocation = 256 * sizeof(struct local);
    plan(NULL);
    assert(planned && given_up == 1 && !open_jobs && !network_jobs && !ready_count && !games[0].settled);

    /* If reading the file runs out of memory, do not remember it as broken. */
    int seen[3] = {0};
    struct job request = { .file = "local-test/images/own.png", .picture = 90, .set = -1 };
    fail_allocation = 12;
    want(&request, 0, seen);
    assert(ready_count == 1 && open_jobs == 1);
    maker(NULL);
    assert(given_up == 2 && !none && !open_jobs && !systems[0].store.count);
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
    game_count = 3;
    games = calloc(3, sizeof(*games));
    systems = calloc(1, sizeof(*systems));
    int *seen = calloc(wanted_buckets(), sizeof(*seen));
    assert(games && systems && seen && store_open(&systems[0].store, ".", "local"));
    for (int i = 0; i < 3; i++)
        games[i] = (struct game){ .hash = (unsigned)i + 1, .next = -1, .place = -1 };
    char path[] = "own.png";
    struct job local = { .file = path }, *downloaded = calloc(1, sizeof(*downloaded));
    assert(downloaded);
    want(&local, 0, seen);
    path[0] = 'x';
    downloaded->game = 1, downloaded->set = -1;
    queue_ready(downloaded);
    open_jobs++, network_jobs++;
    assert(ready_count == 2 && open_jobs == 2 && network_jobs == 1);
    struct job *first = take_ready();
    assert(first->file && !strcmp(first->file, "own.png"));
    assert(take_ready() == downloaded && !ready_count && !ready);

    /* A maker owns these two jobs. Only the request in jobs[] must stay
     * available to the planner after the maker is finished. */
    struct art_entry image = { .width = 4, .height = 4 };
    watched_job = first;
    finish(first, &image, false);
    assert(!watched_job);
    watched_job = downloaded;
    finish(downloaded, &image, true);
    assert(!watched_job && !open_jobs && network_done == 1);
    struct job request = { .picture = 201 };
    want(&request, 2, seen);
    assert(job_count == 1);
    watched_job = jobs[0];
    finish(jobs[0], &image, false);
    assert(watched_job && jobs[0]->over && !open_jobs);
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
    /* One system's files can't be opened: it alone waits, and the run is to be
     * done again. With none that opens, there is nothing to do. */
    games = calloc(2, sizeof(*games));
    games[0] = (struct game){ .path = "/storage/roms/blocked/a.x", .system = 1, .next = -1, .place = -1 };
    systems[1].count = systems[2].first = game_count = 1;
    assert(!mkdir("blocked.pix", 0755));
    plan(NULL);
    assert(systems[0].open && !systems[1].open && systems[2].open);
    assert(planned && !open_jobs && !full && !stop && given_up == 1);
    systems[0] = systems[1];
    system_count = 1;
    plan(NULL);
    assert(planned && full && stop);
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

static void capacity(void)
{
    /* All games can share the same pixels. Give them different picture
     * names so a bad link after moving an entry is easy to spot. */
    unsigned char blocks[16] = { 0 };
    struct art_entry e = { .width = 4, .height = 4 };
    struct store initial;
    files = ".";
    assert(store_open(&initial, files, "capacity"));
    assert(store_add(&initial, blocks, sizeof(blocks), &e));
    for (unsigned k = 1; k <= ART_MAX_ENTRIES; k++) {
        int place = -1;
        e.game = k, e.picture = 100000 + k;
        assert(store_set(&initial, &e, &place));
    }
    assert(store_keep(&initial) && initial.serial == 1);
    store_close(&initial);

    /* Three visits to the same system. First the whole selection still
     * fits. Next a game is replaced. Finally the absent card returns. */
    const unsigned key[] = { 1, ART_MAX_ENTRIES, 3,
                             1, ART_MAX_ENTRIES, ART_MAX_ENTRIES + 1,
                             2, ART_MAX_ENTRIES, ART_MAX_ENTRIES + 1 };
    games = calloc(10, sizeof(*games));
    systems = calloc(3, sizeof(*systems));
    assert(games && systems);
    for (int i = 0; i < 9; i++)
        games[i] = (struct game){ .hash = key[i], .place = -1, .system = i / 3, .next = -1 };
    for (int i = 0; i < 3; i++) {
        strcpy(systems[i].directory, "capacity");
        systems[i].first = i * 3, systems[i].count = 3;
        assert(prepare_store(i));
        struct store *s = &systems[i].store;
        struct art_entry known;
        assert(s->serial == (unsigned)(i == 2 ? 2 : 1) && !s->dirty);
        assert(store_get_picture(s, 100000 + ART_MAX_ENTRIES, &known) && known.game == ART_MAX_ENTRIES);
        if (!i) {
            assert(s->old == ART_MAX_ENTRIES && store_find(s, 2));
            store_close(s);
            continue;
        }
        assert(s->old == ART_MAX_ENTRIES - 1 && !store_find(s, (unsigned)(i == 1 ? 2 : 1)));
        int g = i == 1 ? 5 : 6;
        e.game = games[g].hash, e.picture = e.game + 100000;
        assert(!store_find(s, e.game));
        assert(store_set(s, &e, &games[g].place) && s->count == ART_MAX_ENTRIES);
        e.kind = 'B';
        assert(store_set(s, &e, &games[g].place) && entry_now(s, g).kind == 'B');
        if (i == 1) {
            bytes_left = sizeof(struct art_head) + 3;
            assert(!store_keep(s) && s->dirty);
            size_t size;
            void *old = store_read("capacity.a", &size);
            assert(old && art_check(old, size) == 1 && art_find(old, 2));
            free(old);
            bytes_left = -1;
        } else {
            /* Even a job outside the reserved set cannot create an unreadable
             * table or make the run report success. Keep what did fit. */
            games[9] = (struct game){ .hash = ART_MAX_ENTRIES + 2, .place = -1, .system = i, .next = -1 };
            game_count = 10, open_jobs = 1;
            struct job *unexpected = calloc(1, sizeof(*unexpected));
            assert(unexpected);
            unexpected->system = i, unexpected->game = 9;
            finish(unexpected, &e, false);
            assert(full && stop && !open_jobs && given_up == 1 && games[9].place == -1);
        }
        assert(store_keep(s) && s->count == ART_MAX_ENTRIES);
        store_close(s);
    }
    struct store check;
    assert(store_open(&check, files, "capacity") && check.serial == 3 && check.count == ART_MAX_ENTRIES);
    assert(store_find(&check, 2) && store_find(&check, ART_MAX_ENTRIES + 1) && !store_find(&check, 1));
    store_close(&check);

    /* Failing to reserve room must stop the plan before the first job. */
    free(systems);
    systems = calloc(1, sizeof(*systems));
    assert(systems);
    strcpy(systems[0].directory, "capacity");
    state = ".";
    system_count = 1, game_count = systems[0].count = 3;
    full = stop = false;
    fail_allocation = ART_MAX_ENTRIES / 8;
    plan(NULL);
    assert(planned && full && stop && !systems[0].open && !open_jobs && !job_count && !ready_count);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "sharing"))
        sharing();
    else if (!strcmp(argv[1], "allocations"))
        allocations();
    else if (!strcmp(argv[1], "local-memory"))
        local_memory();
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
    else if (!strcmp(argv[1], "capacity"))
        capacity();
    else
        return 2;
    return 0;
}
