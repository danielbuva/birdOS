# SPDX-License-Identifier: CC0-1.0
"""Direct geometry oracle: no ROM generator or CPU/video emulation imports."""
import struct

W, H = 256, 224


def samples(name):
    if name == "map32":
        circumference, dx, dy = 256, 0, 0
    elif name == "map64-scroll":
        circumference, dx, dy = 512, 499, 243
    else:
        raise ValueError(name)
    result = []
    for row in range(H):
        for col in range(W):
            x, y = (col+dx) % circumference, (row+dy) % 256
            cx, cy = x//8, y//8
            bg = (x%8 + (y%8)*3 + 5*((cx+cy*2)%4)) % 16
            palette_index = ((cx + cy*3) % 16)*16 + bg if bg else 0
            if 24 <= col < 40 and 36 <= row < 52:
                sp = ((col-24) + 3*(row-36) + 1) % 16
                if sp:
                    palette_index = 256 + 48 + sp
            if 188 <= col < 204 and 140 <= row < 156 and not bg:
                sp = (203-col + 3*(155-row) + 1) % 16
                if sp:
                    palette_index = 256 + 96 + sp
            color = (palette_index * 73 + 19) % 512 if palette_index else 0
            result.append(color)
    return result


def ppm(values):
    def scale(c):
        return (c*255 + 3)//7
    pixels = bytes(v for c in values
                   for v in (scale((c>>3)&7), scale(c>>6), scale(c&7)))
    return f"P6\n{W} {H}\n255\n".encode() + pixels


def pgm(values):
    return f"P5\n{W} {H}\n511\n".encode() + struct.pack(">"+"H"*len(values), *values)
