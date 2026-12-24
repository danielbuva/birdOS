#!/usr/bin/env python3
"""The film reader finds known events in a made-up film; the chart draws them."""

import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

try:
    import numpy as np
except ImportError:
    print("SKIP: numpy is missing")
    sys.exit(77)
if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
    print("SKIP: ffmpeg is missing")
    sys.exit(77)

BENCH = pathlib.Path(__file__).resolve().parents[3] / "tools" / "bench"


def load(name):
    spec = importlib.util.spec_from_file_location(name, BENCH / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_film(directory):
    """240 frames/s, 2 s: a click at 0.5 s, a picture from 1.0 s, dark at 1.5 s."""
    frames = np.full((480, 120, 160, 3), 8, np.uint8)
    frames[240:360, 20:80, 30:130] = 30
    frames[240:360, 30:60, 40:90] = 220  # a picture: bright and dark parts
    frames[60:, 100:106, 10:16] = (230, 30, 30)  # the red light, from 0.25 s
    frames[:, 95:110, 135:150] = 90  # detail on the body, for the anchor
    sound = np.random.default_rng(1).normal(0, 0.002, 96000).astype(np.float32)
    sound[24000:24120] += 0.6 * np.sin(np.arange(120)).astype(np.float32)
    (directory / "a.f32").write_bytes(sound.tobytes())
    film = directory / "film.mov"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "160x120",
         "-r", "240", "-i", "-", "-f", "f32le", "-ar", "48000", "-ac", "1",
         "-i", str(directory / "a.f32"), "-c:v", "png", "-c:a", "pcm_s16le", str(film)],
        input=frames.tobytes(), check=True)
    return film


def main():
    film_tool, chart = load("film"), load("chart")
    screen = [30, 20, 100, 60]
    spec = {
        "run": {"system": "made up", "version": "1", "unit": "A"},
        "anchor": [130, 90, 30, 30],
        "events": [
            {"name": "light", "kind": "red", "rect": [6, 96, 16, 14]},
            {"name": "press", "kind": "click", "from": 0.3, "to": 0.8},
            {"name": "picture", "kind": "picture", "after": "press", "rect": screen},
            {"name": "off", "kind": "dark", "after": "picture", "level": 12, "rect": screen},
        ],
        "measures": [
            {"name": "start", "from": "press", "to": "picture", "stage_end": "menu visible"},
            {"name": "shown", "from": "picture", "to": "off"},
        ],
    }
    with tempfile.TemporaryDirectory() as name:
        directory = pathlib.Path(name)
        film = make_film(directory)
        result = film_tool.read(film_tool.Film(str(film)), spec)
        times = {row["event"]: row["s"] for row in result["events"]}
        for event, expected in (("light", 0.25), ("press", 0.5), ("picture", 1.0), ("off", 1.5)):
            assert abs(times[event] - expected) <= 0.005, (event, times[event])
        assert [span["moved"] for span in result["measures"]] == [False, False], result
        # A slow-motion export plays 4 times slower than it was shot.
        assert film_tool.Film(str(film), slow=4).real(2.0) == 0.5
        # An event that is already true is an error, never a time of zero.
        try:
            film_tool.find(film_tool.Film(str(film)), spec["events"][0], 1.0, 2.0)
        except SystemExit as error:
            assert "already true" in str(error)
        else:
            raise AssertionError("accepted an event that had already happened")

        log = directory / "runs.jsonl"
        rows = list(film_tool.log_rows(spec, result, "film.mov"))
        slower = [dict(row, value=row["value"] + 20) for row in rows]
        log.write_text("".join(json.dumps(row) + "\n" for row in rows + slower))
        cards = chart.cards(log)
        ((_, card),) = cards.items()
        assert abs(card["stages"]["unsplit"] - 510) <= 5, card
        assert card["method"] == "film, median of 2"
        svg, _ = chart.draw(cards, dark=True)
        assert "made up 1, device A" in svg and " ms</text>" in svg

        # A time to memory and a time to the panel never share a picture.
        other = dict(rows[1], end="menu in memory")
        log.write_text(json.dumps(rows[1]) + "\n" + json.dumps(other) + "\n")
        try:
            chart.cards(log)
        except SystemExit as error:
            assert "two end points" in str(error)
        else:
            raise AssertionError("mixed two end points")

        data = chart.cards(BENCH / "data" / "birdos-start.jsonl")
        totals = sorted(round(sum(card["stages"].values())) for card in data.values())
        assert totals == [628, 970, 1067], totals
    print("ok - film reader and start chart")


if __name__ == "__main__":
    main()
