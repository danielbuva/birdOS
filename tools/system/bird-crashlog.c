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
 *
 * bird-crashlog report [ROOT] is Tools > Problem report: it writes one text
 * file a tester can post, with the build, the console's state, birdOS's own
 * settings, this log and the latest kernel messages, nothing private
 * (bird-report.h), and prints its name on the card. It runs only when asked.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <unistd.h>

#include "bird-report.h"

#define PSTORE "/sys/fs/pstore"
#define RAMOOPS "/sys/module/ramoops"
#define PMIC "/sys/bus/i2c/devices"
/* The hold in ms, from axp717-power-key.patch. */
#define POWER_KEY PMIC "/0-0034/axp20x-pek/startup"
/* The RTC's words that survive a restart. The loader counts unfinished starts in
 * the seventh (kernel/uboot-fast/jump/patches/safe.patch, kernel/bird-boot/boot.c). */
/* Linux numbers it in probe order, beside the SoC's fuses. */
#define RTC "/sys/devices/platform/soc/7000000.rtc"
#define UNFINISHED (6 * 4)
#define BOOT_ID "/proc/sys/kernel/random/boot_id"
#define CMDLINE "/proc/cmdline"
#define DATA "/storage/bird-data"
#define LOG DATA "/Bird/log"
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
    return total;
}

static int has(const char *path, const char *needle)
{
    char buf[TAIL];
    ssize_t n = read_tail(path, buf, sizeof buf);
    return n > 0 && memmem(buf, n, needle, strlen(needle));
}

/* RAM that lost its charge can still pass for a record. One that can't be
 * read, that pstore couldn't unpack or repair, or that isn't text says
 * nothing about how the boot ended. */
static int readable(const char *path)
{
    static const char ecc[] = "\nECC: ";
    char buf[TAIL];
    size_t len = strlen(path);
    ssize_t n = read_tail(path, buf, sizeof buf);
    if (n <= 0 || (len > 6 && !strcmp(path + len - 6, ".enc.z")))
        return 0;
    ssize_t junk = 0;
    for (ssize_t i = 0; i < n; i++) {
        unsigned char c = buf[i];
        junk += c == 127 || (c < ' ' && c != '\n' && c != '\t' && c != '\r' && c != 27);
    }
    if (junk * 100 > n)
        return 0;
    /* ramoops ends a record with its repairs. */
    int fixed, lost;
    char *line = memrchr(buf, 'E', n);
    while (line && (line == buf || memcmp(line - 1, ecc, sizeof ecc - 1)))
        line = line == buf ? NULL : memrchr(buf, 'E', line - buf);
    return !line || sscanf(line, "ECC: %d Corrected bytes, %d unrecoverable", &fixed, &lost) != 2 || !lost;
}

/* From the start: sysfs calls every attribute 4096 bytes, so a tail is empty. */
static void first_line(const char *path, char *out, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, out, size - 1);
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

/* The shortest hold the power chip offers starts the unit (docs/POWER_KEY.md).
 * It keeps the value while it has power, so this writes only after the chip
 * lost it: a new unit, an empty or unplugged battery, a 16 second hold. */
#define START_HOLD "128"

static void power_key(void)
{
    char path[512], now[16];
    at(path, sizeof path, POWER_KEY);
    first_line(path, now, sizeof now);
    if (!now[0] || !strcmp(now, START_HOLD))
        return;
    int fd = open(path, O_WRONLY | O_CLOEXEC);
    if (fd < 0 || write(fd, START_HOLD, sizeof START_HOLD - 1) != sizeof START_HOLD - 1)
        perror("bird-crashlog: power key");
    if (fd >= 0)
        close(fd);
}

/* This start is done, so the loader need not try another way next time. U-Boot
 * clears the count itself before Linux. bird-boot leaves it to us. */
