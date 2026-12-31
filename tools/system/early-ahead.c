/*
 * Read what the first checks and the first two mounts need, while the card is still idle.
 *
 *   bird-ahead MARK RELEASE BIRD DATA...
 *
 * Between the menu and /storage Linux reads about a hundred small pieces, one
 * after the other, and each waits for the card on its own, about 0.3 ms on A.
 * BIRD's are read twice: a block device's cache is dropped at its last close,
 * so its mount starts from nothing after the check. The exFAT mount asks for
 * its first sectors and for the table of capital letters 512 bytes at a time.
 * And the card has nothing to do for about 15 ms after the menu, while /init
 * gets ready.
 *
 * Then the check of the release waits for its files, the largest read on the
 * way, and the card is idle again while the shell reads its scripts.
 *
 * So /init starts this beside itself, right after the menu. It reads what
 * fsck.vfat will read (the same function), then what the exFAT mount and the
 * way to SYSTEM read, and keeps both partitions open, so that all of it is
 * still in memory when the real readers come. When /init has mounted BIRD, it
 * asks for the files in RELEASE, the release's folder there. The folders that a
 * start opens later come behind those: each is 0.75 ms on the card, and the check
 * of the release waits for its files. Folders that no start opens are left out. It
 * can also leave out the folders of other releases in Bird/runtime. The
 * name on BIRD and the name on the data partition are the same. It
 * judges nothing, writes nothing and mounts nothing. Each reader still checks what it gets, and a
 * start without this program is only slower.
 *
 * Both file systems use blocks of 512 bytes. Linux empties a device's cache
 * when that size changes, so it's set first, before a byte is read. For that
 * moment Linux holds the device for this program alone, and a mount would be
 * refused. MARK is made when that is over. /init looks for it before its
 * first check, waits for it if the card is later than the shell, and stops
 * this program if it doesn't come.
 *
 * It ends when /init stops it: when both are mounted, or before card mode and
 * before the first start makes the data partition larger, which need the
 * partitions closed. WAIT seconds after its last step it ends by itself. The first DATA
 * that is there counts. Of a partition that isn't exFAT only the start is read.
 * Exit status: 0, 1 when a partition or MARK could not be opened.
 * Freestanding AArch64 Linux.
 */
#define EARLY_FATSEAL_PART
#pragma GCC diagnostic ignored "-Wunused-function" /* Its writes and its fsck.fat are not used here. */
#include "early-fatseal.c"

#ifndef BIRD_AHEAD_EVENTS
#define BIRD_AHEAD_EVENTS 0
#endif
#if BIRD_AHEAD_EVENTS
#define BIRD_WAIT_READER
#include "bird-wait-tf1.c"
#endif

#define WAIT 10
#define TRIES 2000              /* for a card that answers later than /init starts: 0.5 s, as bird-wait-tf1 */
#define FIRST 4096u             /* of a folder: 40 to 60 names */
#define MOST_MAP (1u << 20)     /* of the map of free space */
#ifndef MAP_LATER               /* 1 for a kernel that reads that map only when it needs it (map_later in kernel.sh) */
#define MAP_LATER 0
#endif
#ifndef BIRD_SELECTED_RELEASE
#define BIRD_SELECTED_RELEASE 0
#endif
#define MOST_FILE (1u << 20)
#define PIECE (128u << 10)      /* Linux may cut a longer request short. */

/* What the check of the release reads, in its order (bird-release-verify.c). */
static const char *const files[] = { ".complete", "deploy-manifest.tsv", "post-flash.sh", "mount-storage.sh", "bird.sqfs" };

#ifdef EARLY_FATSEAL_HOST
#include <stdio.h>
static int small_blocks(long fd) { (void)fd; return 1; }
static int mark(const char *path) { return open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0600) >= 0; }
static void stay(void) {}
static long mounts(void) { return 0; }
static int another(long fd) { (void)fd; return 0; }
static long inside_of(long folder, const char *name) { return openat((int)folder, name, O_RDONLY | O_CLOEXEC); }
static long folder_at(const char *path) { return open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC); }
static long length(long fd) { return lseek((int)fd, 0, SEEK_END); }
static void moment(void) { usleep(200); }
#else
static int small_blocks(long fd) {
    int size = SECTOR;
    return syscall6(29, fd, 0x40081271, (long)&size, 0, 0) == 0; /* BLKBSZSET */
}
/* O_WRONLY | O_CREAT | O_CLOEXEC */
static int mark(const char *path) { return syscall6(56, -100, (long)path, 02000101, 0600, 0) >= 0; }
struct pollfd { int fd; short events, revents; };
static long rest(struct pollfd *what, long seconds, long nanoseconds) {
    long limit[2] = { seconds, nanoseconds };
    return syscall6(73, (long)what, what != 0, (long)limit, 0, 0); /* ppoll */
}
static void stay(void) { rest(0, WAIT, 0); }
static void moment(void) { rest(0, 0, 200000); }
static long mounts(void) { return sys_open("/proc/self/mounts", 0); }
/* Wait until something is mounted. POLLPRI is Linux's sign for that. No after WAIT seconds. */
static int another(long fd) {
    struct pollfd one = { (int)fd, 2, 0 };
    return rest(&one, WAIT, 0) > 0;
}
static long inside_of(long folder, const char *name) { return syscall6(56, folder, (long)name, 02000000, 0, 0); }
static long folder_at(const char *path) { return syscall6(56, -100, (long)path, 02040000, 0, 0); }
static long length(long fd) { return syscall6(62, fd, 0, 2, 0, 0); } /* lseek to the end */
#endif

