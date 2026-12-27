/* Saves that finish behind the menu (docs/RETURN_PATH.md).
 *
 * A closing game leaves its state uncompressed in its claim,
 * /run/bird/unsaved-ID, and publishes `job` there last. One process writes
 * such claims to the card, oldest first, in its own scope. Neither the
 * menu nor another game waits for it. Everything stays in RAM until its
 * writer has committed it, so a killed writer is simply run again. */
#include <sys/resource.h>
#define BIRD_NOTICE_FILE BIRD_RUN "/menu-notice"
#if __has_include("bird-notice.h") /* console.sh: -I/kit/launcher */
#include "bird-notice.h"
#else
#include "../../launcher/bird-notice.h"
#endif
#include "bird-room.h"

#ifndef SAVE_PROGRAM
#define SAVE_PROGRAM "/usr/bin/retroarch"
#endif
#ifndef SAVE_PSP
#define SAVE_PSP "/usr/bin/ppsspp"
#endif
#ifndef SAVE_DATA
#define SAVE_DATA "/storage/bird-data"
#endif
#ifndef SAVE_SECONDS
#define SAVE_SECONDS 45
#endif
#define SAVE_GROUP "bird-save.scope"
#define SAVE_FAILED 74

/* Who the kernel kills when memory runs out (docs/IDLE_MEMORY.md, "Full
 * memory"). Inherited across fork and exec. Raising needs no privilege, and
 * a refused write changes nothing. */
#define OOM_GAME "500"   /* before anything else on the handheld */
#define OOM_SAVE "-900"  /* last: it holds progress not yet on the card */
static void oom_score(const char *value)
{
    int fd = open("/proc/self/oom_score_adj", O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    if (write(fd, value, strlen(value)) < 0)
        perror("Bird OOM priority");
    close(fd);
}

static bool claim_part(const char *entry, const char *part, struct stat *st)
{
    char path[128];
    snprintf(path, sizeof(path), BIRD_RUN "/%.40s/%s", entry, part);
    return !lstat(path, st);
}

/* The claim whose game closed first, or false when none is waiting. A claim's
 * date is that of its 0.path (bird_claim_date in bird-save.h), here and below. */
static bool next_save(char id[33])
{
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    struct timespec oldest = {0};
    bool found = false;
    while (dir && (e = readdir(dir))) {
        struct stat st;
        const char *name = e->d_name + 8;
        if (strncmp(e->d_name, "unsaved-", 8) || strlen(name) != 32 ||
            strspn(name, "0123456789abcdef") != 32)
            continue;
        if (!claim_part(e->d_name, "job", &st) || !S_ISREG(st.st_mode))
            continue;
        if (!claim_part(e->d_name, "0.path", &st))
            st.st_mtim = (struct timespec){0};  /* its writer says what is wrong with it */
        if (found && (st.st_mtim.tv_sec > oldest.tv_sec ||
                      (st.st_mtim.tv_sec == oldest.tv_sec && st.st_mtim.tv_nsec >= oldest.tv_nsec)))
            continue;
        oldest = st.st_mtim;
        snprintf(id, 33, "%.32s", name);
        found = true;
    }
    if (dir)
        closedir(dir);
    return found;
}

/* The program that left a claim is the one that can write it. */
static char *save_program(const char *id)
{
    char path[128], tag[8] = {0};
    snprintf(path, sizeof(path), BIRD_RUN "/unsaved-%.32s/job", id);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    bool psp = fd >= 0 && read(fd, tag, sizeof(tag)) == sizeof(tag) && !memcmp(tag, "BIRDPSP1", sizeof(tag));
    if (fd >= 0)
        close(fd);
    return psp ? SAVE_PSP : SAVE_PROGRAM;
}

static bool write_save(char *id)
{
    int status = 0;
    char *program = save_program(id);
    /* After a restart nothing has attached it yet (bird-part.h). */
    if (!strcmp(program, SAVE_PROGRAM))
        part_ready("retroarch");
    pid_t pid = spawn((char *const[]){ program, "--bird-write-save", id, NULL });
    int fd = pid > 0 ? pidfd_open(pid, 0) : -1;
    struct pollfd p = { .fd = fd, .events = POLLIN };
    if (pid <= 0)
        return false;
    int64_t end = now_us() + SAVE_SECONDS * (int64_t)SECOND, left;
    while (fd >= 0 && (left = end - now_us()) > 0 && poll(&p, 1, left / 1000 + 1) < 0 && errno == EINTR)
        ;
    if (!p.revents)
        kill(pid, SIGKILL);
    if (fd >= 0)
        close(fd);
    return waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status);
}

