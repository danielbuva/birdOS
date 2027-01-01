/*
 * The release check of every start, in one process.
 *
 *   bird-release-verify hook ROOT RELEASE
 *       What bird-release-loader.sh checks before it runs the release's own
 *       post-flash.sh: the manifest matches .complete, and the manifest's one
 *       post-flash.sh record matches the file. Prints "BYTES SHA256".
 *   bird-release-verify runtime ROOT RELEASE HOOK_BYTES HOOK_SHA256 [TARGET]
 *       What post-flash.sh's verify_release_runtime checks: the whole manifest
 *       by the same rules, then the size and SHA-256 of mount-storage.sh and
 *       every bird/ file, but only the size of the menu's background. Its
 *       digest is checked once applications are ready (bird-ready.c).
 *       In a release with bird.sqfs (docs/BIRD_PACK.md) that one file stands
 *       for the bird/ files, and it is then mounted at TARGET: the file that
 *       was hashed, not one opened again by name.
 *
 * ROOT is the release folder. Exit 0 only when every check passed. Any other
 * status says nothing: the caller then runs the shell checks, which decide
 * and name the failure. So this program may refuse what the shell accepts and
 * must never accept what the shell refuses
 * (kernel/rocknix/tests/test-release-verify.py compares the two).
 *
 * It replaces about a dozen shell, awk, stat and hash processes. Hashing uses
 * the kernel's SHA-256 through AF_ALG, like bird-sha256.c.
 * Freestanding AArch64 Linux, or a host build with -DBIRD_RELEASE_VERIFY_HOST.
 */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;

#define MANIFEST_MAX (512u << 10)
#define FILES_MAX 2048
#define PATH_MAX_BYTES 1024

static u8 manifest[MANIFEST_MAX + 1];
/* Check fewer pairs of names. Off. The list lives only during parse(),
 * between the reads of the manifest and the reads of the files. */
#ifndef BIRD_NAME_INDEX
#define BIRD_NAME_INDEX 0
#endif
static union {
    u8 bytes[32768];
#if BIRD_NAME_INDEX
    struct { u32 first[64], previous[FILES_MAX]; } names;
#endif
} buffer;
static struct entry { const u8 *path, *size, *sha; u32 path_len, size_len; } files[FILES_MAX];
static u32 runtime[FILES_MAX];

struct sha;
static int sha_open(void);
static int sha_data(const u8 *p, u64 n);
static int sha_hex(u8 out[64]);

#ifdef BIRD_RELEASE_VERIFY_HOST
#include <fcntl.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
static long os_open(const char *path) { return open(path, O_RDONLY); }
static long os_read(long fd, void *to, u64 n) { return read((int)fd, to, n); }
static void os_close(long fd) { close((int)fd); }
static void os_ahead(long fd) { (void)fd; }
static void os_write(const u8 *p, u64 n) { if (write(1, p, n)) {} }
/* Mounting needs root, so on the host only the attempt leaves a trace. */
static int os_mount_pack(long fd, const char *target, const char *picture) {
    (void)picture;
    return fd >= 0 && !access(target, F_OK) && !getenv("BIRD_VERIFY_NO_MOUNT");
}
/* 1 and the size for a regular file. */
static int os_regular(long fd, u64 *size) {
    struct stat st;
    if (fstat((int)fd, &st) || !S_ISREG(st.st_mode)) return 0;
    *size = (u64)st.st_size;
    return 1;
}
static int os_directory(const char *path) {
    struct stat st;
    return !stat(path, &st) && S_ISDIR(st.st_mode);
}

