#!/usr/bin/env python3
"""The benchmark's graphs. Nothing is typed by hand.

  chart.py --join bench.json results/*.json     put every system in one file
  chart.py bench.json -o DIR [--png]            draw every graph from that file
  chart.py runs.jsonl -o start.svg [--dark] [--png]   only the start, from a run log

From one file (format in tools/bench/RESULTS.md) come five sets, light and dark:

  start    one stacked bar per system, from the press to a menu that reacts, by film
  boot     the boot alone, by each system's own marks: loader, Linux, menu
  games    opening a game, leaving it, button to changed picture
  cpu      processor time per picture for each emulator, with the clock
  memory   memory in use at the menu, storage used, size of the image

A set that is too tall for a phone goes on in start-2, games-2 and so on. Values are
the median of the takes. What nobody measured says so and has no bar. A file with
"sample": true holds made-up numbers, and every picture says that too.

The run log draws the films' marks for one handheld, from the press of the power button:

  start_light          press to the power light
  start_first_picture  press to the first picture
  start                press to the complete menu
  hold                 the power chip's hold time, where it was read

Where a system has a shell, rows "start.stage.*" (its own marks, from the chip's
clock) add a second, thin bar under its film bar.

--png also writes pictures. It needs Playwright or rsvg-convert.
"""

import argparse
import json
import math
import pathlib
import shutil
import statistics
import subprocess
import sys
from xml.sax.saxutils import escape

# What every system's film shows. One color means one thing on every bar.
FILM = {
    "hold": ("Power button held until the chip switches on", "#94a3b8"),
    "to_light": ("Switched on to the power light", "#6366f1"),
    "to_picture": ("Power light to the first picture", "#0d9488"),
    "to_menu": ("First picture to the complete menu", "#22c55e"),
    "unsplit": ("Press to the menu, not split", "#64748b"),
}
# A system's own marks, as far as it has them.
INSIDE = {
    "first_stage": ("first stage", "#6366f1"),
    "uboot": ("U-Boot", "#a78bfa"),
    "kernel_read": ("kernel read", "#0d9488"),
    "initramfs": ("initramfs", "#eab308"),
    "dtb_early": ("device tree", "#94a3b8"),
    "before_linux": ("before Linux, not split", "#64748b"),
    "linux": ("Linux", "#3b82f6"),
    "menu": ("menu program", "#22c55e"),
}
MEASURES = ("start_light", "start_first_picture", "start", "hold")
WIDTH, PAD = 1080, 48


def median(values):
    return statistics.median(values) if values else None


def film_stages(values):
    """Cut the press-to-menu time at the marks the film has; they add up to it."""
    total = median(values.get("start"))
    hold = median(values.get("hold"))
    marks = [("to_light", median(values.get("start_light"))),
             ("to_picture", median(values.get("start_first_picture"))),
             ("to_menu", total)]
    if any(at is None for _, at in marks):
        return [("unsplit", total)]
    stages, last = [], 0.0
    if hold is not None:
        stages.append(("hold", hold))
        last = hold
    for name, at in marks:
        if at < last:
            raise SystemExit(f"{name} ends at {at} ms, before the mark at {last} ms")
        stages.append((name, at - last))
        last = at
    return stages


def systems(path):
    found = {}
    for line in pathlib.Path(path).read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        metric = row.get("metric", "")
        if metric not in MEASURES and not metric.startswith("start.stage."):
            continue
        entry = found.setdefault((row["system"], row["version"], row["unit"]),
                                 {"film": {}, "inside": {}})
        if metric in MEASURES:
            entry["film"].setdefault(metric, []).append(float(row["value"]))
        else:
            stage = metric.removeprefix("start.stage.")
            if stage not in INSIDE:
                raise SystemExit(f"unknown stage {stage!r}")
            entry["inside"].setdefault(stage, []).append(float(row["value"]))
    if not found:
        raise SystemExit(f"{path}: no start measures")
    units = {key[2] for key in found}
    if len(units) > 1:
        raise SystemExit(f"more than one handheld in one picture: {sorted(units)}")
    result = []
    for (system, version, unit), entry in found.items():
        if "start" not in entry["film"]:
            raise SystemExit(f"{system}: no filmed start; marks alone can't be compared")
        result.append({
            "system": system, "version": version, "unit": unit,
            "takes": len(entry["film"]["start"]),
            "film": film_stages(entry["film"]),
            "inside": [(k, median(entry["inside"][k])) for k in INSIDE if k in entry["inside"]],
        })
    return sorted(result, key=lambda s: sum(ms for _, ms in s["film"]))


