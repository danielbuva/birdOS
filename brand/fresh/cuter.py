#!/usr/bin/env python3
"""Cuter quails to choose from: python3 cuter.py writes svg/cuter-*.svg. All but the chosen one go."""
import os

from build import AMBER, BILL, CREAM, DEEP, HERE, INK, TEAL, at, circle, path, stroke, svg

BLUSH, DOWN, SHELL = '#F2876B', '#8AD0BB', '#EFD6B4'
# Springs from the crown with a flared root, thin in the neck, heavy at the tip.
CURL = 'M-24 10C-11 5 -9 -6 -8 -17C-6 -36 6 -50 23 -50C40 -50 50 -37 45 -24C40 -11 24 -11 18 -22C14 -29 8 -27 7 -17C6 -6 11 4 24 10Z'


def curl(x, y, scale=1, turn=0, colour=TEAL):
    return at(x, y, scale, path(CURL, colour), turn)


def eye(x, y, r):
    """Large and dark with two lights, the way young animals' eyes look."""
    return circle(x, y, r, INK) + circle(x + r * .32, y - r * .36, r * .34, CREAM) + circle(x - r * .34, y + r * .36, r * .15, CREAM)


def blush(x, y, rx=12, ry=8):
    return f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" fill="{BLUSH}"/>'


def feet(x1, x2, y, s=1):
    foot = f'M-11 0C-11 -7 -5 -10 1 -10C9 -10 15 -6 15 0Z'
    return at(x1, y, s, path(foot, AMBER)) + at(x2, y, s, path(foot, AMBER))


def clip(name, d, inner):
    return f'<clipPath id="{name}"><path d="{d}"/></clipPath><g clip-path="url(#{name})">{inner}</g>'


def dumpling():
    """One ball, face low and far forward."""
    body = 'M8 118C14 116 18 110 21 100C32 64 62 44 102 44C152 44 188 76 188 122C188 166 154 190 104 190C56 190 24 166 16 134C12 130 6 126 8 118Z'
    face = 'M182 98C168 78 120 84 116 124C114 156 142 172 164 164C184 156 190 118 182 98Z'
    return (feet(84, 126, 198, 1.1) + curl(104, 41, 1) + path(body, TEAL) + clip('dumpling', body, path(face, CREAM))
            + path('M34 122C52 118 58 100 76 102C94 104 98 126 84 140C68 154 40 146 34 122Z', DEEP)
            + eye(148, 116, 17) + blush(138, 145, 11, 7)
            + path('M172 118C184 116 194 121 197 128C192 136 182 139 172 137C168 131 168 124 172 118Z', AMBER))


def front():
    """Looking straight at you."""
    body = 'M100 42C152 42 184 76 184 124C184 168 150 190 100 190C50 190 16 168 16 124C16 76 48 42 100 42Z'
    mask = ('M100 94C88 74 44 76 36 112C30 144 62 160 100 160C138 160 170 144 164 112C156 76 112 74 100 94Z')
    return (feet(74, 122, 198, 1.1) + curl(94, 39, 1) + path(body, TEAL)
            + path('M26 128C8 134 2 160 14 180C32 180 46 158 38 138C36 131 31 127 26 128Z', DEEP) + path('M174 128C192 134 198 160 186 180C168 180 154 158 162 138C164 131 169 127 174 128Z', DEEP)
            + ''.join(stroke(f'M{x - 5} {y}Q{x} {y + 5} {x + 5} {y}', DOWN, 4) for x, y in ((78, 172), (100, 172), (122, 172), (89, 180), (111, 180)))
            + path(mask, CREAM) + eye(66, 118, 17) + eye(134, 118, 17) + blush(52, 143, 11, 7) + blush(148, 143, 11, 7)
            + path('M100 118C109 118 115 122 115 127C115 134 106 141 100 141C94 141 85 134 85 127C85 122 91 118 100 118Z', AMBER)
            + path('M85.5 128.5C94 132 106 132 114.5 128.5C113 135 105 141 100 141C95 141 87 135 85.5 128.5Z', BILL))


