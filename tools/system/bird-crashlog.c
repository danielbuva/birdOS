/* Keep the record of why the previous boot ended (docs/CRASH_LOG.md).
 *
 * Runs once per boot after the deferred device replay has loaded ramoops,
 * never on the way to the menu. It reads what the previous boot left in the
 * reserved RAM window and the PMIC's last power-off cause, names the kind of
 * ending, writes one small summary, keeps full records only for unexpected
 * endings and then frees the RAM records for this boot.
 *
 * RAM loses its contents across a restart on some units, so a note on the
 * card carries the kind too. This program marks the boot "running" and
 * bird-init changes that to "clean" in an orderly shutdown. A note that still
 * says "running" is a crash, a freeze, a held power key or lost power.
 *
 * Usage: bird-crashlog [ROOT]. ROOT prefixes every path, for tests only.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

#define PSTORE "/sys/fs/pstore"
#define RAMOOPS "/sys/module/ramoops"
#define PMIC "/sys/bus/i2c/devices"
#define BOOT_ID "/proc/sys/kernel/random/boot_id"
#define CMDLINE "/proc/cmdline"
#define LOG "/storage/bird-data/Bird/log"
/* Shared with bird-init.c: STATE BOOT_ID BUILD, states of equal length. */
#define NOTE LOG "/session.txt"
#define NOTE_SIZE 128
/* bird-init's copy of the kernel messages after an oops. */
#define OOPS LOG "/kernel-oops.txt"
#define KEEP 8
#define MAX_RECORDS 16
#define TAIL 4096

static char root[256];

/* True when the whole formatted path fits. */
#define FMT(buf, ...) ((size_t)snprintf(buf, sizeof buf, __VA_ARGS__) < sizeof buf)

static void at(char *out, size_t size, const char *path)
{
    if ((size_t)snprintf(out, size, "%s%s", root, path) >= size)
        out[0] = 0;
}

/* Read up to size - 1 bytes from the end of a file (or all of a small one). */
static ssize_t read_tail(const char *path, char *buf, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0)
        return -1;
    struct stat st;
    if (fstat(fd, &st) == 0 && (size_t)st.st_size > size - 1)
        lseek(fd, st.st_size - (off_t)(size - 1), SEEK_SET);
    ssize_t total = 0, n;
    while ((size_t)total < size - 1 && (n = read(fd, buf + total, size - 1 - total)) > 0)
        total += n;
    close(fd);
    buf[total] = 0;
    for (ssize_t i = 0; i < total; i++)
        if (!buf[i])
            buf[i] = ' ';
    return total;
}

static int has(const char *path, const char *needle)
{
    char buf[TAIL];
    return read_tail(path, buf, sizeof buf) > 0 && strstr(buf, needle);
}

/* From the start, not read_tail: sysfs calls every attribute 4096 bytes
 * long, so its "tail" is past the end. */
static void first_line(const char *path, char *out, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, out, size - 1);
    if (fd >= 0)
        close(fd);
    out[n > 0 ? n : 0] = 0;
    out[strcspn(out, "\n")] = 0;
}

