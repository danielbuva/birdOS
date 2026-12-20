/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pinned DraStic, arm64 glibc. Only the bus thread opens cartridges.
 * The numbered slot writer may call stdio from a different thread. */
#define _GNU_SOURCE
#include <dlfcn.h>
#define BIRD_SAVE_RAW
#include "bird-save.h"

#define FOOTER 122
__attribute__((visibility("hidden"))) bool drastic_save_failed;

/* Keep a complete unpublished save across failed writes. No cartridge
 * buffer is needed between successful flushes. */
static _Thread_local struct {
    char *path;
    FILE *reader;
    dev_t device;
    ino_t inode;
    size_t disk, length, capacity;
    unsigned char *image;
    bool blocked, created, dirty, writing;
} game;

static void fault(void)
{
    if (!__atomic_exchange_n(&drastic_save_failed, true, __ATOMIC_RELAXED))
        fputs("DraStic could not save the game. Check the storage.\n", stderr);
    errno = EIO;
}

static bool is_save(const char *path, const char *dir, const char *ext)
{
    const char *leaf = strrchr(path, '/');
    size_t len = strlen(dir);
    return leaf && (size_t)(leaf - path) >= len &&
           !memcmp(leaf - len, dir, len) && strlen(leaf) > strlen(ext) &&
           !strcmp(leaf + strlen(leaf) - strlen(ext), ext);
}

static void drop(void)
{
    free(game.image);
    game.image = NULL;
    game.capacity = 0;
    game.length = game.disk;
    game.dirty = false;
}

static bool publish(void)
{
    struct stat st;
    if (!game.dirty)
        return true;
    if (game.blocked)
        return false;
    /* Do not create an incomplete first file on a short initial flush. */
    if (!game.inode && (game.length < 512 + FOOTER ||
        memcmp(game.image + game.length - 16, "|-DESMUME SAVE-|", 16)))
        return false;
    struct bird_save *out = bird_save_begin(game.path, false);
    bool ok = out && out->inode == game.inode && (!game.inode || out->device == game.device) &&
              bird_save_chunk(out, game.image, game.length) && !fstat(out->fd, &st) &&
              st.st_size == (off_t)game.length;
    if (!bird_save_end(out, ok, NULL))
        return false;
    game.device = st.st_dev;
    game.inode = st.st_ino;
    game.disk = game.length;
    game.created = false;
    drop();
    __atomic_store_n(&drastic_save_failed, false, __ATOMIC_RELAXED);
    return true;
}

/* rb+ is a seekable stream of 512-byte sector writes, often identical
 * to disk. Read only those sectors until a real change needs the rest. */
struct changes {
    int fd;
    off64_t pos;
    bool bad;
};

static bool fetch(int fd, void *dst, size_t len, size_t pos)
{
    while (len) {
        ssize_t n = pread(fd, dst, len, pos);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        len -= n;
        pos += n;
        dst = (char *)dst + n;
    }
    return true;
}

static ssize_t cart_read(void *data, char *dst, size_t len)
{
    struct changes *c = data;
    if (c->bad || (size_t)c->pos >= game.length)
        return 0;
    if (len > game.length - c->pos)
        len = game.length - c->pos;
    if (game.image)
        memcpy(dst, game.image + c->pos, len);
    else if (!fetch(c->fd, dst, len, c->pos)) {
        c->bad = true;
        return -1;
    }
    c->pos += len;
    return len;
}

static bool reserve(int fd, size_t end)
{
    if (end <= game.capacity)
        return true;
    size_t cap = game.capacity ? game.capacity : game.length ? game.length + FOOTER : 8192;
    while (cap < end)
        cap = end - cap <= FOOTER ? cap + FOOTER : cap * 2;
    unsigned char *p = realloc(game.image, cap);
    if (!p)
        return false;
    if (!game.capacity && game.disk && !fetch(fd, p, game.disk, 0)) {
        free(p);
        return false;
    }
    game.image = p;
    game.capacity = cap;
    return true;
}

static ssize_t cart_write(void *data, const char *src, size_t len)
{
    struct changes *c = data;
    unsigned char old[512];
    size_t pos = c->pos;
    if (!len)
        return 0;
    if (c->bad || pos > game.length || len > INT32_MAX - pos)
        goto fail;
    if (!game.dirty && len <= game.length - pos && len <= sizeof(old)) {
        if (!game.image && !fetch(c->fd, old, len, pos))
            goto fail;
        if (!memcmp(game.image ? game.image + pos : old, src, len)) {
            c->pos += len;
            return len;
        }
    }
    if (!reserve(c->fd, pos + len))
        goto fail;
    memcpy(game.image + pos, src, len);
    c->pos += len;
    if (pos + len > game.length)
        game.length = pos + len;
    game.dirty = true;
    return len;
fail:
    c->bad = true;
    errno = EIO;
    return 0;
}

