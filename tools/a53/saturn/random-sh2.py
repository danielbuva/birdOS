#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay random programs on two or more builds of the birdOS translator."""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

TOOLS = Path(__file__).resolve().parents[2]
COMMON = runpy.run_path(str(TOOLS / "cloud/check-saturn-translator.py"))


def host():
    source = (TOOLS / "cloud/saturn-translator-host.cpp").read_text()

    def edit(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"expected one {old!r} in the program generator")
        source = source.replace(old, new)

    # Some programs fall back to the upstream translator at SLEEP. Keep
    # its original test wrappers for these runs only.
    edit("call[k] = (uintptr_t)keeping[k];", "if (sleeps) call[k] = (uintptr_t)keeping[k];")
    # A write through the mapped view alone does not retire translated
    # code. Check RAM before replacing it and enter at real instruction
    # boundaries in the next program on both processors.
    edit("if (s % 256 == 255) program();       // over the old one: its translations have to go", "")
    edit("for (int s = 0; s < slices; s++)\n\t{", """
        for (int s = 0; s < slices; s++) {
            if (s && s % 256 == 0) {
                program();
                SH2WriteNotify(CODE, CODE_END - CODE);
                SH2WriteNotify(0x06000000, 0x400);
                SH2WriteNotify(0x06010000, 0x900);
                SH2WriteNotify(0x00210000, 0x900);
                for (int i = 0; i < 2; i++) {
                    state[i]->SysReg[3] = some_start();
                    state[i]->CtrlReg[2] = 0x06000000;
                }
            }""")
    edit("static void ended(int)", "static volatile sig_atomic_t turn;\nstatic void ended(int why)")
    edit('"ended, sum %016llx\\n",', '"end %d %d %016llx\\n", why, (int)turn,')
    edit("_exit(0);", "_exit(why ? 3 : 4);")
    edit("SH2Core->Exec(cpu[i], n);", """
            turn = 2 * s + i;
            SH2Core->Exec(cpu[i], n);
            const bool fault = !s && !i && getenv("BAD_R0");
            if (fault) t->GenReg[0] ^= 1;""")
    # Restore R0 after observation. Both control and faulty program must
    # finish, including when the next instruction would use it as an address.
    edit("note(cpu[i]->cycles);", "if (fault) t->GenReg[0] ^= 1; note(cpu[i]->cycles);")
    return source


def build(tree, work, number):
    src = tree.resolve() / "core/yabause/src"
    objects = [o for o in sorted(src.rglob("*.o")) if o.name != "libretro.c.o"]
    if len(objects) < 50:
        raise SystemExit(f"expected a built core in {tree}")
    flags = [*COMMON["FLAGS"], f"-I{src}/libretro", f"-I{src}", f"-I{src}/libretro/libretro-common/include"]
    exe = work / str(number)
    subprocess.run(["gcc", "-O2", "-std=gnu11", *flags, "-Dmain=unused_main",
                    "-DSH2CoreList=unused_processors", "-c", TOOLS / "system/check-saturn.c",
                    "-o", work / "console.o"], check=True)
    subprocess.run(["g++", "-O1", "-std=gnu++11", *flags, work / "random.cpp", *objects,
                    work / "console.o", COMMON["WRAP"], "-lm", "-lpthread", "-lGLESv2", "-o", exe], check=True)
    return exe


def run(exe, seed, blocks, fault=False):
    env = os.environ.copy()
    for name in ("BIRD_SH2_OLD", "BAD_R0", "BLOCKS"):
        env.pop(name, None)
    if blocks:
        env["BLOCKS"] = "1"
    if fault:
        env["BAD_R0"] = "1"
    length = 5120 if blocks else 1280
    p = subprocess.run([exe, str(seed), str(length)], env=env, capture_output=True, text=True, timeout=60)
    lines = p.stdout.splitlines()
    detail = f"seed {seed}, blocks {blocks}, exit {p.returncode}, {p.stderr[-200:]}"
    status = "complete"
    if p.returncode in (3, 4) and lines:
        match = re.fullmatch(r"end (\d+) (\d+) [0-9a-f]{16}", lines.pop())
        if not match or not 0 <= int(match[2]) < length * 2:
            raise ValueError(detail)
        status = f"signal {match[1]}" if int(match[1]) else "odd address"
        length = int(match[2]) // 2
    elif p.returncode:
        raise ValueError(detail)
    if len(lines) != length // 64 or any(not re.fullmatch(f"{i * 64 + 63} [0-9a-f]{{16}}", line)
                                        for i, line in enumerate(lines)):
        raise ValueError(f"missing or unexpected checkpoint, {detail}, {lines[-2:]}")
    return status, p.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path, nargs="+")
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--programs", type=int, default=120)
    args = parser.parse_args()
    if args.programs < 1:
        parser.error("supply at least one program")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "random.cpp").write_text(host())
        builds = [args.control, *args.trial]
        ref, *trials = [build(tree, work, i) for i, tree in enumerate(builds)]
        counts = Counter()
        caught = set()
        groups = Counter()
        for seed in range(args.first, args.first + args.programs):
            for blocks in (False, True):
                expected = run(ref, seed, blocks)
                if run(ref, seed, blocks) != expected:
                    raise SystemExit(f"control did not repeat on seed {seed}, blocks {blocks}")
                counts[expected[0]] += 1
                groups["wrapped" if seed % 16 == 0 else "direct",
                       "one cycle" if blocks else "slices", expected[0]] += 1
                if expected[0] == "complete" and blocks not in caught:
                    faulty = run(ref, seed, blocks, True)
                    if faulty[0] != "complete" or faulty[1].splitlines()[0] == expected[1].splitlines()[0]:
                        raise SystemExit("missed register fault")
                    print(f"caught one changed bit of R0 in the first checkpoint, blocks {blocks}")
                    caught.add(blocks)
                for tree, trial in zip(args.trial, trials):
                    actual = run(trial, seed, blocks)
                    if actual != expected:
                        raise SystemExit(f"{tree} seed {seed}, blocks {blocks} differs\n"
                                         f"{expected[1][-180:]}\n{actual[1][-180:]}")
            if seed % 20 == 0:
                print("through seed", seed, dict(counts), flush=True)
        if len(caught) != 2:
            raise SystemExit("need a complete run with a fault in each mode")
        for key in sorted(groups):
            print(*key, groups[key])
        print("Identical checkpoints on", *builds, dict(counts))
        print("Only complete runs count as passes. Early stops include the reason, turn and partial sum.")


if __name__ == "__main__":
    main()
