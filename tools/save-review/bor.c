// SPDX-License-Identifier: GPL-2.0-or-later
#define BIRD_SAVE_RUN "."
#define BIRD_BOR_HOME "profile"
#define BIRD_BOR_DEFAULT "../seed"
#define BIRD_BOR_MAPPER "./mapper"
#include "bird-openbor.c"
#include <assert.h>
#include <sys/wait.h>

static const char *levels = "Saves/Pair.sav";
static char script[] = "Saves/Pair.s00";
static bool stop;
int __real_rename(const char *, const char *);
int __wrap_rename(const char *a, const char *b)
{
    if (stop && !strcmp(b, levels))
        _exit(9);
    return __real_rename(a, b);
}

int main(int argc, char **argv)
{
    const unsigned old[] = {0, 1}, next[] = {0, 2};
    char root[PATH_MAX], *path, pack[128], seed[320] = {0};
    assert(argc == 2 && getcwd(root, sizeof(root)));
    assert(asprintf(&path, "%s/Pair.pak", root) > 0);
    assert(bird_save_buffer(path, "PACK\0\0\0\0test", 12, false));
    assert(bird_save_buffer("seed", seed, sizeof(seed), false));
    assert(bird_bor_open(path, pack, sizeof(pack)));
    assert(bird_bor_checkpoint(levels, old, sizeof(old), script, "1", 1));
    stop = !strcmp(argv[1], "bor-crash");
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        assert(bird_bor_checkpoint(levels, next, sizeof(next), script, "2", 1));
        _exit(0);
    }
    int status;
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status));
    assert(WEXITSTATUS(status) == (stop ? 9 : 0));
    stop = false;
    assert(!chdir(root));
    if (!bird_bor_open(path, pack, sizeof(pack)))
        return 0;  // Safe refusal on an unresolved checkpoint.
    free(path);
    unsigned readback[2];
    if (!bird_bor_read(BOR_GAME, levels, readback, sizeof(readback), 0))
        return 0;
    FILE *side = fopen(script, "rb");
    assert(side);
    int value = fgetc(side) - '0';
    assert(!fclose(side));
    if (value != (int)readback[1]) {
        printf("FAIL reopened levels=%u script=%d after crash\n", readback[1], value);
        return 1;
    }
    if (!strcmp(argv[1], "bor-control"))
        assert(value == 2);
}
