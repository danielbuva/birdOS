#!/usr/bin/env python3
"""The orange quail whose whole body sweeps up into its feather: python3 quail.py writes svg/quail-*.svg.

One bold shape, one even outline, flat color. Its quirk: the feather says what it feels. It stands up like
an exclamation mark when something startles it, hangs when it is tired, and springs when it is glad.
It is not tied to one angle: the front, turned, side and back views are the same bird, with one outline, one
curl and one face, and every mood exists in each. The turned view is the fixed one for the logo and icons. A mouth
below the beak, paddle wings and a scaled belly looked like Duolingo's owl, so from the front the beak is a
plain oval that opens as an O.
A pose is a dict of numbers, so any pose can turn into any other; animate.py does that. A color set is a
change of palette and nothing else, so every pose exists in every set.

    python3 quail.py          # every mood from every side in orange, and the resting quail in every set
    python3 quail.py plum     # every mood from every side in one set"""
import os
import sys

from drawing import HERE, INK, path, stroke, svg

LINE = 7
DEEP = '#5A1420'  # the inside of an open mouth

# The official color sets: body, then bill and feet. Persimmon is the main one.
# The outline and the eyes are always INK.
SETS = {
    'persimmon': dict(body='#FF8A3C', bill='#FFD34D'),
    'lilac': dict(body='#B9A2F2', bill='#FFC24A'),
    'butter': dict(body='#FFD65C', bill='#F0603E'),
    'blueberry': dict(body='#5B7DEB', bill='#FFC24A'),
    'rose': dict(body='#FF8FB1', bill='#FFE07A'),
    'leaf': dict(body='#8CC152', bill='#FFE07A'),
    'raspberry': dict(body='#E0527D', bill='#FFD34D'),
    'plum': dict(body='#8A6FDB', bill='#FFB23E'),
    'chestnut': dict(body='#D08A4E', bill='#FFC24A'),
    'mochi': dict(body='#FFF8EE', bill='#FFB23E'),
}
MAIN = SETS['persimmon']
GROUND = 192

# The outline: tail and back, then the feather (six curves, one set for each mood), then the front and belly.
# Left side from the foot of the body up to the feather, for each view: front, turned, side. The curl, the
# height, the width and the rest of the outline never change, which is what makes it one bird.
BACK = ((20, 128, 23, 119, 28, 111, 29, 110, 29, 109, 30, 108, 34, 101, 39, 95, 44, 89, 51, 81, 57, 76, 62, 66),
        (20, 131, 18, 125, 12, 119, 9, 116, 11, 114, 15, 114, 25, 113, 34, 105, 42, 95, 51, 84, 57, 76, 62, 66),
        (17, 129, 10, 118, 3, 108, 0, 103, 3, 100, 8, 102, 22, 106, 34, 100, 43, 90, 52, 80, 58, 75, 62, 66))
FRONT = 'C162 90 182 110 182 140C182 174 152 190 101 190C50 190 22 174 20 140Z'
FRONT_VIEW, TURNED, SIDE = 0, 1, 2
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
REST = dict(turn=TURNED, feather=FEATHER['rest'], wide=1, tall=1, lean=0, up=0, open=0, gasp=0, eye=1, flat=0, smile=0, look=0, size=1)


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
    'startled': pose(feather='bang', wide=.95, tall=1.06, up=8, gasp=1, size=1.5),
}


def oval(x, y, rx, ry, fill, more=''):
    return f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{fill}"{more}/>'


def shape(d, fill, width=LINE):
    return path(d, fill, f' stroke="{INK}" stroke-width="{width}" stroke-linejoin="round"')


def between(turn, *views):
    """A number for each view, and any place between two of them."""
    i = min(int(turn), len(views) - 2)
    return views[i] + (views[i + 1] - views[i]) * (turn - i)


def curves(numbers):
    return ''.join('C' + ' '.join(f'{v:.1f}' for v in numbers[i:i + 6]) for i in range(0, len(numbers), 6))


def outline(feather, turn=TURNED):
    return 'M20 140' + curves([between(turn, *v) for v in zip(*BACK)]) + curves(feather) + FRONT


def wings(turn, c):
    """Two folds from the front. From the side, the whole wing, pointing at the tail."""
    if turn > 1.5:
        d = 'M12 -9C20 2 12 17 -6 18C-24 19 -39 11 -47 -3C-30 -1 -8 -18 12 -9Z'
        return f'<g transform="translate(78 149) rotate(6)">{shape(d, c['body'])}</g>'
    return stroke('M21 148Q41 148 41 166', INK, LINE) + stroke('M181 146Q161 146 161 164', INK, LINE)


def feet(c):
    return ''.join(oval(x, GROUND, 14, 8, c['bill'], f' stroke="{INK}" stroke-width="{LINE}"') for x in (78, 124))


