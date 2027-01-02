#!/usr/bin/env python3
"""Capture actual view-only Files and Picture ordinary routes at three sizes."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

LANGUAGES = ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh")
GEOMETRIES = ((720, 480, None), (640, 480, "rg35xxsp"), (720, 720, "rgcubexx"))


def build(tree, work, card, device, family):
    kit = tree / "apps/kit"
    exe = work / family
    options = [] if not device else [
        '-DBIRD_CONTRACT_HEADER="' + str(tree / "devices" / device / "bird-device-contract.h") + '"']
    if family == "files":
        options += ['-DFILES_ROOT="' + str(card) + '"', "-I", tree / "tools/phone"]
    else:
        options += ["-DKIT_PICTURE_LIST"]
    subprocess.run(["cc", "-std=gnu17", "-O2", *options, "-I", kit,
                    tree / "apps" / family / (family + ".c"), kit / "bird-kit.c",
                    kit / "qrcodegen.c", "-lm", "-ldl", "-o", exe], check=True, timeout=120)
    return exe


def capture(tree, out):
    sys.path.insert(0, str(tree / "apps/kit"))
    import try_app
    rows = []
    with tempfile.TemporaryDirectory(prefix="bird-files-picture-audit-") as name:
        work = Path(name)
        words = work / "languages"
        subprocess.run([sys.executable, "-B", str(tree / "generate-launcher-menu.py"),
                        "--languages", str(words)], cwd=tree, check=True, timeout=90)
        for w, h, device in GEOMETRIES:
            for family in ("files", "picture"):
                part = work / f"{family}-{w}x{h}"
                part.mkdir()
                card = part / "card"
                card.mkdir()
                for rel in ("ROMS/Alpha", "ROMS/Beta", "ROMS/Empty", "MEDIA", "Saves", "Downloads",
                            "roms/GB", "roms/SNES"):
                    (card / rel).mkdir(parents=True)
                for rel in ("ROMS/Alpha/Aurora.txt", "ROMS/Beta/Beacon.txt", "roms/GB/Fictional.gb",
                            "roms/SNES/Another.sfc"):
                    (card / rel).write_text("Original fictional marker; never launched.\n")
                (card / "system.cfg").write_text("gb.ratio=core\ngb.integerscale=0\ngb.smooth=0\n"
                                                 "snes.ratio=core\nsnes.integerscale=0\nsnes.smooth=0\n")
                (card / "usual.cfg").write_bytes((card / "system.cfg").read_bytes())
                (card / "picture-look").write_bytes(b"")
                exe = build(tree, part, card, device, family)
                before = {str(p.relative_to(card)): p.read_bytes() for p in card.rglob("*") if p.is_file()}
                try_app.W, try_app.H = w, h
                for lang in LANGUAGES:
                    home = part / lang
                    home.mkdir()
                    env = {"HOME": str(home), "TZ": "UTC", "LC_ALL": "C",
                           "KIT_W": str(w), "KIT_H": str(h), "KIT_LANGUAGE": lang, "KIT_WORDS": str(words),
                           "KIT_LAYOUT": str(home / "layout"), "KIT_LAYOUT_STYLE": str(home / "style"),
                           "KIT_LOOK": str(home / "look"), "KIT_VOLUME": str(home / "volume"),
                           "KIT_CONTROLS": str(home / "controls"), "KIT_DIM_AFTER": "300000",
                           "BIRD_ROMS": str(card / "roms"), "BIRD_CONFIG": str(card / "system.cfg"),
                           "BIRD_CONFIG_USUAL": str(card / "usual.cfg"), "BIRD_LOOK": str(card / "picture-look")}
                    app = try_app.App([exe], env=env)
                    def frame(previous=None):
                        end = time.monotonic() + 5
                        last = None
                        since = None
                        while time.monotonic() < end:
                            if app.process.poll() is not None:
                                raise RuntimeError(f"{family} exited early {app.process.returncode}")
                            pixels = app.pixels()
                            if len(pixels) != w*h*4:
                                raise RuntimeError("unexpected panel geometry")
                            if any(pixels) and pixels != previous:
                                if pixels != last:
                                    since = time.monotonic()
                                elif since is not None and time.monotonic()-since >= .05:
                                    return pixels
                            last = pixels
                            time.sleep(.025)
                        raise RuntimeError(f"{family} {w}x{h} {lang} frame did not settle/change")
                    def save(label, pixels):
                        where = out / family / f"{w}x{h}" / lang / (label+".png")
                        where.parent.mkdir(parents=True, exist_ok=True)
                        try_app.png(where, pixels)
                        rows.append({"family":family,"geometry":f"{w}x{h}","language":lang,
                                     "route":label,"file":str(where.relative_to(out))})
                    try:
                        pixels = frame()
                        save("00-home", pixels)
                        # All navigation, never choose a write/move/remove option.
                        routes = (("a","01-roms"),("a","02-alpha"),("a","03-options"),
                                  ("b","04-alpha-back"),("b","05-roms-back"),("b","06-root-back")) if family == "files" else (
                                  ("a","01-all-systems"),("down","02-next-option"),("down","03-third-option"),
                                  ("b","04-scope-back"),("down","05-next-scope"),("a","06-scoped-options"),
                                  ("b","07-scope-back"))
                        for button,label in routes:
                            # Controller presses, read-only pages (no value selections).
                            app.send(1,try_app.KEYS[button],1)
                            app.send(1,try_app.KEYS[button],0)
                            pixels = frame(pixels)
                            save(label,pixels)
                        app.send(1,try_app.KEYS["b"],1)
                        app.send(1,try_app.KEYS["b"],0)
                        if app.process.wait(timeout=5) != 0:
                            raise RuntimeError("app did not exit normally")
                    finally:
                        app.end(0)
                after = {str(p.relative_to(card)): p.read_bytes() for p in card.rglob("*") if p.is_file()}
                assert before == after, "view-only original files changed"
    assert len(rows) == len(LANGUAGES) * len(GEOMETRIES) * (7 + 8) == 450
    (out / "files-picture.json").write_text(json.dumps(rows, indent=2)+"\n")
    print(f"PASS captured {len(rows)} actual Files/Picture frames; all original card files unchanged.")
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tree", type=Path, default=Path(__file__).resolve().parents[5])
    p.add_argument("--out", type=Path, required=True)
    a=p.parse_args()
    if sys.platform!="linux" or not shutil.which("cc"):
        print("SKIP: Linux native compiler needed"); return 77
    a.out.mkdir(parents=True, exist_ok=False)
    capture(a.tree.resolve(), a.out.resolve())
    return 0

if __name__=="__main__":
    sys.exit(main())
