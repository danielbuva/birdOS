#!/usr/bin/env python3
"""Exercise the pinned U-Boot recorder and the host parser in a diskless guest."""
import argparse
from importlib import import_module
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import inline_profile
from headroom import fit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
bench = import_module("bird-bench")
DTB_SHA = "e6458c1fc25cfeeeab3d496443df647b44fad8179175b5a198a5b6e1a49397a2"
# Offsets from the verified timed FIT's final link. No executable or map
# is accepted here without verifying the profile first.
OFFSETS = {
    "bird_detail": 0x3114,
    "bird_read_begin": 0x314c,
    "bird_read_end": 0x3160,
    "bird_tick": 0x31d4,
    "bird_tick_file": 0x31f4,
    "bird_ticks_fdt": 0x3234,
    "fdt_getprop": 0x23a60,
    "fdt_open_into": 0x24d5c,
    "fdt_path_offset": 0x23cec,
    "relocate_code": 0x2740,
    "early_tick": 0x31d4,
}
INIT_OFFSETS = dict(OFFSETS, early_detail=OFFSETS["bird_detail"], fdt_getprop=0x23ae0,
                    fdt_open_into=0x24ddc, fdt_path_offset=0x23d6c)
CACHE_OFFSETS = dict(INIT_OFFSETS, icache_enable=0x19f0, icache_disable=0x1978,
                     invalidate_icache_all=0x19dc, fdt_getprop=0x23b20,
                     fdt_open_into=0x24e1c, fdt_path_offset=0x23dac)
LENGTHS = [318, 10209151, 445154, 49090]
FILES = ("selector", "kernel", "initramfs", "dtb")


def check(output, *, init=False):
    raw = {}
    for name in ("bird,boot-ticks", "bird,boot-file-bytes", "bird,boot-detail"):
        lines = re.findall("^" + name + " ([0-9a-f]+)$", output, re.M)
        if len(lines) != 1:
            raise ValueError(f"missing or duplicate {name}")
        raw[name] = lines[0]
    stages = bench.parse_uboot_ticks(raw, LENGTHS)
    required = set(bench.UBOOT_TICK_SLOTS) - {"uboot_file4"}
    if not required <= stages.keys() or "uboot_kernel_load" not in stages:
        raise ValueError("lost pre-relocation ticks or wrong file records")
    rate = int(raw["bird,boot-ticks"][:16], 16)
    detail = bench.parse_uboot_detail(raw, stages, frequency=rate)
    if ("f_dm" in detail) != init:
        raise ValueError("wrong initialization probe set")
    for i, name in enumerate(FILES):
        if (detail[name+"_commands"] != i+1 or
                detail[name+"_bytes"] != ((LENGTHS[i]+511)//512+i)*512 or
                detail[name+"_mmc"] <= 0):
            raise ValueError(f"{name} read accounting failed")


def run(directory, dtb):
    mode = inline_profile.verify(directory)
    init = mode != "inline"
    cache = mode == "icache"
    offsets = {"inline": OFFSETS, "init": INIT_OFFSETS, "icache": CACHE_OFFSETS}[mode]
    tree = dtb.read_bytes()
    if fit.sha256(tree) != DTB_SHA:
        raise ValueError("unexpected handoff DTB")
    proper = fit.parse_fit((directory/"timed.itb").read_bytes())["/images/uboot"]["data"]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work/"proper").write_bytes(proper)
        (work/"tree").write_bytes(tree)
        symbols = []
        for name, offset in offsets.items():
            early = name.startswith("early_") or name == "relocate_code" or "icache" in name
            base = 0x4a000000 if early else 0x4b000000
            symbols.append(f"{name} = {base + offset:#x};")
        (work/"entry.ld").write_text("\n".join(symbols) + """
ENTRY(entry)
SECTIONS {
    . = 0x40080000;
    .text : { *(.text.entry) *(.text*) }
    .rodata : { *(.rodata*) }
}
""")
        subprocess.run(["clang", "--target=aarch64-none-elf", "-Os", "-ffreestanding",
                        "-mstrict-align", "-mgeneral-regs-only", "-fno-stack-protector",
                        *(["-DINIT_DETAIL"] if init else []),
                        *(["-DEARLY_ICACHE"] if cache else []),
                        "-c", HERE/"test-ticks.c", "-o", "entry.o"], check=True, cwd=tmp)
        subprocess.run(["ld.lld", "--oformat=binary", "-T", "entry.ld", "entry.o",
                        "-o", "entry"], check=True, cwd=tmp)
        machine = "virt,gic-version=3" + (",virtualization=on" if cache else "")
        result = subprocess.run([
            "qemu-system-aarch64", "-machine", machine, "-cpu", "cortex-a53",
            "-m", "512", "-nodefaults", "-nic", "none", "-nographic", "-serial", "stdio",
            "-icount", "shift=3", "-kernel", "entry",
            "-device", "loader,file=proper,addr=0x4a000000,force-raw=on",
            "-device", "loader,file=tree,addr=0x42000000,force-raw=on"],
            check=True, cwd=tmp, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            text=True, timeout=10)
        check(result.stdout, init=init)
    print("ok - linked ticks survived relocation, FDT export and per-file read accounting")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("dtb", type=Path)
    args = parser.parse_args()
    run(args.profile, args.dtb)
