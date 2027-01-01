/*
 * Ask for the small files that `bird-ready start` compares, before PID 1 is there.
 *
 *   bird-warm STORAGE DATA SYSTEM SCRIPTS
 *
 * About twenty files all over /storage stand between the start and the first
 * application. Read one after the other, each waits for the card on its own,
 * and that took 49 to 74 ms on A. mount-storage.sh runs this beside its other
 * mounts, 60 ms before bird-ready needs the first of them. It opens each file,
 * which reads its folder and its inode, and only asks for the contents
 * (readahead waits for nothing), so those reads stand in the queue together
 * and neighbours on the card become one.
 *
 * It judges nothing and writes nothing. bird-ready still compares every file
 * itself, with whatever is in it. The folders are opened first, so the mounts
 * may move on under it. A file that is missing is skipped: that it's missing
 * is then in memory too. test-early-warm.py keeps the list equal to
 * bird-ready's. Exit status: 0, or 1 without the folders.
 *
 * Built with -DBIRD_WARM=2 it goes on with what the menu's shell needs: first
 * what PID 1 and its first services read on the way to "ready", so that nobody
 * waits behind the rest, then bash, the C library and supervisor.sh. SYSTEM is
 * packed in blocks of 128 KiB, and asking for one reads and unpacks it here, on
 * this core, one after the other.
 *
 * With -DBIRD_WARM=3 PID 1's program is read much sooner, and with it the folder that /init looks for
 * on SYSTEM. SYSTEM is a file too, and Linux reads for it in the order it was asked: /init's one look
 * waited 8 to 11 ms behind the reads for the files below, in each of four starts on A.
 * With -DBIRD_WARM=4 only the two lookups come forward. Reading the
 * program itself can take the place of requests for the settings.
 * With -DBIRD_SCRIPT_FOLDER=1 open the scripts folder with the other
 * folders. The actual reads stay last, even if /init moves /flash.
 * Freestanding AArch64 Linux.
 */
#define MOST (64 * 1024)    /* of one file, and bird-ready takes no longer one */

#define CONFIG ".config/"
#define PROFILE CONFIG "profile.d/"
/* What /init itself opens next: the folders that mount-storage.sh joins, the menu's
 * answer, and the folder where an update would lie. They come first, because /storage
 * is a file system in a file. Linux reads for it in the order it was asked, so a look
 * that comes behind all the files below waits for every one of them. */
static const char *const next_storage[] = { "bird-data", "roms", "media" };
static const char *const next_data[] = { "ROMS", "MEDIA" };
#define UPDATE ".update"
/* Then two folders that bird-hand-over looks through before PID 1 may start, and what PID 1 looks at
 * first (machine_id() and directories[] in bird-init). All of it is there after a card's first start.
 * Behind the files below, each look waited for the card's whole queue: 20 ms and 12 ms on C. */
static const char *const next_folders[] = { ".cache/kernel-overlays", CONFIG "firmware" };
static const char *const next_files[] = { ".cache/systemd-machine-id" };
static const char *const next_looks[] = {
    "assets", "cores", "database", "joypads", "overlays", "remappings", "shaders",
    ".tmp/cores-workdir", ".tmp/joypads-workdir", ".tmp/database-workdir",
    ".tmp/assets-workdir", ".tmp/overlays-workdir", ".tmp/shaders-workdir",
    ".cache/rfkill", ".cache/iwd/ap", ".cache/ssh", ".cache/bluetooth", ".ssh",
};
/* /init's last look before PID 1, and its first (prepare_sysroot in the early archive). Not the contents. */
#define MODULES "usr/lib/kernel-overlays/base/lib/modules/7.0.11"
static const char *const next_system[] = { MODULES, "usr/lib/systemd/systemd" };
/* Contents. */
static const char *const read_files[] = {
    CONFIG "system/configs/system.cfg",
    PROFILE "001-device_config", PROFILE "002-turbo-mode_config", PROFILE "010-governors",
    PROFILE "010-led_control", PROFILE "020-fan_control", PROFILE "050-modifiers",
    PROFILE "080-dual_screen_mode", PROFILE "090-ui_service", PROFILE "091-ui_shader",
    PROFILE "095-sway", PROFILE "098-controller",
    CONFIG "sway/config", CONFIG "sleep.conf.d/sleep.conf",
};
/* Only whether they are there, how long, and where a link goes. */
static const char *const looked_at[] = {
    PROFILE "999-export", CONFIG "retroarch/logs", "cache/.cores",
    CONFIG "retroarch/retroarch-core-options.cfg", CONFIG "retroarch/retroarch.cfg",
    CONFIG "autostart",
};
/* The same two on the data partition. */
static const char *const read_data[] = { "Bird/state/unit.txt" };
static const char *const looked_at_data[] = {
    "Bird/dev/prewarm-retroarch", "Bird/dev/trace-autostart", "Bird/dev/authorized_keys", "ROMS/pico-8",
};
/* And on SYSTEM: bird-ready itself, last, because a packed file is unpacked here. */
static const char *const looked_at_system[] = { "etc/profile.d/999-export" };
static const char *const read_system[] = { "usr/bin/bird-ready" };
#ifndef BIRD_WARM
#define BIRD_WARM 1
#endif
#ifndef BIRD_SCRIPT_FOLDER
#define BIRD_SCRIPT_FOLDER 0
#endif
#define BLOCK (128 * 1024)
/* Whole files, in this order: the way to "ready", then the menu's shell. */
static const char *const line[] = {
    "usr/lib/systemd/systemd", "etc/passwd",
    MODULES "/modules.devname", "usr/bin/bird-dev",
};
static const char *const shell[] = {
    "usr/bin/bash", "usr/lib/ld-linux-aarch64.so.1", "etc/ld.so.cache", "usr/lib/libc.so.6",
};
static const char *const scripts[] = { "first-frame-prep.sh", "supervisor.sh" };
#define COUNT(a) (sizeof(a) / sizeof *(a))

