/* bird-dev: the built-in devices' udev records at boot, udevd later.
 *
 * The menu, a game, audio and the battery read a few udev records through
 * libudev and libinput. Their devices are fixed on the RG34XX-SP, so the
 * records are recorded once (dev-table.txt) and written here after each
 * is checked against sysfs and /dev. udevd then runs only around device
 * events: the deferred coldplug, a USB or Bluetooth device.
 *
 *   bird-dev restore   write the records, or run udevd and its trigger
 *                      as before when any record no longer matches
 *   bird-dev watch     start udevd for a device event and stop it again once
 *                      devices are quiet and only built-in ones remain
 *                      A card in the second slot has its own service
 *   bird-dev hosts     load the USB host drivers, once applications are ready
 *   bird-dev udevd     start udevd and return once it answers
 *
 * BIRD_DEV_ROOT prefixes /sys, /dev and /run for tests.
 * See docs/SUPERVISOR.md, device events.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <linux/netlink.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct dev_record {
    const char *id, *path, *node, *data, *tags, *links;
};
#ifdef BIRD_DEV_TABLE
#include BIRD_DEV_TABLE
#else
#include "bird-dev-table.generated.h"
#endif

/* The USB hosts whose drivers the boot trigger used to load, and whose
 * devices udevd takes over. */
static const char *const usb_hosts[] = {
    "/sys/bus/platform/devices/5101000.usb",
    "/sys/bus/platform/devices/5101400.usb",
    "/sys/bus/platform/devices/musb-hdrc.2.auto",
};

/* What the trigger did before the table, for a record that no longer
 * matches. */
static char *boot_trigger[] = {
    "udevadm", "trigger", "--settle", "--type=all", "--action=add", "--subsystem-match=input",
    "--subsystem-match=drm", "--subsystem-match=sound", "--subsystem-match=graphics",
    "--subsystem-match=power_supply", NULL,
};

static const char *root = "";

static void at(char *out, size_t size, const char *a, const char *b)
{
    if ((size_t)snprintf(out, size, "%s%s%s", root, a, b ? b : "") >= size) {
        fprintf(stderr, "bird-dev: path too long: %s%s\n", a, b ? b : "");
        exit(1);
    }
}

static bool record_matches(const struct dev_record *r)
{
    char path[512], link[512];
    struct stat st;
    if (r->id[0] == '+') {
        at(path, sizeof path, "/sys", r->path);
        return stat(path, &st) == 0 && S_ISDIR(st.st_mode);
    }
    unsigned major, minor;
    if (sscanf(r->id, "c%u:%u", &major, &minor) != 2) return false;
    char number[32];
    snprintf(number, sizeof number, "/sys/dev/char/%u:%u", major, minor);
    at(path, sizeof path, number, NULL);
    ssize_t n = readlink(path, link, sizeof link - 1);
    if (n <= 0) return false;
    link[n] = 0;
    const char *devices = strstr(link, "/devices/");
    if (!devices || strcmp(devices, r->path)) return false;
    at(path, sizeof path, "/dev/", r->node);
    return stat(path, &st) == 0 && S_ISCHR(st.st_mode) && st.st_rdev == makedev(major, minor);
}

static void make_dir(const char *path)
{
    if (mkdir(path, 0755) && errno != EEXIST) {
        fprintf(stderr, "bird-dev: mkdir %s: %s\n", path, strerror(errno));
        exit(1);
    }
}

static void make_parents(char *path, size_t from)
{
    for (char *p = path + from; (p = strchr(p + 1, '/')); ) {
        *p = 0;
        make_dir(path);
        *p = '/';
    }
}

static void write_whole(const char *path, const char *head, const char *body, mode_t mode)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, mode);
    size_t a = strlen(head), b = strlen(body);
    if (fd < 0 || write(fd, head, a) != (ssize_t)a || write(fd, body, b) != (ssize_t)b || close(fd)) {
        fprintf(stderr, "bird-dev: write %s: %s\n", path, strerror(errno));
        exit(1);
    }
}

