/*
 * Let DATA fill the card on the first start of a freshly written image.
 *
 * One image has to fit every card, so it carries a small exFAT volume whose
 * allocation table already has room for a large one (provision/growable.py).
 * Growing it changes the bitmap, the two boot regions and the partition length.
 * No file moves, so games copied before the first start survive.
 *
 * The tool sits at the top of BIRD only on a fresh image, and early start-up
 * deletes it after success. The order below keeps a power cut harmless: the
 * partition length is written last, and running the tool again finishes the job.
 *
 *   bird-grow DISK DATA-PARTITION
 *
 * Exit status: 0 DATA fills the card, 1 refused or failed.
 * Freestanding AArch64 Linux. The host build takes an image file as DISK and
 * the DATA offset from its partition table.
 */

typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;

#define SECTOR 512
#define BOOT_SECTORS 12
#define MAX_CLUSTER (128 * 1024)
#define MAX_MAP (2 * 1024 * 1024) /* 2 TiB of 128 KiB clusters */
#define DATA_ENTRY (446 + 16)

static u8 map[MAX_MAP + MAX_CLUSTER];
static u8 boot[SECTOR * BOOT_SECTORS], spare[SECTOR * BOOT_SECTORS];
static u8 sector[SECTOR], block[MAX_CLUSTER];
static int disk, data;
static u64 data_base; /* 0 on the device, where data is the partition */

