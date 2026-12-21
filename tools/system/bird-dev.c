/* bird-dev: the built-in devices' udev records at boot, udevd later.
 *
 * The menu, a game, audio and the battery read a few udev records through
 * libudev and libinput. Their devices are fixed on the RG34XX-SP, so the
 * records are recorded once (dev-table.txt) and written here after each
 * is checked against sysfs and /dev. udevd then starts after the menu or
 * a queued game, or at once when a USB device appears.
 *
 *   bird-dev restore   write the records, or run udevd and its trigger
 *                      as before when any record no longer matches
 *   bird-dev watch     load the USB host drivers, then hand over to udevd
 *                      at the first USB device; exits when udevd runs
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

static bool udevd_running(void)
{
    char path[512];
    at(path, sizeof path, "/run/udev/control", NULL);
    return access(path, F_OK) == 0;
}

/* udevd listens for kernel events before it creates its control socket,
 * so a trigger after this reaches it. */
static bool start_udevd(void)
{
    static char *const start[] = { "systemctl", "start", "systemd-udevd", NULL };
    static char *const ping[] = { "udevadm", "control", "--ping", "-t", "10", NULL };
    if (!run(start)) {
        fprintf(stderr, "bird-dev: systemctl start systemd-udevd failed\n");
        return false;
    }
    for (int i = 0; i < 1000 && !udevd_running(); i++) usleep(10000);
    return run(ping);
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

static int hand_over(void)
{
    static char matches[3][PATH_MAX + 16];
    char *argv[8] = { "udevadm", "trigger", "--action=add" }, real[PATH_MAX], path[512];
    int argc = 3;
    for (size_t i = 0; i < sizeof usb_hosts / sizeof *usb_hosts; i++) {
        at(path, sizeof path, usb_hosts[i], NULL);
        if (!realpath(path, real)) continue;
        snprintf(matches[i], sizeof matches[i], "--parent-match=%s", real + strlen(root));
        argv[argc++] = matches[i];
    }
    fprintf(stderr, "bird-dev: USB device found; starting udevd\n");
    return exec_after_udevd(argv);
}

static void load_host_drivers(void)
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
    if (argc > 3) run(argv);
}

static const char *uevent_value(const char *buf, size_t len, const char *key)
{
    size_t k = strlen(key);
    for (size_t i = strlen(buf) + 1; i < len; i += strlen(buf + i) + 1)
        if (!strncmp(buf + i, key, k) && buf[i + k] == '=') return buf + i + k + 1;
    return "";
}

static int watch(void)
{
    if (udevd_running()) return 0;
    int fd = socket(AF_NETLINK, SOCK_DGRAM | SOCK_CLOEXEC, NETLINK_KOBJECT_UEVENT);
    struct sockaddr_nl address = { .nl_family = AF_NETLINK, .nl_groups = 1 };
    if (fd < 0 || bind(fd, (struct sockaddr *)&address, sizeof address)) {
        fprintf(stderr, "bird-dev: uevent socket: %s\n", strerror(errno));
        return hand_over();
    }
    load_host_drivers();
    if (usb_device_present()) return hand_over();
    char buf[8192];
    for (;;) {
        ssize_t n = recv(fd, buf, sizeof buf - 1, 0);
        if (n < 0) {
            if (errno == EINTR) continue;
            if (errno == ENOBUFS) {
                if (usb_device_present()) return hand_over();
                continue;
            }
            fprintf(stderr, "bird-dev: uevent: %s\n", strerror(errno));
            return hand_over();
        }
        buf[n] = 0;
        if (strncmp(buf, "add@", 4)) continue;
        const char *name = strrchr(buf, '/');
        if (name && usb_device_name(name + 1) &&
            !strcmp(uevent_value(buf, (size_t)n, "SUBSYSTEM"), "usb") &&
            !strcmp(uevent_value(buf, (size_t)n, "DEVTYPE"), "usb_device"))
            return hand_over();
    }
}

int main(int argc, char **argv)
{
    const char *r = getenv("BIRD_DEV_ROOT");
    if (r) root = r;
    if (argc == 2 && !strcmp(argv[1], "restore")) return restore();
    if (argc == 2 && !strcmp(argv[1], "watch")) return watch();
    if (argc == 2 && !strcmp(argv[1], "udevd")) return start_udevd() ? 0 : 1;
    fprintf(stderr, "usage: bird-dev restore|watch|udevd\n");
    return 2;
}