/* Each tag or link is one line of a record's list. */
static const char *next_line(const char *p, char *out, size_t size)
{
    const char *end = strchr(p, '\n');
    size_t n = (size_t)(end - p);
    if (n >= size) n = size - 1;
    memcpy(out, p, n);
    out[n] = 0;
    return end + 1;
}

static void write_record(const struct dev_record *r, const char *stamp)
{
    char path[512], item[256];
    at(path, sizeof path, "/run/udev/data/", r->id);
    write_whole(path, stamp, r->data, 0644);
    for (const char *p = r->tags; *p; ) {
        p = next_line(p, item, sizeof item);
        at(path, sizeof path, "/run/udev/tags/", item);
        make_dir(path);
        size_t len = strlen(path);
        snprintf(path + len, sizeof path - len, "/%s", r->id);
        int fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0444);
        if (fd >= 0) close(fd);
        else if (errno != EEXIST) {
            fprintf(stderr, "bird-dev: tag %s: %s\n", path, strerror(errno));
            exit(1);
        }
    }
    for (const char *p = r->links; *p; ) {
        p = next_line(p, item, sizeof item);
        char target[256] = "", temp[560];
        for (const char *s = item; (s = strchr(s, '/')); s++) strcat(target, "../");
        strcat(target, r->node);
        at(path, sizeof path, "/dev/", item);
        make_parents(path, strlen(root) + 4);
        snprintf(temp, sizeof temp, "%s.bird-dev", path);
        unlink(temp);
        if (symlink(target, temp) || rename(temp, path)) {
            fprintf(stderr, "bird-dev: link %s: %s\n", path, strerror(errno));
            exit(1);
        }
    }
}

static bool run(char *const argv[])
{
    pid_t pid = fork();
    if (pid == 0) {
        execvp(argv[0], argv);
        _exit(127);
    }
    int status;
    return pid > 0 && waitpid(pid, &status, 0) == pid && WIFEXITED(status) && !WEXITSTATUS(status);
}

static long long monotonic_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

/* udevd listens for kernel events before it creates its control socket,
 * so a trigger after this reaches it. Its socket file outlives a stopped
 * udevd, and a probe connection would sit in the new one's backlog, so ask
 * with the ping itself until it is answered. */
static bool start_udevd(void)
{
    static char *const start[] = { "systemctl", "start", "systemd-udevd", NULL };
    static char *const ping[] = { "udevadm", "control", "--ping", "-t", "1", NULL };
    if (!run(start)) {
        fprintf(stderr, "bird-dev: systemctl start systemd-udevd failed\n");
        return false;
    }
    long long end = monotonic_ms() + 10000;
    while (!run(ping)) {
        if (monotonic_ms() > end) return false;
        usleep(5000);
    }
    return true;
}

static int exec_after_udevd(char *const argv[])
{
    if (!start_udevd()) return 1;
    execvp(argv[0], argv);
    fprintf(stderr, "bird-dev: %s: %s\n", argv[0], strerror(errno));
    return 1;
}

static int restore(void)
{
    for (int i = 0; i < DEV_TABLE_COUNT; i++)
        if (!record_matches(&dev_table[i])) {
            fprintf(stderr, "bird-dev: %s no longer matches %s; starting udevd\n",
                    dev_table[i].id, dev_table[i].path);
            return exec_after_udevd(boot_trigger);
        }
    char path[512], stamp[48];
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    snprintf(stamp, sizeof stamp, "I:%llu\n",
             (unsigned long long)now.tv_sec * 1000000ULL + (unsigned long long)now.tv_nsec / 1000);
    at(path, sizeof path, "/run/udev", NULL); make_dir(path);
    at(path, sizeof path, "/run/udev/data", NULL); make_dir(path);
    at(path, sizeof path, "/run/udev/tags", NULL); make_dir(path);
    for (int i = 0; i < DEV_TABLE_COUNT; i++) write_record(&dev_table[i], stamp);
    return 0;
}

