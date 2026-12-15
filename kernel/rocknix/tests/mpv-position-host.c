/* Build the same position functions against a temporary STORAGE tree.
 * MPV's real path digest and client hooks are exercised in check-mpv.py. */
#define _GNU_SOURCE
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define BIRD_STORAGE "storage"
#define KEY "0123456789ABCDEF0123456789ABCDEF"
#define OWN "storage/.local/state/mpv/bird-positions"
#define CURRENT "storage/.local/state/mpv/watch_later/" KEY
#define OLD "storage/.config/mpv/watch_later/" KEY
static const char title[] = "/storage/media/LISTEN/one tune.wav";
static void av_md5_sum(uint8_t *digest, const uint8_t *src, size_t len)
{
    assert(len == sizeof(title)-1 && !memcmp(src, title, len));
    for (int i = 0; i < 16; i++)
        digest[i] = 1 + (i % 8) * 34;
}

static enum { OK, SHORT, SYNC, PUBLISH } failure;
static ssize_t limited_write(int fd, const void *p, size_t n)
{
    return write(fd, p, failure == SHORT ? n - 1 : n);
}
static int limited_fsync(int fd)
{
    return failure == SYNC ? -1 : fsync(fd);
}
static int limited_rename(int d, const char *from, int dest, const char *to)
{
    return failure == PUBLISH ? -1 : renameat(d, from, dest, to);
}
#ifdef __APPLE__
#define RENAME_NOREPLACE RENAME_EXCL
#define renameat2 renameatx_np
#endif
#define write limited_write
#define fsync limited_fsync
#define renameat limited_rename
#include "../stock-root/bird-position.h"
#undef write
#undef fsync
#undef renameat

static void put(const char *path, const char *text)
{
    FILE *f = fopen(path, "wx");
    assert(f && fputs(text, f) >= 0 && fclose(f) == 0);
}

static void check(const char *path, const char *expected)
{
    char data[256];
    int fd = open(path, O_RDONLY);
    assert(fd >= 0 && read(fd, data, sizeof(data)) == (ssize_t)strlen(expected));
    assert(!memcmp(data, expected, strlen(expected)));
    close(fd);
}

static struct bird_position get(double expected, int valid)
{
    struct bird_dirs dirs = bird_dirs_open();
    struct bird_position item;
    assert(bird_lookup(&dirs, &item, title, 0, false) == valid);
    assert(!strcmp(item.key, KEY));
    if (valid)
        assert(fabs(item.start - expected) < .000001);
    bird_dirs_close(&dirs);
    return item;
}

int main(void)
{
    const char *old = "# movie\nstart=33.000000\nsid=2\nmute=yes\n";
    const char *current = "# music\nstart=12.500000\naid=no\ncustom-option=yes\n";
    const char *foreign = "bird-mpv-1 12.000000 0\nfuture=42\n";
    assert(!mkdir("storage", 0700));
    for (int i = BIRD_STATE; i <= BIRD_CONFIG; ++i) {
        int fd = bird_folder(i, true);
        assert(fd >= 0);
        close(fd);
    }
    get(-1, 1);
    put(OLD, old);
    get(33, 1);
    put(CURRENT, current);
    struct bird_position item = get(12.5, 1);
    assert(access(OWN, F_OK) && errno == ENOENT);
    assert(!symlink("watch_later", OWN));
    assert(!bird_store(&item, 14.0) && !unlink(OWN));
    assert(!mkdir(OWN, 0700));
    put(OWN "/" KEY, foreign);
    assert(!bird_store(&item, 15.0));
    get(-1, 0);
    check(OWN "/" KEY, foreign);
    assert(!unlink(OWN "/" KEY));
    assert(!symlink("../watch_later/" KEY, OWN "/" KEY));
    get(-1, 0);
    assert(!bird_store(&item, 15.0) && !unlink(OWN "/" KEY));
    assert(!mkfifo(OWN "/" KEY, 0600));
    get(-1, 0);
    assert(!unlink(OWN "/" KEY));
    assert(!bird_store(&item, -1) && !bird_store(&item, INFINITY) && !bird_store(&item, NAN));
    assert(bird_store(&item, 18.125));
    assert(!bird_store(&item, 21));
    item = get(18.125, 1);
    assert(!link(OWN "/" KEY, OWN "/linked"));
    get(-1, 0);
    assert(!bird_store(&item, 20) && !unlink(OWN "/linked"));
    for (failure = SHORT; failure <= PUBLISH; ++failure) {
        assert(!bird_store(&item, 45));
        get(18.125, 1);
    }
    failure = OK;
    assert(bird_store(&item, 31.0));
    assert(!bird_store(&item, 20.0));
    item = get(31.0, 1);
    assert(bird_store(&item, 0));
    get(0, 1);
    check(CURRENT, current);
    check(OLD, old);
    DIR *d = opendir(OWN);
    struct dirent *e;
    assert(d);
    while ((e = readdir(d)))
        assert(!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..") || !strcmp(e->d_name, KEY));
    closedir(d);
    assert(bird_legacy("start=0\n") == 0);
    assert(bird_legacy("start=1\nstart=2\n") < 0);
    assert(bird_legacy("start=nan\n") < 0);
    assert(bird_legacy("start=100000000000\n") < 0);
    assert(bird_legacy("start=-1\n") < 0);
    assert(bird_legacy("start=7e3\n") < 0);
    assert(bird_legacy("start=1.00 extra\n") < 0);
    assert(bird_legacy("start=1.2.3\n") < 0);
    assert(bird_legacy("start=3.625\r\naid=no\r\n") == 3.625);
    return 0;
}
