#!/usr/bin/env python3
"""Starts of two or more kernels from memory, in turn, and what each start is like.

usage: arms.py REPO PAYLOAD OUT --arm NAME=BOOT[,KERNEL] --arm NAME=BOOT[,KERNEL] ... [--rounds 10]
       arms.py --report OUT

REPO is a birdOS checkout, BOOT a build's boot/ tree that lies on the card (kernel/uboot-fast/jump/beside.py
put), KERNEL another kernel for it. The first arm is the control. PAYLOAD, BIRD_USB_SLOT and BIRDJUMP_KO are
trial.py's. Every other round runs backwards. A stopped run goes on where it was. A failed start ends the run,
nothing is tried a second time.

OUT/names-ARM.txt has every name in /sys and /dev of the arm's first start, and --report compares them.
"""
import argparse, json, re, statistics, subprocess, sys
from pathlib import Path

TIMES = ("usable", "storage_ready", "application_ready")
NAMES = ("ls -lR --time-style=+ /sys 2>/dev/null | sed 's/^/SYS /'; ls -lR --time-style=+ /dev 2>/dev/null | sed 's/^/DEV /';"
         " for f in /sys/class/*/*/dev /sys/block/*/dev; do echo \"NUM $f $(cat $f)\"; done; cat /proc/modules | sed 's/^/MOD /'")
# Handed out in turn since build 20, so they differ from start to start. Nothing of ours uses them.
TURNS = re.compile(r"(hwmon|wakeup|regulator\.|usb_device|loop|zram|dm-|event_source/)\d+")


def names(text):
    """{path: (kind and mode, link)} and {device: number}."""
    found, numbers, top = {}, {}, ""
    for line in text.replace("\r", "").split("\n"):
        kind, _, rest = line.partition(" ")
        if kind == "NUM" and rest.count(" ") == 1:
            numbers.update([rest.split(" ")])
        elif kind in ("SYS", "DEV"):
            entry = re.match(r"([bcdlps-][rwxsStT-]{9})\S* +\d+ +\S+ +\S+ +(?:\d+, *\d+|\d+) +(.*)$", rest)
            if entry:
                name, _, link = entry[2].partition(" -> ")
                found.setdefault(TURNS.sub(r"\1N", f"{top}/{name.strip()}"), set()).add((entry[1], TURNS.sub(r"\1N", link)))
            elif rest.startswith("/") and rest.endswith(":"):
                top = rest[:-1]
    return found, numbers


def compare(control, trial):
    (a, na), (b, nb) = names(control), names(trial)
    print(f"  {len(a)} names against {len(b)}")
    for title, some in (("missing", a.keys() - b.keys()), ("new", b.keys() - a.keys()),
                        ("other kind, mode or link", {k for k in a.keys() & b.keys() if a[k] != b[k]})):
        tops = sorted(k for k in some if k.rsplit("/", 1)[0] not in some)
        print(f"  {title}: {len(some)}" + "".join(f"\n    {t}" for t in tops[:40]))
    print("  device numbers that differ:", {k: (na.get(k), nb.get(k)) for k in na.keys() | nb.keys() if na.get(k) != nb.get(k)} or "none")


def report(out):
    arms = json.loads((out / "arms.json").read_text())
    base = {}
    for arm in arms:
        starts = [json.loads(p.read_text())["metrics"] for p in sorted(out.glob(f"[0-9]*-{arm}/sample.json"))]
        print(f"{arm}: {len(starts)} starts")
        for m in TIMES:
            values = [s[m] for s in starts if s.get(m) is not None]
            if values:
                middle = statistics.median(values)
                print(f"  {m:18} {middle:8.1f} [{min(values):.1f} to {max(values):.1f}] n={len(values)}  {middle - base.setdefault(m, middle):+.1f}")
    first = out / f"names-{arms[0]}.txt"
    for arm in arms[1:]:
        if first.is_file() and (out / f"names-{arm}.txt").is_file():
            print(f"names in /sys and /dev, {arm} against {arms[0]}")
            compare(first.read_text(errors="replace"), (out / f"names-{arm}.txt").read_text(errors="replace"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--arm", action="append", default=[])
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report:
        return report(args.report)
    if len(args.paths) != 3 or len(args.arm) < 2:
        parser.error("REPO PAYLOAD OUT and two arms are needed")
    repo, payload, out = args.paths
    arms = {name: files.split(",") for name, _, files in (a.partition("=") for a in args.arm)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "arms.json").write_text(json.dumps(list(arms)))
    for n in range(args.rounds):
        for arm in list(arms)[::-1 if n % 2 else 1]:
            run, listed = out / f"{n:02}-{arm}", out / f"names-{arm}.txt"
            if (run / "sample.json").is_file():
                continue
            if run.exists():
                raise SystemExit(f"{run} is there without a sample: that start failed. Look at it first.")
            boot, *kernel = arms[arm]
            command = [sys.executable, "-B", repo / "kernel/uboot-fast/jump/trial.py", boot, payload, run, "--sample", "--minutes", "0.5"]
            command += ["--kernel", kernel[0]] if kernel else []
            command += ["--check", NAMES] if not listed.is_file() else []
            said = subprocess.run(command, stdout=subprocess.PIPE, text=True, errors="replace")
            print(*[l for l in said.stdout.split("\n") if l and l[:4] not in ("SYS ", "DEV ", "NUM ", "MOD ")], sep="\n", flush=True)
            if said.returncode:
                raise SystemExit(f"{run} failed")
            if "--check" in command:
                listed.write_text(said.stdout)
    report(out)


if __name__ == "__main__":
    main()
