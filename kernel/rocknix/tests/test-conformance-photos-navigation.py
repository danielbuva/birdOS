#!/usr/bin/env python3
"""BB3: external, ordinary Photos browsing on original generated pictures.

BIRD_PHOTOS_SOURCES points at locally acquired directories and a source-manifest.tsv
(name, revision, optional archive digest) matching apps/photos/upstream.tsv.
This host test builds the real main program and JPEG/PNG/WebP/stb decoders
from that source. No HEIC files or helper are needed for this route.
"""
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/photos-navigation"
sys.path.insert(0, str(DATA))
sys.dont_write_bytecode = True
from adapter import PhotosUI, build, until


def picture(path, color, w=80, h=60):
    """An original solid-color diagnostic, independent of the app decoder."""
    if path.suffix == ".png":
        chunk = lambda tag, data: (struct.pack(">I", len(data)) + tag + data
                                  + struct.pack(">I", zlib.crc32(tag + data)))
        path.write_bytes(b"\x89PNG\r\n\x1a\n" +
                         chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
                         chunk(b"IDAT", zlib.compress((b"\0" + bytes(color) * w) * h)) +
                         chunk(b"IEND", b""))
    elif path.suffix == ".bmp":
        row = bytes(reversed(color)) * w + b"\0" * ((-3*w) % 4)
        pixels = row * h
        path.write_bytes(b"BM" + struct.pack("<IHHI", 54 + len(pixels), 0, 0, 54) +
                         struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(pixels),
                                     0, 0, 0, 0) + pixels)
    else:
        raise AssertionError(path)


def snapshot(card):
    return {str(p.relative_to(card)): (p.stat().st_mode, p.stat().st_mtime_ns,
            None if p.is_dir() else p.read_bytes())
            for p in [card, *sorted(card.rglob("*"))]}


def color_fraction(frame, color):
    # Whole panel count, no known renderer rectangle or absolute coordinates.
    b, g, r = color[::-1]
    matched = sum(1 for blue, green, red in zip(frame[0::4], frame[1::4], frame[2::4])
                  if abs(blue-b) <= 2 and abs(green-g) <= 2 and abs(red-r) <= 2)
    return matched / (len(frame)//4)


def visible(ui, color):
    # The solid diagnostic dominates the viewed image; a thumbnail or a title
    # is not enough. Information overlays are permitted.
    return until(lambda: (frame if color_fraction(frame := ui.app.pixels(), color) > .45
                          else None))


def main():
    source_env = os.environ.get("BIRD_PHOTOS_SOURCES")
    if (sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang"))
            or not shutil.which("cmake") or not source_env):
        print("SKIP: Photos needs Linux, a native compiler, CMake and BIRD_PHOTOS_SOURCES")
        return 77
    sources = Path(source_env).resolve()
    meaning = json.loads((DATA / "meaning.json").read_text())
    with tempfile.TemporaryDirectory(prefix="bird-conformance-photos-") as tmp:
        work = Path(tmp)
        card = work / "card"
        media, roms = card / "MEDIA", card / "ROMS"
        album = media / "Photos" / meaning["album"]
        album.mkdir(parents=True)
        (roms / "screenshots").mkdir(parents=True)
        for p in meaning["pictures"]:
            picture(album / p["name"], p["color"])
        before = snapshot(card)
        exe = build(ROOT, work, sources)
        colors = [p["color"] for p in meaning["pictures"]]
        with PhotosUI(exe, work, media, roms) as ui:
            # Single non-empty album enters its grid. Wait until each picture
            # decoder has produced visible thumbnail content before pressing.
            until(lambda: all(color_fraction(ui.app.pixels(), c) > .005 for c in colors))
            first_grid = ui.frame()
            second_grid = ui.changed("right")
            assert ui.changed("left") == first_grid
            assert ui.changed("right") == second_grid
            ui.press("a")
            visible(ui, colors[1])
            ui.press("r1")
            visible(ui, colors[2])
            ui.press("left")
            visible(ui, colors[1])
            ui.press("l1")
            visible(ui, colors[0])
            ui.press("right")
            visible(ui, colors[1])
            # Let the auto-hiding initial info disappear, then explicitly show
            # and hide the same info. Only the current picture and reversible
            # complete raster matter, not where information is rendered.
            until(lambda: color_fraction(ui.app.pixels(), colors[1]) > .8)
            plain = ui.frame()
            info = ui.changed("x")
            assert color_fraction(info, colors[1]) > .45
            assert ui.changed("x") == plain
            ui.press("b")
            assert until(lambda: ui.app.pixels() == second_grid)
            ui.close()

        # Direct launch of the same fictional PNG and BMP independently
        # verifies the selected content and advertised neighboring route.
        for i in (0, 1):
            with PhotosUI(exe, work, media, roms, str(album / meaning["pictures"][i]["name"])) as ui:
                visible(ui, colors[i])
                ui.press("right")
                visible(ui, colors[i+1])
                ui.press("left")
                visible(ui, colors[i])
                ui.close()
        assert snapshot(card) == before
        assert not (work / "start.rgb").exists()
    print("PASS three original PNG/BMP pictures, grid selection reversal, neighbor keys, info toggle, direct open and unchanged simulated card")
    return 0


if __name__ == "__main__":
    sys.exit(main())
