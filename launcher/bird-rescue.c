/*
 * Repair or switch back the installed build from card mode (L2+R2).
 *
 * The signed description of one build (docs/ONE_BUILD_UPDATE.md, build.json in
 * offline.py) names every boot and runtime file. This program checks that
 * signature with the keys compiled into it, then writes BIRD and BIRD-DATA with
 * the device's own kernel, so no computer ever has to write BIRD.
 *
 *   bird-rescue          after the computer ejects: repair this build from
 *                        Bird/incoming/<release>/. 0 nothing to do or repaired,
 *                        1 refused before any change, 2 failed part-way (repeat).
 *   bird-rescue offer    L2+R2 held, before export: offer to go back to the
 *                        previous build that an unaccepted update left, or to
 *                        repair this one from its .birdupdate file on BIRD-DATA.
 *                        0 the card changed or is whole: restart, 1 nothing
 *                        chosen, 2 failed. After 1 and 2 the screen says how a
 *                        computer can bring that file.
 *   bird-rescue ejected  the same after the computer ejects: without a bundle,
 *                        repair from such a file. 1 and 2 say what is wrong.
 *   bird-rescue screen [/flash]  ask the screen which one it is, and start with
 *                        its display tree from now on (docs/UNIT_SETUP.md).
 *                        0 the start file changed: restart, 1 nothing to change,
 *                        2 could not tell or failed: ask again.
 *
 * It never deletes a build, never touches STORAGE or user files, and is read
 * from the card only when the rescue keys are held or card mode was requested.
 * Freestanding AArch64 Linux. BIRD_RESCUE_HOST builds the same logic for tests.
 */

#ifdef BIRD_RESCUE_HOST
#define _GNU_SOURCE
#endif
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;

#include "bird-rescue-trust.h"

#define PATH_BYTES 512
#define BODY_BYTES (1 << 20)
#define SIG_BYTES 1024
#define MAX_FILES 1024
#define PER_FILE (128u << 10)
#define MARGIN (4u << 20)
#define STORAGE_BYTES (256u << 20)  /* At least: a later build may let it grow. */
#define SCRATCH ".bird-write"
#define GAP SCRATCH "-gap"
#define SELECTOR "extlinux/extlinux.conf"
/* The start files of a build and the tree each names (offline.py): the original
 * screen, the revised one, and the RG SP, which has the revised one too. */
static const char *const STARTS[3] = { SELECTOR, "update/panel2.conf", "update/rgsp.conf" };
static const char *const TREES[3] = { "dtb.img", "update/panel2.img", "update/rgsp.img" };
/* And the same three with the memory card's fast mode (docs/CARD_1V8.md). */
static const char *const FASTER[3] = { "update/fast.conf", "update/panel2-fast.conf", "update/rgsp-fast.conf" };
#define FAT_ATTRIBUTES 0x80047210  /* FAT_IOCTL_GET_ATTRIBUTES: FAT and exFAT answer. */

enum { ENTRY_FILE = 1, ENTRY_DIR = 2, ENTRY_OTHER = 3 };
enum { NOTHING = 0, DONE = 0, REFUSED = 1, BROKEN = 2, NO_FILE = 3 };
typedef int (*entry_fn)(void *context, const char *name);

/* ---- system layer ---- */
#ifdef BIRD_RESCUE_HOST
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#ifdef __linux__
#include <sys/syscall.h>
#endif
#include <unistd.h>