/* The host has no AF_ALG in every container. FIPS 180-4, for tests only. */
static u32 h[8], block_n;
static u64 total;
static u8 block[64];
static const u32 K[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2 };
static u32 ror(u32 x, int n) { return x >> n | x << (32 - n); }
static void compress(const u8 *p) {
    u32 w[64], s[8], i;
    for (i = 0; i < 16; i++) w[i] = (u32)p[4*i] << 24 | (u32)p[4*i+1] << 16 | (u32)p[4*i+2] << 8 | p[4*i+3];
    for (; i < 64; i++)
        w[i] = w[i-16] + (ror(w[i-15], 7) ^ ror(w[i-15], 18) ^ w[i-15] >> 3) + w[i-7] +
               (ror(w[i-2], 17) ^ ror(w[i-2], 19) ^ w[i-2] >> 10);
    for (i = 0; i < 8; i++) s[i] = h[i];
    for (i = 0; i < 64; i++) {
        u32 t1 = s[7] + (ror(s[4], 6) ^ ror(s[4], 11) ^ ror(s[4], 25)) + ((s[4] & s[5]) ^ (~s[4] & s[6])) + K[i] + w[i];
        u32 t2 = (ror(s[0], 2) ^ ror(s[0], 13) ^ ror(s[0], 22)) + ((s[0] & s[1]) ^ (s[0] & s[2]) ^ (s[1] & s[2]));
        s[7] = s[6]; s[6] = s[5]; s[5] = s[4]; s[4] = s[3] + t1;
        s[3] = s[2]; s[2] = s[1]; s[1] = s[0]; s[0] = t1 + t2;
    }
    for (i = 0; i < 8; i++) h[i] += s[i];
}
static void sha_reset(void) {
    static const u32 start[8] = { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                  0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 };
    for (int i = 0; i < 8; i++) h[i] = start[i];
    block_n = 0;
    total = 0;
}
static int sha_open(void) { sha_reset(); return 1; }
static int sha_data(const u8 *p, u64 n) {
    total += n;
    while (n--) {
        block[block_n++] = *p++;
        if (block_n == 64) { compress(block); block_n = 0; }
    }
    return 1;
}
static int sha_hex(u8 out[64]) {
    static const char hex[] = "0123456789abcdef";
    u64 bits = total * 8;
    u8 pad = 0x80, zero = 0, length[8];
    sha_data(&pad, 1);
    while (block_n != 56) sha_data(&zero, 1);
    for (int i = 0; i < 8; i++) length[i] = (u8)(bits >> (56 - 8*i));
    sha_data(length, 8);
    for (int i = 0; i < 32; i++) {
        u8 byte = (u8)(h[i/4] >> (24 - 8*(i%4)));
        out[2*i] = (u8)hex[byte >> 4];
        out[2*i+1] = (u8)hex[byte & 15];
    }
    sha_reset();
    return 1;
}
#else
enum { SYS_ioctl = 29, SYS_umount2 = 39, SYS_mount = 40, SYS_openat = 56, SYS_close = 57, SYS_read = 63, SYS_write = 64, SYS_fstat = 80, SYS_exit = 93,
       SYS_socket = 198, SYS_bind = 200, SYS_accept = 202, SYS_sendto = 206, SYS_readahead = 213 };
enum { AF_ALG = 38, SOCK_SEQPACKET = 5, MSG_MORE = 0x8000, AT_FDCWD = -100, O_DIRECTORY = 040000 };
static long call5(long nr, long a, long b, long c, long d, long e) {
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = 0;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8)
                     : "memory", "cc");
    return x0;
}
static long call(long nr, long a, long b, long c, long d) { return call5(nr, a, b, c, d, 0); }
static long os_open(const char *path) { return call(SYS_openat, AT_FDCWD, (long)path, 0, 0); }
static long os_read(long fd, void *to, u64 n) { return call(SYS_read, fd, (long)to, (long)n, 0); }
static void os_close(long fd) { call(SYS_close, fd, 0, 0, 0); }
/* One file ahead keeps the card busy during hashing, as in bird-sha256.c. */
static void os_ahead(long fd) { call(SYS_readahead, fd, 0, 1024 * 1024, 0); }
#ifndef BIRD_ONWARD
static void os_write(const u8 *p, u64 n) { call(SYS_write, 1, (long)p, (long)n, 0); }
#else /* tools/system/early-onward.c asks in its own process, and reads what would be printed. */
static char printed[96];
static void os_write(const u8 *p, u64 n) { for (u32 i = 0; i < n && i < sizeof printed - 1; i++) printed[i] = (char)p[i]; }
#endif
static int os_regular(long fd, u64 *size) {
    /* arm64 struct stat: st_mode is a u32 at 16, st_size an s64 at 48. */
    u64 st[16];
    if (call(SYS_fstat, fd, (long)st, 0, 0)) return 0;
    if ((((u32)st[2]) & 0170000) != 0100000) return 0;
    *size = st[6];
    return 1;
}
static int os_directory(const char *path) {
    long fd = call(SYS_openat, AT_FDCWD, (long)path, O_DIRECTORY, 0);
    if (fd < 0) return 0;
    os_close(fd);
    return 1;
}
/* Loop devices as in linux/loop.h. The file stays attached until the pack is
 * unmounted, and the reads go through the page cache, where the hash left it. */
