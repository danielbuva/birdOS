#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary original CHIP-8 image check; requires a native Jaxe and core-observe."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
import struct
import subprocess
import tempfile

FIXTURES = Path(__file__).resolve().parent / "conformance/jaxe"
sys.path.insert(0, str(FIXTURES))
from adapter import expected_digest

meaning = json.loads((FIXTURES / "meaning.json").read_text())
# Original program: CLS, two ordinary diagonal draws, idle loop.
ROM = b"".join(struct.pack(">H", int(word, 16)) for word in meaning["program_words"]) + bytes(meaning["sprite_bytes"])
assert hashlib.sha256(ROM).hexdigest() == meaning["original_program_sha256"]

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("observer", type=Path, nargs="?")
    ap.add_argument("core", type=Path, nargs="?")
    ns = ap.parse_args()
    if ns.observer is None or ns.core is None:
        print("SKIP: independently prepared pinned native Jaxe and core-observe required")
        return 77
    observer, core = ns.observer.resolve(strict=True), ns.core.resolve(strict=True)
    want = expected_digest(meaning)
    runs = []
    # Fresh isolated processes and empty profile directories, no BIOS.
    with tempfile.TemporaryDirectory(prefix="bird-jaxe-conformance-") as tmp:
        for trial in range(meaning["runs"]):
            directory = Path(tmp) / str(trial)
            directory.mkdir()
            rom = directory / "diag.ch8"
            rom.write_bytes(ROM)
            out = subprocess.run(
                [observer, core, rom, "play", "0", str(meaning["frames"]), "0"], cwd=directory,
                check=True, capture_output=True, text=True, timeout=30,
            ).stdout
            lines = out.splitlines()
            assert meaning["native_av_line"] in lines
            assert lines[-1] == "bird-closed"
            rows = [line.split() for line in lines if line.startswith("bird-frame ")]
            assert len(rows) == meaning["frames"]
            for index, row in enumerate(rows):
                assert int(row[1]) == index and row[3] == "0", row
                assert row[4:6] == [str(meaning["output_size"][0] * meaning["output_size"][1]), want], row
                assert row[7] == "0", row
            runs.append(out)
    assert runs[0] == runs[1]
    print("PASS: 240 exact ordinary raster digests, silent PCM, two clean sessions")
    print("original ROM sha256:", hashlib.sha256(ROM).hexdigest())
    print("core sha256:", hashlib.sha256(core.read_bytes()).hexdigest())
    print("observer log sha256:", hashlib.sha256(runs[0].encode()).hexdigest())
    print("native host only; supplied binary provenance must be established separately")


if __name__ == "__main__":
    raise SystemExit(main())
