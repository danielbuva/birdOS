#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only audit of version A's linked ARM64 patch destinations and data readers.

Checks the linked records, not merely the order.py input object classification.
Late edits must go through the publication path. An empty, missing or malformed table fails.
Nothing may be patched in bird_fixed either: Linux unpacks the late code with what stands there.
And nothing that a core runs while it brings in missing code may be late, however many calls away.
Nor what Linux's lists call before bird_late_begin(): drivers' start code may be late only when it runs after that.
"""
import argparse
import bisect
import re
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile


def overlap(target, size, low, high):
    return target < high and low < target + size


WIDTHS = {"alternatives": 12, "switches": 16, "ptr": 4, "shift": 4}


def sites(data, address, kind):
    """Yield target address and exact number of bytes modified at each site."""
    width = WIDTHS[kind]
    if not data or len(data) % width:
        raise ValueError(f"{kind}: empty or malformed records ({len(data)} bytes)")
    for off in range(0, len(data), width):
        target = address + off + struct.unpack_from("<i", data, off)[0]
        if kind == "alternatives":
            original, replacement = data[off + 10:off + 12]
            if replacement and replacement != original:
                raise ValueError("unequal nonempty alternative lengths")
            # A zero-length original still reaches the cache clean loop;
            # conservatively require its address to be present.
            size = max(4, original)
        else:
            size = 16 if kind == "ptr" else 4
        if not size or size % 4 or target % 4:
            raise ValueError(f"{kind}: invalid patch span at {target:#x} ({size} bytes)")
        yield target, size


def called(data, address):
    """The functions in one of Linux's lists of start calls."""
    if not data or len(data) % 4:
        raise ValueError(f"empty or malformed start calls ({len(data)} bytes)")
    return [address + off + struct.unpack_from("<i", data, off)[0] for off in range(0, len(data), 4)]


# Where a core in missing code begins (bird-late.c, sunxi-mmc.c), and what it only calls before a restart.
URGENT = ("bird_late_miss", "bird_late_serve", "bird_late_has", "bird_late_part", "bird_late_read", "bird_late_restart", "bird_card_read", "bird_card_ready",
          "bird_late_ask", "bird_late_taken", "sunxi_mmc_take")
# And how bird_late_take() waits before it has the flag.
REPORTS = re.compile(r"usleep_range\w*|_*printk|v?panic|__warn\w*|warn_\w*|__stack_chk_fail|bird_probe_\w+")


def branches(code, address):
    """Where the direct calls and jumps in this code lead."""
    for off in range(0, len(code) - 3, 4):
        word, = struct.unpack_from("<I", code, off)
        if word >> 26 & 0x1f == 5:                                              # b, bl
            shift, bits = 0, 26
        elif word >> 24 == 0x54 or word >> 25 & 0x3f == 0x1a:                   # b.cond, cbz, cbnz
            shift, bits = 5, 19
        elif word >> 25 & 0x3f == 0x1b:                                         # tbz, tbnz
            shift, bits = 5, 14
        else:
            continue
        far = word >> shift & (1 << bits) - 1
        yield address + off + 4 * (far - (far >> bits - 1 << bits))


def available_to_driver(start, code, driver, high):
    """The rescan, drain and request for shutdown must work with a silent card."""
    return not overlap(start, len(code), driver, high) and not any(
        driver <= target < high for target in branches(code, start))


