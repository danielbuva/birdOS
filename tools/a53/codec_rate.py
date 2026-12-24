#!/usr/bin/env python3
"""Look for clicks in a recording of codec-rate (docs/PLAYING_GAMES.md, step 0).

    codec_rate.py recording.wav [result.json]

Record the headphone socket with a cable, 48 kHz or more, uncompressed. Tones
are told apart by the silence between them. For each it prints the pitch, the
loudest click, the largest slip of one cycle, and whether it broke up. With the
JSON line of the same run it also names the rate and the test. Exit 1 when a
tone has a click, a slip or a gap, or is 0.3% off pitch.
"""
import array
import json
import math
import statistics
import sys
import wave

TONE = 440
SILENCE = 0.25      # seconds that part two tones
EDGE = 0.06         # left out at both ends, where the tone fades


def read(path):
    with wave.open(path, "rb") as f:
        width, channels, rate = f.getsampwidth(), f.getnchannels(), f.getframerate()
        data = f.readframes(f.getnframes())
    if width not in (2, 3, 4):
        raise SystemExit("needs 16, 24 or 32 bits a sample")
    if width == 3:      # keep the upper two bytes
        data = b"".join((data[1::3][i:i + 1] + data[2::3][i:i + 1]) for i in range(len(data) // 3))
        width = 2
    samples = array.array("h" if width == 2 else "i", data)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples[::channels], rate


def split(x, rate):
    """Start and end of every tone."""
    block = rate // 200
    loud = [max(map(abs, x[i:i + block])) for i in range(0, len(x) - block + 1, block)]
    floor = max(loud, default=0) / 10
    tones, begin, last = [], None, None
    for i, value in enumerate(loud):
        if value <= floor:
            continue
        if begin is not None and (i - last) * block > SILENCE * rate:
            tones.append((begin * block, (last + 1) * block))
            begin = None
        begin = i if begin is None else begin
        last = i
    if begin is not None:
        tones.append((begin * block, (last + 1) * block))
    return [t for t in tones if t[1] - t[0] > rate // 2]


def look(x, rate, begin, end):
    edge = int(EDGE * rate)
    x = x[begin + edge:end - edge]
    middle = sum(x) / len(x)
    peak = max(max(x) - middle, middle - min(x))
    # Upward crossings between the samples. A cycle's length tells its pitch.
    up = [i + (middle - a) / (b - a) for i, (a, b) in enumerate(zip(x, x[1:])) if a < middle <= b]
    if len(up) < 3:
        return {"seconds": len(x) / rate, "hz": 0.0, "clicks": [], "slips": [], "gaps": 1}
    hz = (len(up) - 1) * rate / (up[-1] - up[0])
    cycles = [b - a for a, b in zip(up, up[1:])]
    slips = []
    for i, cycle in enumerate(cycles):
        off = (cycle - statistics.median(cycles[max(0, i - 4):i + 5])) * 1e6 / rate
        if abs(off) > 25:
            slips.append((up[i] / rate, off))
    # Each sample of a sine follows from the last two. What doesn't is noise or a click.
    turn = 2 * math.cos(2 * math.pi * hz / rate)
    level = middle * (2 - turn)
    rest = [abs(c - turn * b + a - level) for a, b, c in zip(x, x[1:], x[2:])]
    block = rate // 100
    worst = [max(rest[i:i + block]) for i in range(0, len(rest) - block + 1, block)]
    limit = max(5 * statistics.median(worst), peak / 200)
    clicks = [(i * block / rate, value / peak) for i, value in enumerate(worst) if value > limit]
    still = gaps = 0
    for a, b in zip(x, x[1:]):      # a sine never stays put for a millisecond
        still = still + 1 if abs(b - a) < peak / 500 and abs(b - middle) < peak / 20 else 0
        gaps += still == rate // 1000
    return {"seconds": len(x) / rate, "hz": hz, "clicks": clicks, "slips": slips, "gaps": gaps}


def main(argv):
    if len(argv) not in (2, 3):
        raise SystemExit(__doc__)
    x, rate = read(argv[1])
    tones = split(x, rate)
    plays = json.loads(open(argv[2]).read())["plays"] if len(argv) == 3 else []
    if plays and len(plays) != len(tones):
        raise SystemExit(f"{len(tones)} tones in the recording, {len(plays)} in the result")
    bad = not tones
    for i, (begin, end) in enumerate(tones):
        t = look(x, rate, begin, end)
        name = f"{plays[i]['rate']} {plays[i]['test']}" if plays else f"tone {i + 1}"
        wrong = bool(t["clicks"] or t["slips"] or t["gaps"] or abs(t["hz"] / TONE - 1) > 0.003)
        bad |= wrong
        print(f"{name:14} at {begin / rate:7.2f} s  {t['hz']:8.3f} Hz  clicks {len(t['clicks'])}  "
              f"slips {len(t['slips'])}  gaps {t['gaps']}  {'LOOK' if wrong else 'clean'}")
        for when, size in t["clicks"][:5]:
            print(f"    click at {begin / rate + EDGE + when:.2f} s, {size:.1%} of the tone")
        for when, off in t["slips"][:5]:
            print(f"    slip at {begin / rate + EDGE + when:.2f} s, {off:+.0f} us")
    if not tones:
        print("no tone found")
    return int(bad)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
