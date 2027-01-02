/*
 * Read the parts of SYSTEM's and of /storage's folder and inode lists that a start needs ahead.
 *
 *   bird-tables SYSTEM [STORAGE]
 *
 * SYSTEM is a SquashFS file. Its lists stand together at the end, 220 to 240 KB,
 * and a start fetches about 17 pieces of 4 KB from them, one after the other,
 * each one waited for. mksquashfs writes the inodes of all files, then those of
 * the folders, and then the folders' names. So what a start looks at, which is
 * the folders on the way to its programs, lies around the place where the names
 * begin. Beside that it needs the first inodes (the files that
 * system-boot-order.txt puts in front), the root folder's names at the end, and
 * the last tables, which the mount reads. That is 120 KB.
 *
 * This asks Linux for those and leaves. It waits for nothing but the first 4 KB
 * of SYSTEM, which the mount reads anyway. Asking for all of the lists gained
 * nothing: the rest delays the release check as much as it helps later.
 * check-start-lists.py says whether a built SYSTEM still fits.
 *
 * Nothing depends on it, nothing stays open. A file that does not look like
 * SYSTEM is left alone.
 *
 * STORAGE is /storage's file, by the name the hook knows it by: the tools that make a card
 * rename it. A build with BIRD_STORAGE_TOO set to 1 or 2 leaves a copy of
 * itself behind that does the same for this ext4 file system, which is opened only after the
 * check of the release. Everything on it is one small read after another, each waited for: the file system's
 * own first blocks, the folders that mount-storage.sh joins, what the hand-over
 * and PID 1 look at, and bird-ready's files (the lists in early-warm.c). Linux reads such a
 * file through its memory, so what the copy has read by then is a copy in RAM. It goes one level of
 * folders at a time, and asks for all of a level before it waits for the first piece.
 * It never writes and never mounts. Whatever it finds wrong ends that one way, and Linux still
 * reads and checks everything itself. With 2, paths through the same folder share the work.
 * A hint never stands in for the filesystem's own read or check.
 * Exit status: 0 asked, 1 nothing asked. Freestanding AArch64 Linux.
 */
#ifndef BIRD_STORAGE_TOO
#define BIRD_STORAGE_TOO 0
#endif
#if BIRD_STORAGE_TOO
#define EARLY_WARM_PART
#include "early-warm.c"
#endif
typedef unsigned char u8;
typedef unsigned long long u64;

/* Four times today's lists. More than that is not what this was made for. */
#define MOST_LISTS (1024 * 1024ull)
/* check-start-lists.py reads these four. */
#define FIRST (4 * 1024ull)     /* from the first inode on */
#define BEFORE (36 * 1024ull)   /* the folders' inodes, in front of the names */
#define BEHIND (64 * 1024ull)   /* and the names behind that place */
#define LAST (16 * 1024ull)     /* in front of the last tables: the root folder's names */

#ifdef BIRD_HOST
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
static long open_file(const char *path) { return open(path, O_RDONLY | O_CLOEXEC); }
static long read_at(long fd, void *to, u64 size, u64 at) { return pread((int)fd, to, size, (off_t)at); }
static long ask(long fd, u64 at, u64 size) { (void)fd; return printf("%llu %llu\n", at, size) < 0; }
#else
static long syscall4(long number, long a0, long a1, long a2, long a3) {
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3), "r"(x8) : "memory", "cc");
    return x0;
}
static long open_file(const char *path) { return syscall4(56, -100, (long)path, 02000000, 0); }
static long read_at(long fd, void *to, u64 size, u64 at) { return syscall4(67, fd, (long)to, (long)size, (long)at); }
static long ask(long fd, u64 at, u64 size) { return syscall4(213, fd, (long)at, (long)size, 0); } /* readahead */
#if BIRD_STORAGE_TOO
static long copy(void) { return syscall4(220, 17, 0, 0, 0); } /* clone, as fork() */
#endif
#endif

static u64 le(const u8 *p, int bytes) {
    u64 value = 0;
    while (bytes--) value = value << 8 | p[bytes];
    return value;
}

#if BIRD_STORAGE_TOO
#define PAGE 4096u              /* the only block size that this reads */
#define PIECES 4                /* of one folder or file, as many as an inode holds itself */
#define MOST_FOLDER 8u          /* blocks */
enum { ROOT = 2, JOURNAL = 8, FOLDER_KIND = 4, FILE_KIND = 8 };

