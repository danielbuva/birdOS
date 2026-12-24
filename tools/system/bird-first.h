/* The first game, for a menu that was quicker than the supervisor.
 *
 * The early menu is usable long before supervisor.sh runs: the shell, its
 * libraries and its text come from the card. A game chosen in that time used
 * to wait for all of it. bird-init starts `bird-scope first` beside the shell.
 * It waits for the early menu to end, and when that left a plain game behind,
 * it owns it exactly as `bird-scope run` does for the shell.
 *
 * Who starts the game is decided by one file name. We link our record there,
 * the shell opens the same name with O_EXCL (first_game in supervisor.sh).
 * Only one of them can succeed. The shell then waits for our process and
 * takes the result from the record. Anything unusual is left to the shell. */
#ifndef FIRST_PID
#define FIRST_PID BIRD_RUN "/initramfs-launcher.pid"
#define FIRST_LAUNCHER "/opt/bird/bird-launcher"
#define FIRST_APPS DATA "/Bird/apps/installed.tsv"
#endif
#define FIRST_CLAIM BIRD_RUN "/first-game"
#define FIRST_FRAME BIRD_RUN "/bird-first-frame-ready"
#define FIRST_ACTION BIRD_RUN "/bird-launch-action"
#define FIRST_REQUEST BIRD_RUN "/bird-launch-request"
/* After this the shell is there, and it starts a game as fast as we do. */
#define FIRST_WAIT_MS 3000

/* The early menu has ended. False when it still runs or is something else. */
static bool first_menu_left(int timeout)
{
    char text[32], path[48], exe[64];
    int used = 0, pid;
    if (load(FIRST_PID, text, sizeof(text)) <= 0 || !isdigit((unsigned char)*text) ||
        sscanf(text, "%9d%*1[\n]%n", &pid, &used) != 1 || !used || text[used] || pid < 2)
        return false;
    int fd = pidfd_open(pid, 0);
    if (fd < 0)
        return errno == ESRCH;
    /* One that ended already has no program any more. */
    snprintf(path, sizeof(path), "/proc/%d/exe", pid);
    ssize_t n = readlink(path, exe, sizeof(exe) - 1);
    exe[n > 0 ? n : 0] = 0;
    struct pollfd p = { .fd = fd, .events = POLLIN };
    bool left = (n <= 0 || !strcmp(exe, FIRST_LAUNCHER) || !strcmp(exe, FIRST_LAUNCHER " (deleted)")) &&
                poll(&p, 1, n > 0 ? timeout : 0) == 1;
    close(fd);
    return left;
}

/* Our own menu drew and then asked for a game. Another menu writes its name
 * into the marker. A port, and apps that take part in every game, need the
 * shell from the first moment. */
static bool first_plain(void)
{
    static char apps[65536];
    char text[8192];
    struct stat st;
    if (stat(FIRST_FRAME, &st) || st.st_size || load(FIRST_ACTION, text, sizeof(text)) < 0 ||
        strcmp(text, "10\n") || load(FIRST_REQUEST, text, sizeof(text)) <= 0 || *text == '3')
        return false;
    if (load(FIRST_APPS, apps, sizeof(apps)) < 0)
        return missing(FIRST_APPS);
    return !strstr(apps, "\tplay-log\n") && !strstr(apps, "\tafter-game\t");
}

/* "PID START UPTIME", and after the game its result behind that. */
static bool first_claim(char *record, size_t size)
{
    char tmp[sizeof(FIRST_CLAIM) + 12], state;
    unsigned long long start;
    struct timespec t;
    if (!start_ticks(getpid(), &state, &start) || clock_gettime(CLOCK_BOOTTIME, &t))
        return false;
    snprintf(record, size, "%d %llu %lld.%02ld", getpid(), start, (long long)t.tv_sec, t.tv_nsec / 10000000);
    snprintf(tmp, sizeof(tmp), FIRST_CLAIM ".%d", getpid());
    int fd = open(tmp, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0)
        return false;
    bool mine = dprintf(fd, "%s\n", record) > 0;
    close(fd);
    mine = mine && !link(tmp, FIRST_CLAIM);
    unlink(tmp);
    return mine;
}

static int first_game(void)
{
    char record[96], text[128];
    if (present(FIRST_CLAIM) || !first_menu_left(FIRST_WAIT_MS) || !first_plain() ||
        !first_claim(record, sizeof(record)))
        return 0;
    /* As transition_boost does. */
    int fd = open(GOVERNOR, O_WRONLY | O_CLOEXEC);
    if (fd >= 0) {
        if (write(fd, "performance\n", 12) != 12)
            puts("Bird CPU governor unavailable");
        close(fd);
    }
    int result = run_game(FIRST_REQUEST);
    snprintf(text, sizeof(text), "%s %d\n", record, result);
    if (!store(FIRST_CLAIM, text))
        puts("Bird first game result not recorded");
    return 0;
}
