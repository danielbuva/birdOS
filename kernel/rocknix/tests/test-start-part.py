#!/usr/bin/env python3
"""A build that carries START, the loader's part that comes with it (off, card.py)."""
import re
import runpy
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
card = runpy.run_path(str(ROOT / "tools/system/card.py"))

# start.sh has only a stand-in for U-Boot. build.sh refuses one without its words.
build = (ROOT / "kernel/bird-boot/build.sh").read_text()
stand_in = re.search(r'echo (.+) >"\$out/no-uboot"', (ROOT / "tools/system/start.sh").read_text())[1]
asked = re.findall(r'grep -aqF (\S+) "\$uboot"', build)
assert asked and all(word in stand_in for word in asked), "build.sh refuses the stand-in of start.sh"

with tempfile.TemporaryDirectory() as name:
    work, out = Path(name) / "work", Path(name) / "card"
    (work / "start").mkdir(parents=True)
    out.mkdir()
    selector = out / "extlinux.conf"
    release = "v1.2.3-test"
    plain = (ROOT / "kernel/rocknix/stock-root/extlinux.conf").read_text().replace("v0.0.0-unbuilt", release)
    # A build with a START also has to say when it runs: both are switched on together.
    assert card["START"] == (" bird.unfinished=1 " in plain)
    if " bird.unfinished=1 " not in plain:
        plain = plain.replace(f" bird_release={release} ", f" bird_release={release} bird.unfinished=1 ")
    rest = b"\1\0\0\0" + b"program" * 40
    good = b"STRT" + zlib.crc32(rest).to_bytes(4, "little") + rest

    def refused(body, text):
        (work / "start/START").write_bytes(body)
        selector.write_text(text)
        try:
            card["start_part"](work, out, selector)
        except ValueError:
            return
        raise AssertionError("taken")

    refused(good[:-1] + b"x", plain)
    refused(b"NOPE" + good[4:], plain)
    refused(good, plain.replace(" bird.unfinished=1 ", " "))
    (work / "start/START").write_bytes(good)
    selector.write_text(plain)
    card["start_part"](work, out, selector)
    assert (out / "START").read_bytes() == good
    assert selector.read_text().replace(" bird.start=1", "") == plain
    assert selector.read_text().count(" bird.start=1 ") == 1
    card["dev"]["verify_selector_for_release"](selector.read_bytes(), release)
print("PASS: a build with a START")
