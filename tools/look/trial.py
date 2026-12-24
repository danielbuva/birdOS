#!/usr/bin/env python3
"""Every look against our menu on A or B: time to a usable menu and to
applications ready, and memory, from memory, the card untouched, nobody's hands
needed.

usage: tools/look/trial.py BOOT PAYLOAD OUT [LOOK ...] [--rounds 8] [--minutes 1.5]
       tools/look/trial.py BOOT PAYLOAD OUT [LOOK ...] --archives   only make them
       --pack LOOK=ARG[,ARG] adds a look whose art is not in the repository.

BOOT, PAYLOAD, BIRD_USB_SLOT and BIRDJUMP_KO are kernel/uboot-fast/jump/trial.py's.
Run it from the commit BOOT's build was made from, so that every menu is from one
source; a look added after that commit waits for the next build. Without a LOOK,
every look in apps/ (app.tsv with a menu line). The arms: ours (BOOT's own early
archive), each look as built, each built with -DLOOK_ANIMATE_AFTER_APPS, and one
for every line "LABEL FLAG..." of tools/LOOK/trial-variants. A variant whose
archive is the look's own byte for byte is left out.

The order makes a run that is cut short still say something: first ours and every
look as built, three times; then the variants, three times; then everything up to
--rounds. Ours comes back after every eight arms, so that drift shows. Directions
alternate. --archives also prints how long that is. An arm whose start fails is
left out from then on; three failures in a row stop the run.

CC is the clang that build.sh uses. A stopped run goes on where it was when it is
given the same OUT. OUT/result.json has every start and the medians, OUT/result.md
the table, with how many starts each row stands on. Battery is not measured: that
needs a run unplugged by hand."""
import argparse
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "kernel/rocknix/provision"))
import themes

JUMP = ROOT / "kernel/uboot-fast/jump/trial.py"
FIRST = 3     # Rounds of the looks as built, then of the variants, before more of anything.
BETWEEN = 8   # Arms between two starts of ours.
# What build.sh of these looks needs besides the folder: art that is not in the repository.
PACKS = {"artbook": "PACK", "plumage": "PACK,CREDITS"}
AROUND = 1.0  # Minutes to send, start and leave a trial, besides --minutes. A guess.
# Column: (title, unit). The first three are bird-bench's boot metrics.
COLUMNS = {"usable": ("Usable menu", "ms"), "storage_ready": ("Card ready", "ms"),
           "application_ready": ("Applications ready", "ms"), "menu_kib": ("Menu memory", "KiB"),
           "available_kib": ("Memory free", "KiB"), "archive": ("Early archive", "bytes")}
# Run on the unit while the trial is up: the menu's own memory and what is free.
MEMORY = ("echo BIRDMEM $(awk '/^Pss:/{print $2}' /proc/$(pgrep -o bird-launcher)/smaps_rollup)"
          " $(awk '/^MemAvailable:/{print $2}' /proc/meminfo)")


def looks():
    return sorted(p.parent.name for p in (ROOT / "apps").glob("*/app.tsv")
                  if re.search(r"^menu\t", p.read_text(), re.M))


def variants(look):
    """(arm, flags) of one look."""
    found = [(look, ""), (f"{look}-after-apps", "-DLOOK_ANIMATE_AFTER_APPS")]
    extra = ROOT / "tools" / look / "trial-variants"
    for line in extra.read_text().splitlines() if extra.is_file() else ():
        if line.strip() and not line.startswith("#"):
            label, *flags = line.split()
            found.append((f"{look}-{label}", " ".join(flags)))
    return found


def archives(names, boot, out, packs=None):
    """arm: the early archive to start with. A look goes in as a chosen theme does."""
    own = boot / themes.ARCHIVE
    made = {"ours": own}
    for look in names:
        more = (packs or {}).get(look, [])
        if look in PACKS and not more:
            print(f"{look}: left out, it needs --pack {look}={PACKS[look]} (apps/{look}/README.md)")
            continue
        for arm, flags in variants(look):
            folder = out / "theme" / arm
            if not (folder / "early/menu").is_file():
                subprocess.run(["sh", ROOT / "apps" / look / "build.sh", folder, *more], check=True,
                               env={**os.environ, "BIRD_LOOK_FLAGS": flags})
            files = {p.name: p.read_bytes() for p in sorted((folder / "early").iterdir())}
            body = themes.with_theme(own.read_bytes(), files)
            if arm != look and look in made and body == made[look].read_bytes():
                print(f"{arm}: the same bytes as {look}, left out")
                continue
            made[arm] = out / f"{arm}.cpio.gz"
            made[arm].write_bytes(body)
    return made


