#!/usr/bin/env python3
"""Cross-load existing Saturn source-object diagnostics; authored data only.

Prepare the optional high-RAM invalidation ROM/checker source in a new
folder, or compare two independently built check-saturn executables.
Use BIRD_SATURN_RUNNER for a QEMU-user prefix; native is the default.
"""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import shlex
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TEST = ROOT / "tools/system"
romgen = runpy.run_path(str(TEST / "check-saturn.py"))["rom"]


def prepare_dirty(output):
    output.mkdir()
    src = (TEST / "saturn-test-sh2.s").read_text()
    for before, after in (("start:\tmov.l\tlog,r13", "start:\tbsr\tdirty_probe\n\tnop\n\tmov.l\tlog,r13"),
                          ("again:\tmov\tr1,r14", "again:\tbsr\tdirty_probe\n\tnop\n\tmov\tr1,r14")):
        if src.count(before) != 1:
            raise ValueError("original Saturn diagnostic changed")
        src = src.replace(before, after)
    src += "\n" + (ROOT / "tools/cloud/saturn-dirty-rom.s").read_text()
    with tempfile.TemporaryDirectory(prefix="bird-dirty-asm-") as f:
        w = Path(f)
        (w / "source.s").write_text(src)
        def run(*argv):
            subprocess.run(argv, cwd=w, check=True)
        run("sh-elf-as", "--big", "--isa=sh2", "source.s", "-o", "rom.o")
        run("sh-elf-ld", "-EB", "-Ttext=0", "rom.o", "-o", "rom.elf")
        # Restrict to .text: default ELF contains distant address sections.
        run("sh-elf-objcopy", "-j", ".text", "-O", "binary", "rom.elf", "rom.bin")
        code = (w / "rom.bin").read_bytes()
    if len(code) >= 0x4000 or struct.unpack(">2I", code[:8]) != (0x200, 0x06002000):
        raise ValueError("fixture must not overlap the original sound table or boot vectors")
    rom = bytearray(romgen("stream", 1))
    rom[:len(code)] = code
    (output / "dirty-rom.img").write_bytes(rom)
    checker = (TEST / "check-saturn.c").read_text()
    anchor = "      YabauseExec();\n      if (!i) clock_gettime"
    if checker.count(anchor) != 1:
        raise ValueError("existing checker changed")
    checker = checker.replace(anchor, '''      YabauseExec();
      if (getenv("BIRD_DIRTY_ROM") &&
          (MappedMemoryReadLong(0x06031000, NULL) != 0x12345678 ||
           !MappedMemoryReadLong(0x06031004, NULL))) {
         fprintf(stderr, "High RAM invalidation witness failed at frame %d\\n", i);
         YabauseDeInit(); unlink(backup); return 6;
      }
      if (!i) clock_gettime''')
    (output / "check-saturn-dirty.c").write_text(checker)
    print(f"Authored dirty diagnostic: {len(code)} SH2 bytes, ROM SHA-256 {hashlib.sha256(rom).hexdigest()}")


def compare(baseline, trial, dirty=None):
    runner = shlex.split(os.environ.get("BIRD_SATURN_RUNNER", ""))
    cases = ("dirty",) if dirty else ("stream", "quiet", "request")
    if dirty and any(b"High RAM invalidation witness failed" not in bin.read_bytes() for bin in (baseline, trial)):
        raise ValueError("dirty ROM needs both compiled witness checkers")
    with tempfile.TemporaryDirectory(prefix="bird-saturn-cross-") as tmp:
        work = Path(tmp)
        def run(binary, rom, *args):
            env = dict(os.environ)
            for key in ("QUIET", "RESET", "SLOW", "INTERPRETER", "PAL"):
                env.pop(key, None)
            if dirty:
                env["BIRD_DIRTY_ROM"] = "1"
            else:
                env.pop("BIRD_DIRTY_ROM", None)
            p = subprocess.run([*runner, str(binary), str(rom), *map(str, args)],
                               capture_output=True, text=True, check=True, timeout=120, env=env)
            return p.stdout.splitlines(), int(p.stderr.split()[0])
        audible_resume = False
        for name in cases:
            for at in ((30, 1) if name in ("stream", "dirty") else (30,)):
                r = work / "rom"
                r.write_bytes(dirty.read_bytes() if dirty else romgen(name, 1))
                s1, s2 = work / "control.state", work / "candidate.state"
                mode = "batch-step" if name == "request" else "batch"
                a, sa = run(baseline, r, mode, 60, "save", at, s1)
                b, sb = run(trial, r, mode, 60, "save", at, s2)
                assert len(a) == len(b) == 60 and sa > 100 and sa == sb, (name, at, sa, sb)
                assert a == b, (name, at, "ordinary frames")
                assert s1.read_bytes() == s2.read_bytes(), (name, at, "state bytes")
                resumed = []
                frames = 59 - at
                for direction, binary, reference, state in (("control->candidate", trial, baseline, s1),
                                                             ("candidate->control", baseline, trial, s2)):
                    fresh, sf = run(binary, r, mode, frames, "load", state)
                    own, so = run(reference, r, mode, frames, "load", state)
                    assert fresh == own == a[at+1:] and sf == so, (name, at, direction, "fresh", sf, so)
                    back, sb = run(binary, r, mode, frames+5, "back", 5, state)
                    own_back, sob = run(reference, r, mode, frames+5, "back", 5, state)
                    assert back == own_back and back[5:] == a[at+1:] and sb == sob, (name, at, direction, "back", sb, sob)
                    audible_resume |= sf > 100
                    resumed.append((direction, sf, sb))
                print(name, "checkpoint", at, "60 frames exact; state", hashlib.sha256(s1.read_bytes()).hexdigest(),
                      "both directions fresh + back exact; resumed samples", resumed, flush=True)
        # Later suffixes can naturally be silent; compare matching self-load
        # and uninterrupted frames, but require actual audible fresh replay
        # in the additional early checkpoint, never just silence equivalence.
        assert audible_resume, "no audible fresh cross-load in any diagnostic"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    prepare = sub.add_parser("prepare-dirty")
    prepare.add_argument("output", type=Path)
    verify = sub.add_parser("compare")
    verify.add_argument("control", type=Path)
    verify.add_argument("candidate", type=Path)
    verify.add_argument("--dirty-rom", type=Path)
    a = p.parse_args()
    if a.action == "prepare-dirty":
        prepare_dirty(a.output)
    else:
        compare(a.control.resolve(), a.candidate.resolve(), a.dirty_rom.resolve() if a.dirty_rom else None)


if __name__ == "__main__":
    main()
