#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Makes what the menu is built with for another handheld (devices/README.md).

usage: screen.py [--check] [--base FILE] NAME
The default look's 720x480 picture loses the same strip on each side, so what stands
around the menu is what it is on the RG34XX-SP.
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


def theme(width):
    made = launcher_theme.load()
    side = (made["screen"][0] - width) // 2
    made["screen"] = [width, made["screen"][1]]
    for item in made["chrome"] + made["restore"]:
        x, y, w, h = item["rect"]
        item["rect"] = [x - side, y, w, h]
    return made, side


def base(made, side):
    spec = importlib.util.spec_from_file_location("bootlogo", ROOT / "firmware/generate-launcher-bootlogo.py")
    logo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(logo)
    bgr = logo.load_png_bgr(ROOT / "firmware/assets/bird-launcher-backdrop.png")
    width = made["screen"][0]
    xrgb = bytearray()
    for y in range(made["screen"][1]):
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
    made, side = theme(int(facts["framebuffer.width"][1]))
    if int(facts["framebuffer.height"][1]) != made["screen"][1]:
        raise SystemExit("only a screen 480 high is handled")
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
