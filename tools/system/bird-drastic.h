/* SPDX-License-Identifier: GPL-2.0-or-later */
/* DraStic is closed and no build carries it (docs/DSPERATE.md). The person adds
 * their own copy to the games drive, and this says whether it is one we know.
 * Asked before a DS game starts: seven stats and the first 4 KB of the program,
 * nothing is hashed and nothing of the copy is ever written. */
#include <stdint.h>

#ifndef DRASTIC_COPY
#define DRASTIC_COPY DATA "/DraStic/"
#endif
#ifndef DRASTIC_ID
/* Version 2.5.2.2 for 64-bit Linux, its GNU build ID. Our save hook and settings
 * were made for this program and no other. */
#define DRASTIC_ID "\x7a\x5e\x0e\x5f\xc6\xe5\x2e\x6e\x8f\x54\x99\xc3\xd4\xd6\x67\xef\x51\xdb\x07\x48"
#endif

enum drastic { DRASTIC_READY, DRASTIC_ABSENT, DRASTIC_PARTLY, DRASTIC_OTHER };

static enum drastic drastic_copy(void)
{
    static const struct { const char *name; off_t size; } files[] = {
        /* The program's size depends on how it was stripped: see below. */
        { "drastic", 0 }, { "system/drastic_bios_arm7.bin", 16384 },
        { "system/drastic_bios_arm9.bin", 4096 }, { "drastic_logo_0.raw", 120000 },
        { "drastic_logo_1.raw", 120000 }, { "game_database.xml", 0 },
    };
    struct stat st;
    if (stat(DRASTIC_COPY, &st) || !S_ISDIR(st.st_mode))
        return DRASTIC_ABSENT;
    for (size_t i = 0; i < sizeof(files) / sizeof(*files); i++) {
        char path[256];
        snprintf(path, sizeof(path), DRASTIC_COPY "%s", files[i].name);
        if (stat(path, &st) || !S_ISREG(st.st_mode) || !st.st_size)
            return DRASTIC_PARTLY;
        if (files[i].size && st.st_size != files[i].size)
            return DRASTIC_PARTLY;
    }
    unsigned char head[4096];
    int fd = open(DRASTIC_COPY "drastic", O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return DRASTIC_PARTLY;
    ssize_t n = read(fd, head, sizeof(head));
    bool whole = !fstat(fd, &st);
    close(fd);
    ssize_t at = 0;
    while (at + (ssize_t)sizeof(DRASTIC_ID) - 1 <= n && memcmp(head + at, DRASTIC_ID, sizeof(DRASTIC_ID) - 1))
        at++;
    if (n < 64 || at + (ssize_t)sizeof(DRASTIC_ID) - 1 > n)
        return DRASTIC_OTHER;
    /* A program ends with its table of sections, so a copy cut off is shorter
     * than its header says, however it was stripped. */
    uint64_t table;
    uint16_t entry, count;
    memcpy(&table, head + 40, sizeof(table));
    memcpy(&entry, head + 58, sizeof(entry));
    memcpy(&count, head + 60, sizeof(count));
    return whole && count && table < (uint64_t)st.st_size && (uint64_t)st.st_size - table >= (uint64_t)entry * count
               ? DRASTIC_READY : DRASTIC_PARTLY;
}

/* Say on the screen what is missing and where it goes, until A or B. */
static bool drastic_needed(void)
{
    /* The title and two lines, each a text of its own for the languages. */
    static const char *const say[][3] = {
        [DRASTIC_ABSENT] = { "DS NEEDS DRASTIC", "ADD YOUR OWN COPY TO THE CARD.",
                             "PUT IT IN THE FOLDER DRASTIC, NEXT TO ROMS." },
        [DRASTIC_PARTLY] = { "DRASTIC IS NOT COMPLETE", "SOME FILES ARE MISSING.",
                             "COPY THE WHOLE FOLDER TO THE CARD AGAIN." },
        [DRASTIC_OTHER] = { "THIS DRASTIC ISN'T SUPPORTED", "IT IS THE WRONG VERSION.",
                            "USE 2.5.2.2 FOR 64-BIT LINUX." },
    };
    enum drastic found = drastic_copy();
    if (found == DRASTIC_READY)
        return true;
    char text[128];
    snprintf(text, sizeof(text), "%s\n%s", say[found][1], say[found][2]);
    printf("Bird drastic copy state=%d\n", found);
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        execl(PART_SCREEN, PART_SCREEN, "--notice", say[found][0], text, (char *)NULL);
        _exit(127);
    }
    if (pid > 0)
        waitpid(pid, NULL, 0);
    return false;
}
