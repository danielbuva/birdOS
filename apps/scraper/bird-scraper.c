/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Tools > Scraper: a picture for every game, with one press.
 * docs/SCRAPER.md
 *
 *   plan     one thread: the menu's list, what the card already has, the match
 *   network  one thread: up to 8 transfers at once
 *   makers   three threads: PNG to the stored form
 *   keeper   one thread: makes what is done safe every 2 seconds
 *   main     the screen
 *
 * Wi-Fi is asked for only once a picture is missing, and let go with the last
 * one. Leaving at any moment keeps what is done; the next run goes on there.
 *
 * Sources that have to be asked game by game (online.h) get a thread of their
 * own, the asker, and a game waits there for its turn. START opens the
 * settings (settings-screen.h).
 *
 * With screenshots on, each system has a second store, NAME.snap, and each game
 * a second entry for it behind the real ones.
 *
 *   scraper --auto   no screen: new games, while Wi-Fi is on anyway
 *   scraper --job    no screen: the rest of a run somebody left (docs/BACKGROUND_JOBS.md)
 *   scraper --ask    the one question, for who was never asked */
#define _GNU_SOURCE
#include <curl/curl.h>
#include <dirent.h>
#include <errno.h>
#include <spawn.h>
#include <stdarg.h>
#include <strings.h>
#include <sys/eventfd.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <zlib.h>
#include "../../launcher/bird-notice.h"
#include "auto-words.h"
#include "bird-kit.h"
#include "bird-write.h"
#include "bird-lock.h"
#include "bird-online.h"
#include "match.h"
#include "picture.h"
#include "store.h"

#define TRANSFERS 8
#define MAKERS 3
#define WAITING 12                      /* fetched and not made yet */
#define PNG_MOST (12u << 20)
#define ROM_MOST (64u << 20)            /* larger games are not read for a checksum */
#define WALL_COLUMNS 7
#define WALL_ROWS 3
#define CELL 88

extern char **environ;

struct game {
    const char *path;                   /* as in library.catalog */
    art_u64 hash;
    int system, next;                   /* next: another game with the same picture */
    int place;                          /* its entry in the store, once known */
    bool first, settled;                /* first: a favorite or opened lately */
    uint16_t row;                       /* before filtering to one system */
};
struct job {
    int system, set, game, tries, host, missing;   /* missing: hosts without it, as bits */
    uint32_t name;                      /* in the index, or 0 for a file on the card */
    char *file;                         /* a local job keeps its path right after the job */
    art_u64 picture;
    char kind;
    bool cart, over, retained;          /* retained: in jobs[] for later lookups */
    int previous;                       /* one-based index of the next request in this bucket */
    struct art_entry result;            /* once over: what any further game gets */
    uint8_t *data;
    size_t size, room;
    union {
        CURL *curl;                     /* cleared before the job goes to a maker */
        struct job *next_ready;
    };
};
struct cell { uint32_t pixel[80 * 80]; int width, height; };

static struct match_index list;
static art_u64 list_id;
static struct game *games;
static int game_count, system_count;
static bool shots;                      /* HOME/shots says "on" */
static int extras_failed;               /* screenshots and descriptions have no game of their own to count */
static struct { char directory[40]; const char *label; const struct match_system *match; int first, count; _Atomic bool open; struct store store; } *systems;
static const char *roms, *files, *state;

/* Everything below is shared, under this lock. */
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t makers_wake = PTHREAD_COND_INITIALIZER, network_wake = PTHREAD_COND_INITIALIZER,
                      asker_wake = PTHREAD_COND_INITIALIZER;
static int wishes_left;                 /* games waiting for a source that is asked */
static struct job **jobs;               /* to fetch, in order */
static struct job *ready, **ready_tail = &ready;  /* fetched or on the card */
static int job_count, job_room, job_next, ready_count, open_jobs, network_jobs, network_done;
static int have, none, given_up;
static _Atomic bool stop;
static bool made;                      /* the last writer has finished */
static pthread_cond_t keeper_wake;
static bool planned, online, lost, full, waiting, broken_clock;
static int current_system = -1;
static struct cell wall[WALL_COLUMNS * WALL_ROWS];
static unsigned wall_in, wall_out;
static CURLM *multi;
static int wake_screen = -1;

/* With the lock held. Stop accepting new work. The keeper still tries to
 * publish what fit before the card filled up. */
static void card_full(void)
{
    full = true;
    stop = true;
}

/* Release any store lock first. Other workers take lock before the store. */
static void write_failed(void)
{
    pthread_mutex_lock(&lock);
    card_full();
    pthread_mutex_unlock(&lock);
}

static const char *env(const char *name, const char *other)
{
    const char *value = getenv(name);
    return value && *value ? value : other;
}

static void tell_screen(void)
{
    uint64_t one = 1;
    if (write(wake_screen, &one, sizeof(one)) < 0) {}
}

/* ---- by itself or not ---- */

/* HOME/auto says "on" or "off". No file: nobody was asked yet, and nothing is
 * fetched by itself until somebody was. The welcome writes it too. */
enum { UNASKED, OFF, ON };

/* The screen, planner and asker can all read settings at once. Each call
 * supplies its own path, which lives until the caller leaves the block. */
enum { HOME_PATH = 512 };
#define home_file(name) home_path((char[HOME_PATH]){ 0 }, (name))

static const char *home_path(char *path, const char *name)
{
    snprintf(path, HOME_PATH, "%s/%s", env("HOME", "/storage/.config/bird-apps/scraper"), name);
    return path;
}

static int setting(void)
{
    char text[4] = "";
    int fd = open(home_file("auto"), O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return UNASKED;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    return n >= 2 && !memcmp(text, "on", 2) ? ON : OFF;
}

/* HOME is on ext4: a rename replaces the file in one step. */
static bool home_write(const char *name, const char *text)
{
    const char *path = home_file(name);
    char temp[520];
    snprintf(temp, sizeof(temp), "%s.new", path);
    int fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0)
        return false;
    bool ok = write(fd, text, strlen(text)) == (ssize_t)strlen(text) && !fsync(fd);
    return !close(fd) && ok && !rename(temp, path);
}

/* HOME/shots, "on" or anything else: a second picture for each game, from
 * the game itself. Off unless somebody turned it on: it takes card space. */
