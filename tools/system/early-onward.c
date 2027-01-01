/*
 * The ordinary way from the menu to PID 1, in one program instead of a shell script and about 25 others.
 *
 *   /init execs this as PID 1, once the menu runs, where the early archive has it (early_onward in early.sh). It lies
 *   with BusyBox in what is read behind the menu, so the menu loads nothing for it. The script stays (SCRIPT).
 *
 * It does what the script, bird-release-loader.sh, post-flash.sh, mount-storage.sh and bird-early.sh
 * root-ready do in an ordinary start: the same checks before anything from the card runs, the same mounts with the same
 * options, the same marks in the log. It never decides more than "ordinary". At the first thing that isn't, whatever it
 * is, it stops what it started, takes back every mount and execs the script, which begins as if nothing had been. So
 * card mode, an update, a first start, a repair of BIRD, a damaged release and every message stay the script's.
 *
 * What belongs to one release is in FACTS (provision/onward.py): its name, and the digests of the script's texts on the
 * card, which differ with the card's layout, with what they name. Any other text is not ordinary.
 *
 * As in post-flash.sh, the worker mounts the data partition, finds the two files and asks for reads while the release
 * check runs. Only after both have finished and the storage hook has been checked and bound may we mount SYSTEM or
 * open the ext4 image for writing. Even a mount followed by an immediate unmount can replay a journal.
 *
 * After the menu has been told of /storage it may have files open there, and nothing can be taken back. Everything that
 * could still send us to the script is looked at before. What fails later ends as in the script: bird-early.sh
 * storage-failed, whose watchdog says so and switches off.
 *
 * The checks themselves are the same code as in the small programs that the script calls: early-blkid.c,
 * early-fatseal.c, bird-release-verify.c and bird-hand-over.c, linked in with -DBIRD_ONWARD.
 * Freestanding AArch64 Linux.
 */
#include "bird-click-device.h"
#define FACTS "/bird-onward.card"
#ifndef SCRIPT /* A trial on a build whose /init knows only the script puts this program in its place, and moves it. */
#define SCRIPT "/bird-init-shell"
#endif
#define REST "/bird-hand-rest.sh"
#define BIRD "/dev/mmcblk0p1"
#define BUSYBOX "/usr/bin/busybox"
#define RUN "/run/bird/"
#define RUN_CLICK "/run/bird-click"
#define MODULES "/sysroot/usr/lib/kernel-overlays/base/lib/modules/7.0.11"
#define SYSTEMD "/usr/lib/systemd/systemd"

/* The four checks. Each file says what it does. */
int bird_label_is(const char *device, const char *label);
int bird_sealed(const char *device);
int bird_verify(int argc, char **argv, const char **said);
int bird_manifest_has(const char *path, const char *sha);
int bird_hand_over(const char *sysroot);
void bird_switch_root(char **argv, char **env);

typedef unsigned int u32;
typedef unsigned long u64;
enum { SYS_ioctl = 29, SYS_mkdirat = 34, SYS_unlinkat = 35, SYS_umount2 = 39, SYS_mount = 40, SYS_faccessat = 48, SYS_chdir = 49,
       SYS_openat = 56, SYS_close = 57, SYS_getdents64 = 61, SYS_read = 63, SYS_write = 64, SYS_newfstatat = 79,
       SYS_dup3 = 24, SYS_exit = 93, SYS_nanosleep = 101, SYS_kill = 129, SYS_setpgid = 154, SYS_getpid = 172, SYS_clone = 220,
       SYS_execve = 221, SYS_wait4 = 260, SYS_close_range = 436 };
enum { HERE = -100, O_WRONLY = 1, O_RDWR = 2, O_CREAT = 0100, O_TRUNC = 01000, O_APPEND = 02000, O_NONBLOCK = 04000,
       O_CLOEXEC = 02000000, O_DIRECTORY = 040000,
       MS_RDONLY = 1, MS_NOATIME = 1024, MS_BIND = 4096, MS_MOVE = 8192,
       FOLDER = 040000, FILE = 0100000, PIPE = 010000, SIGCHLD = 17, SIGKILL = 9, CLONE_VFORK = 0x4000 };

