#!/usr/bin/env python3
"""Dawn Chorus's sounds, synthesized here: our own. A detent click and a short
call for each station. Nothing plays them yet: a theme can't bring sounds
(apps/chorus/README.md). usage: sounds.py OUT  writes 48 kHz mono WAV files."""
import math
import pathlib
import random
import struct
import sys
import wave

RATE = 48000


def click():
    """A dial's detent: a knock with a little wooden ring, 18 ms."""
    rng = random.Random(1)
    out = []
    for i in range(RATE * 18 // 1000):
        t = i / RATE
        knock = rng.uniform(-1, 1) * math.exp(-t * 1400)
        ring = math.sin(math.tau * 1900 * t) * math.exp(-t * 420) + 0.5 * math.sin(math.tau * 640 * t) * math.exp(-t * 260)
        out.append(0.35 * knock + 0.4 * ring)
    return out


def chirp(notes):
    """notes: (start Hz, end Hz, ms, silent ms after). A whistle that slides, with a soft edge."""
    out, phase = [], 0.0
    for start, end, length, rest in notes:
        n = RATE * length // 1000
        for i in range(n):
            x = i / n
            phase += math.tau * (start + (end - start) * x) / RATE
            out.append(0.3 * math.sin(math.pi * x) ** 2 * (math.sin(phase) + 0.15 * math.sin(2 * phase)))
        out += [0.0] * (RATE * rest // 1000)
    return out


# Each station's bird (launcher/chorus/chorus.h). Our own little tunes, not recordings.
CALLS = {
    "kestrel": [(3600, 3000, 45, 25)] * 3,
    "nightingale": [(2200, 3400, 60, 15), (3400, 2600, 50, 15), (2900, 2900, 90, 0)],
    "owl": [(520, 480, 110, 50), (500, 440, 170, 0)],
    "heron": [(900, 650, 130, 0)],
    "weaver": [(2800, 3600, 30, 12)] * 4,
    "woodpecker": [(1500, 1100, 14, 28)] * 5,
    "swallow": [(3000, 4400, 40, 10), (4400, 3200, 40, 10), (3600, 4800, 60, 0)],
    "rook": [(1100, 800, 90, 30), (1050, 750, 110, 0)],
    "nightjar": [(1800, 1750, 22, 12)] * 7,
    "goldfinch": [(3400, 4200, 35, 20), (3800, 3000, 35, 20), (4200, 4600, 55, 0)],
    "magpie": [(2000, 1500, 35, 25)] * 4,
    "wren": [(3200, 4000, 50, 15), (4000, 3400, 50, 0)],
}


def write(path, samples):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(b"".join(struct.pack("<h", round(max(-1.0, min(1.0, s)) * 32767)) for s in samples))


def main():
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    write(out / "click.wav", click())
    for name, notes in CALLS.items():
        write(out / f"{name}.wav", chirp(notes))


if __name__ == "__main__":
    main()
