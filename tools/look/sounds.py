#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The menu sounds of our looks (docs/FRONTENDS.md, A look's sounds), computed
from the numbers here: nothing is recorded, sampled or copied from anyone.

    sounds.py LOOK OUT     write OUT/move.wav, open.wav, ... for one look

A look with a tune (tunes.py) gets it as OUT/music.tune too.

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
    """Glass in a quiet room. The pitch of each drop settles with its size."""
    def drop(ms, hz, bend, gain=1.0):
        out = silence(ms)
        phase = 0.0
        for i in range(len(out)):
            t = i / RATE
            phase += 2 * math.pi * hz * (1 + bend * math.exp(-t * 123)) / RATE
            out[i] = gain * (math.sin(phase) + .22 * math.sin(phase * 2.007)
                             + .28 * math.sin(phase * 2.76) * math.exp(-29 * t))
        return shape(out, attack=3, decay=ms / 4.1)

    # A short impulse, a hollow sweep around the axis, then a reflection
    # as the new face comes into view. The complete turn takes 367 ms.
    sweep = tone(354, 147, 189, attack=51, decay=123,
                 partials=((1, .52), (1.024, .25), (2.06, .21), (3.04, .08)))
    return dict(
        move=(mix((0, drop(84, 684, -.24)), (12, drop(82, 1373, -.04, .24))), 4200),
        open=(mix((0, drop(206, 527, -.32)), (18, drop(300, 1088, -.09, .53)),
                  (67, drop(232, 1095, .01, .17)), (0, noise(193, 460, 1380, 530, seed=41, swell=True))), 5700),
        back=(mix((0, drop(231, 363, .32)), (19, drop(229, 735, .03, .31)),
                  (0, noise(65, 510, 3400, 1200, seed=42, decay=11))), 5000),
        value=(mix((0, drop(82, 932, .16)), (6, drop(59, 487, -.19, .64))), 3950),
        error=(mix((0, drop(168, 174, .35)), (10, drop(168, 188, .17, .72))), 5400),
        extra1=(mix((0, drop(89, 664, -.42, .63)), (0, sweep),
                    (0, noise(341, 370, 500, 1250, seed=43, swell=True)),
                    (174, drop(193, 1178, -.09, .42)), (211, drop(155, 1185, .01, .13))), 6300))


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
    """A short bubble at the pointer, with a longer glass sound for the zoom."""
    glass = ((1, 1.0), (2.02, 0.18), (3.08, 0.06))
    return dict(
        move=(mix((0, tone(46, 810, 1270, decay=13, partials=glass)),
                  (0, tone(66, 446, 530, decay=16))), 3100),
        open=(mix((0, tone(78, 576, 930, decay=22)), (22, tone(205, 934, decay=52, partials=glass)),
                  (58, tone(182, 1401, decay=42))), 4700),
        back=(mix((0, tone(98, 888, 594, decay=34, partials=glass)),
                  (46, tone(170, 468, decay=42))), 4100),
        value=(tone(70, 1120, 1240, decay=17, partials=glass), 3000),
        error=(mix((0, tone(88, 302, 277, decay=26)), (102, tone(114, 252, 235, decay=30))), 3900))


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


def egret():
    """A poster on e-ink: one exact tone, placed once. Nothing slides."""
    def dot(ms, f):
        return tone(ms, f, attack=3, decay=ms * 0.3, partials=((1, 1.0), (2, 0.1)))
    paper = noise(12, 1500, 4000, seed=251, attack=1, decay=2.5)
    return dict(
        move=(mix((0, paper), (0, dot(28, 1047))), 2600),
        open=(mix((0, dot(70, 784)), (90, dot(130, 1175))), 3400),
        back=(mix((0, dot(70, 1175)), (90, dot(130, 784))), 3200),
        value=(dot(45, 1568), 2400),
        error=(mix((0, dot(90, 262)), (140, dot(90, 262))), 4200))


def pipit():
    """A game store: a step on the carpet, a case taken off the shelf, the
    shop's own two-note door bell."""
    bell = ((1, 1.0), (2.0, 0.3), (3.0, 0.1))
    def step(seed, ms=55):
        return mix((0, noise(ms, 120, 900, seed=seed, decay=14)), (0, tone(ms, 130, 80, decay=16)))
    def case(seed):
        return mix((0, noise(10, 1200, 6000, seed=seed, attack=1, decay=2)), (0, tone(20, 620, decay=5, partials=WOOD)))
    return dict(
        move=(step(261), 3400),
        open=(mix((0, case(262)), (45, case(263)), (110, tone(280, 988, decay=110, partials=bell))), 4400),
        back=(mix((0, case(264)), (60, tone(150, 784, decay=60, partials=bell)),
                  (140, tone(220, 622, decay=90, partials=bell))), 3800),
        value=(case(265), 3200),
        error=(mix((0, tone(90, 196, wave="triangle", decay=45)), (115, tone(130, 185, wave="triangle", decay=60))), 4600))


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


def amber():
    """Amber lamps and round tiles: warm, rounded notes and a soft push."""
    warm = ((1, 1.0), (2, 0.35), (3, 0.12))
    return dict(
        move=(tone(55, 587, decay=20, partials=warm), 3600),
        open=(mix((0, tone(200, 440, decay=80, partials=warm)), (70, tone(220, 880, decay=80, partials=warm))), 4800),
        back=(mix((0, tone(150, 659, decay=55, partials=warm)), (60, tone(190, 440, decay=70, partials=warm))), 4400),
        value=(tone(60, 1175, decay=18, partials=warm), 3200),
        error=(mix((0, tone(100, 196, decay=50, partials=warm)), (130, tone(140, 165, decay=70, partials=warm))), 5200),
        extra1=(mix((0, tone(110, 260, 150, decay=40)), (0, noise(90, 200, 1500, seed=91, decay=25))), 4400))


def artbook():
    """A quiet picture book: felted notes and a heavy page."""
    felt = ((1, 1.0), (2.01, 0.2), (3.02, 0.05))
    return dict(
        move=(mix((0, tone(70, 392, decay=22, attack=4, partials=felt)), (0, noise(12, 800, 3000, seed=92, decay=3))), 3400),
        open=(mix(*((at, tone(280, f, attack=6, decay=110, partials=felt)) for at, f in ((0, 330), (45, 494)))), 4400),
        back=(mix((0, tone(180, 494, attack=6, decay=70, partials=felt)),
                  (70, tone(220, 330, attack=6, decay=90, partials=felt))), 4000),
        value=(tone(70, 740, attack=4, decay=24, partials=felt), 2800),
        error=(mix((0, tone(130, 147, decay=70, partials=felt)), (150, tone(170, 139, decay=90, partials=felt))), 5400),
        extra1=(mix((0, noise(240, 300, 900, 3600, seed=93, swell=True)),
                    (200, noise(50, 100, 700, seed=94, decay=12))), 3800))


