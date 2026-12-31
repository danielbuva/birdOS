/*
 * The early archive's fsck.vfat: skip the full check of BIRD when nothing it
 * would read has changed since the last check that found no error.
 *
 * fsck.fat reads the reserved sectors, the file tables and every directory,
 * and decides from those alone. BIRD is read-only except during an update
 * and in card mode, so at nearly every start those bytes are the ones the
 * last check already passed. This program reads the reserved sectors, the
 * used part of the first file table and every directory once, in one pass, and
 * compares their digest with a seal kept in BIRD's last reserved sector. Equal: the earlier
 * verdict still holds and it exits 0. Anything else (no seal, a different
 * digest, a layout it does not know, a read error) runs fsck.fat exactly as
 * before, and a clean result is sealed.
 *
 * So the full check still runs after an update, after card mode and after a
 * power cut during one of those, because each changes a name, size, date,
 * folder or cluster chain, all under the digest. Two things it does not see:
 * a file's contents rewritten in place with the same size and date, which
 * fsck.fat never reads either, and a change only in the second file table,
 * which Linux never reads; the next full check repairs that copy.
 *
 * The table is mostly zeros, because BIRD is mostly free. The seal has a map
 * of the 4 KiB pages that had an entry when it was made, and only those are
 * read. Nothing can lead into another page unnoticed: a file or folder put
 * there needs a changed folder, and a chain that goes there needs a changed
 * entry in a page that is read. What is left is a chain that nothing leads to,
 * which costs free space and hurts no file. A power cut during a write leaves
 * such chains, but also Linux's mark in the boot sector, so that start still
 * runs the full check and frees them.
 *
 * A check that repaired something runs again, until one finds nothing. A power
 * cut while Linux removes a folder can free its cluster before its name. One
 * pass leaves that as a folder without a cluster. Linux 7 calls it damaged and
 * makes BIRD read-only as soon as an update looks at it. The second pass
 * deletes it, the third what is left of its long name.
 *
 * The device stays open while fsck.fat runs. Linux drops a block device's
 * cached pages at its last close, so this way fsck.fat finds both tables
 * already read, and the digest for the new seal costs no second pass.
 *
 * Only "-p -a DEVICE" is gated, the one call /init makes on a normal start.
 * Every other argument list goes to fsck.fat untouched.
 *
 * early-ahead.c runs the same reads a little earlier, so that they are in
 * memory by now. This program then judges what it finds there, as always.
 *
 * Freestanding AArch64 Linux, or a host build with -DEARLY_FATSEAL_HOST.
 */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;

#define SECTOR 512
#define MAX_RESERVED 64
#define MAX_FAT_BYTES (4u << 20)
#define MAX_CLUSTER 65536u
#define MAX_DIRS 4096u
#define PAGE 4096u
#define MAP_AT 64
#define MAP_BYTES (MAX_FAT_BYTES / PAGE / 8)
#define K1 0x9e3779b97f4a7c15ul
#define K2 0xc2b2ae3d27d4eb4ful

#ifdef BIRD_ONWARD
#pragma GCC diagnostic ignored "-Wunused-function" /* early-onward.c never writes and never starts fsck.fat. */
#endif
static const u8 MAGIC[12] = { 'B', 'I', 'R', 'D', 'F', 'A', 'T', 'S', 'E', 'A', 'L', 1 };
static u8 fat[MAX_FAT_BYTES];
static u8 block[MAX_CLUSTER];
static u32 dirs[MAX_DIRS];

