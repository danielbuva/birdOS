#!/usr/bin/env python3
"""Build the cartridge shelf packs and previews the release page offers.

    python3 configurator/build-shelves.py site/shelves

Writes <id>.birdtheme, <id>-preview.png and index.json (id, name, licence,
file, bytes, sha256, perf) for every themes/*/theme.json of kind "cart-shelf", and
<id>-<variant>.birdtheme for each of its "variants" (every system on one
cartridge, e.g. all Game Boy), listed under the shelf's "variants".
The Pages workflow runs it so the page can fetch packs from its own origin.

"perf" is what the page shows about the theme's cost: the pack's gzip size,
whether it rides in the early boot image (then the shelf is the first frame
and the image grows by that much), and the device measurements recorded in
themes/<id>/perf.json under the pack's stem, or null when not measured yet.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "firmware"))
import cart_theme  # noqa: E402

# Same limit as kernel/rocknix/dev-release-tool.py CART_BOOT_PACK_GZIP_MAX.
CART_BOOT_PACK_GZIP_MAX = 256 * 1024
MEASURED_KEYS = ("measured", "release", "boot_usable_ms", "default_boot_usable_ms",
                 "pss_mb", "default_pss_mb", "move_ms", "shelf_switch_ms")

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
        perf_file = ROOT / "themes" / theme_id / "perf.json"
        measured = json.loads(perf_file.read_text()).get(stem) if perf_file.exists() else None
        if measured is not None:
            measured = {k: measured[k] for k in MEASURED_KEYS if k in measured}
        packed = len(gzip.compress(pack, 9, mtime=0))
        (out / f"{stem}.birdtheme").write_bytes(pack)
        frame = cart_theme.render_shelf(cart_theme.Pack(pack), PREVIEW, 1)
        cart_theme.write_png(out / f"{stem}-preview.png", 720, 480, frame)
        print(f"{stem}: {len(pack)} bytes")
        return {"name": info["theme"]["name"], "file": f"{stem}.birdtheme", "bytes": len(pack),
                "sha256": hashlib.sha256(pack).hexdigest(), "preview": f"{stem}-preview.png",
                "perf": {"gzip_bytes": packed, "early_image": packed <= CART_BOOT_PACK_GZIP_MAX,
                         "device": measured}}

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