/* A USB device other than a root hub ("1-1", not "usb1" or "1-0:1.0"). */
static bool usb_device_name(const char *name)
{
    return strchr(name, '-') && !strchr(name, ':');
}

static bool usb_device_present(void)
{
    char path[512];
    at(path, sizeof path, "/sys/bus/usb/devices", NULL);
    DIR *dir = opendir(path);
    if (!dir) return false;
    bool found = false;
    for (struct dirent *e; !found && (e = readdir(dir)); ) found = usb_device_name(e->d_name);
    closedir(dir);
    return found;
}

/* Devices that reported before udevd listened, as udevadm wants them. Nothing
 * repeats a report, so udevd is told of them once it answers, each with the
 * devices below it. */
#define PARENT "--parent-match="
static char missed[12][512];
static int missed_count;

static void replay_missed(void)
{
    char *argv[16] = { "udevadm", "trigger", "--action=add" }, path[512];
    int argc = 3;
    for (int i = 0; i < missed_count; i++) {
        at(path, sizeof path, missed[i] + strlen(PARENT), NULL);
        if (!access(path, F_OK)) argv[argc++] = missed[i]; /* else it left again */
    }
    missed_count = 0;
    if (argc == 3 || run(argv) || argc == 4) return;
    /* udevadm does nothing when one of them left just now. */
    for (int i = 3; i < argc; i++)
        run((char *[]){ argv[0], argv[1], argv[2], argv[i], NULL });
}

static void remember(const char *syspath)
{
    if (strncmp(syspath, "/sys/devices/", 13)) return;
    for (int i = 0; i < missed_count; i++) {
        const char *known = missed[i] + strlen(PARENT);
        size_t n = strlen(known);
        if (!strncmp(syspath, known, n) && (!syspath[n] || syspath[n] == '/')) return;
    }
    if (missed_count == sizeof missed / sizeof *missed) replay_missed();
    snprintf(missed[missed_count++], sizeof *missed, PARENT "%s", syspath);
}

static void remember_hosts(void)
{
    char path[512], real[PATH_MAX];
    for (size_t i = 0; i < sizeof usb_hosts / sizeof *usb_hosts; i++) {
        at(path, sizeof path, usb_hosts[i], NULL);
        if (realpath(path, real)) remember(real + strlen(root));
    }
}

static int load_host_drivers(void)
{
    static char aliases[3][256];
    char *argv[8] = { "modprobe", "-b", "-a" };
    int argc = 3;
    for (size_t i = 0; i < sizeof usb_hosts / sizeof *usb_hosts; i++) {
        char path[512];
        at(path, sizeof path, usb_hosts[i], "/modalias");
        int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        ssize_t n = read(fd, aliases[i], sizeof aliases[i] - 1);
        close(fd);
        if (n <= 0) continue;
        aliases[i][n] = 0;
        aliases[i][strcspn(aliases[i], "\n")] = 0;
        argv[argc++] = aliases[i];
    }
    return argc > 3 && !run(argv);
}

static const char *uevent_value(const char *buf, size_t len, const char *key)
{
    size_t k = strlen(key);
    for (size_t i = strlen(buf) + 1; i < len; i += strlen(buf + i) + 1)
        if (!strncmp(buf + i, key, k) && buf[i + k] == '=') return buf + i + k + 1;
    return "";
}

static bool udevd_active(void)
{
    static char *const query[] = { "systemctl", "is-active", "--quiet", "systemd-udevd", NULL };
    return run(query);
}

/* An input device that is not one of the built-in ones in the table:
 * a USB or Bluetooth pad, whose removal udevd must announce. */