#ifdef EARLY_FATSEAL_HOST
#include <fcntl.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
static const char *checker(void) { return getenv("EARLY_FATSEAL_FSCK"); }
static long sys_open(const char *path, int flags) { return open(path, flags); }
static long sys_pread(long fd, void *to, u64 n, u64 at) { return pread((int)fd, to, n, (off_t)at); }
static long sys_pwrite(long fd, const void *from, u64 n, u64 at) { return pwrite((int)fd, from, n, (off_t)at); }
static long sys_fsync(long fd) { return fsync((int)fd); }
#ifdef __linux__
static void no_read_ahead(long fd) { posix_fadvise((int)fd, 0, 0, POSIX_FADV_RANDOM); }
static void ask(long fd, u64 at, u64 n) { posix_fadvise((int)fd, (off_t)at, (off_t)n, POSIX_FADV_WILLNEED); }
#else
static void no_read_ahead(long fd) { (void)fd; }
static void ask(long fd, u64 at, u64 n) { (void)fd, (void)at, (void)n; }
#endif
static void sys_close(long fd) { close((int)fd); }
static void sys_write(const char *text, u64 n) { if (write(1, text, n)) {} }
static int run(char **argv, char **envp) {
    int status;
    pid_t pid = fork();
    (void)envp;
    if (pid < 0) return 8;
    if (!pid) { execv(checker(), argv); _exit(8); }
    if (waitpid(pid, &status, 0) != pid || !WIFEXITED(status)) return 8;
    return WEXITSTATUS(status);
}
#else
static long syscall6(long number, long a0, long a1, long a2, long a3, long a4) {
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
                     : "memory", "cc");
    return x0;
}
#ifndef EARLY_FATSEAL_FSCK
#define EARLY_FATSEAL_FSCK "/usr/sbin/fsck.fat"
#endif
static const char *checker(void) { return EARLY_FATSEAL_FSCK; }
static long sys_open(const char *path, int flags) { return syscall6(56, -100, (long)path, flags, 0, 0); }
static long sys_pread(long fd, void *to, u64 n, u64 at) { return syscall6(67, fd, (long)to, (long)n, (long)at, 0); }
static long sys_pwrite(long fd, const void *from, u64 n, u64 at) { return syscall6(68, fd, (long)from, (long)n, (long)at, 0); }
static long sys_fsync(long fd) { return syscall6(82, fd, 0, 0, 0, 0); }
/* POSIX_FADV_RANDOM */
static void no_read_ahead(long fd) { syscall6(223, fd, 0, 0, 1, 0); }
/* POSIX_FADV_WILLNEED: starts the reads and waits for none. */
static void ask(long fd, u64 at, u64 n) { syscall6(223, fd, (long)at, (long)n, 3, 0); }
static void sys_close(long fd) { syscall6(57, fd, 0, 0, 0, 0); }
static void sys_write(const char *text, u64 n) { syscall6(64, 1, (long)text, (long)n, 0, 0); }
static int run(char **argv, char **envp) {
    int status = 0;
    /* clone(SIGCHLD): a plain fork. */
    long pid = syscall6(220, 17, 0, 0, 0, 0);
    if (pid < 0) return 8;
    if (!pid) {
        syscall6(221, (long)checker(), (long)argv, (long)envp, 0, 0);
        for (;;) syscall6(93, 8, 0, 0, 0, 0);
    }
    if (syscall6(260, pid, (long)&status, 0, 0, 0) != pid || (status & 0x7f)) return 8;
    return (status >> 8) & 0xff;
}
#endif

static u32 le16(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8; }
static u32 le32(const u8 *p) { return le16(p) | le16(p + 2) << 16; }
#ifndef BIRD_SEAL_READS
#define BIRD_SEAL_READS 0
#endif
static u64 le64(const u8 *p) {
#if BIRD_SEAL_READS && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
    u64 w;
    __builtin_memcpy(&w, p, sizeof w);
    return w;
#else
    return (u64)le32(p) | (u64)le32(p + 4) << 32;
#endif
}
static void put64(u8 *p, u64 v) { int i; for (i = 0; i < 8; i++) p[i] = (u8)(v >> (8 * i)); }

struct digest { u64 a, b, bytes; };

/* Two independent 64-bit lanes over 8-byte words. This guards against
 * changes, not against someone forging a seal: whoever can write the seal
 * can write the files. Every length here is a multiple of 8. */
