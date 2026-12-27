#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read times out of a slow-motion film of a handheld.

  film.py sheet  FILM --from 2 --to 5 --step 0.1 [--rect x,y,w,h] -o sheet.jpg
  film.py clicks FILM [--from S] [--to S]
  film.py read   FILM spec.json [-o times.json] [--sheet frames.png] [--log runs.jsonl]

Times are the film's own frame stamps. For a slow-motion export that plays
slower than it was shot, pass --slow (4 for 240 fps shown at 60).
Needs ffmpeg, ffprobe, numpy and Pillow. See FILM.md and specs/handheld.json.
"""

import argparse
import bisect
from fractions import Fraction
from functools import cached_property
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

# A blank screen, black or white, has almost no spread of brightness.
DEFAULTS = {"picture": 18.0, "lit": 45.0, "dark": 30.0, "red": 25.0,
            "green": 20.0, "light_on": 100.0, "light_off": 45.0,
            "match": 0.90, "change": 8.0, "move": 8.0}


class Review(Exception):
    """The film doesn't establish an event. Other windows can still be read."""

    def __init__(self, reason, frames=()):
        super().__init__(reason)
        self.frames = list(frames)


def run(*command):
    result = subprocess.run(command, capture_output=True)
    if result.returncode or result.stderr:
        raise Review(result.stderr.decode(errors="replace").strip() or
                     f"{command[0]} failed")
    return result.stdout


class Film:
    def __init__(self, path, slow=1.0):
        if not math.isfinite(slow) or slow <= 0:
            raise ValueError("slow must be a positive number")
        self.path, self.slow = path, slow
        probe = json.loads(run(
            "ffprobe", "-v", "error", "-threads", "1", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,time_base:stream_side_data=rotation:frame=pts",
            "-of", "json", path))
        if not probe.get("streams"):
            raise Review("No video stream")
        stream = probe["streams"][0]
        self.width, self.height = stream["width"], stream["height"]
        turned = any(abs(int(d.get("rotation", 0))) % 180 == 90
                     for d in stream.get("side_data_list", []))
        if turned:  # ffmpeg turns the picture upright before any filter
            self.width, self.height = self.height, self.width
        # Never drop a missing stamp. Doing so would shift all subsequent
        # frame numbers and silently assign the wrong pictures to events.
        try:
            self.time_base = Fraction(stream["time_base"])
        except (KeyError, ValueError, ZeroDivisionError) as error:
            raise Review("Missing or invalid video time base") from error
        self.ticks = [frame.get("pts") for frame in probe.get("frames", [])]
        if not self.ticks or not all(isinstance(t, int) for t in self.ticks):
            raise Review("Missing video frame timestamps")
        if self.time_base <= 0 or any(b <= a for a, b in zip(self.ticks, self.ticks[1:])):
            raise Review("Video frame timestamps must be strictly increasing")
        self.pts = [float(t * self.time_base) for t in self.ticks]
        self.times = [self.real(pts) for pts in self.pts]

    def real(self, pts):
        return pts / self.slow

    def index(self, when):
        """First frame at or after a time in real seconds."""
        return bisect.bisect_left(self.times, when)

    def reference(self, event):
        if "ref_frame" in event:
            i = event["ref_frame"]
            if type(i) is int and 0 <= i < len(self.times):
                return i
        elif "ref" in event and self.times[0] <= event["ref"] <= self.times[-1]:
            return self.index(event["ref"])
        raise Review("Choose a reference frame in this film")

    def area(self, rect):
        if rect is None:
            return 0, 0, self.width, self.height
        if len(rect) != 4 or not all(type(v) is int for v in rect):
            raise ValueError("rect needs four integers [x, y, width, height]")
        x, y, w, h = rect
        if min(x, y) < 0 or min(w, h) < 1 or x + w > self.width or y + h > self.height:
            raise Review(f"{rect} is outside the {self.width} x {self.height} picture")
        return x, y, w, h

    def decode(self, indices, rect=None):
        """Yield (zero-based frame number, RGB) in presentation order."""
        if not indices:
            return
        x, y, w, h = self.area(rect)
        # Seek only for speed. The original timestamps select both ends
        # of the window, and every sparse lookup. A missed frame makes the
        # count check below fail instead of shifting the reported event.
        continuous = isinstance(indices, range) and indices.step == 1
        if not continuous:
            indices = sorted(set(indices))
        first, last = indices[0], indices[-1]
        seek = []
        if first and self.pts[first - 1] > 0:
            seek = ["-seek_timestamp", "1", "-ss", f"{self.pts[first - 1]:.6f}", "-noaccurate_seek"]
        select = (f"settb={self.time_base},trim=start_pts={self.ticks[first]}:"
                  f"end_pts={self.ticks[last] + 1}")
        if not continuous and len(indices) > 1:
            keep = "+".join(f"eq(pts,{self.ticks[i]})" for i in indices)
            select += f",select='{keep}'"
        # Convert first so that odd coordinates on a small light are exact.
        filters = f"{select},format=rgb24,crop={w}:{h}:{x}:{y}"
        process = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-xerror", "-copyts", *seek, "-threads", "1", "-i", self.path,
             "-map", "0:v:0", "-filter_threads", "1", "-vf", filters, "-fps_mode",
             "passthrough", "-threads", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE)
        try:
            for index in indices:
                raw = process.stdout.read(w * h * 3)
                if len(raw) < w * h * 3:
                    raise Review(f"Video ended before frame {index} could be read")
                yield index, np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            if process.stdout.read(1) or process.wait():
                raise Review("Decoded frames disagree with the timestamp list")
        finally:
            process.stdout.close()
            if process.poll() is None:
                process.kill()
            process.wait()

    def frames(self, start, end, rect=None):
        """Yield (seconds, RGB) for frames with start <= time < end."""
        for index, frame in self.decode(range(self.index(start), self.index(end)), rect):
            yield self.times[index], frame

    def one(self, when, rect):
        index = self.reference({"ref": when})
        (_, frame), = self.decode([index], rect)
        return frame

    @cached_property
    def sounds(self):
        return clicks(self)


