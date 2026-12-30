#!/usr/bin/env python3
"""Actual Browser controls page; no WPE, network or page loading."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from screen_text_results import check_text_audit

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': '8f4b618a3515942a20abd7b4f23b710f34e31e1a0bb45548260d0915a57a8a00', 'en': '6b61418eab7494e5d1266d343212d37800e8de8645b5a6c0d30982b7c6b51d7d', 'es': '97226c279307897effa36e6359e37e7a9b33bfa48af12d1ae26be8edaa1c39be', 'fr': 'b31c871bbce9a488020428cd453f4ea5c0c897445fb78b731f6f56094089d7b7', 'it': '0a358b242a691dc577f6aa08447c0b75e201f847e6b48ac023eca489a530025d', 'ja': '831069165c10b6d1e406e9fefa238c30a7c311aa28f47566e2e584d8a319ffd6', 'ko': 'a62bc8e14a2c79a096579022d157e2f97e882eb0aff5827e897dd8fbd8f62896', 'pt': 'c235f23bd86e6dd4a2ca6721f0a20069017140bdf122127ef3e27154d832d3a5', 'ru': '3166a4145f148b129b93dc1bbefb327018bdf00bbc5601ece0c4e866e2ec4e92', 'zh': '27b7d29a9faf70c561a5a85db758d7afa012bb01b4053deb49c4fdd6be4e2f66'}
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Browser controls needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-browser-size-") as temp:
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
        subprocess.run([cc, "-DKIT_TEXT_AUDIT", "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-o", at / str(w),
                        Path(__file__).with_name("browser-controls-size-host.c"), Path(__file__).with_name("screen-text-audit.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            audit=subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,language,"browser",1,lambda *_:(0,0,2 if h==480 and w==720 and language=="pt" else 0,0,0))
            raw = path.read_bytes()
            assert len(raw) == w * h * 4
            if w==720 and h==480:
                assert hashlib.sha256(raw).hexdigest()==digest,language
                default[language]=raw
            elif h==720:
                assert default[language][435*720*4:465*720*4]==raw[675*720*4:705*720*4],language
print("PASS 10 exact default controls frames; 10 narrow and 10 square frames, 400 complete label/description ink checks")