/* Tests stop at the Nth change to the card, as a lost battery would. */
static void change(void) {
    static long left = -1;
    if (left < 0) left = getenv("BIRD_RESCUE_CUT") ? atol(getenv("BIRD_RESCUE_CUT")) : 0;
    if (left && !--left) _exit(91);
}
static long sys_open(const char *path) { return open(path, O_RDONLY); }
static long sys_create(const char *path) {
    change();
    return open(path, O_WRONLY | O_CREAT | O_EXCL, 0755);
}
static long sys_read(long fd, void *to, u64 n) { return read((int)fd, to, n); }
static long sys_write(long fd, const void *from, u64 n) { change(); return write((int)fd, from, n); }
static void sys_close(long fd) { close((int)fd); }
static long sys_fsync(long fd) { return fsync((int)fd); }
static void sys_forget(long fd) { (void)fd; }
static long sys_mkdir(const char *path) { change(); return mkdir(path, 0755); }
static long sys_unlink(const char *path) { change(); return unlink(path); }
static long sys_rmdir(const char *path) { change(); return rmdir(path); }
static long sys_rename(const char *from, const char *to) { change(); return rename(from, to); }
/* Tests name the folder that stands for FAT, and may have it refuse to exchange. */
static int on_fat(const char *path) {
    const char *fat = getenv("BIRD_RESCUE_FAT");
    return fat && !strncmp(path, fat, strlen(fat));
}
static long sys_exchange(const char *one, const char *other) {
    change();
#ifdef SYS_renameat2
    if (!getenv("BIRD_RESCUE_REFUSE")) return syscall(SYS_renameat2, AT_FDCWD, one, AT_FDCWD, other, 2);
#endif
    (void)one; (void)other;
    return -1;
}
static long sync_volume(const char *path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -1;
    long result = 0;
#ifdef __linux__
    result = syncfs(fd);
#endif
    if (result >= 0) result = fsync(fd);
    close(fd);
    return result;
}
/* ENTRY_*, 0 missing, -1 unreadable. */
static int kind(const char *path, u64 *size) {
    struct stat s;
    if (lstat(path, &s)) return errno == ENOENT || errno == ENOTDIR ? 0 : -1;
    if (size) *size = (u64)s.st_size;
    return S_ISREG(s.st_mode) ? ENTRY_FILE : S_ISDIR(s.st_mode) ? ENTRY_DIR : ENTRY_OTHER;
}
static u64 free_bytes(const char *path) {
    struct statvfs s;
    const char *room = getenv("BIRD_RESCUE_ROOM");  /* Its bytes are free once it is gone. */
    if (getenv("BIRD_RESCUE_FREE"))
        return strtoull(getenv("BIRD_RESCUE_FREE"), 0, 10) + (room && access(room, F_OK) ? 64u << 20 : 0);
    return statvfs(path, &s) ? 0 : (u64)s.f_bavail * s.f_frsize;
}
static int each_entry(const char *path, entry_fn visit, void *context) {
    DIR *dir = opendir(path);
    struct dirent *e;
    int result = 0;
    if (!dir) return -1;
    errno = 0;
    while (!result && (e = readdir(dir))) result = visit(context, e->d_name);
    if (!result && errno) result = -1;
    closedir(dir);
    return result;
}
static long read_at(long fd, void *to, u64 n, u64 at) { return pread((int)fd, to, n, (off_t)at); }
/* Not FAT, so nothing is placed. The guest check covers it. */
static long sys_ioctl(long fd, u64 request, void *to) { (void)fd; (void)request; (void)to; return -1; }
static void sys_allocate(long fd, u64 n) { (void)fd; (void)n; }
static long sys_length(long fd, u64 n) { change(); return ftruncate((int)fd, (off_t)n); }
static void sys_empty(long fd) { (void)fd; }
static int remount(const char *path, int writable) { (void)path; (void)writable; return 1; }
static u64 cluster_bytes(const char *path) { (void)path; return 0; }
#else
static long call(long nr, long a, long b, long c, long d, long e) {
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
#define HERE (-100)
#define O_NOFOLLOW 0100000
void *memcpy(void *to, const void *from, unsigned long n);
void *memcpy(void *to, const void *from, unsigned long n) {
    volatile u8 *d = to;
    const u8 *s = from;
    while (n--) *d++ = *s++;
    return to;
}
void *memset(void *to, int value, unsigned long n);
void *memset(void *to, int value, unsigned long n) {
    volatile u8 *d = to;
    while (n--) *d++ = (u8)value;
    return to;
}
static long sys_open(const char *path) { return call(56, HERE, (long)path, O_NOFOLLOW, 0, 0); }
static long sys_create(const char *path) { return call(56, HERE, (long)path, 01 | 0100 | 0200, 0755, 0); }
static long sys_read(long fd, void *to, u64 n) { return call(63, fd, (long)to, (long)n, 0, 0); }
static long sys_write(long fd, const void *from, u64 n) { return call(64, fd, (long)from, (long)n, 0, 0); }
static void sys_close(long fd) { (void)call(57, fd, 0, 0, 0, 0); }
static long sys_fsync(long fd) { return call(82, fd, 0, 0, 0, 0); }
/* Drop the clean pages, so the readback comes from the card. */
static void sys_forget(long fd) { (void)call(223, fd, 0, 0, 4, 0); }
static long sys_mkdir(const char *path) { return call(34, HERE, (long)path, 0755, 0, 0); }
static long sys_unlink(const char *path) { return call(35, HERE, (long)path, 0, 0, 0); }
static long sys_rmdir(const char *path) { return call(35, HERE, (long)path, 0x200, 0, 0); }
static long sys_rename(const char *from, const char *to) {
    return call(276, HERE, (long)from, HERE, (long)to, 0);
}
/* RENAME_EXCHANGE: swaps two files' names and frees nothing. */
static long sys_exchange(const char *one, const char *other) {
    return call(276, HERE, (long)one, HERE, (long)other, 2);
}
/* By its number. exFAT answers FAT's questions too since Linux 6, but refuses to exchange. */
static int on_fat(const char *path) {
    u64 s[15];
    return call(43, (long)path, (long)s, 0, 0, 0) >= 0 && s[0] == 0x4d44;
}
/* syncfs leaves the card's own write cache alone on FAT and exFAT. fsync empties
 * it, and does nothing on a card without one. */
static long sync_volume(const char *path) {
    long result, fd = call(56, HERE, (long)path, 0, 0, 0);
    if (fd < 0) return fd;
    result = call(267, fd, 0, 0, 0, 0);
    if (result >= 0) result = sys_fsync(fd);
    sys_close(fd);
    return result;
}
static int kind(const char *path, u64 *size) {
    /* struct stat on arm64: st_mode at 16, st_size at 48, 128 bytes. */
    union { u64 words[16]; u32 halves[32]; } s;
    long result = call(79, HERE, (long)path, (long)&s, 0x100, 0);
    if (result < 0) return result == -2 || result == -20 ? 0 : -1;
    if (size) *size = s.words[6];
    switch (s.halves[4] & 0170000) {
        case 0100000: return ENTRY_FILE;
        case 0040000: return ENTRY_DIR;
        default: return ENTRY_OTHER;
    }
}
static u64 free_bytes(const char *path) {
    /* struct statfs on arm64: f_bsize at 8, f_bavail at 32, 120 bytes. */
    u64 s[15];
    return call(43, (long)path, (long)s, 0, 0, 0) < 0 ? 0 : s[1] * s[4];
}
static u64 cluster_bytes(const char *path) {
    u64 s[15];
    return call(43, (long)path, (long)s, 0, 0, 0) < 0 ? 0 : s[1];
}
static long sys_ioctl(long fd, u64 request, void *to) { return call(29, fd, (long)request, (long)to, 0, 0); }
/* FALLOC_FL_KEEP_SIZE. A full volume gives what it has. */
static void sys_allocate(long fd, u64 n) { (void)call(47, fd, 1, 0, (long)n, 0); }
static long sys_length(long fd, u64 n) { return call(46, fd, (long)n, 0, 0, 0); }
static void sys_empty(long fd) { (void)sys_length(fd, 0); }
static int remount(const char *path, int writable) {
    return call(40, 0, (long)path, 0, 1024 | 32 | !writable, 0) >= 0;
}
static void pause_ns(long ns) {
    long wait[2] = { 0, ns };
    (void)call(101, (long)wait, 0, 0, 0, 0);
}
static int each_entry(const char *path, entry_fn visit, void *context) {
    static u64 block[512];
    long fd = call(56, HERE, (long)path, 0, 0, 0);
    int result = 0;
    if (fd < 0) return -1;
    while (!result) {
        long n = call(61, fd, (long)block, sizeof(block), 0, 0), at = 0;
        if (n <= 0) { result = n < 0 ? -1 : 0; break; }
        while (!result && at < n) {
            u8 *entry = (u8 *)block + at;
            at += *(u16 *)(entry + 16);
            result = visit(context, (const char *)entry + 19);
        }
    }
    sys_close(fd);
    return result;
}
static long read_at(long fd, void *to, u64 n, u64 at) { return call(67, fd, (long)to, (long)n, (long)at, 0); }
#endif

/* ---- text ---- */
static u64 length(const char *s) { u64 n = 0; while (s[n]) n++; return n; }
static int same(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}
#ifdef BIRD_RESCUE_HOST
/* bird-panel.h has a test of its own. */
enum { ORIGINAL_PANEL = 0, REVISED_PANEL = 1, UNKNOWN_PANEL = -1 };
static int which_panel(void) {
    return getenv("BIRD_RESCUE_SCREEN") ? atoi(getenv("BIRD_RESCUE_SCREEN")) : UNKNOWN_PANEL;
}
#else
#include "bird-panel.h"
#endif
static int same_bytes(const void *a, const void *b, u64 n) {
    const u8 *x = a, *y = b;
    while (n--) if (*x++ != *y++) return 0;
    return 1;
}
static int starts(const char *s, const char *prefix) { return same_bytes(s, prefix, length(prefix)); }
static char lower(char c) { return c >= 'A' && c <= 'Z' ? (char)(c + 32) : c; }
/* Every path here is far shorter than the buffer. A longer one is refused. */
static int join(char *to, const char *a, const char *b, const char *c, const char *d) {
    const char *parts[4] = { a, b, c, d };
    u64 n = 0;
    for (int i = 0; i < 4; i++)
        for (const char *s = parts[i]; s && *s; s++) {
            if (n + 1 >= PATH_BYTES) { to[0] = 0; return 0; }
            to[n++] = *s;
        }
    to[n] = 0;
    return 1;
}

static char report[8192];
static u64 report_bytes;
static void note(const char *a, const char *b) {
    const char *parts[3] = { a, b, "\n" };
    for (int i = 0; i < 3; i++)
        for (const char *s = parts[i]; s && *s; s++)
            if (report_bytes < sizeof(report)) report[report_bytes++] = *s;
}
static const char *reason;  /* for the screen, which shows 40 characters */
static int refuse(const char *why, const char *what) { note(reason = why, what); return REFUSED; }
static int broken(const char *why, const char *what) { note(reason = why, what); return BROKEN; }

#include "bird-sign.h"

/* The release key and the offline spare. Either one alone signs a build. */
static const struct key trust[] = BIRD_RESCUE_KEYS;
static int signature_ok(const u8 *digest, const u8 *signature, u64 size) {
    for (u64 i = 0; i < sizeof(trust) / sizeof(trust[0]); i++)
        if (signed_by(&trust[i], digest, signature, size)) return 1;
    return 0;
}

/* ---- the signed description, in offline.py's canonical JSON ---- */
struct file { const char *name; u64 size, at; /* in the update file */ u8 digest[32]; u8 boot, write; };
/* An optional part of a build (docs/CHOICES.md) and the parts it needs. */
#define MAX_PACKS 128
typedef unsigned __int128 packset; /* one bit a pack */
#define PACK(n) ((packset)1 << (n))
struct pack { const char *name; packset wants; };
/* Comes with the packs that need it and goes with the last (offline.AUTOMATIC). */
#define AUTOMATIC "retroarch"
struct build {
    char body[BODY_BYTES + 1];
    u8 sig[SIG_BYTES];
    u64 body_bytes, sig_bytes, number;
    const char *options, *release;
    u64 options_bytes;
    struct file files[MAX_FILES];
    int count;
    struct pack packs[MAX_PACKS];
    int pack_count;
    packset extras; /* parts no older build had: only a card that chose one gets it */
    char *extra_names;
};
static struct build target, stored;
static char *cursor;

static int take(const char *text) {
    if (!starts(cursor, text)) return 0;
    cursor += length(text);
    return 1;
}
static char *take_string(void) {
    char *start;
    if (*cursor++ != '"') return 0;
    for (start = cursor; *cursor != '"'; cursor++)
        if (*cursor < 32 || *cursor > 126 || *cursor == '\\') return 0;
    *cursor++ = 0;
    return start;
}
static int take_number(u64 *value) {
    const char *start = cursor;
    for (*value = 0; *cursor >= '0' && *cursor <= '9'; cursor++) *value = *value * 10 + (u64)(*cursor - '0');
    return cursor > start && cursor - start < 18 && (*start != '0' || cursor == start + 1);
}
static int safe_name(const char *name) {
    const char *part = name;
    if (!*name || length(name) > 200) return 0;
    for (const char *s = name;; s++) {
        char c = *s;
        if (!c || c == '/') {
            if (s == part || s[-1] == '.') return 0;  /* empty, ".", ".." or a FAT alias */
            if (!c) break;
            part = s + 1;
        } else if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                     c == '_' || c == '.' || c == '-')) return 0;
    }
    return !starts(name, SCRATCH);
}
static int release_ok(const char *s) {
    if (s[0] != 'v' || s[1] < '0' || s[1] > '9' || length(s) > 64 || !safe_name(s)) return 0;
    for (; *s; s++) if (*s == '/' || (s[0] == '.' && s[1] == '.')) return 0;
    return 1;
}
static int take_digest(u8 *digest) {
    char *hex = take_string();
    if (!hex || length(hex) != 64) return 0;
    for (int i = 0; i < 64; i++) {
        char c = hex[i];
        int v = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
        if (v < 0) return 0;
        digest[i/2] = (u8)(i & 1 ? digest[i/2] | v : v << 4);
    }
    return 1;
}
static int take_files(struct build *b, int boot) {
    if (!take("{")) return 0;
    if (take("}")) return 1;
    do {
        struct file *f = &b->files[b->count];
        if (b->count++ == MAX_FILES) return 0;
        f->boot = (u8)boot;
        f->write = 0;
        if (!(f->name = take_string()) || !safe_name(f->name) || !take(":[") || !take_number(&f->size) ||
            !take(",") || !take_digest(f->digest) || !take("]")) return 0;
    } while (take(","));
    return take("}");
}
static int take_strings(void) {
    /* Leaves the list's bytes intact for comparison: options are plain words. */
    if (!take("[")) return 0;
    while (*cursor && *cursor != ']') cursor++;
    return take("]");
}
static int pack_index(const struct build *b, const char *name, u64 n) {
    for (int i = 0; i < b->pack_count; i++)
        if (length(b->packs[i].name) == n && same_bytes(b->packs[i].name, name, n)) return i;
    return -1;
}
/* {"name":["needed",...],...}. Names first, so a list may name a later one. */
static int take_packs(struct build *b) {
    char *lists[MAX_PACKS], *end;
    if (!take("{")) return 0;
    if (take("}")) return 1;
    do {
        struct pack *p = &b->packs[b->pack_count];
        if (b->pack_count == MAX_PACKS || !(p->name = take_string()) || !take(":[")) return 0;
        p->wants = 0;
        lists[b->pack_count++] = cursor;
        while (*cursor && *cursor != ']') cursor++;
        if (!take("]")) return 0;
    } while (take(","));
    if (!take("}")) return 0;
    end = cursor;
    for (int i = 0; i < b->pack_count; i++) {
        cursor = lists[i];
        if (*cursor == ']') continue;
        do {
            const char *name = take_string();
            int j = name ? pack_index(b, name, length(name)) : -1;
            if (j < 0) return 0;
            b->packs[i].wants |= PACK(j);
        } while (take(","));
        if (!take("]")) return 0;
    }
    cursor = end;
    return 1;
}
/* ["name",...], read once the packs are known: the list comes before them. */
static int take_extras(struct build *b) {
    char *end = cursor;
    if (!b->extra_names) return 1;
    cursor = b->extra_names;
    if (!take("[")) return 0;
    if (!take("]")) {
        do {
            const char *name = take_string();
            int j = name ? pack_index(b, name, length(name)) : -1;
            if (j < 0) return 0;
            b->extras |= PACK(j);
        } while (take(","));
        if (!take("]")) return 0;
    }
    cursor = end;
    return 1;
}
/* The pack a file is, or -1 for a file every card holds. */
static int pack_of(const struct build *b, const struct file *f) {
    u64 n = length(f->name);
    if (f->boot || n < 15 || !starts(f->name, "packs/") || !same(f->name + n - 9, ".birdpack")) return -1;
    return pack_index(b, f->name + 6, n - 15);
}
/* For this handheld and this card. The kernel's number and the rest of it may be
 * another build's: the one before this has to stay startable. */
