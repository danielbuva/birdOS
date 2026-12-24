#!/usr/bin/env python3
"""A look against our menu on A or B: time to a usable menu and to applications
ready, from memory, the card untouched, nobody's hands needed.

usage: tools/look/trial.py LOOK BOOT PAYLOAD OUT [--rounds 8]
       tools/look/trial.py LOOK BOOT PAYLOAD OUT --archives   only make them

BOOT, PAYLOAD and BIRDJUMP_KO are kernel/uboot-fast/jump/trial.py's. Run it from
the commit BOOT's build was made from, so that both menus are from one source.
Three arms, taken in alternating order: ours (BOOT's own early archive), the
look as it is, and the look built with -DLOOK_ANIMATE_AFTER_APPS. CC is the
clang that build.sh uses. OUT/result.json has every start and the medians."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kernel/rocknix/provision"))
import themes

JUMP = ROOT / "kernel/uboot-fast/jump/trial.py"
METRICS = ("usable", "storage_ready", "application_ready")
ARMS = (("look", ()), ("look-after-apps", ("-DLOOK_ANIMATE_AFTER_APPS",)))


def archives(look, boot, out):
    own = boot / themes.ARCHIVE
    made = {"ours": own}
    for arm, flags in ARMS:
        subprocess.run(["sh", ROOT / "tools/look/build.sh", look, out / arm, *flags], check=True)
        content = themes.with_theme(own.read_bytes(), {"menu": (out / arm / "bird-launcher-early").read_bytes()})
        made[arm] = out / f"{arm}.cpio.gz"
        made[arm].write_bytes(content)
    for arm, path in made.items():
        print(f"{arm}: early archive {path.stat().st_size} bytes")
    return made


def order(names, rounds):
    """Forwards and backwards in turn, so that drift counts for every arm alike."""
    for n in range(rounds):
        yield from names if n % 2 == 0 else names[::-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("look")
    for name in ("boot", "payload", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--rounds", type=int, default=8)
    parser.add_argument("--archives", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    made = archives(args.look, args.boot, args.out.resolve())
    if args.archives:
        return
    starts = []
    for number, arm in enumerate(order(list(made), args.rounds), 1):
        run = args.out / f"{number:02}-{arm}"
        subprocess.run([sys.executable, "-B", JUMP, args.boot, args.payload, run,
                        "--initrd", made[arm], "--sample"], check=True)
        sample = json.loads((run / "sample.json").read_text())
        starts.append({"arm": arm, **{m: sample["metrics"].get(m) for m in METRICS}})
        result = {"look": args.look, "starts": starts, "median": {
            a: {m: statistics.median(v) if (v := [s[m] for s in starts if s["arm"] == a and s[m] is not None])
                else None for m in METRICS} for a in made}}
        (args.out / "result.json").write_text(json.dumps(result, indent=1) + "\n")
    for arm, median in result["median"].items():
        print(arm, " ".join(f"{m}={median[m]}" for m in METRICS))


if __name__ == "__main__":
    main()
