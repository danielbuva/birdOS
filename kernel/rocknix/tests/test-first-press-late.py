#!/usr/bin/env python3
"""tools/cloud/check-first-press.py adds files to a build's early archive. Where the kernel is split,
its late part stays at the initrd's end, on the page where Linux looks for it."""
import gzip
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[3]
press = runpy.run_path(str(ROOT/"tools/cloud/check-first-press.py"))
split = runpy.run_path(str(ROOT/"tools/kernel-split/split.py"))


def entry(name, body):
    head = b"070701"+b"".join(b"%08x" % x for x in (1, 0o100644, 0, 0, 1, 0, len(body), 0, 0, 0, 0, len(name)+1, 0))
    data = head+name.encode()+b"\0"
    data += bytes(-len(data) % 4)+body
    return data+bytes(-len(body) % 4)


early = gzip.compress(entry("opt/bird/one", b"first")+entry("TRAILER!!!", b""))
late = split["named"](b"a kernel", b"late code"*1000)
added = entry("check/two", b"second")+entry("TRAILER!!!", b"")

# Without a late part, the added files simply follow.
assert press["apart"](early) == (early, b"")
assert press["together"](early, added) == early+bytes(-len(early) % 512)+added

whole = split["join"](early, late)
assert press["apart"](whole)[1] == late
initrd = press["together"](whole, added)
assert initrd.endswith(late) and (len(initrd)-len(late)+64) % 4096 == 0
files = press["unpack"](press["apart"](initrd)[0].rstrip(b"\0"))
assert files["opt/bird/one"] == b"first"
assert added in initrd[:-len(late)]
# The word in a file is no late part unless what it says reaches the end.
assert press["apart"](early+b"BIRDLATE"+bytes(80))[1] == b""
print("first press with a late part: PASS")

# The logs are grouped by writer rather than by launch. Both requests
# succeed, but the supervisor's happened on the return to the menu.
start = """GUEST    646 game Press played=3 from=card
LOG stock-root-supervisor.log: bird first game owner=179 began=0.29 joined uptime=0.54
LOG stock-root-supervisor.log: launch_request boot_ms=17429 kind=1 result=ready
LOG initramfs-launcher.log: launch_request boot_ms=125 kind=1 result=ready
"""
assert press["early_game"](start, True).startswith("asked for at 125,")
assert press["early_game"](start + "early-press code=305 at_us=217623\n", None).startswith("A at 218,")
for wrong in (start.replace("initramfs-launcher", "lost"), start.replace("125", "315"), start.replace("125", "800")):
    try:
        press["early_game"](wrong, True)
        raise RuntimeError("accepted a missing or too late first action")
    except AssertionError:
        pass
print("first press from the original menu: PASS")
