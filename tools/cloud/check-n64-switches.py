#!/usr/bin/env python3
"""Does every mix of the N64 switches in tools/system/cores.sh apply, and is "all off" still build 21's emulator?

    python3 -B tools/cloud/check-n64-switches.py SOURCE.tar.gz [COMMIT]

SOURCE is the locked archive of ParaLLEl N64 (tools/system/cores.lock). COMMIT is the birdOS commit to compare "all off"
with, 65556cf0 (build 21) unless another is named. The recipe's own lines are run, on the files its patches touch.
"""
import itertools
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SWITCHES = ("second", "area", "sky", "mask", "nearer", "left", "boss", "page", "shorter", "translate", "corner")


def lines(cores):
    """The recipe's lines for this core, up to where it takes Angrylion's folder away."""
    return cores[cores.index('            recipe_patch "$recipe/parallel-angrylion.patch"'):
                 cores.index("            rm -rf mupen64plus-video-angrylion")]


def run(recipe, where, on=()):
    script = ('set -e\nrecipe_patch() { local file=$1; shift; patch -s --no-backup-if-mismatch "$@" < "$file"; }\n'
              + f"recipe={recipe}\n" + "".join(f"n64_{s}={int(s in on)}\n" for s in SWITCHES)
              + lines((recipe / "cores.sh").read_text()))
    return subprocess.run(["bash", "-c", script], cwd=where, capture_output=True, text=True)


def files(where):
    return {str(p.relative_to(where)): p.read_bytes() for p in where.rglob("*") if p.is_file()}


def main():
    archive, commit = sys.argv[1], (sys.argv[2:] or ["65556cf0"])[0]
    now = ROOT / "tools/system"
    with tempfile.TemporaryDirectory() as top:
        top = Path(top)
        then = top / "then"
        then.mkdir()
        names = subprocess.run(["git", "ls-tree", "--name-only", commit, "tools/system/"], cwd=ROOT, check=True,
                               capture_output=True, text=True).stdout.split()
        for name in names:
            if name.endswith("/cores.sh") or "/parallel-" in name:
                (then / Path(name).name).write_bytes(
                    subprocess.run(["git", "show", f"{commit}:{name}"], cwd=ROOT, check=True, capture_output=True).stdout)
        touched = {m for d in (now, then) for p in d.glob("parallel-*.patch")
                   for m in re.findall(r"^(?:---|\+\+\+) [ab]/(\S+)", p.read_text("latin-1"), re.M)}
        source = top / "source"
        with tarfile.open(archive) as tar:
            for member in tar:
                name = member.name.partition("/")[2]
                if member.isfile() and (name in touched or name.endswith("GLFunctions.h")):
                    (source / name).parent.mkdir(parents=True, exist_ok=True)
                    (source / name).write_bytes(tar.extractfile(member).read())
        wrong = 0
        old = top / "old"
        subprocess.run(["cp", "-r", source, old], check=True)
        done = run(then, old)
        if done.returncode:
            sys.exit(f"{commit}: its own recipe does not apply: {done.stdout[-300:]}{done.stderr[-300:]}")
        for count in range(len(SWITCHES) + 1):
            for on in itertools.combinations(SWITCHES, count):
                work = top / "work"
                subprocess.run(["rm", "-rf", work], check=True)
                subprocess.run(["cp", "-r", source, work], check=True)
                done = run(now, work, on)
                if done.returncode:
                    wrong += 1
                    print(f"not ok - {' '.join(on) or 'all off'}: {done.stdout.strip()[-200:]}")
                elif not on:
                    a, b = files(old), files(work)
                    differ = sorted(n for n in a.keys() | b.keys() if a.get(n) != b.get(n))
                    wrong += bool(differ)
                    print(f"{'not ok' if differ else 'ok'} - all off is {commit}'s source, {len(a)} files {' '.join(differ)}")
        mixes = 2 ** len(SWITCHES)
        print(f"{'not ok' if wrong else 'ok'} - {mixes} mixes of {len(SWITCHES)} switches, {wrong} wrong")
    return bool(wrong)


if __name__ == "__main__":
    os.umask(0o022)
    sys.exit(main())