static int copy(const char *from, const char *to)
{
    int in = open(from, O_RDONLY | O_CLOEXEC);
    if (in < 0)
        return -1;
    int out = open(to, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (out < 0) {
        close(in);
        return -1;
    }
    char buf[8192];
    ssize_t n;
    int ok = 0;
    while ((n = read(in, buf, sizeof buf)) > 0)
        if (write(out, buf, n) != n) {
            ok = -1;
            break;
        }
    if (n < 0 || fsync(out))
        ok = -1;
    close(in);
    if (close(out))
        ok = -1;
    return ok;
}

static int write_file(const char *path, const char *text, int sync)
{
    char tmp[512];
    if ((size_t)snprintf(tmp, sizeof tmp, "%s.tmp", path) >= sizeof tmp)
        return -1;
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return -1;
    size_t len = strlen(text);
    int ok = write(fd, text, len) == (ssize_t)len ? 0 : -1;
    if (sync && fsync(fd))
        ok = -1;
    if (close(fd) || ok || rename(tmp, path)) {
        unlink(tmp);
        return -1;
    }
    return 0;
}

/* Overwrite the note in place: after its first boot this is one data sector,
 * with no allocation or rename for a power cut to tear. */
static int write_note(const char *path, const char *boot, const char *release)
{
    char note[NOTE_SIZE + 1];
    int len = snprintf(note, sizeof note, "running %.36s %.64s", boot, release);
    memset(note + len, ' ', NOTE_SIZE - len);
    note[NOTE_SIZE - 1] = '\n';
    int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
    if (fd < 0)
        return -1;
    int ok = pwrite(fd, note, NOTE_SIZE, 0) == NOTE_SIZE && !fsync(fd) ? 0 : -1;
    return close(fd) ? -1 : ok;
}

static void remove_tree(const char *dir)
{
    DIR *d = opendir(dir);
    if (!d)
        return;
    struct dirent *e;
    char path[512];
    while ((e = readdir(d)))
        if (e->d_name[0] != '.' &&
            (size_t)snprintf(path, sizeof path, "%s/%s", dir, e->d_name) < sizeof path)
            unlink(path);
    closedir(d);
    rmdir(dir);
}

/* Keep the newest KEEP crash directories. */
static void prune(const char *crash)
{
    struct entry { char name[64]; time_t when; } list[64];
    int count = 0;
    DIR *d = opendir(crash);
    if (!d)
        return;
    struct dirent *e;
    char path[512];
    struct stat st;
    while ((e = readdir(d)) && count < 64) {
        if (e->d_name[0] == '.' || strlen(e->d_name) >= sizeof list[0].name)
            continue;
        snprintf(path, sizeof path, "%s/%s", crash, e->d_name);
        if (stat(path, &st) || !S_ISDIR(st.st_mode))
            continue;
        strcpy(list[count].name, e->d_name);
        list[count++].when = st.st_mtime;
    }
    closedir(d);
    while (count > KEEP) {
        int oldest = 0;
        for (int i = 1; i < count; i++)
            if (list[i].when < list[oldest].when ||
                (list[i].when == list[oldest].when && strcmp(list[i].name, list[oldest].name) < 0))
                oldest = i;
        snprintf(path, sizeof path, "%s/%s", crash, list[oldest].name);
        remove_tree(path);
        list[oldest] = list[--count];
    }
}

/* The AXP717 attribute from axp717-reason.patch: "on 0x.. off 0x.. fault 0x..". */
static void pmic_reason(char *out, size_t size)
{
    char dir[256], path[512];
    snprintf(out, size, "unavailable");
    at(dir, sizeof dir, PMIC);
    DIR *d = opendir(dir);
    if (!d)
        return;
    struct dirent *e;
    while ((e = readdir(d))) {
        size_t len = strlen(e->d_name);
        if (len < 5 || strcmp(e->d_name + len - 5, "-0034"))
            continue;
        char line[128];
        if (!FMT(path, "%s/%s/power_reason", dir, e->d_name))
            continue;
        first_line(path, line, sizeof line);
        if (line[0]) {
            snprintf(out, size, "%s", line);
            break;
        }
    }
    closedir(d);
}

int main(int argc, char **argv)
{
    if (argc > 2 || (argc == 2 && strlen(argv[1]) >= sizeof root)) {
        fprintf(stderr, "usage: bird-crashlog [ROOT]\n");
        return 2;
    }
    if (argc == 2)
        strcpy(root, argv[1]);

    char pstore[256], path[512], log[256], crash[256];
    at(pstore, sizeof pstore, PSTORE);
    at(log, sizeof log, LOG);
    at(crash, sizeof crash, LOG "/crash");
    /* systemd mounts pstore. A later supervisor may not. */
    if (!root[0] && mount("pstore", PSTORE, "pstore", MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL) &&
        errno != EBUSY)
        perror("bird-crashlog: pstore");

    /* ramoops is a module here; loaded means its records are visible. */
    struct stat st;
    at(path, sizeof path, RAMOOPS);
    const char *backend = stat(path, &st) ? "none" : "ramoops";

    /* Records the previous boot left. */
    char names[MAX_RECORDS][64];
    int records = 0, dmesg = 0, panic = 0, console = 0, notice = 0;
    DIR *d = opendir(pstore);
    struct dirent *e;
    while (d && (e = readdir(d)) && records < MAX_RECORDS) {
        if (e->d_name[0] == '.' || strlen(e->d_name) >= sizeof names[0])
            continue;
        strcpy(names[records++], e->d_name);
        if (!FMT(path, "%s/%s", pstore, e->d_name))
            continue;
        if (!strncmp(e->d_name, "dmesg-", 6)) {
            dmesg++;
            panic |= has(path, "Kernel panic - not syncing");
        } else if (!strncmp(e->d_name, "console-", 8)) {
            console++;
            if (has(path, "reboot: Restarting system") || has(path, "reboot: Power down"))
                notice = 1;
            else if (has(path, "sysrq: Resetting"))
                notice = 2;
        }
    }
    if (d)
        closedir(d);

    char pmic[128], boot[64];
    pmic_reason(pmic, sizeof pmic);
    at(path, sizeof path, BOOT_ID);
    first_line(path, boot, sizeof boot);
    if (!boot[0])
        snprintf(boot, sizeof boot, "unknown");

    /* The build name lets a tester's report say which birdOS it is about. */
    char line[4096], *release = NULL;
    at(path, sizeof path, CMDLINE);
    first_line(path, line, sizeof line);
    for (char *next = line, *arg; (arg = strsep(&next, " "));)
        if (!strncmp(arg, "bird_release=", 13))
            release = arg + 13;
    if (!release)
        release = "unknown";

    /* How the card says the previous boot ended. */
    char notepath[256], oopspath[256], note[NOTE_SIZE + 1];
    at(notepath, sizeof notepath, NOTE);
    at(oopspath, sizeof oopspath, OOPS);
    first_line(notepath, note, sizeof note);
    for (size_t n = strlen(note); n && note[n - 1] == ' ';)
        note[--n] = 0;
    int running = !strncmp(note, "running ", 8), clean = !strncmp(note, "clean   ", 8);
    /* Already done for this boot: its own note is not a crash. */
    if ((running || clean) && !strncmp(note + 8, boot, strlen(boot))) {
        printf("already recorded\n");
        return 0;
    }
    int oops = !stat(oopspath, &st);

    /* RAM says more than the card when it survived. */
    const char *kind;
    if (dmesg)
        kind = panic ? "kernel-panic" : "kernel-oops";
    else if (oops)
        kind = "kernel-oops";
    else if (notice == 1)
        kind = "clean-restart";
    else if (notice == 2)
        kind = "sysrq-reset";
    else if (console)
        kind = "reset-without-notice";
    else if (running)
        kind = "ended-without-shutdown";
    else if (clean)
        kind = "clean-restart";
    else
        kind = "no-record";

    char summary[1024];
    int len = snprintf(summary, sizeof summary,
                       "birdOS %.64s\nkind %s\nboot %s\nbefore %s\nbackend %s\npmic %s\nrecords",
                       release, kind, boot, running || clean ? note : "unknown", backend, pmic);
    for (int i = 0; i < records && len < (int)sizeof summary; i++)
        len += snprintf(summary + len, sizeof summary - len, " %s", names[i]);
    if (len < (int)sizeof summary)
        snprintf(summary + len, sizeof summary - len, "\n");

    int status = 0;
    if (mkdir(log, 0755) && errno != EEXIST) {
        perror("bird-crashlog: log");
        return 1;
    }
    /* An unexpected ending keeps every record, fsynced, before RAM is freed. */
    int keep = dmesg || oops || !strcmp(kind, "ended-without-shutdown") ||
               !strcmp(kind, "reset-without-notice") || !strcmp(kind, "sysrq-reset");
    if (keep) {
        char dir[512];
        if (!FMT(dir, "%s/%.36s-%s", crash, boot, kind) ||
            (mkdir(crash, 0755) && errno != EEXIST) || (mkdir(dir, 0755) && errno != EEXIST)) {
            perror("bird-crashlog: crash");
            return 1;
        }
        for (int i = 0; i < records; i++) {
            char from[512], to[640];
            if (!FMT(from, "%s/%s", pstore, names[i]) || !FMT(to, "%s/%s", dir, names[i]) ||
                copy(from, to)) {
                perror(to);
                status = 1;
            }
        }
        if (oops && (!FMT(path, "%s/kernel-messages", dir) || rename(oopspath, path)))
            status = 1;
        if (!FMT(path, "%s/summary", dir) || write_file(path, summary, 1))
            status = 1;
        int fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
        if (fd >= 0) {
            if (fsync(fd))
                status = 1;
            close(fd);
        }
        prune(crash);
    }
    if (!FMT(path, "%s/last-restart.txt", log) || write_file(path, summary, 0))
        status = 1;
    /* The previous ending is on the card, so the note can be this boot's.
     * Until then the old note stays for the next start to report. */
    if (!status && strcmp(boot, "unknown") && write_note(notepath, boot, release)) {
        perror("bird-crashlog: note");
        status = 1;
    }
    /* Free the RAM records only once they are safe on the card. */
    for (int i = 0; !status && i < records; i++)
        if (FMT(path, "%s/%s", pstore, names[i]))
            unlink(path);
    printf("%s", summary);
    return status;
}
