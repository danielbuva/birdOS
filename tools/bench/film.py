#!/usr/bin/env python3
"""Read times out of a slow-motion film of a handheld.

  film.py sheet  FILM --from 2 --to 5 --step 0.1 [--rect x,y,w,h] -o sheet.jpg
  film.py clicks FILM [--from S] [--to S]
  film.py read   FILM spec.json [--log runs.jsonl]

Times are the film's own frame stamps. For a slow-motion export that plays
slower than it was shot, pass --slow (4 for 240 fps shown at 60).
Needs ffmpeg, numpy and Pillow. The method is in docs/CFW_BENCHMARK.md.
"""

import argparse
import bisect
import json
import os
import subprocess
import sys

import numpy as np

# A blank screen, black or white, has almost no spread of brightness.
DEFAULTS = {"picture": 18.0, "lit": 45.0, "dark": 30.0, "red": 25.0,
            "green": 20.0, "match": 0.90, "change": 8.0}


def run(*command):
    return subprocess.run(command, check=True, capture_output=True).stdout


class Film:
    def __init__(self, path, slow=1.0):
        self.path, self.slow = path, slow
        stream = json.loads(run(
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height:stream_side_data=rotation",
            "-of", "json", path))["streams"][0]
        self.width, self.height = stream["width"], stream["height"]
        turned = any(abs(int(d.get("rotation", 0))) % 180 == 90
                     for d in stream.get("side_data_list", []))
        if turned:  # ffmpeg turns the picture upright before any filter
            self.width, self.height = self.height, self.width
        text = run("ffprobe", "-v", "error", "-select_streams", "v:0",
                   "-show_entries", "frame=pts_time", "-of", "csv=p=0", path)
        self.pts = [float(line.split(",")[0]) for line in text.decode().split()
                    if line.split(",")[0] not in ("", "N/A")]
        if not self.pts:
            raise SystemExit(f"{path}: no frame times")

    def real(self, pts):
        return pts / self.slow

    def frames(self, start, end, rect=None):
        """Yield (seconds, rgb array) for frames with start <= time < end."""
        x, y, w, h = rect or (0, 0, self.width, self.height)
        w, h = w - w % 2, h - h % 2
        first = bisect.bisect_left(self.pts, start * self.slow - 1e-4)
        last = bisect.bisect_left(self.pts, end * self.slow - 1e-4)
        if first >= last:
            return
        process = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-ss", f"{max(self.pts[first] - 0.001, 0):.6f}",
             "-i", self.path, "-vf", f"crop={w}:{h}:{x}:{y}", "-fps_mode",
             "passthrough", "-frames:v", str(last - first),
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            for index in range(first, last):
                raw = process.stdout.read(w * h * 3)
                if len(raw) < w * h * 3:
                    return
                yield (self.real(self.pts[index]),
                       np.frombuffer(raw, np.uint8).reshape(h, w, 3))
        finally:
            process.stdout.close()
            process.kill()
            process.wait()

    def one(self, when, rect):
        for _, frame in self.frames(when, self.real(self.pts[-1]) + 1, rect):
            return frame
        raise SystemExit(f"no frame at {when} s")


def luma(frame):
    return (frame[..., 0] * 0.299 + frame[..., 1] * 0.587
            + frame[..., 2] * 0.114).astype(np.float32)


def small(frame):
    return luma(frame)[::4, ::4]


def correlation(a, b):
    a, b = a - a.mean(), b - b.mean()
    scale = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum()) / scale if scale else 0.0


def condition(film, event, start):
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
    if kind in ("red", "green"):
        lead = 0 if kind == "red" else 1

        def coloured(frame):
            pixels = frame.reshape(-1, 3).astype(np.int16)
            excess = pixels[:, lead] - np.delete(pixels, lead, 1).max(1)
            # The light covers a few pixels only: take the strongest 2 %.
            return float(np.percentile(excess, 98)) >= level
        return coloured
    if kind == "match":
        reference = small(film.one(event["ref"], rect))
        return lambda f: correlation(small(f), reference) >= level
    if kind == "change":
        base = small(film.one(start, rect))
        return lambda f: float(np.abs(small(f) - base).mean()) >= level
    raise SystemExit(f"unknown kind {kind!r}")


def find(film, event, start, end):
    """First time the event holds for `hold` frames in a row."""
    test = condition(film, event, start)
    hold, streak, first, seen = event.get("hold", 3), 0, None, 0
    previous = None
    for when, frame in film.frames(start, end, event.get("rect")):
        seen += 1
        if test(frame):
            if not streak:
                first = (when, when - previous if previous is not None else None)
            streak += 1
            if streak >= hold:
                if seen == streak:
                    raise SystemExit(f"{event['name']}: already true at {start} s; "
                                     "start the search earlier")
                return first
        else:
            streak = 0
        previous = when
    raise SystemExit(f"{event['name']}: not found between {start} and {end} s")


def audio(film):
    raw = run("ffmpeg", "-v", "error", "-i", film.path, "-map", "0:a:0",
              "-ac", "1", "-ar", "48000", "-f", "f32le", "-")
    return np.frombuffer(raw, np.float32)