static bool extra_input_present(void)
{
    char path[512];
    at(path, sizeof path, "/sys/class/input", NULL);
    DIR *dir = opendir(path);
    if (!dir) return false;
    bool found = false;
    for (struct dirent *e; !found && (e = readdir(dir)); ) {
        if (strncmp(e->d_name, "input", 5)) continue;
        found = true;
        for (int i = 0; i < DEV_TABLE_COUNT && found; i++)
            if (!strncmp(dev_table[i].id, "+input:", 7) && !strcmp(dev_table[i].id + 7, e->d_name))
                found = false;
    }
    closedir(dir);
    return found;
}

/* udevd may stop once its queue is empty and no device it would have to
 * announce the removal of is present. */
static bool udevd_can_stop(void)
{
    static char *const settled[] = { "udevadm", "settle", "-t", "0", NULL };
    return !usb_device_present() && !extra_input_present() && run(settled);
}

static void stop_udevd(void)
{
    static char *const stop[] = { "systemctl", "stop", "systemd-udevd", NULL };
    fprintf(stderr, "bird-dev: devices quiet; stopping udevd\n");
    run(stop);
    for (int i = 0; i < 2000 && udevd_active(); i++) usleep(10000);
}

/* udevd is stopped: remove the record of a device that went away, as
 * udevd would. Its links and tags are named in the record. */
/* The record's name, as udev's device ID: c/b MAJOR:MINOR, n IFINDEX or
 * +SUBSYSTEM:NAME. BUF is the whole event, ACTION@DEVPATH first. */
static bool record_path(const char *buf, size_t len, char *id, size_t id_size, char *path, size_t size)
{
    const char *subsystem = uevent_value(buf, len, "SUBSYSTEM"), *major = uevent_value(buf, len, "MAJOR");
    const char *name = strrchr(buf, '/');
    if (*major)
        snprintf(id, id_size, "%c%s:%s", strcmp(subsystem, "block") ? 'c' : 'b', major,
                 uevent_value(buf, len, "MINOR"));
    else if (!strcmp(subsystem, "net"))
        snprintf(id, id_size, "n%s", uevent_value(buf, len, "IFINDEX"));
    else if (name)
        snprintf(id, id_size, "+%s:%s", subsystem, name + 1);
    else
        return false;
    at(path, size, "/run/udev/data/", id);
    return true;
}

static void forget(const char *buf, size_t len)
{
    char id[160], path[512], item[256];
    if (!record_path(buf, len, id, sizeof id, path, sizeof path)) return;
    FILE *f = fopen(path, "re");
    if (!f) return;
    while (fgets(item, sizeof item, f)) {
        item[strcspn(item, "\n")] = 0;
        char target[512];
        if (!strncmp(item, "S:", 2)) {
            at(target, sizeof target, "/dev/", item + 2);
            unlink(target);
        } else if (!strncmp(item, "G:", 2)) {
            at(target, sizeof target, "/run/udev/tags/", item + 2);
            size_t n = strlen(target);
            snprintf(target + n, sizeof target - n, "/%s", id);
            unlink(target);
        }
    }
    fclose(f);
    unlink(path);
    fprintf(stderr, "bird-dev: %s removed while udevd was stopped\n", id);
}

static bool wake_udevd(const char *why)
{
    fprintf(stderr, "bird-dev: %s; starting udevd\n", why);
    return start_udevd();
}


/* A card went in or out of the second slot (docs/SECOND_CARD.md). While the
 * boot's own work goes on, its service still waits for its turn. */
#ifndef SECOND_SLOT
#define SECOND_SLOT "/4022000.mmc/"
#endif
static void second_card(void)
{
    static char *const settle[] = { "systemctl", "--no-block", "restart", "bird-second-card", NULL };
    run(settle);
}

/* A TV was unplugged (docs/HDMI.md). A lid that was shut while the TV had the
 * picture did nothing then, and nobody would ask again: the panel would shine
 * behind it. Say that it is still shut. Standby looks at the TV itself and
 * stays with the sleep for as long as it lasts, so it runs on its own. */
