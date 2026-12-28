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

GAME = ("game_first", "game_again", "start_game", "back", "press", "emu_cpu_ms_per_picture", "cpu_khz_mean",
        "game_cpu_khz", "game_gpu_mhz", "game_power_mw")


def film_rows(path, take):
    result = json.loads(Path(path).read_text())
    for span in result["measures"]:
        if span["status"] != "ok":
            print(f"{path}: {span['metric']} left out: {span.get('reason', 'review')}")
            continue
        yield {"metric": span["metric"], "value": span["ms"], "of": "ms", "source": "film",
               "take": take, "method": "film " + result["film"],
               "uncertainty_ms": span["uncertainty_ms"]}


# What a process is for, by its name, the same for every system. A name not
# here counts as another program; results.py prints the large ones to check.
PHYSICAL_KB = 2048 * 1024  # every RG34XX-SP
PROGRAMS = {
    "sound": ("pipewire", "pipewire-pulse", "wireplumber", "pulseaudio", "jackd", "bird-chime", "alsaloop"),
    "menu": ("bird-launcher", "emulationstation", "es-de", "mainui", "muxlaunch", "muxfrontend", "nextui",
             "minui", "dmenu.bin", "paperplane"),
    "network": ("wpa_supplicant", "iwd", "networkmanager", "connmand", "dhcpcd", "udhcpc", "udhcpd",
                "dnsmasq", "systemd-resolve", "systemd-network", "avahi-daemon", "ntpd", "chronyd", "smbd",
                "nmbd", "rclone", "syncthing", "tailscaled"),
    # Our own way in while measuring: left out of what a system is charged with.
    "link": ("sshd", "sshd-session", "sshd-auth", "dropbear", "sftp-server"),
}
CHECK_KB = 1024


def kind(name):
    name = name.lower()
    for group, names in PROGRAMS.items():
        # The kernel keeps 15 letters of a name.
        if any(name == known[:15] for known in names):
            return group
    return "programs"


def mem_rows(path):
    text = Path(path).read_text()
    info = {m[1]: int(m[2]) for m in re.finditer(r"^([A-Za-z_()]+):\s+(\d+)", text, re.M)}
    found = re.search(r"^in_use_kb (\d+)$", text, re.M)
    if not found:
        raise SystemExit(f"{path}: no in_use_kb; not the output of kit.sh mem")
    listed = text.split("-- pss_kb anon_kb", 1)
    procs = [(int(m[1]), int(m[2]), m[3]) for m in
             re.finditer(r"^(\d+) (\d+) \d+ (.+)$", listed[1], re.M)] if len(listed) > 1 else []
    in_use = int(found[1])
    link = sum(anon for _, anon, name in procs if kind(name) == "link")
    method = "kit.sh mem " + Path(path).name
    common = {"of": "MB", "source": "shell",
              "method": method + (", SSH test connection left out" if link else "")}

    def row(metric, kb):
        return dict(common, metric=metric, value=round(kb / 1024, 1))

    yield row("mem_in_use", in_use - link)
    # Beside it what the processes really hold: a kernel's kept-back reserve isn't in this one.
    held = re.search(r"^pss_total_kb (\d+)$", text, re.M)
    ours = sum(pss for pss, _, name in procs if kind(name) == "link")
    if held and int(held[1]) > ours:
        yield row("mem_processes", int(held[1]) - ours)

    need = ("MemTotal", "MemFree", "Active(file)", "Inactive(file)", "AnonPages", "Shmem",
            "SUnreclaim", "KernelStack", "PageTables")
    if not all(name in info for name in need):
        return
    cache = (info["Active(file)"] + info["Inactive(file)"]
             + info.get("KReclaimable", info.get("SReclaimable", 0)))
    # What the kernel counts as free or as cache and still won't promise: its reserve.
    reserve = max(info["MemFree"] + cache - info["MemAvailable"], 0)
    rest = in_use - reserve  # total - free - cache
    anon, shared = info["AnonPages"], info["Shmem"]
    kernel = info["SUnreclaim"] + info["KernelStack"] + info["PageTables"]
    split = {"sound": 0, "menu": 0, "network": 0, "link": 0, "programs": 0}
    for _, own, name in procs:
        split[kind(name)] += own
    listed_kb = sum(split.values())
    if listed_kb > anon:  # shares counted twice by a kernel that only says "Anonymous"
        split = {group: kb * anon // listed_kb for group, kb in split.items()}
    parts = {"reserve": reserve, "kernel": kernel, "drivers": max(rest - anon - shared - kernel, 0),
             "shared": shared}
    if procs:
        parts.update({group: split[group] for group in ("sound", "menu", "network", "programs")})
        # Program memory that no listed process shows.
        parts["programs"] += anon - sum(split.values())
    else:
        parts["unsplit"] = anon
    for name, kb in parts.items():
        yield row("mem_part_" + name, kb)
    # Shown apart, neither is in mem_in_use: our own connection and the cache given back.
    yield row("mem_link", split["link"])
    yield row("mem_cache", cache)
    yield row("mem_fixed", PHYSICAL_KB - info["MemTotal"])

    for pss, own, name in procs:
        if kind(name) == "programs" and own >= CHECK_KB:
            print(f"{path}: {name} ({own // 1024} MB) counted as another program")


def clock_rows(path, where):
    """One kit.sh clocks output, `where` "menu" or "game": (the governor, rows)."""
    text = Path(path).read_text()

    def one(name):
        found = re.search(rf"^{name} (\S+)$", text, re.M)
        return found[1] if found else None

    common = {"source": "shell", "method": "kit.sh clocks " + Path(path).name}
    rows = []
    clock = one("cpu_khz_resident") or one("cpu_khz_sampled")
    for metric, value, divisor, unit in ((f"{where}_cpu_khz", clock, 1, "kHz"),
                                         (f"{where}_gpu_mhz", one("gpu_hz_mean"), 1e6, "MHz"),
                                         (f"{where}_power_mw", one("battery_mw"), 1, "mW"),
                                         ("cpu_max_khz", one("cpu_max_khz"), 1, "kHz"),
                                         (f"{where}_cpu_mv", one("cpu_uv_mean"), 1000, "mV")):
        if value and float(value) > 0:
            rows.append(dict(common, metric=metric, of=unit, value=round(float(value) / divisor)))
    if not rows:
        raise SystemExit(f"{path}: not the output of kit.sh clocks")
    return one("governor"), rows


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
                 "console", "game", "emulator", "mem", "cpu", "process", "method", "clocks"):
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
    if args.clocks:
        where = "game" if args.game else "menu"
        governor, found = clock_rows(args.clocks, where)
        if governor:
            data["governor"] = governor
        rows += [dict(r, take=args.take) for r in found]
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