static void started(void)
{
    char path[512], words[600];
    unsigned char word[4];
    int fd = -1;
    at(path, sizeof path, RTC);
    if (access(path, F_OK))
        return;
    for (int i = 0; fd < 0 && i < 8; ++i)
        if (FMT(words, "%s/nvmem%d/nvmem", path, i))
            fd = open(words, O_RDWR | O_CLOEXEC);
    if (fd < 0)
        perror("bird-crashlog: no words in the RTC");
    /* Little endian: "BSF" above the count. */
    if (fd >= 0 && pread(fd, word, 4, UNFINISHED) == 4 && word[0] && !memcmp(word + 1, "FSB", 3) &&
        pwrite(fd, "\0\0\0", 4, UNFINISHED) != 4)
        perror("bird-crashlog: count of unfinished starts");
    if (fd >= 0)
        close(fd);
}

/* ---- Tools > Problem report (docs/CRASH_LOG.md#problem-report) ---- */

#define REPORTS DATA "/Bird/reports"
#define STATE DATA "/Bird/state"
#define SETTINGS "/storage/.config/system/configs/system.cfg"
/* The menu's own log: supervisor.sh sends its output there from its start,
 * so the unit's log in /run/bird/log stays empty. */
#define MENU_LOG LOG "/stock-root-supervisor.log"
/* How much of each log a report carries, newest last. */
#define KERNEL_TAIL (32 * 1024)
#define MENU_TAIL (16 * 1024)
#define RECORD_TAIL (24 * 1024)
#define MAX_REPORTS 9999

static FILE *report;

static void section(const char *title)
{
    fprintf(report, "\n== %s ==\n", title);
}

/* Log text, one redacted line at a time. A cut start is a partial line. */
static void put_text(char *text, size_t len, int cut)
{
    static char clean[BIRD_REPORT_OUT];
    char *line = text, *end = text + len;
    if (cut) {
        char *nl = memchr(text, '\n', len);
        line = nl ? nl + 1 : end;
    }
    while (line < end) {
        char *nl = memchr(line, '\n', end - line);
        char *stop = nl ? nl : end;
        char keep = *stop;
        *stop = 0;
        if (stop > line && stop[-1] == '\r')
            stop[-1] = 0;
        bird_redact(line, clean, sizeof clean);
        fprintf(report, "%s\n", clean);
        *stop = keep;
        line = stop + 1;
    }
}

static void put_file_tail(const char *path, size_t tail)
{
    char *buf = malloc(tail + 1);
    struct stat st;
    if (!buf)
        return;
    ssize_t n = read_tail(path, buf, tail + 1);
    for (ssize_t i = 0; i < n; i++)
        if (!buf[i])
            buf[i] = ' ';
    if (n < 0)
        fprintf(report, "(none)\n");
    else
        put_text(buf, n, !stat(path, &st) && (size_t)st.st_size > tail);
    free(buf);
}

/* One attribute, plain characters only. Empty when missing. */
static void attribute(const char *path, char *out, size_t size)
{
    char raw[128];
    first_line(path, raw, sizeof raw);
    bird_plain(out, size, raw);
}

/* Read up to size - 1 bytes of a small file; -1 when it is missing. */
static ssize_t small_file(const char *path, char *buf, size_t size)
{
    buf[0] = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return errno == ENOENT ? -1 : -2;
    ssize_t n = read(fd, buf, size - 1);
    close(fd);
    buf[n > 0 ? n : 0] = 0;
    return n < 0 ? -2 : n;
}

