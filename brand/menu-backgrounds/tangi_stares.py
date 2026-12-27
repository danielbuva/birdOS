"""Tangi stares: a rainy street at night, a lit train on the bridge, a noodle cart, and Tangi under an umbrella,
looking straight at you. The marks on the signs are made up and say nothing."""
import math
import random

import numpy as np

from birds import BEHIND, SIDE, put, sprite, stare
from pixels import H, W, Picture, fbm, noise, sky, xx, yy

STREET, RAIL = 182, 78
SILL = '#10122e'
POST = '#3a3a78'
COLORS = """
#070714 #090a1c #0a0918 #0c0c20 #0c0e26 #0d0b1c #0d1030 #0e112a #10122e #110e26 #111331 #11162e #130f20 #131e37 #141029
#141434 #152627 #152e43 #154352 #171546 #171a40 #18163a #191c42 #1a1329 #1a1748 #1a181c #1c2f37 #1d1632 #1d1f4c #1e1941
#213758 #21616d #231c4a #24172d #24224e #261e36 #262c56 #282054 #2b233f #2c1a19 #2f242a #2f2560 #2f9793 #30205f #30326a
#321d3f #332839 #352556 #382750 #382e48 #3a3c3c #3b221e #3c3a7b #3f3356 #413329 #41518d #474c6f #483265 #4e3868 #4e777a
#512b34 #512b74 #512f4b #577144 #581c47 #5a3e37 #5a4256 #5e3860 #605f9e #633d82 #69d8d0 #6a4f72 #71294e #795167 #80488b
#81423b #8a3b55 #915d40 #98679d #a05048 #a4a0ed #a58b69 #b8663f #c8485a #cc7687 #d75964 #d78751 #dceee5 #e46775 #f49f73
#f56a5c #f5b4ae #fc74a3 #feefc3 #ffd77d #ffe39a
"""


def block(p, x0, x1, top, wall, edge, lit, colors, dx, dy, wx, wy, seed):
    """A building with some of its windows lit, and now and then a water tank or a mast."""
    r = random.Random(seed * 991 + x0)
    p.rect(x0, top, x1, STREET, wall)
    p.rect(x0, top, x1, top, edge)
    p.rect(x0, top, x0, STREET, edge)
    for x in range(x0 + 3, x1 - wx, dx):
        for y in range(top + 4, STREET, dy):
            if r.random() < lit:
                p.rect(x, y, x + wx - 1, y + wy - 1, r.choice(colors))
    kind = r.random()
    if kind < .35:
        a = r.randint(x0 + 2, max(x0 + 2, x1 - 9))
        p.rect(a, top - 7, a + 7, top - 3, wall)
        p.rect(a, top - 7, a + 7, top - 7, edge)
        p.rect(a + 1, top - 3, a + 1, top, wall)
        p.rect(a + 6, top - 3, a + 6, top, wall)
    elif kind < .7:
        a = r.randint(x0 + 3, x1 - 3)
        p.rect(a, top - r.randint(8, 18), a, top, wall)
        p.dot(a, top - 14, '#ff5a6a')


def row(p, y0, y1, narrow, broad, *look, seed):
    x, r = -4, random.Random(seed)
    while x < W:
        w = r.randint(narrow, broad)
        block(p, x, x + w, r.randint(y0, y1), *look, seed)
        x += w + r.choice((0, 0, 1, 3))


def sign(p, x, y, marks, color, ground, size, seed):
    r = random.Random(seed)
    tall, wide = marks * (5 * size + 2) + 3, 3 * size + 3
    p.rect(x, y, x + wide, y + tall, ground)
    for a, b, c, d in ((-1, -1, wide + 1, -1), (-1, tall + 1, wide + 1, tall + 1), (-1, -1, -1, tall + 1), (wide + 1, -1, wide + 1, tall + 1)):
        p.rect(x + a, y + b, x + c, y + d, color)
    for n in range(marks):
        for i in range(3):
            for j in range(5):
                if r.random() < .62 or i == 1 and j % 2 == 0:
                    a, b = x + 2 + i * size, y + 3 + n * (5 * size + 2) + j * size
                    p.rect(a, b, a + size - 1, b + size - 1, color)
    p.glow(x + 3, y + tall / 2, tall * .9, color, .42, .7, 1)


