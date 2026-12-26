#!/usr/bin/env python3
"""Films the themes again and renews their picture and clip on the website (site/looks).

usage: pictures.py [LOOK ...]      every theme that is offered, or these

Each keeps the moment it had: the frame of the new film most like the old picture, and the old clip's start and
length. A theme whose picture showed no box art gets a moment that does, when its film has one (found by filming
again with plain magenta covers). Needs clang, ffmpeg, Pillow and numpy."""
import concurrent.futures
import json
import os
import pathlib
import subprocess
import sys
import tempfile

import numpy

ROOT = pathlib.Path(__file__).resolve().parents[2]
SITE = ROOT / "site/looks"
W, H, RATE, ART = 180, 120, 15, .06


def frames(video, *first):
    data = subprocess.run(["ffmpeg", "-v", "error", "-i", video, *first, "-vf", f"fps={RATE},scale={W}:{H}:flags=area",
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    return numpy.frombuffer(data, numpy.uint8).reshape(-1, H, W, 3)


def nearest(film, picture):
    wanted = picture.astype(numpy.int16)
    return int(numpy.argmin([numpy.abs(f - wanted).mean() for f in film]))


def command(look, out):
    """How this theme is filmed: its own demo.py, its own walk, or the shared one."""
    own, clip = ROOT / f"tools/{look}/demo.py", ROOT / f"tools/{look}/clip.txt"
    if own.exists():
        return [sys.executable, "-B", own, out]
    card = ROOT / f"tools/{look}/card.py"
    if card.exists() and "flock/card.py" in card.read_text():
        clip = clip if clip.exists() else ROOT / "tools/flock/clip.txt"
    return [sys.executable, "-B", ROOT / "tools/look/demo.py", look, out, *([clip] if clip.exists() else [])]


def film(look, out, mark):
    env = {**os.environ, "BIRD_FILM_CRF": "18", **({"BIRD_COVERS_MARK": "1"} if mark else {})}
    subprocess.run(command(look, out), check=True, capture_output=True, env=env, timeout=900)
    return out / f"{look}.mp4"


def renew(look):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        video = film(look, tmp / "real", False)
        real, marked = frames(video), frames(film(look, tmp / "mark", True))
        jpg, mp4 = SITE / f"{look}.jpg", SITE / f"{look}.mp4"
        length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                       mp4], capture_output=True, text=True, check=True).stdout)
        at, start = nearest(real, frames(jpg)[0]), nearest(real, frames(mp4, "-frames:v", "1")[0])
        count = min(len(real), len(marked))
        art = numpy.array([(numpy.abs(real[i].astype(numpy.int16) - marked[i]).sum(2) > 60).mean() for i in range(count)])
        moved = art[min(at, count - 1)] < ART <= art.max()
        if moved:
            # The middle of the first stretch with nearly the most art, so that nothing is still sliding in.
            good = numpy.flatnonzero(art >= .9 * art.max())
            run = 1
            while run < len(good) and good[run] == good[run - 1] + 1:
                run += 1
            at = int(good[min(run - 1, RATE)])
            start = max(0, at - 2 * RATE)
        start = max(0, min(start, len(real) - int(length * RATE)))
        ffmpeg = ["ffmpeg", "-y", "-v", "error"]
        subprocess.run([*ffmpeg, "-i", video, "-ss", f"{at / RATE:.3f}", "-frames:v", "1", "-vf",
                        "scale=360:240:flags=area", "-q:v", "4", jpg], check=True)
        subprocess.run([*ffmpeg, "-ss", f"{start / RATE:.3f}", "-i", video, "-t", f"{length:.2f}", "-vf",
                        "scale=360:240:flags=area", "-r", str(RATE), "-c:v", "libx264", "-preset", "slow", "-crf", "28",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", mp4], check=True)
        return f"art {art[min(at, count - 1)]:.2f}" + (" moved" if moved else "")


def main():
    offered = json.loads((ROOT / "site/catalog.json").read_text())["offer"]["looks"]
    looks = sys.argv[1:] or sorted(look for look, about in offered.items() if not about.get("off"))
    failed = []
    with concurrent.futures.ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
        jobs = {pool.submit(renew, look): look for look in looks}
        for job in concurrent.futures.as_completed(jobs):
            try:
                print(jobs[job], job.result(), flush=True)
            except Exception as error:  # the others are still wanted
                failed.append(jobs[job])
                said = getattr(error, "stderr", b"") or b""
                print(jobs[job], "FAILED", error, said[-600:], flush=True)
    sys.exit(f"failed: {' '.join(failed)}" if failed else 0)


if __name__ == "__main__":
    main()
