#!/usr/bin/env python3
"""Stopover's own flap sounds, made from noise and two damped tones: one flap
(a row lit) and a clatter (a board turning). Nothing is recorded or taken from
anywhere. Writes apps/stopover/sounds/; --check fails if stale.
Kept ready for when a theme can bring menu sounds; nothing plays them yet."""
import math
import pathlib
import random
import struct
import sys
import wave
import io

OUT = pathlib.Path(__file__).resolve().parents[2] / "apps/stopover/sounds"
RATE = 48000


def flap(seed, gain):
    """A flap landing: a click of noise, the slat's knock and its ring."""
    r = random.Random(seed)
    knock, ring = 620 + r.uniform(-60, 60), 2300 + r.uniform(-250, 250)
    samples, last = [], 0.0
    for n in range(int(RATE * 0.028)):
        t = n / RATE
        noise = r.uniform(-1, 1)
        click = (noise - last) * math.exp(-t / 0.0016)
        last = noise
        body = math.sin(2 * math.pi * knock * t) * math.exp(-t / 0.006)
        tick = math.sin(2 * math.pi * ring * t) * math.exp(-t / 0.0025)
        samples.append(gain * (0.45 * click + 0.35 * body + 0.2 * tick))
    return samples


def clatter():
    r = random.Random(7)
    mix = [0.0] * int(RATE * 0.42)
    at = 0.0
    for n in range(34):
        fade = 1.0 - n / 48
        for i, sample in enumerate(flap(100 + n, r.uniform(0.35, 0.8) * fade)):
            mix[int(at * RATE) + i] += sample
        at += r.uniform(0.006, 0.015)
    return mix


def data(samples):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 24000)) for s in samples))
    return out.getvalue()


def main():
    stale = []
    for name, samples in (("flap.wav", flap(1, 0.9)), ("clatter.wav", clatter())):
        path, made = OUT / name, data(samples)
        if "--check" in sys.argv:
            if not path.exists() or path.read_bytes() != made:
                stale.append(name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(made)
        print(path, len(made))
    if stale:
        sys.exit("stale: " + " ".join(stale))


if __name__ == "__main__":
    main()
