#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A folder on the data partition is opened without reading all of it (docs/SD_CARD.md).

    check-exfat-links.py QEMU IMAGE DTB [OLD_IMAGE]

QEMU has the h700 machine (tools/cloud/README.md). IMAGE is the uncompressed kernel built with
folder_links=1. With OLD_IMAGE the reads of a kernel without the change are printed beside it.
Needs mkfs.exfat and fsck.exfat. About 25 s.

1. What opening a folder reads, and that every name is still found.
2. Folders made, moved, replaced and removed: link counts, no warning, a clean card.
3. A folder whose chain of clusters runs in a circle ends with an error, quickly, whoever walks it.
4. A folder that grows after it was walked to its end is not taken for such a circle.
"""
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

INIT = r'''
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <fts.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
static char name[400];
static const char *at(const char *how, int n) { snprintf(name, sizeof name, how, n); return name; }
static void must(int ok, const char *what) { if (!ok) printf("BAD %s: %s\n", what, strerror(errno)); }
static void file(const char *path, int size)
{
    static char zero[4096];
    int fd = open(path, O_CREAT | O_WRONLY, 0644);
    must(fd >= 0 && write(fd, zero, size) == size && !close(fd), path);
}
static void card(unsigned long flags, const char *errors)
{
    must(!mount("/dev/mmcblk0", "/m", "exfat", flags, errors), "mount");
}
static void again(void) { must(!umount("/m"), "umount"); card(0, "errors=remount-ro"); }
static long sectors(void)
{
    long reads, merged, n = -1;
    FILE *f = fopen("/sys/block/mmcblk0/stat", "r");
    if (!f || fscanf(f, "%ld %ld %ld", &reads, &merged, &n) != 3) must(0, "stat");
    fclose(f);
    return n;
}
static int links(const char *path) { struct stat s; return stat(path, &s) ? -errno : (int)s.st_nlink; }
static int list(const char *path)
{
    int n = 0;
    DIR *d = opendir(path);
    if (!d) return -errno;
    errno = 0;
    while (readdir(d)) n++;
    if (errno) n = -errno;
    closedir(d);
    return n;
}
/* As find and du walk: glibc trusts a link count of 2 or more to say when no folder is left. */
static int walk(char *path)
{
    char *paths[] = { path, NULL };
    int n = 0;
    FTS *fts = fts_open(paths, FTS_PHYSICAL | FTS_NOSTAT, NULL);
    for (FTSENT *e; (e = fts_read(fts)); ) n += e->fts_info != FTS_DP;
    fts_close(fts);
    return n;
}
static void cost(const char *what, const char *path)
{
    again();
    struct stat s;
    stat("/m/ROMS", &s);
    long before = sectors();
    int found = links(path);
    printf("COST %s: %ld KB%s\n", what, (sectors() - before) / 2, found < 0 ? " (not found)" : "");
}
static void make(void)
{
    card(0, "errors=remount-ro");
    mkdir("/m/ROMS", 0755), mkdir("/m/ROMS/log", 0755), mkdir("/m/ROMS/big", 0755), mkdir("/m/ROMS/none", 0755);
    for (int i = 0; i < 220; i++) file(at("/m/ROMS/log/2026-12-27 01-02-03 start %04d.txt", i), 1);
    for (int i = 0; i < 3000; i++) file(at("/m/ROMS/big/A game with a rather long name (USA) %04d.zip", i), 1);
    cost("a folder of 220 files", "/m/ROMS/log");
    cost("a folder of 3000 files", "/m/ROMS/big");
    cost("the last of 3000 files", at("/m/ROMS/big/A game with a rather long name (USA) %04d.zip", 2999));
    cost("a name that is not there", "/m/ROMS/log/no");
    must(list("/m/ROMS/log") == 222 && list("/m/ROMS/big") == 3002 && list("/m/ROMS/none") == 2, "lists");

    /* Folders made, moved, replaced, removed, with Linux's memory of them and without. */
    for (int round = 0; round < 2; round++) {
        mkdir("/m/a", 0755), mkdir("/m/a/one", 0755), mkdir("/m/a/two", 0755), mkdir("/m/b", 0755), mkdir("/m/b/full", 0755);
        file("/m/a/one/in", 1), file("/m/b/full/in", 1);
        if (round) again();
        printf("LINKS %d %d %d %d\n", links("/m"), links("/m/a"), links("/m/a/one"), links("/m/a/one/in"));
        must(walk("/m/a") == 4 && walk("/m/ROMS") == 3224, "a walk");
        must(rename("/m/a/one", "/m/b/full") && errno == ENOTEMPTY, "replaced a full folder");
        must(!rename("/m/a/one", "/m/b/one") && links("/m/b/one/in") == 1 && links("/m/a/one") == -ENOENT, "moved");
        must(!rename("/m/b/one", "/m/a/two") && links("/m/a/two/in") == 1 && links("/m/b/one") == -ENOENT, "replaced an empty folder");
        must(rmdir("/m/a/two") && errno == ENOTEMPTY, "removed a full folder");
        int open_one = open("/m/b", O_RDONLY | O_DIRECTORY);
        must(!unlink("/m/a/two/in") && !rmdir("/m/a/two") && !rmdir("/m/a") && !unlink("/m/b/full/in") && !rmdir("/m/b/full") &&
             !rmdir("/m/b"), "removed");
        must(list("/m") == 3, "what is left");
        close(open_one);
        must(links("/m/a") == -ENOENT && links("/m/b") == -ENOENT, "gone");
    }
    /* For the circles: a file between two clusters of the folder makes it a chain. */
    mkdir("/m/names", 0755), mkdir("/m/holes", 0755);
    for (int i = 0; i < 400; i++) file(at("/m/names/a name of a certain length %04d", i), 1), file(at("/m/holes/a name of a certain length %04d", i), 1);
    for (int i = 0; i < 400; i++) unlink(at("/m/holes/a name of a certain length %04d", i));
    umount("/m");
}
static void circle(void)
{
    struct timespec from, to;
    card(0, "errors=continue");
    clock_gettime(CLOCK_MONOTONIC, &from);
    int opened = links("/m/names"), listed = list("/m/names"), found = links("/m/names/a name of a certain length 0003"),
        missing = links("/m/names/no"), empty = rmdir("/m/holes") ? -errno : 0, made = mkdir("/m/names/new", 0755) ? -errno : 0;
    clock_gettime(CLOCK_MONOTONIC, &to);
    printf("CIRCLE opened %d listed %d found %d missing %d removed %d made %d, other %d, %s\n", opened, listed, found, missing, empty, made,
           list("/m/ROMS/log"), to.tv_sec - from.tv_sec < 3 ? "quickly" : "SLOWLY");
    umount("/m");
}
/* On a card with clusters of 512 bytes, 16 entries. A name of 200 letters takes them all. */
static const char *full(int n)
{
    int at = snprintf(name, sizeof name, "/m/names/%d", n);
    memset(name + at, 'n', 199), name[at + 199] = 0;
    return name;
}
static void forget(void)
{
    int fd = open("/proc/sys/vm/drop_caches", O_WRONLY);
    for (int i = 0; i < 4; i++) must(write(fd, "2", 1) == 1, "drop_caches");
    close(fd);
}
static void grown(void)
{
    card(0, "errors=remount-ro");
    mkdir("/m/names", 0755);
    int open_one = open("/m/names", O_RDONLY | O_DIRECTORY);        /* so Linux doesn't forget where it was in it */
    file(full(0), 1), file(full(1), 1);
    int before = links("/m/names/no");                              /* walks to the end, behind the second cluster */
    file(full(2), 1);
    forget();
    int first = links(full(0)), second = links(full(1));            /* the next look starts in the third */
    int after = links("/m/names/neither"), listed = list("/m/names"), made = mkdir("/m/new", 0755) ? -errno : 0;
    printf("GROWN missing %d, found %d %d, missing %d, listed %d, made %d\n", before, first, second, after, listed, made);
    close(open_one);
    umount("/m");
}
int main(void)
{
    static char log[1 << 18];
    mkdir("/dev", 0755), mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/m", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL), mount("proc", "/proc", "proc", 0, NULL), mount("sysfs", "/sys", "sysfs", 0, NULL);
    dup2(open("/dev/console", O_RDWR), 1), dup2(1, 2), setvbuf(stdout, NULL, _IONBF, 0);
    for (int i = 0; i < 300 && access("/dev/mmcblk0", F_OK); i++) usleep(10000);
    if (getenv("circle")) circle(); else if (getenv("grown")) grown(); else make();
    int n = klogctl(3, log, sizeof log - 1);
    for (char *line = strtok(log, "\n"); n > 0 && line; line = strtok(NULL, "\n"))
        if (strstr(line, "WARNING") || strstr(line, "BUG") || strstr(line, "exFAT-fs")) printf("LOG %s\n", line);
    sync();
    printf("END\n");
    pause();
}
'''


def boot(qemu, image, dtb, work, card, words=""):
    out = work / "serial"
    out.unlink(missing_ok=True)
    guest = subprocess.Popen(
        [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", f"file:{out}",
         "-drive", f"if=sd,index=0,format=raw,file={card}", "-kernel", image, "-dtb", dtb,
         "-initrd", work / "initrd", "-append", f"console=ttyS0,115200 rdinit=/init quiet loglevel=1 panic=-1 {words}"],
        stdin=subprocess.DEVNULL)
    text, end = "", time.monotonic() + 90
    try:
        while "\nEND" not in text and time.monotonic() < end and guest.poll() is None:
            time.sleep(0.1)
            text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
    finally:
        guest.kill()
        guest.wait()
    if "\nEND" not in text or "BAD" in text or "WARNING" in text or "BUG" in text:
        sys.exit(f"FAIL\n{text[-3000:]}")
    return text


class Card:
    """Just enough exFAT to find a folder of the root and its chain."""

    def __init__(self, path):
        self.file = open(path, "r+b")
        head = self.file.read(512)
        self.fat, _, self.heap, _, self.root = struct.unpack_from("<5I", head, 80)
        self.sector, self.cluster = 1 << head[108], 1 << (head[108] + head[109])

    def at(self, offset, size):
        self.file.seek(offset)
        return self.file.read(size)

    def next(self, cluster):
        return struct.unpack("<I", self.at(self.fat * self.sector + 4 * cluster, 4))[0]

    def chain(self, cluster):
        while cluster < 0xFFFFFFF8:
            yield cluster
            cluster = self.next(cluster)

    def folder(self, name):
        data = b"".join(self.at(self.heap * self.sector + (c - 2) * self.cluster, self.cluster) for c in self.chain(self.root))
        entries = [data[i:i + 32] for i in range(0, len(data), 32)]
        for i, entry in enumerate(entries):
            if entry[0] == 0x85 and entries[i + 2][2:32].decode("utf-16le").rstrip("\0") == name:
                if entries[i + 1][1] & 2:
                    sys.exit(f"{name} is in one piece")
                return list(self.chain(struct.unpack_from("<I", entries[i + 1], 20)[0]))
        sys.exit(f"no {name}")

    def point(self, cluster, to):
        self.file.seek(self.fat * self.sector + 4 * cluster)
        self.file.write(struct.pack("<I", to))


def circles(qemu, image, dtb, work):
    # From the cluster before the last, so nothing marks the end: back to itself, the third and the first.
    for where, name in ((None, "itself"), (2, "the third"), (0, "the first")):
        bad = work / "bad"
        subprocess.run(["cp", "--sparse=always", work / "card", bad], check=True)
        card = Card(bad)
        for folder in ("names", "holes"):
            chain = card.folder(folder)
            if len(chain) < 6:
                sys.exit(f"{folder} has only {len(chain)} clusters")
            card.point(chain[-2], chain[-2 if where is None else where])
        card.file.close()
        text = boot(qemu, image, dtb, work, bad, "circle=1")
        yield name, re.search(r"^CIRCLE (.*)$", text, re.M)[1]


def grown(qemu, image, dtb, work):
    small = work / "small"
    with open(small, "wb") as card:
        card.truncate(64 << 20)
    subprocess.run(["mkfs.exfat", "-c", "512", small], check=True, stdout=subprocess.DEVNULL)
    found = re.search(r"^GROWN (.*)$", boot(qemu, image, dtb, work, small, "grown=1"), re.M)[1]
    if "-5" not in found:       # after an error Linux writes nothing more, so the card is not complete
        card = Card(small)
        if card.cluster != 512 or len(card.folder("names")) != 3:
            sys.exit("the folder is not as large as this case needs")
        card.file.close()
        subprocess.run(["fsck.exfat", "-n", small], check=True, stdout=subprocess.DEVNULL)
    return found


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    qemu, image, dtb, *old = sys.argv[1:]
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "init.c").write_text(INIT)
        cc = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-") + "gcc"
        subprocess.run([cc, "-O2", "-static", "-o", work / "init", work / "init.c"], check=True)
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\n", cwd=work, stdout=subprocess.PIPE, check=True)
        (work / "initrd").write_bytes(archive.stdout)
        for kernel in [*old, image]:
            print("the kernel before" if kernel != image else "the kernel with the change")
            with open(work / "card", "wb") as card:
                card.truncate(256 << 20)
            subprocess.run(["mkfs.exfat", "-c", "4K", work / "card"], check=True, stdout=subprocess.DEVNULL)
            text = boot(qemu, kernel, dtb, work, work / "card")
            print(*("  " + line for line in re.findall(r"^(?:COST|LINKS|LOG) .*$", text, re.M)), sep="\n")
            subprocess.run(["fsck.exfat", "-n", work / "card"], check=True, stdout=subprocess.DEVNULL)
            for name, found in circles(qemu, kernel, dtb, work):
                print(f"  back to {name}: {found}")
                if kernel == image and found != "opened 1 listed -5 found 1 missing -5 removed -5 made -5, other 222, quickly":
                    sys.exit("FAIL")
            found = grown(qemu, kernel, dtb, work)
            print(f"  a folder that grew: {found}")
            if kernel == image and found != "missing -2, found 1 1, missing -2, listed 5, made 0":
                sys.exit("FAIL")
            if kernel == image and set(re.findall(r"^LINKS (.*)$", text, re.M)) != {"1 1 1 1"}:
                sys.exit("FAIL: link counts")
    print("PASS")


main()