static long call(long number, long a, long b, long c, long d, long e)
{
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8) : "memory", "cc");
    return x0;
}

static u64 length(const char *s) { u64 n = 0; while (s[n]) n++; return n; }
static int same(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }

static long open(const char *path, long flags) { return call(SYS_openat, HERE, (long)path, flags | O_CLOEXEC, 0644, 0); }
static void close(long fd) { call(SYS_close, fd, 0, 0, 0, 0); }
static void rest(long microseconds)
{
    long time[2] = { 0, microseconds * 1000 };
    call(SYS_nanosleep, (long)time, 0, 0, 0, 0);
}
/* Only ENOENT means missing. If the card can't answer, leave the decision to the script. */
static u32 kind(const char *path, u64 *size)
{
    u64 about[16];          /* struct stat: mode is a u32 at 16, size at 48 */
    long found = call(SYS_newfstatat, HERE, (long)path, (long)about, 0, 0);
    if (found < 0)
        return found == -2 ? 0 : ~0u;
    if (size)
        *size = about[6];
    return (u32)about[2] & 0170000;
}
/* The script also clears a log that is a dangling symlink. */
static int absent(const char *path)
{
    u64 about[16];
    return call(SYS_newfstatat, HERE, (long)path, (long)about, 0x100 /* AT_SYMLINK_NOFOLLOW */, 0) == -2;
}
/* A whole small file, with a zero behind it. -1 on a read error or if there are MOST or more bytes. */
static long content(const char *path, char *to, long most)
{
    long n = 0, got = 0, fd = open(path, 0);
    if (fd < 0)
        return -1;
    while (n < most && (got = call(SYS_read, fd, (long)(to + n), most - n, 0, 0)) > 0)
        n += got;
    close(fd);
    if (got < 0 || n == most)
        return -1;
    to[n] = 0;
    return n;
}
static int put(const char *path, const char *text, long flags)
{
    long n = (long)length(text), fd = open(path, O_WRONLY | O_CREAT | flags);
    int right = fd >= 0 && call(SYS_write, fd, (long)text, n, 0, 0) == n;
    if (fd >= 0)
        close(fd);
    return right;
}

static long log = -1;
/* Linux takes ten lines in five seconds from one that has the log open, and drops the others. The script's programs open it for
 * each line. */
static void say(const char *text, long bytes)
{
    static u32 lines;
    if (lines++ % 8 == 7) {
        close(log);
        log = open("/dev/kmsg", O_WRONLY);
    }
    call(SYS_write, log, (long)text, bytes, 0, 0);
}
#define mark(text) say(text "\n", sizeof(text))

/* ---- other programs ---- */
static char **environment;
static long start(const char *const *argv, long out)
{
    long pid = call(SYS_clone, SIGCHLD, 0, 0, 0, 0);
    if (pid)
        return pid;
    if (out >= 0)
        call(SYS_dup3, out, 1, 0, 0, 0);
    call(SYS_execve, (long)argv[0], (long)argv, (long)environment, 0, 0);
    call(SYS_exit, 127, 0, 0, 0, 0);
    __builtin_unreachable();
}
/* Its exit status, 255 for any other end. */
static int ended(long pid)
{
    int status = 0;
    if (pid <= 0 || call(SYS_wait4, pid, (long)&status, 0, 0, 0) != pid)
        return 255;
    return status & 0x7f ? 255 : status >> 8 & 0xff;
}
static void stop(long *pid)
{
    if (*pid > 0) {
        call(SYS_kill, *pid, SIGKILL, 0, 0, 0);
        call(SYS_wait4, *pid, 0, 0, 0, 0);
    }
    *pid = 0;
}

/* ---- mounts ---- */
static int mount(const char *what, const char *where, const char *type, long flags, const char *options)
{
    return call(SYS_mount, (long)what, (long)where, (long)type, flags, (long)options) >= 0;
}

