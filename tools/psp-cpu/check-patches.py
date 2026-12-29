#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the switches in scratch copies of files from a clean prepared tree."""
import argparse
from itertools import combinations
from pathlib import Path
import subprocess
import tempfile


LAB = Path(__file__).resolve().parent


def targets(patch):
    return {line[6:] for line in patch.read_text().splitlines() if line.startswith("+++ b/")}


def apply(source, options, paths):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in paths:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((source / name).read_bytes())
        subprocess.run([LAB / "enable.sh", root, *options], check=True)
        return {p.relative_to(root).as_posix(): p.read_bytes()
                for p in root.rglob("*") if p.is_file()}


def check_provider(source, combined):
    """Restore the provider patch independently and compare every modified byte."""
    patch = LAB.parent / "system/psp-speed.patch"
    changed = {name for name, data in combined.items() if (source / name).read_bytes() != data}
    if changed != targets(patch):
        raise ValueError("lab and provider modify different files")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in changed:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes((source / name).read_bytes())
        subprocess.run(["git", "apply", patch], cwd=root, check=True)
        for name in changed:
            if (root / name).read_bytes() != combined[name]:
                raise ValueError(f"lab and provider differ in {name}")
    print(f"All switches reproduce psp-speed.patch in {len(changed)} files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="output of prepare.sh, before enable.sh")
    parser.add_argument("--layout", action="store_true", help="also check link order using CXX")
    args = parser.parse_args()
    files = {"--" + p.stem: targets(p) for group in ("patches", "profile")
             for p in (LAB / group).glob("*.patch")}
    names = tuple(sorted("--" + p.stem for p in (LAB / "patches").glob("*.patch")))
    probes = ("--probe", "--work", "--callouts", "--bytes", "--traffic", "--streams", "--routes",
              "--access", "--egl", "--vertices")
    markers = {"bird-cheevos.h", "bird-psp.h"}

    def check(options):
        paths = markers.union(*(files[opt] for opt in options))
        output = apply(args.source, options, paths)
        for name in paths:
            changed = output[name] != (args.source / name).read_bytes()
            if changed != (name not in markers):
                raise ValueError(f"wrong set of modified files for {options}: {name}")
        if not options and output.keys() != markers:
            raise ValueError("files created with all switches off")
        return output

    def both(options):
        if check(options) != check(options[::-1]):
            raise ValueError(f"order matters for {options}")

    check(())
    check_provider(args.source, check(names))
    for scope in ((), probes):
        for name in names:
            check(scope + (name,))
        pairs = list(combinations(names, 2))
        for pair in pairs:
            both(scope + pair)
        both(scope + names)
        print(f"{len(scope)} measurement switches, {len(names)} singles, "
              f"{len(pairs)} pairs and full set in both orders")
    if args.layout:
        both(("--layout",) + probes + names)
        print("Same linker script and sources in both orders")


if __name__ == "__main__":
    main()
