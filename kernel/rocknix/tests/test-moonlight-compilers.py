#!/usr/bin/env python3
"""Q10e: warning gate for actual Moonlight native UI translation units.

Compile only with matched ARM64 GCC and Clang using the companion UI's
recipe flags plus format and strict-prototype checks. Not the engine,
and no executable, stream, account, network, or device is used.
"""
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def compile_units(sources, extra=()):
    ccs = [shlex.split(os.environ.get(name, "")) for name in
           ("BIRD_Q8_CC", "BIRD_ARM64_GCC")]
    if not all(ccs):
        print("SKIP: matched ARM64 Clang and GCC required")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-optional-ui-compile-") as tmp:
        work = Path(tmp)
        flags = ["-mcpu=cortex-a53", "-Os", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                 "-Wformat=2", "-Wno-format-nonliteral", "-Wstrict-prototypes",
                 "-I", ROOT / "apps/kit", "-I", ROOT / "launcher", *extra]
        for cc, version, compiler in zip(ccs, ("clang version 19.1.7", "14.2.0"), ("clang", "gcc")):
            assert version in subprocess.check_output([*cc, "--version"], text=True)
            cc = [arg for arg in cc if not arg.startswith("-fuse-ld=")]
            for source in sources:
                unit = source.stem
                obj = work / f"{unit}-{compiler}.o"
                result = subprocess.run([*cc, *flags, "-c", source,
                                         "-o", obj], text=True, capture_output=True, timeout=90)
                assert result.returncode == 0 and not result.stderr, (unit, compiler, result.stderr)
                header = obj.read_bytes()[:64]
                assert header[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", header, 16) == (1,183)
                print(f"PASS {unit}: {compiler} ARM64 compile, no diagnostics")


if __name__ == "__main__":
    compile_units([ROOT / "apps/moonlight/app.c", ROOT / "apps/moonlight/pc.c"])
