/*
 * The one blkid question early startup asks: the label of a FAT32 volume.
 *
 *   blkid -p -n vfat -s LABEL -o value DEVICE
 *
 * Replaces util-linux blkid and libblkid in the early archive. Like libblkid,
 * the root directory's label entry wins over the boot sector's copy. Anything
 * else is refused, so the caller takes its general path.
 * Exit status: 0 label printed, 2 no FAT32 label, 4 other use.
 * Freestanding AArch64 Linux.
 */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;

#ifdef BIRD_HOST
#include <fcntl.h>
#include <unistd.h>
static long open_device(const char *path) { return open(path, O_RDONLY); }
static long read_at(long fd, void *to, u64 size, u64 at) { return pread((int)fd, to, size, (off_t)at); }
static long put(const void *from, u64 size) { return write(1, from, size); }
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
static long open_device(const char *path) { return syscall4(56, -100, (long)path, 0, 0); }
static long read_at(long fd, void *to, u64 size, u64 at) { return syscall4(67, fd, (long)to, (long)size, (long)at); }
#ifndef BIRD_ONWARD
static long put(const void *from, u64 size) { return syscall4(64, 1, (long)from, (long)size, 0); }
#else /* early-onward.c asks in its own process, and reads what would be printed. */
static u8 printed[13];
static long put(const void *from, u64 size) {
    for (u32 i = 0; i < size && i < sizeof printed; i++) printed[i] = ((const u8 *)from)[i];
    return (long)size;
}
#endif
#endif

static u32 le16(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8; }
static u32 le32(const u8 *p) { return le16(p) | le16(p + 2) << 16; }

static int same(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}

static int print_label(const u8 *name) {
    u8 out[12];
    u32 i, n = 11;
    while (n && name[n - 1] == ' ') n--;
    if (!n) return 2;
    /* Shell command substitution drops NULs and trailing newlines. Never
     * let a malformed volume name turn into the selected label. */
    for (i = 0; i < n; i++) {
        if (name[i] < 0x20) return 2;
        out[i] = name[i];
    }
    out[n] = '\n';
    return put(out, n + 1) == (long)(n + 1) ? 0 : 2;
}

static int label(const char *path) {
    static const char none[] = "NO NAME    ";
    u8 boot[512], s[512], entry[4];
    u32 spc, reserved, fat_sectors, clusters, cluster, steps, i, at;
    u64 data;
    long fd = open_device(path);

    if (fd < 0 || read_at(fd, boot, 512, 0) != 512) return 2;
    spc = boot[13];
    reserved = le16(boot + 14);
    fat_sectors = le32(boot + 36);
    if (boot[510] != 0x55 || boot[511] != 0xaa || le16(boot + 11) != 512 || !spc || (spc & (spc - 1)) ||
        !reserved || !boot[16] || le16(boot + 17) || le16(boot + 22) || !fat_sectors || fat_sectors > 1u << 21)
        return 2;
    data = reserved + (u64)boot[16] * fat_sectors;
    clusters = fat_sectors * 128;
    cluster = le32(boot + 44);
    /* A damaged chain must end. 1,024 clusters is far past any real root. */
    for (steps = 0; cluster >= 2 && cluster < clusters && steps < 1024; steps++) {
        for (i = 0; i < spc; i++) {
            if (read_at(fd, s, 512, (data + (u64)(cluster - 2) * spc + i) * 512) != 512) return 2;
            for (at = 0; at < 512; at += 32) {
                if (!s[at]) goto boot_sector;
                if (s[at] != 0xe5 && (s[at + 11] & 0x3f) != 0x0f && (s[at + 11] & 0x18) == 0x08)
                    return print_label(s + at);
            }
        }
        if (read_at(fd, entry, 4, (u64)reserved * 512 + (u64)cluster * 4) != 4) return 2;
        cluster = le32(entry) & 0x0fffffff;
    }
boot_sector:
    if (boot[66] != 0x29) return 2;
    for (i = 0; i < 11 && boot[71 + i] == (u8)none[i]; i++) ;
    return i == 11 ? 2 : print_label(boot + 71);
}

#ifdef BIRD_ONWARD
int bird_label_is(const char *device, const char *want);
int bird_label_is(const char *device, const char *want) {
    u32 i = 0;
    if (label(device)) return 0;
    while (printed[i] != '\n') i++;
    printed[i] = 0;
    return same((const char *)printed, want);
}
#else
static int run(long argc, const char *const *argv) {
    static const char *const use[] = {"-p", "-n", "vfat", "-s", "LABEL", "-o", "value"};
    u32 i;
    if (argc != 9) return 4;
    for (i = 0; i < 7; i++)
        if (!same(argv[i + 1], use[i])) return 4;
    return label(argv[8]);
}

#ifdef BIRD_HOST
int main(int argc, char **argv) { return run(argc, (const char *const *)argv); }
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status = run(stack[0], (const char *const *)(stack + 1));
    for (;;) syscall4(93, status, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
#endif /* BIRD_ONWARD */
