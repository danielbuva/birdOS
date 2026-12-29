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
                    SYSTEM / "check-dos-save.cpp", "-Wl," + ",".join(f"--wrap={n}" for n in ("write", "fsync", "rename", "ftruncate", "unlink", "open", "pread")),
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
    total = taken = 0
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
            for n in range(1, int(r.stderr.split()[0]) + 1):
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
        # Room is held back for saves: the save takes it, whenever the card gets full. Tidying up doesn't.
        room, kept = tmp / "held", 0
        os.environ["HELD"] = str(room)
        for n in range(1, int(r.stderr.split()[0]) + 1):
            shutil.rmtree(folder)
            shutil.copytree(before, folder)
            room.touch()
            assert not run(new, "full", n).returncode and held(folder / "Game.pure.zip") == want(new), (name, n)
            kept += room.exists()
            taken += not room.exists()
        assert kept > 3 if name == "tidy" else kept < 6, (name, kept)
        del os.environ["HELD"]
    # A cut left the note and new bytes behind the old end, and now a file can't be opened or read. The game may have
    # started without its saves then. What the card holds has to come back once it can be read again.
    old, new, other = big, {**big, "SAVE1.DAT": (990, 6), "NEW": (7000, 7)}, {"SAVE1.DAT": (900, 11)}
    for cut in range(1, 40):
        shutil.rmtree(folder)
        folder.mkdir()
        run(old)
        run(new, "kill", cut)
        if (folder / "Game.pure.zip").stat().st_size > 30000:
            break
    assert list(folder.glob(".bird-save-*.end"))
    shutil.rmtree(before, ignore_errors=True)
    shutil.copytree(folder, before)
    blind = refused = 0
    for how in ("read", "lost"):
        for n in range(1, 60):
            shutil.rmtree(folder)
            shutil.copytree(before, folder)
            r = run(other, how, n)
            _, looks, opened = map(int, r.stderr.split())
            subprocess.run([program, folder / "Game.pure.zip", "open", "0"], check=True)
            kept = [held(p) for p in folder.iterdir() if p.stat().st_size and not p.name.startswith(".")]
            assert want(old) in kept or (not r.returncode or n > opened) and kept == [want(other)], (how, n, [p.name for p in folder.iterdir()])
            refused += r.returncode == 3
            blind += 1
            if n >= looks:
                break
    assert refused > 5
    # One call that failed, whichever it was, doesn't stop the next save of the same session.
    os.environ["AGAIN"] = "1"
    for n in range(1, 60):
        shutil.rmtree(folder)
        folder.mkdir()
        run(old)
        r = run(new, "fail", n)
        assert not r.returncode and held(folder / "Game.pure.zip") == want(new), (n, r)
        assert [p.name for p in folder.iterdir()] == ["Game.pure.zip"], n
        if n >= int(r.stderr.split()[0]):
            break
    del os.environ["AGAIN"]
    # What an older build left without a table is kept beside.
    shutil.rmtree(folder)
    folder.mkdir()
    (folder / "Game.pure.zip").write_bytes(b"PK\3\4 half")
    assert not run(small).returncode and held(folder / "Game.pure.zip") == want(small)
    assert (folder / "Game.pure.zip.bird-1").read_bytes() == b"PK\3\4 half"
    # Only the game's own read failed. Another file was then changed.
    # Count the files, since directories can come from the paths too.
    for seen, error in ((2, False), (1, False), (2, True), (0, True)):
        shutil.rmtree(folder)
        folder.mkdir()
        archive = folder / "Game.pure.zip"
        assert not run(small).returncode
        original = archive.read_bytes()
        files = {"SAVE1.DAT": (880, 9)}
        os.environ["DOS_SEEN"] = str(seen)
        if error:
            os.environ["DOS_READ_FAILED"] = "1"
        try:
            assert not run(files).returncode and held(archive) == want(files)
            aside = folder / "Game.pure.zip.bird-1"
            if seen == 2 and not error:
                assert not aside.exists()
            else:
                assert aside.read_bytes() == original
                for n in range(1, 9):
                    for child in folder.iterdir():
                        child.unlink()
                    archive.write_bytes(original)
                    os.environ["AGAIN"] = "1"
                    assert not run(files, "fail", n).returncode
                    assert held(archive) == want(files) and aside.read_bytes() == original
        finally:
            for var in ("DOS_SEEN", "DOS_READ_FAILED", "AGAIN"):
                os.environ.pop(var, None)
    # A missing local header in a large archive or little room on the card.
    # Once the game restarts, the new table looks healthy. Making room or
    # tidying that archive must still keep every byte of the old one.
    for payload in (4000, 32000):
        shutil.rmtree(folder)
        folder.mkdir()
        archive = folder / "Game.pure.zip"
        assert not run({"LEVEL": (payload, 21), **small}).returncode
        damaged = b"!" + archive.read_bytes()[1:]
        archive.write_bytes(damaged)
        if payload == 4000:
            os.environ["NO_ROOM"] = "1"
        assert not run(small).returncode
        os.environ.pop("NO_ROOM", None)
        assert held(archive) == want(small)
        assert archive.read_bytes().startswith(damaged)
        for turn in range(16):
            was = archive.read_bytes()
            files = {"GAMES/": (0, 0), "GAMES/A": (0, 0), "SAVE1.DAT": (8000, turn)}
            written = run(files)
            assert not written.returncode and held(archive) == want(files)
            assert any(f.read_bytes().startswith(damaged) for f in folder.iterdir()), (payload, turn)
            if payload == 4000:
                if turn > 1:
                    break
            elif archive.stat().st_size < len(was):
                # Interrupt the rewrite which would otherwise discard the prefix.
                assert archive.read_bytes().startswith(damaged)
                old = want({**files, "SAVE1.DAT": (8000, turn - 1)})
                for how in ("kill", "fail", "full"):
                    for n in range(1, int(written.stderr.split()[0]) + 1):
                        shutil.rmtree(folder)
                        folder.mkdir()
                        archive.write_bytes(was)
                        run(files, how, n)
                        assert not run({}, "open").returncode
                        assert archive.read_bytes().startswith(damaged), (how, n)
                        assert held(archive) in (old, want(files)), (how, n)
                        total += 1
                break
        else:
            raise AssertionError("the damaged archive was never compacted")
print(f"PASS: {total} interrupted DOS saves, each old or new and whole, {blind} with a file that can't be read, "
      f"{taken} on a full card with the room that is held")
