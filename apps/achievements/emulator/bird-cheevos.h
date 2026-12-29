/* SPDX-License-Identifier: GPL-2.0-or-later */
/* RetroAchievements without a network, for the emulators.
 *
 * rcheevos asks its server four things: who is this, what does this game have,
 * what is unlocked already, and "this was just unlocked". Here the card answers.
 * No socket, no other process and no network while a game runs. The app hands
 * the unlocks in later (docs/ACHIEVEMENTS.md).
 *
 * Without the app this costs one open() of a file that isn't there.
 * Include it after rcheevos' own rc_client.h. */
#ifndef BIRD_CHEEVOS_H
#define BIRD_CHEEVOS_H

#include <stdbool.h>
#ifdef __cplusplus
extern "C" {
#endif

/* What the emulator tells rcheevos. The real ones never enter an emulator. */
#define BC_HASH "00000000000000000000000000000000"
#define BC_TOKEN "card"

/* Signed in, switched on, and the app is still on this card. */
bool bird_cheevos_on(void);
const char *bird_cheevos_user(void);
/* Name the game before rcheevos asks for it. Reads nothing yet. */
void bird_cheevos_game(const char *rom);
/* Before a game is closed: an unlock of its last moment is on the card. */
void bird_cheevos_finish(void);

#ifdef __cplusplus
}
#endif

/* One file of the emulator defines this and holds the rest. */
#ifdef BIRD_CHEEVOS_BODY

#include <pthread.h>
#include <sched.h>
#include "bird-cheevos-store.h"

#define BC_NOTICE 101000001u     /* the site's notice about unknown clients, no achievement */

static const char *bc_installed = "/storage/bird-data/Bird/apps/installed.tsv";
/* There while someone other than the first person plays (docs/PLAYERS.md). The
 * account is the first person's, and so is what it earns. */
static const char *bc_player = "/run/bird/player";

struct bc_job {
    struct bc_job *next;
    char *post, *agent;
    rc_client_server_callback_t callback;
    void *data;
};

static struct {
    pthread_mutex_t lock;
    pthread_cond_t idle;
    struct bc_job *first, *last;
    bool working;
    char rom[4096], user[64];
    unsigned score, casual;
    struct bc_game game;
    int listed;
} bc = { .lock = PTHREAD_MUTEX_INITIALIZER, .idle = PTHREAD_COND_INITIALIZER };

bool bird_cheevos_on(void)
{
    static int known;
    char path[512], *text, *line;
    if (known)
        return known > 0;
    known = -1;
    if (!(text = bc_read(bc_path(path, sizeof(path), "on"), 256, NULL)))
        return false;
    line = text;
    text[strcspn(text, "\n")] = 0;
    bc_clean(bc.user, sizeof(bc.user), bc_column(&line));
    bc.score = strtoul(bc_column(&line), NULL, 10);
    bc.casual = strtoul(bc_column(&line), NULL, 10);
    free(text);
    if (!access(bc_player, F_OK))
        return false;
    if (!*bc.user || strpbrk(bc.user, "\"\\") || !(text = bc_read(bc_installed, 65536, NULL)))
        return false;
    if (strstr(text, "\napp\tachievements\t"))
        known = 1;
    free(text);
    return known > 0;
}

const char *bird_cheevos_user(void)
{
    return bc.user;
}

void bird_cheevos_game(const char *rom)
{
    pthread_mutex_lock(&bc.lock);
    snprintf(bc.rom, sizeof(bc.rom), "%s", rom ? rom : "");
    bc.listed = 2;
    pthread_mutex_unlock(&bc.lock);
}

static unsigned long bc_number(const char *post, const char *name)
{
    size_t n = strlen(name);
    for (const char *p = post; p; p = strchr(p, '&') ? strchr(p, '&') + 1 : NULL)
        if (!strncmp(p, name, n) && p[n] == '=')
            return strtoul(p + n + 1, NULL, 10);
    return 0;
}

static bool bc_request(const char *post, const char *name)
{
    const char *r = !strncmp(post, "r=", 2) ? post : strstr(post, "&r=");
    size_t n = strlen(name);
    if (!r)
        return false;
    r = strchr(r, '=') + 1;
    return !strncmp(r, name, n) && (!r[n] || r[n] == '&');
}

static void bc_refuse(struct bc_text *out, const char *why)
{
    bc_add(out, "{\"Success\":false,\"Error\":\"%s\"}", why);
}

/* The app looks at these first when it is online. Losing one costs nothing. */
static void bc_want(const char *rom)
{
    char path[512], line[4200];
    char *text = bc_read(bc_path(path, sizeof(path), "wanted"), 65536, NULL);
    int n = snprintf(line, sizeof(line), "\n%s\n", rom);
    bool known = n <= 0 || (size_t)n >= sizeof(line) || strchr(rom, '\n') || strchr(rom, '\t') ||
                 (text && (strstr(text, line) || strlen(text) > 60000));
    free(text);
    int fd = known ? -1 : open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd >= 0) {
        ssize_t done = write(fd, line, n);
        (void)done;
        close(fd);
    }
}

