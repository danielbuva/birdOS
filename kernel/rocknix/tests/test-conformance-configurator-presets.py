#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CE: positive preset expansion against a direct ordered-list oracle."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("preset_catalog", ROOT / "configurator/build-catalog.py")
tool = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tool
spec.loader.exec_module(tool)


def oracle(raw, options, opt_in):
    """Direct group expansion and original list-based dependency closure."""
    by_id = {o["id"]: o for o in options}
    result = []
    for preset in raw:
        todo = []
        for word in preset["options"]:
            if word == "@all":
                todo.extend(o["id"] for o in options
                            if o["status"] in ("supported", "untested") and not o.get("by_hand"))
            elif word.startswith("@"):
                todo.extend(o["id"] for o in options if o["group"] == word[1:]
                            and o["status"] in ("supported", "untested")
                            and all(part not in opt_in for part in o["packs"]))
            else:
                todo.append(word)
        closed = []
        def add(oid):
            if oid not in closed:
                for dependency in by_id[oid]["requires"]:
                    add(dependency)
                closed.append(oid)
        for oid in todo:
            add(oid)
        result.append({**preset, "options": [o["id"] for o in options if o["id"] in closed]})
    return result


def verify(raw, options, opt_in, exact=None):
    by_id = {o["id"]: o for o in options}
    got = tool.expand_presets(raw, options, by_id, list(by_id), opt_in)
    expected = oracle(raw, options, opt_in) if exact is None else exact
    assert json.dumps(got, ensure_ascii=False) == json.dumps(expected, ensure_ascii=False)
    return sum(len(p["options"]) for p in got)


def fixture(n):
    options = [
        {"id": "shared", "group": "common", "status": "supported",
         "packs": ["shared-pack"], "requires": []},
        {"id": "dep-a", "group": "common", "status": "supported",
         "packs": ["a-pack"], "requires": ["shared"]},
        {"id": "dep-b", "group": "common", "status": "supported",
         "packs": ["b-pack"], "requires": ["shared"]},
    ]
    for i in range(n):
        options.append({
            "id": f"sys-{i:05}", "group": "arcade" if i % 2 else "consoles",
            "status": "supported" if i % 4 else "untested",
            "packs": ["opt-in-pack"] if i % 7 == 0 else [f"pack-{i:05}"],
            "requires": ["dep-a", "dep-b"] if i % 3 == 0 else ["dep-a"],
            "by_hand": i % 11 == 0,
        })
    raw = [
        {"id": "explicit", "name": "Explicit", "options": ["sys-00003", "sys-00002", "sys-00003"]},
        {"id": "group", "name": "Group", "options": ["@consoles", "@arcade"]},
        {"id": "all", "name": "All", "options": ["@all"]},
        {"id": "mixed", "name": "Mixed", "options": ["sys-00006", "@arcade", "dep-a"]},
    ]
    return raw, options, {"opt-in-pack"}


def main():
    catalog = json.loads((ROOT / "site/catalog.json").read_text())
    source = json.loads((ROOT / "configurator/options.json").read_text())
    # Re-expanding the checked-in generated preset selections is idempotent.
    # The raw-preset comparison uses an explicit fictional opt-in choice,
    # not the actual build recipe, and tests only this pure composition step.
    total = verify(catalog["presets"], catalog["options"], set(), catalog["presets"])
    total += verify(source["presets"], catalog["options"], {"core-mgba"})
    for n in (500, 2000, 5000):
        total += verify(*fixture(n))
    # A large positive closure has an independently computable expected set,
    # without quadratically replaying the list oracle in every host run.
    n = 20000
    raw, options, opt_in = fixture(n)
    ids = [o["id"] for o in options]
    expected = [
        {**raw[0], "options": ids[:3] + ["sys-00002", "sys-00003"]},
        {**raw[1], "options": ids[:3] + [f"sys-{i:05}" for i in range(n) if i % 7]},
        {**raw[2], "options": ids[:3] + [f"sys-{i:05}" for i in range(n) if i % 11]},
        {**raw[3], "options": ids[:3] + [f"sys-{i:05}" for i in range(n)
                                        if i == 6 or (i % 2 and i % 7)]},
    ]
    total += verify(raw, options, opt_in, expected)
    print(f"PASS exact preset order, group/all/explicit choices and shared dependency closure: {total} selected rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
