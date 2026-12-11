#!/usr/bin/env python3
"""Build a cartridge shelf theme pack (.birdtheme) and optional previews.

    python3 firmware/generate-cart-theme.py cart-original -o build/cart.birdtheme
    python3 firmware/generate-cart-theme.py cart-original --preview-dir /tmp/previews

The pack is what the launcher maps when it is built with
BIRD_CART_THEME_PATH. See themes/README.md ("Cartridge shelf themes").
"""

from __future__ import annotations

import argparse
import os
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import cart_theme  # noqa: E402

PREVIEWS = {
    "snes": [("SNES", "SUPER MARIO WORLD (USA)"),
             ("SNES", "THE LEGEND OF ZELDA - A LINK TO THE PAST (USA)"),
             ("SNES", "CHRONO TRIGGER (USA)")],
    "gba": [("GBA", "POKEMON - EMERALD VERSION (USA, EUROPE)"),
            ("GBA", "MARIO KART - SUPER CIRCUIT (USA)"),
            ("GBA", "METROID FUSION (USA)")],
    "mixed": [("MD", "SONIC THE HEDGEHOG (USA, EUROPE)"),
              ("PS", "CRASH BANDICOOT (USA)"),
              ("GB", "TETRIS (WORLD)")],
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("theme")
    ap.add_argument("-o", "--output", type=pathlib.Path)
    ap.add_argument("--preview-dir", type=pathlib.Path)
    args = ap.parse_args()
    pack, info = cart_theme.build(args.theme)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as tmp:
            tmp.write(pack)
        os.replace(tmp.name, args.output)
        print(f"{args.output}: {len(pack)} bytes, {len(info['shells'])} shells")
    if args.preview_dir:
        args.preview_dir.mkdir(parents=True, exist_ok=True)
        reader = cart_theme.Pack(pack)
        for name, items in PREVIEWS.items():
            frame = cart_theme.render_shelf(reader, items, 1)
            cart_theme.write_png(args.preview_dir / f"{args.theme}-{name}.png", 720, 480, frame)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