static bool shots_wanted(void)
{
    char text[4] = "";
    int fd = open(home_file("shots"), O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    return n >= 2 && !memcmp(text, "on", 2);
}

#include "settings.h"

/* The menu's list as it stands: its size and when it was written. */
static bool list_stamp(char *to, size_t size)
{
    char name[512];
    struct stat st;
    snprintf(name, sizeof(name), "%s/library.catalog", state);
    if (stat(name, &st))
        return false;
    snprintf(to, size, "%lld %lld.%09ld\n", (long long)st.st_size, (long long)st.st_mtim.tv_sec, st.st_mtim.tv_nsec);
    return true;
}

/* Everything on this list was looked at, so nothing is done until it changes. */
static void seen_list(const char *stamp)
{
    if (*stamp)
        home_write("seen", stamp);
}

static bool new_games(const char *stamp)
{
    char text[80] = "";
    int fd = open(home_file("seen"), O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        if (read(fd, text, sizeof(text) - 1) < 0)
            text[0] = 0;
        close(fd);
    }
    return strcmp(text, stamp) != 0;
}

/* A game, a port or a film runs: every runner keeps such a file for as long
 * (content-runner-TOKEN.state). Apps have none. */
static bool playing(void)
{
    DIR *dir = opendir(env("BIRD_RUN_FOLDER", "/run/bird"));
    bool found = false;
    for (struct dirent *e; dir && !found && (e = readdir(dir));)
        found = !strncmp(e->d_name, "content-runner-", 15) && strstr(e->d_name, ".state");
    if (dir)
        closedir(dir);
    return found;
}

/* What it stays out of: a game, also one whose start its end by the supervisor
 * just missed; streaming, radio and TV, which need the air to themselves; two
 * handhelds playing together; and the screen of this app, which does the same job. */
static bool in_the_way(void)
{
    static const char *const others[] = { "moonlight", "radio", "tv", "browser", "scraper" };
    char id[48] = "";
    int fd = open(env("BIRD_APP_OPEN", "/run/bird/app-open"), O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        if (read(fd, id, sizeof(id) - 1) < 0)
            id[0] = 0;
        close(fd);
    }
    id[strcspn(id, "\n")] = 0;
    for (unsigned i = 0; i < sizeof(others) / sizeof(*others); i++)
        if (!strcmp(id, others[i]))
            return true;
    return playing() || !access(env("BIRD_NETPLAY", "/run/bird/netplay"), F_OK);
}

static bool wifi_is_on(void)
{
    char text[8] = "";
    int fd = open(env("BIRD_WIFI_STATE", "/run/bird/wifi-jobs/state"), O_RDONLY | O_CLOEXEC);
    if (fd >= 0) {
        if (read(fd, text, sizeof(text) - 1) < 0)
            text[0] = 0;
        close(fd);
    }
    return !strncmp(text, "ready ", 6);
}

/* A run that was left goes on behind the menu: the base runs "scraper --job"
 * while this file is there, and ends it for a game or any app. */
static const char *job_file(void)
{
    static char path[512];
    snprintf(path, sizeof(path), "%s/app-scraper", env("BIRD_JOBS", "/storage/.config/bird-jobs"));
    return path;
}

static void hand_over(void)
{
    const char *folder = env("BIRD_JOBS", "/storage/.config/bird-jobs");
    char temp[512];
    snprintf(temp, sizeof(temp), "%s/.app-scraper", folder);
    mkdir(folder, 0755);
    int fd = open(temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (fd < 0)
        return;
    bool ok = write(fd, "go\n", 3) == 3 && !fsync(fd);
    if (!close(fd) && ok)
        rename(temp, job_file());
}

/* ---- what the card has ---- */

/* library.catalog, docs/LIBRARY_INDEX.md#catalogue-file-v1 */
static char every[64][40];              /* all of the card's, for the settings */
static int every_count;
static struct {
    unsigned char *data;
    const uint16_t *order;
    const uint32_t *paths;
    const char *pool;
    uint32_t count, bytes;
} catalog;

static const char *game_path(uint32_t row, const char **end)
{
    uint32_t at = catalog.paths[row];
    const char *path = at < catalog.bytes ? catalog.pool + at : "";
    if (strncmp(path, "/storage/roms/", 14) || !(*end = strchr(path + 14, '/')) || *end - path - 14 > 30)
        return NULL;
    return path;
}

static bool read_catalog(void)
{
    system_count = game_count = every_count = 0;
    char name[512];
    size_t size;
    snprintf(name, sizeof(name), "%s/library.catalog", state);
    unsigned char *data = store_read(name, &size);
    uint32_t h[8], pool, names, firsts, counts, paths, order, cursor = 0;
    if (!data || size < 128 || memcmp(data, "BIRDCAT", 8))
        return free(data), false;
    memcpy(h, data + 8, sizeof(h));     /* version, header, size, systems, games, media..., pool */
    if (h[0] != 1 || h[1] != 128 || h[2] != size || h[3] > 256 || h[4] > 65536 || !h[7] || h[7] > size - 128)
        return free(data), false;
    names = 128;
    firsts = names + 8 * h[3], counts = firsts + 4 * h[3];
    paths = counts + 4 * h[3] + (h[3] + 3) / 4 * 4 + 4 * h[4];
    order = paths + 4 * h[4] + (h[4] + 3) / 4 * 4;
    pool = h[2] - h[7];
    if (order + 2 * h[4] > pool || data[size - 1])
        return free(data), false;
    catalog.data = data;
    catalog.order = (const void *)(data + order);
    catalog.paths = (const void *)(data + paths);
    catalog.pool = (const char *)data + pool;
    catalog.count = h[4], catalog.bytes = h[7];
#define WORD(at) (*(const uint32_t *)(const void *)(data + (at)))
    systems = calloc(h[3] + 1, sizeof(*systems));
    if (!systems)
        return free(data), false;
    /* Only the first usable path gives the system its name. Keep each range
     * intact until we know whether the chosen system is still on the card. */
    int selected = -1;
    for (uint32_t s = 0; s < h[3]; s++) {
        uint32_t first = WORD(firsts + 4 * s), count = WORD(counts + 4 * s), label = WORD(names + 4 * s);
        if (first != cursor || count > h[4] - first || label >= h[7])
            return false;
        cursor += count;
        for (uint32_t i = first; i < cursor; i++) {
            const char *end, *path = game_path(i, &end);
            if (!path)
                continue;
            char *name = systems[system_count].directory;
            size_t length = (size_t)(end - path - 14);
            memcpy(name, path + 14, length);
            name[length] = 0;
            if (every_count < 64)
                memcpy(every[every_count++], name, length + 1);
            if (*chosen.system && !strcmp(chosen.system, name))
                selected = system_count;
            systems[system_count].label = catalog.pool + label;
            systems[system_count].first = (int)i;
            systems[system_count++].count = (int)(cursor - i);
            break;
        }
    }
#undef WORD
    if (cursor != h[4])
        return false;
    if (selected >= 0) {
        systems[0] = systems[selected];
        system_count = 1;
    } else if (every_count) {
        chosen.system[0] = 0;           /* a missing choice means all systems again */
    }
    size_t room = selected >= 0 ? (size_t)systems[0].count : h[4];
    games = malloc((room + 1) * sizeof(*games));
    if (!games)
        return false;
    for (int s = 0; s < system_count; s++) {
        int first = systems[s].first, end = first + systems[s].count;
        systems[s].first = game_count;
        systems[s].match = match_system(systems[s].directory);
        for (int i = first; i < end; i++) {
            const char *slash, *path = game_path((uint32_t)i, &slash);
            if (path)
                games[game_count++] = (struct game){ .path = path, .hash = art_hash(path), .system = s,
                                                     .next = -1, .place = -1, .row = (uint16_t)i };
        }
        systems[s].count = game_count - systems[s].first;
    }
    return true;
}

/* The screenshots' stores, and the entries that go into them. */
static bool add_shots(void)
{
    void *more = realloc(systems, (size_t)(2 * system_count + 1) * sizeof(*systems));
    if (!more)
        goto failed;
    systems = more;
    struct game *twice = realloc(games, (size_t)(2 * game_count + 1) * sizeof(*games));
    if (!twice)
        goto failed;
    games = twice;
    for (int i = 0; i < system_count; i++) {
        __typeof__(*systems) *to = &systems[system_count + i];
        *to = systems[i];
        snprintf(to->directory, sizeof(to->directory), "%.31s.snap", systems[i].directory);
        to->first += game_count;
    }
    for (int i = 0; i < game_count; i++) {
        games[game_count + i] = games[i];
        games[game_count + i].system += system_count;
        games[game_count + i].first = false;
    }
    return true;
failed:
    extras_failed++;
    return false;
}

static int store_count(void) { return shots ? 2 * system_count : system_count; }

static void real_path(char *to, size_t size, const char *path)
{
    snprintf(to, size, "%s/%s", roms, path + 14);
}

/* The same path order the menu uses. A single-system scrape or a skipped
 * record can leave catalog rows out, but the ones left are still in order. */
static void mark_path(const char *path)
{
    uint32_t low = 0, high = catalog.count;
    while (low < high) {
        uint32_t mid = (low + high) / 2, row = catalog.order[mid] ^ mid;
        if (row >= catalog.count || catalog.paths[row] >= catalog.bytes)
            return;
        int order = strcmp(path, catalog.pool + catalog.paths[row]);
        if (order < 0)
            high = mid;
        else if (order > 0)
            low = mid + 1;
        else {
            uint32_t at = row;
            if ((uint32_t)game_count != catalog.count) {
                at = 0, high = (uint32_t)game_count;
                while (at < high) {
                    mid = (at + high) / 2;
                    if (games[mid].row < row)
                        at = mid + 1;
                    else
                        high = mid;
                }
            }
            if (at < (uint32_t)game_count && games[at].row == row)
                games[at].first = true;
            return;
        }
    }
}

/* Favorites and what was opened lately come first. */
static void mark_first(const char *file)
{
    char name[512];
    size_t size;
    snprintf(name, sizeof(name), "%s/%s", state, file);
    char *data = store_read(name, &size), *rest = data, *line;
    while (rest && (line = strsep(&rest, "\n"))) {
        /* recent.txt may carry more in front of or behind the address */
        char *path = strstr(line, "/storage/roms/");
        if (!path)
            continue;
        path[strcspn(path, "\t\r")] = 0;
        mark_path(path);
    }
    free(data);
}

struct local { art_u64 stem; char *file; int rank; };   /* 0: the person's own */
struct locals { struct local *item; int count, room; bool failed; };

static art_u64 stem_hash(const char *stem, size_t length)
{
    art_u64 h = 14695981039346656037ULL;
    for (size_t i = 0; i < length; i++)
        h = (h ^ (art_u8)(stem[i] >= 'A' && stem[i] <= 'Z' ? stem[i] + 32 : stem[i])) * 1099511628211ULL;
    return h;
}

static int local_order(const void *a_, const void *b_)
{
    art_u64 x = ((const struct local *)a_)->stem, y = ((const struct local *)b_)->stem;
    int a = ((const struct local *)a_)->rank, b = ((const struct local *)b_)->rank;
    return x < y ? -1 : x > y ? 1 : a - b;
}

static void local_add(struct locals *l, art_u64 stem, const char *file, int rank)
{
    if (l->failed)
        return;
    if (l->count == l->room) {
        struct local *more = realloc(l->item, (size_t)(l->room + 256) * sizeof(*more));
        if (!more) {
            l->failed = true;
            return;
        }
        l->item = more, l->room += 256;
    }
    char *copy = strdup(file);
    if (copy)
        l->item[l->count++] = (struct local){ stem, copy, rank };
    else
        l->failed = true;
}

/* A picture that came with the second card is for the games on it, whatever is called the same on the first. */
#define CARD2 0x9e3779b97f4a7c15ULL
static bool on_card2(const char *path)
{
    return strstr(path, "/.sd2/");
}

static void find_folder(struct locals *l, const char *folder, art_u64 whose, int rank)
{
    static const char *const ends[] = { "-image", "-boxart", "-thumb", "" };
    char name[1024];
    snprintf(name, sizeof(name), "%s", folder);
    size_t base = strlen(name);
    DIR *d = opendir(name);
    for (struct dirent *e; d && !l->failed && (e = readdir(d));) {
        size_t length = strlen(e->d_name);
        if (e->d_name[0] == '.' || length < 5 || strcasecmp(e->d_name + length - 4, ".png"))
            continue;
        length -= 4;
        snprintf(name + base, sizeof(name) - base, "/%s", e->d_name);
        for (unsigned i = 0; i < sizeof(ends) / sizeof(*ends); i++) {
            size_t end = strlen(ends[i]);
            if (length > end && !strncasecmp(e->d_name + length - end, ends[i], end)) {
                local_add(l, stem_hash(e->d_name, length - end) ^ whose, name, rank);
                break;
            }
        }
    }
    if (d)
        closedir(d);
}

static void find_pictures(struct locals *l, const char *directory, art_u64 whose)
{
    static const char *const folders[] = { "images", "media/images", "media/box2dfront", "media/covers", "boxart",
                                           "downloaded_images", ".media", "imgs", "Imgs" };
    char name[1024];
    int before = l->count;
    for (unsigned f = 0; !l->failed && f < sizeof(folders) / sizeof(*folders); f++) {
        snprintf(name, sizeof(name), "%s/%s/%s", roms, directory, folders[f]);
        find_folder(l, name, whose, 0);
        if (f == 7 && l->count > before)
            break;                      /* exFAT finds "Imgs" as "imgs" */
    }
}

static struct local *first_local(const struct locals *l, art_u64 stem)
{
    int low = 0, high = l->count;
    while (low < high) {
        int middle = (low + high) / 2;
        if (l->item[middle].stem < stem)
            low = middle + 1;
        else
            high = middle;
    }
    return low < l->count && l->item[low].stem == stem ? &l->item[low] : NULL;
}

/* A folder of ES-DE's pictures, with the games' own folders below it. */
static void find_es_pictures(struct locals *l, const char *directory, int rank, int depth)
{
    DIR *d = opendir(directory);
    for (struct dirent *e; d && (e = readdir(d));) {
        char name[1024];
        const char *dot = strrchr(e->d_name, '.');
        if (e->d_name[0] == '.' ||
            (size_t)snprintf(name, sizeof(name), "%s/%s", directory, e->d_name) >= sizeof(name))
            continue;
        struct stat st;
        if (e->d_type == DT_DIR || (e->d_type == DT_UNKNOWN && !stat(name, &st) && S_ISDIR(st.st_mode))) {
            if (depth < 3)
                find_es_pictures(l, name, rank, depth + 1);
        } else if (dot && (!strcasecmp(dot, ".png") || !strcasecmp(dot, ".jpg") || !strcasecmp(dot, ".jpeg"))) {
            local_add(l, stem_hash(e->d_name, (size_t)(dot - e->d_name)), name, rank);
        }
    }
    if (d)
        closedir(d);
}

/* What ES-DE downloaded, where the index found it (docs/LIBRARY_INDEX.md): box
 * art, and its mix of art where there is no box. */
static void find_es_media(struct locals *l, const char *system)
{
    static const char *const kinds[] = { "covers", "miximages" };
    char line[1100], name[1200];
    snprintf(name, sizeof(name), "%s/../library/es-media", state);
    FILE *f = fopen(name, "re");
    while (f && fgets(line, sizeof(line), f)) {
        char *folder = strchr(line, '\t');
        if (!folder)
            continue;
        *folder++ = 0;
        folder[strcspn(folder, "\n")] = 0;
        if (strcasecmp(line, system))
            continue;
        for (int k = 0; k < 2; k++) {
            snprintf(name, sizeof(name), "%s/%s", folder, kinds[k]);
            find_es_pictures(l, name, k + 1, 0);
        }
    }
    if (f)
        fclose(f);
}

/* What muOS keeps apart from the games of the second card: the index has found out which
 * folder is which system's (docs/SECOND_CARD.md). Nothing is there while the card is out. */
static void find_card_art(struct locals *l, const char *system)
{
    char line[1100], name[1200];
    snprintf(name, sizeof(name), "%s/../library/card-art", state);
    FILE *f = fopen(name, "re");
    while (f && fgets(line, sizeof(line), f)) {
        char *folder = strchr(line, '\t');
        if (!folder)
            continue;
        *folder++ = 0;
        folder[strcspn(folder, "\n")] = 0;
        if (!strcasecmp(line, system))
            find_folder(l, folder, CARD2, 1);
    }
    if (f)
        fclose(f);
}

/* Pictures a person brought, in the folders other firmware and scrapers use.
 * A folder that keeps its own name (megadrive under MD) has its own
 * (docs/LIBRARY_INDEX.md). */
static void find_locals(struct locals *l, const char *directory)
{
    static const char *const shown[] = { ".as", ".sd2" };
    char name[1024];
    find_pictures(l, directory, 0);
    for (int i = 0; i < 2; i++) {
        snprintf(name, sizeof(name), "%s/%s/%s", roms, directory, shown[i]);
        DIR *d = opendir(name);
        for (struct dirent *e; d && (e = readdir(d));) {
            if (e->d_name[0] == '.')
                continue;
            snprintf(name, sizeof(name), "%s/%s/%s", directory, shown[i], e->d_name);
            find_pictures(l, name, i ? CARD2 : 0);
        }
        if (d)
            closedir(d);
    }
    find_es_media(l, directory);
    find_card_art(l, directory);
}

#include "clips.h"

/* A port brings its picture and names both in its gameinfo.xml. */
static void find_port_pictures(struct locals *l, const char *directory)
{
    char name[1024], file[2048];
    snprintf(name, sizeof(name), "%s/%s", roms, directory);
    DIR *d = opendir(name);
    for (struct dirent *e; d && !l->failed && (e = readdir(d));) {
        size_t size;
        if (e->d_name[0] == '.')
            continue;
        snprintf(file, sizeof(file), "%s/%s/gameinfo.xml", name, e->d_name);
        char *text = store_read(file, &size), *at = text;
        while (at && (at = strstr(at, "<game"))) {
            char *end = strstr(at, "</game>"), *path = strstr(at, "<path>"), *image = strstr(at, "<image>");
            if (!end)
                break;
            *end = 0;
            if (path && image && path < end && image < end) {
                path += 6, image += 7;
                path[strcspn(path, "<")] = 0, image[strcspn(image, "<")] = 0;
                path += !strncmp(path, "./", 2) ? 2 : 0, image += !strncmp(image, "./", 2) ? 2 : 0;
                size_t length = strlen(path);
                if (length > 3 && !strcasecmp(path + length - 3, ".sh") && !strstr(image, "..") && *image) {
                    snprintf(file, sizeof(file), "%s/%s", name, image);
                    local_add(l, stem_hash(path, length - 3), file, 0);
                }
            }
            at = end + 1;
        }
        free(text);
    }
    if (d)
        closedir(d);
}

/* ---- a game's checksum, when its name says nothing ---- */

struct rom { const char *path; bool nintendo64, unreadable; };

static uint32_t little(const uint8_t *p, int n)
{
    return p[0] | (uint32_t)p[1] << 8 | (n > 2 ? (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24 : 0);
}

/* A ZIP lists the checksum of each file at its end: no game is read. */
static bool zip_crc(int fd, off_t size, uint32_t *crc)
{
    uint8_t tail[65536 + 22];
    size_t length = size < (off_t)sizeof(tail) ? (size_t)size : sizeof(tail);
    uint32_t most = 0;
    if (length < 22 || pread(fd, tail, length, size - (off_t)length) != (ssize_t)length)
        return false;
    for (size_t at = length - 22;; at--) {
        if (little(tail + at, 4) == 0x06054b50) {
            uint32_t bytes = little(tail + at + 12, 4), start = little(tail + at + 16, 4);
            uint8_t *table = bytes && bytes < 4u << 20 && (off_t)start + bytes <= size ? malloc(bytes) : NULL;
            if (!table || pread(fd, table, bytes, start) != (ssize_t)bytes)
                return free(table), false;
            for (uint32_t i = 0; i + 46 <= bytes && little(table + i, 4) == 0x02014b50;) {
                uint32_t plain = little(table + i + 24, 4);
                if (plain > most)
                    most = plain, *crc = little(table + i + 16, 4);
                i += 46 + little(table + i + 28, 2) + little(table + i + 30, 2) + little(table + i + 32, 2);
            }
            free(table);
            return most > 0;
        }
        if (!at)
            return false;
    }
}

static bool rom_crc(void *context, uint32_t *crc)
{
    static uint8_t block[1 << 18];      /* only the planner reads games */
    struct rom *rom = context;
    char name[1024];
    struct stat s;
    off_t at = 0;
    ssize_t n;
    bool good = false;
    int swap = 0;
    real_path(name, sizeof(name), rom->path);
    const char *dot = strrchr(name, '.');
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &s) || !S_ISREG(s.st_mode)) {
        rom->unreadable = true;
        goto out;
    }
    if (s.st_size < 64)
        goto out;
    if (dot && !strcasecmp(dot, ".zip")) {
        good = zip_crc(fd, s.st_size, crc);
        goto out;
    }
    if (s.st_size > (off_t)ROM_MOST || (dot && (!strcasecmp(dot, ".chd") || !strcasecmp(dot, ".7z") || !strcasecmp(dot, ".m3u"))))
        goto out;
    if (pread(fd, block, 16, 0) != 16) {
        rom->unreadable = true;
        goto out;
    }
    /* Headers that dumpers added and the published checksums leave out. */
    if (!memcmp(block, "NES\x1a", 4) || !memcmp(block, "FDS\x1a", 4))
        at = 16;
    else if (!memcmp(block, "LYNX", 4))
        at = 64;
    else if (!memcmp(block + 1, "ATARI7800", 9))
        at = 128;
    else if (s.st_size % 1024 == 512 && dot && strcasecmp(dot, ".gb") && strcasecmp(dot, ".a26"))
        at = 512;
    if (rom->nintendo64)                /* the published order is 80 37 12 40 */
        swap = block[0] == 0x37 ? 1 : block[0] == 0x40 ? 3 : 0;
    uLong sum = crc32(0, NULL, 0);
    while ((n = pread(fd, block, sizeof(block), at)) > 0) {
        if (stop)
            goto out;
        if (swap)
            for (ssize_t i = 0; i + 3 < n; i += 4) {
                uint8_t b[4] = { block[i], block[i + 1], block[i + 2], block[i + 3] };
                for (int k = 0; k < 4; k++)
                    block[i + k] = b[k ^ swap];
            }
        sum = crc32(sum, block, (uInt)n);
        at += n;
    }
    *crc = (uint32_t)sum;
    good = n == 0 && at >= s.st_size;
    rom->unreadable = !good;
out:
    if (fd >= 0)
        close(fd);
    return good;
}

/* ---- the plan ---- */

static bool push(struct job ***queue, int *count, int *room, struct job *j)
{
    if (*count == *room) {
        int capacity = !*room ? 32 : *room < 1024 ? *room * 2 : *room + 1024;
        struct job **more = realloc(*queue, (size_t)capacity * sizeof(*more));
        if (!more)
            return false;
        *queue = more, *room = capacity;
    }
    (*queue)[(*count)++] = j;
    j->retained = true;
    return true;
}

/* With the lock held. A folder of local pictures can all arrive at once.
 * Link the jobs in order so a maker never has to move the rest of the line. */
static void queue_ready(struct job *j)
{
    j->next_ready = NULL;
    *ready_tail = j;
    ready_tail = &j->next_ready;
    ready_count++;
    pthread_cond_signal(&makers_wake);
}

static struct job *take_ready(void)
{
    struct job *j = ready;
    ready = j->next_ready;
    if (!ready)
        ready_tail = &ready;
    ready_count--;
    return j;
}

static void settle(int game, bool picture)
{
    if (games[game].settled)
        return;
    games[game].settled = true;
    if (game < game_count)              /* the count is of games, not screenshots */
        picture ? have++ : none++;
}

/* The network queue keeps each job until the end, even after a transfer
 * finishes. Use its one-based positions as links so growing the queue never
 * invalidates them. The newest request for this picture wins, as before. */
static size_t wanted_buckets(void)
{
    return (size_t)game_count * 2 + 1;
}

/* One picture for one game. A picture that is already wanted gets one more game. */
static void want(const struct job *found, int game, int *seen)
{
    struct store *s = &systems[found->system].store;
    struct art_entry e;
    struct job *j;
    bool known = false;
    pthread_mutex_lock(&lock);
    if (!chosen.replace && store_get(s, games[game].hash, &e) && e.picture == found->picture) {
        settle(game, e.width > 0);
        goto done;
    }
    /* a renamed game, or one more that shares it */
    known = (!chosen.replace || found->file) && store_get_picture(s, found->picture, &e);
    size_t bucket = (found->picture ^ (unsigned)found->system) % wanted_buckets();
    for (int i = seen[bucket]; i && !known; i = j->previous) {
        j = jobs[i - 1];
        if (j->picture != found->picture || j->system != found->system)
            continue;
        if (!j->over) {
            games[game].next = j->game;
            j->game = game;
            goto done;
        }
        e = j->result;
        known = e.width > 0;
        break;
    }
    if (known) {
        e.game = games[game].hash, e.about = 0;
        pthread_mutex_lock(&s->lock);
        bool saved = store_set(s, &e, &games[game].place);
        pthread_mutex_unlock(&s->lock);
        if (saved)
            settle(game, true);
        else
            card_full();
        goto done;
    }
    /* Borrow the path until we know a maker needs it. A missing copy
     * must never turn a local picture into a download. */
    size_t length = found->file ? strlen(found->file) + 1 : 0;
    j = malloc(sizeof(*j) + length);
    if (!j)
        goto failed;
    *j = *found;
    j->game = game;
    if (length) {
        j->file = memcpy(j + 1, found->file, length);
        queue_ready(j), open_jobs++;
    } else if (push(&jobs, &job_count, &job_room, j)) {
        open_jobs++, network_jobs++;
        j->previous = seen[bucket];
        seen[bucket] = job_count;
        pthread_cond_signal(&network_wake);
        if (multi)
            curl_multi_wakeup(multi);
        if (network_jobs == 1)
            tell_screen();
    } else {
        free(j);
        goto failed;
    }
done:
    pthread_mutex_unlock(&lock);
    return;
failed:
    game < game_count ? given_up++ : extras_failed++;
    goto done;
}

#include "online.h"

static const char *index_real_name(uint32_t picture)
{
    const char *name = match_name(&list, picture), *after = name + strlen(name) + 1;
    return after < (const char *)list.data + list.head->size && *after == '=' ? after + 1 : name;
}

/* Year, maker, genre and players. They need no network. */
static void describe(int g, const char *stem, const struct match_answer *a)
{
    const struct match_system *system = systems[games[g].system].match;
    const struct match_fact *f = system ? match_facts(&list, system, stem, a) : NULL;
    struct store *s = &systems[games[g].system].store;
    struct art_about about = { 0 };
    struct art_entry e = { .game = games[g].hash }, at = { 0 };
    if (!f)
        return;
    /* A description from a source stays when the index is read again. */
    struct art_entry had = { 0 };
    if (store_get(s, e.game, &had) && had.about &&
        pread(s->pix, &about, sizeof(about), (off_t)had.about * ART_UNIT) == (ssize_t)sizeof(about)) {
        char text[sizeof(about.text)];
        memcpy(text, about.text, sizeof(text));
        memset(&about, 0, sizeof(about));
        memcpy(about.text, text, sizeof(text) - 1);
    } else
        memset(&about, 0, sizeof(about));
    about.year = f->year, about.players = f->players;
    snprintf(about.genre, sizeof(about.genre), "%s", match_fact_text(&list, f->genre));
    snprintf(about.developer, sizeof(about.developer), "%s", match_fact_text(&list, f->developer));
    snprintf(about.publisher, sizeof(about.publisher), "%s", match_fact_text(&list, f->publisher));
    uint32_t sum = match_hash((const char *)&about, sizeof(about));
    store_get(s, e.game, &e);
    if (e.about && !memcmp(e.about_sum, &sum, sizeof(e.about_sum)))
        return;
    if (!store_add(s, &about, sizeof(about), &at)) {
        write_failed();
        return;
    }
    e.about = at.at;
    memcpy(e.about_sum, &sum, sizeof(e.about_sum));
    pthread_mutex_lock(&s->lock);
    bool saved = store_set(s, &e, &games[g].place);
    pthread_mutex_unlock(&s->lock);
    if (!saved)
        write_failed();
}

/* The same game in play, by the name its box was found by. A server that has
 * none says so, and the entry remembers it. */
static void want_shot(int g, int set, uint32_t picture, int *seen)
{
    if (!shots || match_kind(&list, picture) == 'S')     /* its box is one already */
        return;
    if (!systems[games[g].system + system_count].open) {
        pthread_mutex_lock(&lock);
        extras_failed++;
        pthread_mutex_unlock(&lock);
        return;
    }
    struct job j = { .system = games[g].system + system_count, .set = set, .name = picture, .kind = 'S' };
    char file[1100];
    snprintf(file, sizeof(file), "%s/S/%s", list.sets[set].name, index_real_name(picture));
    j.picture = art_hash(file);
    want(&j, g + game_count, seen);
}

static bool lacks_text(int g)
{
    struct store *s = &systems[games[g].system].store;
    struct art_entry e = { 0 };
    char first = 0;
    if (!chosen.about)
        return false;
    if (store_get(s, games[g].hash, &e) && e.about &&
        pread(s->pix, &first, 1, (off_t)e.about * ART_UNIT + offsetof(struct art_about, text)) == 1 && first)
        return false;
    return !was_missed(games[g].hash);
}

/* libretro has nothing for this game, or isn't asked: the sources that are
 * asked game by game, or nothing. had: it has a picture from before. */
static void elsewhere(int g, bool had)
{
    int system = games[g].system;
    bool box = chosen.boxart && (!had || chosen.replace) && !was_missed(games[g].hash) &&
               (any_source(system, true, false) || any_source(system, false, false));
    bool text = lacks_text(g) && (any_source(system, true, true) || any_source(system, false, true));
    pthread_mutex_lock(&lock);
    if (box || text)
        wish_for(g, NULL, box, text);
    if (!box)
        settle(g, had);
    pthread_mutex_unlock(&lock);
}

static bool plan_game(int g, struct locals *l, bool deep, int *seen)
{
    struct job j = { .system = games[g].system, .set = -1 };
    const char *path = games[g].path, *name = strrchr(path, '/') + 1, *dot = strrchr(name, '.');
    size_t length = dot ? (size_t)(dot - name) : strlen(name);
    char stem[512], file[1100];
    struct stat st;
    snprintf(stem, sizeof(stem), "%.*s", (int)(length < 500 ? length : 500), name);
    if (!deep) {
        struct local key = { .stem = stem_hash(stem, strlen(stem)) }, *own;
        file[0] = 0;
        /* Of one name, the first by rank: the person's own, then ES-DE's box. */
        own = on_card2(path) ? first_local(l, key.stem ^ CARD2) : NULL;
        if (own || (own = first_local(l, key.stem)))
            snprintf(file, sizeof(file), "%s", own->file);
        else if (!strcasecmp(systems[j.system].directory, "PICO") && dot && !strcasecmp(dot, ".png")) {
            real_path(file, sizeof(file), path);
            j.cart = true;
        }
        if (file[0] && !stat(file, &st) && st.st_size > 0 && st.st_size < (off_t)PNG_MOST) {
            describe(g, stem, &(struct match_answer){ -1, 0, 0 });
            j.file = file;
            j.kind = 'O';
            j.picture = art_hash(file) ^ (art_u64)st.st_size * 31 ^ (art_u64)st.st_mtime * 1000003;
            want(&j, g, seen);
            /* A person's own box says nothing about which game it is: the name does. */
            if (shots && systems[games[g].system].match) {
                struct match_answer own = match_game(&list, systems[games[g].system].match, stem, NULL, NULL);
                if (own.how && own.how != 'l')
                    want_shot(g, own.set, own.picture, seen);
            }
            return true;
        }
    }
    if (!systems[j.system].match) {
        struct art_entry had = { 0 };
        store_get(&systems[j.system].store, games[g].hash, &had);
        elsewhere(g, had.width);
        return true;
    }
    struct art_entry old = { 0 };
    bool known = store_get(&systems[j.system].store, games[g].hash, &old);
    struct rom rom = { path, !strcmp(systems[j.system].directory, "N64"), false };
    if (deep && known && !old.width && old.picture == list_id) {
        elsewhere(g, false);            /* read before, and unknown to this list */
        return true;
    }
    struct match_answer a = match_game(&list, systems[j.system].match, stem, deep ? rom_crc : NULL, &rom);
    if (rom.unreadable) {
        /* Try again next time. A failed read is not a match or a miss. */
        pthread_mutex_lock(&lock);
        games[g].settled = true;
        given_up++;
        pthread_mutex_unlock(&lock);
        return true;
    }
    if (a.how) {
        snprintf(file, sizeof(file), "%s/%c/%s", list.sets[a.set].name, match_kind(&list, a.picture),
                 index_real_name(a.picture));
        j.picture = art_hash(file);
    }
    if (!deep && (a.how == 0 || (a.how == 'l' && !(known && old.picture == j.picture))))
        return false;                   /* perhaps its checksum knows better */
    describe(g, stem, &a);
    if (!a.how) {
        struct art_entry e = { .game = games[g].hash, .picture = list_id };
        struct store *s = &systems[j.system].store;
        if (stop)
            return true;
        pthread_mutex_lock(&s->lock);
        bool saved = old.width || store_set(s, &e, &games[g].place);
        pthread_mutex_unlock(&s->lock);
        if (!saved) {
            write_failed();
            return true;
        }
        elsewhere(g, old.width);
        return true;
    }
    j.set = a.set, j.name = a.picture, j.kind = match_kind(&list, a.picture);
    bool text = lacks_text(g) && (any_source(j.system, true, true) || any_source(j.system, false, true));
    bool turn = chosen.on[S_LIBRETRO] && chosen.boxart;
    if (!turn) {
        elsewhere(g, old.width);
    } else if (any_source(j.system, true, false) && (!old.width || chosen.replace) && !was_missed(games[g].hash)) {
        /* Another source comes first: libretro's picture waits behind it. */
        j.game = g;
        pthread_mutex_lock(&lock);
        wish_for(g, &j, true, text);
        pthread_mutex_unlock(&lock);
    } else if (old.width && !chosen.replace && old.picture != j.picture && any_source(j.system, true, false)) {
        pthread_mutex_lock(&lock);
        settle(g, true);                /* the earlier source's picture stays */
        pthread_mutex_unlock(&lock);
    } else {
        want(&j, g, seen);
        if (text) {
            pthread_mutex_lock(&lock);
            wish_for(g, NULL, false, true);
            pthread_mutex_unlock(&lock);
        }
    }
    want_shot(g, a.set, a.picture, seen);
    return true;
}

/* A full table can outlive many changes of games. Reserve room for the
 * current catalog before any worker holds an entry number. Only when the
 * two lists might overflow do we need a bit for each old entry. */
static bool prepare_store(int system)
{
    struct store *s = &systems[system].store;
    unsigned count = (unsigned)systems[system].count;
    if (count > ART_MAX_ENTRIES || !store_open(s, files, systems[system].directory))
        return false;
    if (s->count + count <= ART_MAX_ENTRIES)
        return true;
    unsigned extra = s->count + count - ART_MAX_ENTRIES;
    uint8_t *present = calloc((s->count + 7) / 8, 1);
    if (!present)
        return false;
    const struct game *current = games + systems[system].first;
    for (unsigned i = 0; i < count && extra; i++) {
        const struct art_entry *e = store_find(s, current[i].hash);
        if (e) {
            unsigned k = (unsigned)(e - s->entry);
            present[k / 8] |= 1U << (k % 8);
            extra--;
        }
    }
    if (extra) {
        /* Keep game order. The old table and all the pixels it names stay
         * on the card until the usual publication of the next table. */
        s->pictures = s->count = 0;
        for (unsigned i = 0; i < s->old; i++) {
            if (extra && !(present[i / 8] & (1U << (i % 8))))
                extra--;
            else
                store_load_entry(s, s->entry[i]);
        }
        store_loaded(s);
    }
    free(present);
    return extra == 0;
}

static void *plan(void *unused)
{
    int *seen = calloc(wanted_buckets(), sizeof(*seen));
    struct locals *own = calloc((size_t)system_count + 1, sizeof(*own));
    bool *later = calloc((size_t)game_count + 1, 1);
    bool opened = false;
    (void)unused;
    if (!seen || !own || !later)
        goto out;
    for (int s = 0; s < store_count(); s++) {
        systems[s].open = prepare_store(s);
        opened |= systems[s].open;
    }
    if (!opened && store_count())
        goto out;
    opened = true;
    mark_first("favorites.txt");
    mark_first("recent.txt");
    /* Names first: they cost no reading, so pictures come at once. */
    for (int turn = 0; turn < 3; turn++)
        for (int s = 0; s < system_count && !stop; s++) {
            if (turn == 0 && !systems[s].open) {
                /* One system's files can't be read: only that one waits. */
                own[s].failed = true;
                pthread_mutex_lock(&lock);
                given_up += systems[s].count;
                pthread_mutex_unlock(&lock);
            } else if (turn == 0) {
                find_locals(&own[s], systems[s].directory);
                if (!strcasecmp(systems[s].directory, "Ports"))
                    find_port_pictures(&own[s], systems[s].directory);
                if (own[s].failed) {
                    /* Do not replace a person's own pictures on the strength
                     * of an incomplete list. Try this system again later. */
                    pthread_mutex_lock(&lock);
                    given_up += systems[s].count;
                    pthread_mutex_unlock(&lock);
                } else if (own[s].count)
                    qsort(own[s].item, (size_t)own[s].count, sizeof(*own[s].item), local_order);
            }
            if (own[s].failed)
                continue;
            for (int g = systems[s].first; g < systems[s].first + systems[s].count && !stop; g++)
                if (turn == 2 ? later[g] : games[g].first == !turn)
                    later[g] = !plan_game(g, &own[s], turn == 2, seen);
        }
out:
    pthread_mutex_lock(&lock);
    if (!opened)
        card_full();                  /* the next run must try this catalog again */
    planned = true;
    pthread_cond_broadcast(&network_wake);
    pthread_cond_broadcast(&makers_wake);
    if (multi)
        curl_multi_wakeup(multi);
    pthread_mutex_unlock(&lock);
    for (int s = 0; own && s < system_count; s++) {
        for (int i = 0; i < own[s].count; i++)
            free(own[s].item[i].file);
        free(own[s].item);
    }
    free(seen), free(own), free(later);
    tell_screen();
    return NULL;
}

/* ---- PNG to blocks ---- */

static void finish(struct job *j, const struct art_entry *e, bool failed)
{
    struct store *s = &systems[j->system].store;
    pthread_mutex_lock(&lock);
    if (j->retained) {
        j->over = true;                 /* want() may still look at it */
        if (!failed)
            j->result = *e;
    }
    for (int g = j->game; g >= 0; g = games[g].next) {
        struct art_entry *old, mine = *e;
        mine.game = games[g].hash;
        pthread_mutex_lock(&s->lock);
        old = games[g].place >= 0 ? &s->entry[games[g].place] : store_find(s, mine.game);
        bool keeps = old && old->width;
        if (!failed && (mine.width || !keeps) && !store_set(s, &mine, &games[g].place)) {
            card_full();
            failed = true;
        }
        pthread_mutex_unlock(&s->lock);
        if (failed)
            g < game_count ? given_up++ : extras_failed++;
        else
            settle(g, mine.width || keeps);
    }
    open_jobs--;
    network_done += !j->file;
    free(j->data);
    if (j->retained)
        j->file = NULL, j->data = NULL;
    else
        free(j);                        /* local or delivered straight to a maker */
    pthread_cond_signal(&network_wake);
    if (multi)
        curl_multi_wakeup(multi);
    pthread_mutex_unlock(&lock);
    tell_screen();
}

static void *maker(void *unused)
{
    (void)unused;
    for (;;) {
        struct picture p;
        struct art_entry e = { 0 };
        pthread_mutex_lock(&lock);
        while (!ready_count && !stop)
            pthread_cond_wait(&makers_wake, &lock);
        if (stop) {
            pthread_mutex_unlock(&lock);
            return NULL;
        }
        struct job *j = take_ready();
        pthread_cond_signal(&asker_wake);
        pthread_mutex_unlock(&lock);
        if (j->file) {
            j->data = store_read(j->file, &j->size);
            if (!j->data) {
                finish(j, &e, true);     /* the file itself may still be good */
                continue;
            }
        }
        e.picture = j->picture, e.kind = (art_u8)j->kind;
        if (j->data && picture_make(&p, j->data, j->size, j->cart)) {
            e.width = (art_u16)p.width, e.height = (art_u16)p.height;
            if (!store_add(&systems[j->system].store, p.blocks, p.size, &e)) {
                fprintf(stderr, "card: %s\n", strerror(errno));
                write_failed();
                free(p.blocks);
                finish(j, &e, true);
                continue;
            }
            pthread_mutex_lock(&lock);
            struct cell *c = &wall[wall_in++ % (WALL_COLUMNS * WALL_ROWS)];
            c->width = (int)art_small(p.width), c->height = (int)art_small(p.height);
            art_draw(c->pixel, 80, p.blocks + art_bytes(p.width, p.height), (art_u32)c->width, (art_u32)c->height);
            current_system = j->system;
            pthread_mutex_unlock(&lock);
            free(p.blocks);
        }
        finish(j, &e, false);
    }
}

static void *keeper(void *unused)
{
    (void)unused;
    for (;;) {
        struct timespec end;
        clock_gettime(CLOCK_MONOTONIC, &end);
        end.tv_sec += 2;
        pthread_mutex_lock(&lock);
        while (!made && !pthread_cond_timedwait(&keeper_wake, &lock, &end))
            ;
        bool last = made, done = planned && !open_jobs;
        pthread_mutex_unlock(&lock);
        bool kept = true;
        for (int s = 0; s < store_count(); s++)
            if (systems[s].open && !store_keep(&systems[s].store))
                kept = false;
        if (!kept) {
            write_failed();
            tell_screen();
        }
        /* The completed screen may stay open as long as the person wants.
         * Nothing can make the tables dirty again once all jobs have ended. */
        if (last || (done && kept))
            return NULL;
    }
}

/* ---- the network ---- */

/* libretro's own picture server is made for this. The same files on GitHub
 * step in when it is away, or up and empty, as in December 2026. */
static const char *const hosts[] = { "https://thumbnails.libretro.com", "https://raw.githubusercontent.com/libretro-thumbnails" };
#define HOSTS 2
static int64_t host_rests[HOSTS];       /* until then */
static int host_fails[HOSTS];           /* in a row, without any answer */
static int first_host, host_lacks;      /* where to ask first; pictures it didn't have but the other did */

static size_t take(char *data, size_t one, size_t n, void *context)
{
    struct job *j = context;
    if (n > PNG_MOST - j->size)
        return 0;
    if (j->size + n > j->room) {
        size_t room = j->room ? j->room * 2 : 256 << 10;
        while (room < j->size + n)
            room *= 2;
        uint8_t *more = realloc(j->data, room);
        if (!more)
            return 0;
        j->data = more, j->room = room;
    }
    memcpy(j->data + j->size, data, n);
    j->size += n;
    return n * one;
}

static void address(char *to, size_t size, const struct job *j)
{
    const char *kind = j->kind == 'B' ? "Named_Boxarts" : j->kind == 'S' ? "Named_Snaps" : "Named_Titles";
    const struct match_set *s = &list.sets[j->set];
    const char *test = getenv("BIRD_PICTURE_HOST");
    char raw[1024];
    size_t n;
    if (j->host == 0)
        snprintf(raw, sizeof(raw), "%s/%s/%s.png", s->name, kind, index_real_name(j->name));
    else {
        snprintf(raw, sizeof(raw), "%s", s->name);
        for (char *c = raw; *c; c++)
            *c = *c == ' ' ? '_' : *c;
        n = strlen(raw);
        snprintf(raw + n, sizeof(raw) - n, "/%.40s/%s/%s.png", s->commit, kind, index_real_name(j->name));
    }
    n = (size_t)snprintf(to, size, "%s/", test ? test : hosts[j->host]);
    for (const unsigned char *c = (unsigned char *)raw; *c && n + 4 < size; c++)
        if ((*c >= '0' && *c <= '9') || (*c >= 'a' && *c <= 'z') || (*c >= 'A' && *c <= 'Z') || strchr("/-._~", *c))
            to[n++] = (char)*c;
        else
            n += (size_t)snprintf(to + n, size - n, "%%%02X", *c);
    to[n] = 0;
}

static bool start(struct job *j)
{
    char url[4096];
    if (!j->curl && !(j->curl = curl_easy_init()))
        return false;
    j->size = 0;
    address(url, sizeof(url), j);
    CURL *c = j->curl;
    curl_easy_setopt(c, CURLOPT_URL, url);
    curl_easy_setopt(c, CURLOPT_PRIVATE, j);
    curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, take);
    curl_easy_setopt(c, CURLOPT_WRITEDATA, j);
    curl_easy_setopt(c, CURLOPT_USERAGENT, "picture-scraper/1");
    curl_easy_setopt(c, CURLOPT_PROTOCOLS_STR, getenv("BIRD_PICTURE_HOST") ? "http,https" : "https");
    curl_easy_setopt(c, CURLOPT_FAILONERROR, 1L);
    curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 15L);
    curl_easy_setopt(c, CURLOPT_LOW_SPEED_LIMIT, 500L);
    curl_easy_setopt(c, CURLOPT_LOW_SPEED_TIME, 20L);
    curl_easy_setopt(c, CURLOPT_BUFFERSIZE, 65536L);
    curl_easy_setopt(c, CURLOPT_CAINFO, env("BIRD_CERTIFICATES", "cacert.pem"));
    return curl_multi_add_handle(multi, c) == CURLM_OK;
}