def draw(found, dark):
    back, text, dim = (("#000000", "#ffffff", "#a1a1a6") if dark else
                       ("#ffffff", "#111111", "#5f5f66"))
    scale = max(max(sum(ms for _, ms in s[part]) for part in ("film", "inside"))
                for s in found)
    out, y = [], 90

    def write(x, at, words, size=30, color=text, weight=400, anchor="start"):
        out.append(f'<text x="{x}" y="{at}" font-size="{size}" fill="{color}" '
                   f'font-weight="{weight}" text-anchor="{anchor}">{escape(words)}</text>')

    def bar(stages, colors, height):
        x = float(PAD)
        for key, ms in stages:
            width = (WIDTH - 2 * PAD) * ms / scale
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="{height}" '
                       f'fill="{colors[key][1]}"/>')
            x += width

    write(PAD, y, "Power button to menu", size=54, weight=700)
    y += 46
    used = [k for k in FILM if any(k == key for s in found for key, _ in s["film"])]
    for key in used:
        out.append(f'<circle cx="{PAD + 12}" cy="{y - 10}" r="12" fill="{FILM[key][1]}"/>')
        write(PAD + 40, y, FILM[key][0])
        y += 42
    y += 40
    for system in found:
        total = sum(ms for _, ms in system["film"])
        write(PAD, y, system["system"], size=40, weight=700)
        write(WIDTH - PAD, y, f"{total:,.0f} ms", size=40, weight=700, anchor="end")
        y += 36
        write(PAD, y, f"{system['version']}, median of {system['takes']}", size=26, color=dim)
        y += 18
        bar(system["film"], FILM, 56)
        y += 92
        write(PAD, y, " · ".join(f"{ms:,.0f}" for _, ms in system["film"]) + " ms", size=28)
        y += 22
        if system["inside"]:
            bar(system["inside"], INSIDE, 18)
            y += 54
            write(PAD, y, "Its own marks, from the chip's reset, to the menu in memory:",
                  size=24, color=dim)
            line = ""
            for key, ms in system["inside"]:
                part = f"{INSIDE[key][0]} {ms:,.0f}"
                if line and len(line) + len(part) > 68:
                    y += 32
                    write(PAD, y, line, size=24, color=dim)
                    line = ""
                line = f"{line} · {part}" if line else part
            y += 32
            write(PAD, y, line + " ms", size=24, color=dim)
        y += 70
    height = y
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
            f'viewBox="0 0 {WIDTH} {height}" font-family="-apple-system, Inter, Helvetica, '
            f'Arial, sans-serif"><rect width="100%" height="100%" fill="{back}"/>')
    return head + "".join(out) + "</svg>\n", height


# ---- Every graph from one file ----

# A phone shows a picture about 390 points wide, so 32 here is about 11.5 there.
SMALL, NORMAL, HEAD, TITLE = 32, 36, 42, 60
RIGHT = WIDTH - PAD
TALLEST = 2480  # about one phone screen at full width
THEMES = {
    "light": {"back": "#ffffff", "text": "#191919", "dim": "#5f5f5f", "line": "#c2c2c2",
              "gray": "#8a8a8a", "stages": ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#8b5cf6"),
              "steps": ("#84b9f3", "#519ced", "#257de0", "#1b64be", "#0e3d7e"),
              "sample": "#b3261e", "on_sample": "#ffffff"},
    "dark": {"back": "#191919", "text": "#efefef", "dim": "#a8a8a8", "line": "#5a5a5a",
             "gray": "#858585", "stages": ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#9b6ef3"),
             "steps": ("#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7"),
             "sample": "#ffb4ab", "on_sample": "#191919"},
}
MISSING = "not measured"
# The film's marks in the order they happen, and the stage that ends at each.
STAGES = (
    ("hold", "Button held"),
    ("start_light", "To power light"),
    ("start_first_picture", "To first picture"),
    ("start_logo", "To logo"),
    ("start", "To full menu"),
    ("start_usable", "To menu reacting"),
)
# The boot alone, from the chip's reset. Systems split the part before Linux differently:
# its sum is what compares, and its steps are named below it where a system has them.
STEPS = {"first_stage": "First stage", "uboot": "U-Boot", "kernel_read": "Kernel read",
         "initramfs": "Initramfs", "dtb_early": "Device tree", "before_linux": "Rest"}
BOOT = (
    ("Loader", tuple(STEPS)),
    ("Linux", ("linux",)),
    ("Menu", ("menu",)),
)
# The parts of the memory in use; together they are its sum.
PARTS = {"reserve": "Kept free on purpose", "kernel": "Kernel's tables", "drivers": "Drivers and the rest",
         "sound": "Sound", "menu": "Menu", "network": "Network", "programs": "Other programs",
         "shared": "Shared memory", "unsplit": "Programs, not told apart"}
# The overview has six colors: these parts share one.
GROUPS = (("Kept free on purpose", ("reserve",)), ("Kernel and drivers", ("kernel", "drivers")),
          ("Sound", ("sound",)), ("Menu", ("menu",)), ("Network", ("network",)),
          ("Other programs", ("programs", "shared", "unsplit")))
# What the speed numbers were taken at.
CLOCKS = (("menu_cpu_khz", "Processor clock at the menu", "kHz"), ("game_cpu_khz", "Processor clock in a game", "kHz"),
          ("cpu_max_khz", "Highest processor clock allowed", "kHz"), ("menu_gpu_mhz", "Graphics clock at the menu", "MHz"),
          ("game_gpu_mhz", "Graphics clock in a game", "MHz"), ("menu_cpu_mv", "Processor voltage at the menu", "mV"),
          ("game_cpu_mv", "Processor voltage in a game", "mV"), ("menu_power_mw", "Battery power at the menu", "mW"),
          ("game_power_mw", "Battery power in a game", "mW"))
