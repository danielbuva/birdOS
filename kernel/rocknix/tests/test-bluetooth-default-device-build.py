#!/usr/bin/env python3
"""V1i: actual Bluetooth binary compile/link parity, never executed.

BIRD_BLUETOOTH_SDK is the extracted comparison SDK from official signed
Debian 13 ARM64 libdbus-1-dev and libdbus-1-3 version 1.16.2-2.
Package SHA256 values respectively:
305788b468ae2daba9074e59906a26df34d3f6f347d3191f13043f5a9224f90b
ca6bb5f2047ad58d274cb7d14216035a07d8e5aae6f6a0122c4f6293c9c39515
BIRD_Q8_CC supplies matched ARM64 Clang/LLD. Comparison SDK only,
not a birdOS runtime/driver proof. No pairing, service or socket use.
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


def fingerprint(path, count, expected):
    files = sorted(f for f in path.rglob("*") if f.is_file())
    h = hashlib.sha256()
    for f in files:
        h.update(str(f.relative_to(path)).encode() + b"\0" +
                 hashlib.sha256(f.read_bytes()).digest())
    assert len(files) == count and h.hexdigest() == expected, path


def main():
    sdk = os.environ.get("BIRD_BLUETOOTH_SDK")
    cc = shlex.split(os.environ.get("BIRD_Q8_CC", ""))
    if not sdk or not cc:
        print("SKIP: verified extracted ARM64 libdbus SDK and matched Clang required")
        sys.exit(77)
    sdk = Path(sdk).resolve()
    includes = sdk / "usr/include/dbus-1.0"
    libs = sdk / "usr/lib/aarch64-linux-gnu"
    arch = libs / "dbus-1.0/include"
    fingerprint(includes, 17, "c686f13b441eeb078c4a984427fcd035bdfc694d41608c80bb37de1abf115c72")
    fingerprint(arch, 1, "69528b60bf4f09ef8685b64d8f2ec0967480698951b3280beccff22c208b63d0")
    assert hashlib.sha256((libs / "libdbus-1.so").read_bytes()).hexdigest() == (
        "33dc83ad1eb603068542245eab12d67bca6c6f8323c08fe4600ef3b0868966af")
    assert "clang version 19.1.7" in subprocess.check_output([*cc, "--version"], text=True)
    sysroot = next(Path(x.split("=", 1)[1]) for x in cc if x.startswith("--sysroot="))
    cc = ["--ld-path=" + x.split("=", 1)[1] if x.startswith("-fuse-ld=/") else x for x in cc]
    flags = ["-mcpu=cortex-a53", "-Os", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
             "-s", "-fpie", "-pie", "-Wl,-z,relro,-z,now",
             f"-Wl,--sysroot={sysroot.parents[1]},--build-id=none",
             "-isystem", includes, "-isystem", arch, "-I", ROOT / "launcher", "-L", libs]
    explicit = f'-DBIRD_CONTRACT_HEADER="{ROOT / "launcher/bird-device-contract.h"}"'
    env = {k: v for k, v in os.environ.items()
           if k not in ("BIRD_DEVICE", "BIRD_LOCAL_LAUNCHER_DIR")}
    images = []
    with tempfile.TemporaryDirectory(prefix="bird-bluetooth-default-") as tmp:
        for mode, extra in (("default", []), ("explicit", [explicit])):
            out = Path(tmp) / mode
            subprocess.run([*cc, *flags, *extra, "-o", out,
                            ROOT / "tools/system/bird-bluetooth.c", "-ldbus-1"],
                           check=True, env=env, timeout=90)
            image = out.read_bytes()
            assert image[:6] == b"\x7fELF\x02\x01"
            assert struct.unpack_from("<H", image, 18) == (183,)
            readelf = shutil.which("readelf")
            if readelf:
                dynamic = subprocess.check_output([readelf, "-d", out], text=True)
                assert "libdbus-1.so.3" in dynamic and "libc.so.6" in dynamic
            images.append(image)
    assert images[0] == images[1]
    print(f"PASS bird-bluetooth: {len(images[0])} bytes, SHA256 {hashlib.sha256(images[0]).hexdigest()}")


if __name__ == "__main__":
    main()