def luma(frame):
    return (frame[..., 0] * 0.299 + frame[..., 1] * 0.587
            + frame[..., 2] * 0.114).astype(np.float32)


def small(frame):
    step = 4 if min(frame.shape[:2]) >= 64 else 1
    return luma(frame[::step, ::step])


def correlation(a, b):
    a, b = a - a.mean(), b - b.mean()
    scale = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum()) / scale if scale else 0.0


def condition(film, event):
    """A test of one frame: has this event happened?"""
    kind = event["kind"]
    level = event.get("level", DEFAULTS.get(kind))
    rect = event.get("rect")
    if kind == "picture":
        return lambda f: float(luma(f).std()) >= level
    if kind == "lit":
        return lambda f: float(luma(f).mean()) >= level
    if kind == "dark":
        return lambda f: float(luma(f).mean()) <= level
    if kind in ("light_on", "light_off"):
        def light(frame):
            # A tiny LED can change color while staying on. Its brightness
            # can disappear entirely in the mean of the surrounding case.
            spot = np.percentile(frame.max(axis=2), 98)
            return spot >= level if kind == "light_on" else spot <= level
        return light
    if kind in ("red", "green"):
        lead = 0 if kind == "red" else 1

        def colored(frame):
            pixels = frame.reshape(-1, 3).astype(np.int16)
            excess = pixels[:, lead] - np.delete(pixels, lead, 1).max(1)
            # The light covers a few pixels only: take the strongest 2 %.
            return float(np.percentile(excess, 98)) >= level
        return colored
    if kind == "match":
        # One reference picture can serve every film taken from an unmoved stand.
        source = Film(event["ref_film"], film.slow) if "ref_film" in event else film
        (_, frame), = source.decode([source.reference(event)], rect)
        reference = small(frame)
        if reference.std() < 3:
            raise Review("Reference has too little detail to identify the picture")

        def matches(frame):
            sample = small(frame)
            return sample.std() >= 3 and correlation(sample, reference) >= level
        return matches
    if kind in ("change", "move"):
        base = None

        def changed(frame):
            nonlocal base
            sample = small(frame)
            if base is None:
                base = sample
            delta = sample - base
            amount = float(np.abs(delta).mean())
            if kind == "move":
                # Twice the smaller of the brightening and darkening. A
                # highlight moves both ways. A global exposure step doesn't.
                amount -= abs(float(delta.mean()))
            return amount >= level
        return changed
    raise ValueError(f"unknown kind {kind!r}")


