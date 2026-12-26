#!/usr/bin/env python3
"""quail.h from the brand's quail (brand/quail.py, approved 2026-12-24):

    python3 quail.py --svg EMPTY_FOLDER          (the four drawings, two with the beak the other way for talking)
    node ../../brand/shot.js EMPTY_FOLDER/*.svg  (makes them PNGs)
    python3 quail.py EMPTY_FOLDER

Runs of (length, colour) in a few flat colours, with the pale edge the brand asks for on dark grounds."""
import pathlib
import sys

from PIL import Image, ImageFilter

SIZE, PALE = 168, (255, 248, 238)
POSES = {"hello": ("hello", {}), "hello_talk": ("hello", {"open": .75}),
         "excited": ("excited", {}), "excited_shut": ("excited", {"open": 0})}
if sys.argv[1] == "--svg":
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "brand"))
    import quail as brand
    for name, (mood, change) in POSES.items():
        drawing = brand.quail({**brand.POSES[mood], **change, "turn": brand.TURNED}, brand.SETS["persimmon"])
        pathlib.Path(sys.argv[2], f"{name}.svg").write_text(
            brand.svg(560, 560, drawing, box="-42 -76 296 296"))
    sys.exit()
folder, out = pathlib.Path(sys.argv[1]), pathlib.Path(__file__).with_name("quail.h")
text = ["/* Made by quail.py from the brand's quail. Runs: length, then 0xAARRGGBB, alpha 0 not drawn. */",
        f"#define QUAIL_SIZE {SIZE}"]
for pose in POSES:
    image = Image.open(folder / f"{pose}.png").convert("RGBA")
    twin = Image.open(folder / f"{POSES[pose][0]}.png").convert("RGBA")
    image = image.crop(twin.getbbox())
    image.thumbnail((SIZE - 8, SIZE - 8), Image.LANCZOS)
    bird = Image.new("RGBA", (SIZE, SIZE))
    bird.paste(image, ((SIZE - image.width) // 2, SIZE - 4 - image.height))
    solid = bird.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
    edge = solid.filter(ImageFilter.MaxFilter(5))
    flat = bird.convert("RGB").quantize(12, dither=Image.Dither.NONE).convert("RGB")
    pixels = [(0xff << 24 | r << 16 | g << 8 | b) if s else (0xff << 24 | PALE[0] << 16 | PALE[1] << 8 | PALE[2]) if e else 0
              for (r, g, b), s, e in zip(flat.getdata(), solid.getdata(), edge.getdata())]
    runs = []
    for pixel in pixels:
        if runs and runs[-1][1] == pixel:
            runs[-1][0] += 1
        else:
            runs.append([1, pixel])
    text.append(f"static const uint32_t quail_{pose}[] = {{")
    pairs = [f"{n},0x{c:x}," for n, c in runs]
    text += ["    " + "".join(pairs[i:i + 8]) for i in range(0, len(pairs), 8)]
    text.append("};")
out.write_text("\n".join(text) + "\n")