static void put_console(const char *release)
{
    char path[512], value[128], name[128];
    struct utsname u;
    fprintf(report, "build %s\n", release);
    if (!uname(&u)) {
        bird_plain(value, sizeof value, u.release);
        fprintf(report, "kernel %s\n", value);
    }
    at(path, sizeof path, "/proc/device-tree/model");
    attribute(path, value, sizeof value);
    fprintf(report, "model %s\n", value[0] ? value : "unknown");

    /* The tester's question "how much memory": 2 GB, 1 GB or 512 MB. */
    char line[256];
    unsigned long kib = 0;
    at(path, sizeof path, "/proc/meminfo");
    first_line(path, line, sizeof line);
    if (sscanf(line, "MemTotal: %lu kB", &kib) == 1)
        fprintf(report, "memory %lu MiB\n", kib / 1024);

    /* Each card's size and maker. Never its serial number or CID. */
    char dir[256];
    at(dir, sizeof dir, "/sys/block");
    DIR *d = opendir(dir);
    struct dirent *e;
    while (d && (e = readdir(d))) {
        /* /sys/block lists whole disks only, partitions sit below them. */
        if (strncmp(e->d_name, "mmcblk", 6) || strstr(e->d_name + 6, "boot") ||
            strstr(e->d_name, "rpmb"))
            continue;
        unsigned long long sectors = 0;
        char maker[32], oem[32];
        bird_plain(name, sizeof name, e->d_name);
        if (FMT(path, "%s/%s/size", dir, e->d_name)) {
            first_line(path, line, sizeof line);
            sectors = strtoull(line, NULL, 10);
        }
        maker[0] = oem[0] = value[0] = 0;
        if (FMT(path, "%s/%s/device/manfid", dir, e->d_name))
            attribute(path, maker, sizeof maker);
        if (FMT(path, "%s/%s/device/oemid", dir, e->d_name))
            attribute(path, oem, sizeof oem);
        if (FMT(path, "%s/%s/device/name", dir, e->d_name))
            attribute(path, value, sizeof value);
        fprintf(report, "card %s %.1f GB maker %s oem %s name %s\n", name,
                sectors * 512.0 / 1e9, maker[0] ? maker : "?", oem[0] ? oem : "?",
                value[0] ? value : "?");
    }
    if (d)
        closedir(d);

    struct statvfs fs;
    at(path, sizeof path, DATA);
    if (!statvfs(path, &fs))
        fprintf(report, "BIRD-DATA free %llu of %llu MiB\n",
                (unsigned long long)fs.f_bavail * fs.f_frsize / 1048576,
                (unsigned long long)fs.f_blocks * fs.f_frsize / 1048576);

    at(dir, sizeof dir, "/sys/class/power_supply");
    d = opendir(dir);
    while (d && (e = readdir(d))) {
        char capacity[32], status[32];
        if (e->d_name[0] == '.' || !FMT(path, "%s/%s/type", dir, e->d_name))
            continue;
        attribute(path, value, sizeof value);
        if (strcmp(value, "Battery"))
            continue;
        capacity[0] = status[0] = 0;
        if (FMT(path, "%s/%s/capacity", dir, e->d_name))
            attribute(path, capacity, sizeof capacity);
        if (FMT(path, "%s/%s/status", dir, e->d_name))
            attribute(path, status, sizeof status);
        fprintf(report, "battery %s%% %s\n", capacity[0] ? capacity : "?",
                status[0] ? status : "?");
        break;
    }
    if (d)
        closedir(d);

    at(path, sizeof path, "/sys/class/thermal/thermal_zone0/temp");
    first_line(path, line, sizeof line);
    if (line[0])
        fprintf(report, "cpu %.1f C\n", strtol(line, NULL, 10) / 1000.0);
    at(path, sizeof path, "/proc/uptime");
    first_line(path, line, sizeof line);
    if (line[0])
        fprintf(report, "uptime %ld s\n", strtol(line, NULL, 10));
}