def chibi():
    """All head, with a little body behind it."""
    head = 'M112 36C158 36 188 64 188 104C188 144 158 168 114 168C70 168 40 144 40 104C40 64 68 36 112 36Z'
    body = 'M10 128C26 128 34 118 48 116L150 140C152 172 132 192 98 192C54 192 20 166 10 134C8 131 8 128 10 128Z'
    band = 'M130 58C92 62 74 92 86 122C96 146 124 158 160 154C132 146 112 132 106 110C100 88 110 70 130 58Z'
    return (feet(82, 116, 199, 1.05) + curl(108, 33, .98) + path(body, TEAL)
            + path('M28 138C46 132 66 140 76 158C68 178 38 172 28 138Z', DEEP) + path(head, TEAL) + path(band, CREAM)
            + eye(142, 106, 20) + blush(150, 137, 11, 6.5)
            + path('M172 100C184 98 196 104 200 112C194 121 184 124 173 122C168 116 168 106 172 100Z', AMBER))


def egg():
    """Just hatched, in a quail's speckled egg."""
    head = 'M100 46C144 46 170 74 170 116V150H30V116C30 74 56 46 100 46Z'
    shell = 'M22 132L42 118L62 134L84 118L104 134L126 118L146 134L164 118L180 132C182 170 146 196 101 196C56 196 20 170 22 132Z'
    spots = ''.join(at(x, y, s, path('M-8 0C-8 -7 6 -9 9 -2C11 5 -6 9 -8 0Z', '#8A6F5C'), t) for x, y, s, t in
                    ((46, 150, .9, 20), (72, 172, 1.1, 0), (102, 154, .8, 60), (128, 176, 1, 30), (152, 152, 1, 100), (58, 178, .4, 0), (112, 182, .5, 0), (160, 168, .4, 0), (86, 146, .4, 0)))
    return (curl(92, 43, 1) + path(head, TEAL)
            + path('M100 84C88 68 52 70 46 100C42 140 60 160 100 160C140 160 158 140 154 100C148 70 112 68 100 84Z', CREAM)
            + eye(70, 100, 15) + eye(130, 100, 15) + blush(57, 119, 9, 6) + blush(143, 119, 9, 6)
            + path('M100 99C108 99 113 103 113 107C113 113 105 119 100 119C95 119 87 113 87 107C87 103 92 99 100 99Z', AMBER)
            + path(shell, SHELL) + spots)


def down():
    """A day-old chick: light down, dark cap, one tuft standing up."""
    body = 'M12 128C22 126 24 114 30 100C42 70 70 50 108 50C156 50 186 80 186 122C186 166 152 190 104 190C58 190 24 172 13 138C11 133 10 129 12 128Z'
    return (feet(86, 126, 198, 1.1) + path('M100 60C88 46 78 34 82 24C90 18 104 32 112 58Z', TEAL) + curl(124, 48, .98, 6) + path(body, DOWN)
            + clip('down', body, path('M20 40H200V66C176 78 150 74 132 78C110 84 104 108 84 118C64 126 40 116 0 130V40Z', TEAL))
            + path('M52 138C70 136 78 122 92 126C106 131 106 150 92 158C76 166 56 158 52 138Z', TEAL)
            + eye(146, 114, 17) + blush(136, 142, 12, 7)
            + path('M172 112C184 110 195 116 198 123C193 131 183 134 173 132C169 126 168 118 172 112Z', AMBER))


OPTIONS = (dumpling, front, chibi, egg, down)

if __name__ == '__main__':
    os.makedirs(os.path.join(HERE, 'svg'), exist_ok=True)
    for n, draw in enumerate(OPTIONS, 1):
        with open(os.path.join(HERE, 'svg', f'cuter-{n}-{draw.__name__}.svg'), 'w') as f:
            f.write(svg(420, 420, draw(), box='-10 -20 222 222'))