enum { LOOP_CONFIGURE = 0x4C0A, LOOP_CTL_GET_FREE = 0x4C82,
       LO_READ_ONLY = 1, LO_AUTOCLEAR = 4,
       MS_RDONLY = 1, MS_NOSUID = 2, MS_NODEV = 4, MS_NOATIME = 1024, MS_BIND = 4096, O_CLOEXEC = 02000000 };
struct loop_config { u32 fd, block; u64 device, inode, rdevice, offset, limit; u32 number, encrypt, key, flags;
                     u8 name[64], crypt[64], secret[32]; u64 init[2], reserved[8]; };
_Static_assert(sizeof(struct loop_config) == 304, "struct loop_config");
static int os_mount_pack(long file, const char *target, const char *picture) {
    static struct loop_config config;
    static char name[] = "/dev/loop00", over[64];
    long control = call(SYS_openat, AT_FDCWD, (long)"/dev/loop-control", O_CLOEXEC, 0), device = -1;
    u32 i, n, try;
    if (control < 0) return 0;
    config.fd = (u32)file;
    config.flags = LO_READ_ONLY | LO_AUTOCLEAR;
    /* Someone beside us may take the free one first. */
    for (try = 0; try < 8 && device < 0; try++) {
        long free = call(SYS_ioctl, control, LOOP_CTL_GET_FREE, 0, 0);
        if (free < 0 || free > 99) break;
        name[9] = (char)(free < 10 ? '0' + free : '0' + free / 10);
        name[10] = (char)(free < 10 ? 0 : '0' + free % 10);
        device = call(SYS_openat, AT_FDCWD, (long)name, O_CLOEXEC, 0);
        if (device >= 0 && call(SYS_ioctl, device, LOOP_CONFIGURE, (long)&config, 0) < 0) {
            os_close(device);
            device = -1;
        }
    }
    os_close(control);
    if (device < 0) return 0;
    control = call5(SYS_mount, (long)name, (long)target, (long)"squashfs", MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOATIME, 0);
    os_close(device);                  /* Without a mount this frees it. */
    if (control < 0) return 0;
    for (n = 0; target[n] && n < 32; n++) over[n] = target[n];
    for (i = 0; i < 20; i++) over[n + i] = "/launcher-base.xrgb"[i];
    if (!target[n] && call5(SYS_mount, (long)picture, (long)over, 0, MS_BIND, 0) >= 0) return 1;
    call(SYS_umount2, (long)target, 0, 0, 0);
    return 0;
}
static long alg = -1;
static int sha_open(void) {
    static const struct {
        unsigned short family;
        char type[14];
        unsigned int feature, mask;
        char name[64];
    } address = { AF_ALG, "hash", 0, 0, "sha256" };
    long sock = call(SYS_socket, AF_ALG, SOCK_SEQPACKET, 0, 0);
    if (sock < 0 || call(SYS_bind, sock, (long)&address, sizeof(address), 0)) return 0;
    alg = call(SYS_accept, sock, 0, 0, 0);
    return alg >= 0;
}
static int sha_data(const u8 *p, u64 n) {
    return !n || call(SYS_sendto, alg, (long)p, (long)n, MSG_MORE) == (long)n;
}
/* Reading finalizes even an empty message and resets the operation. */
static int sha_hex(u8 out[64]) {
    static const char hex[] = "0123456789abcdef";
    u8 digest[32];
    if (call(SYS_read, alg, (long)digest, 32, 0) != 32) return 0;
    for (int i = 0; i < 32; i++) {
        out[2*i] = (u8)hex[digest[i] >> 4];
        out[2*i+1] = (u8)hex[digest[i] & 15];
    }
    return 1;
}
#endif

