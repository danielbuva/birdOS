"""Native Licenses entrypoint, panel and buttons only."""
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app


def compiler():
    return shutil.which("gcc") or shutil.which("clang")


def build(work):
    kit = ROOT / "apps/kit"
    exe = work / "licenses"
    subprocess.run([compiler(), "-std=gnu11", "-O2", "-I", kit, "-I", ROOT / "launcher",
                    ROOT / "tools/system/bird-licenses.c", kit / "bird-kit.c",
                    kit / "qrcodegen.c", "-lm", "-ldl", "-lpthread", "-o", exe],
                   check=True, timeout=120)
    return exe


class Licenses:
    def __init__(self, exe, work, folder):
        self.app = try_app.App([str(exe), str(folder)], env={
            "HOME": str(work), "KIT_WORDS": str(work), "KIT_LANGUAGE": "en",
            "KIT_LOOK": str(work / "look"), "KIT_LAYOUT": str(work / "layout"),
            "KIT_LAYOUT_STYLE": str(work / "style"), "KIT_CONTROLS": str(work / "controls"),
            "KIT_DIM_AFTER": "300000"})
        self.frame()

    def frame(self, different_from=None):
        limit = time.monotonic() + 5
        last = None
        while time.monotonic() < limit:
            assert self.app.process.poll() is None
            current = self.app.pixels()
            if current == last and any(current) and current != different_from:
                return current
            last = current
            time.sleep(.03)
        raise AssertionError("Licenses panel did not settle")

    def changed(self, button):
        previous = self.frame()
        self.app.press(button, settle=0)
        return self.frame(previous)

    def close(self):
        self.app.press("b", settle=0)
        assert self.app.process.wait(5) == 0
        self.app.end(0)
