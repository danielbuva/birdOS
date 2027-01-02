"""Today's external Clock build, launch, button and panel transport only."""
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
    if cc is None or sys.platform != "linux":
        raise RuntimeError("Linux native compiler required")
    clock, kit = tree / "apps/clock", tree / "apps/kit"
    exe = work / "clock-ui"
    subprocess.run([cc, "-std=gnu11", "-O2", "-I", kit, clock / "clock.c",
                    clock / "clock-data.c", clock / "ring.c", kit / "bird-kit.c",
                    kit / "qrcodegen.c", "-lm", "-ldl", "-o", exe],
                   check=True, timeout=120)
    return exe


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = check()
        if result:
            return result
        time.sleep(.02)
    raise AssertionError("ordinary UI did not reach expected observation")


class ClockUI:
    def __init__(self, exe, home, page):
        self.home = home
        self.page = page
        # Redirect all external endpoints to disposable locations. None
        # are real device nodes; no audio program or actual helper runs.
        env = {"HOME": str(home), "KIT_WORDS": str(home), "KIT_LANGUAGE": "en",
               "KIT_LAYOUT": str(home / "layout"),
               "KIT_LAYOUT_STYLE": str(home / "layout-style"),
               "KIT_DIM_AFTER": "300000",
               "CLOCK_WAKEALARM": str(home / "no-rtc"),
               "CLOCK_SOUND_FILE": str(home / "no-audio"),
               "CLOCK_MOTOR": str(home / "no-motor"),
               "CLOCK_KEYS": str(home / "no-keys"),
               "CLOCK_PACTL": str(home / "no-pactl")}
        self.app = try_app.App([exe, page], env=env)
        self.frame()

    def frame(self):
        # Synchronize on complete stable pictures, not private function
        # markers, absolute pixel coordinates, or instruction/timing budgets.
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

    def saved(self, predicate):
        def ready():
            if self.app.process.poll() is not None:
                raise AssertionError("Clock exited before saving")
            path = self.home / "clock.tsv"
            return path.exists() and predicate(path.read_text())
        until(ready)
        return self.frame()

    def close(self):
        self.press("b")
        assert self.app.process.wait(timeout=5) == 0
        self.app.end(0)
        assert not (self.home / "waiting").exists()
        assert not (self.home / "no-audio").exists()