/* Loop devices as in linux/loop.h. A mount keeps the device, and its end frees it. */
enum { LOOP_CONFIGURE = 0x4C0A, LOOP_CTL_GET_FREE = 0x4C82, LO_READ_ONLY = 1, LO_AUTOCLEAR = 4 };
struct loop_config { u32 fd, block; u64 device, inode, rdevice, offset, limit; u32 number, encrypt, key, flags;
                     char name[64], crypt[64], secret[32]; u64 init[2], reserved[8]; };
_Static_assert(sizeof(struct loop_config) == 304, "struct loop_config");
static int mount_file(const char *file, const char *where, const char *type, long flags)
{
    struct loop_config config;
    char name[] = "/dev/loop00";
    int only_read = flags & MS_RDONLY, right;
    long control = open("/dev/loop-control", O_RDWR), device = -1, fd = open(file, only_read ? 0 : O_RDWR);
    for (u32 i = 0; i < sizeof config; i++)
        ((volatile char *)&config)[i] = 0;
    config.fd = (u32)fd;
    config.flags = (only_read ? LO_READ_ONLY : 0) | LO_AUTOCLEAR;
    for (u32 i = 0; file[i] && i < sizeof config.name - 1; i++)
        config.name[i] = file[i];
    /* Another user of the loop devices may take the free one first. */
    for (int try = 0; control >= 0 && fd >= 0 && device < 0 && try < 8; try++) {
        long free = call(SYS_ioctl, control, LOOP_CTL_GET_FREE, 0, 0, 0);
        if (free < 0 || free > 99)
            break;
        name[9] = (char)(free < 10 ? '0' + free : '0' + free / 10);
        name[10] = (char)(free < 10 ? 0 : '0' + free % 10);
        device = open(name, only_read ? 0 : O_RDWR);
        if (device >= 0 && call(SYS_ioctl, device, LOOP_CONFIGURE, (long)&config, 0, 0) < 0) {
            close(device);
            device = -1;
        }
    }
    right = device >= 0 && mount(name, where, type, flags, "");
    if (device >= 0)
        close(device);
    if (control >= 0)
        close(control);
    if (fd >= 0)
        close(fd);
    return right;
}

/* ---- what is ordinary ---- */
/* "BYTES SHA256" of post-flash.sh, SHA256 of mount-storage.sh, the data partition, the file for /storage. */
struct layout { char *hook, *storage, *device, *file; };
static struct layout layouts[8];
static const struct layout *layout;
static char facts[2048], *release, root[96], named[96];

/* Up to three texts behind each other. No if there's no room. */
static int join(char *to, u64 room, const char *a, const char *b, const char *c)
{
    const char *const parts[] = { a, b, c };
    for (u32 i = 0; i < 3; i++)
        for (const char *from = parts[i]; *from; from++) {
            if (room < 2)
                return 0;
            *to++ = *from;
            room--;
        }
    *to = 0;
    return 1;
}

/* FACTS: the release's name on a line, then a line for each layout, with a tab between two fields. */
static int know(void)
{
    char *at = facts, *fields[4];
    long bytes = content(FACTS, facts, sizeof facts);
    if (bytes <= 0)
        return 0;
    for (release = at; *at && *at != '\n'; at++) {}
    if (!*at || at == release)
        return 0;
    *at++ = 0;
    for (u32 n = 0; *at; n++) {
        for (u32 i = 0; i < 4; i++) {
            for (fields[i] = at; *at && *at != '\t' && *at != '\n'; at++) {}
            if (*at != (i < 3 ? '\t' : '\n') || at == fields[i])
                return 0;
            *at++ = 0;
        }
        if (n == sizeof layouts / sizeof *layouts)
            return 0;
        layouts[n] = (struct layout){ fields[0], fields[1], fields[2], fields[3] };
    }
    return at == facts + bytes && layouts[0].hook &&
           join(root, sizeof root, "/flash/bird-releases/", release, "") && join(named, sizeof named, "bird_release=", release, "");
}

#ifdef ONWARD_TEST        /* Test builds only: bird.onward=N makes the check with that number say no. */
static int refuse;
#define ordinary(number, what) ((what) && refuse != (number))
#else
#define ordinary(number, what) (what)
#endif

