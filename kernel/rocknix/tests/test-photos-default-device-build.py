#!/usr/bin/env python3
"""V1d: compare both actual Photos recipe executables, no media/run.

Provide BIRD_PHOTOS_SOURCE with the seven extracted git pins in
apps/photos/upstream.tsv, BIRD_PHOTOS_CC and BIRD_PHOTOS_CXX with matched
ARM64 Clang 19.1.7 cross-driver commands (target glibc <= 2.41, target
C++ headers and runtime), and CMake 3.31.6 on PATH. Our comparison used
Debian 13 signed packages including GCC 14.2.0 cross libstdc++ SDK,
LLD 19, and --build-id=none for both builds. Decoder libraries are
compiled by the unmodified recipe; neither binary is executed.
"""
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SOURCES = {
    "libjpeg-turbo": (621, "21488999e4364ee175057b4bccb29d46aae6248d64ffd35a35ca709c703b7b31"),
    "zlib": (262, "efdbaac034ebb018c8093e916011dc76c9f8030757c45a7553210425c349171e"),
    "libpng": (614, "bf5e3df1b383e8ed86b3bb3ca308cf400cf6b90c1fd0fde992da21359c60781d"),
    "libwebp": (339, "bc4bbc50fa3db0c53a03b53be5de9ef495cd305da65f25c6a4c31f74ca9fd6a8"),
    "stb": (480, "29c9f2f252b458242d156b1d80a55c41bf008cad701f28c169966998f6d22bcd"),
    "libde265": (137, "648447de2c5287474534b76a5b9992cfe513bf035c481a5eb7f53812f7c58f5c"),
    "libheif": (832, "ab66c798c2eb5df1f88f9949d568bd1d42338d29d37d807abd1afb1a6e8431f6"),
}
PROGRAMS = ("photos", "photos-heic")


def checked_sources(source):
    folder = Path(source).resolve()
    for name, (count, expected) in SOURCES.items():
        p = folder / name
        files = sorted(f for f in p.rglob("*") if f.is_file())
        h = hashlib.sha256()
        for f in files:
            h.update(str(f.relative_to(p)).encode() + b"\0" +
                     hashlib.sha256(f.read_bytes()).digest())
        assert len(files) == count and h.hexdigest() == expected, name
    return folder


def main():
    source = os.environ.get("BIRD_PHOTOS_SOURCE")
    cc = shlex.split(os.environ.get("BIRD_PHOTOS_CC", ""))
    cxx = shlex.split(os.environ.get("BIRD_PHOTOS_CXX", ""))
    if not source or not cc or not cxx or not shutil.which("cmake"):
        print("SKIP: extracted Photos pins, ARM64 C/C++ drivers and CMake required")
        sys.exit(77)
    for compiler in (cc, cxx):
        assert "clang version 19.1.7" in subprocess.check_output(
            [*compiler, "--version"], text=True)
    assert "cmake version 3.31.6" in subprocess.check_output(
        ["cmake", "--version"], text=True)
    source = checked_sources(source)
    env = {k: v for k, v in os.environ.items()
           if k not in ("BIRD_DEVICE", "BIRD_LOCAL_LAUNCHER_DIR")}
    with tempfile.TemporaryDirectory(prefix="bird-photos-default-") as tmp:
        work = Path(tmp)
        for name in SOURCES:
            (work / name).symlink_to(source / name, target_is_directory=True)
        drivers = (work / "cc", work / "cxx")
        images = {}
        for mode in ("default", "explicit"):
            extra = [f'-DBIRD_CONTRACT_HEADER="{ROOT / "launcher/bird-device-contract.h"}"'] if mode == "explicit" else []
            for driver, command in zip(drivers, (cc, cxx)):
                driver.write_text("#!/bin/sh\nexec " + shlex.join([*command, *extra]) + ' "$@"\n')
                driver.chmod(0o755)
            out = work / mode
            subprocess.run(["bash", ROOT / "apps/photos/build.sh", out], cwd=work,
                           env={**env, "CC": str(drivers[0]), "CXX": str(drivers[1])},
                           check=True, timeout=600)
            for name in PROGRAMS:
                program = out / "bin" / name
                data = program.read_bytes()
                assert data[:6] == b"\x7fELF\x02\x01"
                assert struct.unpack_from("<H", data, 18) == (183,), name
                if mode == "default":
                    images[name] = data
                else:
                    assert images[name] == data, name
                    print(f"PASS actual {name}: {len(data)} bytes, SHA256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
