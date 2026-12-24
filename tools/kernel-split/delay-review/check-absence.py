#!/usr/bin/env python3
"""Negative-only diagnostic: exit the emulator at synthetic /init entry.

Uses ordinary H700 trace plugin API; no guest fault injection, publication,
storage access, device, or game test. A timeout or incomplete trace fails.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "image", "elf", "busybox", "module", "plugin", "dtb", "revised_dtb"):
        p.add_argument(name, type=lambda x: Path(x).resolve())
    a = p.parse_args()
    helper = Path(__file__).with_name("check-delay-module.py")
    spec = importlib.util.spec_from_file_location("delay", helper)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    with a.elf.open("rb") as f:
        e = ELFFile(f)
        vals = {s.name: s["st_value"] for s in e.get_section_by_name(".symtab").iter_symbols()}
    va = vals["_text"]
    begin, end = vals["bird_late"] - va, vals["bird_late_end"] - va
    assert 0 < begin < end and not (begin | end) & 4095
    with a.busybox.open("rb") as f:
        e = ELFFile(f)
        assert e.header["e_type"] == "ET_EXEC"
        entry = e.header["e_entry"]
    for speed in (1, 5, 40):
        for dtb in (a.dtb, a.revised_dtb):
            with tempfile.TemporaryDirectory(prefix="bird-split-absence-") as tmp:
                w = Path(tmp)
                initrd = m.archive(w, a.busybox, a.module, "ordinary")
                card = w / "card"
                with card.open("wb") as f:
                    f.truncate(64 << 20)
                trace, serial = w / "trace", w / "serial"
                plugin = (f"file={a.plugin},va={va:#x},pa=0x40200000,"
                          f"begin={begin:#x},end={end:#x},entry={entry:#x},out={trace}")
                cmd = [str(a.qemu), "-M", "h700", "-m", "2G", "-display", "none", "-monitor", "none",
                       "-serial", f"file:{serial}", "-accel", "tcg,thread=single",
                       "-kernel", str(a.image), "-dtb", str(dtb), "-initrd", str(initrd),
                       "-append", "loglevel=7 fbcon=map:1 panic=5 bird.delay=0",
                       "-drive", f"if=sd,index=0,format=raw,file={card}", "-plugin", plugin]
                try:
                    done = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.PIPE, timeout=60,
                                          env={**os.environ, "H700_SLOW": str(speed)})
                except subprocess.TimeoutExpired:
                    raise AssertionError(f"{dtb.name}, {speed}: timeout {serial.read_text(errors='replace')[-2300:]}")
                msg = serial.read_text(errors="replace")
                lines = trace.read_text().splitlines()
                assert done.returncode == 0, (done.returncode, msg[-2300:], done.stderr[-1200:])
                assert "bird split A: high and linear late translations absent" in msg, msg[-2300:]
                assert "Run /init as init process" in msg, msg[-2300:]
                assert lines == ["END pages=0 instructions=0 read_pages=0 write_pages=0 reads=0 writes=0"], lines[-6:]
                assert "BIRD_DELAY_START" not in msg, "guest executed beyond entry marker"
                print(dtb.name, speed, "PASS: translation-fault audit, zero late access; stopped at /init entry", flush=True)


if __name__ == "__main__":
    main()