/* A transfer ended. True: the job is over, one way or another. */
static bool ended(struct job *j, CURLcode result)
{
    long status = 0;
    curl_off_t rest = 0;
    struct art_entry e = { .picture = j->picture, .kind = (art_u8)j->kind };
    curl_easy_getinfo(j->curl, CURLINFO_RESPONSE_CODE, &status);
    curl_easy_getinfo(j->curl, CURLINFO_RETRY_AFTER, &rest);
    if (status)
        host_fails[j->host] = 0;
    if (result == CURLE_OK && status == 200 && j->size > 8) {
        curl_easy_cleanup(j->curl);
        j->curl = NULL;
        if (j->missing >> first_host & 1 && ++host_lacks >= 2)
            first_host = j->host, host_lacks = 0;       /* don't ask an empty server for every game */
        pthread_mutex_lock(&lock);
        queue_ready(j);
        pthread_mutex_unlock(&lock);
        return true;
    }
    if (status == 404 || status == 410) {
        j->missing |= 1 << j->host;
        j->host = !j->host;
        if (j->missing != (1 << HOSTS) - 1)
            return false;
        curl_easy_cleanup(j->curl);
        finish(j, &e, false);
        return true;
    }
    if (status == 429 || status == 403 || status >= 500) {
        host_rests[j->host] = kit_now() + 1000 * (rest > 0 && rest < 900 ? rest : 60);
        fprintf(stderr, "host %d says %ld, rests %ld s\n", j->host, status, rest ? (long)rest : 60);
        return false;
    }
    if (result == CURLE_PEER_FAILED_VERIFICATION && time(NULL) < 1766448000) {
        pthread_mutex_lock(&lock);
        broken_clock = true;            /* before 2025-12-23: the clock was never set */
        pthread_mutex_unlock(&lock);
    }
    fprintf(stderr, "transfer: %s\n", curl_easy_strerror(result));
    /* Perhaps only this one is away: two without an answer and it rests. */
    if (!status && ++host_fails[j->host] >= 2)
        host_rests[j->host] = kit_now() + 60000;
    if (!(j->missing >> !j->host & 1))
        j->host = !j->host;
    if (++j->tries < 5)
        return false;
    curl_easy_cleanup(j->curl);
    finish(j, &e, true);
    return true;
}

