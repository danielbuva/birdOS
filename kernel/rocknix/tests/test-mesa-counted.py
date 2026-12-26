#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mesa built from counts of real drawing (docs/MESA_COUNTED.md): off, and whole when it is switched on."""
import hashlib
import re
import struct
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
compose = (SYSTEM / "compose.sh").read_text()
assert re.findall(r"^mesa_counted=(.*)$", compose, re.M) in (["0"], ["1"])
uses = [m.start() for m in re.finditer(r"\$mesa_counted = 1", compose)]
assert len(uses) == 2 and all(compose[u:].startswith("$mesa_counted = 1 && $1 != *armhf ]]; then") for u in uses)
for name in ("mesa-upload.patch", "mesa-half.patch", "mesa-index.patch", "mesa-counted.mk", "mesa-counts.tar.xz"):
    assert (SYSTEM / name).is_file(), name

counts = hashlib.sha256((SYSTEM / "mesa-counts.tar.xz").read_bytes()).hexdigest()
assert f"`{counts[:16]}`" in (ROOT / "docs/MESA_COUNTED.md").read_text()

# The counts: only data for objects of Mesa's own tree, all by the base's compiler.
with tarfile.open(SYSTEM / "mesa-counts.tar.xz") as tar:
    members = tar.getmembers()
    assert len(members) > 700
    for m in members:
        assert m.isfile() and re.fullmatch(r"\./src/[\w./+-]+\.gcda", m.name) and "/../" not in m.name, m.name
        magic, version = struct.unpack("<4s4s", tar.extractfile(m).read(8))
        assert magic == b"adcg" and version == b"*44B", (m.name, version)

# The switched-on part, run on a stand-in for Buildroot's package.
part = compose[compose.index("    # The driver laid out by use"):compose.index("    if [[ $mesa_repairs = 1 && $1 != *armhf ]]; then\n        for")]
with tempfile.TemporaryDirectory() as d:
    package = Path(d) / "fresh/package/mesa3d"
    package.mkdir(parents=True)
    (package / "mesa3d.mk").write_text("MESA3D_CFLAGS = $(TARGET_CFLAGS)\n\n$(eval $(meson-package))\n")
    script = "mesa_counted=1\n" + part.replace("/recipe/", f"{SYSTEM}/").replace("sed -i ", "sed -i.old ")  # macOS wants an ending
    subprocess.run(["bash", "-euc", script, "compose.sh", "system"], cwd=d, check=True)
    mk = (package / "mesa3d.mk").read_text()
    assert mk.count("$(eval $(meson-package))") == 1 and mk.endswith("$(eval $(meson-package))\n")
    assert mk.index("MESA3D_CONF_OPTS += -Db_pgo=use") < mk.index("$(eval")
    assert sorted(f.name for f in package.glob("010[345]-*")) == ["0103-bird-upload.patch", "0104-bird-half.patch", "0105-bird-index.patch"]
    # The rules for the list of a start find functions that the counts call much used.
    order = (package / "0101-bird-order.patch").read_text()
    text = re.search(r"^\+\+\+ b/src/gallium/targets/dri/start-order.awk\n@@.*\n((?:\+.*\n)+)", order, re.M)[1]
    (Path(d) / "order.awk").write_text(re.sub(r"^\+", "", text, flags=re.M))
    (Path(d) / "list").write_text("draw\n")
    linker = "=====\n  .text   :\n  {\n  }\n  .rodata :\n=====\n"
    out = subprocess.run(["awk", "-f", "order.awk", "list", "-"], cwd=d, input=linker, text=True, capture_output=True, check=True).stdout
    assert "*(.text.draw .text.draw.* .text.hot.draw .text.hot.draw.*)" in out, out
print("PASS: the counted graphics driver: its counts and its layout fit the base")