static void picture_moved(void)
{
    static char program[512];
    static char *const close_lid[] = { program, "lid", "still", NULL };
    char flag[512];
    at(flag, sizeof flag, "/run/lid-closed.flag", NULL);
    if (access(flag, F_OK)) return;
    at(program, sizeof program, "/flash/bird/bird-suspend.sh", NULL);
    pid_t pid = fork();
    if (pid == 0) {
        setsid();
        if (fork() == 0) execv(program, close_lid);
        _exit(0);
    }
    while (pid > 0 && waitpid(pid, NULL, 0) < 0 && errno == EINTR) { }
}

/* The Wi-Fi chip's own slot. The chip answers 0.2 s after the slot gets power,
 * and since the start is this short that is after the watcher listens. Its
 * drivers are read from the card, in the way of a game somebody opens at once.
 * The deferred coldplug asks for the chip anyway. So before udevd's first run
 * its report is no news. Later it is: a radio that was missed comes back
 * (bird-network.sh). udevd's socket file stays when it stops. */
#ifndef RADIO_SLOT
#define RADIO_SLOT "/4021000.mmc/"
#endif
static bool before_first_run(void)
{
    char path[512];
    at(path, sizeof path, "/run/udev/control", NULL);
    return access(path, F_OK);
}

/* So can what "bird-dev hosts" makes by itself: the drivers, which no rule is about, and
 * each port's own hub ("usb1") with its one part ("1-0:1.0"). udevd with its rules and its
 * library is 1.5 MB from the card. The coldplug asks for USB too. */
static bool own_hub(const char *syspath, const char *subsystem)
{
    const char *name = strrchr(syspath, '/');
    return name && !strcmp(subsystem, "usb") && (!strncmp(name, "/usb", 4) || strstr(name, "-0:"));
}

/* Quiet time, not counting battery reports, before udevd stops. */
#ifndef QUIET_MS
#define QUIET_MS 30000
#endif

