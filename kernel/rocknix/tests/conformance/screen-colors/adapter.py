"""Standalone Screen Colors using only the documented regular-file test path."""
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
    exe = work / "screen-ui"
    kit = tree / "apps/kit"
    subprocess.run([cc, "-std=gnu11", "-O2", tree / "apps/screen/screen.c",
                    kit / "bird-kit.c", kit / "qrcodegen.c",
                    "-lm", "-ldl", "-o", exe], check=True, timeout=120)
    return exe


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = check()
        if result:
            return result
        time.sleep(.02)
    raise AssertionError("Screen Colors did not reach expected observation")


class ScreenUI:
    def __init__(self, exe, home):
        # A newly created plain 4096-byte file is the app's documented test
        # input; no live device node or apply service is involved.
        substitute = home / "fictional-screen"
        substitute.write_bytes(bytes(4096))
        assert substitute.is_file() and not substitute.is_symlink()
        env = {"HOME": str(home), "KIT_LANGUAGE": "en", "KIT_WORDS": str(home),
               "KIT_LAYOUT": str(home / "layout"),
               "KIT_LAYOUT_STYLE": str(home / "layout-style"),
               "KIT_LOOK": str(home / "kit-look"), "KIT_VOLUME": str(home / "volume"),
               "KIT_CONTROLS": str(home / "controls"), "KIT_DIM_AFTER": "300000",
               "BIRD_SCREEN_REGS": str(substitute)}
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
        previous = self.frame()
        self.press(button)
        until(lambda: self.app.pixels() != previous)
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
