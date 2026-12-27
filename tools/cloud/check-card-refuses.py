#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""An SD card at the end of its life: Linux counts the refused writes and wakes whoever waits,
and the real bird-crashlog finds a card that drops what it is given (docs/SD_CARD.md).

    check-card-refuses.py QEMU IMAGE DTB

QEMU has the h700 machine (tools/cloud/README.md). IMAGE is the uncompressed kernel built with
write_errors=1. Needs mkfs.exfat. About 20 s.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
INIT = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
static long now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1000 + t.tv_nsec / 1000000;
}
static int count(int fd)
{
    char text[16] = "";
    if (pread(fd, text, 15, 0) < 1) return -1;
    return atoi(text);
}
static void refused(void) { execl("/bird-crashlog", "bird-crashlog", "refused", (char *)NULL); _exit(9); }
/* Is the reader woken by what the child does? Linux wakes it after the last try of a write. */
static void step(const char *name, int fd, void (*what)(void))
{
    int before = count(fd), status;
    pid_t child = fork();
    if (!child) what(), _exit(0);
    struct pollfd wait = { .fd = fd, .events = POLLPRI };
    waitpid(child, &status, 0);
    struct stat mark;
    int woken = poll(&wait, 1, 300);
    if (woken && !fork()) refused(); /* as bird-init does */
    if (woken) wait4(-1, &status, 0, NULL);
    printf("%s: %d refused, %s, mark %d, notice %d%s\n", name, count(fd) - before, woken ? "woken" : "asleep",
           !access("/run/bird/card-refuses", F_OK), !access("/run/bird/menu-notice", F_OK),
           !stat("/run/bird/card-refuses", &mark) && mark.st_size ? ", a good card" : "");
}
static void log_start(void) { execl("/bird-crashlog", "bird-crashlog", (char *)NULL); _exit(9); }
static void save(void)
{
    int fd = open("/storage/bird-data/Bird/save", O_WRONLY | O_CREAT, 0644);
    if (fd < 0 || write(fd, "save", 4) != 4 || fsync(fd)) printf("a save: %s\n", strerror(errno));
}
int main(void)
{
    mkdir("/dev", 0755), mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/run", 0755);
    mkdir("/storage", 0755), mkdir("/storage/bird-data", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL), mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL), mount("tmpfs", "/run", "tmpfs", 0, NULL), mkdir("/run/bird", 0755);
    dup2(open("/dev/console", O_RDWR), 1), dup2(1, 2), setvbuf(stdout, NULL, _IONBF, 0);
    for (int i = 0; i < 300 && access("/dev/mmcblk0", F_OK); i++) usleep(10000);
    if (mount("/dev/mmcblk0", "/storage/bird-data", "exfat", 0, "errors=remount-ro")) perror("mount");
    mkdir("/storage/bird-data/Bird", 0755);
    int fd = open("/sys/block/mmcblk0/write_errors", O_RDONLY);
    if (fd < 0) perror("write_errors");
    step("log", fd, log_start);
    while (now() < 4000) usleep(10000);
    step("save", fd, save);
    step("again", fd, save);
    umount("/storage/bird-data");
    printf("END\n");
    pause();
}
'''
CASES = {
    # What the card does, and what each step has to find: refused writes or not, woken or not, mark and notice.
    "good": ({}, [(False, False), (False, False), (False, False)]),
    "refuses later": ({"H700_CARD_REFUSES": "3500"}, [(False, False), (True, True), (True, True)]),
    "refuses": ({"H700_CARD_REFUSES": "1"}, [(True, True), (True, True), (True, True)]),
    "drops": ({"H700_CARD_DROPS": "1"}, [(False, True), (False, True), (False, True)]),
}


def boot(qemu, image, dtb, work, name, worn):
    out = work / "serial"
    out.unlink(missing_ok=True)
    guest = subprocess.Popen(
        [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", f"file:{out}",
         "-drive", f"if=sd,index=0,format=raw,file={work / 'card'}", "-kernel", image, "-dtb", dtb,
         "-initrd", work / "initrd", "-append", "console=ttyS0,115200 rdinit=/init quiet loglevel=1 panic=-1"],
        env={**os.environ, **worn}, stdin=subprocess.DEVNULL)
    text, end = "", time.monotonic() + 60
    try:
        while "\nEND" not in text and time.monotonic() < end and guest.poll() is None:
            time.sleep(0.1)
            text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
    finally:
        guest.kill()
        guest.wait()
    steps = re.findall(r"^(?:log|save|again): (\d+) refused, (\w+), mark (\d), notice (\d)(?:, a good card)?$", text, re.M)
    if len(steps) != 3:
        sys.exit(f"FAIL {name}: no answer\n{text[-3000:]}")
    return steps, text


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "init.c").write_text(INIT)
        cc = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-") + "gcc"
        subprocess.run([cc, "-O2", "-static", "-o", work / "init", work / "init.c"], check=True)
        subprocess.run([cc, "-O2", "-static", "-std=gnu11", "-o", work / "bird-crashlog",
                        ROOT / "tools/system/bird-crashlog.c"], check=True)
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\nbird-crashlog\n", cwd=work,
                                 stdout=subprocess.PIPE, check=True).stdout
        (work / "initrd").write_bytes(archive)
        with open(work / "card", "wb") as card:
            card.truncate(64 << 20)
        subprocess.run(["mkfs.exfat", work / "card"], check=True, stdout=subprocess.DEVNULL)
        for name, (worn, wanted) in CASES.items():
            steps, text = boot(*sys.argv[1:], work, name, worn)
            got = [(int(refused) > 0, mark == "1") for refused, _, mark, _ in steps]
            woken = [(int(refused) > 0) == (woken == "woken") for refused, woken, _, _ in steps]
            print(f"{name}: " + "; ".join(f"{r} refused, {w}, mark {m}" for r, w, m, _ in steps))
            if "a good card" in text or got != wanted or not all(woken) or any(mark != notice for _, _, mark, notice in steps):
                sys.exit(f"FAIL {name}\n{text[-3000:]}")
    print("PASS")


main()
