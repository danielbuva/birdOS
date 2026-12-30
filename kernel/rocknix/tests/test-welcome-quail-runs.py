#!/usr/bin/env python3
"""T3i: run the authored welcome-art encoder with original flat swatches.

No brand artwork, display, media, or installed state is read. The unmodified
generator runs in a temporary directory because its output path is adjacent
to its own script.
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

try:
    from PIL import Image, ImageDraw
except ImportError:
    print("SKIP: Pillow is not installed")
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[3]
GENERATOR = ROOT / "apps/welcome/quail.py"
SIZE = 168
POSES = ("hello", "hello_talk", "excited", "excited_shut")
PALE = 0xFFFFF8EE
COLOURS = (0xFF123456, 0xFF308050, 0xFF884422, 0xFF503090)


def generate(root):
    root.mkdir()
    script = root / "quail.py"
    shutil.copyfile(GENERATOR, script)
    inputs = root / "inputs"
    inputs.mkdir()
    for i, (name, colour) in enumerate(zip(POSES, COLOURS)):
        image = Image.new("RGBA", (200, 200))
        # The two poses have different bounds; their alternate mouth images
        # share their respective base bounds. The pixel colour is original.
        width, height = (80, 40) if i < 2 else (60, 80)
        draw = ImageDraw.Draw(image)
        draw.rectangle((10, 12, 9 + width, 11 + height),
                       fill=(colour >> 16 & 255, colour >> 8 & 255, colour & 255, 255))
        image.save(inputs / f"{name}.png")
    subprocess.run([sys.executable, "-B", script, inputs],
                   check=True, timeout=20, capture_output=True)
    return (root / "quail.h").read_bytes()


def check(header):
    text = header.decode("ascii")
    assert "#define QUAIL_SIZE 168\n" in text
    produced = re.findall(r"static const uint32_t quail_(\w+)\[\] = \{\n(.*?)\n\};",
                          text, flags=re.S)
    assert [name for name, _ in produced] == list(POSES)
    for i, (name, data) in enumerate(produced):
        runs = [(int(count), int(colour, 16))
                for count, colour in re.findall(r"(\d+),0x([0-9a-f]+),", data)]
        assert runs and all(n > 0 for n, _ in runs), name
        assert all(a[1] != b[1] for a, b in zip(runs, runs[1:])), name
        assert sum(n for n, _ in runs) == SIZE * SIZE, name
        pixels = [colour for n, colour in runs for _ in range(n)]
        width, height = (80, 40) if i < 2 else (60, 80)
        x, y = (SIZE - width) // 2, SIZE - 4 - height
        expected = []
        for row in range(SIZE):
            for col in range(SIZE):
                if x <= col < x + width and y <= row < y + height:
                    expected.append(COLOURS[i])
                elif x - 2 <= col < x + width + 2 and y - 2 <= row < y + height + 2:
                    expected.append(PALE)
                else:
                    expected.append(0)
        assert pixels == expected, name


with tempfile.TemporaryDirectory(prefix="bird-quail-runs-") as temp:
    root = Path(temp)
    first = generate(root / "first")
    second = generate(root / "second")
    assert first == second
    check(first)

print("PASS four original poses, 112896 exact pixels, two clean identical outputs")
