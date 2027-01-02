#!/usr/bin/env python3
"""CK: bounded source wording review for ordinary native app UI literals.

A missing translation in this report is an exact-key fallback candidate;
a width or shared-label finding needs a rendered screen or human review.
The audit does not change language packs, source strings or saved keys.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import runpy
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
APPS = (
    "calculator", "clock", "files", "photos", "notes", "terminal", "picture",
    "screen", "battery", "playtime", "radio", "tv", "guide", "shortcuts",
    "scraper", "achievements", "file-transfer",
)
# Literal argument positions of calls documented in apps/kit/bird-kit.h.
CALLS = {
    "kit_word": (0,), "kit_help": (0,), "kit_status": (0,), "kit_page": (0,),
    "kit_message": (0, 1), "kit_confirm": (0, 1, 2, 3),
    "kit_choose": (0,), "kit_ask": (0, 1), "kit_text_cut": (5,),
    "kit_text_right": (4,), "kit_text_center": (3,), "kit_text_wrap": (5,),
}
TOKEN = re.compile(
    r'//[^\n]*|/\*.*?\*/|"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|'
    r'[A-Za-z_][A-Za-z_0-9]*|[^\s]', re.S
)
STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def literals(source):
    """Return (line, API, position, English) for simple direct C arguments.

    Adjacent unprefixed string literals are joined. Balanced nested expressions
    are skipped as arguments, not mistaken for the outer call's literals.
    Comments, char constants, escaped newlines, dynamic values and macros are
    intentionally not interpreted.
    """
    tokens = [m for m in TOKEN.finditer(source)
              if not m.group().startswith(("//", "/*"))]
    values = [m.group() for m in tokens]
    for i, name in enumerate(values):
        if name not in CALLS or values[i+1:i+2] != ["("]:
            continue
        arg, current, stack = 0, [], []
        for j in range(i+2, len(values)):
            value = values[j]
            if value in ("(", "[", "{"):
                stack.append({"(": ")", "[": "]", "{": "}"}[value])
            elif stack and value == stack[-1]:
                stack.pop()
            elif not stack and value in (",", ")"):
                if arg in CALLS[name] and current and all(
                        STRING.fullmatch(t) for t in current):
                    english = "".join(STRING.fullmatch(t)[1] for t in current)
                    english = english.replace(r'\"', '"').replace(r"\'", "'")
                    if english and "\\" not in english:
                        yield source.count("\n", 0, tokens[i].start()) + 1, name, arg, english
                if value == ")":
                    break
                arg, current = arg+1, []
                continue
            current.append(value)


def menu_module(root):
    spec = importlib.util.spec_from_file_location("wording_menu", root/"generate-launcher-menu.py")
    menu = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = menu
    spec.loader.exec_module(menu)
    return menu


def keyfold(value):
    return unicodedata.normalize("NFC", value).casefold()


def obsolete_terms(root):
    # Only the precise retired English phrases in WORDING's own before/after
    # table. Context-marked entries and duplicate alternatives are not gates.
    policy = (root/"docs/WORDING.md").read_text(encoding="utf-8")
    table = policy.split("## Pairs from our own texts", 1)[1].split("## The website", 1)[0]
    result = {}
    for line in table.splitlines():
        if line.startswith("|") and not line.startswith(("| Before", "| ---")):
            old, new = (s.strip() for s in line.strip("|").split("|"))
            if "(" not in old and ")" not in old:
                result[old] = new
    return result


def audit(root=ROOT):
    menu = menu_module(root)
    home, settings, words = menu.parse(menu.SOURCE.read_text(encoding="utf-8"))
    order = menu.live(home, settings)
    slots = menu.slots(order, settings, words)
    english_menu = menu.texts(order, settings, words)
    # Includes waiting languages, not just the currently offered list.
    codes = sorted({p.stem for p in menu.TEXTS.glob("*.tsv")} &
                   {p.stem for p in menu.SCREENS.glob("*.tsv")})
    invariant = set((menu.SCREENS/"same.txt").read_text(encoding="utf-8").splitlines())
    locations = {}
    helps = set()
    app_keys = {app: set() for app in APPS}
    for app in APPS:
        for path in sorted((root/"apps"/app).glob("*")):
            if path.suffix not in (".c", ".h") or not path.is_file():
                continue
            source = path.read_text(encoding="utf-8")
            for line, api, position, english in literals(source):
                app_keys[app].add(english)
                locations.setdefault(english, set()).add(
                    f"{path.relative_to(root).as_posix()}:{line} {api}[{position}]")
                if api == "kit_help":
                    helps.add(english)
    retired = obsolete_terms(root)
    previous = [
        {"english": old, "replacement": new,
         "locations": sorted(locations.get(old, set()) |
                             {f"menu: {slot}" for slot, text in zip(slots, english_menu)
                              if text == old})}
        for old, new in sorted(retired.items())
        if old in locations or old in english_menu
    ]
    inventory = set(runpy.run_path(str(root/"tools/words.py"))["SCREENS"])
    direct_files = {location.rsplit(":", 1)[0] for keys in locations.values()
                    for location in keys}
    report = {
        "scope": "direct literal UI calls, top-level C and headers in named native apps",
        "apps": {app: len(keys) for app, keys in app_keys.items()},
        "distinct_direct_keys": len(locations),
        "direct_files_outside_existing_inventory": sorted(direct_files - inventory),
        "english_help_width_candidates": [
            {"english": key, "columns": menu.columns(key),
             "locations": sorted(locations[key])}
            for key in sorted(helps) if menu.columns(key) > 51
        ],
        "retired_phrases_present": previous,
        "languages": {},
    }
    for code in codes:
        own = menu.screen_words(code)
        known = set(own) | invariant
        live = menu.translated(code, (menu.TEXTS/f"{code}.tsv").read_text(encoding="utf-8"),
                               order, settings, words)
        # Compare only literal, short, exactly matching generic menu text.
        # Multiple contextual menu variants are retained; none is auto-fixed.
        labels = {}
        for slot, english, translated in zip(slots, english_menu, live):
            if (english in locations and english in own and english.isupper()
                    and len(english) <= 18 and not re.search(r"[%?:/]", english)):
                labels.setdefault(english, []).append((slot, translated))
        differences = [
            {"english": key, "screen": own[key],
             "menu": [{"slot": slot, "text": text} for slot, text in rows],
             "locations": sorted(locations[key])}
            for key, rows in sorted(labels.items())
            if all(keyfold(text) != keyfold(own[key]) for _, text in rows)
        ]
        missing = [
            {"english": key, "locations": sorted(locations[key])}
            for key in sorted(set(locations) - known)
        ]
        # WORDING's nominal 51-cell threshold applies to help lines. Do not
        # use this on body/wrapped text, and don't call overflow a clipping bug.
        wide = [
            {"english": key, "text": own.get(key, key),
             "columns": menu.columns(own.get(key, key)),
             "locations": sorted(locations[key])}
            for key in sorted(helps)
            if menu.columns(own.get(key, key)) > 51
        ]
        report["languages"][code] = {
            "missing": missing,
            "missing_by_app": {app: len(keys-known) for app, keys in app_keys.items()},
            "help_width_candidates": wide,
            "different_short_menu_labels": differences,
            "catalog_keys_without_direct_call": len(set(own) - locations.keys()),
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="include exact texts and locations")
    args = parser.parse_args()
    report = audit()
    if args.json:
        # JSON is a UTF-8 interchange stream, independent of the host locale.
        sys.stdout.buffer.write((json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))
        return
    print(f"{report['distinct_direct_keys']} distinct direct UI literals across {len(APPS)} apps")
    print(f"{len(report['direct_files_outside_existing_inventory'])} direct-call files outside tools/words.py inventory")
    print(f"en: {len(report['english_help_width_candidates'])} nominal wide help lines")
    for code, row in report["languages"].items():
        print(f"{code}: {len(row['missing'])} fallback candidates, "
              f"{len(row['help_width_candidates'])} nominal wide help lines, "
              f"{len(row['different_short_menu_labels'])} menu/app term candidates")
    print(f"{len(report['retired_phrases_present'])} exact retired English phrases in audited calls/menu")
    print("Review only: dynamic text, wrapped fit, real pixels and native wording remain unverified.")


if __name__ == "__main__":
    main()