/* The words that every start of this handheld has, and those that the script's list doesn't know. Any other
 * may ask it for something. */
static int words(void)
{
    static const char *const known[] = { "boot=LABEL=BIRD", "disk=FILE=BIRD-STORAGE", named, "quiet" };
    static const char *const others[] = {
        "BOOT_IMAGE=", "SYSTEM_IMAGE=", "boot=", "disk=", "bird_release=", "wol_mac=", "wol_wait=", "textmode", "installer",
        "debugging", "recovery", "progress", "nofsck", "toram", "live", "portable", "grub_live", "grub_portable", "overlay",
        "setfbres=", "break=", "bigfont=", "ip=" };
    static char line[4096];
    int seen[4] = { 0 };
    char *at = line;
    if (content("/proc/cmdline", line, sizeof line) <= 0)
        return 0;
    while (*at) {
        char *word = at;
        u32 i;
        while (*at && *at != ' ' && *at != '\n' && *at != '\t')
            at++;
        if (*at)
            *at++ = 0;
        if (!*word)
            continue;
#ifdef ONWARD_TEST
        static const char test[] = "bird.onward=";
        for (i = 0; test[i] && word[i] == test[i]; i++) {}
        if (!test[i])
            for (refuse = 0; word[i]; i++)
                refuse = refuse * 10 + word[i] - '0';
#endif
        for (i = 0; i < 4 && !same(word, known[i]); i++) {}
        if (i < 4) {
            seen[i]++;
            continue;
        }
        for (i = 0; i < sizeof others / sizeof *others; i++) {
            u64 n = length(others[i]), k = 0;
            while (k < n && word[k] == others[i][k])
                k++;
            if (k == n && (others[i][n - 1] == '=' || !word[n]))
                return 0;
        }
        /* The script lets the shell look for files with these. */
        for (i = 0; word[i]; i++)
            if (word[i] == '*' || word[i] == '?' || word[i] == '[')
                return 0;
    }
    if (seen[3] && !put("/proc/sys/kernel/printk", "1 4 1 7\n", 0))
        return 0;
    return seen[0] == 1 && seen[1] == 1 && seen[2] == 1;
}

/* No name in this folder, but hidden ones. No folder is as good. */
static int empty(const char *path)
{
    static char names[2048] __attribute__((aligned(8)));
    long n, at, fd = open(path, O_DIRECTORY);
    int none = 1;
    if (fd < 0)
        return fd == -2 && absent(path);
    while (none && (n = call(SYS_getdents64, fd, (long)names, sizeof names, 0, 0)) > 0)
        for (at = 0; at < n; at += *(unsigned short *)(names + at + 16))
            none &= names[at + 19] == '.';
    close(fd);
    return none && n == 0;
}

/* Beside the release check. 0, or the number of the check that said no. */
static int find_images(const char *system, const char *storage)
{
    const char *const tables[] = { "/usr/sbin/bird-tables", system, storage, 0 };
    /* ExFAT has no stored Unix mode bits. Keep PortMaster payloads executable. */
    if (!mount(layout->device, "/birddata", "exfat", MS_NOATIME, "fmask=0022,dmask=0022") || !ordinary(10, kind(system, 0) == FILE))
        return 10;
    start(tables, -1);      /* A hint. Nobody waits for it, and PID 1 takes its end. */
    return ordinary(11, kind(storage, 0) == FILE) ? 0 : 11;
}

