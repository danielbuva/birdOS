#!/usr/bin/env python3
"""The cast, a proposal: every color set with a build of its own (dani, 2026-12-25): python3 cast.py OUT.svg

Tangi keeps his approved drawing from quail.py. The others are made the same way as numbers: a body with a
width for every height, and a feather that is a round line with a thickness, joined softly. The same numbers
give the shape in three dimensions (tables()), so a bird is one build in both. What makes them a family stays:
one body color, one even outline, plain dot eyes, the beak and feet of the color set, a body that becomes its
feather. Needs shapely."""
import math
import sys

from shapely import affinity
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

import quail as q
from drawing import INK, path, stroke, svg

# height and half width of the body, where it is widest (0 the feet, 1 the neck), half width of the neck, how fast
# the shoulders fall (small: soon), how round the bottom is; the neck's place; the feather: along, up, thickness,
# each from the neck; tail: size, height; how high the eyes are; beak's size; how far the bird leans.
BUILDS = {
    # tall and slim, a small high crook
    'lilac': dict(high=196, wide=50, belly=.27, neck=14, fall=1.0, foot=2.2, back=-4,
                  feather=((0, 0, 14), (-1, 17, 14), (8, 32, 15), (24, 34, 16), (36, 24, 16), (38, 14, 10)),
                  tail=(24, .3), eyes=86, beak=.95, lean=0),
    # tiny, nearly a ball, one short lock
    'butter': dict(high=84, wide=50, belly=.5, neck=15, fall=1.45, foot=2, back=-4,
                   feather=((0, 0, 14), (0, 9, 13), (6, 18, 11), (14, 23, 9), (21, 25, 6), (25, 25, 3)),
                   tail=(16, .5), eyes=46, beak=.85, lean=0),
    # the big one, wide shoulders, a small curl far up
    'blueberry': dict(high=186, wide=101, belly=.43, neck=18, fall=1.45, foot=2.5, back=-10,
                      feather=((0, 0, 16), (1, 12, 15), (10, 23, 15), (24, 24, 15), (34, 16, 15), (36, 8, 10)),
                      tail=(26, .4), eyes=100, beak=1.15, lean=0),
    # Bob: short, solid and round, and his feather is a bobble
    'rose': dict(high=104, wide=86, belly=.44, neck=17, fall=1.7, foot=3, back=-4,
                 feather=((0, 0, 15), (0, 9, 13), (1, 20, 13), (3, 33, 22), (4, 45, 25), (5, 55, 20)),
                 tail=(22, .5), eyes=58, beak=1.1, lean=0),
    # a pear with a leaf standing straight up
    'leaf': dict(high=136, wide=74, belly=.27, neck=9, fall=.72, foot=2.7, back=0,
                 feather=((0, 0, 8), (1, 14, 9), (5, 32, 18), (10, 50, 21), (15, 68, 13), (19, 82, 2)),
                 tail=(18, .22), eyes=56, beak=.95, lean=0),
    # broad chest, narrow feet, the feather swept back
    'raspberry': dict(high=140, wide=72, belly=.64, neck=22, fall=1.5, foot=1.55, back=8,
                      feather=((0, 0, 21), (-6, 13, 19), (-22, 24, 17), (-42, 30, 14), (-60, 41, 9), (-70, 55, 3)),
                      tail=(30, .5), eyes=96, beak=1.05, lean=4),
    # a long drop whose feather hangs down in front
    'plum': dict(high=150, wide=62, belly=.3, neck=17, fall=.85, foot=2.3, back=-12,
                 feather=((0, 0, 17), (4, 20, 17), (24, 34, 16), (50, 32, 16), (70, 14, 17), (77, -12, 16)),
                 tail=(22, .3), eyes=66, beak=.95, lean=-4),
    # square and sturdy, the curl rolled to the back
    'chestnut': dict(high=134, wide=72, belly=.46, neck=25, fall=2, foot=4.2, back=2,
                     feather=((0, 0, 23), (-4, 17, 21), (-20, 32, 21), (-42, 32, 21), (-57, 17, 21), (-56, 4, 15)),
                     tail=(20, .4), eyes=82, beak=1.1, lean=0),
    # a flat dumpling with a pinch on top
    'mochi': dict(high=80, wide=100, belly=.42, neck=12, fall=1.5, foot=2.8, back=0,
                  feather=((0, 0, 12), (0, 6, 11), (1, 12, 11), (3, 18, 11), (5, 23, 9), (6, 27, 6)),
                  tail=(18, .5), eyes=42, beak=.95, lean=0),
}
ORDER = ('persimmon', 'lilac', 'butter', 'blueberry', 'rose', 'leaf', 'raspberry', 'plum', 'chestnut', 'mochi')


def half(b, up):
    """Half the body's width at a height."""
    t = min(max(up / b['high'], 0), 1)
    if t < b['belly']:
        return b['wide'] * (1 - ((b['belly'] - t) / b['belly']) ** b['foot'] * .93) ** (1 / b['foot'])
    s = ((t - b['belly']) / (1 - b['belly'])) ** b['fall']
    return b['neck'] + (b['wide'] - b['neck']) * (math.cos(math.pi * s) + 1) / 2


def center(b, up):
    t = max(0, up / b['high'] - .45) / .55
    return b['back'] * t * t * (3 - 2 * min(t, 1))


