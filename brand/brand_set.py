#!/usr/bin/env python3
"""Everything made from the orange quail: python3 brand_set.py writes svg/. Needs fonttools and Inter."""
import os

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

from drawing import CREAM, HERE, INK, at, letters, path, stroke, svg
from quail import FRONT_VIEW, GROUND, LINE, MAIN, POSES, REST, SETS, SIDE, TURNED, feet, outline, oval, quail, shadow, shape

ORANGE = MAIN['body']
SKY, MEADOW, GRASS, SUN = '#CFE0FA', '#A9D8B8', '#7FBF95', '#FFE08A'
NIGHT, FIELD, STAR = '#2C3B7A', '#1D2856', '#FFE9A8'
INTER = os.environ.get('BIRD_INTER', '/usr/share/fonts/opentype/inter/Inter-SemiBold.otf')
FONT = TTFont(INTER)


def text(x, y, words, size, fill, anchor='middle'):
    glyphs, names, k = FONT.getGlyphSet(), FONT.getBestCmap(), size / FONT['head'].unitsPerEm
    out, pen_x = '', 0
    for c in words:
        glyph, pen = glyphs[names[ord(c)]], SVGPathPen(glyphs, lambda v: f'{v:.0f}')
        glyph.draw(pen)
        out += f'<path transform="translate({pen_x:.0f} 0)" d="{pen.getCommands()}"/>'
        pen_x += glyph.width
    x -= {'start': 0, 'middle': .5, 'end': 1}[anchor] * pen_x * k
    return f'<g fill="{fill}" transform="translate({x:.1f} {y}) scale({k:.5f} {-k:.5f})">{out}</g>'


def edged(p=REST, c=MAIN, width=9, edge=CREAM):
    """The quail with a pale edge around the outline, for dark grounds."""
    whole = quail(p, c)
    wide = LINE + 2 * width
    back = stroke(outline(p['feather'], p['turn']), edge, wide) + ''.join(oval(x, GROUND, 14 + wide / 2, 8 + wide / 2, edge) for x in (78, 124))
    return back + whole


def one_color(color):
    """The outline alone, nothing filled: for stamps, engraving and print in one ink."""
    empty = dict(body='none', bill='none')
    toes = ''.join(stroke(f'M{x - 14} 192C{x - 13} 203 {x + 13} 203 {x + 14} 192', INK, LINE) for x in (78, 124))
    return quail(REST, empty).replace(feet(empty), toes).replace(INK, color)


def solid(color, name='solid'):
    """The silhouette with only the eyes and the beak cut out, for one color at small sizes."""
    x, y = 122, 132
    holes = oval(x - 35, 122, 8, 9.5, '#000') + oval(x + 29, 122, 8, 9.5, '#000') + path(
        f'M{x - 12} {y - 6}C{x - 7} {y - 14} {x + 6} {y - 12} {x + 18} {y + 4}C{x + 8} {y + 11} {x - 4} {y + 13} {x - 11} {y + 9}C{x - 15} {y + 4} {x - 15} {y - 1} {x - 12} {y - 6}Z', '#000')
    d = outline(REST['feather'])
    return (f'<mask id="{name}" maskUnits="userSpaceOnUse" x="-10" y="-10" width="220" height="230"><rect x="-10" y="-10" width="220" height="230" fill="#fff"/>{holes}</mask>'
            f'<g mask="url(#{name})">{path(d, color)}{stroke(d, color, LINE)}</g>' + ''.join(oval(x, GROUND + 1, 16, 10, color) for x in (78, 124)))


def small(c=MAIN):
    """For 24 to 48 px: a heavier line, larger eyes and beak, no wings."""
    d, x, y = outline(REST['feather']), 119, 134
    toes = ''.join(oval(a, GROUND + 3, 18, 13, INK) for a in (76, 126))
    beak = f'M{x - 14} {y - 7}C{x - 9} {y - 17} {x + 6} {y - 14} {x + 21} {y + 4}C{x + 9} {y + 13} {x - 4} {y + 15} {x - 13} {y + 10}Z'
    return (toes + shape(d, c['body'], 13)
            + oval(x - 40, 124, 9.5, 12, INK) + oval(x + 33, 124, 9.5, 12, INK) + path(beak, c['bill']))


