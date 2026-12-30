/* Exercise the real arm64 stdio adapter with a synthetic cartridge and
 * slot-shaped buffers. Run only in an empty temporary working directory. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <zlib.h>

#define SAVE "./backup/Pair.dsv"
#define SLOT "./savestates/Pair_0.dss"
enum { CART = 256 * 1024, FOOT = 122, TOTAL = CART + FOOT };
static unsigned char data[TOTAL], got[TOTAL];
static int stop, calls, fault;
extern bool drastic_save_failed;

ssize_t __real_write(int, const void *, size_t);
int __real_fsync(int);
int __real_close(int);
int __real_rename(const char *, const char *);

static bool change(void)
{
    if (++calls == stop)
        _exit(77);
    errno = EIO;    /* a full card may give the room that is held (bird-save.h) */
    return fault == calls;
}

ssize_t __wrap_write(int fd, const void *src, size_t n)
{
    if (change())
        return -1;
    if (fault && calls == 1 && n > 100)
        n = 100;
    return __real_write(fd, src, n);
}

int __wrap_fsync(int fd)
{
    return change() ? -1 : __real_fsync(fd);
}

int __wrap_close(int fd)
{
    int rc = __real_close(fd);
    return calls && change() ? -1 : rc;
}

int __wrap_rename(const char *from, const char *to)
{
    return change() ? -1 : __real_rename(from, to);
}

static void reset(void)
{
    stop = calls = fault = 0;
}

static void seed(const char *name, const void *buf, size_t len)
{
    int fd = open(name, O_CREAT | O_TRUNC | O_WRONLY, 0600);
    assert(fd >= 0 && __real_write(fd, buf, len) == (ssize_t)len && !__real_close(fd));
}

static ino_t verify(void)
{
    struct stat st;
    int fd = open(SAVE, O_RDONLY);
    assert(fd >= 0 && !fstat(fd, &st) && st.st_size == TOTAL);
    assert(read(fd, got, TOTAL) == TOTAL && !__real_close(fd));
    assert(!memcmp(got, data, TOTAL));
    return st.st_ino;
}

static void load(void)
{
    FILE *f = fopen(SAVE, "rb");
    assert(f && fread(got, CART, 1, f) == 1 && !fclose(f));
    assert(!memcmp(got, data, CART));
}

static int update(size_t pos, int byte)
{
    unsigned char block[512];
    memset(block, byte, sizeof(block));
    FILE *f = fopen(SAVE, "rb+");
    assert(f && !fseek(f, pos, SEEK_SET));
    size_t n = fwrite(block, 512, 1, f);
    int rc = fclose(f);
    return rc || n != 1;
}

static void put32(void *p, uint32_t value) { memcpy(p, &value, 4); }

static void slot(int flags, bool preview, int byte, bool short_body)
{
    unsigned char head[64] = "DraStic-SaveState---------------";
    unsigned char prefix[68];
    size_t start = flags & 2 ? 196608 : 0;
    size_t len = start + 5362313 + ((flags & 16) ? 13 + CART : 0) - short_body;
    uLongf cap = compressBound(len), out = preview ? start : len;
    unsigned char *body = calloc(1, len), *blob = malloc(cap + 68), *tmp = malloc(len);
    assert(body && blob && tmp);
    put32(head + 32, 14);
    put32(head + 36, flags);
    put32(head + 56, 0x02050202);
    if (flags & 16) {
        put32(body + start + 4, CART - 1);
        memset(body + start + 13, byte, CART);
    }
    memcpy(blob, head, sizeof(head));
    if (flags & 1) {
        assert(compress(blob + 68, &cap, body, len) == Z_OK);
        put32(blob + 64, cap);
        seed(SLOT, blob, cap + 68);
    } else {
        memcpy(blob + 64, body, len);
        seed(SLOT, blob, len + 64);
    }
    FILE *f = fopen(SLOT, "rb");
    assert(f && fread(prefix, 64, 1, f) == 1);
    if (flags & 1) {
        assert(fread(prefix + 64, 4, 1, f) == 1 && fread(blob, cap, 1, f) == 1);
        assert(uncompress(tmp, &out, blob, cap) == (preview ? Z_BUF_ERROR : Z_OK));
    } else
        assert(fread(tmp, out, 1, f) == 1);
    assert(!fclose(f) && !memcmp(tmp, body, out));
    free(body);
    free(blob);
    free(tmp);
}

