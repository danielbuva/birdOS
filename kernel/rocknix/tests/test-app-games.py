#!/usr/bin/env python3
"""The Free Games app: what it lists, and a download that is checked before it
gets its name. Runs the real app with a file for a panel and curl on file://."""
import hashlib
import importlib.util
import os
from pathlib import Path

from host_words import words_before
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT/"apps/games"
sys.dont_write_bytecode = True
words_before("apps/games/network-test.py")
spec = importlib.util.spec_from_file_location("games_pack", APP/"pack.py")
pack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pack)

# The list itself: known systems, one file each, https, a sum and a license.
rows = [x.split("\t") for x in (APP/"catalog.tsv").read_text().splitlines() if not x.startswith("#")]
dispatch = (ROOT/"kernel/rocknix/stock-root/run-content.sh").read_text()
seen = set()
for system, name, size, sha, license_, title, author, url, member in rows:
    assert f"/storage/roms/{system}/*)" in dispatch, system
    assert "/" not in name and not name.startswith(".") and (system, name.lower()) not in seen, name
    assert int(size) > 0 and len(sha) == 64 and license_ and title and author, name
    assert url.startswith("https://") and " " not in url, url
    seen.add((system, name.lower()))
assert rows == sorted(rows, key=lambda r: r[0]), "systems must be together"

# Rebuild the rows from the exact bytes and offsets that go into the program.
shelves, entries, words = pack.pack((APP/"catalog.tsv").read_bytes())
rebuilt = []
for system, first, count in shelves:
    assert first == len(rebuilt)
    for offsets in entries[first:first + count]:
        rebuilt.append([system.decode(), *(words[o:words.index(0, o)].decode() for o in offsets)])
assert rebuilt == rows
one = b"GB\tExample.gb\t5\tchecksum\tMIT\tTitle\t-\turl\t-\n"
bad = [b"", b"GB\tExample\n", one.replace(b"Example", b"../Example"),
       one.replace(b"GB", b".hidden"), one.replace(b"Example.gb", b""), one.replace(b"GB", b"a/b")]
assert pack.pack(b"".join(bad) + one) == pack.pack(one)
for data in (b"".join(bad), b"\0" + one, one * 1001, b" " * (1 << 19)):
    try:
        pack.pack(data)
    except ValueError:
        continue
    raise AssertionError("the package accepted a missing or invalid list")

if sys.platform != "linux" or not shutil.which("cc") or not shutil.which("curl"):
    print("PASS the list of free games\nskip - running the app needs Linux, a C compiler and curl")
    raise SystemExit

spec = importlib.util.spec_from_file_location("try_app", ROOT/"apps/kit/try_app.py")
kit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kit)
with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)

    def build(text):
        catalog = temp/"catalog.tsv"
        catalog.write_text(text)
        with (temp/"games-catalog.h").open("w") as header:
            subprocess.run([sys.executable, "-B", APP/"pack.py", catalog], stdout=header, check=True)
        catalog.unlink()
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", temp,
                        "-I", ROOT/"apps/kit", "-I", ROOT/"launcher", "-o", temp/"games",
                        APP/"games.c", ROOT/"apps/kit/bird-kit.c", ROOT/"apps/kit/qrcodegen.c"], check=True)

    (temp/"good.gb").write_bytes(b"a game" * 100)
    (temp/"bad.gb").write_bytes(b"not what was listed")
    good = hashlib.sha256((temp/"good.gb").read_bytes()).hexdigest()
    line = lambda name, file: "\t".join(("GB", name, "600", good, "MIT", name[:-3], "someone",
                                         (temp/file).as_uri(), "-"))
    other = line("Other.gb", "bad.gb").replace("\tsomeone\t", "\t-\t")
    build("\n".join((line("Good.gb", "good.gb"), other, line("../Out.gb", "good.gb"),
                     line("Next.gbc", "good.gb").replace("GB\t", "GBC\t"))) + "\n")
    roms, changed = temp/"ROMS", temp/"changed"
    app = kit.App([temp/"games"], cwd=temp, env={
        "BIRD_ROMS": str(roms), "BIRD_CHANGED": str(changed), "BIRD_GAMES_ONLINE": "1"})

    def wait(done):
        for _ in range(200):
            if done():
                return
            time.sleep(0.05)
        raise AssertionError("the app did not get there")

    def round_trip(credit_changes):
        first = app.pixels()
        # Only the list and its credit may change. A whole screen redraw
        # would also erase this mark in the test panel's upper left corner.
        with app.panel.open("r+b") as panel:
            panel.write(b"mark")
        app.press("down", settle=0.15)
        second = app.pixels()
        assert second[:4] == b"mark" and first[4:] != second[4:]
        status = slice(400 * kit.W * 4, 426 * kit.W * 4)
        assert (first[status] != second[status]) == credit_changes
        app.press("up", settle=0.15)
        assert app.pixels() == b"mark" + first[4:]
        return first

    wait(lambda: any(app.pixels()))
    time.sleep(0.05)
    round_trip(False)
    app.press("a", settle=0.3)
    first = round_trip(True)
    app.press("x", settle=0.15)
    app.press("b", settle=0.15)
    assert app.pixels() == first
    app.press("a", settle=0.3)
    wait(lambda: (roms/"GB/Good.gb").exists())
    assert (roms/"GB/Good.gb").read_bytes() == (temp/"good.gb").read_bytes() and changed.exists()
    app.press("down", settle=0.3)
    app.press("a", settle=1.0)
    # Switching systems must not carry the first row's ON CARD mark across.
    for button in ("b", "down", "a", "a"):
        app.press(button, settle=0.3)
    wait(lambda: (roms/"GBC/Next.gbc").exists())
    for button in ("b", "b"):
        app.press(button, settle=0.3)
    assert app.end() == 0
    assert sorted(p.name for p in roms.rglob("*") if p.is_file()) == ["Good.gb", "Next.gbc"]
    assert not (temp/"Out.gb").exists()

    app = kit.App([temp/"games"], cwd=temp, env={"BIRD_ROMS": ""})
    wait(lambda: any(app.pixels()))
    app.press("b")
    assert app.end() == 1

    # A full card says so, not that the download failed. Needs a mount.
    full = temp/"full"
    full.mkdir()
    if subprocess.run(["mount", "-t", "tmpfs", "-o", "size=4k", "none", full],
                      capture_output=True).returncode == 0:
        try:
            (temp/"big.gb").write_bytes(b"x" * 100000)
            shots = []
            for name, folder, url in (("full", full, (temp/"big.gb").as_uri()),
                                      ("failed", temp/"other", (temp/"gone.gb").as_uri())):
                build("\t".join(("GB", "Big.gb", "100000",
                    hashlib.sha256((temp/"big.gb").read_bytes()).hexdigest(), "MIT", "Big",
                    "someone", url, "-")) + "\n")
                app = kit.App([temp/"games"], cwd=temp, env={
                    "BIRD_ROMS": str(folder), "BIRD_CHANGED": str(changed),
                    "BIRD_GAMES_ONLINE": "1"})
                for button in ("a", "a"):
                    app.press(button, settle=0.5)
                assert not list((folder/"GB").iterdir())
                app.shot(temp/(name + ".png"))
                shots.append((temp/(name + ".png")).read_bytes())
                for button in ("b", "b"):
                    app.press(button, settle=0.3)
                assert app.end() == 0
            # A full card does not get the words for any other failed download.
            assert shots[0] != shots[1]
        finally:
            subprocess.run(["umount", full], check=True)
print("PASS free games: the list, a checked download, and a wrong file is not kept")
