#!/usr/bin/env python3
"""M3 trace actual 640x480 plain menu list drawing; test-only alternate stores."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang")
if sys.platform != "linux" or not CC:
    print("SKIP: native plain-menu prototype requires Linux and Clang")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-m3-menu-") as name:
    tmp = Path(name)
    card = tmp / "card"
    state = card / "storage/bird-data/Bird/state"
    state.mkdir(parents=True)
    (state / "power-mode").write_text("performance\n")
    (state / "game-language").write_text("off\n")
    before = {p.relative_to(card): p.read_bytes() for p in card.rglob("*") if p.is_file()}
    exe = tmp / "m3"
    device = ROOT / "devices/rg35xxsp"
    subprocess.run([CC, "-std=gnu11", "-O2", "-w", "-DBIRD_MENU_ROTATION_AUDIT", "-I", ROOT / "launcher",
                    f'-DBIRD_CONTRACT_HEADER="{device}/bird-device-contract.h"',
                    f'-DBIRD_THEME_HEADER="{device}/theme.generated.h"',
                    Path(__file__).with_name("rotated-menu-prototype-host.c"), "-o", exe], check=True)
    subprocess.run([exe, card], check=True, timeout=60)
    assert {p.relative_to(card): p.read_bytes() for p in card.rglob("*") if p.is_file()} == before
