# SPDX-License-Identifier: GPL-2.0-or-later
"""Sixteen little prints for Nightjar's shelves. Each fits inside 31 pixels."""
import math

from PIL import Image, ImageDraw


def jackets():
    ink, milk, sun, fire = "#131735", "#fff5d3", "#ffcf54", "#ed463c"
    steel, peach, moss, sea = "#4a69ba", "#ffa676", "#145953", "#50ccc4"
    palettes = [(ink, steel), (peach, milk), ("#742649", fire), (sea, moss),
                ("#623767", peach), ("#da7727", sun), (moss, sea), ("#402789", "#c14794"),
                (milk, "#efc482"), (ink, steel), ("#df533c", peach), (steel, sea),
                ("#344687", "#bb849f"), (sea, milk), (ink, "#9f4161"), (ink, moss)]

    def tile(i):
        canvas = Image.new("RGB", (124, 124))
        d = ImageDraw.Draw(canvas)
        a, b = ([int(c[k:k + 2], 16) for k in (1, 3, 5)] for c in palettes[i])
        for y in range(124):
            d.line((0, y, 123, y), tuple((p * (123 - y) + q * y) // 123 for p, q in zip(a, b)))

        def disk(x, y, r, c):
            d.ellipse(((x-r)*4, (y-r)*4, (x+r)*4, (y+r)*4), fill=c)

        def rect(x, y, w, h, c):
            d.rectangle((x*4, y*4, (x+w)*4, (y+h)*4), fill=c)

        def poly(c, *points):
            d.polygon([(x*4, y*4) for x, y in points], fill=c)

        def ray(x, y, u, v, c, wide=1):
            d.line((x*4, y*4, u*4, v*4), fill=c, width=round(4*wide))

        def star(x, y, r, c=milk):
            poly(c, (x, y-r), (x+r*.22, y-r*.22), (x+r, y), (x+r*.22, y+r*.22),
                 (x, y+r), (x-r*.22, y+r*.22), (x-r, y), (x-r*.22, y-r*.22))

        if i == 0:                                      # moon on water
            disk(19, 10, 7, milk)
            poly(ink, (0, 7), (14, 18), (31, 12), (31, 20), (0, 20))
            for k in range(5):
                rect(13+k, 20+k*2, 13-2*k, 1, milk)
            star(6, 5, 3)
        elif i == 1:                                    # a distant pass
            disk(9, 10, 6, fire)
            poly(steel, (0, 19), (10, 13), (14, 16), (21, 5), (31, 16), (31, 31), (0, 31))
            poly(milk, (14, 16), (21, 5), (28, 13), (22, 11), (20, 14), (19, 12))
            poly(ink, (0, 17), (15, 24), (31, 16), (31, 31), (0, 31))
            ray(5, 7, 13, 7, milk, 2)
        elif i == 2:                                    # brass
            for x in (5, 13, 21):
                ray(x, 24, x+6, 5, sun, 3)
                disk(x-2, 23, 4, milk)
            poly(ink, (0, 2), (31, 2), (31, 5), (0, 12))
        elif i == 3:                                    # orange grove
            for x, y in ((6, 1), (23, 6), (9, 20), (30, 27)):
                disk(x, y, 8, fire)
                disk(x-1, y-1, 7, "#ff912c")
                disk(x-4, y-4, 1.6, milk)
                poly(moss, (x, y-6), (x-9, y-6), (x-12, y-12), (x-5, y-11))
        elif i == 4:                                    # grand piano
            disk(8, 8, 5, sun)
            poly(ink, (0, 18), (17, 13), (26, 5), (31, 5), (31, 31), (0, 31))
            for x in range(0, 31, 5):
                rect(x, 18, 4, 9, milk)
                if x not in (10, 30):
                    rect(x+3, 18, 3, 5, ink)
        elif i == 5:                                    # pinwheel
            for k in range(12):
                a = k * math.pi / 6
                poly(ink if k % 2 == 0 else fire, (15, 15),
                     (15 + 26*math.cos(a), 15 + 26*math.sin(a)),
                     (15 + 26*math.cos(a+.25), 15 + 26*math.sin(a+.25)))
            disk(15, 15, 6, milk)
            disk(15, 15, 3, fire)
        elif i == 6:                                    # fern
            ray(3, 31, 25, 2, milk, 2)
            for j in range(5):
                x, y = 5+j*4, 28-j*5
                poly(sun, (x, y), (x+6, y-1), (x+12, y+3), (x+4, y+3))
                poly(milk, (x, y), (x-5, y-5), (x-4, y-12), (x, y-7))
        elif i == 7:                                    # orbit
            star(25, 5, 4)
            star(5, 10, 2.5)
            disk(16, 16, 9, fire)
            disk(17, 14, 8, peach)
            ray(1, 23, 30, 10, ink, 4)
            ray(1, 22, 30, 9, sun, 1.8)
            star(26, 25, 2)
        elif i == 8:                                    # dancer
            disk(15, 16, 12, fire)
            ray(5, 8, 24, 16, milk, 2)
            disk(15, 8, 3, ink)
            poly(ink, (13, 12), (19, 12), (17, 17), (26, 24), (4, 24), (14, 17))
            ray(15, 23, 19, 31, ink, 2)
        elif i == 9:                                    # city lights
            for k in range(6):
                y = (12, 5, 16, 9, 2, 14)[k]
                rect(k*5, y, 5, 31-y, ink)
                for j in range(y+2, 22, 4):
                    rect(k*5+2, j, 1.6, 2, sun)
            rect(0, 23, 31, 8, steel)
            for x in (3, 8, 18, 23):
                ray(x, 24, x-2, 29, peach, 1.5)
        elif i == 10:                                   # paper crane
            poly(ink, (1, 17), (13, 16), (27, 4), (20, 22), (12, 25))
            poly(milk, (2, 8), (19, 17), (13, 25), (8, 13))
            poly(sun, (10, 4), (18, 17), (13, 14))
            poly(milk, (15, 17), (28, 4), (20, 20))
            ray(20, 20, 26, 12, ink, 2)
            ray(26, 12, 30, 15, ink, 2)
        elif i == 11:                                   # surf
            disk(22, 9, 5, sun)
            disk(11, 22, 13, milk)
            disk(16, 22, 10, sea)
            disk(11, 24, 12, steel)
            disk(16, 22, 8, sea)
            disk(15, 24, 7, ink)
            poly(milk, (0, 26), (14, 23), (23, 24), (31, 17), (31, 31), (0, 31))
            poly(ink, (0, 31), (31, 23), (31, 31))
        elif i == 12:                                   # at the footlights
            poly(sun, (18, 1), (6, 31), (30, 31))
            disk(17, 13, 3, ink)
            poly(ink, (14, 16), (20, 16), (22, 31), (13, 31))
            ray(8, 11, 15, 19, ink, 2)
            ray(20, 19, 28, 12, ink, 2)
        elif i == 13:                                   # a sloop
            rect(0, 21, 31, 10, steel)
            poly(fire, (14, 4), (14, 19), (3, 19))
            poly(milk, (16, 2), (16, 19), (27, 19))
            poly(ink, (2, 20), (29, 20), (23, 25), (8, 25))
            ray(8, 27, 19, 27, milk, 1.5)
        elif i == 14:                                   # neon road
            disk(16, 12, 9, sun)
            for y in range(12, 22, 3):
                rect(0, y, 31, 1.4, fire)
            poly(ink, (0, 12), (14, 21), (31, 10), (31, 31), (0, 31))
            for x in (1, 10, 22, 30):
                ray(x, 30, 16, 20, peach, 1.1)
        else:                                           # fireflies
            for x, y, r in ((6, 10, 4), (19, 7, 6), (25, 22, 3), (10, 20, 8), (6, 28, 3)):
                star(x, y, r, sun)
                disk(x, y, 1, milk)
        return canvas.resize((31, 31), Image.LANCZOS)

    sheet = Image.new("RGB", (124, 124))
    for i in range(16):
        sheet.paste(tile(i), (i % 4 * 31, i // 4 * 31))
    return sheet
