#!/usr/bin/env python3
"""BB4: valid ordinary text sidecar does not appear in Photos' album."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("photos_navigation",
                                              HERE / "test-conformance-photos-navigation.py")
navigation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(navigation)


def route(exe, work, media, roms, colors):
    with navigation.PhotosUI(exe, work, media, roms) as ui:
        navigation.until(lambda: all(navigation.color_fraction(ui.app.pixels(), c) > .005
                                     for c in colors))
        first_grid = ui.frame()
        second_grid = ui.changed("right")
        third_grid = ui.changed("right")
        assert ui.changed("left") == second_grid
        assert ui.changed("left") == first_grid
        assert ui.changed("right") == second_grid
        assert ui.changed("right") == third_grid
        ui.press("a")
        navigation.visible(ui, colors[2])
        ui.press("left")
        navigation.visible(ui, colors[1])
        ui.press("left")
        navigation.visible(ui, colors[0])
        ui.press("b")
        assert navigation.until(lambda: ui.app.pixels() == first_grid)
        ui.close()
    assert len({first_grid, second_grid, third_grid}) == 3
    return first_grid, second_grid, third_grid


def main():
    source_env = os.environ.get("BIRD_PHOTOS_SOURCES")
    if (sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang"))
            or not shutil.which("cmake") or not source_env):
        print("SKIP: Photos needs Linux, a native compiler, CMake and BIRD_PHOTOS_SOURCES")
        return 77
    meaning = json.loads((navigation.DATA / "meaning.json").read_text())
    with tempfile.TemporaryDirectory(prefix="bird-conformance-photos-sidecar-") as tmp:
        work = Path(tmp)
        exe = navigation.build(navigation.ROOT, work, Path(source_env).resolve())
        observed = []
        for sidecar in (False, True):
            card = work / ("with-note" if sidecar else "pictures-only")
            media, roms = card / "MEDIA", card / "ROMS"
            album = media / "Photos" / meaning["album"]
            album.mkdir(parents=True)
            (roms / "screenshots").mkdir(parents=True)
            for p in meaning["pictures"]:
                navigation.picture(album / p["name"], p["color"])
            if sidecar:
                (album / "02-ordinary-caption.txt").write_text(
                    "Aurora album: three original color studies.\n", encoding="utf-8")
            before = navigation.snapshot(card)
            observed.append(route(exe, work, media, roms,
                                  [p["color"] for p in meaning["pictures"]]))
            assert navigation.snapshot(card) == before
            assert not (work / "start.rgb").exists()
        assert observed[0] == observed[1]
    print("PASS identical three complete album-grid selections and picture sequence with and without a valid text sidecar; card contents unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
