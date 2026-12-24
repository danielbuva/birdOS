#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Trace the actual early menu using check-two-lines' disposable card builder.

The SYSTEM is that fixture's small stand-in, not the canonical game system.
The close PC must be independently recovered from the exact launcher binary
and its successful marker-open branch; the launcher hash is required.
"""
import argparse
import bisect
import hashlib
import os
from pathlib import Path
import runpy
import subprocess

from elftools.elf.elffile import ELFFile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("fixture_repo", "work", "qemu", "control", "image", "elf",
                 "dtb", "revised_dtb", "busybox", "dosfstools", "scripts", "plugin"):
        p.add_argument(name, type=lambda x: Path(x).resolve())
    p.add_argument("--launcher-sha", required=True)
    p.add_argument("--close-pc", required=True, type=lambda x: int(x, 0))
    p.add_argument("--speed", type=int, choices=(1, 5, 40), default=5)
    p.add_argument("--alias-gate", action="store_true")
    a = p.parse_args()
    a.work.mkdir(exist_ok=False)
    fixture = a.work / "fixture"
    fixture.mkdir()
    m = runpy.run_path(str(a.fixture_repo / "tools/cloud/check-two-lines.py"))
    b = m["Bench"](fixture, argparse.Namespace(image=a.control, qemu=a.qemu,
                                              dtb=a.dtb, busybox=a.busybox,
                                              scripts=a.scripts, dosfstools=a.dosfstools))
    launcher = fixture / "early/opt/bird/bird-launcher"
    assert hashlib.sha256(launcher.read_bytes()).hexdigest() == a.launcher_sha
    with a.elf.open("rb") as f:
        e = ELFFile(f)
        syms = list(e.get_section_by_name(".symtab").iter_symbols())
        vals = {s.name: s["st_value"] for s in syms}
    va = vals["_text"]
    begin, end = 0, (vals["_etext"]-va+4095) & ~4095
    if "bird_late" in vals and vals["bird_late"] < vals["bird_late_end"]:
        begin, end = vals["bird_late"]-va, vals["bird_late_end"]-va
    if a.alias_gate and not begin:
        p.error("--alias-gate requires actual linked late range")
    funcs = sorted((s["st_value"]-va, s["st_size"], s.name) for s in syms
                   if s["st_info"]["type"] == "STT_FUNC" and s["st_size"] and
                   va <= s["st_value"] < va+end)
    starts = [s[0] for s in funcs]
    for panel, dtb in enumerate((a.dtb, a.revised_dtb)):
        b.args.dtb = dtb
        card = b.card("trace-fill-"+str(panel), "one", lambda _c, _d: None)
        serial = a.work / (dtb.stem+".serial")
        trace = a.work / (dtb.stem+".trace")
        plugin = (f"file={a.plugin},va={va:#x},pa=0x40200000,begin={begin:#x},"
                  f"end={end:#x},entry={a.close_pc+4:#x},out={trace},close={a.close_pc:#x}")
        cmd = [str(a.qemu), "-M", "h700", "-m", "2G", "-display", "none", "-monitor", "none",
               "-serial", f"file:{serial}", "-accel", "tcg,thread=single", "-no-reboot",
               "-kernel", str(a.image), "-initrd", str(b.initrd), "-dtb", str(dtb),
               "-append", f"loglevel=7 boot=LABEL=BIRD disk=FILE=BIRD-STORAGE bird_release={m['RELEASE']} "
                          "panic=5 fbcon=map:1 vt.global_cursor_default=0 pty.legacy_count=0 "
                          "8250.nr_uarts=2 console=ttyS0,115200",
               "-drive", f"if=sd,index=0,format=raw,file={card}", "-plugin", plugin]
        try:
            done = subprocess.run(cmd, env={**os.environ, "H700_SLOW": str(a.speed),
                                            "H700_PANEL": str(a.work/(dtb.stem+".panel"))},
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, timeout=120)
        except subprocess.TimeoutExpired:
            raise AssertionError((dtb.name, "menu timeout",
                                  serial.read_text(errors="replace")[-2000:]))
        msg = serial.read_text(errors="replace") if serial.exists() else ""
        assert done.returncode == 0, (dtb.name, done.returncode, msg[-2000:], done.stderr[-800:])
        lines = trace.read_text().splitlines()
        assert lines and lines[-1].startswith("END "), (dtb.name, lines[-4:], msg[-2000:])
        hits, unknown, access = set(), 0, []
        for line in lines[:-1]:
            fields = line.split()
            if fields[0] == "A":
                access.append(fields)
                continue
            x = int(fields[1], 16)
            i = bisect.bisect_right(starts, x)-1
            if i >= 0 and funcs[i][0] <= x < funcs[i][0]+funcs[i][1]:
                hits.add(funcs[i][2])
            else:
                unknown += 1
        (a.work/(dtb.stem+".names")).write_text("\n".join(sorted(hits))+"\n")
        print(dtb.name, lines[-1], "unique names", len(hits), "unattributed", unknown, flush=True)
        if a.alias_gate:
            assert "bird split A: high absent, linear late RW NX" in msg, msg[-2000:]
            assert not hits and not unknown and not access, (dtb.name, lines[-1], sorted(hits), access[:10])


if __name__ == "__main__":
    main()
