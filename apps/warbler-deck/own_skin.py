# SPDX-License-Identifier: GPL-2.0-or-later
"""Warbler's own skin, drawn here from numbers: blue-grey metal, green digits and
a small yellow warbler. The sheets have the classic skin format's layout, so one
renderer draws ours and a person's. No picture, letter or colour table is copied
from any program or skin."""
import array

METAL, LIGHT, SHADE, DEEP = 0x3A4352, 0x66728A, 0x232A36, 0x10141C
WELL, INK, QUIET = 0x05080A, 0xDCE3EE, 0x8792A8
GREEN, DIM_GREEN, AMBER = 0x4CF58A, 0x123A24, 0xF2B632
SIZES = dict(MAIN=(275, 116), TITLEBAR=(344, 87), CBUTTONS=(136, 36), NUMBERS=(108, 13),
             TEXT=(155, 18), PLAYPAUS=(42, 9), MONOSTER=(58, 24), POSBAR=(307, 10),
             VOLUME=(68, 433), BALANCE=(68, 433), SHUFREP=(92, 85), EQMAIN=(275, 315),
             EQ_EX=(275, 82), PLEDIT=(280, 110))

# Letters four wide and six high, a row in each hex digit, its bit 3 at the left.
LETTERS = dict(
    A="699F99", B="E9E99E", C="698896", D="E9999E", E="F8E88F", F="F8E888", G="698B96",
    H="99F999", I="E4444E", J="111196", K="9ACCA9", L="88888F", M="9FF999", N="9DDBB9",
    O="699996", P="E99E88", Q="699BA5", R="E99EA9", S="78611E", T="E44444", U="999996",
    V="999966", W="999FF9", X="996699", Y="996222", Z="F1248F",
)
MORE = {"0": "69BD96", "1": "26222F", "2": "69124F", "3": "E1611E", "4": "99F111",
        "5": "F8E11E", "6": "68E996", "7": "F11244", "8": "696996", "9": "699716",
        ".": "000004", ":": "040040", "(": "244442", ")": "422224", "-": "000E00",
        "'": "440000", "!": "444404", "_": "00000F", "+": "044E40", "\\": "884211",
        "/": "112488", "[": "644446", "]": "622226", "^": "4A0000", "&": "4A4AA5",
        "%": "912489", ",": "000048", "=": "00F0F0", "$": "7A6A7E", "#": "AFAFA0",
        '"': "AA0000", "@": "69BB86", "*": "0A4A00", "?": "691204"}
SECOND = "0123456789\u2026.:()-'!_+\\/[]^&%,=$#"


class Sheet:
    def __init__(self, name):
        self.w, self.h = SIZES[name]
        self.p = array.array("I", [METAL]) * (self.w * self.h)

    def fill(self, x, y, w, h, color):
        for row in range(max(0, y), min(self.h, y + h)):
            for column in range(max(0, x), min(self.w, x + w)):
                self.p[row * self.w + column] = color

    def bevel(self, x, y, w, h, face=METAL, up=True):
        top, bottom = (LIGHT, DEEP) if up else (DEEP, LIGHT)
        self.fill(x, y, w, h, face)
        self.fill(x, y, w, 1, top)
        self.fill(x, y, 1, h, top)
        self.fill(x, y + h - 1, w, 1, bottom)
        self.fill(x + w - 1, y, 1, h, bottom)

    def well(self, x, y, w, h):
        self.bevel(x, y, w, h, WELL, up=False)

    def word(self, x, y, text, color=INK):
        for i, c in enumerate(text):
            rows = LETTERS.get(c) or MORE.get(c)
            for row, bits in enumerate(rows or ""):
                for column in range(4):
                    if int(bits, 16) >> (3 - column) & 1:
                        self.fill(x + i * 5 + column, y + row, 1, 1, color)

    def art(self, x, y, rows, key):
        for dy, row in enumerate(rows):
            for dx, c in enumerate(row):
                if c != " ":
                    self.fill(x + dx, y + dy, 1, 1, key[c])


BIRD = ["         kkk    ",
        "        kyyyk   ",
        "        kyekyoo ",
        "   kk  kyyyyk   ",
        "   kgkkyyyyyk   ",
        "    kggggyyyyk  ",
        "     kgggyyyk   ",
        "      kkyyyk    ",
        "        o o     ",
        "       oo oo    "]
BIRD_INK = dict(k=DEEP, y=0xF7D338, g=0x8FA83C, e=0x000000, o=0xE08A2C)