static u32 length(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
static int equal(const u8 *a, u32 n, const char *b) {
    u32 i;
    if (length(b) != n) return 0;
    for (i = 0; i < n; i++) if (a[i] != (u8)b[i]) return 0;
    return 1;
}
static int same(const u8 *a, const u8 *b, u32 n) {
    while (n--) if (*a++ != *b++) return 0;
    return 1;
}
static int is_sha(const u8 *p, u32 n) {
    u32 i;
    if (n != 64) return 0;
    for (i = 0; i < n; i++) if (!((p[i] >= '0' && p[i] <= '9') || (p[i] >= 'a' && p[i] <= 'f'))) return 0;
    return 1;
}
/* Digits as stat prints a size: no sign, no leading zero. The shell compares
 * the manifest's text with stat's, so "007" never matched a 7-byte file. */
static int is_size(const u8 *p, u32 n, u64 *value) {
    u64 v = 0;
    u32 i;
    if (!n || n > 18 || (n > 1 && p[0] == '0')) return 0;
    for (i = 0; i < n; i++) {
        if (p[i] < '0' || p[i] > '9') return 0;
        v = v * 10 + (p[i] - '0');
    }
    *value = v;
    return 1;
}
static int is_mode(const u8 *p, u32 n) {
    return n == 3 && p[0] >= '0' && p[0] <= '7' && p[1] >= '0' && p[1] <= '7' && p[2] >= '0' && p[2] <= '7';
}
/* [A-Za-z0-9._/-]+ with no "." or ".." component. */
static int is_path(const u8 *p, u32 n) {
    u32 i, start = 0;
    if (!n) return 0;
    for (i = 0; i <= n; i++) {
        if (i < n && p[i] != '/') {
            u8 c = p[i];
            if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '-')) return 0;
            continue;
        }
        if ((i - start == 1 && p[start] == '.') || (i - start == 2 && p[start] == '.' && p[start+1] == '.')) return 0;
        start = i + 1;
    }
    return 1;
}
/* A release name as post-flash.sh accepts it. */
static int is_release(const char *s) {
    u32 i, n = length(s);
    if (!n || n > 128 || s[0] == '.') return 0;
    for (i = 0; i < n; i++) {
        char c = s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == '.' || c == '_' || c == '-')) return 0;
        if (c == '.' && s[i+1] == '.') return 0;
    }
    return 1;
}

static int join(char *out, const char *root, const u8 *name, u32 n) {
    u32 r = length(root), i;
    if (r + 1 + n + 1 > PATH_MAX_BYTES) return 0;
    for (i = 0; i < r; i++) out[i] = root[i];
    out[r] = '/';
    for (i = 0; i < n; i++) out[r + 1 + i] = (char)name[i];
    out[r + 1 + n] = 0;
    return 1;
}

/* Hash an open regular file of exactly `size` bytes. Leaves it open. */
static int hash_file(long fd, u64 size, u8 hex[64]) {
    u64 seen = 0;
    for (;;) {
        long n = os_read(fd, buffer.bytes, sizeof(buffer.bytes));
        if (n < 0) return 0;
        if (!n) break;
        seen += (u64)n;
        if (seen > size || !sha_data(buffer.bytes, (u64)n)) return 0;
    }
    return seen == size && sha_hex(hex);
}

static long open_regular(const char *root, const u8 *name, u32 n, u64 *size) {
    char path[PATH_MAX_BYTES];
    long fd;
    if (!join(path, root, name, n)) return -1;
    fd = os_open(path);
    if (fd < 0) return -1;
    if (!os_regular(fd, size)) { os_close(fd); return -1; }
    return fd;
}

#ifndef BIRD_RELEASE_SOURCE_INPUTS
static const char *const REQUIRED[] = {
    "KERNEL", "dtb.img", "ROCKNIX-SYSTEM", "ROCKNIX-STORAGE", "usr/bin/autostart", "initramfs/init",
    "rocknix-singleadc-joypad.ko", "initramfs/busybox", "PortMaster.zip", "PortMaster/pugwash",
    "PortMaster/PortMaster.sh", "PortMaster/mod_ROCKNIX.txt", "PortMaster/funcs.txt", "PortMaster/harbourmaster" };
static const char *const OPTIONAL[] = {
    "source-kernel-parity.tsv", "source-kernel-builtin-input.tsv", "source-kernel-single-gpio-read.tsv",
    "source-kernel-single-input-sync.tsv", "source-kernel-changed-input-sync.tsv",
    "source-kernel-fixed-gpio-fastpath.tsv", "source-kernel-irq-buttons.tsv", "source-kernel-irq-buttons-lz4.tsv",
    "source-kernel-irq-buttons-no-raid6-benchmark-lz4.tsv",
    "source-kernel-irq-buttons-no-raid6-deferred-wifi-lz4.tsv", "source-kernel-fixed-xor-lz4.tsv",
    "source-kernel-trim1-lz4.tsv" };
