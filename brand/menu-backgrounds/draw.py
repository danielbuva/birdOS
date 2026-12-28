#!/usr/bin/env python3
"""Draws the menu backgrounds in this folder. Needs numpy, Pillow and CairoSVG.

    python3 draw.py            # writes the-huddle.png and tangi-stares.png
    python3 draw.py --check    # draws them and compares every pixel with the files, writes nothing"""
import pathlib
import sys

from PIL import Image

sys.dont_write_bytecode = True
import huddle  # noqa: E402
import tangi_stares  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def main():
    if sys.argv[1:] not in ([], ['--check']):
        sys.exit(__doc__)
    wrong = 0
    for name, scene in (('the-huddle', huddle), ('tangi-stares', tangi_stares)):
        picture, path = scene.draw(), HERE / f'{name}.png'
        if not sys.argv[1:]:
            picture.save(path, optimize=True)
        elif picture.tobytes() != Image.open(path).convert('RGB').tobytes():
            wrong += 1
            print(f'{path.name}: the code draws something else')
        else:
            print(f'{path.name}: same pixels')
    return wrong


if __name__ == '__main__':
    sys.exit(main())