/* The card refuses the last save and DraStic ends. The bytes are still in RAM,
 * and gone from there once a later write succeeds. */
#define CLAIM "run/unsaved-00000000000000000000000000000001"
static void refused(size_t pos, int byte, bool refuse)
{
    reset();
    fault = refuse;
    assert(update(pos, byte) == refuse && drastic_save_failed == refuse);
    assert(!access(CLAIM, F_OK) == refuse);
    reset();
}

static void kept(void)
{
    char path[4096] = "", want[4096];
    assert(!mkdir("run", 0700) && !setenv("INVOCATION_ID", strrchr(CLAIM, '-') + 1, 1) && realpath(SAVE, want));
    for (int first = 0; first < 2; first++) {
        pid_t child = fork();
        int status, fd;
        assert(child >= 0);
        if (!child && !first) {
            refused(0, 101, true);
            refused(512, 102, false);
            refused(1024, 103, true);
            refused(1536, 104, true);
            _exit(0);
        }
        if (!child) {       /* no file yet */
            assert(!unlink(SAVE) && !fopen(SAVE, "rb") && !fopen(SAVE, "rb+"));
            FILE *f = fopen(SAVE, "wb");
            assert(f && !fclose(f) && (f = fopen(SAVE, "rb+")));
            fault = 1;
            assert(fwrite(data, TOTAL, 1, f) == 1 && fclose(f) && drastic_save_failed && access(SAVE, F_OK));
            _exit(0);
        }
        assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && !WEXITSTATUS(status));
        for (int i = 0; !first && i < 4; i++) {
            if (i == 2)
                verify();   /* the card has what it took */
            memset(data + 512 * i, 101 + i, 512);
        }
        assert((fd = open(CLAIM "/0.data", O_RDONLY)) >= 0 && read(fd, got, TOTAL) == TOTAL && !__real_close(fd));
        assert(!memcmp(got, data, TOTAL));
        assert((fd = open(CLAIM "/0.path", O_RDONLY)) >= 0 && read(fd, path, sizeof(path) - 1) > 0 && !__real_close(fd));
        assert(!strcmp(path, want) && !unlink(CLAIM "/0.data") && !unlink(CLAIM "/0.path") && !rmdir(CLAIM));
    }
    assert(!unsetenv("INVOCATION_ID"));
    seed(SAVE, data, TOTAL);
    load();
}

/* A cut save has not the end that DraStic writes: it stays beside the new one. */
static void cut_save(void)
{
    reset();
    unlink(SAVE);
    unlink(SAVE ".damaged");
    memset(data, 0, sizeof(data));
    memset(data, 7, 4096);
    seed(SAVE, data, TOTAL);
    FILE *f = fopen(SAVE, "rb"); /* DraStic reads it at the start */
    assert(f && fread(got, CART, 1, f) == 1 && !fclose(f));
    assert(!update(0, 9) && !drastic_save_failed);
    memset(data, 9, 512);
    verify();
    int fd = open(SAVE ".damaged", O_RDONLY);
    assert(fd >= 0 && read(fd, got, TOTAL) == TOTAL && !__real_close(fd));
    memset(data, 7, 512);
    assert(!memcmp(got, data, TOTAL));

    /* Cut again: the first copy is not replaced, and the second one stays too. */
    static unsigned char first[TOTAL];
    memcpy(first, data, TOTAL);
    reset();
    memset(data, 0, sizeof(data));
    memset(data, 5, 4096);
    seed(SAVE, data, TOTAL);
    f = fopen(SAVE, "rb");
    assert(f && fread(got, CART, 1, f) == 1 && !fclose(f));
    assert(!update(0, 9) && !drastic_save_failed);
    fd = open(SAVE ".damaged", O_RDONLY);
    assert(fd >= 0 && read(fd, got, TOTAL) == TOTAL && !__real_close(fd));
    assert(!memcmp(got, first, TOTAL));
    fd = open(SAVE ".damaged2", O_RDONLY);
    assert(fd >= 0 && read(fd, got, TOTAL) == TOTAL && !__real_close(fd));
    assert(!memcmp(got, data, TOTAL) && !unlink(SAVE ".damaged2"));
}

