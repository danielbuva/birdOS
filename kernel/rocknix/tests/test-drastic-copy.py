#!/usr/bin/env python3
"""The person's own DraStic (bird-drastic.h): which copies start, what the screen
says of the others, and that no build or image may hold one (check-no-drastic.py)."""
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
ID = bytes.fromhex("7a5e0e5fc6e52e6e8f5499c3d4d667ef51db0748")
FILES = {"drastic": 1581200, "system/drastic_bios_arm7.bin": 16384, "system/drastic_bios_arm9.bin": 4096,
         "drastic_logo_0.raw": 120000, "drastic_logo_1.raw": 120000, "game_database.xml": 9}

PROGRAM = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#define DATA "@DATA@"
#define PART_SCREEN "@SCREEN@"
#include "bird-drastic.h"
int main(void) { return !drastic_needed(); }
"""


def program(data):
    """data as a program: its build ID, and a section table that ends it."""
    data = data[:620] + ID + data[640:]
    return data[:40] + struct.pack("<Q", len(data) - 64) + data[48:58] + struct.pack("<HH", 64, 1) + data[62:]


def main(root):
    screen, said, card = root / "screen", root / "said", root / "data"
    screen.write_text(f'#!/bin/sh\nprintf "%s|" "$@" >{said}\n')
    screen.chmod(0o755)
    (root / "t.c").write_text(PROGRAM.replace("@DATA@", str(card)).replace("@SCREEN@", str(screen)))
    subprocess.run(["clang", "-Wall", "-Wextra", "-Werror", "-I", SYSTEM, root / "t.c", "-o", root / "t"], check=True)

    def fill(size=1581200, **other):
        shutil.rmtree(card, ignore_errors=True)
        own = card / "DraStic"
        (own / "system").mkdir(parents=True)
        for name, length in FILES.items():
            (own / name).write_bytes(bytes(length))
        (own / "drastic").write_bytes(program(bytes(size)))
        return own

    def ask(title=None):
        said.unlink(missing_ok=True)
        ok = not subprocess.run([root / "t"], capture_output=True).returncode
        assert ok == (title is None) and said.exists() != ok, (ok, title)
        if title:
            words = said.read_text().split("|")
            assert words[:2] == ["--notice", title], words
            # The notice screen has one line for each, 52 letters wide.
            assert all(len(line) <= 50 for line in words[2].split("\n")), words[2]
            assert "BIRD" not in words[2] and "HTTP" not in words[2].upper()

    card.mkdir()
    ask("DS NEEDS DRASTIC")
    fill()
    ask()
    fill(1411544)                                       # as our builds stripped it
    ask()
    for name in FILES:
        (fill() / name).unlink()
        ask("DRASTIC IS NOT COMPLETE")
    (fill() / "system/drastic_bios_arm9.bin").write_bytes(b"short")
    ask("DRASTIC IS NOT COMPLETE")
    own = fill()                                        # cut off
    os.truncate(own / "drastic", 1000000)
    ask("DRASTIC IS NOT COMPLETE")
    (fill() / "drastic").write_bytes(bytes(1581200))    # the right size, another program
    ask("THIS DRASTIC ISN'T SUPPORTED")

    # The build and image check.
    found = runpy.run_path(str(SYSTEM / "check-no-drastic.py"))["found"]
    elf = b"\x7fELF" + bytes(600)
    for path, head in (("usr/config/drastic/drastic", elf), ("usr/bin/ds", program(elf + bytes(100))),
                       ("a/drastic_logo_0.raw", b""), ("x/system/drastic_bios_arm7.bin", b""),
                       ("usr/config/drastic/game_database.xml", b""), ("DraStic/usrcheat.dat", b"")):
        assert found(path, lambda n, head=head: head[:n]), path
    for path, head in (("usr/config/drastic/config/drastic.cfg", b"a=1"), ("usr/config/drastic/drastic.gptk", b""),
                       ("usr/lib/libdrastouch.so", elf), ("usr/bin/start_drastic.sh", b"#!"),
                       ("usr/share/other/game_database.xml", b"")):
        assert not found(path, lambda n, head=head: head[:n]), path
    tree = root / "tree"
    (tree / "usr/config/drastic").mkdir(parents=True)
    check = [sys.executable, "-B", SYSTEM / "check-no-drastic.py", tree]
    os.symlink("/usr/config/drastic/drastic", tree / "usr/config/drastic/link")
    assert not subprocess.run(check, capture_output=True).returncode
    (tree / "usr/config/drastic/drastic").write_bytes(elf)
    assert subprocess.run(check, capture_output=True).returncode

    # No locked input, list or menu row brings it back.
    for name in SYSTEM.glob("*.sources"):
        assert "drastic" not in name.read_text().lower(), name


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        main(Path(d))
    print("PASS the person's DraStic and the build check")
