"""Copy one unresolved birdArch close out of volatile RAM at an idle menu."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

# The two inventories include every byte, even a partial write left by a
# killed process. The device never interprets a recorded destination.
INVENTORY = """
import hashlib, json, os, sys
from pathlib import Path
root = Path('/run/bird')
session = root / ('unsaved-' + sys.argv[1])
def idle():
    if os.path.lexists(root / 'content-session.pid') or any(root.glob('content-runner-*.state')):
        raise SystemExit('wait for the idle menu')
idle()
if session.is_symlink() or not session.is_dir():
    raise SystemExit('missing recovery directory')
files = {}
for f in sorted(session.iterdir()):
    if f.is_symlink() or not f.is_file():
        raise SystemExit('unexpected recovery entry')
    with f.open('rb') as source:
        h = hashlib.sha256()
        for block in iter(lambda: source.read(65536), b''):
            h.update(block)
        files[f.name] = h.hexdigest()
manifest = json.dumps(files, sort_keys=True)
if len(sys.argv) == 2:
    print(manifest)
else:
    if hashlib.sha256(manifest.encode()).hexdigest() != sys.argv[2]:
        raise SystemExit('recovery changed')
    idle()
    dest = root / ('rescued-' + sys.argv[1])
    if os.path.lexists(dest):
        raise SystemExit('recovery already exists')
    session.rename(dest)
"""


def rescue(tool, owner, folder):
    if not re.fullmatch("[0-9a-f]{32}", owner):
        raise SystemExit("expected the 32 lowercase hex digits after unsaved-")
    command = f"python3 -I -B - {owner}"
    remote = [tool, "run"]
    manifest = subprocess.check_output([*remote, command], input=INVENTORY.encode()).strip()
    files = json.loads(manifest)
    if any(not re.fullmatch(r"[0-9]+\.(data|path)|\.bird-save-[A-Za-z0-9]{6}", k) for k in files):
        raise SystemExit("unknown file in recovery directory")
    folder.mkdir(mode=0o700)
    for name, digest in files.items():
        target = folder / name
        with target.open("xb") as stream:
            subprocess.run([*remote, f"cat /run/bird/unsaved-{owner}/{name}"],
                           stdin=subprocess.DEVNULL, stdout=stream, check=True)
            os.fsync(stream.fileno())
        with target.open("rb") as stream:
            h = hashlib.sha256()
            for block in iter(lambda: stream.read(65536), b""):
                h.update(block)
        if h.hexdigest() != digest:
            raise SystemExit(f"copy differs for {name}, keeping the shutdown hold")
    with (folder / "inventory.json").open("xb") as stream:
        stream.write(manifest + b"\n")
        stream.flush()
        os.fsync(stream.fileno())
    for path in (folder, folder.parent):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    receipt = hashlib.sha256(manifest).hexdigest()
    subprocess.run([*remote, command + " " + receipt], input=INVENTORY.encode(), check=True)
    print(f"Verified {len(files)} files from {owner} in {folder}. No live save was replaced.")
    if not files:
        print("The writer stopped without leaving recovery bytes.")


if __name__ == "__main__":
    rescue(Path(__file__).resolve().parents[2] / "bird-usb.sh", sys.argv[1], Path(sys.argv[2]))
