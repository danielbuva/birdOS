#!/usr/bin/env python3
"""Run the locked Flycast ARM7 logical-flag emitter oracle on ARM64.

Use --cxx for an AArch64 compiler, --link-flag for its sysroot when
needed, and BIRD_FLYCAST_RUNNER for a QEMU-user prefix. The diagnostic
builds vendored VIXL on temporary source, not a production core.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
LOCKED = "8aa94bdd669bab05a10ff03c8a977eccd41a30063271da3f81a7a50b1a72f4ca"
PIN = "603814c9f73b773c455d9a497f389d2f93a257fd"
VIXL_FILES = [
    "code-buffer-vixl.cc", "compiler-intrinsics-vixl.cc", "cpu-features.cc", "utils-vixl.cc",
    *["aarch64/" + x + "-aarch64.cc" for x in (
        "assembler", "cpu", "cpu-features-auditor", "decoder", "disasm", "instructions",
        "instrument", "logic", "macro-assembler", "operands", "pointer-auth", "simulator")],
]


def run(*argv, **kwargs):
    subprocess.run([str(a) for a in argv], check=True, **kwargs)


def section(text, a, b):
    if text.count(a) != 1 or text.count(b) != 1:
        raise ValueError(f"pinned source changed: {a}")
    start = text.index(a)
    return text[start:text.index(b, start)]


def prepare(archive, work):
    with archive.open("rb") as src:
        if hashlib.file_digest(src, "sha256").hexdigest() != LOCKED:
            raise ValueError("not the locked Flycast source archive")
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(work, filter="data")
    tree = work / ("flycast-" + PIN)
    with (ROOT / "tools/system/flycast-lock.patch").open("rb") as p:
        run("patch", "-p1", "--fuzz=0", cwd=tree, stdin=p)
    text = (tree / "core/hw/arm7/arm7.h").read_text()
    end = "} reg_pair;"
    (work / "arm7-regs.inc").write_text(section(text, "enum Arm7Reg", end) + end + "\n")
    return tree


def extract(tree, into):
    into.mkdir()
    text = (tree / "core/hw/arm7/arm64.cpp").read_text()
    (into / "arm7-flags.inc").write_text(section(text, "static MemOperand arm_reg_operand", "void armv_imm_to_reg"))
    (into / "arm7-emit.inc").write_text(section(text, "void armEmit32(u32 opcode)\n", "// Dynarec main loop"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--cxx", default="aarch64-linux-gnu-g++")
    p.add_argument("--link-flag", action="append", default=[])
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--work-parent", type=Path)
    a = p.parse_args()
    if a.jobs < 1:
        p.error("--jobs must be positive")
    runner = shlex.split(os.environ.get("BIRD_FLYCAST_RUNNER", ""))
    with tempfile.TemporaryDirectory(prefix="bird-flycast-logic-", dir=a.work_parent) as d:
        work = Path(d)
        tree = prepare(a.archive, work)
        control, trial = work / "control", work / "trial"
        extract(tree, control)
        with (ROOT / "tools/system/flycast-aica-v-flag.patch").open("rb") as patch:
            run("patch", "-p1", "--fuzz=0", cwd=tree, stdin=patch)
        extract(tree, trial)
        vixl = tree / "core/deps/vixl"
        common = [a.cxx, "-std=gnu++17", "-O2", "-I", tree / "core", "-I", vixl]
        def compile_one(name):
            obj = work / (Path(name).name + ".o")
            run(*common, "-c", vixl / name, "-o", obj)
            return obj
        with ThreadPoolExecutor(max_workers=a.jobs) as pool:
            objects = list(pool.map(compile_one, VIXL_FILES))
        for arm in (control, trial):
            exe = arm / "oracle"
            variant = ["-DBIRD_CONTROL"] if arm == control else []
            run(*common, *a.link_flag, "-I", arm, "-I", work, *variant,
                ROOT / "tools/cloud/flycast-arm7-logic-check.cpp", *objects, "-o", exe)
            run(*runner, exe, timeout=60)


if __name__ == "__main__":
    main()
