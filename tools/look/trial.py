#!/usr/bin/env python3
"""Every look against our menu on A or B: time to a usable menu and to
applications ready, and memory, from memory, the card untouched, nobody's hands
needed.

usage: tools/look/trial.py BOOT PAYLOAD OUT [LOOK ...] [--rounds 8] [--minutes 1.5]
       tools/look/trial.py BOOT PAYLOAD OUT [LOOK ...] --archives   only make them

BOOT, PAYLOAD, BIRD_USB_SLOT and BIRDJUMP_KO are kernel/uboot-fast/jump/trial.py's.
Run it from the commit BOOT's build was made from, so that every menu is from one
source. Without a LOOK, every look there is. The arms: ours (BOOT's own early
archive), each look as built, each built with -DLOOK_ANIMATE_AFTER_APPS, and one
for every line "LABEL FLAG..." of tools/LOOK/trial-variants. They are taken in
alternating order. CC is the clang that build.sh uses. A stopped run goes on where
it was when it is given the same OUT. OUT/result.json has every start and the
medians, OUT/result.md the table. Battery is not measured: that needs a run
unplugged by hand."""
import argparse
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kernel/rocknix/provision"))
import themes

JUMP = ROOT / "kernel/uboot-fast/jump/trial.py"
# Column: (title, unit). The first three are bird-bench's boot metrics.
COLUMNS = {"usable": ("Usable menu", "ms"), "storage_ready": ("Card ready", "ms"),
           "application_ready": ("Applications ready", "ms"), "menu_kib": ("Menu memory", "KiB"),
           "available_kib": ("Memory free", "KiB"), "archive": ("Early archive", "bytes")}
# Run on the unit while the trial is up: the menu's own memory and what is free.
MEMORY = ("echo BIRDMEM $(awk '/^Pss:/{print $2}' /proc/$(pgrep -o bird-launcher)/smaps_rollup)"
          " $(awk '/^MemAvailable:/{print $2}' /proc/meminfo)")


def looks():
    return sorted(p.parent.name for p in (ROOT / "launcher").glob("*/look.h"))


def variants(look):
    """(arm, flags) of one look."""
    found = [(look, ""), (f"{look}-after-apps", "-DLOOK_ANIMATE_AFTER_APPS")]
    extra = ROOT / "tools" / look / "trial-variants"
    for line in extra.read_text().splitlines() if extra.is_file() else ():
        if line.strip() and not line.startswith("#"):
            label, *flags = line.split()
            found.append((f"{look}-{label}", " ".join(flags)))
    return found


def archives(names, boot, out):
    """arm: the early archive to start with. A look goes in as a chosen theme does."""
    own = boot / themes.ARCHIVE
    made = {"ours": own}
    for look in names:
        for arm, flags in variants(look):
            folder = out / "theme" / arm
            if not (folder / "early/menu").is_file():
                subprocess.run(["sh", ROOT / "apps" / look / "build.sh", folder], check=True,
                               env={**os.environ, "BIRD_LOOK_FLAGS": flags})
            files = {p.name: p.read_bytes() for p in sorted((folder / "early").iterdir())}
            made[arm] = out / f"{arm}.cpio.gz"
            made[arm].write_bytes(themes.with_theme(own.read_bytes(), files))
    return made


def order(names, rounds):
    """Forwards and backwards in turn, so that drift counts for every arm alike."""
    for n in range(rounds):
        yield from names if n % 2 == 0 else names[::-1]


def median(starts, arm, column):
    values = [s[column] for s in starts if s["arm"] == arm and s.get(column) is not None]
    return statistics.median(values) if values else None


def table(starts, made):
    """Medians, each with its difference from our menu."""
    lines = ["| Menu | " + " | ".join(f"{t} ({u})" for t, u in COLUMNS.values()) + " |",
             "| --- |" + " ---: |" * len(COLUMNS)]
    for arm, archive in made.items():
        cells = []
        for column in COLUMNS:
            value, ours = (archive.stat().st_size, made["ours"].stat().st_size) if column == "archive" \
                else (median(starts, arm, column), median(starts, "ours", column))
            if value is None:
                cells.append("not measured")
            elif arm == "ours" or ours is None:
                cells.append(f"{value:.0f}")
            else:
                cells.append(f"{value:.0f} ({value - ours:+.0f})")
        lines.append(f"| {arm} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def one(args, run, archive):
    """One start from memory, its boot sample and its memory."""
    said = subprocess.run([sys.executable, "-B", JUMP, args.boot, args.payload, run, "--initrd", archive,
                           "--sample", "--minutes", str(args.minutes), "--check", MEMORY],
                          check=True, stdout=subprocess.PIPE, text=True).stdout
    print(said, end="")
    sample = json.loads((run / "sample.json").read_text())
    start = {m: sample["metrics"].get(m) for m in ("usable", "storage_ready", "application_ready")}
    memory = re.search(r"^BIRDMEM (\d+) (\d+)$", said, re.M)
    if memory:
        start["menu_kib"], start["available_kib"] = map(int, memory.groups())
    (run / "start.json").write_text(json.dumps(start) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("boot", "payload", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("look", nargs="*")
    parser.add_argument("--rounds", type=int, default=8)
    parser.add_argument("--minutes", type=float, default=1.5,
                        help="how long each start stays up before it is read")
    parser.add_argument("--archives", action="store_true")
    args = parser.parse_args()
    names = args.look or looks()
    if set(names) - set(looks()):
        parser.error("no such look; there are: " + " ".join(looks()))
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    made = archives(names, args.boot, out)
    for arm, path in made.items():
        print(f"{arm}: early archive {path.stat().st_size} bytes")
    if args.archives:
        return
    starts = []
    for number, arm in enumerate(order(list(made), args.rounds), 1):
        run = out / f"{number:03}-{arm}"
        if not (run / "start.json").is_file():
            if run.exists():  # A stopped or failed start: keep it, take it again.
                run.rename(out / f"{run.name}.failed-{len(list(out.glob(run.name + '.failed-*')))}")
            one(args, run, made[arm])
        starts.append({"arm": arm, **json.loads((run / "start.json").read_text())})
        (out / "result.json").write_text(json.dumps({"starts": starts}, indent=1) + "\n")
        (out / "result.md").write_text(table(starts, made))
    print(table(starts, made), end="")


if __name__ == "__main__":
    main()
