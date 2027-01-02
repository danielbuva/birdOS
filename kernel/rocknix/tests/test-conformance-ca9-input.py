#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original WS/WSC keypad witness. Optional external native core, no BIOS."""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent / "conformance"
sys.path[:0] = [str(ROOT / "ca9-input"), str(ROOT / "gb-video")]
from build import build
from adapter import capture

CORE_PIN = "b1f50c4e4f5dc68c95a1c6add268ab9877d195dc360dbafba246177d10b705af"
# Public libretro controller descriptors and WSdev matrix, not output-derived.
# Each value is (RetroPad ID, tile column, tile row).
BUTTONS = {
    "y_up": (13, 4, 4), "y_right": (11, 5, 4),
    "y_down": (12, 6, 4), "y_left": (10, 7, 4),
    "x_up": (4, 4, 7), "x_right": (7, 5, 7),
    "x_down": (5, 6, 7), "x_left": (6, 7, 7),
    "start": (3, 5, 10), "a": (8, 6, 10), "b": (0, 7, 10),
}
# Neutral, every independent key, hold repeated, change one key while
# holding others, diagonals on both pads, and release to neutral.
STATES = [()] + [(name,) for name in BUTTONS] + [
    (), ("x_up", "a"), ("x_up", "a"),
    ("x_right", "a"), ("x_right", "a", "y_down"),
    ("x_right", "y_down"), ("x_right", "x_down", "y_up", "y_left"),
    ("a", "b", "start"), ("b",), (), (),
]
WIDTH, HEIGHT = 224, 144
PHASE = 5


def picture(state):
    foreground = {(2, 2)} | {(BUTTONS[name][1], BUTTONS[name][2]) for name in state}
    result = bytearray()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            result.extend(b"\0\0\0" if (x // 8, y // 8) in foreground else b"\xff\xff\xff")
    return bytes(result)


def check_core(core, model, run, cart, directory):
    directory.mkdir()
    checkpoints = set(range(PHASE - 2, len(STATES) * PHASE, PHASE))
    checkpoints.update(range(PHASE - 1, len(STATES) * PHASE, PHASE))
    images = capture(core, cart, len(STATES) * PHASE, {}, geometry=(WIDTH, HEIGHT),
                     inputs=lambda f: [BUTTONS[name][0] for name in STATES[f // PHASE]],
                     checkpoints=checkpoints, directories=directory,
                     fullpath_contract=True)
    assert len(images) == len(checkpoints)
    for frame, actual in zip(sorted(checkpoints), images):
        state = STATES[frame // PHASE]
        expected = picture(state)
        if actual != expected:
            mismatch = next((i // 3 for i, (a, b) in enumerate(zip(actual, expected)) if a != b), -1)
            raise AssertionError(f"{model} run {run} frame {frame} {state}: pixel "
                                 f"({mismatch % WIDTH},{mismatch // WIDTH}) differs")
    assert not list(directory.iterdir()), "unexpected output in empty synthetic runtime directory"
    return len(images)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, help="explicit trusted native Beetle WonderSwan core")
    parser.add_argument("--sha256", default=CORE_PIN, help="expected SHA-256 of supplied core")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-ca9-input-") as tmp:
        d = Path(tmp)
        left, right = build(d / "build1"), build(d / "build2")
        for a, b in zip(left, right):
            assert a.read_bytes() == b.read_bytes()
            print(a.suffix, "reproducible", hashlib.sha256(a.read_bytes()).hexdigest())
        if args.core is None:
            print("2 deterministic original cartridges; native replay not requested")
            return
        core = args.core.resolve()
        assert hashlib.sha256(core.read_bytes()).hexdigest() == args.sha256
        total = 0
        for model, cart in zip(("WS", "WSC"), left):
            for run in (1, 2):
                n = check_core(core, model, run, cart, d / f"{model}-{run}")
                print(f"{model} run {run}: {n} exact full-frame checkpoints")
                total += n
        print(f"{total} full-frame host stand-in checkpoints passed; no hardware result")


if __name__ == "__main__":
    main()
