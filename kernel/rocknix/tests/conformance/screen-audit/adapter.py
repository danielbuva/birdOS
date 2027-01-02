"""Build the current user-facing programs; adapt only executable, files, pad and panel.
No internal renderer, text-audit instrumentation, layout geometry or pixel crop.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

LANGUAGES = ("en", "de", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh")
SHAPES = ((720, 480, None), (640, 480, "rg35xxsp"), (720, 720, "rgcubexx"))
APPS = {
    "calculator": ("apps/calculator/calculator.c",),
    "clock": ("apps/clock/clock.c", "apps/clock/clock-data.c", "apps/clock/ring.c"),
    "notes": ("apps/notes/notes-main.c", "apps/notes/notes.c"),
    "guide": ("apps/guide/guide-main.c", "apps/guide/guide.c"),
    "playtime": ("apps/playtime/screen.c",),
    "battery": ("apps/battery/battery.c",),
    "shortcuts": ("apps/shortcuts/shortcuts.c",),
    "licenses": ("tools/system/bird-licenses.c",),
}


def compile_native(root, work, device, apps):
    kit = root / "apps/kit"
    cc = os.environ.get("CC", "cc")
    flags = [cc, "-std=gnu11", "-O1", "-I", str(kit), "-I", str(root / "tools/phone"),
             "-I", str(root / "launcher")]
    if device:
        flags.append('-DBIRD_CONTRACT_HEADER="' +
                     str(root / "devices" / device / "bird-device-contract.h") + '"')
    objects = []
    for name in ("bird-kit.c", "qrcodegen.c"):
        obj = work / (name + ".o")
        subprocess.run([*flags, "-c", str(kit / name), "-o", str(obj)], check=True, timeout=120)
        objects.append(str(obj))
    for app in apps:
        subprocess.run([*flags, "-o", str(work / app), *(str(root / p) for p in APPS[app]),
                        *objects, "-lm", "-ldl", "-pthread"], check=True, timeout=120)


def stable(app, size):
    previous = None
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if app.process.poll() is not None:
            raise AssertionError("app exited before an observation")
        current = app.pixels()
        if len(current) != size:
            raise AssertionError(f"panel size {len(current)} != {size}")
        if any(current) and previous == current:
            return current
        previous = current
        time.sleep(.035)
    raise AssertionError("no stable nonempty panel")


def observe(transport, binary, args, env, route_name, steps, output, shape, rows):
    """Each step is a public button and/or a whole screenshot, never a private state."""
    w, h = shape
    app = transport.App([str(binary), *map(str,args)], env=env, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
    opened = True
    seen = set()
    try:
        stable(app, w*h*4)
        for button, label in steps:
            if button == "wait":
                time.sleep(2.1)
            elif button:
                app.send(1, transport.KEYS[button], 1)
                time.sleep(.02)
                app.send(1, transport.KEYS[button], 0)
                # Wait for delivery, then for a whole stable framebuffer.
                time.sleep(.09)
            if label:
                frame = stable(app, w*h*4)
                identity = hashlib.sha256(frame).hexdigest()
                path = output / f"{route_name}--{label}.png"
                transport.png(path, frame)
                rows.append({"route": route_name, "state": label, "width": w, "height": h,
                             "language": env["KIT_LANGUAGE"], "sha256_xrgb": identity,
                             "same_picture_as_earlier_observation": identity in seen,
                             "file": path.name})
                seen.add(identity)
        # Shortcut capture opens the ordinary five-second binding prompt.
        # Let the visible timeout expire; do not assign a different button.
        if route_name == "shortcuts":
            time.sleep(5.3)
            stable(app, w*h*4)
        # Public Back only; some apps have one nested screen to leave before exit.
        for _ in range(3):
            if app.process.poll() is not None:
                break
            app.send(1, transport.KEYS["b"], 1)
            time.sleep(.02)
            app.send(1, transport.KEYS["b"], 0)
            try:
                app.process.wait(.25)
            except subprocess.TimeoutExpired:
                pass
        if app.process.poll() != 0:
            raise AssertionError("ordinary Back did not exit normally")
        app.end(0)
        opened = False
    finally:
        if opened:
            app.end(.1)


def prepare_app(root, home, name):
    """Ordinary synthetic state. Public data/command conventions copied from prior external tests."""
    fixtures = root / "kernel/rocknix/tests/conformance"
    env = {}
    if name == "calculator":
        return env, [("calculator", [], [(None,"home"),("down","key-selection"),("a","number")])]
    if name == "clock":
        shutil.copyfile(fixtures / "card-clock/older-calendar.tsv", home / "clock.tsv")
        env.update(CLOCK_WAKEALARM=str(home/"no-rtc"), CLOCK_SOUND_FILE=str(home/"no-audio"),
                   CLOCK_MOTOR=str(home/"no-motor"), CLOCK_KEYS=str(home/"no-keys"),
                   CLOCK_PACTL=str(home/"no-pactl"))
        return env, [
            ("clock", [], [(None,"current-time"),("x","just-time"),("up","returned")]),
            ("calendar", ["calendar"], [(None,"month"),("right","following-month")]),
            ("timer", ["timer"], [(None,"idle"),("up","draft-change")]),
            ("stopwatch",["stopwatch"],[(None,"stopped")]),
            ("alarm",["alarm"],[(None,"disabled-first"),*([("down",None)]*6),("down","disabled-last")]),
        ]
    if name == "notes":
        notes = home / "notes/GB"
        notes.mkdir(parents=True)
        (notes / "Conformance Lantern.txt").write_text("Find the blue lantern.\nCafé près du pont.\n")
        env.update(BIRD_NOTES=str(notes.parent), BIRD_LOCK=str(home/"unused-lock"), BIRD_PHONE="/bin/false")
        return env, [("notes", ["/storage/roms/GB/Conformance Lantern.gb"],
                      [(None,"list"),("down",None),("down","first-note-selected"),("a","read-note")])]
    if name == "guide":
        game = home/"roms/snes/Original Guide.sfc"
        game.parent.mkdir(parents=True)
        game.touch()  # Address placeholder only; never launched.
        shutil.copyfile(fixtures/"guide-text/original-guide.txt", game.with_suffix(".txt"))
        for leaf in ("media","share","state"):
            (home/leaf).mkdir()
        env.update(BIRD_MEDIA=str(home/"media"), BIRD_GUIDE_SHARE=str(home/"share"),
                   BIRD_GUIDE_STATE=str(home/"state/places"))
        return env, [("guide", [game], [(None,"reading"),("l1","alternate-size"),("r1",None),("right","following-page")])]
    if name == "playtime":
        for leaf in ("state","art","media"):
            (home/leaf).mkdir()
        shutil.copyfile(fixtures/"library-state/playtime-ordinary/play-log",home/"state/play-log")
        env.update(BIRD_PLAYTIME_STATE=str(home/"state"),BIRD_HOME=str(home),
                   BIRD_PLAYTIME_BOOT="ffffffff", BIRD_PLAYTIME_UPTIME="0",BIRD_PLAYTIME_EPOCH="1798761700",
                   BIRD_PLAYTIME_ART=str(home/"art"), BIRD_MEDIA=str(home/"media"))
        return env, [("playtime",["time"],[(None,"games"),("a","game-detail"),("b",None),
                   ("r1","systems"),("r1","history"),("a","one-day"),("x","same-day-systems"),
                   ("x",None),("b",None),("r1","year")])]
    if name == "battery":
        for leaf in ("battery-log","play-log","capacity","status"):
            shutil.copyfile(fixtures/"battery-view"/leaf,home/leaf)
        env.update(BIRD_BATTERY_SYS=str(home),BIRD_BATTERY_STATE=str(home),BIRD_BATTERY_EPOCH="1798770601")
        return env, [("battery",[],[(None,"now"),("r1","last-day"),("r1","thirstiest-games")])]
    if name == "shortcuts":
        state = home/"state"
        state.mkdir()
        shutil.copyfile(fixtures/"settings/shortcuts-maximum.txt",state/"shortcuts")
        env.update(BIRD_STATE=str(state))
        return env, [
            ("shortcuts",[],[(None,"list"),("down","selected-action"),("a","choices")]),
            ("shortcuts-browse",[],[("down",None)]*5 + [("down","hold-fast-forward"),
                ("wait","hold-after-wait")] + [("down",None)]*3 + [("down","previous-slot")])]
    if name == "licenses":
        notices = home/"notices"
        notices.mkdir()
        (notices/"Alpha.txt").write_text("".join(f"Original alpha chapter {n:02d}\n" for n in range(1,46)))
        (notices/"Beta.txt").write_text("A fictional beta notice.\n")
        return env, [("licenses",[notices],[(None,"list"),("a","first-notice"),("right","next-page")])]
    raise AssertionError(name)


def audit(root, work, output, selected):
    sys.path.insert(0, str(root / "apps/kit"))
    import try_app as transport
    languages_dir = work / "languages"
    subprocess.run([sys.executable, "-B", root/"generate-launcher-menu.py",
                    "--languages",languages_dir],check=True,timeout=120)
    rows = []
    for w,h,device in SHAPES:
        shape=f"{w}x{h}"
        build=work/shape
        build.mkdir()
        compile_native(root,build,device,selected)
        transport.W,transport.H=w,h

        def one(name, lang):
            home=build/f"{name}-{lang}"
            home.mkdir()
            target=output/shape/lang
            target.mkdir(parents=True,exist_ok=True)
            local=[]
            env={"HOME":str(home), "KIT_LANGUAGE":lang,"KIT_WORDS":str(languages_dir),
                 "KIT_LOOK":str(home/"look"),"KIT_LAYOUT":str(home/"layout"),
                 "KIT_LAYOUT_STYLE":str(home/"style"),"KIT_CONTROLS":str(home/"controls"),
                 "KIT_VOLUME":str(home/"volume"),"KIT_DIM_AFTER":"300000","TZ":"UTC"}
            extra,routes=prepare_app(root,home,name)
            for route,args,steps in routes:
                if route == "alarm":
                    shutil.copyfile(root/"kernel/rocknix/tests/conformance/card-clock/disabled-eight.tsv",home/"clock.tsv")
                observe(transport,build/name,args,{**env,**extra},route,steps,target,(w,h),local)
            if name == "clock":
                original = root/"kernel/rocknix/tests/conformance/card-clock/disabled-eight.tsv"
                assert (home/"clock.tsv").read_bytes() == original.read_bytes()
                assert not (home/"waiting").exists()
            if name == "shortcuts":
                original = root / "kernel/rocknix/tests/conformance/settings/shortcuts-maximum.txt"
                assert (home/"state/shortcuts").read_bytes() == original.read_bytes()
            return local

        pairs=[(name,lang) for name in selected for lang in LANGUAGES]
        with ThreadPoolExecutor(max_workers=4) as pool:
            pending={p:pool.submit(one,*p) for p in pairs}
            for p,future in pending.items():
                observed=future.result()
                rows.extend(observed)
                print(f"CAPTURE {shape} {p[1]} {p[0]}: {len(observed)} whole panels",flush=True)
    return rows