struct exfat { u64 heap; u32 cluster, count; };

static u64 place(const struct exfat *v, u32 cluster) { return v->heap + (u64)(cluster - 2) * v->cluster; }
static int inside(const struct exfat *v, u32 cluster) { return cluster >= 2 && cluster - 2 < v->count; }

/* A name in an entry of the kind 0xc1, small and capital letters alike. */
static int called(const u8 *entry, const char *name, u32 length) {
    u32 i;
    for (i = 0; i < length; i++)
        if ((le16(entry + 2 + 2 * i) | 0x20) != (u32)(name[i] | 0x20)) return 0;
    return 1;
}

/* What else a start opens on the data partition lies in these. */
static const char *const beside[] = { "ROMS", "state", "dev", "log", "apps" };

static int is(const u8 *entry, const char *name) {
    u32 length = 0;
    while (name[length]) length++;
    return length <= 15 && entry[32 + 3] == length && called(entry + 64, name, length);
}

#if BIRD_SELECTED_RELEASE
/* The last name of the selected release's path on BIRD. A name can span
 * several entries. A short or broken set merely loses this hint. */
static const char *selected;
static u32 selected_length;

static int this_release(const u8 *entry, u32 left) {
    u32 n = entry[32 + 3], parts = (n + 14) / 15;
    if (!n || n != selected_length || entry[1] < 1 + parts || (2 + parts) * 32 > left) return 0;
    for (u32 i = 0; i < parts; i++) {
        const u8 *part = entry + (2 + i) * 32;
        u32 size = n - 15 * i;
        if (part[0] != 0xc1 || !called(part, selected + 15 * i, size < 15 ? size : 15)) return 0;
    }
    return 1;
}
#endif

/* With early_ahead=3 the first walk finds MUOS and remembers the
 * neighboring folders in the root and Bird. Still ask for those only
 * after the release's files. The process visits just one partition. */
enum walk { DIRECT, LATER, ROOT_ONCE, BIRD_ONCE };
static struct {
    u64 at[2 * (sizeof beside / sizeof *beside)];
    u32 count, bytes, muos;
} pending;

/* Ask for the first piece of NEXT in this folder, or of each folder in it if NEXT is empty. Returns where NEXT is, 0 without it.
 * With LATER: of those in the list above instead. */
static u32 folder(long fd, const struct exfat *v, u32 cluster, const char *next, int how) {
    u8 names[FIRST];
    u32 at, i, found = 0, size = v->cluster < FIRST ? v->cluster : FIRST;
    if (!inside(v, cluster) || !read_all(fd, names, size, place(v, cluster))) return 0;
    for (at = 0; at + 32 <= size && names[at]; at += 32) {
        const u8 *e = names + at;
        u32 first = le32(e + 20);
        u64 bytes = le64(e + 24);
        if ((e[0] == 0x81 && !MAP_LATER) || e[0] == 0x82) { /* The map of free space, the capital letters */
            if (inside(v, first)) ask(fd, place(v, first), bytes < MOST_MAP ? bytes : MOST_MAP);
        } else if (e[0] == 0x85 && (e[4] & 0x10) && at + 96 <= size && e[32] == 0xc0 && e[64] == 0xc1) {
            first = le32(e + 32 + 20);
            if (!inside(v, first)) continue;
#if BIRD_SELECTED_RELEASE
            if (!*next && !this_release(e, size - at)) continue;
#endif
            if (*next && is(e, next)) found = first;
            if (BIRD_SELECTED_RELEASE > 1 && how == ROOT_ONCE && is(e, "MUOS")) pending.muos = first;
            for (i = 0; how != DIRECT && i < sizeof beside / sizeof *beside && !is(e, beside[i]); i++) {}
            if (BIRD_SELECTED_RELEASE > 1 && how >= ROOT_ONCE && i < sizeof beside / sizeof *beside &&
                pending.count < sizeof pending.at / sizeof *pending.at) {
                pending.at[pending.count++] = place(v, first);
                pending.bytes = size;
            }
            if (how == LATER ? i < sizeof beside / sizeof *beside : found == first || !*next)
                ask(fd, place(v, first), size);
        }
    }
    return found;
}

