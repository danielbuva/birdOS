#!/usr/bin/env python3
"""The orange quail whose whole body sweeps up into its feather: python3 quail.py writes svg/quail-*.svg.

One bold shape, one even outline, flat color. Its quirk: the feather says what it feels. It stands up like
an exclamation mark when something startles it, hangs when it is tired, and springs when it is glad.
It looks to one side, with one wing, short legs in the outline's line and a pale underside: a face from the
front with the beak over the mouth, two paddle wings and a scaled belly looked like Duolingo's owl.
A pose is a dict of numbers, so any pose can turn into any other; animate.py does that. A color set is a
change of palette and nothing else, so every pose exists in every set.

    python3 quail.py          # every pose in orange, and the resting quail in every set
    python3 quail.py plum     # every pose in one set"""
import os
import sys

from build import HERE, INK, path, stroke, svg

LINE = 7
DEEP = '#5A1420'  # the inside of an open mouth

# The official color sets: body, underside, dark tone for lettering, bill. Persimmon is the main one.
# The outline and the eyes are always INK.
SETS = {
    'persimmon': dict(body='#FF8A3C', belly='#FFF1DC', dark='#C9502A', bill='#FFD34D'),
    'lilac': dict(body='#B9A2F2', belly='#F6F0FF', dark='#7C5FCB', bill='#FFC24A'),
    'butter': dict(body='#FFD65C', belly='#FFF8E2', dark='#D98E1F', bill='#F0603E'),
    'blueberry': dict(body='#5B7DEB', belly='#E8EEFF', dark='#2F4CB3', bill='#FFC24A'),
    'rose': dict(body='#FF8FB1', belly='#FFF0F4', dark='#D3476F', bill='#FFE07A'),
    'leaf': dict(body='#8CC152', belly='#F4F9E4', dark='#4F8426', bill='#FFE07A'),
    'raspberry': dict(body='#E0527D', belly='#FFE3EB', dark='#A32650', bill='#FFD34D'),
    'plum': dict(body='#8A6FDB', belly='#EDE6FF', dark='#553BA6', bill='#FFB23E'),
    'chestnut': dict(body='#D08A4E', belly='#FFF1DC', dark='#6A3A26', bill='#FFC24A'),
    'mochi': dict(body='#FFF8EE', belly='#D5DFFF', dark='#3C5BE0', bill='#FFB23E'),
}
MAIN = SETS['persimmon']
GROUND = 192
FACE = 138  # the bill; the head is turned to the right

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
REST = dict(feather=FEATHER['rest'], wide=1, tall=1, lean=0, up=0, wing=0, open=0, gasp=0, eye=1, flat=0, smile=0, look=0, size=1)


def pose(**k):
    if isinstance(k.get('feather'), str):
        k['feather'] = FEATHER[k['feather']]
    return {**REST, **k}


POSES = {
    'hello': pose(lean=-5, wing=1),
    'happy': pose(wide=1.04, tall=.96, lean=5, smile=1, wing=.35),
    'excited': pose(feather='spring', wide=.97, tall=1.04, up=26, wing=1, open=1),
    'sleepy': pose(feather='droop', wide=1.07, tall=.9, lean=3, eye=0),
    'unimpressed': pose(feather='flat', flat=1, look=-1, lean=-4),
    'startled': pose(feather='bang', wide=.95, tall=1.06, up=8, wing=.75, gasp=1, size=1.3),
}


def oval(x, y, rx, ry, fill, more=''):
    return f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{fill}"{more}/>'


def shape(d, fill, width=LINE):
    return path(d, fill, f' stroke="{INK}" stroke-width="{width}" stroke-linejoin="round"')


def outline(feather):
    curves = ''.join('C' + ' '.join(f'{v:.1f}' for v in feather[i:i + 6]) for i in range(0, 36, 6))
    return BACK + curves + FRONT


def wing(lifted, c):
    """One wing, on the side we see. It points at the tail and swings up from the shoulder."""
    d = 'M12 -9C20 2 12 17 -6 18C-24 19 -39 11 -47 -3C-30 -1 -8 -18 12 -9Z'
    place = f'translate({74 - 6 * lifted:.1f} {143 - 15 * lifted:.1f}) rotate({6 + 46 * lifted:.1f})'
    size = f'scale({1 + .5 * lifted:.3f} {1 + .15 * lifted:.3f})'
    return f'<g transform="{place} {size}">{shape(d, c['body'], LINE / (1 + .3 * lifted))}</g>'


