"""Original cartridge moulds for birdOS (GPL-2.0-or-later). Orthographic, build time only.

The camera looks straight down the Z axis so a paper or image label stays
rectangular. Distances and heights are in pixels. Each mould is a height
field shared by all its plastic colours.
"""

from math import sqrt


COLOURS = {
    "grey": (185, 182, 179), "dark": (54, 61, 75), "plum": (145, 51, 82),
    "cream": (229, 213, 181), "blue": (43, 103, 185), "gold": (228, 152, 44),
    "red": (198, 58, 48), "green": (33, 114, 94), "indigo": (92, 78, 173),
    "teal": (24, 148, 153),
}
AMBER = (255, 146, 49)
BRASS = (228, 180, 87)
STEEL = (148, 153, 155)
BLACK = (24, 28, 37)

# Keep cart-bird paper sizes so both shelves can use the same game labels.
MOULDS = {
    "wide":   (360, 225, (46, 16, 268, 96)),
    "tall":   (312, 328, (40, 30, 232, 176)),
    "pocket": (312, 337, (40, 66, 232, 204)),
    "slim":   (360, 212, (50, 46, 260, 134)),
    "card":   (360, 218, (110, 36, 140, 130)),
    "disc":   (360, 333, (33, 15, 308, 293)),
    "box":    (300, 340, (40, 30, 220, 166)),
    "tape":   (360, 212, (40, 18, 280, 78)),
    "book":   (300, 340, (52, 56, 220, 180)),
}


def square(x):
    return x * x


def distances(x0, y0, x1, y1, radius, margin=0):
    """Signed distance inside a rounded box, sampled at pixel centres."""
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    xs = [(x, abs(x + 0.5 - cx) - (cx - x0 - radius)) for x in range(x0 - margin, x1 + margin)]
    for y in range(y0 - margin, y1 + margin):
        dy = abs(y + 0.5 - cy) - (cy - y0 - radius)
        for x, dx in xs:
            d = sqrt(dx * dx + dy * dy) if dx > 0 and dy > 0 else max(dx, dy)
            yield x, y, radius - d


