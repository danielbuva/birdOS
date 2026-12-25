#!/usr/bin/env python3
"""An app file with somebody's list of games is refused (tools/apps/names.py)."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"tools/apps"))
import names

if not (shutil.which("mksquashfs") and shutil.which("unsquashfs")):
    print("SKIP: needs squashfs-tools")
    sys.exit(77)
LIST = b"".join(b"MADE UP GAME %d (USA)\0MADE UP DISK %d (Europe, Asia).chd\0" % (n, n) for n in range(20))
assert names.count(LIST) == 40
assert not names.count(b"ADD (OR DELETE) A GAME\0PRESS (A)\0" * 50)
with tempfile.TemporaryDirectory() as tmp:
    for name, data, bad in (("clean", b"\x7fELF" + b"GAMES\0PLAY\0" * 99, False), ("full", b"\x7fELF" + LIST, True)):
        folder, image = Path(tmp)/name, Path(tmp)/(name + ".birdapp")
        (folder/"bin").mkdir(parents=True)
        (folder/"bin/menu").write_bytes(data)
        subprocess.run(["mksquashfs", folder, image, "-quiet", "-no-progress"], check=True, stdout=subprocess.DEVNULL)
        with image.open("ab") as f:
            f.write(bytes(700))     # what app.py puts behind the image
        got = subprocess.run([sys.executable, "-B", ROOT/"tools/apps/names.py", image], capture_output=True, text=True)
        assert got.returncode == bad, got
print("look names: PASS")
