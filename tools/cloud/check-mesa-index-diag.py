#!/usr/bin/env python3
"""Verify the unselected Mesa index diagnostic; never build or install Mesa."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MESAHASH = "51aa686ca4060e38711a9e8f60c8f1efaa516baf411946ed7f2c265cd582ca4c"
BRHASH = "fa79fa606387b3d485a6cfd30eb2302b2cc30775ffb668f2a1269ff4c9674b6b"
HEADER = "src/gallium/auxiliary/util/u_bird_index_diag.h"
FILES = (
    "src/gallium/auxiliary/util/u_vbuf.c",
    "src/gallium/auxiliary/util/u_transfer.c",
    "src/gallium/drivers/panfrost/pan_helpers.c",
)


def verify(path, expected):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"unexpected source digest: {path.name}")


def host_header(path, patch):
    # Extract only our added header for a small archive-free arithmetic test.
    section = patch.split(f"+++ b/{HEADER}\n", 1)[1].split("\n--- a/", 1)[0]
    lines = section.splitlines()
    count, = re.fullmatch(r"@@ -0,0 \+1,([0-9]+) @@", lines[0]).groups()
    if len(lines) != int(count) + 1 or any(not row.startswith("+") for row in lines[1:]):
        raise ValueError("unexpected diagnostic header patch")
    path.write_text("\n".join(row[1:] for row in lines[1:]) + "\n")


def check_overlap(text, label):
    touched = set(re.findall(r"^(?:---|\+\+\+) [ab]/([^\t\n ]+)", text, re.M))
    if touched.intersection((*FILES, HEADER)):
        raise ValueError(f"previous patch touches diagnostic input: {label}")


def host_check(path):
    subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(path.parent), str(HERE / "mesa-index-diag-host.c"),
                    "-o", str(path.parent / "host")], check=True)
    subprocess.run([str(path.parent / "host")], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesa", type=Path, nargs="?")
    parser.add_argument("buildroot", type=Path, nargs="?")
    parser.add_argument("--host-only", action="store_true")
    parser.add_argument("--gles-headers", type=Path)
    args = parser.parse_args()
    if args.host_only != (args.mesa is None and args.buildroot is None) or (
            not args.host_only and (args.mesa is None or args.buildroot is None)):
        parser.error("use --host-only, or supply both pinned archives")
    patch = (HERE / "mesa-index-diag.patch").read_text()
    with tempfile.TemporaryDirectory(prefix="bird-mesa-index-") as tmp:
        root = Path(tmp)
        path = root / HEADER
        path.parent.mkdir(parents=True)
        if args.host_only:
            host_header(path, patch)
        else:
            verify(args.mesa, MESAHASH)
            verify(args.buildroot, BRHASH)
            with tarfile.open(args.buildroot, "r:xz") as source:
                patches = [name for name in source.getnames()
                           if name.startswith("buildroot-2025.02.20/package/mesa3d/")
                           and name.endswith(".patch")]
                if len(patches) != 10:
                    raise ValueError("Buildroot Mesa patch inventory changed")
                for name in patches:
                    check_overlap(source.extractfile(name).read().decode(), name)
            if "package/mesa3d/" in (ROOT / "tools/system/buildroot.patch").read_text():
                raise ValueError("Bird's Buildroot recipe patch changes Mesa package; review")
            for name in ("mesa-builtins.patch", "mesa-readpixels.patch"):
                check_overlap((ROOT / "tools/system" / name).read_text(), name)
            with tarfile.open(args.mesa, "r:xz") as source:
                for filename in FILES:
                    output = root / filename
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(source.extractfile("mesa-24.0.9/" + filename).read())
            subprocess.run(["patch", "-p1", "--fuzz=0", "--batch"],
                           cwd=root, input=patch.encode(), check=True)
            print("exact pinned sources verified; 10 Buildroot and 2 Bird patches do not touch diagnostic inputs")
        host_check(path)
    if args.gles_headers is not None:
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", str(args.gles_headers), "-fsyntax-only",
                        str(HERE / "frame-path/mesa-index-pixels.c")], check=True)
        print("ordinary GLES3 pixel fixture syntax passed; no GL execution")


if __name__ == "__main__":
    main()