def transition(film, event, start, end):
    """Require a single rising edge that holds. Report its first frame."""
    indices = range(film.index(start), film.index(end))
    if not indices:
        raise Review("No frames in the search window")
    test = condition(film, event)
    hold = event.get("hold", 3)
    if type(hold) is not int or hold < 1:
        raise ValueError("hold must be a positive number of frames")
    hits, starts, streak, peak = [], [], 0, 0
    for index, frame in film.decode(indices, event.get("rect")):
        if test(frame):
            if not streak:
                starts.append(index)
            streak += 1
            peak = max(peak, streak)
            if streak == hold:
                hits.append(index - hold + 1)
        else:
            streak = 0
    if not hits:
        if peak:
            raise Review(f"Signal lasted only {peak} of {hold} required frames", starts)
        raise Review("No match in the search window")
    if hits[0] == indices.start:
        raise Review("Signal already true at the start of the window", hits)
    if len(hits) != 1:
        raise Review("Multiple matches in the search window", hits)
    return hits[0]


def find(film, event, start, end):
    """The original single-event interface returns seconds and the preceding gap."""
    try:
        i = transition(film, event, start, end)
    except Review as problem:
        raise SystemExit(f"{event['name']}: {problem}") from problem
    return film.times[i], film.times[i] - film.times[i - 1]


def audio(film):
    # Retain a late audio start and silence across gaps on the video's clock.
    try:
        raw = run("ffmpeg", "-v", "error", "-xerror", "-copyts", "-i", film.path,
                  "-map", "0:a:0", "-ac", "1", "-af", "aresample=48000:async=1:first_pts=0",
                  "-f", "f32le", "-")
    except Review as problem:
        raise Review("Missing or unreadable audio track") from problem
    return np.frombuffer(raw, np.float32)


