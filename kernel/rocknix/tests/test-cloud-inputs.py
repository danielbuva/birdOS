#!/usr/bin/env python3
"""The cloud bootstrap pins the test inputs by one digest, which must be the
SHA-256 of test-inputs.manifest and what tree_digest.py computes."""
import gzip
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CLOUD = ROOT / "tools/cloud"
sys.path.insert(0, str(CLOUD))
import test_inputs  # noqa: E402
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

def rejects(function, *args):
    try:
        function(*args)
    except ValueError:
        return
    raise AssertionError(f"{function.__name__} accepted bad input")


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    mbr = bytearray(512)
    mbr[510:] = b"\x55\xaa"
    mbr[450] = 0x0C
    struct.pack_into("<II", mbr, 454, 2, 2)
    payload = b"first FAT sector".ljust(512, b"\0") + bytes(512)
    image = root / "image.gz"
    out = root / "fat"
    image.write_bytes(gzip.compress(bytes(mbr) + bytes(512) + payload + b"not read"))
    test_inputs.fat_partition(image, out)
    assert out.read_bytes() == payload
    rejects(test_inputs.from_image, image, "0" * 64, root / "never")
    assert not (root / "never").exists()
    image.write_bytes(gzip.compress(bytes(mbr) + bytes(512) + payload[:-1]))
    rejects(test_inputs.fat_partition, image, out)

cpio = b"070701" + b"fixture contents and TRAILER!!!"
blob = gzip.compress(b"embedded kernel configuration") + gzip.compress(cpio)
assert test_inputs.embedded_initramfs(blob) == cpio
rejects(test_inputs.embedded_initramfs, blob[:-3])
rejects(test_inputs.embedded_initramfs, blob + gzip.compress(cpio))

subprocess.run(["bash", "-n", str(CLOUD / "bootstrap.sh")], check=True)
print("cloud inputs: PASS")