def familiar():
    """A small toy: round bright blips."""
    def blip(ms, a, b=None):
        return tone(ms, a, b, wave="triangle", decay=ms * 0.45)
    return dict(
        move=(blip(40, 1047), 3400),
        open=(mix((0, blip(80, 784)), (65, blip(80, 1047)), (130, blip(160, 1568))), 4600),
        back=(mix((0, blip(80, 1047)), (70, blip(150, 698))), 4200),
        value=(blip(50, 880, 1320), 3200),
        error=(mix((0, blip(100, 262, 220)), (130, blip(140, 233, 196))), 5200))


def nightjar():
    """Lights in the dark: slow airy tones, and the bird's churr."""
    def churr(ms, f, pulses=34):
        out = tone(ms, f, attack=15, partials=((1, 1.0), (2, 0.15)))
        return [v * (0.55 + 0.45 * math.sin(2 * math.pi * pulses * i / RATE)) for i, v in enumerate(out)]
    pair = ((1, 1.0), (1.004, 0.8), (2.5, 0.12))
    return dict(
        move=(tone(90, 660, decay=35, attack=8, partials=pair), 2800),
        open=(mix((0, tone(380, 330, attack=40, decay=200, partials=pair)),
                  (90, tone(290, 990, attack=20, decay=120, partials=pair))), 4200),
        back=(tone(320, 660, 330, attack=25, decay=170, partials=pair), 3800),
        value=(tone(80, 990, decay=30, attack=6, partials=pair), 2400),
        error=(churr(350, 185, 24), 4800))


def warbler():
    """An old player's keys and a warbler singing."""
    def key(seed, f):
        return mix((0, noise(16, 500, 3500, seed=seed, decay=3)), (0, tone(18, f, decay=5, partials=WOOD)))
    return dict(
        move=(key(95, 900), 3400),
        open=(mix((0, chirp(75, 3200, 4300, 0.09, 50)), (85, chirp(75, 3000, 4500, 0.09, 50)),
                  (170, chirp(160, 4600, 3400, 0.12, 34))), 4200),
        back=(mix((0, chirp(90, 4200, 3100, 0.08, 45)), (110, chirp(130, 3300, 2500, 0.06, 40))), 3800),
        value=(key(96, 1700), 3000),
        error=(mix((0, key(97, 300)), (110, key(98, 260))), 5600))


def wheelbird():
    """A thumb on a wheel: a small dry tick, and clear short notes."""
    def tick(seed, ms=7):
        return mix((0, noise(ms, 1800, 7000, seed=seed, attack=1, decay=1.5)), (0, tone(ms, 2450, decay=2)))
    clear = ((1, 1.0), (3, 0.1))
    return dict(
        move=(tick(99), 2800),
        open=(mix((0, tick(100)), (25, tone(120, 1245, decay=40, partials=clear))), 3600),
        back=(mix((0, tick(101)), (25, tone(120, 831, decay=40, partials=clear))), 3600),
        value=(mix((0, tick(102)), (35, tick(103))), 3000),
        error=(mix((0, tone(80, 415, wave="triangle", decay=40)), (110, tone(100, 415, wave="triangle", decay=50))), 4200))


def bowerbird():
    """An early desktop: a mouse click, a window that opens, a soft bonk."""
    def fm(ms, f, decay):
        return tone(ms, f, decay=decay, partials=((1, 1.0), (2, 0.5), (3, 0.33), (7, 0.08)))
    return dict(
        move=(mix((0, noise(6, 1000, 5000, seed=104, attack=1, decay=1.5)),
                  (28, noise(6, 1000, 4000, seed=105, attack=1, decay=1.5))), 3400),
        open=(mix(*((i * 38, fm(120, f, 40)) for i, f in enumerate((349, 440, 523, 698)))), 3800),
        back=(mix(*((i * 38, fm(110, f, 35)) for i, f in enumerate((698, 523, 349)))), 3600),
        value=(fm(45, 1397, 14), 2600),
        error=(fm(260, 175, 100), 5600))


def dipper():
    """Water: a drop for a step, a swell as a panel comes out and as it sinks."""
    wet = ((1, 1.0), (2.0, 0.12))
    return dict(
        move=(tone(45, 520, 1150, decay=16, partials=wet), 3400),
        open=(mix((0, tone(170, 240, 620, attack=25, decay=80, partials=wet)),
                  (110, tone(70, 820, 1500, decay=22, partials=wet))), 4600),
        back=(mix((0, tone(180, 620, 210, attack=15, decay=75, partials=wet)),
                  (130, tone(50, 430, 760, decay=16, partials=wet))), 4200),
        value=(tone(35, 900, 1700, decay=11, partials=wet), 2800),
        error=(mix((0, tone(90, 230, 150, decay=45)), (110, tone(130, 200, 120, decay=60))), 4800))


def cockatoo():
    """A friendly bird and wooden toys: soft pops and little whistles."""
    def pop(seed, f):
        return mix((0, noise(8, 600, 2500, seed=seed, decay=2)), (0, tone(32, f, f * 1.25, decay=10)))
    def whistle(ms, a, b):
        return tone(ms, a, b, attack=6, decay=ms * 0.5, partials=((1, 1.0), (2, 0.12)))
    def tune(step, ms, notes, rise):
        return mix(*((i * step, whistle(ms, f, f * rise)) for i, f in enumerate(notes)))
    return dict(
        move=(pop(110, 520), 3000),
        open=(tune(50, 80, (700, 880, 1050), 1.4), 4200),
        back=(mix((0, whistle(55, 1100, 800)), (55, whistle(90, 880, 520))), 3800),
        value=(pop(111, 780), 3000),
        error=(mix((0, whistle(70, 420, 330)), (80, whistle(100, 330, 392))), 3600),
        extra1=(mix((0, whistle(70, 880, 1320)), (70, whistle(120, 1320, 1175))), 3800),
        extra2=(tune(32, 48, (523, 659, 784, 1047, 1319), 1.15), 3600),
        extra3=(mix((0, pop(112, 400)), (75, whistle(80, 700, 1400))), 3600),
        extra4=(tune(55, 60, (784, 988, 880, 1175), 1.03), 3600))


def shearwater():
    """A seabird's shelf: a skim of air for each cover, soft wooden knocks."""
    def skim(seed, ms, a, b):
        return noise(ms, 500, a, b, seed=seed, swell=True)
    return dict(
        move=(mix((0, skim(131, 55, 1500, 4200)), (30, tone(30, 700, decay=8, partials=WOOD))), 3600),
        open=(mix((0, skim(132, 220, 900, 5200)), (130, tone(190, 784, decay=80, partials=BELL))), 4600),
        back=(mix((0, skim(133, 200, 5200, 900)), (120, tone(160, 392, decay=60, partials=WOOD))), 4200),
        value=(tone(55, 1047, decay=18, partials=WOOD), 3000),
        error=(mix((0, tone(80, 165, decay=40, partials=WOOD)), (120, tone(120, 147, decay=60, partials=WOOD))), 5600))


