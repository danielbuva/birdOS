/* SPDX-License-Identifier: GPL-2.0-or-later */
/* birdOS achievements: the part that talks to retroachievements.org.
 *
 *   (nothing)        the screen, in screen.c
 *   signin           reads "user<TAB>name" and "password<TAB>word" lines
 *   signout          forgets the sign-in, keeps what waits
 *   sync [all]       hands unlocks in, then fetches lists for games
 *   status           what a screen shows, one fact a line
 *
 * It runs only when a person opens it or while Wi-Fi is up for another reason,
 * and never beside a game. docs/ACHIEVEMENTS.md has the rules it follows. */
#define _GNU_SOURCE
#include <curl/curl.h>
#include <ctype.h>
#include <dirent.h>
#include <rc_api_info.h>
#include <rc_api_runtime.h>
#include <rc_api_user.h>
#include <rc_error.h>
#include <rc_util.h>
#include <signal.h>
#include "hash.h"
#include "store.h"
#include "../kit/bird-write.h"

#define VERSION "0.1"
#define AGENT "birdOS-Offline/" VERSION
#define DAY 86400LL
#define MAX_AGO (14 * DAY)      /* the oldest unlock whose time the site takes */
#define WARNING_ID 101000001u   /* the site's notice about unknown clients */
#define NO_HASH "00000000000000000000000000000000"  /* a file that can't have a list */
#ifndef SITE
#define SITE "https://retroachievements.org"
#endif
#ifndef GAP_MS
#define GAP_MS 300              /* between two requests */
#endif
/* No unlock is older than this program. A clock that says so was lost. */
#ifndef BORN
#define BORN 1797984000LL       /* 2026-12-23 */
#endif

/* UNREAD: a file of one game can't be read. That game waits, the others go on. */
enum { DONE = 0, FAILED = 1, UNREAD = 2, OFFLINE = 75, SIGN_IN = 77, NO_ACCOUNT = 78 };

struct title { char *path, hash[33]; long long size, mtime, fetched; unsigned id, count; bool now; };

int screen(const char *home);

static char user[64], token[256];
static struct title *titles;
static size_t title_count, title_room;
static CURL *web;
static long long site_time;     /* the site's clock, from its last answer */
static volatile sig_atomic_t stopping;

static const char *roms(void)
{
    const char *path = getenv("BIRD_ROMS");
    return path && *path ? path : "/storage/roms";
}

static void say(const char *format, ...)
{
    va_list args;
    va_start(args, format);
    vprintf(format, args);
    va_end(args);
    fflush(stdout);
}

/* ---- Files ---- */

