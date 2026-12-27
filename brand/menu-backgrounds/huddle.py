"""The huddle: nine quails on a fallen trunk in an autumn wood, all looking straight at you. The leaves come off the
trees behind them."""
import math
import random

import numpy as np

from birds import put, stare
from pixels import DITHER, H, W, Picture, fbm, noise, palette, rgb, sample, sky, sunlight, view, xx, yy

COLORS = """
#0c0910 #123044 #160814 #1c1b33 #1d4a5e #252716 #2a1020 #2e2134 #2f6c78 #321d16 #35121f #3a1d12 #3a1f2c #3a2b18 #3a3133
#40182a #481828 #4a4987 #4b1826 #5268c5 #551f2f #566f3d #5a3038 #5d9b96 #5e2a30 #6884e3 #6a4448 #702e55 #733d3b #74423e
#762a45 #7a242a #7a3038 #7c2c34 #7da44b #803a50 #836b8f #885e44 #8a4635 #94262c #944a44 #964740 #96603a #9a3e3d #a04c58
#a27a68 #a58fd2 #aa4138 #aa4434 #ad3a2c #ae5b2e #ae8844 #ae9d9d #af624e #b05748 #b07742 #b27345 #b5d29b #b67a5a #bd5d40
#be5640 #bf456b #c06662 #c07a50 #c2472c #c48862 #c48b4c #c97451 #cb505c #cd7a60 #ce9447 #cf6d4c #cf8f58 #d18d5b #d36739
#d44c3b #d5b250 #d8442c #d87336 #d87796 #d8895d #d8ccc9 #d9a844 #da8470 #daa467 #db8c55 #dc7748 #dda553 #dfb78c #e08458
#e09978 #e0a870 #e3677f #e4b054 #e5b46e #e7aa7e #e98a53 #e99d61 #eca662 #ed662f #ee9348 #ee9f62 #eea480 #ef9252 #f09a56
#f17b35 #f3bf5e #f4b789 #f4c866 #f595ad #f5bf74 #f69e5f #f6b77f #f7b36c #f88f48 #f89c40 #f8a453 #f8f0e3 #f9b743 #f9dd94
#faaa60 #fac49d #fba488 #fcc692 #fcd367 #fdbe6c #fdcc7a #fed88c #fedd83 #ffcb7d #ffd184 #ffe392 #ffe7a0 #ffe9a8 #ffe9ac
#fff0bc #fff3a1 #fff3d2 #fff4b1
"""
# Leaf colors of a tree from shadow to light: near, further, far.
LEAVES = {
    'orange': ('#3c1024 #641828 #94262c #c43f2e #e76a34 #ffa045 #ffd879', '#7a3038 #9a3e3c #be5640 #dc7748 #f09a56 #fcc070 #ffe29a',
               '#cc7a5c #d98a60 #e69c66 #f0b070 #f8c67e #fedb94 #ffedb4'),
    'yellow': ('#4a2414 #7a3e18 #ae641e #d98f28 #f5b83c #ffd95e #fff2a0', '#96603a #b27840 #ce9448 #e4b054 #f4c866 #fddd84 #fff0b0',
               '#dba566 #e4b26c #ecc074 #f4ce80 #fadb90 #ffe7a4 #fff3c2'),
    'pink': ('#3a1030 #641c40 #94304c #c24c58 #e47468 #fba488 #ffd8b0', '#803a50 #a04c58 #c06662 #da8470 #eea480 #fac49a #ffe2bc',
             '#d08a70 #dc9a76 #e6aa7e #f0bc8a #f8cc9a #fedcac #ffeec8')}
BARK = (('#1c0c1c', '#34182a', '#8a4634'), ('#5a3038', '#74423e', '#c07a50'), ('#b67a5a', '#c48862', '#e0a870'))
# A falling leaf has its tree's color and a darker underside.
FALLING = {'pink': (('#e8707c', '#a03a4c'), ('#d0525e', '#84303f'), ('#fba488', '#c24c58')),
           'orange': (('#f0692c', '#94262c'), ('#d8442c', '#641828'), ('#ffa045', '#c43f2e')),
           'yellow': (('#ffd95e', '#b0641c'), ('#f5b83c', '#96501a'), ('#fff2a0', '#d98f28'))}
