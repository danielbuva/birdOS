# SPDX-License-Identifier: GPL-2.0-or-later
"""AArch64 linked code, including assembly entries and code copied at runtime."""

import itertools
import re
from bisect import bisect_right
from collections import Counter, defaultdict

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from elftools.elf.elffile import ELFFile
from graph import BRANCHES, UNKNOWN, Trace, source
from traffic import Traffic, us


class Linked:
    def __init__(self, stage, elf, binary, debug=None):
        self.stage = stage
        self.ins = {}
        self.owner = {}
        self.start = {}
        self.loc = {}
        self.sym = {}
        self.aliases = defaultdict(list)
        self.copy = (0, 0, 0)
        self.pointers = defaultdict(list)
        self.references = {}
        self.unresolved = set()
        self.direct = {}
        self.by_pc = {}
        with elf.open("rb") as f:
            obj = ELFFile(f)
            sec = obj.get_section_by_name(".text")
            self.base = sec["sh_addr"]
            self.end = self.base + sec.data_size
            idx = obj.get_section_index(".text")
            symbols = defaultdict(set)
            regions = []
            units = {}
            unit = UNKNOWN
            for sym in obj.get_section_by_name(".symtab").iter_symbols():
                pc, name = sym["st_value"], sym.name
                if sym["st_info"]["type"] == "STT_FILE":
                    unit = name
                if (
                    sym["st_info"]["bind"] == "STB_LOCAL"
                    and sym["st_info"]["type"] == "STT_FUNC"
                ):
                    units[pc] = unit
                if not name or name.startswith("$"):
                    if sym["st_shndx"] == idx and name[:2] in ("$x", "$d"):
                        regions.append((pc, name[1]))
                    continue
                self.sym[name] = pc
                if sym["st_shndx"] != idx or not self.base <= pc < self.end:
                    continue
                if (
                    sym["st_info"]["type"] == "STT_FUNC"
                    or name
                    in {
                        "_start",
                        "leave",
                        "fault",
                        "vectors",
                        "asm_print_hex_bits",
                        "report_unhandled_interrupt",
                    }
                    or (
                        stage == "bl31"
                        and 0x40008800 <= pc < 0x40009000
                        and sym["st_info"]["bind"] == "STB_GLOBAL"
                        and name != "runtime_exceptions"
                    )
                ):
                    symbols[pc].add(name)
        self.entry = self.base
        names = Counter(s for group in symbols.values() for s in group)
        locations = source(debug or elf, sorted(symbols))
        for pc, group in sorted(symbols.items()):
            primary = min(group)
            name = primary
            if name == "bl31_entrypoint":
                name = "entry"
            key = stage + ":" + name
            loc = locations[pc].removeprefix("/tmp/atf/").removeprefix("/repo/")
            if names[primary] > 1:
                key += "@" + units.get(pc, loc.rsplit(":", 1)[0])
            if key in self.start:
                raise ValueError(f"duplicate linked function {key}")
            self.start[key] = pc
            self.loc[key] = loc
            self.by_pc[pc] = key
            self.aliases[pc] = sorted(stage + ":" + s for s in group if s != name)
        decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        decoder.skipdata = True
        starts = sorted(symbols)
        for (lo, mode), (hi, _) in itertools.pairwise(
            sorted(regions) + [(self.end, "end")]
        ):
            if mode != "x":
                continue
            for pc, _, op, args in decoder.disasm_lite(
                binary[lo - self.base : hi - self.base], lo
            ):
                self.ins[pc] = (op, args)
                self.owner[pc] = self.by_pc[starts[bisect_right(starts, pc) - 1]]
        assert all(x in self.ins for x in self.by_pc), set(self.by_pc) - set(self.ins)
        self.index = {key: i + 1 for i, key in enumerate(sorted(self.start))}
        for pc in range((self.end + 7) & ~7, self.base + len(binary) - 7, 8):
            off = pc - self.base
            dest = int.from_bytes(binary[off : off + 8], "little")
            if dest in self.by_pc:
                self.pointers[self.by_pc[dest]].append(pc)
        for pc, (op, args) in self.ins.items():
            if op in BRANCHES or op.startswith("b."):
                dest = int(args.split("#")[-1], 0)
                if dest not in self.owner:
                    raise ValueError(f"unbound jump {pc:#x} to {dest:#x}")
                if op == "bl" or self.owner[pc] != self.owner[dest]:
                    self.direct[pc] = (dest, "call" if op == "bl" else "tail")
            elif op in ("br", "blr"):
                self.unresolved.add(pc)
            elif op in ("adr", "adrp"):
                self.reference(pc, op, args)
        if stage == "bird-boot":
            self.relocate(
                0x4BFF0000, self.sym["leave"], self.sym["leave_end"] - self.sym["leave"]
            )

    def reference(self, pc, op, args):
        match = re.fullmatch(r"(x\d+), #(0x[0-9a-f]+)", args)
        if not match:
            return
        reg, dest = match[1], int(match[2], 16)
        if op == "adr" and dest in self.by_pc:
            self.references[pc] = self.by_pc[dest]
        if op != "adrp":
            return
        for at in range(pc + 4, pc + 36, 4):
            if self.owner.get(at) != self.owner[pc]:
                break
            name, operands = self.ins[at]
            parts = operands.split(", ")
            if (
                name == "add"
                and len(parts) == 3
                and parts[1] == reg
                and parts[2].startswith("#")
            ):
                target = dest + int(parts[2][1:], 0)
                if target in self.by_pc:
                    self.references[at] = self.by_pc[target]
            if parts[0] == reg or name in ("ret", "bl", "blr", "br", "b"):
                break

    def relocate(self, alias, copy, size):
        self.copy = (alias, copy, size)
        for pc in range(copy, copy + size, 4):
            if pc in self.unresolved:
                self.unresolved.discard(pc)
                self.unresolved.add(alias + pc - copy)
            self.ins[alias + pc - copy] = self.ins[pc]
            self.owner[alias + pc - copy] = self.owner[pc]
        self.start[self.owner[copy]] = alias

    def boundary(self, name, pc=None):
        self.start[name] = pc
        self.loc[name] = UNKNOWN
        if pc:
            self.owner[pc] = name


