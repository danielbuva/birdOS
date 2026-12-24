#!/usr/bin/env python3
"""The quail as a merchandise character, to choose from: python3 character.py writes svg/character-*.svg.

One bold shape, one even outline, flat colour, tiny eyes set wide, hardly any expression, and the curl.
All but the chosen one go."""
import os

from build import AMBER, CREAM, HERE, INK, at, path, stroke, svg

LINE = 7
WHITE = '#FFF8EE'


def oval(x, y, rx, ry, fill, more=''):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{fill}"{more}/>'


def shape(d, fill):
    """A flat shape with the outline drawn inside and outside its edge alike."""
    return path(d, fill, f' stroke="{INK}" stroke-width="{LINE}" stroke-linejoin="round"')


def curl(x, y, fill, size=1.0):
    """The feather: a stem that bends over and ends in a ball. It roots at (x, y)."""
    def p(a, b):
        return f'{x + a * size:.1f} {y + b * size:.1f}'
    line = f'M{p(0, 8)}C{p(-3, -20)} {p(6, -42)} {p(28, -42)}C{p(42, -42)} {p(50, -34)} {p(50, -22)}'
    w, r = 12 * size, 12 * size
    bx, by = x + 44 * size, y - 21 * size
    return (stroke(line, INK, w + 2 * LINE) + oval(bx, by, r + LINE, r + LINE, INK)
            + stroke(line, fill, w) + oval(bx, by, r, r, fill))


def face(x, y, apart, size=1.0, bill=AMBER):
    """Two small eyes far apart and a bill between them, a little lower."""
    e = ''.join(oval(x + s * apart, y, 5.2 * size, 7 * size, INK) for s in (-1, 1))
    b = oval(x, y + 8 * size, 12 * size, 8.5 * size, bill, f' stroke="{INK}" stroke-width="{LINE * .75}"')
    return e + b


def feet(x1, x2, y, fill=AMBER):
    return ''.join(oval(x, y, 13, 8, fill, f' stroke="{INK}" stroke-width="{LINE}"') for x in (x1, x2))


def inside(name, d, inner):
    """Fill the shape's inside, then draw its outline once more on top."""
    return (f'<clipPath id="{name}"><path d="{d}"/></clipPath><g clip-path="url(#{name})">{inner}</g>'
            + path(d, 'none', f' stroke="{INK}" stroke-width="{LINE}"'))


def bean(body='#FF9DB8', feather='#D93A6B', belly=WHITE):
    """One bean with a light belly."""
    d = 'M100 58C146 58 172 86 174 128C176 170 152 190 100 190C48 190 24 170 26 128C28 86 54 58 100 58Z'
    return (feet(76, 124, 192) + curl(92, 56, feather) + shape(d, body) + inside('bean', d, oval(100, 194, 54, 38, belly))
            + stroke('M27 138Q44 142 42 160', INK, LINE) + stroke('M173 138Q156 142 158 160', INK, LINE) + face(100, 112, 42))


def big_head(main='#6B4FC0', light=WHITE):
    """A wide head on a small body, the cap worn like a hood."""
    head = 'M100 40C156 40 188 66 188 102C188 138 154 156 100 156C46 156 12 138 12 102C12 66 46 40 100 40Z'
    body = 'M64 146C58 178 66 192 100 192C134 192 142 178 136 146Z'
    wing = 'M62 156C46 158 38 170 42 180C54 182 64 174 66 166Z'
    wing2 = 'M138 156C154 158 162 170 158 180C146 182 136 174 134 166Z'
    hood = path('M0 104C50 68 150 68 200 104V0H0Z', main)
    return (feet(84, 116, 193) + curl(92, 44, main, .95) + shape(wing, main) + shape(wing2, main) + shape(body, main)
            + shape(head, light) + inside('head', head, hood) + face(100, 116, 52))


def side(main='#D08A4E', feather='#6A3A26', band=CREAM):
    """The first quail boiled down to a drop, seen from the side, in a real quail's browns."""
    body = 'M10 128C40 126 46 60 110 58C156 58 182 88 182 126C182 168 150 190 104 190C54 190 22 168 10 128Z'
    return (feet(84, 122, 192) + curl(110, 58, feather) + shape('M174 100C190 100 200 108 202 118C194 126 184 128 172 126Z', AMBER)
            + shape(body, main) + stroke('M130 82C106 94 104 132 144 142', band, 10) + stroke('M50 128C58 160 92 160 98 132', INK, LINE)
            + oval(154, 108, 5.6, 7.6, INK))


