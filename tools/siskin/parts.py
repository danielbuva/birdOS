#!/usr/bin/env python3
"""Siskin's cassette shell, at the two sizes it is shown, drawn here at four times
the size and brought down, into launcher/siskin/parts.generated.h as
premultiplied ARGB. The strip of the label that takes a row's colour is left
clear. Light comes from the top left. usage: parts.py [--check]"""
import importlib.util
import pathlib
import random
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "launcher/siskin/parts.generated.h"
spec = importlib.util.spec_from_file_location("merlin_parts", ROOT / "tools/merlin/parts.py")
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)
K = hw.K


def rounded(size, box, r, fill):
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(out).rounded_rectangle([v * K for v in box], r * K, fill=fill)
    return out


def slant(size, box, r, top, bottom):
    ramp = Image.new("RGBA", size)
    d = ImageDraw.Draw(ramp)
    y0, y1 = box[1] * K, box[3] * K
    for y in range(size[1]):
        t = min(1.0, max(0.0, (y - y0) / max(1, y1 - y0)))
        d.line((0, y, size[0], y), fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,))
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([v * K for v in box], r * K, fill=255)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(ramp, (0, 0), mask)
    return out


def cassette(w, h):
    size = ((w + 12) * K, (h + 14) * K)
    random.seed(w)
    out = rounded(size, (8, 10, w + 8, h + 10), 12, (0, 0, 0, 130)).filter(ImageFilter.GaussianBlur(4 * K))
    add = lambda layer: out.alpha_composite(layer)
    add(slant(size, (0, 0, w, h), 11, (110, 100, 92), (14, 12, 11)))             # the lit edge
    add(slant(size, (1, 2, w - 1, h - 1), 10, (52, 46, 42), (22, 19, 17)))       # smoked plastic
    for _ in range(w * h // 9):                                                  # its grain
        x, y = random.randrange(3, w - 3), random.randrange(3, h - 3)
        add_dot = (255, 255, 255, 14) if random.random() < 0.5 else (0, 0, 0, 40)
        ImageDraw.Draw(out, "RGBA").point((x * K, y * K), fill=add_dot)
    # the paper label, with its ruled lines; the colour strip stays clear
    add(rounded(size, (12, 9, w - 12, h - 28), 6, (0, 0, 0, 150)))
    paper = slant(size, (13, 10, w - 13, h - 29), 5, (250, 244, 228), (224, 214, 192))
    d = ImageDraw.Draw(paper)
    d.line((22 * K, 44 * K, (w - 22) * K, 44 * K), fill=(150, 130, 110, 255), width=K)
    clear = Image.new("L", size, 255)
    ImageDraw.Draw(clear).rectangle((13 * K, 49 * K, (w - 13) * K, (h - 38) * K), fill=0)
    paper.putalpha(Image.composite(paper.getchannel("A"), Image.new("L", size, 0), clear))
    add(paper)
    # clear right through, so the row's colour shows under the window's rim
    out.putalpha(Image.composite(out.getchannel("A"), Image.new("L", size, 0), clear))
    # the window the reels show in
    cx, cy = w / 2, 84
    add(rounded(size, (cx - 112, cy - 35, cx + 112, cy + 35), 34, (240, 236, 224, 255)))
    add(slant(size, (cx - 110, cy - 33, cx + 110, cy + 33), 33, (4, 4, 4), (48, 42, 38)))
    for reel in (cx - 74, cx + 74):
        add(rounded(size, (reel - 29, cy - 29, reel + 29, cy + 29), 29, (20, 16, 14, 255)))
    add(rounded(size, (cx - 36, cy - 19, cx + 36, cy + 19), 4, (150, 140, 128, 255)))
    add(slant(size, (cx - 34, cy - 17, cx + 34, cy + 17), 3, (34, 24, 18), (88, 66, 48)))
    d = ImageDraw.Draw(out, "RGBA")
    for i in range(9):                                                           # the tape counter
        x = cx - 28 + i * 7
        d.line((x * K, (cy + 9) * K, x * K, (cy + 14) * K), fill=(235, 220, 190, 150), width=K)
    # the raised foot with its holes
    foot = [(w * 0.18 * K, h * K - K), (w * 0.22 * K, (h - 22) * K), (w * 0.78 * K, (h - 22) * K),
            (w * 0.82 * K, h * K - K)]
    d.polygon(foot, fill=(44, 39, 35, 255))
    d.line(foot[:3], fill=(130, 118, 108, 255), width=K + 2)
    for fx in (0.29, 0.40, 0.60, 0.71):
        r = 5 if fx in (0.29, 0.71) else 3.5
        d.ellipse(((w * fx - r) * K, (h - 12 - r) * K, (w * fx + r) * K, (h - 12 + r) * K),
                  fill=(4, 3, 3, 255), outline=(120, 108, 98, 255), width=K)
    for sx, sy in ((8, 8), (w - 8, 8), (8, h - 8), (w - 8, h - 8), (w / 2, h - 14)):
        out.alpha_composite(hw.screw(13).resize((13 * K, 13 * K), Image.LANCZOS),
                            (int((sx - 6.5) * K), int((sy - 6.5) * K)))
    return out.resize((w + 12, h + 14), Image.LANCZOS)


PARTS = {"cassette_home": cassette(244, 158), "cassette_list": cassette(324, 138)}


def text():
    lines = ["/* Made by tools/siskin/parts.py: change it there. */"]
    for name, image in PARTS.items():
        raw = image.tobytes()
        words = [f"0x{a << 24 | (r * a // 255) << 16 | (g * a // 255) << 8 | b * a // 255:x}U"
                 for r, g, b, a in zip(raw[0::4], raw[1::4], raw[2::4], raw[3::4])]
        lines.append(f"#define SI_{name.upper()}_W {image.width}")
        lines.append(f"#define SI_{name.upper()}_H {image.height}")
        lines.append(f"static const u32 si_{name}[{image.width * image.height}] = {{")
        for i in range(0, len(words), 10):
            lines.append("    " + ",".join(words[i:i + 10]) + ",")
        lines.append("};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text() == text() else "parts.generated.h is not as parts.py draws it")
    OUT.write_text(text())