def albatross():
    """An accordion: a short reed note for each fold, a breath of bellows."""
    reed = ((1, 1.0), (2, 0.5), (3, 0.3), (4, 0.15), (5, 0.08))
    def note(ms, f, decay):
        return mix((0, tone(ms, f, attack=8, decay=decay, partials=reed)),
                   (0, tone(ms, f * 1.008, attack=8, decay=decay, partials=reed)))
    return dict(
        move=(note(60, 523, 22), 2800),
        open=(mix((0, note(130, 392, 70)), (65, note(130, 494, 70)), (130, note(200, 587, 90))), 4200),
        back=(mix((0, note(130, 587, 60)), (75, note(200, 392, 90))), 3800),
        value=(note(70, 784, 26), 2600),
        error=(mix((0, note(90, 185, 50)), (120, note(140, 175, 70))), 4600))


def condor():
    """A very large bird and very large letters: low, broad, unhurried."""
    broad = ((1, 1.0), (2, 0.5), (3, 0.2), (4, 0.08))
    return dict(
        move=(tone(90, 220, 165, decay=35, partials=broad), 4400),
        open=(mix((0, tone(300, 147, attack=10, decay=130, partials=broad)),
                  (60, tone(300, 294, attack=10, decay=130, partials=broad))), 5600),
        back=(mix((0, tone(180, 220, attack=8, decay=80, partials=broad)),
                  (80, tone(230, 147, attack=8, decay=110, partials=broad))), 5200),
        value=(tone(70, 392, decay=28, partials=broad), 4000),
        error=(mix((0, tone(140, 98, decay=90, partials=broad)), (170, tone(200, 98, decay=120, partials=broad))), 6000))


def halcyon():
    """A calm sea and an island that grows: slow swells and a clear note."""
    calm = ((1, 1.0), (2, 0.12))
    return dict(
        move=(tone(80, 494, decay=35, attack=12, partials=calm), 3000),
        open=(mix((0, noise(380, 150, 500, 1600, seed=111, swell=True)),
                  (40, tone(340, 370, 554, attack=90, decay=200, partials=calm))), 4200),
        back=(mix((0, noise(320, 150, 1600, 400, seed=112, swell=True)),
                  (0, tone(300, 554, 370, attack=50, decay=150, partials=calm))), 3800),
        value=(tone(70, 740, attack=8, decay=26, partials=calm), 2600),
        error=(mix((0, tone(150, 185, attack=20, decay=90, partials=calm)),
                   (170, tone(210, 175, attack=20, decay=120, partials=calm))), 4600))


def treecreeper():
    """A garden with a bonsai: dry wood and a small wind chime."""
    chime = ((1, 1.0), (2.93, 0.3), (5.1, 0.1))
    def twig(seed):
        return mix((0, noise(10, 1500, 4500, seed=seed, decay=2)), (0, tone(30, 830, decay=7, partials=WOOD)))
    return dict(
        move=(twig(121), 3400),
        open=(mix(*((at, tone(230, f, decay=80, partials=chime)) for at, f in ((0, 1319), (55, 1760), (125, 1568)))), 3600),
        back=(mix((0, twig(122)), (40, tone(220, 988, decay=80, partials=chime))), 3600),
        value=(twig(123), 2800),
        error=(mix((0, tone(70, 247, decay=25, partials=WOOD)), (100, tone(90, 220, decay=35, partials=WOOD))), 5200))


def tern():
    """Columns gliding past, and a sea bird's sharp call."""
    return dict(
        move=(tone(35, 1397, 1245, decay=14), 3000),
        open=(mix((0, chirp(90, 2600, 3700, 0.12, 80)), (110, chirp(120, 3900, 2700, 0.1, 70))), 4000),
        back=(chirp(170, 3200, 1900, 0.1, 65), 3600),
        value=(tone(45, 1865, decay=16), 2800),
        error=(mix((0, chirp(100, 1700, 1200, 0.25, 90)), (130, chirp(150, 1500, 1000, 0.25, 85))), 4400),
        extra1=(mix((0, noise(170, 500, 1200, 4200, seed=131, swell=True)),
                    (130, tone(30, 1568, decay=9))), 3600))


def bellbird():
    """An arena: a relay behind the scoreboard, a small crowd, a horn."""
    brass = ((1, 1.0), (2, 0.6), (3, 0.4), (4, 0.22), (5, 0.12))
    def crowd(ms, seed):
        # Many voices: two bands of noise that swell and fall, ours from numbers.
        return mix((0, noise(ms, 300, 1100, 1700, seed=seed, swell=True)),
                   (0, noise(ms, 900, 2600, 2000, seed=seed + 1, swell=True)))
    relay = noise(9, 1500, 5500, seed=141, attack=1, decay=2)
    return dict(
        move=(mix((0, relay), (0, tone(30, 990, decay=7, partials=WOOD))), 3000),
        open=(mix((0, crowd(390, 142)), (0, tone(90, 392, attack=6, partials=brass)),
                  (95, tone(200, 523, attack=6, decay=110, partials=brass))), 4200),
        back=(mix((0, tone(90, 160, 95, decay=30)), (105, tone(130, 130, 80, decay=40)),
                  (0, noise(14, 200, 1800, seed=144, decay=4))), 4800),
        value=(mix((0, relay), (28, tone(45, 1480, decay=12, partials=WOOD))), 3000),
        error=(tone(300, 147, wave="square", attack=4, partials=((1, 1.0), (1.02, 0.8))), 3400))


def nightingale():
    """A night sky: a music box's small notes, far apart."""
    box = ((1, 1.0), (4.0, 0.16), (6.9, 0.04))

    def note(ms, f, decay):
        return tone(ms, f, attack=3, decay=decay, partials=box)
    return dict(
        move=(note(75, 1319, 22), 2600),
        open=(mix((0, note(240, 880, 80)), (55, note(240, 1319, 80)), (115, note(270, 1760, 90))), 4200),
        back=(mix((0, note(220, 1319, 75)), (70, note(250, 880, 90))), 3600),
        value=(note(60, 1976, 18), 2400),
        error=(mix((0, note(150, 440, 50)), (120, note(170, 415, 60))), 3800))


