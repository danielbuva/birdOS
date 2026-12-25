/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The lookup as a program of its own, for every game on the card: bird-patches
 * [GAME]. The in-game menu compiles patches.c in instead. The first start puts
 * the package's list where that menu finds it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "bird-kit.h"
#include "patches.h"

static void publish(void)
{
    const char *app = getenv("BIRD_APP"), *to = getenv("BIRD_PATCH_INDEX");
    char from[512], temporary[512], text[65536];
    size_t n;
    FILE *in, *out;
    if (!app)
        return;
    if (!to) {
        to = "/storage/bird-data/Bird/patches/patch-index.tsv";
        mkdir("/storage/bird-data/Bird/patches", 0755);
    }
    snprintf(from, sizeof(from), "%s/patch-index.tsv", app);
    snprintf(temporary, sizeof(temporary), "%s.new", to);
    if (!(in = fopen(from, "re")))
        return;
    if ((out = fopen(temporary, "we"))) {
        while ((n = fread(text, 1, sizeof(text), in)) && fwrite(text, 1, n, out) == n)
            ;
        int bad = ferror(in) | ferror(out) | fflush(out) | fsync(fileno(out));
        if (fclose(out) || bad || rename(temporary, to))
            unlink(temporary);
    }
    fclose(in);
}

int main(int argc, char **argv)
{
    publish();
    if (!kit_open(0))
        return 1;
    patches_open(argc > 1 && strchr(argv[1], '/') ? argv[1] : NULL);
    kit_close();
    return 0;
}
