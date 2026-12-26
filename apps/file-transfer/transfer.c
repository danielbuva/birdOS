/* The server behind Settings > Network > File sharing (docs/TRANSFER.md).
 *
 *   transfer                          the screen, which runs the next one
 *   transfer serve ROOT ADDRESS [PORT]
 *
 * It runs only while the screen is open and ends with it: when its input
 * closes, on SIGTERM, or after five wrong codes (exit 5). The page does the
 * thinking on the stronger computer. This side only checks and writes.
 *
 * What it says on its output, a line each, tabs between:
 *   code CODE HOST | open CLIENTS | file PATH DONE SIZE | saved FILES BYTES | full | idle
 */
#define _GNU_SOURCE
#include <glob.h>
#include <signal.h>
#include <sys/prctl.h>
#include "bird-files.h"
#include "bird-http.h"
#include "bird-online.h"
#include "page.generated.h"

#define TRIES 5
#define RECORDS 512 /* files in one request */
#define PARTS 8     /* big files under way */

#ifndef TRANSFER_CORES
#define TRANSFER_CORES "/flash/bird/run-content.sh"
#endif
#ifndef TRANSFER_UNSAVED
#define TRANSFER_UNSAVED "/run/bird/unsaved-*"
#endif

/* A big file arrives in several requests and may go on after a break. */
struct part {
    char *path;
    char client[17];
    unsigned stage;
    int fd;
    uint64_t size, got;
    uint64_t used;
    struct batch *owner; /* the request filling it now */
};

struct batch {
    char client[17];
    char line[FILES_PATH + 160];
    size_t line_size;
    uint64_t left;      /* of the record being read */
    int fd;             /* -1: throw the bytes away */
    struct part *part;  /* when the record is a piece of one */
    int64_t time;
    bool last;
    int count;
    struct files_item items[RECORDS];
    bool commit[RECORDS]; /* complete with this request */
    uint64_t sizes[RECORDS];
    char *folders[RECORDS];
};

static struct files files;
static struct part parts[PARTS];
static uint64_t clock_ticks, saved_files, saved_bytes;
static volatile sig_atomic_t stop;

static void on_signal(int sig)
{
    (void)sig;
    stop = 1;
}

static void tell(const char *line)
{
    size_t n = strlen(line);
    if (write(STDOUT_FILENO, line, n) != (ssize_t)n)
        stop = 1;
}

/* A save on its way out of a game that just closed must land first. */
static bool saving(void)
{
    glob_t found;
    bool any = !glob(TRANSFER_UNSAVED, 0, NULL, &found);
    if (any)
        globfree(&found);
    return any;
}

/* The request that filled this part stops: its number may soon be another file's. */
static void part_leave(struct part *part)
{
    struct batch *batch = part->owner;
    part->owner = NULL;
    if (!batch)
        return;
    batch->fd = -1;
    batch->part = NULL;
    batch->last = false;
    batch->items[batch->count - 1].result = FILES_CHANGED;
}

static void part_drop(struct part *part)
{
    if (!part->path)
        return;
    part_leave(part);
    close(part->fd);
    files_drop(&files, part->stage);
    free(part->path);
    memset(part, 0, sizeof(*part));
}

static struct part *part_find(const char *client, const char *path)
{
    for (int i = 0; i < PARTS; i++)
        if (parts[i].path && !strcmp(parts[i].client, client) && !strcmp(parts[i].path, path))
            return &parts[i];
    return NULL;
}

static bool parse_seen(const char *text, struct files_seen *seen)
{
    unsigned long long size;
    long long time;
    int end = 0;
    memset(seen, 0, sizeof(*seen));
    if (!strcmp(text, "-"))
        return true;
    if (sscanf(text, "%19llu.%19lld%n", &size, &time, &end) != 2 || text[end])
        return false;
    *seen = (struct files_seen){true, size, time};
    return true;
}

