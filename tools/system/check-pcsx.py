#!/usr/bin/env python3
"""check-pcsx.py CORE.so PS-BENCH... : a PlayStation game that stands still shows its picture after a load.

PS-BENCH is ps-bench.c, with a loader in front if it needs one. The made-up program paints the
screen in one colour and then does nothing any more, as a game does that waits for a button. A
position saved there and loaded into a new session has to show that colour at once. The core as
it comes shows black until the game draws again.
"""
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = 0x80010000
T0, T1, T2 = 8, 9, 10


def lui(register, value):
    return 0x3C000000 | register << 16 | value


def ori(register, value):
    return 0x34000000 | register << 21 | register << 16 | value


def write(register, value, port):
    """Put a word on one of the graphics chip's two ports."""
    return [lui(register, value >> 16), ori(register, value & 0xFFFF), 0xAC000000 | T0 << 21 | register << 16 | port]


def executable(text):
    assert len(text) % 2048 == 0
    head = b"PS-X EXE".ljust(16, b"\0") + struct.pack("<4I", BASE, 0, BASE, len(text))
    head = head.ljust(0x30, b"\0") + struct.pack("<I", 0x801FFFF0)
    return head.ljust(2048, b"\0") + text


def program():
    code = [lui(T0, 0x1F80)]
    for word in (0x08000001, 0x06C60260, 0x07040010, 0x03000000, 0x05000000):           # 320 x 240, picture on
        code += write(T1, word, 0x1814)
    code += [lui(T2, 0x40), 0x2400FFFF | T2 << 21 | T2 << 16, 0x1400FFFE | T2 << 21, 0]  # a moment of black first
    for word in (0x02204080, 0, 240 << 16 | 320):                                       # one filled rectangle
        code += write(T1, word, 0x1810)
    code += [0x1000FFFF, 0]                                                             # stay here
    return executable(struct.pack(f"<{len(code)}I", *code).ljust(2048, b"\0"))


def card_program():
    """Count starts on the first memory card, through the emulated BIOS's file calls.

    The program and name fit in the first 2 KiB. Two 8 KiB buffers follow,
    one for the new save and one to read the old one into.
    """
    name, new, old = BASE + 1536, BASE + 2048, BASE + 2048 + 8192
    code = []

    def load(reg, value):
        code.extend((lui(reg, value >> 16), ori(reg, value & 0xFFFF)))

    def bios(entry, number):
        code.extend((0x0C000000 | entry >> 2, 0x24090000 | number))  # jal, set t1 in the delay slot

    def file(number, *args):
        for reg, value in enumerate(args, 4):                        # a0, a1, a2
            if value is None:
                code.append(0x02000021 | reg << 11)                # descriptor kept in s0
            else:
                load(reg, value)
        bios(0xA0, number)

    def branch(instruction):
        index = len(code)
        code.extend((instruction, 0))
        return index

    def here(index):
        code[index] |= len(code) - index - 1

    load(T0, 0x1F800000)
    for word in (0x08000001, 0x06C60260, 0x07040010, 0x03000000, 0x05000000):
        code.extend(write(T1, word, 0x1814))
    load(4, 1)
    bios(0xB0, 0x4A)                                               # InitCARD
    bios(0xB0, 0x4B)                                               # StartCARD
    bios(0xA0, 0x70)                                               # _bu_init
    file(0, name, 1)                                               # open for reading
    create = branch(0x04400000)                                    # bltz v0
    code.append(0x00408021)                                        # s0 = v0
    file(2, None, old, 8192)
    file(4, None)
    load(T0, old)
    load(T1, new)
    code.extend((0x8D0A0110, 0, 0x254A0001, 0xAD2A0110))            # new[0x110] = old[0x110] + 1
    file(0, name, 2)                                               # open for writing
    opened = branch(0x10000000)
    here(create)
    file(0, name, 0x10202)                                         # create one block
    here(opened)
    failed = branch(0x04400000)
    code.append(0x00408021)
    file(3, None, new, 8192)
    file(4, None)
    load(T0, new)
    code.extend((0x8D0A0110, 0, 0x000A5100))                        # a different color each time
    load(T0, 0x1F800000)
    load(T1, 0x0230B000)
    code.extend((0x012A4825, 0xAD091810))
    for word in (0, 240 << 16 | 320):
        code.extend(write(T1, word, 0x1810))
    code.extend((0x1000FFFF, 0))
    here(failed)
    code.extend((0x1000FFFF, 0))
    body = struct.pack(f"<{len(code)}I", *code)
    assert len(body) <= 1536
    text = body.ljust(1536, b"\0") + b"bu00:BIRDOScount\0".ljust(512, b"\0")
    data = b"SC\x11\x01Trial".ljust(256, b"\0") + b"BIRD-CARD-COUNT!" + struct.pack("<I", 1)
    return executable(text + data.ljust(8192, b"\0") + bytes(8192))


def main():
    core, bench = str(Path(sys.argv[1]).resolve()), sys.argv[2:]
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "still.exe").write_bytes(program())

        def play(name, *options):
            subprocess.run([*bench, "-d", str(folder), "-H", str(folder / name), *options, core, str(folder / "still.exe")],
                           check=True, stdout=subprocess.DEVNULL, timeout=120)
            return [line.split()[1] for line in (folder / name).read_text().splitlines()]

        whole = play("whole", "-n", "120", "-s", f"100:{folder / 'state'}")
        after = play("after", "-n", "10", "-l", str(folder / "state"))
        left = sorted(p.name for p in folder.iterdir())
    if whole[0] == whole[100] or len(set(whole[60:])) != 1:
        raise SystemExit("check-pcsx: the program doesn't paint the screen")
    if set(after) != {whole[100]}:
        raise SystemExit("check-pcsx: a loaded position doesn't show the picture it was saved with")
    if left != ["after", "state", "still.exe", "whole"]:
        raise SystemExit(f"check-pcsx: files the game's folder shouldn't have: {left}")
    print("check-pcsx: a still picture is there again after a load, and nothing is left beside the game")


if __name__ == "__main__":
    main()
