#!/usr/bin/env python3
"""PortMaster's opening: the system's compiled files stand in on a card that has
none and only where they match the source; PySDL2's library names start no
program; no splash and no walk over the folder."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
RUN = r'''
import ctypes.util, os, subprocess, sys
compiled, started = [], []
sys.addaudithook(lambda event, args: compiled.append(str(args[1])) if event == "compile" and "PortMaster" in str(args[1])
                 else started.append(args) if event == "subprocess.Popen" else None)
import usercustomize
sys.path.insert(0, os.environ["SOURCE"])
import part
assert ctypes.util.find_library("SDL2-2.0") == "libSDL2-2.0.so.0"
assert ctypes.util.find_library("SDL2d") is None and not started, started
print(part.VALUE, len(compiled), part.__file__)
'''


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    portmaster, seed, kept, hook = tmp / "PortMaster", tmp / "seed", tmp / "kept", tmp / "hook"
    (portmaster / "pylibs").mkdir(parents=True)
    (portmaster / "exlibs").mkdir()
    for number in range(60):
        (portmaster / "exlibs" / f"other{number}.py").write_text("")
    source = portmaster / "pylibs/part.py"
    source.write_text("VALUE = 'built'\n")
    hook.mkdir()
    shutil.copy(ROOT / "tools/system/portmaster-usercustomize.py", hook / "usercustomize.py")
    (tmp / "libSDL2-2.0.so.0").write_bytes(b"")
    subprocess.run([sys.executable, "-B", ROOT / "tools/system/portmaster-seed.py", portmaster, seed],
                   check=True, stdout=subprocess.DEVNULL)

    def opened():
        env = {**os.environ, "PYTHONPATH": str(hook), "PYTHONPYCACHEPREFIX": str(kept), "PYTHONDONTWRITEBYTECODE": "",
               "BIRD_PORTMASTER_SEED": str(seed), "BIRD_LIBRARIES": str(tmp), "SOURCE": str(portmaster / "pylibs")}
        value, count, file = subprocess.check_output([sys.executable, "-c", RUN], env=env, text=True).split()
        assert file == str(source)
        return value, int(count)

    # A card with nothing kept compiles nothing, and keeps what it took.
    assert opened() == ("built", 0)
    assert list(kept.rglob("part.*.pyc"))
    shutil.rmtree(seed)
    assert opened() == ("built", 0)
    # An updated PortMaster: the system's file doesn't match, so the card's source counts.
    subprocess.run([sys.executable, "-B", ROOT / "tools/system/portmaster-seed.py", portmaster, seed],
                   check=True, stdout=subprocess.DEVNULL)
    shutil.rmtree(kept)
    source.write_text("VALUE = 'updated'\n")
    assert opened() == ("updated", 1)

    # run-content.sh: the splash file emptied, and only the walk over a folder whose programs run is left out.
    script = (ROOT / "kernel/rocknix/stock-root/run-content.sh").read_text()
    function = re.search(r"^open_portmaster_sooner\(\) \{\n.*?^\}\n", script, re.M | re.S).group(0)
    (portmaster / "utils").mkdir()
    splash = portmaster / "utils/pmsplash.txt"
    splash.write_text("love &\n")
    for name in ("pugwash", "gptokeyb", "gptokeyb2", "other"):
        (portmaster / name).write_text("")
        (portmaster / name).chmod(0o755 if name != "other" else 0o644)
    walk = function + '''open_portmaster_sooner
cd "$BIRD_PORTMASTER_ROOT"
bash -c 'chmod -R +x . && [ ! -x other ] && chmod +x other && [ -x other ] && chmod -x other gptokeyb &&
    chmod -R +x . && [ -x other ] && [ -x gptokeyb ]'
'''
    subprocess.run(["bash", "-c", walk], check=True, env={**os.environ, "BIRD_PORTMASTER_ROOT": str(portmaster)})
    assert splash.read_bytes() == b""
print("ok: PortMaster's opening")