static int watch(void)
{
    int fd = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC, NETLINK_KOBJECT_UEVENT);
    struct sockaddr_nl address = { .nl_family = AF_NETLINK, .nl_groups = 1 };
    int size = 1 << 20;
    if (fd < 0 || bind(fd, (struct sockaddr *)&address, sizeof address)) {
        /* Without events udevd has to stay. */
        fprintf(stderr, "bird-dev: uevent socket: %s\n", strerror(errno));
        return start_udevd() ? 0 : 1;
    }
    setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &size, sizeof size);
    /* BEHIND: udevd answers, but reports from before that may still be in the
     * socket. Those are remembered and replayed together. */
    bool up = udevd_active(), behind = false;
    if (!up && usb_device_present() && wake_udevd("USB device found")) {
        remember_hosts();
        up = behind = true;
    }
    long long last = monotonic_ms();
    char buf[8192];
    for (;;) {
        struct pollfd p = { .fd = fd, .events = POLLIN };
        int timeout = -1;
        if (behind) {
            timeout = 0;
        } else if (up) {
            long long left = last + QUIET_MS - monotonic_ms();
            timeout = left > 0 ? (int)left : 0;
        }
        int ready = poll(&p, 1, timeout);
        if (ready < 0 && errno != EINTR) {
            fprintf(stderr, "bird-dev: poll: %s\n", strerror(errno));
            return 1;
        }
        if (ready == 0 && behind) {
            replay_missed();
            behind = false;
            last = monotonic_ms();
            continue;
        }
        if (ready == 0) {
            if (udevd_can_stop()) {
                stop_udevd();
                up = false;
            } else {
                last = monotonic_ms();
            }
            continue;
        }
        if (ready < 0) continue;
        ssize_t n = recv(fd, buf, sizeof buf - 1, 0);
        if (n < 0) {
            if (errno != ENOBUFS) continue;
            second_card();
            if (behind || (!up && wake_udevd("events lost"))) {
                /* Replay what may have arrived, as the deferred coldplug does. */
                static char *const all[] = { "udevadm", "trigger", "--action=add", "--subsystem-nomatch=input",
                                             "--subsystem-nomatch=drm", "--subsystem-nomatch=sound",
                                             "--subsystem-nomatch=graphics",
                                             "--subsystem-nomatch=power_supply", NULL };
                run(all);
                remember_hosts();
                replay_missed();
                up = true;
                behind = false;
                last = monotonic_ms();
            }
            continue;
        }
        buf[n] = 0;
        char *at_sign = strchr(buf, '@');
        if (!at_sign || !strncmp(buf, "libudev", 7)) continue;
        const char *subsystem = uevent_value(buf, (size_t)n, "SUBSYSTEM");
        if (!strcmp(subsystem, "power_supply")) continue;
        /* The menu dims and wakes the panel; each is a backlight change
         * that no rule acts on. */
        if (!strcmp(subsystem, "backlight") && !strncmp(buf, "change@", 7)) continue;
        /* No rule does anything for a card. Its driver is built in. */
        if (!strcmp(subsystem, "bdi")) continue;
        if (!strcmp(subsystem, "drm") && !strncmp(buf, "change@", 7) &&
            !*uevent_value(buf, (size_t)n, "SYNTH_UUID"))
            picture_moved();
        if (strstr(buf, SECOND_SLOT)) {
            /* The coldplug's replay carries SYNTH_UUID and is no news. */
            if (!strcmp(uevent_value(buf, (size_t)n, "DEVTYPE"), "disk") && strncmp(buf, "change@", 7) &&
                !*uevent_value(buf, (size_t)n, "SYNTH_UUID"))
                second_card();
            continue;
        }
        bool first = before_first_run();
        if (first && (strstr(buf, RADIO_SLOT) || !strcmp(subsystem, "drivers"))) continue;
        bool replay = *uevent_value(buf, (size_t)n, "SYNTH_UUID");
        bool stopped = !up && !udevd_active();
        if (!stopped && (replay || (up && !behind))) {
            up = true;
            last = monotonic_ms();
            continue;
        }
        size_t verb = (size_t)(at_sign - buf);
        char syspath[PATH_MAX], id[160], record[512];
        snprintf(syspath, sizeof syspath, "/sys%s", at_sign + 1);
        bool add = verb == 3 && !strncmp(buf, "add", 3) && strcmp(subsystem, "module");
        bool change = verb == 6 && !strncmp(buf, "change", 6) &&
                      record_path(buf, (size_t)n, id, sizeof id, record, sizeof record) &&
                      !access(record, F_OK);
        if (!add && !change) {
            if (stopped && verb == 6 && !strncmp(buf, "remove", 6)) forget(buf, (size_t)n);
            continue;
        }
        if (add) remember(syspath);
        /* Remembered, for a device at this port that comes before the coldplug. */
        if (first && !up && add && own_hub(syspath, subsystem)) continue;
        /* When someone else (the deferred coldplug) is starting it, this waits
         * for its answer. */
        if (!up && !(stopped ? wake_udevd(syspath) : start_udevd())) continue;
        if (change) {
            static char *argv[] = { "udevadm", "trigger", "--action=change", NULL, NULL };
            argv[3] = syspath;
            run(argv);
        }
        up = behind = true;
        last = monotonic_ms();
    }
}

int main(int argc, char **argv)
{
    const char *r = getenv("BIRD_DEV_ROOT");
    if (r) root = r;
    if (argc == 2 && !strcmp(argv[1], "restore")) return restore();
    if (argc == 2 && !strcmp(argv[1], "watch")) return watch();
    if (argc == 2 && !strcmp(argv[1], "hosts")) return load_host_drivers();
    if (argc == 2 && !strcmp(argv[1], "udevd")) return start_udevd() ? 0 : 1;
    fprintf(stderr, "usage: bird-dev restore|watch|hosts|udevd\n");
    return 2;
}
