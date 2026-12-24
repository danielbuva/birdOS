"""What every drawing here shares: the ink, small SVG helpers and the letters of the name."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
INK, CREAM = '#0B0D15', '#F6EADB'


def path(d, fill, more=''):
    return f'<path d="{d}" fill="{fill}"{more}/>'


def stroke(d, colour, width, cap='round'):
    return (f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width}" '
            f'stroke-linecap="{cap}" stroke-linejoin="round"/>')


def circle(x, y, r, fill):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}"/>'


def at(x, y, scale, body, turn=0):
    r = f' rotate({turn})' if turn else ''
    return f'<g transform="translate({x} {y}) scale({scale}){r}">{body}</g>'


def svg(w, h, body, ground=None, box=None):
    bg = f'<rect width="{w}" height="{h}" fill="{ground}"/>' if ground else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="{box or f"0 0 {w} {h}"}">{bg}{body}</svg>\n')


# Letters: x-height 106, ascender 154, stem 28. The tall stems end in a slanted cut,
# and the bowls of b and d turn into their stems in one curve.
def ring(cx, cy, a, b):
    return f'M{cx - a} {cy}A{a} {b} 0 1 0 {cx + a} {cy}A{a} {b} 0 1 0 {cx - a} {cy}Z'


def letters(fill, dot):
    hole = ' fill-rule="evenodd"'

    def put(x, body):
        return f'<g transform="translate({x} 0)">{body}</g>'
    b = path('M0 -145L28 -154V-87C35 -99 46 -106 60 -106C90 -106 111 -83 111 -52C111 -20 88 2 55.5 2'
             'C22 2 0 -18 0 -52Z' + ring(55.5, -51, 27.5, 31), fill, hole)
    i = path('M0 -98L28 -107V0H0Z', fill) + circle(14, -139, 17.5, dot)
    # The arm of the r is the quail's feather.
    r = path('M0 -98L28 -107V-84C34 -101 47 -109 62 -108C82 -107 93 -92 88 -77C83 -62 64 -61 57 -73'
             'C54 -81 46 -83 40 -78C32 -71 28 -60 28 -44V0H0Z', fill)
    d = path('M83 -145L111 -154V-52C111 -18 89 2 55.5 2C23 2 0 -20 0 -52C0 -83 21 -106 51 -106'
             'C65 -106 76 -99 83 -87Z' + ring(55.5, -51, 27.5, 31), fill, hole)
    cap = path(ring(66, -68, 66, 70) + ring(66, -68, 38.5, 44), fill, hole)
    s = stroke('M88 -97C82 -115 69 -124.5 50 -124.5C30 -124.5 16 -114 16 -99C16 -81 33 -75 52 -70'
               'C76 -64 92 -56 92 -38C92 -22 76 -11 52 -11C30 -11 15 -21 9 -41', fill, 26, 'butt')
    out, x = '', 0
    for body, gap in ((b, 128), (i, 53), (r, 100), (d, 129), (cap, 144), (s, 106)):
        out += put(x, body)
        x += gap
    return out, x