/* One path on its way down: what is left of it, and where it stands. */
static struct way {
    const char *rest;           /* "" at its end, 0 when there is nothing more to do */
    u64 inode;                  /* where in the file */
    u64 near;                   /* and the piece around it that ext4 reads at once */
    unsigned near_pages;
    int only_look;              /* its end is looked at, not opened */
    u64 at[PIECES];
    unsigned pages[PIECES];
} ways[128];
static unsigned count;
static u8 super[1024], groups[PAGE], page[PAGE];
static unsigned per_group, inodes, inode_size, group_size;

static int place(struct way *way, u64 number) {
    unsigned group = (unsigned)((number - 1) / per_group);
    const u8 *g;
    u64 table, from, used, here;
    if (!number || number > inodes || group >= PAGE / group_size) return 0; /* no product: a damaged number may wrap */
    g = groups + group * group_size;
    table = le(g + 8, 4) | (group_size >= 64 ? le(g + 40, 4) << 32 : 0);
    used = per_group - (le(g + 28, 2) | (group_size >= 64 ? le(g + 50, 2) << 16 : 0));
    way->inode = table * PAGE + (number - 1) % per_group * inode_size;
    /* __ext4_get_inode_loc(): 32 blocks, but no part of the list that was never used. */
    here = way->inode / PAGE;
    from = here & ~31ull;
    if (from < table) from = table;
    used = table + used * inode_size / PAGE;
    if (used > (here & ~31ull) + 32) used = (here & ~31ull) + 32;
    if (used < here || used - from >= 64) from = used = here;
    way->near = from * PAGE;
    way->near_pages = (unsigned)(used - from) + 1;
    return 1;
}

static void add(const char *const *paths, unsigned many, int only_look) {
    for (; many-- && count < COUNT(ways); paths++)
        if (place(ways + count, ROOT)) {
            ways[count].only_look = only_look;
            ways[count++].rest = *paths;
        }
}

/* The inode: where its folder or its file lies. Asks for a folder, and for a file at the end of the way. */
static void open_way(long fd, struct way *way) {
    u8 inode[128];
    const u8 *extents = inode + 40;
    unsigned kind, many, left;
    if (!*way->rest && way->only_look) { way->rest = 0; return; }
#if BIRD_STORAGE_TOO == 2
    /* Earlier ways still going at this level have read and checked a
     * folder. A last name could be a file or a look only. Leave it alone. */
    if (*way->rest) {
        for (const struct way *other = ways; other < way; other++) {
            if (!other->rest || other->inode != way->inode) continue;
            for (unsigned i = 0; i < PIECES; i++) {
                way->at[i] = other->at[i];
                way->pages[i] = other->pages[i];
            }
            return;
        }
    }
#endif
    if (read_at(fd, inode, sizeof inode, way->inode) != (long)sizeof inode) { way->rest = 0; return; }
    kind = inode[1] >> 4;
    many = (unsigned)le(extents + 2, 2);
    /* "extents", in the inode itself. */
    if (!(inode[34] & 8) || le(extents, 2) != 0xf30a || le(extents + 6, 2) || many > PIECES ||
        (kind != FOLDER_KIND && (kind != FILE_KIND || *way->rest))) { way->rest = 0; return; }
    left = way == ways ? 1 : kind == FOLDER_KIND ? MOST_FOLDER : MOST / PAGE;
    if (kind == FILE_KIND && le(inode + 4, 4) < (u64)left * PAGE) left = (unsigned)(le(inode + 4, 4) + PAGE - 1) / PAGE;
    for (unsigned i = 0; i < PIECES; i++) {
        const u8 *e = extents + 12 + 12 * i;
        unsigned pages = i < many ? (unsigned)le(e + 4, 2) : 0;
        if (pages > 32768) pages = 0;   /* room without contents */
        if (pages > left) pages = left;
        left -= pages;
        way->pages[i] = pages;
        way->at[i] = (le(e + 6, 2) << 32 | le(e + 8, 4)) * PAGE;
        if (pages) ask(fd, way->at[i], (u64)pages * PAGE);
    }
    if (!*way->rest) way->rest = 0;
}

/* The next name of the way in its folder. */
static void step(long fd, struct way *way) {
    const char *name = way->rest;
    unsigned length = 0;
    while (name[length] && name[length] != '/') length++;
    way->rest = 0;
    for (unsigned i = 0; i < PIECES; i++)
        for (unsigned p = 0; p < way->pages[i]; p++) {
            u64 from = way->at[i] + (u64)p * PAGE;
#if BIRD_STORAGE_TOO == 2
            /* The one page already here. A short read spoils it too. */
            static u64 saved;
            if (!saved || from != saved) {
                saved = 0;
                if (read_at(fd, page, PAGE, from) != (long)PAGE) return;
                saved = from;
            }
#else
            if (read_at(fd, page, PAGE, from) != (long)PAGE) return;
#endif
            for (unsigned at = 0, size; at + 8 <= PAGE; at += size) {
                const u8 *e = page + at;
                unsigned n = 0;
                size = (unsigned)le(e + 4, 2);
                if (size < 8 || at + size > PAGE) break;
                if (!le(e, 4) || e[6] != length || 8 + length > size) continue;
                while (n < length && e[8 + n] == (u8)name[n]) n++;
                if (n < length) continue;
                if (place(way, le(e, 4))) way->rest = name + length + (name[length] == '/');
                return;
            }
        }
}

