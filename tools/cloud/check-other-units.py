#!/usr/bin/env python3
"""Start Linux as on the RG34XX-SP units we do not have: 1 GB, 512 MB, the revised screen.

    check-other-units.py QEMU UBOOT_DIRECTORY IMAGE DTB REVISED_DTB [RG_SP_DTB]

QEMU has h700-qemu.patch, UBOOT_DIRECTORY comes from build-proper.sh, IMAGE is
allnoconfig with grow-, update- and board-guest.config, and the two trees are
what card.py puts in a release. Our U-Boot proper reads the signed start file of
either screen from a FAT32 card laid out as birdOS lays it out (docs/UNIT_SETUP.md)
and starts Linux with each RAM size. Checks that Linux gets the right tree and
all of the RAM, that nothing overlaps, and that the crash log's window is there.
The archive is padded to the size given in ARCHIVE_MB (default 24) and checked
whole. With RG_SP_DTB, the RG SP's tree, only that one starts, with 1 GB and in the
revised tree's place. Not in it: the first stage, which sets the RAM up (spl-dram.py),
BL31, and any screen: whether the revised one lights needs the unit.
Needs aarch64-linux-gnu-gcc (or CC), cpio, zstd, dosfstools, mtools and sfdisk.
"""
import gzip
import hashlib
import importlib
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT/"kernel/rocknix/provision")]
import offline as u
loader = importlib.import_module("check-loader-start")

INIT = r'''
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

static void show(const char *name, const char *path)
{
    char b[4096];
    int f = open(path, O_RDONLY), n;
    printf("%s=", name);
    while (f >= 0 && (n = read(f, b, sizeof b)) > 0)
        for (int i = 0; i < n; i++) putchar(b[i] ? b[i] == '\n' ? '|' : b[i] : ' ');
    puts("");
}
int main(void)
{
    static unsigned char block[1 << 16];
    unsigned long sum = 0, size = 0;
    int f, n;
    mkdir("/dev", 0755); mkdir("/sys", 0755); mkdir("/proc", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    mount("proc", "/proc", "proc", 0, 0);
    dup2(open("/dev/ttyS0", O_RDWR), 1);
#define T "/sys/firmware/devicetree/base/"
    show("tree", T "rocknix-dt-id");
    show("screen", T "spi/panel@0/compatible");
    show("line", "/proc/cmdline");
    show("memory", "/proc/meminfo");
    show("map", "/proc/iomem");
    for (f = open("/padding", O_RDONLY); (n = read(f, block, sizeof block)) > 0; size += n)
        for (int i = 0; i < n; i++) sum = sum * 31 + block[i];
    printf("padding=%lu %lu\n", size, sum);
    puts("\nEND");
    fflush(stdout);
    pause();
}
'''


def card(work, trees, selector, kernel, archive):
    fat, image = work/"fat", work/"card"
    for path, size in ((fat, 100 << 20), (image, 128 << 20)):
        path.unlink(missing_ok=True)
        with open(path, "wb") as file:
            file.truncate(size)
    quiet = dict(check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["mkfs.vfat", "-F32", "-s1", "-n", "BIRD", fat], **quiet)
    (work/"selector").write_bytes(selector)
    release = "::bird-releases/v1"
    subprocess.run(["mmd", "-i", fat, "::extlinux", "::bird-releases", release, release+"/update"], check=True)
    for source, to in ((work/"selector", "::"+u.SELECTOR), (kernel, release+"/KERNEL"), (trees[0], release+"/dtb.img"),
                       (trees[1], f"{release}/{u.PANEL2_TREE}"), (archive, release+"/bird-initramfs.cpio.gz")):
        subprocess.run(["mcopy", "-i", fat, source, to], check=True)
    subprocess.run(["sfdisk", "-q", image], input=b"32768,,c,*\n", **quiet)
    with open(image, "r+b") as file:
        file.seek(32768*512)
        file.write(fat.read_bytes())
    return image


