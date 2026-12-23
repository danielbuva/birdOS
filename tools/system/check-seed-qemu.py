#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The random seed on /storage, with the real bird-init as PID 1.

    check-seed-qemu.py QEMU DTB TRNG_IMAGE TODAYS_IMAGE

QEMU has the h700 machine (tools/cloud/README.md). TRNG_IMAGE was built with
kernel.sh's trng=1, TODAYS_IMAGE without. Each case starts, is switched off
through bird-init after some seconds, and the seed is then read from the card.
All run at once, about 25 s.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
CC = os.environ.get("CC", "aarch64-linux-gnu-gcc")
OLD = bytes(range(256)) * 2
OFF_MS = 1500       # a shutdown with nothing to wait for, emulated

TABLE = r'''
#define ARGV(...) ((const char *const[]){ __VA_ARGS__, NULL })
static const char *const common_env[] = { "PATH=/", NULL };
static const struct { const char *what, *where, *type, *opts; unsigned long flags; } mounts[] = { { 0 } };
static const struct { const char *path; mode_t mode; const char *owner; } directories[] = {
    { "/run", 0755 }, { "/run/bird", 0755 }, { "/run/bird/log", 0750 } };
static const struct { const char *path, *target; } links[] = { { "/run/var-run", "run" } };
static const struct { const char *file, *value; } sysctls[] = { { 0 } };
static const struct { const char *where, *options; } overlays[] = { { 0 } };
static const struct service services[] = { { .name = "driver", .kind = SIMPLE, .argv = ARGV("/init") } };
'''

GUEST = r'''
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/random.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
static double uptime(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec + t.tv_nsec / 1e9;
}
int main(void)
{
    if (getpid() == 1) {
        mkdir("/dev", 0755); mkdir("/storage", 0755);
        mount("dev", "/dev", "devtmpfs", 0, NULL);
        for (int i = 0; i < 100 && access("/dev/mmcblk0", F_OK); i++) usleep(50000);
        if (mount("/dev/mmcblk0", "/storage", "ext4", MS_NOATIME, NULL)) perror("storage");
        execl("/bird-init", "bird-init", (char *)NULL);
        return 1;
    }
    FILE *con = fopen("/dev/console", "w");
    char cmd[1024] = "", c;
    int fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, cmd, sizeof cmd - 1) <= 0) return 1;
    double began = uptime();
    fprintf(con, "\nPOOL %d\n", getrandom(&c, 1, GRND_NONBLOCK) == 1);
    if (getrandom(&c, 1, 0) != 1) return 1;
    fprintf(con, "POOL-WAIT %.0f\n", (uptime() - began) * 1e3);
    fflush(con);
    usleep(atoi(strstr(cmd, "off=") + 4) * 1000000);
    fprintf(con, "OFF %.3f\n", uptime());
    fflush(con);
    execl("/systemctl", "systemctl", "--no-block", "poweroff", (char *)NULL);
    return 1;
}
'''


def start(work, qemu, dtb, case):
    name, image, seconds, seed, _ = case
    card, out, files = work / f"{name}.card", work / f"{name}.log", work / f"{name}.files"
    (files / ".cache").mkdir(parents=True)
    if seed:
        (files / ".cache/random-seed").write_bytes(seed)
    with open(card, "wb") as file:
        file.truncate(16 << 20)
    subprocess.run(["mkfs.ext4", "-q", "-d", files, card], check=True)
    guest = subprocess.Popen(
        [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", f"file:{out}", "-no-reboot",
         "-kernel", image, "-dtb", dtb, "-initrd", work / "initrd",
         "-append", f"console=ttyS0,115200 rdinit=/init panic=-1 off={seconds}",
         "-drive", f"if=sd,index=0,format=raw,file={card}"], stdin=subprocess.DEVNULL)
    text, end = "", time.monotonic() + seconds + 45
    try:
        while "Power down" not in text and time.monotonic() < end and guest.poll() is None:
            time.sleep(0.2)
            text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
        time.sleep(0.5)
    finally:
        guest.kill()
        guest.wait()
    off, down = re.search(r"^OFF (\S+)", text, re.M), re.search(r"\[ *(\S+)\] reboot: Power down", text)
    assert off and down, f"{name}: no orderly end\n{text[-3000:]}"
    subprocess.run(["e2fsck", "-fn", card], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    seen = work / f"{name}.seed"
    subprocess.run(["debugfs", "-R", f"dump /.cache/random-seed {seen}", card], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return (seen.read_bytes() if seen.exists() else b"", (float(down[1]) - float(off[1])) * 1e3,
            re.search(r"^POOL (\d)", text, re.M)[1] == "1", int(re.search(r"^POOL-WAIT (\d+)", text, re.M)[1]))


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    qemu, dtb, own, today = sys.argv[1:]
    cases = (   # name, kernel, seconds until it is switched off, seed on the card, what must be there afterwards
        ("off-early", own, 3, OLD, "same"),
        ("stays-on", own, 13, OLD, "fresh"),
        ("no-seed", own, 13, b"", "fresh"),
        ("todays-kernel", today, 3, OLD, "fresh"),
    )
    with tempfile.TemporaryDirectory(prefix="bird-seed.") as directory:
        work = Path(directory)
        (work / "table.h").write_text(TABLE)
        (work / "root").mkdir()
        subprocess.run([CC, "-static", "-Os", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-missing-field-initializers",
                        f'-DBIRD_INIT_TABLE="{work / "table.h"}"', "-o", work / "root/bird-init", HERE / "bird-init.c"], check=True)
        subprocess.run([CC, "-static", "-Os", "-o", work / "root/init", "-x", "c", "-"], input=GUEST.encode(), check=True)
        (work / "root/systemctl").symlink_to("bird-init")
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\nbird-init\nsystemctl\n",
                                 cwd=work / "root", stdout=subprocess.PIPE, check=True).stdout
        (work / "initrd").write_bytes(archive)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda case: start(work, qemu, dtb, case), cases))
    bad = False
    for (name, image, _, seed, want), (found, took, ready, waited) in zip(cases, results):
        fresh = len(found) == 512 and found != seed and len(set(found)) > 100
        good = (fresh if want == "fresh" else found == seed) and took < OFF_MS and (ready or image != own)
        bad |= not good
        print(f"{'ok' if good else 'BAD'} - {name}: seed {'fresh' if fresh else 'same' if found == seed else 'wrong'}, "
              f"off after {took:.0f} ms, pool {'ready' if ready else f'ready {waited} ms later'}")
    if bad:
        sys.exit("FAIL")


if __name__ == "__main__":
    main()
