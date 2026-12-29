#!/usr/bin/env python3
"""The video's themes on the video's card, playable in one file in a browser, which records
what the person playing does.

usage: play.py ART OUT.html [THEME ...]    ART is the folder art.py filled

Every theme is the real menu program built for a page (tools/look-web). Choosing a theme
row asks the handheld's question and goes on in that theme, on the same card. R starts and
finishes a take: take.json, what was pressed and when, which film.py --take turns into the video. Needs clang, wasm-ld and Pillow."""
import base64
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "tools/look-web"), str(ROOT / "tools/look"),
                str(ROOT / "kernel/rocknix/provision")]
import build  # noqa: E402  tools/look-web
import card  # noqa: E402
import film  # noqa: E402
import handheld  # noqa: E402
from PIL import Image  # noqa: E402


def coded(data):
    return base64.b64encode(data).decode()


def main():
    art, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    themes = sys.argv[3:] or film.THEMES

    def whole_card(at):
        card.make(at / "storage", art, themes)
        battery = at / "sys/class/power_supply/battery"
        battery.mkdir(parents=True)
        (battery / "capacity").write_text("64\n")
        (battery / "status").write_text("Discharging\n")
        (at / "run/bird").mkdir(parents=True)
        (at / "run/bird/application-contract-ready").touch()

    # The card is packed once; a theme's program carries only what its package adds.
    def make_card(at, look=None):
        at.mkdir(parents=True, exist_ok=True)
        if not look:
            whole_card(at)
        elif look == "pigeonholes":  # tools/look-web/build.py compiles with this header when it is there
            card.pigeonholes_art("--header", at.parent / "look-art.h", "--card", at.parent / "art.bird")

    build.make_card = make_card
    looks = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        work = tmp / "work"
        work.mkdir()
        build.copy_sources(work)  # leaves the card in work/card
        for theme in themes:
            build.build(theme, work, tmp)
            question = handheld.frame((f"USE {theme.upper()}?", "", "A  USE IT", "B  CANCEL"))
            png = io.BytesIO()
            Image.frombuffer("RGB", (720, 480), question, "raw", "BGRX", 0, 1).save(png, "PNG")
            looks[theme] = {"wasm": coded((tmp / f"{theme}.wasm").read_bytes()), "question": coded(png.getvalue())}
            print(theme, flush=True)
        data = {"card": coded(build.pack(work / "card")), "themes": list(themes), "looks": looks}
    # What runs the menu, without load(): it fetches its files, and a page opened from a disk can't.
    program = (ROOT / "tools/look-web/look.mjs").read_text().split("\n/* options:")[0].replace("export ", "")
    page = (HERE / "play.html").read_text()
    page = page.replace("/*LOOK*/", program).replace("/*DATA*/", json.dumps(data))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    print(f"{out}: {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
