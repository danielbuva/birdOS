// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * /init of the guest in check-card-1v8.py. It does what "do=" on the kernel's command
 * line says, a list with commas, and writes a line for each step.
 *
 * After 1 MB the card is raw: 16 MB that nobody changes, then 16 MB in 256 slots that get written
 * again and again, then a file system. Every 512 bytes say which sector they are and
 * which round wrote them, so an old, a missing or a misplaced sector shows.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/gpio.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#define MB (1 << 20)
#define BASE MB                         /* the partition table's */
#define STILL (16 * MB)
#define SLOTS 256
#define SLOT 65536
#define NOTE (BASE + STILL + SLOTS * SLOT)    /* 1 MB: rounds and step, kept over a restart */
#define FILES 48
#define ATTR "/sys/block/mmcblk0/signal_1v8"

static int card = -1;
static struct { uint32_t magic, step, files, round[SLOTS]; char pad[512 * 4 - 12 - 4 * SLOTS]; } note __attribute__((aligned(4096)));
static atomic_int running, read_bad, read_err, write_err, file_err, reads, writes;
static pthread_t worker[3];
static bool with_files;

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static uint32_t mix(uint32_t x) { x ^= x >> 16; x *= 0x7feb352d; x ^= x >> 15; x *= 0x846ca68b; return x ^ x >> 16; }
static void fill(uint32_t *b, uint32_t sector, unsigned n, uint32_t round)
{
    for (; n--; sector++, b += 128) {
        uint32_t x = mix(sector * 131 + round * 7919);
        for (uint32_t i = 0; i < 128; i++) b[i] = x + i * 0x01000193;
        b[0] = sector, b[1] = round;
    }
}
static int wrong(const uint32_t *b, uint32_t sector, unsigned n, uint32_t round)
{
    uint32_t want[128];
    int bad = 0;
    for (; n--; sector++, b += 128) fill(want, sector, 1, round), bad += !!memcmp(b, want, 512);
    return bad;
}

