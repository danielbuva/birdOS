#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the unselected upload-range experiment against the pinned Mesa scanner."""
import argparse
import hashlib
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
PIN = "51aa686ca4060e38711a9e8f60c8f1efaa516baf411946ed7f2c265cd582ca4c"
SHARED = "src/panfrost/shared"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesa", type=Path)
    parser.add_argument("--cc", default="cc")
    parser.add_argument("--runner", default="")
    args = parser.parse_args()
    with args.mesa.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != PIN:
            raise ValueError("unexpected Mesa source digest")
    with tempfile.TemporaryDirectory(prefix="bird-mesa-range-") as tmp:
        root = Path(tmp)
        with tarfile.open(args.mesa, "r:xz") as archive:
            for name in (f"{SHARED}/pan_minmax_cache.c", f"{SHARED}/pan_minmax_cache.h"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.extractfile("mesa-24.0.9/" + name).read())
            source = archive.extractfile("mesa-24.0.9/src/gallium/auxiliary/util/u_vbuf.c").read().decode()
        # One ordinary upstream scan implementation, not a duplicated oracle.
        start = source.index("u_vbuf_get_minmax_index_mapped(const struct pipe_draw_info *info,")
        end = source.index("\nvoid u_vbuf_get_minmax_index(", start)
        (root / "mesa-scan.h").write_text("static void\n" + source[start:end])
        subprocess.run(["patch", "-p1", "--fuzz=0", "--batch", "-i",
                        str(HERE / "mesa-index-range.patch")], cwd=root, check=True)
        # Minimal host-only transfer shape for the cache wrapper; actual
        # Mesa ARM64 build checks the real pipe definitions independently.
        util = root / "util"
        util.mkdir()
        (util / "u_transfer.h").write_text("""
#ifndef RANGE_STUB_H
#define RANGE_STUB_H
#include <stdint.h>
#include <stdbool.h>
#define PIPE_MAP_WRITE 2u
#define MAX2(a,b) ((a)>(b)?(a):(b))
#define MIN2(a,b) ((a)<(b)?(a):(b))
struct pipe_transfer { unsigned usage; struct { unsigned x,width; } box; };
#endif
""")
        binary = root / "test"
        subprocess.run(shlex.split(args.cc) + ["-std=c11", "-O2", "-Wall",
                        "-Wextra", "-Werror", "-I", str(root), "-I", str(root / SHARED),
                        str(root / SHARED / "pan_minmax_cache.c"),
                        str(HERE / "mesa-index-range-host.c"), "-o", str(binary)], check=True)
        subprocess.run(shlex.split(args.runner) + [str(binary)], check=True)

if __name__ == "__main__":
    main()