/* path, whole size, offset, bytes here, what the page saw there, time */
static void record_start(struct batch *batch)
{
    char *field[6], *at = batch->line;
    unsigned long long size, offset, here;
    long long time;
    struct files_item *item = &batch->items[batch->count];
    int fields = 0;
    batch->fd = -1;
    batch->part = NULL;
    batch->last = false;
    for (; fields < 6 && at; fields++) {
        field[fields] = at;
        if ((at = strchr(at, '\t')))
            *at++ = 0;
    }
    if (fields != 6 || at || sscanf(field[1], "%19llu", &size) != 1 || sscanf(field[2], "%19llu", &offset) != 1 ||
        sscanf(field[3], "%19llu", &here) != 1 || sscanf(field[5], "%19lld", &time) != 1 ||
        offset > size || here > size - offset || !parse_seen(field[4], &item->seen) ||
        !(item->path = strdup(field[0]))) {
        batch->line[0] = 0; /* the rest can't be told apart any more */
        return;
    }
    batch->count++;
    batch->left = here;
    batch->time = time;
    int slot = batch->count - 1;
    batch->sizes[slot] = size;
    if (!files_may_change(item->path))
        item->result = FILES_BAD_NAME;
    else if (files_is_save(item->path) && saving())
        item->result = FILES_BUSY;
    if (item->result != FILES_OK)
        return;
    struct part *part = part_find(batch->client, item->path);
    if (part && (part->size != size || offset > part->got)) {
        part_drop(part);
        part = NULL;
    }
    if (!part && offset) {
        item->result = FILES_CHANGED; /* we no longer have its beginning */
        return;
    }
    if (!part && size > files_free(&files)) {
        item->result = FILES_FULL;
        return;
    }
    if (!part && here < size) {
        part = &parts[0];
        for (int i = 0; i < PARTS; i++)
            if (parts[i].used < part->used)
                part = &parts[i];
        part_drop(part);
        part->fd = files_stage(&files, &part->stage);
        part->path = strdup(item->path);
        strcpy(part->client, batch->client);
        part->size = size;
        if (part->fd < 0 || !part->path) {
            item->result = FILES_FAILED;
            memset(part, 0, sizeof(*part));
            return;
        }
        /* One long run on the card instead of many short ones. */
        if (fallocate(part->fd, FALLOC_FL_KEEP_SIZE, 0, (off_t)size) && errno == ENOSPC) {
            part_drop(part);
            item->result = FILES_FULL;
            return;
        }
    }
    batch->last = offset + here == size;
    if (part) {
        part_leave(part);
        part->owner = batch;
        part->used = ++clock_ticks;
        batch->part = part;
        batch->fd = part->fd;
        item->stage = part->stage;
        if (lseek(part->fd, (off_t)offset, SEEK_SET) < 0)
            item->result = FILES_FAILED;
        part->got = offset;
    } else if ((batch->fd = files_stage(&files, &item->stage)) < 0)
        item->result = FILES_FAILED;
}

static void record_end(struct batch *batch)
{
    int slot = batch->count - 1;
    struct files_item *item = &batch->items[slot];
    if (item->result == FILES_OK && batch->last) {
        struct timespec times[2] = {{.tv_nsec = UTIME_OMIT}, {.tv_sec = batch->time}};
        if (batch->time > 0)
            futimens(batch->fd, times);
        batch->commit[slot] = true;
        close(batch->fd);
        if (batch->part) {
            free(batch->part->path);
            memset(batch->part, 0, sizeof(*batch->part));
        }
    } else if (batch->part) {
        batch->part->owner = NULL;
        if (item->result != FILES_OK)
            part_drop(batch->part);
    } else if (batch->fd >= 0) {
        close(batch->fd);
        files_drop(&files, item->stage);
    }
    batch->fd = -1;
    batch->part = NULL;
}

