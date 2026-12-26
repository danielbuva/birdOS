#!/usr/bin/env python3
"""Cormorant's jog wheel (two sizes), its dimple and a screw of its shell, drawn
here at four times their size and brought down, into
launcher/cormorant/parts.generated.h as premultiplied ARGB. Light comes from the
top left. usage: parts.py [--check]"""
import importlib.util
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "launcher/cormorant/parts.generated.h"
spec = importlib.util.spec_from_file_location("merlin_parts", ROOT / "tools/merlin/parts.py")
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)
K = hw.K


def wheel(size):
    c, r = size / 2 - 3, size / 2 - 8
    out = hw.stack(hw.shadow(size, c, c, r + 2, 4, 3.0, 130),
                   hw.shaded(size, c, c, r + 3, (235, 244, 250), (40, 76, 104)),      # the hole in the shell
                   hw.shaded(size, c, c, r, (252, 253, 255), (120, 136, 150)),        # chrome rim
                   hw.shaded(size, c, c, r * 0.90, (160, 172, 182), (232, 238, 244)),
                   hw.shaded(size, c, c, r * 0.86, (226, 232, 238), (146, 158, 170)))  # the face
    rings = hw.canvas(size)
    d = ImageDraw.Draw(rings)
    q = r * 0.86
    while q > r * 0.44:                                                    # turned metal
        box = ((c - q) * K, (c - q) * K, (c + q) * K, (c + q) * K)
        d.arc(box, 0, 360, fill=(90, 100, 112, 45), width=K // 2 + 1)
        d.arc(box, 200, 250, fill=(255, 255, 255, 150), width=K)
        d.arc(box, 20, 70, fill=(255, 255, 255, 80), width=K)
        q -= r * 0.045
    return hw.done(hw.stack(out, rings,
                            hw.shaded(size, c, c, r * 0.43, (120, 134, 146), (250, 252, 255)),
                            hw.shaded(size, c, c, r * 0.39, (255, 255, 255), (176, 188, 200))), size)


def dimple(size, inside):
    c, r = size / 2, size / 2 - 1.5
    return hw.done(hw.stack(hw.shaded(size, c, c, r + 1, (90, 104, 118), (255, 255, 255)),
                            hw.shaded(size, c, c, r - 0.6, inside[0], inside[1])), size)


PARTS = {"wheel": wheel(164), "wheel_small": wheel(118),
         "dimple": dimple(14, ((92, 108, 122), (170, 182, 194))),
         "dimple_lit": dimple(14, ((20, 70, 110), (90, 170, 220))),
         "screw": hw.screw(18)}


def text():
    lines = ["/* Made by tools/cormorant/parts.py: change it there. */"]
    for name, image in PARTS.items():
        raw = image.tobytes()
        words = [f"0x{a << 24 | (r * a // 255) << 16 | (g * a // 255) << 8 | b * a // 255:x}U"
                 for r, g, b, a in zip(raw[0::4], raw[1::4], raw[2::4], raw[3::4])]
        lines.append(f"#define CO_{name.upper()} {image.width}")
        array = f"{name}_face" if name.startswith("wheel") else name
        lines.append(f"static const u32 co_{array}[{image.width * image.height}] = {{")
        for i in range(0, len(words), 10):
            lines.append("    " + ",".join(words[i:i + 10]) + ",")
        lines.append("};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text() == text() else "parts.generated.h is not as parts.py draws it")
    OUT.write_text(text())
