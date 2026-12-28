#!/usr/bin/env python3
"""Where a build's files lie on the card. START reads the chains of its kernel and of the start archive with one command,
if nothing long lies between them (kernel/bird-boot/files.c, files_ahead)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "kernel/rocknix/provision")]
import offline  # noqa: E402

ARCHIVE, RELEASE = "bird-initramfs.cpio.gz", "bird-releases/v1"
ONE = [".complete", "KERNEL", "NAME", "START", ARCHIVE, "dtb.img", "extlinux/extlinux.conf"]
assert offline.laid(ONE) == ["KERNEL", "NAME", "START", ARCHIVE, "dtb.img", "extlinux/extlinux.conf", ".complete"]
assert offline.laid([*ONE, "FAST"]) == ["KERNEL", "FAST", "NAME", "START", ARCHIVE, "dtb.img", "extlinux/extlinux.conf", ".complete"]
assert offline.laid({name: 0 for name in ("KERNEL", "START")}) == ["KERNEL", "START"], "an update may change only some files"
print("ok - the whole kernel goes onto the card before what a fast start reads")

try:
    import image
except ModuleNotFoundError as error:
    image = None
    print(f"skip - a new card's files: {error.name} missing")
if image and not (shutil.which("mshowfat") and shutil.which("mformat")):
    image = None
    print("skip - a new card's files: mtools missing")
if image:
    source = (ROOT / "kernel/bird-boot/files.c").read_text()
    near, keep = (int(re.search(rf"^#define {name}\s+(\d+)", source, re.M)[1]) for name in ("NEAR", "KEEP"))
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        folder = work / "boot" / RELEASE
        for file, size in (("KERNEL", 4362219), ("FAST", 459947), ("START", 79816), (ARCHIVE, 4340426), ("dtb.img", 49625),
                           (".complete", 0), ("extlinux/extlinux.conf", 700)):
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            (folder / file).write_bytes(os.urandom(size))
        (work / "boot/a b").write_bytes(b"a name with a space")
        script = "mformat -i boot.img -C -T 131072 -F -c 2 -v BIRD ::\n" + image.boot_copies(work / "boot") + "\nmkdir verify\nmcopy -i boot.img -s '::*' verify/\ndiff -r boot verify\n"
        subprocess.run(["sh", "-ec", script], cwd=work, check=True, env={**os.environ, "MTOOLS_SKIP_CHECK": "1"})

        def chain(file):
            """The first and the last piece of the allocation table that START reads for this file."""
            said = subprocess.run(["mshowfat", "-i", work / "boot.img", f"::{RELEASE}/{file}"], capture_output=True, text=True, check=True).stdout
            (first, last), = re.findall(r"<(\d+)-(\d+)>", said)
            return int(first) // 128 // keep, int(last) // 128 // keep

        fast, archive, whole = chain("FAST"), chain(ARCHIVE), chain("KERNEL")
        assert fast[1] <= archive[0] <= fast[1] + near and whole[1] <= fast[0], (fast, archive, whole)
        assert fast[1] <= archive[0] <= archive[1] <= chain("dtb.img")[0] <= archive[1] + 1
    print("ok - on a new card one command brings the chains of FAST and the start archive")
