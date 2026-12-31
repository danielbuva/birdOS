#!/usr/bin/env python3
"""Q10: actual Vulkan page TU, pinned SDL/Vulkan source headers and shaders.

This is compile-only with the source-tree SDL configuration, not the complete
Vulkan app build or graphics driver. No loader, GPU, device or app is run.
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
APP = ROOT/"apps/vulkan"
unit = "check" if "--check" in sys.argv else "page"
ccs = [shlex.split(os.environ.get(name, "")) for name in ("BIRD_Q8_CC", "BIRD_ARM64_GCC")]
paths = [os.environ.get(name) for name in ("BIRD_SDL2_SOURCE", "BIRD_VULKAN_HEADERS_SOURCE", "BIRD_GLSLANG")]
if not all(ccs) or not all(paths):
    print("SKIP: matched ARM64 compilers, pinned SDL/Vulkan header checkouts and glslangValidator required")
    sys.exit(77)
sdl, vk, glslang = map(lambda p: Path(p).resolve(), paths)
for root, pin, tree in ((sdl, "8236e01a9f758d15927624925c6043f84d8a261f", "8c3028a5e7a5d0f9f3f2dddf9ff38384db0f9ad9"),
                        (vk, "b32b336a4e540ca06c830c48deee337b6f5bca20", "e3629ef9d0cb91205ee830c76b22d2283dca7525")):
    def git(*args):
        return subprocess.check_output(["git", "-C", root, *args], text=True).strip()
    assert git("rev-parse", "HEAD") == pin
    assert git("rev-parse", "HEAD:include") == tree
    assert not git("status", "--porcelain", "--untracked-files=all", "--", "include")
# Debian signed package glslang-tools 15.1.0+1.4.309.0-1, amd64.
with glslang.open("rb") as binary:
    assert hashlib.file_digest(binary, "sha256").hexdigest() == "3a4fb1feabbe3f2a61a42f067d67c0d2ee6a982ea863fb02c66b7aa271f830eb"
with tempfile.TemporaryDirectory(prefix="bird-vulkan-page-compile-") as temp:
    work = Path(temp)
    for shader in sorted((APP/"shaders").glob("*")):
        assert shader.is_file()
        subprocess.run([glslang, "-V", "--target-env", "vulkan1.2", "--vn", shader.name.replace(".", "_", 1),
                        "-o", work/(shader.name + ".h"), shader], check=True, capture_output=True, timeout=60)
    for cc, version, name in zip(ccs, ("clang version 19.1.7", "14.2.0"), ("clang", "gcc")):
        assert version in subprocess.check_output([*cc, "--version"], text=True)
        cc = [arg for arg in cc if not arg.startswith("-fuse-ld=")]
        obj = work/(name + ".o")
        # V1: the page uses the display contract; compare complete objects
        # from the same invocation/path, not merely symbols or disassembly.
        contracts = [()]
        if unit == "page":
            contracts.append((f'-DBIRD_CONTRACT_HEADER="{ROOT/"launcher/bird-device-contract.h"}"',))
        images = []
        for contract in contracts:
            result = subprocess.run([*cc, "-mcpu=cortex-a53", "-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                                     "-Wformat=2", "-Wstrict-prototypes", "-I", vk/"include", "-I", work,
                                     "-I", sdl/"include", "-I", ROOT/"apps/kit", "-I", ROOT/"launcher",
                                     *contract, "-c", APP/(unit + ".c"), "-o", obj],
                                    capture_output=True, text=True, timeout=90)
            assert result.returncode == 0 and not result.stderr, (name, result.returncode)
            image = obj.read_bytes()
            assert image[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", image, 16) == (1, 183)
            images.append(image)
        if unit == "page":
            assert images[0] == images[1], name
            print(f"PASS Vulkan page: ARM64 {name}, default vs explicit {len(images[0])} identical object bytes, "
                  f"SHA256 {hashlib.sha256(images[0]).hexdigest()}")
        else:
            print(f"PASS Vulkan {unit}: ARM64 {name}, actual compiled shader headers, zero diagnostics")