def cream(main=WHITE, accent='#3C5BE0'):
    """Pale all over; only the feather, the wings and the bill have color."""
    body = 'M100 66C160 66 190 96 190 134C190 172 160 190 100 190C40 190 10 172 10 134C10 96 40 66 100 66Z'
    wing = 'M12 138C36 134 46 152 36 172C18 174 6 160 12 138Z'
    wing2 = 'M188 138C164 134 154 152 164 172C182 174 194 160 188 138Z'
    return (feet(76, 124, 192) + curl(92, 64, accent, 1.12) + shape(body, main) + shape(wing, accent) + shape(wing2, accent)
            + face(100, 120, 48))


COMMA = ('M20 140C20 104 48 92 62 66C68 54 68 44 74 32C84 8 112 -2 136 5C160 12 170 35 159 51C149 65 128 62 121 48'
         'C117 41 108 43 107 53C107 65 116 72 130 78C162 90 182 110 182 140C182 174 152 190 101 190C50 190 20 174 20 140Z')


def comma(main='#FF8A3C', bill='#FFD34D'):
    """The whole bird is the curl: one line from foot to feather."""
    return (feet(78, 124, 192, bill) + shape(COMMA, main) + stroke('M21 146Q41 146 41 164', INK, LINE)
            + stroke('M181 146Q161 146 161 164', INK, LINE) + face(101, 126, 45, bill=bill))


# body and bill: persimmon, lilac, butter, navy, rose, leaf
COLORS = (('#FF8A3C', '#FFD34D'), ('#B9A2F2', '#FFC24A'), ('#FFD65C', '#F0603E'), ('#3E63DD', '#FFC24A'),
          ('#FF8FB1', '#FFE07A'), ('#8CC152', '#FFE07A'))

# 16 px, placed by hand: O body, o half body, K eye, Y bill and feet.
PIXELS = """
................
......oOOOo.....
.....oOOOOOo....
.....OOO.oOO....
....oOO...o.....
....OOOo........
...oOOOOOo......
...OOOOOOOOo....
..OOOOOOOOOOo...
.oOOOOOOOOOOOo..
.OOKOOOOOOOKOO..
.OOKOOYYYOOKOO..
.OOOOOOYOOOOOO..
.oOOOOOOOOOOOo..
..oOOOOOOOOOo...
....YY...YY.....
"""


def comma_16(main='#FF8A3C', bill='#FFD34D'):
    fills = {'O': main, 'o': main, 'K': INK, 'Y': bill}
    return svg(16, 16, ''.join(f'<rect x="{x}" y="{y}" width="1" height="1" fill="{fills[c]}"'
                               + (' fill-opacity=".5"/>' if c == 'o' else '/>')
                               for y, row in enumerate(PIXELS.split()) for x, c in enumerate(row) if c != '.'))


def backing(colour, width):
    """The white edge a sticker or a key ring charm is cut with."""
    edge = f' stroke="{colour}" stroke-width="{width}" stroke-linejoin="round"'
    return path(COMMA, colour, edge) + ''.join(oval(x, 192, 13, 8, colour, edge) for x in (78, 124))


def sticker():
    bird = backing(WHITE, 34) + comma()
    return at(18, 4, 1, f'<g opacity=".22" transform="translate(5 7)">{backing(INK, 34)}</g>' + bird, -7)


def key_ring():
    """A flat acrylic charm: a hole in the edge above the curl, a link and the ring."""
    metal, shade = '#C9CDD6', '#7D8390'
    def wire(d, w):
        return stroke(d, INK, w + 5) + stroke(d, shade, w) + stroke(d, metal, w * .5)
    ring = 'M108 -170A46 46 0 1 1 107.900 -170Z'.replace('.900', '.9')
    links = ''.join(wire(f'M108 {y}a7 10 0 1 1 -.1 0Z', 4) for y in (-78, -58))
    return (wire(ring, 7) + links + oval(108, -22, 17, 17, INK) + backing(INK, 40) + oval(108, -22, 14, 14, WHITE)
            + backing(WHITE, 34) + oval(108, -24, 6.5, 6.5, INK) + wire('M108 -38a7 10 0 1 1 -.1 0', 4) + comma())


OPTIONS = (bean, big_head, side, cream, comma)

if __name__ == '__main__':
    box = '-14 -14 228 228'
    files = {f'{n}-{draw.__name__}': svg(420, 420, draw(), box=box) for n, draw in enumerate(OPTIONS, 1)}
    for n, pair in enumerate(COLORS, 1):
        files[f'comma-color-{n}'] = svg(420, 420, comma(*pair), box=box)
    files['comma-16'] = comma_16()
    files['comma-sticker'] = svg(480, 480, sticker(), box='-30 -30 270 270')
    files['comma-key-ring'] = svg(360, 600, key_ring(), box='-24 -190 252 420')
    for name, text in files.items():
        with open(os.path.join(HERE, 'svg', f'character-{name}.svg'), 'w') as f:
            f.write(text)
