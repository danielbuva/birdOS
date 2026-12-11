#!/usr/bin/env python3
"""Build the cartridge shelf packs and previews the release page offers.

    python3 configurator/build-shelves.py site/shelves

Writes <id>.birdtheme, <id>-preview.png and index.json (id, name, licence,
file, bytes, sha256) for every themes/*/theme.json of kind "cart-shelf", and
<id>-<variant>.birdtheme for each of its "variants" (every system on one
cartridge, e.g. all Game Boy), listed under the shelf's "variants".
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
    def entry(theme_id: str, variant: str | None) -> dict:
        stem = theme_id if variant is None else f"{theme_id}-{variant}"
        pack, info = cart_theme.build(theme_id, variant)
        (out / f"{stem}.birdtheme").write_bytes(pack)
        frame = cart_theme.render_shelf(cart_theme.Pack(pack), PREVIEW, 1)
        cart_theme.write_png(out / f"{stem}-preview.png", 720, 480, frame)
        print(f"{stem}: {len(pack)} bytes")
        return {"name": info["theme"]["name"], "file": f"{stem}.birdtheme", "bytes": len(pack),
                "sha256": hashlib.sha256(pack).hexdigest(), "preview": f"{stem}-preview.png"}

    for theme_id in shelf_ids():
        theme = cart_theme.load(theme_id)
        shelf = {"id": theme_id, "licence": theme["licence"], **entry(theme_id, None), "variants": []}
        for variant, spec in theme.get("variants", {}).items():
            shelf["variants"].append({"id": variant, "label": spec["name"], **entry(theme_id, variant)})
        index.append(shelf)
    (out / "index.json").write_text(json.dumps({"schema": 1, "shelves": index}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
