/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Whom an exit asks, and how one sees that a game is still saving
 * (docs/RETURN_PATH.md#who-is-asked). Part of bird-scope.
 *
 * A port is a script around its game, and nine of ten send the game's output
 * through tee. With TERM to all of them at once the game's next line has no
 * reader any more, and that ends it in the middle of its save. In a hundred ports the
 * game also draws to a display program of its own (weston), which would be gone.
 * What the script does after the game never runs either: a few copy the save back to
 * the port's folder, one in five takes down files it had mounted. So only the game
 * is asked, and the rest ends by itself afterward, as when one leaves by the game's
 * own menu. The port says which program is the game: gptokeyb is started with its
 * name, to end it on Select + Start. */

static ssize_t proc_text(int pid, const char *file, char *text, size_t n)
{
    char path[32];
    snprintf(path, sizeof(path), "/proc/%d/%s", pid, file);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t got = fd < 0 ? -1 : read(fd, text, n - 1);
    if (fd >= 0)
        close(fd);
    text[got > 0 ? got : 0] = 0;
    return got;
}

/* The shell, what runs beside a game, and the small commands of a script.
 * coreutils and BusyBox are one program each, whatever the command. */
static bool helps(int pid)
{
    static const char *const names[] = { "bash", "sh", "dash", "busybox", "coreutils", "tee", "rsync" };
    char path[32], exe[512], *leaf;
    snprintf(path, sizeof(path), "/proc/%d/exe", pid);
    ssize_t n = readlink(path, exe, sizeof(exe) - 1);
    if (n <= 0)
        return false;
    exe[n] = 0;
    leaf = strrchr(exe, '/');
    leaf = leaf ? leaf + 1 : exe;
    for (size_t i = 0; i < sizeof(names) / sizeof(*names); i++)
        if (!strcmp(leaf, names[i]))
            return true;
    return !strncmp(leaf, "gptokeyb", 8);
}

/* The name after -1 or -sudokill in gptokeyb's own words. */
static bool named_game(int pid, char name[128])
{
    char text[1024];
    if (proc_text(pid, "comm", text, sizeof(text)) <= 0 || strncmp(text, "gptokeyb", 8))
        return false;
    ssize_t n = proc_text(pid, "cmdline", text, sizeof(text));
    bool next = false;
    for (char *c = text; c < text + n; c += strlen(c) + 1) {
        if (next && *c && *c != '-') {
            snprintf(name, 128, "%.127s", c);
            return true;
        }
        next = !strcmp(c, "-1") || !strcmp(c, "-sudokill");
    }
    return false;
}

/* pkill -f looks at the whole line in the same way. */
static bool line_has(int pid, const char *name)
{
    char text[2048];
    ssize_t n = proc_text(pid, "cmdline", text, sizeof(text));
    for (ssize_t i = 0; i + 1 < n; i++)
        if (!text[i])
            text[i] = ' ';
    return n > 0 && strstr(text, name);
}

/* When a process began, in the clock ticks of /proc. 0: it is gone. */
static unsigned long long began(int pid)
{
    char text[1024], *tail;
    unsigned long long start = 0;
    if (proc_text(pid, "stat", text, sizeof(text)) <= 0 || !(tail = strrchr(text, ')')) ||
        sscanf(tail, ") %*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %*u %*u %*d %*d "
                     "%*d %*d %*d %*d %llu", &start) != 1)
        return 0;
    return start;
}

static unsigned long long ticks_now(void)
{
    struct timespec t = {0};
    clock_gettime(CLOCK_BOOTTIME, &t);
    long hz = sysconf(_SC_CLK_TCK);
    return t.tv_sec * (unsigned long long)hz + t.tv_nsec / (1000000000 / hz);
}

enum { MEMBERS = 256 };
static int members(const char *procs, int pids[MEMBERS])
{
    FILE *f = fopen(procs, "re");
    int n = 0;
    if (!f)
        return -1;
    while (n < MEMBERS && fscanf(f, "%d", &pids[n]) == 1)
        n++;
    fclose(f);
    return n;
}

/* TERM to the game, or to all of its programs when nothing or a wrong name says which
 * one it is. Only to those that began after `after` and up to `until`, all of
 * them after 0. Says how many of them there are, or -1 without an answer. */
static int ask_game(const char *procs, unsigned long long after, unsigned long long until)
{
    int pids[MEMBERS], n = members(procs, pids), games = 0;
    char name[128] = "";
    bool game[MEMBERS];
    for (int i = 0; i < n && n > 1 && !*name; i++)
        named_game(pids[i], name);
    for (int i = 0; i < n; i++)
        games += game[i] = !helps(pids[i]) && (!*name || line_has(pids[i], name));
    if (!games && *name && !after)
        for (int i = 0; i < n; i++)
            games += game[i] = !helps(pids[i]);
    for (int i = 0; i < n; i++) {
        unsigned long long start = !game[i] ? 0 : after ? began(pids[i]) : until;
        if (start > after && start <= until)
            kill(pids[i], SIGTERM);
    }
    return n < 0 ? -1 : games;
}

static bool ask_everyone(const char *procs)
{
    int pids[MEMBERS], n = members(procs, pids);
    for (int i = 0; i < n; i++)
        kill(pids[i], SIGTERM);
    return n >= 0;
}

/* What the group has written to the card so far, without its log. A game that
 * still writes is saving and not hanging. */
static unsigned long long written(const char *procs)
{
    int pids[MEMBERS], n = members(procs, pids);
    unsigned long long all = 0, one;
    char text[512], *at;
    for (int i = 0; i < n; i++) {
        if (proc_text(pids[i], "comm", text, sizeof(text)) > 0 && !strcmp(text, "tee\n"))
            continue;
        if (proc_text(pids[i], "io", text, sizeof(text)) > 0 && (at = strstr(text, "\nwrite_bytes: ")) &&
            sscanf(at, " write_bytes: %llu", &one) == 1)
            all += one;
    }
    return all;
}
