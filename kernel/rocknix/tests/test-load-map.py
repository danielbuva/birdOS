#!/usr/bin/env python3
"""The load map covers the recipe, and its image check finds what it should."""
import importlib.util
import os
from pathlib import Path
import runpy
import struct
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
spec = importlib.util.spec_from_file_location("load_map", SYSTEM / "load-map.py")
lm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lm)


def fails(call, text):
    try:
        call()
    except ValueError as error:
        assert text in str(error), error
    else:
        raise AssertionError(f"accepted: {text}")


# The repository: every selected package, a current document.
known = lm.rules()
packages = lm.coverage(known)
text = lm.DOC.read_text()
assert lm.document(text, lm.render(known, lm.sizes(known))) == text, "run tools/system/load-map.py"
print(f"ok - {len(known)} components cover {packages} packages and COMPONENTS.md is current")

# Paths other files name outright. The boot list was captured on a handheld.
boot = [line.split()[0] for line in (SYSTEM / "system-boot-order.txt").read_text().splitlines()
        if line and not line.startswith("#")]
assert len(boot) > 200 and not [path for path in boot if not lm.claim(path, known)]
for name in ("bird-bluetooth", "bird-bluetooth-start"):
    assert lm.claim("usr/bin/" + name, known).name == "bird-bluetooth"
for part, (_, _, _, roots) in runpy.run_path(str(SYSTEM / "alpha-parts.py"))["EVERY"].items():
    for path in roots:
        rule = lm.claim(path, known) or lm.claim(path + "/x", known)
        assert rule and rule.verdict == "part", f"{part}: {path} is not a part in load-map.tsv"
for core in (row[1] for row in lm.table(SYSTEM / "cores.lock") if len(row) > 1):
    assert lm.claim(f"usr/lib/libretro/{core}_libretro.so", known), core
print(f"ok - {len(boot)} files of a real start, every part and every core have a component")


def library(needed, machine=183, run=None):
    """A dynamic section and its strings are all the reader looks at."""
    wide = machine == 183
    strings, tags = b"\0", []
    for tag, value in [(1, name) for name in needed] + ([(29, run)] if run else []):
        tags.append((tag, len(strings)))
        strings += value.encode() + b"\0"
    entry, head, phdr = ("<qQ", 64, 56) if wide else ("<iI", 52, 32)
    base, at = 0x10000, head + 2 * phdr
    table_at = at + (len(tags) + 2) * struct.calcsize(entry)
    tags += [(5, base + table_at), (0, 0)]
    dynamic = b"".join(struct.pack(entry, *item) for item in tags)
    size = table_at + len(strings)
    ident = b"\x7fELF" + bytes([2 if wide else 1, 1, 1]) + bytes(9)
    if wide:
        header = ident + struct.pack("<HHIQQQIHHHHHH", 3, machine, 1, 0, head, 0, 0, head, phdr, 2, 0, 0, 0)
        rows = [struct.pack("<IIQQQQQQ", kind, 4, start, base + start, 0, length, length, 8)
                for kind, start, length in ((1, 0, size), (2, at, len(dynamic)))]
    else:
        header = ident + struct.pack("<HHIIIIIHHHHHH", 3, machine, 1, 0, head, 0, 0, head, phdr, 2, 0, 0, 0)
        rows = [struct.pack("<IIIIIIII", kind, start, base + start, 0, length, length, 4, 4)
                for kind, start, length in ((1, 0, size), (2, at, len(dynamic)))]
    return header + b"".join(rows) + dynamic + strings


assert lm.elf(library(["a.so", "b.so"], run="/x:/y")) == {"abi": "64", "needed": ["a.so", "b.so"], "search": ["/x", "/y"]}
assert lm.elf(library(["c.so"], machine=40)) == {"abi": "32", "needed": ["c.so"], "search": []}
assert lm.elf(b"#!/bin/sh\n") is None

