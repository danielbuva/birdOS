#!/usr/bin/env python3
"""V1j: actual File sharing package recipe, compare executable bytes only.

BIRD_Q8_CC supplies matched ARM64 Clang/LLD and Debian comparison sysroot.
Both runs invoke the original build.sh including its deterministic embedded
page generation. The executable is never run; no server, phone, connection,
user data, or file operation is exercised.
"""
import hashlib
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]


def checked_cc():
    cc = shlex.split(os.environ.get("BIRD_Q8_CC", ""))
    if not cc:
        print("SKIP: matched ARM64 Clang/LLD required")
        sys.exit(77)
    assert "clang version 19.1.7" in subprocess.check_output([*cc, "--version"], text=True)
    sysroot = next(Path(x.split("=", 1)[1]) for x in cc if x.startswith("--sysroot="))
    cc = ["--ld-path=" + x.split("=", 1)[1] if x.startswith("-fuse-ld=/") else x for x in cc]
    cc += [f"-Wl,--sysroot={sysroot.parents[1]},--build-id=none"]
    return cc


def compare_recipe(app, program, cc):
    explicit = f'-DBIRD_CONTRACT_HEADER="{ROOT / "launcher/bird-device-contract.h"}"'
    env = {k: v for k, v in os.environ.items()
           if k not in ("BIRD_DEVICE", "BIRD_LOCAL_LAUNCHER_DIR")}
    images = []
    with tempfile.TemporaryDirectory(prefix=f"bird-{program}-default-") as tmp:
        work = Path(tmp)
        compiler = work / "compiler"
        for mode, extra in (("default", []), ("explicit", [explicit])):
            compiler.write_text("#!/bin/sh\nexec " + shlex.join([*cc, *extra]) + ' "$@"\n')
            compiler.chmod(0o755)
            out = work / mode
            subprocess.run(["bash", ROOT / "apps" / app / "build.sh", out],
                           env={**env, "CC": str(compiler)}, check=True, timeout=120)
            image = (out / "bin" / program).read_bytes()
            assert image[:6] == b"\x7fELF\x02\x01"
            assert struct.unpack_from("<H", image, 18) == (183,)
            images.append(image)
    assert images[0] == images[1]
    print(f"PASS actual {program} recipe: {len(images[0])} bytes, SHA256 {hashlib.sha256(images[0]).hexdigest()}")


if __name__ == "__main__":
    compare_recipe("file-transfer", "transfer", checked_cc())
