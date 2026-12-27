#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""exFAT reads its map of free space when somebody needs it, not when a card is opened (docs/SD_CARD.md).

    check-exfat-map.py QEMU IMAGE DTB [OLD_IMAGE]

QEMU has the h700 machine (tools/cloud/README.md). IMAGE is the uncompressed kernel built with
map_later=1. With OLD_IMAGE the reads of a kernel without the change are printed beside it.
Needs mkfs.exfat and fsck.exfat. About a minute a kernel, and 60 MB for a card of 512 GB, which is mostly holes.

1. What opening the card reads, and that lists and files are read without the map.
2. Each thing that needs the map first, and four programs at once: nothing takes a cluster that is
   in use, the free space is right and the card is clean.
3. A damaged map: the card opens, its files are read, nothing is written, and bird-crashlog says so and
   blames the files, not the card.
"""
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
FIRST = "create", "append", "delete", "shorten", "folder", "replace", "free", "together"
INIT = r'''
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/wait.h>
#include <unistd.h>
#define DATA "/storage/bird-data"
#define FILES 60
static void must(int ok, const char *what) { if (!ok) printf("BAD %s: %s\n", what, strerror(errno)); }
static long sectors(void)
{
    long reads, merged, n = -1;
    FILE *f = fopen("/sys/block/mmcblk0/stat", "r");
    must(f && fscanf(f, "%ld %ld %ld", &reads, &merged, &n) == 3, "stat");
    fclose(f);
    return n;
}
static int card(void) { return mount("/dev/mmcblk0", DATA, "exfat", 0, "errors=remount-ro") ? -errno : 0; }
/* Every block says whose it is. */
static int put(const char *name, int kilobytes, int flags)
{
    char path[200], block[1024];
    snprintf(path, sizeof path, DATA "/%s", name);
    int fd = open(path, O_WRONLY | O_CREAT | flags, 0644), bad = fd < 0 ? -errno : 0;
    long at = fd < 0 ? 0 : lseek(fd, 0, SEEK_END) / 1024;
    for (int i = 0; !bad && i < kilobytes; i++) {
        memset(block, 0, sizeof block);
        snprintf(block, sizeof block, "%s %ld", name, at + i);
        if (write(fd, block, sizeof block) != sizeof block) bad = -errno;
    }
    if (!bad && fsync(fd)) bad = -errno;
    if (fd >= 0) close(fd);
    return bad;
}
static int right(const char *name)
{
    char path[200], block[1024], want[200];
    snprintf(path, sizeof path, DATA "/%s", name);
    int fd = open(path, O_RDONLY);
    if (fd < 0) return -errno;
    long n = 0;
    for (; read(fd, block, sizeof block) == sizeof block; n++) {
        snprintf(want, sizeof want, "%s %ld", name, n);
        if (strcmp(block, want)) { printf("BAD %s holds %.40s at %ld\n", name, block, n); break; }
    }
    close(fd);
    return n;
}
static const char *file(int i) { static char n[40]; snprintf(n, sizeof n, "files/%03d", i); return n; }
static void all_right(int from)
{
    for (int i = from; i < FILES; i++) if (i % 3 != 1) must(right(file(i)) > 0, file(i));
}
static long unused(void) { struct statfs s; return statfs(DATA, &s) ? -errno : (long)s.f_bfree; }
static void make(void)
{
    must(!card(), "mount");
    mkdir(DATA "/files", 0755), mkdir(DATA "/Bird", 0755);
    for (int i = 0; i < FILES; i++) must(!put(file(i), 1 + i * 5, 0), "a file");
    for (int i = 1; i < FILES; i += 3) { char p[80]; snprintf(p, sizeof p, DATA "/%s", file(i)); unlink(p); }
}
static void cost(void)
{
    for (int i = 0; i < 3; i++) {
        long a = sectors();
        must(!card(), "mount");
        long b = sectors();
        DIR *d = opendir(DATA "/files");
        while (readdir(d)) ;
        closedir(d);
        must(right(file(5)) == 26, "a file");
        long c = sectors(), n = unused();
        printf("COST open %ld KB, a folder and a file %ld KB, then the free space %ld KB\n", (b - a) / 2, (c - b) / 2, (sectors() - c) / 2);
        printf("FREE %ld\n", n);
        umount(DATA);
    }
}
static void first(const char *how)
{
    must(!card(), "mount");
    if (!strcmp(how, "create")) must(!put("new", 700, 0), how);
    if (!strcmp(how, "append")) must(!put(file(59), 700, 0), how);
    if (!strcmp(how, "delete")) must(!unlink(DATA "/files/059"), how);
    if (!strcmp(how, "shorten")) must(!truncate(DATA "/files/059", 1024), how);
    if (!strcmp(how, "folder")) must(!mkdir(DATA "/new folder", 0755), how);
    if (!strcmp(how, "replace")) must(!rename(DATA "/files/000", DATA "/files/059"), how);
    if (!strcmp(how, "free")) must(unused() > 0, how);
    if (!strcmp(how, "together")) {
        for (int n = 0; n < 4; n++) if (!fork()) {
            char name[20];
            for (int i = 0; i < 6; i++) {
                snprintf(name, sizeof name, "by %d %d", n, i);
                must(!put(name, 200 + n, 0) && unused() > 0 && right(name) == 200 + n, name);
            }
            _exit(0);
        }
        while (wait(NULL) > 0) ;
    }
    must(!put("another", 300, 0) && right("another") == 300, "another");
    umount(DATA), card();
    for (int i = 0; i < 59; i++) if (i % 3 != 1 && (i || strcmp(how, "replace"))) must(right(file(i)) == 1 + i * 5, file(i));
    must(right("another") == 300, "another");
    printf("FREE %ld\n", unused());
    umount(DATA);
}
static void damaged(void)
{
    int mounted = card(), read = right(file(5)), made = put("new", 1, 0), again = put("new", 1, 0), known;
    struct stat mark;
    mkdir("/run/bird", 0755);
    long free = unused();
    if (!fork()) execl("/bird-crashlog", "bird-crashlog", (char *)NULL), _exit(9);
    wait(&known);
    printf("DAMAGED mount %d, a file %d, a save %d, again %d, free %s, said %s\n", mounted, read, made, again, free < 0 ? "unknown" : "known",
           stat("/run/bird/card-refuses", &mark) ? "nothing" : mark.st_size ? "files" : "card");
    umount(DATA);
}
int main(void)
{
    static char log[1 << 18];
    mkdir("/dev", 0755), mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/run", 0755), mkdir("/storage", 0755), mkdir(DATA, 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL), mount("proc", "/proc", "proc", 0, NULL), mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("tmpfs", "/run", "tmpfs", 0, NULL);
    dup2(open("/dev/console", O_RDWR), 1), dup2(1, 2), setvbuf(stdout, NULL, _IONBF, 0);
    for (int i = 0; i < 300 && access("/dev/mmcblk0", F_OK); i++) usleep(10000);
    const char *how = getenv("how");
    if (!strcmp(how, "make")) make();
    else if (!strcmp(how, "cost")) cost();
    else if (!strcmp(how, "damaged")) damaged();
    else first(how);
    umount(DATA);
    int n = klogctl(3, log, sizeof log - 1);
    for (char *line = strtok(log, "\n"); n > 0 && line; line = strtok(NULL, "\n"))
        if (strstr(line, "WARNING") || strstr(line, "BUG") || strstr(line, "exFAT-fs")) printf("LOG %s\n", line);
    sync();
    printf("END\n");
    pause();
}
'''


def boot(qemu, image, dtb, work, card, how):
    out = work / "serial"
    out.unlink(missing_ok=True)
    guest = subprocess.Popen(
        [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", f"file:{out}",
         "-drive", f"if=sd,index=0,format=raw,file={card}", "-kernel", image, "-dtb", dtb,
         "-initrd", work / "initrd", "-append", f"console=ttyS0,115200 rdinit=/init quiet loglevel=1 panic=-1 how={how}"],
        stdin=subprocess.DEVNULL)
    text, end = "", time.monotonic() + 90
    try:
        while not re.search("^END$", text, re.M) and time.monotonic() < end and guest.poll() is None:
            time.sleep(0.1)
            text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
    finally:
        guest.kill()
        guest.wait()
    if not re.search("^END$", text, re.M) or re.search("^BAD|WARNING|BUG", text, re.M):
        sys.exit(f"FAIL {how}\n{text[-3000:]}")
    return text


class Map:
    """The map of free space on the card itself."""

    def __init__(self, path):
        self.file = open(path, "r+b")
        fat, _, heap, self.count, self.root = struct.unpack_from("<5I", self.at(0, 512), 80)
        sector, per = self.at(108, 2)
        self.heap, self.cluster = heap << sector, 1 << (sector + per)
        entries = self.at(self.place(self.root), 4096)
        self.entry = next(self.place(self.root) + i for i in range(0, 4096, 32) if entries[i] == 0x81)
        self.first, size = struct.unpack("<IQ", self.at(self.entry + 20, 12))
        self.bits = bytearray(self.at(self.place(self.first), size))

    def at(self, offset, size):
        self.file.seek(offset)
        return self.file.read(size)

    def place(self, cluster):
        return self.heap + (cluster - 2) * self.cluster

    def free(self):
        return self.count - int.from_bytes(self.bits, "little").bit_count()

    def clear(self, cluster):
        self.bits[(cluster - 2) // 8] &= ~(1 << (cluster - 2) % 8)
        self.file.seek(self.place(self.first))
        self.file.write(self.bits)

    def point(self, cluster):
        self.file.seek(self.entry + 20)
        self.file.write(struct.pack("<I", cluster))


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    qemu, image, dtb, *old = sys.argv[1:]
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "init.c").write_text(INIT)
        cc = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-") + "gcc"
        subprocess.run([cc, "-O2", "-static", "-o", work / "init", work / "init.c"], check=True)
        subprocess.run([cc, "-O2", "-static", "-std=gnu11", "-o", work / "bird-crashlog", ROOT / "tools/system/bird-crashlog.c"], check=True)
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\nbird-crashlog\n", cwd=work,
                                 stdout=subprocess.PIPE, check=True)
        (work / "initrd").write_bytes(archive.stdout)
        good, card = work / "good", work / "card"
        with open(good, "wb") as new:
            new.truncate(512 << 30)
        subprocess.run(["mkfs.exfat", "-c", "128K", good], check=True, stdout=subprocess.DEVNULL)
        boot(qemu, image, dtb, work, good, "make")

        def copy():
            subprocess.run(["cp", "--sparse=always", good, card], check=True)

        def clean(text):
            subprocess.run(["fsck.exfat", "-n", card], check=True, stdout=subprocess.DEVNULL)
            if {int(x) for x in re.findall(r"^FREE (-?\d+)$", text, re.M)} != {Map(card).free()}:
                sys.exit(f"FAIL: free space, the card has {Map(card).free()}\n{text}")

        for kernel in [*old, image]:
            print("the kernel before" if kernel != image else "the kernel with the change")
            copy()
            text = boot(qemu, kernel, dtb, work, card, "cost")
            print(*("  " + line for line in re.findall(r"^(?:COST|LOG) (.*)$", text, re.M)), sep="\n")
            clean(text)
            opened, used = zip(*((int(a), int(b)) for a, b in re.findall(r"open (\d+) KB, a folder and a file (\d+) KB", text)))
            if kernel == image and (max(opened) > 64 or max(used) > 256):
                sys.exit("FAIL: the map was read")
            for how in FIRST:
                copy()
                clean(boot(qemu, kernel, dtb, work, card, how))
            print(f"  first of all: {', '.join(FIRST)}: clean")
            for name, wanted in (("its own clusters are not marked", "mount 0, a file 26, a save -5, again -30, free unknown, said files"),
                                 ("the root folder is not marked", "mount 0, a file 26, a save 0, again 0, free known, said nothing"),
                                 ("it lies nowhere", "mount 0, a file 26, a save -5, again -30, free unknown, said files")):
                copy()
                bad = Map(card)
                if "own" in name:
                    bad.clear(bad.first)
                elif "root" in name:
                    bad.clear(bad.root)
                else:
                    bad.point(bad.count + 50)
                bad.file.close()
                text = boot(qemu, kernel, dtb, work, card, "damaged")
                found = re.search(r"^DAMAGED (.*)$", text, re.M)[1]
                print(f"  {name}: {found}")
                if kernel == image and found != wanted:
                    sys.exit(f"FAIL\n{text[-3000:]}")
    print("PASS")


main()