def check_count(start, code, low, blocks, driver):
    """Entering can fault. Once the writer owns the RTC word it must not fault for more code."""
    end = start + len(code)
    block = 128 << 10  # as in bird-late.c
    if (not code or (start | end) & 3 or
            not (end <= low or blocks <= start < end <= driver and start // block == (end - 1) // block)):
        raise ValueError("the RTC count writer must be in front or within one of the driver's blocks")
    if (any(not start <= target < end for target in branches(code, start)) or
            any(word & 0xfffffc1f in (0xd61f0000, 0xd63f0000) for word, in struct.iter_unpack("<I", code))):
        raise ValueError("the RTC count writer must not call out")


def reached(starts, functions, read):
    """All functions that these run, through direct calls. functions: sorted (address, name), read: the bytes from, to."""
    places = [at for at, _ in functions]
    todo, seen = [bisect.bisect_right(places, at) - 1 for at in starts], set()
    while todo:
        i = todo.pop()
        if i in seen or i < 0 or i + 1 == len(places):
            continue
        seen.add(i)
        if not REPORTS.fullmatch(functions[i][1]):
            todo += {bisect.bisect_right(places, at) - 1 for at in branches(read(places[i], places[i + 1]), places[i])} - seen
    return {functions[i] for i in seen}


WRITERS = {"alternatives": "__apply_alternatives", "switches": "arch_jump_label_transform_queue",
           "ptr": "__runtime_fixup_ptr", "shift": "__runtime_fixup_shift"}


def check_source(record, address, low, high):
    """Even a patch in front can have a replacement or callback that would fault."""
    _, delta, _, _, length = struct.unpack("<iiHBB", record)
    source = address + 4 + delta
    if overlap(source, max(4, length), low, high):
        raise ValueError(f"late alternative source at {source:#x}")


def check_edit(kind, target, size, record, address, bounds, nop, functions, edited, room):
    """One slot for every word, even if every key changes. No two writers may share one."""
    low, high = bounds
    if not low <= target < target + size <= high:
        raise ValueError(f"{kind}: patch crosses the late boundary")
    if kind == "alternatives":
        _, delta, cap, original, replacement = struct.unpack("<iiHBB", record)
        if cap & 0x8000:
            valid = replacement == 0 and address + 4 + delta == nop
        else:
            valid = replacement == original
        if not valid or original not in (4, 8):
            raise ValueError("late alternative needs one or two replacement words or the NOP callback")
    for word in range(target, target + size, 4):
        # A partial write would keep bits of the recorder's breakpoint.
        if kind in ("ptr", "shift") and word in functions:
            raise ValueError(f"runtime constant overlaps a recording breakpoint at {word:#x}")
        if word in edited:
            raise ValueError(f"two edits at {word:#x}")
        edited.add(word)
    if len(edited) > room:
        raise ValueError(f"too many late edits for {room} slots")


def check_writers(kinds, calls):
    for kind in kinds:
        writer = WRITERS[kind]
        # Our GCC emits separate calls for jump and NOP, and for the two
        # alternative words. Recheck both paths if a compiler folds them.
        expected = 2 if kind in ("switches", "alternatives") else 1
        if calls(writer, "bird_late_patch") < expected:
            raise ValueError(f"{writer} lacks a late patch path (expected {expected} calls)")
    if kinds and not calls("bird_late_patch", "aarch64_insn_patch_text_nosync"):
        raise ValueError("no fixmap write for published code")
    if kinds and not calls("bring", "apply_edits"):
        raise ValueError("block publication lacks pending edits")


def check_tables(late, objects, references, cold=()):
    """Follow each moved table back through writable objects to its readers.
    Ranges are half open. A writable object is never itself late.
    """
    intervals = sorted(late + objects + list(cold))
    code = {a for a, b in cold}
    starts = [a for a, b in intervals]
    writable = {a for a, b in objects}

    def containing(address):
        i = bisect.bisect_right(starts, address) - 1
        if i >= 0 and address < intervals[i][1]:
            return starts[i]
        return None

    readers = {}
    for source, target in references:
        at = containing(target)
        if at in code and source is not None:
            raise ValueError(f"front at {source:#x} names cold code at {at:#x}")
        if at is not None:
            readers.setdefault(at, set()).add(source)

    todo = [a for a, b in late]
    seen = set()
    owners = {}
    while todo:
        at = todo.pop()
        if at in seen:
            continue
        seen.add(at)
        if at in writable and at not in readers:
            raise ValueError(f"no reader of writable object at {at:#x}")
        for source in readers.get(at, ()):
            if source is None:  # a reference from late code or data
                continue
            obj = containing(source)
            if obj not in writable:
                raise ValueError(f"front at {source:#x} names late data through {at:#x}")
            todo.append(obj)
            if at in writable:
                owners.setdefault(obj, set()).add(at)
    # A circle of writable pointers alone says nothing about first use.
    todo = [at for at in seen & writable if None in readers[at]]
    unknown = seen & writable
    while todo:
        obj = todo.pop()
        if obj in unknown:
            unknown.remove(obj)
            todo.extend(owners.get(obj, ()))
    if unknown:
        raise ValueError(f"no late user of writable object at {min(unknown):#x}")


def linked_ranges(text, low, blocks, high):
    """The middle part is missing at entry too. Check both sides of its page boundary."""
    late, objects, cold = [], [], []
    for name, address, size in re.findall(
            r"^ (\.bird_late\.[m012]\.\d+\.(?:ro|cold)|\.data\.[A-Za-z_][\w.]*)\s+(0x[\da-f]+)\s+(0x[\da-f]+) ", text, re.M):
        at, length = int(address, 16), int(size, 16)
        if not length or not at:  # discarded input
            continue
        if name.startswith(".bird_late."):
            start, end = (low, blocks) if name.startswith(".bird_late.m.") else (blocks, high)
            if not start <= at < at + length <= end:
                raise ValueError(f"misplaced late data: {name}")
            if name.endswith(".cold"):
                cold.append((at, at + length))
            else:
                late.append((at, at + length))
        else:
            objects.append((at, at + length))
    return late, objects, cold


def audit_data(path, elf, low, blocks, high, parameters):
    """Use the final addresses. Neither the link map nor RELA is in the Image."""
    late, objects, cold = linked_ranges(path.with_name("vmlinux.map").read_text(), low, blocks, high)
    if not late or not objects or elf.get_section_by_name(".rela.text") is None:
        raise ValueError("missing linked data ranges or relocations")

    def references():
        # The parameter tables also have literal pointers. Check the values
        # Linux reads, even if the relocation record still looks innocent.
        yield from parameters
        sections = list(elf.iter_sections())
        symbols = [s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()]
        for table in sections:
            if table["sh_type"] != "SHT_RELA" or not sections[table["sh_info"]]["sh_flags"] & 2:
                continue
            for source, info, delta in struct.iter_unpack("<QQq", table.data()):
                yield None if low <= source < high else source, symbols[info >> 32] + delta

    check_tables(late, objects, references(), cold)
    print(f"cold code: {len(cold)} sections, no front callers or pointers")
    print(f"late data: {len(late)} sections, no front readers")


def audit(path):
    with path.open("rb") as f:
        elf = ELFFile(f)
        if elf["e_machine"] != "EM_AARCH64" or not elf.little_endian or elf.elfclass != 64:
            raise ValueError("expected little-endian ELF64 AArch64")
        symtab = elf.get_section_by_name(".symtab")
        if symtab is None:
            raise ValueError("missing symbols")
        syms = {s.name: s["st_value"] for s in symtab.iter_symbols()}
        low, high = syms["bird_late"], syms["bird_late_end"]
        if low >= high or (low | high) & 4095:
            raise ValueError("late range must be nonempty and page-aligned")
        blocks = syms.get("bird_middle_end", low)       # in front of them is what the loader's second core unpacks
        if not low <= blocks < high or blocks & 4095:
            raise ValueError("the middle part must end on a page of the late range")
        fixed, fixed_end = syms["bird_fixed"], syms["bird_fixed_end"]
        if fixed >= fixed_end or (fixed | fixed_end) & 3 or overlap(fixed, fixed_end - fixed, low, high):
            raise ValueError("the fixed range must be nonempty and in front")

        loaded = [(section["sh_addr"], section.data()) for section in elf.iter_sections()
                  if section["sh_type"] != "SHT_NOBITS" and section["sh_flags"] & 2]

        def read(a, b):
            for start, data in loaded:
                if start <= a < b <= start + len(data):
                    return data[a - start:b - start]
            raise ValueError(f"no linked table bytes at {a:#x}..{b:#x}")

        def parameters():
            for a, b in (("__setup_start", "__setup_end"), ("__start___param", "__stop___param")):
                start, end = syms[a], syms[b]
                for i, (value,) in enumerate(struct.iter_unpack("<Q", read(start, end))):
                    yield start + i * 8, value

        audit_data(path, elf, low, blocks, high, parameters())
        # A miss there would overwrite ESR, FAR and ELR before they are read.
        for start, end in (("__entry_text_start", "__entry_text_end"), ("__noinstr_text_start", "__noinstr_text_end")):
            if syms[start] >= syms[end] or overlap(syms[start], syms[end] - syms[start], low, high):
                raise ValueError(f"entry code is late or empty: {start}")
        print("entry code: in front")
        for name, start, end in (("early", "__initcall_start", "__initcall0_start"), ("console", "__con_initcall_start", "__con_initcall_end")):
            own = [at for at in called(read(syms[start], syms[end]), syms[start]) if overlap(at, 4, blocks, high)]
            if own:
                raise ValueError(f"{name} start calls are late: {', '.join(map(hex, own))}")
        late = [overlap(at, 4, blocks, high) for at in called(read(syms["__initcall1_start"], syms["__initcall_end"]), syms["__initcall1_start"])]
        print(f"start calls: none late before the late code's threads begin, {sum(late)} of {len(late)} after that")
        # What brings the late code in can't wait for itself.
        named, writers = {}, {}
        for symbol in symtab.iter_symbols():
            if symbol["st_info"]["type"] == "STT_FUNC" and symbol["st_shndx"] != "SHN_UNDEF":
                if "bird_late_write_count" in syms and symbol.name.split(".")[0] in (
                        "mmc_recheck_boot_card", "sunxi_mmc_before_reset", "bird_late_now",
                        "bird_late_write_count", "bird_late_close", "bird_late_ends"):
                    start = symbol["st_value"]
                    code = read(start, start + symbol["st_size"])
                    if symbol.name == "bird_late_write_count":
                        check_count(start, code, low, blocks, syms["bird_driver_end"])
                    elif not available_to_driver(start, code, syms["bird_driver_end"], high):
                        raise ValueError(f"{symbol.name} needs code still on the card")
                named.setdefault(symbol["st_value"], symbol.name)
                name = symbol.name.split(".")[0]
                if name in WRITERS.values() or name in ("bring", "bird_late_patch"):
                    writers.setdefault(name, []).append((symbol["st_value"], symbol["st_size"]))
        found = reached([syms[name] for name in URGENT], sorted(named.items()), read)
        own = sorted(name for at, name in found if low <= at < high and not name.startswith("bird_probe_"))
        if own or len(found) < 2 * len(URGENT):
            raise ValueError(f"a core in missing code runs {len(found)} functions, of these late: {', '.join(own)}")
        print(f"a core in missing code: {len(found)} functions, all in front")
        # One that sleeps until the card can be read calls only what is there before the card's driver begins.
        ordered = sorted(named.items())
        places = [at for at, _ in ordered]
        at = bisect.bisect_right(places, syms["bird_late_sleep"])
        found = {ordered[bisect.bisect_right(places, to) - 1] for to in branches(read(places[at - 1], places[at]), places[at - 1])}
        own = sorted(name for to, name in found if syms["bird_driver_end"] <= to < high)
        if own or low <= places[at - 1] < high or len(found) < 2:
            raise ValueError(f"bird_late_sleep() is late, or calls what may still be on the card: {', '.join(own)}")

        tables = [("alternatives", "__alt_instructions", "__alt_instructions_end"),
                  ("switches", "__start___jump_table", "__stop___jump_table")]
        constants = sorted(s for s in syms if s.startswith("__start_runtime_"))
        expected = {"__start_runtime_shift_d_hash_shift", "__start_runtime_ptr_dentry_hashtable",
                    "__start_runtime_ptr___dentry_cache", "__start_runtime_ptr___names_cache"}
        if not expected.issubset(constants):
            raise ValueError(f"missing runtime constant tables: {expected - set(constants)}")
        for s in constants:
            kind = s.removeprefix("__start_runtime_").split("_", 1)[0]
            tables.append((kind, s, s.replace("__start_", "__stop_", 1)))
        totals = {"alternatives": 0, "switches": 0, "runtime constants": 0}
        hits = dict.fromkeys(totals, 0)
        kinds, edited = set(), set()
        room = symtab.get_symbol_by_name("edits")[0]["st_size"] // 12 if "edits" in syms else 0

        def calls(writer, callee):
            # Header functions can have several copies. Check them all.
            counts = []
            for at, size in writers.get(writer, ()):
                if overlap(at, size, low, high):
                    raise ValueError(f"late patch writer: {writer}")
                counts.append(sum(to == syms[callee] for to in branches(read(at, at + size), at)))
            return min(counts, default=0)

        for kind, start, end in tables:
            a, b = syms[start], syms[end]
            group = "runtime constants" if kind in ("ptr", "shift") else kind
            if b == a and group == "runtime constants":
                print(f"{start}: empty linked table")
                continue
            data = read(a, b)
            for index, (target, size) in enumerate(sites(data, a, kind)):
                totals[group] += 1
                off = index * WIDTHS[kind]
                record = data[off:off + WIDTHS[kind]]
                if kind == "alternatives":
                    check_source(record, a + off, low, high)
                if overlap(target, size, low, high):
                    hits[group] += 1
                    kinds.add(kind)
                    check_edit(kind, target, size, record, a + off, (low, high), syms["alt_cb_patch_nops"],
                               named, edited, room)
                if overlap(target, size, fixed, fixed_end):
                    raise ValueError(f"{group}: {target:#x} +{size} is patched in the fixed range")
        for group in totals:
            print(f"{group}: {hits[group]} late / {totals[group]} total")
        check_writers(kinds, calls)
        print(f"late instruction edits: {len(edited)} of {room} slots")
        if not all(totals.values()):
            raise ValueError("settled front patch-destination gate failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vmlinux", type=Path)
    args = parser.parse_args()
    try:
        audit(args.vmlinux)
    except (KeyError, ValueError, OSError) as e:
        parser.exit(1, f"audit failed: {e}\n")
