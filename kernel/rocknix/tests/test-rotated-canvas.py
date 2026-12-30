#!/usr/bin/env python3
"""M2: disposable logical/physical canvas contract, not a device renderer.

Both quarter turns are tested independently of the actual device direction.
No framebuffer, DRM, input node, image file or real device is opened.
"""
from array import array


def physical(x, y, w, h, clockwise):
    """Reference logical-to-physical coordinate contract."""
    return (h - 1 - y, x) if clockwise else (y, w - 1 - x)


def direct(source, w, h, clockwise, target, rect):
    """Test-only direct-write candidate; physical pitch is H pixels."""
    x0, y0, rw, rh = rect
    stores = 0
    # Only valid logical pixels are published.
    for y in range(max(0, y0), min(h, y0 + rh)):
        for x in range(max(0, x0), min(w, x0 + rw)):
            px, py = physical(x, y, w, h, clockwise)
            assert 0 <= px < h and 0 <= py < w
            target[py * h + px] = source[y * w + x]
            stores += 1
    return stores


def expected(source, w, h, clockwise):
    # Independent destination-row enumeration of inverse coordinates.
    return array("I", (source[(h - 1 - px if clockwise else px) * w
                              + (py if clockwise else w - 1 - py)]
                       for py in range(w) for px in range(h)))


def inverse(target, w, h, clockwise):
    # A readback follows the same logical orientation regardless of storage.
    return array("I", (target[(x if clockwise else w - 1 - x) * h
                              + (h - 1 - y if clockwise else y)]
                       for y in range(h) for x in range(w)))


def check(w, h, clockwise):
    # One unique opaque color per logical coordinate; asymmetric even under rotation.
    source = array("I", (0xFF000000 | i for i in range(w * h)))
    target = array("I", [0]) * (w * h)
    assert target.itemsize == 4
    assert direct(source, w, h, clockwise, target, (0, 0, w, h)) == w * h
    assert target == expected(source, w, h, clockwise)
    assert inverse(target, w, h, clockwise) == source

    # Independent corner locations make the direction of the transform explicit.
    corners = (source[0], source[w - 1], source[(h - 1) * w], source[-1])
    physical_corners = (target[0], target[h - 1], target[(w - 1) * h], target[-1])
    assert physical_corners == ((corners[2], corners[0], corners[3], corners[1])
                                if clockwise else
                                (corners[1], corners[3], corners[0], corners[2]))

    # Independent observation of ordinary logical motion. Right/down are
    # unchanged at the UI boundary; their physical offsets follow orientation.
    x, y = w // 2, h // 2
    px, py = physical(x, y, w, h, clockwise)
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        qx, qy = physical(x + dx, y + dy, w, h, clockwise)
        assert (qx - px, qy - py) == ((-dy, dx) if clockwise else (dy, -dx))
        assert inverse(target, w, h, clockwise)[(y + dy) * w + x + dx] == source[(y + dy) * w + x + dx]

    # Draw positive dirty updates that intersect each logical edge and interior;
    # compare the entire destination each time, including all untouched pixels.
    updates = ((-2, 1, 4, 2), (w - 2, 1, 4, 2),
               (1, -2, 2, 4), (1, h - 2, 2, 4),
               (w // 2, h // 2, 2, 2), (w - 1, h - 1, 1, 1))
    stores = 0
    for step, rect in enumerate(updates, 1):
        x0, y0, rw, rh = rect
        changed = set()
        for yy in range(max(0, y0), min(h, y0 + rh)):
            for xx in range(max(0, x0), min(w, x0 + rw)):
                i = yy * w + xx
                source[i] = 0xFF800000 | (step << 19) | i
                changed.add(i)
        before = target[:]
        count = direct(source, w, h, clockwise, target, rect)
        assert count == len(changed)
        assert sum(a != b for a, b in zip(target, before)) == count
        assert target == expected(source, w, h, clockwise)
        assert inverse(target, w, h, clockwise) == source
        stores += count
    return stores


if __name__ == "__main__":
    for w, h in ((7, 5), (640, 480)):
        for clockwise in (False, True):
            stores = check(w, h, clockwise)
            print(f"{w}x{h}, {'CW' if clockwise else 'CCW'}: "
                  f"{w*h} full stores, {stores} dirty stores, exact inverse and directions")
    print("M2 host model only; no production path, physical direction or device result")