SHAPES = {4: ('.LL. LLLD .DD.', 'LL.. LLLD ..D.', '.LL LLD LD.'), 3: ('LL. .LD', 'L.. LLD', '.L LL D.', 'LLL .D.'),
          2: ('LL .D', 'L. LD', '.L D.'), 1: ('L', 'LD')}
RESTING = ('LL', 'L .D', 'LL .D')
WIND = .8  # one breeze, to the right
EYE_X, EYE_Y, EYE_Z, HORIZON, FOV = 70, 470, 34, 92, 1.04


def stream(x, m):
    return 466 + 20 * m.sin(x / 62 + 2.6) + 7 * m.sin(x / 25)


def leaf(p, r, x, y, shapes, colors):
    for j, row in enumerate(r.choice(shapes).split()):
        for i, letter in enumerate(row):
            if letter != '.':
                p.dot(x + i, y + j, colors[letter == 'D'])


def wood(p):
    """The valley floor. Returns the height map, where there is ground, and where there is water."""
    sky(p, '#ffe9a8 #ffd98c #fbbf73 #ee9f62 #d98058', -10, 150, 6 * fbm(xx / 40, yy / 40, 2, 2))
    gy, gx = np.mgrid[0:900, 0:900].astype(float)
    off = np.abs(gy - stream(gx, np))
    ground = np.clip((off - 10) / 60, 0, 1) ** .7 * 13 + np.clip((off - 70) / 330, 0, 1.2) ** 1.2 * 120 + 5 * fbm(gx / 60, gy / 60, 3, 4) + 1.4 * fbm(gx / 12, gy / 12, 4, 2)
    ground = np.where(off < 10, 0, ground)
    depth, mx, my = view(ground, (EYE_X, EYE_Y, EYE_Z), HORIZON, FOV, 6, 800)
    land = ~np.isnan(depth)
    haze, lit = np.clip((depth - 40) / 560, 0, 1), sample(sunlight(ground, math.radians(-55), math.radians(38)), mx, my)
    water = (sample(off, mx, my) < 10) & land
    bank = (sample(off, mx, my) < 13.5) & land & ~water
    value = .34 + .30 * (noise(mx / 9, my / 9, 21) + .6 * noise(mx / 3, my / 3, 22)) + .22 * (lit - .5) + .13 * noise(mx / 1.3, my / 1.3, 23)
    for a, b, lift, colors in ((-1, .10, 0, '#2a1020 #4a1826 #7a242a #ad3a2c #d9622f #f59a3e #ffd06a'),
                               (.10, .35, 0, '#542030 #7c2c34 #aa4434 #d2683a #ee9348 #fbbf66 #ffe095'),
                               (.35, 2, .10, '#b0604c #c97450 #dc8c56 #eca662 #f6bf74 #fdd68c #ffe9ac')):
        p.ramp(land & (haze > a) & (haze <= b), value + lift, colors, .4)
    ripple = np.clip(.92 - (yy - HORIZON) / 120. + .20 * noise(xx / 8., yy / 1.2, 31) + .1 * noise(xx / 3., yy * 1., 32), 0, .99)
    p.ramp(water, ripple, '#123044 #1d4a5e #2f6c78 #5a9a96 #a8cfae #fff0bc', .6)
    p.ramp(bank, np.clip(.45 + .45 * noise(mx / 1.6, my / 1.6, 24) + .2 * (lit - .5), 0, .99), '#3a2030 #6a4448 #a27a68 #dcb890', .4)
    p.fill(water & (noise(xx / 5., yy * 1., 33) > .42) & (noise(xx / 16., yy / 3., 34) > -.2), '#fff0bc')
    p.fill(water & (noise(xx / 1.4, yy / 1.1, 35) > .66) & (yy > 120), '#f07a34')
    return ground, land, water


