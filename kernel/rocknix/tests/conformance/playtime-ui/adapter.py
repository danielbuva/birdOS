"""Current complete Playtime screen, synthetic display and card."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App


def build(root):
    program = root / "playtime"
    subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-O1",
                    "-I", ROOT / "apps/kit", "-o", program,
                    ROOT / "apps/playtime/screen.c", ROOT / "apps/kit/bird-kit.c",
                    ROOT / "apps/kit/qrcodegen.c"], check=True, timeout=90)
    return program


class Playtime:
    def __init__(self, workspace, fixture, clock):
        self.workspace = workspace
        self.state, self.home, self.art, self.media = (workspace / n for n in
                                                       ("state", "home", "art", "media"))
        for directory in (self.state, self.home, self.art, self.media):
            directory.mkdir()
        shutil.copyfile(fixture, self.state / "play-log")
        self.app = App([str(build(workspace)), "time"], env={
            "HOME": str(self.home), "TZ": clock["timezone"],
            "BIRD_PLAYTIME_STATE": str(self.state), "BIRD_HOME": str(self.home),
            "BIRD_PLAYTIME_BOOT": clock["boot"], "BIRD_PLAYTIME_UPTIME": str(clock["uptime"]),
            "BIRD_PLAYTIME_EPOCH": str(clock["epoch"]), "BIRD_PLAYTIME_ART": str(self.art),
            "BIRD_MEDIA": str(self.media), "KIT_LANGUAGE": "en",
        })
        self.app.settle(.35)

    def press(self, key):
        self.app.press(key, settle=.2)

    def observe(self):
        pixels = self.app.pixels()
        assert any(pixels), "no visible screen"
        return pixels

    def text(self):
        panel = self.workspace / "observation.png"
        self.app.shot(panel)
        result = subprocess.run(["tesseract", panel, "stdout", "--psm", "11"],
                                capture_output=True, text=True, check=True, timeout=20)
        return " ".join(result.stdout.upper().split())

    def finish(self):
        assert self.app.end(.8) == 0, "ordinary Back did not return"