# 16 px is placed by hand. O body, K eye, Y beak and feet; small letters are half strength.
PIXELS = """
................
......oOOOo.....
.....oOOOOOo....
.....OOO.oOO....
....oOO...o.....
....OOOo........
...oOOOOOo......
...OOOOOOOOo....
o.OOOOOOOOOOo...
OOOOOOOOOOOOOo..
oOOOOOKOOOKOOO..
.OOOOOKOYYKOOO..
.OOOOOOOOYOOOO..
.oOOOOOOOOOOOo..
..oOOOOOOOOOo...
....YY...YY.....
"""


def pixels(c=MAIN):
    fills = {'O': c['body'], 'K': INK, 'Y': c['bill']}
    return svg(16, 16, ''.join(f'<rect x="{x}" y="{y}" width="1" height="1" fill="{fills[p.upper()]}"' + (' fill-opacity=".5"/>' if p.islower() else '/>')
                               for y, row in enumerate(PIXELS.split()) for x, p in enumerate(row) if p != '.'))


def word(fill, dot=ORANGE):
    """The name, with its corners rounded to sit beside the quail's round line."""
    body, width = letters(fill, dot)
    return f'<g stroke="{fill}" stroke-width="7" stroke-linejoin="round">{body.replace("<circle", "<circle stroke=" + chr(34) + "none" + chr(34))}</g>', width


def lockup(fill, bird, dot=ORANGE):
    body, width = word(fill, dot)
    return bird + at(232, GROUND + 9, 1, body), 232 + width


def wordmark(fill, bird, ground, dot=ORANGE):
    body, width = lockup(fill, bird, dot)
    return svg(round(width + 110), 330, at(56, 62, 1, body), ground)


def app_icon(c=MAIN, sky=SKY, ground=MEADOW):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024"><clipPath id="tile"><rect width="1024" height="1024" rx="230"/></clipPath>'
            f'<g clip-path="url(#tile)"><rect width="1024" height="1024" fill="{sky}"/>{path("M0 830C300 780 720 790 1024 850V1024H0Z", ground)}'
            f'{at(118, 66, 3.95, quail(REST, c))}</g></svg>\n')


def hill(x, w, y, rise):
    """Height of the ground: one low rise across the width."""
    t = x / w
    return y - rise * 3 * t * (1 - t)


def standing(x, k, w, y, rise, p, c):
    """A quail with its feet on the hill, its middle at x."""
    foot = hill(x, w, y, rise) + 5
    return at(round(x - 108 * k, 1), round(foot - (GROUND + 12) * k, 1), k, shadow(p) + quail(p, c))


# Who follows the orange one: place (from the leader, in leader widths), size, mood, color set, view.
COVEY = ((-.95, .52, 'happy', 'butter', TURNED), (-1.5, .5, 'excited', 'blueberry', FRONT_VIEW), (-2.05, .5, 'hello', 'rose', SIDE))


def scene(w, h, y, rise, lead_x, k, followers):
    ground = f'M0 {y}C{w / 3:.0f} {y - rise} {2 * w / 3:.0f} {y - rise} {w} {y}V{h}H0Z'
    out = path(ground, MEADOW) + path(f'M0 {y + .42 * (h - y):.0f}C{w / 3:.0f} {y - rise * .3 + .42 * (h - y):.0f} {2 * w / 3:.0f} {y + rise * .6 + .42 * (h - y):.0f} {w} {y + .3 * (h - y):.0f}V{h}H0Z', GRASS)
    for off, size, mood, color, view in COVEY[:followers]:
        out += standing(lead_x + off * 200 * k, size * k, w, y, rise, {**POSES[mood], 'turn': view}, SETS[color])
    return out + standing(lead_x, k, w, y, rise, {**POSES['hello'], 'turn': SIDE}, MAIN)


def banner():
    body, _ = word(INK)
    return svg(1280, 320, oval(1206, 74, 38, 38, SUN) + scene(1280, 320, 270, 26, 1060, .98, 3) + at(64, 198, .75, body), SKY)


def social():
    body, width = word(INK)
    k = 1.05
    return svg(1280, 640, oval(1150, 116, 62, 62, SUN) + scene(1280, 640, 566, 40, 985, 1.5, 3) + at(84, 204, k, body)
               + text(88, 270, 'An operating system for one handheld,', 33, INK, 'start') + text(88, 313, 'the Anbernic RG34XX-SP', 33, INK, 'start'), SKY)


def discord_banner():
    body, width = word(INK)
    return svg(960, 540, oval(872, 84, 36, 36, SUN) + scene(960, 540, 455, 34, 690, 1.12, 3) + at(480 - width * .88 / 2, 186, .88, body), SKY)