static void *network(void *unused)
{
    struct job *running[TRANSFERS] = { 0 }, *again[TRANSFERS] = { 0 };
    (void)unused;
    for (;;) {
        int active = 0, left, at_work;
        pthread_mutex_lock(&lock);
        for (int i = 0; i < TRANSFERS; i++)
            active += running[i] || again[i];
        while (!stop && (!online || lost || full || (!active && job_next == job_count && (!planned || wishes_left)) || (!active && ready_count > WAITING)))
            pthread_cond_wait(&network_wake, &lock);
        bool over = stop || (!active && job_next == job_count && planned && !wishes_left);
        for (int i = 0; i < TRANSFERS && !over; i++)
            if (!running[i] && !again[i] && job_next < job_count && ready_count <= WAITING) {
                again[i] = jobs[job_next++];
                again[i]->host = first_host;
            }
        pthread_mutex_unlock(&lock);
        if (over)
            break;
        int64_t now = kit_now();
        bool rests = true;
        for (int i = 0; i < TRANSFERS; i++) {
            struct job *j = again[i];
            if (j && host_rests[j->host] > now && host_rests[!j->host] <= now && !(j->missing >> !j->host & 1))
                j->host = !j->host;
            if (j && host_rests[j->host] <= now && start(j))
                running[i] = j, again[i] = NULL;
            rests = rests && !running[i];
        }
        pthread_mutex_lock(&lock);
        if (waiting != rests) {
            waiting = rests;
            tell_screen();
        }
        pthread_mutex_unlock(&lock);
        curl_multi_perform(multi, &at_work);
        for (CURLMsg *m; (m = curl_multi_info_read(multi, &left));) {
            struct job *j;
            CURLcode result = m->data.result;
            if (m->msg != CURLMSG_DONE)
                continue;
            curl_easy_getinfo(m->easy_handle, CURLINFO_PRIVATE, (char **)&j);
            curl_multi_remove_handle(multi, m->easy_handle);
            for (int i = 0; i < TRANSFERS; i++)
                if (running[i] == j) {
                    running[i] = NULL;
                    if (!ended(j, result))
                        again[i] = j;
                }
        }
        if (host_fails[0] >= 2 && host_fails[1] >= 2) {     /* nobody answers: the network is gone */
            memset(host_fails, 0, sizeof(host_fails));
            memset(host_rests, 0, sizeof(host_rests));
            for (int i = 0; i < TRANSFERS; i++) {
                if (running[i]) {
                    curl_multi_remove_handle(multi, running[i]->curl);
                    again[i] = running[i], running[i] = NULL;
                }
                if (again[i])
                    again[i]->tries = 0;
            }
            pthread_mutex_lock(&lock);
            lost = true;
            pthread_mutex_unlock(&lock);
            tell_screen();
            continue;
        }
        bool retry = false;
        for (int i = 0; i < TRANSFERS; i++)
            retry = retry || (again[i] && host_rests[again[i]->host] <= now);
        curl_multi_poll(multi, NULL, 0, retry ? 20 : 1000, NULL);
    }
    for (int i = 0; i < TRANSFERS; i++) {
        struct job *j = running[i] ? running[i] : again[i];
        if (running[i])
            curl_multi_remove_handle(multi, j->curl);
        if (j) {
            curl_easy_cleanup(j->curl);
            free(j->data);
            j->data = NULL;
        }
    }
    return NULL;
}

