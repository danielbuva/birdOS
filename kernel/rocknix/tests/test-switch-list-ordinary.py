#!/usr/bin/env python3
"""Rootless actual switch list and request naming with generated ordinary metadata."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: ordinary switch fixture requires Linux and a C compiler")
    sys.exit(77)
with tempfile.TemporaryDirectory(prefix="bird-switch-list-") as name:
    tmp = Path(name)
    run, data, roms = tmp / "run", tmp / "data", tmp / "roms"
    state = data / "Bird/state"
    for path in (run, state, roms / "GB", roms / "SFC", roms / "Ports"):
        path.mkdir(parents=True)
    game = [roms / "GB/Blue Pond.gb", roms / "SFC/Green Hill.sfc",
            roms / "Ports/Cloud Walk.sh"]
    for p in game:
        p.write_text("original name fixture, never executed\n")
    # Oldest first, with one repeated entry; current game last.
    recent = state / "recent.txt"
    recent.write_text(f"{game[0]}\n{game[2]}\n{game[1]}\n{game[0]}\n")
    original = recent.read_bytes()
    (tmp / "content-tuples.h").write_text(
        '{"GB", "gb", "gambatte", "retroarch", "gambatte_p2", "gambatte_p2_s1"},\n'
        '{"SFC", "snes", "snes9x", "retroarch", "snes9x", "snes9x"},\n'
        '{"Ports", "ports", "-", "bash", "-", "-"},\n')
    exe = tmp / "switch"
    subprocess.run([CC, "-O1", "-DBIRD_NO_SYSTEMD", f'-DBIRD_RUN="{run}"',
                    f'-DDATA="{data}"', f'-DROMS="{roms}/"',
                    f'-DBIRD_INIT_SOCKET="{tmp}/unused-init"', f'-DCGROUP_SLICE="{tmp}/unused-cgroup/"',
                    f"-I{tmp}", f"-I{ROOT}", "-Wl,--wrap=mount",
                    Path(__file__).with_name("switch-list-ordinary-host.c"), "-o", exe],
                   check=True)
    subprocess.run([exe], check=True, timeout=10)
    assert recent.read_bytes() == original
    assert all(p.read_text() == "original name fixture, never executed\n" for p in game)
    assert not list(run.iterdir())
