#!/usr/bin/env python3
"""H1: review native input-reference files, without freezing their lines.

An input token is a review candidate, not proof that no D-pad alternative
exists. Prose/hint references are listed separately and do not gate builds.
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
CODE = re.compile(
    r"\b(?:KIT_(?:L3|R3|STICK2?_[A-Z]+)|BTN_THUMB[LR]|"
    r"ABS_(?:X|Y|RX|RY)|DEVICE_BTN_THUMB[LR]|LOOK_STICK|LOOK_PAGE_BUTTON|"
    r"SDL_(?:CONTROLLER|GAMEPAD)_AXIS_(?:LEFT|RIGHT)[XY]|"
    r"RETRO_DEVICE_(?:ID_JOYPAD_[LR]3|INDEX_ANALOG_(?:LEFT|RIGHT))|"
    r"ANALOG_STICKS|input_player1_analog_dpad_mode)\b"
)
MAPPING = re.compile(r"\b(?:leftstick|rightstick|stylus_axis\s*=\s*(?:left|right))\b", re.I)
HINT = re.compile(
    r"\b(?:[lr]3|(?:left|right|analog(?:ue)?)\s*stick(?:s)?|"
    r"d-?pad as (?:a )?stick|stick as d-?pad)\b", re.IGNORECASE
)
C_LITERAL_OR_COMMENT = re.compile(
    r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
    re.DOTALL,
)
SUFFIXES = {".c", ".h", ".sh", ".cfg", ".ini", ".conf"}
EXTRA = {"tools/system/portmaster-control.txt",
         "kernel/rocknix/stock-root/bird-controller-profile",
         "launcher/menu.tsv"}


def code_only(text):
    # Keep line boundaries so the advisory inventory remains easy to review.
    return C_LITERAL_OR_COMMENT.sub(lambda m: "\n" * m.group().count("\n") + " ", text)


def inventory(sources):
    controls, hints = set(), []
    for name, text in sources.items():
        path = Path(name)
        if path.suffix in {".c", ".h"}:
            active = code_only(text)
        else:
            # Configurations and scripts carry symbolic control names too.
            active = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
        if CODE.search(active) or (path.suffix in {".cfg", ".ini", ".conf"} and MAPPING.search(active)):
            controls.add(name)
        for line in text.splitlines():
            if HINT.search(line):
                hints.append((name, line.strip()))
    return controls, hints


def unreviewed(candidates, reviewed):
    return candidates - reviewed


def check_inventory():
    reviewed = {"apps/example/one.c"}
    ordinary = {"apps/example/one.c": "if (button == KIT_L3) select();"}
    changed = {"apps/example/one.c": "if (button == KIT_R3) select();\n"
               "if (button == KIT_STICK_LEFT) move();"}
    prose = {"apps/example/one.c": 'const char *name = "L3 or R3";',
             "apps/example/two.c": '/* optional left stick */\nconst char *name = "R3";'}
    assert not unreviewed(inventory(ordinary)[0], reviewed)
    assert not unreviewed(inventory(changed)[0], reviewed)
    assert not unreviewed(inventory(prose)[0], reviewed)
    assert unreviewed(inventory({**ordinary, "apps/example/two.c":
                                "if (button == KIT_R3) select();"})[0], reviewed) == {
                                    "apps/example/two.c"}


def main():
    if not shutil.which("git") or not (ROOT / ".git").exists():
        print("SKIP: stickless inventory needs a Git checkout")
        return 77
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "apps", "launcher", "tools/system",
         "kernel/rocknix/stock-root", "tools/retroarch", "tools/dsperate",
         "tools/pip", "tools/phone"], cwd=ROOT
    ).decode().split("\0")
    sources = {}
    for name in paths:
        path = Path(name)
        if not name or (path.suffix not in SUFFIXES and name not in EXTRA):
            continue
        if (".generated." in name or "/guest/" in name or "/disc/" in name
                or path.name.startswith(("check-", "test-", "ps-test-"))):
            continue
        sources[name] = (ROOT / path).read_text(encoding="utf-8", errors="replace")
    controls, hints = inventory(sources)
    if sys.argv[1:] == ["--print"]:
        for name in sorted(controls):
            print("INPUT\t" + name)
        for name, line in hints:
            print("HINT\t" + name + "\t" + line)
        return 0
    assert not sys.argv[1:], "use --print to inspect current references"
    reviewed = {line.split("\t", 1)[0] for line in
                (HERE / "stickless-inventory.tsv").read_text().splitlines()
                if line and not line.startswith("#")}
    check_inventory()
    new = unreviewed(controls, reviewed)
    assert not new, "Review new native input-reference files: " + ", ".join(sorted(new))
    print(f"PASS {len(controls)} reviewed input-reference files; "
          f"{len(hints)} advisory hint mentions in {len({p for p, _ in hints})} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
