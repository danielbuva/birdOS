"""Independent expected logical color raster. Does not read the cartridge."""
WIDTH, HEIGHT = 160, 192


def expected(reflect, score):
    result = bytearray()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            col = (x // 4) % 20
            if reflect and x >= 80:
                col = 19 - col
            on = (col == 0 or col == 19 or y % 24 == 0 or y % 24 == 23
                  or 2 <= col - (y // 6) % 14 <= 3
                  or (col == (6 if (y // 12) % 2 else 8))
                  or (col == (12 if (y // 12) % 2 else 14)))
            result.append(0 if not on else (1 if x < 80 else 2) if score else 3)
    return bytes(result)


def read_encoded(rom, reflect, score):
    """Host-side decoder of actual three tables using the documented shift order."""
    rows = bytearray()
    for r in reversed(range(HEIGHT)):
        b0, b1, b2 = [rom[off+r] for off in (0x200, 0x300, 0x400)]
        left = [bool(b0 & (1 << i)) for i in range(4, 8)]
        left += [bool(b1 & (1 << i)) for i in reversed(range(8))]
        left += [bool(b2 & (1 << i)) for i in range(8)]
        for i, value in enumerate(left + (left[::-1] if reflect else left)):
            color = (1 if i < 20 else 2) if score else 3
            rows.extend(bytes([color if value else 0]) * 4)
    return bytes(rows)


def pgm(indices):
    # Distinct monochrome values are a portable witness, not NTSC analog RGB.
    return b'P5\n160 192\n3\n' + indices
