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
#define TRIAL (7 * 4)
#define FORM (3 * 4)

/* The first BYTES of ROOT/NAME, or fewer. */
static int unfinished_reads(const char *root, const char *name, void *to, int bytes)
{
    char whole[600];
    snprintf(whole, sizeof whole, "%s%s", root, name);
    int fd = open(whole, O_RDONLY | O_CLOEXEC), got = fd < 0 ? -1 : (int)read(fd, to, bytes);
    if (fd >= 0)
        close(fd);
    return got;
}

/* A build with both kernels: the clock chip's fourth word says which one START takes. Its lowest byte is one of these, the
 * other three belong to the name of the build that wrote it. kernel/bird-boot/README.md, "The word", has the whole table. */
enum form {
    FORM_FAST = 0x00,           /* nothing known. + 1: it failed last time */
    FORM_WHOLE = 0x10,          /* + 0 to 9: so many good starts in a row */
    FORM_TRY = 0x1a,            /* ten of them: START tries the fast one once, with the card at 3.3 V */
    FORM_WHOLE_FAILED = 0x1f,   /* START's own start of the whole one failed last time */
    FORM_KEPT = 0x20,           /* the whole one for good */
    FORM_TRYING = 0x21,         /* the same, and the one try is under way */
    FORM_KEPT_FAILED = 0x2f,
    FORM_FAST_3V3 = 0x30,       /* the try went well. + 1: it failed last time */
    FORM_UBOOT = 0x40,          /* START's own start of the whole one failed twice in a row, so U-Boot does it */
    FORM_ARMED = 0x50,          /* from the updater, for a new build's second try: the whole one. + 1: the old build is at FORM_FAST_3V3 */
};

#define TRIAL_TRIED 0x42545232U /* this start is a new build's try (kernel/bird-boot/agreement.h) */

static unsigned form_name(const char *release, size_t bytes)
{
    unsigned sum = 2166136261u;         /* FNV-1a */
    while (bytes--)
        sum = (sum ^ (unsigned char)*release++) * 16777619u;
    return sum & ~255u;
}

/* One start later. FAST: which kernel ran well. BEFORE: the start before this one didn't end, so U-Boot runs. Else the whole one ran well. */
static unsigned form_next(unsigned form, int fast, int before)
{
    if (fast)
        return form == FORM_TRYING || form == FORM_FAST_3V3 + 1 ? FORM_FAST_3V3 : form == FORM_FAST + 1 ? FORM_FAST : form;
    if (before)
        switch (form) {
        case FORM_FAST: case FORM_FAST_3V3: return form + 1;
        case FORM_FAST + 1: return FORM_WHOLE;
        case FORM_FAST_3V3 + 1: case FORM_TRYING: return FORM_KEPT;
        case FORM_KEPT: return FORM_KEPT_FAILED;
        case FORM_WHOLE_FAILED: case FORM_KEPT_FAILED: case FORM_UBOOT: return FORM_UBOOT;
        default: return FORM_WHOLE_FAILED;
        }
    if (form >= FORM_WHOLE && form < FORM_TRY)
        return form + 1;
    return form == FORM_WHOLE_FAILED ? FORM_WHOLE + 1 : form == FORM_KEPT_FAILED || form == FORM_TRYING ? FORM_KEPT : form;
}

/* Where a build begins if another one wrote the word. The caution stays, the counts don't. */
static unsigned form_begin(unsigned form)
{
    return (form | 1) == FORM_FAST + 1 ? FORM_FAST : (form | 1) == FORM_FAST_3V3 + 1 ? FORM_FAST_3V3 :
           form == FORM_UBOOT ? FORM_WHOLE_FAILED : FORM_WHOLE;
}

/* Zero is a real state. A short read must leave the selected build's word alone. */
static int form_word(int fd, int at, unsigned *value)
{
    unsigned char word[4];
    if (pread(fd, word, 4, at) != 4)
        return 0;
    *value = word[0] | word[1] << 8 | word[2] << 16 | (unsigned)word[3] << 24;
    return 1;
}

static int follow_form(const char *root, int fd, int late, int ready)
{
    char line[2048], name[700], kernel[8] = "", *release;
    /* START says which one it took. U-Boot says nothing and knows only the whole one. */
    int length = unfinished_reads(root, "/proc/device-tree/chosen/bird,boot-form", kernel, sizeof kernel - 1);
    int by_start = length > 0, fast = length == sizeof "fast" && !memcmp(kernel, "fast", sizeof "fast");
    int got = unfinished_reads(root, "/proc/cmdline", line, sizeof line - 1);
    /* START after failures runs the spare. A new build in its try isn't selected yet.
     * Both leave the selected build's word alone. U-Boot still reports the failure
     * before it even if the new start only ends in order. */
    int stopped = !ready && !late;
    unsigned trial, was;
    if (got <= 0 || (by_start && late) || (stopped && !fast) || !form_word(fd, TRIAL, &trial) || trial == TRIAL_TRIED)
        return 0;
    line[got] = 0;
    if (!(release = strstr(line, "bird_release=")))
        return 0;
    release += 13;
    int bytes = strcspn(release, " \n");
    snprintf(name, sizeof name, "%s/flash/bird-releases/%.*s/FAST", root, bytes, release);
    if (!by_start && access(name, F_OK))
        return 0;       /* a build with one kernel */
    if (!form_word(fd, FORM, &was))
        return 0;
    unsigned own = form_name(release, bytes), form = was & 255, next;
    int other = ((was ^ own) & ~255u) != 0;
    if (stopped) {
        /* START marked the one fast try before it began. An orderly stop before
         * applications are ready leaves it open. A crash leaves FORM_TRYING. */
        if (other || form != FORM_TRYING)
            return 0;
        next = FORM_TRY;
    } else if (other && (form | 1) == FORM_ARMED + 1) {        /* that try failed or never began, so the old build has its own word back */
        if (!ready)
            return 0;
        next = form == FORM_ARMED ? FORM_FAST : FORM_FAST_3V3;
    } else {
        if (other || (form | 1) == FORM_ARMED + 1)
            form = form_begin(form);
        next = form_next(form, fast, late);
        if (next == form && (!other || next == FORM_FAST))
            return 0;
    }
    unsigned char word[4];
    for (int i = 0; i < 4; ++i)
        word[i] = (own | next) >> 8 * i;
    return pwrite(fd, word, 4, FORM);
}

/* READY: applications are, so this was a good start. Else it only ends in order. */
static int clear_unfinished(const char *root, int ready)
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
    if (ours)
        (void)follow_form(root, fd, (word[0] & 15) - 1, ready);
    int failed = ours && pwrite(fd, "\0\0\0", 4, UNFINISHED) != 4;
    close(fd);
    return -failed;
}
