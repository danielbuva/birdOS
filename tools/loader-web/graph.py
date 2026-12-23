# SPDX-License-Identifier: GPL-2.0-or-later
"""Decode the linked text once. Resolve register branches only from the next PC."""

import itertools
import os
import re
import shutil
import subprocess
from bisect import bisect_right
from collections import Counter, defaultdict
from functools import lru_cache

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from elftools.elf.elffile import ELFFile
from replay import BASE
from spl_card import ATF

ROM, HEADER, A32, BL31 = "rom:entry", "spl:header", "spl:switch32", "bl31:entry"
ASSEMBLY = {
    "_start",
    "reset",
    "save_boot_params",
    "save_boot_params_ret",
    "apply_core_errata",
    "lowlevel_init",
    "smp_kick_all_cpus",
    "c_runtime_cpu_setup",
    "_main",
    "back_in_32",
}
BRANCHES = {"b", "bl", "cbz", "cbnz", "tbnz", "tbz"}
UNKNOWN = "unknown"


def source(elf, addresses):
    prefix = os.getenv(
        "CROSS_COMPILE",
        "llvm-" if shutil.which("llvm-addr2line") else "aarch64-linux-gnu-",
    )
    lines = subprocess.check_output(
        [prefix + "addr2line", "-e", elf, *map(hex, addresses)], text=True
    )
    result = {}
    for pc, line in zip(addresses, lines.splitlines(), strict=True):
        loc = re.sub(r"^.*?/u-boot-[0-9.]+/", "", line).split(" (discriminator")[0]
        result[pc] = (
            UNKNOWN if "?" in loc or loc.endswith(":0") else os.path.normpath(loc)
        )
    return result


class Text:
    def __init__(self, elf, pkg):
        self.start = {HEADER: BASE, A32: BASE + 96, ROM: None, BL31: ATF}
        self.loc = {x: UNKNOWN for x in self.start}
        self.ins = {}
        symbols, regions = {}, []
        self.aliases = defaultdict(list)
        sizes = {}
        with elf.open("rb") as f:
            obj = ELFFile(f)
            section = obj.get_section_by_name(".text")
            end = section["sh_addr"] + section.data_size
            idx = obj.get_section_index(".text")
            for sym in obj.get_section_by_name(".symtab").iter_symbols():
                if sym["st_shndx"] != idx:
                    continue
                pc, name = sym["st_value"], sym.name
                if name.startswith(("$x", "$d")):
                    regions.append((pc, name[1]))
                if sym["st_info"]["type"] == "STT_FUNC" or name in ASSEMBLY:
                    if pc in symbols:
                        if sizes[pc] != sym["st_size"]:
                            raise ValueError(
                                f"overlapping symbols {name}, {symbols[pc]}"
                            )
                        name, alias = sorted((name, symbols[pc]), reverse=True)
                        self.aliases[pc].append("spl:" + alias)
                    sizes[pc] = sym["st_size"]
                    symbols[pc] = name
        loc = source(elf, sorted(symbols))
        names = Counter(symbols.values())
        self.by_pc = {}
        for addr, name in sorted(symbols.items()):
            key = "spl:" + name
            if names[name] > 1:
                key += "@" + loc[addr].rsplit(":", 1)[0]
            if key in self.start:
                raise ValueError(f"ambiguous symbol {key}")
            self.by_pc[addr] = key
            self.start[key], self.loc[key] = addr, loc[addr]
        self.loc[A32] = self.loc["spl:_start"]
        self.owner = {}
        decode = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        bounds = sorted(regions) + [(end, "end")]
        starts = sorted(symbols)
        for (lo, mode), (hi, _) in itertools.pairwise(bounds):
            if mode == "d":
                continue
            raw = pkg.spl[lo - BASE : hi - BASE]
            for pc, _, op, args in decode.disasm_lite(raw, lo):
                self.owner[pc] = self.by_pc[starts[bisect_right(starts, pc) - 1]]
                self.ins[pc] = op, args
            if hi > lo and hi - 4 not in self.ins:
                raise ValueError(f"undecoded text near {lo:#x}")
        self.owner[ATF] = BL31
        # The same bytes are a branch in A32 and a register test in A64.
        assert self.ins[BASE + 96][0] == "tst"
        if "spl:back_in_32" in self.start:
            pos = self.start["spl:back_in_32"] - BASE + 52
            assert pkg.spl[pos : pos + 4] == bytes.fromhex("1eff2fe1")
        # Address formation is a reference, not evidence of a call.
        self.references = {}
        for pc, (op, args) in self.ins.items():
            match = re.fullmatch(r"(x[0-9]+), #(0x[0-9a-f]+)", args)
            if op != "adrp" or not match:
                continue
            register, page = match.groups()
            for delta in (4, 8, 12, 16):
                addr = pc + delta
                next_op, operands = self.ins.get(addr, ("", ""))
                if self.owner.get(addr) != self.owner[pc]:
                    break
                part = operands.split(", ")
                if (
                    next_op == "add"
                    and len(part) == 3
                    and part[1] == register
                    and part[2].startswith("#")
                ):
                    target = int(page, 16) + int(part[2][1:], 0)
                    if target in self.by_pc:
                        self.references[addr] = self.by_pc[target]
                if part[0] == register or next_op in ("bl", "b", "blr", "ret"):
                    break
        self.direct = {}
        self.unresolved = set()
        self.pointers = defaultdict(list)
        for addr in range((end + 7) & ~7, BASE + pkg.used - 7, 8):
            dest = int.from_bytes(pkg.spl[addr - BASE : addr - BASE + 8], "little")
            if dest in self.by_pc:
                self.pointers[self.by_pc[dest]].append(addr)
        for pc, (op, args) in self.ins.items():
            if op in BRANCHES or op.startswith("b."):
                target = int(args.split("#")[-1], 0)
                if op == "bl" or self.owner[pc] != self.owner[target]:
                    kind = "call" if op == "bl" else "tail"
                    if self.owner[pc] in (
                        "spl:_start",
                        "spl:reset",
                        "spl:save_boot_params",
                    ):
                        kind = "jump"
                    self.direct[pc] = (target, kind)
            elif op in ("br", "blr"):
                self.unresolved.add(pc)
            elif op in ("smc", "svc", "hvc", "eret"):
                raise ValueError(f"new exception boundary {op} at {pc:#x}")