static int take_contract(void) {
    int known = 0;
    if (!take("{")) return 0;
    for (; *cursor && *cursor != '}'; cursor++) known |= starts(cursor, BIRD_RESCUE_CARD);
    return take("}") && known;
}
static int parse(struct build *b) {
    u64 follows;
    cursor = b->body;
    b->count = 0;
    b->pack_count = 0;
    b->extra_names = 0;
    b->extras = 0;
    return take("{\"boot\":") && take_files(b, 1) && take(",\"build\":") && take_number(&b->number) &&
        take(",\"contract\":") && take_contract() &&
        (!take(",\"extras\":") || (b->extra_names = cursor, take_strings())) &&
        take(",\"follows\":") && take_number(&follows) &&
        follows <= b->number && take(",\"loaders\":") && take_strings() && take(",\"options\":") &&
        (b->options = cursor, take_strings()) && (b->options_bytes = (u64)(cursor - b->options), 1) &&
        (!take(",\"packs\":") || take_packs(b)) && take_extras(b) &&
        take(",\"release\":") && (b->release = take_string()) && release_ok(b->release) &&
        take(",\"runtime\":") && take_files(b, 0) && take(",\"schema\":\"bird-build-v1\"}") &&
        cursor == b->body + b->body_bytes;
}

static long read_file(const char *path, void *to, u64 limit) {
    long fd = sys_open(path), n = 0;
    u64 used = 0;
    if (fd < 0) return -1;
    while (used < limit && (n = sys_read(fd, (u8 *)to + used, limit - used)) > 0) used += (u64)n;
    sys_close(fd);
    return n < 0 ? -1 : (long)used;
}
static const char UNSUPPORTED[] = "unsupported build description"; /* signed, but of a later form */
/* Its bytes are in b->body and b->sig. */
static const char *accept(struct build *b) {
    struct sha s;
    u8 digest[32];
    b->body[b->body_bytes] = 0;
    sha_start(&s);
    sha_add(&s, (const u8 *)b->body, b->body_bytes);
    sha_end(&s, digest);
    if (!signature_ok(digest, b->sig, b->sig_bytes)) return "wrong signature";
    return parse(b) ? 0 : UNSUPPORTED;
}
static const char *load(struct build *b, const char *base) {
    char path[PATH_BYTES];
    long n;
    join(path, base, "build.json", 0, 0);
    if ((n = read_file(path, b->body, BODY_BYTES + 1)) <= 0 || n > BODY_BYTES) return "unreadable build.json";
    b->body_bytes = (u64)n;
    join(path, base, "build.sig", 0, 0);
    if ((n = read_file(path, b->sig, SIG_BYTES)) <= 0) return "unreadable build.sig";
    b->sig_bytes = (u64)n;
    return accept(b);
}

/* ---- files ---- */
static u8 buffer[1 << 18] __attribute__((aligned(8)));
static char flash[PATH_BYTES / 4], data[PATH_BYTES / 4];

/* Up to a buffer of the `size` bytes from `at` on, after `done` of them. */
static long next_bytes(long fd, u64 at, u64 size, u64 done) {
    u64 left = size - done;
    return left ? read_at(fd, buffer, left < sizeof(buffer) ? left : sizeof(buffer), at + done) : 0;
}
static int holds(const char *path, u64 at, u64 size, const u8 *digest) {
    struct sha s;
    u64 found = 0;
    u8 actual[32];
    long fd = sys_open(path), n;
    if (fd < 0) return 0;
    sha_start(&s);
    while ((n = next_bytes(fd, at, size, found)) > 0) { sha_add(&s, buffer, (u64)n); found += (u64)n; }
    sys_close(fd);
    sha_end(&s, actual);
    return !n && found == size && same_bytes(actual, digest, 32);
}
/* 1 the exact bytes, 0 different, missing or unreadable. */
static int matches(const char *path, u64 size, const u8 *digest) {
    u64 found = 0;
    return kind(path, &found) == ENTRY_FILE && found == size && holds(path, 0, size, digest);
}

/* ---- an update file ---- */
/* handheld.pack writes a .birdupdate: a ZIP that only stores, so every signed
 * file is one run of bytes in it, and a repair reads them where they are. */
static char update[PATH_BYTES];  /* empty: repair from Bird/incoming */
static u8 members[1 << 18];
static u64 members_bytes, update_bytes;
static u32 little(const u8 *p, int n) {
    u32 value = 0;
    while (n--) value = value << 8 | p[n];
    return value;
}
/* Where the bytes of folder/name start. 0: not in it. */
static u64 member(const char *folder, const char *name, u64 *size) {
    const u64 first = length(folder), all = first + length(name);
    u8 head[30];
    for (u64 at = 0; at + 46 <= members_bytes;) {
        const u8 *p = members + at;
        u64 n = little(p + 28, 2), start = little(p + 42, 4);
        at += 46 + n + little(p + 30, 2) + little(p + 32, 2);
        if (little(p, 4) != 0x02014b50 || at > members_bytes) return 0;
        if (n != all || !same_bytes(p + 46, folder, first) || !same_bytes(p + 46 + first, name, n - first)) continue;
        *size = little(p + 24, 4);
        if (little(p + 8, 1) & 1 || little(p + 10, 2) || little(p + 20, 4) != *size) return 0;
        long fd = sys_open(update), got = fd < 0 ? -1 : read_at(fd, head, sizeof(head), start);
        if (fd >= 0) sys_close(fd);
        if (got != sizeof(head) || little(head, 4) != 0x04034b50) return 0;
        start += sizeof(head) + little(head + 26, 2) + little(head + 28, 2);
        return start + *size <= update_bytes ? start : 0;
    }
    return 0;
}
static long read_member(const char *name, void *to, u64 limit) {
    u64 size = 0, at = member("", name, &size);
    long fd, n;
    if (!at || size > limit || (fd = sys_open(update)) < 0) return -1;
    n = read_at(fd, to, size, at);
    sys_close(fd);
    return n == (long)size ? n : -1;
}
/* The signed description in the file named by `update`, into `target`. 1 read, 0 damaged,
 * -1 signed, but not for this tool to read: then it is another build's. */
static int open_update(void) {
    u8 end[22];
    long fd, n;
    members_bytes = 0;
    if (kind(update, &update_bytes) != ENTRY_FILE || update_bytes < sizeof(end) || (fd = sys_open(update)) < 0) return 0;
    if (read_at(fd, end, sizeof(end), update_bytes - sizeof(end)) == sizeof(end) && little(end, 4) == 0x06054b50 &&
        little(end + 12, 4) <= sizeof(members) &&
        read_at(fd, members, little(end + 12, 4), little(end + 16, 4)) == (long)little(end + 12, 4))
        members_bytes = little(end + 12, 4);
    sys_close(fd);
    if ((n = read_member("build.json", target.body, BODY_BYTES)) <= 0) return 0;
    target.body_bytes = (u64)n;
    if ((n = read_member("build.sig", target.sig, SIG_BYTES)) <= 0) return 0;
    target.sig_bytes = (u64)n;
    const char *why = accept(&target);
    return !why ? 1 : why == UNSUPPORTED ? -1 : 0;
}
struct search { const char *folder, *release; int others, damaged; };
static int update_file(void *context, const char *name) {
    static const char suffix[] = ".birdupdate";
    struct search *s = context;
    u64 n = length(name), m = sizeof(suffix) - 1;
    int found;
    if (*name == '.' || n <= m) return 0;
    for (u64 i = 0; i < m; i++) if (lower(name[n - m + i]) != suffix[i]) return 0;
    if (!join(update, data, s->folder, name, 0) || !(found = open_update())) s->damaged++;
    else if (found > 0 && same(target.release, s->release)) return 1;
    else s->others++;
    return 0;
}
/* The file of this very build at the top of BIRD-DATA, or where a download puts
 * it (wireless.FOLDER), into `update` and `target`. */
static int find_update(const char *release) {
    struct search s = { "/", release, 0, 0 };
    char path[PATH_BYTES];
    if (!release_ok(release)) return refuse("this version has no name", 0);
    if (each_entry(data, update_file, &s) == 1) return DONE;
    join(path, data, s.folder = "/Bird/update/", 0, 0);
    if (kind(path, 0) == ENTRY_DIR && each_entry(path, update_file, &s) == 1) return DONE;
    update[0] = 0;
    return s.others ? refuse("the update file is another version", 0)
         : s.damaged ? refuse("the update file is damaged", 0) : NO_FILE;
}

struct lookup { const char *name; int exact, other; };
static int look(void *context, const char *entry) {
    struct lookup *l = context;
    u64 i = 0, end = length(entry);
    while (end && (entry[end-1] == '.' || entry[end-1] == ' ')) end--;
    for (; i < end && l->name[i] && lower(entry[i]) == lower(l->name[i]); i++) {}
    if (i != end || l->name[i]) return 0;
    if (same(entry, l->name)) l->exact++; else l->other++;
    return 0;
}
/* FAT also opens a file through another case or its short name. Accept only a
 * matching entry. 1 present, 0 missing, -1 ambiguous or unreadable. */