def eyes(p):
    out, y = '', between(p['turn'], 125, 122, 121)
    for x in (between(p['turn'], 56, 87, 101), between(p['turn'], 146, 151, 164)):
        x += 5 * p['look']
        if p['smile'] > .5:
            out += stroke(f'M{x - 7} {y + 3}Q{x} {y - 9} {x + 7} {y + 3}', INK, 6)
        elif p['flat'] > .5:
            out += stroke(f'M{x - 7} {y}H{x + 7}', INK, 6)
        elif p['eye'] < .15:
            out += stroke(f'M{x - 7} {y}Q{x} {y + 8} {x + 7} {y}', INK, 6)
        else:
            out += oval(x, y, 5.6 * p['size'], 7 * p['size'] * p['eye'], INK)
            if p['size'] > 1.2:  # only a startled eye shines
                out += oval(x + 2.6, y - 4, 2.6, 3.2, '#FFFFFF')
    return out


def bill(p, c):
    """A small beak that points where the head does. Glad, it opens sideways; startled, it is a round O."""
    x, y, o, g = between(p['turn'], 101, 122, 137) + 5 * p['look'], 132, p['open'], p['gasp']
    front = p['turn'] < .5
    if front:  # no mouth below the beak: from the front it always opens as the O
        g = max(g, .8 * o)
    if g > .3:
        # The beak from the front, all mouth: a peak at the top, and nothing drawn inside but the hole.
        ring = f'M0 -17C9 -16 17 -5 17 5C17 15 9 21 0 21C-9 21 -17 15 -17 5C-17 -5 -9 -16 0 -17Z'
        return (f'<g transform="translate({x} {y + 7}) scale({g:.3f})">{shape(ring, c['bill'], 5.5)}'
                f'{oval(0, 5, 8.5, 10.5, DEEP)}</g>')
    if front:
        return oval(x, y, 11.5, 8, c['bill'], f' stroke="{INK}" stroke-width="6"')
    if o < .05:
        return shape(f'M{x - 9} {y - 4}C{x - 6} {y - 11} {x + 4} {y - 10} {x + 14} {y + 3}C{x + 6} {y + 8} {x - 3} {y + 9} {x - 8} {y + 6}'
                     f'C{x - 11} {y + 3} {x - 11} {y} {x - 9} {y - 4}Z', c['bill'], 5.5)
    x, y = x - 4 * o, y + 3 * o
    top, low = y + 2 - 10 * o, y + 5 + 14 * o
    whole = (f'M{x - 11} {y - 2}C{x - 8} {y - 11 - 3 * o:.1f} {x + 5} {y - 10 - 6 * o:.1f} {x + 18} {top:.1f}L{x + 10} {low:.1f}'
             f'C{x} {low + 1:.1f} {x - 12} {y + 8 + 4 * o:.1f} {x - 11} {y - 2}Z')
    gape = f'M{x - 4} {y + 3}L{x + 18} {top:.1f}L{x + 10} {low:.1f}Z'
    return shape(whole, c['bill'], 5.5) + path(gape, DEEP) + path(whole, 'none', f' stroke="{INK}" stroke-width="5.5" stroke-linejoin="round"')


def quail(p=REST, c=MAIN):
    """The quail in a pose and a color set. Its feet stand on y = 203."""
    body = shape(outline(p['feather'], p['turn']), c['body']) + wings(p['turn'], c)
    squash = (f'translate(108 {GROUND - p["up"]:.1f}) rotate({p["lean"]:.2f}) scale({p["wide"]:.3f} {p["tall"]:.3f}) '
              f'translate(-108 -{GROUND})')
    return f'<g transform="translate(0 {-p["up"]:.1f})">{feet(c)}</g><g transform="{squash}">{body}{eyes(p)}{bill(p, c)}</g>'


def behind(p=REST, c=MAIN):
    """Seen from the back: the same outline the other way round, a tail in the middle, no face."""
    tail = 'M84 166C90 150 98 142 104 134C108 142 116 152 120 166C112 176 92 176 84 166Z'
    body = shape(outline(p['feather'], FRONT_VIEW), c['body']) + wings(FRONT_VIEW, c) + shape(tail, c['body'])
    return (f'<g transform="translate(202 {-p["up"]:.1f}) scale(-1 1)">{feet(c)}<g transform="translate(108 {GROUND}) rotate({p["lean"]:.2f}) '
            f'scale({p["wide"]:.3f} {p["tall"]:.3f}) translate(-108 -{GROUND})">{body}</g></g>')


def shadow(p):
    """For scenes with a floor: it shrinks as the quail leaves the ground."""
    s = 1 - p['up'] / 90
    return oval(108, GROUND + 11, 66 * s, 7 * s, INK, ' fill-opacity=".14"')


def write(name, body):
    with open(os.path.join(HERE, 'svg', f'quail-{name}.svg'), 'w') as f:
        f.write(svg(560, 560, body, box='-42 -76 296 296'))


if __name__ == '__main__':
    chosen = sys.argv[1] if len(sys.argv) > 1 else 'persimmon'
    prefix = '' if chosen == 'persimmon' else chosen + '-'
    for mood, numbers in {'rest': REST, **POSES}.items():
        for view, turn in (('front', FRONT_VIEW), ('turned', TURNED), ('side', SIDE)):
            write(f'{prefix}{mood}-{view}', quail({**numbers, 'turn': turn}, SETS[chosen]))
        write(f'{prefix}{mood}-behind', behind(numbers, SETS[chosen]))
    if len(sys.argv) == 1:
        for one, colors in SETS.items():
            write(f'in-{one}', quail(REST, colors))