/* ---- Wi-Fi, through birdOS's own bird-phone (docs/APPS.md#wi-fi) ---- */

static struct { pid_t pid; int in, out; char line[128]; size_t length; } phone = { 0, -1, -1, "", 0 };

static bool phone_start(void)
{
    const char *const argv[] = { env("BIRD_PHONE", "bird-phone"), "online", NULL };
    int in[2], out[2];
    posix_spawn_file_actions_t a;
    if (pipe2(in, O_CLOEXEC))
        return false;
    if (pipe2(out, O_CLOEXEC))
        return close(in[0]), close(in[1]), false;
    posix_spawn_file_actions_init(&a);
    posix_spawn_file_actions_adddup2(&a, in[0], 0);
    posix_spawn_file_actions_adddup2(&a, out[1], 1);
    int error = posix_spawnp(&phone.pid, argv[0], &a, NULL, (char *const *)argv, environ);
    posix_spawn_file_actions_destroy(&a);
    close(in[0]), close(out[1]);
    if (error) {
        fprintf(stderr, "bird-phone: %s\n", strerror(error));
        close(in[1]), close(out[0]);
        phone.pid = 0;
        return false;
    }
    phone.in = in[1], phone.out = out[0], phone.length = 0;
    return true;
}

/* Lets go of Wi-Fi. Returns how bird-phone ended. */
static int phone_end(void)
{
    int status = 0;
    if (!phone.pid)
        return 0;
    close(phone.in), close(phone.out);
    while (waitpid(phone.pid, &status, 0) < 0 && errno == EINTR) {}
    phone.pid = 0, phone.in = phone.out = -1;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}

