#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Render the real translated button sheets and check the adapter's complete output."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT / "apps/kit"
source = os.environ.get("BIRD_SDL2_SOURCE")
cc = shutil.which("clang") or shutil.which("gcc")
if not source or not cc or sys.platform != "linux":
    print("SKIP: SunVox button sheets need the pinned SDL2 headers and Linux compiler")
    sys.exit(77)
sdk = Path(source).resolve()
assert subprocess.check_output(["git", "-C", sdk, "rev-parse", "HEAD:include"],
                               text=True).strip() == "8c3028a5e7a5d0f9f3f2dddf9ff38384db0f9ad9"
assert not subprocess.check_output(["git", "-C", sdk, "status", "--porcelain", "--", "include"])


def reference(sheet, width):
    assert sheet[:4] == b"BSV\1"
    w, h, count = struct.unpack_from("<BBH", sheet, 4)
    assert 0 < w <= 252 and 0 < h <= 222 and 0 < count <= 8192
    assert len(sheet) == 8 + count * 3
    x, y = width // 2 - w, 240 - h
    screen = bytearray(struct.pack("<I", 0x254366) * (width * 480))
    def fill(left, top, columns, rows, color):
        assert 0 <= left < left + columns <= width and 0 <= top < top + rows <= 480
        line = struct.pack("<I", color) * columns
        for at in range(top, top + rows):
            i = 4 * (at * width + left)
            screen[i:i+len(line)] = line
    fill(x-16, y-16, w*2+32, h*2+24, 0xc8c8c8)
    fill(x-14, y-14, w*2+28, h*2+20, 0x101010)
    for left, top, n in struct.iter_unpack("BBB", sheet[8:]):
        assert 0 < n <= w-left and top < h
        fill(x+2*left, y+2*top, 2*n, 2, 0xffffff)
    return screen


with tempfile.TemporaryDirectory(prefix="bird-button-sheets-") as tmp:
    folder = Path(tmp)
    setting, raw = folder/"language", folder/"image.raw"
    env = dict(os.environ, KIT_LANGUAGE="", HOSTCC=cc)
    for width in (640, 720):
        app = folder/str(width)
        adapter = folder/"draw"
        env["BIRD_APP"] = str(app)
        mode = ["-DBIRD_PAD_SWITCH"] if width == 640 else []
        subprocess.run(["bash", ROOT/"apps/sunvox/help.sh", app, *mode], check=True, env=env)
        assert (app/"LICENSES/SunVox-help-OFL-1.1.txt").read_bytes() == (ROOT/"LICENSES/OFL-1.1.txt").read_bytes()
        flags = [] if width == 720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections",
                        "-Wl,--gc-sections", "-I", sdk/"include", "-I", KIT, *flags,
                        "-DBIRD_FIRST_PICTURE", "-DBIRD_HELP_CHECK", f'-DBIRD_PAD_LANGUAGE="{setting}"',
                        HERE/"sunvox-help-first-picture-host.c", KIT/"bird-kit.c", KIT/"qrcodegen.c",
                        "-o", adapter], check=True)

        def picture(code):
            setting.write_text(code.ljust(8))
            raw.unlink(missing_ok=True)
            subprocess.run([adapter, raw], check=True, env=env, timeout=5)
            return raw.read_bytes()

        english = picture("")
        sheets = app/"bin/help"
        paths = sorted(sheets.glob("*.ink"))
        assert {p.stem for p in paths} == {p.stem for p in (ROOT/"launcher/screen-text").glob("*.tsv")}
        for path in paths:
            translated = picture(path.stem)
            assert translated != english
            assert translated == reference(path.read_bytes(), width), path
        # Damaged or obsolete artwork and unrecognised settings retain the English list.
        sample = paths[0].read_bytes()
        for data in (sample[:-1], b"?" + sample[1:], sample[:8] + b"\xff" + sample[9:]):
            (sheets/"xx.ink").write_bytes(data)
            assert picture("xx") == english
        assert picture("../de") == picture("zz") == english
        print(width, len(paths), "localized sheets and English fallback")
