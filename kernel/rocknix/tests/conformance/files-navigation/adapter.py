"""External Files program, button and file-backed panel transport only."""
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app


def build(tree, work, card):
    cc = shutil.which("gcc") or shutil.which("clang")
    exe = work / "files-ui"
    kit = tree / "apps/kit"
    subprocess.run([cc, "-std=gnu17", "-O2", f'-DFILES_ROOT="{card}"',
                    "-I", tree / "tools/phone", "-I", kit,
                    tree / "apps/files/files.c", kit / "bird-kit.c",
                    kit / "qrcodegen.c", "-lm", "-ldl", "-o", exe],
                   check=True, timeout=120)
    return exe


def until(predicate, seconds=5):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(.02)
    raise AssertionError("Files UI did not reach expected observation")


class FilesUI:
    def __init__(self, exe, home, start=None):
        env = {"HOME": str(home), "TZ": "UTC", "LC_ALL": "C",
               "KIT_LANGUAGE": "en", "KIT_WORDS": str(home),
               "KIT_CONTROLS": str(home / "controls"),
               "KIT_LAYOUT": str(home / "layout"),
               "KIT_LAYOUT_STYLE": str(home / "layout-style"),
               "KIT_LOOK": str(home / "look"),
               "KIT_VOLUME": str(home / "volume"),
               "KIT_DIM_AFTER": "300000"}
        self.app = try_app.App([exe] + ([start] if start else []), env=env)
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
