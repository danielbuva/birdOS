#!/usr/bin/env python3
"""Draw the fresh birdOS mascot, a quail, and everything made from it: python3 build.py"""
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
INK, CREAM = '#0B0D15', '#F6EADB'
TEAL, DEEP, AMBER = '#3FA796', '#1B6660', '#FFB23E'
DUSK, SUN = '#1A3F45', '#CF5230'
BILL, DOWN = '#E8892B', '#8AD0BB'  # the lower bill, and a chick's lighter down

# The quail lives in a box of about 200 by 190. Back, neck and feather are one line.
BODY = ('M15 132C43 131 55 106 72 80C84 63 99 53 117 49C126 46 131 39 133 29'
        'C137 11 150 2 166 3C184 4 194 17 189 30C184 43 167 44 159 32C154 24 147 26 145 36'
        'C144 44 146 49 152 53C170 61 181 78 183 98C187 152 160 190 110 190C62 190 28 169 12.5 137C11.2 134 12 132 15 132Z')
BEAK = 'M168 74C188 76 199 86 203 98C195 105 184 108 168 108Z'
WING = 'M31 138C59 133 65 101 93 101C115 101 123 128 107 145C88 165 50 158 31 138Z'
# The quail's own mark: a cream band from behind the eye to the throat, dark below the bill.
THROAT = 'M126 110C146 120 172 118 200 104V131C178 137 144 133 126 110Z'
STRAP = 'M140 62C118 74 113 102 128 121C140 136 161 141 185 131C166 131 149 125 138 112C125 97 125 78 140 62Z'
LOWER_BILL = 'M178 97C186 100 195 100 203 98C195 105 184 108 168 108V97Z'
EYE = (151, 87, 14.5)
CLIP = f'<clipPath id="quail"><path d="{BODY}"/></clipPath>'


def path(d, fill, more=''):
    return f'<path d="{d}" fill="{fill}"{more}/>'


def stroke(d, colour, width, cap='round'):
    return (f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" '
            f'stroke-linecap="{cap}" stroke-linejoin="round"/>')


def circle(x, y, r, fill):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>'


def face(strap, throat=None):
    """Whatever lies on the head ends exactly at the outline."""
    inner = (path(THROAT, throat) if throat else '') + path(STRAP, strap)
    return f'{CLIP}<g clip-path="url(#quail)">{inner}</g>'


def eye(fill, glint):
    x, y, r = EYE
    return circle(x, y, r, fill) + circle(x + 4.6, y - 4.8, 4.8, glint)


def quail():
    return (path(BEAK, AMBER) + path(LOWER_BILL, BILL) + path(BODY, TEAL) + path(WING, DEEP)
            + face(CREAM, DEEP) + eye(INK, CREAM))


def quail_mono(colour, ground, strap=True):
    """One colour: strap, wing edge and eye are cut out. Below 40 px only the eye is."""
    x, y, r = EYE
    if not strap:
        return path(BEAK, colour) + path(BODY, colour) + circle(x, y, 15, ground)
    out = (path(BEAK, colour) + stroke(BODY, ground, 6.5) + path(BODY, colour) + path(STRAP, ground)
           + path('M35 139C62 160 98 162 112 134C113 168 60 172 35 139Z', ground))
    if ground == INK:
        return out + eye(ground, colour)
    return out + circle(x, y, r, ground) + circle(x, y, 12, colour) + circle(x + 3.4, y - 3.6, 3.6, ground)


# Small sizes: a rounder bird, a larger eye, a fatter feather.
S_BODY = ('M8 152C34 146 40 106 62 82C76 67 90 59 104 53C113 48 114 38 115 29'
          'C117 10 132 0 154 0C180 0 195 13 189 29C183 42 162 41 154 29C147 24 140 30 141 44'
          'C142 50 146 53 152 56C174 66 188 82 190 102C194 160 162 198 108 198C54 198 20 182 8 152Z')
S_BEAK = 'M170 78C194 80 206 92 212 108C200 118 188 121 168 121Z'


