"""Native Battery screen and report, original fake gauge and journals."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App


class Battery:
    def __init__(self, work, fixtures, epoch):
        self.folder = work
        self.program = work / "battery"
        for leaf in ("battery-log", "play-log", "capacity", "status"):
            shutil.copyfile(fixtures / leaf, work / leaf)
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-O1",
                        "-o", self.program, ROOT / "apps/battery/battery.c",
                        ROOT / "apps/kit/bird-kit.c", ROOT / "apps/kit/qrcodegen.c"],
                       check=True, timeout=90)
        self.env = {"HOME": str(work), "BIRD_BATTERY_SYS": str(work),
                    "BIRD_BATTERY_STATE": str(work), "BIRD_BATTERY_EPOCH": str(epoch),
                    "KIT_LANGUAGE": "en", "TZ": "UTC"}
        self.app = None

    def report(self):
        text = subprocess.check_output([self.program, "report"],
                                       env={**os.environ, **self.env}, text=True, timeout=10)
        head, titles = {}, []
        for line in text.splitlines():
            key, *values = line.split("\t")
            if key == "title":
                titles.append(values)
            else:
                head[key] = values
        return head, titles

    def open(self):
        self.app = App([str(self.program)], env=self.env)
        self.app.settle(.35)

    def press(self, button):
        self.app.press(button, settle=.2)

    def pixels(self):
        data = self.app.pixels()
        assert any(data)
        return data

    def text(self):
        image = self.folder / "screen.png"
        self.app.shot(image)
        result = subprocess.run(["tesseract", image, "stdout", "--psm", "11"], capture_output=True,
                                text=True, check=True, timeout=20)
        return " ".join(result.stdout.upper().split())

    def close(self):
        self.press("b")
        assert self.app.end(.8) == 0