with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch)
    for name, data in {
        "usr/bin/coreutils": library(["libgmp.so.10", "libc.so.6"]),
        "usr/lib/libgmp.so.10.5.0": library(["libc.so.6"]),
        "usr/lib/libc.so.6": library([]),
        "usr/lib/libsndfile.so.1": library(["libgone.so.3"]),
        "usr/lib32/libc.so.6": library([], machine=40),
        "usr/bin/box86": library(["libc.so.6"], machine=40),
        "usr/lib/pulseaudio/libpulsecommon-17.0.so": library([]),
        "usr/lib/libpulse.so.0": library(["libpulsecommon-17.0.so"]),
        "usr/bin/mystery": b"new",
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    (root / "usr/lib/libgmp.so.10").symlink_to("libgmp.so.10.5.0")
    (root / "usr/bin/mkdir").symlink_to("coreutils")
    (root / "usr/bin/enigma").symlink_to("mystery")
    (root / "opt").symlink_to("/storage/.opt")
    (root / "lib").symlink_to("usr/lib")
    os.link(root / "usr/bin/coreutils", root / "usr/bin/fgconsole")
    files, elfs, mentions, unclaimed = lm.scan(root, known)
    graph, absent = lm.edges(root, elfs)
    assert unclaimed == ["usr/bin/enigma", "usr/bin/mystery"], unclaimed
    # Hard links share one body.
    assert lm.body_bytes(files, ("usr/bin/coreutils", "usr/bin/fgconsole")) == files["usr/bin/coreutils"][1] == files["usr/bin/fgconsole"][1]
    assert graph["usr/bin/coreutils"] == {"usr/lib/libgmp.so.10.5.0", "usr/lib/libc.so.6"}
    assert graph["usr/bin/box86"] == {"usr/lib32/libc.so.6"}
    assert graph["usr/lib/libpulse.so.0"] == {"usr/lib/pulseaudio/libpulsecommon-17.0.so"}
    assert absent == {"libgone.so.3": ["usr/lib/libsndfile.so.1"]}
    found = lm.report(files, elfs, graph, absent, mentions)
    # A library marked to go says who still needs it, and a start says what it opens.
    assert found["blocked"]["GMP"] == {"usr/lib/libgmp.so.10.5.0": ["usr/bin/coreutils"]}, found["blocked"]
    assert found["opened_at_start"]["usr/bin/coreutils"][0] == 2
    assert "usr/lib/libsndfile.so.1" in found["no_loader_found"]
    assert "usr/lib/libpulse.so.0" in found["no_loader_found"]
    assert "usr/lib/pulseaudio/libpulsecommon-17.0.so" not in found["no_loader_found"]
print("ok - unclaimed files, both ABIs, missing libraries and blocked removals are found")

with tempfile.TemporaryDirectory() as scratch:
    kept = lm.RULES, lm.PACKAGES
    try:
        lm.RULES = Path(scratch) / "rules.tsv"
        lines = kept[0].read_text().splitlines()
        first = next(i for i, line in enumerate(lines) if line.startswith("bird-init\t"))
        lm.RULES.write_text("\n".join([*lines[:first], "Greedy\t-\tkeep\tx\ty\tusr/bin/*", *lines[first:]]))
        fails(lm.rules, "Greedy comes before")
        lm.RULES.write_text("## Group\nOdd\t-\tmaybe\tx\ty\tusr/bin/x\n")
        fails(lm.rules, "unknown verdict")
        lm.PACKAGES = Path(scratch) / "packages.tsv"
        lm.PACKAGES.write_text(kept[1].read_text() + "64\tnew-daemon\t1\n")
        fails(lambda: lm.coverage(known), "new-daemon")
        lm.PACKAGES.write_text(kept[1].read_text().replace("# inputs ", "# inputs 0"))
        fails(lambda: lm.coverage(known), "refresh")
    finally:
        lm.RULES, lm.PACKAGES = kept
print("ok - a greedy pattern, a new package and a changed recipe stop the check")