@lru_cache(maxsize=16384)
def key(caller, pc, typ, callee, target):
    return (
        caller,
        hex(pc) if pc else UNKNOWN,
        typ,
        callee,
        hex(target) if target else UNKNOWN,
    )


class Trace:
    def __init__(self, text, rec):
        self.text = text
        self.events = []
        self.positions = []
        self.own = Counter()
        self.inclusive = Counter()
        self.called = Counter()
        self.wait = Counter()
        self.hits = Counter(rec.pcs)
        self.stack = []
        self.enter(ROM, None, "entry", HEADER, BASE, 0, None)
        self.enter(HEADER, BASE, "jump", A32, BASE + 96, 1, None)
        assert rec.pcs[:2].tolist() == [BASE, BASE + 96]
        self.own[HEADER] = self.events[0][5] = 1
        switch = rec.pcs.index(BASE + 96, 2)
        self.own[A32] = self.events[1][5] = switch - 1
        self.enter(
            A32, rec.pcs[switch - 1], "reset", "spl:_start", BASE + 96, switch, None
        )
        for i in range(switch, len(rec.pcs)):
            pc = rec.pcs[i]
            dest = rec.pcs[i + 1] if i + 1 < len(rec.pcs) else ATF
            fn, to = text.owner[pc], text.owner[dest]
            assert fn == self.stack[-1][0], (hex(pc), fn, self.stack[-1])
            self.own[fn] += 1
            self.stack[-1][3][5] += 1
            op, _args = text.ins[pc]
            if op == "ret":
                self.leave(fn, pc, to, dest, i + 1)
            elif op in ("bl", "blr") or fn != to:
                if pc in text.direct:
                    target, typ = text.direct[pc]
                    assert target == dest
                elif op in ("br", "blr"):
                    typ = "indirect" if op == "blr" else "indirect-tail"
                    text.unresolved.discard(pc)
                else:
                    raise ValueError(f"unknown transfer {pc:#x} -> {dest:#x}")
                if dest == ATF:
                    assert op in ("br", "blr") and fn == "spl:jump_to_image"
                    typ = "handoff"
                assert dest == text.start[to], (hex(pc), to, hex(dest))
                delay = rec.args.get(i + 2, 0)
                assert bool(delay) == (to == "spl:udelay")
                self.wait[fn] += delay
                ret = pc + 4 if typ in ("call", "indirect") else None
                self.enter(fn, pc, typ, to, dest, i + 1, ret, delay)
        assert self.stack[-1][0] == BL31
        for frame in self.stack:
            self.finish(frame, len(rec.pcs), "handoff to bl31:entry")
        assert sum(self.own.values()) == len(rec.pcs)
        assert sum(self.wait.values()) == sum(rec.args.values())

    def enter(self, fn, site, typ, to, dest, now, ret, delay=0):
        row = [key(fn, site, typ, to, dest), len(self.stack) + 1, delay, 0, "", 0]
        self.called[to] += 1
        self.stack.append((to, now, ret, row))
        self.events.append(row)
        self.positions.append(now)

    def finish(self, frame, now, outcome):
        fn, start, _, row = frame
        self.inclusive[fn] += now - start
        row[3:5] = now - start, outcome

    def leave(self, fn, pc, to, dest, now):
        self.positions.append(now)
        self.events.append(
            [key(fn, pc, "return", to, dest), len(self.stack), 0, 0, "", 0]
        )
        while True:
            frame = self.stack.pop()
            self.finish(
                frame, now, "returns" if frame[2] else "returns via inherited link"
            )
            if frame[2]:
                assert frame[2] == dest and self.stack[-1][0] == to, (
                    hex(pc),
                    frame,
                    hex(dest),
                )
                break

    def fold(self):
        # Greedy, non-nested runs. Equality includes per-invocation cost and wait.
        i = 0
        rows = self.events
        while i < len(rows):
            span = repeat = 1
            for n in range(1, min(256, (len(rows) - i) // 2) + 1):
                if rows[i] != rows[i + n]:
                    continue
                block = rows[i : i + n]
                count = 1
                while rows[i + count * n : i + (count + 1) * n] == block:
                    count += 1
                if (count - 1) * n > (repeat - 1) * span:
                    span, repeat = n, count
            for j in range(span):
                edge, depth, delay, inclusive, outcome, own = rows[i + j]
                yield [
                    i + j + 1,
                    depth,
                    *edge,
                    delay,
                    inclusive,
                    own,
                    outcome,
                    repeat if not j else 1,
                    span if not j else 1,
                ]
            i += span * repeat


def condition(text, k, ran):
    caller, site, kind, callee, _target = k
    if hasattr(text, "condition"):
        label = text.condition(k, ran)
        if label:
            return label
    if kind == "entry":
        return "ROM selects the card image (internal caller unknown)"
    if kind == "reset":
        return "warm reset to the vector in 64-bit mode"
    if kind == "handoff":
        return "image entry loaded into the branch register"
    if kind == "return":
        return "return to saved link address"
    if kind == "jump":
        return "eGON branch" if caller == HEADER else "unconditional startup branch"
    if callee == "spl:udelay":
        return "delay argument in x0"
    if callee == "spl:panic":
        return "fatal error path"
    if callee == "spl:h616_lpddr3_set_timing_params":
        return "LPDDR3 timing selection"
    if callee == "spl:return_to_fel":
        return "ROM recovery loader selected"
    if callee == "spl:spl_mmc_load_image":
        return "card boot device selected"
    if caller == "spl:preloader_console_init" and callee == "spl:puts":
        return "normal SPL banner"
    if kind.startswith("indirect"):
        return (
            (
                "observed target during " + text.scenario
                if hasattr(text, "scenario")
                else "register target observed on the modeled boot"
            )
            if ran
            else "unknown register target if site reached"
        )
    pc = int(site, 16)
    # Give a checkable local precondition, without claiming it is sufficient.
    for addr in range(pc, pc - 68, -4):
        if text.owner.get(addr) != caller:
            break
        op, operands = text.ins[addr]
        if op in ("cbnz", "cbz", "tbz", "tbnz") or op.startswith("b."):
            direction = (
                "taken" if addr == pc else "falls through on straight-line approach"
            )
            return f"{addr:#x} {op} {operands} {direction}"
        if op in ("ret", "br") or (addr != pc and op == "b"):
            break
    return getattr(text, "scenario", "modeled boot") if ran else UNKNOWN


def links(trace):
    text = trace.text
    stats = {}
    own = Counter()
    for n, (k, depth, delay, cost, outcome, local) in enumerate(trace.events, 1):
        own[k] += local
        if k not in stats:
            stats[k] = [0, n, "recorded", condition(text, k, True), 0, 0, set()]
        row = stats[k]
        row[0] += 1
        row[4] += cost
        row[5] += delay
        if outcome:
            row[6].add(outcome)
    for pc, (target, typ) in text.direct.items():
        k = key(text.owner[pc], pc, typ, text.owner[target], target)
        if k not in stats:
            stats[k] = [0, "", "static", condition(text, k, False), 0, 0, set()]
    for pc in text.unresolved:
        typ = "indirect" if text.ins[pc][0] == "blr" else "indirect-tail"
        k = key(text.owner[pc], pc, typ, UNKNOWN, None)
        stats[k] = [0, "", "static", condition(text, k, False), 0, 0, set()]
    if "spl:back_in_32" in text.start:
        site = next(
            pc
            for pc, (op, _) in text.ins.items()
            if op == "wfi" and text.owner[pc] == "spl:return_to_fel"
        )
        k = key(
            "spl:return_to_fel",
            site,
            "reset",
            "spl:back_in_32",
            text.start["spl:back_in_32"],
        )
        stats[k] = [0, "", "inferred", "32-bit restart for ROM recovery", 0, 0, set()]
        k = key("spl:back_in_32", text.start["spl:back_in_32"] + 52, "jump", ROM, None)
        stats[k] = [
            0,
            "",
            "inferred",
            "saved ROM link register, address unknown",
            0,
            0,
            set(),
        ]
    for k, v in sorted(stats.items()):
        yield [*k, *v[:-1], own[k], ", ".join(sorted(v[-1])) or "none"]


# Compact context for alternative paths seen in the linked guards and tables.
# A reference is never promoted to an observed call.
TRIGGERS = {
    "spl_board_load_image": "board loader selected for ROM recovery",
    "mmc_berase": "block erase callback requested, stub returns zero",
    "mmc_bwrite": "block write callback requested, stub returns zero",
    "mmc_cyclic_cd_poll": "registered card-detect callback becomes due",
    "mmc_deinit": "card absent when the registered callback checks presence",
    "mmc_get_dev": "block driver device lookup requested",
    "mmc_send_ext_csd": "read extended MMC card registers",
    "mmc_set_card_speed": "MMC speed switch requested",
    "mmc_switch": "MMC configuration change",
    "mmc_switch_part": "different hardware partition selected",
    "mmc_send_op_cond_iter": "MMC identification rather than successful SD identification",
    "twsi_i2c_probe": "adapter probe operation selected",
    "twsi_i2c_set_bus_speed": "adapter speed change requested",
    "__twsi_i2c_reinit": "two-wire controller reports bus error",
    "eserial1_getc": "serial input callback requested",
    "eserial1_tstc": "serial input availability callback requested",
    "eserial1_putc": "single character serial callback requested",
    "eserial1_setbrg": "serial baud rate callback requested",
    "_serial_setbrg": "serial bit rate changed",
    "ns16550_reinit": "serial bit rate changed",
    "ns16550_tstc": "test for pending input",
    "ns16550_getc": "read requested from serial input",
    "putc_normal": "formatter emits a character through its callback",
    "putc": "output a formatted character",
    "serial_putc": "character routed to serial console",
    "fputs": "console device output selected",
    "vprintf": "formatted diagnostic with argument list",
    "_vprintf": "formatter invoked for a message",
    "printf": "formatted diagnostic requested",
    "panic_finish": "fatal path after diagnostic",
    "do_reset": "fatal path requests reset",
    "disable_interrupts": "reset requested",
    "reset_cpu": "reset requested",
    "reset_misc": "reset requested",
    "flush": "flush after panic output",
    "spl_parse_image_header": "alternative to the simple FIT load",
    "spl_parse_board_header": "check for a board-specific header",
    "spl_set_header_raw_uboot": "raw image header fallback",
    "spl_get_image_pos": "raw image header needs a position",
    "spl_get_image_size": "raw image header needs a size",
    "fit_image_get_emb_data": "data embedded in the tree",
    "spl_mmc_emmc_boot_partition": "embedded card boot partition path",
    "default_spl_mmc_emmc_boot_partition": "default embedded card partition requested",
    "fdt_get_alias_namelen": "tree path starts with an alias",
    "fdt_next_subnode": "continue the configuration search",
    "cpu_mmc_init": "board card initialization returns a negative value",
    "pmic_bus_clrbits": "regulator disable path",
}


def reachability(text, rows):
    from query import FORWARD

    # Keep address-taken functions as possible roots, never invent a caller.
    roots = {getattr(text, "root", ROM): "entry"}
    roots.update(getattr(text, "extra_roots", {}))
    for x, addr in sorted(text.pointers.items()):
        roots[x] = (
            "linked pointer at " + ", ".join(map(hex, addr)) + ", dispatch unknown"
        )
    for pc, fn in text.references.items():
        roots.setdefault(
            fn, f"{text.owner[pc]} forms address at {pc:#x}, dispatch unknown"
        )
    changed = True
    while changed:
        changed = False
        for caller, site, typ, dest, addr, count, first, evidence, why, *_ in rows:
            if (
                caller in roots
                and dest not in roots
                and dest != UNKNOWN
                and typ in FORWARD
            ):
                roots[dest] = f"{caller} at {site}: {why}"
                changed = True
    for fn, reason in roots.items():
        trigger = (
            TRIGGERS.get(fn.split(":")[1].split(".")[0])
            if fn.startswith("spl:")
            else getattr(text, "triggers", {}).get(fn)
        )
        if trigger:
            roots[fn] = trigger + " (" + reason.removesuffix(": unknown") + ")"
    return roots
