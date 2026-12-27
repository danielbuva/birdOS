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
#ifndef FIRST_HOMES
#define FIRST_HOMES "/storage/.config/bird-apps"
#endif
#ifndef FIRST_STATE
#define FIRST_STATE DATA "/Bird/state"
#define FIRST_PSP "/storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini.bird-link"
#endif
#define FIRST_CLAIM BIRD_RUN "/first-game"
#define FIRST_FRAME BIRD_RUN "/bird-first-frame-ready"
/* A start straight into a game draws no menu (launcher/bird-straight.h). */
#define FIRST_BLACK BIRD_RUN "/bird-black-ready"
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

/* While one of these is there, supervisor.sh has work to do before a game. */
static const char *const first_shells[] = {
    /* Somebody else's folders, or a guest without ports (player_enter). */
    FIRST_STATE "/player", BIRD_RUN "/player",
    /* Two linked handhelds, and what a cut link left to put back (tidy_link). */
    BIRD_RUN "/netplay", FIRST_STATE "/link-resume", FIRST_STATE "/link-bt-was-off", FIRST_PSP,
    /* No game on an empty battery (battery_may_start). */
    BIRD_RUN "/battery-empty",
    /* A card that failed to store something: the person is told first (card_may_start). */
    BIRD_RUN "/card-refuses",
};

/* An app has work after a game: its line `on ID after-game FLAG PROGRAM` and the
 * file it keeps while it is set up (docs/APPS.md). */
static bool first_after(const char *apps)
{
    char id[40], flag[40], path[160];
    int used;
    for (const char *at = apps; at; at = strchr(at, '\n')) {
        at += *at == '\n';
        used = 0;
        if (sscanf(at, "on%*1[\t]%39[a-z0-9-]%*1[\t]after-game%*1[\t]%39[a-z0-9-]%*1[\t]%n", id, flag, &used) != 2 || !used)
            continue;
        snprintf(path, sizeof(path), FIRST_HOMES "/%s/%s", id, flag);
        if (!missing(path))
            return true;
    }
    return false;
}

/* Our own menu drew, or stayed black on its way into a game, and then asked for
 * it. Another menu writes its name into the marker. The shell keeps a port, music, films and books, a game on
 * the second card, which may have to be attached or asked for on the screen,
 * and every game while an app that is set up takes part in them. The playtime app
 * is one of those, and without it there is no screen limit. */
static bool first_plain(void)
{
    static char apps[65536];
    char text[8192];
    struct stat st;
    if ((stat(FIRST_FRAME, &st) && stat(FIRST_BLACK, &st)) || st.st_size)
        return false;
    for (size_t i = 0; i < sizeof(first_shells) / sizeof(*first_shells); i++)
        if (!missing(first_shells[i]))
            return false;
    if (load(FIRST_APPS, apps, sizeof(apps)) < 0 ? !missing(FIRST_APPS) :
        strstr(apps, "\tplay-log\n") || first_after(apps))
        return false;
    /* The choice last, right before the claim: everything above may wait for the
     * card, and by then a shell may have taken the choice and be gone again. */
    return load(FIRST_REQUEST, text, sizeof(text)) > 0 && strchr("1245", *text) && text[1] == '\n' &&
           !strstr(text, SECOND_MARK) && load(FIRST_ACTION, text, sizeof(text)) >= 0 && !strcmp(text, "10\n");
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