static int entry(const char *directory, const char *name) {
    struct lookup l = { name, 0, 0 };
    char path[PATH_BYTES];
    int found = kind(directory, 0);
    if (!found) return 0;
    if (found != ENTRY_DIR || each_entry(directory, look, &l) || l.other || l.exact > 1) return -1;
    if (!l.exact && (!join(path, directory, "/", name, 0) || kind(path, 0))) return -1;
    return l.exact;
}
/* The same check for every component below root. */
static int tree_entry(const char *root, const char *name) {
    char directory[PATH_BYTES], part[PATH_BYTES];
    if (!join(directory, root, 0, 0, 0)) return -1;
    while (1) {
        u64 n = 0;
        int found;
        while (name[n] && name[n] != '/') { part[n] = name[n]; n++; }
        part[n] = 0;
        if ((found = entry(directory, part)) != 1 || !name[n]) return found;
        u64 used = length(directory);
        if (used + n + 2 > PATH_BYTES) return -1;
        directory[used++] = '/';
        for (u64 i = 0; i <= n; i++) directory[used + i] = part[i];
        name += n + 1;
    }
}
static int file_root(char *to, const struct build *b, const struct file *f) {
    return f->boot ? join(to, flash, "/bird-releases/", b->release, 0)
                   : join(to, data, "/Bird/runtime/", b->release, 0);
}

static int make_parents(char *path, u64 from) {
    for (u64 i = from; path[i]; i++) {
        int found;
        if (path[i] != '/') continue;
        path[i] = 0;
        found = kind(path, 0);
        if (!found && sys_mkdir(path) >= 0) found = ENTRY_DIR;
        path[i] = '/';
        if (found != ENTRY_DIR) return 0;
    }
    return 1;
}
/* Clusters in each piece of a file on FAT, in file order. -1 not FAT or too many. */
static int fat_runs(long fd, u64 cluster, u32 *runs, int most) {
    int size = 0, last = 0, count = 0, step;
    u32 attributes;
    if (sys_ioctl(fd, FAT_ATTRIBUTES, &attributes) < 0 || sys_ioctl(fd, 2, &size) < 0 || size <= 0 || !cluster)
        return -1;
    step = (int)(cluster / (u64)size);
    for (int at = 0;; at += step) {
        int block = at;
        if (sys_ioctl(fd, 1, &block) < 0) return -1; /* FIBMAP */
        if (block <= 0) return count;
        if (count && block == last + step) runs[count-1]++;
        else if (count == most) return -1;
        else runs[count++] = 1;
        last = block;
    }
}
static void note_pieces(const char *path) {
    char text[12];
    int at = sizeof(text) - 1, n;
    long fd = sys_open(path);
    if (fd < 0) return;
    n = fat_runs(fd, cluster_bytes(path), (u32 *)buffer, sizeof(buffer) / sizeof(u32));
    sys_close(fd);
    if (n <= 0) return;
    text[at] = 0;
    for (; n; n /= 10) text[--at] = (char)('0' + n % 10);
    note("kernel pieces: ", text + at);
}
/* What every start reads whole. */
static int placed(const char *path) {
    static const char *const names[7] = { "/START", "/KERNEL", "/dtb.img", "/panel2.img", "/rgsp.img", "/bird-initramfs.cpio.gz", "/bird.sqfs" };
    for (int i = 0; i < 7; i++) {
        u64 n = length(path), m = length(names[i]);
        if (n > m && same(path + n - m, names[i])) return 1;
    }
    return 0;
}
/* Give an empty file on BIRD its clusters, in one piece when any hole fits. Same
 * as offline.place: hold the free clusters before the least split place. Whatever
 * fails, the file only stays split, and starts all the same. */
static void place(long fd, const char *scratch, u64 size) {
    char gap[PATH_BYTES];
    u32 *runs = (u32 *)buffer;
    const int most = sizeof(buffer) / sizeof(*runs);
    u64 cluster = cluster_bytes(scratch), need, total = 0, skip = 0, best_skip = 0;
    int count, best = 0, end = 0;
    long hold;
    if (fat_runs(fd, cluster, runs, most) < 0) return;
    sys_allocate(fd, size);
    if (fat_runs(fd, cluster, runs, most) == 1) return;
    sys_empty(fd);
    if (!join(gap, scratch, "-gap", 0, 0) || (kind(gap, 0) && sys_unlink(gap) < 0) || (hold = sys_create(gap)) < 0)
        return;
    sys_allocate(hold, free_bytes(gap));
    count = fat_runs(hold, cluster, runs, most);
    need = (size + cluster - 1) / cluster;
    for (int start = 0; start < count; start++) {
        while (total < need && end < count) total += runs[end++];
        if (total < need) break;
        if (!best || end - start < best) { best = end - start; best_skip = skip; }
        total -= runs[start];
        skip += runs[start];
    }
    sys_empty(hold);
    if (best_skip) sys_allocate(hold, best_skip * cluster);
    if (best) sys_allocate(fd, size);
    sys_close(hold);
    sys_unlink(gap);
}

/* Delete as offline.erase: Linux frees the blocks at the last
 * close, so the names are off the card first. A cut then costs free space, and
 * no new save gets blocks that a name still leads to. */
static long held[256];
static int holding;
static __attribute__((noinline)) int let_go(void) {
    int ok = !holding || (sync_volume(data) >= 0 && sync_volume(flash) >= 0);
    while (holding) sys_close(held[--holding]);
    return ok;
}
static __attribute__((noinline)) int erase(const char *path, int folder) {
    long fd;
    if (holding == sizeof(held) / sizeof(*held) && !let_go()) return 0;
    if ((fd = sys_open(path)) < 0) return 0;
    held[holding++] = fd;
    return (folder ? sys_rmdir(path) : sys_unlink(path)) >= 0;
}
/* One reserved name, if a power cut left it. */
static __attribute__((noinline)) int drop(const char *path) { return !kind(path, 0) || (erase(path, 0) && let_go()); }

/* Is there room on BIRD-DATA? As offline.give_room: the space held back for saves
 * (bird-room.h) goes when it is all that is missing. */
static int room_for(u64 need) {
    char path[PATH_BYTES];
    u64 room = 0, left = free_bytes(data);
    if (left >= need) return 1;
    return join(path, data, "/Bird/room-for-saves", 0, 0) && kind(path, &room) == ENTRY_FILE &&
           room >= need - left && drop(path) && free_bytes(data) >= need;
}

static int lost_file(void *context, const char *name) {
    static const char pattern[] = "fsck0000.rec";
    char path[PATH_BYTES];
    int i = 0;
    for (; pattern[i]; i++)
        if (pattern[i] == '0' ? name[i] < '0' || name[i] > '9' : lower(name[i]) != pattern[i]) return 0;
    if (name[i]) return 0;
    *(int *)context = 1;
    return !join(path, flash, "/", name, 0) || kind(path, 0) != ENTRY_FILE || sys_unlink(path) < 0 ? -1 : 0;
}
/* Before the first change to BIRD, as offline.ready: drop what a power cut left,
 * and see on two empty files that a file there can be exchanged. There is no
 * second way to replace one. */
static int ready(void) {
    static const char *const names[3] = { "/extlinux/" SCRATCH, "/bird-releases/" SCRATCH, "/bird-releases/" GAP };
    char paths[3][PATH_BYTES];
    int ok = 1, found = 0;
    long fd;
    for (int i = 0; i < 3; i++) {
        join(paths[i], flash, names[i], 0, 0);
        if (!kind(paths[i], 0)) continue;
        if (sys_unlink(paths[i]) < 0) return 0;
        found = 1;
    }
    if (each_entry(flash, lost_file, &found) || (found && sync_volume(flash) < 0)) return 0;
    if ((fd = sys_create(paths[1])) < 0) return 0;
    sys_close(fd);
    if (on_fat(paths[1])) {
        ok = (fd = sys_create(paths[2])) >= 0;
        if (ok) {
            sys_close(fd);
            ok = sys_exchange(paths[1], paths[2]) >= 0;
            sys_unlink(paths[2]);
        }
    }
    return sys_unlink(paths[1]) >= 0 && ok;
}

static int rename_over(const char *from, const char *to) {
    long old = sys_open(to);  /* Its blocks stay taken until its name is off the card. */
    int ok = sys_rename(from, to) >= 0 && sync_volume(to) >= 0;
    if (old >= 0) sys_close(old);
    return ok;
}

/* Copy through the volume's one scratch name. The card must return the exact
 * bytes before the rename makes them visible. Same order as offline.publish. */
static int publish(const char *source, u64 at, const char *to, const char *scratch, u64 size, const u8 *digest) {
    long in, out, n;
    u64 copied = 0;
    int ok = 1;
    if (!drop(scratch)) return 0;
    if ((in = sys_open(source)) < 0) return 0;
    if ((out = sys_create(scratch)) < 0) { sys_close(in); return 0; }
    if (placed(to)) place(out, scratch, size);
    else if (!on_fat(scratch) && (sys_length(out, size) < 0 || sync_volume(scratch) < 0)) ok = 0;
    while (ok && (n = next_bytes(in, at, size, copied)) != 0) {
        long done = 0;
        if (n < 0) ok = 0;
        while (ok && done < n) {
            long w = sys_write(out, buffer + done, (u64)(n - done));
            if (w <= 0) ok = 0; else done += w;
        }
        copied += (u64)done;
    }
    sys_close(in);
    if (sys_fsync(out) < 0) ok = 0;
    sys_forget(out);
    sys_close(out);
    if (ok && (sync_volume(scratch) < 0 || !matches(scratch, size, digest))) ok = 0;
    if (!ok) { drop(scratch); return 0; }
    /* A rename over a file on FAT frees the old one on the card before the name
     * points to the new one (docs/ONE_BUILD_UPDATE.md). */
    if (!kind(to, 0) || !on_fat(scratch)) return rename_over(scratch, to);
    if (sys_exchange(scratch, to) < 0) { sys_unlink(scratch); return 0; }
    return sync_volume(to) >= 0 && sys_unlink(scratch) >= 0 && sync_volume(flash) >= 0;
}

