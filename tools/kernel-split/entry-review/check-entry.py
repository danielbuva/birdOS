#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Non-returning guest entry marker test, never a live fault handler."""
import argparse
import os
from pathlib import Path
import resource
import subprocess

from elftools.elf.elffile import ELFFile


def cap():
    resource.setrlimit(resource.RLIMIT_FSIZE, (2 << 20, 2 << 20))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "image", "elf", "initrd", "dtb", "revised_dtb", "plugin", "work"):
        p.add_argument(name, type=lambda x: Path(x).resolve())
    a = p.parse_args()
    a.work.mkdir(exist_ok=False)
    with a.elf.open("rb") as f:
        e = ELFFile(f)
        s = {x.name: x["st_value"] for x in e.get_section_by_name(".symtab").iter_symbols()}
    va, lo, hi = s["_text"], s["bird_late"], s["bird_late_end"]
    target, marker = s["bird_entry_probe_target"], s["bird_entry_probe_marker"]
    assert lo <= target < hi and not lo <= marker < hi
    assert not lo <= s["bird_entry_probe_halt"] < hi
    assert not lo <= s["el1h_64_sync_handler"] < hi
    for speed in (1, 5, 40):
        for dtb in (a.dtb, a.revised_dtb):
            w = a.work / (str(speed)+"-"+dtb.stem)
            w.mkdir()
            with (w/"card").open("wb") as f:
                f.truncate(64 << 20)
            plugin = (f"file={a.plugin},va={va:#x},pa=0x40200000,begin={lo-va:#x},"
                      f"end={hi-va:#x},entry={marker:#x},out={w/'trace'}")
            cmd = [str(a.qemu), "-M", "h700", "-m", "2G", "-display", "none", "-monitor", "none",
                   "-serial", f"file:{w/'serial'}", "-accel", "tcg,thread=single", "-no-reboot",
                   "-kernel", str(a.image), "-initrd", str(a.initrd), "-dtb", str(dtb),
                   "-append", "loglevel=7 panic=5 console=ttyS0,115200",
                   "-drive", f"if=sd,index=0,format=raw,file={w/'card'}", "-plugin", plugin,
                   "-d", "int", "-D", str(w/"exceptions")]
            proc = subprocess.run(cmd, env={**os.environ, "H700_SLOW": str(speed)},
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, timeout=20, preexec_fn=cap)
            assert proc.returncode == 0, (proc.returncode, proc.stderr[-800:],
                                          (w/"serial").read_text(errors="replace")[-800:])
            trace = (w/"trace").read_text().splitlines()
            assert trace == ["END pages=0 instructions=0 read_pages=0 write_pages=0 reads=0 writes=0"], trace[-10:]
            lines = (w/"exceptions").read_text(errors="replace").splitlines()
            found = [i for i, line in enumerate(lines) if "Prefetch Abort" in line]
            assert len(found) == 1, [lines[i:i+6] for i in found[:4]]
            event = "\n".join(lines[found[0]:found[0]+6])
            assert f"FAR {target:#x}" in event and f"ELR {target:#x}" in event, event
            assert not any("Breakpoint" in line or "Data Abort" in line for line in lines), lines[-12:]
            print(dtb.name, speed, "PASS: exact translation abort; dedicated-stack marker", flush=True)


if __name__ == "__main__":
    main()