/* ---- the screen ---- */

static struct pollfd watched[2];
static int phone_answer = -1;           /* its exit status when it failed */

static void on_ready(void *unused)
{
    uint64_t n;
    (void)unused;
    if (watched[0].revents && read(watched[0].fd, &n, sizeof(n)) > 0)
        kit_post();
    if (watched[1].fd >= 0 && watched[1].revents) {
        ssize_t got = read(phone.out, phone.line + phone.length, sizeof(phone.line) - 1 - phone.length);
        if (got <= 0) {
            watched[1].fd = -1;
            phone_answer = phone_end();
            pthread_mutex_lock(&lock);
            lost = lost || online;
            online = false;
            pthread_mutex_unlock(&lock);
        } else {
            phone.length += (size_t)got;
            phone.line[phone.length] = 0;
            if (strchr(phone.line, '\n')) {
                if (!strncmp(phone.line, "ready", 5)) {
                    pthread_mutex_lock(&lock);
                    online = true;
                    lost = false;
                    pthread_cond_signal(&network_wake);
                    pthread_cond_signal(&asker_wake);
                    pthread_mutex_unlock(&lock);
                }
                phone.length = 0;
            } else if (phone.length == sizeof(phone.line) - 1)
                phone.length = 0;
        }
        kit_post();
    }
}

#include "scraper-status.h"

/* 12345 as 12,345 */
static const char *number(int n)
{
    static char text[4][24];
    static int turn;
    char *t = text[turn = (turn + 1) % 4];
    if (n >= 1000)
        snprintf(t, 24, "%d,%03d", n / 1000, n % 1000);
    else
        snprintf(t, 24, "%d", n);
    return t;
}

static void draw_wall(bool all)
{
    static struct cell c;
    const unsigned cells = WALL_COLUMNS * WALL_ROWS;
    if (all && wall_out)
        wall_out = wall_out > cells ? wall_out - cells : 0;
    for (;;) {
        unsigned at;
        pthread_mutex_lock(&lock);
        if (wall_in - wall_out > cells)
            wall_out = wall_in - cells;
        bool more = wall_out < wall_in;
        if (more)
            c = wall[at = wall_out++ % cells];
        pthread_mutex_unlock(&lock);
        if (!more)
            return;
        /* The thumbnail copy below writes whole rows directly into the canvas. */
        int x = (KIT_W - WALL_COLUMNS * CELL) / 2 + (int)(at % WALL_COLUMNS) * CELL;
        int y = (KIT_NARROW ? 66 : 70) + (int)(at / WALL_COLUMNS) * CELL;
        kit_fill(x, y, CELL, CELL, KIT_BACK);
        uint32_t *to = kit_canvas();
        for (int row = 0; row < c.height; row++)
            memcpy(to + (y + (CELL - c.height) / 2 + row) * KIT_W + x + (CELL - c.width) / 2, c.pixel + row * 80,
                   (size_t)c.width * 4);
        kit_changed(x, y, CELL, CELL);
    }
}

