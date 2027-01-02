#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA7a: source-local HuCard and independent active-picture witnesses."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).with_name("conformance") / "ca7-video"))
from build import build, SCENES
from oracle import samples, pgm, ppm
from check import draw_from_tables


def generate(out):
    out.mkdir(parents=True, exist_ok=False)
    for name in SCENES:
        rom = build(name)
        colors = samples(name)
        actual = draw_from_tables(rom)
        assert colors == actual, name
        (out/f"{name}.pce").write_bytes(rom)
        (out/f"{name}.pgm").write_bytes(pgm(colors))
        (out/f"{name}.ppm").write_bytes(ppm(colors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="new directory for artifacts")
    parser.add_argument("--captures", type=Path,
                        help="directory containing externally captured native 9-bit PGM frames")
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--generate", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.generate:
        generate(args.generate)
        return 0
    with tempfile.TemporaryDirectory(prefix="ca7-video-") as folder:
        root = Path(folder)
        left, right = root/"build-a", root/"different-b"
        for directory in (left, right):
            subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()),
                            "--generate", str(directory)], check=True, cwd=root, timeout=120)
        assert sorted(p.name for p in left.iterdir()) == sorted(p.name for p in right.iterdir())
        for name in SCENES:
            for ext in ("pce", "pgm", "ppm"):
                filename = f"{name}.{ext}"
                raw = (left/filename).read_bytes()
                assert raw == (right/filename).read_bytes()
                print(filename, len(raw), hashlib.sha256(raw).hexdigest())
        print("HOST: 2 deterministic cartridges, 114688 independently calculated active pixels")
        if args.out:
            import shutil
            shutil.copytree(left, args.out)
        if args.captures:
            for name in SCENES:
                filename = f"{name}.pgm"
                assert (left/filename).read_bytes() == (args.captures/filename).read_bytes(), name
            print("EXTERNAL: supplied native color-code captures agree byte for byte")
        elif not args.build_only:
            print("SKIP: no approved pinned emulator replay or external captures")
            return 77
        else:
            print("No emulator executed; host artifact check only.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
