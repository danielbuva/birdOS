#!/usr/bin/env python3
"""The cloud bootstrap pins the test inputs by one digest, which must be the
SHA-256 of test-inputs.manifest and what tree_digest.py computes."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CLOUD = ROOT / "tools/cloud"
sys.path.insert(0, str(CLOUD))
import tree_digest  # noqa: E402

manifest = (CLOUD / "test-inputs.manifest").read_bytes()
pinned = re.search(r"^INPUTS_DIGEST=([0-9a-f]{64})$", (CLOUD / "bootstrap.sh").read_text(), re.M).group(1)
assert hashlib.sha256(manifest).hexdigest() == pinned, "manifest and bootstrap digest disagree"
paths = [line.split(" ", 1 if line[0] == "D" else 2)[-1] for line in manifest.decode().splitlines()]
assert len(paths) == len(set(paths)) and all(p.split("/")[0] in (
    "rocknix-system-exact-20260701", "rocknix-official-initramfs-20260701") for p in paths)

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    (root / "t/usr/bin").mkdir(parents=True)
    (root / "t/usr/bin/tool").write_bytes(b"x")
    (root / "t/usr/bin/tool").chmod(0o755)
    (root / "t/usr/data").write_bytes(b"y")
    os.symlink("bin/tool", root / "t/usr/link")
    h = lambda b: hashlib.sha256(b).hexdigest()
    # Each directory's entries in name order, then its subdirectories.
    lines = ["D t/usr", "D t/usr/bin", f"F {h(b'y')} t/usr/data", "L bin/tool t/usr/link",
             f"X {h(b'x')} t/usr/bin/tool"]
    assert tree_digest.digest(str(root), ["t"]) == h("".join(l + "\n" for l in lines).encode())

subprocess.run(["bash", "-n", str(CLOUD / "bootstrap.sh")], check=True)
print("cloud inputs: PASS")
