#!/usr/bin/env python3
"""playstation-random.py CORE.so FIRST LAST -- PS-BENCH... : made-up PlayStation programs, translated against interpreted.
playstation-random.py --write SEED FILE : only the program.

PS-BENCH is tools/system/ps-bench.c, with qemu in front if the core is for AArch64. Each program
has functions that keep a stack, call each other, loop, and read and write memory through constants,
masked pointers and mirrors. It copies new functions over old ones and runs them, and mixes all
results into two numbers. The interpreter, the translator, and the translator on its second thread
(three runs, because that one depends on timing) have to come to the same two numbers.

On 2026-12-26 the version of build 22 went wrong in 23 of 100 programs, build 23's in 20 (most of them write code
through another mirror of its address), December's with its repairs in none of 240.
How to go on from a program that differs: tools/a53/gaming-trial/psx/README.md.
"""
import random
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE, RESIDENT, SLOT, DATA, RESULT, STORE = 0x80010000, 0x80014000, 0x80030000, 0x80050000, 0x80060000, 0x80080000
DATA_WORDS, DONE = 0x2000, 0x600D
AT, V0, V1, A0, A1, A2, A3, T0, T1, T2 = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
S5, S6, S7, SP, RA = 21, 22, 23, 29, 31
FREE = [V0, V1, A0, A1, A2, A3, *range(8, 16), 24, 25, AT]       # nobody keeps these over a call
KEPT = [16, 17, 18, 19, 20]
ADDIU, SLTI, SLTIU, ANDI, ORI, XORI, LUI = 9, 10, 11, 12, 13, 14, 15
LB, LH, LW, LBU, LHU, SB, SH, SW = 0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2B
J, JAL, BEQ, BNE, SLL, ADDU, XOR = 2, 3, 4, 5, 0, 0x21, 0x26


def imm(op, target, source, value):
    return op << 26 | source << 21 | target << 16 | value & 0xFFFF


def reg(function, target, left, right, shift=0):
    return left << 21 | right << 16 | target << 11 | shift << 6 | function


def constant(target, value):
    return [imm(LUI, target, 0, value >> 16), imm(ORI, target, target, value)]


def call_through(register):
    return register << 21 | RA << 11 | 9


class Code:
    def __init__(self, base):
        self.base, self.words, self.labels, self.open, self.count = base, [], {}, [], 0

    def put(self, *words):
        self.words.extend(words)

    def new(self):
        self.count += 1
        return f"label{self.count}"

    def label(self, name):
        self.labels[name] = len(self.words)

    def branch(self, op, left, right, name):
        self.open.append((len(self.words), name, True))
        self.put(imm(op, right, left, 0))

    def jump(self, op, name):
        self.open.append((len(self.words), name, False))
        self.put(op << 26)

    def address(self, name):
        return self.base + 4 * self.labels[name]

    def finish(self, elsewhere):
        for at, name, near in self.open:
            if near:
                self.words[at] |= self.labels[name] - at - 1 & 0xFFFF
            else:
                self.words[at] |= (self.address(name) if name in self.labels else elsewhere[name]) >> 2 & 0x3FFFFFF


