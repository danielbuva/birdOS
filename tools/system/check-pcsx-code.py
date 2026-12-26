#!/usr/bin/env python3
"""check-pcsx-code.py CORE.so PS-BENCH... | --program FILE : a PlayStation game that replaces its own code runs the new code.

PS-BENCH is ps-bench.c, with a loader in front if it needs one. The core translates a game's
code on a second thread while an interpreter goes on with the game. The made-up program runs a
long piece of code, changes its first instruction while that piece is being translated, and runs
it again, 3,000 times with different pauses. The core as it comes sometimes kept the old piece.

A second program calls a function from 200 short pieces of code in which the register for the return
address held a constant just before, and enters each piece at several places. The core as it comes
left some of the return addresses out, so the program never came to its end.
"""
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BASE, RESULT, TIMES, DONE = 0x80010000, 0x80030000, 3000, 0x600D
V0, V1, T0, T1, T2, T5, T6, S0, S1, S2, S3, S4, SP, RA = 2, 3, 8, 9, 10, 13, 14, 16, 17, 18, 19, 20, 29, 31


def executable(code):
    text = struct.pack(f"<{len(code)}I", *code)
    text = text.ljust(-(-len(text) // 2048) * 2048, b"\0")
    head = b"PS-X EXE".ljust(16, b"\0") + struct.pack("<4I", BASE, 0, BASE, len(text))
    head = head.ljust(0x30, b"\0") + struct.pack("<I", 0x801FFF00)
    return head.ljust(2048, b"\0") + text


def program():
    code, labels, branches = [], {}, []

    def put(*words):
        code.extend(words)

    def immediate(op, target, source, value):
        put(op << 26 | source << 21 | target << 16 | value & 0xFFFF)

    def address(register, value):
        immediate(0x0F, register, 0, value >> 16)
        immediate(0x0D, register, register, value)

    def alu(function, target, left, right):
        put(left << 21 | right << 16 | target << 11 | function)

    def branch(op, left, right, label):
        branches.append((len(code), label))
        immediate(op, right, left, 0)

    def call_piece():
        put(S1 << 21 | RA << 11 | 9, 0)                 # jalr

    def expect(register, label):
        """Count a mistake if the piece didn't return the value it was given last."""
        branch(4, V0, register, label)
        put(0)
        immediate(9, S2, S2, 1)
        labels[label] = len(code)

    address(S1, 0)                                      # the piece, filled in below
    address(S4, 0x24020000)                             # addiu v0, zero, ...
    immediate(9, S2, 0, 0)
    immediate(9, S0, 0, 1)
    immediate(9, S3, 0, TIMES + 1)
    labels["again"] = len(code)
    alu(0x25, T0, S4, S0)
    immediate(0x2B, T0, S1, 0)                          # the first version
    call_piece()
    expect(S0, "first")
    immediate(0x0C, T1, S0, 15)                         # from one turn to 32,768, for slow and fast computers
    immediate(9, T0, 0, 1)
    alu(0x04, T1, T1, T0)                               # sllv
    labels["pause"] = len(code)
    branch(5, T1, 0, "pause")
    immediate(9, T1, T1, -1)
    immediate(0x0D, T2, S0, 0x4000)
    alu(0x25, T0, S4, T2)
    immediate(0x2B, T0, S1, 0)                          # the second, while the first is translated
    call_piece()
    expect(T2, "second")
    immediate(9, T1, 0, 1500)
    labels["rest"] = len(code)
    branch(5, T1, 0, "rest")
    immediate(9, T1, T1, -1)
    call_piece()
    expect(T2, "third")
    immediate(9, S0, S0, 1)
    branch(5, S0, S3, "again")
    put(0)
    address(T0, RESULT)
    immediate(9, T1, 0, DONE)
    immediate(0x2B, S2, T0, 4)
    immediate(0x2B, T1, T0, 0)
    put(0x1000FFFF, 0)                                  # stay here
    piece = BASE + 4 * len(code)
    immediate(9, V0, 0, 0)
    for number in range(400):                           # long enough to be still at it when the code changes
        immediate(9, T5, T5, number)
        alu(0x26, T6, T6, T5)
    put(RA << 21 | 8, 0)                                # jr ra
    code[0] |= piece >> 16
    code[1] |= piece & 0xFFFF
    for at, label in branches:
        code[at] |= labels[label] - at - 1 & 0xFFFF
    return executable(code)


def returns():
    """The second program, and how many calls it makes."""
    choose, scratch = random.Random(1), (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 24, 25)

    def word(op, target, source, value):
        return op << 26 | source << 21 | target << 16 | value & 0xFFFF

    def jump(op, index):
        return op << 26 | (BASE + 4 * index) >> 2 & 0x3FFFFFF

    def filler():
        target, source = choose.choice(scratch), choose.choice(scratch)
        return choose.choice((word(9, target, source, choose.randrange(256)), word(9, target, 0, choose.randrange(9)),
                              source << 21 | target << 16 | target << 11 | 0x21, word(0x23, target, SP, 16), word(0x2B, target, SP, 16)))

    pieces, calls = [], []
    for number in range(200):
        before, between, after = ([filler() for _ in range(choose.randrange(most))] for most in (4, 3, 3))
        use = word(9, choose.choice(scratch), RA, 5) if choose.random() < 0.8 else word(0x2B, RA, SP, 16)
        pieces.append([*before, word(9, RA, 0, choose.randrange(1, 9)), *between, use, *after])
        calls += [(number, entry) for entry in range(len(before) + 1)]
    function = 1 + 4 * len(calls) + 6
    starts, at = [], function + 2
    for piece in pieces:
        starts.append(at)
        at += len(piece) + 4
    code = [word(9, S2, 0, 0)]
    for number, entry in calls:                         # each comes back to the next one through s3
        back = BASE + 4 * (len(code) + 4)
        code += [word(0x0F, S3, 0, back >> 16), word(0x0D, S3, S3, back), jump(2, starts[number] + entry), 0]
    code += [word(0x0F, T0, 0, RESULT >> 16), word(0x2B, S2, T0, 4), word(9, T1, 0, DONE), word(0x2B, T1, T0, 0), 0x1000FFFF, 0]
    code += [RA << 21 | 8, word(9, S2, S2, 1)]          # the function counts its calls
    for piece in pieces:
        code += [*piece, jump(3, function), filler(), S3 << 21 | 8, 0]
    return executable(code), len(calls)


def main():
    if sys.argv[1] == "--program":                      # only the first program, for a run on a handheld
        Path(sys.argv[2]).write_bytes(program())
        return
    core, bench = str(Path(sys.argv[1]).resolve()), sys.argv[2:]
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)

        def play(name, content, thread, frames):
            (folder / name).write_bytes(content)
            subprocess.run([*bench, "-d", str(folder), "-n", frames, "-r", str(folder / "memory"), "-o", f"pcsx_rearmed_drc_thread={thread}",
                            core, str(folder / name)], check=True, stdout=subprocess.DEVNULL, timeout=240)
            return struct.unpack_from("<2I", (folder / "memory").read_bytes(), RESULT & 0x1FFFFF)

        content, calls = returns()
        for thread in ("disabled", "enabled"):
            if play("returns.exe", content, thread, "20") != (DONE, calls):
                raise SystemExit(f"check-pcsx-code: a call left its return address out, second thread {thread}")
        for thread in ("disabled", "enabled", "enabled", "enabled"):     # one run may never meet the moment
            done, wrong = play("code.exe", program(), thread, "300")
            if done != DONE:
                raise SystemExit(f"check-pcsx-code: the program didn't come to its end with the second thread {thread}")
            if wrong:
                raise SystemExit(f"check-pcsx-code: the old code ran {wrong} times after a change, second thread {thread}")
    print(f"check-pcsx-code: {TIMES} changes of running code, and the new code ran each time; {calls} calls came back")


main()
