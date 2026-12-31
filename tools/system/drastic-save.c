/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pinned DraStic, arm64 glibc. Only the bus thread opens cartridges.
 * The numbered slot writer may call stdio from a different thread. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <zlib.h>
#define BIRD_SAVE_RAW
#include "bird-save.h"
#include "bird-close.h"
#include "bird-aside.h"
#include "drastic-slot.h"
#if __has_include("bird-notice.h") /* the build adds the folder */
#include "bird-notice.h"
#else
#include "../../launcher/bird-notice.h"
#endif

#define FOOTER 122
#define LARGEST ((size_t)16 << 20) /* more than any cartridge's save */
#define SNAPSHOT (2 * 256 * 192 * 2)
/* Bytes after the optional screenshot and cartridge in the v14
 * 2.5.2.2 payload. A short body must never seed a future save. */
#define MACHINE 5362313
__attribute__((visibility("hidden"))) bool drastic_save_failed;

/* A clean image is the private cartridge loaded from a slot. A dirty
 * image is a complete unpublished save, retained across failed writes.
 * Neither is needed during normal gameplay between successful flushes. */
static _Thread_local struct {
    char *path;
    FILE *reader;
    dev_t device;
    ino_t inode;
    size_t disk, length, capacity, held;
    unsigned char *image;
    bool blocked, created, dirty, writing, looked, cut;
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
    game.held = 0;
    game.length = game.disk;
    game.dirty = false;
}

static bool fetch(int fd, void *dst, size_t len, size_t pos);
static int original(void);

/* Do not create an incomplete first file on a short initial flush. */
static bool whole(void)
{
    return game.inode || (game.length >= 512 + FOOTER &&
        !memcmp(game.image + game.length - 16, "|-DESMUME SAVE-|", 16));
}

/* What the card refused stays in RAM after DraStic has gone, as with any other
 * game (bird-close.h). Only a failed write comes here. The game may write again,
 * so there is one copy, of the newest save. */
static bool rescued;
static void rescue(void)
{
    char path[PATH_MAX], folder[PATH_MAX];
    if (game.blocked || !game.dirty || !whole())
        return;
    /* A first save has no file yet, only its folder. */
    if (!realpath(game.path, path)) {
        const char *leaf = strrchr(game.path, '/');
        int n = snprintf(path, sizeof(path), "%.*s", (int)(leaf - game.path), game.path);
        if (n < 0 || n >= (int)sizeof(path) || !realpath(path, folder) ||
            (n = snprintf(path, sizeof(path), "%s%s", folder, leaf)) < 0 || n >= (int)sizeof(path))
            return;
    }
    if (!rescued && !(rescued = bird_save_start()))
        return;
    if (*bird_pending && !bird_rescue_write(0, path, game.image, game.length, NULL, 0, false))
        fputs("DraStic could not keep the save in RAM either.\n", stderr);
}

static void retire(void)
{
    char file[96];
    if (!rescued)
        return;
    for (int i = 0; *bird_pending && i < 2; i++) {
        snprintf(file, sizeof(file), "%s/0.%s", bird_pending, i ? "path" : "data");
        if (unlink(file) && errno != ENOENT)
            return;
    }
    rescued = *bird_pending && rmdir(bird_pending);
}

/* A cut can leave a file of the right size with zeros from some place on. DraStic
 * reads it, and the game begins anew. A file without the end that DraStic writes,
 * or of a length no cartridge has, stays as NAME.dsv.damaged, the next one as
 * .damaged2. After KEPT_SAVES of them the game saves on. One look, at a game's
 * first save. */
#define KEPT_SAVES 9
static bool original_kept(const char *path)
{
    char end[16];
    if (!game.inode || game.looked || !game.disk) /* an empty file needs no copy */
        return true;
    bool intact = false;
    size_t cart = game.disk > FOOTER ? game.disk - FOOTER : 0;
    if (!game.cut && cart >= 512 && !(cart & (cart - 1))) {
        int fd = original();
        bool read = fd >= 0 && fetch(fd, end, sizeof(end), game.disk - sizeof(end));
        if (fd >= 0)
            close(fd);
        if (!read)
            return false;
        intact = !memcmp(end, "|-DESMUME SAVE-|", sizeof(end));
    }
    for (int number = 1; !intact && number <= KEPT_SAVES; number++) {
        enum bird_aside result = bird_aside_at(path, number, true);
        if (result == ASIDE_FAILED)
            return false;
        if (result == ASIDE_OK) {
            bird_notice("notice", 4000, "old-save-kept");
            break;
        }
    }
    return game.looked = true;
}