class Function:
    """One function with a stack frame. Its cost keeps programs of functions that call functions short."""
    costs = {}

    def __init__(self, choose, code, name, others, elsewhere):
        self.choose, self.code, self.others, self.elsewhere = choose, code, others, elsewhere
        self.kept = choose.sample(KEPT, choose.randrange(5))
        self.leaf = not others or choose.random() < 0.25
        self.registers = FREE + self.kept
        self.calls, self.cost = 0, 60
        frame, start = 32 + 4 * len(self.kept), len(code.words)
        saved = ([] if self.leaf else [(RA, frame - 4)]) + [(r, 24 + 4 * n) for n, r in enumerate(self.kept)]
        code.label(name)
        code.put(imm(ADDIU, SP, SP, -frame), *(imm(SW, r, SP, at) for r, at in saved))
        self.block(choose.randrange(3, 40), 0)
        saved = saved if len(saved) > 1 and choose.random() < 0.5 else saved[::-1]
        code.put(*(imm(LW, r, SP, at) for r, at in saved))
        if saved and (saved[-1][0] == RA or choose.random() < 0.5):
            code.put(0)
        code.put(RA << 21 | 8, imm(ADDIU, SP, SP, frame))
        self.costs[name] = self.cost + 3 * (len(code.words) - start)

    def any(self):
        return self.choose.choice(self.registers)

    def simple(self):
        """One instruction that may stand anywhere, also behind a branch."""
        choose, target, left, right = self.choose, self.any(), self.any(), self.any()
        if choose.random() < 0.08:
            return imm(LW, target, SP, choose.choice((16, 20)))
        return choose.choice((
            lambda: imm(ADDIU, target, left, choose.randrange(65536)),
            lambda: imm(ADDIU, target, 0, choose.randrange(65536)),
            lambda: imm(LUI, target, 0, choose.choice((0x8005, 0x8003, 0x1F80, choose.randrange(65536)))),
            lambda: imm(choose.choice((ANDI, ORI, XORI, SLTI, SLTIU)), target, left, choose.randrange(65536)),
            lambda: reg(choose.choice((0x21, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2A, 0x2B)), target, left, right),
            lambda: reg(choose.choice((0, 2, 3)), target, 0, left, choose.randrange(32)),
            lambda: reg(choose.choice((4, 6, 7)), target, left, right),
            lambda: reg(choose.choice((0x10, 0x12)), target, 0, 0),
            lambda: reg(ADDU, target, left, 0)))()

    def memory(self):
        choose, pointer = self.choose, self.choose.choice(FREE)
        way = choose.randrange(8)
        if way < 5:
            place = 0x1F800000 + choose.randrange(0, 0x300, 4) if way == 3 else DATA + choose.randrange(0, 0x7000, 4)
            if way == 4:
                place = place & 0x1FFFFFFF | choose.choice((0xA0000000, 0))
            high = place + 0x8000 & ~0xFFFF
            if choose.random() < 0.6:
                make, at = [imm(LUI, pointer, 0, high >> 16)], place - high
            else:
                make = constant(pointer, place) if choose.random() < 0.5 else [imm(LUI, pointer, 0, high >> 16), imm(ADDIU, pointer, pointer, place)]
                at = 4 * choose.randrange(16)
        elif way == 5:
            helper = V1 if pointer == AT else AT
            make = [imm(ANDI, pointer, self.any(), 0x1FFC), imm(LUI, helper, 0, DATA >> 16), reg(ADDU, pointer, pointer, helper)]
            at = 4 * choose.randrange(16)
        else:
            pointer, make, at = SP, [], choose.choice((16, 20))
        op = choose.choice((LW, LW, LW, LH, LHU, LB, LBU) if choose.random() < 0.55 else (SW, SW, SW, SH, SB))
        at += choose.randrange(0, 4, 2) if op in (LH, LHU, SH) else choose.randrange(4) if op in (LB, LBU, SB) else 0
        value = self.any()
        after = []
        if op < SB:                                     # the value is there one instruction later
            other = choose.choice([r for r in self.registers if r != value])
            after = [imm(LUI, other, 0, choose.randrange(65536))] if choose.random() < 0.25 else [0]
        self.code.put(*make, imm(op, value, pointer, at), *after)

    def call(self):
        choose, code, name = self.choose, self.code, self.choose.choice(self.others)
        self.calls += 1
        self.cost += self.costs[name]
        if choose.random() < 0.25:                      # the return address register holds a constant before
            code.put(imm(ADDIU, RA, 0, choose.randrange(1, 9)), *(self.simple() for _ in range(choose.randrange(2))))
            code.put(imm(ADDIU, self.any(), RA, choose.randrange(256)), *(self.simple() for _ in range(choose.randrange(2))))
        if name in self.elsewhere and choose.random() < 0.2:
            code.put(*constant(T0, self.elsewhere[name]), call_through(T0))
        else:
            code.jump(JAL, name)
        code.put(self.simple())

    def block(self, length, depth):
        choose, code = self.choose, self.code
        for _ in range(length):
            kind = choose.random()
            if kind < 0.55:
                code.put(self.simple())
            elif kind < 0.80:
                self.memory()
            elif kind < 0.88 and depth < 3:
                other, end = code.new(), code.new()
                code.branch(choose.choice((BEQ, BNE)), self.any(), choose.choice((0, self.any())), other)
                code.put(self.simple())
                self.block(choose.randrange(1, 8), depth + 1)
                if choose.random() < 0.4:
                    code.branch(BEQ, 0, 0, end) if choose.random() < 0.5 else code.jump(J, end)
                    code.put(self.simple())
                    code.label(other)
                    self.block(choose.randrange(1, 6), depth + 1)
                else:
                    code.label(other)
                code.label(end)
            elif kind < 0.92 and depth < 2 and self.kept:
                counter, again = choose.choice(self.kept), code.new()
                self.kept.remove(counter)
                self.registers.remove(counter)          # nobody else writes it
                code.put(imm(ADDIU, counter, 0, choose.randrange(2, 6)))
                code.label(again)
                self.block(choose.randrange(2, 10), depth + 2)
                code.put(imm(ADDIU, counter, counter, -1))
                code.branch(BNE, counter, 0, again)
                code.put(self.simple())
                self.kept.append(counter)
                self.registers.append(counter)
            elif kind < 0.97 and not self.leaf and depth < 2 and self.calls < 4 and self.cost < 4000:
                self.call()
            else:
                code.put(reg(choose.choice((0x18, 0x19)), 0, self.any(), self.any()), self.simple())


