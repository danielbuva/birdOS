"""Independent expected pixels of the public scene design, no ROM decoding."""

WIDTH, HEIGHT = 256, 240


def expected(scene):
    pixels = bytearray(WIDTH * HEIGHT)

    # Algebraic scene description, not a renderer reading cartridge bytes.
    # Vertical mirroring: world Y wraps at 240; world X wraps at 512.
    def background(x, y):
        if (x < 8 and not scene.left) or (scene.raster and y > 48):
            return 0, 15
        xx = (x + scene.scroll_x) % 512
        yy = (y + scene.scroll_y) % 240
        nt, u = divmod(xx, 256)
        col, tx = divmod(u, 8)
        row, ty = divmod(yy, 8)
        tile = (col + 2 * row + nt) % 4
        n = (tx + ty * (tile + 1) + tile + scene.bg_bank * (1 + ty)) % 4 if tile else 0
        palette = (nt + u // 32 + yy // 32 + (u // 16) % 2 + 2 * ((yy // 16) % 2)) % 4
        return n, 3 * palette + n if n else 15

    # Intent of eight sprites: adjacent overlapping pair, H/V/both flip,
    # a background-priority pair and left edge, with independent palette ids.
    specs = (
        (40, 48, 2, 0, False, False, False),
        (44, 48, 3, 1, True, False, False),
        (56, 48, 2, 2, False, True, False),
        (68, 48, 3, 3, True, True, False),
        (84, 48, 2, 0, False, False, True),
        (84, 48, 3, 1, False, False, False),
        (3, 96, 3, 2, False, False, False),
        (132, 96, 2, 3, False, True, False),
    )
    h = 16 if scene.large else 8
    for y in range(HEIGHT):
        for x in range(WIDTH):
            bg, value = background(x, y)
            if scene.left or x >= 8:
                for sx, sy, tile, pal, hflip, vflip, behind in specs:
                    if not (sx <= x < sx + 8 and sy <= y < sy + h):
                        continue
                    u, v = x - sx, y - sy
                    if hflip:
                        u = 7 - u
                    if vflip:
                        v = h - 1 - v
                    bank = scene.bank
                    if scene.large:
                        bank = tile % 2
                        tile = tile - bank + v // 8
                        v %= 8
                    index = (u + v * (tile + 1) + tile + bank * (1 + v)) % 4
                    if index:
                        if not behind or not bg:
                            value = 32 + 3 * pal + index
                        break
            pixels[y * WIDTH + x] = value
    return bytes(pixels)


def check_identity(expected_pixels, actual_pixels, ignored_rows=(), mapping=None):
    """Check exact palette equivalence classes without requiring one RGB palette."""
    if len(expected_pixels) != WIDTH * HEIGHT or len(actual_pixels) != len(expected_pixels):
        raise AssertionError("expected uncropped 256x240 frame")
    forward, reverse = ({}, {}) if mapping is None else mapping
    for i, (pal, rgb) in enumerate(zip(expected_pixels, actual_pixels)):
        if i // WIDTH in ignored_rows:
            continue
        if ((pal in forward and forward[pal] != rgb) or
                (rgb in reverse and reverse[rgb] != pal)):
            x, y = i % WIDTH, i // WIDTH
            raise AssertionError(f"pixel identity differs at {x},{y}")
        forward[pal] = rgb
        reverse[rgb] = pal
    return len(forward)
