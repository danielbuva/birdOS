#!/usr/bin/env python3
"""A PSP game's settings and folders before its start (bird-psp-ready.h).

The first PSP game on a card and the first after somebody changed one of nine
lines in PPSSPP go through bird-run like every other, or they lose their place.
"""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
WANTED = ["AutoFrameSkip = True", "AudioSyncMode = 0", "GraphicsBackend = 0 (OPENGL)", "InternalResolution = 1",
          "iShowStatusFlags = 0", "SkipBufferEffects = False", "VSyncInterval = False", "CPUSpeed = 0",
          "AchievementsEnable = False"]

run = (SYSTEM / "bird-run.h").read_text()
assert "return psp_states();" in run and "g->app == PSP && !psp_ready()" in run
# What the shipped script writes for the usual settings, and what bird-run wants, stay the same nine.
header = (SYSTEM / "bird-psp-ready.h").read_text()
assert re.findall(r'"(\w+ = [^"]+)"', header) == WANTED

with tempfile.TemporaryDirectory() as folder:
    # The script's own copy, with the edit that the build makes to it.
    at = Path(folder)
    edit = re.search(r"(sed -i -e 's/\^if \\\[ ! -d .*?) usr/bin/start_ppsspp\.sh$",
                     (SYSTEM / "console.sh").read_text(), re.M | re.S)[1].replace("sed -i", "sed")
    script = subprocess.run(["bash", "-c", edit], check=True, capture_output=True, text=True, input='''if [ ! -d "${CONF_DIR}" ]
then
  cp -rf ${SOURCE_DIR} ${CONF_DIR}
fi
''').stdout.replace("\\n", "\n")
    (at / "real").mkdir()
    (at / "real/x").write_text("x")
    (at / "src").symlink_to(at / "real")
    (at / "dst").symlink_to(at / "real")
    for _ in range(2):
        subprocess.run(["bash", "-ec", script], check=True, env={"PATH": os.environ["PATH"], "SOURCE_DIR": f"{at}/src", "CONF_DIR": f"{at}/dst"})
        assert not (at / "dst").is_symlink() and (at / "dst/x").read_text() == "x" and (at / "real/x").exists()

with tempfile.TemporaryDirectory() as folder:
    at = Path(folder)
    program = at / "check"
    subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                    f"-I{ROOT}", "-o", program, SYSTEM / "check-psp-ready.c"], check=True)
    ini = at / "config/ppsspp/PSP/SYSTEM/ppsspp.ini"

    def ask(quiet=True):
        out = subprocess.run([program, at], check=True, capture_output=True, text=True)
        assert not (quiet and out.stderr), out.stderr
        return tuple(int(x) for x in out.stdout.split())

    # A new card: the defaults are copied whole, then the lines that differ are written once.
    shipped = ("[General]\nFirstRun = False\n[CPU]\nCPUSpeed = 222\n[Graphics]\nAutoFrameSkip = False\r\nFrameSkip = 3\n"
               "GraphicsBackend = 3 (VULKAN)\nVSyncInterval = True\niShowStatusFlags = 0\nInternalResolution = 1\n"
               "AutoFrameSkipMore = False\n\n[Sound]\nAudioSyncMode = 1\nLast = 1")
    for name in ("SYSTEM/ppsspp.ini", "SYSTEM/controls.ini", "Cheats/A.ini"):
        path = at / "defaults/PSP" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(shipped.encode() if name.endswith("ppsspp.ini") else b"x\n")
    (at / "config").mkdir()
    (at / "roms/savestates").mkdir(parents=True)
    # A copy that was cut off by a power cut isn't taken for the folder.
    (at / "config/ppsspp.new/PSP").mkdir(parents=True)
    assert ask() == (1, 1, 1)
    right = (shipped.replace("CPUSpeed = 222", "CPUSpeed = 0").replace("AutoFrameSkip = False", "AutoFrameSkip = True")
             .replace("3 (VULKAN)", "0 (OPENGL)").replace("VSyncInterval = True", "VSyncInterval = False")
             .replace("AudioSyncMode = 1", "AudioSyncMode = 0"))
    assert ini.read_bytes().decode() == right, ini.read_bytes()
    assert (at / "config/ppsspp/PSP/Cheats/A.ini").exists() and not (at / "config/ppsspp.new").exists()
    assert (at / "roms/savestates/psp/ppsspp-sa").is_dir()

    # The defaults are a link into a read-only part (build 21 copied the link itself, and nothing could be kept).
    (at / "defaults").rename(at / "part")
    (at / "defaults").symlink_to(at / "part")
    shutil.rmtree(at / "config/ppsspp")
    (at / "config/ppsspp").symlink_to(at / "part")
    for _ in range(2):  # a card that has that link, then a new one
        assert ask() == (1, 1, 1)
        assert not (at / "config/ppsspp").is_symlink() and ini.read_bytes().decode() == right
        assert "222" in (at / "part/PSP/SYSTEM/ppsspp.ini").read_text()
        shutil.rmtree(at / "config/ppsspp")
    assert ask() == (1, 1, 1)

    # In order: nothing is written. One line changed in PPSSPP: written, the rest untouched.
    assert ask() == (1, 1, 0)
    ini.write_text(right.replace("InternalResolution = 1", "InternalResolution = 2"))
    assert ask() == (1, 1, 1) and ini.read_bytes().decode().replace("\r", "") == right.replace("\r", "")
    ini.write_text("")
    assert ask() == (1, 1, 0)

    # No file in a folder that is there, a folder that can't be made: declined.
    ini.unlink()
    assert ask() == (1, 0, 0)
    shutil.rmtree(at / "roms")
    (at / "roms").write_text("")
    assert ask() == (0, 0, 0)
    shutil.rmtree(at / "config/ppsspp")
    (at / "defaults").unlink()
    assert ask(False)[1] == 0 and not (at / "config/ppsspp").exists()
print("ok - PSP settings and folders before a start")