#endif
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))

struct manifest {
    u32 files, runtime, hook;          /* hook: index of the post-flash.sh record */
    u32 picture;                       /* the background's index + 1, or 0 */
    u32 pack;                          /* the index of bird.sqfs + 1, or 0 */
};

/* The rules of both awk programs. `strict` is verify_release_runtime's; without
 * it only the loader's three line kinds are judged, as its awk does. */
static int parse(u64 size, const char *release, int strict, struct manifest *m) {
    u32 schema = 0, selected = 0, policy = 0, source = 0, hooks = 0, storage = 0, bird = 0;
    u32 contract = 0, catalog = 0, contract_file = 0, packed = 0, beside = 0, required[COUNT(REQUIRED)] = { 0 };
#ifndef BIRD_RELEASE_SOURCE_INPUTS
    u32 optional = 0;
#endif
    const u8 *contract_sha = 0, *contract_file_sha = 0;
    u64 at = 0, ignored;
#if BIRD_NAME_INDEX
    for (u32 i = 0; i < COUNT(buffer.names.first); i++) buffer.names.first[i] = 0;
#endif
    m->files = m->runtime = m->hook = m->picture = m->pack = 0;
    while (at < size) {
        const u8 *f[8];
        u32 n[8], nf = 0, i;
        u64 start = at;
        /* awk -F '\t': every tab separates, and a NUL would end its record early. */
        while (at <= size) {
            if (at == size || manifest[at] == '\n' || manifest[at] == '\t') {
                if (nf < 8) { f[nf] = manifest + start; n[nf] = (u32)(at - start); }
                nf++;
                start = at + 1;
                if (at == size || manifest[at] == '\n') { at++; break; }
            } else if (!manifest[at] || manifest[at] == '\r') return 0;
            at++;
        }
        if (nf > 8) return 0;
        if (equal(f[0], n[0], "schema")) {
            if (nf != 2 || !equal(f[1], n[1], "bird-deploy-v1") || schema++) return 0;
        } else if (equal(f[0], n[0], "release")) {
            if (nf != 2 || !equal(f[1], n[1], release) || selected++) return 0;
        } else if (equal(f[0], n[0], "file") || (strict && equal(f[0], n[0], "packed"))) {
            /* A packed row describes a file inside bird.sqfs. Nothing here
             * reads it: the pack's own digest stands for all of them. */
            int inside = n[0] == 6;
            struct entry *e;
            if (!strict && !(nf > 1 && equal(f[1], n[1], "post-flash.sh"))) continue;
            if (nf != 5 || !is_path(f[1], n[1]) || !is_mode(f[2], n[2]) || !is_size(f[3], n[3], &ignored) ||
                !is_sha(f[4], n[4]) || m->files == FILES_MAX) return 0;
#if BIRD_NAME_INDEX
            /* is_path rejected an empty name. Equal names always have
             * the same length and last byte. Compare every candidate
             * exactly, including file against packed. Zero ends a list,
             * otherwise the link holds the file number plus one. */
            u32 key = (n[1] ^ f[1][n[1]-1]) % COUNT(buffer.names.first);
            for (i = buffer.names.first[key]; i; i = buffer.names.previous[i-1])
                if (files[i-1].path_len == n[1] && same(files[i-1].path, f[1], n[1])) return 0;
            buffer.names.previous[m->files] = buffer.names.first[key];
            buffer.names.first[key] = m->files + 1;
#else
            for (i = 0; i < m->files; i++)
                if (files[i].path_len == n[1] && same(files[i].path, f[1], n[1])) return 0;
#endif
            e = &files[m->files];
            e->path = f[1]; e->path_len = n[1]; e->size = f[3]; e->size_len = n[3]; e->sha = f[4];
            if (equal(f[1], n[1], "bird/bird-device-contract.tsv")) { contract_file++; contract_file_sha = f[4]; }
            if (inside) {
                if (n[1] < 6 || !same(f[1], (const u8 *)"bird/", 5) || equal(f[1], n[1], "bird/launcher-base.xrgb"))
                    return 0;
                packed++;
            } else if (equal(f[1], n[1], "bird.sqfs")) {
                m->pack = m->files + 1;
                runtime[m->runtime++] = m->files;
            } else if (equal(f[1], n[1], "launcher-base.xrgb")) {
                beside = m->files + 1;
            } else if (equal(f[1], n[1], "post-flash.sh")) {
                hooks++;
                m->hook = m->files;
            } else if (equal(f[1], n[1], "mount-storage.sh")) {
                runtime[m->runtime++] = m->files;
                storage++;
            } else if (equal(f[1], n[1], "bird/launcher-base.xrgb")) {
                m->picture = m->files + 1;
            } else if (n[1] >= 5 && same(f[1], (const u8 *)"bird/", 5)) {
                runtime[m->runtime++] = m->files;
                bird++;
            }
            m->files++;
        } else if (!strict) {
            continue;
        } else if (equal(f[0], n[0], "target-mode-policy")) {
            if (nf != 2 || !equal(f[1], n[1], "fat-capability") || policy++) return 0;
        } else if (equal(f[0], n[0], "source-commit")) {
            if (nf != 3 || source++) return 0;
        } else if (equal(f[0], n[0], "artifact")) {
            if (nf != 4 || !is_path(f[2], n[2]) || !is_sha(f[3], n[3])) return 0;
            if (equal(f[1], n[1], "device-contract")) {
                if (contract++ || !equal(f[2], n[2], "bird/bird-device-contract.tsv")) return 0;
                contract_sha = f[3];
            } else if (equal(f[1], n[1], "catalog")) {
                if (catalog++ || !equal(f[2], n[2], "launcher/catalog.generated.h")) return 0;
            } else return 0;
        } else if (equal(f[0], n[0], "input")) {
            u32 known = 0;
            if (nf != 6 || !is_path(f[1], n[1]) || !is_mode(f[2], n[2]) || !is_size(f[3], n[3], &ignored) ||
                !is_sha(f[4], n[4]) || !n[5]) return 0;
            for (i = 0; i < COUNT(REQUIRED); i++)
                if (equal(f[1], n[1], REQUIRED[i])) { if (required[i]++) return 0; known = 1; }
#ifndef BIRD_RELEASE_SOURCE_INPUTS
            for (i = 0; i < COUNT(OPTIONAL); i++)
                if (equal(f[1], n[1], OPTIONAL[i])) { if (optional++) return 0; known = 1; }
#endif
            if (!known) return 0;
        } else if (equal(f[0], n[0], "dir")) {
            if (nf != 3 || !is_path(f[1], n[1]) || !is_mode(f[2], n[2])) return 0;
        } else return 0;
    }
    if (schema != 1 || selected != 1 || hooks != 1) return 0;
    if (!strict) return 1;
    for (u32 i = 0; i < COUNT(REQUIRED); i++) if (required[i] != 1) return 0;
    /* One form or the other: a folder, or the pack with the background beside it. */
    if (m->pack ? !packed || !beside || bird || m->picture : packed || beside || !bird) return 0;
    if (m->pack) m->picture = beside;
    return policy == 1 && source == 1 && contract == 1 && catalog == 1 && contract_file == 1 &&
           same(contract_sha, contract_file_sha, 64) && storage == 1;
}

