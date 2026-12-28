#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which SD card starts fastest: the same cold starts and reads for each, on one handheld over USB.

    cards.py run NAME --request card-request [--cycles 3] [--fresh] [--rest MINUTES] [--out DIR]
    cards.py table [--out DIR]

The card holds birdOS and is in the handheld, just switched on with the power button. `run` reads
that start, then switches the handheld off with its clock's alarm set to switch it on again, so
further starts need no hands. --fresh, for a card just written: its first start sets the card up
and is not counted. --rest leaves the card idle at the menu that long before the counted starts:
give every card the same. Each start keeps the chip's counter at the first instruction of our first
stage (entry_ms: how long the boot ROM waited for the card to wake is in it). Last it measures single reads with tools/bench/card-request.c
(--request is its AArch64 binary). Reads only; the card is not written by these measurements.
BIRD_USB_SLOT picks the handheld, as for bird-usb.sh.
"""
import argparse
import base64
import json
import os
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALARM_S = 60
ONE_READER = re.compile(r"^1 reader +(\d+) KB (in a row|scattered) *: each (\d+), ([\d.]+) MB/s", re.M)


def tool(env, default, *args, script=None, timeout=60, may_drop=False):
    result = subprocess.run([os.environ.get(env, default), *args], input=script, capture_output=True,
                            text=True, errors="replace", timeout=timeout,
                            stdin=subprocess.DEVNULL if script is None else None)
    if result.returncode and not may_drop:
        raise SystemExit(f"cards: {' '.join(args)[:60]}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def ssh(command, **more):
    return tool("BIRD_BENCH_USB", str(ROOT / "bird-usb.sh"), "ssh", command, **more)


def one_start(out):
    """The running boot's times, counted from the chip's reset."""
    directory = out / "boots"
    tool("BIRD_CARDS_BENCH", str(ROOT / "bird-bench.py"), "boot-sample", "--clock", "--out", str(directory),
         timeout=180)
    sample = json.loads((directory / "boot.jsonl").read_text().splitlines()[-1])
    metrics = sample["metrics"]
    values = {}
    if "counter_to_usable" in metrics:
        values["menu_ms"] = metrics["counter_to_usable"]
        if {"application_ready", "usable"} <= set(metrics):
            values["apps_ms"] = metrics["counter_to_usable"] + metrics["application_ready"] - metrics["usable"]
    facts = ssh("python3 -B /tmp/rom-facts.py")
    entry = re.search(r"^first stage entry ([\d.]+) ms", facts, re.M)
    if entry:
        values["entry_ms"] = float(entry[1])
    found = re.search(r"^first stage rom_tick \S+ = \S+: card identified ([\d.]+) ms", facts, re.M)
    if found and "first stage rom ticks rise in order" in facts:
        values["wake_ms"] = float(found[1])
    return values


def send(path, name):
    data = base64.b64encode(Path(path).read_bytes()).decode()
    ssh(f"base64 -d > /tmp/{name} && chmod +x /tmp/{name}", script=data)


def cycle(timeout):
    before = ssh("cat /proc/sys/kernel/random/boot_id").strip()
    ssh(f"echo 0 > /sys/class/rtc/rtc0/wakealarm; echo +{ALARM_S} > /sys/class/rtc/rtc0/wakealarm; "
        "exec /flash/bird/supervisor.sh --request-poweroff",
        may_drop=True)  # the link closes under the command
    print(f"Switched off. It comes back by itself in about {ALARM_S} s; if not in two minutes, press Power.",
          flush=True)
    sys.path.insert(0, str(ROOT))
    bench = __import__("importlib").import_module("bird-bench")
    bench.wait_for_boot(before, timeout)


def run(args):
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{args.name}.json"
    if path.exists():
        raise SystemExit(f"cards: {path} exists; give each card its own name")
    card = ssh("cd /sys/bus/mmc/devices/mmc0:* && grep . name manfid oemid date; cat /sys/block/mmcblk0/size")
    if args.fresh:
        ssh("sleep 45")  # the card is still being set up
    if args.rest:
        print(f"The card rests for {args.rest:g} minutes.", flush=True)
        time.sleep(args.rest * 60)
    starts = []
    for n in range(args.cycles):
        if n or args.fresh:
            args.wait_cycle(args.timeout)
        ssh("sleep 15")  # past the start's own late work
        send(ROOT / "kernel/uboot-fast/check/rom-facts.py", "rom-facts.py")  # /tmp is empty after a start
        start = one_start(args.out / args.name)
        start["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        starts.append(start)
        print(f"start {n + 1}: {starts[-1]}", flush=True)
    send(args.request, "card-request")
    reads = ssh("/tmp/card-request /dev/mmcblk0 8 200", timeout=300)
    result = {"name": args.name, "rest_min": args.rest, "card": card, "starts": starts,
              "reads": {f"{kb} KB {how}": [int(us), float(rate)]
                        for kb, how, us, rate in ONE_READER.findall(reads)}, "reads_text": reads}
    path.write_text(json.dumps(result, indent=1) + "\n")
    print(f"{path} written. Take the card out when the handheld is off.")


def table(args):
    cards = [json.loads(p.read_text()) for p in sorted(args.out.glob("*.json"))]
    if not cards:
        raise SystemExit(f"cards: nothing in {args.out}")

    def median(card, key):
        values = [s[key] for s in card["starts"] if key in s]
        return statistics.median(values) if values else None

    def show(value, places=0):
        return "-" if value is None else f"{value:.{places}f}"

    cards.sort(key=lambda c: (median(c, "apps_ms") is None, median(c, "apps_ms"), c["name"]))
    print(f"{'card':<20}{'apps ready':>12}{'menu':>8}{'first code':>12}{'wakes':>8}{'4 KB us':>9}{'128 KB MB/s':>13}{'starts':>8}")
    for c in cards:
        small = c["reads"].get("4 KB scattered")
        large = c["reads"].get("128 KB in a row")
        print(f"{c['name']:<20}{show(median(c, 'apps_ms')):>12}{show(median(c, 'menu_ms')):>8}"
              f"{show(median(c, 'entry_ms')):>12}{show(median(c, 'wake_ms')):>8}{show(small and small[0]):>9}"
              f"{show(large and large[1], 1):>13}{len(c['starts']):>8}")
    print("ms from the chip's reset, medians. Fastest to apps ready first.")
    for c in cards:
        each = " ".join(show(s.get("entry_ms"), 1) for s in c["starts"])
        print(f"{c['name']}: first code, start by start: {each} (rested {c.get('rest_min', 0):g} min)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("run")
    one.add_argument("name")
    one.add_argument("--request", type=Path, required=True)
    one.add_argument("--cycles", type=int, default=3)
    one.add_argument("--timeout", type=float, default=300)
    one.add_argument("--fresh", action="store_true")
    one.add_argument("--rest", type=float, default=0)
    for command in (one, commands.add_parser("table")):
        command.add_argument("--out", type=Path, default=ROOT / "kernel/work/cards")
    args = parser.parse_args(argv)
    if args.command == "table":
        return table(args)
    args.wait_cycle = cycle
    return run(args)


if __name__ == "__main__":
    main()
