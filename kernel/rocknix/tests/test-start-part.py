#!/usr/bin/env python3
"""A build that carries START, the loader's part that comes with it (off, card.py)."""
import re
import runpy
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kernel/rocknix/provision"))
card = runpy.run_path(str(ROOT / "tools/system/card.py"))

# start.sh has only a stand-in for U-Boot. build.sh refuses one without its words.
build = (ROOT / "kernel/bird-boot/build.sh").read_text()
stand_in = re.search(r'echo (.+) >"\$out/no-uboot"', (ROOT / "tools/system/start.sh").read_text())[1]
asked = re.findall(r'grep -aqF (\S+) "\$uboot"', build)
assert asked and all(word in stand_in for word in asked), "build.sh refuses the stand-in of start.sh"
# START and KERNEL are made for one kind of halves, by one switch.
follows = "! on zstd_halves || zstd_halves=1\n"
on, = re.findall(r"^on\(\) .*\n", (ROOT / "tools/system/start.sh").read_text(), re.M)
assert (ROOT / "tools/system/start.sh").read_text().index(on) < (ROOT / "tools/system/start.sh").read_text().index(follows)
with tempfile.TemporaryDirectory() as name:
    for value in "01":
        recipe = Path(name) / "kernel.sh"
        recipe.write_text(re.sub(r"^zstd_halves=[01]$", f"zstd_halves={value}", (ROOT / "tools/system/kernel.sh").read_text(), count=1, flags=re.M))
        said = subprocess.run(["sh", "-euc", on.replace("/recipe/kernel.sh", str(recipe)) + "zstd_halves=0\n" + follows + "echo $zstd_halves"],
                              capture_output=True, text=True, check=True).stdout
        assert said == value + "\n", "kernel.sh and start.sh don't agree about the halves"
        # The host environment cannot switch just one of START and FAST.
        recipe.write_text(f"four_cores={value}\n")
        start = (ROOT / "tools/system/start.sh").read_text()
        flags = start[start.index("halves=1\n"):start.index("TWO_PARTS=1 sh ")]
        said = subprocess.check_output(["bash", "-euc", "export FOUR_CORES=1\n" + flags.replace("/recipe/kernel.sh", str(recipe))
                                        + 'echo "${FOUR_CORES:-0}"'], text=True)
        assert said == value + "\n"

