#!/usr/bin/env python3
"""A finished build used like a person uses it (tools/walk), on the emulated handheld.

    check-walk.py [--keep DIR] [--only NAME,...] --tree FILE QEMU KERNEL BUSYBOX BUILD STORAGE

The arguments and the emulated card are those of check-first-press.py. FILE is what
`walk.py tree` wrote for the build's commit. walk-guest-docker.sh does all of it.

  menu    every page and every setting
  tools   every row that opens a program
  games   a game on each of three systems, twice, a switch between two, the lid and a low battery

Three machines at once, each with a card of its own. RetroArch's program is a stand-in
that counts how often its game was played, the board has no GPU and no game is heard. So
this shows what the menu, the shell, the saves' way and the programs do, not an emulator.
OUT of each walk is DIR/NAME.jsonl, and walk.py report reads it.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("first_press", HERE/"check-first-press.py")
fp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fp)

CASES = {"menu": "menu settings", "tools": "tools", "games": "games ingame sleep battery"}
GAMES = ("GB/Second.gb", "SNES/Press.sfc", "MD/Press.md")
REPORT = fp.REPORT[:fp.REPORT.index("wait_for 90 has")] + r"""
wait_for 90 has 'bird adopted persistent initramfs launcher\|bird accepted completed initramfs action' $LOG || end FAIL no shell took over
wait_for 60 [ -e /run/bird/application-contract-ready ] || end FAIL applications never ready
wait_for 120 [ -s /storage/bird-data/Bird/state/library.catalog ] || end FAIL no list of games
$B sleep 3
if [ $CASE = first ]; then menu || end FAIL no menu; end OK; fi
: >$D/out
$B tail -n +1 -f $D/out | $B sed -u 's/^/WALK /' >/dev/ttyS0 &
python3 -B $D/walk.py run $D/out --guest --shots $D/shots PARTS >$D/said 2>&1
code=$?
$B sleep 3
for f in $D/shots/fault-[1-6]-*; do
	[ -e "$f" ] || continue
	echo "SHOT ${f##*/}" >/dev/ttyS0; $B base64 "$f" >/dev/ttyS0; echo "SHOT end" >/dev/ttyS0
done
$B sed 's/^/LOG walk: /' $D/said >/dev/ttyS0
[ $code -le 1 ] && end OK || end FAIL walk.py ended with $code
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keep", type=Path, default=Path("walk-guest"), metavar="DIR")
    parser.add_argument("--only", default=",".join(CASES))
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--fill-qemu", default="qemu-system-aarch64")
    for name in ("qemu", "kernel", "busybox", "build", "storage"):
        parser.add_argument(name, type=lambda x: Path(x).resolve())
    options = parser.parse_args()
    wanted = options.only.split(",")
    if set(wanted)-set(CASES):
        parser.error(f"only these: {', '.join(CASES)}")
    keep = options.keep.resolve()
    keep.mkdir(parents=True, exist_ok=True)
    fp.Bench.more = {f"ROMS/{name}": bytes(32 << 10) for name in GAMES}

    def bench(name, parts):
        work = keep/name
        work.mkdir(exist_ok=True)
        shutil.rmtree(work/"added", ignore_errors=True)
        if name != "first" and not (work/"card-new").exists():
            subprocess.run(["cp", "--sparse=always", keep/"first/card-first", work/"card-new"], check=True)
        b = fp.Bench(options, work)
        fp.put(work/"added/check/report", REPORT.replace("PARTS", parts))
        fp.put(work/"added/check/walk.py", (fp.ROOT/"tools/walk/walk.py").read_bytes())
        fp.put(work/"added/check/tree.json", options.tree.read_bytes())
        b.check_files.update({"walk.py": "", "tree.json": ""})
        return b

    # The card's first start makes its folders and its list of games, once for all.
    b = bench("first", "")
    text = b.start("first", b.copy("new", "first"), "first")
    try:
        fp.fine(text)
    except AssertionError as problem:
        print(f"FAIL first: {problem}", *text.splitlines()[-40:], sep="\n")
        sys.exit(1)

    def walk(name):
        b = bench(name, CASES[name])
        text = b.start(name, b.copy("new", "walk"), name, limit=2400)
        lines = []
        for line in re.findall(r"^WALK (\{.*\})$", text, re.M):
            try:
                lines.append(json.dumps(json.loads(line)))
            except ValueError:    # the kernel spoke in between
                pass
        (keep/f"{name}.jsonl").write_text("\n".join(lines)+"\n")
        for shot, body in re.findall(r"^SHOT (fault\S+)\n(.*?)^SHOT end", text, re.M | re.S):
            try:
                (keep/f"{name}-{shot}").write_bytes(base64.b64decode(body))
            except ValueError:
                pass
        try:
            fp.fine(text)
        except AssertionError as problem:
            return f"{problem}"

    failed = False
    with ThreadPoolExecutor(3) as pool:
        for name, problem in zip(wanted, pool.map(walk, wanted)):
            print(f"=== {name}", flush=True)
            bad = subprocess.run([sys.executable, "-B", fp.ROOT/"tools/walk/walk.py", "report", keep/f"{name}.jsonl"]).returncode
            if problem:
                print(f"the machine: {problem}")
            failed |= bool(bad or problem)
    print("FAIL" if failed else "PASS")
    sys.exit(failed)


if __name__ == "__main__":
    main()
