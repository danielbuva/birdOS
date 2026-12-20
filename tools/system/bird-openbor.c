/* One selected OpenBOR archive, existing per-title settings or shared
 * defaults, and a mapper that cannot outlive this game's scope. */
#define _GNU_SOURCE
#define BIRD_SAVE_RAW
#define BIRD_SAVE_EMPTY
#include "bird-save.h"
#include "bird-close.h"
#include "bird-openbor.h"
#include <signal.h>
#include <sys/prctl.h>

#ifndef BIRD_BOR_HOME
#define BIRD_BOR_HOME "/storage/openbor"
#define BIRD_BOR_DEFAULT "/usr/config/openbor/master.cfg"
#define BIRD_BOR_MAPPER "/usr/bin/gptokeyb"
#endif

char bird_bor_title[BIRD_BOR_STEM + 1];

static int directory(const char *path)
{
    struct stat st;
    if (!mkdir(path, 0755))
        return 1;
    return errno == EEXIST && !stat(path, &st) && S_ISDIR(st.st_mode);
}

static int settings(void)
{
    struct stat st;
    char title[sizeof(bird_bor_title) + sizeof("Saves/.cfg")];
    if (!directory(BIRD_BOR_HOME) || chdir(BIRD_BOR_HOME) || !directory("Saves"))
        return 0;
    snprintf(title, sizeof(title), "Saves/%s.cfg", bird_bor_title);
    if (!lstat(title, &st))
        return !stat(title, &st) && S_ISREG(st.st_mode);
    if (errno != ENOENT)
        return 0;

    if (lstat("master.cfg", &st)) {
        /* Seed exactly the pinned vendor structure on first use. Never
         * replace an existing settings file or a dangling alias. */
        unsigned char seed[320];
        if (errno != ENOENT)
            return 0;
        FILE *src = fopen(BIRD_BOR_DEFAULT, "rb");
        if (!src)
            return 0;
        int ok = fread(seed, 1, sizeof(seed), src) == sizeof(seed) &&
                 fgetc(src) == EOF && !ferror(src);
        if (fclose(src) || !ok || !bird_save_buffer("master.cfg", seed, sizeof(seed), false))
            return 0;
    } else if (stat("master.cfg", &st) || !S_ISREG(st.st_mode))
        return 0;
    return !symlink("../master.cfg", title);
}

int bird_bor_open(const char *path, char *pack, size_t capacity)
{
    const char *leaf = path ? strrchr(path, '/') : NULL;
    if (!leaf || path[0] != '/')
        return 0;
    ++leaf;
    size_t n = strlen(leaf);
    if (n <= 4 || n - 4 > BIRD_BOR_STEM || strcasecmp(leaf + n - 4, ".pak") ||
        strchr(leaf, '\\') || (n <= 6 && strspn(leaf, ".") >= n - 4))
        return 0;

    /* The decoder seeks independently for each asset. Reopening a proc
     * descriptor gives it its own offset even if the card name changes. */
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return 0;
    struct stat st;
    unsigned char header[8];
    int len = snprintf(pack, capacity, "/proc/self/fd/%d", fd);
    if (len < 0 || (size_t)len >= capacity || fstat(fd, &st) || !S_ISREG(st.st_mode) ||
        st.st_size < 12 || pread(fd, header, sizeof(header), 0) != sizeof(header) ||
        memcmp(header, "PACK\0\0\0\0", sizeof(header))) {
        close(fd);
        return 0;
    }
    memcpy(bird_bor_title, leaf, n - 4);
    bird_bor_title[n - 4] = 0;
    if (!settings()) {
        close(fd);
        return 0;
    }
    return 1;
}

int bird_bor_mapper(void)
{
    /* Arm before SDL creates threads. The kernel signals exactly this
     * child even on an abnormal exit, without a PID file or name search. */
    int ready[2];
    if (pipe2(ready, O_CLOEXEC))
        return 0;
    pid_t owner = getpid();
    pid_t child = fork();
    if (!child) {
        close(ready[0]);
        if (!prctl(PR_SET_PDEATHSIG, SIGTERM) && getppid() == owner)
            execl(BIRD_BOR_MAPPER, "gptokeyb", "openbor", (char *)NULL);
        while (write(ready[1], "!", 1) < 0 && errno == EINTR) {}
        _exit(127);
    }
    close(ready[1]);
    /* Successful exec closes the writer. Do not wait for its SDL setup. */
    char failure;
    ssize_t n;
    do {
        n = read(ready[0], &failure, 1);
    } while (n < 0 && errno == EINTR);
    close(ready[0]);
    return child > 0 && n == 0;
}

