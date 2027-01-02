"""Independent picture oracle, using screen coordinates rather than ROM data."""

WIDTH, HEIGHT = 256, 224
BLACK = (0, 0, 0)
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
WHITE, YELLOW, MAGENTA, CYAN = (255, 255, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255)


def expected_rgb():
    # Logical picture: four vertical 64px bands, wrapped 5px left.
    # Every second tile column/row reflects motifs about its own center.
    bands = ((RED, GREEN, BLUE), (WHITE, YELLOW, MAGENTA),
             (CYAN, RED, YELLOW), (GREEN, MAGENTA, WHITE))
    obj_colors = (WHITE, YELLOW, MAGENTA)
    out = bytearray()
    for dy in range(224):
        stripe_y = dy % 16
        py = stripe_y if stripe_y < 8 else 15-stripe_y
        for dx in range(256):
            sx = (dx + 5) % 256
            stripe_x = sx % 16
            px = stripe_x if stripe_x < 8 else 15-stripe_x
            phase = (px + 2*py) % 4
            color = BLACK if phase == 0 else bands[sx//64][phase-1]
            # Two foreground X glyphs, second mirror-reflected.
            for left, top, mirrored in ((31, 13, False), (161, 199, True)):
                rx, ry = dx-left, dy-top
                if 0 <= rx < 8 and 0 <= ry < 8:
                    ox = 7-rx if mirrored else rx
                    if ox == ry or ox + ry == 7:
                        color = obj_colors[(ox//2 + ry//2) % 3]
            out.extend(color)
    return bytes(out)


def ppm(rgb):
    assert len(rgb) == WIDTH * HEIGHT * 3
    return f"P6\n{WIDTH} {HEIGHT}\n255\n".encode() + rgb