static void bc_sets(struct bc_text *out)
{
    char name[64], path[512];
    if (bc.listed != 1) {
        bc_want(bc.rom);
        bc_refuse(out, "This game's list comes when you are online next.");
        return;
    }
    if (!bc.game.id) {
        /* The site doesn't know this file. rcheevos then does nothing more. */
        bc_add(out, "{\"Success\":true,\"GameId\":0,\"Title\":\"\",\"ConsoleId\":0,"
                    "\"ImageIconUrl\":\"\",\"RichPresenceGameId\":0,\"RichPresencePatch\":\"\",\"Sets\":[]}");
        return;
    }
    snprintf(name, sizeof(name), "sets/%s.json", bc.game.hash);
    out->data = bc_read(bc_path(path, sizeof(path), name), 32u << 20, &out->used);
    out->room = out->used + 1;
    if (!out->data) {
        out->used = out->room = 0;
        bc_want(bc.rom);
        bc_refuse(out, "This game's list comes when you are online next.");
    }
}

/* Unlocks the site told us about, then the ones that still wait here. Returns
 * how many of the game's own achievements they are. */
static unsigned bc_unlocked(struct bc_text *out, unsigned game)
{
    char name[32], path[512];
    unsigned count = 0, notice = 0;
    snprintf(name, sizeof(name), "done/%u", game);
    char *text = bc_read_lines(bc_path(path, sizeof(path), name), 4u << 20);
    unsigned *seen = NULL;
    size_t room = 0, lines = 0;
#define BC_ONE(one, when) do { \
        bool twice = false; \
        for (unsigned i = 0; i < count; i++) \
            twice |= seen[i] == (one); \
        if (!twice && count == room) { \
            unsigned *more = (unsigned *)realloc(seen, (room = room * 2 + 64) * sizeof(*seen)); \
            if (!more) { out->failed = true; twice = true; } else seen = more; \
        } \
        if (!twice && (one)) { \
            bc_add(out, "%s{\"ID\":%u,\"When\":%lld}", count ? "," : "", (one), (long long)(when)); \
            notice |= (one) == BC_NOTICE; \
            seen[count++] = (one); \
        } \
    } while (0)
    /* Each is looked for among those before it. No game has more than a few
     * thousand, so a longer file is damaged. */
    for (char *line = text, *next; line && *line && !out->failed && lines < 8192; line = next, lines++) {
        if ((next = strchr(line, '\n')))
            *next++ = 0;
        unsigned id = strtoul(bc_column(&line), NULL, 10);
        BC_ONE(id, atoll(bc_column(&line)));
    }
    free(text);
    int fd = open(bc_path(path, sizeof(path), "queue"), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd >= 0) {
        struct bc_queue q = bc_load_queue(fd);
        for (size_t i = 0; i < q.count && !out->failed; i++)
            if (q.items[i].game == game && !strcmp(q.items[i].user, bc.user))
                BC_ONE(q.items[i].id, q.items[i].wall);
        free(q.items);
        close(fd);
    }
#undef BC_ONE
    free(seen);
    return count - notice;
}

static void bc_award(struct bc_text *out, const char *post, const char *agent, int *status)
{
    struct bc_unlock u;
    struct bc_text have = {0};
    memset(&u, 0, sizeof(u));
    u.id = bc_number(post, "a");
    if (u.id == BC_NOTICE) {
        bc_add(out, "{\"Success\":true,\"AchievementID\":%u,\"AchievementsRemaining\":9999,"
                    "\"Score\":%u,\"SoftcoreScore\":%u}", u.id, bc.score, bc.casual);
        return;
    }
    if (!u.id || bc.listed != 1 || !bc.game.id || bc_number(post, "h")) {
        bc_refuse(out, "Only casual unlocks can be kept offline.");
        return;
    }
    bc_now(&u);
    /* A repeated attempt says how long ago it was. */
    long long ago = bc_number(post, "o");
    u.wall -= ago;
    u.uptime -= ago;
    u.game = bc.game.id;
    memcpy(u.hash, bc.game.hash, sizeof(u.hash));
    snprintf(u.user, sizeof(u.user), "%s", bc.user);
    snprintf(u.agent, sizeof(u.agent), "%s", agent);
    if (!bc_keep(&u)) {
        /* A full card, for example. rcheevos says so and tries again. */
        *status = RC_API_SERVER_RESPONSE_RETRYABLE_CLIENT_ERROR;
        return;
    }
    unsigned done = bc_unlocked(&have, u.game);
    free(have.data);
    bc_add(out, "{\"Success\":true,\"AchievementID\":%u,\"AchievementsRemaining\":%u,"
                "\"Score\":%u,\"SoftcoreScore\":%u}", u.id,
           done < bc.game.count ? bc.game.count - done : 0, bc.score, bc.casual);
}

