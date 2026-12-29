#!/usr/bin/env python3
"""PortMaster's opening: the system's compiled files stand in on a card that has
none and only where they match the source; PySDL2's library names start no
program; no splash and no walk over the folder; the port pictures arrive behind
the screen, in parts that are kept, and after an install."""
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

# harbourmaster.source as far as the pictures' step goes, under both of its names.
LISTS = r'''
import json, pathlib, zipfile
log = []


class logger:
    disable = enable = staticmethod(lambda name: None)


def download(file, url, md5, callback=None):
    log.append(url)
    callback.progress("Downloading", 1, 2)
    if url in pathlib.Path("fail").read_text().split():
        return None
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("x/" + url.replace("images.", "p").replace(".zip", ".screenshot.png"), b"png")
    return file


class PortMasterV3:
    MAX_IMAGES_XXX_ZIP = 4

    def __init__(self, hm, parts):
        self.hm = hm
        self._images_dir = hm.cfg_dir / "images_pm"
        self._images_dir.mkdir(exist_ok=True)
        self._images_md5_file = self._images_dir / "images.md5"
        self._images_json_file = self._images_dir / "images.json"
        self._images_md5 = None
        self._data = {f"images.{n:03d}.zip": {"url": f"images.{n:03d}.zip", "md5": str(n)} for n in range(parts)}
        self._data["images.zip"] = {"md5": "all"}
        self._load_images()

    def clean_name(self, name):
        return name.lower()

    def _load_images(self):
        self.images = {}

    def STEP(self):  # PortMaster's own: finishes and records
        log.append("own step")
        have = json.loads(self._images_json_file.read_text()) if self._images_json_file.is_file() else {}
        have["images.zip"] = self._images_md5 = "all"
        self._images_json_file.write_text(json.dumps(have))
        self._images_md5_file.write_text("all")
'''
PICTURES = r'''
import json, os, pathlib, sys, threading, time, types
import usercustomize
sys.path.insert(0, ".")
import harbourmaster.source as source


class Screen:
    events = None


class HarbourMaster:
    cfg_dir = pathlib.Path("cfg")

    def __init__(self, callback):
        self.callback = callback

    def install_port(self):
        time.sleep(.5)
        return len(source.log)

    def check_runtime(self):
        pass


def wait():
    end = time.time() + 20
    while usercustomize._queued and time.time() < end:
        time.sleep(.02)
    assert not usercustomize._queued
    assert not pathlib.Path("cfg/bird-images").exists()  # no archive left on the card
    taken, source.log[:] = list(source.log), []
    return taken


part = lambda number: f"images.{number:03d}.zip"
HarbourMaster.cfg_dir.mkdir()
pathlib.Path("fail").write_text(part(3))
# A part fails: what came before it is kept and shown, and the next opening goes on from there.
first = source.PortMasterV3(HarbourMaster(Screen()), 10)
assert wait() == [part(0), part(1), part(2), part(3)]
assert sorted(first.images) == ["p000.zip", "p001.zip", "p002.zip"], first.images
pathlib.Path("fail").write_text("")
again = source.PortMasterV3(HarbourMaster(Screen()), 10)
assert wait() == [part(n) for n in range(3, 10)] + ["own step"] and len(again.images) == 10, again.images
# Few parts changed: PortMaster's own step takes them, as before.
(HarbourMaster.cfg_dir / "images_pm/images.md5").write_text("old")
source.PortMasterV3(HarbourMaster(Screen()), 10)
assert wait() == ["own step"]
# All there: an opening asks for nothing.
source.PortMasterV3(HarbourMaster(Screen()), 10)
assert wait() == []
# An install goes first: the download stands still until it is over.
(HarbourMaster.cfg_dir / "images_pm/images.json").write_text("{}")
(HarbourMaster.cfg_dir / "images_pm/images.md5").write_text("old")
hm = HarbourMaster(Screen())
usercustomize._installs_first(HarbourMaster)
usercustomize._installing.append(1)
source.PortMasterV3(hm, 10)
time.sleep(.3)
assert source.log == [part(0)], source.log
usercustomize._installing.pop()
assert len(wait()) == 11
# Without PortMaster's screen the step runs where it was called.
(HarbourMaster.cfg_dir / "images_pm/images.md5").write_text("old")
getattr(source.PortMasterV3(HarbourMaster(object()), 10), os.environ["STEP"])()
assert source.log == ["own step"] and not usercustomize._queued
print("ok")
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

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    # 2026.07.28 has one file and names the step _update; later versions a folder and _update_images.
    for step, file in (("_update", "source.py"), ("_update_images", "source/portmaster.py")):
        card = tmp / step
        (card / "harbourmaster").mkdir(parents=True)
        (card / "harbourmaster/__init__.py").write_text("")
        module = card / "harbourmaster" / file
        module.parent.mkdir(exist_ok=True)
        module.write_text(LISTS.replace("STEP", step))
        if module.name != "source.py":
            (module.parent / "__init__.py").write_text("from .portmaster import PortMasterV3, log\n")
        (card / "usercustomize.py").write_bytes((ROOT / "tools/system/portmaster-usercustomize.py").read_bytes())
        subprocess.run([sys.executable, "-B", "-c", PICTURES], cwd=card, check=True, stdout=subprocess.DEVNULL,
                       env={**os.environ, "PYTHONPATH": str(card), "STEP": step}, timeout=60)
print("ok: PortMaster's opening")