/* birdOS's own choices on the card, read the way their owners read them. */
static void put_settings(const char *release)
{
    char path[512], buf[64];
    ssize_t n;

    at(path, sizeof path, STATE "/battery-policy");
    n = small_file(path, buf, 6);
    if (n == -1)
        fprintf(report, "charge limit 80%% (default), USB passthrough off\n");
    else if (n == 4 && buf[0] == 'B' && buf[1] == '1' && (unsigned char)buf[2] >= 50 &&
             (unsigned char)buf[2] <= 100 && (unsigned char)buf[2] % 5 == 0 &&
             (unsigned char)buf[3] <= 1)
        fprintf(report, "charge limit %d%%, USB passthrough %s\n", (unsigned char)buf[2],
                buf[3] ? "on" : "off");
    else
        fprintf(report, "battery settings unreadable\n");

    /* bird-menu-dim.h: only "D10" turns it off. */
    at(path, sizeof path, STATE "/menu-dim");
    n = small_file(path, buf, 5);
    fprintf(report, "menu dimming %s\n",
            n == 3 && !memcmp(buf, "D10", 3) ? "off" : n == -1 ? "on (default)" : "on");

    /* bird-perf.h: anything but these two words is balanced. */
    at(path, sizeof path, STATE "/power-mode");
    n = small_file(path, buf, 16);
    buf[strcspn(buf, "\n")] = 0;
    fprintf(report, "power mode %s\n",
            n >= 0 && (!strcmp(buf, "performance") || !strcmp(buf, "saver")) ? buf
            : n == -1 ? "balanced (default)" : "balanced");

    at(path, sizeof path, STATE "/save-profile");
    n = small_file(path, buf, 32);
    buf[strcspn(buf, "\n")] = 0;
    fprintf(report, "save folders %s\n",
            n == -1 ? "next to the games (legacy)"
            : !strcmp(buf, "bird-saves-v1") ? "Saves and States (bird-saves-v1)" : "unknown version");

    /* Only the switch, never a device. */
    char line[4096];
    int bluetooth = 0;
    at(path, sizeof path, SETTINGS);
    FILE *f = fopen(path, "re");
    while (f && fgets(line, sizeof line, f))
        if (!strncmp(line, "controllers.bluetooth.enabled=", 30))
            bluetooth = line[30] == '1' && (line[31] == '\n' || !line[31]);
    if (f)
        fclose(f);
    fprintf(report, "bluetooth %s\n", bluetooth ? "on" : "off");

    /* The optional parts this card has (docs/CHOICES.md). */
    char dir[512];
    int packs = 0;
    fprintf(report, "packs");
    if (FMT(dir, "%s%s/Bird/runtime/%s/packs", root, DATA, release)) {
        DIR *d = opendir(dir);
        struct dirent *e;
        while (d && (e = readdir(d))) {
            size_t len = strlen(e->d_name);
            char name[64];
            if (e->d_name[0] == '.' || len < 9 || len > 60 ||
                strcmp(e->d_name + len - 9, ".birdpack"))
                continue;
            e->d_name[len - 9] = 0;
            bird_plain(name, sizeof name, e->d_name);
            fprintf(report, " %s", name);
            packs++;
        }
        if (d)
            closedir(d);
    }
    fprintf(report, "%s\n", packs ? "" : " none");
}

/* Newest crash directories first, by the time the collector wrote them. */
static void put_crashes(void)
{
    struct entry { char name[64]; time_t when; } list[64];
    int count = 0;
    char crash[256], path[512];
    struct stat st;
    at(crash, sizeof crash, LOG "/crash");
    DIR *d = opendir(crash);
    struct dirent *e;
    while (d && (e = readdir(d)) && count < 64) {
        if (e->d_name[0] == '.' || strlen(e->d_name) >= sizeof list[0].name ||
            !FMT(path, "%s/%s", crash, e->d_name) || stat(path, &st) || !S_ISDIR(st.st_mode))
            continue;
        strcpy(list[count].name, e->d_name);
        list[count++].when = st.st_mtime;
    }
    if (d)
        closedir(d);
    for (int i = 0; i < count; i++)
        for (int j = i + 1; j < count; j++)
            if (list[j].when > list[i].when ||
                (list[j].when == list[i].when && strcmp(list[j].name, list[i].name) > 0)) {
                struct entry t = list[i];
                list[i] = list[j];
                list[j] = t;
            }
    if (!count)
        fprintf(report, "(none)\n");
    for (int i = 0; i < count && i < KEEP; i++) {
        char name[64];
        bird_plain(name, sizeof name, list[i].name);
        fprintf(report, "-- %s --\n", name);
        if (FMT(path, "%s/%s/summary", crash, list[i].name))
            put_file_tail(path, 2048);
    }
    if (!count)
        return;
    /* The newest one's records: the kernel's last words. */
    char dir[512];
    if (!FMT(dir, "%s/%s", crash, list[0].name) || !(d = opendir(dir)))
        return;
    int files = 0;
    while ((e = readdir(d)) && files < 4) {
        char name[64];
        if (e->d_name[0] == '.' || !strcmp(e->d_name, "summary") ||
            strlen(e->d_name) >= sizeof name || !FMT(path, "%s/%s", dir, e->d_name))
            continue;
        bird_plain(name, sizeof name, e->d_name);
        section(name);
        put_file_tail(path, RECORD_TAIL);
        files++;
    }
    closedir(d);
}

