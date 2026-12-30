#!/usr/bin/env python3
"""Patch details rendering with original generated description and URL."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': 'bc5cefd87a674b093cb284405a45c0adf2ff794fcaead048dc5bc7dc43dbee02', 'en': '43b5a71e252a0283f84c97e5e8542e8313d1b839f4442502b12bb8773cd21d89', 'es': 'd0d765f73717deb78909fb48bf6ef3d7b662f7eb54e98175a53fd176069c99d7', 'fr': '3e6b89d49db9b8d2cf990a20aa63843465473256cdbb136fb903ed9be87aab23', 'it': '599601d540233fcfcb582a46eb5cb5a6c22e546d1b8a3b81ee81a6de5c3df088', 'ja': '0d017cbc280cc66fd178ed1f907a99e70014b60c0ec958a2ac4d012bf162de93', 'ko': 'a0ac1677a4f8fb8660773eb52e85341143b432db13173114a52ef94f1917b8ff', 'pt': 'd6c0de0117ab5ba0f3091bc2c39c1fad5a9d560aa3a56a73d9c9b8d05853db95', 'ru': 'f360c621623a10189fbb2187d30cfb50ce6e7b1377c25f9c194c39f439dade03', 'zh': '157e23b8a48defb2a2998430c50b2af13ef3eb7985501fd229cafaf855c32992'}
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Patches needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-patches-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    for w in (720, 640):
        flags = [] if w == 720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-I", ROOT / "tools/phone", "-o", at / str(w),
                        Path(__file__).with_name("patches-screen-size-host.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20)
            raw = path.read_bytes()
            assert len(raw) == 2 * w * 480 * 4
            if w == 720:
                assert hashlib.sha256(raw).hexdigest() == digest, language
print("PASS 20 exact default frames, 20 narrow; 20 description, 10 instruction and 10 QR extent checks")
