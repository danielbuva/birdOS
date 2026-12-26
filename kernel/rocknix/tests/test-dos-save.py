#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A DOS game's saves (tools/system/dos-save.h): killed, on a full card or with one failed
call at every change to the card, the file holds the older saves or the new ones, whole."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

SYSTEM = pathlib.Path(__file__).resolve().parents[3] / "tools" / "system"
if sys.platform != "linux" or not shutil.which("g++"):
    print("SKIP: Linux and g++ needed")
    sys.exit(77)


def content(size, seed):
    return bytes((seed * 31 + n * 7 + n // 251) & 255 for n in range(size))


def held(path):
    """Read by somebody else's code, as another program or an older birdOS would."""
    if not path.exists():
        return None
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        return {i.filename: z.read(i) for i in z.infolist()}


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    program, folder = tmp / "check", tmp / "Game.zip"
    subprocess.run(["g++", "-std=gnu++11", "-Wall", "-Wextra", "-Wno-missing-field-initializers", "-O1", "-I", SYSTEM,
                    SYSTEM / "check-dos-save.cpp", "-Wl," + ",".join(f"--wrap={n}" for n in ("write", "fsync", "rename", "ftruncate", "unlink")),
                    "-lpthread", "-o", program], check=True)

    def run(files, how="kill", n=0):
        r = subprocess.run([program, folder / "Game.pure.zip", how, str(n), *(f"{k}={s}:{x}" for k, (s, x) in files.items())],
                           capture_output=True, text=True, timeout=60)
        assert r.returncode in (0, 3, 9), r
        return r

    def want(files):
        return {k: content(*v) for k, v in files.items()}

    small = {"SAVE1.DAT": (900, 1), "GAMES/": (0, 0), "GAMES/A": (0, 0)}
    big = {"DATA": (15000, 2), "MORE": (9000, 3), "SAVE1.DAT": (900, 1)}
    cases = {
        "first": ({}, small),
        "small": (small, {**small, "SAVE1.DAT": (950, 4), "NEW": (5000, 5)}),
        "full card": (small, {**small, "SAVE1.DAT": (950, 4), "NEW": (5000, 5)}),
        "large": (big, {**big, "SAVE1.DAT": (990, 6), "NEW": (7000, 7)}),
        "gone": (big, {"DATA": (15000, 2)}),
        "tidy": ({**big, "DATA": (15000, 9)}, {"MORE": (9000, 3), "OTHER": (12000, 8)}),
    }
    total = 0
    for name, (old, new) in cases.items():
        before = tmp / "before"
        os.environ.pop("NO_ROOM", None)
        if name == "full card":     # the new ones go behind the old end
            os.environ["NO_ROOM"] = "1"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        if old:
            assert not run(old).returncode
        if name == "tidy":      # bytes that no longer count
            for seed in (20, 21):
                assert not run({**old, "DATA": (15000, seed)}).returncode
            old = {**old, "DATA": (15000, 21)}
        shutil.rmtree(before, ignore_errors=True)
        shutil.copytree(folder, before)
        r = run(new)
        assert not r.returncode and held(folder / "Game.pure.zip") == want(new), name
        assert [p.name for p in folder.iterdir()] == ["Game.pure.zip"], name
        if name == "tidy":
            assert (folder / "Game.pure.zip").stat().st_size < 22000
        for how in ("kill", "full", "fail"):
            seen = set()
            for n in range(1, int(r.stderr) + 1):
                shutil.rmtree(folder)
                shutil.copytree(before, folder)
                result = run(new, how, n)
                # The next start opens it, then nothing has changed.
                opened = subprocess.run([program, folder / "Game.pure.zip", "open", "0"], capture_output=True, text=True)
                assert not opened.returncode, opened
                now = held(folder / "Game.pure.zip")
                assert now in ((want(old) if old else None), want(new)), (name, how, n)
                state = "new" if now == want(new) else "old"
                assert result.returncode or state == "new", (name, how, n)
                seen.add(state)
                # Nothing is left behind but an empty file, from a kill before it had its name.
                assert sum(p.stat().st_size > 0 for p in folder.iterdir()) == (now is not None), (name, how, n)
                # The whole thing again works and gives the new ones.
                assert not run(new).returncode and held(folder / "Game.pure.zip") == want(new), (name, how, n)
                total += 1
            assert seen, name
    # What an older build left without a table is kept beside.
    shutil.rmtree(folder)
    folder.mkdir()
    (folder / "Game.pure.zip").write_bytes(b"PK\3\4 half")
    assert not run(small).returncode and held(folder / "Game.pure.zip") == want(small)
    assert (folder / "Game.pure.zip.bird-1").read_bytes() == b"PK\3\4 half"
print(f"PASS: {total} interrupted DOS saves, each old or new and whole")