def quail_small():
    # The eye sits on whole pixels at 32 and 48: 26.5 units are 4 and 6 of them.
    return (path(S_BEAK, AMBER) + path(S_BODY, TEAL)
            + path('M8 152C48 148 58 108 92 108C120 108 128 138 108 156C84 176 38 174 8 152Z', DEEP)
            + path('M136 58C104 74 102 108 122 126C138 140 160 142 178 134C158 130 144 122 134 108C124 92 124 74 136 58Z', CREAM)
            + circle(149.75, 86.75, 15, INK) + circle(154.5, 81.5, 5, CREAM))


# 16 and 24 px are placed by hand. T teal, C cream, K eye, A bill; small letters are half strength.
PIXELS = {16: """
................
........tTTTt...
.......TTTTTT...
.......TTtTTt...
......tTT.......
....tTTTTTt.....
...tTTTTTTTt....
...TTTTTKCTT....
..tTTTTTKKTTAa..
..TTTTTTTTTTAAA.
.TTTTTTTTTTTAa..
.TTTTTTTTTTT....
.tTTTTTTTTTT....
..tTTTTTTTTt....
....TTTTTT......
................
""", 24: """
........................
............tTTTTt......
...........tTTTTTTt.....
...........TTTTTTTT.....
..........tTTt..TTT.....
..........tTT...tt......
..........TTTt..........
........tTTTTTt.........
.......tTTTTTTTTt.......
......tTTTTcTTTTTt......
......TTTTCTKKCTTT......
.....tTTTTCTKKKTTTAa....
....tTTTTTCTKKKTTTAAAa..
....TTTTTTCCTTTTTTAAAa..
...tTTTTTTTCCTTTTTAa....
..tTTTTTTTTTCCCCTt......
.tTTTTTTTTTTTTTTTt......
.TTTTTTTTTTTTTTTTt......
.tTTTTTTTTTTTTTTT.......
..TTTTTTTTTTTTTTt.......
...tTTTTTTTTTTTt........
.....tTTTTTTTTt.........
........tTTTt...........
........................
"""}


def favicon_pixels(n):
    fills = {'T': TEAL, 'C': CREAM, 'K': INK, 'A': AMBER}
    out = ''
    for y, row in enumerate(PIXELS[n].split()):
        for x, c in enumerate(row):
            if c != '.':
                soft = ' fill-opacity=".5"' if c.islower() else ''
                if c == 'c':  # soft cream lies on the bird, not on the ground
                    out += f'<rect x="{x}" y="{y}" width="1" height="1" fill="{TEAL}"/>'
                out += f'<rect x="{x}" y="{y}" width="1" height="1" fill="{fills[c.upper()]}"{soft}/>'
    return svg(n, n, out)


# Letters: x-height 106, ascender 154, stem 28. The tall stems end in a slanted cut,
# and the bowls of b and d turn into their stems the way the quail's back turns into its tail.
def oval(cx, cy, a, b):
    return f'M{cx - a} {cy}A{a} {b} 0 1 0 {cx + a} {cy}A{a} {b} 0 1 0 {cx - a} {cy}Z'


def letters(fill, dot):
    hole = ' fill-rule="evenodd"'

    def put(x, body):
        return f'<g transform="translate({x} 0)">{body}</g>'
    b = path('M0 -145L28 -154V-87C35 -99 46 -106 60 -106C90 -106 111 -83 111 -52C111 -20 88 2 55.5 2'
             'C22 2 0 -18 0 -52Z' + oval(55.5, -51, 27.5, 31), fill, hole)
    i = path('M0 -98L28 -107V0H0Z', fill) + circle(14, -139, 17.5, dot)
    # The arm of the r is the quail's feather.
    r = path('M0 -98L28 -107V-84C34 -101 47 -109 62 -108C82 -107 93 -92 88 -77C83 -62 64 -61 57 -73'
             'C54 -81 46 -83 40 -78C32 -71 28 -60 28 -44V0H0Z', fill)
    d = path('M83 -145L111 -154V-52C111 -18 89 2 55.5 2C23 2 0 -20 0 -52C0 -83 21 -106 51 -106'
             'C65 -106 76 -99 83 -87Z' + oval(55.5, -51, 27.5, 31), fill, hole)
    cap = path(oval(66, -68, 66, 70) + oval(66, -68, 38.5, 44), fill, hole)
    s = stroke('M88 -97C82 -115 69 -124.5 50 -124.5C30 -124.5 16 -114 16 -99C16 -81 33 -75 52 -70'
               'C76 -64 92 -56 92 -38C92 -22 76 -11 52 -11C30 -11 15 -21 9 -41', fill, 26, 'butt')
    out, x = '', 0
    for body, gap in ((b, 128), (i, 53), (r, 100), (d, 129), (cap, 144), (s, 106)):
        out += put(x, body)
        x += gap
    return out, x