def main():
    if len(sys.argv) not in (6, 7):
        sys.exit(__doc__)
    qemu, folder, image, *trees = sys.argv[1:]
    runs = [(mib, "rg34xx-"+screen, screen == "sp-v2-panel") for mib in (2048, 1024, 512)
            for screen in ("sp", "sp-v2-panel")]
    if len(trees) == 3:
        trees[1:] = trees[2:]
        runs = [(1024, "rg-sp", True)]
    folder = Path(folder)
    signed = (ROOT/"kernel/rocknix/stock-root/extlinux.conf").read_bytes().replace(b"v0.0.0-unbuilt", b"v1")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work/"init.c").write_text(INIT)
        subprocess.run([os.environ.get("CC", "aarch64-linux-gnu-gcc"), "-O2", "-static", "-o", work/"init",
                        work/"init.c"], check=True)
        # Bytes that do not compress, so the file is as large as it says.
        padding = b"".join(hashlib.sha256(str(i).encode()).digest()
                           for i in range((int(os.environ.get("ARCHIVE_MB", 24)) << 20)//32))
        (work/"padding").write_bytes(padding)
        whole = 0
        for at in range(0, len(padding), 1 << 16):
            for byte in padding[at:at + (1 << 16)]:
                whole = whole*31 + byte & 0xffffffffffffffff
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\npadding\n", cwd=work,
                                 stdout=subprocess.PIPE, check=True).stdout
        (work/"INITRD").write_bytes(gzip.compress(archive, 1))
        subprocess.run(["zstd", "-q", "-19", "--check", image, "-o", work/"KERNEL"], check=True)
        proper = work/"proper"
        proper.write_bytes((folder/"u-boot-dtb.bin").read_bytes())
        for mib, unit, revised in runs:
            sram = bytearray((folder/"spl/sunxi-spl.bin").read_bytes())
            struct.pack_into("<I", sram, 0x24, mib)  # what the first stage found
            (work/"sram").write_bytes(sram)
            selector = u.second_panel(signed, "v1") if revised else signed
            text, _ = loader.boot(qemu, proper, work, card(work, trees, selector, work/"KERNEL", work/"INITRD"),
                                  0, 0, memory=mib)
            said = dict(re.findall(r"^(\w+)=(.*)$", text, re.M))
            total = int(re.search(r"MemTotal: +(\d+)", said["memory"])[1])
            windows = [(int(a, 16), int(b, 16), name) for a, b, name in
                       re.findall(r"(?:^|\|) *([0-9a-f]+)-([0-9a-f]+) : ([^|]+)", said["map"])]
            ram = [w for w in windows if w[2] == "System RAM"]
            bad = []
            if said["tree"].strip() != f"sun50i-h700-anbernic-{unit}":
                bad.append("another tree")
            if said["screen"].split()[0] != "anbernic,rg34xx-sp-"+("v2-panel" if revised else "panel"):
                bad.append("another screen")
            if said["line"].split("|")[0].strip() != re.search(r"APPEND (.*)", signed.decode())[1]:
                bad.append("another command line")
            if max(w[1] for w in ram) != 0x40000000 + (mib << 20) - 1 or total < (mib << 10)*0.93:
                bad.append("RAM is missing")
            # no-map: the crash log's window is inside the RAM, and Linux never uses it.
            if not any(name == "ramoops@58000000" or start <= 0x58000000 <= end and name == "reserved"
                       for start, end, name in windows) and any(s <= 0x58000000 <= e for s, e, _ in ram):
                bad.append("Linux uses the crash log's window")
            if said["padding"] != f"{len(padding)} {whole}":
                bad.append("a damaged archive")
            if bad:
                sys.exit(f"FAIL {mib} MiB, {unit}: {bad}\n{text[-6000:]}")
            print(f"ok {mib} MiB, {unit}: MemTotal {total} kB", flush=True)
    print("PASS")


if __name__ == "__main__":
    main()
