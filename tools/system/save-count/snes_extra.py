# SPDX-License-Identifier: GPL-2.0-or-later
"""Two cartridges for check-player.py. Both start with the counter in snes.s.

The first needs the SA-1 to run. The second needs the files beside the game.
Both report through three free bytes after the counters in battery memory.
"""
import struct

import rom


def cartridge(sa1):
    data = rom.sfc()
    # The counter uses bank $70 for its saves and jumps back to picture.
    end = len(rom.CODE["snes"])
    assert data[5:8] == bytes.fromhex("a97048") and data[end - 3:end] == bytes.fromhex("4c6e80")

    def put(at, text):
        rom.put(data, at, bytes.fromhex(text))

    # Run setup before start and our new code before each jump back to picture.
    put(0x7ffc, "0082")
    put(end - 3, "4c0081")
    if sa1:
        put(0x7fd5, "2335")               # SA-1 and a battery
        data[6] = 0x40                    # bank of the battery memory on this cartridge
        put(0x200, "78 d8 a9ff 8d2922 8d2a22"   # allow writes to the shared RAM
                   " a900 8d0322 a983 8d0422"   # SA-1 starts at $8300
                   " a900 8d0022 4c0080")
        put(0x300, "78 d8 a95a 8500"            # the SA-1 leaves its mark at $3000
                   " e610 d002 e611 4c0683")   # keep counting at $3010
        record = ("af103000 8d2000 af113000 8d2100"   # save both bytes of its count
                  " af003000 8d2200 a510")           # save the mark, take the frame number
    else:
        put(0x200, "78 d8 a900 8d0020 8d0120 8d0220 8d0320"   # seek to byte zero
                   " a901 8d0420 a900 8d0520"                # track 1
                   " a901 8d0620 a903 8d0720 4c0080")        # loop it
        record = ("af022000 8d2000 af002000 8d2100"   # save the signature and status
                  " af012000 8d2200")                # take one byte of the data file
    # Alternate 256 and 512 pixels every 64 pictures. The data file counts from 0.
    put(0x100, record + " 2940 f002 a905 8f052100 4c6e80")
    put(0x7fdc, "ffff0000")
    total = sum(data) & 0xffff
    rom.put(data, 0x7fdc, struct.pack("<HH", total ^ 0xffff, total))
    return data


def write(path, sa1):
    path.write_bytes(cartridge(sa1))
    if not sa1:
        path.with_suffix(".msu").write_bytes(bytes(range(256)) * 256)
        path.with_name(path.stem + "-1.pcm").write_bytes(b"MSU1" + bytes(4 + 44100 * 4))