static void digest_of(const void *bytes, u64 n, u8 *digest) {
    struct sha s;
    sha_start(&s);
    sha_add(&s, bytes, n);
    sha_end(&s, digest);
}

/* ---- the card ---- */
static int developer(void *context, const char *name) {
    static const char word[] = "dev-current", top[] = "bird-dev";
    (void)context;
    if (*name == '.') name++;
    for (int i = 0; top[i]; i++) if (lower(name[i]) != top[i]) goto words;
    return 1;
words:
    for (; *name; name++) {
        int i = 0;
        while (word[i] && lower(name[i]) == word[i]) i++;
        if (!word[i]) return 1;
    }
    return 0;
}
static int check_layout(void) {
    char path[PATH_BYTES], text[64];
    u64 size;
    u8 magic[2];
    long fd, n;
    join(path, data, "/Bird/layout", 0, 0);
    n = read_file(path, text, sizeof(text) - 1);
    while (n > 0 && (text[n-1] == '\n' || text[n-1] == ' ' || text[n-1] == '\r')) n--;
    if (n < 0 || n != (long)length(BIRD_RESCUE_LAYOUT) || !same_bytes(text, BIRD_RESCUE_LAYOUT, (u64)n))
        return refuse("another card layout", 0);
    join(path, data, "/", BIRD_RESCUE_STORAGE, 0);
    if (kind(path, &size) != ENTRY_FILE || size < STORAGE_BYTES || (fd = sys_open(path)) < 0)
        return refuse("not repairable - settings image missing", 0);
    n = read_at(fd, magic, 2, 1080);
    sys_close(fd);
    if (n != 2 || magic[0] != 0x53 || magic[1] != 0xef)
        return refuse("not repairable - settings image damaged", 0);
    join(path, flash, "/bird-releases", 0, 0);
    if (each_entry(flash, developer, 0) || each_entry(path, developer, 0))
        return refuse("developer files on BIRD", 0);
    return 0;
}

/* The start archive with an added theme (offline.plain_selector): the text after
 * /bird-menu/RELEASE/ is one plain name and .cpio.gz. */
static int theme_archive(const char *s) {
    int n = 0, end = 0;
    while (s[n] > ' ') n++;
    end = n - 8;
    if (end < 4 || end > 34 || !same_bytes(s + end, ".cpio.gz", 8)) return 0;
    for (int i = 0; i < end; i++)
        if (!((s[i] >= 'a' && s[i] <= 'z') || (s[i] >= '0' && s[i] <= '9') || s[i] == '-')) return 0;
    return 1;
}
/* The release a readable selector starts. 0 when it is missing or torn. */
static int themed; /* that selector starts it with an added theme */
static int unit; /* and with which of STARTS and TREES. Nothing else records it. */
static int fast_card; /* nor that it asks for the card's fast mode */
static const char *selected(void) {
    static char text[8192], name[65], path[PATH_BYTES];
    long n;
    int count = 0;
    join(path, flash, "/" SELECTOR, 0, 0);
    themed = unit = fast_card = 0;
    if ((n = read_file(path, text, sizeof(text) - 1)) <= 0) return 0;
    text[n] = 0;
    for (long i = 0; i < n; i++) {
        long j = 0;
        if (!starts(text + i, "bird_release=") || (i && text[i-1] > ' ')) continue;
        if (count++) return 0;
        for (i += 13; j < 64 && text[i] > ' '; j++, i++) name[j] = text[i];
        name[j] = 0;
    }
    if (count != 1 || !release_ok(name)) return 0;
    static const char *const files[3] = { "/KERNEL", "/dtb.img", "/bird-initramfs.cpio.gz" };
    for (int f = 0; f < 3; f++) {
        int found = 0;
        join(path, "/bird-releases/", name, files[f], 0);
        for (long i = 0; i < n; i++) found += starts(text + i, path) && text[i + (long)length(path)] <= ' ';
        for (int t = 1; f == 1 && !found && t < 3; t++) {
            join(path, "/bird-releases/", name, "/", TREES[t]);
            for (long i = 0; i < n; i++) found += starts(text + i, path) && text[i + (long)length(path)] <= ' ';
            if (found == 1) unit = t;
        }
        if (f == 2 && !found) {
            join(path, "/bird-menu/", name, "/", 0);
            for (long i = 0; i < n; i++) found += starts(text + i, path) && theme_archive(text + i + length(path));
            themed = found == 1;
        }
        if (found != 1) return 0;
    }
    for (long i = 1; i < n; i++)
        fast_card |= starts(text + i, "bird.card18=150") && text[i-1] <= ' ' && text[i+15] <= ' ';
    return name;
}
static const struct file *boot_file(const struct build *b, const char *name) {
    for (int i = 0; i < b->count; i++)
        if (b->files[i].boot && same(b->files[i].name, name)) return &b->files[i];
    return 0;
}
/* The signed start file for this handheld. 0: the build has none. One without the
 * card's fast mode has the usual file only. */
static const struct file *start_of(const struct build *b) {
    const struct file *f = fast_card ? boot_file(b, FASTER[unit]) : 0;
    return f ? f : boot_file(b, STARTS[unit]);
}
/* Which one of a build's a revised screen starts with. No build has both. 0: none. */
static int revised_of(const struct build *b) { return boot_file(b, STARTS[1]) ? 1 : boot_file(b, STARTS[2]) ? 2 : 0; }
static int select_build(const struct build *b) {
    char root[PATH_BYTES], from[PATH_BYTES], to[PATH_BYTES], scratch[PATH_BYTES];
    /* The signed pair was checked together. This also covers dropping a
     * theme, where the archive alone used to be checked on the card. */
    const struct file *f = start_of(b), *tree = boot_file(b, TREES[unit]);
    if (!f || !tree) return 0;
    join(root, flash, "/bird-releases/", b->release, "/");
    join(from, root, tree->name, 0, 0);
    if (!matches(from, tree->size, tree->digest)) return 0;
    join(from, root, f->name, 0, 0);
    join(to, flash, "/" SELECTOR, 0, 0);
    join(scratch, flash, "/extlinux/" SCRATCH, 0, 0);
    if (matches(to, f->size, f->digest)) return sync_volume(flash) >= 0;
    return ready() && make_parents(to, length(flash) + 1) && publish(from, 0, to, scratch, f->size, f->digest);
}

static void screen(const char *first, const char *second, const char *third, const char *fourth);

/* Is the installed tree this build? One release name may exist with other
 * packs, and one variant is never turned into another. Its own description
 * settles that. Without one, `known` says a boot identity file matched, and the
 * pack plan on BIRD-DATA must not name other options. A torn plan is repairable. */
static const char *other_variant(const struct build *b, const char *stored_base, int known) {
    char path[PATH_BYTES], text[4096];
    long n, used = 0;
    /* Both bodies were parsed, so both have the same bytes cut out. */
    if (!load(&stored, stored_base))
        return stored.body_bytes == b->body_bytes && same_bytes(stored.body, b->body, b->body_bytes)
            ? 0 : "another description is installed";
    if (!known) return "the installed build is not this one";
    join(path, data, "/Bird/runtime/", b->release, "/components.json");
    n = read_file(path, text, sizeof(text) - 1);
    for (long i = 0; i < n; i++) if (text[i] > ' ') text[used++] = text[i];
    text[used] = 0;
    if (!used || !starts(text, "{\"options\":[") || text[used-1] != '}') return 0;
    return same_bytes(text + 11, b->options, b->options_bytes) ? 0 : "the installed build has other options";
}

/* The card's unsigned choice: "bird-choices 1", then one line a part, its name
 * or -name when left out, with trailing space ignored. 0 for a missing or damaged
 * file, with both sets empty. Names this build does not have are ignored. */
static int chosen_packs(const struct build *b, packset *chosen, packset *left) {
    static char text[4098];
    char path[PATH_BYTES];
    packset yes = 0, no = 0;
    long n;
    *chosen = *left = 0;
    join(path, data, "/Bird/choices.txt", 0, 0);
    n = kind(path, 0) == ENTRY_FILE ? read_file(path, text, sizeof(text) - 1) : -1;
    if (n <= 0 || n > 4096 || text[n-1] != '\n') return 0;
    for (long start = 0, i = 0; i < n; i++) {
        if (text[i] != '\n') continue;
        long end = i;
        while (end > start && (text[end-1] == ' ' || text[end-1] == '\t' || text[end-1] == '\r')) end--;
        if (!start) {
            if (end != 14 || !same_bytes(text, "bird-choices 1", 14)) return 0;
        } else if (end > start) {
            int out = text[start] == '-';
            long from = start + out;
            if (end == from || end - from > 40) return 0;
            for (long k = from; k < end; k++) {
                char c = text[k];
                if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-')) return 0;
            }
            int j = pack_index(b, text + from, (u64)(end - from));
            if (j >= 0) *(out ? &no : &yes) |= PACK(j);
        }
        start = i + 1;
    }
    *chosen = yes & ~no;
    *left = no;
    return 1;
}
/* What a repair restores, as offline.repair_build: the packs the card holds,
 * and every other it has not left out, with what they need. When the card can't
 * say, a pack that is not there may have been deleted: it stays away. */