def swift():
    """Street stickers: a marker's flick, a sticker slapped on, a board's pop."""
    def slap(seed, ms=38):
        return mix((0, noise(ms, 500, 5200, seed=seed, attack=1, decay=7)), (0, tone(ms, 210, 120, decay=12)))
    punch = ((1, 1.0), (2, 0.45), (3, 0.2))
    return dict(
        move=(mix((0, noise(16, 2200, 7500, seed=111, attack=1, decay=4)), (0, tone(30, 740, 1180, decay=9))), 3300),
        open=(mix((0, slap(112)), (30, tone(110, 440, 880, wave="triangle", decay=55, partials=punch)),
                  (100, tone(130, 1320, decay=45, partials=punch))), 4800),
        back=(mix((0, slap(113, 30)), (25, tone(150, 880, 330, wave="triangle", decay=55, partials=punch))), 4300),
        value=(mix((0, noise(14, 1800, 6000, seed=114, attack=1, decay=3)), (34, tone(40, 1568, decay=12))), 3000),
        error=(mix((0, tone(90, 196, wave="square", decay=40)), (115, tone(130, 147, wave="square", decay=60))), 3600),
        # the next sticker off the pile: a peel, then its edge lifting
        extra1=(mix((0, noise(110, 900, 2500, 7000, seed=115, attack=8, swell=True)),
                    (100, tone(40, 1244, 1660, decay=12))), 3800))


def phoebe():
    """Magic on a small bird's wing: glass bells, chimes running upward, a
    breath of sparkle."""
    bell = ((1, 1.0), (2.0, 0.35), (3.01, 0.18), (4.2, 0.08))
    def chime(ms, f, decay):
        return tone(ms, f, attack=2, decay=decay, partials=bell)
    def run(step, ms, notes, decay):
        return mix(*((i * step, chime(ms, f, decay)) for i, f in enumerate(notes)))
    def dust(at, ms, seed):
        return (at, noise(ms, 5000, 11000, seed=seed, swell=True))
    return dict(
        move=(chime(60, 2093, 22), 2600),
        open=(mix((0, run(45, 190, (1047, 1319, 1568, 2093), 70)), dust(60, 200, 141)), 4200),
        back=(run(55, 170, (1568, 1175, 880), 60), 3800),
        value=(run(30, 80, (1760, 2349), 24), 2800),
        error=(mix((0, chime(130, 392, 50)), (120, chime(200, 370, 80))), 4400))


def lyrebird():
    """The bird that copies what it hears: a small synth pluck, two bird notes
    and a camera's shutter."""
    pluck = ((1, 1.0), (2, 0.3), (3, 0.15))
    shutter = mix((0, noise(9, 1500, 6000, seed=141, attack=1, decay=2)),
                  (34, noise(14, 900, 5000, seed=142, attack=1, decay=3)))
    return dict(
        move=(tone(45, 784, 760, wave="triangle", decay=14, partials=pluck), 3200),
        open=(mix((0, tone(110, 659, decay=45, partials=pluck)), (70, chirp(110, 2100, 3100, 0.07, 36))), 4200),
        back=(mix((0, chirp(80, 2800, 1900, 0.07, 36)), (70, tone(150, 440, decay=55, partials=pluck))), 3800),
        value=(shutter, 3000),
        error=(mix((0, tone(90, 233, wave="triangle", decay=45)), (115, tone(130, 196, wave="triangle", decay=60))), 4800))


def magpie():
    """A magpie in a nest of bright things: wooden hops, chatter, and a glint."""
    glint = ((1, 1.0), (2.76, 0.3), (5.4, 0.1))
    def chak(seed, ms=28):
        return mix((0, noise(ms, 900, 3800, seed=seed, decay=7)), (0, tone(ms, 620, 500, decay=9, partials=WOOD)))
    return dict(
        move=(chak(141), 3200),
        open=(mix((0, chak(142)), (60, tone(180, 988, decay=60, partials=glint)), (120, tone(200, 1319, decay=75, partials=glint))), 4000),
        back=(mix((0, tone(140, 1175, decay=45, partials=glint)), (55, chak(143)), (90, chak(144))), 3800),
        value=(chak(145, 22), 2800),
        error=(mix((0, chak(146, 60)), (110, chak(147, 90))), 4600),
        extra2=(mix(*((at, tone(220, f, decay=80, partials=glint)) for at, f in ((0, 1319), (60, 1568), (120, 1976), (180, 2637)))), 4400))


def fantail():
    """Card strips: a soft flick as the fan turns, a riffle as it opens."""
    return dict(
        move=(mix((0, noise(28, 2200, 6500, seed=141)), (0, tone(20, 520, decay=8))), 2800),
        open=(mix(*((i * 26, noise(30, 1400 + 350 * i, 5200 + 350 * i, seed=142 + i)) for i in range(5))), 3800),
        back=(mix(*((i * 26, noise(30, 2800 - 350 * i, 6600 - 350 * i, seed=150 + i)) for i in range(4))), 3400),
        value=(mix((0, noise(22, 3000, 7000, seed=160)), (0, tone(40, 880, decay=12))), 2800),
        error=(mix((0, noise(60, 300, 900, seed=161)), (110, noise(80, 250, 700, seed=162))), 4200))

def roller():
    """A pinball table: a lamp's tick, a bumper's ping, a flipper's clack."""
    bell = ((1, 1.0), (2.76, 0.5), (5.4, 0.2))
    return dict(
        move=(mix((0, noise(6, 1800, 5200, seed=171, attack=1, decay=2)), (0, tone(50, 1244, decay=14, partials=bell))), 2900),
        open=(mix((0, tone(140, 1046, decay=40, partials=bell)), (55, tone(160, 1568, decay=50, partials=bell)),
                  (110, tone(180, 2093, decay=55, partials=bell))), 4200),
        back=(mix((0, noise(30, 300, 2200, seed=172, attack=1, decay=8)), (0, tone(60, 180, 120, decay=20))), 4200),
        value=(tone(60, 1760, decay=16, partials=bell), 2800),
        error=(mix((0, tone(90, 110, wave="triangle", decay=40)), (110, tone(130, 98, wave="triangle", decay=55))), 5200))


def linnet():
    """A journal of pressed flowers: dry petals, a page, and small plucked notes."""
    pluck = ((1, 1.0), (2.0, 0.22), (5.4, 0.04))

    def petal(seed):
        return noise(16, 2200, 5500, seed=seed, attack=2, decay=4)
    return dict(
        move=(mix((0, petal(141)), (0, tone(30, 1175, decay=8, partials=pluck))), 2200),
        open=(mix(*((at, tone(260, f, attack=4, decay=85, partials=pluck))
                    for at, f in ((0, 784), (65, 988), (130, 1319)))), 3600),
        back=(mix((0, tone(180, 988, attack=4, decay=60, partials=pluck)),
                  (70, tone(230, 659, attack=4, decay=85, partials=pluck))), 3200),
        value=(tone(60, 1568, decay=18, partials=pluck), 2200),
        error=(mix((0, tone(100, 294, decay=45, partials=pluck)), (120, tone(130, 262, decay=60, partials=pluck))), 4200),
        extra1=(mix((0, noise(260, 500, 1400, 5200, seed=142, swell=True)),
                    (205, noise(45, 400, 2400, seed=143, decay=9))), 3400))


