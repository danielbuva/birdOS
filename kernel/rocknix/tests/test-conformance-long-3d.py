#!/usr/bin/env python3
"""Black-box verification of the original finite 3D graphics workload."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib

ASSET = Path(__file__).resolve().parent / "conformance" / "long-3d"
sys.path.insert(0, str(ASSET))
from font import FONT  # shared original glyph asset, not rendering code

W, H = 256, 192
BLACK, WHITE = bytes((0, 0, 0, 255)), bytes((255, 255, 255, 255))


@lru_cache(maxsize=8)
def reference_scene(phase):
    """Independent per-pixel nearest-plane calculation; no graphics library."""
    pixels = bytearray()
    for y in range(184):
        ty, ly = divmod(y, 8)
        for x in range(W):
            tx, lx = divmod(x, 8)
            # Undo alternate tile orientation, then test nearer coverage first.
            if (tx + ty + phase) % 2:
                lx = 7 - lx
            if lx >= 3 and ly >= 2:
                plane = 2
            elif 1 <= lx < 7 and 1 <= ly < 6:
                plane = 1
            elif 2 <= lx < 6 and 3 <= ly < 7:
                plane = 3
            else:
                plane = 0
            value = ((tx * 3 + ty * 5 + plane * 2) % 8) ^ phase
            pixels.extend((255 * (value % 2), 255 * ((value // 2) % 2),
                           255 * (value // 4), 255))
    return bytes(pixels) + BLACK * (W * 8)


def reference_marker(scene, position):
    # Separate direct image operation; no scissor, vertices or renderer calls.
    crc = zlib.crc32(scene)
    marker = "%08X %08X" % (position, crc)
    pixels = bytearray(scene)
    for y in range(186, 191):
        for x in range(2, 2 + len(marker) * 8):
            i, c = divmod(x - 2, 8)
            if c < 6 and FONT[marker[i]].split("/")[190 - y][c // 2] == "1":
                offset = (y * W + x) * 4
                pixels[offset:offset + 4] = WHITE
    return crc, bytes(pixels)


def expected_ppm(image):
    # PPM visual format has top-down scanline order, unlike GLES readback.
    out = bytearray(f"P6\n{W} {H}\n255\n", "ascii")
    for y in range(H - 1, -1, -1):
        row = image[y * W * 4:(y + 1) * W * 4]
        out.extend(component for i, component in enumerate(row) if i % 4 < 3)
    return bytes(out)


def verify(frames, interval):
    with tempfile.TemporaryDirectory(prefix="bird-long-3d-") as name:
        root = Path(name)
        result = subprocess.run(
            [sys.executable, "-B", str(ASSET / "workload.py"), "--frames", str(frames),
             "--checkpoint", str(interval), "--output", name],
            capture_output=True, text=True, timeout=max(60, frames * 3))
        if result.stderr:
            print(result.stderr.strip(), file=sys.stderr)
        if result.returncode == 77:
            return 77
        result.check_returncode()
        records = [json.loads(line) for line in result.stdout.splitlines()]
        if len(records) != frames:
            raise AssertionError(f"expected {frames} position reports, got {len(records)}")
        expected_files = set()
        checkpoints = 0
        for position, record in enumerate(records, 1):
            crc, image = reference_marker(reference_scene(position % 8), position)
            expected = {"position": position, "scene_crc32": f"{crc:08X}",
                        "image_crc32": f"{zlib.crc32(image):08X}"}
            if record != expected:
                raise AssertionError(f"frame {position}: expected {expected}, got {record}")
            if position % interval == 0 or position == frames:
                base = f"frame-{position:08X}"
                rgba, ppm = root / (base + ".rgba"), root / (base + ".ppm")
                if rgba.read_bytes() != image or ppm.read_bytes() != expected_ppm(image):
                    raise AssertionError(f"checkpoint {position}: readback differs")
                expected_files.update((rgba.name, ppm.name))
                checkpoints += 1
                print(f"PASS position {position}: scene {expected['scene_crc32']}, "
                      f"drawn status image {expected['image_crc32']}")
        if {x.name for x in root.iterdir()} != expected_files:
            raise AssertionError("unexpected/missing checkpoint files")
        print(f"PASS {frames} consecutive frame checks, {checkpoints} complete RGBA "
              f"and visual PPM readbacks; {frames * 32 * 23 * 4 * 2} 3D triangles")
        return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--frames", type=int, default=120)
    p.add_argument("--checkpoint", type=int, default=17)
    args = p.parse_args()
    if not 1 <= args.frames <= 4096 or not 1 <= args.checkpoint <= args.frames:
        p.error("bounded frame/checkpoint counts required")
    if (args.frames + args.checkpoint - 1) // args.checkpoint > 64:
        p.error("at most 64 checkpoint images")
    return verify(args.frames, args.checkpoint)


if __name__ == "__main__":
    sys.exit(main())