def city(p):
    sky(p, '#0d1030 #171546 #2a1c5c #46246e #6c2f7c #9a4085 #c95f86', 0, 170)
    clouds = fbm(xx / 60, yy / 16, 3, 4)
    p.ramp((clouds > .05) & (yy < 130), np.clip(.1 + (clouds - .05) * 1.1 + yy / 260, 0, .99), '#1a1748 #30205f #512a72 #7c3880', .8)
    row(p, 48, 96, 12, 26, '#54307a', '#7a4390', .34, ['#b0608f', '#8a4a8c', '#e08a8c'], 3, 4, 1, 2, seed=1)
    p.glow(190, 170, 170, '#e0608a', .35, 1.5, .6)
    row(p, 66, 116, 18, 34, '#2f2560', '#573a86', .36, ['#f2a06a', '#c86a80', '#6fb7d0', '#7d4f8e'], 4, 6, 2, 3, seed=2)
    near = ['#ffcf7a', '#e98f5e', '#3a4f86', '#2a3568']
    block(p, -6, 58, 26, '#171a40', POST, .30, near, 9, 13, 5, 7, 5)
    block(p, 300, 372, 14, '#171a40', POST, .30, near, 10, 13, 5, 7, 6)
    for x0, x1, top, seed in ((58, 92, 92, 8), (262, 300, 84, 9)):
        block(p, x0, x1, top, '#1d1f4c', POST, .4, ['#ffcf7a', '#c86a80', '#2a3568'], 8, 11, 4, 5, seed)


def car(p, x0, r):
    w, y = 94, RAIL
    for a, b, c, d, color in ((0, 24, w, 3, '#c9475a'), (0, 24, w, 23, '#f08a78'), (0, 9, w, 8, '#ffe3b0'), (0, 5, w, 3, '#6e2748'), (2, 26, w - 2, 25, '#5e3560')):
        p.rect(x0 + a, y - b, x0 + c, y - d, color)
    for x in range(x0 + 5, x0 + w - 9, 13):
        p.rect(x, y - 20, x + 9, y - 12, '#ffd98a')
        p.rect(x, y - 20, x + 9, y - 20, '#fff4c8')
        p.rect(x + 4, y - 20, x + 4, y - 12, '#c98a5a')
        if r.random() < .6:
            color = r.choice(['persimmon', 'lilac', 'butter', 'rose', 'leaf', 'blueberry', 'mochi', 'plum'])
            window = (xx >= x) & (xx < x + 10) & (yy >= y - 19) & (yy < y - 11)
            put(p, sprite(9, 'rest', color, SIDE), x + 5, y - 11, window)
    for x in range(x0 + 6, x0 + w - 6, 9):
        p.rect(x, y - 2, x + 3, y - 1, '#0b0d22')


def bridge(p, r):
    y = RAIL
    p.rect(0, y, W, y + 9, SILL)
    p.rect(0, y, W, y, '#5a4c94')
    p.rect(0, y + 9, W, y + 9, '#2c2a60')
    for x in range(-6, W, 12):
        p.line(x, y + 8, x + 6, y + 1, '#34326c')
        p.line(x + 6, y + 1, x + 12, y + 8, '#34326c')
    for x in range(0, W, 2):
        p.dot(x, y - 1, '#24244f')
    for x in (70, 196, 322):
        p.rect(x, y + 10, x + 9, STREET, SILL)
        p.rect(x, y + 10, x, STREET, POST)
        p.line(x - 10, y + 10, x, y + 22, SILL, 2)
        p.line(x + 18, y + 10, x + 9, y + 22, SILL, 2)
        for a in range(y + 16, STREET, 9):
            p.dot(x + 2, a, POST)
            p.dot(x + 7, a, POST)
    for i in range(-1, 4):
        car(p, -30 + i * 97, r)
    p.glow(170, y - 16, 60, '#ffb060', .20, 4, .6)


