#!/usr/bin/env python3
"""Actual native kit glyph instrumentation at both screen sizes and ten languages."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
HERE=Path(__file__).resolve().parent
cc=shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform!="linux":
    print("SKIP: text audit needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-screen-text-audit-") as tmp:
    at=Path(tmp); words=at/"languages"
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    for width in (720,640):
        flags=[] if width==720 else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        exe=at/str(width)
        subprocess.run([cc,"-std=gnu11","-O1","-DKIT_TEXT_AUDIT",*flags,"-I",KIT,
                        HERE/"screen-text-audit-host.c",HERE/"screen-text-audit.c",KIT/"bird-kit.c",
                        KIT/"qrcodegen.c","-o",exe],check=True)
        for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
            result=subprocess.run([exe],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},capture_output=True,text=True,timeout=20)
            assert result.returncode==0,(width,lang,result.returncode,result.stdout,result.stderr)
            for diagnostic in ("text outside declared box","text outside screen","text ink overlap","missing glyph U+1F984","cut text"):
                assert diagnostic in result.stderr,(width,lang,diagnostic)
print("PASS 20 ordinary page audits, 140 diagnostic/control checks across two widths and ten languages")
