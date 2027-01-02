/* SPDX-License-Identifier: GPL-2.0-or-later
 * QEMU only. Start the real /init and the button driver together. Set up
 * the game substitute and the observer in a child. Intercepting the shell
 * hand-off misses ordinary boots that move /run and exec PID 1 directly. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/mount.h>
#include <sys/sendfile.h>
#include <sys/stat.h>
#include <string.h>
#include <unistd.h>

static void fail(const char *why)
{
    dprintf(2, "CHECK FAIL %s: %s\n", why, strerror(errno));
    _exit(1);
}

static void wait_for(const char *name)
{
    for (int i = 0; access(name, F_OK); i++) {
        if (errno != ENOENT || i == 60000)
            fail(name);
        usleep(500);
    }
}

/* The archive disappears as PID 1 leaves it. Open the destination directory
 * once, so its move from /run to /sysroot/run also carries these files. */
static void observe(void)
{
    wait_for("/run/bird/initramfs-launcher.pid");
    if (mkdir("/run/bird/check", 0755) || chdir("/run/bird/check"))
        fail("observer folder");
    FILE *list = fopen("/check/files", "r");
    if (!list)
        fail("guest file list");
    char file[128], target[256];
    while (fscanf(list, "%127s %255s", file, target) == 2) {
        int in = open(file, O_RDONLY);
        int out = open(file + sizeof("/check/") - 1, O_CREAT | O_EXCL | O_WRONLY, 0755);
        struct stat st;
        if (in < 0 || out < 0 || fstat(in, &st))
            fail(file);
        for (off_t at = 0; at < st.st_size; )
            if (sendfile(out, in, &at, st.st_size - at) <= 0)
                fail(file);
        if (close(out) || close(in))
            fail(file);
    }
    rewind(list);
    /* Bind only after SYSTEM is present. Delivery must precede the first
     * game, including one requested before supervisor adoption. */
    wait_for("/sysroot/usr/bin/retroarch");
    while (fscanf(list, "%127s %255s", file, target) == 2) {
        if (*target != '/')
            continue;
        wait_for(target);
        if (mount(file + sizeof("/check/") - 1, target, NULL, MS_BIND, NULL))
            fail(target);
    }
    fclose(list);
    if (chroot("/sysroot") || chdir("/"))
        fail("SYSTEM");
    wait_for("/run/bird/check/report");
    execl("/usr/bin/busybox", "busybox", "sh", "/run/bird/check/report", NULL);
    fail("observer");
}

int main(int count, char **words)
{
    static char text[4096], *press[256] = { "/check/early-press", "/dev/input/event4" };
    int file = open("/check/presses", O_RDONLY), n = 2;
    long got = read(file, text, sizeof(text) - 1);
    char *at = text, *word;

    close(file);
    while (got > 0 && n < 255 && (word = strsep(&at, " \n")))
        if (*word)
            press[n++] = word;
    if (n > 2 && !fork()) {
        if (!strcmp(press[2], "frame")) {
            wait_for("/run/bird/bird-first-frame-ready");
            memmove(press + 2, press + 3, (n - 2) * sizeof(*press));
        }
        execv(press[0], press);
        _exit(1);
    }
    pid_t child = fork();
    if (child < 0)
        fail("observer fork");
    if (!child)
        observe();
    words[0] = "/init";
    execv(words[0], words);
    return count > 0;
}
