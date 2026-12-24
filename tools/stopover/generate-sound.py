#!/usr/bin/env python3
"""Stopover's own menu sounds, made from noise and two damped tones: one flap
landing (a move) and short flutters of them (a board turning). Nothing is
recorded or taken from anywhere (docs/FRONTENDS.md, A look's sounds).

    generate-sound.py OUT      write move.wav, open.wav, back.wav, value.wav, error.wav"""
import math
import pathlib
import random
import struct
import sys
import wave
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


def flutter(seed, flaps, first, last, gap):
    """Flaps one after another, `first` loud to `last`, about `gap` ms apart."""
    r = random.Random(seed)
    mix = [0.0] * int(RATE * ((flaps * gap * 1.4) / 1000 + 0.03))
    at = 0.0
    for n in range(flaps):
        level = first + (last - first) * n / max(1, flaps - 1)
        for i, sample in enumerate(flap(seed * 100 + n, r.uniform(0.7, 1.0) * level)):
            mix[int(at * RATE) + i] += sample
        at += r.uniform(0.6, 1.4) * gap / 1000
    return mix


def sounds():
    """name: its samples and the loudest of them, of 32767."""
    return {
        "move": (flap(1, 1.0), 3600),
        "open": (flutter(7, 24, 1.0, 0.3, 11), 4600),
        "back": (flutter(8, 14, 0.9, 0.3, 11), 4200),
        "value": (flutter(9, 3, 0.8, 1.0, 14), 3000),
        "error": (flutter(10, 2, 1.0, 1.0, 90), 5000),
    }


def write(out):
    out.mkdir(parents=True, exist_ok=True)
    for name, (samples, peak) in sounds().items():
        top = max(abs(s) for s in samples)
        with wave.open(str(out / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(b"".join(struct.pack("<h", round(s / top * peak)) for s in samples))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: generate-sound.py OUT")
    write(pathlib.Path(sys.argv[1]))
