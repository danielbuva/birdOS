#!/usr/bin/env python3
"""The orange quail whose whole body sweeps up into its feather: python3 quail.py writes svg/quail-*.svg.

One bold shape, one even outline, flat color. Its quirk: the feather says what it feels. It stands up like
an exclamation mark when something startles it, hangs when it is tired, and springs when it is glad.
A pose is a dict of numbers, so any pose can turn into any other; animate.py does that. A color set is a
change of palette and nothing else, so every pose exists in every set.

    python3 quail.py          # every pose in orange, and the resting quail in every set
    python3 quail.py plum     # every pose in one set"""
import os
import sys

from build import HERE, INK, path, stroke, svg

LINE = 7

# The official color sets: body, belly, belly scales, bill and feet, mouth. Persimmon is the main one.
# The outline and the eyes are always INK.
SETS = {
    'persimmon': dict(body='#FF8A3C', belly='#FFF1DC', scales='#C9502A', bill='#FFD34D', mouth='#C9502A'),
    'lilac': dict(body='#B9A2F2', belly='#F6F0FF', scales='#7C5FCB', bill='#FFC24A', mouth='#C9502A'),
    'butter': dict(body='#FFD65C', belly='#FFF8E2', scales='#D98E1F', bill='#F0603E', mouth='#A93A22'),
    'blueberry': dict(body='#5B7DEB', belly='#E8EEFF', scales='#2F4CB3', bill='#FFC24A', mouth='#C9502A'),
    'rose': dict(body='#FF8FB1', belly='#FFF0F4', scales='#D3476F', bill='#FFE07A', mouth='#B8325A'),
    'leaf': dict(body='#8CC152', belly='#F4F9E4', scales='#4F8426', bill='#FFE07A', mouth='#C9502A'),
    'raspberry': dict(body='#E0527D', belly='#FFE3EB', scales='#A32650', bill='#FFD34D', mouth='#8E1F44'),
    'plum': dict(body='#8A6FDB', belly='#EDE6FF', scales='#553BA6', bill='#FFB23E', mouth='#C9502A'),
    'chestnut': dict(body='#D08A4E', belly='#FFF1DC', scales='#6A3A26', bill='#FFC24A', mouth='#8E3B1F'),
    'mochi': dict(body='#FFF8EE', belly='#D5DFFF', scales='#3C5BE0', bill='#FFB23E', mouth='#C9502A'),
}
MAIN = SETS['persimmon']
GROUND = 192

# The outline: tail and back, then the feather (six curves, one set for each mood), then the front and belly.
BACK = 'M8 106C24 112 34 104 47 92C62 79 80 80 87 62'
FRONT = 'C168 88 188 110 188 139C188 174 154 190 108 190C56 190 14 166 4 114C3 108 4 105 8 106Z'
FEATHER = {
    'rest': (92, 49, 91, 37, 98, 25, 109, 5, 134, -2, 153, 7, 172, 16, 177, 37, 166, 50,
             156, 62, 139, 59, 133, 47, 129, 40, 120, 42, 119, 51, 118, 63, 127, 70, 139, 75),
    'spring': (92, 46, 88, 24, 96, 4, 106, -20, 134, -28, 152, -17, 170, -5, 170, 17, 156, 25,
               143, 32, 130, 24, 128, 13, 126, 6, 117, 9, 117, 21, 115, 46, 123, 67, 139, 75),
    'droop': (91, 51, 99, 42, 112, 37, 134, 28, 164, 32, 180, 49, 193, 64, 188, 84, 173, 85,
              160, 86, 157, 74, 150, 68, 144, 63, 135, 62, 131, 66, 129, 70, 133, 73, 139, 75),
    'flat': (92, 52, 94, 42, 104, 37, 120, 30, 146, 30, 164, 32, 182, 35, 186, 56, 171, 61,
             157, 65, 148, 56, 138, 54, 130, 52, 124, 53, 123, 59, 123, 66, 129, 71, 139, 75),
    'bang': (91, 51, 101, 42, 100, 22, 98, 6, 90, -6, 91, -20, 93, -44, 135, -44, 137, -20,
             138, -6, 130, 6, 128, 22, 127, 32, 126, 40, 127, 50, 129, 61, 132, 71, 139, 75),
}
REST = dict(feather=FEATHER['rest'], wide=1, tall=1, lean=0, up=0, left=0, right=0, open=0, eye=1, lid=0, smile=0, look=0, size=1)


def pose(**k):
    if isinstance(k.get('feather'), str):
        k['feather'] = FEATHER[k['feather']]
    return {**REST, **k}


POSES = {
    'hello': pose(lean=-5, right=1),
    'happy': pose(feather='rest', wide=1.04, tall=.96, lean=5, smile=1, open=.5, left=.55, right=.55),
    'excited': pose(feather='spring', wide=.97, tall=1.04, up=26, left=1, right=1, open=1),
    'sleepy': pose(feather='droop', wide=1.07, tall=.9, lean=3, eye=0),
    'unimpressed': pose(feather='flat', lid=1, look=1, lean=-3),
    'startled': pose(feather='bang', wide=.95, tall=1.06, up=8, left=.8, right=.8, open=.7, size=1.45),
}


def oval(x, y, rx, ry, fill, more=''):
    return f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{fill}"{more}/>'


