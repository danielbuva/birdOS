/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The notes as a program of their own: bird-notes GAME [has]. For trying them
 * without the in-game menu, which compiles notes.c in instead. */
#include <stdio.h>
#include <string.h>
#include "bird-kit.h"
#include "notes.h"

int main(int argc, char **argv)
{
    if (argc < 2) {
        fprintf(stderr, "use: bird-notes GAME [has]\n");
        return 2;
    }
    if (argc > 2 && !strcmp(argv[2], "has"))
        return !notes_has(argv[1]);
    if (!kit_open(0))
        return 1;
    int to = notes_open(argv[1]);
    kit_close();
    return to == NOTES_TO_GAME ? 3 : 0;
}