#ifdef BIRD_GROW_HOST
#include <fcntl.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
/* Tests stop after a number of writes, tearing the last one in half. */
static int writes_left = -1;
static long read_at(int fd, void *to, u64 size, u64 at) {
    return pread(fd, to, size, (off_t)at);
}
static long write_at(int fd, const void *from, u64 size, u64 at) {
    if (writes_left == 0) {
        if (pwrite(fd, from, size / 1024 * 512, (off_t)at) < 0) _exit(98);
        _exit(99);
    }
    if (writes_left > 0) writes_left--;
    return pwrite(fd, from, size, (off_t)at);
}
static int flush(int fd) { return fsync(fd) == 0; }
static u64 disk_bytes(void) {
    struct stat st;
    return fstat(disk, &st) ? 0 : (u64)st.st_size;
}
static int open_data(const char *path, u32 start, u64 length) {
    (void)path, (void)length;
    data = disk;
    data_base = (u64)start * SECTOR;
    return 1;
}
static int open_disk(const char *path) { return open(path, O_RDWR); }
#else
static long call(long number, long a0, long a1, long a2, long a3) {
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
static long read_at(int fd, void *to, u64 size, u64 at) {
    return call(67, fd, (long)to, (long)size, (long)at);
}
static long write_at(int fd, const void *from, u64 size, u64 at) {
    return call(68, fd, (long)from, (long)size, (long)at);
}
static int flush(int fd) { return call(82, fd, 0, 0, 0) == 0; }
static int open_disk(const char *path) {
    return (int)call(56, -100, (long)path, 02 | 02000000, 0); /* RDWR|CLOEXEC */
}
static u64 disk_bytes(void) {
    u64 size = 0;
    return call(29, disk, 0x80081272, (long)&size, 0) ? 0 : size; /* BLKGETSIZE64 */
}
/* Tell the kernel the new length first. Writes past the old one need it, and
 * going through the partition keeps its page cache coherent for the mount. */
static struct {
    long long start, length;
    int number;
    char names[128];
} partition;
static struct { int op, flags, length; void *data; } request;
static int open_data(const char *path, u32 start, u64 length) {
    partition.start = (long long)start * SECTOR;
    partition.length = (long long)length * SECTOR;
    partition.number = 2;
    request.op = 3; /* BLKPG_RESIZE_PARTITION */
    request.length = sizeof(partition);
    request.data = &partition;
    if (call(29, disk, 0x1269, (long)&request, 0)) return 0;
    data = open_disk(path);
    return data >= 0;
}
#endif

static u32 le32(const u8 *p) {
    return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24;
}
static u64 le64(const u8 *p) { return le32(p) | (u64)le32(p + 4) << 32; }
static void put32(u8 *p, u32 v) {
    for (int i = 0; i < 4; i++) p[i] = (u8)(v >> 8 * i);
}
static void put64(u8 *p, u64 v) {
    put32(p, (u32)v);
    put32(p + 4, (u32)(v >> 32));
}

static int get(int fd, u8 *to, u64 size, u64 at) {
    while (size) {
        long n = read_at(fd, to, size, at);
        if (n <= 0) return 0;
        to += n, at += (u64)n, size -= (u64)n;
    }
    return 1;
}
static int put(int fd, const u8 *from, u64 size, u64 at) {
    while (size) {
        long n = write_at(fd, from, size, at);
        if (n <= 0) return 0;
        from += n, at += (u64)n, size -= (u64)n;
    }
    return 1;
}

static u32 checksum(const u8 *region) {
    u32 sum = 0;
    for (u32 i = 0; i < 11 * SECTOR; i++)
        if (i != 106 && i != 107 && i != 112) sum = (sum >> 1 | sum << 31) + region[i];
    return sum;
}

static int valid(const u8 *region, u32 start) {
    static const u8 name[8] = {'E', 'X', 'F', 'A', 'T', ' ', ' ', ' '};
    u32 sum = checksum(region);
    for (int i = 0; i < 8; i++)
        if (region[3 + i] != name[i]) return 0;
    for (int i = 0; i < SECTOR; i += 4)
        if (le32(region + 11 * SECTOR + i) != sum) return 0;
    /* One table, 512-byte sectors and clusters of 4 to 128 KiB. */
    return le64(region + 64) == start && region[108] == 9 && region[109] >= 3 &&
           region[109] <= 8 && region[110] == 1;
}

static u64 fat_at, heap_at;
static u32 cluster_bytes, clusters;

static u64 cluster_at(u32 cluster) {
    return heap_at + (u64)(cluster - 2) * cluster_bytes;
}
static int usable(u32 cluster) { return cluster >= 2 && cluster - 2 < clusters; }
static u32 next(u32 cluster) {
    u64 at = fat_at + (u64)cluster * 4;
    return get(data, sector, SECTOR, at & ~511ULL) ? le32(sector + (at & 511)) : 0;
}
static int bit(u32 i) { return map[i / 8] >> (i % 8) & 1; }

/* Lowest run of free clusters. A rerun picks the same one. */
static u32 free_run(u32 length) {
    for (u32 i = 0, run = 0; i < clusters; i++) {
        run = bit(i) ? 0 : run + 1;
        if (run == length) return i + 3 - length;
    }
    return 0;
}

static int write_chain(u32 first, u32 length) {
    for (u32 i = 0; i < length;) {
        u64 at = fat_at + (u64)(first + i) * 4;
        if (!get(data, sector, SECTOR, at & ~511ULL)) return 0;
        for (u32 in = (u32)(at & 511); in < SECTOR && i < length; in += 4, i++)
            put32(sector + in, i + 1 == length ? 0xffffffff : first + i + 1);
        if (!put(data, sector, SECTOR, at & ~511ULL)) return 0;
    }
    return 1;
}

static int grow_map(u32 root) {
    u32 dir = root, offset = 0, first, held, needed, bytes = (clusters + 7) / 8;
    u64 length, entry;

    for (u32 steps = 0;; steps++) {
        if (!usable(dir) || steps == 1024 || !get(data, block, cluster_bytes, cluster_at(dir)))
            return 0;
        for (offset = 0; offset < cluster_bytes; offset += 32)
            if (block[offset] == 0x81 || block[offset] == 0) break;
        if (offset < cluster_bytes) break;
        dir = next(dir);
    }
    if (block[offset] != 0x81) return 0;
    entry = cluster_at(dir) + offset;
    first = le32(block + offset + 20);
    length = le64(block + offset + 24);
    if (length == bytes) return 1;
    if (!length || length > bytes) return 0;

    held = (u32)((length + cluster_bytes - 1) / cluster_bytes);
    needed = (bytes + cluster_bytes - 1) / cluster_bytes;
    for (u32 i = 0, at = first; i < held; i++, at = next(at)) {
        if (!usable(at) || !get(data, map + (u64)i * cluster_bytes, cluster_bytes, cluster_at(at)))
            return 0;
    }
    for (u64 i = length; i < (u64)needed * cluster_bytes; i++) map[i] = 0;
    if (needed == held) {
        for (u32 i = 0, at = first; i < held; i++, at = next(at))
            if (!usable(at) || !put(data, map + (u64)i * cluster_bytes, cluster_bytes, cluster_at(at)))
                return 0;
    } else {
        u32 to = free_run(needed);
        if (!to) return 0;
        for (u32 i = 0, at = first; i < held; i++, at = next(at)) {
            if (!usable(at) || !bit(at - 2)) return 0;
            map[(at - 2) / 8] &= (u8)~(1u << (at - 2) % 8);
        }
        for (u32 i = to - 2; i < to - 2 + needed; i++) map[i / 8] |= (u8)(1u << i % 8);
        if (!put(data, map, (u64)needed * cluster_bytes, cluster_at(to)) || !write_chain(to, needed))
            return 0;
        first = to;
    }
    if (!flush(data) || !get(data, sector, SECTOR, entry & ~511ULL)) return 0;
    put32(sector + (entry & 511) + 20, first);
    put64(sector + (entry & 511) + 24, bytes);
    return put(data, sector, SECTOR, entry & ~511ULL) && flush(data);
}

static int grow(const char *disk_path, const char *data_path) {
    u64 total, length, room;
    u32 start, old, heap, shift, capacity;
    int main_ok, spare_ok, i;

    disk = open_disk(disk_path);
    if (disk < 0 || !get(disk, sector, SECTOR, 0)) return 1;
    if (sector[510] != 0x55 || sector[511] != 0xaa) return 1;
    /* Exactly BIRD and DATA. Never take space someone gave to a partition. */
    if (sector[450] != 0x0c || sector[DATA_ENTRY + 4] != 7) return 1;
    for (i = DATA_ENTRY + 16; i < 510; i++)
        if (sector[i]) return 1;
    start = le32(sector + DATA_ENTRY + 8);
    old = le32(sector + DATA_ENTRY + 12);
    total = disk_bytes() / SECTOR;
    if (total > 0xffffffffULL) total = 0xffffffffULL;
    if (!start || !old || total < (u64)start + old) return 1;
    length = total - start;

    if (!open_data(data_path, start, length)) return 1;
    if (!get(data, boot, sizeof(boot), data_base) ||
        !get(data, spare, sizeof(spare), data_base + sizeof(boot)))
        return 1;
    main_ok = valid(boot, start);
    spare_ok = valid(spare, start);
    if (!main_ok) {
        if (!spare_ok) return 1;
        for (i = 0; i < (int)sizeof(boot); i++) boot[i] = spare[i];
    }
    shift = boot[109];
    heap = le32(boot + 88);
    cluster_bytes = SECTOR << shift;
    if (le32(boot + 84) > 1u << 24) return 1;
    capacity = le32(boot + 84) * (SECTOR / 4) - 2;
    if (capacity > MAX_MAP * 8U) capacity = MAX_MAP * 8U;
    if (length <= heap) return 1;
    room = (length - heap) >> shift;
    if (room > capacity) {
        room = capacity;
        length = heap + (room << shift);
        if (!open_data(data_path, start, length)) return 1;
    }
    if (room < le32(boot + 92) || length < old) return 1;
    clusters = (u32)room;
    fat_at = data_base + (u64)le32(boot + 80) * SECTOR;
    heap_at = data_base + (u64)heap * SECTOR;

    if (!grow_map(le32(boot + 96))) return 1;
    if (!main_ok || !spare_ok || le32(boot + 92) != clusters || le64(boot + 72) != length ||
        le32(spare + 92) != clusters || le64(spare + 72) != length) {
        u32 sum;
        put64(boot + 72, length);
        put32(boot + 92, clusters);
        boot[112] = 0xff; /* percent in use: unknown */
        sum = checksum(boot);
        for (i = 0; i < SECTOR; i += 4) put32(boot + 11 * SECTOR + i, sum);
        /* The damaged one first: a cut here must never leave two of those. */
        u64 first = main_ok ? sizeof(boot) : 0;
        if (!put(data, boot, sizeof(boot), data_base + first) || !flush(data) ||
            !put(data, boot, sizeof(boot), data_base + sizeof(boot) - first) || !flush(data))
            return 1;
    }
    if (length != old) {
        if (!get(disk, sector, SECTOR, 0)) return 1;
        put32(sector + DATA_ENTRY + 12, (u32)length);
        if (!put(disk, sector, SECTOR, 0) || !flush(disk)) return 1;
    }
    return 0;
}

#ifdef BIRD_GROW_HOST
int main(int argc, char **argv) {
    if (getenv("BIRD_GROW_STOP")) writes_left = atoi(getenv("BIRD_GROW_STOP"));
    return argc == 3 ? grow(argv[1], argv[2]) : 1;
}
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status = stack[0] == 3 ? grow((const char *)stack[2], (const char *)stack[3]) : 1;
    for (;;) call(93, status, 0, 0, 0);
}
__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c\n");
}
#endif