static void absorb(struct digest *d, const u8 *p, u64 n) {
#if BIRD_SEAL_READS && defined(EARLY_FATSEAL_PART)
    /* Only bird-ahead, which can neither check nor make a seal. */
    (void)d;
    (void)p;
    (void)n;
#else
    u64 i;
    for (i = 0; i + 8 <= n; i += 8) {
        u64 w = le64(p + i);
        d->a = (d->a ^ w) * K1;
        d->a ^= d->a >> 29;
        d->b = (d->b + w) * K2;
        d->b ^= d->b >> 31;
    }
    d->bytes += n;
#endif
}

/* In pieces of the kernel's read-ahead window. One 1 MiB request makes Linux
 * read 2 MiB, because it also reads ahead behind each window. */
#define PIECE (128u << 10)
static int read_all(long fd, u8 *to, u64 size, u64 at) {
    while (size) {
        long got = sys_pread(fd, to, size < PIECE ? size : PIECE, at);
        if (got <= 0) return 0;
        to += got;
        at += (u64)got;
        size -= (u64)got;
    }
    return 1;
}

static int in_map(const u8 *map, u32 page) { return map[page / 8] >> (page % 8) & 1; }

/* The pages of the first table named by the map, as one run each. */
static int read_table(long fd, const u8 *map, u64 at, u32 bytes) {
    u32 page = 0, pages = (bytes + PAGE - 1) / PAGE;
    while (page < pages) {
        u32 first = page, from, to;
        while (page < pages && in_map(map, page)) page++;
        from = first * PAGE;
        to = page * PAGE < bytes ? page * PAGE : bytes;
        if (page > first && !read_all(fd, fat + from, to - from, at + from)) return 0;
        while (page < pages && !in_map(map, page)) page++;
    }
    return 1;
}

/* Ask for a folder's first piece, and for what follows it on the card without a gap.
 * Not for more than MOST_ASKED: a damaged entry may lead into a large file. */
#define MOST_ASKED (64u << 10)
static void ask_folder(long fd, const u8 *fat, u64 data, u32 first, u32 clusters, u32 cluster_bytes) {
    u32 end = first;
    if (first < 2 || first >= clusters) return;
    do end++;
    while (end < clusters && (end - first) * cluster_bytes < MOST_ASKED && (le32(fat + (u64)(end - 1) * 4) & 0x0fffffff) == end);
    ask(fd, data + (u64)(first - 2) * cluster_bytes, (u64)(end - first) * cluster_bytes);
}

/* Digest of what the check depends on. Returns the seal's sector, or 0 for
 * a volume this program does not vouch for. With make, the map is made from
 * the whole table. Otherwise it comes from the seal on the card. */
