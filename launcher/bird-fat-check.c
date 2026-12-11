/*
 * Read-only check of the card's BIRD FAT32 partition for duplicate 8.3 names.
 *
 * macOS's FSKit FAT writer can create them, and the boot-time fsck then renames
 * an intact file, which breaks release verification. Card mode runs this after
 * the computer ejects the card and before the device restarts.
 *
 * Exit status: 0 clean, 1 duplicates found, 2 could not be checked.
 * Freestanding AArch64 Linux. The argument is the whole disk: the USB gadget
 * writes through that device's page cache, which a partition node does not share.
 */

typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;

#define MAX_NAMES 8192
#define MAX_DIRS 256
#define MAX_FAT_BYTES (4 * 1024 * 1024)
#define MAX_CLUSTER 65536

static u8 fat[MAX_FAT_BYTES];
static u8 cluster_data[MAX_CLUSTER];
static u8 names[MAX_NAMES][11];
static u32 dirs[MAX_DIRS];

#ifdef BIRD_FAT_CHECK_HOST
#include <fcntl.h>
#include <unistd.h>
static long open_disk(const char *path) { return open(path, O_RDONLY); }
static long read_at(long fd, void *to, u64 size, u64 at) {
    return pread((int)fd, to, size, (off_t)at);
}
#else
static long syscall4(long number, long a0, long a1, long a2, long a3) {
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x8 __asm__("x8") = number;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x8)
                     : "memory", "cc");
    return x0;
}
static long open_disk(const char *path) {
    return syscall4(56, -100, (long)path, 0, 0);
}
static long read_at(long fd, void *to, u64 size, u64 at) {
    return syscall4(67, fd, (long)to, (long)size, (long)at);
}
#endif

static u32 le16(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8; }
static u32 le32(const u8 *p) { return le16(p) | le16(p + 2) << 16; }

static int read_all(long fd, u8 *to, u64 size, u64 at) {
    while (size) {
        long got = read_at(fd, to, size, at);
        if (got <= 0) return 0;
        to += got;
        at += (u64)got;
        size -= (u64)got;
    }
    return 1;
}

static int same_name(const u8 *a, const u8 *b) {
    int i;
    for (i = 0; i < 11; i++)
        if (a[i] != b[i]) return 0;
    return 1;
}

static int check(const char *path) {
    u8 sector[512];
    u64 base, data;
    u32 cluster_bytes, fat_bytes, clusters, dir_count = 1, dir;
    int bad = 0;
    long fd = open_disk(path);

    if (fd < 0 || !read_all(fd, sector, 512, 0)) return 2;
    if (sector[510] != 0x55 || sector[511] != 0xaa) return 2;
    /* MBR entry 1 is BIRD, FAT32 (0x0b or 0x0c). */
    if (sector[450] != 0x0b && sector[450] != 0x0c) return 2;
    base = (u64)le32(sector + 454) * 512;
    if (!read_all(fd, sector, 512, base)) return 2;
    if (sector[510] != 0x55 || sector[511] != 0xaa || le16(sector + 11) != 512 ||
        le16(sector + 22) != 0 || sector[13] == 0)
        return 2;
    cluster_bytes = (u32)sector[13] * 512;
    if (cluster_bytes > MAX_CLUSTER) return 2;
    if (le32(sector + 36) > MAX_FAT_BYTES / 512) return 2;
    fat_bytes = le32(sector + 36) * 512;
    clusters = fat_bytes / 4;
    data = base + ((u64)le16(sector + 14) + (u64)sector[16] * le32(sector + 36)) * 512;
    if (!read_all(fd, fat, fat_bytes, base + (u64)le16(sector + 14) * 512)) return 2;
    dirs[0] = le32(sector + 44);

    for (dir = 0; dir < dir_count; dir++) {
        u32 cluster = dirs[dir], count = 0, steps = 0;
        int end = 0;
        while (!end && cluster < 0x0ffffff8) {
            u32 at;
            if (cluster < 2 || cluster >= clusters || ++steps > clusters) return 2;
            if (!read_all(fd, cluster_data, cluster_bytes,
                          data + (u64)(cluster - 2) * cluster_bytes))
                return 2;
            for (at = 0; at < cluster_bytes; at += 32) {
                const u8 *e = cluster_data + at;
                u32 i, child;
                if (e[0] == 0) { end = 1; break; }
                /* Deleted, long-name or volume-label entry, "." and "..". */
                if (e[0] == 0xe5 || (e[11] & 0x08) || e[0] == '.') continue;
                if (count == MAX_NAMES) return 2;
                for (i = 0; i < count; i++)
                    if (same_name(names[i], e)) { bad = 1; break; }
                for (i = 0; i < 11; i++) names[count][i] = e[i];
                count++;
                if (!(e[11] & 0x10)) continue;
                child = le16(e + 26) | le16(e + 20) << 16;
                /* Every directory is entered once; a loop fills this table. */
                if (dir_count == MAX_DIRS) return 2;
                dirs[dir_count++] = child;
            }
            cluster = le32(fat + (u64)cluster * 4) & 0x0fffffff;
        }
    }
    return bad;
}

#ifdef BIRD_FAT_CHECK_HOST
int main(int argc, char **argv) { return argc == 2 ? check(argv[1]) : 2; }
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status = stack[0] == 2 ? check((const char *)stack[2]) : 2;
    for (;;) syscall4(93, status, 0, 0, 0);
}
__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c\n");
}
#endif
