#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Random numbers from the crypto engine before /init, and a start that doesn't
wait when the engine never answers.

    check-random-ready.py QEMU IMAGE DTB

QEMU has the h700 machine (tools/cloud/README.md). IMAGE is the uncompressed
kernel built with trng=1. About 10 s.
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

INIT = r'''
#include <stdio.h>
#include <sys/klog.h>
#include <sys/random.h>
#include <time.h>
#include <unistd.h>
static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
int main(void)
{
    static char log[1 << 20];
    char bytes[32];
    double start = now();
    int ready = getrandom(bytes, sizeof bytes, GRND_NONBLOCK) == sizeof bytes;
    ssize_t got = getrandom(bytes, sizeof bytes, 0);
    double end = now();
    sleep(4);                   /* the driver gives up after 3 s */
    int n = klogctl(3, log, sizeof log);
    fwrite(log, 1, n > 0 ? n : 0, stdout);
    printf("\ninit at %.1f ms, ready %d, got %zd after %.1f ms\nEND\n", start, ready, got, end - start);
    fflush(stdout);
    pause();
}
'''


def boot(qemu, image, dtb, work, how):
    out = work / how
    guest = subprocess.Popen(
        [qemu, "-M", "h700", "-m", "1G", "-display", "none", "-monitor", "none", "-serial", f"file:{out}",
         "-kernel", image, "-dtb", dtb, "-initrd", work / "initrd",
         "-append", "console=ttyS0,115200 rdinit=/init quiet loglevel=1 panic=-1"],
        env={**os.environ, "H700_CE": how}, stdin=subprocess.DEVNULL)
    text, end = "", time.monotonic() + 60
    try:
        while "\nEND" not in text and time.monotonic() < end and guest.poll() is None:
            time.sleep(0.2)
            text = out.read_text(errors="replace").replace("\r", "") if out.exists() else ""
    finally:
        guest.kill()
        guest.wait()
    found = re.search(r"init at (\S+) ms, ready (\d), got (\d+) after (\S+) ms", text)
    if not found:
        sys.exit(f"FAIL {how}: no answer\n{text[-3000:]}")
    done = re.search(r"\[ *(\S+)\] random: crng init done", text)
    timeout = "DMA timeout for TRNG" in text
    print(f"{how}: {found[0]}, kernel ready at {float(done[1]) * 1e3:.0f} ms"
          f"{', the engine timed out' if timeout else ''}")
    return float(found[1]), found[2] == "1", int(found[3]), timeout


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "init.c").write_text(INIT)
        cc = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-") + "gcc"
        subprocess.run([cc, "-O2", "-static", "-o", work / "init", work / "init.c"], check=True)
        archive = subprocess.run(["cpio", "--quiet", "-o", "-H", "newc"], input=b"init\n", cwd=work,
                                 stdout=subprocess.PIPE, check=True).stdout
        (work / "initrd").write_bytes(archive)
        works = boot(*sys.argv[1:], work, "answers")
        silent = boot(*sys.argv[1:], work, "silent")
    if not works[1] or works[3] or silent[1] or silent[2] != 32 or not silent[3] or silent[0] > works[0] + 500:
        sys.exit("FAIL")
    print("PASS")


if __name__ == "__main__":
    main()
