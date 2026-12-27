/* SPDX-License-Identifier: GPL-2.0-or-later */
/* This start is done, or was ended in order, so the loader need not try another
 * way next time. U-Boot clears its count of unfinished starts itself before
 * Linux. bird-boot leaves it to us if the selector says bird.unfinished=1.
 * It is the seventh of the RTC's words that survive a restart
 * (kernel/uboot-fast/jump/patches/safe.patch, kernel/bird-boot/lock.c).
 * Called by bird-ready once applications are ready, by bird-crashlog later in case the
 * scripts did bird-ready's work, and by bird-init at every ordered stop.
 * A count above one means that starts before this one did not finish. It then goes to
 * /run/bird/unfinished first, for bird-crashlog's totals, whoever clears the word.
 * Returns 0, or -1 with errno: ENOENT without the words, which a computer has not. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define UNFINISHED (6 * 4)

static int clear_unfinished(const char *root)
{
    char words[600];
    unsigned char word[4];
    int fd = -1;
    /* Linux numbers it in probe order, beside the SoC's fuses. The second way in
     * holds whatever a later kernel or device tree calls the clock chip's folder:
     * a count that nobody clears would send every start to the spare build. */
    for (int i = 0; fd < 0 && i < 16; ++i) {
        snprintf(words, sizeof words, "%s/sys/%s/nvmem%d/nvmem", root,
                 i < 8 ? "devices/platform/soc/7000000.rtc" : "class/rtc/rtc0/device", i % 8);
        fd = open(words, O_RDWR | O_CLOEXEC);
    }
    if (fd < 0)
        return -1;
    /* Little endian: "BSF" above the count, whose upper half marks how far a read came. */
    int ours = pread(fd, word, 4, UNFINISHED) == 4 && word[0] && !memcmp(word + 1, "FSB", 3);
    if (ours && (word[0] & 15) > 1) {
        snprintf(words, sizeof words, "%s/run/bird/unfinished", root);
        int note = open(words, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
        if (note >= 0) {
            dprintf(note, "%d\n", (word[0] & 15) - 1);
            close(note);
        }
    }
    int failed = ours && pwrite(fd, "\0\0\0", 4, UNFINISHED) != 4;
    close(fd);
    return -failed;
}
