#!/usr/bin/env python3
"""Positive synthetic notes on the default and narrow panel."""
from array import array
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
# Default snapshots captured before adapting Notes on port eb57f545 + main f059ebe5.
BEFORE = {'de': '0fdc85d31db7321246badd83801dbd49302c9f3ba5dedb285c70045928b32b84', 'en': 'dd2a1adfc923d5dd934e8d39b1699530e07342325daa73e042292d1315305f7d', 'es': 'bbf65a6098677daf019087c0ee608c06d1fe5f55cd39484527d39811b265fadf', 'fr': '3be4ddf8526d16d619eb957d2ea3414c965c3e1668f36bef035e86238e353fd4', 'it': 'f0e8360cfb5c9060ac750e29f3d797fc280333e9b9e2f4702c212ce78d644640', 'ja': 'a341dfb79c568743b2956bd0f2e015a8399cf2fcacc584756964ce624f7e652a', 'ko': '2a937aabcd17a807aa6e2b894c4db472469784fb29cb6d815e37f7cab46c4148', 'pt': '9ddea4b2dda28fc891cb7305dcc0811925ba5f75a729251b30b058066a8653d9', 'ru': 'dfe74e99fb5d4bef1e7b173ef2c9702ae8e9fdd9500eb4afdda5e7d82b8f68d3', 'zh': 'aceaf2ec3d2da1469401588df5f326f09a46e8c4a6a885642956c9e7c0933164'}
def ceiling(width,lang,state):
    return (0,0,0,0,0)

cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Notes needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-notes-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    default={}
    for w,h in ((720,480),(640,480),(720,720)):
        flags = ([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
                 if h==720 else [] if w==720 else
                 [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-I", ROOT / "tools/phone", "-o", at / str(w),
                        Path(__file__).with_name("notes-screen-size-host.c"), Path(__file__).with_name("screen-text-audit.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            audit=subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,language,"notes",3,ceiling)
            raw = path.read_bytes()
            assert len(raw) == 6 * w * h * 4
            a = array("I")
            a.frombytes(raw)
            if w==720 and h==480:
                assert hashlib.sha256(raw).hexdigest()==digest,language
                default[language]=a
                continue
            if h==720:
                base=default[language]
                for i in range(0,6,2):
                    assert base[(i*480+80)*w:(i*480+426)*w]==a[(i*h+80)*w:(i*h+426)*w],(language,i,"body")
                    assert base[(i*480+435)*w:(i*480+465)*w]==a[(i*h+675)*w:(i*h+705)*w],(language,i,"footer")
            for i, scale in enumerate((3, 3, 2)):
                # Reference draws the same note at scale 1. Each ink pixel
                # must survive at the requested scale above the footer.
                ink = lambda frame: sum(pixel == 0xf1f1f1 for pixel in a[(frame*h+80)*w:(frame*h+h-54)*w])
                assert ink(2*i) == scale*scale*ink(2*i+1), (language, i, ink(2*i), ink(2*i+1))
print("PASS 60 default frames, 60 narrow and 60 square frames, 60 complete note ink checks; square body/footer exactly preserved")
