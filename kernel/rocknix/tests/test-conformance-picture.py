#!/usr/bin/env python3
"""BB3: normal game-picture preferences through the actual standalone UI."""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/picture"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("picture_adapter", DATA / "adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def config(path):
    # This is the public system.cfg key=value format, not a private helper.
    return dict(line.split("=", 1) for line in path.read_text().splitlines() if line and "=" in line)


def verify(exe, home):
    card = home / "roms"
    for system, name in (("GB", "Fictional.gb"), ("SNES", "Another.sfc")):
        folder = card / system
        folder.mkdir(parents=True)
        (folder / name).write_bytes(b"Original fictional filename marker only")
    path = home / "system.cfg"
    usual = home / "usual.cfg"
    initial = {"gb.ratio": "core", "gb.integerscale": "0", "gb.smooth": "0",
               "snes.ratio": "core", "snes.integerscale": "0", "snes.smooth": "0",
               "fictional.note": "Ordinary preference not owned by Picture"}
    fixture = "".join(f"{k}={v}\n" for k, v in initial.items())
    path.write_text(fixture)
    usual.write_text(fixture)
    look = home / "picture-look"
    look.write_text("")
    wanted = dict(initial)

    def expect():
        adapter.until(lambda: config(path) == wanted)
        assert usual.read_text() == fixture and look.read_bytes() == b""

    with adapter.PictureUI(exe, home) as ui:
        home_frame = ui.frame()
        gb_row = ui.changed("down")
        original = ui.changed("a")
        assert original != gb_row and gb_row != home_frame
        fill = ui.changed("right")
        wanted["gb.ratio"] = "full"
        expect()
        square = ui.changed("a")
        wanted["gb.ratio"] = "squarepixel"
        expect()
        assert len({original, fill, square}) == 3
        assert ui.changed("left") == fill
        wanted["gb.ratio"] = "full"
        expect()
        ui.changed("down")
        ui.changed("a")
        wanted["gb.integerscale"] = "1"
        expect()
        ui.changed("down")
        smoothed = ui.changed("a")
        wanted["gb.smooth"] = "1"
        expect()
        scaled_selected = ui.changed("up")
        shape_selected = ui.changed("up")
        assert ui.changed("down") == scaled_selected
        assert ui.changed("down") == smoothed
        ui.changed("b")
        ui.close()

    with adapter.PictureUI(exe, home) as ui:
        ui.changed("down")
        reopened = ui.changed("a")
        # Reopen shows the persisted selected shape with both other edits.
        assert reopened == shape_selected and reopened != original
        assert ui.changed("down") == scaled_selected
        assert ui.changed("down") == smoothed
        assert ui.changed("up") == scaled_selected
        expect()
        ui.changed("b")
        ui.close()

    with adapter.PictureUI(exe, home) as ui:
        all_options = ui.changed("a")
        ui.changed("right")
        # The aspect is mixed before the ordinary all-systems action;
        # verify its actual file, then set both to fill.
        wanted["gb.ratio"] = "core"
        expect()
        assert ui.frame() != all_options
        ui.changed("right")
        wanted["gb.ratio"] = wanted["snes.ratio"] = "full"
        expect()
        ui.changed("b")
        ui.close()
    assert [(p.name, p.read_bytes()) for p in sorted(card.glob("*/*"))] == [
        ("Fictional.gb", b"Original fictional filename marker only"),
        ("Another.sfc", b"Original fictional filename marker only")]
    print("PASS Picture scope: ordinary aspect, integer scaling, smoothing and reopen; unrelated setting and content preserved")


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: Picture needs Linux and native compiler")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-conformance-picture-") as tmp:
        work = Path(tmp)
        home = work / "card"
        home.mkdir()
        verify(adapter.build(ROOT, work), home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