/* Running out of space must not truncate a slot or quietly let a later
 * load undo a failed checkpoint. Only errors allocate retry records. */
struct retry {
    struct retry *next;
    unsigned part;
    enum bird_bor_file type;
    char path[];
};
static struct retry *pending;
static unsigned serial;
static int claimed;
static bool blocked[BOR_FILES];

static struct retry **lookup(const char *path)
{
    struct retry **p = &pending;
    while (*p && strcmp((*p)->path, path))
        p = &(*p)->next;
    return p;
}

static int claim(void)
{
    return claimed || (claimed = bird_save_start());
}

static void release(void)
{
    if (claimed && !pending && !bird_failed && bird_save_finish())
        claimed = 0;
}

int bird_bor_status(int status)
{
    release();
    return pending || claimed || bird_failed ? 74 : status;
}

int bird_bor_error(const char *path)
{
    fprintf(stderr, "OpenBOR: incomplete save %s\n", path);
    claim();
    bird_save_failed();
    return 0;
}

static void done(const char *path)
{
    struct retry **p = lookup(path);
    if (*p) {
        struct retry *old = *p;
        if (*bird_pending) {
            char file[96];
            snprintf(file, sizeof(file), "%s/%u.data", bird_pending, old->part);
            if (unlink(file) && errno != ENOENT)
                return;
            snprintf(file, sizeof(file), "%s/%u.path", bird_pending, old->part);
            if (unlink(file) && errno != ENOENT)
                return;
        }
        *p = old->next;
        free(old);
    }
}

static int incomplete(enum bird_bor_file type, const char *path, const void *data, size_t length, int newline)
{
    fprintf(stderr, "OpenBOR: could not publish %s\n", path);
    struct retry **p = lookup(path);
    if (!*p) {
        *p = malloc(sizeof(**p) + strlen(path) + 1);
        if (!*p)
            return bird_bor_error(path);
        (*p)->next = NULL;
        (*p)->part = serial++;
        (*p)->type = type;
        strcpy((*p)->path, path);
    }
    if (*bird_pending && (length || newline)) {
        char dest[4096];
        int n = snprintf(dest, sizeof(dest), "%s/%s", BIRD_BOR_HOME, path);
        if (n < 0 || (size_t)n >= sizeof(dest) ||
            !bird_rescue_write((*p)->part, dest, data, length, "\r\n", newline ? 2 : 0, false))
            fputs("OpenBOR: incomplete RAM copy\n", stderr);
    }
    return 0;
}

int bird_bor_protect(enum bird_bor_file type)
{
    blocked[type] = true;
    return 0;
}

int bird_bor_read(enum bird_bor_file type, const char *path, void *data, size_t size,
                  unsigned version)
{
    /* The pinned writer zero-initializes the difficulty table, including
     * its version. It never stamps CV_SAVED_GAME. Also read stamped saves. */
    if (*lookup(path))
        return 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return errno == ENOENT ? 0 : bird_bor_protect(type);
    struct stat st;
    size_t pos = 0;
    if (size >= sizeof(version) && !fstat(fd, &st) && S_ISREG(st.st_mode) &&
        (uint64_t)st.st_size == size) {
        while (pos < size) {
            ssize_t n = read(fd, (char *)data + pos, size - pos);
            if (n < 0 && errno == EINTR)
                continue;
            if (n <= 0)
                break;
            pos += n;
        }
    }
    unsigned found = 0;
    if (pos >= sizeof(found))
        memcpy(&found, data, sizeof(found));
    if (close(fd) || !pos || pos != size || (found != version && (type != BOR_GAME || found)))
        return bird_bor_protect(type);
    blocked[type] = false;
    return 1;
}