static const char *missing_label(void *data, int row)
{
    static char text[256];
    const char *name = strrchr(games[((int *)data)[row]].path, '/') + 1, *dot = strrchr(name, '.');
    snprintf(text, sizeof(text), "%.*s", dot ? (int)(dot - name) : 200, name);
    return text;
}

static const char *missing_value(void *data, int row)
{
    return systems[games[((int *)data)[row]].system].directory;
}

/* Only after planning and all jobs have finished. Games changed in this
 * run know their slot. The rest can use the sorted part of the store. */
static int missing_rows(int *rows)
{
    int count = 0;
    for (int system = 0; system < system_count; system++) {
        struct store *s = &systems[system].store;
        int first = systems[system].first, end = first + systems[system].count;
        pthread_mutex_lock(&s->lock);
        for (int g = first; g < end; g++)
            if (!entry_now(s, g).width)
                rows[count++] = g;
        pthread_mutex_unlock(&s->lock);
    }
    return count;
}

static bool show_missing(void)
{
    int *rows = malloc((size_t)(game_count + 1) * sizeof(*rows));
    int count = rows ? missing_rows(rows) : 0;
    bool leave = false;
    struct kit_list l = { .count = count, .label = missing_label, .value = missing_value, .data = rows, .scale = 2 };
    kit_page("WITHOUT A PICTURE");
    kit_status("To use your own, add images/NAME.png to the games folder");
    kit_help("B BACK");
    kit_list_draw(&l);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        leave = e.type == KIT_QUIT;
        if (leave || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        kit_list_event(&l, e);
    }
    free(rows);
    return leave;
}

static void run_wifi_screen(void)
{
    const char *const argv[] = { env("BIRD_WIFI_SCREEN", "/flash/bird/bird-input-tester"), "--wifi", NULL };
    pid_t pid;
    int status;
    kit_close();
    if (!posix_spawn(&pid, argv[0], NULL, NULL, (char *const *)argv, environ))
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    kit_open(0);
}

/* 0: left, perhaps to go on behind the menu. 1: to the settings, and then start
 * over. 3: stopped. */
static int screen(void)
{
    int64_t began = 0, drawn = -1000;
    int done_before = 0, automatic = 0;
    bool fresh = true, over = false, asked_wifi = false, given = false;
    for (;;) {
        pthread_mutex_lock(&lock);
        int got = have, nothing = none, bad = given_up, left = open_jobs, fetch = network_jobs, fetched = network_done;
        int where = current_system;
        bool all_planned = planned, is_lost = lost, is_online = online, is_full = full, is_waiting = waiting;
        bool clock_wrong = broken_clock;
        over = planned && !open_jobs;
        int videos = clip_count, filmed = clips_done;
        bool filming = !clips_planned || clips_done < clip_count;
        pthread_mutex_unlock(&lock);
        if (fetch && !asked_wifi && !over) {
            asked_wifi = true;
            phone_answer = -1;
            wifi_ask_on("SCRAPER");
            if (phone_start())
                watched[1] = (struct pollfd){ phone.out, POLLIN, 0 };
            else
                phone_answer = 69;
        }
        if ((over || is_full) && phone.pid) {   /* the radio goes off with the last picture */
            watched[1].fd = -1;
            phone_end();
        }
        if (fresh) {
            kit_page("SCRAPER");
            draw_wall(true);
        }
        draw_wall(false);
        bool problem = !over && (is_full || is_lost || phone_answer > 0);
        if (is_online && !began)
            began = kit_now(), done_before = fetched;
        if (fresh || over || problem || kit_now() - drawn >= 200) {     /* Y sets drawn back */
            int settled = got + nothing + bad;
            drawn = kit_now();
            scraper_progress(over ? 1 : settled, over ? 1 : game_count ? game_count : 1);
            if (over && !game_count)
                line_text(364, 3, KIT_TEXT, "NO GAMES ON THIS CARD YET");
            else if (over && !nothing && !bad && !is_full)
                line(364, 3, KIT_GOOD, got == 1 ? "YOUR GAME HAS A PICTURE" : "ALL %s GAMES HAVE A PICTURE", number(got));
            else
                line(364, 3, over ? KIT_GOOD : KIT_TEXT, "%s OF %s GAMES", number(got), number(game_count));
            if (is_full)
                line_text(398, 2, KIT_BAD, "The card is full or can't be written to. Downloaded pictures are saved.");
            else if (over && filming && videos)
                line(398, 2, KIT_QUIET, "Making video clip %d of %d", filmed + 1, videos);
            else if (over)
                line(398, 2, KIT_QUIET, bad ? "%s could not be fetched. Open this again later." : nothing ?
                     "%s without one. X shows them." : setting() == ON ? AUTO_NEW_GAMES
                     : "For new games, open this again.", number(bad ? bad : nothing));
            else if (phone_answer == 78)
                line_text(398, 2, KIT_ACTIVE, "Connect to Wi-Fi once, and it continues automatically.");
            else if (phone_answer == 69)
                line_text(398, 2, KIT_BAD, "This card has no Wi-Fi.");
            else if (phone_answer > 0 || is_lost)
                line_text(398, 2, KIT_ACTIVE, clock_wrong ? "The date is wrong, so the server can't be verified." :
                     "No connection. Downloaded pictures are saved.");
            else if (is_waiting && is_online && fetch)
                line_text(398, 2, KIT_QUIET, "The picture server is busy. Try again later.");
            else if (!is_online && fetch)
                line_text(398, 2, KIT_QUIET, "Connecting to Wi-Fi");
            else if (!all_planned && !fetch)
                line_text(398, 2, KIT_QUIET, "Checking your games");
            else if (where >= 0) {
                int64_t spent = kit_now() - began;
                int done = fetched - done_before;
                if (began && done > 20 && spent > 4000 && all_planned)
                    line(398, 2, KIT_QUIET, "%s   About %d min left", systems[where].label,
                         (int)((int64_t)left * spent / done / 60000) + 1);
                else
                    line(398, 2, KIT_QUIET, "%s", systems[where].label);
            }
            const char *help = is_full || phone_answer == 69 ? "START SETTINGS   B BACK"
                : phone_answer == 78 ? "A JOIN WI-FI   B BACK" : problem ? "A TRY AGAIN   B BACK"
                : over ? nothing || bad ? "X SHOW THEM   START SETTINGS   B BACK" : "START SETTINGS   B BACK"
                : "X STOP   START SETTINGS   B LEAVE IT RUNNING";
            static const char *shown;
            if (fresh || shown != help)
                kit_help(shown = help);
            given = problem;
            fresh = false;
        }
        /* A lost network is tried again a few times without anybody. */
        bool alone = problem && is_lost && !is_full && automatic < 5;
        struct kit_event e = kit_wait(alone ? 10000 : (over && !filming) || problem ? -1 : 250);
        if (alone && e.type == KIT_TIME)
            automatic++, e = (struct kit_event){ KIT_PRESS, KIT_A };
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return 0;
        if (e.type == KIT_PRESS && e.code == KIT_START)
            return 1;                   /* the settings, then from the top */
        if (e.type == KIT_PRESS && e.code == KIT_X && !over && !problem)
            return 3;                   /* stop: what is done is kept */
        if (e.type == KIT_PRESS && e.code == KIT_X && over && !is_full && (nothing || bad)) {
            if (show_missing())
                return 0;
            fresh = true;
        }
        if (e.type == KIT_PRESS && e.code == KIT_A && given && !is_full && phone_answer != 69) {
            if (phone_answer == 78)
                run_wifi_screen(), fresh = true;
            if (phone.pid) {
                watched[1].fd = -1;
                phone_end();
            }
            pthread_mutex_lock(&lock);
            online = lost = broken_clock = false;
            pthread_mutex_unlock(&lock);
            phone_answer = -1;
            asked_wifi = false;
            began = 0;
        }
    }
}

#include "settings-screen.h"

/* The one question for who skipped the welcome, or added this app later. The
 * handheld runs it between two screens, once. Not answered in a minute: No, so
 * that nobody is asked a third time. */
static int ask(void)
{
    const char *marker = env("BIRD_ASK", "/run/bird/art-ask");
    if (setting() != UNASKED || !kit_open(0)) {
        unlink(marker);
        return 0;
    }
    kit_page(ASK_TITLE);
    kit_text(50, 150, 3, KIT_TEXT, ASK_LINE_1);
    kit_text(50, 190, 3, KIT_TEXT, ASK_LINE_2);
    kit_text(50, 260, 2, KIT_QUIET, ASK_NOTE_1);
    kit_text(50, 290, 2, KIT_QUIET, ASK_NOTE_2);
    kit_help(ASK_BUTTONS);
    for (int64_t until = kit_now() + 60000;;) {
        int64_t left = until - kit_now();
        struct kit_event e = left > 0 ? kit_wait((int)left) : (struct kit_event){ KIT_TIME, 0 };
        if (e.type == KIT_QUIT)
            break;                      /* taken away: it comes again */
        bool no = (e.type == KIT_PRESS && e.code == KIT_B) || (e.type == KIT_TIME && kit_now() >= until);
        if (no || (e.type == KIT_PRESS && e.code == KIT_A)) {
            home_write("auto", no ? "off\n" : "on\n");
            unlink(marker);
            break;
        }
    }
    kit_close();
    return 0;
}

/* No screen: the menu, an app or a game has it. Ends with the last picture,
 * after a minute of fetching, or as soon as something needs the air. A game
 * ends it from outside. What isn't done goes on the next time. */
static void quiet(void)
{
    int64_t until = 0;
    for (;;) {
        pthread_mutex_lock(&lock);
        bool over = planned && !open_jobs, stuck = full || lost;
        int fetch = network_jobs;
        pthread_mutex_unlock(&lock);
        if (over || stuck || in_the_way() || setting() != ON || (until && kit_now() >= until))
            return;
        if (fetch && !until) {
            if (!wifi_is_on() || !phone_start())
                return;                 /* never switches it on */
            watched[1] = (struct pollfd){ phone.out, POLLIN, 0 };
            until = kit_now() + 60000;
        }
        if (poll(watched, 2, 250) > 0)
            on_ready(NULL);
        if (until && !phone.pid)
            return;
    }
}