def duckling():
    """For a child of 2 to 4: round wooden notes with a soft start, and a small peep. All quiet."""
    wood = ((1, 1.0), (2, 0.12), (4, 0.04))
    def note(f, ms=140, decay=55):
        return tone(ms, f, decay=decay, attack=10, partials=wood)
    peep = tone(70, 1500, 2100, attack=15, decay=40)
    return dict(
        move=(note(523), 2600),
        open=(mix((0, note(523, 150, 60)), (80, note(659, 150, 60)), (160, note(784, 180, 75))), 3000),
        back=(mix((0, note(659, 150, 55)), (90, note(523, 180, 75))), 2800),
        value=(note(659), 2400),
        error=(note(392, 220, 90), 2600),
        extra1=(mix((0, peep), (110, peep)), 2200))


def turnstone():
    """A train: wheels over a rail joint, the door's two notes, a low horn."""
    def joint(seed):
        return mix((0, noise(34, 120, 900, seed=seed, decay=9)), (0, tone(40, 130, 80, decay=12)))

    def note(hz, ms=200):
        return tone(ms, hz, decay=90, partials=((1, 1.0), (2, 0.2)))

    return dict(
        move=(mix((0, joint(3)), (62, joint(4))), 2800),
        open=(mix((0, note(659, 180)), (150, note(880, 250))), 2800),
        back=(mix((0, note(880, 160)), (130, note(659, 250))), 2600),
        value=(joint(5), 2400),
        error=(tone(300, 196, wave="triangle", attack=20, decay=200,
                    partials=((1, 1.0), (1.5, 0.7))), 2400))


def hummingbird():
    """A charm bracelet: small metal charms touching each other."""
    silver = ((1, 1.0), (2.41, 0.45), (4.12, 0.2), (6.3, 0.07))

    def clink(ms, f, fall):
        return tone(ms, f, attack=1, decay=fall, partials=silver)
    return dict(
        move=(mix((0, clink(70, 2093, 18)), (24, clink(60, 2637, 14))), 3000),
        open=(mix(*((at, clink(220, f, 75)) for at, f in ((0, 1319), (45, 1661), (90, 1976), (135, 2637)))), 4600),
        back=(mix((0, clink(150, 1976, 45)), (55, clink(180, 1319, 60))), 4000),
        value=(clink(55, 3136, 14), 2800),
        error=(mix((0, tone(90, 392, decay=40, partials=WOOD)), (115, tone(120, 330, decay=60, partials=WOOD))), 4800),
        extra1=(mix(*((at, clink(90, f, 20)) for at, f in ((0, 2349), (34, 3136), (92, 2794)))), 3400))