static void on_piece(struct http *http, struct http_conn *conn, const char *data, size_t n)
{
    struct batch *batch = conn->stream;
    (void)http;
    while (n) {
        if (!batch->left) {
            const char *end = memchr(data, '\n', n);
            size_t take = end ? (size_t)(end - data) : n;
            if (batch->line_size + take >= sizeof(batch->line) || (batch->count == RECORDS && take)) {
                http_refuse(conn, "400 Bad Request", "bad record");
                conn->reading_body = false;
                http->on_gone(http, conn);
                return;
            }
            memcpy(batch->line + batch->line_size, data, take);
            batch->line_size += take;
            data += take;
            n -= take;
            if (!end)
                return;
            data++;
            n--;
            batch->line[batch->line_size] = 0;
            batch->line_size = 0;
            int before = batch->count;
            record_start(batch);
            if (batch->count == before) {
                http_refuse(conn, "400 Bad Request", "bad record");
                conn->reading_body = false;
                http->on_gone(http, conn);
                return;
            }
            if (!batch->left)
                record_end(batch);
            continue;
        }
        struct files_item *item = &batch->items[batch->count - 1];
        size_t take = n < batch->left ? n : (size_t)batch->left;
        for (size_t done = 0; item->result == FILES_OK && done < take;) {
            ssize_t wrote = write(batch->fd, data + done, take - done);
            if (wrote < 0 && errno == EINTR)
                continue;
            if (wrote <= 0)
                item->result = errno == ENOSPC ? FILES_FULL : FILES_FAILED;
            else
                done += (size_t)wrote;
        }
        if (batch->part && item->result == FILES_OK) {
            struct part *part = batch->part;
            uint64_t before = part->got >> 22;
            part->got += take;
            /* Start each 4 MB on its way, so the sync at the end is short. */
            if (part->got >> 22 != before) {
                char line[FILES_PATH + 80];
                sync_file_range(part->fd, (off_t)(before << 22), 4 << 20, SYNC_FILE_RANGE_WRITE);
                snprintf(line, sizeof(line), "file\t%s\t%llu\t%llu\n", part->path,
                         (unsigned long long)part->got, (unsigned long long)part->size);
                tell(line);
            }
        }
        batch->left -= take;
        data += take;
        n -= take;
        if (!batch->left)
            record_end(batch);
    }
}

static void batch_free(struct batch *batch)
{
    for (int i = 0; i < batch->count; i++) {
        if (batch->commit[i])
            files_drop(&files, batch->items[i].stage); /* gone already when it got its name */
        free(batch->items[i].path);
        free(batch->items[i].kept);
    }
    free(batch);
}

static void on_gone(struct http *http, struct http_conn *conn)
{
    struct batch *batch = conn->stream;
    (void)http;
    conn->stream = NULL;
    if (!batch)
        return;
    /* The piece under way may be short. Its part knows how far it got. */
    if (batch->part)
        batch->part->owner = NULL;
    if (batch->fd >= 0 && !batch->part) {
        close(batch->fd);
        files_drop(&files, batch->items[batch->count - 1].stage);
    }
    batch_free(batch);
}

static void put_done(struct http_conn *conn)
{
    struct batch *batch = conn->stream;
    struct files_item ready[RECORDS];
    int count = 0;
    char line[96];
    conn->stream = NULL;
    if (batch->left || batch->line_size) {
        conn->stream = batch;
        on_gone(NULL, conn);
        http_say(conn, "400 Bad Request", "cut short");
        return;
    }
    for (int i = 0; i < batch->count; i++)
        if (batch->commit[i])
            ready[count++] = batch->items[i];
    if (count)
        files_commit(&files, ready, count);
    char *words = NULL;
    size_t size = 0;
    FILE *out = open_memstream(&words, &size);
    for (int i = 0, at = 0; i < batch->count; i++) {
        struct files_item *item = &batch->items[i];
        if (batch->commit[i]) {
            *item = ready[at++];
            if (item->result == FILES_OK) {
                saved_files++;
                saved_bytes += batch->sizes[i];
            }
        }
        if (out)
            fprintf(out, "%s\t%s\n", files_words[item->result], item->kept ? item->kept : "");
        if (item->result == FILES_FULL)
            tell("full\n");
    }
    if (out)
        fclose(out);
    batch_free(batch);
    http_answer(conn, "200 OK", "text/plain; charset=utf-8", size, "");
    http_add(conn, words ? words : "", size);
    free(words);
    if (count) {
        snprintf(line, sizeof(line), "saved\t%llu\t%llu\n", (unsigned long long)saved_files,
                 (unsigned long long)saved_bytes);
        tell(line);
    }
}

