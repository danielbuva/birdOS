"""Existing public core-observe raster digest adapter; independent image oracle."""
import struct

def expected_digest(meaning):
    # Native XRGB8888, default black/white palette, 128x64 output (2x scale).
    points = {
        (meaning["scale"] * (x + i) + dx, meaning["scale"] * (y + i) + dy)
        for x, y in meaning["diagonals"]
        for i in range(meaning["diagonal_pixels"])
        for dx in range(meaning["scale"])
        for dy in range(meaning["scale"])
    }
    assert len(points) == meaning["lit_pixels"]
    # Independent construction of the expected picture, with the observer's
    # documented frame index, width and height digest prefix.
    raw = struct.pack("<III", 0, *meaning["output_size"]) + b"".join(
        struct.pack("<I", 0xFFFFFF if (x, y) in points else 0)
        for y in range(meaning["output_size"][1]) for x in range(meaning["output_size"][0])
    )
    digest = 14695981039346656037
    for byte in raw:
        digest = ((digest ^ byte) * 1099511628211) & ((1 << 64) - 1)
    return f"{digest:016x}"
