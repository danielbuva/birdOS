#!/usr/bin/env python3
"""CF1: independently build the actual Photos recipe with pinned local sources."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import time

# Extracted regular-file trees: sorted relative pathname, NUL, raw file SHA256.
# These are not source archive checksums. Re-lock on an intentional source update.
REVISIONS = {
    "libjpeg-turbo": "1c00544ba99ec151c3f4aa3c93c099f9079950cc",
    "zlib": "da607da739fa6047df13e66a2af6b8bec7c2a498",
    "libpng": "cd952f49f95bb27154ae77dbb103032d95f6e580",
    "libwebp": "4fa21912338357f89e4fd51cf2368325b59e9bd9",
    "stb": "21866938dc8288aec83f31bb02e655a0d3847cd7",
    "libde265": "ba62bf4cfb3242f3bf0a45617ff09e35236e4d82",
    "libheif": "12a259a5882dd99d45ec5fc77e296a3b620d1e2e",
}
PINS = {
    "libjpeg-turbo": "21488999e4364ee175057b4bccb29d46aae6248d64ffd35a35ca709c703b7b31",
    "zlib": "efdbaac034ebb018c8093e916011dc76c9f8030757c45a7553210425c349171e",
    "libpng": "bf5e3df1b383e8ed86b3bb3ca308cf400cf6b90c1fd0fde992da21359c60781d",
    "libwebp": "bc4bbc50fa3db0c53a03b53be5de9ef495cd305da65f25c6a4c31f74ca9fd6a8",
    "stb": "29c9f2f252b458242d156b1d80a55c41bf008cad701f28c169966998f6d22bcd",
    "libde265": "648447de2c5287474534b76a5b9992cfe513bf035c481a5eb7f53812f7c58f5c",
    "libheif": "ab66c798c2eb5df1f88f9949d568bd1d42338d29d37d807abd1afb1a6e8431f6",
}


def inventory(root):
    files = {}
    for path in sorted(root.rglob("*")):
        assert not path.is_symlink(), path
        if path.is_file():
            files[path.relative_to(root).as_posix()] = (stat.S_IMODE(path.stat().st_mode), path.read_bytes())
        else:
            assert path.is_dir(), path
    assert files, root
    return files


def digest(root):
    sha = hashlib.sha256()
    for name, (_, data) in inventory(root).items():
        sha.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    return sha.hexdigest()


def build(repo, upstream, root, cc, cxx, stamp, jobs):
    checkout, sources, scratch = (root / name for name in ("repo", "sources", "tmp"))
    (checkout / "apps").mkdir(parents=True)
    (checkout / "LICENSES").mkdir()
    (checkout / "launcher").mkdir()
    sources.mkdir()
    scratch.mkdir()
    for name in ("photos", "kit"):
        shutil.copytree(repo / "apps" / name, checkout / "apps" / name)
    for header in (repo / "launcher").glob("*.h"):
        shutil.copy2(header, checkout / "launcher" / header.name)
    for path in ("LICENSE", "LICENSES/GPL-3.0.txt"):
        shutil.copy2(repo / path, checkout / path)
    for name in PINS:
        shutil.copytree(upstream / name, sources / name)
    # Limit the unchanged recipe's getconf-derived parallelism on shared hosts.
    bindir = root / "bin"
    bindir.mkdir()
    getconf = shutil.which("getconf")
    wrapper = bindir / "getconf"
    wrapper.write_text(f'#!/bin/sh\nif [ "$*" = "_NPROCESSORS_ONLN" ]; then echo {jobs}; else exec "{getconf}" "$@"; fi\n')
    wrapper.chmod(0o755)
    env = dict(os.environ, CC=cc, CXX=cxx, LC_ALL="C", TZ="UTC", TMPDIR=str(scratch),
               SOURCE_DATE_EPOCH=str(stamp), PATH=str(bindir) + os.pathsep + os.environ["PATH"])
    out = root / "pkg"
    start = time.monotonic()
    subprocess.run(["bash", str(checkout / "apps/photos/build.sh"), str(out)],
                   check=True, cwd=sources, env=env, timeout=1800)
    print(f"recipe completed in {time.monotonic()-start:.1f}s", flush=True)
    return inventory(out)


def first_difference(left, right):
    for index, (a, b) in enumerate(zip(left, right)):
        if a != b:
            return index
    return min(len(left), len(right)) if len(left) != len(right) else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--inputs", type=Path, help="pinned extracted upstream source directory")
    parser.add_argument("--cc", default=os.environ.get("CC", "aarch64-linux-gnu-gcc"))
    parser.add_argument("--cxx", default=os.environ.get("CXX", "aarch64-linux-gnu-g++"))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.inputs is None or not args.inputs.is_dir():
        print("SKIP: Photos requires separately available pinned sources")
        return 77
    cc, cxx = shutil.which(args.cc), shutil.which(args.cxx)
    if not all((cc, cxx, shutil.which("cmake"), shutil.which("getconf"))):
        print("SKIP: required build facilities absent")
        return 77
    cc, cxx = str(Path(cc).absolute()), str(Path(cxx).absolute())
    for compiler in (cc, cxx):
        target = subprocess.check_output([compiler, "-dumpmachine"], text=True).strip()
        assert target.startswith("aarch64"), (compiler, target)
        print(subprocess.check_output([compiler, "--version"], text=True).splitlines()[0], flush=True)
    locks = dict((fields[1], fields[4]) for fields in
                 (line.split("\t") for line in (args.repo / "apps/photos/upstream.tsv").read_text().splitlines())
                 if fields[0] == "git")
    assert locks == REVISIONS, (locks, REVISIONS)
    for name, expected in PINS.items():
        source = args.inputs / name
        if not source.is_dir():
            print(f"SKIP: missing pinned source {source}")
            return 77
        actual = digest(source)
        assert actual == expected, (name, expected, actual)
    with tempfile.TemporaryDirectory(prefix="bird-photos-a-") as a, tempfile.TemporaryDirectory(prefix="bird-photos-other-b-") as b:
        left = build(args.repo.resolve(), args.inputs.resolve(), Path(a), cc, cxx, 946684800, args.jobs)
        right = build(args.repo.resolve(), args.inputs.resolve(), Path(b), cc, cxx, 1577836800, args.jobs)
        assert left.keys() == right.keys(), (left.keys(), right.keys())
        assert {"bin/photos", "bin/photos-heic"} <= left.keys()
        for name, (mode, data) in left.items():
            other_mode, other = right[name]
            offset = first_difference(data, other)
            assert mode == other_mode and offset is None, (name, mode, other_mode, offset)
            print(f"{name}: {len(data)} bytes mode={mode:o} sha256={hashlib.sha256(data).hexdigest()}")
        print(f"PASS Photos: {len(left)} files, {sum(len(d) for _,d in left.values())} bytes, separate roots and epochs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
