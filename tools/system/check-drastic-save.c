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

#define SAVE "./backup/Pair.dsv"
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
    errno = ENOSPC;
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

int main(void)
{
    assert(!mkdir("backup", 0700) && !mkdir("savestates", 0700));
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
    assert(!update(512, 23));
    memset(data + 512, 23, 512);
    assert(verify() != first);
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
    reset();
    /* Don't write a stale session over a replacement or a short file. */
    data[0] = 99;
    seed("replaced", data, sizeof(data));
    assert(!__real_rename("replaced", SAVE));
    assert(update(0, 22));
    verify();
    seed(SAVE, data, 1024);
    f = fopen(SAVE, "rb");
    assert(f && !fread(got, CART, 1, f) && !fclose(f));
    assert(update(0, 22));
    struct stat st;
    assert(!stat(SAVE, &st) && st.st_size == 1024);
    assert(!unlink(SAVE) && !symlink("custom.dsv", SAVE));
    seed("./backup/custom.dsv", data, TOTAL);
    load();
    assert(!update(0, 121));
    memset(data, 121, 512);
    verify();
    assert(!lstat(SAVE, &st) && S_ISLNK(st.st_mode));
    puts("PASS DraStic partial writes, failed close, retry, links and interruption");
    return 0;
}