static u32 measure(long fd, struct digest *d, u8 *map, int make) {
    u8 boot[SECTOR];
    u32 reserved, fat_sectors, cluster_bytes, clusters, info, backup, seal, i, bytes, dir, dir_count = 1;
    u64 data;

    d->a = K2;
    d->b = K1;
    d->bytes = 0;
    if (!read_all(fd, boot, SECTOR, 0)) return 0;
    reserved = le16(boot + 14);
    fat_sectors = le32(boot + 36);
    info = le16(boot + 48);
    backup = le16(boot + 50);
    cluster_bytes = (u32)boot[13] * SECTOR;
    /* FAT32 with 512-byte sectors and two tables, as birdOS makes BIRD. */
    if (boot[510] != 0x55 || boot[511] != 0xaa || le16(boot + 11) != SECTOR || le16(boot + 22) != 0 ||
        boot[16] != 2 || !cluster_bytes || cluster_bytes > MAX_CLUSTER ||
        reserved < 16 || reserved > MAX_RESERVED || !fat_sectors || fat_sectors > MAX_FAT_BYTES / SECTOR)
        return 0;
    seal = reserved - 1;
    if (seal == info || (backup && seal >= backup && seal <= backup + 2)) return 0;
#if BIRD_SEAL_READS
    /* The same reserved sectors in order, up to but excluding the seal. */
    _Static_assert(MAX_RESERVED * SECTOR <= sizeof block, "reserved sectors must fit");
    if (!read_all(fd, block, (u64)seal * SECTOR, 0)) return 0;
    absorb(d, block, (u64)seal * SECTOR);
#else
    for (i = 0; i < reserved; i++) {
        if (i == seal) continue;
        if (!read_all(fd, block, SECTOR, (u64)i * SECTOR)) return 0;
        absorb(d, block, SECTOR);
    }
#endif
    bytes = fat_sectors * SECTOR;
    if (make) {
        for (i = 0; i < MAP_BYTES; i++) map[i] = 0;
        if (!read_all(fd, fat, bytes, (u64)reserved * SECTOR)) return 0;
        for (i = 0; i < bytes; i++)
            if (fat[i]) map[i / PAGE / 8] |= (u8)(1u << (i / PAGE % 8));
    } else if (!read_all(fd, block, SECTOR, (u64)seal * SECTOR)) {
        return 0;
    } else {
        for (i = 0; i < MAP_BYTES; i++) map[i] = block[MAP_AT + i];
    }
    /* What follows is small and scattered, so read only that, not what lies behind it. */
    no_read_ahead(fd);
    if (!make && !read_table(fd, map, (u64)reserved * SECTOR, bytes)) return 0;
    absorb(d, map, MAP_BYTES);
    for (i = 0; i < bytes; i += PAGE)
        if (in_map(map, i / PAGE)) absorb(d, fat + i, bytes - i < PAGE ? bytes - i : PAGE);
    clusters = fat_sectors * (SECTOR / 4);
    data = ((u64)reserved + 2ul * fat_sectors) * SECTOR;
    dirs[0] = le32(boot + 44);
    ask_folder(fd, fat, data, dirs[0], clusters, cluster_bytes);
    for (dir = 0; dir < dir_count; dir++) {
        u32 cluster = dirs[dir], steps = 0;
        int end = 0;
        while (!end && cluster < 0x0ffffff8) {
            u32 at;
            if (cluster < 2 || cluster >= clusters || ++steps > clusters) return 0;
            if (!read_all(fd, block, cluster_bytes, data + (u64)(cluster - 2) * cluster_bytes)) return 0;
            absorb(d, block, cluster_bytes);
            for (at = 0; at < cluster_bytes; at += 32) {
                const u8 *e = block + at;
                u32 next;
                if (e[0] == 0) { end = 1; break; }
                /* Deleted, long-name or volume-label entry, "." and "..". */
                if (e[0] == 0xe5 || (e[11] & 0x08) || e[0] == '.' || !(e[11] & 0x10)) continue;
                /* A loop of directories fills this table and ends in a full check. */
                if (dir_count == MAX_DIRS) return 0;
                next = le16(e + 26) | le16(e + 20) << 16;
                dirs[dir_count++] = next;
                /* It is read soon. The card can fetch it while this folder is looked through,
                 * and folders that lie side by side come in one read. */
                ask_folder(fd, fat, data, next, clusters, cluster_bytes);
            }
            /* A page that was not read holds zeros here, which ends in a full check. */
            cluster = le32(fat + (u64)cluster * 4) & 0x0fffffff;
        }
    }
    return seal;
}

#ifndef EARLY_FATSEAL_PART /* early-ahead.c takes the reads above and goes its own way. */
/* fsck.fat asks for each table in one request and would make Linux read twice
 * its size. Bring both in, in small pieces, before it starts. What is already
 * read costs nothing. A failure here only costs time: fsck.fat reads itself. */
static void tables_ahead(long fd) {
    u8 boot[SECTOR];
    u64 at, end;
    if (!read_all(fd, boot, SECTOR, 0)) return;
    if (!le32(boot + 36) || le32(boot + 36) > MAX_FAT_BYTES / SECTOR) return;
    at = (u64)le16(boot + 14) * SECTOR;
    end = at + 2ul * le32(boot + 36) * SECTOR;
    for (; at < end; at += sizeof(block))
        if (!read_all(fd, block, end - at < sizeof(block) ? end - at : sizeof(block), at)) return;
}

