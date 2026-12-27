# SPDX-License-Identifier: GPL-2.0-or-later
"""Art and sound for the river course."""
import struct

# Two banks of 16 colors for the water, beach, reeds and trees.
COLORS = [
    (2, 8, 13), (2, 9, 15), (1, 11, 17), (1, 12, 18),
    (1, 14, 20), (2, 16, 21), (4, 19, 22), (9, 22, 24),
    (19, 28, 29), (12, 24, 25), (11, 12, 10), (16, 16, 12),
    (22, 18, 11), (27, 22, 14), (31, 28, 18), (31, 30, 25),
    (0, 0, 0), (1, 6, 8), (2, 8, 8), (2, 11, 9),
    (4, 14, 10), (6, 17, 9), (11, 20, 9), (17, 23, 10),
    (22, 26, 10), (24, 28, 15), (9, 10, 8), (14, 15, 9),
    (20, 19, 11), (26, 22, 12), (29, 28, 15), (30, 16, 13),
]


def sprite(index, x, y):
    u, v = x - 7, y - 7
    if index == 0:  # Kayak and double paddle
        if abs(u + 3 * v) <= 1 and abs(u) <= 7:
            return 7 if abs(u) > 4 else 4
        if abs(u) <= min(y // 2, (16 - y) // 2, 4):
            if u * u + v * v <= 6:
                return 7 if v < 0 else 8
            return 1 if u <= 1 else 9
        return 12 if y > 10 and abs(u) == y - 8 else 0
    if index == 2:
        return 6 if abs(u) + abs(v) < 5 else 0
    if index & 1:  # Red rocks
        if abs(u) + abs(v) > 8 or max(abs(u), abs(v)) > 5 + (index == 7):
            return 0
        return 7 if v < -2 else 3 if u + v < 3 else 8
    # Gold buoys with a white glint and a small wake.
    if u * u + v * v > 25:
        return 12 if y == 13 and abs(u) <= 3 else 0
    if (u + 2) ** 2 + (v + 2) ** 2 < 3:
        return 1
    return 6 if u + v < 3 else 2


def maps(rng, packed):
    tiles = {}

    def tile(bank, dots):
        data = packed(dots)
        index = tiles.setdefault(data, len(tiles))
        return (bank << 12) | (0x200 + index)

    # Rows of foaming water and a fringe of reeds. Flip for the other bank.
    def strip(bank, rows):
        return tile(bank, [int(d, 16) for s in rows.split() for d in s])

    shore = strip(1, "bcdde876 bcde8776 bcde8766 cde87766 cde87666 bcde8766 bcdde876 bcdde877")
    reeds = strip(2, "036005cd 00460cd0 00583cd0 00034cd0 000043cd 064053cd 00375cd0 00035cd0")
    foam = strip(1, "00000000 00000000 00770000 07009700 00000070 00000000 00000000 00000000")
    blank = tile(2, [0] * 64)
    grass = [tile(2, [rng.choice((3, 4, 4, 4, 5, 6)) for _ in range(64)]) for _ in range(12)]
    water = []
    for shade in (3, 4, 5):
        for _ in range(8):
            dots = [shade] * 64
            pos = rng.randrange(8) * 8 + rng.randrange(5)
            dots[pos:pos + 4] = [shade + 1, shade + 2, shade + 1, shade]
            water.append(tile(1, dots))

    floor, near = [], []
    for y in range(64):
        for x in range(64):
            edge = min(x, 63 - x)
            flip = 0x400 if x >= 32 else 0
            if edge < 20:
                floor.append(rng.choice(grass))
            elif edge == 20:
                floor.append(shore | flip)
            else:
                shade = min(2, (edge - 21) // 3)
                floor.append(water[shade * 8 + rng.randrange(8)] | rng.randrange(4) << 10)
            if edge == 19:
                near.append(reeds | flip)
            elif edge > 20 and not rng.randrange(15):
                near.append(foam | flip)
            else:
                near.append(blank)

    def leaves(x, y):
        r = (x - 8) ** 2 + (y - 8) ** 2
        if r > 63:
            return 0
        if r > 52 or y >= 13:
            return 2
        return min(9, 4 + (24 - x - y) // 5 + rng.randrange(2))

    tree = [tile(2, [leaves(dx + x, dy + y) for y in range(8) for x in range(8)])
            for dy in (0, 8) for dx in (0, 8)]
    for y in range(0, 64, 2):
        for x in range(1, 63, 2):
            if (x < 19 or x > 44) and rng.randrange(3):
                for i, j in enumerate((0, 1, 64, 65)):
                    near[y * 64 + x + j] = tree[i]
    if len(tiles) > 512:
        raise ValueError("river tiles overlap the line table")
    return struct.pack(">8192H", *floor, *near) + b"".join(tiles)


def tables():
    # Two smooth bends followed by a tighter turn. Each half wave is a
    # parabola. Start the boat at the center of a bend near row 174.
    def wave(row, height):
        k = row & 255
        value = (height * k * (256 - k) + 8192) >> 14
        return -value if row & 256 else value

    water, banks = bytearray(), bytearray()
    for y in range(512):
        t = y - 174
        x = 96 - wave(2 * t, 43) - wave(3 * t, 16)
        water.extend(struct.pack(">HH", x, 0))
        banks.extend(struct.pack(">HH", x, y))
    # Both readers can cross the last row on the way down the picture.
    return water * 2, banks * 2


def rapids(rng):
    # Soften the hiss of rushing water before it reaches the echo unit.
    samples = bytearray()
    level = 0
    for _ in range(4096):
        level = (3 * level + rng.randrange(-24576, 24577)) // 4
        samples.extend(struct.pack(">h", level))
    return samples
