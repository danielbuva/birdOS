#!/usr/bin/env python3
"""V1e–h: device parity of system-provided and optional app executables.

Compile/link the named apps with the source lists and PIE/warning
flags in console.sh and Moonlight's app recipe, using matched ARM64 Clang/LLD and Debian comparison
glibc. No program is run; no greeting, voice, network, firmware, game or device.
BIRD_Q8_CC supplies the cross-driver command.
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
PROGRAMS = {
    "bird-welcome": (("apps/welcome/welcome.c", "apps/welcome/voice.c"),
                     ("-lm", "-ldl", "-lpthread")),
    "bird-ask": (("apps/kit/bird-ask.c",), ()),
    "bird-licenses": (("tools/system/bird-licenses.c",), ()),
    "bird-players": (("tools/system/bird-players.c",), ()),
    "bird-together": (("tools/system/bird-together.c",), ()),
    "moonlight-app": (("apps/moonlight/app.c", "apps/moonlight/pc.c"), ()),
    "bird-game-menu": (("apps/game-menu/game-menu.c", "apps/notes/notes.c",
                        "apps/patches/patches.c", "apps/guide/guide.c"),
                       ("-lm",)),
}
KIT = ("apps/kit/bird-kit.c", "apps/kit/qrcodegen.c")


def main():
    cc = shlex.split(os.environ.get("BIRD_Q8_CC", ""))
    if not cc:
        print("SKIP: matched ARM64 cross-driver required")
        sys.exit(77)
    assert "clang version 19.1.7" in subprocess.check_output([*cc, "--version"], text=True)
    sysroot = next(Path(x.split("=", 1)[1]) for x in cc if x.startswith("--sysroot="))
    linkroot = sysroot.parents[1]
    assert (linkroot / "usr/aarch64-linux-gnu/lib/libm.so.6").is_file()
    cc = ["--ld-path=" + x.split("=", 1)[1] if x.startswith("-fuse-ld=/") else x for x in cc]
    flags = ["-mcpu=cortex-a53", "-Os", "-std=gnu11", "-Wall", "-Wextra",
             "-Werror", "-s", "-fpie", "-pie", "-Wl,-z,relro,-z,now",
             f"-Wl,--sysroot={linkroot},--build-id=none",
             "-I" + str(ROOT / "apps/kit"), "-I" + str(ROOT / "launcher")]
    explicit = f'-DBIRD_CONTRACT_HEADER="{ROOT / "launcher/bird-device-contract.h"}"'
    env = {k: v for k, v in os.environ.items()
           if k not in ("BIRD_DEVICE", "BIRD_LOCAL_LAUNCHER_DIR")}
    with tempfile.TemporaryDirectory(prefix="bird-system-app-default-") as tmp:
        for name, (sources, libraries) in PROGRAMS.items():
            out = Path(tmp) / name
            app_flags = (["-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                          "-I" + str(ROOT / "tools/system"), "-I" + str(ROOT / "tools/phone")]
                         if name == "bird-game-menu" else [])
            if name in ("bird-players", "bird-together"):
                app_flags += ["-DKIT_PAGE"]
            build_flags = flags
            if name == "moonlight-app":
                # Only the native UI executable: the streaming engine is separate.
                build_flags = [f for f in flags if f not in ("-fpie", "-pie", "-Wl,-z,relro,-z,now")]
            images = []
            explicit_flags = [explicit]
            if name == "bird-players":
                # The console recipe adds this flag for a selected panel.
                explicit_flags += ["-DKIT_PROFILE_LIST"]
            for extra in ([], explicit_flags):
                subprocess.run([*cc, *build_flags, *app_flags, *extra, "-o", out,
                                *(ROOT / p for p in (*sources, *KIT)), *libraries],
                               check=True, env=env, timeout=90)
                image = out.read_bytes()
                assert image[:6] == b"\x7fELF\x02\x01"
                assert struct.unpack_from("<H", image, 18) == (183,)
                images.append(image)
            assert images[0] == images[1], name
            print(f"PASS {name}: {len(images[0])} bytes, SHA256 {hashlib.sha256(images[0]).hexdigest()}")


if __name__ == "__main__":
    main()
