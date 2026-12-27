#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read a known sequence from generated handheld films through the public CLI."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

try:
    import numpy as np
    from PIL import Image
except ImportError as error:
    print(f"SKIP: {error}")
    sys.exit(77)
if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
    print("SKIP: ffmpeg and ffprobe are required")
    sys.exit(77)

BENCH = Path(__file__).resolve().parents[3] / "tools" / "bench"
sys.path.insert(0, str(BENCH))
import film as reader

TOOL = BENCH / "film.py"
SPEC = BENCH / "specs" / "handheld.json"
EXPECTED = dict(button_press=12, power_light_on=24, first_picture=48, menu_visible=72,
                menu_moves=96, game_visible=132, back_at_menu=174, light_off=216)


def take():
    frames = np.empty((240, 240, 320, 3), np.uint8)
    frames[:] = (64, 79, 99)
    frames[:, 8:144, 60:260] = 8
    # A cross on the body, a moving button and a tiny light at odd coordinates.
    frames[:, 169:211, 64:78] = 150
    frames[:, 183:197, 50:92] = 150
    frames[228:, 167:213, 48:94] = 10  # lose the anchor after the take
    frames[:, 175:206, 235:266] = 20
    frames[:, 178:185, 240:261] = 230
    frames[12:38, 178:185, 240:261] = 20
    frames[12:38, 192:199, 240:261] = 230
    frames[:, 149:158, 151:160] = 10
    frames[24:198, 152:155, 154:157] = (20, 230, 20)
    frames[198:216, 152:155, 154:157] = (230, 20, 20)  # still on, now red
    frames[5, 149:158, 151:160] = (230, 20, 20)  # brief reflection
    screen = frames[:, 12:140, 64:256]
    screen[48:72, 36:92, 68:124] = (255, 195, 66)
    for menu in (screen[72:132], screen[174:210]):
        menu[:] = (25, 42, 68)
        menu[:, 10:23, 14:90] = 240
        menu[:, 36:56, 12:180] = (42, 180, 170)
        for y in (43, 71, 99):
            menu[:, y:y + 6, 26:120] = 230
    screen[96:132, 36:56] = (25, 42, 68)
    screen[96:132, 64:84, 12:180] = (42, 180, 170)
    screen[96:132, 43:49, 26:120] = 230
    screen[96:132, 71:77, 26:120] = 230
    screen[84:132] += 11  # exposure changes before the highlight moves
    screen[132:174] = (20, 88, 165)
    screen[132:174, 75:] = (195, 211, 98)
    screen[132:174, 50:75, 76:94] = (250, 166, 38)
    frames[:, 0, 0, 0] = np.arange(len(frames))  # independently identify decoded frames
    return frames