static bool claim_name(const char *entry)
{
    return !strncmp(entry, "unsaved-", 8) && strlen(entry + 8) == 32 &&
           strspn(entry + 8, "0123456789abcdef") == 32;
}

/* Which save a claim is for, 0 when it does not say. */
static ssize_t claim_target(const char *entry, char target[PATH_MAX])
{
    char path[128];
    snprintf(path, sizeof(path), BIRD_RUN "/%.40s/0.path", entry);
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    ssize_t n = fd < 0 ? 0 : read(fd, target, PATH_MAX);
    if (fd >= 0)
        close(fd);
    return n < 0 ? 0 : n;
}

/* Is there no later state for the same save? One in RAM counts whatever became
 * of it, as for bird_claim_find(): a game that was killed may have written it to
 * the card without marking this one. */
static bool newest_claim(const char *entry)
{
    struct stat date;
    char target[PATH_MAX], other[PATH_MAX];
    ssize_t length = claim_target(entry, target);
    bool newest = length > 0 && claim_part(entry, "0.path", &date);
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    while (newest && dir && (e = readdir(dir))) {
        struct stat st;
        if (!claim_name(e->d_name) || !strcmp(e->d_name, entry) || claim_target(e->d_name, other) != length ||
            memcmp(other, target, length))
            continue;
        if (!claim_part(e->d_name, "job", &st) &&
            (claim_part(e->d_name, "superseded", &st) ||
             (!claim_part(e->d_name, "failed", &st) && !claim_part(e->d_name, "0.data", &st))))
            continue;
        newest = claim_part(e->d_name, "0.path", &st) &&
                 (st.st_mtim.tv_sec < date.st_mtim.tv_sec ||
                  (st.st_mtim.tv_sec == date.st_mtim.tv_sec && st.st_mtim.tv_nsec < date.st_mtim.tv_nsec));
    }
    if (!dir)
        return false;
    closedir(dir);
    return newest;
}

/* What the card refused goes into the queue once more, under the lock, in its
 * old place. Never an older state over a later one: writing the newest marks
 * the others `superseded` (tools/save-model/README.md). */
static void requeue(const char *entry)
{
    char job[128], failed[128];
    struct stat st;
    if (!claim_name(entry) || claim_part(entry, "job", &st) || claim_part(entry, "superseded", &st) ||
        !claim_part(entry, "failed", &st) || !newest_claim(entry))
        return;
    snprintf(job, sizeof(job), BIRD_RUN "/%.40s/job", entry);
    snprintf(failed, sizeof(failed), BIRD_RUN "/%.40s/failed", entry);
    (void)!rename(failed, job);
}

static void requeue_failed(void)
{
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    while (dir && (e = readdir(dir)))
        requeue(e->d_name);
    if (dir)
        closedir(dir);
}

/* Does this claim hold a save that the card refused, with no writer to come? A state is
 * marked `failed`. A game's battery save has no writer and no mark: it just lies there.
 * The rule is that of save_notice() in supervisor.sh. A game that is closing looks the
 * same for a moment, and then a message stays until the next game has ended. */
static bool refused_claim(const char *entry)
{
    struct stat st;
    char path[128];
    bool held = false;
    if (!claim_name(entry) || claim_part(entry, "job", &st) || claim_part(entry, "superseded", &st))
        return false;
    snprintf(path, sizeof(path), BIRD_RUN "/%.40s", entry);
    DIR *dir = opendir(path);
    struct dirent *e;
    while (!held && dir && (e = readdir(dir)))
        held = *e->d_name != '.';
    if (dir)
        closedir(dir);
    return held;
}

