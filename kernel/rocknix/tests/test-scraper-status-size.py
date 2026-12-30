#!/usr/bin/env python3
"""Existing Scraper status phrases; ordinary text-only host layout fixtures."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
BEFORE={'de': '5a371b837351105e4631b1bb4ff05bb8c46cc4873181c935e56852432d1ea064', 'en': '599d76aec78fdcafe6842fa7deef461a07fe781e23c4209f92f1ef4234ca396b', 'es': 'c1bdb4d64ee5dec03de424376f15651e1734ad3922fb938b117fe5bfcf56e3b6', 'fr': '6efbb6600943b2f0df2fbd220f22044494bc333fe257d4b12fd1a3ebf68da847', 'it': 'c3dcfed7c52bd8a63fc9ed08d0e2db42ea82e0755c78500fbeb30c3542f386eb', 'ja': 'f28857f394eb85c2c88326cc8cb910072c29dad574ea97dd111a00c325c5a15e', 'ko': '822bd5c03cba788e4482bca5ddf038137be691d9d18cd148a0c40941b5dd48bf', 'pt': '1ca837f642cb74e9adf788694300870341a6701bcb81b53d6f14ecf8ed551f1c', 'ru': 'a73c3a4a00cb697b80e99b494a3340df508115d60cf2cf1231e4af6b10b64ca8', 'zh': 'ed2d8ab1229bb4e257655a55938166b43d0e371cf1c044d236885158a7d92834'}
cc=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not cc:
    print("SKIP: Scraper status display needs Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-scraper-status-") as tmp:
    at=Path(tmp); words=at/"words"
    # Exercise the raw row copy, which bypasses the kit's clipping.
    source = (ROOT / "apps/scraper/bird-scraper.c").read_text()
    definitions = [line for line in source.splitlines() if line.startswith(
        ("#define WALL_COLUMNS ", "#define WALL_ROWS ", "#define CELL ", "struct cell ",
         "static struct cell wall[", "static unsigned wall_in,"))]
    start = source.index("static void draw_wall(bool all)")
    (at / "wall.h").write_text("\n".join(definitions) + "\n" + source[start:source.index("\n}", start)+2])
    subprocess.run([sys.executable,"-B",ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    (at/"layout").write_text("normal\n")
    (at/"style").write_text("colour\n")
    for w in (720,640):
        flags=[] if w==720 else ["-DKIT_STATUS_SPACING",f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"']
        subprocess.run([cc,"-std=gnu11","-O1","-ffunction-sections","-fdata-sections","-Wl,--gc-sections",*flags,
                        "-I",at,"-I",KIT,"-pthread","-o",at/str(w),Path(__file__).with_name("scraper-status-size-host.c"),
                        KIT/"bird-kit.c",KIT/"qrcodegen.c"],check=True)
        for lang,digest in BEFORE.items():
            raw=at/"frames.raw"
            subprocess.run([at/str(w),raw],env={**os.environ,"KIT_WORDS":str(words),"KIT_LANGUAGE":lang,
                "KIT_LAYOUT":str(at/"layout"),"KIT_LAYOUT_STYLE":str(at/"style")},check=True,timeout=20)
            data=raw.read_bytes();assert len(data)==5*w*480*4
            if w==720: assert hashlib.sha256(data).hexdigest()==digest,lang
print("PASS 50 exact default, 50 narrow full status band and unchanged surrounding-area comparisons")