static void *reader(void *o)
{
    uint32_t seed = 1, *b = aligned_alloc(4096, 131072);
    while (running) {
        uint32_t at = mix(seed++) % (STILL / 131072);
        if (pread(card, b, 131072, BASE + at * 131072ll) != 131072) read_err++;
        else read_bad += wrong(b, BASE / 512 + at * 256, 256, 0);
        reads++;
    }
    return free(b), NULL;
}
static void *writer(void *o)
{
    uint32_t seed = 77, *b = aligned_alloc(4096, SLOT);
    while (running) {
        uint32_t s = mix(seed++) % SLOTS, at = (BASE + STILL + s * SLOT) / 512;
        fill(b, at, SLOT / 512, note.round[s] + 1);
        if (pwrite(card, b, SLOT, at * 512ll) != SLOT) write_err++;
        else note.round[s]++;
        writes++;
    }
    return free(b), NULL;
}
static void file_name(char *name, unsigned i) { sprintf(name, "/mnt/f%u", i); }
static void *filer(void *o)
{
    static uint32_t b[65536];
    char name[32];
    while (running && with_files && note.files < FILES) {
        fill(b, 1000000 + note.files * 512, 512, 5);
        file_name(name, note.files);
        int fd = open(name, O_CREAT | O_WRONLY | O_TRUNC, 0644);
        if (fd < 0 || write(fd, b, sizeof(b)) != sizeof(b) || fsync(fd) || close(fd)) file_err++;
        else note.files++;
        usleep(20000);
    }
    return NULL;
}
static void start(void)
{
    running = 1;
    void *(*what[3])(void *) = { reader, writer, filer };
    for (int i = 0; i < 3; i++) pthread_create(&worker[i], NULL, what[i], NULL);
}
static void stop(void)
{
    if (!running) return;
    running = 0;
    for (int i = 0; i < 3; i++) pthread_join(worker[i], NULL);
}
static void keep(uint32_t step)
{
    note.magic = 0x18330001, note.step = step;
    if (pwrite(card, &note, sizeof(note), NOTE) != sizeof(note)) write_err++;
    sync();
}
static void drop(void)
{
    int fd = open("/proc/sys/vm/drop_caches", O_WRONLY);
    if (write(fd, "3", 1) != 1) perror("drop_caches");
    close(fd);
}
/* Everything that somebody was told is stored. */
static void check(void)
{
    static uint32_t b[262144] __attribute__((aligned(4096)));
    int still = 0, slots = 0, files = 0, err = 0;
    char name[32];

    sync(), drop();
    for (int i = 0; i < STILL / MB; i++) {
        if (pread(card, b, MB, BASE + i * (off_t)MB) != MB) err++;
        else still += wrong(b, (BASE + i * MB) / 512, MB / 512, 0);
    }
    for (int s = 0; s < SLOTS; s++) {
        uint32_t at = (BASE + STILL + s * SLOT) / 512;
        if (pread(card, b, SLOT, at * 512ll) != SLOT) err++;
        else slots += !!wrong(b, at, SLOT / 512, note.round[s]);
    }
    for (unsigned i = 0; with_files && i < note.files; i++) {
        file_name(name, i);
        int fd = open(name, O_RDONLY);
        if (fd < 0 || read(fd, b, 262144) != 262144) files++;
        else files += !!wrong(b, 1000000 + i * 512, 512, 5);
        close(fd);
    }
    printf("check: still %d slots %d files %d errors %d of %u files\n", still, slots, files, err, note.files);
    int fd = open("/sys/block/mmcblk0/write_errors", O_RDONLY);
    char text[32] = "";
    if (fd >= 0 && read(fd, text, 31) > 0) text[strcspn(text, "\n")] = 0;
    printf("load: %d reads %d writes, wrong %d, read errors %d, write errors %d, file errors %d, refused %s\n",
           (int)reads, (int)writes, (int)read_bad, (int)read_err, (int)write_err, (int)file_err, text);
}
static void state(const char *when)
{
    char text[128] = "none\n";
    int fd = open(ATTR, O_RDONLY);
    if (fd >= 0) { ssize_t n = read(fd, text, sizeof(text) - 1); text[n > 0 ? n : 0] = 0; close(fd); }
    printf("%s: %s", when, text);
}
static void put(const char *path, const char *value)
{
    int fd = open(path, O_WRONLY);
    if (fd < 0 || write(fd, value, strlen(value)) < 0) printf("%s: %s\n", path, strerror(errno));
    close(fd);
}
/* A pin of any port: taking one makes the pin driver write its port's voltage. */
static void pin(int number)
{
    char name[32];
    for (int i = 0; i < 4; i++) {
        struct gpiochip_info info;
        sprintf(name, "/dev/gpiochip%d", i);
        int fd = open(name, O_RDWR);
        if (fd < 0) continue;
        if (!ioctl(fd, GPIO_GET_CHIPINFO_IOCTL, &info) && strstr(info.label, "300b000")) {
            struct gpiohandle_request line = { .lineoffsets = { number }, .flags = GPIOHANDLE_REQUEST_INPUT, .lines = 1 };
            int err = ioctl(fd, GPIO_GET_LINEHANDLE_IOCTL, &line);
            printf("pin %d: %s\n", number, err ? strerror(errno) : "taken");
            if (!err) close(line.fd);
        }
        close(fd);
    }
}
static void open_card(void)
{
    for (int i = 0; i < 1000 && (card = open("/dev/mmcblk0", O_RDWR | O_DIRECT)) < 0; i++) usleep(10000);
    if (card < 0) { printf("no card\nEND\n"); pause(); }
}

