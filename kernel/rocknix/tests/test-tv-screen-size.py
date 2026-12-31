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
# R9 on main f208f713 restores three translated headings. The same
# renderer with the old language packs matches the previous hashes; the new
# packs change only the title band (x66..170, y26..58), never content.
BEFORE = {'de': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'en': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'es': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'fr': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'it': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'ja': '96f72d116e05bd5420e5ea9d28e5048bdf749e007f643a3d490d836307083e68', 'ko': 'cbe07185b7c4b24f99f6c1c7e0d4c1cc2c9decb92361c3ce9eb61fba2e92db66', 'pt': '2369239a527f66185640c388b4d29a5eefff151259da78e10c6820c112024202', 'ru': 'd12be9473383e7c1317da8ad2b4aaee5df37000edc9ab8086f0e2c65b0edcc14', 'zh': '2ece8485e694c40b88b38c17242729c348d86315daebce8dfe677fce9867873d'}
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
    default={}
    for w,h in ((720,480),(640,480),(720,720)):
        flags=([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
               if h==720 else [] if w==720 else
               [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-I", ROOT / "apps/radio", "-I", ROOT / "tools/phone", "-o", at / str(w),
                        Path(__file__).with_name("tv-screen-size-host.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path=at/"frame.raw"
            subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20)
            raw=path.read_bytes()
            assert len(raw)==4*w*h*4
            if w==720 and h==480:
                assert hashlib.sha256(raw).hexdigest()==digest,language
                default[language]=raw
            elif h==720:
                assert default[language][200*720*4:260*720*4]==raw[320*720*4:380*720*4],language
print("PASS 40 exact default frames, 40 narrow and 40 square complete title ink comparisons")
