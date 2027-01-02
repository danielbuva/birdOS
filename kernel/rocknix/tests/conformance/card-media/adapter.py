"""Current media app build and outside-the-program file/button transport."""
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app


def build(work):
    cc = shutil.which("gcc") or shutil.which("clang")
    if cc is None or sys.platform != "linux":
        raise RuntimeError("Linux native compiler required")
    kit, radio, tv, deck = (ROOT / "apps" / name for name in
                            ("kit", "radio", "tv", "warbler-deck"))
    for name, files in (
        ("radio", [radio / "radio-cli.c", radio / "radio-data.c", radio / "radio-player.c"]),
        ("tv", [tv / "tv-cli.c", tv / "list.c", tv / "guide.c", radio / "radio-data.c"]),
        ("deck", [deck / "deck.c", kit / "bird-kit.c", kit / "qrcodegen.c"]),
    ):
        subprocess.run([cc, "-std=gnu11", "-O2", "-I", kit, "-I", radio,
                        "-I", tv, "-I", deck, *files, "-lm", "-o", work / name],
                       check=True, timeout=120)
    subprocess.run([sys.executable, "-B", deck / "skin.py", work / "own.skin"],
                   check=True, timeout=60)


def command(work, name, *args):
    # Only the explicitly offline file-reader/writer commands used by the
    # corpus. No backend/player starts or requests to remote services.
    assert (name, args[0]) in {("radio", "favorite"), ("tv", "list"), ("tv", "keep")}
    return subprocess.run([work / name, *args], cwd=work, check=True,
                          timeout=10, capture_output=True, text=True).stdout.strip()


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = check()
        if result:
            return result
        time.sleep(.02)
    raise AssertionError("ordinary media setting did not become visible")


class DeckUI:
    def __init__(self, work, home):
        self.home = home
        media, run = home / "media", home / "run"
        (media / "LISTEN/Warbler").mkdir(parents=True, exist_ok=True)
        run.mkdir(exist_ok=True)
        (home / "light").write_text("900\n")
        (home / "help-seen").write_text("1\n")
        env = {"HOME": str(home), "BIRD_HOME": str(home), "BIRD_APP": str(work),
               "BIRD_MEDIA": str(media), "BIRD_WARBLER_RUN": str(run),
               "BIRD_WARBLER_LIGHT": str(home / "light"),
               "BIRD_WARBLER_MPV": str(home / "no-player"),
               "KIT_WORDS": str(home), "KIT_LANGUAGE": "en",
               "KIT_LAYOUT": str(home / "layout"), "KIT_LAYOUT_STYLE": str(home / "style"),
               "KIT_DIM_AFTER": "300000"}
        self.app = try_app.App([work / "deck"], env=env)
        self.frame()

    def press(self, button):
        self.app.send(1, try_app.KEYS[button], 1)
        self.app.send(1, try_app.KEYS[button], 0)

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

    def change(self, button, predicate):
        before = self.frame()
        self.press(button)
        def ready():
            path = self.home / "state"
            return path.exists() and predicate(path.read_text())
        until(ready)
        assert self.frame() != before

    def close(self):
        self.press("b")
        assert self.app.process.wait(timeout=5) == 0
        self.app.end(0)
        assert not (self.home / "run/warbler.ipc").exists()