/* After the release and the storage hook are known good. */
static int mount_images(const char *system, const char *storage)
{
    static const char state[] = "revision\tbird-canonical-namespace-v1\nstate\tcommitted\n";
    char have[sizeof state + 1];
    if (!mount(system, "/flash/SYSTEM", 0, MS_BIND, 0) || !mount_file("/flash/SYSTEM", "/sysroot", "squashfs", MS_RDONLY))
        return 11;
    /* Linux and SYSTEM belong together, and there is a PID 1. */
    if (!ordinary(12, kind(MODULES, 0) == FOLDER && kind("/sysroot" SYSTEMD, 0) == FILE))
        return 12;
    mark("bird-init step=storage_image");
    if (!mount_file(storage, "/storage", "ext4", MS_NOATIME))
        return 13;
    mark("bird-init step=storage_namespace");
    if (!ordinary(13, content("/birddata/Bird/namespace-v1.tsv", have, sizeof have) == sizeof state - 1 && same(have, state)))
        return 13;
    static const char *const folders[] = { "/run/bird-data", "/storage/bird-data", "/storage/roms", "/storage/media" };
    for (u32 i = 0; i < 4; i++)
        call(SYS_mkdirat, HERE, (long)folders[i], 0755, 0, 0);
    if (!mount("/birddata", "/run/bird-data", 0, MS_MOVE, 0) ||
        !mount("/run/bird-data", "/storage/bird-data", 0, MS_BIND, 0) ||
        !mount("/storage/bird-data/ROMS", "/storage/roms", 0, MS_BIND, 0) ||
        !mount("/storage/bird-data/MEDIA", "/storage/media", 0, MS_BIND, 0))
        return 14;
    mark("bird-init step=storage_done");
    /* What makes the script take another way later: an update, a backup to bring back, a reset, a first start's
     * larger file system, a log of its own. */
    static const char *const special[] = { "/storage/.please_resize_me", "/storage/.cache/reset_oe",
                                           "/storage/.cache/reset_xbmc", "/storage/init.log", "/dev/init.log" };
    for (u32 i = 0; i < sizeof special / sizeof *special; i++)
        if (!absent(special[i]))
            return 14;
    return ordinary(14, empty("/storage/.update") && empty("/storage/.restore") && kind("/storage/bird-data/Bird", 0) == FOLDER) ? 0 : 14;
}

/* Menu clicks before there is a sound service, as at the end of post-flash.sh: from a copy, so that nothing on BIRD stays
 * open. The script goes on beside it. Here the hand-over comes so soon that /flash and /run could be gone before the copy
 * has begun, so we go on when the program runs, and it runs in /run. Its bytes are in memory since the check, so that is a
 * moment. The sound service has to find the number however late the program starts, so it is written before that. */
static void click(void)
{
    static char part[8192], number[12];
    static const char *const words[] = { RUN_CLICK, "bird-data/Bird/state", 0 };
    u32 at = sizeof number - 2;
    long n, from, to, nothing;
    if (call(SYS_clone, SIGCHLD | CLONE_VFORK, 0, 0, 0, 0))
        return;
    from = open("/flash/bird/bird-click", 0);
    to = call(SYS_openat, HERE, (long)RUN_CLICK, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0755, 0);
    nothing = open("/dev/null", O_RDWR);
    /* Only this child needs /dev after the move. The source file closes at exec. */
    long input = BIRD_CLICK_DEVICE ? open("/dev", O_DIRECTORY) : nothing;
    for (long i = 0; i < 3; i++)
        if (call(SYS_dup3, i ? nothing : input, i, 0, 0, 0) < 0 && BIRD_CLICK_DEVICE)
            call(SYS_exit, 127, 0, 0, 0, 0);
    while ((n = call(SYS_read, from, (long)part, sizeof part, 0, 0)) > 0 && call(SYS_write, to, (long)part, n, 0, 0) == n) {}
    close(to);
    if (!n) {
        number[at] = '\n';
        for (n = call(SYS_getpid, 0, 0, 0, 0, 0); n; n /= 10)
            number[--at] = (char)('0' + n % 10);
        put(RUN_CLICK ".pid", number + at, O_TRUNC);
        call(SYS_chdir, (long)"/run", 0, 0, 0, 0);
        call(SYS_execve, (long)words[0], (long)words, (long)environment, 0, 0);
        call(SYS_unlinkat, HERE, (long)(RUN_CLICK ".pid"), 0, 0, 0);
    }
    call(SYS_exit, 127, 0, 0, 0, 0);
}

/* ---- the way ---- */
static long ahead, keys, line, readers, warm;

