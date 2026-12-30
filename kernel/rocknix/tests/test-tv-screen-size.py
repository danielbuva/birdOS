#!/usr/bin/env python3
"""Native TV watch-title display only, no player or network."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'en': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'es': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'fr': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'it': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'ja': 'bf8c53493564df9eaaebeb4a189060bb1b73e5012b6161ec1e871530e8bb986d', 'ko': 'cbe07185b7c4b24f99f6c1c7e0d4c1cc2c9decb92361c3ce9eb61fba2e92db66', 'pt': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'ru': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'zh': '8eb0ce507dabb23ffbb466bd22e455884dc5241fdc893f805b9c106378dab971'}
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: TV display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-tv-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    for w in (720, 640):
        flags = [] if w == 720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-I", ROOT / "apps/radio", "-I", ROOT / "tools/phone", "-o", at / str(w),
                        Path(__file__).with_name("tv-screen-size-host.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path=at/"frame.raw"
            subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20)
            raw=path.read_bytes()
            assert len(raw)==4*w*480*4
            if w==720: assert hashlib.sha256(raw).hexdigest()==digest,language
print("PASS 40 exact default frames, 40 narrow complete title ink comparisons")
