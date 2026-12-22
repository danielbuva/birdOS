#!/usr/bin/env python3
"""Write the mGBA comparison ROMs: test0.gba to test3.gba, one per SOUNDBIAS
resolution (32768, 65536, 131072 and 262144 Hz). CODE is mgba-test-rom.s
assembled with clang 18 (--target=armv4t-none-eabi) and ld.lld at 0x08000000;
rebuild it from the source when the source changes. The 1 MiB sample table is
generated here. No third-party data."""
import math
import struct
import sys
from pathlib import Path

CODE = bytes.fromhex(
    "2f0000ea0000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000000000000000000000000000000000000000000000000000000000000"
    "000000000000000096c04600000000000103a0e390109fe590209fe5b010c2e18c109fe5"
    "b010c0e18010a0e3b418c0e180109fe5b018c0e17c109fe5b218c0e178309fe5003093e5"
    "0337a0e1023c83e3b838c0e168109fe5b216c0e164109fe5b416c0e1f71ca0e3b817c0e1"
    "58109fe5bc17c0e154209fe554109fe5001082e550109fe5041082e54c109fe5ba10c2e1"
    "48209fe53f1ba0e3b010c2e18010a0e3b210c2e138009fe510ff2fe11743000004020004"
    "0304000077ff0000060b0000c000000880f70000d686000052800000bc000004e4010008"
    "a000000440b60000000100049d0100080d4c0e4d002600270d49002200230a8002310332"
    "0b48814200db094901372088a02806d1a02b04d0b0002f5001360027a020031cebe70000"
    "060000040000000200000006002c0106"
)
CONFIG = 0xC0  # word read into SOUNDBIAS bits 14-15


def samples():
    return bytes(int(60 * math.sin(i * 2 * math.pi * 440 / 16384) + ((i * 7) & 63) - 32) & 0xFF
                 for i in range(1 << 20))


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    table = samples()
    for res in range(4):
        rom = bytearray(CODE)
        struct.pack_into("<I", rom, CONFIG, res)
        rom[0xB2] = 0x96
        rom += table
        rom += bytes(-len(rom) % 0x10000)
        (out / f"test{res}.gba").write_bytes(rom)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