static packset packs_to_keep(const struct build *b) {
    char root[PATH_BYTES];
    packset held = 0, wanted, left, all = 0, before;
    int known, automatic = pack_index(b, AUTOMATIC, sizeof(AUTOMATIC) - 1);
    join(root, data, "/Bird/runtime/", b->release, 0);
    for (int i = 0; i < b->count; i++) {
        int p = pack_of(b, &b->files[i]);
        if (p < 0) continue;
        if (tree_entry(root, b->files[i].name)) held |= PACK(p);
    }
    for (int i = 0; i < b->pack_count; i++) all |= PACK(i);
    if (!(known = chosen_packs(b, &wanted, &left))) all = 0;
    wanted |= ((all & ~b->extras) | held) & ~left;
    if (automatic >= 0) wanted &= ~PACK(automatic);
    do {
        before = wanted;
        for (int i = 0; i < b->pack_count; i++)
            if (wanted >> i & 1) wanted |= b->packs[i].wants;
    } while (wanted != before);
    /* The person hears of it: here, and from the next update (offline.new_packs). */
    for (int i = 0; !known && i < b->pack_count; i++)
        if (i != automatic && !((held | wanted) >> i & 1))
            note("unreadable choices, left out: ", b->packs[i].name);
    return held | wanted;
}

/* The file that holds `folder``name` of the build to write, and where in it. */
static int find_source(char *path, u64 *at, const char *bundle, const char *folder, const char *name, u64 size) {
    u64 found = 0;
    *at = 0;
    if (!update[0]) return join(path, bundle, folder, name, 0) && kind(path, &found) == ENTRY_FILE && found == size;
    return join(path, update, 0, 0, 0) && (*at = member(folder, name, &found)) && found == size;
}

static int repaired;  /* files the last repair wrote */
/* From Bird/incoming/<release>/, or from the update file that find_update found. */
static int repair(const char *release) {
    char bundle[PATH_BYTES], base[PATH_BYTES], root[PATH_BYTES], path[PATH_BYTES], from[PATH_BYTES], scratch[PATH_BYTES];
    const char *why, *active;
    u64 need[2] = { 0, 0 };
    int changes = 0, known = 0, status;
    packset keep;

    if (!release_ok(release)) return refuse("unknown running build", 0);
    join(bundle, data, "/Bird/incoming/", release, "/");
    join(path, bundle, "build.json", 0, 0);
    repaired = 0;
    if (!update[0] && !kind(path, 0)) return NOTHING;
    note("repair ", release);
    screen("CHECKING THE INSTALLED BUILD", release, "KEEP THE DEVICE ON", 0);
    if (!update[0] && (why = load(&target, bundle))) return refuse(why, 0);
    if (!same(target.release, release)) return refuse("the bundle is another build: ", target.release);
    if ((status = check_layout())) return status;
    if ((active = selected()) && !same(active, release)) return refuse("another build is selected: ", active);
    if (!active) {  /* A torn start file may still name a tree. The screen's answer counts more. */
        int other = revised_of(&target), answer = other ? which_panel() : ORIGINAL_PANEL;
        if (answer != UNKNOWN_PANEL) unit = answer ? other : 0;
    }
    join(root, flash, "/bird-releases", 0, 0);
    join(path, data, "/Bird/runtime", 0, 0);
    if (entry(root, release) != 1 || entry(path, release) < 0) return refuse("missing or ambiguous build folder", 0);
    join(base, data, "/Bird/runtime/", release, ".");
    keep = packs_to_keep(&target);
    for (int i = 0; i < target.count; i++) {
        struct file *f = &target.files[i];
        int found, pack = pack_of(&target, f);
        f->write = 0;
        if (pack >= 0 && !(keep >> pack & 1)) continue;
        file_root(root, &target, f);
        if ((found = tree_entry(root, f->name)) < 0) return refuse("ambiguous file name: ", f->name);
        join(path, root, "/", f->name, 0);
        if (found && kind(path, 0) != ENTRY_FILE) return refuse("not a file: ", f->name);
        f->write = !found || !matches(path, f->size, f->digest);
        if (f->boot && !f->write && (same(f->name, "deploy-manifest.tsv") || same(f->name, ".complete"))) known = 1;
        if (!f->write) continue;
        note("damaged or missing: ", f->name);
        need[f->boot] += f->size + PER_FILE;
        changes++;
    }
    if ((why = other_variant(&target, base, known))) return refuse(why, 0);
    /* Every replacement byte is checked before the first change. */
    for (int i = 0; i < target.count; i++) {
        struct file *f = &target.files[i];
        if (!f->write) continue;
        if (!find_source(path, &f->at, bundle, f->boot ? "boot/" : "runtime/", f->name, f->size) ||
            !holds(path, f->at, f->size, f->digest))
            return refuse(update[0] ? "the update file is damaged" : "missing or damaged in the bundle: ", update[0] ? 0 : f->name);
    }
    if (!ready()) return refuse("can not replace a file safely", 0);
    /* A power cut may have left them: the old file of an exchange, and the one
     * that held KERNEL's place. They would count as used space. */
    file_root(root, &target, &(struct file){ .boot = 1 });
    for (int i = 0; i < 2; i++) {
        join(path, root, i ? "/" GAP : "/" SCRATCH, 0, 0);
        if (!drop(path)) return broken("could not write ", root);
    }
    if (need[0] && !room_for(need[0] + MARGIN)) return refuse("not enough free space on BIRD-DATA", 0);
    if (need[1] && free_bytes(flash) < need[1] + MARGIN) return refuse("not enough free space on BIRD", 0);

    if (changes) screen("REPAIRING", release, "KEEP THE DEVICE ON", 0);
    /* Runtime, then boot with .complete last, then the description, then the switch. */
    for (int pass = 0; pass < 3; pass++)
        for (int i = 0; i < target.count; i++) {
            struct file *f = &target.files[i];
            if (!f->write || pass != (f->boot ? 1 + same(f->name, ".complete") : 0)) continue;
            file_root(root, &target, f);
            join(path, root, "/", f->name, 0);
            if (update[0]) join(from, update, 0, 0, 0);
            else join(from, bundle, f->boot ? "boot/" : "runtime/", f->name, 0);
            join(scratch, root, "/" SCRATCH, 0, 0);
            if (!make_parents(path, length(f->boot ? flash : data) + 1) ||
                !publish(from, f->at, path, scratch, f->size, f->digest))
                return broken("could not write ", f->name);
        }
    join(scratch, data, "/Bird/runtime/" SCRATCH, 0, 0);
    for (int i = 0; i < 2; i++) {
        const char *name = i ? "build.sig" : "build.json";
        u8 digest[32];
        u64 size = i ? target.sig_bytes : target.body_bytes, at;
        /* Parsing cut the body into strings. Read it again and check the copy
         * against the signature once more below. */
        if (!find_source(from, &at, bundle, "", name, size) ||
            (update[0] ? read_member(name, stored.body, BODY_BYTES) : read_file(from, stored.body, BODY_BYTES)) != (long)size)
            return broken("bundle changed", 0);
        digest_of(stored.body, size, digest);
        join(path, base, name, 0, 0);
        if (!matches(path, size, digest) && !publish(from, at, path, scratch, size, digest))
            return broken("could not write the build description", 0);
    }
    if ((why = load(&stored, base))) return broken(why, 0);
    if (!select_build(&target)) return broken("could not write the selector", 0);
    if (sync_volume(data) < 0 || sync_volume(flash) < 0) return broken("could not flush the card", 0);

    repaired = changes;
    note(changes ? "repaired" : "nothing was damaged", 0);
    file_root(root, &target, &(struct file){ .boot = 1 });
    join(path, root, "/KERNEL", 0, 0);
    note_pieces(path);
    if (update[0]) return DONE;  /* The person's own file, and Updates knows it. */

    /* The card now holds this build. Remove only what the description names;
     * build.json outlives every payload, so an interrupted cleanup is repeated.
     * Without it there is no bundle, whatever else a cut leaves behind. */
    for (int i = 0; i < target.count; i++) {
        struct file *f = &target.files[i];
        join(path, bundle, f->boot ? "boot/" : "runtime/", f->name, 0);
        erase(path, 0);  /* A part that the bundle does not carry is not there. */
    }
    for (int i = target.count - 1; i >= 0; i--) {
        struct file *f = &target.files[i];
        join(path, bundle, f->boot ? "boot/" : "runtime/", f->name, 0);
        for (u64 n = length(path); n > length(bundle); n--)
            if (path[n] == '/') { path[n] = 0; if (kind(path, 0) == ENTRY_DIR) erase(path, 1); }
    }
    let_go();
    join(path, bundle, "build.json", 0, 0);
    erase(path, 0);
    join(path, bundle, "build.sig", 0, 0);
    erase(path, 0);
    bundle[length(bundle) - 1] = 0;
    erase(bundle, 1);
    let_go();
    sync_volume(data);
    return DONE;
}

struct others { const char *active; char name[65]; int count; };
static int other_build(void *context, const char *entry_name) {
    static const char suffix[] = ".build.json";
    struct others *o = context;
    u64 n = length(entry_name);
    if (n <= sizeof(suffix) - 1 || n > 64 + sizeof(suffix) - 1) return 0;
    n -= sizeof(suffix) - 1;
    if (!same(entry_name + n, suffix)) return 0;
    if (length(o->active) == n && same_bytes(entry_name, o->active, n)) return 0;
    for (u64 i = 0; i < n; i++) o->name[i] = entry_name[i];
    o->name[n] = 0;
    o->count++;
    return 0;
}
/* The one older build an unaccepted update left behind, now in `target`. */
static int previous(void) {
    static struct others o;
    char path[PATH_BYTES];
    const char *active = selected();
    u64 number;
    o.active = active;
    o.count = 0;
    if (!active) return 0;
    join(path, data, "/Bird/runtime", 0, 0);
    if (each_entry(path, other_build, &o) || o.count != 1 || !release_ok(o.name)) return 0;
    join(path, data, "/Bird/runtime/", active, ".");
    if (load(&target, path) || !same(target.release, active)) return 0;
    number = target.number;
    join(path, data, "/Bird/runtime/", o.name, ".");
    return !load(&target, path) && same(target.release, o.name) && target.number < number;
}
/* The running build started with a theme: its own description, now in `target`.
 * Selecting it writes the start file as it was signed, with our menu. */
