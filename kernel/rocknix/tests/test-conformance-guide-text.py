#!/usr/bin/env python3
"""BB3 actual Guide text scroll, type size and place restoration."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

FIXTURES = Path(__file__).resolve().parent / "conformance/guide-text"
sys.path.insert(0, str(FIXTURES))
from adapter import Guide

if not shutil.which("tesseract"):
    print("SKIP: external OCR needed for visible semantic text")
    sys.exit(77)
meaning = json.loads((FIXTURES / "meaning.json").read_text())
with tempfile.TemporaryDirectory(prefix="bird-guide-ordinary-") as temp:
    ui = Guide(Path(temp), meaning["game"], FIXTURES / meaning["text"])
    original = ui.text.read_bytes()
    ui.open()
    screens = {}
    try:
        for step in meaning["script"]:
            if "press" in step:
                ui.press(step["press"])
            pixels = ui.pixels()
            if "observe" in step:
                screens[step["observe"]] = pixels
            if "different_from" in step:
                assert pixels != screens[step["different_from"]], step
            if "same_as" in step:
                assert pixels == screens[step["same_as"]], step
        assert screens["start"] != screens["saved_place"]
        assert all(word in ui.text_on_screen() for word in meaning["visible_words"])
        ui.app.settle(.8)  # allow the documented normal place update
        ui.leave()
        assert ui.places.is_file()
        ui.open()
        assert ui.pixels() == screens["saved_place"]
        ui.leave()
        assert ui.text.read_bytes() == original
    finally:
        if ui.app and ui.app.process.poll() is None:
            ui.app.end(.5)

print("PASS Guide original text, line/screen/text-size inverse actions and same saved place after reopen")
