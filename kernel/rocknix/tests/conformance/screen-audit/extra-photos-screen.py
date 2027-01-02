#!/usr/bin/env python3
"""BF3: external ordinary Photos and Screen Colors fit screenshot captures."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

LANGS = ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh")
GEOMETRIES = ((720, 480, None), (640, 480, "rg35xxsp"), (720, 720, "rgcubexx"))
COLORS = ((221, 47, 17), (31, 185, 93), (37, 71, 211))


def make_png(path, color):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data)))
    # Original generated flat-color images, not copied assets.
    w, h = 160, 120
    path.write_bytes(b"\x89PNG\r\n\x1a\n"
                     + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress((b"\0" + bytes(color) * w) * h))
                     + chunk(b"IEND", b""))


def photo_libs(root, work, sources):
    # Reuse the existing independently pinned ordinary native build adapter.
    # Its exact source revision validation precedes any library build.
    adapter_path = root / "kernel/rocknix/tests/conformance/photos-navigation/adapter.py"
    spec = importlib.util.spec_from_file_location("bf_photos_build", adapter_path)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    work.mkdir()
    adapter.build(root, work, sources)
    return work / "lib"


def build(root, work, device, family, sources=None, prefix=None):
    kit = root / "apps/kit"
    exe = work / family
    flags = ["cc", "-std=gnu11", "-O2", "-I", str(kit)]
    if device:
        flags.append('-DBIRD_CONTRACT_HEADER="' + str(root / "devices" / device /
                     "bird-device-contract.h") + '"')
    if family == "photos":
        app = root / "apps/photos"
        args = ["-I", prefix / "include", "-I", sources / "stb",
                *(app / (name + ".c") for name in ("photos", "decode", "scale"))]
        libs = [*(prefix / "lib" / name for name in (
            "libjpeg.a", "libpng16.a", "libz.a", "libwebp.a", "libsharpyuv.a")),
                "-lm", "-lpthread"]
    else:
        args = [root / "apps/screen/screen.c"]
        libs = ["-lm", "-ldl"]
    subprocess.run([*flags, *args, kit / "bird-kit.c", kit / "qrcodegen.c",
                    *libs, "-o", exe], check=True, timeout=120)
    return exe


def stable(app, w, h, previous=None, predicate=None):
    deadline = time.monotonic() + 10
    last, since = None, None
    while time.monotonic() < deadline:
        if app.process.poll() is not None:
            raise AssertionError(f"app exited: {app.process.returncode}")
        raw = app.pixels()
        if len(raw) != w*h*4:
            raise AssertionError("unexpected actual panel size")
        if raw != last:
            since = time.monotonic()
        if (any(raw) and raw != previous and raw == last
                and time.monotonic() - since >= .06
                and (predicate is None or predicate(raw))):
            return raw
        last = raw
        time.sleep(.035)
    raise AssertionError("expected changed/stable panel not observed")


def press(app, transport, key):
    app.send(1, transport.KEYS[key], 1)
    time.sleep(.02)
    app.send(1, transport.KEYS[key], 0)


def fraction(raw, rgb):
    b, g, r = rgb[::-1]
    return sum(1 for x, y, z in zip(raw[0::4], raw[1::4], raw[2::4])
               if abs(x-b) <= 2 and abs(y-g) <= 2 and abs(z-r) <= 2) / (len(raw)//4)


def one(root, transport, exe, family, work, words, out, lang, w, h):
    home = work / (family + "-" + lang)
    home.mkdir()
    env = {"HOME": str(home), "TZ": "UTC", "LC_ALL": "C",
           "KIT_LANGUAGE": lang, "KIT_WORDS": str(words),
           "KIT_LAYOUT": str(home/"layout"), "KIT_LAYOUT_STYLE": str(home/"layout-style"),
           "KIT_LOOK": str(home/"look"), "KIT_CONTROLS": str(home/"controls"),
           "KIT_VOLUME": str(home/"volume"), "KIT_DIM_AFTER": "300000",
           "KIT_W": str(w), "KIT_H": str(h)}
    if family == "photos":
        media, roms = home / "MEDIA", home / "ROMS"
        album = media / "Photos" / "Aurora"
        album.mkdir(parents=True)
        (media / "Photos" / "Beacon").mkdir()
        (roms / "screenshots").mkdir(parents=True)
        for i, color in enumerate(COLORS):
            make_png(album / f"{i+1:02d}-original-color.png", color)
        make_png(media / "Photos" / "Beacon" / "01-sky.png", (82, 99, 145))
        card_files = list(media.rglob("*.png"))
        env.update(BIRD_MEDIA=str(media), BIRD_ROMS=str(roms), BIRD_APP=str(home),
                   BIRD_START_PICTURE=str(home/"start.rgb"))
        tracked = {p: p.read_bytes() for p in card_files}
    else:
        # Explicit disposable ordinary regular file; no physical display
        # route. All input below is navigation only, no setting changes.
        regs = home / "fictional-screen"
        regs.write_bytes(bytes(4096))
        assert regs.is_file() and not regs.is_symlink()
        settings = home / "screen"
        settings.write_text("night=0\nwhen=0\nstyle=0\nvision=0\ndim=0\n")
        env["BIRD_SCREEN_REGS"] = str(regs)
        tracked = {settings: settings.read_bytes(), regs: regs.read_bytes()}

    rows = []
    app = transport.App([exe], env=env, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
    try:
        frame = stable(app, w, h)

        def save(label):
            path = out / family / f"{w}x{h}" / lang / (label + ".png")
            path.parent.mkdir(parents=True, exist_ok=True)
            transport.png(path, frame)
            rows.append({"family": family, "geometry": f"{w}x{h}", "language": lang,
                         "route": label, "file": str(path.relative_to(out)),
                         "sha256_xrgb": hashlib.sha256(frame).hexdigest()})

        def change(key, label, predicate=None):
            nonlocal frame
            press(app, transport, key)
            frame = stable(app, w, h, previous=frame, predicate=predicate)
            save(label)

        if family == "screen":
            save("00-night-light")
            for i, label in enumerate(("night-hours", "colors", "color-blind", "extra-dim"), 1):
                change("down", f"{i:02d}-{label}")
        else:
            save("00-album-list")
            press(app, transport, "a")
            frame = stable(app, w, h, previous=frame)
            # Thumbnail workers need not finish on the initial grid paint;
            # this is a whole-panel text-fit capture, not a decoder gate.
            time.sleep(.5)
            frame = stable(app, w, h)
            save("01-album-grid")
            change("right", "02-next-thumb")
            change("left", "03-first-thumb")
            change("a", "04-photo-initial", lambda raw: fraction(raw, COLORS[0]) > .45)
            # Initial info disappears automatically. Wait for that transition,
            # then explicitly show and hide the same information overlay.
            frame = stable(app, w, h, previous=frame, predicate=lambda raw: fraction(raw, COLORS[0]) > .45)
            save("05-photo-plain")
            change("x", "06-photo-info", lambda raw: fraction(raw, COLORS[0]) > .45)
            change("x", "07-photo-info-hidden", lambda raw: fraction(raw, COLORS[0]) > .45)
            change("right", "08-next-photo", lambda raw: fraction(raw, COLORS[1]) > .45)
            change("b", "09-grid-back")
            change("b", "10-list-back")

        press(app, transport, "b")
        if app.process.wait(timeout=5) != 0:
            raise AssertionError("ordinary Back did not exit")
    finally:
        app.end(0)

    if any(p.read_bytes() != content for p, content in tracked.items()):
        raise AssertionError("original fictional input bytes changed")
    if family == "photos" and (home/"start.rgb").exists():
        raise AssertionError("unexpected start-picture output")
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tree", type=Path, default=Path(__file__).resolve().parents[5])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--family", choices=("photos", "screen", "both"), default="both")
    p.add_argument("--lang", choices=LANGS)
    p.add_argument("--geometry", choices=("720x480", "640x480", "720x720"))
    a = p.parse_args()
    root, out = a.tree.resolve(), a.out.resolve()
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        p.error("--out must name a new output directory")
    if sys.platform != "linux" or not shutil.which("cc"):
        print("SKIP Linux host/compiler required")
        return 77
    selected = ["photos", "screen"] if a.family == "both" else [a.family]
    sources = os.environ.get("BIRD_PHOTOS_SOURCES")
    skipped = []
    if "photos" in selected and (not sources or not shutil.which("cmake")):
        selected.remove("photos")
        skipped.append("Photos requires exact pinned local BIRD_PHOTOS_SOURCES and CMake")
    if not selected:
        print("SKIP " + "; ".join(skipped))
        return 77
    sys.path.insert(0, str(root / "apps/kit"))
    import try_app as transport
    rows = []
    with tempfile.TemporaryDirectory(prefix="bf-extra-photo-screen-") as tmp:
        work = Path(tmp)
        words = work / "languages"
        subprocess.run([sys.executable, "-B", str(root/"generate-launcher-menu.py"),
                        "--languages", str(words)], cwd=root, check=True, timeout=90)
        sourcepath = Path(sources).resolve() if sources else None
        prefix = photo_libs(root, work/"pinned-decoders", sourcepath) if "photos" in selected else None
        for w, h, device in GEOMETRIES:
            shape = f"{w}x{h}"
            if a.geometry and shape != a.geometry:
                continue
            part = work / shape
            part.mkdir()
            transport.W, transport.H = w,h
            for family in selected:
                exe = build(root, part, device, family, sourcepath, prefix)
                for lang in ((a.lang,) if a.lang else LANGS):
                    observed = one(root, transport, exe, family, part, words, out, lang, w, h)
                    print(f"CAPTURE {shape} {lang} {family}: {len(observed)} whole panels", flush=True)
                    rows.extend(observed)
    (out/"photos-screen.json").write_text(json.dumps({"frames":rows,"skipped":skipped},
                                                     indent=2)+"\n")
    print(f"Captured {len(rows)} frames; skipped: {skipped}")
    return 77 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