/* A cut left the file short: DraStic gets what is left and the rest of the
 * cartridge empty, can save, and the short file stays beside the new one. */
static void short_start(void)
{
    reset();
    unlink(SAVE);
    unlink(SAVE ".damaged");
    memset(data, 7, sizeof(data));
    seed(SAVE, data, 600);
    memset(got, 0, CART);
    FILE *f = fopen(SAVE, "rb");
    assert(f && fread(got, CART, 1, f) == 1 && !fclose(f));
    assert(got[599] == 7 && got[600] == 0xff && got[CART - 1] == 0xff);
}

static void short_kept(void)
{
    struct stat st;
    assert(!stat(SAVE ".damaged", &st) && st.st_size == 600 && !unlink(SAVE ".damaged"));
}

static void short_save(void)
{
    short_start();
    assert(!update(0, 9) && !drastic_save_failed);
    short_kept();

    /* A loaded state brings the whole save with it, not only what is written next. */
    short_start();
    slot(63, false, 19, false);
    memset(data, 19, CART);
    memset(data, 9, 512);
    memset(data + CART, 7, FOOT);
    memcpy(data + TOTAL - 16, "|-DESMUME SAVE-|", 16);
    FILE *f = fopen(SAVE, "rb+");
    assert(f && fwrite(data, 512, 1, f) == 1 && !fseek(f, CART, SEEK_SET));
    assert(fwrite(data + CART, FOOT, 1, f) == 1 && !fclose(f) && !drastic_save_failed);
    verify();
    short_kept();
}

/* The card fails while DraStic reads the save: every later save is refused and
 * the file stays as it was, whether it is whole or short. A folder in the
 * file's place under the open stream makes the read fail with an I/O error. */
static void read_error(size_t length)
{
    pid_t child = fork();
    int status;
    assert(child >= 0);
    if (!child) {
        reset();
        unlink(SAVE ".damaged");
        memset(data, 7, sizeof(data));
        seed(SAVE, data, length);
        FILE *f = fopen(SAVE, "rb");
        int folder = open(".", O_RDONLY | O_DIRECTORY);
        assert(f && folder >= 0 && dup2(folder, fileno(f)) >= 0);
        assert(!fread(got, CART, 1, f) && ferror(f) && drastic_save_failed);
        /* Refused while DraStic still has the reader open, too. */
        assert(update(0, 9));
        fclose(f);
        assert(update(0, 9));
        struct stat st;
        assert(!stat(SAVE, &st) && st.st_size == (off_t)length);
        assert((folder = open(SAVE, O_RDONLY)) >= 0 && read(folder, got, TOTAL) == (ssize_t)length && !__real_close(folder));
        assert(!memcmp(got, data, length) && access(SAVE ".damaged", F_OK));
        _exit(0);
    }
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && !WEXITSTATUS(status));
}

