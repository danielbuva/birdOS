#!/usr/bin/env python3
"""External BF3 synthetic detached in-game menu, view and cancel only."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile

LANGUAGES = ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh")
SHAPES = ((720, 480, None), (640, 480, "rg35xxsp"), (720, 720, "rgcubexx"))
GAME = "GB/Current Garden.gb"
RECENTS = ("Cloud Island", "Paper Meadow", "Moon Garden")


def module(name, source):
    spec = importlib.util.spec_from_file_location(name, source)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def wrapper(path, executable, additions):
    # This is a process/environment adapter, not a linked private-function test.
    assignments = " ".join(shlex.quote(f"{k}={v}") for k, v in additions.items())
    path.write_text("#!/bin/sh\nexec env " + assignments + " "
                    + shlex.quote(str(executable)) + ' "$@"\n')
    path.chmod(0o700)
    return path


def build(menu, root, work, compiler, device):
    if device:
        # Inject the same public device build contract as other screen-size apps.
        contract = root / "devices" / device / "bird-device-contract.h"
        command = f'-DBIRD_CONTRACT_HEADER="{contract}"'
        cc = work / "compile-device"
        cc.write_text("#!/bin/sh\nexec " + shlex.quote(compiler) + " "
                      + shlex.quote(command) + ' "$@"\n')
        cc.chmod(0o700)
    else:
        cc = compiler
    return menu.build(root, work, cc)


def run(root, output, shapes, languages):
    family = root / "kernel/rocknix/tests/conformance/in-game-menu"
    menu = module("detached_menu_transport", family / "adapter.py")
    transport = module("detached_panel_png", root / "apps/kit/try_app.py")
    compiler = shutil.which("cc")
    rows = []
    with tempfile.TemporaryDirectory(prefix="bird-ingame-audit-") as name:
        work = Path(name)
        words = work / "languages"
        subprocess.run([sys.executable, "-B", root/"generate-launcher-menu.py",
                        "--languages", words], cwd=root, check=True, timeout=120)
        for w, h, device in shapes:
            shape = f"{w}x{h}"
            build_dir = work / shape
            build_dir.mkdir()
            binary = build(menu, root, build_dir, compiler, device)
            menu.W = transport.W = w
            menu.H = transport.H = h
            for lang in languages:
                path = output / "ingame" / shape / lang
                path.mkdir(parents=True, exist_ok=True)
                launcher = wrapper(build_dir / ("menu-" + lang), binary,
                                   {"KIT_WORDS": words, "KIT_LANGUAGE": lang,
                                    "KIT_W": w, "KIT_H": h})
                seen = set()

                def save(label, pixels):
                    if len(pixels) != w * h * 4 or not any(pixels):
                        raise AssertionError("unexpected panel")
                    digest = hashlib.sha256(pixels).hexdigest()
                    target = path / f"{label}.png"
                    transport.png(target, pixels)
                    rows.append({"family": "ingame", "geometry": shape,
                                 "language": lang, "route": label,
                                 "sha256_xrgb": digest,
                                 "same_picture_as_earlier_observation": digest in seen,
                                 "file": str(target.relative_to(output))})
                    seen.add(digest)
                    return digest

                with menu.Menu(launcher, build_dir/f"{lang}-ordinary", GAME) as app:
                    app.picture_is_ready()
                    first_menu = app.settled_picture()
                    initial = save("00-menu-resume", first_menu)
                    app.press("Down")
                    selected = save("01-menu-settings-highlight", app.settled_picture())
                    if selected == initial:
                        raise AssertionError("settings highlight did not visibly change")
                    app.press("Up")
                    returned = app.settled_picture()
                    save("02-menu-return-highlight", returned)
                    # Observational comparison only, no golden or clipping assertion.
                    rows[-1]["different_rgb_pixels_from_fresh_menu"] = sum(
                        first_menu[i:i+3] != returned[i:i+3]
                        for i in range(0, len(returned), 4))
                    app.press("B")
                    app.finish()

                # Quick second Menu press opens the earlier-game cards.
                # Only view and cancel; A/launch is never sent.
                with menu.Menu(launcher, build_dir/f"{lang}-switcher",
                               GAME, recents=RECENTS) as app:
                    app.picture_is_ready()
                    app.press("Menu (quick second tap)")
                    app.picture_is_ready()
                    first = save("03-switcher-open", app.settled_picture())
                    app.press("Right")
                    second = save("04-switcher-next", app.settled_picture())
                    if first == second:
                        raise AssertionError("switcher card did not visibly change")
                    app.press("B")
                    app.finish()
                print(f"CAPTURE ingame {shape} {lang}: 5 panels", flush=True)
    (output / "ingame.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(f"PASS {len(rows)} actual detached menu/switcher panels; no launch requests")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tree", type=Path, default=Path(__file__).resolve().parents[5])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shape", choices=("720x480", "640x480", "720x720"))
    p.add_argument("--language", choices=LANGUAGES)
    args = p.parse_args()
    if sys.platform != "linux" or not shutil.which("cc") or not hasattr(os, "memfd_create"):
        print("SKIP: Linux detached synthetic panel and C compiler required")
        return 77
    if any(Path(x).exists() for x in ("/storage", "/run/bird", "/dev/fb0")):
        print("SKIP: detached cloud environment required")
        return 77
    try:
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        a.close()
        b.close()
    except OSError:
        print("SKIP: synthetic local socket unavailable")
        return 77
    args.out.mkdir(parents=True, exist_ok=False)
    shapes = [s for s in SHAPES if not args.shape or args.shape == f"{s[0]}x{s[1]}"]
    return run(args.tree.resolve(), args.out.resolve(), shapes,
               (args.language,) if args.language else LANGUAGES)


if __name__ == "__main__":
    raise SystemExit(main())