def cart(p, r):
    x0, g = 286, STREET
    p.rect(0, g, W, H, '#0b0d22')
    p.rect(x0 - 30, g - 62, x0 + 44, g - 58, '#7a2440')
    for i, x in enumerate(range(x0 - 34, x0 + 48, 8)):
        p.rect(x, g - 58, x + 7, g - 51, '#d8404e' if i % 2 else '#f2e2c4')
        p.rect(x + 1, g - 50, x + 6, g - 50, '#a82c44' if i % 2 else '#c9a98e')
    p.rect(x0 - 28, g - 49, x0 + 42, g - 30, '#ffc56a')
    p.rect(x0 - 28, g - 49, x0 + 42, g - 47, '#c9743f')
    for x in range(x0 - 24, x0 + 40, 9):
        p.rect(x, g - 44, x + 5, g - 39, r.choice(['#8c3f3a', '#a85c3c', '#5e6a4a', '#c98a4a']))
    p.rect(x0 - 28, g - 38, x0 + 42, g - 37, '#8c4a34')
    p.rect(x0 - 28, g - 49, x0 - 27, g, '#5a2a30')
    p.rect(x0 + 41, g - 49, x0 + 42, g, '#5a2a30')
    put(p, sprite(25, 'happy', 'rose', lx=0, ly=-.8, lift=.05), x0 + 8, g - 24)
    p.rect(x0 - 32, g - 29, x0 + 46, g - 26, '#e0a060')
    p.rect(x0 - 32, g - 29, x0 + 46, g - 29, '#ffe0a0')
    p.rect(x0 - 28, g - 25, x0 + 42, g - 3, '#6e2c34')
    for x in range(x0 - 25, x0 + 42, 8):
        p.rect(x, g - 23, x, g - 4, '#8f3d3c')
    for x in (x0 - 18, x0 + 30):
        p.art(x - 3, g - 33, ('aaaaaaa', '.bbbbb.', '..bbb..'), {'a': '#fff2d8', 'b': '#4f8fb0'})
    lantern = ('.ddd.', 'abbba', 'abcba', 'abcba', 'abbba', '.ddd.')
    for x in (x0 - 37, x0 + 50):
        for y in (g - 50, g - 41):
            p.rect(x, y - 3, x, y, '#0c0e26')
            p.art(x - 3, y, lantern, {'a': '#b8323a', 'b': '#ff6a3c', 'c': '#ffe08a', 'd': '#2a1430'})
    p.glow(x0 + 8, g - 36, 78, '#ff9a48', .55, 1.2, .9)
    for i in range(60):  # steam
        t = i / 60
        p.dot(x0 - 18 + 7 * math.sin(t * 7) + t * 9, g - 36 - t * 34, '#ffe9cc' if i % 3 else '#e8b89a')
    for x, color, px, mood in ((x0 - 20, 'blueberry', 27, 'rest'), (x0 + 34, 'leaf', 25, 'happy')):
        p.rect(x - 5, g - 9, x + 5, g - 8, '#c98a4a')
        p.rect(x - 4, g - 7, x - 4, g, '#2a1430')
        p.rect(x + 4, g - 7, x + 4, g, '#2a1430')
        put(p, sprite(px, mood, color, BEHIND, lx=0, ly=-.6, rim='#ffc070', night=.30, tint=(34, 30, 92), lift=-.08), x, g - 9)