with tempfile.TemporaryDirectory() as name:
    work, out = Path(name) / "work", Path(name) / "card"
    (work / "start").mkdir(parents=True)
    out.mkdir()
    selector = out / "extlinux/extlinux.conf"
    selector.parent.mkdir()
    (out / "update").mkdir()
    release = "v1.2.3-test"
    plain = (ROOT / "kernel/rocknix/stock-root/extlinux.conf").read_text().replace("v0.0.0-unbuilt", release)
    # A build with a START also has to say when it runs: both are switched on together.
    assert card["START"] == (" bird.unfinished=1 " in plain)
    if " bird.unfinished=1 " not in plain:
        plain = plain.replace(f" bird_release={release} ", f" bird_release={release} bird.unfinished=1 ")
    rest = b"\1\0\0\0" + b"program" * 40
    good = b"STRT" + zlib.crc32(rest).to_bytes(4, "little") + rest
    # One that brings the second core, and a KERNEL as pair.py packs it.
    two = b"\2" + rest[1:]
    two = b"STRT" + zlib.crc32(two).to_bytes(4, "little") + two
    halves = bytes.fromhex("5b2a4d1838000000") + b"arm64-2\0" + bytes(200)
    zstd = bytes.fromhex("28b52ffd") + bytes(200)
    # The same with zstd halves (ZSTD_HALVES in kernel/bird-boot/build.sh).
    two_zstd = two[8:] + zstd[:4]
    two_zstd = b"STRT" + zlib.crc32(two_zstd).to_bytes(4, "little") + two_zstd
    zstd_halves = halves[:64] + zstd

    def refused(body, text, kernel=zstd):
        (out / "KERNEL").write_bytes(kernel)
        (work / "start/START").write_bytes(body)
        selector.write_text(text)
        try:
            card["start_part"](work, out, selector)
        except ValueError:
            return
        raise AssertionError("taken")

    # One that start.sh made with CARD18: the word that bird-boot's says() looks for ends with a zero byte.
    fast = two[8:] + b"bird.card18=150\0"
    fast = b"STRT" + zlib.crc32(fast).to_bytes(4, "little") + fast

    # One that start.sh made with MIDDLE names what it tells Linux. It starts a kernel without that part too.
    more = two[8:] + b"bird,middle\0"
    more = b"STRT" + zlib.crc32(more).to_bytes(4, "little") + more

    # One for a build with two kernels names what it tells Linux. KERNEL is whole there, and START's own lies beside it as FAST.
    beside = two[8:] + b"bird,middle\0bird,boot-form\0"
    beside = b"STRT" + zlib.crc32(beside).to_bytes(4, "little") + beside

    refused(good[:-1] + b"x", plain)
    refused(b"NOPE" + good[4:], plain)
    refused(good, plain.replace(" bird.unfinished=1 ", " "))
    refused(good, plain, halves)
    refused(two, plain, zstd)
    refused(two, plain, zstd_halves)
    refused(two_zstd, plain, halves)
    refused(two, plain, halves[:60] + b"\0\xf0\2\0" + halves[64:])      # a middle part, and a START without MIDDLE
    for body, kernel in ((good, zstd), (two, halves), (two_zstd, zstd_halves), (fast, halves), (more, halves[:60] + b"\0\xf0\2\0" + halves[64:]),
                         (more, halves)):
        (out / "KERNEL").write_bytes(kernel)
        (work / "start/START").write_bytes(body)
        selector.write_text(plain)
        card["start_part"](work, out, selector)
        assert (out / "START").read_bytes() == body
        # The usual start file never asks for 1.8 V. The other one is written last, from it.
        assert selector.read_text().replace(" bird.start=1", "").replace(" bird.card18=off", "") == plain
        assert selector.read_text().count(" bird.card18=off ") == (body == fast)
        card["speeds"](out, selector)
        other = out / "update/fast.conf"
        assert other.exists() == (body == fast)
        if body == fast:
            assert other.read_text() == selector.read_text().replace("card18=off", "card18=150")
            other.unlink()
        assert selector.read_text().count(" bird.start=1 ") == 1
        card["dev"]["verify_selector_for_release"](selector.read_bytes(), release)
    refused(beside, plain, halves)                  # a START that looks for FAST, and none there
    (out / "FAST").write_bytes(halves)
    refused(more, plain, zstd)                      # FAST, and a START that would never read it
    (out / "FAST").write_bytes(zstd)
    refused(beside, plain, zstd)                    # that is no split kernel
    (out / "FAST").write_bytes(halves[:60] + b"\0\xf0\2\0" + halves[64:])
    (out / "KERNEL").write_bytes(zstd)
    (work / "start/START").write_bytes(beside)
    selector.write_text(plain)
    card["start_part"](work, out, selector)
    assert selector.read_text() == plain.replace(" bird.unfinished=1 ", " bird.unfinished=1 bird.start=1 ")
    # A four-core START reads only a framed FAST beside the whole kernel.
    frame = runpy.run_path(str(ROOT / "kernel/bird-boot/pair.py"))["FRAMED"]
    program = beside[8:] + frame
    four = b"STRT" + zlib.crc32(program).to_bytes(4, "little") + program
    refused(four, plain, zstd)
    framed = frame + b"\0\0\1\0\1\0\0\0" + bytes(36) + b"\0\x10\0\0"
    (out / "FAST").write_bytes(framed)
    refused(beside, plain, zstd)
    refused(four, plain, halves)
    for bad in (framed[:60], framed[:20] + bytes(4) + framed[24:], framed[:20] + b"\x81" + framed[21:]):
        (out / "FAST").write_bytes(bad)
        refused(four, plain, zstd)
    (out / "FAST").write_bytes(framed)
    card["start_part"](work, out, selector)
    assert (out / "START").read_bytes() == four
    # The same files without the word for 1.8 V: a START that knows it, in a build that doesn't ask.
    (out / "FAST").unlink()
    (out / "KERNEL").write_bytes(halves)
    (work / "start/START").write_bytes(fast)
    selector.write_text(plain)
    card["start_part"].__globals__["CARD_SPEEDS"] = 0
    card["start_part"](work, out, selector)
    assert "bird.card18" not in selector.read_text() and " bird.start=1 " in selector.read_text()
    card["speeds"](out, selector)
    assert not (out / "update/fast.conf").exists()

    # The model comes from the final tree. An earlier START and cards with
    # alternate trees keep their wordless selectors.
    trees = runpy.run_path(str(ROOT / "tools/system/small_tree.py"))
    root = trees["Node"](b"")
    root.props = [(b"compatible", b"anbernic,rg34xx-sp-panel\0panel-mipi-dpi-spi\0")]
    original = trees["write"](root, bytes(16), 0)
    root.props = [(b"compatible", b"anbernic,rg34xx-sp-v2-panel\0panel-mipi-dpi-spi\0")]
    revised = trees["write"](root, bytes(16), 0)
    knows = b"START with bird.panel=original\0"
    first = card["kernel_first"]
    before = selector.read_bytes()
    for loader, board, second in ((knows, original, 1), (knows, original, 2), (fast, original, 0), (knows, revised, 0)):
        (out/"dtb.img").write_bytes(board)
        (out/"START").write_bytes(loader)
        first.__globals__["PANEL2"] = second
        try:
            first(out, selector, release)
        except ValueError:
            assert selector.read_bytes() == before
        else:
            raise AssertionError("named the panel on an incompatible card")
    (out/"dtb.img").write_bytes(original)
    first(out, selector, release)
    assert selector.read_bytes() == before.replace(b" bird.start=1 ", b" bird.start=1 bird.panel=original ")
    card["dev"]["verify_selector_for_release"](selector.read_bytes(), release)
assert 'says("bird.card18=150")' in (ROOT / "kernel/bird-boot/boot.c").read_text()
print("PASS: a build with a START")
