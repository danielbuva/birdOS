#!/usr/bin/env python3
"""The read-only count of BIRD's file check takes exactly the check's own way through the card."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
for tool in ("cc", "mformat", "mcopy", "mmd", "fsck.fat"):
    if not shutil.which(tool):
        print(f"SKIP: {tool} is not installed")
        sys.exit(77)
if not hasattr(os, "posix_fadvise"):
    print("SKIP: no posix_fadvise on this host")
    sys.exit(77)

with tempfile.TemporaryDirectory(prefix="bird-reads.") as folder:
    tmp = Path(folder)
    env = dict(os.environ, EARLY_FATSEAL_FSCK=shutil.which("fsck.fat"), MTOOLS_SKIP_CHECK="1")

    def run(*args):
        return subprocess.run([str(a) for a in args], check=True, env=env, capture_output=True, text=True).stdout

    run("cc", "-O2", "-DEARLY_FATSEAL_HOST", ROOT/"tools/system/early-fatseal.c", "-o", tmp/"gate")
    image = tmp/"BIRD"
    run("mformat", "-i", image, "-C", "-T", 262144, "-F", "-c", 2, "-v", "BIRD", "::")
    (tmp/"a").write_bytes(b"x"*3000)
    run("mmd", "-i", image, "::bird-releases", "::bird-releases/one", "::bird-releases/one/a longer folder name", "::empty")
    # More names than one cluster holds, written after others, so the folder is in pieces.
    for n in range(40):
        run("mcopy", "-i", image, tmp/"a", f"::bird-releases/one/a file with a long name {n}")
        run("mcopy", "-i", image, tmp/"a", f"::file-{n}")

    def count(*more):
        return run(sys.executable, "-B", ROOT/"tools/system/check-bird-reads.py", "--times", 2, *more, image)

    before = image.read_bytes()
    assert "seal: none" in count()
    assert image.read_bytes() == before
    run(tmp/"gate", "-p", "-a", image)
    sealed = image.read_bytes()
    text = count("--folders")
    assert "seal: sealed" in text, text
    assert "5 folders" in text and "  /bird-releases/ONE/a longer folder name/ entries=2 " in text, text
    assert int(re.search(r"/ONE/ entries=\d+ clusters=(\d+)", text)[1]) > 2, text
    assert all(re.search(rf"^{way} +ms median", text, re.M) for way in ("now", "levels", "ahead")), text
    assert image.read_bytes() == sealed, "the count wrote to the card"
    run("mmd", "-i", image, "::later")
    assert "NOT the one of these bytes" in count()
    (tmp/"other").write_bytes(bytes(1 << 20))
    done = subprocess.run([sys.executable, "-B", ROOT/"tools/system/check-bird-reads.py", tmp/"other"], capture_output=True, text=True)
    assert done.returncode and "not a BIRD" in done.stderr
source = (ROOT/"tools/system/check-bird-reads.py").read_text()
assert source.count("os.open(") == 1 and "os.O_RDONLY | os.O_CLOEXEC" in source and "write" not in re.sub(r'""".*?"""', "", source, flags=re.S)
print("ok - the count reads what the check reads, and writes nothing")