def shape(d, fill, width=LINE):
    return path(d, fill, f' stroke="{INK}" stroke-width="{width}" stroke-linejoin="round"')


def outline(feather):
    curves = ''.join('C' + ' '.join(f'{v:.1f}' for v in feather[i:i + 6]) for i in range(0, 36, 6))
    return BACK + curves + FRONT


def wing(x, y, lifted, side, c):
    """A lifted wing is a paddle behind the body. side is -1 for the left one."""
    d = 'M-10 14C6 20 30 12 36 -8C38 -18 32 -26 22 -24C6 -22 -8 -8 -14 2Z'
    turn = 62 * (1 - lifted)
    return f'<g transform="translate({x} {y}) scale({side * 1.25} 1.25) rotate({turn:.1f})">{shape(d, c['body'], LINE / 1.25)}</g>'


def folded(side):
    return stroke('M40 134Q62 140 58 163' if side < 0 else 'M187 142Q166 143 166 162', INK, LINE)


def eyes(p, c):
    out = ''
    for x in (70, 156):
        y = 120
        if p['smile'] > .5:
            out += stroke(f'M{x - 8} {y + 3}Q{x} {y - 11} {x + 8} {y + 3}', INK, 6)
        elif p['eye'] < .15:
            out += stroke(f'M{x - 8} {y}Q{x} {y + 9} {x + 8} {y}', INK, 6)
        else:
            s = p['size']
            dx = 3 * p['look']
            out += oval(x + dx, y, 5.8 * s, 7.6 * s * p['eye'], INK)
            if s > 1.2:
                out += oval(x + 2, y - 3, 2.4, 2.8, '#FFFFFF')
            if p['lid'] > .05:
                edge = y - 9 + 8 * p['lid']
                out += path(f'M{x - 11} {y - 13}H{x + 14}V{edge:.1f}H{x - 11}Z', c['body']) + stroke(f'M{x - 8} {edge:.1f}H{x + 12}', INK, 5.5)
    return out


def bill(p, c):
    x, y, o = 113 + 3 * p['look'], 128, p['open']
    out = ''
    if o > .05:
        out += shape(f'M{x - 9} {y}C{x - 8} {y + 10 + 9 * o:.1f} {x + 8} {y + 10 + 9 * o:.1f} {x + 9} {y}Z', c['mouth'], 5.5)
    drop = 11 - 4 * o
    return out + shape(f'M{x - 13} {y - 5}C{x - 9} {y - 10} {x + 9} {y - 10} {x + 13} {y - 5}'
                       f'C{x + 15} {y} {x + 4} {y + drop} {x} {y + drop}C{x - 4} {y + drop} {x - 15} {y} {x - 13} {y - 5}Z', c['bill'], 5.5)


def quail(p=REST, c=MAIN, scales=True, name='quail'):
    """The quail in a pose and a color set, standing on y = 192."""
    d = outline(p['feather'])
    feet = ''.join(oval(x, GROUND, 13, 8, c['bill'], f' stroke="{INK}" stroke-width="{LINE}"') for x in (84, 132))
    marks = ''.join(stroke(f'M{x - 6} {y}Q{x} {y + 7} {x + 6} {y}', c['scales'], 5)
                    for x, y in ((94, 162), (113, 162), (132, 162), (103, 174), (123, 174))) if scales else ''
    belly = (f'<clipPath id="{name}"><path d="{d}"/></clipPath><g clip-path="url(#{name})">'
             f'{oval(113, 198, 60, 48, c['belly'])}{marks}</g>')
    wings = [(p['left'], 26, 146, -1), (p['right'], 176, 138, 1)]
    behind = ''.join(wing(x, y, w, s, c) for w, x, y, s in wings if w > .1)
    front = ''.join(folded(s) for w, x, y, s in wings if w <= .1)
    body = behind + shape(d, c['body']) + belly + path(d, 'none', f' stroke="{INK}" stroke-width="{LINE}" stroke-linejoin="round"') + front
    squash = (f'translate(108 {GROUND - p["up"]:.1f}) rotate({p["lean"]:.2f}) scale({p["wide"]:.3f} {p["tall"]:.3f}) '
              f'translate(-108 -{GROUND})')
    lift = f'translate(0 {-p["up"]:.1f})'
    return f'<g transform="{lift}">{feet}</g><g transform="{squash}">{body}{eyes(p, c)}{bill(p, c)}</g>'


def shadow(p):
    """For scenes with a floor: it shrinks as the quail leaves the ground."""
    s = 1 - p['up'] / 90
    return oval(108, GROUND + 9, 66 * s, 7 * s, INK, ' fill-opacity=".14"')


def write(name, body):
    with open(os.path.join(HERE, 'svg', f'quail-{name}.svg'), 'w') as f:
        f.write(svg(560, 560, body, box='-42 -76 296 296'))


if __name__ == '__main__':
    chosen = sys.argv[1] if len(sys.argv) > 1 else 'persimmon'
    for mood, numbers in {'rest': REST, **POSES}.items():
        write(mood if chosen == 'persimmon' else f'{chosen}-{mood}', quail(numbers, SETS[chosen]))
    if len(sys.argv) == 1:
        for one, colors in SETS.items():
            write(f'in-{one}', quail(REST, colors))
