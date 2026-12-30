#!/usr/bin/env python3
"""P3: real launcher choice reset; ordinary original disposable settings only."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CC = shutil.which("clang")
if not CC or sys.platform != "linux":
    print("SKIP: native launcher fixture needs Linux and clang")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-choice-default-") as tmp:
    temp = Path(tmp)
    card = temp / "card"
    state = card / "storage/bird-data/Bird/state"
    state.mkdir(parents=True)
    path = state / "play-choices"
    system = b"system:GB\tgambatte\tbalanced\textras\ttitle\n"
    own = b"/storage/roms/GB/Original.gb\tmgba\tperformance\tfastest\tresume\n"
    other = b"/storage/roms/GBA/Another.gba\tarq_gba\tsaver\t-\ttitle\n"
    path.write_bytes(system + own + other)
    exe = temp / "choice"
    subprocess.run([CC, "-std=gnu11", "-O1", "-w", "-o", exe,
                    Path(__file__).with_name("game-choice-default-host.c")], check=True)
    subprocess.run([exe, card], check=True, timeout=20)
    assert path.read_bytes() == system + other
    assert sorted(p.name for p in state.iterdir()) == ["play-choices"]
print("PASS four inherited choices, exact other two records, stable second default")