#ifndef EARLY_WARM_PART /* early-tables.c takes the lists */
#ifdef BIRD_HOST
#define _GNU_SOURCE
#include <dirent.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
static long folder(const char *path) { return open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC); }
static long file(long at, const char *path) { return openat((int)at, path, O_RDONLY | O_NONBLOCK | O_CLOEXEC); }
static void ask(long fd, const char *path) { (void)fd; printf("read %s\n", path); }
static void whole(long fd, const char *path) { (void)fd; printf("whole %s\n", path); }
static void look(long at, const char *path)
{
    struct stat st;
    printf("look %s %d\n", path, fstatat((int)at, path, &st, AT_SYMLINK_NOFOLLOW));
}
static void done(long fd) { close((int)fd); }
static void list(long at, const char *path)
{
    int fd = openat((int)at, path, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    DIR *names = fd < 0 ? 0 : fdopendir(fd);
    printf("list %s\n", path);
    if (!names)
        return;
    if (!readdir(names))
        perror(path);
    closedir(names);
}
#else
static long syscall4(long number, long a0, long a1, long a2, long a3)
{
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x8) : "memory", "cc");
    return x0;
}
/* arm64: O_DIRECTORY 040000, O_NONBLOCK 04000, O_CLOEXEC 02000000 */
static long folder(const char *path) { return syscall4(56, -100, (long)path, 02040000, 0); }
static long file(long at, const char *path) { return syscall4(56, at, (long)path, 02004000, 0); }
static void ask(long fd, const char *path) { (void)path; syscall4(213, fd, 0, MOST, 0); } /* readahead */
static void whole(long fd, const char *path)
{
    (void)path;
    long size = syscall4(62, fd, 0, 2, 0);  /* lseek to the end */
    for (long at = 0; at < size; at += BLOCK)
        syscall4(213, fd, at, BLOCK, 0);    /* one call never reads more than the device's limit */
}
static void look(long at, const char *path)
{
    static long st[32];     /* struct stat, 128 bytes */
    syscall4(79, at, (long)path, (long)st, 0x100); /* newfstatat, the link itself */
}
static void done(long fd) { syscall4(57, fd, 0, 0, 0); }
static void list(long at, const char *path)
{
    char names[4096];
    long fd = syscall4(56, at, (long)path, 02040000, 0);
    if (fd < 0)
        return;
    syscall4(61, fd, (long)names, sizeof names, 0); /* getdents64 */
    done(fd);
}
#endif

static void warm(long at, const char *const *reads, unsigned many, const char *const *looks, unsigned more)
{
    for (unsigned i = 0; i < many; i++) {
        long fd = file(at, reads[i]);
        if (fd < 0)
            continue;
        ask(fd, reads[i]);
        done(fd);
    }
    for (unsigned i = 0; i < more; i++)
        look(at, looks[i]);
}

static void warm_whole(long at, const char *const *files, unsigned many)
{
    for (unsigned i = 0; i < many; i++) {
        long fd = file(at, files[i]);
        if (fd < 0)
            continue;
        whole(fd, files[i]);
        done(fd);
    }
}

static int run(long argc, const char *const *argv)
{
    long storage, data, system;
    if (argc != 5 || (data = folder(argv[2])) < 0 || (storage = folder(argv[1])) < 0 || (system = folder(argv[3])) < 0)
        return 1;
    long release = BIRD_WARM >= 2 && BIRD_SCRIPT_FOLDER ? folder(argv[4]) : -1;
    warm(storage, 0, 0, next_storage, COUNT(next_storage));
    list(storage, UPDATE);
    warm(data, 0, 0, next_data, COUNT(next_data));
    for (unsigned i = 0; i < COUNT(next_folders); i++)
        list(storage, next_folders[i]);
    const unsigned program_first = BIRD_WARM == 3;
    if (program_first || BIRD_WARM == 4)
        warm(system, 0, 0, next_system, COUNT(next_system));
    if (program_first)
        warm_whole(system, line, 1);
    warm(storage, next_files, COUNT(next_files), next_looks, COUNT(next_looks));
    warm(storage, read_files, COUNT(read_files), looked_at, COUNT(looked_at));
    warm(data, read_data, COUNT(read_data), looked_at_data, COUNT(looked_at_data));
    warm(system, 0, 0, looked_at_system, COUNT(looked_at_system));
    warm(system, read_system, COUNT(read_system), 0, 0);
    if (BIRD_WARM < 2)
        return 0;
    done(storage);
    done(data);
    warm_whole(system, line + program_first, COUNT(line) - program_first);
    warm_whole(system, shell, COUNT(shell));
    if (release < 0)
        release = folder(argv[4]);
    if (release >= 0)
        warm_whole(release, scripts, COUNT(scripts));
    return 0;
}

#ifdef BIRD_HOST
int main(int argc, char **argv) { return run(argc, (const char *const *)argv); }
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack)
{
    int status = run(stack[0], (const char *const *)(stack + 1));
    for (;;)
        syscall4(94, status, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
#endif
