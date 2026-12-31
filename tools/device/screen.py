#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Makes what the menu is built with for another handheld (devices/README.md).

usage: screen.py [--check] [--base FILE] NAME
The default look's 720x480 picture loses the same strip on each side, so what stands
around the menu is what it is on the RG34XX-SP. On a taller screen the menu's box takes
more rows, what stands under it moves down, and the picture is mirrored above and below.
"""
import argparse
import importlib.util
import pathlib
import runpy
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "firmware"))
import launcher_theme  # noqa: E402

contract = runpy.run_path(str(ROOT / "generate-device-contract.py"))


def device(name):
    lines = (ROOT / "bird-device-contract.tsv").read_text().splitlines()
    over = {l.split("\t")[0]: l for l in (ROOT / "devices" / name / "device.tsv").read_text().splitlines() if l}
    keys = {l.split("\t")[0] for l in lines}
    if set(over) - keys:
        raise SystemExit(f"unknown keys: {sorted(set(over) - keys)}")
    merged = {}
    for line in (over.get(l.split("\t")[0], l) for l in lines):
        if line and not line.startswith("#"):
            key, kind, value = line.split("\t")
            merged[key] = kind, value
    return merged


def theme(width, height=480):
    made = launcher_theme.load()
    side = (made["screen"][0] - width) // 2
    taller = height - made["screen"][1]
    if taller < 0:
        raise SystemExit("a screen lower than 480 is not handled")
    rows = taller // 32 * 32  # MENU_CONTENT_H in the menu: whole rows of 32.
    made["screen"] = [width, height]
    moves = {"menu-container": (0, rows), "menu-shadow": (rows, 0), "footer": (taller, 0)}
    for item in made["chrome"] + made["restore"]:
        x, y, w, h = item["rect"]
        down, grown = moves.get(item["role"], (0, 0))
        item["rect"] = [x - side, y + down, w, h + grown]
    return made, side


def base(made, side):
    spec = importlib.util.spec_from_file_location("bootlogo", ROOT / "firmware/generate-launcher-bootlogo.py")
    logo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(logo)
    bgr = logo.load_png_bgr(ROOT / "firmware/assets/bird-launcher-backdrop.png")
    width, height = made["screen"]
    above = (height - 480) // 2
    xrgb = bytearray()
    for line in range(height):
        y = line - above
        y = -1 - y if y < 0 else 959 - y if y >= 480 else y
        row = bgr[(y * 720 + side) * 3:(y * 720 + side + width) * 3]
        for b, g, r in zip(row[0::3], row[1::3], row[2::3]):
            xrgb += bytes((b, g, r, 0))
    return launcher_theme.pack(bytes(xrgb), launcher_theme.visible_regions(made), width)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("--check", action="store_true")
    p.add_argument("--base", type=pathlib.Path)
    a = p.parse_args()
    facts = device(a.name)
    made, side = theme(int(facts["framebuffer.width"][1]), int(facts["framebuffer.height"][1]))
    folder = ROOT / "devices" / a.name
    outputs = {
        "bird-device-contract.h": contract["render"](facts).replace(
            "generate-device-contract.py; do not edit manually.", "tools/device/screen.py; do not edit manually."),
        "theme.generated.h": launcher_theme.header(made).replace(
            "firmware/generate-launcher-theme.py from", "tools/device/screen.py from"),
    }
    for filename, text in outputs.items():
        contract["emit"](folder / filename, text, a.check, filename)
    if a.base:
        a.base.write_bytes(base(made, side))


if __name__ == "__main__":
    main()
