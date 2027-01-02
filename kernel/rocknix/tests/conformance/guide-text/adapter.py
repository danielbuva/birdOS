"""Actual native Guide text viewer on an original companion file."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App


class Guide:
    def __init__(self, workspace, title, original):
        self.workspace = workspace
        self.game = workspace / "roms/snes" / title
        self.game.parent.mkdir(parents=True)
        self.game.touch()  # address placeholder, never launched
        self.text = self.game.with_suffix(".txt")
        shutil.copyfile(original, self.text)
        self.program = workspace / "bird-guide"
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-O1", "-I", ROOT / "apps/kit",
                        "-o", self.program, ROOT / "apps/guide/guide-main.c", ROOT / "apps/guide/guide.c",
                        ROOT / "apps/kit/bird-kit.c", ROOT / "apps/kit/qrcodegen.c", "-lm"],
                       check=True, timeout=90)
        for name in ("media", "share", "state"):
            (workspace / name).mkdir()
        self.places = workspace / "state/places"
        self.env = {"HOME": str(workspace), "BIRD_MEDIA": str(workspace / "media"),
                    "BIRD_GUIDE_STATE": str(self.places), "BIRD_GUIDE_SHARE": str(workspace / "share"),
                    "KIT_LANGUAGE": "en"}
        self.app = None

    def open(self):
        self.app = App([str(self.program), str(self.game)], env=self.env)
        self.app.settle(.3)

    def press(self, key):
        self.app.press(key, settle=.2)

    def pixels(self):
        data = self.app.pixels()
        assert any(data), "no visible guide"
        return data

    def text_on_screen(self):
        panel = self.workspace / "visible.png"
        self.app.shot(panel)
        result = subprocess.run(["tesseract", panel, "stdout", "--psm", "11"],
                                capture_output=True, text=True, check=True, timeout=20)
        return " ".join(result.stdout.upper().split())

    def leave(self):
        self.press("b")
        assert self.app.end(.8) == 0
