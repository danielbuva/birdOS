"""Outside interface adapter for the current Notes program.

The rest of the conformance test knows only card-relative files, button
actions and screen bytes. Replace this adapter if the program changes.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App  # existing screen-file and pad-pipe adapter


class Notes:
    def __init__(self, workspace):
        self.workspace = workspace
        compiler = os.environ.get("CC") or shutil.which("cc")
        if not compiler or sys.platform != "linux":
            raise RuntimeError("Notes conformance needs a native Linux C compiler")
        self.program = workspace / "bird-notes"
        subprocess.run([compiler, "-std=gnu11", "-O1",
                        f"-I{ROOT}/apps/kit", f"-I{ROOT}/tools/phone",
                        "-o", str(self.program),
                        *(str(ROOT / p) for p in ("apps/notes/notes-main.c", "apps/notes/notes.c",
                                                  "apps/kit/bird-kit.c", "apps/kit/qrcodegen.c"))],
                       check=True, timeout=90)
        self.data = workspace / "card"
        self.notes = self.data / "Bird/notes"
        self.env = {"HOME": str(workspace), "BIRD_NOTES": str(self.notes),
                    "BIRD_LOCK": str(workspace / "unused-lock"), "BIRD_PHONE": "/bin/false",
                    "KIT_LANGUAGE": "en"}

    def has(self, game):
        result = subprocess.run([self.program, game, "has"], env={**os.environ, **self.env},
                                timeout=10)
        assert result.returncode in (0, 1), result.returncode
        return result.returncode == 0

    def observe(self, game, buttons=(), backs=1):
        app = App([str(self.program), game], env=self.env)
        try:
            app.settle(.35)
            initial = app.pixels()
            assert any(initial), "empty initial screen"
            for button in buttons:
                app.press(button, settle=.15)
            pixels = app.pixels()
            assert any(pixels), "empty observed screen"
            for _ in range(backs):
                app.press("b", settle=.1)
            assert app.end(.8) == 0, "ordinary Back did not exit"
            return pixels
        finally:
            if app.process.poll() is None:
                app.end(.5)
