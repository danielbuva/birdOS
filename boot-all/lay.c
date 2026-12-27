/* SPDX-License-Identifier: GPL-2.0-or-later */
/* For a start from memory only: lays changed files over SYSTEM and the release, and starts watchers.
 * /init runs it as `lay /sysroot` just before it hands over. Everything stays in memory, a restart undoes it.
 *
 *   /lab/list   "NUMBER PATH" a line: /lab/NUMBER goes over /PATH. With "-" for PATH it only lies in /run/lab
 *   /lab/start  "OUT PROGRAM ARG..." a line: started from /run/lab, its output in /run/lab/OUT. A PROGRAM with a / is SYSTEM's
 *
 *   aarch64-linux-gnu-gcc -Os -static -nostdlib -include .../tools/include/nolibc/nolibc.h lay.c -o lay */
static char list[4096], piece[65536];

static int copy(const char *from, const char *to)
{
    int in = open(from, O_RDONLY), out = open(to, O_WRONLY | O_CREAT, 0755), bad = in < 0 || out < 0;
    for (ssize_t n; !bad && (n = read(in, piece, sizeof piece));)
        bad = n < 0 || write(out, piece, n) != n;
    if (in >= 0) close(in);
    if (out >= 0) close(out);
    return bad;
}

static void tell(const char *what, int good, int all)
{
    int fd = open("/sysroot/dev/kmsg", O_WRONLY);
    char line[96];
    int n = snprintf(line, sizeof line, "lab: %s %d of %d\n", what, good, all);
    if (fd >= 0) { write(fd, line, n); close(fd); }
}

static char *text(const char *path)
{
    int fd = open(path, O_RDONLY);
    ssize_t n = fd < 0 ? 0 : read(fd, list, sizeof list - 1);
    if (fd >= 0) close(fd);
    list[n > 0 ? n : 0] = 0;
    return list;
}

int main(int argc, char **argv)
{
    char from[64], kept[64], over[512], *line, *next, *word[24];
    int all = 0, good = 0;
    if (argc != 2 || strcmp(argv[1], "/sysroot") || mkdir("/sysroot/run/lab", 0755) ||
        mount("lab", "/sysroot/run/lab", "tmpfs", MS_NOSUID | MS_NODEV, "size=32m"))
        return 1;
    for (line = text("/lab/list"); *line; line = next) {
        if ((next = strchr(line, '\n'))) *next++ = 0; else next = line + strlen(line);
        char *path = strchr(line, ' ');
        if (!path) continue;
        *path++ = 0, all++;
        snprintf(from, sizeof from, "/lab/%s", line), snprintf(kept, sizeof kept, "/sysroot/run/lab/%s", line);
        snprintf(over, sizeof over, "/sysroot/%s", path);
        good += !copy(from, kept) && (!strcmp(path, "-") || !mount(kept, over, NULL, MS_BIND, NULL));
    }
    tell("laid", good, all);
    all = good = 0;
    for (line = text("/lab/start"); *line; line = next, all++) {
        int n = 0;
        if ((next = strchr(line, '\n'))) *next++ = 0; else next = line + strlen(line);
        for (char *at = line; at && *at && n < 23;) {
            word[n++] = at;
            if ((at = strchr(at, ' '))) *at++ = 0;
        }
        word[n] = NULL;
        if (n < 2) continue;
        snprintf(from, sizeof from, "/lab/%s", word[1]), snprintf(kept, sizeof kept, "/sysroot/run/lab/%s", word[1]);
        if (*word[1] != '/' && copy(from, kept)) continue;
        good++;
        if (fork()) continue;
        /* The new root is a mount that moves to / in a moment. From inside it that makes no difference. */
        if (chroot("/sysroot") || chdir("/run/lab")) _exit(1);
        snprintf(over, sizeof over, "/run/lab/%s", word[0]);
        int out = open(over, O_WRONLY | O_CREAT | O_TRUNC, 0644);
        dup2(open("/dev/null", O_RDONLY), 0), dup2(out, 1), dup2(out, 2), setsid();
        execve(word[1], word + 1, (char *[]){ NULL });
        _exit(1);
    }
    if (all) tell("started", good, all);
    return 0;
}
