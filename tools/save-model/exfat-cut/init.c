// SPDX-License-Identifier: GPL-2.0-or-later
/* PID 1 in User-mode Linux: one step of the save publisher on a disposable exFAT card. */
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <unistd.h>
#define DIE(x) do { if (x) { perror(#x); puts("GUEST FAIL"); fflush(stdout); reboot(RB_POWER_OFF); } } while (0)

static void put(const char *path, char fill, size_t n)
{
    static char data[1 << 17];
    memset(data, fill, n);
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    DIE(fd < 0 || write(fd, data, n) != (ssize_t)n || fsync(fd) || close(fd));
}
static void pause_host(const char *what)
{
    char c;
    printf("AT %s\n", what);
    fflush(stdout);
    while (read(0, &c, 1) == 1 && c != '\n')
        ;
}
/* The steps of bird_save_publish (tools/system/bird-save.h). */
static void publish(const char *dir, const char *name)
{
    char stage[512], target[512];
    const char *to = getenv("TO");
    snprintf(stage, sizeof(stage), "%s/.bird-save-XXXXXX", dir);
    snprintf(target, sizeof(target), "%s/%s", dir, name);
    if (to && *to) {            /* only a rename to a new name */
        snprintf(stage, sizeof(stage), "%s/%s", dir, to);
        pause_host("staged");
        int d = open(dir, O_RDONLY | O_DIRECTORY);
        DIE(d < 0 || rename(target, stage) || fsync(d) || close(d));
        pause_host("published");
        return;
    }
    int fd = mkstemp(stage);
    static char data[32768];
    memset(data, 'N', sizeof(data));
    DIE(fd < 0 || write(fd, data, sizeof(data)) != sizeof(data) || fsync(fd) || close(fd));
    pause_host("staged");
    int d = open(dir, O_RDONLY | O_DIRECTORY);
    DIE(d < 0 || rename(stage, target) || fsync(d) || close(d));
    pause_host("published");
}
static void list(const char *dir)
{
    DIR *d = opendir(dir);
    struct dirent *e;
    DIE(!d);
    while ((e = readdir(d))) {
        char path[1024], data[65536];
        struct stat st;
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, ".."))
            continue;
        snprintf(path, sizeof(path), "%s/%s", dir, e->d_name);
        int fd = open(path, O_RDONLY);
        ssize_t n = fd < 0 ? -1 : read(fd, data, sizeof(data));
        char first = n > 0 ? data[0] : '-';
        for (ssize_t i = 1; i < n; i++)
            if (data[i] != first)
                first = '?';
        printf("FILE %zd %c %s\n", n, first, e->d_name);
        if (fd >= 0)
            close(fd);
    }
    closedir(d);
}
int main(int argc, char **argv)
{
    const char *mode = getenv("MODE"), *name = getenv("NAME"), *before = getenv("BEFORE");
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
    DIE(mount("/dev/ubda", "/mnt", "exfat", !strcmp(mode, "list") ? MS_RDONLY : 0, ""));
    char path[512];
    if (!strcmp(mode, "make")) {
        DIE(mkdir("/mnt/game", 0755));
        /* Other files of this folder, made before the one that is replaced. */
        for (int i = 0; i < atoi(before); i++) {
            snprintf(path, sizeof(path), "/mnt/game/%s.state%d", name, i + 1);
            put(path, 'x', 512);
        }
        snprintf(path, sizeof(path), "/mnt/game/%s", name);
        put(path, 'O', 32768);
        sync();
    } else if (!strcmp(mode, "publish")) {
        publish("/mnt/game", name);
    } else {
        list("/mnt/game");
    }
    DIE(umount("/mnt"));
    puts("GUEST DONE");
    fflush(stdout);
    reboot(RB_POWER_OFF);
    return 0;
}