def at(x, y, scale, body, turn=0):
    r = f' rotate({turn})' if turn else ''
    return f'<g transform="translate({x} {y}) scale({scale}){r}">{body}</g>'


def svg(w, h, body, ground=None, box=None):
    bg = f'<rect width="{w}" height="{h}" fill="{ground}"/>' if ground else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="{box or f"0 0 {w} {h}"}">{bg}{body}</svg>\n')


def lockup(fill, dot, bird):
    word, width = letters(fill, dot)
    return at(0, 0, 1.0, bird) + at(238, 190, 1.0, word), 238 + width


def leg(hip, knee, foot, turn, size, thigh_fill=TEAL):
    """One tapering bend from thigh to ankle and a wedge of a foot; turn tips the foot."""
    (hx, hy), (kx, ky), (fx, fy) = hip, knee, foot
    dx, dy = fx - hx, fy - hy
    n = math.hypot(dx, dy)
    ux, uy = -dy / n, dx / n
    w, m, a = size * .95, size * .7, size * .42
    shin = (f'M{hx + ux * w:.1f} {hy + uy * w:.1f}Q{kx + ux * m:.1f} {ky + uy * m:.1f} {fx + ux * a:.1f} {fy + uy * a:.1f}'
            f'L{fx - ux * a:.1f} {fy - uy * a:.1f}Q{kx - ux * m:.1f} {ky - uy * m:.1f} {hx - ux * w:.1f} {hy - uy * w:.1f}Z')
    s = size
    # two toes forward, one back
    toes = f'M{-s * .9:.1f} {s * .5:.1f}Q{-s * .2:.1f} {-s * .7:.1f} {s * .5:.1f} {-s * .6:.1f}L{s * 2.7:.1f} {-s * .1:.1f}L{s * 1.2:.1f} {s * .15:.1f}L{s * 2.3:.1f} {s * .75:.1f}Z'
    soft = f' stroke="{AMBER}" stroke-width="{s * .4:.1f}" stroke-linejoin="round"'
    thigh = path(f'M{hx - s * 1.5:.1f} {hy - s}Q{hx + dx * .32:.1f} {hy + dy * .62:.1f} {hx + s * 1.5:.1f} {hy - s}Z', thigh_fill,
                 f' stroke="{thigh_fill}" stroke-width="{s * .8:.1f}" stroke-linejoin="round"')
    return path(shin, AMBER, soft) + thigh + f'<g transform="translate({fx} {fy}) rotate({turn})">{path(toes, AMBER, soft)}</g>'


def runner():
    """At full stride, leaning into it. The planted foot stands at (166, 230)."""
    return (leg((94, 172), (62, 214), (30, 194), 96, 10) + leg((122, 174), (166, 196), (164, 224), -4, 10)
            + f'<g transform="rotate(9 110 120)">{quail()}</g>')


def chick(step):
    """A chick is a ball of down with a big eye and the start of a feather. Its planted foot is at y 178."""
    strides = ((((62, 132), (40, 168), (14, 156), 100), ((84, 134), (110, 150), (104, 172), -6)),
               (((62, 132), (50, 160), (22, 162), 82), ((84, 134), (106, 154), (104, 172), -6)),
               (((60, 132), (34, 158), (6, 140), 112), ((86, 134), (118, 146), (122, 172), -6)))[step]
    body = ('M6 96C16 96 20 88 24 78C32 54 48 42 70 41C74 38 74 34 74 30C75 16 85 9 97 11C109 13 113 25 107 32'
            'C101 39 92 36 89 31C85 34 86 39 91 43C112 50 126 68 126 92C126 122 104 142 72 142C40 142 14 124 6 96Z')
    band = 'M88 60C70 70 68 92 80 105C90 116 104 118 116 113C104 110 96 104 90 95C82 83 82 72 88 60Z'
    return (''.join(leg(*s, 9.5, DOWN) for s in strides) + path('M118 72C132 74 140 82 142 90C136 96 128 98 118 98Z', AMBER)
            + path(body, DOWN) + path('M26 92C40 88 46 74 60 76C74 78 76 98 64 108C50 116 32 108 26 92Z', TEAL)
            + path(band, CREAM) + circle(102, 82, 12, INK) + circle(106, 78, 4, CREAM))