def discord_icon():
    return svg(512, 512, path('M0 420C150 392 360 396 512 424V512H0Z', MEADOW) + at(66, 58, 1.8, quail(REST, MAIN)), SKY)


def start_picture():
    """It lies behind the menu, which covers x 160 to 560, y 36 to 395, and the footer line at y 404 to 464."""
    out = ''.join(oval(x, y, r, r, STAR) for x, y, r in ((38, 60, 2.5), (112, 34, 2), (76, 150, 2), (24, 214, 2), (134, 232, 2.5), (300, 16, 2),
                                                        (470, 22, 2.5), (600, 150, 2), (690, 176, 2.5), (584, 262, 2), (662, 278, 2)))
    out += oval(640, 84, 34, 34, STAR) + oval(655, 74, 30, 30, NIGHT)
    out += path('M0 418C200 396 520 396 720 420V480H0Z', FIELD)
    k = .68
    out += at(8, 424 - (GROUND + 9) * k, k, quail({**REST, 'turn': SIDE}))
    for x, y, size, mood, color, view in ((563, 423, .37, 'sleepy', 'lilac', TURNED), (640, 428, .34, 'sleepy', 'butter', FRONT_VIEW)):
        out += at(x, round(y - (GROUND + 9) * size, 1), size, quail({**POSES[mood], 'turn': view}, SETS[color]))
    return svg(720, 480, out, NIGHT)


def files():
    box = '-4 -8 222 222'
    out = {'mark': svg(480, 480, quail(), box=box), 'mark-dark': svg(480, 480, edged(), box='-14 -16 242 242'),
           'mark-line': svg(480, 480, one_color(INK), box=box), 'mark-line-cream': svg(480, 480, one_color(CREAM), box=box),
           'mark-solid': svg(480, 480, solid(INK), box=box), 'mark-solid-cream': svg(480, 480, solid(CREAM), box=box),
           'wordmark-light': wordmark(INK, quail(), '#FFFFFF'), 'wordmark-dark': wordmark(CREAM, edged(), INK),
           'wordmark-one-color': wordmark(INK, one_color(INK), '#FFFFFF', INK), 'wordmark-orange': wordmark(INK, edged(edge='#FFF8EE'), ORANGE, '#FFF8EE'),
           'app-icon': app_icon(), 'icon-16': pixels(), 'banner': banner(), 'social': social(), 'discord-banner': discord_banner(),
           'discord-icon': discord_icon(), 'start-picture': start_picture()}
    for n in (24, 32, 48):
        out[f'icon-{n}'] = svg(n, n, small(), box='-6 -8 216 220')
    for name, colors in SETS.items():
        if name != 'persimmon':
            out[f'app-icon-{name}'] = app_icon(colors, *ICON_GROUNDS[name])
    return out


def page_logo():
    """The name logo for the release page: one file that follows a light or a dark page by itself."""
    body, width = word('#010101')
    body = body.replace('fill="#010101"', 'class="name"').replace('stroke="#010101"', 'class="line"')
    back = edged()[:-len(quail())]
    style = ('<style>.name{fill:%s}.line{stroke:%s}.edge{display:none}@media(prefers-color-scheme:dark)'
             '{.name{fill:%s}.line{stroke:%s}.edge{display:inline}}</style>' % (INK, INK, CREAM, CREAM))
    wide = round(232 + width) + 12
    return svg(wide, 232, style + f'<g class="edge">{back}</g>' + quail() + at(232, GROUND + 9, 1, body),
               box=f'-6 -14 {wide} 232')


# The sky and the ground behind each recolored icon.
ICON_GROUNDS = {
    'lilac': ('#FFEFC2', '#F6D88A'), 'butter': ('#CFE0FA', '#9CC0F2'), 'blueberry': ('#FFD9C9', '#FFB79D'), 'rose': ('#CDEBDD', '#9AD3B7'),
    'leaf': ('#FFE3EE', '#F7B9D0'), 'raspberry': ('#CFE0FA', '#9CC0F2'), 'plum': ('#FDE8A8', '#F2CB62'), 'chestnut': ('#CDEBDD', '#9AD3B7'),
    'mochi': ('#FFC9B4', '#FF9F7D'),
}

SITE = os.path.join(HERE, '..', 'site')

if __name__ == '__main__':
    for name, body in (('logo', page_logo()), ('icon', app_icon())):
        with open(os.path.join(SITE, f'{name}.svg'), 'w') as f:
            f.write(body)
    for name, body in files().items():
        with open(os.path.join(HERE, 'svg', f'{name}.svg'), 'w') as f:
            f.write(body)
