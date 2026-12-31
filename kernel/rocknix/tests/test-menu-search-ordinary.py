#!/usr/bin/env python3
"""Actual title rank and keyboard mapping; no library reads or writes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
CC=shutil.which("clang")
if not CC or sys.platform!="linux":
    print("SKIP: native menu search needs Linux and clang")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-menu-search-") as tmp:
    exe=Path(tmp)/"search"
    subprocess.run([CC,"-std=gnu11","-O1","-w","-I",ROOT/"launcher",
                    Path(__file__).with_name("menu-search-ordinary-host.c"),"-o",exe],check=True)
    subprocess.run([exe],check=True,timeout=20)