def clicks(film, start=0.0, end=None):
    """Sharp onsets in the sound: button presses, and also game sounds."""
    samples = audio(film)
    step = 48  # 1 ms
    edges = np.abs(np.diff(samples, prepend=samples[:1]))
    energy = edges[:len(edges) // step * step].reshape(-1, step).max(1)
    if not len(energy):
        return []
    floor = float(np.median(energy)) or 1e-6
    found, quiet_until = [], -1.0
    for index in range(20, len(energy)):
        if energy[index] < 6 * floor or index < quiet_until:
            continue
        before = max(float(np.median(energy[index - 20:index])), floor)
        threshold = max(5 * before, 6 * floor)
        if energy[index] >= threshold:
            block = edges[index * step:(index + 1) * step]
            onset = index * step + int(np.flatnonzero(block >= threshold)[0])
            when = film.real(onset / 48000)
            if when >= start and (end is None or when < end):
                found.append((when, float(energy[index]) / before))
            quiet_until = index + 8  # group the ringing of a single click
    return found


def motion(film, rect):
    """Check the shape of a stationary detail on the body, even between events."""
    bad = []
    for i, frame in film.decode(range(len(film.times)), rect):
        sample = small(frame)
        if i == 0:
            reference = sample
            if reference.std() < 3:
                raise Review("Anchor has too little detail to check for movement")
        bad.append(sample.std() < 3 or correlation(reference, sample) < 0.8)
    return bad


def locate(film, event, previous, moved):
    """Return a frame number and, for a sound, the independent audio mark."""
    film.area(event.get("rect"))
    if "frame" in event or "at" in event:
        index = event["frame"] if "frame" in event else film.index(event["at"])
        if type(index) is not int or not 0 < index < len(film.times):
            raise Review("Manual mark needs a frame and its predecessor")
        return index, None

    if "after" in event:
        parent = previous[event["after"]]
        if parent["status"] != "ok":
            raise Review(f"Check {parent['event']} first")
        start = parent["s"]
    else:
        start = event.get("from", film.times[0])
    end = event.get("to", start + event.get("within", 10))
    if not math.isfinite(start) or not math.isfinite(end) or end <= start:
        raise Review("Empty or invalid search window")
    if event["kind"] == "click":
        sounds = [when for when, _ in film.sounds if start <= when < end]
        if not sounds:
            raise Review("No click in the search window")
        # "nth" of "of": the takes follow one script, so a press is known by
        # its place. Any other number of clicks in the window needs a look.
        if ("nth" in event) != ("of" in event):
            raise ValueError("nth and of go together")
        if "nth" in event and len(sounds) == event["of"] and 1 <= event["nth"] <= len(sounds):
            sounds = [sounds[event["nth"] - 1]]
        elif len(sounds) != 1 or "nth" in event:
            candidates = [film.index(s) for s in sounds if s <= film.times[-1]]
            raise Review(f"Multiple clicks in the search window ({len(sounds)})", candidates)
        index = film.index(sounds[0])
        if not 0 < index < len(film.times) or film.times[index] >= end:
            raise Review("No video frames bracketing the click in this window")
        return index, sounds[0]

    index = transition(film, event, start, end)
    if moved:
        # A shift before the match can make a correct menu look late.
        if any(moved[film.index(start):index + event.get("hold", 3)]) or (
                event["kind"] == "match" and "ref_film" not in event
                and moved[film.reference(event)]):
            raise Review("Handheld moved relative to the anchor", [index])
    return index, None


def event_row(film, event, previous, moved, problem=None):
    how = "by hand" if "at" in event or "frame" in event else event["kind"]
    row = {"event": event["name"], "how": how}
    if not problem:
        try:
            i, click = locate(film, event, previous, moved)
        except Review as error:
            problem = error
    if problem:
        return dict(row, status="review", reason=str(problem), candidates=problem.frames,
                    frame=None, pts=None, s=None, previous_s=None,
                    frame_gap_ms=None, uncertainty_ms=None)
    if click is not None:
        row["click_s"] = click
    gap = round((film.times[i] - film.times[i - 1]) * 1000, 6)
    return dict(row, status="ok", frame=i, pts=film.ticks[i], s=film.times[i],
                previous_s=film.times[i - 1], frame_gap_ms=gap, uncertainty_ms=gap)


def measure_row(measure, events, moved):
    a, b = events[measure["from"]], events[measure["to"]]
    row = {"metric": measure["name"], "status": "review", "ms": None, "uncertainty_ms": None}
    for event in (a, b):
        if event["status"] != "ok":
            return dict(row, reason=f"Check {event['event']} first")
    if b["frame"] <= a["frame"]:
        return dict(row, reason="End frame must follow the start frame")
    if moved:
        row["moved"] = any(moved[a["frame"]:b["frame"] + 1])
        if row["moved"]:
            return dict(row, reason="Handheld moved during the measurement")
    # Each boundary is in (previous_s, s]. Subtract the outer endpoints
    # to bound the duration, without assuming a constant frame rate.
    low = (b["previous_s"] - a["s"]) * 1000
    high = (b["s"] - a["previous_s"]) * 1000
    return dict(row, status="ok", ms=round((b["s"] - a["s"]) * 1000, 6),
                min_ms=round(low, 6), max_ms=round(high, 6),
                uncertainty_ms=round(high - low, 6))


def read(film, spec, problem=None):
    events, moved = {}, None
    if not problem and "anchor" in spec:
        try:
            moved = motion(film, spec["anchor"])
        except Review as error:
            problem = error
    for event in spec["events"]:
        name = event["name"]
        if name in events:
            raise ValueError(f"duplicate event {name!r}")
        for a, b in (("from", "after"), ("to", "within"), ("ref", "ref_frame"), ("at", "frame")):
            if a in event and b in event:
                raise ValueError(f"{name} specifies both {a} and {b}")
        events[name] = event_row(film, event, events, moved, problem)
    spans = [measure_row(m, events, moved) for m in spec.get("measures", [])]
    rows = list(events.values())
    review = any(r["status"] == "review" for r in rows + spans)
    result = {"status": "review" if review else "ok", "events": rows, "measures": spans}
    if film:
        result.update(film=Path(film.path).name, time_base=str(film.time_base),
                      slow=film.slow, frames=len(film.times))
    return result


def log_rows(spec, result, film_name):
    """Only confirmed spans belong in the numerical run log."""
    for span in result["measures"]:
        if span["status"] != "ok":
            continue
        row = dict(spec["run"], metric=span["metric"], value=span["ms"], of="ms",
                   source="film", method="film " + film_name,
                   uncertainty_ms=span["uncertainty_ms"])
        if "moved" in span:
            row["moved"] = span["moved"]
        yield row


def contact_sheet(film, spec, result, out):
    """Decode exactly the frames in the report. Never seek by a rounded time."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    width, pad, w, h = 1200, 16, 280, 160
    rows = result["events"]
    heights = [238 if r["frame"] is not None or r["candidates"] else 52 for r in rows]
    page = Image.new("RGB", (width, 56 + sum(heights)), "#101820")
    draw = ImageDraw.Draw(page)
    try:
        title, label = ImageFont.load_default(18), ImageFont.load_default(15)
    except TypeError:  # Pillow before 10.1
        title = label = ImageFont.load_default()

    def text(x, y, words, color="#e4edf6", font=label):
        draw.text((x, y), words, font=font, fill=color)

    text(pad, 17, "Film times    /    " + result["film"][:65], font=title)
    if film:
        text(795, 19, f"Frames start at 0    /    Playback slowdown {film.slow:g}x")
    placements = {}
    top = 56
    for event, row, height in zip(spec["events"], rows, heights):
        draw.line((pad, top, width - pad, top), fill="#44515e")
        i = row["frame"]
        ok = i is not None
        color = "#72e9c8" if ok else "#ffbf69"
        text(pad, top + 10, row["event"], color, title)
        if ok:
            text(340, top + 12, f"{row['how']}    /    frame gap {row['uncertainty_ms']:.3f} ms")
            views = [(i, "Context"), (i - 1, "Before"), (i, "Chosen"), (i + 1, "After")]
        else:
            reason = " ".join(row["reason"].split())
            text(340, top + 12, "REVIEW    /    " + reason[:95], color)
            views = [(j, "Candidate") for j in row["candidates"][:4]]
        for col, (index, role) in enumerate(views):
            if index >= len(film.times):
                continue
            left, y = pad + col * (w + pad), top + 42
            draw.rectangle((left, y, left + w - 1, y + h - 1), fill="#080f16")
            if role == "Chosen":
                draw.rectangle((left - 2, y - 2, left + w + 1, y + h + 1), outline=color, width=2)
            caption = f"{role}    #{index}    {film.times[index]:.6f} s"
            text(left, y + h + 6, caption, color if role in ("Chosen", "Candidate") else "#b7c9db")
            placements.setdefault(index, []).append((left, y, event.get("rect"), role))
        top += height

    if placements:
        for index, frame in film.decode(placements):
            original = Image.fromarray(frame)
            for left, y, rect, role in placements[index]:
                rx, ry, rw, rh = film.area(rect)
                box = (rx, ry, rx + rw, ry + rh)
                image = original if role == "Context" else original.crop(box)
                method = Image.NEAREST if image.width <= w and image.height <= h else Image.LANCZOS
                tile = ImageOps.contain(image, (w, h), method=method)
                if role == "Context" and rect:
                    sx, sy = tile.width / original.width, tile.height / original.height
                    marker = (rx * sx, ry * sy, (rx + rw) * sx, (ry + rh) * sy)
                    ImageDraw.Draw(tile).rectangle(marker, outline="#72e9c8", width=2)
                page.paste(tile, (left + (w - tile.width) // 2, y + (h - tile.height) // 2))
    page.save(out, quality=95)


def sheet(film, start, end, step, rect, out):
    """Browse the film at intervals to choose windows and references."""
    from PIL import Image, ImageDraw

    if not math.isfinite(step) or step <= 0:
        raise ValueError("--step must be positive")
    indices = []
    due = max(start, film.times[0])
    for i in range(film.index(start), film.index(end)):
        if film.times[i] >= due:
            indices.append(i)
            due += step
    if not indices:
        raise ValueError("no frames in that range")
    columns = min(8, len(indices))
    for n, (i, frame) in enumerate(film.decode(indices, rect)):
        tile = Image.fromarray(frame)
        tile.thumbnail((270, 360))
        if n == 0:
            w, h = max(tile.width, 134), tile.height + 18
            page = Image.new("RGB", (columns * w, -(-len(indices) // columns) * h))
        x, y = n % columns * w, n // columns * h
        page.paste(tile, (x, y))
        ImageDraw.Draw(page).text((x + 3, y + h - 16), f"#{i}  {film.times[i]:.6f} s", fill="yellow")
    page.save(out, quality=88)


def report(args):
    if not Path(args.film).is_file():
        raise ValueError(f"no film at {args.film}")
    with open(args.spec) as source:
        spec = json.load(source)
    if not spec["events"]:
        raise ValueError("spec needs at least one event")
    for event in spec["events"]:
        if "ref_film" in event:  # written beside the spec
            event["ref_film"] = str(Path(args.spec).parent / event["ref_film"])
    if args.log and "run" not in spec:
        raise ValueError('--log needs a "run" entry in the spec')
    sheet_path = args.sheet or Path(args.out or Path(args.film).name).with_suffix(".frames.png")
    paths = [Path(p).resolve() for p in (args.film, args.spec, args.log, args.out, sheet_path) if p]
    if len(set(paths)) != len(paths):
        raise ValueError("input, spec, log, JSON and contact sheet need distinct paths")
    slow = args.slow if args.slow is not None else spec.get("slow", 1.0)
    try:
        film = Film(args.film, slow)
    except Review as problem:
        film = None
        result = read(None, spec, problem)
        result["film"] = Path(args.film).name
    else:
        result = read(film, spec)
    contact_sheet(film, spec, result, sheet_path)
    result["contact_sheet"] = str(sheet_path)
    encoded = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.out:
        Path(args.out).write_text(encoded)
    else:
        sys.stdout.write(encoded)
    if args.log:
        with open(args.log, "a") as log:
            for row in log_rows(spec, result, result["film"]):
                log.write(json.dumps(row) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("sheet", "clicks", "read"))
    parser.add_argument("film")
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--slow", type=float, help="playback slowdown of the file")
    parser.add_argument("--from", dest="start", type=float, default=0.0)
    parser.add_argument("--to", dest="end", type=float)
    parser.add_argument("--step", type=float, default=0.1)
    parser.add_argument("--rect", type=lambda s: [int(v) for v in s.split(",")])
    parser.add_argument("--log", help="append confirmed measures to this run log")
    parser.add_argument("--sheet", "--contact-sheet",
                        help="contact sheet for read (default NAME.frames.png)")
    parser.add_argument("-o", "--out",
                        help="JSON for read (default stdout) or picture for sheet (default sheet.jpg)")
    args = parser.parse_args(argv)
    try:
        if args.command == "read":
            if not args.spec:
                parser.error("read needs a spec file")
            report(args)
            return
        film = Film(args.film, args.slow if args.slow is not None else 1.0)
        if args.command == "clicks":
            for when, strength in clicks(film, args.start, args.end):
                print(f"{when:9.6f}  x{strength:.0f}")
        else:
            end = args.end if args.end is not None else film.times[-1] + 1
            sheet(film, args.start, end, args.step, args.rect, args.out or "sheet.jpg")
    except (OSError, ValueError, KeyError, Review) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
