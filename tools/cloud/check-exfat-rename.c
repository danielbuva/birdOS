/* PID 1 of check-exfat-rename.sh. All operations are on the disposable
 * guest card; emit one terminal result, then wait for the harness. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef BIRD_NORMAL_GUEST
#include <linux/magic.h>
#include <sys/vfs.h>
#endif

static _Noreturn void terminal(const char *failure)
{
    if (failure)
        printf("BIRD_EXFAT_FAIL %s\n", failure);
    else
        puts("BIRD_EXFAT_READY");
    fflush(stdout);
#ifdef BIRD_NORMAL_GUEST
    exit(failure ? 1 : 0);
#else
    for (;;)
        pause();
#endif
}

static void check(int ok, const char *operation)
{
    if (!ok)
        terminal(operation);
}

static void put(const char *name, const char *text)
{
    int fd = open(name, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    check(fd >= 0, "open for write");
    size_t rest = strlen(text);
    while (rest) {
        ssize_t n = write(fd, text, rest);
        if (n < 0 && errno == EINTR)
            continue;
        check(n > 0, "write");
        text += n;
        rest -= (size_t)n;
    }
    check(fsync(fd) == 0, "file sync");
    check(close(fd) == 0, "close writer");
}

static void expect(const char *name, const char *text)
{
    int fd = open(name, O_RDONLY);
    char bytes[64];
    size_t total = 0, length = strlen(text);
    check(fd >= 0, "open for read");
    check(length < sizeof(bytes), "fixture length");
    while (total < sizeof(bytes)) {
        ssize_t n = read(fd, bytes + total, sizeof(bytes) - total);
        if (n < 0 && errno == EINTR)
            continue;
        check(n >= 0, "read");
        if (!n)
            break;
        total += (size_t)n;
    }
    check(close(fd) == 0, "close reader");
    check(total == length && memcmp(bytes, text, length) == 0, "content");
}

static void absent(const char *name)
{
    struct stat st;
    check(lstat(name, &st) == -1 && errno == ENOENT, "expected absent");
}

static void sync_dir(const char *name)
{
    int fd = open(name, O_RDONLY | O_DIRECTORY);
    check(fd >= 0, "open directory");
    check(fsync(fd) == 0, "directory sync");
    check(close(fd) == 0, "close directory");
}

static void ordinary_operations(void)
{
    const char *moved = "archive/caf\xc3\xa9.txt";
    char name[64], text[24];
    put("keep.txt", "unrelated");
    check(mkdir("library", 0755) == 0, "create library");
    check(mkdir("archive", 0755) == 0, "create archive");
    sync_dir(".");
    put("library/first.txt", "committed");
    sync_dir("library");
    expect("library/first.txt", "committed");
    check(rename("library/first.txt", "library/renamed.txt") == 0, "rename");
    sync_dir("library");
    absent("library/first.txt");
    expect("library/renamed.txt", "committed");
    check(rename("library/renamed.txt", moved) == 0, "move");
    sync_dir("library");
    sync_dir("archive");
    absent("library/renamed.txt");
    expect(moved, "committed");

    /* Ordinary directory entries with distinct content. */
    for (unsigned i = 0; i < 24; i++) {
        snprintf(name, sizeof(name), "library/item-%u.txt", i);
        snprintf(text, sizeof(text), "item-%u", i);
        put(name, text);
    }
    sync_dir("library");
    for (unsigned i = 0; i < 24; i++) {
        snprintf(name, sizeof(name), "library/item-%u.txt", i);
        snprintf(text, sizeof(text), "item-%u", i);
        expect(name, text);
    }
    check(unlink("library/item-0.txt") == 0, "delete");
    sync_dir("library");
    absent("library/item-0.txt");
    expect("library/item-1.txt", "item-1");
    expect("keep.txt", "unrelated");
    expect(moved, "committed");
}

static void ordinary_full_space(void)
{
    /* This case uses a fresh 64 MiB guest card. A larger bound ensures a
     * failed space check cannot turn into an unbounded write. Only this
     * filler may encounter ENOSPC; existing committed files are read-only. */
    static const char block[64 * 1024];
    int fd = open("filler", O_CREAT | O_EXCL | O_WRONLY, 0644);
    int full = 0;
    size_t total = 0;
    check(fd >= 0, "open filler");
    while (total < 80 * 1024 * 1024) {
        ssize_t n = write(fd, block, sizeof(block));
        if (n < 0 && errno == EINTR)
            continue;
        if (n < 0 && errno == ENOSPC) {
            full = 1;
            break;
        }
        check(n > 0, "fill space");
        total += (size_t)n;
    }
    if (fsync(fd)) {
        check(errno == ENOSPC, "filler sync");
        full = 1;
    }
    if (close(fd)) {
        check(errno == ENOSPC, "close filler");
        full = 1;
    }
    check(full, "expected bounded space refusal");
    expect("keep.txt", "unrelated");
    expect("archive/caf\xc3\xa9.txt", "committed");
    check(unlink("filler") == 0, "remove filler");
    sync_dir(".");
    absent("filler");
    put("retry.txt", "after free");
    sync_dir(".");
    expect("retry.txt", "after free");
    expect("keep.txt", "unrelated");
    expect("archive/caf\xc3\xa9.txt", "committed");
}

#ifdef BIRD_NORMAL_GUEST
/* The QEMU init owns the mount and the final clean unmount. This test
 * binary will only write on the explicit disposable guest filesystem. */
int main(void)
{
    struct statfs fs;
    const char *disposable = getenv("BIRD_TEST_DISPOSABLE");
    check(disposable && strcmp(disposable, "1") == 0, "not disposable");
    check(statfs("/data", &fs) == 0 &&
          (fs.f_type == EXFAT_SUPER_MAGIC || fs.f_type == MSDOS_SUPER_MAGIC),
          "unexpected filesystem");
    check(chdir("/data") == 0, "enter card");
    ordinary_operations();
    ordinary_full_space();
    terminal(NULL);
}
#else
int main(void)
{
    const char *from = getenv("FROM"), *to = getenv("TO");
    check(mount("tmp", "/tmp", "tmpfs", 0, 0) == 0, "mount tmpfs");
    check(mkdir("/tmp/card", 0755) == 0, "create mountpoint");
    check(mount("/dev/ubdb", "/tmp/card", "exfat", 0, 0) == 0, "mount card");
    check(chdir("/tmp/card") == 0, "enter card");

    if (getenv("NORMAL")) {
        ordinary_operations();
        ordinary_full_space();
        /* A conventional unmount, not a new interruption experiment. */
        check(chdir("/") == 0, "leave card");
        check(umount("/tmp/card") == 0, "unmount card");
    } else {
        check(from && to, "missing rename inputs");
        if (getenv("OLD")) {
            put(to, "old");
            sync();
        }
        put(from, "new");
        check(rename(from, to) == 0, "publish");
        sync_dir(".");
        absent(from);
        expect(to, "new");
    }
    terminal(NULL);
}
#endif