static void put_kernel_messages(void)
{
    char path[512];
    if (root[0]) {
        /* Tests give the kernel's ring as a file. */
        at(path, sizeof path, "/proc/kmsg-all");
        put_file_tail(path, KERNEL_TAIL);
        return;
    }
    int size = klogctl(10, NULL, 0);
    char *buf = size > 0 ? malloc(size + 1) : NULL;
    int n = buf ? klogctl(3, buf, size) : -1;
    if (n < 0)
        fprintf(report, "(unavailable)\n");
    else if (n > KERNEL_TAIL)
        put_text(buf + n - KERNEL_TAIL, KERNEL_TAIL, 1);
    else
        put_text(buf, n, 0);
    free(buf);
}

static int report_main(void)
{
    char path[512], reports[256], tmp[512], line[4096], name[32], *release = NULL;

    at(path, sizeof path, CMDLINE);
    first_line(path, line, sizeof line);
    for (char *next = line, *arg; (arg = strsep(&next, " "));)
        if (!strncmp(arg, "bird_release=", 13))
            release = arg + 13;
    char build[80];
    bird_plain(build, sizeof build, release ? release : "unknown");

    at(reports, sizeof reports, REPORTS);
    at(path, sizeof path, DATA "/Bird");
    if ((mkdir(path, 0755) && errno != EEXIST) || (mkdir(reports, 0755) && errno != EEXIST)) {
        perror("bird-crashlog report: folder");
        return 1;
    }
    /* Never replace an earlier report: number after the highest one. */
    unsigned next = 1;
    DIR *d = opendir(reports);
    struct dirent *e;
    while (d && (e = readdir(d))) {
        unsigned number;
        char tail[8];
        if (sscanf(e->d_name, "report-%u.tx%7s", &number, tail) == 2 && !strcmp(tail, "t") &&
            number >= next && number < MAX_REPORTS)
            next = number + 1;
    }
    if (d)
        closedir(d);

    if (!FMT(tmp, "%s/report.tmp", reports) || !(report = fopen(tmp, "we"))) {
        perror("bird-crashlog report: create");
        return 1;
    }
    fprintf(report, "birdOS problem report\n"
                    "Game, file and network names, addresses and serial numbers are left out.\n\n");
    put_console(build);
    section("settings");
    put_settings(build);
    section("last restart");
    at(path, sizeof path, LOG "/last-restart.txt");
    put_file_tail(path, 4096);
    section("crashes");
    put_crashes();
    section("kernel messages, this start");
    put_kernel_messages();
    section("menu log, this start");
    at(path, sizeof path, MENU_LOG);
    put_file_tail(path, MENU_TAIL);

    int ok = !ferror(report) && !fflush(report) && !fsync(fileno(report));
    if (fclose(report) || !ok) {
        perror("bird-crashlog report: write");
        unlink(tmp);
        return 1;
    }
    /* RENAME_NOREPLACE: an existing report always stays as it was. */
    for (;; next++) {
        if (next >= MAX_REPORTS || !FMT(name, "report-%02u.txt", next) ||
            !FMT(path, "%s/%s", reports, name)) {
            unlink(tmp);
            return 1;
        }
        long r = syscall(SYS_renameat2, AT_FDCWD, tmp, AT_FDCWD, path, 1 /* RENAME_NOREPLACE */);
        if (r && (errno == EINVAL || errno == ENOSYS)) {
            struct stat st;
            if (!lstat(path, &st))
                continue;
            r = rename(tmp, path);
        }
        if (!r)
            break;
        if (errno != EEXIST) {
            perror("bird-crashlog report: rename");
            unlink(tmp);
            return 1;
        }
    }
    int fd = open(reports, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (fd >= 0) {
        fsync(fd);
        close(fd);
    }
    printf("Bird/reports/%s\n", name);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc >= 2 && !strcmp(argv[1], "report")) {
        if (argc > 3 || (argc == 3 && strlen(argv[2]) >= sizeof root)) {
            fprintf(stderr, "usage: bird-crashlog report [ROOT]\n");
            return 2;
        }
        if (argc == 3)
            strcpy(root, argv[2]);
        return report_main();
    }
    if (argc > 2 || (argc == 2 && strlen(argv[1]) >= sizeof root)) {
        fprintf(stderr, "usage: bird-crashlog [ROOT]\n");
        return 2;
    }
    if (argc == 2)
        strcpy(root, argv[1]);

    started();
    power_key();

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
    int damaged[MAX_RECORDS] = {0};
    int records = 0, dmesg = 0, panic = 0, console = 0, notice = 0, lost = 0;
    DIR *d = opendir(pstore);
    struct dirent *e;
    while (d && (e = readdir(d)) && records < MAX_RECORDS) {
        if (e->d_name[0] == '.' || strlen(e->d_name) >= sizeof names[0])
            continue;
        strcpy(names[records++], e->d_name);
        if (!FMT(path, "%s/%s", pstore, e->d_name))
            continue;
        /* A known last line is evidence even in a record with damage. */
        int intact = readable(path), known = 0;
        if (!strncmp(e->d_name, "dmesg-", 6)) {
            int panicked = has(path, "Kernel panic - not syncing");
            panic |= panicked;
            known = panicked || has(path, "Internal error: ");
            dmesg += known || intact;
        } else if (!strncmp(e->d_name, "console-", 8)) {
            if (has(path, "reboot: Restarting system") || has(path, "reboot: Power down"))
                notice = known = 1;
            else if (has(path, "sysrq: Resetting"))
                notice = 2, known = 1;
            console += known || intact;
        }
        if (!known && !intact)
            damaged[records - 1] = ++lost;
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

    /* RAM says more than the card when it survived, but a console without an
     * ending does not outrank a clean note: its last lines can be missing. */
    const char *kind;
    if (dmesg)
        kind = panic ? "kernel-panic" : "kernel-oops";
    else if (oops)
        kind = "kernel-oops";
    else if (notice == 1)
        kind = "clean-restart";
    else if (notice == 2)
        kind = "sysrq-reset";
    else if (clean)
        kind = "clean-restart";
    else if (console)
        kind = "reset-without-notice";
    else if (running)
        kind = "ended-without-shutdown";
    else if (lost)
        kind = "unknown";
    else
        kind = "no-record";

    char summary[1024];
    int len = snprintf(summary, sizeof summary,
                       "birdOS %.64s\nkind %s\nboot %s\nbefore %s\nbackend %s\npmic %s\nrecords",
                       release, kind, boot, running || clean ? note : "unknown", backend, pmic);
    for (int i = 0; i < records && len < (int)sizeof summary; i++)
        len += snprintf(summary + len, sizeof summary - len, " %s%s", names[i],
                        damaged[i] ? " (unreadable)" : "");
    if (len < (int)sizeof summary)
        snprintf(summary + len, sizeof summary - len, "\n");

    int status = 0;
    if (mkdir(log, 0755) && errno != EEXIST) {
        perror("bird-crashlog: log");
        return 1;
    }
    /* An unexpected ending keeps every readable record, fsynced, before RAM is
     * freed. */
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
            if (damaged[i])
                continue;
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
