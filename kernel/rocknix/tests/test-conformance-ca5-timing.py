#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA5 normal Mode V blank-edge cadence, actual isolated Mednafen witness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / "conformance/ca5-timing"))
from cartridge import build, oracle, MARKER

PIN = "f34606fecce7a1548440f3a709a4b9143e6b07e510f218586852e0aa6696f814"
COUNT = 122
MAX_PREFIX = 24
# Independently established CA5a global digital-class calibration for exactly
# the pinned normal stand-in; do not fit colors or frame positions to each run.
DAC = {0: 0, 255: 238}


def record(exe, probe, work, period, region, seconds):
    cart = work / "original.md"
    data = build(period, region)
    cart.write_bytes(data)
    home = work / "home"; home.mkdir()
    mov = work / "capture.mov"
    env = dict(os.environ, HOME=str(home), MEDNAFEN_HOME=str(home),
               SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", LC_ALL="C")
    cmd = [str(exe), "-video.driver", "softfb", "-sound.driver", "dummy",
           "-qtrecord.w_double_threshold", "0", "-qtrecord.h_double_threshold", "0",
           "-qtrecord.vcodec", "png", "-qtrecord", str(mov), str(cart)]
    with (work / "capture.log").open("wb") as log:
        p = subprocess.Popen(cmd, cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            try:
                p.wait(timeout=seconds)
                raise RuntimeError(f"emulator ended before recording: {p.returncode}")
            except subprocess.TimeoutExpired:
                p.send_signal(signal.SIGINT)
                p.wait(timeout=5)
                assert p.returncode == 0, p.returncode
        finally:
            if p.poll() is None:
                p.kill(); p.wait()
    stream = json.loads(subprocess.check_output(
        [probe, "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,nb_frames,pix_fmt,codec_name,r_frame_rate",
         "-of", "json", str(mov)], timeout=20))["streams"][0]
    assert stream["codec_name"] == "png" and stream["pix_fmt"] == "rgb24", stream
    w, h = int(stream["width"]), int(stream["height"])
    height = 240 if region == "E" else 224
    assert w >= 320 and w % 320 == 0 and h >= height and h % height == 0, stream
    assert int(stream["nb_frames"]) >= MAX_PREFIX + COUNT, stream
    return mov, stream, hashlib.sha256(data).hexdigest()


def check(decoder, mov, stream, period, region):
    pixels = int(stream["width"]) * int(stream["height"])
    native_pixels = 320 * (240 if region == "E" else 224)
    size = pixels * 3
    black = bytes(size)
    expected = oracle(period, COUNT)
    # Use an explicit one-time white marker, preceded only by black. No
    # phase search, cyclic rotation, dropped frames or later marker matching.
    observed = []
    observed_rgb = bytearray()
    prefix = None
    strict = 0
    decoded = 0
    cmd = [decoder, "-v", "error", "-threads", "1", "-i", str(mov),
           "-fps_mode", "passthrough", "-frames:v", str(MAX_PREFIX+COUNT),
           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        try:
            for frame in range(MAX_PREFIX + COUNT):
                raw = p.stdout.read(size)
                assert len(raw) == size, ("incomplete RGB frame", frame, len(raw), size)
                decoded += 1
                if prefix is None and raw == black:
                    assert frame < MAX_PREFIX, "one-time marker did not arrive"
                    continue
                if prefix is None:
                    prefix = frame
                    assert expected[0] == MARKER
                index = len(observed)
                if index >= COUNT:
                    continue  # drain the bounded decoder; comparisons are fixed
                rgb = expected[index]
                # Every repeated pixel of every native coordinate must agree.
                mapped = bytes(DAC[channel] for channel in rgb)
                assert raw == mapped * pixels, ("cadence/placement", frame, index, rgb, raw[:3])
                strict += native_pixels if raw == bytes(rgb) * pixels else 0
                observed.append(rgb)
                observed_rgb.extend(raw[:3])
        finally:
            # On assertion failure do not leave a blocked decoder writing to
            # a pipe with no reader.
            if decoded != MAX_PREFIX + COUNT:
                p.kill()
            p.stdout.close()
            assert p.wait(timeout=30) == 0 or decoded != MAX_PREFIX+COUNT
    assert prefix is not None and len(observed) == COUNT, (prefix, len(observed))
    transitions = sum(a != b for a, b in zip(observed, observed[1:]))
    return prefix, transitions, strict, hashlib.sha256(observed_rgb).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mednafen", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--seconds", type=float, default=4.5)
    parser.add_argument("--region", choices=("U", "E"), action="append")
    args = parser.parse_args()
    if not args.mednafen:
        print("SKIP: pinned Mednafen executable not supplied"); return 77
    exe = args.mednafen.resolve(strict=True)
    assert hashlib.sha256(exe.read_bytes()).hexdigest() == PIN, "Mednafen hash mismatch"
    decoder, probe = shutil.which(args.ffmpeg), shutil.which(args.ffprobe)
    if not decoder or not probe:
        print("SKIP: decoder/probe unavailable"); return 77
    if not 4 <= args.seconds <= 10:
        parser.error("bounded capture 4..10 seconds")
    for tool in (decoder, probe):
        print(subprocess.check_output([tool, "-version"], text=True).splitlines()[0],
              "SHA256", hashlib.sha256(Path(tool).read_bytes()).hexdigest(), flush=True)
    total = strict = 0
    with tempfile.TemporaryDirectory(prefix="bird-md-blank-edge-") as tmp:
        for region in args.region or ("U", "E"):
            for period in (1, 2):
                previous = None
                for trial in range(2):
                    work = Path(tmp) / f"{region}-{period}-{trial}"; work.mkdir()
                    mov, stream, rom_sha = record(exe, probe, work, period, region, args.seconds)
                    prefix, transitions, exact, digest = check(decoder, mov, stream, period, region)
                    result = (prefix, transitions, digest, stream["width"], stream["height"], stream["r_frame_rate"])
                    if previous is None: previous = result
                    else: assert previous == result, (previous, result)
                    assert transitions == (COUNT-1)//period
                    total += COUNT * 320 * (240 if region == "E" else 224)
                    strict += exact
                    print(region, period, trial, "prefix", prefix, "frames", COUNT,
                          "transitions", transitions, "recorded-rate", stream["r_frame_rate"],
                          "RGB digest", digest, "cart SHA256", rom_sha, flush=True)
                    shutil.rmtree(work)
    print("PASS fixed VBlank-edge cadence:", total, "native pixel positions;",
          strict, "strict 255-RGB native pixel positions (not the calibrated gate)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
