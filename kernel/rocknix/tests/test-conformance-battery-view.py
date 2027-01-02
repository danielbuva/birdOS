#!/usr/bin/env python3
"""BB3: Battery history ordinary public views and report."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

FIXTURES = Path(__file__).resolve().parent / "conformance/battery-view"
sys.path.insert(0, str(FIXTURES))
from adapter import Battery

if not shutil.which("tesseract"):
    print("SKIP: external OCR needed for visible page meanings")
    sys.exit(77)
meaning = json.loads((FIXTURES / "meaning.json").read_text())
with tempfile.TemporaryDirectory(prefix="bird-battery-views-") as temp:
    work = Path(temp)
    battery = Battery(work, FIXTURES, meaning["epoch"])
    report, titles = battery.report()
    assert report == meaning["report"], report
    assert sorted(titles) == sorted(meaning["title_rows"]), titles
    journals = {n: (work / n).read_bytes() for n in ("battery-log", "play-log")}
    battery.open()
    try:
        now = battery.pixels()
        assert "PLAY TIME LEFT" in battery.text()
        battery.press("r1")
        last = battery.pixels()
        assert "LAST 24 HOURS" in battery.text()
        battery.press("r1")
        games = battery.pixels()
        text = battery.text()
        assert "A FULL CHARGE LASTS" in text
        first, second = meaning["visible_most_to_least"]
        assert first in text and second in text and text.index(first) < text.index(second)
        assert len({now, last, games}) == 3
        battery.press("r1")
        assert battery.pixels() == now
        battery.press("l1")
        assert battery.pixels() == games
        battery.press("l1")
        assert battery.pixels() == last
        # Change only the fictional capacity file; a normal return to NOW
        # should reflect the new observation rather than the old picture.
        (work / "capacity").write_text("75\n")
        battery.press("l1")
        assert battery.pixels() != now
        assert battery.report()[0]["percent"] == ["75", "battery"]
        battery.close()
        assert all((work / n).read_bytes() == v for n, v in journals.items())
    finally:
        if battery.app and battery.app.process.poll() is None:
            battery.app.end(.5)
print("PASS Battery ordinary report, three visible pages, wrap/inverse, simulated gauge refresh and unchanged journals")
