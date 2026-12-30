#!/usr/bin/env python3
"""In every language, each setting's row on the pretend handheld of the films says its value, and
each value and name stays in its own bounded place. The word for Back under the list is one the screens
of that language say, too (docs/LANGUAGES.md)."""
import importlib.util
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("menu", ROOT/"generate-launcher-menu.py")
menu = importlib.util.module_from_spec(spec)
sys.modules["menu"] = menu
spec.loader.exec_module(menu)

# The line under the list has no room above for the dots of a German capital.
SPELLED = str.maketrans({"Ä": "AE", "Ö": "OE", "Ü": "UE"})
for file in sorted(menu.TEXTS.glob("*.tsv")):
    under = re.search(r"^BACK\t(.+)$", file.read_text(encoding="utf-8"), re.M)[1]
    screens = {word.translate(SPELLED) for english, own in menu.screen_words(file.stem).items()
               if english.endswith("B BACK") for word in re.findall(r"B (.+)$", own)}
    assert under in screens, (file.stem, under, screens)

if not shutil.which("clang") or sys.platform != "linux":
    print("SKIP: the menu on a computer needs clang and Linux")
    sys.exit(77)
demo = runpy.run_path(str(ROOT/"tools/look/demo.py"))
with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    root = tmp/"handheld"
    demo["make_card"](root/"storage")
    demo["make_handheld"](root)
    # The rows that wait for a try on a handheld as well.
    for row in re.findall(r"own:(Bird/dev/\S+)", (ROOT/"launcher/menu.tsv").read_text()):
        (root/"storage/bird-data"/row).parent.mkdir(parents=True, exist_ok=True)
        (root/"storage/bird-data"/row).touch()
    subprocess.run([sys.executable, "-B", ROOT/"generate-launcher-menu.py", "--languages",
                    root/"storage/bird-data/Bird/languages"], check=True)
    subprocess.run(["clang", "-std=gnu11", "-O1", "-w", "-o", tmp/"host",
                    Path(__file__).with_name("setting-values-host.c")], check=True)
    said = subprocess.run([tmp/"host", root], capture_output=True, timeout=60)
    assert said.returncode == 0, said.stdout.decode(errors="replace")
    print("PASS every setting says its value:", said.stdout.decode(errors="replace").strip())

    # Ordinary profile and three settings screens use the real plain menu.
    profiles = root/"storage/bird-data/Bird/players"
    profiles.mkdir(parents=True, exist_ok=True)
    (profiles/"names").write_text("1\tDANI EXAMPLE\tplayer\n")
    shots = tmp/"style"
    shots.mkdir()
    subprocess.run(["clang", "-std=gnu11", "-O2", "-w", "-o", tmp/"style-host",
                    Path(__file__).with_name("menu-row-style-host.c")], check=True)
    subprocess.run([tmp/"style-host", root, shots, "--check"], check=True, timeout=60)
