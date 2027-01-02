"""Today's external Calculator build, panel/buttons and external paired picture observations."""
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
    exe = work / "calculator-ui"
    subprocess.run([compiler(), "-std=gnu11", "-O2", "-I", kit,
                    ROOT / "apps/calculator/calculator.c", kit / "bird-kit.c",
                    kit / "qrcodegen.c", "-lm", "-o", exe],
                   check=True, timeout=120)
    return exe


def until(check, seconds=5):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        value = check()
        if value:
            return value
        time.sleep(.02)
    raise AssertionError("ordinary Calculator UI did not settle")


class Calculator:
    def __init__(self, exe, work):
        self.work = work
        env = {"HOME": str(work), "KIT_WORDS": str(work), "KIT_LANGUAGE": "en",
               "KIT_LAYOUT": str(work / "layout"), "KIT_LAYOUT_STYLE": str(work / "style"),
               "KIT_DIM_AFTER": "300000"}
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

    def press(self, button, changes=True):
        before = self.frame() if changes else None
        self.app.send(1, try_app.KEYS[button], 1)
        self.app.send(1, try_app.KEYS[button], 0)
        if changes:
            until(lambda: self.app.pixels() != before)
            self.frame()

    def close(self):
        self.press("b", changes=False)
        assert self.app.process.wait(5) == 0
        self.app.end(0)


def visible_value(blank, directly_typed, calculated):
    """Compare a value against an independently entered literal.

    Derive the text observation from whole pictures with the same cursor
    position. No fixed crop, pixel coordinate, font data, source symbol or
    result raster is specified. Compare the complete affected scanlines
    so extra characters in the displayed value also change the result.
    The earlier expression shown above the value is deliberately separate.
    """
    stride = try_app.W * 4
    assert len(blank) == len(directly_typed) == len(calculated) == stride * try_app.H
    rows = [i for i in range(try_app.H)
            if blank[i * stride:(i + 1) * stride] != directly_typed[i * stride:(i + 1) * stride]]
    assert rows, "literal reference did not display anything new"
    first, end = rows[0] * stride, (rows[-1] + 1) * stride
    return calculated[first:end] == directly_typed[first:end]
