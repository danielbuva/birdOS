#!/usr/bin/env python3
"""Whole actual draw_page function with invented labels; no graphics API."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"
CC=shutil.which("clang") or shutil.which("gcc")
if sys.platform!="linux" or not CC:
    print("SKIP: Vulkan text page requires Linux and compiler")
    sys.exit(77)
source=(ROOT/"apps/vulkan/page.c").read_text()
body,=re.findall(r"static void draw_page\(void\)\n\{.*?\n\}", source,re.S)
with tempfile.TemporaryDirectory(prefix="bird-vulkan-page-") as name:
    tmp=Path(name)
    words=tmp/"words"
    subprocess.run([sys.executable,"-B", ROOT/"generate-launcher-menu.py",
                    "--languages",words],check=True)
    (tmp/"vulkan-page-fixture.h").write_text(body+"\n")
    exe=tmp/"page"
    subprocess.run([CC,"-std=gnu11","-O2","-I",KIT,"-I",tmp,
                    Path(__file__).with_name("vulkan-page-ordinary-host.c"),
                    KIT/"bird-kit.c",KIT/"qrcodegen.c","-lm","-o",exe],check=True)
    for lang in ("","de","es","fr","it","ja","ko","pt","ru","zh"):
        env=dict(os.environ,KIT_WORDS=str(words),KIT_LANGUAGE=lang,KIT_LAYOUT=str(tmp/"layout"),
                 KIT_LAYOUT_STYLE=str(tmp/"style"),KIT_CONTROLS=str(tmp/"controls"))
        print(lang or "en",flush=True)
        subprocess.run([exe],check=True,env=env,timeout=10)