def tangi(p, x):
    g = STREET
    p.rect(x + 17, g - 62, x + 18, g - 10, '#d9dcff')
    put(p, stare(46, 'persimmon', lx=.8, ly=-.2, rim='#ffb860', night=.16, tint=(34, 30, 92)), x, g + 1)
    a, b = (xx - x - 3) / 35., (yy - (g - 48)) / 21.
    dome = (a ** 2 + b ** 2 < 1) & (yy < g - 48 + 3 * np.abs(np.sin((xx - x - 3) / 7.4)))
    rib = np.abs(((xx - x - 3) / np.sqrt(np.clip(1 - b ** 2, .02, 1)) + 35) % 14 - 7) < .8
    p.ramp(dome, np.clip(.62 + (xx - x) / 90 - (yy - (g - 60)) / 34 - .22 * rib, 0, .99), '#12404c #1a6a70 #2f9c94 #6fd2b4 #d8fbe0', .5)
    p.rect(x + 3, g - 72, x + 3, g - 68, '#d9dcff')


def wet_street(p):
    """The scene again, upside down and broken up. It is darkest under the menu's help line."""
    g, across = STREET, np.arange(W)
    above, out = p.im[:g].astype(float), np.zeros((H - g, W, 3))
    for j in range(H - g):
        y = int(g - 1 - j * 1.75)
        shift = np.round(1.3 * np.sin(j * .9) + noise(across / 7., np.full(W, j * .55), 77) * (1 + j * .10)).astype(int)
        at = np.clip(across + shift, 0, W - 1)
        bright = .86 - .0098 * j
        rough = noise(across / 15., np.full(W, j * .42), 78) < -.18
        out[j] = (.6 * above[max(y, 0), at] + .4 * above[max(y - 3, 0), at]) * np.where(rough, bright * .42, bright)[:, None] + np.array([10, 11, 34]) * (1 - bright)
    down = np.clip((np.arange(g, H) - 200) / 30, 0, 1)[:, None, None]
    middle = np.clip(1 - np.abs(across - 180) / 130., 0, 1)[None, :, None]
    p.im[g:] = np.clip(out * (1 - .45 * down * np.minimum(1, middle * 2)), 0, 255).astype(np.uint8)
    p.rect(0, g, W, g, '#2c2a60')


def rain(p, r, face):
    for _ in range(230):
        x, y, n = r.randrange(-10, W + 10), r.randrange(0, STREET + 10), r.randint(3, 8)
        for j in range(n):
            a, b = int(x - j * .3), y + j
            if abs(a - face[0]) < 17 and abs(b - face[1]) < 17 * .8:
                continue
            if 0 <= a < W and 0 <= b < H:
                p.im[b, a] = (p.im[b, a] * .66 + np.array([170, 190, 255]) * .34).astype(np.uint8)
    for _ in range(60):
        x, y = r.randrange(W), r.randrange(STREET + 3, H - 3)
        p.dot(x - 1, y, '#5f6bb0')
        p.dot(x + 1, y, '#5f6bb0')
        if y < 196:
            p.dot(x, y - 1, '#8f9be0')


def draw():
    p, r = Picture(), random.Random(21)
    city(p)
    bridge(p, r)
    sign(p, 14, 40, 5, '#4fe0d8', '#0c2a40', 2, 3)
    sign(p, 312, 30, 6, '#ff5f8f', '#3a1036', 2, 9)
    sign(p, 276, 100, 4, '#ffc857', '#3a2410', 1, 12)
    sign(p, 82, 104, 5, '#8f8cff', '#1a1650', 1, 14)
    for a, b, sag in ((36, 60, 14), (30, 44, 20)):  # cables
        for x in range(W):
            t = x / W
            p.dot(x, a + (b - a) * t + sag * 4 * t * (1 - t) * .6 - 4, '#0c0e26')
    cart(p, r)
    tangi(p, 40)
    wet_street(p)
    rain(p, r, (40, STREET - 15))
    return p.finish(COLORS)
