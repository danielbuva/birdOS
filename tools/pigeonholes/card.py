#!/usr/bin/env python3
"""The film's card with the Scraper installed, so the menu reads the box art that
tools/look/library.py puts on it; and beside it each game's logo and screenshot
from the same pictures project, which the menu makes a game's banner from.
usage: card.py STORAGE  (run by tools/look/demo.py)."""
import io
import os
import pathlib
import subprocess
import sys
import urllib.error

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "look"))
import library  # noqa: E402

storage = pathlib.Path(sys.argv[1])
apps = storage / "bird-data/Bird/apps"
apps.mkdir(parents=True)
(apps / "installed.tsv").write_text(
    "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")

boxes = library.picture


def piece(game, kind):
    """A screenshot as it is; a logo cut to what is in it, its colors above and
    how solid each point is below. Nothing to be had: a blank, which is none."""
    from PIL import Image
    try:
        image = Image.open(io.BytesIO(library.fetch(game["folder"], game["cover"], kind))).convert("RGBA")
    except (urllib.error.HTTPError, SystemExit):
        return Image.new("RGB", (16, 16))
    if kind == "Named_Snaps":
        image = image.convert("RGB")
        image.thumbnail((288, 272), Image.Resampling.LANCZOS)
        return image.resize((image.width // 16 * 16, image.height // 16 * 16), Image.Resampling.LANCZOS)
    image = image.crop(image.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())
    image.thumbnail((288, 136), Image.Resampling.LANCZOS)
    wide, high = -(-image.width // 16) * 16, -(-image.height // 8) * 8
    whole = Image.new("RGB", (wide, high * 2))
    colors = Image.new("RGB", image.size)
    colors.paste(image, (0, 0))
    at = ((wide - image.width) // 2, (high - image.height) // 2)
    whole.paste(colors, at)
    whole.paste(image.getchannel("A").convert("RGB"), (at[0], at[1] + high))
    return whole


header = ["--header", os.environ["BIRD_LOOK_HEADER"]] if "BIRD_LOOK_HEADER" in os.environ else []
subprocess.run([sys.executable, "-B", pathlib.Path(__file__).parent / "generate-assets.py", "--card",
                storage / "bird-data/Bird/app-files/pigeonholes/art.bird", *header], check=True)

if library.wanted():
    try:
        import PIL  # noqa: F401
    except ImportError:
        sys.exit(0)
    library.picture = piece
    if "BIRD_NO_LOGOS" not in os.environ:  # to film what a game without one looks like
        library.dress(storage, "Named_Logos", ".logo")
    library.dress(storage, "Named_Snaps", ".snap")
    library.picture = boxes