static struct bird_save *stage(enum bird_bor_file type, const char *path,
                               const void *data, size_t length, int newline)
{
    if (blocked[type] || (!length && !newline && type != BOR_KEYS && type != BOR_CUSTOM))
        return NULL;
    struct bird_save *out = bird_save_begin(path, false);
    if (!out)
        return NULL;
    /* Only preferences have an established shared destination. Reject
     * progress aliases instead of writing through them to another title. */
    if ((out->resolved && type != BOR_CONFIG) ||
        (length && !bird_save_chunk(out, data, length)) ||
        (newline && !bird_save_chunk(out, "\r\n", 2))) {
        bird_save_end(out, false, NULL);
        return NULL;
    }
    out->allow_empty = !length && !newline;
    return out;
}

/* Settings are saved at each menu boundary and on shutdown. Scores
 * are written on level entry. A verified unchanged small file needs
 * no temporary inode or barrier. Never skip an unconfirmed sync. */
static int unchanged(const char *path, const void *data, size_t length)
{
    char buf[1024];
    if (length > sizeof(buf) || *lookup(path))
        return 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return 0;
    struct stat st;
    int same = !fstat(fd, &st) && S_ISREG(st.st_mode) && (uint64_t)st.st_size == length &&
               read(fd, buf, length) == (ssize_t)length && !memcmp(buf, data, length);
    return !close(fd) && same;
}

static int needs_companion(const char *script)
{
    for (struct retry *p = pending; p; p = p->next)
        if (p->type == BOR_SCRIPT && (!script || strcmp(script, p->path)))
            return 1;
    return 0;
}

int bird_bor_write(enum bird_bor_file type, const char *path, const void *data,
                   size_t length, int newline)
{
    if (type == BOR_GAME && needs_companion(NULL))
        return 0;
    if (!blocked[type] && (type == BOR_KEYS || type == BOR_CONFIG ||
        type == BOR_DEFAULT || type == BOR_SCORE) && unchanged(path, data, length))
        return 1;
    if (!claim())
        return bird_bor_error(path);
    struct bird_save *out = stage(type, path, data, length, newline);
    if (!bird_save_end(out, true, NULL))
        return incomplete(type, path, data, length, newline);
    done(path);
    release();
    return 1;
}

/* The engine saves all difficulties and a script for the active one.
 * Stage both before publishing either. Keep the old companion by inode
 * until the level name changes. These files live on STORAGE (ext4). */
int bird_bor_checkpoint(const char *game, const void *levels, size_t bytes,
                        char *script, const void *data, size_t length)
{
    if (needs_companion(script))
        return 0;
    if (unchanged(script, data, length))
        return bird_bor_write(BOR_GAME, game, levels, bytes, 0);
    if (!claim())
        return bird_bor_error(game);
    struct bird_save *state = stage(BOR_GAME, game, levels, bytes, 0);
    struct bird_save *side = state ? stage(BOR_SCRIPT, script, data, length, 0) : NULL;
    enum bird_publication a = BIRD_UNCHANGED, b = BIRD_UNCHANGED;
    char prior[1024];
    struct stat replacement, now;
    bool linked = false;
    if (side && !fstat(side->fd, &replacement)) {
        if (side->inode) {
            int n = snprintf(prior, sizeof(prior), "%s.old", side->stage);
            linked = n > 0 && (size_t)n < sizeof(prior) && !link(script, prior);
        }
        if (!side->inode || linked) {
            a = bird_save_publish(side, true, NULL);
            side = NULL;
        }
    }
    if (side)
        bird_save_end(side, false, NULL);
    b = bird_save_publish(state, a == BIRD_COMMITTED, NULL);
    if (a != BIRD_UNCHANGED && b == BIRD_UNCHANGED) {
        /* Restore only our own replacement. Leave the backup on an
         * unexpected change. Never roll back just one visible member. */
        if (lstat(script, &now) || now.st_dev != replacement.st_dev ||
            now.st_ino != replacement.st_ino ||
            (linked ? rename(prior, script) : unlink(script)) ||
            !bird_save_sync(bird_save_parent(script)))
            bird_bor_error(script);
    } else if (linked && unlink(prior))
        bird_bor_error(script);
    if (b != BIRD_COMMITTED) {
        incomplete(BOR_GAME, game, levels, bytes, 0);
        return incomplete(BOR_SCRIPT, script, data, length, 0);
    }
    done(game);
    done(script);
    release();
    return 1;
}

int bird_bor_pending(const char *path)
{
    return *lookup(path) != NULL;
}