static int with_theme(void) {
    char path[PATH_BYTES];
    const char *active = selected();
    if (!active || !themed) return 0;
    join(path, data, "/Bird/runtime/", active, ".");
    return !load(&target, path) && same(target.release, active);
}
/* Before that: our menu starts from the build's own archive, which a start with
 * a theme never reads. Damaged, it would take away the last start that works. */
static int check_own(void) {
    char path[PATH_BYTES];
    int status = check_layout();
    join(path, flash, "/bird-releases/", target.release, "/bird-initramfs.cpio.gz");
    for (int i = 0; !status && i < target.count; i++) {
        const struct file *f = &target.files[i];
        if (f->boot && same(f->name, "bird-initramfs.cpio.gz") && !matches(path, f->size, f->digest))
            status = refuse("damaged: ", f->name);
    }
    return status;
}
/* Check the previous build completely. Changes nothing. */
static int check_previous(void) {
    char root[PATH_BYTES], path[PATH_BYTES];
    int status = check_layout();
    if (status) return status;
    if (!start_of(&target)) return refuse("old build does not support this screen", 0);
    for (int i = 0; i < target.count; i++) {
        struct file *f = &target.files[i];
        file_root(root, &target, f);
        join(path, root, "/", f->name, 0);
        if (pack_of(&target, f) >= 0 && !tree_entry(root, f->name)) continue;  /* not chosen */
        if (tree_entry(root, f->name) != 1 || !matches(path, f->size, f->digest))
            return refuse("previous build is damaged: ", f->name);
    }
    return 0;
}

/* Start with the tree of the screen this handheld has. The new start file is the
 * build's own, so an added theme is left. What it starts is checked before. */
static int fix_screen(void) {
    char path[PATH_BYTES];
    const char *active = selected();
    int answer, status;
    if (!active) return REFUSED;  /* damaged: a repair asks the screen itself */
    join(path, data, "/Bird/runtime/", active, ".");
    if (load(&target, path) || !same(target.release, active)) return broken("unreadable build description", 0);
    if (!revised_of(&target)) return REFUSED;
    if ((answer = which_panel()) == UNKNOWN_PANEL) return broken("the screen gave no answer", 0);
    if (answer) answer = revised_of(&target);
    if (answer == unit) return REFUSED;
    unit = answer;
    const char *const names[2] = { TREES[unit], "bird-initramfs.cpio.gz" };
    for (int i = 0; i < 2; i++) {
        const struct file *f = boot_file(&target, names[i]);
        join(path, flash, "/bird-releases/", active, "/");
        join(path + length(path), names[i], 0, 0, 0);
        if (!f || !matches(path, f->size, f->digest)) return broken("damaged: ", names[i]);
    }
    status = remount(flash, 1) && select_build(&target) ? DONE : broken("could not write the selector", 0);
    if (!remount(flash, 0)) status = broken("BIRD stayed writable", 0);
    note(answer ? "screen: revised" : "screen: original", 0);
    return status;
}

/* ---- screen, buttons and entry ---- */
#ifdef BIRD_CONTRACT_HEADER
#include BIRD_CONTRACT_HEADER
#else
#include "bird-device-contract.h"
#endif
#define WIDTH ((int)BIRD_DEVICE_FB_WIDTH)
#define HEIGHT ((int)BIRD_DEVICE_FB_HEIGHT)
#define SCALE 3
/* Keep forty columns of 5x7 letters with at least one pixel between them. */
#define ADVANCE (WIDTH / 40)
_Static_assert(ADVANCE > 5 * SCALE, "repair messages do not fit");
#define BACKGROUND 0x00102040u
#define TEXT 0x00ffffffu
/* 5x7 columns, bit 0 on top, for ' ' to 'Z' and '_'. */
static const u8 FONT[][5] = {
    ['-'-' '] = {8,8,8,8,8}, {0,96,96,0,0}, {32,16,8,4,2}, ['?'-' '] = {2,1,81,9,6},
    ['0'-' '] = {62,81,73,69,62}, {0,66,127,64,0}, {66,97,81,73,70}, {33,65,69,75,49}, {24,20,18,127,16},
    {39,69,69,69,57}, {60,74,73,73,48}, {1,113,9,5,3}, {54,73,73,73,54}, {6,73,73,41,30},
    ['A'-' '] = {126,17,17,17,126}, {127,73,73,73,54}, {62,65,65,65,34}, {127,65,65,34,28}, {127,73,73,73,65},
    {127,9,9,9,1}, {62,65,73,73,122}, {127,8,8,8,127}, {0,65,127,65,0}, {32,64,65,63,1}, {127,8,20,34,65},
    {127,64,64,64,64}, {127,2,12,2,127}, {127,4,8,16,127}, {62,65,65,65,62}, {127,9,9,9,6}, {62,65,81,33,94},
    {127,9,25,41,70}, {70,73,73,73,49}, {1,1,127,1,1}, {63,64,64,64,63}, {31,32,64,32,31}, {63,64,56,64,63},
    {99,20,8,20,99}, {7,8,112,8,7}, {97,81,73,69,67}, ['_'-' '] = {64,64,64,64,64},
};
static long framebuffer(void);
static void draw(const char *const *lines, int count, int top, int step) {
    static u32 row[WIDTH];
    long fd = framebuffer();
    if (fd < 0) return;
    top += (HEIGHT - 480) / 2;
    for (int y = 0; y < HEIGHT; y++) {
        int line = (y - top) / step, inside = (y - top) % step;
        const char *s = y >= top && line < count && inside < 7 * SCALE ? lines[line] : 0;
        for (int x = 0; x < WIDTH; x++) row[x] = BACKGROUND;
        if (s) {
            int n = (int)length(s), left;
            if (n > WIDTH / ADVANCE) n = WIDTH / ADVANCE;
            left = (WIDTH - n * ADVANCE) / 2;
            for (int x = 0; x < n * ADVANCE; x++) {
                int c = lower(s[x / ADVANCE]), column = x % ADVANCE / SCALE;
                if (c >= 'a' && c <= 'z') c -= 32;
                c -= ' ';
                if (c >= 0 && c < (int)(sizeof(FONT) / 5) && column < 5 && FONT[c][column] >> inside / SCALE & 1)
                    row[left + x] = TEXT;
            }
        }
        if (sys_write(fd, row, sizeof(row)) != (long)sizeof(row)) break;
    }
    sys_close(fd);
}
static void screen(const char *first, const char *second, const char *third, const char *fourth) {
    draw((const char *const[4]){ first, second, third, fourth }, 4, 110, 70);
}
/* While the computer has the card. `reason` says why the last try did not work. */
static void connect_screen(const char *release) {
    draw((const char *const[9]){ reason ? reason : "TO REPAIR THE SYSTEM", 0,
        "1 ON A COMPUTER GET THE UPDATE FILE OF", release, "GITHUB.COM/DANIELBUVA/BIRDOS/RELEASES",
        "2 CONNECT THE HANDHELD BY USB CABLE", "3 COPY THE FILE TO BIRD-DATA AND EJECT",
        0, "YOUR GAMES AND SAVES STAY" }, 9, 44, 46);
}

struct event { long seconds, microseconds; u16 type, code; int value; };
#define BUTTON_A 305  /* BTN_EAST, the launcher's select on this pad */
#define BUTTON_B 304
static int choice(const struct event *e, long bytes) {
    for (; bytes >= (long)sizeof(*e); bytes -= (long)sizeof(*e), e++)
        if (e->type == 1 && e->value == 1 && (e->code == BUTTON_A || e->code == BUTTON_B))
            return e->code == BUTTON_A ? 'A' : 'B';
    return 0;
}

#ifdef BIRD_RESCUE_HOST
static long framebuffer(void) {
    const char *path = getenv("BIRD_RESCUE_FRAME");
    return path ? open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644) : -1;
}
static int offer_screen(void) {
    screen("GO BACK TO THE PREVIOUS BUILD?", target.release,
           "A  GO BACK   B  CONNECT TO A COMPUTER", "SAVES AND SETTINGS ARE KEPT");
    return 0;
}
int main(int argc, char **argv) {
    int status = 2;
    if (argc > 3) { join(flash, argv[2], 0, 0, 0); join(data, argv[3], 0, 0, 0); }
    if (argc == 5 && same(argv[1], "repair")) status = repair(argv[4]);
    else if (argc == 5 && same(argv[1], "file")) {
        if (!(status = find_update(argv[4]))) status = repair(argv[4]);
        if (status) connect_screen(argv[4]);
        printf("%d\n", repaired);
    } else if (argc == 4 && same(argv[1], "offered")) {
        status = previous() ? offer_screen() : 1;
        if (!status) puts(target.release);
    } else if (argc == 4 && same(argv[1], "revert")) {
        status = previous() ? check_previous() : 1;
        if (!status) status = select_build(&target) ? 0 : 2;
    } else if (argc == 4 && same(argv[1], "plain")) {
        status = with_theme() ? check_own() : 1;
        if (!status) status = select_build(&target) ? 0 : 2;
    } else if (argc == 4 && same(argv[1], "screen")) {
        status = fix_screen();
    } else if (argc == 2 && same(argv[1], "choice")) {
        struct event events[8];
        long n = read(0, events, sizeof(events));
        printf("%c\n", choice(events, n) ? choice(events, n) : '-');
        status = 0;
    }
    fwrite(report, 1, report_bytes, stderr);
    return status;
}
#else
#define BIRD_DEVICE "/dev/mmcblk0p1"
#define DATA_DEVICE "/dev/mmcblk0p2"
static long open_write(const char *path) { return call(56, HERE, (long)path, 1, 0, 0); }
static long framebuffer(void) { return open_write(BIRD_DEVICE_FRAMEBUFFER_NODE); }
static void put(const char *path, const char *text, u64 n) {
    long fd = open_write(path);
    if (fd < 0) return;
    (void)sys_write(fd, text, n);
    sys_close(fd);
}
static int attach(const char *device, const char *to, const char *type, int writable) {
    (void)sys_mkdir(to);
    return call(40, (long)device, (long)to, (long)type, 1024 | !writable, 0) >= 0;
}
static int detach(const char *from) { return call(39, (long)from, 0, 0, 0, 0) >= 0; }
static int attach_both(int writable) {
    if (!attach(DATA_DEVICE, data, "exfat", writable)) return 0;
    if (attach(BIRD_DEVICE, flash, "vfat", writable)) return 1;
    detach(data);
    return 0;
}
/* A computer may just have written the whole disk. Never read through a mount
 * or pages from before that. */
