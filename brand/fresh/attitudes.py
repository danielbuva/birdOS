#!/usr/bin/env python3
"""The quail with more attitude, to choose from: python3 attitudes.py writes svg/attitude-*.svg.
Same grown-up shape as build.py. All but the chosen one go."""
import os

from build import (AMBER, BEAK, BILL, BODY, CREAM, DEEP, EYE, HERE, INK, LOWER_BILL, TEAL, WING,
                   at, circle, face, path, quail, stroke, svg)

RUST = '#CF5230'


def lidded(x, y, r, back, front):
    """An eye half under its lid; back and front are the heights of the lid's edge."""
    mid = (back + front) / 2 - 3
    edge = f'M{x - r - 2} {back}Q{x} {mid} {x + r + 2} {front}'
    return (circle(x, y, r, INK) + circle(x + 5, y, 4.3, CREAM)
            + path(f'{edge}V{y - r - 3}H{x - r - 2}Z', TEAL) + stroke(edge, INK, 4.5))


def foot(x, y, turn=0, left=False):
    """The ankle joins 8 above (x, y); toes to the right, or to the left."""
    toes = 'M-10 0C-10 -3 -4 -5 -3.5 -11H3.5C4 -6 14 -5 23 -1.5C24 -1 24 0 23 0Z'
    return at(x, y, '-1 1' if left else 1, path(toes, AMBER), turn)


def base(eye, more='', wing=DEEP):
    return (path(BEAK, AMBER) + path(LOWER_BILL, BILL) + path(BODY, TEAL) + more + path(WING, wing)
            + face(CREAM, DEEP) + eye)


def sly():
    """Knows something you don't: head back a little, a lazy lid and a smile in the bill."""
    smile = path('M174 95C182 102 193 101 203 98C195 105 184 108 168 108V97Z', BILL)
    bird = (path(BEAK, AMBER) + smile + path(BODY, TEAL) + path(WING, DEEP) + face(CREAM, DEEP)
            + lidded(151, 88, 15.5, 88, 79))
    return at(-10, 22, 1, bird, -8)


def proud():
    """Chest out, bill up."""
    legs = (stroke('M88 170L84 206', AMBER, 7) + foot(84, 214) + stroke('M122 170L124 206', AMBER, 7) + foot(124, 214))
    return legs + at(-22, 44, 1, quail(), -20)


def dash():
    """Already gone: low, long, the feather blown back."""
    body = ('M4 118C40 122 58 100 82 84C94 76 106 70 118 66C104 58 84 58 74 46C64 32 78 16 94 24C106 31 100 44 112 47'
            'C126 50 140 54 152 62C172 72 182 88 182 106C184 146 150 172 104 170C60 168 22 150 4 126C1 122 1 118 4 118Z')
    band = 'M138 70C116 80 110 106 124 124C136 139 156 144 175 136C160 133 146 127 137 116C125 102 126 82 138 70Z'
    legs = (stroke('M92 160Q72 190 42 177', AMBER, 8) + foot(32, 176, 78)
            + stroke('M124 160Q152 172 162 198', AMBER, 8) + foot(163, 207))
    return (legs + path('M166 82C188 82 199 92 204 104C196 111 184 114 166 114Z', AMBER)
            + path('M178 104C188 106 196 106 204 104C196 111 184 114 166 114V104Z', BILL) + path(body, TEAL)
            + path('M26 126C60 122 70 94 96 96C114 98 118 120 104 134C84 152 48 144 26 126Z', DEEP) + path(band, CREAM)
            + lidded(151, 95, 14, 86, 88))


def look_back():
    """Walks on, and checks that you follow."""
    body = ('M50 84C10 120 32 190 98 190C142 190 176 164 197 126C199 121 196 118 191 119C166 122 142 110 128 92Z')
    head = ('M80 38C92 34 98 26 100 17C104 2 118 -5 131 -3C147 0 155 13 150 25C145 36 130 37 123 26'
            'C119 19 113 21 111 29C110 36 113 40 119 43C138 52 148 68 146 88C143 116 120 136 92 136C62 136 42 116 43 90C44 64 58 44 80 38Z')
    band = 'M106 52C84 62 78 86 90 102C100 116 118 121 138 113C124 110 112 104 104 94C94 82 95 64 106 52Z'
    legs = (stroke('M82 178L70 206', AMBER, 7) + foot(70, 214, left=True) + stroke('M116 178L124 206', AMBER, 7) + foot(124, 214, left=True))
    return (legs + path('M134 62C154 64 164 73 168 84C160 91 150 94 134 94Z', AMBER)
            + path('M142 84C152 86 160 86 168 84C160 91 150 94 134 94V84Z', BILL) + path(body, TEAL)
            + path('M182 131C152 136 138 124 112 132C90 139 84 158 100 167C124 180 160 162 182 131Z', DEEP)
            + path(head, TEAL) + path(band, CREAM) + circle(119, 76, 14, INK) + circle(125, 72, 4.5, CREAM))


def cap():
    """Two colours: the rust cap a real quail wears, feather and all."""
    crown = 'M60 80C96 46 142 48 200 92V-10H60Z'
    more = f'<clipPath id="cap"><path d="{BODY}"/></clipPath><g clip-path="url(#cap)">{path(crown, RUST)}</g>'
    x, y, r = EYE
    return base(circle(x, y, 13, INK) + circle(x + 4, y - 4, 4, CREAM), more)


OPTIONS = (sly, proud, dash, look_back, cap)

if __name__ == '__main__':
    for n, draw in enumerate(OPTIONS, 1):
        with open(os.path.join(HERE, 'svg', f'attitude-{n}-{draw.__name__}.svg'), 'w') as f:
            f.write(svg(420, 420, draw(), box='-14 -14 234 234'))
