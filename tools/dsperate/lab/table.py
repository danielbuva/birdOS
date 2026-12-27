#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare a series of plain and independently trained drawing builds."""
import argparse
import hashlib
from pathlib import Path
from statistics import mean
import subprocess

import count


def workload(suite):
    if suite == "raster":
        for bins, pictures in ((None, (2, 3, 4)), ("fwd", (2, 3, 4)), ("each", (2,))):
            for shape in ("short", "long"):
                yield bins, shape, pictures
        for shape in ("town", "race", "flat"):
            yield None, shape, (2, 4)
    elif suite == "geometry":
        for shape in ("short", "long", "strip", "wide"):
            yield None, shape, (2, 3, 4)
    elif suite == "layers":
        for pictures in (4, 8, 12):
            yield None, "", (pictures,)
    elif suite == "display":
        for width in ("", "8", "16", "32"):
            yield None, width, (64,)


def check(path, trained):
    build = path / "build"
    mode = "use" if trained else "OFF"
    flags = (build / "build.ninja").read_text()
    if (f"DSPERATE_PGO:STRING={mode}" not in (build / "CMakeCache.txt").read_text().splitlines()
            or ("-fprofile-use=" in flags) != trained or "-flto" not in flags):
        raise SystemExit(f"{build} needs LTO and DSPERATE_PGO={mode}")
    if trained:
        profile = path / "profile"
        fingerprint, *entries = (profile / "MANIFEST").read_text().splitlines()
        if fingerprint != "fingerprint " + (build / "pgo-fingerprint").read_text().strip() or not entries:
            raise SystemExit(f"invalid compiler fingerprint or empty profile in {path}")
        for entry in entries:
            digest, file = entry.split(maxsplit=1)
            if hashlib.sha256((profile / file).read_bytes()).hexdigest() != digest:
                raise SystemExit(f"changed training data in {path} for {file}")
    return build / "tests" / "drawing"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plugin", type=Path, required=True)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--size", default="aarch64-linux-gnu-size")
    p.add_argument("suite", choices=["raster", "geometry", "layers", "display"])
    p.add_argument("versions", nargs="+", help="paths without the -plain or -pgo suffix")
    args = p.parse_args()
    args.top = args.families = 0

    expected = {}
    first = None
    profiles = set()
    for version in args.versions:
        dest = Path(version + "-pgo")
        trained = check(dest, True)
        plain = check(Path(version + "-plain"), False)
        if (dest / "profile").resolve() in profiles:
            raise SystemExit(f"reused profile directory in {dest}")
        profiles.add((dest / "profile").resolve())
        training = (dest / "training.out").read_bytes()
        if not training or first is not None and training != first:
            raise SystemExit(f"training results differ in {dest}")
        first = training
        print(version, flush=True)
        for label, binary in (("plain", plain), ("PGO", trained)):
            size = subprocess.check_output([args.size, binary], text=True).splitlines()[-1].split()
            print(label, "text data bss", *size[:3])
            for bins, case, pictures in workload(args.suite):
                args.bins = bins
                costs = []
                for n in pictures:
                    cmd = [args.suite, str(n)] + ([case] if case else [])
                    result, output = count.measure(args, binary, cmd)
                    # Bin order and compiler options must not affect a picture.
                    if expected.setdefault(tuple(cmd), output) != output:
                        raise SystemExit(f"output differs in {version} {label} {bins} {cmd}")
                    costs.append(result["cycles"])
                print(f"{bins or 'whole':<6} {case or 'all':<6} {mean(costs):11,.0f}",
                      "for", *pictures, flush=True)


if __name__ == "__main__":
    main()