/* As it was when /init called us. No if something stays. */
static int take_back(void)
{
    static const char *const mounts[] = {
        "/storage/media", "/storage/roms", "/storage/bird-data", "/storage", "/sysroot", "/flash/SYSTEM", "/run/bird-data",
        "/birddata", "/flash/mount-storage.sh", "/flash/bird/launcher-base.xrgb", "/flash/bird", "/flash" };
    static char table[8192];
    int right = 1;
    stop(&ahead);
    stop(&keys);
    stop(&line);
    stop(&warm);
    /* bird-tables and its copy read on the data partition, on a slow card for seconds. They are in the group that began
     * with the line, and have come to us when it ended. */
    if (readers > 0) {
        call(SYS_kill, -readers, SIGKILL, 0, 0, 0);
        while (call(SYS_wait4, -readers, 0, 0, 0, 0) > 0) {}
    }
    readers = 0;
    /* The checks leave files open when they say no. */
    call(SYS_close_range, 3, ~0u, 0, 0, 0);
    log = open("/dev/kmsg", O_WRONLY);
    for (u32 i = 0; i < sizeof mounts / sizeof *mounts; i++) {
        long failed;
        /* -22: nothing is mounted there. -2: there is no such place, because what it lay on is gone. */
        for (int try = 0; (failed = call(SYS_umount2, (long)mounts[i], 0, 0, 0, 0)) == -16 && try < 500; try++)
            rest(1000);
        right &= !failed || failed == -22 || failed == -2;
    }
    call(SYS_unlinkat, HERE, (long)(RUN "ahead"), 0, 0, 0);
    call(SYS_unlinkat, HERE, (long)"/dev/fsck.log", 0, 0, 0);
    /* The script's own test for an untouched start. */
    if (!right || content("/proc/mounts", table, sizeof table) < 0)
        return 0;
    u32 lines = 0;
    for (char *c = table; *c; c++)
        lines += *c == '\n';
    return lines == 5;
}

static void never(void) __attribute__((noreturn));
static void never(void)
{
    static const char *const failed[] = { BUSYBOX, "sh", "/bird-early.sh", "storage-failed", 0 };
    mark("bird-init onward=failed");
    ended(start(failed, -1));
    for (;;) {
        long day[2] = { 86400, 0 };
        call(SYS_nanosleep, (long)day, 0, 0, 0, 0);
    }
}