def make_film(path, frames, slow):
    command = ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "320x240", "-r", str(240 // slow), "-i", "-"]
    if slow == 4:
        # Exported at 60 Hz. Start late and leave two ticks out at menu movement.
        command += ["-vf", "setpts='PTS+3+2*gte(N,96)'"]
    subprocess.run(command + ["-fps_mode", "passthrough", "-c:v", "png", "-threads", "1",
                              str(path)], input=memoryview(frames).cast("B"), check=True)


def run(*args):
    return subprocess.check_output([sys.executable, "-B", TOOL, *args], text=True)


def check_shared(film, directory):
    """A click by its place in a known script, and a reference from another file."""
    source = reader.Film(film, 1)
    source.__dict__["sounds"] = [(source.times[i], 9.0) for i in (30, 60, 90)]
    press = {"name": "press", "kind": "click", "nth": 2, "of": 3}
    rows = reader.read(source, {"events": [press]})["events"]
    assert (rows[0]["status"], rows[0]["frame"]) == ("ok", 60), rows
    rows = reader.read(source, {"events": [dict(press, of=4)]})["events"]
    assert rows[0]["status"] == "review" and "(3)" in rows[0]["reason"], rows

    other = directory / "reference.mkv"
    shutil.copy(film, other)
    spec = json.loads(SPEC.read_text())
    event = next(e for e in spec["events"] if e["name"] == "menu_visible")
    event = {k: v for k, v in event.items() if k not in ("after", "within")}
    event.update(ref_film=str(other), to=0.4)
    rows = reader.read(reader.Film(film, 1), {"events": [event]})["events"]
    assert (rows[0]["status"], rows[0]["frame"]) == ("ok", EXPECTED["menu_visible"]), rows


def check_take(directory, film, slow):
    source = reader.Film(film, slow)
    ids = list(EXPECTED.values())
    crop = [0, 0, 1, 1]
    actual = [(i, pixel.item(0)) for i, pixel in source.decode(ids[::-1], crop)]
    assert actual == [(i, i) for i in ids], actual
    window = source.frames(source.times[94], source.times[100], crop)
    expected = [(source.times[i], i) for i in range(94, 100)]
    assert [(s, pixel.item(0)) for s, pixel in window] == expected
    assert source.one(source.times[96], crop).item(0) == 96
    report = directory / f"{film.stem}.times.json"
    run("read", film, SPEC, "--slow", str(slow), "-o", report)
    result = json.loads(report.read_text())
    assert result["status"] == "ok" and result["frames"] == 240, result
    assert {r["event"]: r["frame"] for r in result["events"]} == EXPECTED, result
    for event in result["events"]:
        i = event["frame"]
        offset = (3 + 2 * (i >= 96)) if slow == 4 else 0
        t = Fraction(i + offset, 240)
        gap = Fraction(3 if i == 96 and slow == 4 else 1, 240)
        assert event["pts"] * Fraction(result["time_base"]) == t * slow, event
        assert abs(event["s"] - float(t)) < 1e-9, event
        assert abs(event["previous_s"] - float(t - gap)) < 1e-9, event
        assert abs(event["uncertainty_ms"] - float(gap * 1000)) < 1e-6, event
    span = result["measures"][-1]
    assert span["metric"] == "start_usable"
    assert abs(span["ms"] - (86 if slow == 4 else 84) * 1000 / 240) < 1e-6
    assert abs(span["min_ms"] - 83 * 1000 / 240) < 1e-6
    assert abs(span["max_ms"] - (87 if slow == 4 else 85) * 1000 / 240) < 1e-6
    assert abs(span["uncertainty_ms"] - (4 if slow == 4 else 2) * 1000 / 240) < 1e-6
    assert result["contact_sheet"] == str(report.with_suffix(".frames.png"))
    with Image.open(result["contact_sheet"]) as page:
        # Middle of before / chosen / after for light on and light off.
        for row, lit in [(1, [False, True, True]), (7, [True, False, False])]:
            colors = [page.getpixel((x, 178 + row * 238)) for x in (452, 748, 1044)]
            assert [max(rgb) > 150 for rgb in colors] == lit, colors


def check_review(directory, film):
    template = json.loads(SPEC.read_text())
    press, light, picture, menu = template["events"][:4]
    events = [
        dict(menu, name="twice", to=0.85),
        dict(light, name="already", **{"from": 0.12}),
        dict(light, name="flash", kind="red"),
        dict(light, name="missing", kind="red", **{"from": 0.05}),
        dict(menu, name="flat", ref=0.10),
        dict(menu, name="outside", ref=2),
        dict(menu, name="bad_rect", rect=[0, 0, 321, 240]),
        dict(press, name="bad_ref", ref_frame=240),
        dict(menu, name="empty", **{"from": 2.0, "to": 3.0}),
        {"name": "quiet", "kind": "click"},
        {"name": "blocked", "kind": "change", "after": "twice"},
        {"name": "shift", "kind": "change", "rect": template["anchor"], "from": 0.90},
        {"name": "first", "frame": 0},
        {"name": "late", "frame": 232},
        {"name": "manual", "at": 0.099},
        press, light, picture,
    ]
    measures = [{"name": name, "from": "power_light_on", "to": name}
                for name in ("twice", "late", "button_press", "manual", "first_picture")]
    spec = directory / "review.json"
    log = directory / "runs.jsonl"
    sheet = directory / "review.png"
    spec.write_text(json.dumps(dict(template, events=events, measures=measures, run={"take": 1})))
    result = json.loads(run("read", film, spec, "--sheet", sheet, "--log", log))
    assert result["status"] == "review"
    with Image.open(sheet) as page:
        page.verify()
    rows = {r["event"]: r for r in result["events"]}
    assert rows["twice"]["candidates"] == [72, 174], rows["twice"]
    assert rows["flash"]["candidates"] == [5], rows["flash"]
    for name, reason in [("twice", "Multiple"), ("already", "already true"),
                         ("flash", "only 1"), ("missing", "No match"), ("flat", "detail"),
                         ("outside", "reference"), ("empty", "No frames"), ("quiet", "audio"),
                         ("bad_rect", "outside"), ("bad_ref", "reference"),
                         ("blocked", "twice"), ("shift", "moved"), ("first", "predecessor")]:
        row = rows[name]
        assert row["status"] == "review" and reason in row["reason"], row
        assert row["frame"] is row["pts"] is row["s"] is row["uncertainty_ms"] is None, row
    assert rows["manual"]["frame"] == 24 and rows["manual"]["s"] == 0.1
    assert rows["first_picture"]["frame"] == 48
    for span in result["measures"][:-1]:
        assert span["status"] == "review" and span["ms"] is None, span
    assert result["measures"][1]["moved"]
    logged = json.loads(log.read_text())  # only one independent, confirmed duration
    assert logged["metric"] == "first_picture" and logged["value"] == 100, logged

    spec.write_text(json.dumps({"anchor": [64, 12, 8, 8], "events": [press]}))
    row = json.loads(run("read", film, spec, "--sheet", sheet))["events"][0]
    assert row["frame"] is None and "Anchor" in row["reason"], row


def check_rotation(directory, film):
    # A phone can store the picture on its side. Compressed frames may
    # come out in a different order from the packets in the file.
    encoded = directory / "sideways.mp4"
    phone = directory / "phone.mov"
    subprocess.run(["ffmpeg", "-v", "error", "-i", film, "-vf", "transpose=clock",
                    "-c:v", "mpeg4", "-q:v", "3", "-g", "37", "-bf", "2",
                    "-threads", "1", encoded], check=True)
    help_text = subprocess.check_output(["ffmpeg", "-hide_banner", "-h", "full"])
    if b"-display_rotation" in help_text:
        rotate = ["-display_rotation:v:0", "90", "-i", encoded]
    else:  # ffmpeg 5
        rotate = ["-i", encoded, "-metadata:s:v:0", "rotate=90"]
    subprocess.run(["ffmpeg", "-v", "error", *rotate, "-c:v", "copy", phone], check=True)
    result = json.loads(run("read", phone, SPEC, "--sheet", directory / "phone.png"))
    assert {r["event"]: r["frame"] for r in result["events"]} == EXPECTED, result


def check_stamps(directory, film):
    # Raw elementary video has no presentation stamps. The nominal rate
    # must never be used to fill them in.
    raw = directory / "unstamped.m2v"
    subprocess.run(["ffmpeg", "-v", "error", "-i", film, "-r", "24", "-c:v", "mpeg2video",
                    "-threads", "1", "-f", "mpeg2video", raw], check=True)
    repeated = directory / "repeated.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-i", film, "-vf", "settb=1/240,setpts='N-eq(N,12)'",
                    "-frames:v", "40", "-fps_mode", "passthrough", "-c:v", "ffv1",
                    "-threads", "1", repeated], check=True)
    for clip in (raw, repeated):
        result = json.loads(run("read", clip, SPEC, "--sheet", directory / "missing.png"))
        for row in result["events"]:
            assert row["status"] == "review" and "timestamp" in row["reason"], row
            assert row["frame"] is row["s"] is None


