#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Everything around a flock look but its drawing: the app package, the page's
entry, picture and clip, the test. usage: package.py NAME (from LOOKS below).
Then: configurator/build-catalog.py and build-codes.py."""
import json
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
# name: (about for the app, about for the page, kind, tags, words, like, moves, fonts)
LOOKS = {
    "egret": ("The menu as a poster on e-ink: one huge number and word",
              "One huge number and word on paper, black and one red; nothing moves",
              "lists", ["light", "calm"], "minimal simple plain eink paper swiss poster typography mode white red", "",
              False, ("archivo-black", "space-grotesk")),
    "heron": ("The menu as a museum at night: framed works under a lamp",
              "A museum wall at night: each game a framed work with a placard",
              "places", ["dark", "calm"], "museum gallery art frames paintings mode green gold elegant", "",
              False, ("eb-garamond",)),
    "lark": ("The menu as an old workstation: a dock, drawers and windows",
             "An old workstation's front panel: a drawer shows what is inside before you press",
             "tech", ["calm", "old"], "unix workstation cde panel dock drawer window retro teal bevel", "",
             False, ("ibm-plex-mono",)),
    "siskin": ("The menu as a shelf of tapes: the chosen one slides out",
               "A shelf of tapes: the chosen one slides out, with its inlay card beside it",
               "cards", ["dark", "old"], "tape cassette spine shelf mixtape reels retro warm", "",
               False, ("nunito",)),
    "toucan": ("The menu as loud colour blocks with hard shadows",
               "Loud colour blocks with hard black shadows; the chosen one lifts",
               "tiles", ["light", "colourful"], "brutalist blocks grid bold colour shadow poster loud", "",
               False, ("archivo-black", "space-grotesk")),
    "merlin": ("The menu as a patch panel: a cable to the chosen socket",
               "A patch panel: an orange cable goes to the socket you choose",
               "tech", ["light"], "synth modular patch cable socket knob sequencer lcd audio", "",
               False, ("ibm-plex-mono", "silkscreen")),
    "cormorant": ("The menu as a see-through pocket player with a jog wheel",
                  "A clear blue pocket player: dot letters on a green screen and a jog wheel",
                  "tech", ["colourful", "old"], "y2k player lcd clear blue jog wheel minidisc mp3 2001", "",
                  False, ("silkscreen",)),
    "oriole": ("The menu as a card catalog: tabbed index cards in a drawer",
               "A card catalog drawer: leaf through tabbed index cards",
               "cards", ["old", "calm"], "library card catalog index drawer typewriter paper wood", "",
               False, ("eb-garamond", "ibm-plex-mono")),
    "sandpiper": ("The menu as a shore: shells on the tide line, photos on sand",
                  "A shore: shells on the tide line, and games as photos with footprints under them",
                  "places", ["light", "calm"], "beach sea shells sand footprints photos summer", "",
                  False, ("eb-garamond",)),
    "plover": ("The menu as a small planet: each press turns the world",
               "A small planet: every part of the menu is a place on it, and a press turns the world",
               "places", ["colourful", "dark"], "planet world houses trees space sky cute turn", "",
               False, ("nunito",)),
    "puffin": ("The menu as little things on a floor of tiles",
               "A floor of tiles with a little thing for each part; a red pointer hops between them",
               "places", ["colourful", "light"], "isometric miniature diorama cute tiles toys 3d blocks", "",
               False, ("nunito",)),
    "avocet": ("The menu in lines of light: a ring of wire things",
               "Vector lines in the dark: a ring of wire things over a grid swings to your choice",
               "tech", ["dark", "old"], "vector wireframe arcade 1980s neon grid retro space lines", "",
               False, ("ibm-plex-mono",)),
}


def main():
    name = sys.argv[1]
    about, page, kind, tags, words, like, moves, fonts = LOOKS[name]
    app = ROOT / "apps" / name
    app.mkdir(exist_ok=True)
    (app / "app.tsv").write_text(
        f"birdapp\t1\nid\t{name}\nnumber\t1\nversion\t0.1\nname\t{name}\nabout\t{about}\n"
        f"license\tGPL-2.0-or-later\nsource\thttps://github.com/danielbuva/birdOS\nstart\tscreen\tbin/menu\n"
        f"row\tmanage.appearance.themes\t{name.upper()}\nmenu\t1\n")
    copies = "".join(f'cp "$root/tools/flock/fonts/OFL-{f}.txt" "$out/LICENSES/{f}-OFL.txt"\n' for f in fonts)
    (app / "build.sh").write_text(f'''#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills the theme's folder: sh build.sh OUT. CC is clang (it links with lld).
# The programs are freestanding, so no C library goes with them.
set -eu
out=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build"
cp "$here/app.tsv" "$out/app.tsv"
CC=${{CC:-clang}} sh "$root/tools/look/build.sh" {name} "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp "$root/tools/xmbird/MPLUS1p-OFL.txt" "$out/LICENSES/MPLUS1p-OFL.txt"
{copies}''')
    test = ROOT / f"kernel/rocknix/tests/test-{name}.sh"
    test.write_text(f'#!/bin/sh\n# The {name} theme (tools/flock/test.sh).\n'
                    f'exec sh "$(dirname "$0")/../../../tools/flock/test.sh" {name}\n')
    test.chmod(0o755)
    (ROOT / "tools" / name / "card.py").write_text(
        '#!/usr/bin/env python3\nimport pathlib\nimport subprocess\nimport sys\n\n'
        'subprocess.run([sys.executable, "-B", pathlib.Path(__file__).resolve().parents[1] / "flock/card.py", sys.argv[1]],\n'
        '               check=True)\n')
    tour = ROOT / "tools" / name / "tour.txt"   # a look that walks differently keeps its own
    if not tour.exists():
        tour.write_text((ROOT / "tools/flock/tour.txt").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        clip = ROOT / f"tools/{name}/clip.txt"  # a grid walks differently
        clip = clip if clip.exists() else ROOT / "tools/flock/clip.txt"
        subprocess.run([sys.executable, "-B", ROOT / "tools/look/demo.py", name, tmp, clip],
                       check=True, stdout=subprocess.DEVNULL, env={**__import__("os").environ, "BIRD_FILM_CRF": "18"})
        looks = ROOT / "site/looks"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp / f"{name}.mp4", "-t", "8", "-vf",
                        "scale=360:240:flags=area", "-r", "15", "-c:v", "libx264", "-preset", "veryslow", "-crf", "28",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", looks / f"{name}.mp4"], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp / "shot.png", "-vf",
                        "scale=360:240:flags=area", "-q:v", "4", looks / f"{name}.jpg"], check=True)
    options = ROOT / "configurator/options.json"
    text = options.read_text()
    if f'\n      "{name}": {{"picture"' not in text:
        entry = (f'      "{name}": {{"picture": "looks/{name}.jpg", "clip": "looks/{name}.mp4", "kind": "{kind}", '
                 f'"tags": {json.dumps(tags)}, "words": "{words}", "measured": null,\n'
                 f'        "like": "{like}", "moves": {json.dumps(moves)},\n        "about": "{page}"}},\n')
        rows = [(m.group(1), m.start()) for m in re.finditer(r'^      "([a-z-]+)": \{"picture"', text, re.M)]
        at = next((start for other, start in rows if other > name), None)
        assert at is not None, "add by hand: it sorts last"
        options.write_text(text[:at] + entry + text[at:])


if __name__ == "__main__":
    main()
