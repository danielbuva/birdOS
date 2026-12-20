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
#include <stdio.h>
#include <stdlib.h>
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
    const char *value = getenv("FIXTURE_REGION");
    long width = 4096, phase = 0;
    if (value)
        assert(sscanf(value, "%ld,%ld", &width, &phase) == 2);
    off_t start = off + (width - phase) * 512;
    wall_us += 2800;
    if (start / (width * 512) != (start + len - 1) / (width * 512))
        wall_us += 30400;
    cpu_us += 30;
    return pread(fd, buf, len, off);
}
#define clock_gettime fixture_time
#define pread fixture_read
#include "sdlat.c"
"""


def matches(delays):
    """All periodic boundaries consistent with these exact scripted results."""
    hits = sorted(lba for lba, delayed in delays.items() if delayed)
    missed = [lba for lba, delayed in delays.items() if not delayed]
    # A 128-sector read crosses at offsets 1..127. The first two hits
    # therefore bound the width and have to be within 126 of a multiple.
    distance = hits[1] - hits[0]
    for width in range(128, distance + 127):
        if min(distance % width, -distance % width) > 126:
            continue
        for delta in range(1, 128):
            phase = (hits[0] + delta) % width
            if (all(0 < (phase - s) % width < 128 for s in hits[1:]) and
                    not any(0 < (phase - s) % width < 128 for s in missed)):
                yield width, phase


def exercise(root):
    src = root / "clock.c"
    src.write_text(FIXTURE)
    binary = root / "sdlat"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-I", CHECK, src, "-o", binary], check=True)
    data = root / "sample"
    with data.open("wb") as f:
        f.truncate(52 << 20)

    def run(*args, rc=0, width=4096, phase=0):
        p = subprocess.run([binary, *map(str, args)], stdout=subprocess.PIPE, text=True,
                           env={"FIXTURE_REGION": f"{width},{phase}"})
        assert p.returncode == rc and (not rc or not p.stdout), (args, p)
        return p.stdout

    def schedule(first, width=4096, phase=0):
        raw = run("--regions", data, first, 4096, width=width, phase=phase)
        rows = list(csv.DictReader(raw.splitlines()))
        assert len(rows) == 18
        orders = [tuple(r["side"] for r in rows[i:i+3]) for i in range(0, 18, 3)]
        assert set(orders) == set(itertools.permutations("LXR"))
        elapsed = 0
        delays = {}
        for i, row in enumerate(rows):
            edge = first + (i // 3) * 8192
            side = row["side"]
            assert int(row["edge_lba"]) == edge and int(row["blocks"]) == 128
            lba = int(row["lba"])
            assert lba == edge + {"L": -192, "X": -64, "R": 64}[side]
            delays[lba] = 0 < (phase - lba) % width < 128
            duration = 33200 if delays[lba] else 2800
            assert float(row["wall_us"]) == duration and float(row["thread_us"]) == 30
            assert float(row["start_us"]) == elapsed
            elapsed += duration
        return delays

    aligned = schedule(4096)
    original = {**aligned, **schedule(4608)}
    assert sum(original.values()) == 6
    assert sum(phase == 0 for _, phase in matches(original)) == 25
    # Use the other parity of boundaries to distinguish a double-width
    # period shifted by one region. Test exact ends and half-widths too.
    three = {**aligned, **schedule(2048), **schedule(53184)}
    assert list(matches(three)) == [(4096, 0), (8192, 4096)]
    for first in (4096, 2048, 53184):
        assert schedule(first) == schedule(first, 8192, 4096)
    assert schedule(2048) != schedule(2048, 2048)
    assert schedule(53184) != schedule(53184, 4096, 1)
    assert schedule(8192) != schedule(8192, 8192, 4096)
    four = {**three, **schedule(8192)}
    assert len(four) == 72 and sum(four.values()) == 12
    sectors = sorted(four)
    assert all(a + 128 <= b for a, b in zip(sectors, sectors[1:]))
    assert list(matches(four)) == [(4096, 0)]

    for first, step in ((184, 4096), (4096, 191), (4097, 4096), (4096, 4097),
                        ("4096x", 4096), (-4096, 4096), (4096, 1 << 57), (1 << 70, 4096)):
        run("--regions", data, first, step, rc=2)
    run("--regions", data, 4096, rc=2)
    run("--regions", data, 65536, 4096, rc=3)  # last group crosses EOF
    assert run(data, 0, 1048576, 65536, 1).startswith("n=16 req=65536 median=2.800 ")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        exercise(Path(temp))
    print("sdlat: balanced reads, shifted control, incomplete batches, sequential mode ok")
