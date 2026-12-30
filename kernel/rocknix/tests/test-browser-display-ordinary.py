#!/usr/bin/env python3
"""Compile exact local display helpers, not the browser engine or transport."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: browser display fixture requires Linux and compiler")
    sys.exit(77)
source = (ROOT / "apps/browser/browse.c").read_text()
with tempfile.TemporaryDirectory(prefix="bird-browser-display-") as name:
    tmp = Path(name)
    functions = []
    for func in ("draw_words", "draw_ring"):
        pattern = rf"static void {func}\([^\n]*\)\n\{{.*?\n\}}"
        body, = re.findall(pattern, source, re.S)
        functions.append(body)
    (tmp / "browser-display-fixture.h").write_text("\n".join(functions) + "\n")
    exe = tmp / "display"
    subprocess.run([CC, "-std=gnu11", "-O2", "-I", KIT, "-I", tmp,
                    Path(__file__).with_name("browser-display-ordinary-host.c"),
                    KIT / "bird-kit.c", KIT / "qrcodegen.c", "-lm", "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=10)
