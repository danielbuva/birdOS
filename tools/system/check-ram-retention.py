#!/usr/bin/env python3
"""Does RAM keep its contents across a restart? Run on a handheld as root.

  check-ram-retention.py write    fill the crash log's unused panic records
  check-ram-retention.py read     after the restart: say what came back

Only the 128 KiB window that Linux never allocates is touched
(docs/CRASH_LOG.md). ramoops rewrites the few header and parity bytes of a
record when it loads and leaves the rest alone until a panic, so the pattern
sits in the middle of the three 32 KiB records. A real panic record there is
lost, so save Bird/log/crash first.
"""
import ctypes
import mmap
import os
from pathlib import Path
import sys

WINDOW, SIZE = 0x58000000, 0x20000
RECORD, RECORDS = 0x8000, 3
FIRST, LAST = 0x400, 0x6000  # inside each record, clear of header and parity
TAG = 0x42495244 << 32       # "BIRD", then the word's own address


def offsets():
    return [r*RECORD + at for r in range(RECORDS) for at in range(FIRST, LAST, 8)]


def expected(offset):
    # The complement in every second word gives each data line both values.
    word = TAG | (WINDOW + offset)
    return word ^ (0xffffffffffffffff if offset & 8 else 0)


def classify(words):
    """words maps offset to the value read back."""
    same = sum(value == expected(at) for at, value in words.items())
    home = {expected(at): at for at in words}
    moved = [(at, home[value]) for at, value in words.items() if value in home and home[value] != at]
    wrong = sum((value ^ expected(at)).bit_count() for at, value in words.items())
    percent = 100*wrong/(64*len(words))
    if same == len(words):
        verdict = "kept: the restart keeps RAM, so look at ramoops and the headers"
    elif len(moved) > len(words)//4:
        verdict = "moved: RAM is kept but the loader maps addresses differently"
    elif percent < 10:
        verdict = "decayed: RAM is mostly kept, some bits flipped without refresh"
    elif len(set(words.values())) <= 4:
        verdict = "overwritten: something fills the window with one value"
    elif percent > 35:
        verdict = "lost: unrelated contents, as after a power cut to the RAM"
    else:
        verdict = "partly kept: compare the examples"
    return dict(words=len(words), same=same, moved=len(moved), wrong_bits=f"{percent:.2f}%", verdict=verdict)


def window():
    if "ramoops@58000000" not in os.listdir("/proc/device-tree/reserved-memory"):
        sys.exit("this build does not reserve the window: refusing to touch RAM")
    fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
    memory = mmap.mmap(fd, SIZE, offset=WINDOW)
    os.close(fd)
    # Whole aligned words only. This mapping is device memory.
    return (ctypes.c_uint64*(SIZE//8)).from_buffer(memory)


def main():
    if sys.argv[1:] == ["write"]:
        ram = window()
        for at in offsets():
            ram[at//8] = expected(at)
        bad = sum(ram[at//8] != expected(at) for at in offsets())
        print(f"wrote {len(offsets())} words, {bad} wrong when read back")
    elif sys.argv[1:] == ["read"]:
        ram = window()
        words = {at: ram[at//8] for at in offsets()}
        for name, value in classify(words).items():
            print(f"{name} {value}")
        for at in [at for at in words if words[at] != expected(at)][:4]:
            print(f"example {WINDOW + at:#x} read {words[at]:#018x} expected {expected(at):#018x}")
    else:
        sys.exit(__doc__)
    for file in Path("/sys/bus/i2c/devices").glob("*-0034/power_reason"):
        print("pmic", file.read_text().strip())


if __name__ == "__main__":
    main()
