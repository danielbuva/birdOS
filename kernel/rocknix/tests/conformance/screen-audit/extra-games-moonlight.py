#!/usr/bin/env python3
"""BF3 external ordinary Free Games and offline Moonlight screen captures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

LANG = ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh")
SHAPES = ((720, 480, None), (640, 480, "rg35xxsp"), (720, 720, "rgcubexx"))
MARKER = b"Fictional on-card marker, not a game.\n"
SYSTEMS = (
    ("GB", (("Aurora.gb", "AURORA", "Original A"), ("Beacon.gb", "BEACON", "Original B"))),
    ("GBC", (("Cedar.gbc", "CEDAR", "Original C"), ("Drift.gbc", "DRIFT", "Original D"),
             ("Fable.gbc", "FABLE", "Original F"))),
    ("CHIP8", (("Grove.ch8", "GROVE", "Original G"),)),
)


def build(repo, work, device):
    cc = os.environ.get("CC", "cc")
    kit = repo / "apps/kit"
    common = [cc, "-std=gnu11", "-O2", "-I", str(work), "-I", str(kit),
              "-I", str(repo / "launcher")]
    if device:
        common.append(f'-DBIRD_CONTRACT_HEADER="{repo}/devices/{device}/bird-device-contract.h"')
    objects = []
    for source in ("bird-kit.c", "qrcodegen.c"):
        obj = work / (source + ".o")
        subprocess.run([*common, "-c", str(kit/source), "-o", str(obj)],
                       check=True, timeout=120)
        objects.append(str(obj))
    catalog = work / "original-catalog.tsv"
    catalog.write_text("".join("\t".join((system, title, str(len(MARKER)),
        hashlib.sha256(MARKER).hexdigest(), "CC0-1.0", name, author,
        "https://example.invalid/fictional", "-")) + "\n"
        for system, games in SYSTEMS for title, name, author in games))
    with (work / "games-catalog.h").open("w") as header:
        subprocess.run([sys.executable, "-B", str(repo/"apps/games/pack.py"), str(catalog)],
                       stdout=header, check=True, timeout=30)
    subprocess.run([*common, str(repo/"apps/games/games.c"), *objects,
                    "-o", str(work/"games")], check=True, timeout=120)
    subprocess.run([*common,
                    f'-DBIRD_WIFI_OFF_MARK="{work}/no-wifi-marker"',
                    f'-DBIRD_NETWORK_SCRIPT="{work}/no-network-script"',
                    str(repo/"apps/moonlight/app.c"), str(repo/"apps/moonlight/pc.c"),
                    *objects, "-lm", "-ldl", "-o", str(work/"moonlight")],
                   check=True, timeout=120)
    tools = work/"mock-tools"
    tools.mkdir()
    helper = tools/"bird-phone"
    helper.write_text('#!/bin/sh\nprintf "%s\\n" "$1" > "$MOONLIGHT_HELPER_CALL"\nexit 69\n')
    helper.chmod(0o755)
    (work/"empty-path").mkdir()


def stable(app, size, different=None):
    deadline = time.monotonic() + 5
    last = None
    while time.monotonic() < deadline:
        assert app.process.poll() is None, "unexpected process exit before observation"
        data = app.pixels()
        assert len(data) == size, (len(data), size)
        if any(data) and data == last and data != different:
            return data
        last = data
        time.sleep(.035)
    raise AssertionError("no stable expected nonempty panel")


def observe(transport, binary, env, shape, route, steps, target):
    width, height, _ = shape
    app = transport.App([str(binary)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rows = []
    try:
        prior = stable(app, width * height * 4)
        for button, label in steps:
            if button:
                app.press(button, held=.015, settle=.08)
                prior = stable(app, width * height * 4)
            if label:
                file = target / f"{route}--{label}.png"
                transport.png(file, prior)
                rows.append({"route": route, "state": label, "width": width, "height": height,
                             "language": env["KIT_LANGUAGE"], "file": file.name,
                             "sha256_xrgb": hashlib.sha256(prior).hexdigest()})
        # Expected route ends at root; ordinary Back closes program.
        app.press("b", settle=.1)
        assert app.process.wait(timeout=5) == 0
        assert app.end(0) == 0
    finally:
        if app.process.poll() is None:
            app.end(.1)
    return rows


def common_env(home, languages, lang):
    return {"HOME": str(home), "KIT_LANGUAGE": lang, "KIT_WORDS": str(languages),
            "KIT_CONTROLS": str(home/"controls"), "KIT_LAYOUT": str(home/"layout"),
            "KIT_LAYOUT_STYLE": str(home/"layout-style"), "KIT_LOOK": str(home/"look"),
            "KIT_VOLUME": str(home/"volume"), "KIT_DIM_AFTER": "300000", "TZ": "UTC"}


def games(transport, build_dir, home, target, shape, languages, lang):
    card = home/"roms"
    for system, _ in SYSTEMS:
        (card/system).mkdir(parents=True)
    (card/"GBC/Drift.gbc").write_bytes(MARKER)
    def snapshot():
        return {str(p.relative_to(card)): (p.stat().st_mtime_ns, p.stat().st_mode,
                p.read_bytes() if p.is_file() else None) for p in (card, *sorted(card.rglob("*")))}
    before = snapshot()
    env = {**common_env(home, languages, lang), "PATH": str(build_dir/"empty-path"),
           "BIRD_ROMS": str(card), "BIRD_CHANGED": str(home/"notifier")}
    steps = [(None,"GB-system"),("a","GB-Aurora"),("down","GB-Beacon"),("b",None),
             ("down","GBC-system"),("a","GBC-Cedar"),("down","GBC-Drift"),
             ("down","GBC-Fable"),("b",None),("down","CHIP8-system"),("a","CHIP8-Grove"),
             ("b",None)]
    rows = observe(transport, build_dir/"games", env, shape, "free-games", steps, target)
    assert len({r["sha256_xrgb"] for r in rows}) == 9, "selected game or system did not change"
    assert snapshot() == before and not (home/"notifier").exists()
    return rows


def moonlight(transport, build_dir, home, target, shape, languages, lang):
    # Read three ordinary option configurations. No button writes settings.
    rows = []
    for variant, settings in enumerate(("0 0 0\n", "1 1 1\n", "2 2 0\n")):
        case = home/f"variant-{variant}"
        (case/"pcs").mkdir(parents=True)
        (case/"keys").mkdir()
        key = case/"keys/uniqueid.dat"
        key.write_text("0000000000000000")  # Fictional existing marker never used for a connection.
        cfg = case/"settings"
        cfg.write_text(settings)
        call = case/"mock-helper-call"
        env = {**common_env(case, languages, lang), "BIRD_HOME": str(case),
               "BIRD_APP": str(case), "BIRD_MOONLIGHT_CLIENT": str(case/"no-client"),
               "MOONLIGHT_HELPER_CALL": str(call), "PATH": str(build_dir/"mock-tools")}
        steps = [(None,"top"),("down","picture"),("down","buttons"),("down","delay"),
                 ("down","help-row"),("a","help"),("b",None)] if variant == 0 else [
                 (None,"top"),("down","picture"),("down","buttons"),("down","delay")]
        found = observe(transport, build_dir/"moonlight", env, shape,
                        f"moonlight-v{variant}", steps, target)
        assert len({r["sha256_xrgb"] for r in found}) == len(found), "selection did not change"
        rows.extend(found)
        assert call.read_text() == "online\n" and cfg.read_text() == settings
        assert key.read_text() == "0000000000000000" and not list((case/"pcs").iterdir())
        assert list((case/"keys").iterdir()) == [key]
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="new folder for local screenshots and JSON; never committed")
    parser.add_argument("--jobs", type=int, default=4, choices=range(1,9))
    args = parser.parse_args()
    repo = args.repo.resolve()
    output = args.output.resolve()
    output.mkdir()
    sys.path.insert(0, str(repo/"apps/kit"))
    import try_app as transport
    all_rows = []
    with tempfile.TemporaryDirectory(prefix="bird-bf3-extra-") as tmp:
        root = Path(tmp)
        languages = root/"languages"
        subprocess.run([sys.executable,"-B",str(repo/"generate-launcher-menu.py"),"--languages",
                        str(languages)],cwd=repo,check=True,timeout=120)
        for shape in SHAPES:
            width,height,device = shape
            target = output/f"{width}x{height}"
            target.mkdir()
            build_dir = root/target.name
            build_dir.mkdir()
            build(repo, build_dir, device)
            transport.W,transport.H = width,height
            def job(lang):
                local = target/lang
                local.mkdir()
                home = build_dir/lang
                (home/"games").mkdir(parents=True)
                (home/"moonlight").mkdir()
                rows = games(transport, build_dir, home/"games", local,shape,languages,lang)
                rows.extend(moonlight(transport,build_dir,home/"moonlight",local,shape,languages,lang))
                print(f"CAPTURE {target.name} {lang} Free Games and Moonlight: {len(rows)} panels",flush=True)
                return rows
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                for rows in pool.map(job, LANG):
                    all_rows.extend(rows)
    (output/"manifest.json").write_text(json.dumps(all_rows,indent=2)+"\n")
    print(f"PASS {len(all_rows)} real panel observations; fictional card/settings inputs unchanged.")


if __name__ == "__main__":
    main()
