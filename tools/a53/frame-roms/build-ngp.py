#!/usr/bin/env python3
"""Build the authored NGP diagnostic from a verified source-only toolchain.

No downloads, vendor libraries, external BIOS or generated ROM in Git.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

PIN = "de310fdf8921bed0da2da1ad14c4b643644d038c"
ARCHIVE_SHA = "f3510129b6d998c4ba552b3f2d92f065b8130c349d67f716284f44dd99117ddf"
ROM_SHA = "e51585c7d723f634aad3eabd55d6b25a31e392f8437f38ae3ecd3cfc398a877d"
SILENT_SHA = "30624a81822f0c7eebd1b3eaed5795e3d7420322531baf01165893b61e1c407d"
SOURCE = Path(__file__).with_name("FrameNGP.c")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(archive, output, silent=False):
    if sha256(archive) != ARCHIVE_SHA:
        raise ValueError("NgpCraft source archive differs from the pinned input")
    if output.exists():
        raise ValueError("refusing to overwrite an existing ROM")
    with tempfile.TemporaryDirectory(prefix="bird-ngp-") as tmp:
        root = Path(tmp)
        with tarfile.open(archive, "r:gz") as source:
            source.extractall(root, filter="data")
        compiler = root / f"NgpCraft_Toolchain-{PIN}" / "ngpcraft.py"
        project = root / "diagnostic"
        (project / "src").mkdir(parents=True)
        contents = SOURCE.read_bytes()
        if silent:
            contents = b"#define FRAME_NGP_SILENT 1\n" + contents
        (project / "src/main.c").write_bytes(contents)
        rom = root / "frame.ngc"
        env = dict(os.environ, V2_CACHE=str(root / "cache"), PYTHONHASHSEED="0")
        subprocess.run([sys.executable, compiler, "build", project, "--lib", "none",
                        "--size", "128K", "-j", "1", "-o", rom], env=env, check=True)
        expected = SILENT_SHA if silent else ROM_SHA
        if rom.stat().st_size != 128 * 1024 or sha256(rom) != expected:
            raise ValueError("diagnostic ROM differs from the verified source build")
        with output.open("xb") as stream:
            stream.write(rom.read_bytes())
    print(f"{expected}  {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_archive", type=Path, help="exact pinned NgpCraft source tar.gz")
    parser.add_argument("output", type=Path)
    parser.add_argument("--silent", action="store_true", help="geometry/input-only control")
    args = parser.parse_args()
    try:
        build(args.source_archive, args.output, args.silent)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"build-ngp: {error}\n")


if __name__ == "__main__":
    main()