def program(seed):
    choose = random.Random(seed)
    names = [f"stays{n}" for n in range(choose.randrange(2, 8))]
    resident = Code(RESIDENT)
    for n in reversed(range(len(names))):
        Function(choose, resident, names[n], names[n + 1:n + 4], {})
    resident.finish({})
    stays = {name: resident.address(name) for name in names}

    parts, each = [], [f"new{n}" for n in range(choose.randrange(2, 7))]
    for _ in range(choose.randrange(2, 5)):             # each of them is copied to the same place
        part = Code(SLOT + (0 if choose.random() < 0.7 else 4 * choose.randrange(64)))
        for n in reversed(range(len(each))):
            Function(choose, part, each[n], each[n + 1:n + 4] + choose.sample(names, 1), stays)
        part.finish(stays)
        parts.append(([0] * ((part.base - SLOT) // 4) + part.words, [part.address(name) for name in each]))
    stored = [STORE]
    for words, _ in parts:
        stored.append(stored[-1] + 4 * len(words) + 64)

    main = Code(BASE)
    mirror = lambda address: address & 0x1FFFFFFF | choose.choice((0x80000000, 0x80000000, 0xA0000000, 0))
    main.put(*constant(SP, 0x801FFF00), *constant(S7, RESULT), *constant(S6, 0x811C9DC5), imm(ADDIU, S5, 0, choose.randrange(6, 20)))
    main.label("again")
    for _ in range(choose.randrange(4, 12)):
        which = choose.randrange(len(parts))
        words, entries = parts[which]
        copy = main.new()
        main.put(*constant(A0, stored[which]), *constant(A1, mirror(SLOT)), imm(ADDIU, A2, 0, len(words)))
        main.label(copy)
        main.put(imm(LW, V0, A0, 0), imm(ADDIU, A0, A0, 4), imm(ADDIU, A2, A2, -1), imm(SW, V0, A1, 0))
        main.branch(BNE, A2, 0, copy)
        main.put(imm(ADDIU, A1, A1, 4))
        if choose.random() < 0.4:                       # as games do: empty the instruction cache
            main.put(imm(ADDIU, T2, 0, 0xA0), imm(ADDIU, T1, 0, 0x44), call_through(T2), 0)
        for _ in range(choose.randrange(1, 6)):
            for argument in (A0, A1, A2, A3):
                main.put(*(constant(argument, choose.getrandbits(32)) if choose.random() < 0.5 else [imm(ADDIU, argument, S5, choose.randrange(64))]))
            main.put(*constant(V1, mirror(choose.choice(entries if choose.random() < 0.8 else list(stays.values())))), call_through(V1), 0)
            for result in (*choose.sample((V0, V1, A0, A3, T0, 13, 25), 3), SP):
                main.put(reg(XOR, S6, S6, result), reg(ADDU, S6, S6, result), reg(SLL, AT, 0, S6, 7), reg(XOR, S6, S6, AT))
    main.put(imm(SW, S6, S7, 8), imm(ADDIU, S5, S5, -1))
    main.branch(BNE, S5, 0, "again")
    main.put(0, *constant(A0, DATA), imm(ADDIU, A2, 0, DATA_WORDS))
    main.label("sum")
    main.put(imm(LW, V0, A0, 0), imm(ADDIU, A0, A0, 4), imm(ADDIU, A2, A2, -1), reg(XOR, S6, S6, V0))
    main.branch(BNE, A2, 0, "sum")
    main.put(reg(ADDU, S6, S6, V0), imm(SW, S6, S7, 4), imm(ADDIU, A0, 0, DONE), imm(SW, A0, S7, 0), 0x1000FFFF, 0)
    main.finish({})

    text = bytearray(stored[-1] - BASE)
    pieces = [(BASE, main.words, RESIDENT), (RESIDENT, resident.words, SLOT), (DATA, [choose.getrandbits(32) for _ in range(DATA_WORDS)], RESULT)]
    for at, words, end in pieces + [(at, words, end) for at, end, (words, _) in zip(stored, stored[1:], parts)]:
        assert at + 4 * len(words) <= end, f"seed {seed}: too long"
        text[at - BASE:at - BASE + 4 * len(words)] = struct.pack(f"<{len(words)}I", *words)
    text = bytes(text).ljust(-(-len(text) // 2048) * 2048, b"\0")
    head = b"PS-X EXE".ljust(16, b"\0") + struct.pack("<4I", BASE, 0, BASE, len(text))
    return (head.ljust(0x30, b"\0") + struct.pack("<I", 0x801FFFF0)).ljust(2048, b"\0") + text


def main():
    if sys.argv[1] == "--write":
        Path(sys.argv[3]).write_bytes(program(int(sys.argv[2])))
        return
    core, seeds, bench = str(Path(sys.argv[1]).resolve()), range(int(sys.argv[2]), int(sys.argv[3]) + 1), sys.argv[sys.argv.index("--") + 1:]
    ways = {"interpreted": ["drc=disabled", "icache_emulation=disabled"], "translated": ["drc_thread=disabled"],
            **{f"second thread, run {n}": ["drc_thread=enabled"] for n in (1, 2, 3)}}

    def one(seed):
        with tempfile.TemporaryDirectory() as folder:
            folder, results = Path(folder), {}
            (folder / "random.exe").write_bytes(program(seed))
            for way, options in ways.items():
                command = [*bench, "-d", str(folder), "-n", "300", "-r", str(folder / "memory")]
                for option in options:
                    command += ["-o", "pcsx_rearmed_" + option]
                try:
                    run = subprocess.run([*command, core, str(folder / "random.exe")], capture_output=True, timeout=300)
                    results[way] = struct.unpack_from("<3I", (folder / "memory").read_bytes(), RESULT & 0x1FFFFF) if run.returncode == 0 else "crashed"
                except subprocess.TimeoutExpired:
                    results[way] = "hung"
            return seed, results

    different = 0
    with ThreadPoolExecutor() as pool:
        for seed, results in pool.map(one, seeds):
            right = results["interpreted"]
            if right == "crashed" or right == "hung" or right[0] != DONE:
                raise SystemExit(f"program {seed} doesn't end in the interpreter")
            wrong = [way for way, result in results.items() if result != right]
            if wrong:
                different += 1
                print(f"program {seed} differs: {'; '.join(wrong)}")
    print(f"{len(seeds)} programs, {different} differ from the interpreter")
    sys.exit(different > 0)


main()
