#!/usr/bin/env python3
"""BB3: literal user Playtime actions and visible/file meaning."""
import json
from pathlib import Path
import shutil
import struct
import sys
import tempfile

FIXTURE = Path(__file__).resolve().parent / "conformance/playtime-ui"
sys.path.insert(0, str(FIXTURE))
from adapter import Playtime

if not shutil.which("tesseract"):
    print("SKIP: external OCR required for the semantic screen checks")
    sys.exit(77)
meaning = json.loads((FIXTURE / "meaning.json").read_text())
with tempfile.TemporaryDirectory(prefix="bird-playtime-ui-") as temp:
    ui = Playtime(Path(temp), (FIXTURE / meaning["source"]).resolve(), meaning["clock"])
    original = (ui.state / "play-log").read_bytes()
    pictures = {}
    try:
        for step in meaning["script"]:
            if "press" in step:
                ui.press(step["press"])
            visible = ui.observe()
            if "same_as" in step:
                assert visible == pictures[step["same_as"]], step
            if "different_from" in step:
                assert visible != pictures[step["different_from"]], step
            if name := step.get("observe"):
                pictures[name] = visible
                if name in meaning["expected"]:
                    words = meaning["expected"][name].split()
                    text = ui.text()
                    assert all(word in text for word in words), (name, text)
        assert len({pictures[x] for x in ("root", "systems", "history", "year")}) == 4
        ui.press("a")  # Year: save an original summary PNG to the disposable media root.
        picture = ui.media / meaning["expected"]["export"]
        data = picture.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
        assert list(struct.unpack(">II", data[16:24])) == meaning["expected"]["export_pixels"]
        ui.press("a")  # dismiss the ordinary saved message
        ui.press("b")
        ui.finish()
        assert (ui.state / "play-log").read_bytes() == original
    finally:
        if ui.app.process.poll() is None:
            ui.app.end(.5)
print("PASS Playtime user navigation, visible labels and reversible views, original year export, preserved journal")
