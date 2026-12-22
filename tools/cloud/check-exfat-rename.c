/* PID 1 of check-exfat-rename.sh: publish a file the way birdOS saves, then stop.
 *
 * Writes FROM, syncs it, renames it to TO, syncs the directory, and waits to be
 * killed. With OLD=1, TO exists already. The kernel puts all three in the
 * environment from its command line. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

static void put(const char *name, const char *text) {
    int fd = open(name, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0 || write(fd, text, strlen(text)) != (ssize_t)strlen(text) || fsync(fd) || close(fd))
        puts("FAIL write");
}

int main(void) {
    const char *from = getenv("FROM"), *to = getenv("TO");
    char text[8] = "";
    int fd;
    if (!from || !to || mount("tmp", "/tmp", "tmpfs", 0, 0) || mkdir("/tmp/card", 0755) ||
        mount("/dev/ubdb", "/tmp/card", "exfat", 0, 0) || chdir("/tmp/card"))
        puts("FAIL setup");
    else {
        if (getenv("OLD")) {
            put(to, "old");
            sync();
        }
        put(from, "new");
        if (rename(from, to) || (fd = open(".", O_RDONLY | O_DIRECTORY)) < 0 || fsync(fd))
            puts("FAIL publish");
        else if ((fd = open(to, O_RDONLY)) < 0 || read(fd, text, 7) != 3 || strcmp(text, "new"))
            puts("FAIL read");
        else
            puts("READY");
    }
    fflush(stdout);
    for (;;)
        pause();
}