/* The whole of what is left, for as long as the base lets us. It hears
 * "progress DONE TOTAL", and nothing for a minute would end us. */
static int as_job(void)
{
    int64_t said = 0;
    if (!phone_start())
        return 75;
    watched[1] = (struct pollfd){ phone.out, POLLIN, 0 };
    for (;;) {
        pthread_mutex_lock(&lock);
        bool over = planned && !open_jobs, is_full = full, is_lost = lost;
        bool missed = given_up || extras_failed;
        int done = have + none + given_up;
        pthread_mutex_unlock(&lock);
        if (is_full)
            return 1;
        if (over)
            return missed ? 75 : 0;
        if (is_lost || !phone.pid || in_the_way())
            return 75;
        if (kit_now() - said >= 5000) {
            said = kit_now();
            printf("progress %d %d\n", done, game_count);
            fflush(stdout);
        }
        if (poll(watched, 2, 250) > 0)
            on_ready(NULL);
    }
}

/* Join only threads that started. The keeper gets the last turn after all
 * the writers are done, including when a later thread could not start. */
static struct {
    pthread_t keep, thread[MAKERS + 4];  /* plan, network, asker, clips */
    int count;
    bool keeping, curl;
} workers;

static bool start_thread(void *(*work)(void *))
{
    if (pthread_create(&workers.thread[workers.count], NULL, work, NULL))
        return false;
    workers.count++;
    return true;
}

static bool start_workers(bool automatic)
{
    if (!game_count) {
        planned = clips_planned = true;
        return true;
    }
    if (shots && !add_shots()) {
        shots = false;
        return false;
    }
    if (curl_global_init(CURL_GLOBAL_DEFAULT))
        return false;
    workers.curl = true;
    multi = curl_multi_init();
    if (!multi || curl_multi_setopt(multi, CURLMOPT_MAX_HOST_CONNECTIONS, (long)TRANSFERS))
        return false;
    wake_screen = eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK);
    if (wake_screen < 0)
        return false;
    watched[0] = (struct pollfd){ wake_screen, POLLIN, 0 };
    watched[1] = (struct pollfd){ -1, POLLIN, 0 };
    kit_watch(watched, 2, on_ready, NULL);
    pthread_condattr_t attr;
    if (pthread_condattr_init(&attr))
        return false;
    bool ok = !pthread_condattr_setclock(&attr, CLOCK_MONOTONIC) && !pthread_cond_init(&keeper_wake, &attr);
    pthread_condattr_destroy(&attr);
    if (!ok)
        return false;
    if (pthread_create(&workers.keep, NULL, keeper, NULL)) {
        pthread_cond_destroy(&keeper_wake);
        return false;
    }
    workers.keeping = true;
    if (!start_thread(plan) || !start_thread(network) || !start_thread(asker) ||
        (!automatic && !start_thread(clipper)))
        return false;
    for (int i = 0; i < MAKERS; i++)
        if (!start_thread(maker))
            return false;
    return true;
}

static void join_workers(void)
{
    stop_clip_player();
    for (int i = 0; i < workers.count; i++)
        pthread_join(workers.thread[i], NULL);
    if (workers.keeping) {
        pthread_mutex_lock(&lock);
        made = true;
        pthread_cond_signal(&keeper_wake);
        pthread_mutex_unlock(&lock);
        pthread_join(workers.keep, NULL);
        pthread_cond_destroy(&keeper_wake);
    }
    kit_watch(NULL, 0, NULL, NULL);
    if (wake_screen >= 0)
        close(wake_screen);
    if (multi)
        curl_multi_cleanup(multi);
    if (workers.curl)
        curl_global_cleanup();
    /* The linked queue borrows retained jobs. A local path is part of
     * its job allocation. Only a job outside jobs[] belongs to the queue. */
    while (ready) {
        struct job *j = take_ready();
        if (!j->retained) {
            free(j->data);
            free(j);
        }
    }
    for (int i = 0; i < job_count; i++) {
        free(jobs[i]->data);
        free(jobs[i]);
    }
    while (wishes) {
        struct wish *one = wishes;
        wishes = one->next;
        free(one->libretro);
        free(one);
    }
    free(jobs);
}

int main(int argc, char **argv)
{
    bool job = argc > 1 && !strcmp(argv[1], "--job"), again = false;
    bool automatic = job || (argc > 1 && !strcmp(argv[1], "--auto"));    /* no screen */
    int result = 0;
    char name[512], stamp[80] = "";
    size_t size;
    roms = env("BIRD_ROMS", "/storage/roms");
    files = env("BIRD_FILES", "/storage/bird-data/Bird/app-files/scraper");
    state = env("BIRD_STATE", "/storage/bird-data/Bird/state");
    signal(SIGPIPE, SIG_IGN);
    if (argc > 1 && !strcmp(argv[1], "--ask"))
        return ask();
    if (!list_stamp(stamp, sizeof(stamp)) && automatic)
        return job ? 75 : 0;
    if (automatic && !job) {
        /* Nearly every time this ends here, having read two short files. */
        /* A run that was left is the base's to finish. */
        if (setting() == OFF || in_the_way() || !new_games(stamp) || !access(job_file(), F_OK))
            return 0;
        if (setting() == UNASKED) {
            int fd = open(env("BIRD_ASK", "/run/bird/art-ask"), O_WRONLY | O_CREAT | O_CLOEXEC, 0600);
            return fd < 0 || close(fd) ? 1 : 0;
        }
        setpriority(PRIO_PROCESS, 0, 19);
        syscall(SYS_ioprio_set, 1, 0, 3 << 13);
        sched_setscheduler(0, SCHED_IDLE, &(struct sched_param){ 0 });
    } else if (!job) {
        if (!kit_open(0))
            return 1;
        int awake = open(env("BIRD_STAY_AWAKE", "/run/bird/stay-awake"), O_RDWR | O_CREAT | O_CLOEXEC, 0600);
        if (awake >= 0)
            flock(awake, LOCK_EX | LOCK_NB);        /* a closed lid only darkens the screen */
        kit_page("SCRAPER");
        kit_help("B BACK");
        kit_show();
    }
    snprintf(name, sizeof(name), "%s", env("BIRD_PICTURE_INDEX", "picture-index.bin"));
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    struct stat st;
    void *data = fd < 0 || fstat(fd, &st) ? MAP_FAILED : mmap(NULL, size = (size_t)st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    if (fd >= 0)
        close(fd);
    if (data == MAP_FAILED || !match_open(&list, data, size)) {
        if (automatic)
            return 1;
        kit_message("SCRAPER", "This app is damaged. Add it again.");
        kit_close();
        return 1;
    }
    settings_load();
    match_home = chosen.region == 1 ? R_EUROPE | R_WORLD : chosen.region == 2 ? R_JAPAN : R_USA | R_WORLD;
    if (!read_catalog()) {
        if (automatic)
            return job ? 75 : 0;
        kit_message("SCRAPER", "The list of games isn't ready yet. Go back to the menu and try again in a minute.");
        kit_close();
        return 0;
    }
    if (game_count) {
        list_id = 14695981039346656037ULL;
        for (unsigned i = 0; i < list.head->sets; i++)
            for (int k = 0; k < 40; k++)
                list_id = (list_id ^ (art_u8)list.sets[i].commit[k]) * 1099511628211ULL;
        shots = shots_wanted();
        missed_load();
    } else if (!automatic) {
        match_close(&list);
        munmap(data, size);
        data = MAP_FAILED;
        free(catalog.data);
        catalog.data = NULL;
    }
    mkdir(files, 0755);
    /* One at a time in the store. The screen waits the moment it takes the one
     * without a screen to see that it is open, and end. */
    snprintf(name, sizeof(name), "%s/lock", files);
    int alone = open(name, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (automatic) {
        if (alone < 0 || flock(alone, LOCK_EX | LOCK_NB))
            return job ? 75 : 0;
    } else if (!kit_lock(alone, "SCRAPER")) {
        if (alone >= 0)
            close(alone);
        kit_close();
        return 0;
    }
    bool started = start_workers(automatic);
    if (started && !automatic)
        unlink(job_file());             /* the screen does it from here */
    int left = 0;
    if (!started) {
        result = 1;
    } else if (job) {
        result = game_count ? as_job() : 0;
    } else if (automatic) {
        quiet();
    } else {
        left = screen();
        again = left == 1;
        line_text(398, 2, KIT_QUIET, "One moment");
        kit_show();
    }
    pthread_mutex_lock(&lock);
    bool complete = planned && !open_jobs && !given_up && !extras_failed && !full && !lost && !again;
    bool unfinished = !(planned && !open_jobs) && !full && phone_answer != 69 && phone_answer != 78;
    int fetched = network_done;
    stop = true;
    pthread_cond_broadcast(&makers_wake);
    pthread_cond_broadcast(&network_wake);
    pthread_cond_broadcast(&asker_wake);
    if (multi)
        curl_multi_wakeup(multi);
    pthread_mutex_unlock(&lock);
    join_workers();
    phone_end();
    for (int i = 0; i < store_count(); i++)
        if (systems[i].open)
            store_close(&systems[i].store);
    free(systems);
    free(games);
    free(catalog.data);
    free(missed);
    if (data != MAP_FAILED) {
        match_close(&list);
        munmap(data, size);
    }
    if (!started) {
        if (!automatic)
            kit_message("SCRAPER", "Couldn't open it.");
        kit_close();
        return result;
    }
    /* The last table can fail after all pictures were made. */
    if (full) {
        complete = false;
        if (job)
            result = 1;
    }
    if (complete) {
        seen_list(stamp);
        if (chosen.replace)             /* once over the whole card, not at every run */
            chosen.replace = false, settings_save();
    }
    if (!automatic && left == 0 && unfinished)
        hand_over();
    if (job && complete && fetched)
        bird_notice("notice", 3000, "box-art-finished");
    if (again) {
        bool leaving = settings_page();
        kit_close();
        if (leaving)
            return 0;
        execv("/proc/self/exe", argv);
        perror("again");
        return 1;
    }
    /* The rest goes with the process. */
    struct rusage use;
    getrusage(RUSAGE_SELF, &use);
    if (!job)
        printf("games %d with %d without %d failed %d memory %ld KB\n", game_count, have, none, given_up, use.ru_maxrss);
    kit_close();
    return result;
}
