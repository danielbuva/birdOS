#!/usr/bin/env python3
"""The build name: one VERSION file, and every check that reads the name."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
import components
import offline

with tempfile.TemporaryDirectory() as directory:
    here = Path(directory)
    for name in ("VERSION", "version.py"):
        shutil.copy(ROOT/"tools/system"/name, here)
    git = ["git", "-C", here, "-c", "user.name=test", "-c", "user.email=test@invalid", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "test"], check=True)
    name = subprocess.check_output([sys.executable, "-B", here/"version.py"], text=True).strip()
    version = (here/"VERSION").read_text().strip()
    assert re.fullmatch(re.escape(f"v{version}-i")+"[0-9a-f]{7}", name), name
    (here/"VERSION").write_text("0.1\n")
    changed = subprocess.run([sys.executable, "-B", here/"version.py"], capture_output=True)
    assert changed.returncode, "named an uncommitted or malformed version"

for good in (name, "v0.1.0-dev.1-iabd7fa4", "v0.1.0-alpha.1-iabd7fa4", "v6.23-iabd7fa4", "v1.0.0-i0000000"):
    assert components.valid_release(good), good
    assert offline.release_id(good) == good
for bad in ("0.1.0-alpha.1-iabd7fa4", "v0.1.0-a..b", "v0.1.0-a/b", "v0.1.0-a b",
            "v0.1.0-a.", "v0.1.0-a\n", "v6-iabd7fa4", "v0.1.0-" + "x"*60, ""):
    assert not components.valid_release(bad), bad

# The placeholder is replaced in every built file, so nothing may keep another one.
for file in ("extlinux.conf", "supervisor.sh", "bird-release-loader.sh"):
    text = (ROOT/"kernel/rocknix/stock-root"/file).read_text()
    assert "v0.0.0-unbuilt" in text and "v6.23" not in text, file
print("PASS the build name and every check that reads it")
