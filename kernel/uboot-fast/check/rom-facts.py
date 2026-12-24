#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""On a handheld: what the boot ROM left behind and which ROM this chip has.

    rom-facts.py [--mem FILE] [--dump FILE]

Reads /dev/mem only, so it needs root and writes nothing to the machine. Each
line is printed before the next region is touched: if one can't be read, the
ones before it are kept. --dump also saves the 48 KB of ROM for brom.py.
docs/BOOT_ROM.md says what each answer decides.
"""
import argparse
import hashlib
import mmap
import os
import sys

# The first 48 KB of the H616 non-secure ROM in smaeul/sunxi-blobs, which the study read.
KNOWN = "a5b6de2a0a8d2f2143ae68c6609e09ced3b94f4e064cd45e0be581156d74deec"
ROM_BYTES, PAGE = 0xc000, mmap.PAGESIZE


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
    a = p.parse_args()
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
    cid = [name for name in os.listdir("/sys/bus/mmc/devices") if name.startswith("mmc0:")] if a.mem == "/dev/mem" else []
    print(f"card Linux sees in TF1: {cid or 'not asked'} (the digits after the colon are its RCA)")


if __name__ == "__main__":
    sys.exit(main())
