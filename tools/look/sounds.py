#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The menu sounds of our looks (docs/FRONTENDS.md, A look's sounds), computed
from the numbers here: nothing is recorded, sampled or copied from anyone.

    sounds.py LOOK OUT     write OUT/move.wav, open.wav, ... for one look

extra1, where a look has it, is what it plays moving sideways: its turn, sweep or page.
The same numbers give the same bytes, so a package builds the same twice."""
import importlib.util
import math
import random
import struct
import sys
from pathlib import Path

RATE = 48000


def silence(ms):
    return [0.0] * (RATE * ms // 1000)


def shape(out, attack=2, decay=None):
    """A quick start, a fall to nothing, and no step at either end."""
    n = len(out)
    rise, tail = RATE * attack // 1000, min(n, RATE * 4 // 1000)
    for i in range(n):
        level = min(1.0, i / max(1, rise))
        if decay:
            level *= math.exp(-i / (RATE * decay / 1000))
        if i >= n - tail:
            level *= (n - 1 - i) / tail
        out[i] *= level
    return out


def tone(ms, start, end=None, wave="sine", attack=2, decay=None, partials=((1, 1.0),)):
    """A note that may slide from `start` to `end` hertz."""
    end = end or start
    out, phase = silence(ms), 0.0
    n = len(out)
    for i in range(n):
        phase += start * (end / start) ** (i / n) / RATE
        v = 0.0
        for times, gain in partials:
            p = phase * times % 1.0
            if wave == "square":
                v += gain * (0.6 if p < 0.5 else -0.6)
            elif wave == "triangle":
                v += gain * (4 * abs(p - 0.5) - 1)
            else:
                v += gain * math.sin(2 * math.pi * p)
        out[i] = v
    return shape(out, attack, decay)


def noise(ms, low, high, end=None, seed=1, attack=2, decay=None, swell=False):
    """Noise through a band that may slide from `high` to `end` hertz."""
    draw = random.Random(seed)
    out = silence(ms)
    n = len(out)
    slow = fast = 0.0
    for i in range(n):
        top = high * ((end or high) / high) ** (i / n)
        x = draw.uniform(-1, 1)
        fast += (x - fast) * (1 - math.exp(-2 * math.pi * top / RATE))
        slow += (fast - slow) * (1 - math.exp(-2 * math.pi * low / RATE))
        out[i] = (fast - slow) * (math.sin(math.pi * i / n) if swell else 1.0)
    return shape(out, attack, decay)


def mix(*parts):
    """(start in ms, samples) laid over each other."""
    length = max(RATE * at // 1000 + len(p) for at, p in parts)
    out = [0.0] * length
    for at, part in parts:
        for i, v in enumerate(part):
            out[RATE * at // 1000 + i] += v
    return out


def level(out, peak):
    top = max(map(abs, out)) or 1.0
    return [round(v * peak / top) for v in out]


GLASS = ((1, 1.0), (2.76, 0.25), (5.4, 0.08))
BELL = ((1, 1.0), (2, 0.4), (3.01, 0.2), (4.2, 0.1))
WOOD = ((1, 1.0), (3.9, 0.3), (9.2, 0.06))


def xmbird():
    """Glass over water: soft pings and a breath of air sideways."""
    return dict(
        move=(tone(45, 1760, decay=14, partials=GLASS), 3200),
        open=(mix((0, tone(200, 880, decay=70, partials=GLASS)), (55, tone(200, 1319, decay=80, partials=GLASS))), 4800),
        back=(mix((0, tone(150, 1175, decay=55, partials=GLASS)), (50, tone(160, 784, decay=65, partials=GLASS))), 4200),
        value=(tone(60, 2349, decay=18, partials=GLASS), 3000),
        error=(mix((0, tone(90, 330, decay=60)), (110, tone(120, 294, decay=70))), 4800),
        extra1=(mix((0, noise(220, 900, 1800, 5200, seed=11, swell=True)),
                    (20, tone(160, 1047, 1568, attack=40, decay=60))), 3400))


def bladebird():
    """Air and plastic: a blade sweeps past, buttons pop."""
    return dict(
        move=(tone(35, 520, 900, decay=14), 3600),
        open=(mix((0, tone(180, 392, 1175, decay=90, partials=((1, 1), (2, 0.3)))),
                  (60, tone(140, 1568, decay=50))), 5200),
        back=(tone(170, 988, 330, decay=80, partials=((1, 1), (2, 0.3))), 4600),
        value=(tone(40, 1100, 1400, decay=16), 3400),
        error=(tone(220, 180, 150, wave="triangle", decay=130, partials=((1, 1), (1.06, 0.8))), 5200),
        extra1=(mix((0, noise(280, 300, 700, 6500, seed=21, swell=True)),
                    (150, noise(60, 2000, 7000, seed=22, decay=12))), 4600))


def birdcube():
    """A glass cube in a dark room: a low turning hum, bubbles and chords."""
    return dict(
        move=(tone(70, 300, 620, decay=30), 3800),
        open=(mix(*((at, tone(260, f, decay=90, partials=BELL)) for at, f in ((0, 523), (30, 784), (60, 988)))), 5000),
        back=(mix((0, tone(180, 784, decay=60, partials=BELL)), (60, tone(200, 523, decay=80, partials=BELL))), 4400),
        value=(tone(60, 700, 1050, decay=24), 3400),
        error=(mix((0, tone(260, 123, decay=150, partials=((1, 1), (2.02, 0.6)))),
                   (0, tone(260, 131, decay=150))), 5600),
        extra1=(mix((0, tone(300, 92, 184, attack=60, decay=140, partials=((1, 1), (1.5, 0.5), (2.01, 0.35)))),
                    (180, tone(110, 1397, decay=35, partials=GLASS))), 5600))


def birdtext():
    """Teletext: square beeps and a page writing itself in."""
    def beep(ms, f):
        return tone(ms, f, wave="square", attack=1)
    chatter = mix(*((i * 22, beep(10, f)) for i, f in enumerate((1200, 1600, 1100, 2000, 1400, 1800, 2400))))
    return dict(
        move=(beep(18, 1500), 2200),
        open=(chatter, 2600),
        back=(mix((0, beep(40, 1000)), (45, beep(50, 750))), 2600),
        value=(beep(24, 2000), 2200),
        error=(mix((0, beep(90, 220)), (120, beep(130, 220))), 3400))


def pigeonholes():
    """Wooden boxes: a knock and two bright mallet notes."""
    return dict(
        move=(tone(60, 660, decay=16, partials=WOOD), 4000),
        open=(mix((0, tone(160, 523, decay=55, partials=WOOD)), (70, tone(180, 1047, decay=60, partials=WOOD))), 5200),
        back=(mix((0, tone(140, 784, decay=45, partials=WOOD)), (65, tone(160, 392, decay=60, partials=WOOD))), 4800),
        value=(tone(50, 988, decay=14, partials=WOOD), 3400),
        error=(mix((0, tone(80, 220, decay=30, partials=WOOD)), (120, tone(100, 196, decay=40, partials=WOOD))), 5600))


def jotter():
    """A stylus on a small organizer: taps and a thin piezo beeper."""
    tap = noise(14, 1200, 6000, seed=41, attack=1, decay=3)
    return dict(
        move=(mix((0, tap), (0, tone(20, 2100, decay=5))), 3600),
        open=(mix((0, tone(55, 1976, wave="square")), (70, tone(70, 2637, wave="square"))), 2000),
        back=(mix((0, tone(55, 2637, wave="square")), (70, tone(70, 1976, wave="square"))), 2000),
        value=(tone(30, 2960, wave="square", attack=1), 1800),
        error=(mix((0, tone(70, 988, wave="square")), (100, tone(70, 988, wave="square")),
                   (200, tone(70, 988, wave="square"))), 2200),
        extra1=(mix((0, tap), (55, noise(14, 900, 4500, seed=42, attack=1, decay=3))), 4000))


def chirp(ms, a, b, wobble=0, rate=0, seed=0):
    """A bird's note: a slide with a fast warble on it."""
    out, phase = silence(ms), seed * 0.37
    n = len(out)
    for i in range(n):
        f = a * (b / a) ** (i / n) * (1 + wobble * math.sin(2 * math.pi * rate * i / RATE))
        phase += f / RATE
        out[i] = math.sin(2 * math.pi * phase) + 0.18 * math.sin(4 * math.pi * phase)
    return shape(out, 8, None) if n < RATE // 10 else shape(out, 12, ms * 0.6)


