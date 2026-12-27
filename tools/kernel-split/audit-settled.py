#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only audit of version A's final linked ARM64 patch destinations.

Checks the linked records, not merely the order.py input object classification.
No runtime or mapping changes; an empty, missing or malformed table fails.
Nothing may be patched in bird_fixed either: Linux unpacks the late code with what stands there.
"""
import argparse
import struct
from pathlib import Path

from elftools.elf.elffile import ELFFile


def overlap(target, size, low, high):
    return target < high and low < target + size


def sites(data, address, kind):
    """Yield target address and exact number of bytes modified at each site."""
    widths = {"alternatives": 12, "switches": 16, "ptr": 4, "shift": 4}
    width = widths[kind]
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
        fixed, fixed_end = syms["bird_fixed"], syms["bird_fixed_end"]
        if fixed >= fixed_end or (fixed | fixed_end) & 3 or overlap(fixed, fixed_end - fixed, low, high):
            raise ValueError("the fixed range must be nonempty and in front")

        def read(a, b):
            for section in elf.iter_sections():
                start = section["sh_addr"]
                if section["sh_type"] != "SHT_NOBITS" and section["sh_flags"] & 2 \
                        and start <= a < b <= start + section["sh_size"]:
                    return section.data()[a - start:b - start]
            raise ValueError(f"no linked table bytes at {a:#x}..{b:#x}")

        # A miss there would overwrite ESR, FAR and ELR before they are read.
        for start, end in (("__entry_text_start", "__entry_text_end"), ("__noinstr_text_start", "__noinstr_text_end")):
            if syms[start] >= syms[end] or overlap(syms[start], syms[end] - syms[start], low, high):
                raise ValueError(f"entry code is late or empty: {start}")
        print("entry code: in front")
        # What brings the late code in can't wait for itself.
        own = [name for name, at in syms.items() if name.startswith("bird_late_") and name != "bird_late_end" and low <= at < high]
        if own:
            raise ValueError(f"late code of bird-late.c itself: {', '.join(own)}")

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
        for kind, start, end in tables:
            a, b = syms[start], syms[end]
            group = "runtime constants" if kind in ("ptr", "shift") else kind
            if b == a and group == "runtime constants":
                print(f"{start}: empty linked table")
                continue
            for target, size in sites(read(a, b), a, kind):
                totals[group] += 1
                if overlap(target, size, low, high):
                    hits[group] += 1
                    print(f"LATE {group}: {target:#x} +{size}")
                if overlap(target, size, fixed, fixed_end):
                    raise ValueError(f"{group}: {target:#x} +{size} is patched in the fixed range")
        for group in totals:
            print(f"{group}: {hits[group]} late / {totals[group]} total")
        if not all(totals.values()) or any(hits.values()):
            raise ValueError("settled front patch-destination gate failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vmlinux", type=Path)
    args = parser.parse_args()
    try:
        audit(args.vmlinux)
    except (KeyError, ValueError) as e:
        parser.exit(1, f"audit failed: {e}\n")
