/* OpenBOR's checkpoint is a level and its script. The game may end at every step
 * of writing them, and again while the next start puts things right: it finds the
 * old pair or the new one. So it does when a step fails and the game goes on.
 * test-source-system.sh runs it in an empty folder. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
static int *cut, *fails;
static int step(void)
{
    if (*cut && !--*cut)
        _exit(9);
    if (!*fails || --*fails)
        return 0;
    errno = EIO;
    return -1;
}
static int sim_rename(const char *a, const char *b) { return step() ? -1 : rename(a, b); }
static int sim_unlink(const char *a) { return step() ? -1 : unlink(a); }
static int sim_link(const char *a, const char *b) { return step() ? -1 : link(a, b); }
static int sim_symlink(const char *a, const char *b) { return step() ? -1 : symlink(a, b); }
static int sim_fsync(int fd) { return step() ? -1 : fsync(fd); }
#define rename sim_rename
#define unlink sim_unlink
#define link sim_link
#define symlink sim_symlink
#define fsync sim_fsync
#define BIRD_SAVE_RUN "."
#define BIRD_BOR_HOME "profile"
#define BIRD_BOR_DEFAULT "../seed"
#define BIRD_BOR_MAPPER "./mapper"
#include "bird-openbor.c"

static const char *const levels = "Saves/Pair.sav";
static char script[] = "Saves/Pair.s07", root[PATH_MAX], pak[PATH_MAX + 16];

static bool start(void)
{
    char pack[64];
    bool ok = !chdir(root) && bird_bor_open(pak, pack, sizeof(pack));
    if (ok)
        close(atoi(strrchr(pack, '/') + 1));
    return ok;
}

/* The digits of the level and of its script on the card, 0 for none. */
static int pair(void)
{
    unsigned level[2] = {0};
    char side = '0';
    int fd = open(levels, O_RDONLY);
    assert(fd < 0 ? errno == ENOENT : read(fd, level, sizeof(level)) == sizeof(level) && !close(fd));
    fd = open(script, O_RDONLY);
    assert(fd < 0 ? errno == ENOENT : read(fd, &side, 1) == 1 && !close(fd));
    return level[1] * 10 + side - '0';
}

/* 0 written, 1 refused, 9 ended at that step, 2 no step left to fail. */
static int process(int at, int bad, unsigned next)
{
    int status;
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        unsigned level[2] = {0, next};
        char side = '0' + next;
        *cut = at, *fails = bad;
        bool ok = next ? bird_bor_checkpoint(levels, level, sizeof(level), script, &side, 1) : start();
        bool over = bad && *fails;
        *cut = *fails = 0;
        int now = next ? pair() : 0;
        if (next && now % 11 && !(now == 10 && !ok)) {
            fprintf(stderr, "step %d failed: level and script are %02d\n", bad, now);
            _exit(3);
        }
        _exit(over ? 2 : !ok);
    }
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status));
    *cut = *fails = 0;
    return WEXITSTATUS(status);
}

int main(void)
{
    unsigned char seed[320] = {0};
    int ends = 0;
    assert((cut = mmap(NULL, 2 * sizeof(*cut), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0)) != MAP_FAILED);
    fails = cut + 1;
    unsetenv("INVOCATION_ID");   /* no claim in RAM here, also where a service runs this */
    assert(getcwd(root, sizeof(root)));
    snprintf(pak, sizeof(pak), "%s/Pair.pak", root);
    assert(bird_save_buffer(pak, "PACK\0\0\0\0test", 12, false) && bird_save_buffer("seed", seed, sizeof(seed), false));
    /* A pair, a level that had no script yet, and a first save. */
    for (int before = 0; before < 3; before++)
        for (int second = 0; second < 7; second++)
            for (int at = 1, status = 9; status != 2 && (status || second == 6); at++, ends++) {
                /* The last round doesn't end the game, it fails one step. */
                bool ends_here = second < 6;
                assert(start() && (!unlink(levels) || errno == ENOENT) && (!unlink(script) || errno == ENOENT));
                assert(before == 2 || !process(0, 0, 1));
                if (before == 1)
                    assert(!unlink(script));
                status = ends_here ? process(at, 0, 2) : process(0, at, 2);
                assert(ends_here ? status == 9 || !status : status < 3);
                if (ends_here && second)
                    process(second, 0, 0);
                assert(start());
                int now = pair();
                if (now != 22 && (!status || now != (int[]){ 11, 10, 0 }[before])) {
                    fprintf(stderr, "ended at step %d and %d: level and script are %02d\n", at, second, now);
                    return 1;
                }
                /* Nothing stands in the way of the next one, and nothing stays. */
                assert(!process(0, 0, 3) && pair() == 33);
                assert(access("Saves/Pair.sav.old", F_OK) && access("Saves/Pair.s07.old", F_OK));
            }
    printf("openbor pair: ok, %d ways\n", ends);
    return 0;
}
