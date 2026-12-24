#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""On a handheld: what the boot ROM left behind and which ROM this chip has.

    rom-facts.py [--mem FILE] [--dump FILE] [--chosen DIR]

Reads /dev/mem and the device tree, so it needs root and writes nothing to the
machine. A first stage with spl:card-session hands on what it found itself,
before anything could overwrite it: those lines come first. Each other
line is printed before the next region is touched: if one can't be read, the
ones before it are kept. --dump also saves the 48 KB of ROM for brom.py.
docs/BOOT_ROM.md says what each answer decides.
"""
import argparse
import hashlib
import mmap
import os
import struct
import sys

# The first 48 KB of the H616 non-secure ROM in smaeul/sunxi-blobs, which the study read.
KNOWN = "a5b6de2a0a8d2f2143ae68c6609e09ced3b94f4e064cd45e0be581156d74deec"
ROM_BYTES, PAGE = 0xc000, mmap.PAGESIZE
# The ROM times its waits on the 24 MHz counter that starts at reset, and the
# last reading at each depth of its stack stays there (the low word; the high one is zero).
MARKS = ((0x54e14, "card identified"), (0x54ea4, "four lines set"), (0x54fec, "header read"),
         (0x5505c, "first stage read"))
CHOSEN = "/proc/device-tree/chosen"
# bird,spl-card, from include/bird_card_note.h: how far the session got.
OUTCOMES = ("the card was never asked about", "not claimed: the words or the boot source rule it out",
            "refused: the clock did not change", "refused: CMD13, no answer or a wrong state",
            "refused: going to one line", "refused: deselect", "refused while being set up again",
            "TAKEN: the ROM's session was kept")


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return b""


def stage(chosen):
    """Print what the first stage passed on, and return its entry tick."""
    note = read(os.path.join(chosen, "bird,spl-card"))
    entry = int.from_bytes(read(os.path.join(chosen, "bird,spl-ticks"))[:8], "big") or None
    if len(note) != 32:
        print("bird,spl-card: absent, this first stage has no card session")
        return entry
    outcome, ocr, rca, status, *ticks = struct.unpack(">8I", note)
    print(f"card session outcome {outcome}: {OUTCOMES[outcome] if outcome < len(OUTCOMES) else 'unknown'}")
    print(f"first stage found ocr {ocr:08x}, rca word {rca:08x}, CMD13 status {status:08x}")
    marks("first stage", ticks, entry)
    return entry


def marks(who, ticks, entry):
    for (at, what), low in zip(MARKS, ticks):
        print(f"{who} rom_tick {at:08x} = {low:08x}: {what} {low / 24000:.2f} ms after reset")
    points = list(ticks) + ([entry] if entry else [])
    ordered = ticks[0] and all(x < y for x, y in zip(points, points[1:]))
    print(f"{who} rom ticks " + ("rise in order" if ordered else "do NOT rise in order: overwritten, ignore them"))


def words(fd, address, count):
    base = address & ~(PAGE - 1)
    span = -(-(address - base + count * 4) // PAGE) * PAGE
    with mmap.mmap(fd, span, mmap.MAP_SHARED, mmap.PROT_READ, offset=base) as m:
        view = memoryview(m).cast("I")          # whole words: device memory allows nothing else
        out = [view[(address - base) // 4 + i] for i in range(count)]
        view.release()
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mem", default="/dev/mem")
    p.add_argument("--dump")
    p.add_argument("--chosen", default=CHOSEN)
    a = p.parse_args()
    entry = stage(a.chosen)
    if entry:
        print(f"first stage entry {entry / 24000:.2f} ms after reset", flush=True)
    fd = os.open(a.mem, os.O_RDONLY | os.O_SYNC)

    xo = words(fd, 0x07000160, 1)[0]
    print(f"xo_ctrl 07000160 = {xo:08x}: " + ("the ROM does not wait" if xo & 3 == 3 else "a restart now makes the ROM wait 4 ms"))
    print(f"rom_record 070001a0 = {words(fd, 0x070001a0, 1)[0]:08x}", flush=True)

    rom = b"".join(w.to_bytes(4, "little") for w in words(fd, 0, ROM_BYTES // 4))
    digest = hashlib.sha256(rom).hexdigest()
    print(f"rom sha256 {digest}: " + ("the ROM the study read" if digest == KNOWN else "NOT the ROM the study read"), flush=True)
    if a.dump:
        with open(a.dump, "xb") as f:
            f.write(rom)

    ocr, rca = words(fd, 0x55198, 1)[0], words(fd, 0x551a4, 1)[0] & 0xffff
    print(f"rom_ocr 00055198 = {ocr:08x}")
    print(f"rom_rca 000551a4 = {rca:04x}")
    ticks = []
    for at, _ in MARKS:
        ticks.append(words(fd, at, 1)[0])
    marks("linux", ticks, entry)
    cid = [name for name in os.listdir("/sys/bus/mmc/devices") if name.startswith("mmc0:")] if a.mem == "/dev/mem" else []
    print(f"card Linux sees in TF1: {cid or 'not asked'} (the digits after the colon are its RCA)")


if __name__ == "__main__":
    sys.exit(main())