class Mould:
    def __init__(self, kind):
        self.w, self.h, self.label = MOULDS[kind]
        n = self.w * self.h
        self.z = [0.0] * n
        self.material = [None] * n
        self.alpha = bytearray(n)
        self.shadow = bytearray(n)
        self.front = bytearray(n)

    def body(self, x0, y0, x1, y1, radius, depth=8):
        """Extrude towards the lower right, with a seam between the halves."""
        w = self.w
        # Leave a two-pixel border for normal and occlusion samples.
        assert min(x0, y0, w - x1 - depth // 2, self.h - y1 - depth) >= 2
        for x, y, d in distances(x0, y0, x1, y1, radius, 9):
            # Soft cast shadow behind the shell, contained in its own cell.
            sx, sy = x + depth // 2, y + depth + 2
            if 0 <= sx < w and 0 <= sy < self.h:
                j = sy * w + sx
                self.shadow[j] = max(self.shadow[j], round(152 * square(min(1, max(0, (d + 9) / 12)))))
            if d <= -0.5:
                continue
            a = min(255, round(255 * (d + 0.5)))
            i = y * w + x
            self.front[i] = max(self.front[i], a)
            for offset, height, bevel in ((depth, 5, 3), (0, 12, 6)):
                j = i + offset * w + offset // 2
                t = min(1, max(0, d / bevel))
                self.z[j] = max(self.z[j], height * t * (2 - t))
                self.alpha[j] = max(self.alpha[j], a)

    def relief(self, x0, y0, x1, y1, radius, height, bevel=2, colour=None):
        """Positive relief for grips, negative for channels and sockets."""
        for x, y, d in distances(x0, y0, x1, y1, radius):
            if d > 0:
                i = y * self.w + x
                t = min(1, d / bevel)
                self.z[i] += height * t * (2 - t)
                if colour and d >= 0.5:
                    self.material[i] = colour

    def screw(self, x, y):
        self.relief(x - 7, y - 7, x + 7, y + 7, 7, -4)
        self.relief(x - 5, y - 5, x + 5, y + 5, 5, 3, 2, STEEL)
        self.relief(x - 3, y - 1, x + 3, y + 1, 1, -2, 1)

    def grip(self, x, y, width, count):
        self.relief(x - 7, y - 6, x + width + 7, y + count * 11 + 1, 10, -3, 4)
        for top in range(y, y + count * 11, 11):
            self.relief(x, top, x + width, top + 6, 3, 3, 3)

    def render(self, body):
        w, h, z = self.w, self.h, self.z
        rgba = bytearray(w * h * 4)
        rgba[3::4] = self.shadow
        lx, ly, lw, lh = self.label
        for i, a in enumerate(self.alpha):
            if not a:
                continue
            y, x = divmod(i, w)
            if lx <= x < lx + lw and ly <= y < ly + lh:
                continue
            # Surface normal from central differences. Key from upper left,
            # broad specular reflection and a cool rim on the opposite edge.
            nx = (z[i - 1] - z[i + 1]) * 0.5
            ny = (z[i - w] - z[i + w]) * 0.5
            nz = 1 / sqrt(1 + nx * nx + ny * ny)
            nx *= nz
            ny *= nz
            key = max(0, -0.48 * nx - 0.64 * ny + 0.6 * nz)
            gloss = max(0, -0.27 * nx - 0.36 * ny + 0.89 * nz)
            rim = max(0, 0.76 * nx + 0.60 * ny + 0.25 * nz)
            # Powers 32 and 8 by squaring, independent of the host's pow().
            for _ in range(3):
                gloss *= gloss
                rim *= rim
            gloss = square(square(gloss))
            # Local occlusion in recesses and along the joint.
            occlusion = max(0.5, 1 - 0.085 * max(0, z[i - 2 * w - 1] - z[i], z[i + 2 * w + 1] - z[i]))
            # The rear half sits in the shadow of the front lip. Fade the
            # softbox reflection across the face, independent of pigment.
            exposure = occlusion * (0.48 + 0.52 * self.front[i] / 255)
            light = (0.45 + 0.86 * key) * (1.04 - 0.23 * y / h - 0.09 * x / w)
            sheen = max(0, 1 - 0.8 * x / w - 1.6 * y / h)
            spec = 90 * gloss + 48 * rim + 32 * sheen * sheen + 5
            r, g, b = self.material[i] or body
            # Black shadow under a partially covered edge, in straight RGBA.
            alpha = a + (255 - a) * self.shadow[i] // 255
            exposure *= a / alpha
            j = 4 * i
            rgba[j:j + 4] = bytes((min(255, round((r * light + spec) * exposure)),
                                  min(255, round((g * light + spec) * exposure)),
                                  min(255, round((b * light + spec + 7 * rim) * exposure)), alpha))
        for row in range(ly, ly + lh):
            start = (row * w + lx) * 4
            rgba[start:start + lw * 4] = b"\xff\x00\xff\xff" * lw
        return w, h, rgba, self.label


def model(kind):
    m = Mould(kind)
    if kind == "wide":
        m.body(27, 150, 329, 206, 7)
        m.body(7, 4, 349, 184, 14)
        m.grip(75, 132, 206, 4)
        for x in (32, 324):
            m.screw(x, 154)
    elif kind == "tall":
        m.body(26, 4, 282, 80, 8)
        m.body(7, 19, 301, 309, 9)
        m.grip(44, 231, 220, 6)
        for x in (20, 288):
            m.relief(x - 4, 37, x + 4, 213, 4, -3, 4)
            m.screw(x, 283)
    elif kind == "pocket":
        m.body(7, 4, 276, 100, 12)
        m.body(7, 30, 301, 318, 11)
        m.grip(45, 16, 194, 3)
        m.relief(127, 287, 181, 301, 7, -4, 3)
        m.relief(135, 291, 173, 297, 3, 2, 2, AMBER)
    elif kind == "slim":
        m.body(23, 22, 333, 193, 12)
        m.body(7, 4, 349, 34, 13)
        for x in (*range(35, 120, 10), *range(236, 321, 10)):
            m.relief(x, 10, x + 5, 28, 2, -2, 2)
        m.relief(155, 14, 201, 24, 5, -3, 3)
        m.relief(161, 17, 195, 21, 2, 1, 1, AMBER)
    elif kind == "card":
        m.body(42, 5, 314, 203, 10, 4)
        m.relief(74, 179, 282, 202, 4, -2)
        for x in range(80, 280, 12):
            m.relief(x, 182, x + 8, 200, 2, 1, 1, BRASS)
    elif kind == "disc":
        m.body(5, 4, 351, 319, 8, 4)
        m.relief(21, 6, 27, 317, 3, -4, 3)
        for y in (27, 254):
            m.relief(10, y, 19, y + 31, 4, 3, 3)
    elif kind == "box":
        m.body(6, 4, 290, 321, 10)
        for x in (23, 273):
            for y in (21, 303):
                m.screw(x, y)
        m.relief(36, 219, 260, 298, 10, -3, 5)
        for x in range(48, 250, 14):
            m.relief(x, 228, x + 5, 290, 2, -3)
    elif kind == "tape":
        m.body(7, 4, 349, 193, 9)
        m.relief(70, 110, 286, 180, 18, -4, 5, BLACK)
        for x in (118, 238):
            m.relief(x - 25, 120, x + 25, 170, 25, 3, 4, STEEL)
            m.relief(x - 14, 131, x + 14, 159, 14, -4, 3, BLACK)
            for dx, dy in ((0, 12), (10, 6), (10, -6), (0, -12), (-10, -6), (-10, 6)):
                m.relief(x + dx - 2, 143 + dy, x + dx + 2, 147 + dy, 2, 3, 2, STEEL)
        m.relief(152, 131, 204, 159, 5, -3, 3, (78, 98, 109))
        for x in (26, 330):
            m.screw(x, 173)
    elif kind == "book":
        m.body(8, 4, 289, 321, 8)
        m.relief(9, 5, 39, 320, 7, 6, 14)
        for y in (28, 38, 279, 289):
            m.relief(11, y, 37, y + 4, 2, 1, 2, BRASS)
        for y in (36, 255):
            m.relief(50, y, 274, y + 3, 1, -1, 1, BRASS)

    x, y, w, h = m.label
    m.relief(x - 6, y - 6, x + w + 6, y + h + 6, 7, -5, 4)
    return m


def faces(shells):
    """Return (width, height, straight RGBA, label rectangle) by shell name."""
    moulds = {}
    out = {}
    for name, (kind, colour) in shells.items():
        if kind not in moulds:
            moulds[kind] = model(kind)
        out[name] = moulds[kind].render(COLOURS[colour])
    return out


def backdrop():
    """A pool of light on a blue-grey sweep above a recessed docking slot."""
    out = bytearray()
    for y in range(480):
        for x in range(720):
            dx = x - 360
            if y < 422:
                glow = max(0, 1 - square(dx / 535) - square((y - 205) / 325))
                shadow = max(0, 1 - square(dx / 230) - square((y - 394) / 28))
                shade = 1 - 0.68 * square(shadow)
                v = (13 + 42 * square(glow) + 12 * max(0, (y - 355) / 67)) * shade
            else:
                # Reflected light on the bevels and the shelf's front edge.
                if y < 426:
                    v = (43, 108, 96, 84)[y - 422]
                elif y < 448:
                    v = 74 + (y - 426) * 0.6
                elif y < 454:
                    v = (94, 108, 117, 89, 61, 46)[y - 448]
                else:
                    v = 38 - (y - 454) * 0.7
                v *= 1 - square(dx / 535)
            out.extend((round(v * 0.72), round(v * 0.94), round(v * 1.15), 255))
    for x, y, d in distances(160, 426, 560, 446, 8):
        if d > 0:
            lip = 25 + 89 * (y - 426) / 20
            t = min(1, max(0, (d - 1) / 3))
            v = round(lip * (1 - t) + 6 * t)
            i = (y * 720 + x) * 4
            out[i:i + 4] = bytes((v, v + 3, v + 8, 255))
    return out
