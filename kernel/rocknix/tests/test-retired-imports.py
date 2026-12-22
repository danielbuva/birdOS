#!/usr/bin/env python3
"""Retired ROCKNIX files stay out of the source SYSTEM, and nothing calls them.

Without arguments this checks the recipe and every birdOS file. With
--rocknix DIR (a checkout of the pinned ROCKNIX commit) it also scans the
ROCKNIX scripts the recipe still installs, after wrapper.py specializes
runemu.sh, for a call to a retired file.
"""

import argparse
import hashlib
import importlib.util
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
POLICY = ROOT / "tools/system/retired-imports.tsv"
CONSOLE = ROOT / "tools/system/console.sh"

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--rocknix", type=Path, help="checkout of the pinned ROCKNIX commit")
args = parser.parse_args()
if not __debug__:
    parser.error("run with Python assertions enabled")

rows = [line.split("\t") for line in POLICY.read_text().splitlines()
        if line and not line.startswith("#")]
assert rows and all(len(row) == 3 and all(row) for row in rows), "malformed retired-imports.tsv"
installed = [row[0] for row in rows]
assert len(set(installed)) == len(installed), "duplicate retired path"
names = {path.rsplit("/", 1)[1] for path in installed}


def pattern(path):
    """A call or install of PATH. "run" alone is too common a word."""
    name = path.rsplit("/", 1)[1]
    if name == "run":
        return re.compile(r"/usr/bin/run(?![\w.-])")
    return re.compile(r"(?<![\w.-])" + re.escape(name) + r"(?![\w.-])")


patterns = {path: pattern(path) for path in installed}

# 1. The recipe installs none of them.
console = CONSOLE.read_text()
lists = re.findall(r'install -m755 "\$scripts"/\{([^}]*)\}', console)
assert len(lists) == 1, "review the ROCKNIX script install in console.sh"
kept = lists[0].split(",")
assert not names & set(kept), sorted(names & set(kept))
for path in installed:
    if path.startswith("etc/profile.d/"):
        assert path.rsplit("/", 1)[1] not in console, path
print(f"ok - console.sh installs {len(kept)} ROCKNIX scripts and none of {len(rows)} retired files")

# 2. No birdOS file calls them. Docs may explain them; the old stock image
# inventory records what that image held.
skip = {"tools/system/retired-imports.tsv", "kernel/rocknix/tests/test-retired-imports.py",
        "tools/cloud/test-inputs.manifest"}
files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True,
                       check=True).stdout.decode().split("\0")
hits = []
for name in files:
    if not name or name in skip or name.startswith("docs/") or name.endswith(".md"):
        continue
    path = ROOT / name
    if path.is_symlink() or not path.is_file():
        continue
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        continue
    for retired, regex in patterns.items():
        if regex.search(text):
            hits.append(f"{name}: {retired}")
assert not hits, "\n".join(hits)
print(f"ok - no birdOS file calls a retired ROCKNIX file ({len(files)} tracked paths)")

# 3. No kept ROCKNIX script calls them.
if not args.rocknix:
    print("skip - kept ROCKNIX scripts: pass --rocknix with the pinned checkout")
    raise SystemExit(0)
packages = args.rocknix / "projects/ROCKNIX/packages"
scripts = packages / "rocknix/sources/scripts"
pins = {
    "runemu.sh": "9d654a46b310045788808700597e9c00d99ca5730ed0ca95e426e02c33fc30f5",
    "setsettings.sh": "dfad070cd8c9b3cff3064354241b6901b9aa144c429439a63a1a5f63a398e8fd",
    "suspendmode": "3abe51174cb25a874428bafaa0ca91f23704a19c841e85db29369ab280d11763",
    "rocknix-fake-suspend": "0cc0e6d9a64fb345ef8e905de1a126fed242bde1816c52b48144728add883142",
}
for name, digest in pins.items():
    assert hashlib.sha256((scripts / name).read_bytes()).hexdigest() == digest, f"not the pinned {name}"
for path, upstream, _ in rows:
    assert (packages / upstream).is_file(), f"upstream renamed {upstream}"

spec = importlib.util.spec_from_file_location("bird_wrapper", ROOT / "tools/system/wrapper.py")
wrapper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wrapper)
runner = (ROOT / "kernel/rocknix/stock-root/run-content.sh").read_text()
sources = {"runemu.sh (specialized)": wrapper.specialize((scripts / "runemu.sh").read_bytes(), runner)}
for name in kept:
    if name != "runemu.sh":
        sources[name] = (scripts / name).read_text()
for extra in ["hardware/quirks/platforms/H700/bin/ledcontrol", "sysutils/busybox/profile.d/098-busybox",
              "sysutils/busybox/config/profile", "hardware/quirks/profile.d/999-export",
              "wayland/compositor/sway/profile.d/050-sway.conf",
              "wayland/util/wlr-randr/profile.d/010-wlr-randr",
              *(str(p.relative_to(packages)) for p in sorted((packages / "rocknix/profile.d").iterdir()))]:
    sources[extra] = (packages / extra).read_text()
for group in ["emulators/standalone/ppsspp-sa", "emulators/standalone/openbor",
              "emulators/standalone/drastic-sa", "apps/portmaster", "apps/oga_controls",
              "apps/control-gen", "apps/list-guid", "compat/box64"]:
    for item in sorted((packages / group).rglob("*")):
        if item.is_file() and "patches" not in item.parts:
            try:
                sources[str(item.relative_to(packages))] = item.read_text()
            except UnicodeDecodeError:
                pass
hits = [f"{name}: {retired}" for name, text in sources.items()
        for retired, regex in patterns.items() if regex.search(text)]
assert not hits, "\n".join(hits)
print(f"ok - {len(sources)} kept ROCKNIX files call no retired file")
