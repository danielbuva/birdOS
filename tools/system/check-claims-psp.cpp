// SPDX-License-Identifier: GPL-2.0-or-later
// PPSSPP's side of check-claims.c: a copy the card would not take is loaded
// until a later point gets there, and not after. psp-pending.h is BirdPending,
// cut out of bird-psp-resume.h. Run in an empty folder.
#include <cassert>
#include <cstdio>
#define BIRD_SAVE_RUN "run"
#include "bird-psp-job.h"
#include "psp-pending.h"

static void claim(const char *n, const char *name) {
    const std::string dir = std::string("run/unsaved-0000000000000000000000000000000") + n;
    mkdir(dir.c_str(), 0700);
    for (auto file : { std::make_pair("/0.path", "point"), std::make_pair(name, "x") }) {
        FILE *f = fopen((dir + file.first).c_str(), "w");
        assert(f && fputs(file.second, f) >= 0 && !fclose(f));
    }
    usleep(20000); // claim times must differ
}

int main() {
    assert(!mkdir("run", 0700));
    claim("1", "/failed");
    assert(BirdPending("point") == "run/unsaved-00000000000000000000000000000001/0.data");
    claim("2", "/job");
    struct stat st;
    assert(!stat("run/unsaved-00000000000000000000000000000002/job", &st));
    claim("3", "/failed");
    BirdPointSupersede("point", st.st_mtim); // 2 reached the card
    unlink("run/unsaved-00000000000000000000000000000002/job");
    assert(BirdPending("point") == "run/unsaved-00000000000000000000000000000003/0.data");
    assert(!access("run/unsaved-00000000000000000000000000000001/superseded", F_OK));
    assert(!stat("run/unsaved-00000000000000000000000000000003/failed", &st));
    BirdPointSupersede("point", st.st_mtim);
    assert(BirdPending("point").empty());
    puts("psp claims: ok");
}
