// SPDX-License-Identifier: GPL-2.0-or-later
/* bird-psp-ready.h in a folder of its own: check-psp-ready FOLDER, which holds
 * defaults/PSP/SYSTEM/ppsspp.ini. Prints 0 or 1 for each question. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static ssize_t load(const char *path, char *text, size_t size)
{
    int fd = open(path, O_RDONLY);
    ssize_t n = fd < 0 ? -1 : read(fd, text, size - 1);
    if (fd >= 0)
        close(fd);
    if (n >= 0)
        text[n] = 0;
    return n;
}

static int stores;
static bool store(const char *path, const char *text)
{
    FILE *file = fopen("new", "w");
    stores++;
    return file && fputs(text, file) >= 0 && !fclose(file) && !rename("new", path);
}

static bool present(const char *path)
{
    struct stat st;
    return !lstat(path, &st);
}

static pid_t spawn(char *const args[])
{
    pid_t pid = fork();
    if (!pid) {
        execv(args[0], args);
        _exit(127);
    }
    return pid;
}

#define PSP_FOLDER "config/ppsspp"
#define PSP_DEFAULTS "defaults"
#define PSP_STATES "roms/savestates"
#include "../../tools/system/bird-psp-ready.h"

int main(int argc, char **argv)
{
    if (argc != 2 || chdir(argv[1]))
        return 2;
    bool states = psp_states(), ready = psp_ready();
    printf("%d %d %d\n", states, ready, stores);
    return 0;
}