# Every measure the graphs draw, and the unit it has to come in.
UNITS = dict({name: "ms" for name, _ in STAGES}, game_first="ms", game_again="ms", start_game="ms", back="ms",
             press="ms", mem_in_use="MB", mem_processes="MB",
             mem_link="MB", mem_cache="MB", mem_fixed="MB", **{f"mem_part_{n}": "MB" for n in PARTS}, storage_used="MB", image_size="MB",
             emu_cpu_ms_per_picture="ms", cpu_khz_mean="kHz",
             **{name: unit for name, _, unit in CLOCKS},
             **{f"start.stage.{name}": "ms" for name in INSIDE})
LONGEST_NAME = 28


def load(path):
    """The one file, checked. Wrong or mixed-up data stops here, not on a graph."""
    data = json.loads(pathlib.Path(path).read_text())
    if not isinstance(data, dict) or not isinstance(data.get("systems"), list):
        raise SystemExit(f"{path}: not a file of all systems; make one with --join")
    if data.get("format") != 1:
        raise SystemExit(f"{path}: format {data.get('format')!r}, this reads 1")
    if not isinstance(data.get("sample"), bool):
        raise SystemExit(f'{path}: say "sample": true for made-up numbers or false for real ones')
    if not data["systems"]:
        raise SystemExit(f"{path}: no systems")
    found, units, unknown = [], set(), {}
    names = [entry["system"] for entry in data["systems"]]
    for entry in data["systems"]:
        name = entry["system"]
        if names.count(name) > 1:
            name = f"{name} {entry['version']}"
        if len(name) > LONGEST_NAME:
            raise SystemExit(f"{name}: longer than {LONGEST_NAME} letters, which a phone can't show")
        if name in [other["name"] for other in found]:
            raise SystemExit(f"{name}: in the file twice")
        units.add(entry["unit"])
        values, blank = {}, set()
        for row in entry["rows"]:
            metric, value = row["metric"], row["value"]
            if metric.startswith("start.stage.") and metric not in UNITS:
                raise SystemExit(f"{name}: unknown stage {metric}; its boot would look shorter")
            if metric not in UNITS:
                unknown.setdefault(metric, set()).add(name)
                continue
            if row["of"] != UNITS[metric]:
                raise SystemExit(f"{name}: {metric} is in {row['of']}, not {UNITS[metric]}")
            if value is None:
                blank.add(metric)
                continue
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0
                    # A part of the memory can really be nothing.
                    or value == 0 and not metric.startswith(("mem_part_", "mem_link"))):
                raise SystemExit(f"{name}: {metric} is {value!r}. A measure nobody took has no row")
            where = (row.get("console"), row.get("game"), row.get("emulator"))
            values.setdefault(metric, {}).setdefault(where, []).append(float(value))
        found.append({"name": name, "values": values, "blank": blank, "governor": entry.get("governor")})
    if len(units) > 1:
        raise SystemExit(f"more than one handheld in one picture: {sorted(units)}")
    return {"systems": found, "unknown": unknown,
            "sample": data["sample"] or any(e.get("sample") for e in data["systems"])}


def join(paths, out):
    entries = [json.loads(pathlib.Path(path).read_text()) for path in paths]
    for path, entry in zip(paths, entries):
        if entry.get("format") != 1 or "rows" not in entry:
            raise SystemExit(f"{path}: not a results file of format 1")
    data = {"format": 1, "sample": any(entry.get("sample", False) for entry in entries),
            "systems": entries}
    pathlib.Path(out).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


# How wide letters are for their size, in Inter. Other sans-serif fonts are about as wide.
LETTERS = {c: width for letters, width in (
    ("ijltI!',.:;`|", .31), ("1fr()/[]{} ", .4), ("s\"*-?^_·", .5), ("2356789abcdeghknopquvxyzEFJLZ", .61),
    ("04ABDKPRSTVXY#$&+<=>~", .69), ("wCGHNOQU", .77), ("mM…", .9), ("W%@", 1.0)) for c in letters}


def text_width(words, size, weight=400):
    """A little over, so that nothing runs into its neighbor in a wider font."""
    wide = sum(LETTERS.get(c, .69 if c < "\u0250" else 1.02) for c in words)
    return size * wide * (1.12 if weight > 500 else 1.06)


def fit(words, size, room, weight=400):
    if text_width(words, size, weight) <= room:
        return words
    while words and text_width(words + "…", size, weight) > room:
        words = words[:-1]
    return words.rstrip() + "…"


def wrap(words, size, room, weight=400):
    lines = [""]
    for word in words.split():
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and text_width(longer, size, weight) > room:
            lines.append(word)
        else:
            lines[-1] = longer
    return [fit(line, size, room, weight) for line in lines]


def style(biggest, unit):
    """(divisor, unit): one unit for a whole panel, so that its numbers compare at a glance."""
    if unit == "ms" and biggest >= 1000:
        return 1000, "s"
    return (1e6, "GHz") if unit == "kHz" else (1, unit)


def number(value, how):
    divisor, unit = how
    value /= divisor
    places = 2 if unit in ("s", "GHz") or value < 1 else 1 if unit == "ms" and value < 50 else 0
    # A small value must not round down to a zero, which would read as nothing.
    return f"<0.01 {unit}" if value < 0.005 else f"{value:,.{places}f} {unit}"