def legs():
    """Two short legs drawn with the outline's own line, for a bird that runs."""
    return ''.join(stroke(f'M{x} 184V{GROUND + 9}H{x + 13}', INK, LINE) for x in (92, 126))


def eyes(p):
    out, y = '', 118
    for x in (FACE - 35, FACE + 29):
        x += 5 * p['look']
        if p['smile'] > .5:
            out += stroke(f'M{x - 7} {y + 3}Q{x} {y - 9} {x + 7} {y + 3}', INK, 6)
        elif p['flat'] > .5:
            out += stroke(f'M{x - 7} {y}H{x + 7}', INK, 6)
        elif p['eye'] < .15:
            out += stroke(f'M{x - 7} {y}Q{x} {y + 8} {x + 7} {y}', INK, 6)
        else:
            out += oval(x, y, 5.6 * p['size'], 7 * p['size'] * p['eye'], INK)
    return out


def bill(p, c):
    """A small beak that points where the head does. Glad, it opens sideways; startled, it is a round O."""
    x, y, o, g = FACE + 5 * p['look'], 128, p['open'], p['gasp']
    if g > .3:
        # The beak from the front, all mouth: a peak at the top, and nothing drawn inside but the hole.
        ring = f'M0 -17C9 -16 17 -5 17 5C17 15 9 21 0 21C-9 21 -17 15 -17 5C-17 -5 -9 -16 0 -17Z'
        return (f'<g transform="translate({x} {y + 7}) scale({g:.3f})">{shape(ring, c['bill'], 5.5)}'
                f'{oval(0, 5, 8.5, 10.5, DEEP)}</g>')
    if o < .05:
        return shape(f'M{x - 9} {y - 4}C{x - 6} {y - 11} {x + 4} {y - 10} {x + 14} {y + 3}C{x + 6} {y + 8} {x - 3} {y + 9} {x - 8} {y + 6}'
                     f'C{x - 11} {y + 3} {x - 11} {y} {x - 9} {y - 4}Z', c['bill'], 5.5)
    x, y = x - 4 * o, y + 3 * o
    top, low = y + 2 - 10 * o, y + 5 + 14 * o
    whole = (f'M{x - 11} {y - 2}C{x - 8} {y - 11 - 3 * o:.1f} {x + 5} {y - 10 - 6 * o:.1f} {x + 18} {top:.1f}L{x + 10} {low:.1f}'
             f'C{x} {low + 1:.1f} {x - 12} {y + 8 + 4 * o:.1f} {x - 11} {y - 2}Z')
    gape = f'M{x - 4} {y + 3}L{x + 18} {top:.1f}L{x + 10} {low:.1f}Z'
    return shape(whole, c['bill'], 5.5) + path(gape, DEEP) + path(whole, 'none', f' stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"')


def quail(p=REST, c=MAIN, name='quail'):
    """The quail in a pose and a color set. Its feet stand on y = 204."""
    d = outline(p['feather'])
    edge = path(d, 'none', f' stroke="{INK}" stroke-width="{LINE}" stroke-linejoin="round"')
    under = path('M0 150C40 186 120 190 200 128V200H0Z', c['belly'])
    body = (shape(d, c['body']) + f'<clipPath id="{name}"><path d="{d}"/></clipPath><g clip-path="url(#{name})">{under}</g>'
            + edge + wing(p['wing'], c))
    squash = (f'translate(108 {GROUND - p["up"]:.1f}) rotate({p["lean"]:.2f}) scale({p["wide"]:.3f} {p["tall"]:.3f}) '
              f'translate(-108 -{GROUND})')
    return f'<g transform="translate(0 {-p["up"]:.1f})">{legs()}</g><g transform="{squash}">{body}{eyes(p)}{bill(p, c)}</g>'


def shadow(p):
    """For scenes with a floor: it shrinks as the quail leaves the ground."""
    s = 1 - p['up'] / 90
    return oval(108, GROUND + 13, 66 * s, 7 * s, INK, ' fill-opacity=".14"')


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
