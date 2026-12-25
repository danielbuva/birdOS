/* The guest of check-exfat-replace.py: replaces saves the way bird-save.h does. */
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <unistd.h>

#define NAME "Pocket Adventure (World).srm"
#define SIZE 40000 /* Two clusters. */
static char body[SIZE], got[SIZE + 1];

static void end(const char *why)
{
    if (why)
        printf("BIRD_FAIL %s\n", why);
    fflush(stdout);
    if (!why)
        sync();
    reboot(RB_POWER_OFF);
    for (;;)
        pause();
}

static void fill(int version)
{
    for (int i = 0; i < SIZE; i++)
        body[i] = (char)('A' + version);
}

static void put(int dir, const char *name)
{
    int fd = openat(dir, name, O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (fd < 0 || write(fd, body, SIZE) != SIZE || fsync(fd) || close(fd))
        end("write");
}

static void replace(int dir, int version)
{
    char name[] = NAME ".bird-save-aBcDe0";
    name[sizeof name - 2] += version;  /* A cut can leave one. */
    fill(version);
    put(dir, name);
    if (renameat(dir, name, dir, NAME) || fsync(dir))
        end("replace");
}

/* What other programs do: empty the file, write it again. */
static void rewrite(int dir, int version)
{
    fill(version);
    int fd = openat(dir, "Settings.ini", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0 || write(fd, body, SIZE) != SIZE || fsync(fd) || close(fd))
        end("rewrite");
}

/* A game deleted just before the next save. Each one is there once. */
#define MANY 100  /* More of them at once than the driver remembers. */
static const char *old(int version)
{
    static char name[24];
    snprintf(name, sizeof name, "Deleted %d.gba", version);
    return name;
}

static int version(int dir)
{
    int fd = openat(dir, NAME, O_RDONLY);
    ssize_t n = fd < 0 ? -1 : read(fd, got, sizeof got);
    if (fd >= 0)
        close(fd);
    fill(n > 0 ? got[0] - 'A' : 0);
    return n == SIZE && !memcmp(got, body, SIZE) ? got[0] - 'A' : -1;
}

/* Everything else a rename over a file can be. again: after a new mount. */
static void others(int again)
{
    static const struct { const char *from, *to, *old; int size, sync; } cases[] = {
        { "one/new", "one/Save", "one/Save", SIZE, 1 }, { "one/new", "two/Save", "two/Save", SIZE, 1 },
        { "one/not synced", "one/Other", "one/Other", SIZE, 0 }, { "two/not synced", "one/Third", "one/Third", SIZE, 0 },
        { "one/empty", "one/Was not empty", "one/Was not empty", 0, 1 },
        { "one/a much longer name than the one it takes", "one/s", "one/s", SIZE, 1 },
        { "one/s2", "one/a much longer name than the one it had", "one/a much longer name than the one it had", SIZE, 1 },
        { "one/case", "one/CAPITALS.srm", "one/capitals.srm", SIZE, 1 },
    };
    if (chdir("/card") || (!again && (mkdir("one", 0755) || mkdir("two", 0755))))
        end("others");
    for (unsigned i = 0; i < sizeof cases / sizeof *cases; i++) {
        struct stat st;
        if (!again) {
            fill(1);
            put(AT_FDCWD, cases[i].old);
            int old = open(cases[i].old, O_RDONLY);
            fill(2);
            int fd = open(cases[i].from, O_WRONLY | O_CREAT | O_EXCL, 0644);
            if (write(fd, body, cases[i].size) != cases[i].size || (cases[i].sync && fsync(fd)) || close(fd) ||
                rename(cases[i].from, cases[i].to) || !access(cases[i].from, F_OK))
                end("other rename");
            fill(1);
            if (read(old, got, sizeof got) != SIZE || memcmp(got, body, SIZE) || close(old))
                end("the replaced file is still open");
        }
        fill(2);
        int fd = open(cases[i].to, O_RDONLY);
        if (fd < 0 || fstat(fd, &st) || st.st_size != cases[i].size || read(fd, got, sizeof got) != cases[i].size ||
            memcmp(got, body, cases[i].size) || close(fd))
            end(cases[i].from);
    }
    if (chdir("/"))
        end("root");
}

static void card(int on)
{
    if (on ? mount("/dev/vda", "/card", "exfat", MS_NOATIME, NULL) : umount("/card"))
        end(on ? "mount" : "umount");
}

int main(int argc, char **argv)
{
    char line[512] = "", path[64];
    int folders = 0, first = 0, last = 0;
    (void)argc, (void)argv;
    mkdir("/dev", 0755), mkdir("/proc", 0755), mkdir("/card", 0755);
    mount("dev", "/dev", "devtmpfs", 0, NULL);
    mount("proc", "/proc", "proc", 0, NULL);
    int fd = open("/dev/console", O_RDWR);
    dup2(fd, 0), dup2(fd, 1), dup2(fd, 2);
    fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, line, sizeof line - 1) < 0 || !strstr(line, "bird=") ||
        sscanf(strstr(line, "bird="), "bird=%d,%d,%d", &folders, &first, &last) != 3)
        end("arguments");
    for (int i = 0; i < 100 && access("/dev/vda", F_OK); i++)
        usleep(50000);
    card(1);
    for (int n = 0; n < folders; n++) {
        snprintf(path, sizeof path, "/card/%d", n);
        if (!first)  /* A new card. Half of the folders have a hole before the save. */
            mkdir(path, 0755);
        int dir = open(path, O_RDONLY | O_DIRECTORY);
        if (dir < 0)
            end("folder");
        if (!first) {
            char name[64];
            for (int i = 0; i < 6 + n / 2; i++) {
                snprintf(name, sizeof name, i & 1 ? "A longer state's name number %d.state" : "%d.st", i);
                fill(0);
                if (i == 6 + n / 2 - 1)
                    replace(dir, 0);
                else
                    put(dir, name);
            }
            rewrite(dir, 0);
            for (int v = 1; v < 6; v++) {
                fill(20 + v);
                put(dir, old(v));
            }
            for (int i = 0; n == folders - 1 && i < MANY; i++)
                put(dir, old(100 + i));
            for (int i = 1; n & 1 && i < 4; i++) {
                snprintf(name, sizeof name, i & 1 ? "A longer state's name number %d.state" : "%d.st", i);
                unlinkat(dir, name, 0);
            }
            fsync(dir);
        }
        for (int v = first; first && v <= last; v++) {
            for (int i = 0; n == folders - 1 && v == 1 && i < MANY; i++)
                if (unlinkat(dir, old(100 + i), 0))
                    end("delete many");
            if (unlinkat(dir, old(v), 0))
                end("delete");
            replace(dir, v);
            rewrite(dir, v);
        }
        close(dir);
    }
    if (first == 6)
        others(0);
    sync();
    card(0);
    card(1);
    if (first == 6)
        others(1);
    for (int n = 0; n < folders; n++) {
        snprintf(path, sizeof path, "/card/%d", n);
        int dir = open(path, O_RDONLY | O_DIRECTORY);
        printf("FOLDER %d VERSION %d\n", n, version(dir));
        close(dir);
    }
    card(0);
    end(NULL);
}
