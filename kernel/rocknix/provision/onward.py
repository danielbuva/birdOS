#!/usr/bin/env python3
"""What early-onward.c has to know of one release: onward.py RELEASE POST_FLASH MOUNT_STORAGE [...] prints it, with a line for each layout.

The program knows the texts on a card by their digests and does what they say, so a card with another text goes the script's way.
Whoever changes post-flash.sh or mount-storage.sh looks at the program too: test-early-onward.py has the digests of both.
"""
import hashlib
from pathlib import Path
import re
import stat
import sys

NAME = "bird-onward.card"


def check_second(entries):
    """Check the two files early.sh owes this /init before changing the first archive."""
    for path in ("usr/sbin/bird-onward", "bird-hand-rest.sh"):
        files = entries.get(path, ())
        if len(files) != 1:
            raise ValueError(f"expected one {path} in the second archive")
        mode, links, contents = files[0]
        if not (stat.S_ISREG(mode) and mode & 0o100 and links == 1 and contents):
            raise ValueError(f"{path} must be an executable file in the second archive")
        if path == "usr/sbin/bird-onward":
            if not contents.startswith(b"\x7fELF") or b"/bird-onward.card" not in contents or b"linux/modules.builtin" not in contents:
                raise ValueError("expected bird-onward with the source release check")
        elif contents != (Path(__file__).resolve().parents[1]/"stock-root"/path).read_bytes():
            raise ValueError("the second archive has another hand-over script")


def layout(hook, mount):
    """One layout: the data partition and the file for /storage are read from the texts."""
    text = hook.decode()
    device, = set(re.findall(r"(?m)^\t\tBIRD_DATA_DEVICE=(/dev/mmcblk0p\d)$", text))
    file, = set(re.findall(r"(?m)^\t\tBIRD_STORAGE_REL=([\w./-]+)$", text))
    opened, = set(re.findall(r"(?m)^STORAGE_IMAGE=/birddata/([\w./-]+)$", mount.decode()))
    if file != opened:
        raise ValueError(f"post-flash.sh and mount-storage.sh name two files: {file}, {opened}")
    return "\t".join((f"{len(hook)} {hashlib.sha256(hook).hexdigest()}", hashlib.sha256(mount).hexdigest(), device, file))


def facts(release, *layouts):
    if not re.fullmatch(r"[\w.+-]{1,64}", release) or not 0 < len(layouts) < 9:
        raise ValueError("the program has room for a release's name and eight layouts")
    return "".join(line+"\n" for line in (release, *layouts))


if __name__ == "__main__":
    files = [Path(x).read_bytes() for x in sys.argv[2:]]
    print(facts(sys.argv[1], *(layout(*files[i:i + 2]) for i in range(0, len(files), 2))), end="")