/* Up to the last moment at which the script can still begin. 0 when all is as in every start. The number says where not. */
static int look(void)
{
    static const char *const ahead_words[] = { "/usr/sbin/bird-ahead", RUN "ahead", root, BIRD, "/dev/mmcblk0p6", "/dev/mmcblk0p2", 0 };
    static const char *const keys_words[] = { "/opt/bird/bird-card-keys", 0 };
    static const char *const warm_words[] = { "/usr/sbin/bird-warm", "/storage", "/run/bird-data", "/sysroot", "/flash/bird", 0 };
    static char hook[128], bytes[16], path[128], system[128], storage[128];
    static char *check[] = { "", "hook", root, 0, 0, 0, 0, 0 };
    const char *said = 0;
    u64 size;
    u32 i, n;

    if (!know())
        return 15;
    check[3] = release;
    /* The shell reads its scripts for about 10 ms before it gets here. */
    ahead = start(ahead_words, -1);
    keys = start(keys_words, -1);
    u32 init = kind("/device.init", &size);
    if (!ordinary(1, words() && (!init || (init == FILE && !size)) && absent("/platform_init") && absent("/etc/modules") &&
                     kind(RUN "bird-storage-ready", 0) == PIPE))
        return 1;
    mark("bird-init step=load_modules");
    mark("bird-init step=check_disks");
    /* As long as bird-wait-tf1 waits for the card. */
    for (i = 0; i < 5100 && kind(RUN "ahead", 0) != FILE; i++)
        rest(100);
    if (!ordinary(2, i < 5100 && bird_label_is(BIRD, "BIRD")))
        return 2;
    mark("Checking disk(s):  " BIRD);
    /* The same bytes as at the last check that found no fault. If not, the script's fsck.vfat does the whole check. */
    if (!ordinary(3, bird_sealed(BIRD)))
        return 3;
    mark("fsck: fsck.fat skipped: BIRD unchanged since its last clean check");
    put("/dev/fsck.log", "fsck.fat skipped: BIRD unchanged since its last clean check\n", O_APPEND);
    mark("bird-init step=mount_flash");
    if (!ordinary(4, mount(BIRD, "/flash", "vfat", MS_RDONLY | MS_NOATIME, "")))
        return 4;
    mark("bird-init step=card_mode");
    i = (u32)ended(keys);
    keys = 0;
    /* 10: the gamepad is there, and L2 and R2 are not held. */
    if (!ordinary(5, i == 10 && absent("/flash/bird-card-mode") && absent("/flash/bird-grow") && absent("/flash/post-sysroot.sh")))
        return 5;
    mark("bird-init step=release_loader");
    if (!ordinary(6, join(path, sizeof path, root, "/.complete", "") && kind(path, &size) == FILE && size &&
                     !bird_verify(4, check, &said) && said))
        return 6;
    /* "BYTES SHA256\n", and the check of the rest wants both on their own. */
    for (n = 0; said[n] && said[n] != '\n' && n < sizeof hook - 1; n++)
        hook[n] = said[n];
    for (i = 0; i < sizeof layouts / sizeof *layouts && !(layouts[i].hook && same(hook, layouts[i].hook)); i++) {}
    if (!ordinary(7, i < sizeof layouts / sizeof *layouts))
        return 7;
    layout = layouts + i;
    if (!join(storage, sizeof storage, "/birddata/", layout->file, "") ||
        !join(system, sizeof system, "/birddata/Bird/runtime/", release, "/ROCKNIX-SYSTEM"))
        return 10;
    mark("bird-init release=mount_setup");
    call(SYS_mkdirat, HERE, (long)"/birddata", 0755, 0, 0);
    line = call(SYS_clone, SIGCHLD, 0, 0, 0, 0);
    if (line < 0)
        return 10;
    if (!line) {
        long group = call(SYS_setpgid, 0, 0, 0, 0, 0);
        call(SYS_exit, group ? 10 : find_images(system, storage), 0, 0, 0, 0);
    }
    /* Whoever comes first. Its readers belong to the same group. */
    call(SYS_setpgid, line, line, 0, 0, 0);
    readers = line;
    mark("bird-init release=inventory");
    for (n = 0; hook[n] != ' ' && n < sizeof bytes - 1; n++)
        bytes[n] = hook[n];
    check[1] = "runtime";
    check[4] = bytes;
    check[5] = hook + n + 1;
    check[6] = "/flash/bird";
    n = (u32)bird_verify(7, check, &said);
    mark("bird-init release=wait_images");
    i = (u32)ended(line);
    line = 0;
    if (!ordinary(8, !n && !i && join(path, sizeof path, root, "/bird.sqfs", "") && kind(path, 0) == FILE &&
                     bird_manifest_has("mount-storage.sh", layout->storage)))
        return i && i < 15 ? (int)i : 8;
    mark("bird-init release=bind");
    if (!ordinary(9, join(path, sizeof path, root, "/mount-storage.sh", "") && mount(path, "/flash/mount-storage.sh", 0, MS_BIND, 0)))
        return 9;
    int wrong = mount_images(system, storage);
    if (wrong)
        return wrong;
    warm = start(warm_words, -1);
    stop(&ahead);
    if (kind("/run/bird-data/Bird/state/click-level", 0) == FILE)
        click();
    mark("bird-init step=release_loader_done");
    return 0;
}