def order(arms, built, rounds):
    """(arm, how often it has started before) for every start, the most telling first."""
    first = min(FIRST, rounds)
    variant = [a for a in arms if a != "ours" and a not in built]
    stages = [(built, range(first)), (variant, range(first)), (built + variant, range(first, rounds))]
    seen = {}
    for stage, numbers in stages:
        for n in numbers:
            row = stage if n % 2 == 0 else stage[::-1]
            for at in range(0, len(row), BETWEEN):
                for arm in ["ours", *row[at:at + BETWEEN]]:
                    seen[arm] = seen.get(arm, -1) + 1
                    yield arm, seen[arm]


def plan(arms, built, rounds, minutes):
    """What a full run costs, and when each look has had its first and third start."""
    starts = [arm for arm, _ in order(arms, built, rounds)]
    hours = lambda count: count * (minutes + AROUND) / 60
    once = max(starts.index(a) for a in built) + 1
    first = min(FIRST, rounds)
    third = max([i for i, a in enumerate(starts) if a in built and starts[:i + 1].count(a) == first]) + 1
    return (f"{len(starts)} starts of {len(arms)} arms, about {hours(len(starts)):.1f} h; every look as built once "
            f"after {hours(once):.1f} h, {first} times after {hours(third):.1f} h "
            f"(estimate: {AROUND:g} min around each start, never measured)")


def median(starts, arm, column):
    values = [s[column] for s in starts if s["arm"] == arm and s.get(column) is not None]
    return statistics.median(values) if values else None


def table(starts, made):
    """Medians, each with its difference from our menu."""
    lines = ["| Menu | Starts | " + " | ".join(f"{t} ({u})" for t, u in COLUMNS.values()) + " |",
             "| --- |" + " ---: |" * (len(COLUMNS) + 1)]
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
        count = sum(s["arm"] == arm for s in starts)
        lines.append(f"| {arm} | {count} | " + " | ".join(cells) + " |")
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
    parser.add_argument("--pack", action="append", default=[], metavar="LOOK=ARG[,ARG]",
                        help="what build.sh of a look with art of its own needs: " + " ".join(f"{k}={v}" for k, v in PACKS.items()))
    parser.add_argument("--archives", action="store_true")
    args = parser.parse_args()
    names = args.look or looks()
    if set(names) - set(looks()):
        parser.error("no such look; there are: " + " ".join(looks()))
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    packs = {}
    for given in args.pack:
        look, _, more = given.partition("=")
        packs[look] = [str(Path(a).resolve()) for a in more.split(",") if a]
    made = archives(names, args.boot, out, packs)
    for arm, path in made.items():
        print(f"{arm}: early archive {path.stat().st_size} bytes")
    built = [name for name in names if name in made]
    print(plan(list(made), built, args.rounds, args.minutes))
    if args.archives:
        return
    order_ = list(order(list(made), built, args.rounds))
    starts, broken, in_a_row, spent = [], set(), 0, []
    for number, (arm, again) in enumerate(order_):
        if arm in broken:
            continue
        run = out / f"{arm}.{again}"
        if not (run / "start.json").is_file():
            if run.exists():  # A stopped or failed start: keep it, take it again.
                run.rename(out / f"{run.name}.failed-{len(list(out.glob(run.name + '.failed-*')))}")
            began = time.time()
            try:
                one(args, run, made[arm])
            except subprocess.CalledProcessError:
                in_a_row += 1
                if arm == "ours" or in_a_row == 3:
                    raise SystemExit(f"{arm} failed to start, {in_a_row} in a row: look at {run}")
                broken.add(arm)
                print(f"{arm}: the start failed, left out from here (see {run})")
                continue
            in_a_row = 0
            spent.append(time.time() - began)
            left = len(order_) - number - 1
            print(f"start {number + 1} of {len(order_)}; about {left * statistics.mean(spent) / 3600:.1f} h left")
        starts.append({"arm": arm, **json.loads((run / "start.json").read_text())})
        (out / "result.json").write_text(json.dumps({"starts": starts, "failed": sorted(broken)}, indent=1) + "\n")
        (out / "result.md").write_text(table(starts, made))
    print(table(starts, made), end="")


if __name__ == "__main__":
    main()
