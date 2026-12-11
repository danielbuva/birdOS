#!/usr/bin/env python3
"""Build the cartridge shelf packs and previews the release page offers.

    python3 configurator/build-shelves.py site/shelves

Writes <id>.birdtheme, <id>-preview.png and index.json (id, name, licence,
file, bytes, sha256) for every themes/*/theme.json of kind "cart-shelf".
The Pages workflow runs it so the page can fetch packs from its own origin.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "firmware"))
import cart_theme  # noqa: E402

PREVIEW = [("GBA", "POKEMON - EMERALD VERSION (USA, EUROPE)"),
           ("SNES", "SUPER MARIO WORLD (USA)"),
           ("MD", "SONIC THE HEDGEHOG (USA, EUROPE)")]


def shelf_ids() -> list[str]:
    return sorted(p.parent.name for p in (ROOT / "themes").glob("*/theme.json")
                  if json.loads(p.read_text()).get("kind") == "cart-shelf")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for theme_id in shelf_ids():
        pack, info = cart_theme.build(theme_id)
        (out / f"{theme_id}.birdtheme").write_bytes(pack)
        frame = cart_theme.render_shelf(cart_theme.Pack(pack), PREVIEW, 1)
        cart_theme.write_png(out / f"{theme_id}-preview.png", 720, 480, frame)
        theme = info["theme"]
        index.append({"id": theme_id, "name": theme["name"], "licence": theme["licence"],
                      "file": f"{theme_id}.birdtheme", "bytes": len(pack),
                      "sha256": hashlib.sha256(pack).hexdigest(), "preview": f"{theme_id}-preview.png"})
        print(f"{theme_id}: {len(pack)} bytes")
    (out / "index.json").write_text(json.dumps({"schema": 1, "shelves": index}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