def crown(p, cx, cy, wide, tall, puffs, colors, seed, detail):
    """A treetop: balls of leaves, lit from the upper right, the front ones last."""
    r, balls = random.Random(seed), []
    for i in range(puffs):
        around, out = r.uniform(0, 2 * math.pi), r.random() ** .55
        balls.append((cx + math.cos(around) * out * wide / 2, cy - tall * .36 + i / puffs * tall * .72 + math.sin(around) * tall * .12, wide * r.uniform(.13, .23)))
    for x, y, s in balls:
        x0, x1, y0, y1 = max(0, int(x - s - 2)), min(W, int(x + s + 3)), max(0, int(y - s - 2)), min(H, int(y + s * .8 + 3))
        if x0 >= x1 or y0 >= y1:
            continue
        a, b = xx[y0:y1, x0:x1], yy[y0:y1, x0:x1]
        dx, dy = (a - x) / s, (b - y) / (s * .8)
        ball = dx * dx + dy * dy + .30 * noise(a / 2.1 + seed, b / 2.1, 41) * detail < 1
        front = np.sqrt(np.clip(1 - dx * dx - dy * dy, 0, 1))
        value = .36 + .40 * (dx * .42 - dy * .75 + front * .35) - .20 * (b - (cy - tall / 2)) / tall + .17 * noise(a / 1.7, b / 1.7 + seed, 42) * detail
        step = np.clip(np.floor(value * len(colors) + DITHER[y0:y1, x0:x1] * .3), 0, len(colors) - 1).astype(int)
        p.im[y0:y1, x0:x1][ball] = colors[step][ball]


def stem(p, x, y0, y1, width, colors, seed):
    dark, plain, light = colors
    for y in range(int(y0), int(y1) + 1):
        t = (y - y0) / max(1, y1 - y0)
        w = width * (.62 + .38 * t) + (width * .9 * max(0, t - .90) * 6)
        middle = x + width * .35 * math.sin(t * 3 + seed)
        a, b = middle - w / 2, middle + w / 2
        for i in range(int(round(a)), int(round(b)) + 1):
            u, grain = (i - a) / max(1, b - a), noise(np.array(i / 2.), np.array(y / 9. + seed), 51)
            p.dot(i, y, light if u > .80 and width > 3 or (u > .62 and grain > .35) else dark if u < .42 + .25 * grain else plain)


def trees(p, ground):
    """The far ones first. Returns the trees, and for each pixel the number of the tree whose crown shows there, or -1."""
    r, places = random.Random(12), []
    for _ in range(300):
        x, y = r.uniform(130, 790), r.uniform(80, 850)
        off = abs(y - (455 + 46 * math.sin(x / 70 + .5) + 20 * math.sin(x / 31)))
        if off >= 26 and not (x < 230 and off < 60):
            places.append((x, y))
    owner, found = np.full((H, W), -1), []
    for x, y in sorted(places, reverse=True):
        z = x - EYE_X
        s = W / 2 / math.tan(FOV / 2) / z
        sx, foot = W / 2 + (y - EYE_Y) * s, HORIZON + (EYE_Z - ground[int(y), int(x)]) * s
        haze = min(1, max(0, (z - 40) / 560))
        far = 0 if haze < .12 else 1 if haze < .36 else 2
        tall = r.uniform(58, 86)
        wide = tall * r.uniform(.55, .8)
        in_stream = abs(y - stream(x, math)) < 22
        if not in_stream and not -wide * s < sx < W + wide * s:
            continue
        kind, bend, seed = r.choice(['orange', 'orange', 'yellow', 'yellow', 'pink']), r.randint(0, 99), r.randint(0, 999)
        if in_stream:
            continue
        before = p.im.copy()
        stem(p, sx, foot - tall * .72 * s, foot, max(1, 3.4 * s), BARK[far], bend)
        crown(p, sx, foot - tall * .68 * s, wide * s, tall * .62 * s, int(26 + min(60, 30 * s)), palette(LEAVES[kind][far]), seed, min(1, .4 + s * .3))
        new = (p.im != before).any(-1)
        owner[new] = -1
        owner[new & (yy < foot - 20 * s)] = len(found)
        found.append((foot, s, kind))
    return found, owner


