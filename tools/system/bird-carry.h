/* Has this game run with another emulator last time? (docs/SAVE_CARRY.md)
 *
 * Saves/.cores/TITLE names that core. It is written at the first start with another
 * than the usual one, so a game nobody switched pays one failed lookup. Part of
 * bird-run.h. */
#define LAST_CORES DATA "/Saves/.cores/"
#ifndef CARRY
#define CARRY "/usr/bin/bird-carry"
#endif
#ifndef NETPLAY
#define NETPLAY BIRD_RUN "/netplay/args"
#endif
#define CARRY_BACK 3

/* False: back to the menu, as when the handheld is turned off while it asks: the owner
 * holds its signals back, so it passes them on. If bird-carry can't run, the game starts as it did before
 * there was one, and the question comes at the next start. */
static bool carried(const struct tuple *t, const char *title, const char *rom, int signals)
{
    char path[1100], last[40] = "-\n";
    const struct tuple *usual = folder_tuple(title);
    int status = 0;
    if ((size_t)snprintf(path, sizeof(path), LAST_CORES "%s", title) >= sizeof(path))
        return true;
    bool noted = load(path, last, sizeof(last)) > 0;
    last[strcspn(last, "\n")] = 0;
    /* Two handhelds playing together both use the usual one, and only for now. */
    if (!usual || !strcmp(noted ? last : usual->core, t->core) || !access(NETPLAY, F_OK))
        return true;
    pid_t pid = spawn((char *const[]){ CARRY, (char *)usual->folder, (char *)title, (char *)rom, (char *)t->core,
                                       noted ? last : "-", NULL });
    int fd = pid > 0 ? pidfd_open(pid, 0) : -1;
    struct pollfd p[] = { { .fd = fd, .events = POLLIN }, { .fd = signals, .events = POLLIN } };
    struct signalfd_siginfo info;
    bool leave = false;
    while (fd >= 0 && (poll(p, 2, -1) < 0 ? errno == EINTR : !p[0].revents))
        if (p[1].revents && read(signals, &info, sizeof(info)) == sizeof(info)) {
            leave = true;
            pidfd_send_signal(fd, SIGTERM, NULL, 0);
        }
    if (fd >= 0)
        close(fd);
    if (pid <= 0 || waitpid(pid, &status, 0) != pid || !WIFEXITED(status) || leave)
        return !leave;
    printf("Bird save carry core=%s last=%s status=%d\n", t->core, noted ? last : "-", WEXITSTATUS(status));
    fflush(stdout);
    return WEXITSTATUS(status) != CARRY_BACK;
}

/* For run-content.sh, which starts what the native owner declines. */
static int carry_command(const char *core, const char *title, const char *rom)
{
    const struct tuple *t = folder_tuple(title);
    size_t n = strcspn(title, "/");
    for (size_t i = 0; t && strcmp(t->core, core) && i < sizeof(other_tuples) / sizeof(*other_tuples); i++)
        if (strlen(other_tuples[i].folder) == n && !strncmp(other_tuples[i].folder, title, n) &&
            !strcmp(other_tuples[i].core, core))
            t = &other_tuples[i];
    if (!t || strcmp(t->core, core))
        return 0;
    return adopted(t, title) && !carried(t, title, rom, -1) ? CARRY_BACK : 0;
}