def spine(b, steps=14):
    """The feather's line, smooth through its points: along, up, thickness."""
    p = [(b['back'] + x, b['high'] + y, r) for x, y, r in b['feather']]
    p = [tuple(2 * m - n for m, n in zip(p[0], p[1]))] + p + [p[-1]]
    out = []
    for i in range(1, len(p) - 2):
        for n in range(steps):
            t = n / steps
            out.append(tuple(.5 * (2 * w + (c - a) * t + (2 * a - 5 * w + 4 * c - d) * t * t + (3 * w - a - 3 * c + d) * t ** 3)
                             for a, w, c, d in zip(*p[i - 1:i + 3])))
    return out + [p[-2]]


def shape(b):
    """The outline with the feet at 0 and up as minus."""
    ups = [b['high'] * n / 60 for n in range(61)]
    body = Polygon([(center(b, u) - half(b, u), -u - 2) for u in ups] + [(center(b, u) + half(b, u), -u - 2) for u in reversed(ups)])
    line = [Point(x, -y - 2).buffer(max(r, 1)) for x, y, r in spine(b)]
    feather = [unary_union([one, two]).convex_hull for one, two in zip(line, line[1:])]
    size, where = b['tail']
    up = b['high'] * where
    edge = center(b, up) - half(b, up)
    tail = Polygon([(edge + 24, -up - size), (edge - size * .7, -up - size * .55), (edge + 14, -up + size * .8)]).buffer(2)
    return soft(unary_union([soft(unary_union([body, tail, *feather[:14]]), 24), *feather]), 5).simplify(.15)


def soft(whole, r):
    """Inner corners filled to a round of this size."""
    return whole.buffer(r).buffer(-r)


def drawn(name, solid=False):
    """One bird with its feet on y = 0, around x = 0."""
    c = q.SETS[name]
    if name == 'persimmon':
        bird = f'<g transform="translate(-101 -203)">{q.quail()}</g>'
        if solid:
            bird = (f'<g transform="translate(-101 -203)">{q.shape(q.outline(q.REST["feather"], q.TURNED), INK)}'
                    f'{q.feet(dict(bill=INK))}</g>')
        return bird
    b, whole = BUILDS[name], shape(BUILDS[name])
    whole = affinity.translate(affinity.rotate(whole, b['lean'], origin=(0, 0)), 0, -11)
    d = 'M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in whole.exterior.coords[:-1]) + 'Z'
    for hole in whole.interiors:
        d += 'M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in hole.coords[:-1]) + 'Z'
    apart = min(23, half(b, 14) * .42)
    feet = ''.join(q.oval(x, -11, 14 * min(1, apart / 18), 8, INK if solid else c['bill'], f' stroke="{INK}" stroke-width="{q.LINE}"')
                   for x in (-apart, apart))
    body = path(d, INK if solid else c['body'], f' fill-rule="evenodd" stroke="{INK}" stroke-width="{q.LINE}" stroke-linejoin="round"')
    if solid:
        return feet + body
    up = b['eyes']
    wide, mid = min(half(b, up), 92), center(b, up)
    face = ''.join(q.oval(mid + wide * at, -up - 13, 5.6, 7, INK) for at in (-.17, .62))
    face += f'<g transform="translate({mid + .25 * wide:.1f} {-up - 3}) scale({b["beak"]}) translate(-122 -132)">{q.bill(q.REST, c)}</g>'
    low = up * .62
    for s in (-1, 1):  # the folds of the wings, from the edge inward
        y, k = -low - 11, min(1, b['wide'] / 75)
        x = center(b, low + 9 * k) + s * half(b, low + 9 * k)
        face += stroke(f'M{x:.1f} {y - 9 * k:.1f}Q{x - s * 20 * k:.1f} {y - 9 * k:.1f} {x - s * 20 * k:.1f} {y + 9 * k:.1f}', INK, q.LINE)
    return feet + body + f'<g transform="rotate({b["lean"]})">{face}</g>'


def lineup():
    """Two rows of five, each with its outlines under it."""
    rooms, out = {'butter': 150, 'mochi': 250, 'rose': 250, 'blueberry': 262, 'lilac': 170}, ''
    for row in range(2):
        five = ORDER[row * 5:row * 5 + 5]
        gap = (1240 - sum(rooms.get(n, 215) for n in five)) / 6
        x = gap
        for name in five:
            room = rooms.get(name, 215)
            at = x + room / 2
            out += q.oval(at, 268 + row * 600, room * .3, 6, INK, ' fill-opacity=".12"')
            out += f'<g transform="translate({at:.0f} {268 + row * 600})">{drawn(name)}</g>'
            out += f'<g transform="translate({at:.0f} {548 + row * 600})">{drawn(name, True)}</g>'
            x += room + gap
    return svg(1240, 1190, out, '#FBF6EC')


def tables(name):
    """The build for quail3d.h: nine rings (height, radius, centre) and the feather's six points."""
    b = BUILDS[name]
    rings = [(b['high'] * t, half(b, b['high'] * t), center(b, b['high'] * t)) for t in (.02, .1, .22, .4, .55, .68, .79, .89, .97)]
    return rings, [(b['back'] + x, b['high'] + y + 6, r) for x, y, r in b['feather']]


if __name__ == '__main__':
    with open(sys.argv[1], 'w') as f:
        f.write(lineup())
