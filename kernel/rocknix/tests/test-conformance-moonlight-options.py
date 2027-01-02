#!/usr/bin/env python3
"""BB3: native Moonlight offline option semantics and help navigation only."""
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/moonlight-options"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("moonlight_adapter", DATA / "adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def check(exe, tools, home):
    path = home / "settings"
    # Fictional normal picture, by-label controls, delay display off.
    path.write_text("0 0 0\n")
    (home / "pcs").mkdir()
    (home / "keys").mkdir()
    # Existing fictional cache marker avoids any identifier generation.
    # Never used as an identity: no client or PC operation is attempted.
    marker = home / "keys/uniqueid.dat"
    marker.write_text("0000000000000000")

    def expect(a, b, c):
        adapter.until(lambda: path.read_text() == f"{a} {b} {c}\n")
        assert not list((home / "pcs").iterdir())

    with adapter.MoonlightUI(exe, tools, home) as ui:
        ui.changed("down")  # PICTURE, skipping ADD A PC
        normal = ui.frame()
        sharp = ui.changed("a")
        expect(1, 0, 0)
        light = ui.changed("a")
        expect(2, 0, 0)
        assert len({normal, sharp, light}) == 3
        assert ui.changed("a") == normal
        expect(0, 0, 0)
        ui.changed("down")  # BUTTONS
        by_label = ui.frame()
        by_position = ui.changed("a")
        expect(0, 1, 0)
        racing = ui.changed("a")
        expect(0, 2, 0)
        assert len({by_label, by_position, racing}) == 3
        assert ui.changed("a") == by_label
        expect(0, 0, 0)
        ui.changed("a")
        expect(0, 1, 0)
        ui.changed("down")  # SHOW THE DELAY
        off = ui.frame()
        on = ui.changed("a")
        expect(0, 1, 1)
        assert ui.changed("a") == off
        expect(0, 1, 0)
        assert ui.changed("a") == on
        expect(0, 1, 1)
        help_row = ui.changed("down")
        help_page = ui.changed("a")
        assert help_page != help_row
        assert ui.changed("b") == help_row
        assert ui.changed("a") == help_page
        assert ui.changed("b") == help_row
        selected_delay = ui.changed("up")
        selected_buttons = ui.changed("up")
        selected_picture = ui.changed("up")
        selected_top = ui.changed("up")
        ui.close()

    with adapter.MoonlightUI(exe, tools, home) as ui:
        expect(0, 1, 1)
        assert ui.frame() == selected_top
        assert ui.changed("down") == selected_picture
        assert ui.changed("down") == selected_buttons
        assert ui.changed("down") == selected_delay
        assert ui.changed("down") == help_row
        assert ui.changed("a") == help_page
        assert ui.changed("b") == help_row
        ui.close()
    expect(0, 1, 1)
    assert marker.read_text() == "0000000000000000"
    assert list((home / "keys").iterdir()) == [marker]
    print("PASS Moonlight offline picture/buttons/delay cycles, Help Back and exact reopen frames; no client, network, identity generation or pairing")


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: Moonlight options need Linux and native compiler")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-conformance-moonlight-options-") as tmp:
        work = Path(tmp)
        home = work / "fictional-home"
        home.mkdir()
        exe, tools = adapter.build(ROOT, work)
        check(exe, tools, home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
