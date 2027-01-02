"""Coordinate-based expected indexed raster; never reads the ROM or VRAM."""


def expected(scene):
    text = scene == 'text'
    g2 = scene.startswith('graphics2')
    mc = scene == 'multicolor'
    width, height = (240 if text else 256), 192
    unit = 6 if text else 8
    size = 16 if g2 else 8
    scale = 2 if scene.endswith('-mag') or mc else 1
    # Logical screen positions; the third sprite extends six pixels left of edge.
    sprites = [(8, 28, 6), (12, 32, 11), (-6, 96, 9), (120, 60, 0)]
    picture = bytearray()
    for y in range(height):
        for x in range(width):
            character = (x//unit*3 + y//8*5) & 31
            row, column = y % 8, x % unit
            bank = y//64 if g2 else 0
            if mc:
                # Every colour square is 4x4. Character row picks one of four
                # pairs of colour bytes; the inside of a square is constant.
                cy = y//4 % 8
                color = (5*character + 3*cy + 7*(column//4)) & 15
            else:
                on = (3*column + 5*row + 7*character + 11*bank) % 13 < 6
                if text:
                    color = 15 if on else 4
                elif g2:
                    color = (character+row+4*bank) % 15 + 1 if on else (2*character+row+bank) & 15
                else:
                    group = character//8
                    color = (3*group) % 15 + 1 if on else (5*group) & 15
            if not color:
                color = 4
            if not text:
                for i, (left, top, tint) in enumerate(sprites):
                    u, v = (x-left)//scale, (y-top)//scale
                    if tint and 0 <= u < size and 0 <= v < size:
                        if i & 1:
                            hit = (u % 7 == (v+i) % 7 or v % 5 == 1)
                        else:
                            hit = (u+v+i*3) % 5 < 2
                        if hit:
                            color = tint
                            break
            picture.append(color)
    return width, height, bytes(picture)