/* The mount and the way to SYSTEM and /storage. With LATER what a start opens beside that way. */
static void exfat(long fd, int later) {
    static const char name[] = "EXFAT   ";
    struct exfat v;
    u8 boot[SECTOR];
    u32 i, root, bird, muos;
    u64 table;
    if (BIRD_SELECTED_RELEASE > 1 && later) {
        for (i = 0; i < pending.count; i++) ask(fd, pending.at[i], pending.bytes);
        return;
    }
    ask(fd, 0, 12 * SECTOR); /* All of these are read and summed up by the mount. */
    if (!read_all(fd, boot, SECTOR, 0)) return;
    for (i = 0; i < 8; i++)
        if (boot[3 + i] != (u8)name[i]) return;
    /* Sectors of 512 bytes, clusters up to 32 MiB. */
    if (boot[108] != 9 || boot[109] > 16) return;
    table = (u64)le32(boot + 80) * SECTOR;
    v.heap = (u64)le32(boot + 88) * SECTOR;
    v.count = le32(boot + 92);
    v.cluster = (u32)SECTOR << boot[109];
    root = le32(boot + 96);
    if (!inside(&v, root)) return;
    ask(fd, table + (u64)root * 4 / PAGE * PAGE, PAGE);
    /* /Bird/runtime/RELEASE/ROCKNIX-SYSTEM and /MUOS/runtime/ROCKNIX-STORAGE */
    bird = folder(fd, &v, root, "Bird", BIRD_SELECTED_RELEASE > 1 ? ROOT_ONCE : later);
    if (bird) bird = folder(fd, &v, bird, "runtime", BIRD_SELECTED_RELEASE > 1 ? BIRD_ONCE : later);
    if (later) return;
    if (bird) folder(fd, &v, bird, "", 0);
    muos = BIRD_SELECTED_RELEASE > 1 ? pending.muos : folder(fd, &v, root, "MUOS", DIRECT);
    if (BIRD_SELECTED_RELEASE > 1 && muos)
        ask(fd, place(&v, muos), v.cluster < FIRST ? v.cluster : FIRST);
    if (muos) folder(fd, &v, muos, "runtime", 0);
}

/* Ask for the files the release check reads. BIRD is mounted by /init in its own time. */
static void release(const char *path) {
    long table = mounts(), folder;
    u32 i, more = 8; /* mounts at most: BIRD is the first */
    if (table < 0) return;
    while ((folder = folder_at(path)) < 0)
        if (!more-- || !another(table)) break;
    for (i = 0; folder >= 0 && i < sizeof files / sizeof *files; i++) {
        long fd = inside_of(folder, files[i]), size, at;
        if (fd < 0) continue;
        size = length(fd);
        for (at = 0; at < size && at < (long)MOST_FILE; at += PIECE) ask(fd, (u64)at, PIECE);
        sys_close(fd);
    }
    if (folder >= 0) sys_close(folder);
    sys_close(table);
}

static int ahead(int argc, char **argv) {
    struct digest d;
    u8 map[MAP_BYTES];
    long bird = -1, data = -1;
    if (argc < 5) return 1;
#if BIRD_AHEAD_EVENTS
    if (open_partitions(argc - 3, argv + 3, &bird, &data)) return 1;
#else
    int i;
    for (i = 0; i < TRIES && (bird = sys_open(argv[3], 0)) < 0; i++) moment();
    for (i = 4; i < argc && data < 0; i++) data = sys_open(argv[i], 0);
#endif
    if (bird < 0 || data < 0 || !small_blocks(bird) || !small_blocks(data) || !mark(argv[1])) return 1;
    measure(bird, &d, map, 0);
#if BIRD_SELECTED_RELEASE
    selected = argv[2];
    for (const char *p = selected; *p; p++)
        if (*p == '/') selected = p + 1;
    while (selected[selected_length]) selected_length++;
#endif
    exfat(data, 0);
    release(argv[2]);
    exfat(data, 1);
    stay();
    return 0;
}

#ifdef EARLY_FATSEAL_HOST
int main(int argc, char **argv) { return ahead(argc, argv); }
#else
static void start_c(long *stack) __attribute__((used, noinline, noreturn));
static void start_c(long *stack) {
    int status = ahead((int)stack[0], (char **)(stack + 1));
    for (;;) syscall6(94, status, 0, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
