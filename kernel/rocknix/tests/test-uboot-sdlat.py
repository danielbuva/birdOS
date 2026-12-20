#!/usr/bin/env python3
"""Exercise the SD read schedule on a regular file with scripted clocks."""
import csv
import itertools
from pathlib import Path
import subprocess
import tempfile

CHECK = Path(__file__).resolve().parents[2] / "uboot-fast" / "check"
FIXTURE = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
/* Only the host fixture uses buffered reads. */
#undef O_DIRECT
#define O_DIRECT 0
static long wall_us, cpu_us;

static int fixture_time(clockid_t clock, struct timespec *t)
{
    assert(clock == CLOCK_MONOTONIC || clock == CLOCK_THREAD_CPUTIME_ID);
    long us = clock == CLOCK_MONOTONIC ? wall_us : cpu_us;
    t->tv_sec = us / 1000000;
    t->tv_nsec = us % 1000000 * 1000;
    return 0;
}

static ssize_t fixture_read(int fd, void *buf, size_t len, off_t off)
{
    assert((fcntl(fd, F_GETFL) & O_ACCMODE) == O_RDONLY);
    assert(off % 4096 == 0 && len == 65536);
    wall_us += 2800;
    if (off / 2097152 != (off + len - 1) / 2097152)
        wall_us += 30400;
    cpu_us += 30;
    return pread(fd, buf, len, off);
}
#define clock_gettime fixture_time
#define pread fixture_read
#include "sdlat.c"
"""


def exercise(root):
    src = root / "clock.c"
    src.write_text(FIXTURE)
    binary = root / "sdlat"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-I", CHECK, src, "-o", binary], check=True)
    data = root / "sample"
    with data.open("wb") as f:
        f.truncate(24 << 20)

    def run(*args, rc=0):
        p = subprocess.run([binary, *map(str, args)], stdout=subprocess.PIPE, text=True)
        assert p.returncode == rc and (not rc or not p.stdout), (args, p)
        return p.stdout

    for first in (4096, 4608):
        rows = list(csv.DictReader(run("--regions", data, first, 4096).splitlines()))
        assert len(rows) == 18
        orders = [tuple(r["side"] for r in rows[i:i+3]) for i in range(0, 18, 3)]
        assert set(orders) == set(itertools.permutations("LXR"))
        elapsed = 0
        for i, row in enumerate(rows):
            edge = first + (i // 3) * 8192
            side = row["side"]
            assert int(row["edge_lba"]) == edge and int(row["blocks"]) == 128
            assert int(row["lba"]) == edge + {"L": -192, "X": -64, "R": 64}[side]
            duration = 33200 if first == 4096 and side == "X" else 2800
            assert float(row["wall_us"]) == duration and float(row["thread_us"]) == 30
            assert float(row["start_us"]) == elapsed
            elapsed += duration

    for first, step in ((184, 4096), (4096, 191), (4097, 4096), (4096, 4097),
                        ("4096x", 4096), (-4096, 4096), (4096, 1 << 57), (1 << 70, 4096)):
        run("--regions", data, first, step, rc=2)
    run("--regions", data, 4096, rc=2)
    run("--regions", data, 8192, 4096, rc=3)  # last group crosses EOF
    assert run(data, 0, 1048576, 65536, 1).startswith("n=16 req=65536 median=2.800 ")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(temp))
    print("sdlat: balanced reads, shifted control, incomplete batches, sequential mode ok")
