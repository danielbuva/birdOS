# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent analytic color-index raster (no cartridge parsing here)."""

W, H = 159, 96
COLORS = (1, 9, 10, 15)


def bit(card, x, y):
    if card == 0:
        return y > x
    if card == 1:
        return (2*y + x) % 5 in (0, 1)
    if card == 2:
        return y == 6 or x in (1, 8-y)
    return (x ^ y) % 4 == 0


def expected(mode):
    result = bytearray()
    for y in range(H):
        row, local_y = divmod(y, 8)
        # Each row starts with the current stack carried from earlier cards;
        # there are four advance positions per complete row (0, 5, 10, 15).
        # Mixed-mode squares take precedence over advance.
        stack = 0
        for r in range(row):
            for c in range(20):
                if c in (0, 5, 10, 15) and not (mode == "squares" and (r+c) % 3 == 1):
                    stack = (stack+1) % 4
        for x in range(W):
            col, local_x = divmod(x, 8)
            if local_x == 0 and col in (0, 5, 10, 15) and not (mode == "squares" and (row+col) % 3 == 1):
                stack = (stack+1) % 4
            on = bit((col+2*row) % 4, local_x, local_y)
            if mode in ("fgbg", "mob"):
                color = (col*3+row+1) % 8 if on else (col+5*row+8) % 16
            elif mode == "squares" and (col+row) % 3 == 1:
                quadrant = (local_x >= 4) + 2*(local_y >= 4)
                color = (col+2*row+(0, 3, 5, 7)[quadrant]) % 8
                if color == 7:
                    color = COLORS[stack]
            else:
                color = (col+3*row+4) % 16 if on else COLORS[stack]
            if mode == "mob":
                if 16 <= x < 32 and 24 <= y < 32:
                    if bit(2, 7-(x-16)//2, y-24):
                        color = 14
                elif 96 <= x < 104 and 56 <= y < 64 and not on:
                    if bit(3, x-96, 63-y):
                        color = 3
            result.append(color)
    return bytes(result)


def pgm(pixels):
    assert len(pixels) == W*H
    return b"P5\n159 96\n15\n" + pixels
