#!/usr/bin/env python3
"""Moonlight pure display fixtures, no connection or streaming."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
BEFORE = {'de': '919e36e49a634d3aad1f7e70bc6bd231b76e45714bbc9d7457e8db4494ab24aa', 'en': '1b4bf4df9496715f0d31adde96776b67202d15769eef4f08cdb22f26051aa889', 'es': 'c121d17ebcea8081e916d62764d90eea71c44b91d02dd9b83d7b731c49993400', 'fr': '9d016b549353fe1592b3788a0d3bc24cbc59de85696e8a3863534badd6635ac2', 'it': '1fa43f6edfeedc4292f9a09a3758e5961b3aa4a512c9dcecb79a2a515179aded', 'ja': '6df434c3a941d36b97cc69f33aabddcbb7c5df0622eb70b2727f692d8aec2ecb', 'ko': '307d9a04ff207db253c65ca48a4677f6f6894b1e696b33e0842f9af9181064fa', 'pt': 'd0b4dde1be832f01dae0e1c970fa7d53cdf8746673053739cb503de4d5837ef5', 'ru': '7b0b12ba46c2077bf9f8018c9406d760fe67965b7f6d3d68a20127c5a6d207dd', 'zh': 'f0d3967e35468a082d1975bda240221d044aef34f3dc9978a4fec139f1452d77'}
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Moonlight display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-moonlight-size-") as temp:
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
                        *flags, "-I", at, "-I", KIT, "-I", ROOT / "tools/phone", "-o", at / str(w),
                        Path(__file__).with_name("moonlight-screen-size-host.c"), KIT / "bird-kit.c", KIT / "qrcodegen.c"], check=True)
        for language, digest in BEFORE.items():
            path=at/"frame.raw"
            subprocess.run([at / str(w), path], env={**os.environ, "KIT_WORDS": str(languages),
                           "KIT_LANGUAGE": language, "KIT_LAYOUT": str(at / "layout"),
                           "KIT_LAYOUT_STYLE": str(at / "style")}, check=True, timeout=20)
            raw=path.read_bytes()
            assert len(raw)==3*w*h*4
            if w==720 and h==480:
                assert hashlib.sha256(raw).hexdigest()==digest,language
                default[language]=raw
            elif h==720:
                def part(data,height,f,y0,y1):
                    return data[(f*height+y0)*720*4:(f*height+y1)*720*4]
                for f in range(2):
                    assert part(default[language],480,f,68,400)==part(raw,720,f,188,520),(language,f,"body")
                    assert part(default[language],480,f,435,465)==part(raw,720,f,675,705),(language,f,"footer")
print("PASS 30 exact default frames, 30 narrow, 30 square, 20 exact square help and pair body/footer comparisons")