def shrike():
    """Action anime: a blade's ring, a swish of air and a hit that lands."""
    edge = ((1, 1.0), (2.41, 0.5), (3.93, 0.3), (6.1, 0.1))
    thud = tone(90, 150, 55, decay=28)

    def swish(ms, a, b, seed):
        return noise(ms, a // 4, a, b, seed=seed, swell=True)
    return dict(
        move=(mix((0, swish(40, 3000, 7000, 101)), (8, tone(40, 1480, decay=10, partials=edge))), 3400),
        open=(mix((0, swish(90, 1500, 7500, 102)), (60, thud), (60, tone(240, 2093, decay=90, partials=edge))), 6000),
        back=(mix((0, swish(130, 6000, 900, 103)), (90, tone(110, 185, 90, decay=35))), 4400),
        value=(tone(60, 2794, decay=16, partials=edge), 2600),
        error=(mix((0, thud), (110, tone(140, 110, 70, wave="triangle", decay=60))), 5600),
        extra1=(swish(220, 700, 6500, 104), 3800))


def finch():
    """A small cafe: china touched with a spoon, a pour and a little bird."""
    china = ((1, 1.0), (2.32, 0.28), (4.25, 0.08))
    return dict(
        move=(tone(55, 1568, decay=17, partials=china), 2600),
        open=(mix((0, tone(170, 1175, decay=60, partials=china)), (65, tone(180, 1760, decay=65, partials=china))), 3600),
        back=(mix((0, tone(150, 1480, decay=50, partials=china)), (60, tone(180, 988, decay=65, partials=china))), 3400),
        value=(mix((0, chirp(55, 2500, 3300, 0.08, 45))), 2400),
        error=(mix((0, tone(90, 392, decay=35, partials=china)), (120, tone(130, 349, decay=50, partials=china))), 4400))

def weaver():
    """A drawing office: a pencil's tick, compasses swung open and shut, a
    stamp, and the weaver bird's dry chatter."""
    return dict(
        move=(mix((0, noise(28, 1800, 5200, seed=201, attack=1, decay=9)), (0, tone(26, 1760, decay=7))), 3000),
        open=(mix((0, noise(150, 900, 2200, end=6000, seed=202, swell=True)), (140, tone(40, 1320, decay=10))), 3400),
        back=(mix((0, noise(130, 900, 6000, end=1800, seed=203, swell=True)), (120, tone(40, 880, decay=10))), 3200),
        value=(mix((0, noise(10, 2000, 6000, seed=204, attack=1, decay=5)), (28, noise(14, 2400, 7000, seed=205, attack=1, decay=5))), 3200),
        error=(mix((0, tone(60, 196, decay=18)), (0, noise(20, 200, 900, seed=206, decay=8))), 4600),
        extra1=(mix(*((i * 30, tone(22, 2200 + 220 * (i % 2), 1800, decay=7)) for i in range(3))), 2000))


def nuthatch():
    """A vending machine: a key's beep, a packet's thud into the tray, the coil,
    and the nuthatch's own two-note call."""
    return dict(
        move=(tone(28, 1568, decay=9, wave="triangle"), 2000),
        open=(mix((0, tone(36, 1175, wave="triangle", decay=14)), (60, noise(70, 120, 700, seed=211, attack=1, decay=18)),
                  (60, tone(70, 130, 90, decay=22))), 4600),
        back=(mix(*((i * 22, noise(14, 1100 + 260 * i, 3800 + 260 * i, seed=212 + i, decay=5)) for i in range(5))), 3000),
        value=(mix((0, tone(26, 2093, decay=8, wave="triangle")), (40, tone(26, 2637, decay=8, wave="triangle"))), 2000),
        error=(mix((0, tone(80, 220, wave="square", decay=60)), (110, tone(100, 196, wave="square", decay=70))), 2200),
        extra1=(mix((0, tone(60, 2350, 2500, decay=30)), (85, tone(60, 2350, 2500, decay=30))), 1500))


def jay():
    """A newspaper: a finger on the page, a sheet shaken open and folded
    shut, a red pencil, and a page flicked over sideways."""
    return dict(
        move=(mix((0, noise(30, 900, 3200, seed=221, decay=10)), (0, tone(24, 240, 180, decay=8))), 2800),
        open=(mix((0, noise(130, 700, 3000, end=7500, seed=222, swell=True)), (90, noise(50, 2000, 8000, seed=223, decay=14))), 3800),
        back=(mix((0, noise(120, 700, 6500, end=2000, seed=224, swell=True)), (110, noise(30, 300, 1800, seed=225, decay=8))), 3600),
        value=(mix((0, noise(24, 1800, 4600, seed=226, swell=True)), (34, noise(30, 1800, 4600, seed=227, swell=True))), 2600),
        error=(mix((0, noise(70, 250, 900, seed=228, decay=22)), (110, noise(90, 220, 800, seed=229, decay=30))), 4400),
        extra1=(mix((0, noise(90, 800, 1800, end=4200, seed=230, swell=True)), (80, noise(16, 1500, 4000, seed=231, decay=6))), 2600))


def tumbler():
    """A fairground wheel at dusk: a ratchet's click and the wheel going round
    with a little organ."""
    pipe = ((1, 1.0), (2, 0.4), (3, 0.15))
    return dict(
        move=(mix((0, noise(8, 1200, 4200, seed=241, attack=1, decay=3)), (0, tone(30, 740, decay=10))), 2600),
        open=(mix((0, tone(60, 523, attack=6, partials=pipe)), (60, tone(60, 659, attack=6, partials=pipe)),
                  (120, tone(150, 784, attack=6, decay=60, partials=pipe))), 3200),
        back=(mix((0, tone(60, 784, attack=6, partials=pipe)), (60, tone(60, 659, attack=6, partials=pipe)),
                  (120, tone(150, 523, attack=6, decay=60, partials=pipe))), 3200),
        value=(tone(60, 1047, attack=4, decay=22, partials=pipe), 2400),
        error=(mix((0, tone(80, 233, decay=40, partials=pipe)), (100, tone(120, 185, decay=50, partials=pipe))), 4200))


def goldcrest():
    """Wooden boxes, one in another: a knock, a lid off, a lid on, and the
    very high thin call of the smallest bird."""
    wood = ((1, 1.0), (2.4, 0.35), (4.1, 0.12))
    return dict(
        move=(mix((0, tone(34, 660, decay=9, partials=wood)), (0, noise(5, 900, 3000, seed=181, attack=1, decay=2))), 3200),
        open=(mix((0, tone(50, 523, decay=14, partials=wood)), (45, tone(60, 784, decay=18, partials=wood)),
                  (90, tone(90, 1175, decay=28, partials=wood))), 4000),
        back=(mix((0, tone(50, 784, decay=14, partials=wood)), (50, tone(100, 392, decay=30, partials=wood)),
                  (50, noise(16, 300, 1600, seed=182, attack=1, decay=5))), 4000),
        value=(tone(50, 988, decay=14, partials=wood), 2900),
        error=(mix((0, tone(70, 180, decay=22, partials=wood)), (100, tone(90, 160, decay=30, partials=wood))), 5200),
        extra1=(mix((0, tone(35, 5200, 5600, decay=14)), (60, tone(35, 5200, 5600, decay=14))), 1600))


def crossbill():
    """A puzzle at the kitchen table: a tile set down, a pencil, and the bird's
    dry double call."""
    tile_ = ((1, 1.0), (2.8, 0.3), (5.2, 0.1))
    return dict(
        move=(mix((0, tone(22, 940, decay=5, partials=tile_)), (0, noise(4, 2000, 5000, seed=191, attack=1, decay=1))), 2900),
        open=(mix((0, tone(30, 700, decay=8, partials=tile_)), (55, tone(30, 880, decay=8, partials=tile_)),
                  (110, tone(55, 1175, decay=16, partials=tile_))), 3900),
        back=(mix((0, tone(30, 880, decay=8, partials=tile_)), (55, tone(60, 587, decay=18, partials=tile_))), 3900),
        value=(mix((0, noise(26, 2500, 6500, seed=192, attack=4, decay=9)),
                   (34, noise(30, 2000, 5500, seed=193, attack=4, decay=11))), 2600),
        error=(mix((0, tone(60, 220, decay=20, partials=tile_)), (95, tone(80, 196, decay=28, partials=tile_))), 5000),
        extra1=(mix((0, tone(40, 3500, 2900, decay=13)), (70, tone(40, 3500, 2900, decay=13))), 1700))


def robin():
    """A garden through the year: a robin's short notes, a small bell and a soft
    step on the path."""
    return dict(
        move=(mix((0, noise(12, 900, 3200, seed=151, attack=1, decay=3)),
                  (0, tone(30, 1175, decay=8, partials=WOOD))), 2800),
        open=(mix((0, chirp(85, 2900, 4100, 0.1, 55)), (100, chirp(70, 3600, 3000, 0.14, 70)),
                  (175, chirp(120, 3200, 4400, 0.08, 45))), 3900),
        back=(mix((0, chirp(80, 3900, 3000, 0.1, 60)), (95, chirp(140, 3300, 2300, 0.08, 40))), 3500),
        value=(tone(120, 2093, decay=40, partials=BELL), 2600),
        error=(mix((0, tone(80, 311, decay=30, partials=WOOD)), (110, tone(110, 262, decay=40, partials=WOOD))), 4800))


def kestrel():
    """An instrument panel: short dry blips."""
    def blip(ms, f):
        return tone(ms, f, attack=1, partials=((1, 1.0), (3, 0.2)))
    return dict(
        move=(blip(12, 1850), 2600),
        open=(mix((0, blip(28, 1230)), (45, blip(28, 1640)), (90, blip(55, 2460))), 3400),
        back=(mix((0, blip(30, 1640)), (50, blip(60, 1095))), 3200),
        value=(blip(22, 2190), 2400),
        error=(mix((0, tone(80, 310, wave="square", attack=1)), (120, tone(120, 310, wave="square", attack=1))), 3000))


def kingfisher():
    """Glass and water: bubbles rise, a tile pops, a clear ring."""
    def bubble(ms, a, b):
        return tone(ms, a, b, attack=4, decay=ms * 0.5)
    ring = ((1, 1.0), (2.4, 0.2), (4.1, 0.08))
    return dict(
        move=(bubble(50, 480, 1100), 3400),
        open=(mix((0, bubble(60, 300, 900)), (55, tone(230, 1480, decay=80, partials=ring))), 4400),
        back=(mix((0, bubble(80, 1000, 380)), (60, bubble(120, 620, 250))), 4200),
        value=(bubble(40, 800, 1500), 3000),
        error=(mix((0, bubble(110, 300, 170)), (130, bubble(160, 260, 140))), 5400))


def lorikeet():
    """A small bright parrot: clean chirps, one colour each."""
    return dict(
        move=(chirp(28, 2300, 2900), 2800),
        open=(mix((0, chirp(70, 1800, 2700)), (75, chirp(90, 2700, 3600, 0.06, 55))), 4000),
        back=(mix((0, chirp(70, 3000, 2200)), (75, chirp(90, 2200, 1600))), 3600),
        value=(chirp(45, 2500, 3300), 2800),
        error=(mix((0, chirp(100, 1300, 950, 0.3, 110)), (130, chirp(140, 1200, 800, 0.3, 100))), 4400))


def owlet():
    """Rain on the window, and the owl on the sill."""
    def drop(seed, f):
        return mix((0, noise(8, 1500, 6000, seed=seed, decay=1.5)), (2, tone(30, f, f * 1.5, decay=9)))
    def hoot(ms, f):
        return tone(ms, f, f * 0.94, attack=35, partials=((1, 1.0), (2, 0.08)))
    return dict(
        move=(drop(141, 900), 3000),
        open=(mix((0, hoot(120, 520)), (160, hoot(230, 466))), 4600),
        back=(mix((0, drop(142, 1200)), (70, drop(143, 800)), (150, drop(144, 600))), 3600),
        value=(drop(145, 1400), 2800),
        error=(mix((0, hoot(130, 330)), (165, hoot(220, 294))), 5200))


def tanager():
    """Big bright tiles that pop."""
    def pop(ms, a, b):
        return mix((0, noise(6, 800, 4000, seed=int(a), decay=1.5)), (0, tone(ms, a, b, decay=ms * 0.35)))
    return dict(
        move=(pop(40, 700, 1050), 3600),
        open=(mix((0, pop(60, 523, 1046)), (60, pop(90, 784, 1568)), (125, tone(180, 1568, decay=70))), 4600),
        back=(mix((0, pop(60, 1046, 523)), (65, pop(110, 700, 350))), 4200),
        value=(pop(45, 1000, 1500), 3200),
        error=(mix((0, pop(100, 260, 180)), (130, pop(140, 230, 150))), 5600))


def violetear():
    """Thin violet boxes: short synth blips."""
    def synth(ms, a, b=None):
        one = tone(ms, a, b, wave="square", attack=2, decay=ms * 0.5)
        two = tone(ms, a * 1.006, (b or a) * 1.006, wave="triangle", attack=2, decay=ms * 0.5)
        return [0.35 * x + y for x, y in zip(one, two)]
    return dict(
        move=(synth(30, 988), 2600),
        open=(mix((0, synth(70, 659)), (55, synth(70, 988)), (110, synth(150, 1319))), 3600),
        back=(mix((0, synth(70, 988)), (60, synth(150, 659, 622))), 3400),
        value=(synth(45, 1319, 1480), 2400),
        error=(mix((0, synth(90, 196)), (120, synth(160, 185))), 4200))


def skylark():
    """A lark high up: short clear whistles that climb, and a soft open air."""
    return dict(
        move=(chirp(45, 3300, 4200, 0.06, 60), 2000),
        open=(mix((0, chirp(70, 2600, 3500, 0.1, 40)), (75, chirp(70, 3100, 4100, 0.1, 45)),
                  (150, chirp(130, 3600, 4800, 0.14, 30))), 3200),
        back=(mix((0, chirp(80, 3900, 3100, 0.08, 45)), (90, chirp(130, 3200, 2300, 0.08, 35))), 2800),
        value=(chirp(60, 2900, 3000, 0.12, 80), 2000),
        error=(mix((0, tone(90, 440, decay=40)), (120, tone(140, 370, decay=60))), 3600))


def cardinal():
    """Big cards in flight: a card sliding, and a red bird's clear whistle."""
    return dict(
        move=(mix((0, noise(34, 900, 4200, 2400, seed=191, swell=True)), (8, chirp(34, 2600, 3300))), 2700),
        open=(mix((0, noise(150, 500, 1500, 5000, seed=192, swell=True)), (50, chirp(110, 3400, 2100)),
                  (170, chirp(120, 2300, 3200))), 3800),
        back=(mix((0, noise(130, 600, 4200, 1200, seed=193, swell=True)), (60, chirp(150, 3100, 2000))), 3400),
        value=(chirp(55, 2900, 3500), 2400),
        error=(mix((0, tone(80, 320, decay=35, partials=WOOD)), (110, tone(120, 270, decay=55, partials=WOOD))), 4400))


def raven():
    """An old house: a floorboard, a door that creaks, a music box and a raven."""
    box = ((1, 1.0), (3.0, 0.22), (5.9, 0.07))
    def creak(ms, a, b, seed):
        """A hinge: little knocks that come faster or slower, ringing in the wood."""
        draw, out, at = random.Random(seed), silence(ms), 0.0
        while at < len(out):
            done = at / len(out)
            knock = tone(14, 620 * (1 + 0.2 * done), decay=3, attack=1, partials=WOOD)
            for i, v in enumerate(knock[:len(out) - int(at)]):
                out[int(at) + i] += v * math.sin(math.pi * (0.15 + 0.7 * done))
            at += RATE / (a + (b - a) * done) * draw.uniform(0.8, 1.2)
        return shape(out, 4)
    def board(seed):
        return mix((0, noise(14, 300, 1800, seed=seed, decay=3)), (0, tone(45, 210, 150, decay=12, partials=WOOD)))
    def croak(ms, f):
        out = tone(ms, f, f * 0.8, attack=8, decay=ms * 0.6, partials=((1, 1.0), (2, 0.7), (3, 0.45), (5, 0.2)))
        return [v * (0.55 + 0.45 * math.sin(2 * math.pi * 62 * i / RATE)) for i, v in enumerate(out)]
    return dict(
        move=(board(141), 3400),
        open=(mix((0, creak(270, 55, 120, 142)), (280, board(143))), 4200),
        back=(mix((0, creak(170, 110, 60, 144)), (185, board(145)), (185, tone(120, 98, decay=40))), 4200),
        value=(tone(90, 1568, decay=30, partials=box), 2600),
        error=(mix((0, croak(150, 420)), (175, croak(190, 380))), 4600))


def waxwing():
    """A lava lamp: slow round blobs of sound, a warm hum under them."""
    wet = ((1, 1.0), (2.0, 0.16), (3.0, 0.04))
    def bloop(ms, a, b, decay):
        return tone(ms, a, b, attack=8, decay=decay, partials=wet)
    return dict(
        move=(bloop(75, 250, 420, 28), 3600),
        open=(mix((0, bloop(210, 180, 430, 90)), (110, bloop(150, 330, 660, 55))), 4400),
        back=(mix((0, bloop(200, 440, 190, 85)), (130, bloop(120, 300, 210, 45))), 4200),
        value=(bloop(55, 500, 760, 20), 2800),
        error=(mix((0, bloop(120, 170, 130, 55)), (140, bloop(190, 150, 100, 80))), 4800))


def lovebird():
    """Two small birds and two wooden panels: a hop's chirp, and two voices answering."""
    def peep(a, b, ms=38):
        return chirp(ms, a, b)
    return dict(
        move=(mix((0, tone(16, 420, decay=5, partials=WOOD)), (6, peep(2900, 3600, 30))), 2600),
        open=(mix((0, peep(2600, 3300, 60)), (75, peep(3200, 4000, 60)), (150, peep(2900, 3500, 90))), 3600),
        back=(mix((0, peep(3600, 2900, 60)), (80, peep(3000, 2300, 80))), 3200),
        value=(mix((0, tone(30, 660, decay=8, partials=WOOD)), (10, peep(3400, 3800, 30))), 2400),
        error=(mix((0, tone(70, 210, decay=30, partials=WOOD)), (110, tone(90, 180, decay=45, partials=WOOD))), 4400),
        extra1=(noise(180, 500, 1400, 4200, seed=201, swell=True), 2600))


def dunnock():
    """As little as a row of squares: one dry tick, lower or higher."""
    return dict(
        move=(tone(16, 1400, decay=4), 2200),
        open=(mix((0, tone(30, 900, decay=9)), (38, tone(34, 1800, decay=10))), 3000),
        back=(mix((0, tone(30, 1800, decay=9)), (38, tone(34, 900, decay=10))), 2800),
        value=(tone(16, 2100, decay=4), 2200),
        error=(mix((0, tone(40, 300, decay=14)), (70, tone(50, 300, decay=18))), 4000))


def roadrunner():
    """A road at sunset: soft synthesizer notes, an engine of air, two bird beeps."""
    saw = ((1, 1.0), (2, 0.45), (3, 0.28), (4, 0.16), (5, 0.1))
    def synth(ms, a, b=None, decay=None):
        return tone(ms, a, b, attack=6, decay=decay or ms * 0.45, partials=saw)
    def beep(f):
        return tone(55, f, f * 1.06, wave="square", attack=2, decay=30)
    return dict(
        move=(synth(60, 440, 466, 20), 2800),
        open=(mix(*((at, synth(200, f, decay=75)) for at, f in ((0, 330), (55, 494), (110, 659)))), 3600),
        back=(mix((0, synth(170, 494, decay=65)), (65, synth(200, 330, decay=80))), 3400),
        value=(synth(55, 659, 740, 18), 2400),
        error=(mix((0, synth(120, 156, 147, 70)), (130, synth(180, 139, 110, 90))), 4400),
        extra1=(mix((0, beep(1320)), (90, beep(1320))), 2000))


def goshawk():
    """A mecha cockpit: servos, a lock's two beeps and a hatch that shuts."""
    plate = ((1, 1.0), (2.76, 0.35), (5.4, 0.15))
    beep = ((1, 1.0), (2, 0.2))

    def servo(ms, a, b):
        return tone(ms, a, b, wave="square", attack=4, decay=ms * 0.5)
    clunk = mix((0, tone(90, 140, 60, decay=24)), (0, noise(40, 500, 3000, seed=201, decay=9)))
    return dict(
        move=(mix((0, noise(18, 2000, 9000, seed=202, decay=5)), (4, tone(55, 920, 1240, decay=14, partials=plate))), 3000),
        open=(mix((0, clunk), (50, tone(60, 1568, decay=30, partials=beep)),
                  (120, tone(220, 2349, decay=90, partials=beep))), 5600),
        back=(mix((0, servo(130, 620, 260)), (80, clunk)), 3800),
        value=(tone(50, 1976, decay=18, partials=beep), 2600),
        error=(mix((0, servo(110, 180, 170)), (140, servo(150, 150, 120))), 4200))


def waxbill():
    """Soft rubber buttons and a toy that is glad to see you."""
    soft = ((1, 1.0), (2, 0.18), (3, 0.05))
    return dict(
        move=(tone(45, 740, 880, decay=14, partials=soft), 2800),
        open=(mix((0, tone(90, 659, decay=32, partials=soft)), (60, tone(130, 988, 1047, decay=45, partials=soft))), 4200),
        back=(mix((0, tone(90, 880, decay=32, partials=soft)), (60, tone(130, 587, 554, decay=45, partials=soft))), 3900),
        value=(tone(40, 1175, decay=11, partials=soft), 2600),
        error=(mix((0, tone(80, 277, decay=30, partials=soft)), (110, tone(110, 233, decay=40, partials=soft))), 4600))


def courser():
    """A quiet station: a ticking stop, two soft door notes and a train
    drawing out. Made here, not after any city's."""
    horn = ((1, 1.0), (2, 0.35), (3, 0.12))
    return dict(
        move=(mix((0, tone(30, 1175, decay=8, partials=WOOD)), (0, noise(8, 2500, 7000, seed=151, decay=2))), 3000),
        open=(mix((0, tone(150, 698, decay=60, partials=horn)), (95, tone(200, 932, decay=80, partials=horn))), 4400),
        back=(mix((0, tone(130, 932, decay=50, partials=horn)), (90, tone(200, 622, decay=75, partials=horn))), 4000),
        value=(tone(40, 1397, decay=12, partials=horn), 2800),
        error=(mix((0, tone(110, 247, decay=60, partials=horn)), (135, tone(140, 233, decay=70, partials=horn))), 4600),
        extra1=(mix((0, noise(260, 250, 700, 3400, seed=152, swell=True)),
                    (60, tone(180, 220, 440, attack=50, decay=70, partials=horn))), 3400))


def peacock():
    """Very large cards: one glides to the middle, one rises, one falls back."""
    soft = ((1, 1.0), (2, 0.3), (3, 0.1))
    return dict(
        move=(mix((0, noise(90, 500, 1400, 3000, seed=151, swell=True)),
                  (70, tone(60, 330, decay=14, partials=soft))), 3600),
        open=(mix((0, noise(220, 300, 700, 4500, seed=152, swell=True)),
                  (60, tone(300, 262, 523, attack=30, decay=150, partials=soft))), 4600),
        back=(mix((0, tone(240, 523, 262, attack=10, decay=110, partials=soft)),
                  (150, tone(90, 165, decay=25, partials=soft))), 4400),
        value=(tone(55, 880, decay=16, partials=soft), 3000),
        error=(mix((0, tone(90, 165, decay=30, partials=soft)), (120, tone(120, 147, decay=40, partials=soft))), 5200))


LOOKS = {f.__name__: f for f in (xmbird, bladebird, birdcube, birdtext, pigeonholes, jotter, chorus, roost,
                                 lookout, lifelist, amber, artbook, familiar, nightjar, warbler, wheelbird,
                                 bowerbird, dipper, phoebe, condor, halcyon, treecreeper, tern, lyrebird, fantail,
                                 linnet, swift, magpie, duckling, cockatoo, roller, shrike, hummingbird, finch,
                                 nightingale, goldcrest, robin, turnstone, crossbill, kestrel, kingfisher,
                                 lorikeet, owlet, tanager, violetear, cardinal, raven, skylark, waxwing,
                                 shearwater, bellbird, lovebird, dunnock, roadrunner, albatross, goshawk, waxbill, courser,
                                 peacock, weaver, nuthatch, jay, tumbler, egret, pipit)}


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
    tunes = of("look/tunes.py").TUNES
    if look in tunes:
        (out / "music.tune").write_bytes(tunes[look]())


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in LOOKS:
        sys.exit("usage: sounds.py LOOK OUT")
    write(sys.argv[1], Path(sys.argv[2]))
