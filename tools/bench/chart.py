#!/usr/bin/env python3
"""Draw each start as a stacked bar, from the run log. Nothing is typed by hand.

  chart.py runs.jsonl -o start.svg [--dark] [--png]

Reads the rows whose metric starts with "start.stage." (format in
docs/CFW_BENCHMARK.md). Several rows of
one stage are tries: the median is drawn. One card per system, version, unit
and end point, all on one scale with one color per stage. --png also writes a picture of the SVG
and needs Playwright.
"""

import argparse
import json
import pathlib
import statistics
from xml.sax.saxutils import escape

# Order, label and color of every stage. A color means the same on every card.
STAGES = {
    "first_stage": ("Boot ROM, SPL, secure firmware", "#6366f1"),
    "uboot": ("U-Boot initialization and release selection", "#a78bfa"),
    "kernel_read": ("Reading and decoding kernel", "#0d9488"),
    "initramfs": ("Reading initramfs", "#eab308"),
    "dtb_early": ("Device tree and early kernel", "#94a3b8"),
    "linux": ("Linux initialization", "#3b82f6"),
    "menu": ("Launcher and remaining timing", "#22c55e"),
    "before_linux": ("Everything else before Linux (not split)", "#64748b"),
    "linux_to_menu": ("Linux to the menu", "#3b82f6"),
    "unsplit": ("Not split (only the film shows this)", "#64748b"),
}
ENDS = {
    "menu in memory": "SoC leaving reset to interactive menu in framebuffer memory",
    "menu visible": "Power button press to menu visible on the panel",
}
WIDTH, PAD, INNER = 1080, 40, 48


def cards(path):
    found = {}
    for line in pathlib.Path(path).read_text().splitlines():
        row = json.loads(line) if line.strip() else {}
        if not row.get("metric", "").startswith("start.stage."):
            continue
        key = (row["system"], row["version"], row["unit"], row["end"])
        card = found.setdefault(key, {"method": row["method"], "stages": {}})
        stage = row["metric"].removeprefix("start.stage.")
        if stage not in STAGES:
            raise SystemExit(f"unknown stage {stage!r}")
        card["stages"].setdefault(stage, []).append(float(row["value"]))
    if not found:
        raise SystemExit(f"{path}: no start.stage rows")
    ends = {key[3] for key in found}
    if len(ends) > 1:
        raise SystemExit(f"two end points in one picture: {sorted(ends)}")
    for card in found.values():
        tries = max(len(values) for values in card["stages"].values())
        if tries > 1:
            card["method"] += f", median of {tries}"
        card["stages"] = {k: statistics.median(v) for k, v in card["stages"].items()}
    return found


def wrap(text, limit):
    lines = [""]
    for word in text.split():
        joined = f"{lines[-1]} {word}".strip()
        if len(joined) > limit and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = joined
    return lines


def draw(found, dark):
    back, panel, edge, text, dim = (
        ("#000000", "#1c1c1e", "#3a3a3c", "#ffffff", "#a1a1a6") if dark else
        ("#f2f2f7", "#ffffff", "#d1d1d6", "#111111", "#5f5f66"))
    scale = max(sum(card["stages"].values()) for card in found.values())
    left, right = PAD + INNER, WIDTH - PAD - INNER
    out, y = [], PAD

    def write(x, at, words, size=34, color=text, weight=400, anchor="start"):
        out.append(f'<text x="{x}" y="{at}" font-size="{size}" fill="{color}" '
                   f'font-weight="{weight}" text-anchor="{anchor}">{escape(words)}</text>')

    for (system, version, unit, end), card in found.items():
        stages = [(k, card["stages"][k]) for k in STAGES if k in card["stages"]]
        total = sum(ms for _, ms in stages)
        top, box = y, len(out)
        y += 70
        for line in wrap(f"{system} {version}, device {unit}", 50):
            write(left, y, line, color=dim)
            y += 44
        y += 58
        write(left, y, f"{total:,.0f} ms", size=78, weight=700)
        y += 56
        for line in wrap(ENDS[end], 50):
            write(left, y, line, color=dim)
            y += 44
        x = float(left)
        for key, ms in stages:
            width = (right - left) * ms / scale
            out.append(f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="96" '
                       f'fill="{STAGES[key][1]}"/>')
            x += width
        y += 160
        for key, ms in stages:
            out.append(f'<circle cx="{left + 14}" cy="{y - 11}" r="13" fill="{STAGES[key][1]}"/>')
            write(right, y, f"{ms:,.0f} ms", weight=700, anchor="end")
            for line in wrap(STAGES[key][0], 36):
                write(left + 48, y, line)
                y += 44
            y += 20
        y += 8
        for line in wrap(card["method"], 58):
            write(left, y, line, size=28, color=dim)
            y += 38
        out.insert(box, f'<rect x="{PAD}" y="{top}" width="{WIDTH - 2 * PAD}" '
                        f'height="{y - top + 8}" rx="40" fill="{panel}" stroke="{edge}"/>')
        y += 8 + PAD
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{y}" '
            f'viewBox="0 0 {WIDTH} {y}" font-family="-apple-system, Inter, Helvetica, '
            f'Arial, sans-serif"><rect width="100%" height="100%" fill="{back}"/>')
    return head + "".join(out) + "</svg>\n", y


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("runs")
    parser.add_argument("-o", "--out", default="start.svg")
    parser.add_argument("--dark", action="store_true")
    parser.add_argument("--png", action="store_true")
    args = parser.parse_args(argv)
    svg, height = draw(cards(args.runs), args.dark)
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
