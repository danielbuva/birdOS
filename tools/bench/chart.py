#!/usr/bin/env python3
"""One picture of every system's start, side by side. Nothing is typed by hand.

  chart.py runs.jsonl -o start.svg [--dark] [--png]

Drawn once the whole benchmark has run, from its run log (format in
docs/CFW_BENCHMARK.md). Every bar comes from the films, on one handheld, from
the press of the power button, on one time scale:

  start_light          press to the power light
  start_first_picture  press to the first picture
  start                press to the complete menu
  hold                 the power chip's hold time, where it was read

Several rows of one measure are takes: the median is used. Where a system has a
shell, rows "start.stage.*" (its own marks, from the chip's clock) add a second,
thin bar under its film bar. --png also writes a picture and needs Playwright.
"""

import argparse
import json
import pathlib
import statistics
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
    write(PAD, y, f"RG34XX-SP, one handheld (unit {found[0]['unit']}), filmed in slow motion",
          color=dim)
    y += 44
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("runs")
    parser.add_argument("-o", "--out", default="start.svg")
    parser.add_argument("--dark", action="store_true")
    parser.add_argument("--png", action="store_true")
    args = parser.parse_args(argv)
    svg, height = draw(systems(args.runs), args.dark)
    target = pathlib.Path(args.out)
    target.write_text(svg)
    if args.png:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as play:
            browser = play.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH, "height": height})
            page.goto(target.resolve().as_uri())
            page.screenshot(path=str(target.with_suffix(".png")))
            browser.close()


if __name__ == "__main__":
    main()
