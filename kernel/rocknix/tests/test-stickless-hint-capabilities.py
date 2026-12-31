#!/usr/bin/env python3
"""V5: inventory physical stick/click mentions in native UI strings and words.

The device contract cannot yet express absent sticks or click buttons separately.
The RG35XX SP has no sticks (devices/README.md). Test review coverage, not an
assertion that its present binary already hides all unavailable controls.
"""
from collections import Counter
from pathlib import Path
import re
import json
import subprocess

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
TREES = ("apps", "launcher", "tools/system", "tools/pip", "tools/dsperate",
         "kernel/rocknix/stock-root")
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.S)
STICK = re.compile(r"\b(?:L3|R3|sticks?)\b", re.I)


def mentions(source):
    """Only C string tokens, not commented examples or control identifiers."""
    return Counter(m.group()[1:-1] for m in TOKEN.finditer(source)
                   if m.group().startswith('"') and STICK.search(m.group()))


def inventory():
    paths = subprocess.check_output(["git", "ls-files", "-z", *TREES],
                                    cwd=ROOT).decode().split("\0")
    result = Counter()
    for name in paths:
        p = Path(name)
        if p.suffix not in (".c", ".h") or ".generated." in name or "/guest/" in name:
            continue
        if p.name.startswith(("test-", "check-")):
            continue
        for literal, count in mentions((ROOT / p).read_text(errors="replace")).items():
            result[name, literal] += count
    return result


def translated_keys():
    # English is the key even in languages where 'stick' is not a Latin word.
    result = {}
    for folder in ("menu-text", "screen-text"):
        for path in sorted((ROOT / "launcher" / folder).glob("*.tsv")):
            for line in path.read_text().splitlines():
                if "\t" not in line:
                    continue
                key, value = line.split("\t", 1)
                if STICK.search(key):
                    result.setdefault((folder, key), set()).add(path.stem)
    return result


def read_review():
    native, translated = {}, {}
    for line in (HERE / "stickless-hint-capabilities.tsv").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        kind, path, count, capability, disposition, encoded = line.split("\t", 5)
        literal = json.loads(encoded)
        assert capability in {"left", "right", "left+right", "L3", "R3", "L3+R3",
                              "virtual", "grammar", "mapping", "unknown-stick"}
        assert disposition in {"build-choice", "external-choice", "virtual", "non-display"}
        dst = native if kind == "native" else translated
        assert kind in {"native", "words"} and (path, literal) not in dst
        dst[path, literal] = (int(count), capability, disposition)
    return native, translated


def unreviewed(actual, native):
    return {key: n for key, n in actual.items() if n > native.get(key, (0,))[0]}


def main():
    assert mentions('/* "LEFT STICK" */ // "R3"\n"DPAD" KIT_L3; "L3 + R3 ZOOM"') == {
        "L3 + R3 ZOOM": 1}
    assert mentions('"STICK MOVE" "STICK MOVE" "D-PAD AS STICK"') == {
        "STICK MOVE": 2, "D-PAD AS STICK": 1}
    key = ("example.c", "L3 + R3 ZOOM")
    reviewed = {key: (1, "L3+R3", "build-choice")}
    assert not unreviewed({key: 1}, reviewed)
    assert unreviewed({key: 2}, reviewed) == {key: 2}
    assert unreviewed({("example.c", "STICK MOVE"): 1}, reviewed) == {("example.c", "STICK MOVE"): 1}
    actual = inventory()
    native, translated = read_review()
    more = unreviewed(actual, native)
    assert not more, f"Review new/extra physical-control string uses: {more}"
    words = translated_keys()
    assert words.keys() <= translated.keys(), f"Review new translated choices: {words.keys()-translated.keys()}"
    # All current translated candidate keys have nine translations.
    for key, langs in words.items():
        assert len(langs) == translated[key][0], (key, langs)
    report = [(p, s, *native[p, s][1:]) for p, s in sorted(actual)
              if native[p, s][2] in {"build-choice", "external-choice"}]
    for path, literal, cap, disposition in report:
        print(f"{disposition}\t{cap}\t{path}\t{literal}")
    print(f"PASS {sum(actual.values())} native string occurrences, {len(words)} translated keys; "
          f"{len(report)} displayed/choice candidates need an explicit capability decision")
    print("RG35XX SP: no sticks; L3/R3 must be independent build-time facts. "
          "Other device wiring unverified; external controllers separate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
