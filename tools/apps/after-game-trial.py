#!/usr/bin/env python3
"""Do installed apps cost time on the way from a game back to the menu?

    after-game-trial.py run --open a,down,a [--blocks 12] [--returns 4]
    after-game-trial.py report DIR
    after-game-trial.py restore

On a computer, for one handheld over USB (BIRD_BENCH_USB names its wrapper).
`run` needs nobody. Half of the blocks have the apps, half have not, in the
order A B B A, each after a restart. A block opens the game with --open's
presses from the menu's first page, leaves it by itself and opens it again.
Before each exit bird-return-latency.py counts mounts, processes and memory, so
the report also says what the runs before left.

An app is taken away by its lines in Bird/apps/installed.tsv, nothing else. The
list as it was is kept on the handheld and put back at the end, or by
`restore`. Install the apps first, and don't open them: they must not be set up.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
APPS = "backup,cloud,romm,syncthing"
LIST = r'''
import os, sys
LIST, KEPT = "/storage/bird-data/Bird/apps/installed.tsv", "/storage/.config/after-game-trial.tsv"
HOMES = "/storage/.config/bird-apps/"

def write(path, text):
    with open(path + ".new", "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)
    os.sync()

def without(text, apps):
    lines = [l for l in text.splitlines()[1:-1] if l.split("\t")[1] not in apps]
    return "\n".join(["bird-apps 1", *lines, "end\t%d" % len(lines), ""])

def main(what, apps):
    if what == "restore":
        if os.path.exists(KEPT):
            write(LIST, open(KEPT).read())
            os.unlink(KEPT)
        return
    if not os.path.exists(KEPT):
        write(KEPT, open(LIST).read())
    text = open(KEPT).read()
    there = {l.split("\t")[1] for l in text.splitlines() if l.startswith("app\t")}
    if set(apps) - there:
        sys.exit("not installed: " + " ".join(sorted(set(apps) - there)))
    ready = [a for a in apps if os.path.exists(HOMES + a + "/auto")]
    if ready:
        sys.exit("already set up: " + " ".join(ready))
    write(LIST, text if what == "with" else without(text, apps))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2].split(","))
'''


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def order(blocks):
    return [("with", "without", "without", "with")[i % 4] for i in range(blocks)]


def run(args):
    bench, returns = load("bird-bench"), load("bird-return-latency")

    def put(what):
        bench.require_success(bench.usb("ssh", f"/usr/bin/python3 -B - {what} {args.apps}", script=LIST))
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        for number, arm in enumerate(order(args.blocks)):
            put(arm)
            before = bench.require_success(bench.usb("ssh", f"cat {bench.BOOT_ID}")).strip()
            bench.require_success(bench.usb("reboot"))
            bench.wait_for_boot(before, 90)
            print(f"block {number + 1} of {args.blocks}: {arm}", flush=True)
            if returns.main(["-n", str(args.returns), "--auto-exit", str(args.game), "--open", args.open,
                             "--rest", str(args.rest), "--out", str(args.out / f"{number:02d}-{arm}")]):
                raise SystemExit("a return is missing; the list is put back")
    finally:
        put("restore")
    report(args.out)


def report(directory):
    """First returns after a restart apart: nothing ran before them."""
    rows = {}
    for path in sorted(directory.glob("*-with*/return.jsonl")):
        for line in path.read_text().splitlines():
            record = json.loads(line)
            if record["kind"] == "return":
                rows.setdefault((record["index"] > 0, path.parent.name.partition("-")[2]), []).append(record)
    for (later, arm), records in sorted(rows.items()):
        print(f"\n{'later returns' if later else 'first after a restart'}, {arm} the apps, n={len(records)}")
        for step in ("provider", "cleanup", "supervisor", "menu"):
            values = [r[step] for r in records if r.get(step) is not None]
            if values:
                print(f"  {step:12} median {statistics.median(values):7.1f} ms   mean {statistics.mean(values):7.1f}"
                      f"   {min(values):.1f} to {max(values):.1f}")
        left = [r["left"] for r in records if r.get("left")]
        for key in left[0] if left else ():
            values = [r[key] for r in left]
            print(f"  {key:12} median {statistics.median(values):g}   {min(values)} to {max(values)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    trial = commands.add_parser("run")
    trial.add_argument("--open", required=True, help="presses from the first page to the running game")
    trial.add_argument("--apps", default=APPS)
    trial.add_argument("--blocks", type=int, default=12)
    trial.add_argument("--returns", type=int, default=4)
    trial.add_argument("--game", type=float, default=8, help="seconds in the game")
    trial.add_argument("--rest", type=float, default=12, help="seconds in the menu")
    trial.add_argument("--out", type=Path, default=ROOT / "kernel/work/bench/after-game")
    commands.add_parser("report").add_argument("out", type=Path)
    commands.add_parser("restore")
    args = parser.parse_args()
    if args.command != "report" and not {"BIRD_USB_SLOT", "BIRD_BENCH_USB"} & set(os.environ):
        raise SystemExit("name the handheld first: BIRD_USB_SLOT, or BIRD_BENCH_USB for its own wrapper")
    if args.command == "run":
        run(args)
    elif args.command == "report":
        report(args.out)
    else:
        bench = load("bird-bench")
        bench.require_success(bench.usb("ssh", "/usr/bin/python3 -B - restore x", script=LIST))


if __name__ == "__main__":
    sys.exit(main())