def clicks(film, start=0.0, end=None):
    """Sharp onsets in the sound: button presses, and also game sounds."""
    samples = audio(film)
    step = 48  # 1 ms
    edges = np.abs(np.diff(samples, prepend=samples[:1]))
    energy = edges[:len(edges) // step * step].reshape(-1, step).max(1)
    floor = float(np.median(energy)) or 1e-6
    found, quiet_until = [], -1.0
    for index in range(20, len(energy)):
        when = film.real(index * step / 48000)
        if when < start or (end is not None and when > end) or when < quiet_until:
            continue
        before = float(np.median(energy[index - 20:index]))
        strength = float(energy[index]) / max(before, floor)
        if strength >= 5 and energy[index] >= 6 * floor:
            found.append((when, strength))
            quiet_until = when + 0.08
    return found


def moved(film, rect, start, end):
    """Did the handheld move? `rect` is a patch of its body, never the screen."""
    first = small(film.one(start, rect))
    last = small(film.one(end, rect))
    if first.std() < 3:
        raise SystemExit("anchor: that patch has no detail to follow")
    # Matched by shape, so that the screen lighting up the body doesn't count.
    return correlation(first, last) < 0.8


def read(film, spec):
    times, rows = {}, []
    for event in spec["events"]:
        name = event["name"]
        if "at" in event:
            times[name] = (float(event["at"]), None, "by hand")
            continue
        start = event.get("from", times[event["after"]][0] if "after" in event else 0)
        end = event.get("to", start + event.get("within", 10))
        if event["kind"] == "click":
            found = clicks(film, start, end)
            if not found:
                raise SystemExit(f"{name}: no click between {start} and {end} s")
            times[name] = (found[0][0], None, "click")
        else:
            when, gap = find(film, event, start, end)
            times[name] = (when, gap, event["kind"])
    for name, (when, gap, how) in times.items():
        rows.append({"event": name, "s": round(when, 4), "how": how,
                     "frame_gap_ms": None if gap is None else round(gap * 1000, 1)})
    spans = []
    for measure in spec.get("measures", []):
        start, end = times[measure["from"]], times[measure["to"]]
        span = {"metric": measure["name"],
                "ms": round((end[0] - start[0]) * 1000, 1)}
        if "anchor" in spec:
            span["moved"] = moved(film, spec["anchor"], start[0], end[0])
        if "stage_end" in measure:  # a start, for chart.py
            span["stage_end"] = measure["stage_end"]
        spans.append(span)
    return {"events": rows, "measures": spans}


def log_rows(spec, result, film_name):
    """One line per measure for the run log; spec["run"] says what was filmed."""
    for span in result["measures"]:
        row = dict(spec["run"], metric=span["metric"], value=span["ms"], of="ms",
                   method="film " + film_name)
        if "moved" in span:
            row["moved"] = span["moved"]
        yield row
        if "stage_end" in span:
            yield dict(row, metric="start.stage.unsplit", end=span["stage_end"],
                       method="film")


def sheet(film, start, end, step, rect, out):
    from PIL import Image, ImageDraw

    tiles, due = [], start
    for when, frame in film.frames(start, end, rect):
        if when + 1e-4 >= due:
            tile = Image.fromarray(frame.copy())
            tile.thumbnail((270, 360))
            ImageDraw.Draw(tile).rectangle((0, 0, 62, 13), fill=(0, 0, 0))
            ImageDraw.Draw(tile).text((3, 1), f"{when:.3f}", fill=(255, 255, 0))
            tiles.append(tile)
            due += step
    if not tiles:
        raise SystemExit("no frames in that range")
    columns = min(8, len(tiles))
    width, height = tiles[0].size
    page = Image.new("RGB", (columns * width, -(-len(tiles) // columns) * height))
    for index, tile in enumerate(tiles):
        page.paste(tile, (index % columns * width, index // columns * height))
    page.save(out, quality=88)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("sheet", "clicks", "read"))
    parser.add_argument("film")
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--slow", type=float, help="playback slowdown of the file")
    parser.add_argument("--from", dest="start", type=float, default=0.0)
    parser.add_argument("--to", dest="end", type=float)
    parser.add_argument("--step", type=float, default=0.1)
    parser.add_argument("--rect", type=lambda s: [int(v) for v in s.split(",")])
    parser.add_argument("--log", help="append the measures to this run log")
    parser.add_argument("-o", "--out", default="sheet.jpg")
    args = parser.parse_args(argv)
    spec = None
    if args.command == "read":
        if not args.spec:
            parser.error("read needs a spec file")
        with open(args.spec) as source:
            spec = json.load(source)
    film = Film(args.film, args.slow or (spec or {}).get("slow", 1.0))
    if args.command == "read":
        result = read(film, spec)
        json.dump(result, sys.stdout, indent=1)
        print()
        if args.log:
            if "run" not in spec:
                parser.error("--log needs a \"run\" entry in the spec")
            with open(args.log, "a") as log:
                for row in log_rows(spec, result, os.path.basename(args.film)):
                    log.write(json.dumps(row) + "\n")
    elif args.command == "clicks":
        for when, strength in clicks(film, args.start, args.end):
            print(f"{when:9.3f}  x{strength:.0f}")
    else:
        sheet(film, args.start, args.end or film.real(film.pts[-1]) + 1,
              args.step, args.rect, args.out)


if __name__ == "__main__":
    main()