static void make_seal(u8 *s, const struct digest *d, const u8 *map) {
    u32 i;
    for (i = 0; i < SECTOR; i++) s[i] = 0;
    for (i = 0; i < sizeof(MAGIC); i++) s[i] = MAGIC[i];
    put64(s + 16, d->a);
    put64(s + 24, d->b);
    put64(s + 32, d->bytes);
    put64(s + 40, ~d->a);
    put64(s + 48, ~d->b);
    put64(s + 56, ~d->bytes);
    for (i = 0; i < MAP_BYTES; i++) s[MAP_AT + i] = map[i];
}

static int same(const u8 *a, const u8 *b, u32 n) {
    u32 i;
    for (i = 0; i < n; i++)
        if (a[i] != b[i]) return 0;
    return 1;
}

/* 1: the seal matches. 0: it does not, and the sector may be written.
 * -1: the sector holds something else, so leave it alone. */
static int sealed(long fd, u32 sector, const struct digest *d, const u8 *map) {
    u8 have[SECTOR], want[SECTOR];
    u32 i;
    if (!read_all(fd, have, SECTOR, (u64)sector * SECTOR)) return -1;
    make_seal(want, d, map);
    if (same(have, want, SECTOR)) return 1;
    if (same(have, MAGIC, sizeof(MAGIC))) return 0;
    for (i = 0; i < SECTOR; i++)
        if (have[i]) return -1;
    return 0;
}

#ifdef BIRD_ONWARD /* early-onward.c asks only this, in its own process. */
int bird_sealed(const char *device);
int bird_sealed(const char *device) {
    struct digest d;
    u8 map[MAP_BYTES];
    long fd = sys_open(device, 02000000 /* O_CLOEXEC */);
    u32 sector = fd >= 0 ? measure(fd, &d, map, 0) : 0;
    int clean = sector && sealed(fd, sector, &d, map) == 1;
    if (fd >= 0) sys_close(fd);
    return clean;
}
#else
static int text_is(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}

static int fatseal(int argc, char **argv, char **envp) {
    static const char note[] = "fsck.fat skipped: BIRD unchanged since its last clean check\n";
    struct digest d;
    u8 seal[SECTOR], map[MAP_BYTES];
    u32 sector;
    long fd;
    int status, first;

    if (!checker()) return 8;
    if (argc != 4 || !text_is(argv[1], "-p") || !text_is(argv[2], "-a")) return run(argv, envp);
    fd = sys_open(argv[3], 0);
    if (fd >= 0) {
        sector = measure(fd, &d, map, 0);
        if (sector && sealed(fd, sector, &d, map) == 1) {
            sys_close(fd);
            sys_write(note, sizeof(note) - 1);
            return 0;
        }
    }
    if (fd >= 0) tables_ahead(fd);
    status = first = run(argv, envp);
    for (int more = 3; status == 1 && more; more--) status = run(argv, envp);
    /* fsck.fat leaves its repairs in memory. Linux writes them at the device's last close,
     * and that may not be ours. */
    if (fd >= 0) sys_fsync(fd);
    if (status || fd < 0) {
        if (fd >= 0) sys_close(fd);
        return status;
    }
    /* Clean. Seal what is on the card now, which the last, repair-free check left as it was. */
    sector = measure(fd, &d, map, 1);
    if (sector && sealed(fd, sector, &d, map) == 0) {
        long out = sys_open(argv[3], 2);
        make_seal(seal, &d, map);
        if (out >= 0) {
            if (sys_pwrite(out, seal, SECTOR, (u64)sector * SECTOR) == SECTOR) sys_fsync(out);
            sys_close(out);
        }
    }
    sys_close(fd);
    return first;
}

#ifdef EARLY_FATSEAL_HOST
int main(int argc, char **argv) { return fatseal(argc, argv, 0); }
#else
static void start_c(long *stack) __attribute__((used, noinline, noreturn));
static void start_c(long *stack) {
    int argc = (int)stack[0];
    char **argv = (char **)(stack + 1);
    int status = fatseal(argc, argv, argv + argc + 1);
    for (;;) syscall6(93, status, 0, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
#endif /* BIRD_ONWARD */
#endif /* EARLY_FATSEAL_PART */