def cells(system, metric, console=None, game=None):
    """The takes of one measure for one console and game, for each emulator."""
    return {emulator: takes for (c, g, emulator), takes in system["values"].get(metric, {}).items()
            if (c, g) == (console, game)}


def summary(takes):
    return (statistics.median(takes), min(takes), max(takes)) if takes else None


class Page:
    """One picture. Blocks go below each other; `said` keeps its words for screen readers."""

    def __init__(self, theme, sample):
        self.color, self.sample, self.out, self.y, self.said = THEMES[theme], sample, [], 0, []

    def text(self, x, words, size=SMALL, color="text", weight=400, anchor="start", at=None):
        self.out.append(f'<text x="{x:.1f}" y="{self.y if at is None else at:.1f}" '
                        f'font-size="{size}" fill="{self.color[color]}" font-weight="{weight}" '
                        f'text-anchor="{anchor}">{escape(words)}</text>')

    def named(self, name, more, size, room):
        """A system's name in bold, with its emulator after it."""
        name = fit(name, size, room, 700)
        room -= text_width(name, size, 700) + 16
        more = fit(more or "", SMALL, room) if room > 120 else ""
        self.out.append(f'<text x="{PAD}" y="{self.y:.1f}" font-size="{size}" font-weight="700" '
                        f'fill="{self.color["text"]}">{escape(name)}<tspan dx="16" '
                        f'font-size="{SMALL}" font-weight="400" fill="{self.color["dim"]}">'
                        f'{escape(more)}</tspan></text>')

    def paragraph(self, words, size=SMALL, color="dim", step=42):
        for line in wrap(words, size, RIGHT - PAD):
            self.y += step
            self.text(PAD, line, size, color)

    def rect(self, x, y, width, height, fill, round_end=False):
        radius = min(6, width / 2) if round_end else 0
        if radius:  # square where it starts, round where the value is
            shape = (f"M{x:.1f} {y:.1f}h{width - radius:.1f}q{radius:.1f} 0 {radius:.1f} {radius:.1f}"
                     f"v{height - 2 * radius:.1f}q0 {radius:.1f} {-radius:.1f} {radius:.1f}"
                     f"h{radius - width:.1f}z")
            self.out.append(f'<path class="bar" d="{shape}" fill="{fill}"/>')
        else:
            self.out.append(f'<rect class="bar" x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" '
                            f'height="{height}" fill="{fill}"/>')

    def head(self, title, notes):
        self.y = PAD
        if self.sample:
            self.out.append(f'<rect x="{PAD}" y="{self.y}" width="{RIGHT - PAD}" height="64" '
                            f'rx="10" fill="{self.color["sample"]}"/>')
            self.text(WIDTH / 2, "SAMPLE: made-up numbers", 40, "on_sample", 700, "middle",
                      self.y + 46)
            self.y += 84
        for line in wrap(title, TITLE, RIGHT - PAD, 700):
            self.y += 62
            self.text(PAD, line, TITLE, weight=700)
        if notes:
            self.y += 6
            self.paragraph(notes)

    def legend(self, entries):
        self.y += 60
        x = PAD
        for fill, words in entries:
            need = 46 + text_width(words, SMALL)
            if x > PAD and x + need > RIGHT:
                x, self.y = PAD, self.y + 48
            self.out.append(f'<rect x="{x:.1f}" y="{self.y - 26:.1f}" width="30" height="30" rx="5" '
                            f'fill="{fill}"/>')
            self.text(x + 46, words)
            x += need + 28

    def value(self, x, words, at, weight=600):
        self.text(x, words, NORMAL, weight=weight, at=at)

    def missing(self, x, at, words=MISSING):
        self.out.append(f'<text x="{x:.1f}" y="{at:.1f}" font-size="{SMALL}" font-style="italic" '
                        f'fill="{self.color["dim"]}">{escape(words)}</text>')

    def span(self, low, high, middle):
        """Lowest to highest take."""
        if high - low < 5:
            return
        self.out.append(f'<path class="span" d="M{low:.1f} {middle}H{high:.1f}M{low:.1f} '
                        f'{middle - 7}v14M{high:.1f} {middle - 7}v14" fill="none" '
                        f'stroke="{self.color["back"]}" stroke-width="7"/>'
                        f'<path d="M{low:.1f} {middle}H{high:.1f}M{low:.1f} {middle - 7}v14'
                        f'M{high:.1f} {middle - 7}v14" fill="none" stroke="{self.color["text"]}" '
                        f'stroke-width="3"/>')

    def svg(self, title):
        height = math.ceil(self.y + PAD)
        behind = ""
        if self.sample:  # large and faint behind the bars, so that a cut-out says it too
            behind = "".join(
                f'<text x="{WIDTH / 2}" y="{y}" font-size="200" font-weight="800" '
                f'text-anchor="middle" fill="{self.color["text"]}" fill-opacity="0.07" '
                f'transform="rotate(-18 {WIDTH / 2} {y})">SAMPLE</text>'
                for y in range(520, height, 420))
        said = ("Sample, made-up numbers. " if self.sample else "") + " ".join(self.said)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
                f'viewBox="0 0 {WIDTH} {height}" role="img" font-family="-apple-system, Inter, '
                f'Helvetica, Arial, sans-serif"><title>{escape(title)}</title>'
                f'<desc>{escape(said)}</desc><defs><pattern id="unknown" width="14" height="14" '
                f'patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" '
                f'height="14" fill="{self.color["gray"]}" fill-opacity="0.55"/></pattern></defs>'
                f'<rect width="100%" height="100%" fill="{self.color["back"]}"/>{behind}'
                f'{"".join(self.out)}</svg>\n')