static bool on_head(struct http *http, struct http_conn *conn)
{
    if (strcmp(conn->method, "POST") || strcmp(conn->path, "/api/put"))
        return false;
    /* Before a byte of it is written. Its body is covered by length only. */
    if (!http_proven(http, conn)) {
        http_refuse(conn, "403 Forbidden", "code");
        return false;
    }
    struct batch *batch = calloc(1, sizeof(*batch));
    if (!batch) {
        http_refuse(conn, "503 Service Unavailable", "no memory");
        return false;
    }
    batch->fd = -1;
    memcpy(batch->client, conn->proof, 16);
    conn->stream = batch;
    return true;
}

/* May be looked at: the person's files, the list of games, nothing else. */
static bool may_read(const char *path)
{
    return files_path_ok(path) && (files_top(path) || !strcmp(path, "Bird/library/inventory.tsv"));
}

static void list_folder(FILE *out, int parent, const char *name, const char *prefix, int depth)
{
    int fd = openat(parent, name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    DIR *dir = fd < 0 ? NULL : fdopendir(fd);
    if (!dir) {
        if (fd >= 0)
            close(fd);
        return;
    }
    for (struct dirent *entry; (entry = readdir(dir));) {
        struct stat info;
        if (entry->d_name[0] == '.' || strpbrk(entry->d_name, "\t\n") ||
            fstatat(fd, entry->d_name, &info, AT_SYMLINK_NOFOLLOW) || (!S_ISDIR(info.st_mode) && !S_ISREG(info.st_mode)))
            continue;
        if (S_ISDIR(info.st_mode) && depth) {
            char *path;
            if (asprintf(&path, "%s%s/", prefix, entry->d_name) < 0)
                continue;
            list_folder(out, fd, entry->d_name, path, depth - 1);
            free(path);
        } else
            fprintf(out, "%c\t%llu\t%lld\t%s%s\n", S_ISDIR(info.st_mode) ? 'd' : 'f',
                    (unsigned long long)info.st_size, (long long)info.st_mtime, prefix, entry->d_name);
    }
    closedir(dir);
}

/* Which core opens a system, from the table the installed release starts games with. */
static void list_cores(FILE *out)
{
    FILE *in = fopen(TRANSFER_CORES, "re");
    char *line = NULL, folder[32], core[64];
    size_t room = 0;
    while (in && getline(&line, &room, in) > 0)
        if (sscanf(line, " /storage/roms/%31[A-Za-z0-9_-]/*) printf '%%s %%s %%s\\n' %*s retroarch %63[a-z0-9A-Z_] ;;",
                   folder, core) == 2)
            fprintf(out, "core\t%s\t%s\n", folder, core);
    free(line);
    if (in)
        fclose(in);
}

static void send_file(struct http_conn *conn, char *query)
{
    const char *leaf;
    char name[3 * 256 + 1], extra[1024];
    struct stat info;
    int n = 0;
    if (!http_unescape(query) || !may_read(query)) {
        http_say(conn, "404 Not Found", "name");
        return;
    }
    int folder = files_folder(files.root, query, false, &leaf);
    int fd = folder < 0 ? -1 : openat(folder, leaf, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (folder >= 0)
        close(folder);
    if (fd < 0 || fstat(fd, &info) || !S_ISREG(info.st_mode)) {
        if (fd >= 0)
            close(fd);
        http_say(conn, "404 Not Found", "gone");
        return;
    }
    for (const char *c = leaf; *c && n < (int)sizeof(name) - 4; c++)
        n += sprintf(name + n, strchr("!#$&+-.^_`|~", *c) || (*c >= '0' && *c <= '9') || ((*c | 32) >= 'a' && (*c | 32) <= 'z') ? "%c" : "%%%02X",
                     (unsigned char)*c);
    name[n] = 0;
    snprintf(extra, sizeof(extra), "Content-Disposition: attachment; filename*=UTF-8''%s\r\n", name);
    http_answer(conn, "200 OK", "application/octet-stream", (uint64_t)info.st_size, extra);
    conn->file = fd;
    conn->file_left = (uint64_t)info.st_size;
}

static void send_page(struct http_conn *conn)
{
    http_answer(conn, "200 OK", "text/html; charset=utf-8", sizeof(page),
                "Content-Encoding: gzip\r\nX-Frame-Options: DENY\r\n"
                "Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\r\n");
    http_add(conn, page, sizeof(page));
}

static bool body_matches(struct http_conn *conn)
{
    struct sha256 hash;
    uint8_t raw[32];
    char hex[65];
    sha256_start(&hash);
    sha256_add(&hash, conn->text, conn->text_size);
    sha256_end(&hash, raw);
    seal_hex(raw, 32, hex);
    return strlen(conn->body_hash) == 64 && seal_same(hex, conn->body_hash, 64);
}

static const char *failure(void)
{
    return errno == EEXIST ? "exists" : errno == ENOENT ? "gone" : errno == ENOSPC ? "full" : "failed";
}

static void on_request(struct http *http, struct http_conn *conn)
{
    bool get = !strcmp(conn->method, "GET");
    char *text = conn->text, *answer = NULL;
    size_t size = 0;
    if (conn->stream) {
        put_done(conn);
        return;
    }
    if (get && !strcmp(conn->path, "/")) {
        send_page(conn);
        return;
    }
    if (get && !strcmp(conn->path, "/api/hello")) {
        http_say(conn, "200 OK", http->seal->salt);
        return;
    }
    /* A download is a plain link, so its proof stands in the address. */
    if (get && !strncmp(conn->path, "/api/file?", 10)) {
        char *proof = strrchr(conn->path, '&');
        if (!proof || strncmp(proof, "&x=", 3) || strlen(proof + 3) >= sizeof(conn->proof)) {
            http_say(conn, "403 Forbidden", "code");
            return;
        }
        *proof = 0;
        strcpy(conn->proof, proof + 3);
        conn->body_hash[0] = 0;
        if (!http_proven(http, conn))
            http_say(conn, "403 Forbidden", "code");
        else
            send_file(conn, conn->path + 10);
        return;
    }
    if (strcmp(conn->method, "POST") || !http_proven(http, conn)) {
        http_refuse(conn, "403 Forbidden", "code");
        return;
    }
    if (!body_matches(conn) || memchr(text, 0, conn->text_size)) {
        http_refuse(conn, "400 Bad Request", "body");
        return;
    }
    FILE *out = open_memstream(&answer, &size);
    bool known = out != NULL;
    if (!known)
        ;
    else if (!strcmp(conn->path, "/api/open")) {
        int clients = 0;
        for (int i = 0; i < SEAL_CLIENTS; i++)
            clients += http->seal->clients[i].name[0] != 0;
        char line[32];
        struct stat info;
        snprintf(line, sizeof(line), "open\t%d\n", clients);
        tell(line);
        struct statvfs drive;
        fprintf(out, "free\t%llu\n", (unsigned long long)files_free(&files));
        if (!fstatvfs(files.root, &drive))
            fprintf(out, "size\t%llu\n", (unsigned long long)drive.f_blocks * drive.f_frsize);
        fprintf(out, "saves\t%d\n", !files_stat(files.root, "Bird/state/save-profile", &info));
        list_cores(out);
    } else if (!strcmp(conn->path, "/api/list") || !strcmp(conn->path, "/api/tree")) {
        const char *leaf;
        if (!*text)
            for (size_t i = 0; i < sizeof(files_tops) / sizeof(*files_tops); i++) {
                struct stat info;
                if (!files_stat(files.root, files_tops[i], &info))
                    fprintf(out, "d\t0\t%lld\t%s\n", (long long)info.st_mtime, files_tops[i]);
            }
        else if (may_read(text)) {
            int folder = files_folder(files.root, text, false, &leaf);
            if (folder >= 0) {
                list_folder(out, folder, leaf, "", conn->path[5] == 't' ? 12 : 0);
                close(folder);
            }
        }
    } else if (!strcmp(conn->path, "/api/stat")) {
        for (char *path = text, *next; path && *path; path = next) {
            struct stat info;
            if ((next = strchr(path, '\n')))
                *next++ = 0;
            if (!may_read(path))
                fputs("name\n", out);
            else if (files_stat(files.root, path, &info))
                fputs("-\n", out);
            else if (S_ISDIR(info.st_mode))
                fputs("d\n", out);
            else
                fprintf(out, "%llu.%lld\n", (unsigned long long)info.st_size, (long long)info.st_mtime);
        }
    } else if (!strcmp(conn->path, "/api/held")) {
        char client[17] = {0};
        memcpy(client, conn->proof, 16);
        struct part *part = part_find(client, text);
        fprintf(out, "%llu\n", part ? (unsigned long long)part->got : 0ULL);
    } else if (!strcmp(conn->path, "/api/remove") || !strcmp(conn->path, "/api/rename")) {
        /* Saves are never deleted or renamed from here. */
        char *to = strchr(text, '\n');
        if (to)
            *to++ = 0;
        bool rename = conn->path[7] == 'n';
        /* The page has asked: the game's saves stay behind under the old name. */
        char *sure = rename && to ? strchr(to, '\n') : NULL;
        if (sure)
            *sure++ = 0;
        struct stat taken;
        bool ask = rename && to && !(sure && !strcmp(sure, "anyway")) && files_stat(files.root, to, &taken);
        if (!files_may_change(text) || files_is_save(text) || (rename && (!to || !files_may_change(to) || files_is_save(to))))
            fputs("name\n", out);
        else if (ask && files_leaves_saves(files.root, text, to))
            fputs("saves\n", out);
        else if (ask && files_leaves_saves(files.root, to, text))
            fputs("others\n", out);
        else if (rename ? files_move(files.root, text, to) : files_remove(files.root, text))
            fprintf(out, "%s\n", failure());
        else
            fputs(files_settle(files.root) ? "failed\n" : "ok\n", out);
    } else
        known = false;
    if (out)
        fclose(out);
    if (known && answer) {
        http_answer(conn, "200 OK", "text/plain; charset=utf-8", size, "");
        http_add(conn, answer, size);
    } else
        http_say(conn, "404 Not Found", "unknown");
    free(answer);
}

static int serve(const char *root, const char *address, int port)
{
    static struct http http = {.on_head = on_head, .on_piece = on_piece, .on_request = on_request, .on_gone = on_gone};
    static struct seal seal;
    char code[SEAL_CODE + 1], line[96];
    bool busy = false;
    struct sigaction action = {.sa_handler = on_signal};
    sigaction(SIGTERM, &action, NULL);
    sigaction(SIGINT, &action, NULL);
    signal(SIGPIPE, SIG_IGN);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (!files_open(&files, root)) {
        fprintf(stderr, "transfer: %s: %s\n", root, strerror(errno));
        return errno == EWOULDBLOCK ? 16 : 1;
    }
    if (!seal_new_code(code) || !seal_start(&seal, code))
        return 1;
    http.seal = &seal;
    if (!http_start(&http, address, port)) {
        fprintf(stderr, "transfer: listen: %s\n", strerror(errno));
        return 1;
    }
    snprintf(line, sizeof(line), "code\t%s\t%s\n", code, http.host);
    tell(line);
    while (!stop && seal.wrong < TRIES) {
        struct pollfd set[HTTP_CONNS + 2];
        http_wait(&http, set);
        set[HTTP_CONNS + 1] = (struct pollfd){.fd = STDIN_FILENO, .events = POLLIN};
        bool any = false;
        for (int i = 0; i < HTTP_CONNS; i++)
            any |= http.conns[i].fd >= 0;
        /* Nobody connected: no wake-up at all. */
        int ready = poll(set, HTTP_CONNS + 2, any ? 5000 : -1);
        if (ready < 0 && errno != EINTR)
            break;
        if (ready < 0)
            continue;
        if (set[HTTP_CONNS + 1].revents) {
            char ignored[64];
            if (read(STDIN_FILENO, ignored, sizeof(ignored)) <= 0)
                break;
        }
        http_run(&http, set);
        bool now = false;
        for (int i = 0; i < HTTP_CONNS; i++)
            now |= http.conns[i].stream != NULL;
        if (busy && !now)
            tell("idle\n");
        busy = now;
    }
    http_stop(&http);
    for (int i = 0; i < PARTS; i++)
        part_drop(&parts[i]);
    files_settle(files.root);
    return seal.wrong >= TRIES ? 5 : 0;
}

/* ---- The screen ---- */

#ifndef TRANSFER_ROOT
#define TRANSFER_ROOT "/storage/bird-data"
#endif
#ifndef TRANSFER_PORT
#define TRANSFER_PORT "80"
#endif
#define TITLE "FILE SHARING"

static struct {
    struct online wifi;
    struct pollfd set[2];
    pid_t server;
    int hold, out, ended; /* ended: its exit status, or -1 */
    char line[FILES_PATH + 80];
    size_t size;
    char address[48], code[16], host[32], file[256];
    unsigned long long done, whole, count, bytes;
    bool phone, full, fresh, moving;
} show;

static const char *amount(unsigned long long n, char *out, size_t room)
{
    if (n >= 1000000000)
        snprintf(out, room, kit_word("%llu.%llu GB"), n / 1000000000, n / 100000000 % 10);
    else
        snprintf(out, room, "%llu %s", n >= 1000000 ? n / 1000000 : (n + 999) / 1000, n >= 1000000 ? "MB" : "KB");
    return out;
}

static void server_end(void)
{
    int status = 0;
    if (show.server <= 0)
        return;
    close(show.hold);
    close(show.out);
    while (waitpid(show.server, &status, 0) < 0 && errno == EINTR)
        ;
    show.ended = WIFEXITED(status) ? WEXITSTATUS(status) : 1;
    show.server = 0;
    show.out = show.set[1].fd = -1;
    show.moving = false;
}

static void server_line(char *line)
{
    char *field[4] = {line, NULL, NULL, NULL};
    for (int i = 1; i < 4 && (field[i] = strchr(field[i - 1], '\t')); i++)
        *field[i]++ = 0;
    if (!strcmp(line, "code") && field[2]) {
        snprintf(show.code, sizeof(show.code), "%s", field[1]);
        snprintf(show.host, sizeof(show.host), "%s", field[2]);
        show.fresh = true;
    } else if (!strcmp(line, "open"))
        show.phone = true;
    else if (!strcmp(line, "file") && field[3]) {
        const char *leaf = strrchr(field[1], '/');
        snprintf(show.file, sizeof(show.file), "%s", leaf ? leaf + 1 : field[1]);
        show.done = strtoull(field[2], NULL, 10);
        show.whole = strtoull(field[3], NULL, 10);
        show.moving = true;
    } else if (!strcmp(line, "saved") && field[2]) {
        show.count = strtoull(field[1], NULL, 10);
        show.bytes = strtoull(field[2], NULL, 10);
        show.moving = false;
        show.full = false;
        /* birdOS reads its lists again only if this file is there. */
        if (show.count && getenv("BIRD_CHANGED"))
            close(open(getenv("BIRD_CHANGED"), O_WRONLY | O_CREAT | O_CLOEXEC, 0644));
    } else if (!strcmp(line, "full"))
        show.full = true;
}

static void show_ready(void *data)
{
    (void)data;
    if (show.set[0].revents && online_read(&show.wifi))
        kit_post();
    show.set[0].fd = show.wifi.pid ? show.wifi.out : -1;
    while (show.set[1].revents && show.server > 0) {
        char c;
        ssize_t n = read(show.out, &c, 1);
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0)
            break;
        if (!n) {
            server_end();
            kit_post();
            break;
        }
        if (c != '\n') {
            if (show.size < sizeof(show.line) - 1)
                show.line[show.size++] = c;
            continue;
        }
        show.line[show.size] = 0;
        show.size = 0;
        server_line(show.line);
        kit_post();
    }
}

static void show_progress(void)
{
    char text[400], a[24], b[24];
    kit_fill(50, 390, 620, 8, KIT_BACK);
    if (show.full)
        snprintf(text, sizeof(text), "The card is full.");
    else if (show.moving) {
        kit_fill(50, 390, 620, 8, KIT_PANEL);
        kit_fill(50, 390, show.whole ? (int)(620 * (show.done >> 10) / ((show.whole >> 10) + 1)) : 0, 8, KIT_ACTIVE);
        snprintf(text, sizeof(text), "%s of %s  %s", amount(show.done, a, sizeof(a)), amount(show.whole, b, sizeof(b)), show.file);
    } else if (show.count)
        snprintf(text, sizeof(text), "%llu %s received, %s. Ready in the menu.", show.count,
                 show.count == 1 ? "file" : "files", amount(show.bytes, a, sizeof(a)));
    else
        snprintf(text, sizeof(text), "%s", show.phone ? "Connected. Choose files on your phone or computer." : "");
    kit_status(text);
}

static int screen(void)
{
    if (!kit_open(0)) {
        fputs("transfer: no panel or no buttons\n", stderr);
        return 1;
    }
    signal(SIGPIPE, SIG_IGN);
    show.set[0].fd = show.set[1].fd = -1;
    show.set[0].events = show.set[1].events = POLLIN;
    show.ended = -1;
    bool drawn = false, ready = false;
    wifi_ask_on(TITLE);
    if (online_start(&show.wifi))
        show.set[0].fd = show.wifi.out;
    kit_watch(show.set, 2, show_ready, NULL);
    for (;;) {
        if (!show.wifi.pid) {
            server_end();
            online_trouble(TITLE, show.wifi.status);
            break;
        }
        if (show.wifi.ready && show.server > 0 && strcmp(show.address, show.wifi.address))
            server_end(); /* the router gave us another address */
        if (show.ended == 5) {
            if (!kit_confirm("FIVE WRONG CODES", "Turned off after five wrong codes.", "NEW CODE", "LEAVE"))
                break;
        } else if (show.ended > 0) {
            kit_message(TITLE, show.ended == 16 ? "Another program is still changing files. Try again in a moment."
                                                : "The web page couldn't start.");
            break;
        }
        if (show.wifi.ready && show.server <= 0) {
            const char *const argv[] = {"/proc/self/exe", "serve", TRANSFER_ROOT, show.address, TRANSFER_PORT, NULL};
            snprintf(show.address, sizeof(show.address), "%s", show.wifi.address);
            show.ended = -1;
            show.size = 0;
            show.phone = false;
            show.server = online_spawn(argv, &show.hold, &show.out);
            if (show.server < 0) {
                show.ended = 1;
                continue;
            }
            show.set[1].fd = show.out;
        }
        if (show.fresh || !drawn || ready != show.wifi.ready) {
            if (show.wifi.ready && show.code[0])
                online_draw(TITLE, show.host, show.code, show.wifi.open, "Scan this with your phone, or open it on a computer.");
            else {
                kit_page(TITLE);
                kit_text(50, 200, 3, KIT_TEXT, drawn ? "Looking for Wi-Fi again..." : "Connecting to Wi-Fi...");
            }
            kit_help("B DONE");
            show.fresh = false;
            drawn = true;
            ready = show.wifi.ready;
        }
        if (ready && show.code[0])
            show_progress();
        struct kit_event e = kit_wait(-1);
        if (e.type == KIT_QUIT)
            break;
        if (e.type == KIT_PRESS && e.code == KIT_B &&
            (!show.moving || kit_confirm("TRANSFER IN PROGRESS", "A file is still transferring. Stop it?", "STOP", "GO ON")))
            break;
    }
    server_end();
    kit_watch(NULL, 0, NULL, NULL);
    kit_page(TITLE);
    kit_text(50, 200, 3, KIT_TEXT, "Turning Wi-Fi off...");
    kit_show();
    online_end(&show.wifi);
    kit_close();
    return 0;
}

int main(int argc, char **argv)
{
    if (argc >= 4 && !strcmp(argv[1], "serve"))
        return serve(argv[2], argv[3], argc > 4 ? atoi(argv[4]) : 80);
    if (argc == 1 || !strcmp(argv[1], "share"))
        return screen();
    fputs("Usage: transfer | transfer serve ROOT ADDRESS [PORT]\n", stderr);
    return 2;
}