def of(path):
    """A look's own maker of sounds, by its path under tools/."""
    spec = importlib.util.spec_from_file_location("look_own", Path(__file__).resolve().parents[1] / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def chorus():
    """Dawn Chorus's own detent click and bird calls (tools/chorus/sounds.py)."""
    own = of("chorus/sounds.py")

    def call(name):
        return own.chirp(own.CALLS[name])
    return dict(
        move=(shape(own.click(), 1), 3200),
        open=(call("goldfinch"), 4600),
        back=(call("wren"), 4200),
        value=(call("weaver"), 3000),
        error=(call("owl"), 5000),
        extra1=(shape(own.click(), 1), 4600))


def roost():
    """Starlings at dusk: wing beats and soft calls."""
    def flap(seed, ms=45):
        return noise(ms, 200, 1400, 700, seed=seed, swell=True)
    wings = mix(*((at, flap(61 + i)) for i, at in enumerate((0, 42, 80, 122, 170))))
    return dict(
        move=(flap(60, 55), 3600),
        open=(mix((0, wings[:RATE // 5]), (60, chirp(90, 2400, 3300, 0.1, 55)),
                  (170, chirp(100, 3100, 2500, 0.1, 48))), 4600),
        back=(mix((0, chirp(100, 3000, 2000, 0.08, 40)), (60, flap(66)), (110, flap(67))), 4000),
        value=(chirp(50, 2600, 3100, 0.1, 60), 2800),
        error=(mix((0, chirp(110, 1500, 1100, 0.2, 70)), (140, chirp(140, 1400, 950, 0.2, 65))), 4400))


def lookout():
    """A slide viewer: the lever goes down, the card turns, it catches."""
    # The card change is the look's own lever click (tools/lookout/make-click.py).
    lever = [v / 32767 for (v,) in struct.iter_unpack("<h", of("lookout/make-click.py").render()[44:])]

    def clack(seed, f, ms=30):
        return mix((0, noise(ms, 700, 4200, seed=seed, attack=1, decay=6)),
                   (0, tone(ms, f, decay=8, partials=WOOD)))
    return dict(
        move=(clack(71, 1500, 18), 3200),
        open=(mix((0, clack(72, 420, 45)), (110, clack(73, 640, 60)), (150, tone(120, 1760, decay=40))), 5000),
        back=(mix((0, clack(74, 640, 40)), (95, clack(75, 360, 60))), 4600),
        value=(clack(76, 2100, 20), 3000),
        error=(mix((0, clack(77, 190, 60)), (100, clack(77, 190, 60))), 5800),
        extra1=(shape(lever, 1), 5400))


def lifelist():
    """A field book: pencil ticks, pages, and a bird noted."""
    return dict(
        move=(noise(22, 1800, 6000, seed=81, attack=1, decay=5), 3200),
        open=(mix((0, chirp(80, 2000, 2900)), (100, chirp(110, 2900, 2300, 0.06, 32))), 4200),
        back=(noise(180, 500, 3800, 900, seed=82, swell=True), 3600),
        value=(mix((0, noise(18, 1500, 5000, seed=83, decay=4)), (45, noise(26, 1500, 5000, seed=84, decay=6))), 3400),
        error=(mix((0, tone(90, 262, wave="triangle", decay=50)), (120, tone(120, 233, wave="triangle", decay=60))), 4600),
        extra1=(mix((0, noise(250, 700, 2200, 6800, seed=85, swell=True)),
                    (210, noise(50, 300, 2000, seed=86, decay=10))), 4000))


LOOKS = {f.__name__: f for f in (xmbird, bladebird, birdcube, birdtext, pigeonholes, jotter, chorus, roost,
                                 lookout, lifelist)}


def sounds(look):
    """name: its samples, 16-bit."""
    return {name: level(out, peak) for name, (out, peak) in LOOKS[look]().items()}


def wav(values):
    data = struct.pack(f"<{len(values)}h", *values)
    form = struct.pack("<HHIIHH", 1, 1, RATE, RATE * 2, 2, 16)
    return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<I", 16) + form
            + b"data" + struct.pack("<I", len(data)) + data)


def write(look, out):
    out.mkdir(parents=True, exist_ok=True)
    for name, values in sounds(look).items():
        (out / f"{name}.wav").write_bytes(wav(values))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in LOOKS:
        sys.exit("usage: sounds.py LOOK OUT")
    write(sys.argv[1], Path(sys.argv[2]))
