#!/usr/bin/env python3
"""Generate launcher/theme.generated.h and site/themes.json from themes/*/theme.json."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import launcher_theme  # noqa: E402

ROOT = launcher_theme.ROOT
HEADER = ROOT / "launcher/theme.generated.h"
SITE = ROOT / "site/themes.json"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--theme", default=launcher_theme.DEFAULT_THEME, help="theme compiled into the launcher")
    ap.add_argument("--check", action="store_true", help="fail if generated files are stale")
    args = ap.parse_args()
    theme = launcher_theme.load(args.theme)
    all_themes = {p.parent.name: json.loads(p.read_text())
                  for p in sorted(launcher_theme.THEMES.glob("*/theme.json"))}
    # List themes compile into the launcher; cartridge shelf themes are packs
    # (firmware/cart_theme.py) and only listed here for the configurator.
    ids = [i for i, t in all_themes.items() if t.get("kind", "list") == "list"]
    shelves = [{"id": i, "name": t["name"], "licence": t.get("licence", "GPL-2.0-or-later")}
               for i, t in all_themes.items() if t.get("kind") == "cart-shelf"]
    outputs = {
        HEADER: launcher_theme.header(theme),
        SITE: json.dumps({"schema": 1, "default": launcher_theme.DEFAULT_THEME,
                          "themes": [launcher_theme.site_json(launcher_theme.load(i)) for i in ids],
                          "shelves": shelves},
                         indent=1) + "\n",
    }
    stale = [p for p, text in outputs.items() if not p.exists() or p.read_text() != text]
    if args.check:
        for p in stale:
            print(f"{p.relative_to(ROOT)} is stale; run firmware/generate-launcher-theme.py", file=sys.stderr)
        return 1 if stale else 0
    for p, text in outputs.items():
        p.write_text(text)
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
