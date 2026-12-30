#!/usr/bin/env python3
"""Q1: 10,000 positive plain-menu page selections, real source through film."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CC = shutil.which("clang")
if not CC or sys.platform != "linux":
    print("SKIP: menu resource counts need Linux and clang")
    sys.exit(77)
probe = subprocess.run([CC, "-x", "c", "-fsyntax-only", "-"], input=
                       "#include <malloc.h>\nint main(void){return mallinfo2().uordblks==0;}\n",
                       text=True, capture_output=True)
if probe.returncode:
    print("SKIP: host glibc mallinfo2 unavailable")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-menu-page-memory-") as tmp:
    at = Path(tmp)
    card = at / "card"
    state = card / "storage/bird-data/Bird/state"
    state.mkdir(parents=True)
    (state / "power-mode").write_text("balanced\n")
    (state / "game-language").write_text("on\n")
    before = {p.relative_to(card): p.read_bytes() for p in card.rglob("*") if p.is_file()}
    exe = at / "pages"
    subprocess.run([CC, "-std=gnu11", "-O2", "-w", "-o", exe,
                    Path(__file__).with_name("menu-page-memory-host.c")], check=True)
    subprocess.run([exe, card], check=True, timeout=120)
    after = {p.relative_to(card): p.read_bytes() for p in card.rglob("*") if p.is_file()}
    assert after == before
print("PASS 10,000 ordinary menu page changes; fd/heap bounds and exact original settings")