static void storage(const char *file) {
    static const char *const update[] = { UPDATE };
    long fd = open_file(file);
    if (fd < 0 || read_at(fd, super, sizeof super, 1024) != (long)sizeof super) return;
    inodes = (unsigned)le(super, 4);
    per_group = (unsigned)le(super + 40, 4);
    inode_size = (unsigned)le(super + 88, 2);
    group_size = super[96] & 0x80 ? (unsigned)le(super + 254, 2) : 32; /* "64bit" */
    if (le(super + 56, 2) != 0xef53 || le(super + 24, 4) != 2 || !per_group || inode_size < 128 || inode_size > PAGE ||
        group_size < 32 || group_size > PAGE || read_at(fd, groups, PAGE, PAGE) != (long)PAGE) return;
    /* The journal, of which the mount reads the first block, then the ways, in the order of their first use. */
    if (!place(ways, JOURNAL)) return;
    ways[count++].rest = "";
    add(next_storage, COUNT(next_storage), 0);
    add(update, 1, 0);
    add(next_folders, COUNT(next_folders), 0);
    add(next_files, COUNT(next_files), 0);
    add(next_looks, COUNT(next_looks), 1);
    add(read_files, COUNT(read_files), 0);
    add(looked_at, COUNT(looked_at), 1);
    for (int busy = 1; busy;) {
        busy = 0;
        for (unsigned i = 0; i < count; i++) {
            if (!ways[i].rest) continue;
            busy = 1;
#if BIRD_STORAGE_TOO == 2
            /* Ask once per inode window at this level, in first-use order. */
            unsigned j = 0;
            while (j < i && (!ways[j].rest || ways[j].near != ways[i].near ||
                             ways[j].near_pages != ways[i].near_pages)) j++;
            if (j < i) continue;
#endif
            ask(fd, ways[i].near, (u64)ways[i].near_pages * PAGE);
        }
        for (unsigned i = 0; i < count; i++)
            if (ways[i].rest) open_way(fd, ways + i);
        for (unsigned i = 0; i < count; i++)
            if (ways[i].rest) step(fd, ways + i);
    }
}
#endif

static int run(long argc, const char *const *argv) {
    u8 head[96];
    u64 used, lists, names, last, from, to;
    long fd;
    if (argc < 2 || argc > 3 || (fd = open_file(argv[1])) < 0) return 1;
    if (read_at(fd, head, sizeof head, 0) != (long)sizeof head) return 1;
    /* "hsqs", version 4.0, its length, where the inodes begin, the names, and the fragments' index. */
    if (le(head, 4) != 0x73717368 || le(head + 28, 4) != 4) return 1;
    used = le(head + 40, 8);
    lists = le(head + 64, 8);
    names = le(head + 72, 8);
    last = le(head + 80, 8);
    if (lists < sizeof head || used - lists > MOST_LISTS || lists >= names || names >= last || last >= used) return 1;
    from = names - lists > BEFORE ? names - BEFORE : lists;
    to = last - names > BEHIND ? names + BEHIND : last;
    if (ask(fd, from, to - from)) return 1;
    if (from > lists) ask(fd, lists, FIRST);
    from = last - to > LAST ? last - LAST : to;
    ask(fd, from, used - from);
    /* PID 1 lives at the front of the ordered SYSTEM. Start that read
     * behind the lists, never in their place or past the first inode. */
    if (lists >= 64 * 1024)
        ask(fd, 0, 64 * 1024);
    return 0;
}

#ifdef BIRD_HOST
int main(int argc, char **argv) {
    int status = run(argc, (const char *const *)argv);
#if BIRD_STORAGE_TOO
    if (argc == 3) storage(argv[2]);
#endif
    return status;
}
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status = run(stack[0], (const char *const *)(stack + 1));
#if BIRD_STORAGE_TOO
    /* The mount worker waits for this program, but not for its copy. */
    if (stack[0] == 3 && !copy()) storage((const char *)stack[3]);
#endif
    for (;;) syscall4(93, status, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
