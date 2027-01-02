#!/usr/bin/env python3
"""BB3: ordinary persisted color and vision choices, without applying to hardware."""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/screen-colors"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("screen_adapter", DATA / "adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def check(exe, home):
    path = home / "screen"
    # Fictional: ordinary screen, no scheduled changes or extra dim.
    wanted = {"night": 0, "when": 0, "style": 0, "vision": 0, "dim": 0}
    path.write_text("".join(f"{key}={value}\n" for key, value in wanted.items()))

    def expect():
        adapter.until(lambda: dict(line.split("=", 1) for line in path.read_text().splitlines())
                      == {key: str(value) for key, value in wanted.items()})

    with adapter.ScreenUI(exe, home) as ui:
        first = ui.frame()
        ui.changed("down")
        normal = ui.changed("down")  # COLORS
        expect()
        vivid = ui.changed("a")
        wanted["style"] = 1
        expect()
        soft = ui.changed("right")
        wanted["style"] = 2
        expect()
        assert len({normal, vivid, soft}) == 3
        assert ui.changed("left") == vivid
        wanted["style"] = 1
        expect()
        off = ui.changed("down")  # COLOR BLIND
        weak = ui.changed("a")
        wanted["vision"] = 1
        expect()
        second = ui.changed("right")
        wanted["vision"] = 2
        expect()
        assert len({off, weak, second}) == 3
        assert ui.changed("left") == weak
        wanted["vision"] = 1
        expect()
        final_colors = ui.changed("up")
        final_home = ui.changed("up")
        final_home = ui.changed("up")
        assert final_home != first
        ui.close()

    with adapter.ScreenUI(exe, home) as ui:
        expect()
        assert ui.frame() == final_home
        ui.changed("down")
        assert ui.changed("down") == final_colors
        assert ui.changed("down") == weak
        ui.close()
    expect()
    print("PASS Screen Colors: reversible normal color and vision preference cycles and exact persisted reopen frames; no hardware or color-accuracy claim")


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: Screen Colors needs Linux and a native compiler")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-conformance-screen-colors-") as tmp:
        work = Path(tmp)
        home = work / "fictional-home"
        home.mkdir()
        check(adapter.build(ROOT, work), home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