def fall(p, r, found, owner, land, water):
    """Each near tree lets go of its own leaves. They leave the underside of the crown in a few loose flurries, thin out
    on the way down and lie under the tree, downwind. Nothing starts in the sky or in front of a crown."""
    for n, (foot, s, kind) in enumerate(found):
        mine = owner == n
        if mine.sum() < 500 or s < 1.05:
            continue
        columns = np.nonzero(mine.any(0))[0]
        under = {int(x): int(np.nonzero(mine[:, x])[0].max()) for x in columns}
        edge = [x for x in under if under[x] + 3 < H and owner[under[x] + 2, x] < 0 and under[x] > 40]
        if len(edge) < 6:
            continue
        near, colors = s > 1.35, FALLING[kind]
        low = [x for x in under if under[x] > 40 and (min(columns) + 4 < x < max(columns) - 4 or x < 4 or x > W - 5)]
        lowest = max(under[x] for x in low)
        low = [x for x in low if under[x] > lowest - 26]
        flurries = max(2, round(len(low) / 20))
        starts = [low[int((i + .5 + r.uniform(-.3, .3)) * len(low) / flurries)] for i in range(flurries)]
        for start in starts:
            sway, count = r.uniform(0, 6), 17 if near else 11
            for i in range(count):
                t = ((i + r.random()) / count) ** 1.35
                a = int(np.clip(start + r.gauss(0, 3.5), 0, W - 1))
                a = a if a in under else start
                down = -4 + (foot + 5 * s - under[a] + 4) * t
                x = a + WIND * max(0, down) + (1.5 + 3 * t) * math.sin(t * 7 + sway) + r.gauss(0, 1 + 5 * t)
                y = under[a] + down
                if 0 <= x < W - 1 and 0 <= y < H - 1 and owner[int(y), int(x)] in (-1, n):
                    color = colors[2] if down < 0 else r.choice(colors)
                    leaf(p, r, x, y, SHAPES[r.choice((4, 3, 3)) if s > 1.45 and t < .8 else r.choice((3, 2))], color)
        for _ in range(int(len(edge) * (.7 if near else .3))):
            x, y = r.choice(edge) + WIND * r.uniform(6, 26) * s, foot + r.uniform(-1, 6) * s
            if 0 <= x < W and 0 <= y < H:
                at = int(y), int(x)
                if land[at] and not water[at] and owner[at] < 0:
                    leaf(p, r, x, y, SHAPES[r.choice((1, 1, 2))], r.choice(colors))


def trunk_top(x):
    t = (x + 6) / 372
    return 170 - 10 * t - 3 * math.sin(t * math.pi)


