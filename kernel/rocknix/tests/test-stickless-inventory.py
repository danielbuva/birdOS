#!/usr/bin/env python3
"""H1: reviewable native stick references; no device or input is opened."""
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
# Include tokens and English hint text, even when a D-pad alternative exists.
# Deliberately not a claim about opaque upstream binaries.
WORDS = re.compile(
    r"\b(?:[lr]3|(?:left|right|analog(?:ue)?)\s*stick(?:s)?|"
    r"d-?pad as (?:a )?stick|stick as d-?pad|"
    r"KIT_(?:L3|R3|STICK2?_[A-Z]+)|BTN_THUMB[LR]|ABS_(?:RX|RY)|"
    r"DEVICE_BTN_THUMB[LR]|LOOK_STICK|LOOK_PAGE_BUTTON|"
    r"SDL_(?:CONTROLLER|GAMEPAD)_AXIS_(?:LEFT|RIGHT)[XY]|"
    r"RETRO_DEVICE_(?:ID_JOYPAD_[LR]3|INDEX_ANALOG_(?:LEFT|RIGHT))|"
    r"ANALOG_STICKS|input_player1_analog_dpad_mode)\b",
    re.IGNORECASE,
)
EXTRA = {"tools/system/portmaster-control.txt",
         "kernel/rocknix/stock-root/bird-controller-profile",
         "launcher/menu.tsv"}
SUFFIXES = {".c", ".h", ".sh", ".cfg", ".ini", ".conf"}


def inventory():
    if not shutil.which("git") or not (ROOT / ".git").exists():
        print("SKIP: source inventory needs a Git checkout")
        sys.exit(77)
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "apps", "launcher", "tools/system",
         "kernel/rocknix/stock-root", "tools/retroarch", "tools/dsperate",
         "tools/pip", "tools/phone"], cwd=ROOT
    ).decode().split("\0")
    result = []
    for name in paths:
        path = Path(name)
        if not name or (path.suffix not in SUFFIXES and name not in EXTRA):
            continue
        if (".generated." in name or "/guest/" in name or "/disc/" in name
                or path.name.startswith(("check-", "test-", "ps-test-"))):
            continue
        for line in (ROOT / path).read_text(encoding="utf-8", errors="replace").splitlines():
            if WORDS.search(line):
                result.append(f"{name}\t{line.strip()}")
    return "\n".join(sorted(result)) + "\n"


expected = Path(__file__).with_name("stickless-inventory.tsv")
actual = inventory()
if sys.argv[1:] == ["--print"]:
    print(actual, end="")
else:
    assert not sys.argv[1:], "use --print to review the current inventory"
    import difflib
    old = expected.read_text(encoding="utf-8")
    assert actual == old, "".join(difflib.unified_diff(
        old.splitlines(True), actual.splitlines(True), "reviewed", "current"))
    print(f"PASS {len(actual.splitlines())} reviewed native references in "
          f"{len({line.split(chr(9))[0] for line in actual.splitlines()})} files")