int main(void)
{
    static char line[2048];
    static uint32_t b[262144] __attribute__((aligned(4096)));

    mkdir("/dev", 0755), mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/mnt", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL), mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL), mount("debugfs", "/sys/kernel/debug", "debugfs", 0, NULL);
    dup2(open("/dev/console", O_RDWR), 1), dup2(1, 2), setvbuf(stdout, NULL, _IOLBF, 0);
    struct termios quiet;
    if (!tcgetattr(1, &quiet)) quiet.c_lflag &= ~ECHO, tcsetattr(1, TCSANOW, &quiet);
    int fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, line, sizeof(line) - 1) < 0) perror("cmdline");
    char *todo = strstr(line, "do="), *step;
    todo = todo ? todo + 3 : "";
    todo[strcspn(todo, " \n")] = 0;

    open_card();
    if (pread(card, &note, sizeof(note), NOTE) != sizeof(note)) printf("no note\n");
    if (note.magic != 0x18330001) memset(&note, 0, sizeof(note)), note.magic = 0x18330001;
    printf("start %u at %.0f\n", note.step, now());
    state("state");

    for (uint32_t at = 0; (step = strsep(&todo, ",")); at++) {
        char *value = strchr(step, ':');
        if (value) *value++ = 0;
        if (at < note.step) { if (!strcmp(step, "mount")) mount("/dev/mmcblk0p1", "/mnt", "exfat", 0, "errors=remount-ro"), with_files = true; continue; }
        if (!strcmp(step, "mount")) {
            if (mount("/dev/mmcblk0p1", "/mnt", "exfat", 0, "errors=remount-ro")) perror("mount");
            else with_files = true;
        } else if (!strcmp(step, "load")) start();
        else if (!strcmp(step, "stop")) stop();
        else if (!strcmp(step, "wait")) usleep(atoi(value) * 1000);
        else if (!strcmp(step, "more")) {
            /* So many more reads and writes, however slow this computer is. */
            int r = reads + atoi(value), w = writes + atoi(value);
            for (int i = 0; i < 3000 && (reads < r || writes < w); i++) usleep(10000);
        } else if (!strcmp(step, "check")) check();
        else if (!strcmp(step, "state")) state("state");
        else if (!strcmp(step, "pin")) pin(atoi(value));
        else if (!strcmp(step, "unbind")) { umount("/mnt"), close(card); put("/sys/bus/platform/drivers/sunxi-mmc/unbind", "4020000.mmc"); }
        else if (!strcmp(step, "bind")) { put("/sys/bus/platform/drivers/sunxi-mmc/bind", "4020000.mmc"); open_card(); if (with_files) mount("/dev/mmcblk0p1", "/mnt", "exfat", 0, "errors=remount-ro"); }
        else if (!strcmp(step, "sleep")) {
            /* A character on the console wakes it. */
            put("/sys/class/tty/ttyS0/power/wakeup", "enabled");
            put("/sys/power/state", value);
            printf("awake\n");
        }
        else if (!strcmp(step, "speed")) {
            double t = now();
            for (int i = 0; i < 16; i++) if (pread(card, b, MB, BASE + i * (off_t)MB) != MB) printf("speed: error\n");
            printf("speed: %.1f MB/s in emulated time\n", 16e3 * MB / 1e6 / (now() - t));
        } else if (!strcmp(step, "restart") || !strcmp(step, "crash")) {
            stop(), keep(at + 1);
            /* The console first. */
            usleep(50000);
            if (*step == 'r') { umount("/mnt"); reboot(RB_AUTOBOOT); }
            else put("/proc/sys/kernel/panic", "1"), put("/proc/sysrq-trigger", "c");
            sleep(60);
        } else if (!strcmp(step, "switch")) {
            double t = now();
            int s = open(ATTR, O_WRONLY), err = s < 0 || write(s, value, strlen(value)) < 0 ? errno : 0;
            printf("switch %s: %s, %.1f ms\n", value, err ? strerror(err) : "done", now() - t);
            close(s);
            state("state");
        } else printf("unknown step %s\n", step);
    }
    stop();
    keep(0);
    if (with_files && umount("/mnt")) perror("umount");
    printf("END\n");
    pause();
}