class Calls(Trace):
    """Rebuild exact stacks from instruction and data counts at each transfer."""

    def __init__(self, board, first, last):
        self.text = text = board.text
        self.events = []
        self.positions = []
        self.branches = Counter()
        self.own = Counter()
        self.inclusive = Counter()
        self.called = Counter()
        self.wait = Counter()
        self.hits = Counter(board.tape.histogram)
        self.stack = []
        self.skip = set()
        root, site, initial, pc = first
        text.root = root
        text.boundary(root)
        text.boundary(last[1], board.destination or None)
        self.enter(root, site, initial, text.owner[pc], pc, 0, None)
        n = 0
        for idx, (pc, dest, at, *_) in enumerate(board.tape.records):
            fn = text.owner[pc]
            assert self.stack[-1][0] == fn, (hex(pc), fn, self.stack[-1])
            self.own[fn] += at - n
            self.stack[-1][3][5] += at - n
            n = at
            op = text.ins[pc][0]
            if idx + 1 == len(board.tape.records):
                typ, to = last
                text.unresolved.discard(pc)
                self.enter(fn, pc, typ, to, dest, at, None)
                break
            to = text.owner[dest]
            if op == "ret":
                self.leave(fn, pc, to, dest, at)
                continue
            if pc in text.direct:
                target, typ = text.direct[pc]
                assert target == dest, (hex(pc), hex(dest), hex(target))
            elif op in ("br", "blr"):
                text.unresolved.discard(pc)
                if fn == to and op == "br" and dest != text.start[to]:
                    self.branches[pc, dest] += 1
                    self.skip.add(idx)
                    continue
                typ = "indirect" if op == "blr" else "indirect-tail"
            elif dest == pc + 4:
                typ = "tail"
            else:
                raise ValueError(f"unclassified {pc:#x} {op} to {dest:#x}")
            ret = pc + 4 if typ in ("call", "indirect") else None
            self.enter(fn, pc, typ, to, dest, at, ret, board.delays.get(at + 1, 0))
        for frame in self.stack:
            self.finish(frame, n, "handoff to " + last[1])
        assert sum(self.own.values()) == board.tape.count
        cross = Counter()
        for pc, count in self.hits.items():
            assert text.ins[pc][0] != ".byte", hex(pc)
            cross[text.owner[pc]] += count
        assert cross == self.own, (cross - self.own, self.own - cross)
        self.traffic = Traffic(self, self.snapshots(board))
        assert sum(self.wait.values()) == sum(board.delays.values()) + us(
            sum(x[-1] for x in board.inline)
        )

    def snapshots(self, board):
        yield (0,) * 8
        requests = iter(board.requests)
        inline = iter(board.inline)
        req = next(requests, None)
        delay = next(inline, None)
        card = ns = 0
        for i, r in enumerate(board.tape.records):
            if i in self.skip:
                continue
            while req and req[0] <= r[2]:
                card += req[-1] * 512
                req = next(requests, None)
            while delay and delay[0] <= r[2]:
                ns += delay[-1]
                delay = next(inline, None)
            yield (*r[3:], card, ns)
        assert req is delay is None
