/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The reader as a program of its own: bird-guide GAME [find]. For trying it
 * without the in-game menu, which compiles guide.c in instead. */
#include <stdio.h>
#include <string.h>
#include "bird-kit.h"
#include "guide.h"

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "use: bird-guide GAME [find|has]\n");
        return 2;
    }
    if (argc > 2 && !strcmp(argv[2], "has"))
        return !guide_has(argv[1]);
    if (!kit_open(0))
        return 1;
    if (argc > 2 && !strcmp(argv[2], "find"))
        guide_find(argv[1]);
    else
        guide_open(argv[1]);
    kit_close();
    return 0;
}
