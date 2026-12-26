// SPDX-License-Identifier: GPL-2.0-or-later
#define main original_drastic_test
#include "check-drastic-save.c"
#undef main
#include <dirent.h>

int main(int argc, char **argv)
{
    assert(argc == 2 && !mkdir("backup", 0700) && !mkdir("savestates", 0700));
    assert(!mkdir("run", 0700));
    assert(!setenv("INVOCATION_ID", "00000000000000000000000000000001", 1));
    memset(data, 42, CART);
    memcpy(data + TOTAL - 16, "|-DESMUME SAVE-|", 16);
    seed(SAVE, data, TOTAL);
    load();
    bool state = !strcmp(argv[1], "ds-slot"), retry = !strcmp(argv[1], "ds-control");
    if (state)
        slot(63, true, 11, false);
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        if (state) {
            FILE *out = fopen(SLOT, "wb");
            if (out)
                fflush(out);
            _exit(0);
        }
        reset();
        fault = 1;
        assert(update(0, 99) && drastic_save_failed);
        reset();
        if (retry)
            assert(!update(512, 101));
        return 0;
    }
    int status;
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && !WEXITSTATUS(status));
    if (state) {
        struct stat st;
        if (stat(SLOT, &st) || st.st_size < 64) {
            puts("FAIL slot opened with wb and interrupted before payload, old state gone");
            return 1;
        }
    } else if (retry) {
        memset(data, 99, 512);
        memset(data + 512, 101, 512);
        verify();
    } else {
        verify();  // Good previous battery remains.
        if (access("run/unsaved-00000000000000000000000000000001/0.data", F_OK)) {
            puts("FAIL exit after final refused sector write leaves old battery and no RAM rescue");
            return 1;
        }
    }
}
