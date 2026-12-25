# SPDX-License-Identifier: GPL-2.0-or-later
"""Deterministic original direct-boot diagnostic ROM container."""
import pathlib
import struct
import sys

def crc16(data):
    crc = 0xffff
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xa001 if crc & 1 else 0)
    return crc

def pack(name, arm9, arm7):
    a9 = 0x8000
    a7 = max(0x10000, (a9 + len(arm9) + 511) & ~511)
    used = a7 + len(arm7)
    size = 1 << max(17, (used - 1).bit_length())
    data = bytearray(size)
    data[:12] = ("BIRD" + name.upper()).encode("ascii")[:12].ljust(12,b" ")
    data[12:16] = ("BD" + name.upper()[:2]).encode("ascii")
    data[16:18] = b"00"
    data[0x14] = size.bit_length() - 18
    struct.pack_into("<4I", data, 0x20, a9, 0x02000000, 0x02000000, len(arm9))
    struct.pack_into("<4I", data, 0x30, a7, 0x03800000, 0x03800000, len(arm7))
    struct.pack_into("<II", data, 0x80, used, 0x4000)
    struct.pack_into("<H", data, 0x15c, crc16(data[0xc0:0x15c]))
    struct.pack_into("<H", data, 0x15e, crc16(data[:0x15e]))
    data[a9:a9+len(arm9)] = arm9
    data[a7:a7+len(arm7)] = arm7
    return data

if __name__ == "__main__":
    name, a9, a7, out = sys.argv[1:]
    pathlib.Path(out).write_bytes(pack(name, pathlib.Path(a9).read_bytes(), pathlib.Path(a7).read_bytes()))