def fallen_trunk(p):
    for x in range(-6, 367):
        top = trunk_top(x) + .8 * noise(np.array(x / 7.), np.array(1.), 61)
        thick = 14 + 1.6 * noise(np.array(x / 19.), np.array(8.), 64)
        for j in range(int(thick)):
            grain = noise(np.array(x / 9.), np.array(j / 1.3), 62)
            p.dot(x, top + j, '#ffd98a' if j == 0 else '#d68a4c' if j == 1 else ('#8a4636' if grain > -.1 else '#5e2a30') if j < thick * .5
                  else ('#5e2a30' if grain > 0 else '#40182a') if j < thick - 1 else '#260e1e')
    f = trunk_top
    for x in range(-4, 366, 2):  # moss
        if noise(np.array(x / 12.), np.array(5.), 63) > .1:
            p.dot(x, f(x) - .4, '#a9c052')
            p.dot(x + 1, f(x) + 1, '#6d9446')
            p.dot(x, f(x) + 2, '#4a7040')
    for x in (70, 196, 306):
        p.art(x, int(f(x)) + 5, ('.aaa.', 'abbca', '.aaa.'), {'a': '#2e1220', 'b': '#8a4636', 'c': '#d68a4c'})
    for x, way in ((112, -1), (262, 1)):  # broken stubs
        for k in range(9):
            a, b = x + way * k * .7, f(x) + 9 + k
            p.rect(a, b, a + 3 - (k > 6), b, '#5e2a30')
            p.dot(a, b, '#b8683c')
    for x in (149, 154, 343):
        p.art(x - 2, int(f(x)) + 8, ('.aaa.', 'aabaa', '..c..'), {'a': '#d8483c', 'b': '#fff2d8', 'c': '#f2e2c4'})


def birds(p):
    for x, px, *look in ((92, 46, 'rose'), (168, 52, 'blueberry'), (238, 46, 'chestnut'), (130, 48, 'mochi'), (204, 44, 'butter', 'spring'),
                         (267, 46, 'raspberry', 'droop'), (338, 48, 'lilac', 'bang', 'big', True), (299, 52, 'leaf', 'flat', 'flat'), (41, 80, 'persimmon')):
        put(p, stare(px, *look, lx=.5, ly=-.7, rim='#ffe7a0', night=.03, tint=(90, 30, 60), lift=.03), x, int(trunk_top(x)) + 2)


def near_bank(p):
    """Dark ground at the foot, where the menu's help line stands. Returns its upper edge."""
    x = xx[0].astype(float)
    edge = 199 + 2 * fbm(x / 40, x * 0, 91, 3) - 12 * np.exp(-((x - 4) / 40.) ** 2) - 14 * np.exp(-((x - 352) / 44.) ** 2)
    value = np.clip(.74 - (yy - edge) / 24 + .42 * noise(xx / 2.6, yy / 1.8, 93) + .2 * noise(xx / 12., yy / 6., 94), 0, .99)
    value = np.where(yy > 201, np.minimum(value, .50), value)
    p.ramp(yy > edge, value, '#160814 #2a1020 #481828 #7a242a #c2482c #f59a3e', .4, 2)
    return edge


def landed(p, r, water, edge):
    """A few leaves on the water and on the trunk."""
    pink, orange, yellow, red = ('#fba488', '#e47468'), ('#ffa045', '#e76a34'), ('#ffd95e', '#f5b83c'), ('#ffa045', '#c43f2e')
    for _ in range(9):
        x, y = r.randrange(70, 200), r.randrange(174, 198)
        if water[y, x] and y < edge[x]:
            colors = r.choice((('#ffd8b0', '#fba488'), orange, yellow))
            leaf(p, r, x, y, RESTING, colors)
    for x, colors in ((20, orange), (73, pink), (112, red), (150, yellow), (186, yellow), (224, pink), (246, pink), (284, orange), (318, red), (353, orange)):
        y = int(trunk_top(x)) + r.randint(1, 3)
        leaf(p, r, x, y, RESTING, colors)


def draw():
    p, r = Picture(), random.Random(17)
    ground, land, water = wood(p)
    fall(p, r, *trees(p, ground), land, water)
    slant = xx - yy * .62  # light between the trees
    beams = noise(slant / 24., yy * 0 + 1.5, 5) + .5 * noise(slant / 8., yy * 0 + 3.5, 6)
    p.light(np.clip((beams - .10) * 1.1, 0, 1) * np.clip(1 - yy / 190., 0, 1) * .62, [255, 190, 90], 320.)
    fallen_trunk(p)
    birds(p)
    landed(p, r, water, near_bank(p))
    p.fill((p.im == rgb('#ffaf50')).all(-1), '#f9b743')  # the one color that does not go to its nearest
    return p.finish(COLORS)
