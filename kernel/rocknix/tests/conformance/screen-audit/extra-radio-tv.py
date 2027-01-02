#!/usr/bin/env python3
"""Actual Radio/TV external screen audit; fictional offline Favorites only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

LANGUAGES = ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh")
SHAPES = ((720, 480, None), (640, 480, "rg35xxsp"), (720, 720, "rgcubexx"))

# Prior original BA media examples, a single-channel M3U per favorite.
# These .invalid strings are never opened as streams.
FAVORITES = {
    "one.m3u": "#EXTM3U\n#EXTINF:-1,Café 鳥\nhttps://station.invalid/one\n",
    "two.m3u": "#EXTM3U\n#EXTINF:-1,Étoile\nhttps://station.invalid/two\n",
}


def build(repo, work, device):
    kit = repo / "apps/kit"
    radio, tv = repo/"apps/radio", repo/"apps/tv"
    tools = work/"offline-tools"
    tools.mkdir()
    phone = tools/"bird-phone"
    # External offline helper returns the documented no-Wi-Fi result. It
    # performs no network action and records only the public command name.
    phone.write_text('#!/bin/sh\nprintf "%s\\n" "$1" > "$AUDIT_OFFLINE_CALL"\nexit 69\n')
    phone.chmod(0o755)
    common = [os.environ.get("CC", "cc"), "-std=gnu11", "-O2",
              "-I", str(kit), "-I", str(repo/"launcher"), "-I", str(radio),
              "-I", str(tv), "-I", str(repo/"tools/phone"),
              f'-DBIRD_WIFI_OFF_MARK="{tools}/absent-wifi-off"',
              f'-DBIRD_NETWORK_SCRIPT="{tools}/absent-network-script"',
              f'-DBIRD_PHONE="{phone}"']
    if device:
        common += [f'-DBIRD_CONTRACT_HEADER="{repo}/devices/{device}/bird-device-contract.h"']
    objects = []
    for source in (kit/"bird-kit.c", kit/"qrcodegen.c", radio/"radio-data.c",
                   radio/"radio-player.c"):
        out = work/(source.stem+".o")
        subprocess.run([*common, "-c", str(source), "-o", str(out)],
                       check=True, timeout=120)
        objects.append(str(out))
    for name, files in (("radio", (radio/"app.c",)),
                        ("tv", (tv/"app.c", tv/"list.c", tv/"guide.c"))):
        subprocess.run([*common, *map(str,files), *objects, "-lm",
                        "-o", str(work/name)], check=True, timeout=120)


def snapshot(folder):
    return {str(p.relative_to(folder)): (p.stat().st_mode, p.stat().st_mtime_ns,
            p.read_bytes() if p.is_file() else None)
            for p in (folder, *sorted(folder.rglob("*")))}


def stable(app, size, not_before=None, marker=None):
    """Read only the external panel; repeated equal nonblank frames."""
    deadline = time.monotonic()+7
    last, same = None, 0
    while time.monotonic() < deadline:
        assert app.process.poll() is None, "app exited before expected picture"
        current = app.pixels()
        assert len(current) == size
        same = same + 1 if current == last else 0
        last = current
        if (any(current) and same >= 3 and current != not_before and
                (marker is None or marker.exists())):
            return current
        time.sleep(.045)
    raise AssertionError("expected changed stable nonblank picture not observed")


def observe(transport, work, target, state, languages, lang, shape, appname, filled):
    width, height, _ = shape
    mode = "filled" if filled else "empty"
    case = state/f"{appname}-{mode}"
    home = case/"home"
    home.mkdir(parents=True)
    run = case/"run"
    run.mkdir()
    media = case/"media"
    folder = media / ("LISTEN/Radio" if appname == "radio" else "WATCH/TV")
    folder.mkdir(parents=True)
    if filled:
        for name, content in FAVORITES.items():
            (folder/name).write_text(content, encoding="utf-8")
    before = snapshot(media)
    before_home = snapshot(home)
    tools = work/"offline-tools"
    offline_call = case/"offline-call"
    env = { "HOME": str(home), "BIRD_HOME": str(home), "BIRD_MEDIA": str(media),
            "BIRD_FILES": str(home), "BIRD_RADIO_RUN": str(run), "BIRD_TV_RUN": str(run),
            "BIRD_RADIO_CURL": str(tools/"absent-curl"), "BIRD_TV_CURL": str(tools/"absent-curl"),
            "BIRD_RADIO_MPV": str(tools/"absent-player"), "BIRD_TV_MPV": str(tools/"absent-player"),
            "BIRD_RADIO_KEEPER": str(tools/"absent-keeper"),
            "BIRD_RADIO_SETTING": str(home/"keep-playing"), "BIRD_RADIO_LID_SETTING": str(home/"lid-sound"),
            "AUDIT_OFFLINE_CALL": str(offline_call), "PATH": str(tools),
            "KIT_LANGUAGE": lang, "KIT_WORDS": str(languages),
            "KIT_LAYOUT": str(home/"layout"), "KIT_LAYOUT_STYLE": str(home/"layout-style"),
            "KIT_LOOK": str(home/"look"), "KIT_CONTROLS": str(home/"controls"),
            "KIT_VOLUME": str(home/"volume"), "KIT_DIM_AFTER": "300000", "TZ": "UTC" }
    app = transport.App([str(work/appname)], env=env,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rows = []
    size = width*height*4
    prior = None

    def capture(button, label):
        nonlocal prior
        if button is not None:
            app.press(button, held=.015, settle=.12)
        picture = stable(app, size, not_before=prior, marker=offline_call)
        name = f"{appname}-{mode}--{label}.png"
        transport.png(target/name, picture)
        rows.append({"route": f"{appname}-{mode}", "state": label,
                     "width": width, "height": height, "language": lang,
                     "file": name, "sha256_xrgb": hashlib.sha256(picture).hexdigest()})
        prior = picture

    try:
        capture(None, "home")
        capture("a", "favorites-first" if filled else "favorites-empty")
        if filled:
            capture("down", "favorites-second")
        capture("b", "back-home")
        assert rows[0]["sha256_xrgb"] == rows[-1]["sha256_xrgb"], f"{appname} Back did not restore home"
        app.press("b", held=.015, settle=.12)
        assert app.process.wait(timeout=5) == 0
        assert app.end(0) == 0
    finally:
        if app.process.poll() is None:
            app.end(.1)
    assert offline_call.read_text() == "online\n"
    assert snapshot(media) == before
    assert snapshot(home) == before_home
    assert not list(run.iterdir())
    return rows



def visible_report(output):
    """Optional external, observational comparison; not a universal fit oracle.

    Coordinates select the currently visible instruction/name regions of
    the recorded screenshots, not production layout constants. If the UI
    changes, review the screenshot and select the corresponding region.
    """
    try:
        from PIL import Image, ImageChops
    except ImportError:
        print("No Pillow: screenshot observations need visual review.")
        return
    panels = list(output.glob("*/*/*.png"))
    edges = []
    for panel in panels:
        with Image.open(panel) as source:
            im = source.convert("RGB")
        mask = ImageChops.difference(im, Image.new("RGB", im.size, im.getpixel((0,0))))
        bb = mask.getbbox()
        if not bb or min(bb[0], bb[1], im.width-bb[2], im.height-bb[3]) < 3:
            edges.append(str(panel.relative_to(output)))
    print(f"OBSERVED border scan: {len(edges)}/{len(panels)} panels have nonbackground within 3px or are blank")
    for panel in edges:
        print("REVIEW border: " + panel)
    for route, region in (("tv-empty--home", (0,297,None,341)),
                          ("tv-filled--home", (0,297,None,341)),
                          ("tv-empty--favorites-empty", (0,210,None,250)),
                          ("radio-filled--favorites-first", (60,85,230,117)),
                          ("tv-filled--favorites-first", (60,85,230,117))):
        equal, count = 0, 0
        for shape in SHAPES:
            width,height,_ = shape
            target = output/f"{width}x{height}"
            english = target/"en"/(route+".png")
            if not english.exists():
                continue
            with Image.open(english) as template:
                coords = tuple(template.width if x is None else x for x in region)
                reference = template.crop(coords).tobytes()
            for lang in LANGUAGES:
                file = target/lang/(route+".png")
                if not file.exists():
                    continue
                with Image.open(file) as image:
                    equal += image.crop(coords).tobytes() == reference
                    count += 1
        if count:
            print(f"OBSERVED {route}: {equal}/{count} crop pixels equal to same-size English")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="new local scratch output")
    parser.add_argument("--jobs", type=int, default=4, choices=range(1,9))
    parser.add_argument("--language", choices=LANGUAGES, help="optional single-language ordinary control")
    parser.add_argument("--shape", choices=("720x480", "640x480", "720x720"))
    args = parser.parse_args()
    repo = args.repo.resolve()
    output = args.output.resolve()
    output.mkdir()
    sys.path.insert(0, str(repo/"apps/kit"))
    import try_app as transport
    rows = []
    with tempfile.TemporaryDirectory(prefix="bird-radio-tv-audit-") as tmp:
        root = Path(tmp)
        languages = root/"languages"
        subprocess.run([sys.executable, "-B", str(repo/"generate-launcher-menu.py"),
                        "--languages", str(languages)], cwd=repo, check=True, timeout=120)
        for shape in SHAPES:
            width,height,device = shape
            form = f"{width}x{height}"
            if args.shape and args.shape != form:
                continue
            target = output/form
            target.mkdir()
            work = root/form
            work.mkdir()
            build(repo, work, device)
            transport.W,transport.H = width,height

            def job(lang):
                local = target/lang
                local.mkdir()
                state = work/lang
                state.mkdir()
                found = []
                for appname in ("radio","tv"):
                    for filled in (False,True):
                        found.extend(observe(transport, work, local, state,
                                             languages,lang,shape,appname,filled))
                print(f"CAPTURE {form} {lang}: {len(found)} real offline Radio/TV pictures", flush=True)
                return found

            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                for found in pool.map(job, (args.language,) if args.language else LANGUAGES):
                    rows.extend(found)
    (output/"manifest.json").write_text(json.dumps(rows,indent=2)+"\n")
    print(f"PASS {len(rows)} panel observations; source and home unchanged; no playback/network.")
    visible_report(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
