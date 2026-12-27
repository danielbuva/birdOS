#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Put what was measured on one system into its results file (RESULTS.md).

  results.py results/NAME.json --system NAME --version V --unit C   make it
  results.py results/NAME.json --film take1.json take2.json ...    film.py read -o
  results.py results/NAME.json --mem mem.txt                       kit.sh mem
  results.py results/NAME.json --cpu cpu.txt --process retroarch --pictures 59.7 \\
             --console GB --game 2048 --emulator "gambatte 0.5"    kit.sh cpu
  results.py results/NAME.json --row start.stage.linux=900 --source log --method dmesg

Rows are added, and a film or output given again replaces its own rows. --console,
--game and --emulator go on the rows about a game.
"""

import argparse
import json
from pathlib import Path
import re

import chart

GAME = ("game_first", "game_again", "start_game", "back", "press", "emu_cpu_ms_per_picture", "cpu_khz_mean")


def film_rows(path, take):
    result = json.loads(Path(path).read_text())
    for span in result["measures"]:
        if span["status"] != "ok":
            print(f"{path}: {span['metric']} left out: {span.get('reason', 'review')}")
            continue
        yield {"metric": span["metric"], "value": span["ms"], "of": "ms", "source": "film",
               "take": take, "method": "film " + result["film"],
               "uncertainty_ms": span["uncertainty_ms"]}


def mem_rows(path):
    found = re.search(r"^in_use_kb (\d+)$", Path(path).read_text(), re.M)
    if not found:
        raise SystemExit(f"{path}: no in_use_kb; not the output of kit.sh mem")
    yield {"metric": "mem_in_use", "value": round(int(found[1]) / 1024, 1), "of": "MB",
           "source": "shell", "method": "kit.sh mem " + Path(path).name}
    # Beside it what the processes really hold: a kernel's kept-back reserve isn't in this one.
    held = re.search(r"^pss_total_kb (\d+)$", Path(path).read_text(), re.M)
    if held and int(held[1]):
        yield {"metric": "mem_processes", "value": round(int(held[1]) / 1024, 1), "of": "MB",
               "source": "shell", "method": "kit.sh mem " + Path(path).name}


def cpu_rows(path, process, pictures):
    text = Path(path).read_text()
    seconds = re.search(r"^seconds ([\d.]+)$", text, re.M)
    clock = re.search(r"^cpu_khz_mean (\d+)$", text, re.M)
    block = text.split("-- process:", 1)[-1].split("-- threads", 1)[0]
    spent = [int(m[1]) for m in re.finditer(r"^(\d+) \d+ \d+ (.+)$", block, re.M) if m[2] == process]
    if not seconds or not clock or not spent:
        raise SystemExit(f"{path}: no {process!r} in the output of kit.sh cpu")
    common = {"source": "shell", "method": "kit.sh cpu " + Path(path).name}
    yield dict(common, metric="emu_cpu_ms_per_picture", of="ms",
               value=round(sum(spent) / (float(seconds[1]) * pictures), 3))
    if int(clock[1]):
        yield dict(common, metric="cpu_khz_mean", of="kHz", value=int(clock[1]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    for name in ("system", "version", "unit", "date", "settings", "image", "sha256",
                 "console", "game", "emulator", "mem", "cpu", "process", "method"):
        parser.add_argument("--" + name)
    parser.add_argument("--film", nargs="+", default=[])
    parser.add_argument("--take", type=int, default=1, help="number of the first film or output")
    parser.add_argument("--pictures", type=float, help="pictures shown a second, counted in a film")
    parser.add_argument("--row", action="append", default=[], metavar="METRIC=VALUE")
    parser.add_argument("--source", default="log", choices=("film", "log", "shell"))
    args = parser.parse_args(argv)

    if args.file.exists():
        data = json.loads(args.file.read_text())
    else:
        if not (args.system and args.version and args.unit):
            parser.error("a new file needs --system, --version and --unit")
        data = {"format": 1, "rows": []}
    for name in ("system", "version", "unit", "date", "settings", "image", "sha256"):
        if getattr(args, name):
            data[name] = getattr(args, name)

    rows = []
    for n, path in enumerate(args.film):
        rows += film_rows(path, args.take + n)
    if args.mem:
        rows += mem_rows(args.mem)
    if args.cpu:
        if not (args.process and args.pictures and args.console and args.game and args.emulator):
            parser.error("--cpu needs --process, --pictures, --console, --game and --emulator")
        rows += [dict(r, take=args.take) for r in cpu_rows(args.cpu, args.process, args.pictures)]
    for given in args.row:
        metric, _, value = given.partition("=")
        if metric not in chart.UNITS or not args.method:
            parser.error(f"--row needs --method and a metric the graphs know, not {metric!r}")
        rows.append({"metric": metric, "value": float(value), "of": chart.UNITS[metric],
                     "source": args.source, "take": args.take, "method": args.method})
    for row in rows:
        if row["metric"] in GAME:
            for name in ("console", "game", "emulator"):
                if getattr(args, name):
                    row[name] = getattr(args, name)

    def identity(row):
        return tuple(row.get(k) for k in ("metric", "method", "take", "console", "game", "emulator"))
    new = {identity(row) for row in rows}
    data["rows"] = [row for row in data["rows"] if identity(row) not in new] + rows
    args.file.parent.mkdir(parents=True, exist_ok=True)
    args.file.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"{args.file}: {len(rows)} rows added, {len(data['rows'])} in all")


if __name__ == "__main__":
    main()