static bool any_refused(void)
{
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    bool any = !dir;
    while (!any && (e = readdir(dir)))
        any = refused_claim(e->d_name);
    if (dir)
        closedir(dir);
    return any;
}

/* Another player's folders could not be put in place, or are just being changed
 * (docs/PLAYERS.md). A save goes by its path, which shows the first person's now. */
static bool nobody_plays(void)
{
    char who = 0;
    int fd = open(BIRD_RUN "/player", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return errno != ENOENT;     /* no such file: the first person plays */
    bool nobody = read(fd, &who, 1) != 1 || who == '-';
    close(fd);
    return nobody;
}

/* Write every waiting save, then return. A second caller waits for the first
 * and then finds nothing left, so shutdown can call this to wait. A save
 * that fails twice keeps its files and becomes `failed`, which ends the
 * wait and leaves the claim to refuse an ordinary power-off. `again` tries
 * those once more: a person may have made room. */
static int drain_saves(bool again)
{
    char id[33], job[128], failed[128];
    int result = 0;
    if (!again && !next_save(id) && access(BIRD_RUN "/save-queue.lock", F_OK))
        return 0;
    int lock = open(BIRD_RUN "/save-queue.lock", O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    while (lock >= 0 && flock(lock, LOCK_EX))
        if (errno != EINTR) {
            close(lock);
            lock = -1;
        }
    if (lock < 0)
        return SAVE_FAILED;
    if (again)
        requeue_failed();
    while (next_save(id)) {
        if (nobody_plays()) {
            result = SAVE_FAILED;       /* it stays in RAM, and a power off keeps it */
            break;
        }
        char entry[48];
        snprintf(entry, sizeof(entry), "unsaved-%.32s", id);
        snprintf(job, sizeof(job), BIRD_RUN "/%s/job", entry);
        snprintf(failed, sizeof(failed), BIRD_RUN "/%s/failed", entry);
        for (int i = 0; i < 2 && !access(job, F_OK); i++) {
            if (write_save(id))
                break;
            /* A full card: what is held back for this may do. */
            if (room_give(SAVE_DATA))
                requeue(entry);
        }
        /* After the commit the writer renames the whole claim to done-ID,
         * so a shutdown check never sees a half-removed one. */
        bool left = !access(job, F_OK);
        if (left && rename(job, failed)) {
            result = SAVE_FAILED;
            break;
        }
        if (left || !access(failed, F_OK))
            result = SAVE_FAILED;
        printf("Bird background save id=%s result=%s\n", id, left || !access(failed, F_OK) ? "failed" : "done");
        fflush(stdout);
    }
    /* "A save is not on the card" may still wait for the end of a game, or of a sleep. It is
     * taken back when none is left that the card refused. */
    if (!result && !any_refused())
        bird_notice_over("save-not-on-card");
    close(lock);
    return result;
}

/* Arcade games, DOSBox, ScummVM, ports and apps write their saves without
 * fsync, and Linux would keep them in RAM for another half minute. ext4 is a
 * file on the exFAT data partition, so it goes first. syncfs leaves the
 * card's own cache on exFAT, fsync empties it. */
#ifndef SAVE_VOLUMES
#define SAVE_VOLUMES "/storage", "/storage/bird-data"
#endif
static bool sync_volumes(void)
{
    static const char *const volumes[] = { SAVE_VOLUMES };
    bool ok = true;
    for (size_t i = 0; i < sizeof(volumes) / sizeof(*volumes); i++) {
        int fd = open(volumes[i], O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        ok = fd >= 0 && !syncfs(fd) && !fsync(fd) && ok;
        if (fd >= 0)
            close(fd);
    }
    return ok;
}

/* A song kept in the game (bird-song.h) shows in Listen: the menu takes a new
 * list while it is open. This steps aside for the next game by itself. */
#ifndef LIBRARY_INDEX
#define LIBRARY_INDEX "/flash/bird/bird-library-index.py"
#endif
static void list_song(void)
{
    int status;
    if (!access("/storage/bird-data/Bird/dev/no-library-index", F_OK))
        return;
    oom_score("0");     /* no save is left here */
    pid_t pid = spawn((char *const[]){ "/usr/bin/python3", LIBRARY_INDEX, "--pause-while",
                                       BIRD_RUN "/content-runner-*.state", "/storage/bird-data", NULL });
    if (pid > 0)
        waitpid(pid, &status, 0);
}

/* The films of Last time (bird-recap.h), after everything else. A shutdown never
 * waits for them, and TERM ends their process at once. With a game open again
 * they wait for its end, two at most. */
static void write_films(void)
{
    char *names[8];
    int status, n = 0;
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    while (dir && n < 8 && (e = readdir(dir)))
        if (!strncmp(e->d_name, "film-", 5) && (names[n] = strdup(e->d_name)))
            n++;
    if (dir)
        closedir(dir);
    if (!n)
        return;
    if (!access(OSD, F_OK)) {
        for (; n > 2; n--) {
            char path[320];
            int oldest = 0;
            for (int i = 1; i < n; i++)
                if (strcmp(names[i], names[oldest]) < 0)
                    oldest = i;
            snprintf(path, sizeof(path), BIRD_RUN "/%s", names[oldest]);
            unlink(path);
            names[oldest] = names[n - 1];
        }
        return;
    }
    oom_score("0");     /* no save is left here */
    part_ready("retroarch");
    pid_t pid = spawn((char *const[]){ SAVE_PROGRAM, "--bird-write-save", "films", NULL });
    if (pid > 0)
        waitpid(pid, &status, 0);
}

/* Never wait here: the menu is next. The group keeps the writer out of the
 * menu's service and out of the game that may start meanwhile. `played` says
 * that a game or an app has just ended. */
static void start_saves(bool played)
{
    char id[33], path[160];
    if (!native || (!played && !next_save(id)))
        return;
    fflush(stdout);
    pid_t pid = fork();
    if (pid < 0)
        puts("Bird background save did not start");
    if (pid)
        return;
    setsid();
    signal(SIGTERM, SIG_IGN);
    signal(SIGHUP, SIG_IGN);
    signal(SIGINT, SIG_IGN);
    mkdir(CGROUP_SLICE, 0755);
    if (native_path(SAVE_GROUP, NULL, path, sizeof(path)))
        mkdir(path, 0755);
    int fd = native_path(SAVE_GROUP, "cgroup.procs", path, sizeof(path)) ?
             open(path, O_WRONLY | O_CLOEXEC) : -1;
    /* Without its own group it still saves, and dies only with the menu. */
    if (fd < 0 || write(fd, "0", 1) != 1)
        puts("Bird background save has no group");
    if (fd >= 0)
        close(fd);
    /* Give way to a game, but not as idle work: a busy game must not keep a
     * save in RAM. */
    setpriority(PRIO_PROCESS, 0, 10);
    oom_score(OOM_SAVE);
    int result = drain_saves(false);
    /* The menu is up by now, or the next game: then it says so after that one. The
     * screen that names the game and what to do comes from save_notice() in supervisor.sh. */
    if (result)
        bird_notice("warning", 8000, "save-not-on-card");
    if (played) {
        /* A shutdown syncs by itself and must not wait for this. The owner of a
         * game reads its signals from a file, so TERM is still blocked here. */
        sigset_t none;
        sigemptyset(&none);
        signal(SIGTERM, SIG_DFL);
        sigprocmask(SIG_SETMASK, &none, NULL);
        sleep(1);                   /* the menu reads the card as it comes back */
        if (!access(OSD, F_OK))
            sleep(5);               /* and so does a game that is starting already */
        room_look(SAVE_DATA, result != 0 || any_refused());
        if (!sync_volumes())
            perror("Bird sync after a game");
        write_films();
        if (!unlink(BIRD_RUN "/song-kept"))
            list_song();
    }
    _exit(result);
}
