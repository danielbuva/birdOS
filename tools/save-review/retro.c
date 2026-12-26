// SPDX-License-Identifier: GPL-3.0-or-later
// Use the real paired-state writer and normal state lookup on a tiny console.
#include <stdarg.h>
#define main check_commit_main
#include "check-commit.c"
#undef main
#undef write
#undef rename
#undef unlink
#undef fsync
#undef futimens
#undef usleep
#include "queue.h"

static bool fail_marker, fail_keep, full, cut_after, player_error;
int __real_open(const char *, int, ...);
int __wrap_open(const char *name, int flags, ...)
{
    if ((fail_marker && (flags & O_CREAT) && strstr(name, "/superseded")) ||
        (player_error && !strcmp(name, "run/player"))) {
        errno = player_error ? EIO : ENOSPC;
        player_error = false;
        return -1;
    }
    if (flags & O_CREAT) {
        va_list args;
        va_start(args, flags);
        int mode = va_arg(args, int);
        va_end(args);
        return __real_open(name, flags, mode);
    }
    return __real_open(name, flags);
}
int __real_lstat(const char *, struct stat *);
int __wrap_lstat(const char *name, struct stat *st)
{
    if (fail_keep && !strcmp(name, game)) {
        fail_keep = false;
        errno = EIO;
        return -1;
    }
    return __real_lstat(name, st);
}
int __real_mkstemp(char *);
int __wrap_mkstemp(char *name)
{
    if (full && strstr(name, "card/")) {
        errno = ENOSPC;
        return -1;
    }
    return __real_mkstemp(name);
}
int __real_rename(const char *, const char *);
int __wrap_rename(const char *a, const char *b)
{
    int rc = __real_rename(a, b);
    if (cut_after && !rc && !strcmp(b, game))
        _exit(23);
    return rc;
}

static int drain(void)
{
    char id[33];
    for (int i = 0; i < 4; i++) {
        if (!next_save(id))
            return 0;
        int status;
        pid_t pid = fork();
        assert(pid >= 0);
        if (!pid)
            _exit(bird_write_save(id));
        assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status));
        if (WEXITSTATUS(status))
            return WEXITSTATUS(status);
    }
    abort();
}

static int disk(void)
{
    void *bytes;
    int64_t n;
    assert(read_whole(game, &bytes, &n) && n >= (int64_t)sizeof(struct state));
    int mark = ((struct state *)bytes)->body[0];
    free(bytes);
    return mark;
}

static int interval(void)
{
    // content_save_state_automatic -> bird_auto_save(path, false).
    int status;
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        fill(machine, sizeof(machine), 'B');
        struct state *s = serialize();
        struct bird_record *record = bird_record_capture();
        assert(record && bird_record_publish(record, false));
        cut_after = true;
        bird_record_commit(game, s, sizeof(*s), record, false, false);
        _exit(24);
    }
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status) && WEXITSTATUS(status) == 23);
    assert(disk() == 'B');
    if (resumes() != 'B') {
        puts("FAIL interval save B reached disk but relaunch selects failed A");
        return 1;
    }
    return 0;
}

#include "slots.h"

int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    static int count;
    cut = &count;
    signal(SIGXFSZ, SIG_IGN);
    assert(getcwd(folder, sizeof(folder)) && strlen(folder) < 4000);
    strcpy(game, folder);
    strcat(game, "/card/game.state.auto");
    assert(!mkdir("run", 0700) && !mkdir("card", 0700));
    if (!strncmp(test, "slot-", 5))
        return slots(test);
#ifdef HAVE_INPUTS
    if (!strcmp(test, "ra-load") || !strcmp(test, "ra-auto"))
        return load_miss(test);
#endif
    if (!strcmp(test, "ra-player")) {
        assert(bird_save_buffer("run/player", "-\n", 2, false) && nobody_plays());
        player_error = true;
        if (!nobody_plays()) {
            puts("FAIL unreadable transition marker permits a save into player 1's view");
            return 1;
        }
        return 0;
    }
    if (!strcmp(test, "ra-aside")) {
        uint8_t old[1024] = {1, 2, 3, [1000] = 4};
        strcpy(battery, "card/game.srm");
        assert(bird_save_buffer(battery, old, sizeof(old), false));
        full = true;
        assert(!bird_ram_write(battery, ram, sizeof(ram), false, NULL));
        if (access(battery, F_OK)) {
            assert(!access("card/game.srm.bird-1", F_OK));
            puts("FAIL no active battery after failed rewrite, only game.srm.bird-1");
            return 1;
        }
        return 0;
    }
    assert(!leave(1, 'A', 0, true, false));
    if (!strcmp(test, "ra-keep")) {
        assert(!drain() && disk() == 'A');
        assert(!leave(2, 'B', 0, true, true));
        fail_keep = true;
        int rc = drain();
        if (disk() != 'A' && access("card/game.state1", F_OK)) {
            printf("FAIL keep lookup returned EIO, A overwritten without a slot, writer=%d\n", rc);
            return 1;
        }
        return 0;
    }
    if (!strcmp(test, "ra-marker") || !strcmp(test, "ra-interval")) {
        fail_writer(1);
        assert(resumes() == 'A');
        if (!strcmp(test, "ra-interval"))
            return interval();
        assert(!leave(2, 'B', 0, true, false));
        fail_marker = true;
        int rc = drain();
        fail_marker = false;
        assert(disk() == 'B');
        int selected = resumes();
        requeue_failed();
        assert(!drain());
        if (selected != 'B' || disk() != 'B') {
            printf("FAIL writer=%d, relaunch=%c, after save-again disk=%c (wanted B)\n", rc, selected, disk());
            return 1;
        }
        return 0;
    }
    assert(!leave(2, 'B', 0, true, false));
    if (!strcmp(test, "ra-clock")) {
        // Job 2 closed later, after a wall-clock correction. No host clock change.
        struct timespec t[2] = {{1700000000, 0}, {1700000000, 0}};
        assert(!utimensat(AT_FDCWD, "run/unsaved-00000000000000000000000000000002/job", t, 0));
    } else
        assert(!strcmp(test, "ra-control"));
    int selected = resumes();
    assert(!drain());
    if (selected != 'B' || disk() != 'B') {
        printf("FAIL closed A then B, relaunch=%c, final disk=%c\n", selected, disk());
        return 1;
    }
    return 0;
}