# ---- The start ----

# Not every system shows one: without the mark nothing is missing.
OPTIONAL = {"start_logo"}


def start_of(system):
    """[(stage, from, to)], the last mark reached, and whether that is a menu that reacts."""
    marks = {name: median(cells(system, name).get(None)) for name, _ in STAGES}
    early = None
    if marks["start_usable"] and marks["start"] and marks["start_usable"] < marks["start"]:
        early, marks["start"] = marks["start"], None
    stages, last, before = [], 0.0, -1
    for index, (name, _) in enumerate(STAGES):
        at = marks[name]
        if at is None:
            if name in OPTIONAL:
                before += before == index - 1
            continue
        if at < last:
            raise SystemExit(f"{system['name']}: {name} is at {at:g} ms, before the mark at {last:g} ms")
        skipped = index - before > 1
        if early and name == "start_usable" and marks["start_first_picture"]:
            index, skipped = index - 1, False  # it reacts while the menu is still filling
        stages.append((None if skipped else index, last, at))
        last, before = at, index
    return {"name": system["name"], "stages": stages, "end": last, "missing": [], "steps": [],
            "one_part": False, "whole": marks["start_usable"] is not None, "early": early}


def boot_of(system):
    """The same for the boot alone. A part is its marks added up, or unknown if one of them is."""
    def one(name):
        return median(cells(system, f"start.stage.{name}").get(None))

    stages, missing, steps, last = [], [], [], 0.0
    for index, (_, names) in enumerate(BOOT):
        known = {name: one(name) for name in names if one(name) is not None}
        whole = bool(known) and not any(f"start.stage.{name}" in system["blank"] for name in names)
        if index == 0:  # a first stage or U-Boot alone is not the whole way to Linux
            whole = whole and ("before_linux" in known or {"first_stage", "uboot"} <= set(known))
        if not whole:
            missing.append(index)
            continue
        if index == 0 and len(known) > 1:
            at = last
            for name, ms in known.items():
                steps.append((name, at, at + ms))
                at += ms
        stages.append((index, last, last + sum(known.values())))
        last = stages[-1][2]
    return {"name": system["name"], "stages": stages, "end": last, "whole": not missing,
            "missing": missing if stages else [], "steps": steps, "early": None,
            "one_part": not steps and 0 not in missing}


def stacked_pages(data, theme, title, parts, found, what, unit="ms"):
    """One bar per system, cut into parts. `what` is the whole bar, for screen readers."""
    found = sorted(found, key=lambda s: (not s["whole"], not s["stages"], s["end"]))
    # A bar that isn't whole always leaves room for the part nobody measured.
    scale = max([s["end"] / (1 if s["whole"] else .8) for s in found] + [1.0])
    how = style(scale, unit)
    color = THEMES[theme]
    used = {stage for s in found for stage, _, _ in s["stages"]}
    used.update(stage for s in found for stage in s["missing"])
    legend = [(color["stages"][i], words) for i, words in enumerate(parts) if i in used]
    if None in used:
        legend.append((color["gray"], "Not split"))
    if any(not s["whole"] for s in found):
        legend.append(("url(#unknown)", "Not measured"))

    def shade(step):
        place = list(STEPS).index(step)
        return color["steps"][place] if place < len(color["steps"]) else color["gray"]

    def flow(page, entries):
        """Dots with their values, on as many lines as they need."""
        x = PAD
        if entries:
            page.y += 42
        for fill, words in entries:
            need = 32 + text_width(words, SMALL)
            if x > PAD and x + need > RIGHT:
                x, page.y = PAD, page.y + 42
            page.out.append(f'<circle cx="{x + 10:.1f}" cy="{page.y - 11}" r="10" fill="{fill}"/>')
            page.text(x + 30, words, SMALL)
            x += need + 14

    def block(system):
        def draw_it(page):
            name, end = system["name"], system["end"]
            page.y += 74
            total = number(end, how) if system["whole"] else MISSING
            if system["whole"]:
                page.text(RIGHT, total, HEAD, weight=700, anchor="end")
            else:
                page.text(RIGHT, total, SMALL, "dim", anchor="end")
            page.named(name, "", HEAD, RIGHT - PAD - 240)
            page.y += 20
            wide, top = RIGHT - PAD, page.y
            cuts = [(color["gray"] if stage is None else color["stages"][stage], a, b)
                    for stage, a, b in system["stages"] if not (system["steps"] and stage == 0)]
            for fill, a, b in [(shade(step), a, b) for step, a, b in system["steps"]] + cuts:
                x, width = PAD + wide * a / scale, wide * (b - a) / scale
                # Two units of background part the stages.
                if b > a:
                    page.rect(x, top, max(width - 2, 1), 44, fill, b == end and system["whole"])
            if not system["whole"]:
                x = PAD + wide * end / scale
                page.out.append(f'<rect class="unknown" x="{x:.1f}" y="{top}" '
                                f'width="{RIGHT - x:.1f}" height="44" fill="url(#unknown)"/>')
            page.y += 44
            told = [(stage, number(b - a, how) if b > a else "0 s" if unit == "ms" else "0") for stage, a, b in system["stages"]]
            told += [(stage, MISSING) for stage in system["missing"]]  # last, as on the bar
            flow(page, [(color["gray"] if stage is None else color["stages"][stage], words)
                        for stage, words in told])
            steps = [(step, number(b - a, how)) for step, a, b in system["steps"]]
            flow(page, [(shade(step), f"{STEPS[step]} {words}") for step, words in steps])
            if system["one_part"]:
                flow(page, [(color["stages"][0], "Loader not split")])
            if system["early"]:
                page.paragraph(f"Full menu: {number(system['early'], how)}")
            page.said.append(f"{name}: {what} {total}. " + " ".join(
                f"{'Not split' if stage is None else parts[stage]}: {words}." for stage, words in told)
                + "".join(f" {STEPS[step]}: {words}." for step, words in steps)
                + (" Loader not split." if system["one_part"] else "")
                + ("" if system["whole"] or system["missing"] else " The rest: not measured."))
        return draw_it

    return paginate(data, theme, title, "", legend, [block(s) for s in found], "")