static bool replace_file(const char *name, const char *data, size_t size)
{
    char path[512], fresh[520];
    bc_path(path, sizeof(path), name);
    snprintf(fresh, sizeof(fresh), "%s.new", path);
    int fd = open(fresh, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        return false;
    size_t done = 0;
    while (done < size) {
        ssize_t n = write(fd, data + done, size - done);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            break;
        done += n;
    }
    bool ok = done == size && !fsync(fd);
    if (close(fd) || !ok || rename(fresh, path)) {
        unlink(fresh);
        return false;
    }
    return bc_sync_home();
}

static void drop_file(const char *name)
{
    char path[512];
    unlink(bc_path(path, sizeof(path), name));
}

static bool make_home(void)
{
    char path[512];
    mkdir(bc_home, 0700);
    mkdir(bc_path(path, sizeof(path), "sets"), 0700);
    mkdir(bc_path(path, sizeof(path), "done"), 0700);
    return !access(path, W_OK);
}

static bool load_account(void)
{
    char path[512], *text = bc_read(bc_path(path, sizeof(path), "account"), 1024, NULL);
    if (!text)
        return false;
    char *line = text;
    text[strcspn(text, "\n")] = 0;
    bc_clean(user, sizeof(user), bc_column(&line));
    bc_clean(token, sizeof(token), bc_column(&line));
    free(text);
    return *user && *token;
}

static bool store_scores(unsigned score, unsigned casual)
{
    char line[128];
    int n = snprintf(line, sizeof(line), "%s\t%u\t%u\n", user, score, casual);
    return replace_file("on", line, n);
}

static struct title *add_title(const char *path)
{
    if (strpbrk(path, "\t\n"))
        return NULL;
    for (size_t i = 0; i < title_count; i++)
        if (!strcmp(titles[i].path, path))
            return &titles[i];
    if (title_count == title_room) {
        size_t room = title_room * 2 + 64;
        struct title *more = realloc(titles, room * sizeof(*more));
        if (!more)
            return NULL;
        titles = more;
        title_room = room;
    }
    struct title *t = &titles[title_count];
    memset(t, 0, sizeof(*t));
    if (!(t->path = strdup(path)))
        return NULL;
    title_count++;
    return t;
}

/* False: it is there and can't be read. */
static bool load_titles(void)
{
    char path[512], *text = bc_read_lines(bc_path(path, sizeof(path), "games"), 16u << 20);
    bool ok = text || errno == ENOENT;
    for (char *line = text, *next; line && *line; line = next) {
        if ((next = strchr(line, '\n')))
            *next++ = 0;
        struct title *t = add_title(bc_column(&line));
        if (!t)
            continue;
        t->size = atoll(bc_column(&line));
        t->mtime = atoll(bc_column(&line));
        snprintf(t->hash, sizeof(t->hash), "%s", bc_column(&line));
        t->id = strtoul(bc_column(&line), NULL, 10);
        t->count = strtoul(bc_column(&line), NULL, 10);
        t->fetched = atoll(bc_column(&line));
    }
    free(text);
    return ok;
}

static bool store_titles(void)
{
    struct bc_text out = {0};
    bc_add(&out, "%s", "");
    for (size_t i = 0; i < title_count; i++)
        if (strlen(titles[i].hash) == 32 && titles[i].fetched)
            bc_add(&out, "%s\t%lld\t%lld\t%s\t%u\t%u\t%lld\n", titles[i].path, titles[i].size,
                   titles[i].mtime, titles[i].hash, titles[i].id, titles[i].count, titles[i].fetched);
    bool ok = !out.failed && replace_file("games", out.data, out.used);
    free(out.data);
    return ok;
}

/* ---- The site ---- */

struct answer { struct bc_text body; rc_api_server_response_t server; };

static size_t take(char *data, size_t size, size_t count, void *out)
{
    struct bc_text *t = out;
    size_t n = size * count;
    if (t->used + n > 32u << 20)
        return 0;
    if (t->room - t->used <= n) {
        char *more = realloc(t->data, (t->room = (t->used + n) * 2 + 1024));
        if (!more)
            return 0;
        t->data = more;
    }
    memcpy(t->data + t->used, data, n);
    t->data[t->used += n] = 0;
    return n;
}

static size_t take_date(char *data, size_t size, size_t count, void *unused)
{
    size_t n = size * count;
    char text[64];
    (void)unused;
    if (n > 6 && n < sizeof(text) && !strncasecmp(data, "date:", 5)) {
        memcpy(text, data + 5, n - 5);
        text[n - 5] = 0;
        time_t when = curl_getdate(text, NULL);
        if (when > 0)
            site_time = when;
    }
    return n;
}

static int give_up(void *a, curl_off_t b, curl_off_t c, curl_off_t d, curl_off_t e)
{
    (void)a, (void)b, (void)c, (void)d, (void)e;
    return stopping;
}

/* One request at a time over one connection. False: nothing came back. */
static bool ask(rc_api_request_t *request, const char *agent, struct answer *a)
{
    static struct timespec last;
    struct timespec now;
    memset(a, 0, sizeof(*a));
    clock_gettime(CLOCK_MONOTONIC, &now);
    long since = (now.tv_sec - last.tv_sec) * 1000 + (now.tv_nsec - last.tv_nsec) / 1000000;
    if (last.tv_sec && since < GAP_MS)
        usleep((GAP_MS - since) * 1000);
    if (stopping || (!web && !(web = curl_easy_init())))
        return false;
    curl_easy_setopt(web, CURLOPT_URL, request->url);
    curl_easy_setopt(web, CURLOPT_POSTFIELDS, request->post_data ? request->post_data : "");
    curl_easy_setopt(web, CURLOPT_USERAGENT, agent);
    curl_easy_setopt(web, CURLOPT_WRITEFUNCTION, take);
    curl_easy_setopt(web, CURLOPT_WRITEDATA, &a->body);
    curl_easy_setopt(web, CURLOPT_HEADERFUNCTION, take_date);
    curl_easy_setopt(web, CURLOPT_XFERINFOFUNCTION, give_up);
    curl_easy_setopt(web, CURLOPT_NOPROGRESS, 0L);
    curl_easy_setopt(web, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(web, CURLOPT_CONNECTTIMEOUT, 8L);
    curl_easy_setopt(web, CURLOPT_TIMEOUT, 30L);
    curl_easy_setopt(web, CURLOPT_ACCEPT_ENCODING, "");
    CURLcode code = curl_easy_perform(web);
    clock_gettime(CLOCK_MONOTONIC, &last);
    long status = 0;
    curl_easy_getinfo(web, CURLINFO_RESPONSE_CODE, &status);
    a->server.body = a->body.data ? a->body.data : "";
    a->server.body_length = a->body.used;
    a->server.http_status_code = status;
    if (code != CURLE_OK || status == 429 || status >= 500 || !a->body.used) {
        free(a->body.data);
        a->body.data = NULL;
        return false;
    }
    return true;
}

static bool lost_account(int result, const struct answer *a, const rc_api_response_t *r)
{
    return result == RC_INVALID_CREDENTIALS || result == RC_EXPIRED_TOKEN ||
           (a->server.http_status_code == 401 && r->error_message);
}

/* The line under a problem on screen. Never the user name or the token. */
static void complain(const rc_api_response_t *response)
{
    char text[160];
    bc_clean(text, sizeof(text), response->error_message ? response->error_message : "");
    if (*text)
        say("error\t%s\n", text);
}

/* ---- Handing in ---- */

/* How long ago an unlock was, in seconds. 0 leaves the time to the site,
 * which then takes the moment of handing in.
 *
 * Within one start of the handheld its running time is exact, whatever the
 * clock did. Later the clock has to do, if it can be right: not before the
 * last visit to the site and not after now. */
static long long ago(const struct bc_unlock *u, const struct bc_unlock *now, long long floor)
{
    long long seconds;
    if (*u->boot && !strcmp(u->boot, now->boot) && now->uptime >= u->uptime)
        seconds = now->uptime - u->uptime;
    else if (u->wall >= floor && u->wall <= now->wall)
        seconds = now->wall - u->wall;
    else
        return 0;
    return seconds > MAX_AGO ? 0 : seconds;
}

static long long last_visit(void)
{
    char path[512], *text = bc_read(bc_path(path, sizeof(path), "visited"), 64, NULL);
    long long when = text ? atoll(text) : 0;
    free(text);
    return when > BORN ? when : BORN;
}

static bool mark(const struct bc_unlock *u, char kind)
{
    char line[256];
    int fd = bc_lock_queue();
    if (fd < 0)
        return false;
    bc_line(line, sizeof(line), "%c\t%u\t%s", kind, u->id, u->user);
    bool ok = bc_append(fd, line);
    close(fd);
    return ok;
}

/* Remember an accepted unlock for the next game start, before the queue forgets it. */
static int add_done(const struct bc_unlock *u)
{
    char name[32], path[512];
    struct bc_text out = {0};
    snprintf(name, sizeof(name), "done/%u", u->game);
    char *text = bc_read_lines(bc_path(path, sizeof(path), name), 4u << 20);
    if (!text && errno != ENOENT)
        return UNREAD;
    size_t n = text ? strlen(text) : 0;
    bc_add(&out, "%s%s%u\t%lld\n", text ? text : "", n && text[n - 1] != '\n' ? "\n" : "", u->id, u->wall);
    free(text);
    bool ok = !out.failed && replace_file(name, out.data, out.used);
    free(out.data);
    return ok ? DONE : FAILED;
}

/* Write the queue again without what is finished. Nothing left: no file, so
 * nothing starts us the next time Wi-Fi is up. A line that is damaged may have
 * been an unlock: the first such queue stays as queue.damaged. */
static void tidy_queue(void)
{
    char path[512];
    int fd = bc_lock_queue();
    if (fd < 0)
        return;
    struct bc_queue q = bc_load_queue(fd);
    if (!q.failed && q.bad && !bird_keep_damaged(bc_path(path, sizeof(path), "queue")))
        q.failed = true;
    if (!q.failed && !q.count) {
        unlink(bc_path(path, sizeof(path), "queue"));
        bc_sync_home();
    } else if (!q.failed && (q.bad || q.lines > q.count)) {
        struct bc_text out = {0};
        for (size_t i = 0; i < q.count; i++) {
            const struct bc_unlock *u = &q.items[i];
            char line[1100];
            bc_line(line, sizeof(line), "U\t%u\t%u\t%s\t%lld\t%s\t%lld\t%s\t%s", u->id, u->game,
                    u->hash, u->wall, u->boot, u->uptime, u->user, u->agent);
            bc_add(&out, "%s", line);
        }
        if (!out.failed)
            replace_file("queue", out.data, out.used);
        free(out.data);
    }
    free(q.items);
    close(fd);
}

static struct bc_queue waiting(void)
{
    struct bc_queue q = {0};
    char path[512];
    int fd = open(bc_path(path, sizeof(path), "queue"), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd >= 0) {
        q = bc_load_queue(fd);
        close(fd);
    }
    return q;
}

static int fetch_unlocks(unsigned game)
{
    rc_api_fetch_user_unlocks_request_t p = {
        .username = user, .api_token = token, .game_id = game, .hardcore = 0,
    };
    rc_api_request_t request;
    rc_api_host_t host = { .host = SITE };
    rc_api_fetch_user_unlocks_response_t r;
    struct answer a;
    if (rc_api_init_fetch_user_unlocks_request_hosted(&request, &p, &host) != RC_OK)
        return FAILED;
    bool heard = ask(&request, AGENT, &a);
    rc_api_destroy_request(&request);
    if (!heard)
        return OFFLINE;
    int code = rc_api_process_fetch_user_unlocks_server_response(&r, &a.server), result = FAILED;
    if (code == RC_OK && r.response.succeeded) {
        char name[32], path[512];
        struct bc_text out = {0};
        snprintf(name, sizeof(name), "done/%u", game);
        /* The site lists numbers without dates. Keep the dates we know. */
        char *old = bc_read_lines(bc_path(path, sizeof(path), name), 4u << 20);
        bool unread = !old && errno != ENOENT;
        bc_add(&out, "%s", "");
        for (uint32_t i = 0; i < r.num_achievement_ids; i++) {
            char key[24];
            snprintf(key, sizeof(key), "%u\t", r.achievement_ids[i]);
            const char *at = old;
            while (at && strncmp(at, key, strlen(key)))
                at = strchr(at, '\n') ? strchr(at, '\n') + 1 : NULL;
            bc_add(&out, "%s%lld\n", key, at ? atoll(at + strlen(key)) : 0LL);
        }
        free(old);
        result = unread ? UNREAD : !out.failed && replace_file(name, out.data, out.used) ? DONE : FAILED;
        free(out.data);
    } else {
        complain(&r.response);
        result = lost_account(code, &a, &r.response) ? SIGN_IN : FAILED;
    }
    rc_api_destroy_fetch_user_unlocks_response(&r);
    free(a.body.data);
    return result;
}

static int hand_in(void)
{
    struct bc_queue q = waiting();
    struct bc_unlock now = {0};
    long long floor = last_visit();
    size_t sent = 0, refused = 0, others = 0;
    int result = DONE;
    if (q.failed)
        return FAILED;
    for (size_t i = 0; i < q.count && result == DONE; i++) {
        const struct bc_unlock *u = &q.items[i];
        if (strcasecmp(u->user, user)) {
            others++;                       /* somebody else's, keep it */
            continue;
        }
        say("unlock\t%zu\t%zu\n", i + 1, q.count);
        /* An unlock from an earlier start needs the site's clock, not ours. */
        bc_now(&now);
        if (!site_time && strcmp(u->boot, now.boot) && (result = fetch_unlocks(u->game)) != DONE && result != UNREAD)
            break;
        result = DONE;
        char agent[400];
        snprintf(agent, sizeof(agent), "%s%s" AGENT, u->agent, *u->agent ? " " : "");
        now.wall = site_time;
        rc_api_award_achievement_request_t p = {
            .username = user, .api_token = token, .achievement_id = u->id, .hardcore = 0,
            .game_hash = u->hash, .seconds_since_unlock = ago(u, &now, floor),
        };
        rc_api_request_t request;
        rc_api_host_t host = { .host = SITE };
        rc_api_award_achievement_response_t r;
        struct answer a;
        if (rc_api_init_award_achievement_request_hosted(&request, &p, &host) != RC_OK) {
            result = FAILED;
            break;
        }
        bool heard = ask(&request, agent, &a);
        rc_api_destroy_request(&request);
        if (!heard) {
            result = OFFLINE;
            break;
        }
        int code = rc_api_process_award_achievement_server_response(&r, &a.server);
        /* "already has this achievement" also arrives here as a success. */
        if (code == RC_OK && r.response.succeeded && r.awarded_achievement_id == u->id) {
            int noted = add_done(u);
            if (noted == UNREAD) {
                others++;                   /* stays in the queue. The site takes it twice */
            } else if (noted == DONE && mark(u, 'S')) {
                sent++;
                if (!r.response.error_message)
                    store_scores(r.new_player_score, r.new_player_score_softcore);
            } else {
                result = FAILED;            /* a full card. The site takes it twice */
            }
        } else if (r.response.error_message &&
                   (a.server.http_status_code == 404 || a.server.http_status_code == 409)) {
            /* Withdrawn by the site since. It will never count. */
            complain(&r.response);
            if (mark(u, 'R'))
                refused++;
        } else {
            complain(&r.response);
            result = lost_account(code, &a, &r.response) ? SIGN_IN : FAILED;
        }
        rc_api_destroy_award_achievement_response(&r);
        free(a.body.data);
    }
    /* Also what a power cut kept from being tidied: only finished or torn lines. */
    char path[512];
    if (sent || refused || q.lines > q.count ||
        (!q.count && !access(bc_path(path, sizeof(path), "queue"), F_OK)))
        tidy_queue();
    if (result == DONE && !others && site_time) {
        char text[32];
        int n = snprintf(text, sizeof(text), "%lld\n", site_time);
        replace_file("visited", text, n);
    }
    say("handed\t%zu\t%zu\n", sent, refused);
    free(q.items);
    return result;
}

/* ---- Lists for games ---- */

/* A hash is made once for a file, and again only when the file changes. A game
 * that can't have a list is remembered too, so that its next start says nothing. */
static bool identify(struct title *t)
{
    struct stat st;
    if (stat(t->path, &st) || !S_ISREG(st.st_mode))
        return false;
    if (*t->hash && bc_same_file(&st, t->size, t->mtime))
        return true;
    uint32_t console = game_console(roms(), t->path);
    char hash[33] = "";
    if (!console || !game_hash(hash, console, t->path))
        strcpy(hash, NO_HASH);
    memcpy(t->hash, hash, sizeof(t->hash));
    t->size = st.st_size;
    t->mtime = st.st_mtime;
    t->fetched = t->id = t->count = 0;
    return true;
}

static int fetch(struct title *t)
{
    rc_api_fetch_game_sets_request_t p = {
        .username = user, .api_token = token, .game_hash = t->hash,
    };
    rc_api_request_t request;
    rc_api_host_t host = { .host = SITE };
    rc_api_fetch_game_sets_response_t r;
    struct answer a;
    if (rc_api_init_fetch_game_sets_request_hosted(&request, &p, &host) != RC_OK)
        return FAILED;
    bool heard = ask(&request, AGENT, &a);
    rc_api_destroy_request(&request);
    if (!heard)
        return OFFLINE;
    int code = rc_api_process_fetch_game_sets_server_response(&r, &a.server), result = DONE;
    unsigned id = 0, count = 0;
    if (code == RC_OK && r.response.succeeded && r.id) {
        char name[64];
        id = r.id;
        for (uint32_t s = 0; s < r.num_sets; s++)
            for (uint32_t i = 0; i < r.sets[s].num_achievements; i++)
                count += r.sets[s].achievements[i].category == RC_ACHIEVEMENT_CATEGORY_CORE &&
                         r.sets[s].achievements[i].id != WARNING_ID;
        snprintf(name, sizeof(name), "sets/%s.json", t->hash);
        /* What is unlocked goes first: a list alone would earn everything again. */
        if ((result = fetch_unlocks(id)) == DONE && !replace_file(name, a.body.data, a.body.used))
            result = FAILED;
    } else if (code != RC_NOT_FOUND && !(code == RC_OK && r.response.succeeded)) {
        complain(&r.response);
        result = lost_account(code, &a, &r.response) ? SIGN_IN : FAILED;
    }
    if (result == DONE) {
        t->id = id;
        t->count = count;
        t->fetched = site_time ? site_time : time(NULL);
    }
    rc_api_destroy_fetch_game_sets_response(&r);
    free(a.body.data);
    return result;
}

static void want_file(const char *path, bool any)
{
    if (!any && !game_console(roms(), path))
        return;
    struct title *t = add_title(path);
    if (t)
        t->now = true;
}

static void want_list(const char *path, bool any)
{
    char *text = bc_read_lines(path, 4u << 20);
    for (char *line = text, *next; line && *line; line = next) {
        if ((next = strchr(line, '\n')))
            *next++ = 0;
        if (*line)
            want_file(line, any);
    }
    free(text);
}

static void want_folder(const char *path, int depth)
{
    DIR *dir = depth < 8 ? opendir(path) : NULL;
    for (struct dirent *e; dir && (e = readdir(dir));) {
        char name[4096];
        struct stat st;
        if (*e->d_name == '.' ||
            snprintf(name, sizeof(name), "%s/%s", path, e->d_name) >= (int)sizeof(name) ||
            stat(name, &st))
            continue;
        if (S_ISDIR(st.st_mode)) {
            want_folder(name, depth + 1);
            continue;
        }
        /* Not the parts of a disc, nor what lies beside a game. */
        const char *dot = strrchr(e->d_name, '.');
        static const char *const skip[] = { ".bin", ".img", ".sub", ".raw", ".txt", ".xml", ".png",
            ".jpg", ".srm", ".sav", ".state", ".cht", ".ips", ".bps", ".7z", ".nfo", ".pdf", ".dat" };
        uint32_t console = game_console(roms(), name);
        bool game = dot && console;
        /* A cartridge may be called .bin. Beside a disc that is a track. */
        bool disc = console == RC_CONSOLE_PLAYSTATION || console == RC_CONSOLE_SATURN ||
                    console == RC_CONSOLE_DREAMCAST || console == RC_CONSOLE_SEGA_CD ||
                    console == RC_CONSOLE_PC_ENGINE_CD || console == RC_CONSOLE_NEO_GEO_CD;
        for (size_t i = disc ? 0 : 1; game && i < sizeof(skip) / sizeof(*skip); i++)
            game = strcasecmp(dot, skip[i]);
        if (game)
            want_file(name, false);
    }
    if (dir)
        closedir(dir);
}

static int prepare(bool all)
{
    char path[512];
    const char *state = getenv("BIRD_STATE");
    int result = DONE;
    size_t total = 0, done = 0, with = 0, changed = 0;
    bool unread = false;
    if (!state || !*state)
        state = "/storage/bird-data/Bird/state";
    if (!load_titles())
        return FAILED;
    want_list(bc_path(path, sizeof(path), "wanted"), true);
    snprintf(path, sizeof(path), "%s/recent.txt", state);
    want_list(path, false);
    snprintf(path, sizeof(path), "%s/favorites.txt", state);
    want_list(path, false);
    if (all)
        want_folder(roms(), 0);
    long long now = site_time ? site_time : time(NULL);
    for (size_t i = 0; i < title_count; i++)
        total += titles[i].now;
    for (size_t i = 0; i < title_count && !stopping && result == DONE; i++) {
        struct title *t = &titles[i];
        if (!t->now)
            continue;
        done++;
        if (!identify(t))
            continue;
        /* A new list every day for what is played, now and then for a file the site doesn't know. */
        long long age = now - t->fetched;
        if (!strcmp(t->hash, NO_HASH)) {
            changed += !t->fetched;
            t->fetched = now;
            continue;
        }
        if (!t->fetched || age < 0 || age > (t->id ? DAY : 30 * DAY)) {
            say("game\t%zu\t%zu\n", done, total);
            if ((result = fetch(t)) == DONE && ++changed % 10 == 0)
                store_titles();
            if (result == UNREAD)
                result = DONE, unread = true;
        }
        with += t->id && t->count;
    }
    if (changed && !store_titles())
        result = FAILED;
    if (result == DONE && !stopping && !unread)
        drop_file("wanted");
    say("games\t%zu\t%zu\n", with, total);
    return stopping && result == DONE ? OFFLINE : result;
}

/* ---- Commands ---- */

static void forget_player(void)
{
    char path[512], file[800];
    DIR *dir = opendir(bc_path(path, sizeof(path), "done"));
    for (struct dirent *e; dir && (e = readdir(dir));)
        if (*e->d_name != '.' && snprintf(file, sizeof(file), "%s/%s", path, e->d_name) > 0)
            unlink(file);
    if (dir)
        closedir(dir);
    /* Every list is asked for again, with that player's unlocks. */
    drop_file("games");
}

static int sign_in(void)
{
    char line[512], name[64] = "", password[256] = "";
    while (fgets(line, sizeof(line), stdin)) {
        char *value = line;
        line[strcspn(line, "\r\n")] = 0;
        const char *key = bc_column(&value);
        if (!strcmp(key, "user"))
            bc_clean(name, sizeof(name), value ? value : "");
        else if (!strcmp(key, "password"))
            snprintf(password, sizeof(password), "%s", value ? value : "");
    }
    explicit_bzero(line, sizeof(line));
    if (!*name || !*password)
        return NO_ACCOUNT;
    rc_api_login_request_t p = { .username = name, .password = password };
    rc_api_request_t request;
    rc_api_host_t host = { .host = SITE };
    rc_api_login_response_t r;
    struct answer a;
    int code = rc_api_init_login_request_hosted(&request, &p, &host);
    explicit_bzero(password, sizeof(password));
    if (code != RC_OK)
        return FAILED;
    bool heard = ask(&request, AGENT, &a);
    if (request.post_data)
        explicit_bzero((char *)request.post_data, strlen(request.post_data));
    rc_api_destroy_request(&request);
    if (!heard)
        return OFFLINE;
    code = rc_api_process_login_server_response(&r, &a.server);
    int result = FAILED;
    if (code == RC_OK && r.response.succeeded && r.username && r.api_token &&
        !strpbrk(r.username, "\t\n\"\\") && strlen(r.username) < sizeof(user) &&
        strlen(r.api_token) < sizeof(token)) {
        bool known = load_account();
        if (!known || strcmp(user, r.username))
            forget_player();
        strcpy(user, r.username);
        strcpy(token, r.api_token);
        int n = snprintf(line, sizeof(line), "%s\t%s\n", user, token);
        if (replace_file("account", line, n) && store_scores(r.score, r.score_softcore)) {
            say("user\t%s\n", user);
            result = DONE;
        }
        explicit_bzero(line, sizeof(line));
    } else {
        complain(&r.response);
        result = lost_account(code, &a, &r.response) ? SIGN_IN : FAILED;
    }
    rc_api_destroy_login_response(&r);
    if (a.body.data)
        explicit_bzero(a.body.data, a.body.used);
    free(a.body.data);
    return result;
}

static int sync_all(bool all)
{
    char path[512];
    if (!load_account())
        return NO_ACCOUNT;
    int lock = open(bc_path(path, sizeof(path), "lock"), O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (lock < 0)
        return FAILED;
    if (flock(lock, LOCK_EX | LOCK_NB))
        return DONE;                        /* another one is at it */
    int result = hand_in();
    if (result == DONE)
        result = prepare(all);
    if (result == SIGN_IN)
        drop_file("account");               /* games go on collecting */
    close(lock);
    return result;
}

static int status(void)
{
    struct bc_queue q = waiting();
    struct bc_unlock now = {0};
    unsigned late = 0, other = 0, with = 0;
    char path[512];
    bool signed_in = load_account();
    char *on = bc_read(bc_path(path, sizeof(path), "on"), 256, NULL);
    if (on) {
        char *line = on;
        on[strcspn(on, "\n")] = 0;
        snprintf(user, sizeof(user), "%s", bc_column(&line));
        bc_column(&line);
        say("user\t%s\nscore\t%s\n", user, bc_column(&line));
    }
    say("account\t%s\n", signed_in ? "ok" : on ? "again" : "none");
    bc_now(&now);
    for (size_t i = 0; i < q.count; i++) {
        other += strcasecmp(q.items[i].user, user) != 0;
        late += now.wall - q.items[i].wall > MAX_AGO;
    }
    say("waiting\t%zu\nother\t%u\nlate\t%u\n", q.count - other, other, late);
    load_titles();
    for (size_t i = 0; i < title_count; i++)
        with += titles[i].id && titles[i].count;
    say("ready\t%u\n", with);
    free(on);
    free(q.items);
    return q.failed ? FAILED : DONE;
}

static void stop(int signal)
{
    (void)signal;
    stopping = 1;
}

int main(int argc, char **argv)
{
    const char *home = getenv("BIRD_HOME"), *command = argc > 1 ? argv[1] : "";
    struct sigaction action = { .sa_handler = stop };
    if (home && *home)
        bc_home = home;
    umask(077);
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
    if (!make_home())
        return FAILED;
    if (!*command)
        return screen(bc_home);
    if (!strcmp(command, "signin"))
        return sign_in();
    if (!strcmp(command, "sync"))
        return sync_all(argc > 2 && !strcmp(argv[2], "all"));
    if (!strcmp(command, "status"))
        return status();
    if (!strcmp(command, "signout")) {
        drop_file("account");
        drop_file("on");
        return DONE;
    }
    if (!strcmp(command, "hash") && argc == 3) {
        char hash[33];
        uint32_t console = game_console(roms(), argv[2]);
        if (!console || !game_hash(hash, console, argv[2]))
            return FAILED;
        say("%s\n", hash);
        return DONE;
    }
    fputs("usage: achievements signin|signout|sync [all]|status|hash FILE\n", stderr);
    return 64;
}
