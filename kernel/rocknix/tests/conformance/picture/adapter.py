"""Build and operate the standalone Picture app via its file-backed panel."""
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app


def build(tree, work):
    cc = shutil.which("gcc") or shutil.which("clang")
    exe = work / "picture-ui"
    kit = tree / "apps/kit"
    subprocess.run([cc, "-std=gnu11", "-O2", "-DKIT_PICTURE_LIST",
                    tree / "apps/picture/picture.c", kit / "bird-kit.c",
                    kit / "qrcodegen.c", "-lm", "-ldl", "-o", exe],
                   check=True, timeout=120)
    return exe


def until(predicate, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        answer = predicate()
        if answer:
            return answer
        time.sleep(.02)
    raise AssertionError("Picture did not reach expected external observation")


class PictureUI:
    def __init__(self, exe, home):
        self.home = home
        env = {"HOME": str(home), "KIT_LANGUAGE": "en", "KIT_WORDS": str(home),
               "KIT_LAYOUT": str(home / "layout"),
               "KIT_LAYOUT_STYLE": str(home / "layout-style"),
               "KIT_LOOK": str(home / "kit-look"), "KIT_VOLUME": str(home / "volume"),
               "KIT_CONTROLS": str(home / "controls"), "KIT_DIM_AFTER": "300000",
               "BIRD_ROMS": str(home / "roms"), "BIRD_CONFIG": str(home / "system.cfg"),
               "BIRD_CONFIG_USUAL": str(home / "usual.cfg"),
               "BIRD_LOOK": str(home / "picture-look")}
        self.app = try_app.App([exe], env=env)
        self.frame()

    def frame(self):
        last = None

        def stable():
            nonlocal last
            assert self.app.process.poll() is None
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
        self.app.end(0)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        if self.app.process.poll() is None:
            self.app.end(0)