def title_bar(sheet, y, w, name, lit):
    sheet.bevel(0, y, w, 14, SHADE)
    mid = w // 2
    half = len(name) * 5 // 2 + 6
    for line in (4, 6, 8, 10):
        sheet.fill(18, y + line, mid - half - 18, 1, AMBER if lit else LIGHT)
        sheet.fill(mid + half, y + line, w - mid - half - 34, 1, AMBER if lit else LIGHT)
    sheet.word(mid - len(name) * 5 // 2, y + 4, name, INK if lit else QUIET)
    for x in (w - 31, w - 21, w - 11):
        sheet.bevel(x, y + 3, 9, 9)
    sheet.art(2, y + 2, BIRD, BIRD_INK)


def main_window():
    s = Sheet("MAIN")
    s.bevel(0, 0, 275, 116)
    s.well(9, 21, 93, 42)               # time and spectrum
    s.well(109, 24, 157, 12)            # the title
    s.well(109, 41, 20, 10)
    s.well(154, 41, 15, 10)
    s.word(131, 43, "KBPS", QUIET)
    s.word(171, 43, "KHZ", QUIET)
    s.fill(73, 32, 2, 2, GREEN)         # the colon of the time
    s.fill(73, 36, 2, 2, GREEN)
    s.bevel(5, 84, 265, 27, SHADE, up=False)
    s.art(251, 92, BIRD, BIRD_INK)
    return s


def button(sheet, x, y, w, h, down, mark):
    sheet.bevel(x, y, w, h, SHADE if down else METAL, up=not down)
    mark(x + w // 2 - 4 + down, y + h // 2 - 4 + down)


def draw():
    sheets = {name: Sheet(name) for name in SIZES}
    sheets["MAIN"] = main_window()

    bar = sheets["TITLEBAR"]
    for y, lit in ((0, True), (15, False)):
        one = Sheet("MAIN")
        title_bar(one, 0, 275, "WARBLER", lit)
        for row in range(14):
            bar.p[(y + row) * bar.w + 27:(y + row) * bar.w + 302] = one.p[row * 275:(row + 1) * 275]

    def shape(sheet, rows, color=INK):
        return lambda x, y: sheet.art(x, y, rows, dict(x=color))

    s = sheets["CBUTTONS"]
    marks = [["x    x ", "x   xx ", "x  xxx ", "x xxxx ", "x  xxx ", "x   xx ", "x    x "],
             ["  x     ", "  xx    ", "  xxx   ", "  xxxx  ", "  xxx   ", "  xx    ", "  x     "],
             [" xx xx "] * 7,
             ["xxxxxxx"] * 7,
             [" x    x", " xx   x", " xxx  x", " xxxx x", " xxx  x", " xx   x", " x    x"]]
    for down in (0, 1):
        for i, x in enumerate((0, 23, 46, 69, 92)):
            button(s, x, down * 18, 22 if i == 4 else 23, 18, down, shape(s, marks[i]))
        button(s, 114, down * 16, 22, 16, down,
               shape(s, ["   x   ", "  xxx  ", " xxxxx ", "xxxxxxx", "       ", "xxxxxxx", "xxxxxxx"]))

    s = sheets["NUMBERS"]
    s.fill(0, 0, 108, 13, WELL)
    segments = dict(a=(2, 0, 5, 2), b=(7, 1, 2, 5), c=(7, 7, 2, 5), d=(2, 11, 5, 2),
                    e=(0, 7, 2, 5), f=(0, 1, 2, 5), g=(2, 6, 5, 1))
    for digit, lit in enumerate("abcdef bc abged abgcd fgbc afgcd afgedc abc abcdefg abfgcd".split()):
        for segment, (x, y, w, h) in segments.items():
            s.fill(digit * 9 + x, y, w, h, GREEN if segment in lit else DIM_GREEN)

    s = sheets["TEXT"]
    s.fill(0, 0, 155, 18, WELL)
    for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ\"@"):
        s.word(i * 5, 0, c, GREEN)
    for i, c in enumerate(SECOND):
        if c == "\u2026":
            s.fill(i * 5, 11, 1, 1, GREEN)
            s.fill(i * 5 + 2, 11, 1, 1, GREEN)
        else:
            s.word(i * 5, 6, c, GREEN)
    s.word(15, 12, "?*", GREEN)

    s = sheets["PLAYPAUS"]
    s.fill(0, 0, 42, 9, WELL)
    s.art(2, 1, ["x    ", "xx   ", "xxx  ", "xxxx ", "xxx  ", "xx   ", "x    "], dict(x=GREEN))
    for x in (11, 14):
        s.fill(x, 1, 2, 7, AMBER)
    s.fill(20, 2, 5, 5, QUIET)

    s = sheets["MONOSTER"]
    for y, color in ((0, GREEN), (12, 0x55607A)):
        s.word(0, y + 3, "STEREO", color)
        s.word(33, y + 3, "MONO", color)

    s = sheets["POSBAR"]
    s.well(0, 2, 248, 6)
    s.fill(248, 0, 59, 10, METAL)
    for x, down in ((248, False), (278, True)):
        s.bevel(x, 0, 29, 10, SHADE if down else METAL)
        s.fill(x + 13, 2, 3, 6, AMBER)

    for name, x0, w in (("VOLUME", 0, 68), ("BALANCE", 9, 38)):
        s = sheets[name]
        for i in range(28):
            y = i * 15
            s.well(x0, y + 4, w, 5)
            lit = (w - 2) * (i + 1) // 28 if name == "VOLUME" else 2
            left = x0 + 1 if name == "VOLUME" else x0 + w // 2 - 1
            s.fill(left, y + 5, lit, 3, GREEN if i < 20 else AMBER)
        s.bevel(15, 422, 14, 11)
        s.bevel(0, 422, 14, 11, SHADE)

    s = sheets["SHUFREP"]
    for i, y in enumerate((0, 15, 30, 45)):
        for x, w, text in ((0, 28, "REP"), (28, 47, "SHUFFLE")):
            down = i & 1
            s.bevel(x, y, w, 15, SHADE if down else METAL, up=not down)
            s.word(x + (w - len(text) * 5) // 2 + down, y + 5 + down, text, GREEN if i > 1 else QUIET)
    for x, text in ((0, "EQ"), (23, "PL")):
        for y, on in ((61, False), (73, True)):
            s.bevel(x, y, 23, 12, up=True)
            s.word(x + 7, y + 3, text, GREEN if on else QUIET)

    s = sheets["EQMAIN"]
    s.bevel(0, 0, 275, 116)
    s.well(84, 16, 117, 21)
    s.word(20, 104, "PRE", QUIET)
    for i, hz in enumerate(("60", "170", "310", "600", "1K", "3K", "6K", "12K", "14K", "16K")):
        s.word(78 + i * 18 + 7 - len(hz) * 5 // 2, 104, hz, QUIET)
    for y, text in ((40, "+12"), (66, "0"), (92, "-12")):
        s.word(45, y, text, QUIET)
    for y, lit in ((134, True), (149, False)):
        one = Sheet("MAIN")
        title_bar(one, 0, 275, "EQUALIZER", lit)
        s.p[y * 275:(y + 14) * 275] = one.p[:14 * 275]
    for x, on in ((10, False), (69, True)):
        s.bevel(x, 119, 26, 12, up=not on)
        s.word(x + 8, 122, "ON", GREEN if on else QUIET)
    for x in (36, 95):
        s.bevel(x, 119, 32, 12)
        s.art(x + 11, 120, BIRD, BIRD_INK)
    s.bevel(224, 164, 44, 12)
    s.word(x=229, y=167, text="X FLAT", color=INK)
    for i in range(28):
        x, y = 13 + i % 14 * 15, 164 + i // 14 * 65
        s.fill(x, y, 14, 63, METAL)
        s.well(x + 4, y, 6, 63)
        level = i * 59 // 27
        s.fill(x + 6, y + 61 - level, 2, level + 1, GREEN if i < 17 else AMBER)
    s.well(0, 294, 113, 19)
    s.fill(1, 303, 111, 1, SHADE)
    for y, down in ((164, False), (176, True)):
        s.bevel(0, y, 11, 11, AMBER if down else LIGHT)
        s.fill(2, y + 5, 7, 1, DEEP)

    s = sheets["EQ_EX"]
    for y, lit in ((0, True), (15, False)):
        one = Sheet("MAIN")
        title_bar(one, 0, 275, "EQUALIZER  Y", lit)
        s.p[y * 275:(y + 14) * 275] = one.p[:14 * 275]

    s = sheets["PLEDIT"]
    s.fill(0, 0, 280, 110, METAL)
    for x, w in ((0, 25), (26, 100), (127, 25), (153, 25)):
        s.fill(x, 0, w, 20, SHADE)
        s.fill(x, 0, w, 1, LIGHT)
        s.fill(x, 19, w, 1, DEEP)
    for x, w in ((0, 25), (127, 25), (153, 25)):
        for line in (6, 9, 12):
            s.fill(x + (4 if x == 0 else 0), line, w - (4 if x in (0, 153) else 0), 1, AMBER)
    s.word(26 + 50 - 20, 7, "THE LIST", INK)
    s.fill(0, 0, 1, 20, LIGHT)
    s.fill(177, 0, 1, 20, DEEP)
    for x, w in ((0, 12), (31, 20)):
        s.fill(x, 42, w, 29, METAL)
    s.fill(0, 42, 1, 29, LIGHT)
    s.fill(11, 42, 1, 29, DEEP)
    s.well(36, 42, 10, 29)
    s.fill(50, 42, 1, 29, DEEP)
    s.bevel(52, 53, 8, 18, LIGHT)
    for x, w in ((0, 125), (126, 150)):
        s.fill(x, 72, w, 38, METAL)
        s.fill(x, 102, w, 1, DEEP)
        s.fill(x, 109, w, 1, DEEP)

    vis = [WELL, 0x1A2630] + [0xF23A2A, 0xF2542A, 0xF27B2E, 0xF29B32, 0xF2B632, 0xE4CC38,
                              0xCBDA3E, 0xA9E544, 0x86EC4C, 0x6BF058, 0x55F265, 0x4CF574,
                              0x4CF58A, 0x45E69A, 0x3ED8A8, 0x37C9B4] + [INK] * 5 + [0xF7D338]
    return dict(sheets={name: s.p for name, s in sheets.items()}, vis=vis,
                list=[0x4CF58A, 0xF7D338, WELL, 0x2C3A54])