static int card_is_free(void) {
    static char mounts[16384];
    long n = read_file("/proc/self/mounts", mounts, sizeof(mounts) - 1);
    if (n <= 0) return 0;
    mounts[n] = 0;
    for (long i = 0; i < n; i++)
        if ((!i || mounts[i-1] == '\n') && starts(mounts + i, "/dev/mmcblk0p")) return 0;
    call(81, 0, 0, 0, 0, 0);
    put("/proc/sys/vm/drop_caches", "3\n", 2);
    return 1;
}
static const char *running(void) {
    static char line[4097], name[65];
    long n = read_file("/proc/cmdline", line, sizeof(line) - 1);
    int j = 0;
    if (n <= 0) return "";
    line[n] = 0;
    for (long i = 0; i < n; i++)
        if (starts(line + i, "bird_release=") && (!i || line[i-1] == ' ')) {
            for (i += 13; j < 64 && line[i] > ' '; i++, j++) name[j] = line[i];
            break;
        }
    name[j] = 0;
    return name;
}
/* In publish's order: emptying the old log in place would free blocks that its
 * name still leads to on the card. */
static void publish_report(int writable) {
    char path[PATH_BYTES], scratch[PATH_BYTES];
    long out;
    int ok;
    put("/dev/kmsg", report, report_bytes);
    if (!report_bytes || !writable) return;
    join(path, data, "/Bird/log", 0, 0);
    (void)sys_mkdir(path);
    join(path, data, "/Bird/log/rescue.txt", 0, 0);
    join(scratch, data, "/Bird/log/" SCRATCH, 0, 0);
    if (!drop(scratch) || (out = sys_create(scratch)) < 0) return;
    ok = sys_length(out, report_bytes) >= 0 && sync_volume(scratch) >= 0 &&
         sys_write(out, report, report_bytes) == (long)report_bytes && sys_fsync(out) >= 0;
    sys_close(out);
    if (!ok || sync_volume(scratch) < 0) { drop(scratch); return; }
    (void)rename_over(scratch, path);
}
static u64 now(void) {
    long t[2] = { 0, 0 };
    call(113, 1, (long)t, 0, 0, 0);
    return (u64)t[0];
}
static long gamepad(void) {
    for (int i = 0; i < (int)BIRD_DEVICE_INPUT_SCAN_COUNT; i++) {
        char path[] = "/dev/input/event00";
        u16 id[4] = { 0, 0, 0, 0 };
        long fd;
        path[16] = (char)('0' + (i < 10 ? i : i / 10));
        path[17] = (char)(i < 10 ? 0 : '0' + i % 10);
        if ((fd = call(56, HERE, (long)path, 04000, 0, 0)) < 0) continue;
        if (call(29, fd, 0x80084502L, (long)id, 0, 0) >= 0 && id[0] == BIRD_DEVICE_INPUT_BUS &&
            id[1] == BIRD_DEVICE_INPUT_VENDOR && id[2] == BIRD_DEVICE_INPUT_PRODUCT) return fd;
        sys_close(fd);
    }
    return -1;
}
/* Without an answer continue to the computer, as card mode always did. */
static int ask(const char *question, const char *name, const char *keys) {
    long fd = gamepad();
    u64 start = now();
    int answer = 0;
    if (fd < 0) return 0;
    screen(question, name, keys, "SAVES AND SETTINGS ARE KEPT");
    while (!answer && now() - start < 60) {
        struct { int fd; u16 events, revents; } wait = { (int)fd, 1, 0 };
        long second[2] = { 1, 0 };
        struct event events[16];
        if (call(73, (long)&wait, 1, (long)second, 0, 0) <= 0) continue;
        long n = sys_read(fd, events, sizeof(events));
        if (n <= 0) break;
        answer = choice(events, n);
    }
    sys_close(fd);
    return answer == 'A';
}
/* Writes the start file of `target` once `status` says it may start. */
static int switch_to_target(int status, const char *failed) {
    if (!status && (!detach(flash) || !attach(BIRD_DEVICE, flash, "vfat", 1) || !select_build(&target)))
        status = broken("could not write the selector", 0);
    note(status ? "result: not switched" : "result: ok", 0);
    publish_report(0);
    if (status) {
        long seconds[2] = { 5, 0 };
        screen(failed, "THE CURRENT BUILD STAYS SELECTED", 0, 0);
        call(101, (long)seconds, 0, 0, 0, 0);
    }
    return status;
}
/* An update file of this build, and a yes. BIRD-DATA is mounted. */
static int offer_file(const char *release) {
    int status = find_update(release);
    if (status) return status;
    return ask("REPAIR FROM THE UPDATE FILE?", release, "A  REPAIR   B  NO") ? DONE : NO_FILE;
}
/* Nothing is mounted. */
static int write_repair(const char *release) {
    int status;
    if (!attach_both(1)) return refuse("the card can not be opened", 0);
    status = repair(release);
    note(status == DONE ? "result: ok" : status == REFUSED ? "result: refused, nothing changed"
         : "result: stopped part-way, repeat it", 0);
    publish_report(1);
    if (sync_volume(flash) < 0 || sync_volume(data) < 0) status = BROKEN;
    if (!detach(flash) || !detach(data)) status = BROKEN;
    if (!status && update[0]) {
        long seconds[2] = { 6, 0 };
        screen(repaired ? "THE SYSTEM IS REPAIRED" : "NO SYSTEM FILE IS DAMAGED", release, "IT STARTS AGAIN NOW", 0);
        call(101, (long)seconds, 0, 0, 0, 0);
    }
    return status;
}
static int after_eject(int held_keys) {
    char path[PATH_BYTES];
    const char *release = running();
    int waiting, status;
    if (!card_is_free() || !attach(DATA_DEVICE, data, "exfat", 0)) {
        note("could not look for a bundle", 0);
        publish_report(0);
        return NOTHING;
    }
    join(path, data, "/Bird/incoming/", release, "/build.json");
    waiting = kind(path, 0) == ENTRY_FILE;
    status = held_keys && !waiting ? offer_file(release) : NO_FILE;
    if (!detach(data)) return waiting || !status ? BROKEN : NOTHING;
    if (waiting || !status) return write_repair(release);
    return status == NO_FILE ? NOTHING : status;
}
static int offer(void) {
    const char *release = running();
    int status = REFUSED, file = NO_FILE;
    if (!card_is_free() || !attach_both(0)) {
        refuse("the card can not be opened", 0);
        connect_screen(release);
        return REFUSED;
    }
    if (with_theme() && ask("START WITH THE BUILT-IN MENU?", "THE THEME STAYS INSTALLED", "A  YES   B  NO")) {
        note("menu of ", target.release);
        status = switch_to_target(check_own(), "COULD NOT CHANGE THE MENU");
    } else if (previous() && ask("GO BACK TO THE PREVIOUS BUILD?", target.release,
                                 "A  GO BACK   B  NO")) {
        note("switch back to ", target.release);
        screen("CHECKING THE PREVIOUS BUILD", target.release, "KEEP THE DEVICE ON", 0);
        status = switch_to_target(check_previous(), "COULD NOT GO BACK");
    }
    if (status) file = offer_file(release);
    if (sync_volume(flash) < 0 || !detach(flash)) status = status ? status : BROKEN;
    if (detach(data) && !file) status = write_repair(release);
    if (status) connect_screen(release);
    return status;
}
/* `mounted` is BIRD on the first start, which goes on when nothing changes. */
static int screen_start(const char *mounted) {
    int status;
    if (mounted) {
        join(flash, mounted, 0, 0, 0);
        if (!attach(DATA_DEVICE, data, "exfat", 0)) return BROKEN;
    } else if (!card_is_free() || !attach_both(0)) return BROKEN;
    status = fix_screen();
    publish_report(0);
    if (sync_volume(flash) < 0 || !detach(data) || (!mounted && !detach(flash))) status = BROKEN;
    return status;
}
static void start_c(const long *stack) __attribute__((used, noinline, noreturn));
static void start_c(const long *stack) {
    int status;
    join(flash, "/run/bird/rescue-bird", 0, 0, 0);
    join(data, "/run/bird/rescue-data", 0, 0, 0);
    if (stack[0] > 1 && same((const char *)stack[2], "screen"))
        status = screen_start(stack[0] == 3 ? (const char *)stack[3] : 0);
    else if (stack[0] == 2 && same((const char *)stack[2], "offer")) status = offer();
    else {
        int held_keys = stack[0] == 2 && same((const char *)stack[2], "ejected");
        status = after_eject(held_keys);
        if (status && held_keys) connect_screen(running());
    }
    for (;;) call(93, status, 0, 0, 0, 0);
}
__attribute__((naked, noreturn)) void _start(void) {
    __asm__ volatile("mov x0, sp\nb start_c\n");
}
#endif