int main(void)
{
    assert(!mkdir("backup", 0700) && !mkdir("savestates", 0700));
    short_save();
    read_error(TOTAL);
    read_error(600);
    cut_save();
    assert(!unlink(SAVE) && !unlink(SAVE ".damaged"));
    memset(data, 42, CART);
    memcpy(data + TOTAL - 16, "|-DESMUME SAVE-|", 16);
    assert(!fopen(SAVE, "rb") && !fopen(SAVE, "rb+"));
    FILE *f = fopen(SAVE, "wb");
    assert(f && !fclose(f) && access(SAVE, F_OK));
    f = fopen(SAVE, "rb+");
    assert(f);
    for (int i = 0; i < CART; i += 512) {
        assert(!fseek(f, i, SEEK_SET));
        assert(fwrite(data + i, 512, 1, f) == 1);
    }
    assert(fwrite(data + CART, FOOT, 1, f) == 1 && !fclose(f));
    ino_t first = verify();
    load();
    reset();
    assert(!update(0, 42) && verify() == first && !calls);
    for (int flags = 60; flags <= 63; flags++) {
        slot(flags, false, 17, false);
        slot(63, true, 11, false);
        slot(63, false, 19, true);
        assert(!update(0, 17) && verify() == first);
        f = fopen(SAVE, "rb+");
        assert(f && !fseek(f, CART, SEEK_SET));
        assert(fwrite(data, FOOT, 1, f) == 1 && !fclose(f) && verify() == first);
    }
    assert(!update(512, 23));
    memset(data, 17, CART);
    memset(data + 512, 23, 512);
    assert(verify() != first);
    reset();
    slot(63, false, 33, false);
    slot(47, false, 0, false);
    assert(!update(0, 33) && verify() && !calls);
    assert(!update(0, 34));
    memset(data, 33, CART);
    memset(data, 34, 512);
    verify();
    assert(!drastic_save_failed);

    /* Each child leaves the original available until rename. A failed
     * publication must retain the unwritten page for the next attempt. */
    for (int i = 1; i <= 4; i++) {
        reset();
        pid_t child = fork();
        assert(child >= 0);
        if (!child) {
            stop = i;
            update(0, 51);
            _exit(2);
        }
        int status;
        assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 77);
        verify();
    }
    for (int i = 1; i <= 5; i++) {
        reset();
        fault = i;
        assert(update(0, 60 + i) && drastic_save_failed);
        verify();
        reset();
        assert(!update(1024, 70 + i));
        assert(!drastic_save_failed);
        memset(data, 60 + i, 512);
        memset(data + 1024, 70 + i, 512);
        verify();
    }
    /* Sync and close of the directory follow the successful rename. */
    for (int i = 6; i <= 7; i++) {
        reset();
        fault = i;
        assert(update(0, 80 + i) && drastic_save_failed);
        memset(data, 80 + i, 512);
        verify();
        reset();
        assert(!update(1024, 90 + i) && !drastic_save_failed);
        memset(data + 1024, 90 + i, 512);
        verify();
    }
    reset();
    kept();
    /* Don't write a stale session over a replacement or a short file. */
    data[0] = 99;
    seed("replaced", data, sizeof(data));
    assert(!__real_rename("replaced", SAVE));
    assert(update(0, 22));
    verify();
    /* A file that really ends early is another matter: it is read whole, can
     * be saved, and stays beside the new one. */
    unlink(SAVE ".damaged");
    seed(SAVE, data, 1024);
    f = fopen(SAVE, "rb");
    assert(f && fread(got, CART, 1, f) == 1 && !fclose(f));
    assert(!update(0, 22));
    struct stat st;
    assert(!stat(SAVE, &st) && st.st_size == CART);
    assert(!stat(SAVE ".damaged", &st) && st.st_size == 1024 && !unlink(SAVE ".damaged"));
    assert(!unlink(SAVE) && !symlink("custom.dsv", SAVE));
    seed("./backup/custom.dsv", data, TOTAL);
    load();
    assert(!update(0, 121));
    memset(data, 121, 512);
    verify();
    assert(!lstat(SAVE, &st) && S_ISLNK(st.st_mode));
    puts("PASS DraStic slots, previews, partial writes, failed close, retry, links and interruption");
    return 0;
}