def check_clicks(directory, film):
    # The audio starts 250 ms later than the video. Two impulses separated
    # by 50 ms must not be silently reduced to the first one.
    path = directory / "sound.mov"
    sound = np.zeros(24000, dtype=np.float32)
    sound[[4800, 7200]] = 0.8
    subprocess.run(["ffmpeg", "-v", "error", "-i", film,
                    "-f", "f32le", "-ar", "48000", "-ac", "1", "-i", "-",
                    "-af", "asetpts=PTS+0.25/TB", "-use_editlist", "1",
                    "-avoid_negative_ts", "disabled", "-c:v", "copy", "-c:a", "pcm_s16le", path],
                   input=sound.tobytes(), check=True)
    spec = directory / "click.json"
    spec.write_text(json.dumps({"events": [
        {"name": "both", "kind": "click"},
        {"name": "one", "kind": "click", "from": 0.30, "to": 0.38},
        {"name": "none", "kind": "click", "from": 0, "to": 0.2},
    ]}))
    output = run("read", path, spec, "--sheet", directory / "audio.png")
    both, one, none = json.loads(output)["events"]
    assert both["frame"] is None and "Multiple" in both["reason"], both
    assert both["candidates"] == [84, 96], both
    assert one["frame"] == 84 and one["click_s"] == one["s"] == 0.35, one
    assert none["frame"] is None and "No click" in none["reason"], none


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", type=Path,
                        help="keep one take, report and sheet in a new directory")
    args = parser.parse_args()
    if args.example:
        args.example.mkdir()
        film = args.example / "take.mov"
        make_film(film, take(), 1)
        check_take(args.example, film, 1)
        return
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        frames = take()
        for slow in (1, 4):
            film = directory / f"take{slow}.mov"
            make_film(film, frames, slow)
            check_take(directory, film, slow)
        film = directory / "take1.mov"
        check_rotation(directory, film)
        check_review(directory, film)
        check_stamps(directory, film)
        check_clicks(directory, film)
        check_shared(film, directory)
    print("ok - handheld film times and contact sheet")


if __name__ == "__main__":
    main()
