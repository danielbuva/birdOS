#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Write four small tests with pictures recognizable from the panel's buffer."""
import argparse
from pathlib import Path
import struct
import sys

NAME = "ZZTEST-picture"


def ps(path):
    # As in check-pcsx.py. Paint three bands without the delay loop in that
    # test. The plain black buffers before the first draw do not count.
    code = [0x3c081f80]  # lui t0,0x1f80
    def send(port, *values):
        for n in values:
            code.extend([0x3c090000 | n >> 16, 0x35290000 | n & 65535, 0xad090000 | port])

    send(0x1814, 0x08000001, 0x06c60260, 0x07040010, 0x03000000, 0x05000000)
    for top, rgb in enumerate((0xff, 0xff00, 0xff0000)):
        send(0x1810, 0x02000000 | rgb, (top * 80) << 16, 80 << 16 | 320)
    code.extend([0x1000ffff, 0])
    exe = bytearray(4096)
    exe[:8] = b"PS-X EXE"
    struct.pack_into("<4I", exe, 16, 0x80010000, 0, 0x80010000, 2048)
    struct.pack_into("<I", exe, 0x30, 0x801ffff0)
    struct.pack_into(f"<{len(code)}I", exe, 2048, *code)

    # ISO 9660, one Mode 2 Form 1 data track. PCSX reads the 2048 bytes
    # of data per sector. There is no recorded audio or firmware.
    def both(n, fmt):
        return struct.pack("<" + fmt, n) + struct.pack(">" + fmt, n)

    def entry(name, block, size, directory=False):
        r = bytearray((33 + len(name) + 1) & ~1)
        r[0] = len(r)
        r[2:10], r[10:18] = both(block, "I"), both(size, "I")
        r[18:25] = bytes((126, 1, 1, 0, 0, 0, 0))
        r[25] = 2 if directory else 0
        r[28:32] = both(1, "H")
        r[32] = len(name)
        r[33:33 + len(name)] = name
        return r

    blocks = [bytearray(2048) for _ in range(64)]
    pvd = blocks[16]
    pvd[:7] = b"\x01CD001\x01"
    pvd[8:40] = b"PLAYSTATION".ljust(32)
    pvd[40:72] = b"PICTURE".ljust(32)
    pvd[80:88] = both(len(blocks), "I")
    pvd[120:132] = both(1, "H") * 2 + both(2048, "H")
    pvd[132:140] = both(10, "I")
    struct.pack_into("<I", pvd, 140, 18)
    struct.pack_into(">I", pvd, 148, 19)
    pvd[156:190] = entry(b"\0", 20, 2048, True)
    pvd[881] = 1
    blocks[17][:7] = b"\xffCD001\x01"
    for i, endian in enumerate(("<", ">")):
        struct.pack_into(endian + "BBIH", blocks[18 + i], 0, 1, 0, 20, 1)
    config = b"BOOT = cdrom:\\TEST_001.00;1\r\nTCB = 4\r\nEVENT = 16\r\nSTACK = 801FFFF0\r\n"
    root = (pvd[156:190] + entry(b"\1", 20, 2048, True) +
            entry(b"SYSTEM.CNF;1", 21, len(config)) + entry(b"TEST_001.00;1", 22, len(exe)))
    blocks[20][:len(root)] = root
    blocks[21][:len(config)] = config
    blocks[22][:], blocks[23][:] = exe[:2048], exe[2048:]

    with path.with_suffix(".bin").open("wb") as f:
        for i, block in enumerate(blocks):
            assert len(block) == 2048
            f.write(b"\0" + b"\xff" * 10 + b"\0" + bytes((0, 2, i // 10 * 16 + i % 10, 2)))
            f.write(bytes((0, 0, 8, 0)) * 2 + block + bytes(280))
    path.write_text(f'FILE "{path.stem}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')


def n64(path, tools):
    sys.path.insert(0, str(tools))
    import gliden64_hle_dl as at
    # Same bands as the CD. Use the core's own diagnostic program as
    # check-n64-return.py does. No texture, cartridge dump or game code.
    words = [0xe7000000, 0, 0xbc000006, 0, 0xed000000, 320 << 14 | 240 << 2,
             0xfe000000, at.FB + 0x40000, 0xff10013f, at.FB, 0xba001402, 0x00300000]
    for top, color in enumerate((0xf801, 0x07c1, 0x003f)):
        words += [0xe7000000, 0, 0xf7000000, color * 0x10001,
                  0xf6000000 | 319 << 14 | (top * 80 + 79) << 2, top * 80 << 2]
    words += [0xe7000000, 0, 0xe9000000, 0, 0xb8000000, 0]
    at.cartridge(str(path), False, "BIRD PICTURE", areas={at.DL: struct.pack(f">{len(words)}I", *words)})

    # Run the program from RAM, as ordinary cartridges do. The upstream
    # interpreter test runs in the signal processor's little startup store.
    image = bytearray(path.read_bytes())
    image[0x1000:0x1fc0] = image[0x40:0x1000]
    boot = [0x3c08a460, 0x34090400, 0xad090000, 0x3c091000, 0x35291000,
            0xad090004, 0x34090fbf, 0xad09000c, 0x8d090010, 0x31290003,
            0x1520fffd, 0, 0x34090002, 0xad090010, 0x3c088000, 0x35080400,
            0x01000008, 0]
    image[0x40:0x1000] = struct.pack(f">{len(boot)}I", *boot).ljust(0xfc0, b"\0")
    # Do not match the all-zero boot ROM entry in the game database.
    struct.pack_into(">IIIII", image, 4, 15, 0xa4000040, 0, 0x1a371b04, 0x94a0d23e)
    image[0x3e] = ord("E")
    path.write_bytes(image)


def write(out, tools):
    import frame_roms
    for system in ("GB", "SNES", "PS", "N64"):
        (out / system).mkdir(parents=True, exist_ok=True)
    for system, suffix in (("gb", "gb"), ("snes", "sfc")):
        (out / system.upper() / f"{NAME}.{suffix}").write_bytes(frame_roms.rom(system))
    ps(out / "PS" / f"{NAME}.cue")
    n64(out / "N64" / f"{NAME}.z64", tools)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("tools", type=Path, help="tools/ci of the pinned ParaLLEl N64 source")
    args = p.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    write(args.out, args.tools)
