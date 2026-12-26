/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The lookup as a program of its own, for every game on the card: bird-patches
 * [GAME]. The in-game menu compiles patches.c in instead. The first start puts
 * the package's list where that menu finds it. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bird-kit.h"
#include "patches.h"

enum { BLOCK = 8192 };

/* Most starts already have the right list. Compare the bytes before writing
 * a new copy and waiting for the card. Equal lengths alone are not enough. */
static bool same_list(int in, const char *to, off_t size, char *text)
{
    int old = open(to, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (old < 0)
        return false;
    struct stat st;
    char saved[BLOCK];
    bool same = !fstat(old, &st) && S_ISREG(st.st_mode) && st.st_size == size;
    for (off_t at = 0; same && at < size;) {
        ssize_t n = pread(in, text, BLOCK, at);
        same = n > 0 && read(old, saved, n) == n && !memcmp(text, saved, n);
        if (same)
            at += n;
    }
    close(old);
    return same;
}

static bool replace_list(int in, const char *to, char *text)
{
    char temporary[512];
    if (snprintf(temporary, sizeof(temporary), "%s.new", to) >= (int)sizeof(temporary))
        return false;
    int out = open(temporary, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW, 0666);
    if (out < 0)
        return false;
    ssize_t n;
    while ((n = read(in, text, BLOCK)) > 0 && write(out, text, n) == n)
        ;
    bool ok = !n && !fsync(out);
    if (close(out) || !ok || rename(temporary, to)) {
        unlink(temporary);
        return false;
    }
    return true;
}

static bool publish(void)
{
    const char *app = getenv("BIRD_APP"), *to = getenv("BIRD_PATCH_INDEX");
    char from[512], text[BLOCK];
    struct stat st;
    if (!app)
        return true;
    if (!to) {
        to = "/storage/bird-data/Bird/patches/patch-index.tsv";
        mkdir("/storage/bird-data/Bird/patches", 0755);
    }
    if (snprintf(from, sizeof(from), "%s/patch-index.tsv", app) >= (int)sizeof(from))
        return false;
    int in = open(from, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (in < 0)
        return false;
    bool ok = !fstat(in, &st) && S_ISREG(st.st_mode) &&
              (same_list(in, to, st.st_size, text) || replace_list(in, to, text));
    close(in);
    return ok;
}

int main(int argc, char **argv)
{
    if (!kit_open(0))
        return 1;
    if (publish())
        patches_open(argc > 1 && strchr(argv[1], '/') ? argv[1] : NULL);
    else {
        kit_page("TRANSLATIONS AND HACKS");
        kit_message("TRANSLATIONS AND HACKS", "Couldn't open it.");
    }
    kit_close();
    return 0;
}
