#!/usr/bin/env python3
"""Actual Achievements home counters, fictional in-memory display only."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT / "apps/kit"
headers = os.environ.get("BIRD_RC_HEADERS")
cc = shutil.which("cc")
if not cc or not headers or not (Path(headers) / "rc_api_runtime.h").is_file():
    print("SKIP: host compiler and pinned rcheevos headers required")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-achievements-home-values-") as tmp:
    at = Path(tmp)
    words = at / "words"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    env = {**os.environ, "KIT_WORDS": str(words), "KIT_LAYOUT": str(at / "layout"),
           "KIT_LAYOUT_STYLE": str(at / "style")}
    flags = ["-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
             "-I", KIT, "-I", headers, "-I", ROOT / "apps/achievements", "-I", ROOT / "tools/phone"]
    source = [HERE / "achievements-home-values-host.c", KIT / "bird-kit.c", KIT / "qrcodegen.c"]
    for w, h, device in ((720, 480, None), (640, 480, "rg35xxsp"), (720, 720, "rgcubexx")):
        extra = [] if device is None else [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/{device}/bird-device-contract.h"']
        exe = at / f"{w}-{h}"
        subprocess.run([cc, *flags, *extra, *source, "-o", exe], check=True)
        for lang in ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh"):
            subprocess.run([exe], env={**env, "KIT_LANGUAGE": lang}, check=True, timeout=20)