/* Read the manifest and prove it is the one .complete names. */
static int load(const char *root, u64 *size) {
    u8 want[80], have[64];
    u64 marker_size, n = 0;
    long fd, got;
    if ((fd = open_regular(root, (const u8 *)".complete", 9, &marker_size)) < 0) return 0;
    while (n < sizeof(want) && (got = os_read(fd, want + n, sizeof(want) - n)) > 0) n += (u64)got;
    os_close(fd);
    /* $(cat) drops newlines at the end and nothing else. */
    while (n && want[n-1] == '\n') n--;
    if (!is_sha(want, (u32)n)) return 0;
    if ((fd = open_regular(root, (const u8 *)"deploy-manifest.tsv", 19, size)) < 0) return 0;
    if (*size > MANIFEST_MAX) { os_close(fd); return 0; }
    for (n = 0; n < *size; n += (u64)got)
        if ((got = os_read(fd, manifest + n, *size - n)) <= 0) { os_close(fd); return 0; }
    got = os_read(fd, buffer.bytes, 1);
    os_close(fd);
    return !got && sha_data(manifest, *size) && sha_hex(have) && same(want, have, 64);
}

static int verify(int argc, char **argv) {
    struct manifest m;
    const char *root, *release;
    u8 hex[64], line[96];
    u64 size, want, have;
    long fd, next, pack = -1;
    u32 i, n;
    int hook_mode;

    if (argc < 4) return 2;
    hook_mode = equal((const u8 *)argv[1], length(argv[1]), "hook");
    if (!(hook_mode && argc == 4) && !(equal((const u8 *)argv[1], length(argv[1]), "runtime") && (argc == 6 || argc == 7)))
        return 2;
    root = argv[2];
    release = argv[3];
    if (!is_release(release) || !sha_open()) return 77;
    if (!load(root, &size) || !parse(size, release, !hook_mode, &m)) return 1;

    if (hook_mode) {
        const struct entry *e = &files[m.hook];
        if (!is_size(e->size, e->size_len, &want)) return 1;
        if ((fd = open_regular(root, e->path, e->path_len, &have)) < 0) return 1;
        if (have != want) { os_close(fd); return 1; }
        if (!hash_file(fd, want, hex) || !same(hex, e->sha, 64)) return 1;
        for (n = 0; n < e->size_len; n++) line[n] = e->size[n];
        line[n++] = ' ';
        for (i = 0; i < 64; i++) line[n++] = hex[i];
        line[n++] = '\n';
        os_write(line, n);
        return 0;
    }

    /* The record of the hook that is already running must be the one the loader hashed. */
    {
        const struct entry *e = &files[m.hook];
        if (!equal(e->size, e->size_len, argv[4]) || !equal(e->sha, 64, argv[5])) return 1;
    }
    if (!m.pack) {
        char path[PATH_MAX_BYTES];
        if (!join(path, root, (const u8 *)"bird", 4) || !os_directory(path)) return 1;
    } else if (argc != 7) return 1;    /* Only a caller that knows the pack. */
    if (!m.runtime) return 1;
    /* Sizes first, as the shell does: a wrong size never costs a hash. */
    for (i = 0; i < m.runtime + !!m.picture; i++) {
        const struct entry *e = &files[i < m.runtime ? runtime[i] : m.picture - 1];
        if (!is_size(e->size, e->size_len, &want)) return 1;
        if ((fd = open_regular(root, e->path, e->path_len, &have)) < 0) return 1;
        os_close(fd);
        if (have != want) return 1;
    }
    next = open_regular(root, files[runtime[0]].path, files[runtime[0]].path_len, &have);
    for (i = 0; i < m.runtime; i++) {
        const struct entry *e = &files[runtime[i]];
        u64 next_size = 0;
        fd = next;
        next = -1;
        if (fd < 0) return 1;
        if (i == 0) os_ahead(fd);
        if (i + 1 < m.runtime) {
            const struct entry *after = &files[runtime[i + 1]];
            next = open_regular(root, after->path, after->path_len, &next_size);
            if (next >= 0) os_ahead(next);
        }
        is_size(e->size, e->size_len, &want);
        if (have != want || !hash_file(fd, want, hex) || !same(hex, e->sha, 64)) {
            return 1;                  /* The exit closes what is open. */
        }
        if (runtime[i] + 1 == m.pack) pack = fd;
        else os_close(fd);
        have = next_size;
    }
    if (m.pack) {
        const struct entry *over = &files[m.picture - 1];
        char picture[PATH_MAX_BYTES];
        if (pack < 0 || !join(picture, root, over->path, over->path_len)) return 1;
        return !os_mount_pack(pack, argv[6], picture);
    }
    return 0;
}

#ifdef BIRD_RELEASE_VERIFY_HOST
int main(int argc, char **argv) { return verify(argc, argv); }
#elif defined BIRD_ONWARD
int bird_verify(int argc, char **argv, const char **said);
int bird_manifest_has(const char *path, const char *sha);
int bird_verify(int argc, char **argv, const char **said) {
    for (u32 i = 0; i < sizeof printed; i++) printed[i] = 0;
    int status = verify(argc, argv);
    if (alg >= 0) os_close(alg);
    alg = -1;
    *said = printed;
    return status;
}
/* Of the manifest that was checked last. */
int bird_manifest_has(const char *path, const char *sha) {
    for (u32 i = 0; i < FILES_MAX && files[i].path; i++)
        if (equal(files[i].path, files[i].path_len, path)) return equal(files[i].sha, 64, sha);
    return 0;
}
#else
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status = verify((int)stack[0], (char **)(stack + 1));
    for (;;) call(SYS_exit, status, 0, 0, 0);
}
__asm__(".globl _start\n_start: mov x0, sp\nb start_c\n");
#endif
