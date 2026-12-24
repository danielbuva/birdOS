#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The early reader of the settings (tools/system/early-warm.c) asks for the files that bird-ready
compares, for no other, whatever is missing, and it's off."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("cc")
if not CC:
    print("SKIP: no C compiler")
    sys.exit(77)

ready = (ROOT / "tools/system/bird-ready.c").read_text()
names = {n: v for n, v in re.findall(r'^#define (\w+) ((?:\w+ )?"[^"]*")', ready, re.M)}


def full(text):
    """A path of bird-ready.c as the compiler sees it."""
    out = "".join(names[w] if w in names else w for w in re.findall(r'"[^"]*"|\w+', text))
    while not re.fullmatch(r'(?:"[^"]*")*', out := re.sub(r"\b[A-Z]+\b", lambda m: names[m[0]], out).replace(" ", "")):
        pass
    return out.replace('"', "")


def table(name, first=True):
    body = re.search(rf"\b{name}\[\] = \{{\n(.*?)\}};", ready, re.S)[1]
    found = re.findall(r'^    \{ (\w+ "[^"]*"|"[^"]*"),', body, re.M) if first else \
        re.findall(r'(\w+ "[^"]*"|"[^"]*")(?:,|\s*$)', body.rstrip())
    return [full(x) for x in found]


reads = [full('SETTINGS')] + table("fixed") + table("copies") + [full("UNIT")]
looks = table("links") + table("looked_at", False)
assert len(reads) >= 15 and len(looks) >= 11, (reads, looks)
DATA = "/storage/bird-data/"
want = {("read", p) for p in reads} | {("look", p) for p in looks} | {("read", "/usr/bin/bird-ready")}

with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    subprocess.run([CC, "-DBIRD_HOST", "-O1", "-Wall", "-Wextra", "-Werror",
                    ROOT / "tools/system/early-warm.c", "-o", tmp / "warm"], check=True)
    storage, data, system = roots = tmp / "storage", tmp / "data", tmp / "system"

    def ask(*args):
        done = subprocess.run([tmp / "warm", *args], capture_output=True, text=True)
        assert not done.stderr
        return done.returncode, [line.split() for line in done.stdout.splitlines()]

    def place(path):
        for start, root in ((DATA, data), ("/storage/roms/", data / "ROMS"), ("/storage/", storage), ("/", system)):
            if path.startswith(start):
                return root / path[len(start):]

    assert ask() == (1, []) == ask(*roots) == ask(storage)
    for root in roots:
        root.mkdir()
    status, lines = ask(*roots)
    assert status == 0 and not [x for x in lines if x[0] == "read"]     # nothing there: only looks
    for _, path in want:
        place(path).parent.mkdir(parents=True, exist_ok=True)
        place(path).write_text("x\n")
    status, lines = ask(*roots)
    asked = {(what, str(root / path)) for what, path, *_ in lines for root in roots if (root / path).exists()}
    assert status == 0 and len(lines) == len(asked) == len(want), (len(lines), len(asked), len(want))
    assert asked == {(what, str(place(path))) for what, path in want}, asked ^ {(w, str(place(p))) for w, p in want}
    place(reads[3]).unlink()
    place(reads[4]).unlink()
    place(reads[4]).symlink_to("nowhere")
    assert len(ask(*roots)[1]) == len(want) - 2

recipe = (ROOT / "tools/system/early.sh").read_text()
hook = (ROOT / "kernel/rocknix/stock-root/mount-storage.sh").read_text()
assert "\nearly_warm=0\n" in recipe and recipe.count("early-warm.c") == 1
call = "[ ! -x /usr/sbin/bird-warm ] || /usr/sbin/bird-warm /storage /birddata /sysroot &\n"
assert hook.count("bird-warm") == 2 and call in hook
# After /storage is open, before the folder it also reads is moved.
assert hook.index("/storage \"loop,rw,noatime\"") < hook.index(call) < hook.index("mount --move /birddata")
print(f"ok - the early reader asks for bird-ready's {len(reads)} files and {len(want) - len(reads)} more places, opt-in")