def icon(size=1024, small=False):
    """Head and breast only; the back runs on to the tile's left edge."""
    back = path('M72 80C56 102 30 120 -20 132V200H150V90Z', TEAL)
    marks = eye(INK, CREAM)
    if small:
        band = 'M139 56C108 72 104 106 122 126C136 141 160 146 186 134V125C162 128 144 122 134 108C124 92 125 72 139 56Z'
        marks = path(band, CREAM) + circle(151, 87, 17, INK) + circle(157, 81, 5.5, CREAM)
    else:
        marks = face(CREAM, DEEP) + marks
    bird = path(BEAK, AMBER) + path(LOWER_BILL, BILL) + back + path(BODY, TEAL) + marks
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 1024 1024">'
            f'<clipPath id="tile"><rect width="1024" height="1024" rx="230"/></clipPath><g clip-path="url(#tile)">'
            f'<rect width="1024" height="1024" fill="{DUSK}"/>{at(-292, 128, 6, bird)}</g></svg>\n')


def hill(x):
    """Height of the ground, one cubic from (0, 296) to (1280, 224)."""
    t = x / 1280
    return 296 * (1 - t) ** 3 + 3 * 300 * t * (1 - t) ** 2 + 3 * 216 * t * t * (1 - t) + 224 * t ** 3


def banner():
    word, _ = letters(CREAM, AMBER)
    third = 1280 / 3
    out = circle(1084, 236, 170, SUN)
    out += path(f'M0 296C{third:.1f} 300 {2 * third:.1f} 216 1280 224V320H0Z', DEEP)
    k = .92
    out += at(974, round(hill(974 + 166 * k) - 230 * k, 1), k, runner())
    for x, step, size in ((826, 0, .5), (742, 2, .44), (634, 1, .5)):
        hop = 24 if step == 2 else 0  # the middle one is in the air
        if hop:
            out += f'<ellipse cx="{x + 34}" cy="{hill(x + 34) + 5:.1f}" rx="24" ry="3.5" fill="{INK}" fill-opacity=".45" transform="rotate(-6 {x + 34} {hill(x + 34) + 5:.1f})"/>'
        out += at(x, round(hill(x + 100 * size) - 177 * size - hop, 1), size, chick(step), -8 if hop else 0)
    out += at(84, 204, .75, word)
    return svg(1280, 320, out, INK)


def files():
    out = {}
    out['mark'] = svg(480, 456, quail(), box='-4 -6 216 205')
    out['mark-cream'] = svg(480, 456, quail_mono(CREAM, INK), box='-4 -6 216 205')
    out['mark-ink'] = svg(480, 456, quail_mono(INK, CREAM), box='-4 -6 216 205')
    for name, fill, dot, bird, ground in (
            ('wordmark-dark', CREAM, AMBER, quail(), INK),
            ('wordmark-light', INK, AMBER, quail(), CREAM),
            ('wordmark-one-colour', INK, INK, quail_mono(INK, '#FFFFFF'), '#FFFFFF'),
            ('wordmark-one-colour-small', INK, INK, quail_mono(INK, '#FFFFFF', strap=False), '#FFFFFF')):
        body, width = lockup(fill, dot, bird)
        w, h = round(width * 1.0 + 140), 330
        out[name] = svg(w, h, at(66, 68, 1, body), ground)
    out['app-icon'] = icon()
    out['app-icon-small'] = icon(48, small=True)
    for n in (16, 24):
        out[f'favicon-{n}'] = favicon_pixels(n)
    for n in (32, 48):
        out[f'favicon-{n}'] = svg(n, n, quail_small(), box='4 -6 212 212')
    out['banner'] = banner()
    return out


if __name__ == '__main__':
    target = os.path.join(HERE, 'svg')
    os.makedirs(target, exist_ok=True)
    for name, text in files().items():
        with open(os.path.join(target, name + '.svg'), 'w') as f:
            f.write(text)
