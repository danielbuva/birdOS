#!/usr/bin/env python3
"""Gannet's own menu sounds, made from sine waves and noise: a bubble for a
step, a plunge with bubbles for a dive, a rise for coming back. Nothing is
recorded or taken from anywhere (docs/FRONTENDS.md, A look's sounds).

    generate-sound.py OUT      write move.wav, open.wav, back.wav, value.wav, error.wav"""
import math
import pathlib
import random
import struct
import sys
import wave

RATE = 48000


def sweep(ms, first, last, attack=3.0, fall=3.5):
    """A sine that glides from one pitch to another and dies away."""
    n = int(RATE * ms / 1000)
    out, phase = [], 0.0
    for i in range(n):
        t = i / n
        phase += 2 * math.pi * first * (last / first) ** t / RATE
        rise = min(1.0, i / (RATE * attack / 1000))
        out.append(math.sin(phase) * rise * math.exp(-fall * t) * min(1.0, (n - i) / 200))
    return out


def wash(ms, seed, smooth):
    """Soft water: noise with its edge taken off, swelling and sinking."""
    r = random.Random(seed)
    n = int(RATE * ms / 1000)
    out, low = [], 0.0
    for i in range(n):
        low += (r.uniform(-1, 1) - low) * smooth
        out.append(low * math.sin(math.pi * i / n) ** 2)
    return out


def mix(*parts):
    """(start in ms, gain, samples), added up."""
    out = []
    for start, gain, samples in parts:
        at = int(RATE * start / 1000)
        out += [0.0] * max(0, at + len(samples) - len(out))
        for i, v in enumerate(samples):
            out[at + i] += gain * v
    return out


def sounds():
    """name: its samples and the loudest of them, of 32767."""
    bubble = lambda hz, ms=45: sweep(ms, hz, hz * 2.1, fall=4.5)
    return {
        "move": (bubble(520, 55), 3200),
        "open": (mix((0, 1.0, sweep(260, 640, 170, fall=2.6)), (0, 2.2, wash(300, 1, 0.12)),
                     (90, 0.35, bubble(420)), (160, 0.3, bubble(560)), (230, 0.22, bubble(760))), 4600),
        "back": (mix((0, 0.8, sweep(230, 210, 620, attack=20, fall=2.4)), (0, 1.6, wash(240, 2, 0.16)),
                     (150, 0.45, bubble(700)), (200, 0.35, bubble(900))), 4000),
        "value": (mix((0, 1.0, bubble(660)), (38, 0.8, bubble(880))), 3000),
        "error": (mix((0, 1.0, sweep(110, 196, 150)), (105, 1.0, sweep(120, 160, 110))), 4800),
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
        sys.exit(__doc__)
    write(pathlib.Path(sys.argv[1]))
