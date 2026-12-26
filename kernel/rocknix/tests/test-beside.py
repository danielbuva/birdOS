#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Saves of ScummVM and EasyRPG (tools/system/bird-beside.h): killed, on a full card or with
one failed call at every change to the card, a slot holds the older save or the new one, whole."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

SYSTEM = pathlib.Path(__file__).resolve().parents[3] / "tools" / "system"
if sys.platform != "linux" or not shutil.which("g++"):
    print("SKIP: Linux and g++ needed")
    sys.exit(77)


def content(size, seed):
    return bytes((seed * 31 + n * 7 + n // 251) & 255 for n in range(size))


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    program, folder = tmp / "check", tmp / "saves"
    subprocess.run(["g++", "-std=gnu++11", "-Wall", "-Wextra", "-O1", "-I", SYSTEM, SYSTEM / "check-beside.cpp",
                    "-Wl,--wrap=write,--wrap=fsync,--wrap=rename,--wrap=unlink", "-lpthread", "-o", program], check=True)

    def run(*args):
        r = subprocess.run([program, folder, *map(str, args)], capture_output=True, text=True, timeout=60)
        assert r.returncode in (0, 3, 9), (args, r)
        return r

    total = 0
    save = folder / "Game.sav"
    for old in (None, (30000, 1)):
        for how in ("kill", "full", "fail"):
            n = steps = 0
            while n <= steps:
                shutil.rmtree(folder, ignore_errors=True)
                folder.mkdir()
                if old:
                    save.write_bytes(content(*old))
                r = run(how, n, 20000, 2)
                steps = steps or int(r.stderr)
                now = save.read_bytes() if save.exists() else None
                new = now == content(20000, 2)
                assert new or now == (content(*old) if old else None), (old, how, n)
                assert new or r.returncode, (old, how, n)      # the player is told
                assert n or new
                # What is left takes no room for ever: the next save of this slot uses the same name.
                for seed in (3, 4):
                    assert not run("kill", 0, 25000, seed).returncode
                    assert save.read_bytes() == content(25000, seed)
                assert sum(p.stat().st_size > 0 for p in folder.iterdir()) == 1, (old, how, n)
                n += 1
                total += 1
    shutil.rmtree(folder)
    folder.mkdir()
    r = subprocess.run([program, folder, "order"], timeout=60)
    assert not r.returncode, r
    for slot in range(4):
        assert (folder / f"{slot}.sav").read_bytes() == content(5000, 10 * slot + 2), slot
print(f"PASS: {total} interrupted saves, each old or new and whole, and the newest wins")
