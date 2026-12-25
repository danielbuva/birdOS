#!/usr/bin/env python3
"""Lookout's lever click, made from numbers: nothing recorded and nothing borrowed.
A lever going down, then the card meeting its stop. GPL-2.0-or-later.
Writes apps/lookout/lever.wav (48 kHz, mono, 16 bit); --check fails if it is stale.
No build plays it yet: a theme can't bring menu sounds."""
import argparse
import io
import math
import pathlib
import struct
import sys
import wave

OUT = pathlib.Path(__file__).resolve().parents[2] / "apps/lookout/lever.wav"
RATE = 48000
# When, how loud, how fast it dies (1/s), and the tones it rings with.
TICKS = ((0.000, 0.55, 900, (2100, 3400)), (0.052, 0.80, 420, (620, 1450, 2900)))
LENGTH = 0.09


def render():
    samples, seed = [], 0x6b1d
    for n in range(int(RATE * LENGTH)):
        t, value = n / RATE, 0.0
        seed = (seed * 1103515245 + 12345) & 0x7fffffff
        noise = (seed >> 15) / 32768 - 1
        for start, loud, decay, tones in TICKS:
            u = t - start
            if u < 0:
                continue
            ring = sum(math.sin(2 * math.pi * f * u) for f in tones) / len(tones)
            value += loud * math.exp(-decay * u) * (0.65 * ring + 0.35 * noise)
        samples.append(max(-32767, min(32767, int(value * 22000))))
    data = io.BytesIO()
    with wave.open(data, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return data.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    data = render()
    if parser.parse_args().check:
        sys.exit(0 if OUT.is_file() and OUT.read_bytes() == data else "stale: " + str(OUT))
    OUT.write_bytes(data)


if __name__ == "__main__":
    main()