static int cart_seek(void *data, off64_t *pos, int whence)
{
    struct changes *c = data;
    off64_t base = whence == SEEK_CUR ? c->pos : whence == SEEK_END ? (off64_t)game.length : 0;
    if (*pos < -base || *pos > INT32_MAX - base ||
        (whence != SEEK_SET && whence != SEEK_END && whence != SEEK_CUR)) {
        c->bad = true;
        errno = EINVAL;
        return -1;
    }
    *pos = c->pos = base + *pos;
    return 0;
}

static int cart_close(void *data)
{
    struct changes *c = data;
    if (c->fd >= 0 && close(c->fd))
        c->bad = true;
    game.blocked |= c->bad;
    game.writing = false;
    free(c);
    if (!game.blocked && publish())
        return 0;
    fault();
    return -1;
}

static int original(void)
{
    struct stat st;
    int fd = open(game.path, O_CLOEXEC | O_RDONLY | O_NONBLOCK);
    if (fd < 0)
        return -1;
    if (!fstat(fd, &st) && st.st_ino == game.inode &&
        st.st_dev == game.device && st.st_size == (off_t)game.disk)
        return fd;
    close(fd);
    return -1;
}

static FILE *cart_update(const char *path, const char *mode)
{
    const cookie_io_functions_t io = {cart_read, cart_write, cart_seek, cart_close};
    bool create = !strcmp(mode, "wb");
    bool refuse = game.blocked || game.writing || !game.path || strcmp(path, game.path) ||
                  (create ? game.inode != 0 : strcmp(mode, "rb+") != 0);
    /* The first rb+ probe is followed by an empty wb, then rb+ again.
     * Expose no empty file. A failed wb can crash this version of
     * DraStic, so use a failing stream for a refused update. */
    if (!refuse && !game.inode && !create && !game.created) {
        errno = ENOENT;
        return NULL;
    }
    struct changes *c = calloc(1, sizeof(*c));
    if (!c)
        goto fail;
    c->fd = -1;
    c->bad = refuse || (game.inode && (c->fd = original()) < 0);
    FILE *file = fopencookie(c, mode, io);
    if (!file) {
        if (c->fd >= 0)
            close(c->fd);
        free(c);
        goto fail;
    }
    game.writing = true;
    game.created = !game.inode;
    return file;
fail:
    fault();
    return NULL;
}

FILE *fopen(const char *path, const char *mode)
{
    FILE *(*next)(const char *, const char *) = dlsym(RTLD_NEXT, "fopen");
    FILE *file;
    struct stat st;
    if (!is_save(path, "/backup", ".dsv"))
        return next(path, mode);
    if (strcmp(mode, "rb"))
        return cart_update(path, mode);
    if (game.writing || !publish()) {
        fault();
        return NULL;
    }
    drop();
    free(game.path);
    memset(&game, 0, sizeof(game));
    game.path = strdup(path);
    file = next(path, mode);
    game.reader = file;
    game.blocked = !game.path;
    if (file) {
        if (!fstat(fileno(file), &st) && S_ISREG(st.st_mode) && st.st_size >= 512 &&
            st.st_size <= INT32_MAX) {
            game.device = st.st_dev;
            game.inode = st.st_ino;
            game.length = game.disk = st.st_size;
        } else
            game.blocked = true;
    } else if (errno != ENOENT || !lstat(path, &st))
        game.blocked = true;
    if (game.blocked)
        fault();
    return file;
}

FILE *fopen64(const char *path, const char *mode) { return fopen(path, mode); }

static size_t observed(size_t size, size_t count, FILE *file, size_t n)
{
    if (file == game.reader && size && n < count) {
        game.blocked = true;
        fault();
    }
    return n;
}

size_t fread(void *dest, size_t size, size_t count, FILE *file)
{
    static _Thread_local size_t (*next)(void *, size_t, size_t, FILE *);
    if (!next)
        next = dlsym(RTLD_NEXT, "fread");
    return observed(size, count, file, next(dest, size, count, file));
}

size_t __fread_chk(void *dest, size_t cap, size_t size, size_t count, FILE *file)
{
    static _Thread_local size_t (*next)(void *, size_t, size_t, size_t, FILE *);
    if (!next)
        next = dlsym(RTLD_NEXT, "__fread_chk");
    return observed(size, count, file, next(dest, cap, size, count, file));
}

int fclose(FILE *file)
{
    int (*next)(FILE *) = dlsym(RTLD_NEXT, "fclose");
    bool reading = file == game.reader;
    if (reading) {
        game.blocked |= ferror(file) != 0;
        game.reader = NULL;
    }
    int rc = next(file);
    if (reading && (rc || game.blocked)) {
        game.blocked = true;
        fault();
    }
    return rc;
}