def start_pages(data, theme):
    return stacked_pages(data, theme, "Power button to menu", [words for _, words in STAGES],
                         [start_of(s) for s in data["systems"]], "press to menu reacting")


def boot_pages(data, theme):
    return stacked_pages(data, theme, "Boot", [words for words, _ in BOOT],
                         [boot_of(s) for s in data["systems"]], "chip reset to menu")


# ---- Plain bars: games, memory, storage ----

def contexts(data, metrics):
    """Every console and game that any system has for these measures, in the file's order."""
    seen = {}
    for system in data["systems"]:
        for metric in metrics:
            for console, game, _ in system["values"].get(metric, {}):
                seen[console, game] = None
    return list(seen) or [(None, None)]


def bar_panel(data, theme, title, series, context=(None, None), named=True):
    """Bars for one measure, or two of a kind such as the first time and again."""
    rows = []
    for system in data["systems"]:
        found = [cells(system, metric, *context) for metric, _ in series]
        emulators = list(dict.fromkeys(e for one in found for e in one)) or [None]
        for emulator in emulators:
            name = system["name"] + (f" ({emulator})" if len(emulators) > 1 else "")
            rows.append((name, [summary(one.get(emulator)) for one in found]))
    rows.sort(key=lambda row: [(v is None, v[0] if v else 0) for v in row[1]])
    biggest = max([v[2] for _, values in rows for v in values if v], default=1.0)
    how = style(biggest, UNITS[series[0][0]])
    color = THEMES[theme]
    column = min(290, max(text_width(name, NORMAL, 700) for name, _ in rows))
    names = {name: wrap(name, NORMAL if text_width(name, NORMAL, 700) <= column else 30, column, 700)
             for name, _ in rows}
    left = PAD + column + 20
    room = max(text_width(number(v[0], how), NORMAL, 700)
               for _, values in rows for v in values + [(biggest,)] if v)
    wide = RIGHT - left - room - 16
    parts = [part for part in context if part]
    single, double = 54, 84

    def draw_it(page):
        page.y += 76
        page.text(PAD, title, HEAD, weight=700)
        if parts and named:
            page.paragraph(" · ".join(parts))
        if len(series) > 1:
            page.y += 48
            x = PAD
            for i, (_, words) in enumerate(series):
                page.out.append(f'<rect x="{x:.1f}" y="{page.y - 26}" width="30" height="30" '
                                f'rx="5" fill="{color["stages"][i]}"/>')
                page.text(x + 46, words)
                x += 46 + text_width(words, SMALL) + 40
        page.y += 20
        top = page.y
        for name, values in rows:
            height = max(double if len(values) > 1 else single, 34 * len(names[name]) + 12)
            middle = page.y + height / 2
            for i, line in enumerate(names[name]):
                size = NORMAL if len(names[name]) == 1 and text_width(line, NORMAL, 700) <= column else 30
                page.text(PAD, line, size, weight=700,
                          at=middle + 12 + 32 * (i - (len(names[name]) - 1) / 2))
            told = []
            if not any(values):
                values = [None]  # said once is enough
            for i, one in enumerate(values):
                centre = middle + 36 * (i - (len(values) - 1) / 2)
                if one is None:
                    page.missing(left + 14, centre + 11)
                    told.append(MISSING)
                    continue
                value, low, high = one
                page.rect(left, centre - 14, max(wide * value / biggest, 4), 28,
                          color["stages"][i], True)
                page.span(left + wide * low / biggest, left + wide * high / biggest, centre)
                page.value(left + max(wide * high / biggest, 4) + 14, number(value, how), centre + 12)
                told.append(number(value, how))
            page.said.append(f"{title}{''.join(f', {p}' for p in parts)}, {name}: " + ", ".join(
                f"{words} {one}" if len(told) > 1 else one
                for (_, words), one in zip(series, told)) + ".")
            page.y += height
        page.out.append(f'<path d="M{left - 1:.1f} {top}V{page.y}" stroke="{color["line"]}" '
                        'stroke-width="2"/>')
    return draw_it


