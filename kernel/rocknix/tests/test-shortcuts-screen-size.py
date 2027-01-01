#!/usr/bin/env python3
"""Actual shortcuts list with ordinary in-memory button assignments."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': '4dff6a6b5c325f7d9c8c434e579404c879fd69daced69a9dca428500445985a6', 'en': '8f7712252cd22ab4cbd73bed916b990561eced03587d99efc3b24a31ad730e7b', 'es': '7b7cfa6ac8fd3fd173f0fa82591e9a5bc4c229d7c9af96a008587de586486406', 'fr': '7dc8509b4b28c1f07143f7b9933e8f56b9630b1f39fc918276861566dc9fde28', 'it': 'e3a8ca0234e3f82430d06e2a8c84364db36a14e53e6314a324ae0b67a5c96179', 'ja': '92eb7db4c6d7a909cf7bc4117ff625a976d3c16be6fa39c6bcb99399c2655996', 'ko': '68bf3dbe52454f36bf8461f916494771536a09275f17624120f3c5ac3ba9ce49', 'pt': '36e965ab86f17ec961399f39582d9245cc98f341128e08901197d8bb2c2a88ab', 'ru': '340e94c0cca08ebc3b259ef82a723d5f46e5e435b2a29c7598efbc72e5106685', 'zh': '2fe66b70c1504866b298761b58f1c061694a5d2b0273bd53ef1cfed82d97760c'}
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Shortcuts needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-shortcuts-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    default = {}
    for w,h in ((720,480),(640,480),(720,720)):
        flags = [] if (w,h)==(720,480) else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        if h==720:
            flags=[f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-o", at / f"{w}-{h}",
                        Path(__file__).with_name("shortcuts-screen-size-host.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            result=subprocess.run([at / f"{w}-{h}", path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20,capture_output=True,text=True)
            positions=[tuple(map(int,line.split())) for line in result.stdout.splitlines()]
            assert len(positions)==22
            raw = path.read_bytes()
            assert len(raw) == 22 * w * h * 4
            if (w,h)==(720,480):
                assert hashlib.sha256(raw).hexdigest() == digest, language
                default[language]=(raw,positions)
            if h==720:
                base,prior=default[language]
                for i,((y0,row0),(y1,row1)) in enumerate(zip(prior,positions,strict=True)):
                    assert row0==row1==44
                    # Compare the actual selected row excluding the opposite
                    # edge's scrollbar; square has room for the whole list.
                    for row in range(row0):
                        a=((i*480+y0+row)*w+50)*4
                        b=((i*h+y1+row)*w+50)*4
                        assert base[a:a+620*4]==raw[b:b+620*4],(language,i,row)
                    a=(i*480+435)*w*4;b=(i*h+675)*w*4
                    assert base[a:a+30*w*4]==raw[b:b+30*w*4],(language,i,"footer")
print("PASS 220 exact default, 220 narrow, 220 square selected rows/footer and all-actions-visible")
