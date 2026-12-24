#!/usr/bin/env python3
"""Compare the save model with birdOS's own save code.

usage: replay.py [--runs N] [--steps N] [--seed S]

record.c runs the real code (bird-pair.h, bird-close.h, bird-handover.h,
bird-resume.h, bird-save-queue.h) through random orders of starts, saves,
closings, writers, kills and a full card. replay.blood has to allow every step
and end each with the same files. The same logs then have to refute the model
with one of its rules left out. The game runs in RetroArch or the small player,
and a second set of runs loads older slots (slots.blood). Needs Linux, cc, zlib and Blood. Everything is
made in a temporary folder.
"""
import argparse
import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SYSTEM = HERE.parent / "system"
PLAYER = HERE.parent.parent / "apps/player"


def part(patch, first, last):
    """Added lines of a patch, as test-source-system.sh takes them."""
    lines = (SYSTEM / patch).read_text().splitlines()
    a = lines.index(first)
    b = next(i for i in range(a, len(lines)) if (lines[i] == last if last == "+}" else lines[i].startswith(last)))
    return "\n".join(line[1:] for line in lines[a:b + 1]) + "\n"


def build(tmp):
    (tmp / "dynamic").mkdir()
    for name in ("dynamic/dylib.h", "lrc_hash.h", "configuration.h", "core_option_manager.h"):
        (tmp / name).touch()
    (tmp / "resume-api.h").write_text(part("bird-resume.patch", "+enum bird_resume_phase", "+}"))
    (tmp / "pair-api.h").write_text(part("bird-pair.patch", "+enum bird_pair_result", "+void bird_slot_end"))
    for name, flags in ("record", []), ("small", ["-DSMALL"]):
        subprocess.run(["cc", "-std=gnu11", "-D_GNU_SOURCE", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                        "-Wno-unused-parameter", "-Wno-unused-variable", "-Wno-missing-field-initializers", f"-I{tmp}",
                        f"-I{SYSTEM}", f"-I{PLAYER}", *flags, HERE / "record.c", "-lz", "-lm", "-lpthread", "-ldl", "-o", tmp / name], check=True)


def record(job):
    tmp, seed, steps, *mode = job
    home = tmp / f"run-{seed}{''.join(mode)}"
    home.mkdir()
    out = subprocess.run([tmp / "record", str(seed), str(steps), tmp / "small", *mode], cwd=home, capture_output=True, text=True, timeout=120)
    if out.returncode:
        raise SystemExit(f"record {seed}: {out.returncode}\n{out.stdout[-2000:]}\n{out.stderr}")
    shutil.rmtree(home)
    return out.stdout


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--runs", type=int, default=600)
    ask.add_argument("--steps", type=int, default=150)
    ask.add_argument("--seed", type=int, default=1)
    ask = ask.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="replay-"))
    try:
        build(tmp)
        jobs = [(tmp, ask.seed + n, ask.steps) for n in range(ask.runs)]
        with concurrent.futures.ThreadPoolExecutor(4 * (os.cpu_count() or 1)) as pool:
            logs = list(pool.map(record, jobs))
            slots = list(pool.map(record, [(*job, "slots") for job in jobs]))
        out = ["namespace saves"]
        for name, many in ("recorded", logs), ("recorded_slots", slots):
            out.append(f"pub fn {name}(n: u32) -> str {{")
            for n, log in enumerate(many):
                text = ''.join(chr(97 + int(x) // 16) + chr(97 + int(x) % 16) for x in log.split())
                out.append(f'    if n == {n}u32 {{ return "{text}" }}')
            out += ['    ""', "}"]
        out += [f'test "replay: the model allows what the code did" {{ assert refused({len(logs)}u32, 0u8, true) == 0u32 }}',
                'test "replay: a rule less is noticed" {',
                f"    for how: u8 in 1..10u8 {{ assert refused({len(logs)}u32, how, false) != 0u32 }}", "}",
                f'test "replay: slots, the model allows what the code did" {{ assert slots_refused({len(slots)}u32, 0u8, true) == 0u32 }}',
                'test "replay: slots, a rule less is noticed" {',
                f"    for how: u8 in 1..5u8 {{ assert slots_refused({len(slots)}u32, how, false) != 0u32 }}", "}"]
        shutil.copytree(HERE, tmp / "model", ignore=shutil.ignore_patterns("*_tests.blood", "exfat-cut", "__pycache__"))
        (tmp / "model/logs.blood").write_text("\n".join(out) + "\n")
        print(f"{len(logs)} logs, {sum(len(x.splitlines()) - 1 for x in logs)} events, and {sum(len(x.splitlines()) - 1 for x in slots)} with slots")
        subprocess.run(["blood", "pkg", "lock"], cwd=tmp / "model", check=True, capture_output=True)
        found = subprocess.run(["blood", "test", "-k", "replay", "--show-output", "--timeout=600"], cwd=tmp / "model",
                               capture_output=True, text=True)
        print("\n".join(dict.fromkeys((found.stdout + found.stderr).splitlines())))
        return found.returncode
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
