#!/usr/bin/env python3
"""Terminal help panel only; no libvterm, shell, PTY or remote service."""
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
BEFORE = {'de': 'bcc756d62c89da1830c9fd01443984831d7697946745156e12c1f80aa185d553', 'en': 'bc94c2d20098924a0c115c25bdf6460248d40d4741fa8f0afb012ccdde98e89e', 'es': '3585ae16d03be8767402c704ff850008a9583dd7b0625e0858c554d6d96d34ef', 'fr': '16147e3ab9da8f1d6fc7d162e0983d4ee5788abba65b4d956e2ef3a93815fc33', 'it': '9edff7e735cfa448f3d940993216ab14b82cfbb43155c2827814ca5670f237c5', 'ja': '5f3a6f4a10b83c59015076813e3972047e482d5d649ea34209e3a9941387c42e', 'ko': '4534df813f024bc9c36f7074d8be34f7e0baf95e49031234f8edfd1e6d6632c6', 'pt': 'bca2f3a3f6941e124d39cce04436ad23f510d95fc58003d1d79629b4d9fe96cf', 'ru': 'bf4e74d4fb1350d39e11529359ce2b67f5b05d57466ed57eb54209502ab4234c', 'zh': 'f86329a3a8012e9b44fa19a00635999f73c22c9e05dca4c02b89a1b696c4846b'}
def ceiling(width,lang,state):
    if width==640:
        return (0,0,0,0,0)
    if lang in ("zh","ja","ko"):
        screen=4 if state in (1,4) else 0
        box=(5,4,4,2,4)[state]
    else:
        screen=box=int((state==0 and lang in ("de","es","fr","it","pt","ru")) or (state==1 and lang=="fr"))
    return (screen,box,0,0,0)

cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Terminal help needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-terminal-size-") as temp:
    at = Path(temp)
    languages = at / "languages"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", languages], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    for w,h in ((720,480),(640,480),(720,720)):
        flags = ([f'-DBIRD_CONTRACT_HEADER="{Path(__file__).with_name("square-display-contract.h")}"']
                 if h==720 else [] if w==720 else
                 [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        subprocess.run([cc,"-DKIT_TEXT_AUDIT","-I",KIT, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
                        *flags, "-I", KIT, "-o", at / str(w),
                        Path(__file__).with_name("terminal-screen-size-host.c"), Path(__file__).with_name("screen-text-audit.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path = at / "frame.raw"
            audit=subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20,capture_output=True,text=True)
            check_text_audit(audit,w,language,"terminal",5,ceiling if h==480 else lambda *_:(0,0,0,0,0))
            raw = path.read_bytes()
            assert len(raw) == 4 * w * h * 4
            if w == 720 and h==480:
                assert hashlib.sha256(raw).hexdigest() == digest, language
print("PASS 40 default help frames; 40 narrow and 40 square complete-group ink comparisons")