def takes_of(data, metrics):
    return [takes for s in data["systems"] for m in metrics
            for takes in s["values"].get(m, {}).values()]


def spread_note(data, metrics):
    spread = any(max(takes) > min(takes) for takes in takes_of(data, metrics))
    return "Thin line: lowest to highest" if spread else ""


GAMES = (("Opening a game", (("game_first", "First time"), ("game_again", "Again"),
                            ("start_game", "Power on into the last game"))),
         ("Leaving a game", (("back", ""),)),
         ("Button delay", (("press", ""),)))


def games_pages(data, theme):
    metrics = [metric for _, series in GAMES for metric, _ in series]
    played = contexts(data, metrics)
    # One game everywhere is named once, at the top.
    one = " · ".join(part for part in played[0] if part) if len(played) == 1 else ""
    panels = [bar_panel(data, theme, title, series, context, not one) for title, series in GAMES
              for context in (played if one else contexts(data, [metric for metric, _ in series]))]
    return paginate(data, theme, "Games and button delay", one, [], panels, spread_note(data, metrics))


def memory_of(system):
    """One system's memory in use as a bar of parts, or of one unsplit part."""
    def one(metric):
        return median(cells(system, metric).get(None))

    parts = {name: one(f"mem_part_{name}") for name in PARTS}
    stages, last = [], 0.0
    if any(value is not None for value in parts.values()):
        for index, (_, names) in enumerate(GROUPS):
            size = sum(parts[name] or 0 for name in names)
            if size:
                stages.append((index, last, last + size))
                last += size
    elif one("mem_in_use"):
        stages, last = [(None, 0.0, one("mem_in_use"))], one("mem_in_use")
    return {"name": system["name"], "stages": stages, "end": last, "whole": bool(stages), "missing": [],
            "steps": [], "one_part": False, "early": None}


def memory_pages(data, theme):
    pages = []
    if any(name.startswith("mem_part_") for s in data["systems"] for name in s["values"]):
        pages += stacked_pages(data, theme, "What the memory in use is made of",
                               [words for words, _ in GROUPS], [memory_of(s) for s in data["systems"]],
                               "memory in use at the menu", "MB")
    shown = (("Memory in use", "mem_in_use"), ("Held by processes", "mem_processes"),
             *((words, f"mem_part_{name}") for name, words in PARTS.items()),
             ("Given back when asked: file cache", "mem_cache"),
             ("Taken before Linux counts: firmware and kernel", "mem_fixed"),
             ("Our test connection, left out", "mem_link"),
             ("Storage used", "storage_used"), ("Image size", "image_size"))
    # A part nobody measured on any system has no panel.
    shown = [(title, metric) for title, metric in shown
             if not metric.startswith(("mem_part_", "mem_cache", "mem_fixed", "mem_link"))
             or any(metric in s["values"] for s in data["systems"])]
    return pages + paginate(data, theme, "Memory and storage", "", [],
                            [bar_panel(data, theme, title, ((metric, ""),)) for title, metric in shown],
                            spread_note(data, [metric for _, metric in shown]))


def clocks_pages(data, theme):
    shown = [(metric, title) for metric, title, _ in CLOCKS
             if any(metric in s["values"] for s in data["systems"])] or [(CLOCKS[0][0], CLOCKS[0][1])]
    governors = "; ".join(f"{s['name']}: {s['governor']}" for s in data["systems"] if s["governor"])
    panels = [bar_panel(data, theme, title, ((metric, ""),), context, context != (None, None))
              for metric, title in shown for context in contexts(data, [metric])]
    return paginate(data, theme, "Clocks and power",
                    f"Which clock rule each runs: {governors}." if governors else "", [], panels,
                    spread_note(data, [metric for metric, _ in shown]))


# ---- Processor time ----