/* The body to give rcheevos for one request, and its HTTP status. */
static struct bc_text bc_answer(const char *post, const char *agent, int *status)
{
    struct bc_text out = {0};
    *status = 200;
    if (bc.listed == 2)
        bc.listed = bc_find_game(bc.rom, &bc.game);
    if (bc_request(post, "login2")) {
        bc_add(&out, "{\"Success\":true,\"User\":\"%s\",\"Token\":\"" BC_TOKEN "\",\"Score\":%u,"
                     "\"SoftcoreScore\":%u,\"Messages\":0}", bc.user, bc.score, bc.casual);
    } else if (bc_request(post, "achievementsets")) {
        bc_sets(&out);
    } else if (bc_request(post, "startsession")) {
        bc_add(&out, "{\"Success\":true,\"Unlocks\":[");
        bc_unlocked(&out, bc_number(post, "g"));
        bc_add(&out, "],\"HardcoreUnlocks\":[],\"ServerNow\":%lld}", (long long)time(NULL));
    } else if (bc_request(post, "awardachievement")) {
        bc_award(&out, post, agent, status);
    } else if (bc_request(post, "ping")) {
        bc_add(&out, "{\"Success\":true}");
    } else {
        bc_refuse(&out, "Not available offline.");
    }
    if (out.failed) {
        free(out.data);
        memset(&out, 0, sizeof(out));
        *status = RC_API_SERVER_RESPONSE_RETRYABLE_CLIENT_ERROR;
    }
    return out;
}

/* Lives only while something is asked. Reading, parsing a game's list and the
 * wait for the card all happen here, never on the thread that draws. */
static void *bc_worker(void *unused)
{
    (void)unused;
    pthread_mutex_lock(&bc.lock);
    while (bc.first) {
        struct bc_job *job = bc.first;
        if (!(bc.first = job->next))
            bc.last = NULL;
        pthread_mutex_unlock(&bc.lock);
        rc_api_server_response_t answer;
        memset(&answer, 0, sizeof(answer));
        int status;
        struct bc_text body = bc_answer(job->post, job->agent, &status);
        answer.body = body.data ? body.data : "";
        answer.body_length = body.used;
        answer.http_status_code = status;
        job->callback(&answer, job->data);
        free(body.data);
        free(job->post);
        free(job->agent);
        free(job);
        pthread_mutex_lock(&bc.lock);
    }
    bc.working = false;
    pthread_cond_broadcast(&bc.idle);
    pthread_mutex_unlock(&bc.lock);
    return NULL;
}

/* In place of the HTTP request. The callback runs on the worker. */
static void bird_cheevos_call(const rc_api_request_t *request, const char *agent,
                              rc_client_server_callback_t callback, void *data)
{
    struct bc_job *job = (struct bc_job *)calloc(1, sizeof(*job));
    pthread_attr_t plain;
    pthread_t thread;
    bool ok = job && (job->post = strdup(request->post_data ? request->post_data : "")) &&
              (job->agent = strdup(agent ? agent : ""));
    if (ok) {
        job->callback = callback;
        job->data = data;
        pthread_mutex_lock(&bc.lock);
        if (!bc.working) {
            struct sched_param none;
            memset(&none, 0, sizeof(none));
            pthread_attr_init(&plain);
            pthread_attr_setdetachstate(&plain, PTHREAD_CREATE_DETACHED);
            /* A game's thread may be real-time. This one never is. */
            pthread_attr_setinheritsched(&plain, PTHREAD_EXPLICIT_SCHED);
            pthread_attr_setschedpolicy(&plain, SCHED_OTHER);
            pthread_attr_setschedparam(&plain, &none);
            pthread_attr_setstacksize(&plain, 512 * 1024);
            /* It waits for the lock until the job is in the list. */
            ok = bc.working = !pthread_create(&thread, &plain, bc_worker, NULL);
            pthread_attr_destroy(&plain);
        }
        if (ok) {
            if (bc.last)
                bc.last->next = job;
            else
                bc.first = job;
            bc.last = job;
        }
        pthread_mutex_unlock(&bc.lock);
    }
    if (!ok) {
        rc_api_server_response_t answer;
        memset(&answer, 0, sizeof(answer));
        answer.body = "";
        answer.http_status_code = RC_API_SERVER_RESPONSE_RETRYABLE_CLIENT_ERROR;
        if (job) {
            free(job->post);
            free(job->agent);
            free(job);
        }
        callback(&answer, data);
    }
}

void bird_cheevos_finish(void)
{
    pthread_mutex_lock(&bc.lock);
    while (bc.working)
        pthread_cond_wait(&bc.idle, &bc.lock);
    pthread_mutex_unlock(&bc.lock);
}

#endif
#endif
