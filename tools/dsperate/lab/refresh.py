#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replace only the eight drawing units of the birdOS DSperate GCC profile."""
import argparse
import hashlib
import io
from pathlib import Path
import tarfile

UNITS = ("engine2d", "engine2d_regs", "gpu", "gpu3d", "render3d", "kernels_neon", "kernels_ref", "texcache")
DRAWING = {"src#core#CMakeFiles#dsperate_core.dir#gpu#" + unit + ".cpp.gcda" for unit in UNITS}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def records(path):
    result = {}
    with tarfile.open(path, "r:xz") as tar:
        for info in tar:
            name = info.name.removeprefix("./")
            if info.isdir() and name in (".", ""):
                continue
            if (not info.isfile() or "/" in name or name in result or
                    (name != "MANIFEST" and not name.endswith(".gcda"))):
                raise SystemExit(f"Unexpected profile member {info.name}")
            result[name] = tar.extractfile(info).read()
    if len(result) != 202 or not result.keys() >= DRAWING | {"MANIFEST"}:
        raise SystemExit("Expected the 201 compiler files and their manifest")
    magic = result[min(DRAWING)][:8]
    if not magic.startswith(b"adcg") or any(len(data) < 32 or data[:8] != magic
                                              for name, data in result.items() if name != "MANIFEST"):
        raise SystemExit("Incomplete counters or inconsistent GCC versions")
    return result


def check_build(root, reference):
    # GCC's identifiers for file-local functions include the source path.
    # Neither prefix-map flag is enough to relocate these counters.
    required = {
        "CMAKE_HOME_DIRECTORY:INTERNAL=/work/dsperate/src",
        "CMAKE_CACHEFILE_DIR:INTERNAL=/work/dsperate/build",
        "CMAKE_BUILD_TYPE:STRING=Release",
        "CMAKE_CXX_FLAGS_RELEASE:STRING=-O3 -DNDEBUG",
        "DSPERATE_PGO_DIR:PATH=/work/dsperate/profile",
        "DSPERATE_PGO:STRING=use",
        "DSPERATE_PGO_STRICT:BOOL=ON",
        "DSPERATE_TUNE:STRING=-mcpu=cortex-a53 -fprofile-partial-training",
        "DSPERATE_JIT:BOOL=ON",
        "DSPERATE_GLES:BOOL=ON",
        "DSPERATE_NEON:BOOL=ON",
        "DSPERATE_VULKAN:BOOL=OFF",
        "CMAKE_CXX_FLAGS:STRING=",
    }
    absent = required.difference((root / "build/CMakeCache.txt").read_text().splitlines())
    if absent:
        raise SystemExit("Need a release-path profile with these settings\n" + "\n".join(sorted(absent)))
    flags = (root / "build/build.ninja").read_text()
    if "-flto" not in flags or "-fprofile-use=/work/dsperate/profile" not in flags:
        raise SystemExit("Missing release flags")
    data = (root / "training.out").read_bytes()
    if (root / "training.out").samefile(reference):
        raise SystemExit("The comparison needs the separate control output")
    if len(data.splitlines()) != 150 or data != reference.read_bytes():
        raise SystemExit("Expected all three training drivers to match the control")
    log = (root / "use.log").read_text()
    if (not log or "not found in profile data" in log or "coverage-mismatch" in log or "control flow of function" in log or
            any("profile count data file not found" in line and "#gpu#" in line for line in log.splitlines())):
        raise SystemExit("Failed validation of training counts")
    header, *lines = (root / "profile/MANIFEST").read_text().splitlines()
    if header != "fingerprint " + (root / "build/pgo-fingerprint").read_text().strip():
        raise SystemExit("Wrong training fingerprint")
    try:
        hashes = {path.removeprefix("./"): sha for sha, path in (row.split() for row in lines)}
    except ValueError:
        raise SystemExit("Invalid training manifest") from None
    if len(hashes) != len(lines) or not hashes.keys() >= DRAWING:
        raise SystemExit("Incomplete or duplicate training records")
    return digest(data), hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path, help="unmodified profile.tar.xz from before the drawing changes")
    parser.add_argument("control", type=Path, help="training.out from the matching control")
    parser.add_argument("trained", type=Path, help="complete profile.sh output built at /work/dsperate")
    parser.add_argument("output", type=Path, help="new archive to verify before installing")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("write to a new file")
    training, hashes = check_build(args.trained, args.control)
    old = records(args.original)
    changed = old.copy()
    note = old["MANIFEST"].decode().splitlines()
    if len(note) != 2 or not note[0].startswith("fingerprint ") or not note[1].startswith("date "):
        parser.error("start from the original unmixed compiler profile")
    # The release recipe adjusts the first line to its own fingerprint.
    # CMake also tracks this file to invalidate cached objects.
    note[1] = "base-" + note[1]
    note.append("base-sha256 " + digest(args.original.read_bytes()))
    note.append("gpu-training-sha256 " + training)
    for name in sorted(DRAWING):
        data = (args.trained / "profile" / name).read_bytes()
        if len(data) < 32 or data[:8] != old[name][:8] or digest(data) != hashes[name]:
            raise SystemExit(f"Damaged or incompatible counters for {name}")
        changed[name] = data
        note.append(f"{hashes[name]}  ./{name}")
    changed["MANIFEST"] = ("\n".join(note) + "\n").encode()
    with tarfile.open(args.output, "x:xz") as tar:
        for name, data in sorted(changed.items()):
            member = tarfile.TarInfo("./" + name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    actual = records(args.output)
    if actual != changed or any(actual[name] != old[name] for name in old.keys() - DRAWING - {"MANIFEST"}):
        raise SystemExit("Unexpected change to counters")
    print(len(DRAWING), "drawing files refreshed,", len(old) - 1 - len(DRAWING), "others identical")


if __name__ == "__main__":
    main()
