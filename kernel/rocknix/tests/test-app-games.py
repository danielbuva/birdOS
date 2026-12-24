#!/usr/bin/env python3
"""The Free Games app: what it lists, and a download that is checked before it
gets its name. Runs the real app with a file for a panel and curl on file://."""
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT/"apps/games"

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

if sys.platform != "linux" or not shutil.which("cc") or not shutil.which("curl"):
    print("PASS the list of free games\nskip - running the app needs Linux, a C compiler and curl")
    raise SystemExit

spec = importlib.util.spec_from_file_location("try_app", ROOT/"apps/kit/try_app.py")
kit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kit)
with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"apps/kit",
                    "-I", ROOT/"launcher", "-o", temp/"games", APP/"games.c", ROOT/"apps/kit/bird-kit.c",
                    ROOT/"apps/kit/qrcodegen.c"], check=True)
    (temp/"good.gb").write_bytes(b"a game" * 100)
    (temp/"bad.gb").write_bytes(b"not what was listed")
    good = hashlib.sha256((temp/"good.gb").read_bytes()).hexdigest()
    line = lambda name, file: "\t".join(("GB", name, "600", good, "MIT", name[:-3], "someone",
                                         (temp/file).as_uri(), "-"))
    (temp/"catalog.tsv").write_text("\n".join((line("Good.gb", "good.gb"), line("Other.gb", "bad.gb"),
                                                line("../Out.gb", "good.gb"))) + "\n")
    roms, changed = temp/"ROMS", temp/"changed"
    app = kit.App([temp/"games"], cwd=temp, env={
        "BIRD_ROMS": str(roms), "BIRD_CHANGED": str(changed), "BIRD_GAMES_ONLINE": "1"})

    def wait(done):
        for _ in range(200):
            if done():
                return
            time.sleep(0.05)
        raise AssertionError("the app did not get there")

    for button in ("a", "a"):
        app.press(button, settle=0.3)
    wait(lambda: (roms/"GB/Good.gb").exists())
    assert (roms/"GB/Good.gb").read_bytes() == (temp/"good.gb").read_bytes() and changed.exists()
    app.press("down", settle=0.3)
    app.press("a", settle=1.0)
    for button in ("b", "b"):
        app.press(button, settle=0.3)
    assert app.end() == 0
    assert sorted(p.name for p in roms.rglob("*") if p.is_file()) == ["Good.gb"]
    assert not (temp/"Out.gb").exists()

    # A full card says so, not that the download failed. Needs a mount.
    full = temp/"full"
    full.mkdir()
    if subprocess.run(["mount", "-t", "tmpfs", "-o", "size=4k", "none", full],
                      capture_output=True).returncode == 0:
        try:
            (temp/"big.gb").write_bytes(b"x" * 100000)
            (temp/"catalog.tsv").write_text("\t".join(("GB", "Big.gb", "100000",
                hashlib.sha256((temp/"big.gb").read_bytes()).hexdigest(), "MIT", "Big", "someone",
                (temp/"big.gb").as_uri(), "-")) + "\n")
            shots = []
            for name, folder, url in (("full", full, (temp/"big.gb").as_uri()),
                                      ("failed", temp/"other", (temp/"gone.gb").as_uri())):
                (temp/"catalog.tsv").write_text("\t".join(("GB", "Big.gb", "100000",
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