static bool publish(void)
{
    struct stat st;
    if (!game.dirty)
        return true;
    if (game.blocked || !whole())
        return false;
    struct bird_save *out = bird_save_begin(game.path, false);
    bool ok = out && out->inode == game.inode && (!game.inode || out->device == game.device) &&
              original_kept(out->target) && bird_save_chunk(out, game.image, game.length) && !fstat(out->fd, &st) &&
              st.st_size == (off_t)game.length;
    enum bird_publication result = bird_save_publish(out, ok, NULL);
    if (result == BIRD_UNCHANGED)
        return false;
    game.device = st.st_dev;
    game.inode = st.st_ino;
    game.disk = game.length;
    game.created = false;
    game.cut = false;
    /* Directory sync failed after replacement. Retain the dirty image
     * for retry against our new inode, still refusing outside changes. */
    if (result != BIRD_COMMITTED)
        return false;
    drop();
    retire();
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
    /* Refreshing the format footer alone isn't a new in-game save. */
    if (game.held && !game.dirty && pos == game.held && len == FOOTER) {
        c->pos += len;
        return len;
    }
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
    rescue();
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

/* Observe only the selected title's v14 slot. A menu preview inflates
 * the screenshot only. Use the full payload the emulator has already
 * read, without a second pass or any modification to the machine. */
static _Thread_local struct {
    FILE *file;
    const void *compressed;
    uint32_t flags, packed;
    off64_t length;
} slot;

static uint32_t u32(const void *p)
{
    uint32_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static void restore(const unsigned char *data, size_t length)
{
    size_t start = (slot.flags & 2) ? SNAPSHOT : 0;
    /* A slot without backup leaves the active cartridge alone. In
     * particular it must not release an earlier slot's private bytes. */
    if (!(slot.flags & 16) || !game.inode || game.blocked || game.writing ||
        length < start + MACHINE)
        return;
    /* With backup included: type, address mask, ID, address byte
     * count, then the complete cartridge. Larger NAND is external. */
    size_t bytes = (size_t)u32(data + start + 4) + 1;
    /* After a short file, the chip is the one cut_short() made of it, and
     * the file has no footer to fetch. */
    bool cut = game.cut;
    if (bytes < 512 || bytes > 512 * 1024 || (bytes & (bytes - 1)) ||
        length != start + 13 + bytes + MACHINE ||
        (cut ? game.length != bytes : game.disk != bytes + FOOTER && game.disk != bytes))
        return;
    if (!publish()) {
        game.blocked = true;
        fault();
        return;
    }
    drop();
    int fd = original();
    size_t room = cut ? bytes : game.disk;
    game.image = malloc(room);
    bool ok = fd >= 0 && game.image &&
              (cut || bytes == game.disk || fetch(fd, game.image + bytes, FOOTER, bytes));
    if (fd >= 0)
        close(fd);
    if (!ok) {
        drop();
        game.blocked = true;
        fault();
        return;
    }
    game.capacity = room;
    if (cut)
        game.length = bytes;
    game.held = cut ? 0 : bytes;
    memcpy(game.image, data + start + 13, bytes);
}

int uncompress(Bytef *dst, uLongf *length, const Bytef *src, uLong size)
{
    int (*next)(Bytef *, uLongf *, const Bytef *, uLong) = dlsym(RTLD_NEXT, "uncompress");
    int rc = next(dst, length, src, size);
    if (rc == Z_OK && slot.file && src == slot.compressed && size == slot.packed)
        restore(dst, *length);
    return rc;
}

static void read_slot(const unsigned char *data, size_t len)
{
    off64_t end = ftello(slot.file);
    if (end == 64 && len == 64 && !memcmp(data, "DraStic-SaveState---------------", 32) &&
        u32(data + 32) == 14 && u32(data + 56) == 0x02050202)
        slot.flags = u32(data + 36);
    else if (slot.flags & 1) {
        if (end == 68 && len == 4)
            slot.packed = u32(data);
        else if (end == slot.length && len == slot.packed && len + 68 == (uint64_t)end)
            slot.compressed = data;
    } else if (end == slot.length && len + 64 == (uint64_t)end)
        restore(data, len);
}

static bool same_title(const char *path)
{
    const char *stem = strrchr(game.path, '/') + 1;
    const char *file = strrchr(path, '/') + 1;
    size_t len = strlen(stem) - 4;
    if (strncmp(file, stem, len))
        return false;
    file += len;
    if (*file == '_') {
        size_t digits = strspn(++file, "0123456789");
        if (!digits)
            return false;
        file += digits;
    }
    return !strcmp(file, ".dss");
}

FILE *fopen(const char *path, const char *mode)
{
    FILE *(*next)(const char *, const char *) = dlsym(RTLD_NEXT, "fopen");
    FILE *file;
    struct stat st;
    if (!is_save(path, "/backup", ".dsv")) {
        file = next(path, mode);
        const char *leaf = strrchr(path, '/');
        if (file && *mode == 'w' && !strcmp(leaf ? leaf + 1 : path, DRASTIC_SLOT_BESIDE))
            __atomic_store_n(&drastic_slot_open, true, __ATOMIC_RELEASE);
        if (file && game.path && !strcmp(mode, "rb") && is_save(path, "/savestates", ".dss") &&
            same_title(path) && !fstat(fileno(file), &st)) {
            memset(&slot, 0, sizeof(slot));
            slot.file = file;
            slot.length = st.st_size;
        }
        return file;
    }
    if (strcmp(mode, "rb"))
        return cart_update(path, mode);
    if (game.writing || !publish()) {
        fault();
        return NULL;
    }
    drop();
    free(game.path);
    memset(&game, 0, sizeof(game));
    slot.file = NULL;
    game.path = strdup(path);
    file = next(path, mode);
    game.reader = file;
    game.blocked = !game.path;
    if (file) {
        if (!fstat(fileno(file), &st) && S_ISREG(st.st_mode) && st.st_size <= INT32_MAX) {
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

/* A save that a cut left short or empty. Only when the file really ended there:
 * one read asked for a whole cartridge, got every byte the file has and met no
 * error. DraStic then gets what is left of the save and the rest of the chip
 * empty; the next save writes a whole one, and the short file is kept beside it.
 * Under 512 bytes nothing is left, and the game begins anew. */
static bool cut_short(void *dest, size_t size, size_t count, FILE *file)
{
    size_t want = count <= LARGEST / size ? size * count : 0;
    if (game.blocked || game.dirty || game.writing || ferror(file) || !feof(file) || want < 512 || (want & (want - 1)) ||
        want <= game.disk || ftello(file) != (off_t)game.disk)
        return false;
    unsigned char *image = malloc(want + FOOTER), end[16];
    size_t left = game.disk >= 512 ? game.disk : 0;
    int fd = original();
    bool ok = image && fd >= 0;
    if (ok) {
        memset(image, left ? 0xff : 0, want + FOOTER);
        ok = fetch(fd, image, left, 0);
    }
    if (fd >= 0)
        close(fd);
    if (!ok) {
        free(image);
        return false;
    }
    /* A whole save of a smaller size ends in DraStic's footer, which is no game data. */
    if (left >= 512 + FOOTER) {
        memcpy(end, image + left - sizeof(end), sizeof(end));
        if (!memcmp(end, "|-DESMUME SAVE-|", sizeof(end)))
            memset(image + left - FOOTER, 0xff, FOOTER);
    }
    memcpy(dest, image, want);
    free(game.image);
    game.image = image;
    game.capacity = want + FOOTER;
    game.length = want;
    game.cut = true;
    return true;
}

static size_t observed(void *dest, size_t size, size_t count, FILE *file, size_t n)
{
    if (file == slot.file && n && n == count)
        read_slot(dest, n * size);
    if (file == game.reader && size && n < count) {
        if (cut_short(dest, size, count, file))
            return count;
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
    return observed(dest, size, count, file, next(dest, size, count, file));
}

size_t __fread_chk(void *dest, size_t cap, size_t size, size_t count, FILE *file)
{
    static _Thread_local size_t (*next)(void *, size_t, size_t, size_t, FILE *);
    if (!next)
        next = dlsym(RTLD_NEXT, "__fread_chk");
    return observed(dest, size, count, file, next(dest, cap, size, count, file));
}

int fclose(FILE *file)
{
    int (*next)(FILE *) = dlsym(RTLD_NEXT, "fclose");
    bool reading = file == game.reader;
    if (file == slot.file)
        slot.file = NULL;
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
