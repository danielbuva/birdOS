#!/usr/bin/env python3
"""Make the handheld trial folder for the added systems.

    python3 kit.py DIR      (needs javac, ffmpeg, and fontTools for the generators)

DIR gets ROMS/SYSTEM/test files to copy onto the card and handheld-check.py.
"""
import pathlib
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
out = pathlib.Path(sys.argv[1])
check = runpy.run_path(str(HERE / "handheld-check.py"), run_name="kit")
with tempfile.TemporaryDirectory() as made:
    subprocess.run([sys.executable, "-I", str(HERE / "generate.py"), made + "/all"], check=True)
    files = {p.name: p for p in pathlib.Path(made).rglob("*") if p.is_file()}
    for folder, _, name, _ in check["SYSTEMS"]:
        (out / "ROMS" / folder).mkdir(parents=True, exist_ok=True)
        if folder == "DAPHNE":   # a game is a set of folders
            shutil.copytree(pathlib.Path(made, "all/laserdisc"), out / "ROMS" / folder, dirs_exist_ok=True)
        else:
            shutil.copy(files[name], out / "ROMS" / folder / name)
shutil.copy(HERE / "handheld-check.py", out)
print(out)