static void way(char **argv, char **env)
{
    static char storage[128], ours[96], where[] = "bird-init onward=not ordinary, 00";
    static char *all[72];
    char ready[32];
    u32 i, n;
    long fifo;

    environment = env;
    log = open("/dev/kmsg", O_WRONLY);
    n = (u32)look();
    if (n) {
        where[sizeof where - 3] = (char)('0' + n / 10);
        where[sizeof where - 2] = (char)('0' + n % 10);
        say(where, sizeof where - 1);
        if (!take_back())
            never();
        argv[0] = SCRIPT;
        call(SYS_close_range, 3, ~0u, 4 /* at the next exec */, 0, 0);
        call(SYS_execve, (long)SCRIPT, (long)argv, (long)env, 0, 0);
        never();
    }
#ifdef ONWARD_TEST
    mark("bird-init onward=ordinary");
#endif
    mark("bird-init step=mount_sysroot");
    mark("bird-init step=mount_storage");
    /* Both ends stay open until the menu has answered, so what is written waits for it. */
    fifo = open(RUN "bird-storage-ready", O_RDWR | O_NONBLOCK);
    if (fifo < 0 || call(SYS_write, fifo, (long)"ready\n", 6, 0, 0) != 6)
        never();
    mark("bird-init step=load_splash");
    mark("bird-init step=check_update");
    for (i = 0; i < 5000 && content(RUN "bird-storage-anchor-ready", ready, sizeof ready) <= 0; i++)
        rest(100);
    if (i == 5000) {
        /* The menu doesn't answer. bird-early.sh waits as long again, writes down what it sees and ends the menu. */
        static const char *const anchor[] = { BUSYBOX, "sh", "/bird-early.sh", "root-ready", 0 };
        n = (u32)ended(start(anchor, -1));
    }
    mark("bird-init step=prepare_sysroot");
    if (!mount("/flash", "/sysroot/flash", 0, MS_MOVE, 0) || !mount("/storage", "/sysroot/storage", 0, MS_MOVE, 0))
        never();
    if (!n)
        put(RUN "boot-watchdog-disarmed", "storage-anchor-ready\n", O_TRUNC);
    mark("bird-init step=done");
    mark("bird-handoff mark=before-handoff");
    n = (u32)bird_hand_over("/sysroot");
    if (n) {
        /* The user's own modules or firmware, or a menu that ended without a word: the script's lines for that. */
        const char *const others[] = { BUSYBOX, "sh", REST, n == 1 ? "1" : "2", 0 };
        ended(start(others, -1));
    }
    if (put("/sysroot/dev/kmsg", "bird-handoff mark=switch-root\n", 0)) {}

    /* Both fitted into longer texts before. */
    join(storage, sizeof storage, "BIRD_STORAGE_REL=", layout->file, "");
    join(ours, sizeof ours, "BIRD_RELEASE=", release, "");
    /* What the script hands on: its own names, and what its shell adds. It has put the device in the place of the label. */
    static char *const added[] = { "BIRD_DATA_MOUNT=/birddata", storage, ours, "PWD=/", "SHLVL=1" };
    for (n = 0; env[n] && n < 64; n++)
        all[n] = same(env[n], "boot=LABEL=BIRD") ? "boot=" BIRD : env[n];
    for (i = 0; i < sizeof added / sizeof *added; i++)
        all[n++] = added[i];
    /* PID 1 gets the same four as from the script: 0 as Linux gave it, 1 the console, 2 and 3 nothing. */
    long nothing = open("/sysroot/dev/null", O_RDWR), console = open("/sysroot/dev/console", O_WRONLY);
    call(SYS_dup3, console, 1, 0, 0, 0);
    call(SYS_dup3, nothing, 2, 0, 0, 0);
    call(SYS_close_range, 3, ~0u, 4 /* at the next exec */, 0, 0);
    call(SYS_dup3, 2, 3, 0, 0, 0);
    char *last[] = { "bird-hand-over", "/sysroot", SYSTEMD, 0 };
    bird_switch_root(last, all);
    never();
}

static void start_c(long *stack) __attribute__((used, noinline, noreturn));
static void start_c(long *stack)
{
    char **argv = (char **)(stack + 1);
    if (call(SYS_getpid, 0, 0, 0, 0, 0) == 1 && stack[0] == 2 && same(argv[1], "--bird-native-ready"))
        way(argv, argv + stack[0] + 1);
    argv[0] = SCRIPT;
    call(SYS_execve, (long)SCRIPT, (long)argv, (long)(argv + stack[0] + 1), 0, 0);
    for (;;)
        call(SYS_exit, 1, 0, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nmov x29, xzr\nb start_c\n");
