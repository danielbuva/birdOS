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
#include "bird-write.h"
#include "patches.h"

enum { BLOCK = 16384 };

static bool replace_list(int in, const char *to, char *text)
{
    char temporary[512];
    if (snprintf(temporary, sizeof(temporary), "%s.new", to) >= (int)sizeof(temporary))
        return false;
    int out = bird_output(temporary, O_TRUNC, 0666);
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

/* Compare whole blocks before splitting the package into the same lines as
 * fgets on the card. An unchanged list takes one pass over each copy. */
static bool read_package(int in, const char *to, off_t size, patches_row row)
{
    char text[BLOCK], saved[BLOCK], line[PATCHES_LINE];
    size_t used = 0;
    int old = open(to, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    struct stat st;
    bool same = old >= 0 && !fstat(old, &st) && S_ISREG(st.st_mode) && st.st_size == size;
    off_t at = 0;
    while (at < size) {
        ssize_t n = pread(in, text, BLOCK, at);
        if (n <= 0)
            break;
        at += n;
        if (same && (read(old, saved, n) != n || memcmp(text, saved, n)))
            same = false;
        for (size_t i = 0; i < (size_t)n;) {
            size_t take = sizeof(line) - 1 - used;
            if (take > (size_t)n - i)
                take = (size_t)n - i;
            const char *end = memchr(text + i, '\n', take);
            if (end)
                take = (size_t)(end - (text + i)) + 1;
            memcpy(line + used, text + i, take);
            used += take;
            i += take;
            if (end || used == sizeof(line) - 1) {
                line[used] = 0;
                row(line);
                used = 0;
            }
        }
    }
    if (old >= 0)
        close(old);
    if (used) {
        line[used] = 0;
        row(line);
    }
    /* A full card keeps the older installed list, which only the menu reads.
     * The rows just read are whole either way. */
    if (at == size && !same)
        replace_list(in, to, text);
    return at == size;
}

static bool publish(patches_row row)
{
    const char *app = getenv("BIRD_APP"), *to = getenv("BIRD_PATCH_INDEX");
    char from[512];
    struct stat st;
    if (!to) {
        to = "/storage/bird-data/Bird/patches/patch-index.tsv";
        mkdir("/storage/bird-data/Bird/patches", 0755);
    }
    if (snprintf(from, sizeof(from), "%s/patch-index.tsv", app) >= (int)sizeof(from))
        return false;
    int in = open(from, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (in < 0)
        return false;
    bool ok = !fstat(in, &st) && S_ISREG(st.st_mode) && read_package(in, to, st.st_size, row);
    close(in);
    return ok;
}

int main(int argc, char **argv)
{
    if (!kit_open(0))
        return 1;
    const char *game = argc > 1 && strchr(argv[1], '/') ? argv[1] : NULL;
    patches_open_from(game, getenv("BIRD_APP") ? publish : NULL);
    kit_close();
    return 0;
}
