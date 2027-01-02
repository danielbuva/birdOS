#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Give everything a person can choose on the page a number, for the short codes of site/code.js.

    build-codes.py [--check]

site/codes.json only grows. A code that somebody wrote down has to mean the same next year, so a
number is never moved or used again, also when its choice is gone.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT/"site/codes.json"
MOST = 1024  # two letters each


def wanted(catalog):
    menu, offer = catalog["menu"], catalog["offer"]
    out = ["own"]
    for part in offer["choices"]:
        out += [f"add {part['id']}", f"del {part['id']}"]
    apps = sorted(p.parent.name for p in ROOT.glob("apps/*/app.tsv"))
    looks = sorted(offer["looks"])
    out += [f"look {i}" for i in looks]
    out += [f"apps {i}" for i in sorted({*apps, *looks})]
    out += [f"hide {r['id']}" for r in menu["rows"]]
    out += [f"lang {c}" for c in menu["languages"]] + [f"start {c}" for c in menu["languages"]]
    out += [f"home {h}" for h in menu["homes"]] + [f"buttons {c['id']}" for c in menu["controllers"]]
    out += [f"letters {s}" for s in dict.fromkeys(s for c in menu["controllers"] for s in c["styles"])]
    return out


def main(check):
    catalog = json.loads((ROOT/"site/catalog.json").read_text(encoding="utf-8"))
    old = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {"presets": [], "roots": [], "items": []}
    new = {}
    for key, now in (("presets", [p["id"] for p in catalog["presets"]]), ("roots", [r["id"] for r in catalog["menu"]["roots"]]),
                     ("items", wanted(catalog))):
        # Presets and roots are tiny; there can be hundreds of item codes.
        # Membership alone uses the set; the original list still owns order.
        known = set(old[key]) if len(old[key]) > 32 else old[key]
        new[key] = old[key] + [x for x in now if x not in known]
    assert len(new["presets"]) <= 32 and len(new["roots"]) <= 31 and len(new["items"]) < MOST, "too many choices for site/code.js"
    if check:
        if new != old:
            sys.exit("site/codes.json lacks a choice: run configurator/build-codes.py")
        return
    FILE.write_text("{\n" + ",\n".join(f'  "{k}": ' + json.dumps(v) for k, v in new.items()) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    main("--check" in sys.argv[1:])
