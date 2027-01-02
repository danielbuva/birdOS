#!/usr/bin/env python3
"""Actual Clock digit cache, fictional ordinary displays; no time or settings."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
KIT = ROOT / "apps/kit"
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: Clock digits need Linux and a compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-clock-digits-") as tmp:
    at = Path(tmp)
    words = at / "words"
    subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", words], check=True)
    (at / "layout").write_text("normal\n")
    (at / "style").write_text("colour\n")
    env = {**os.environ, "KIT_WORDS": str(words), "KIT_LAYOUT": str(at / "layout"),
           "KIT_LAYOUT_STYLE": str(at / "style")}
    for w, h in ((720, 480), (640, 480), (720, 720)):
        flags = ([f'-DBIRD_CONTRACT_HEADER="{HERE/"square-display-contract.h"}"']
                 if h == 720 else [] if w == 720 else
                 [f'-DBIRD_CONTRACT_HEADER="{ROOT}/devices/rg35xxsp/bird-device-contract.h"'])
        exe = at / f"{w}-{h}"
        subprocess.run([cc, "-std=gnu11", "-O1", "-ffunction-sections", "-fdata-sections",
                        "-Wl,--gc-sections", "-I", KIT, *flags,
                        HERE / "clock-digits-ordinary-host.c", KIT / "bird-kit.c",
                        KIT / "qrcodegen.c", "-o", exe], check=True)
        for lang in ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh"):
            subprocess.run([exe], env={**env, "KIT_LANGUAGE": lang}, check=True, timeout=20)
