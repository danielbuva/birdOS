#!/usr/bin/env python3
"""Build the cartridge shelf's game label file (.birdlabels) for one card.

    python3 firmware/generate-cart-labels.py \
        --pack /Volumes/BIRD-DATA/Bird/themes/cart.birdtheme \
        --inventory /Volumes/BIRD-DATA/Bird/library/inventory.tsv \
        --labels /Volumes/BIRD-DATA/Bird/labels \
        -o /Volumes/BIRD-DATA/Bird/themes/cart.birdlabels

--labels holds one PNG per game, Labels/<FOLDER>/<rom stem>.png (birdOS
folders, or the folder names slot-nes-snes's fetch-labels.py writes). Label
art belongs to its publishers: it is fetched on the user's own machine and
never shipped with birdOS. Games without a PNG keep the paper label and name.
Rebuild after changing the shelf pack: sizes that no longer match are ignored.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cart_labels  # noqa: E402
import cart_theme  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack", type=pathlib.Path, required=True)
    ap.add_argument("--inventory", type=pathlib.Path, required=True)
    ap.add_argument("--labels", type=pathlib.Path, required=True)
    ap.add_argument("-o", "--output", type=pathlib.Path, required=True)
    args = ap.parse_args()
    games, missing = [], 0
    for rel in cart_labels.read_inventory(args.inventory):
        png = cart_labels.find_label(args.labels, rel)
        if png is None:
            missing += 1
            continue
        w, h, rgba = cart_theme.read_png(png)
        games.append((rel, bytes(rgba), w, h))
    data = cart_labels.build(args.pack.read_bytes(), games)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as tmp:
        tmp.write(data)
    os.replace(tmp.name, args.output)
    print(f"{args.output}: {len(games)} labels, {missing} games keep the paper label, {len(data)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