def cpu_panel(data, theme, context, clock_top):
    time, clock = "emu_cpu_ms_per_picture", "cpu_khz_mean"
    rows = []
    for system in data["systems"]:
        times, clocks = cells(system, time, *context), cells(system, clock, *context)
        for emulator in list(dict.fromkeys([*times, *clocks])) or [None]:
            rows.append((system["name"], emulator, summary(times.get(emulator)),
                         summary(clocks.get(emulator))))
    rows.sort(key=lambda row: (row[2] is None, row[2][0] if row[2] else 0))
    biggest = max([row[2][2] for row in rows if row[2]], default=1.0)
    how, clock_how = style(biggest, "ms"), style(clock_top, "kHz")
    color = THEMES[theme]
    label = max(text_width(number(biggest, how), NORMAL, 700), text_width(MISSING, SMALL) - 30)
    second = PAD + 690  # where the clock's own column starts
    wide = second - 40 - PAD - label - 14
    clock_wide = RIGHT - second - text_width("0.00 GHz", SMALL) - 12

    def draw_it(page):
        page.y += 78
        heading = " · ".join(part for part in context if part) or "No console measured yet"
        for i, line in enumerate(wrap(heading, HEAD, RIGHT - PAD, 700)):
            page.y += 50 if i else 0
            page.text(PAD, line, HEAD, weight=700)
        page.y += 50
        page.text(PAD, "Time", SMALL, "dim")
        page.text(second, "Clock", SMALL, "dim")
        for name, emulator, one, khz in rows:
            page.y += 46
            page.named(name, emulator, NORMAL, RIGHT - PAD)
            page.y += 12
            centre = page.y + 14
            if one:
                page.rect(PAD, centre - 14, max(wide * one[0] / biggest, 4), 28,
                          color["stages"][0], True)
                page.span(PAD + wide * one[1] / biggest, PAD + wide * one[2] / biggest, centre)
                page.value(PAD + max(wide * one[2] / biggest, 4) + 14, number(one[0], how), centre + 12)
            else:
                page.missing(PAD, centre + 11)
            if khz:
                page.rect(second, centre - 14, max(clock_wide * khz[0] / clock_top, 4), 28,
                          color["gray"], True)
                page.text(second + clock_wide * khz[0] / clock_top + 12,
                          number(khz[0], clock_how), at=centre + 11)
            else:
                page.missing(second, centre + 11)
            page.y += 32
            page.said.append(
                f"{heading}, {name}{f' with {emulator}' if emulator else ''}: "
                f"{number(one[0], how) if one else MISSING} for each picture, processor clock "
                f"{number(khz[0], clock_how) if khz else MISSING}.")
    return draw_it


def cpu_pages(data, theme):
    metrics = ("emu_cpu_ms_per_picture", "cpu_khz_mean")
    clocks = [median(takes) for takes in takes_of(data, metrics[1:])]
    top = max(clocks, default=1.0)
    return paginate(data, theme, "Processor time per picture", "A higher clock shortens the time.", [],
                    [cpu_panel(data, theme, context, top) for context in contexts(data, metrics)],
                    spread_note(data, metrics[:1]))


# ---- Pictures ----

def paginate(data, theme, title, notes, legend, blocks, foot):
    """Draw blocks below each other; start a new picture before one gets too tall."""
    pages = []

    def begin():
        page = Page(theme, data["sample"])
        page.head(title, notes)
        if legend:
            page.legend(legend)
        return page

    page, empty = begin(), True
    for block in blocks:
        trial = Page(theme, data["sample"])
        trial.y = page.y
        block(trial)
        if not empty and trial.y > TALLEST - 130:
            pages.append(page)
            page = begin()
        block(page)
        empty = False
    pages.append(page)
    for i, page in enumerate(pages, 1):
        count = f"{i} of {len(pages)}" if len(pages) > 1 else ""
        if foot or count:
            page.y += 20
            page.paragraph(" · ".join(part for part in (foot, count) if part))
    return [page.svg(title) for page in pages]


SETS = {"start": start_pages, "boot": boot_pages, "games": games_pages, "cpu": cpu_pages, "clocks": clocks_pages, "memory": memory_pages}


def draw_all(data, folder):
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, pages in SETS.items():
        for theme in THEMES:
            for i, svg in enumerate(pages(data, theme), 1):
                target = folder / f"{name}{'' if i == 1 else f'-{i}'}-{theme}.svg"
                target.write_text(svg)
                written.append(target)
    return written


def save_png(targets, zoom=1):
    """Pictures of the SVG files, beside them. A browser if there is one."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        if not shutil.which("rsvg-convert"):
            raise SystemExit("--png needs Playwright or rsvg-convert (librsvg)") from None
        for target in targets:
            subprocess.run(["rsvg-convert", "--zoom", str(zoom), "-o",
                            str(target.with_suffix(".png")), str(target)], check=True)
        return
    with sync_playwright() as play:
        browser = play.chromium.launch()
        for target in targets:
            height = int(target.read_text().split(' height="', 1)[1].split('"', 1)[0])
            page = browser.new_page(viewport={"width": WIDTH, "height": height},
                                    device_scale_factor=zoom)
            page.goto(target.resolve().as_uri())
            page.screenshot(path=str(target.with_suffix(".png")))
            page.close()
        browser.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("files", nargs="+", help="bench.json, a run log (.jsonl), or files to join")
    parser.add_argument("-o", "--out", help="folder for the graphs, or the run log's SVG")
    parser.add_argument("--join", metavar="FILE", help="put these results files in one FILE")
    parser.add_argument("--dark", action="store_true", help="run log only; bench.json draws both")
    parser.add_argument("--png", action="store_true")
    args = parser.parse_args(argv)
    if args.join:
        return join(args.files, args.join)
    if len(args.files) > 1:
        parser.error("graphs come from one file; put several in one with --join")
    if not args.files[0].endswith(".json"):
        svg, _ = draw(systems(args.files[0]), args.dark)
        target = pathlib.Path(args.out or "start.svg")
        target.write_text(svg)
        if args.png:
            save_png([target])
        return None
    data = load(args.files[0])
    written = draw_all(data, pathlib.Path(args.out or "graphs"))
    if args.png:
        save_png(written, 2)
    for metric, names in sorted(data["unknown"].items()):
        print(f"not on any graph: {metric} ({', '.join(sorted(names))})", file=sys.stderr)
    print("\n".join(str(target) for target in written))
    return None


if __name__ == "__main__":
    main()
