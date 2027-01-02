"""The actual Free Games entry, packed fictional catalog and panel transport."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app

PLACEHOLDER = b"Fictional on-card marker, not a game.\n"


def build(tree, work, meaning):
    cc = shutil.which("gcc") or shutil.which("clang")
    catalog = work / "original-catalog.tsv"
    rows = [(system["id"], game["file"], str(len(PLACEHOLDER)),
             hashlib.sha256(PLACEHOLDER).hexdigest(), game["license"],
             game["title"], game["author"], "https://example.invalid/fixture", "-")
            for system in meaning["systems"] for game in system["games"]]
    catalog.write_text("".join("\t".join(row) + "\n" for row in rows), encoding="utf-8")
    with (work / "games-catalog.h").open("w") as header:
        subprocess.run([sys.executable, "-B", tree / "apps/games/pack.py", catalog],
                       stdout=header, check=True)
    exe = work / "games"
    kit = tree / "apps/kit"
    subprocess.run([cc, "-std=gnu11", "-O2", "-I", work, "-I", kit, "-I", tree / "launcher",
                    tree / "apps/games/games.c", kit / "bird-kit.c", kit / "qrcodegen.c",
                    "-o", exe], check=True, timeout=120)
    return exe


def until(predicate, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.02)
    raise AssertionError("Free Games UI did not reach expected observation")


class GamesUI:
    def __init__(self, exe, home, card):
        # The browsing route requires no external helper. Give it an empty
        # PATH as a separate guard; no Wi-Fi or downloader can be started.
        bin_dir = home / "empty-path"
        bin_dir.mkdir(exist_ok=True)
        assert not list(bin_dir.iterdir())
        env = {"HOME": str(home), "TZ": "UTC", "LC_ALL": "C",
               "PATH": str(bin_dir), "BIRD_ROMS": str(card),
               "BIRD_CHANGED": str(home / "notifier"),
               "KIT_LANGUAGE": "en", "KIT_WORDS": str(home),
               "KIT_CONTROLS": str(home / "controls"), "KIT_LAYOUT": str(home / "layout"),
               "KIT_LAYOUT_STYLE": str(home / "layout-style"), "KIT_LOOK": str(home / "look"),
               "KIT_VOLUME": str(home / "volume"), "KIT_DIM_AFTER": "300000"}
        self.app = try_app.App([exe], env=env)
        self.frame()

    def frame(self):
        last = None

        def stable():
            nonlocal last
            assert self.app.process.poll() is None, self.app.process.returncode
            frame = self.app.pixels()
            if frame == last and any(frame):
                return frame
            last = frame
        return until(stable)

    def press(self, button):
        self.app.send(1, try_app.KEYS[button], 1)
        self.app.send(1, try_app.KEYS[button], 0)

    def changed(self, button):
        before = self.frame()
        self.press(button)
        until(lambda: self.app.pixels() != before)
        return self.frame()

    def close(self):
        self.press("b")
        assert self.app.process.wait(timeout=5) == 0
        assert self.app.end(0) == 0

    def __enter__(self):
        return self

    def __exit__(self, *error):
        if self.app.process.poll() is None:
            self.app.end(0)
