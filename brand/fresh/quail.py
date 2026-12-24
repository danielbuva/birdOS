#!/usr/bin/env python3
"""The orange quail whose whole body sweeps up into its feather: python3 quail.py writes svg/quail-*.svg.

One bold shape, one even outline, flat color. Its quirk: the feather says what it feels. It stands up like
an exclamation mark when something startles it, hangs when it is tired, and springs when it is glad.
The face looks a little to one side, with a hint of a tail: a face from the front with the beak over the
mouth, two paddle wings and a scaled belly looked like Duolingo's owl.
A pose is a dict of numbers, so any pose can turn into any other; animate.py does that. A color set is a
change of palette and nothing else, so every pose exists in every set.

    python3 quail.py          # every pose in orange, and the resting quail in every set
    python3 quail.py plum     # every pose in one set"""
import os
import sys

from build import HERE, INK, path, stroke, svg

LINE = 7
DEEP = '#5A1420'  # the inside of an open mouth

# The official color sets: body, pale and dark tones for scenes and lettering, bill and feet. Persimmon is the main one.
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
FACE = 122  # the beak; the face looks a little to the right

# The outline: tail and back, then the feather (six curves, one set for each mood), then the front and belly.
BACK = 'M20 140C20 131 18 125 12 119C9 116 11 114 15 114C25 113 34 105 42 95C51 84 57 76 62 66'
FRONT = 'C162 90 182 110 182 140C182 174 152 190 101 190C50 190 22 174 20 140Z'
FEATHER = {
    'rest': (68, 54, 68, 44, 74, 32, 84, 8, 112, -2, 136, 5, 160, 12, 170, 35, 159, 51,
             149, 65, 128, 62, 121, 48, 117, 41, 108, 43, 107, 53, 107, 65, 116, 72, 130, 78),
    'spring': (72, 48, 66, 28, 74, 6, 84, -20, 114, -28, 134, -17, 153, -5, 153, 18, 139, 26,
               126, 33, 113, 25, 111, 14, 109, 7, 101, 10, 101, 22, 100, 48, 112, 71, 130, 78),
    'droop': (69, 54, 78, 42, 94, 36, 118, 27, 148, 32, 164, 50, 177, 66, 172, 86, 157, 87,
              144, 88, 140, 75, 134, 68, 128, 62, 119, 61, 115, 65, 112, 70, 119, 75, 130, 78),
    'flat': (69, 54, 72, 43, 84, 37, 102, 29, 130, 29, 148, 32, 167, 35, 171, 57, 156, 62,
             142, 66, 132, 56, 122, 54, 113, 52, 107, 54, 107, 60, 108, 68, 117, 74, 130, 78),
    'bang': (72, 48, 82, 34, 80, 16, 78, 2, 70, -8, 71, -22, 73, -46, 117, -46, 119, -22,
             120, -8, 111, 2, 109, 18, 107, 32, 106, 42, 108, 52, 111, 65, 118, 73, 130, 78),
}
REST = dict(feather=FEATHER['rest'], wide=1, tall=1, lean=0, up=0, open=0, gasp=0, eye=1, flat=0, smile=0, look=0, size=1)


def pose(**k):
    if isinstance(k.get('feather'), str):
        k['feather'] = FEATHER[k['feather']]
    return {**REST, **k}


POSES = {
    'hello': pose(lean=-5),
    'happy': pose(wide=1.04, tall=.96, lean=5, smile=1),
    'excited': pose(feather='spring', wide=.97, tall=1.04, up=26, open=1),
    'sleepy': pose(feather='droop', wide=1.07, tall=.9, lean=3, eye=0),
    'unimpressed': pose(feather='flat', flat=1, look=-1, lean=-4),
    'startled': pose(feather='bang', wide=.95, tall=1.06, up=8, gasp=1, size=1.3),
}


def oval(x, y, rx, ry, fill, more=''):
    return f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{fill}"{more}/>'


def shape(d, fill, width=LINE):
    return path(d, fill, f' stroke="{INK}" stroke-width="{width}" stroke-linejoin="round"')


def outline(feather):
    curves = ''.join('C' + ' '.join(f'{v:.1f}' for v in feather[i:i + 6]) for i in range(0, 36, 6))
    return BACK + curves + FRONT


def feet(c):
    return ''.join(oval(x, GROUND, 14, 8, c['bill'], f' stroke="{INK}" stroke-width="{LINE}"') for x in (78, 124))


def eyes(p):
    out, y = '', 122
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
    x, y, o, g = FACE + 5 * p['look'], 132, p['open'], p['gasp']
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
    """The quail in a pose and a color set. Its feet stand on y = 203."""
    d = outline(p['feather'])
    body = (shape(d, c['body']) + stroke('M21 148Q41 148 41 166', INK, LINE) + stroke('M181 146Q161 146 161 164', INK, LINE))
    squash = (f'translate(108 {GROUND - p["up"]:.1f}) rotate({p["lean"]:.2f}) scale({p["wide"]:.3f} {p["tall"]:.3f}) '
              f'translate(-108 -{GROUND})')
    return f'<g transform="translate(0 {-p["up"]:.1f})">{feet(c)}</g><g transform="{squash}">{body}{eyes(p)}{bill(p, c)}</g>'


def shadow(p):
    """For scenes with a floor: it shrinks as the quail leaves the ground."""
    s = 1 - p['up'] / 90
    return oval(108, GROUND + 11, 66 * s, 7 * s, INK, ' fill-opacity=".14"')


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
