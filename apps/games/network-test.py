#!/usr/bin/env python3
"""Free Games foreground Wi-Fi messages on the actual native simulated panel.

Synthetic catalog, local bird-phone and curl stand-ins; no game files, remote
requests or network connection are needed.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
APP, KIT = ROOT / "apps/games", ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
from try_app import App  # noqa: E402

CC = shutil.which(os.environ["CC"]) if "CC" in os.environ else shutil.which("clang") or shutil.which("gcc")
GUIDE = "Set up Wi-Fi in Settings > Network > Wi-Fi"
CASES = (("75", "Couldn't join Wi-Fi", GUIDE), ("77", "Wi-Fi is off", GUIDE),
         ("78", GUIDE, ""), ("69", "This card has no Wi-Fi", ""),
         ("127", "Couldn't join Wi-Fi", ""), ("ready", "The download didn't work", ""))
WITNESS = r'''
#include "bird-kit.h"
#include <assert.h>
int main(int argc, char **argv)
{
    assert(argc == 3 && kit_open(0));
    kit_page("Game Boy");
    assert(kit_text_width(argv[1], 2) <= 620);
    if (*argv[2]) {
        assert(kit_text_width(argv[2], 2) <= 620);
        kit_text(50, 386, 2, KIT_QUIET, argv[1]);
        kit_text(50, 408, 2, KIT_QUIET, argv[2]);
    } else
        kit_status(argv[1]);
    kit_show();
    while (kit_wait_press(-1).type != KIT_QUIT) {}
    kit_close();
    return 0;
}
'''


def wait_for(check, what, limit=5):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if check():
            return
        time.sleep(.02)
    raise AssertionError(f"timed out waiting for {what}")


def build(folder):
    tools = folder / "tools"
    tools.mkdir()
    phone, curl = tools / "bird-phone", tools / "curl"
    phone.write_text('''#!/bin/sh
printf '%s\\n' "$TEST_WIFI" >> "$TEST_PHONE_CALLS"
if [ "$TEST_WIFI" = ready ]; then
    printf '%s\\n' 'ready 127.0.0.1 locked'
    cat >/dev/null
else
    exit "$TEST_WIFI"
fi
''')
    curl.write_text('''#!/bin/sh
printf '%s\\n' failed >> "$TEST_CURL_CALLS"
exit 22
''')
    for tool in (phone, curl):
        tool.chmod(0o755)
    catalog = folder / "catalog.tsv"
    # Eight rows also put a visible game just above the status area.
    catalog.write_text("".join(f"GB\tTest{i}.gb\t5\t{'0'*64}\tMIT\tTest {i}\tsomeone\thttps://local.invalid/{i}\t-\n"
                               for i in range(8)))
    with (folder / "games-catalog.h").open("w") as header:
        subprocess.run([sys.executable, "-B", APP / "pack.py", catalog], stdout=header, check=True, timeout=30)
    flags = [CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
             f"-I{folder}", f"-I{KIT}", f"-I{ROOT / 'launcher'}"]
    common = [KIT / "bird-kit.c", KIT / "qrcodegen.c"]
    app, witness = folder / "games", folder / "witness"
    subprocess.run(flags + [APP / "games.c", *common, "-o", app], check=True, timeout=180)
    source = folder / "witness.c"
    source.write_text(WITNESS)
    subprocess.run(flags + [source, *common, "-o", witness], check=True, timeout=180)
    return app, witness, tools


def region(pixels):
    return pixels[18 * 720 * 4:64 * 720 * 4] + pixels[384 * 720 * 4:430 * 720 * 4]


def expected(witness, env, message, guide):
    ui = App([str(witness), message, guide], env=env)
    try:
        wait_for(lambda: any(ui.pixels()), "reference screen")
        time.sleep(.08)
        assert ui.process.poll() is None
        return region(ui.pixels())
    finally:
        ui.process.terminate()
        assert ui.end(5) == 0


def exercise(folder, app, witness, tools, language, status, message, guide, kind, pictures):
    folder.mkdir()
    roms = folder / "roms"
    roms.mkdir()
    phone, curl = folder / "phone-calls", folder / "curl-calls"
    env = {"BIRD_ROMS": str(roms), "BIRD_CHANGED": str(folder / "changed"),
           "BIRD_GAMES_ONLINE": "", "TEST_WIFI": status, "TEST_PHONE_CALLS": str(phone),
           "TEST_CURL_CALLS": str(curl), "PATH": f"{tools}:{os.environ['PATH']}",
           "KIT_LANGUAGE": language, "KIT_WORDS": str(folder.parent / "languages")}
    # The real program's bypass depends on getenv, not whether the value is empty.
    # Remove any inherited override before launching the app.
    old_override = os.environ.pop("BIRD_GAMES_ONLINE", None)
    del env["BIRD_GAMES_ONLINE"]
    try:
        target = expected(witness, env, message, guide)
        credit = expected(witness, env, "someone, MIT", "")
        ui = App([str(app)], env=env)
        try:
            wait_for(lambda: any(ui.pixels()), "catalog screen")
            ui.press("a")
            wait_for(lambda: region(ui.pixels()) == credit, "actual game shelf")
            initial = ui.pixels()
            if kind == "all":
                ui.press("x")
                ui.press("a")
            else:
                ui.press("a")
            wait_for(phone.exists, "Wi-Fi result")
            if status == "ready":
                wait_for(curl.exists, "local failed response")
            try:
                wait_for(lambda: region(ui.pixels()) == target, "foreground error", 2)
            except AssertionError:
                pass
            if pictures:
                ui.shot(pictures / f"{language}-{kind}-{status}.png")
            assert region(ui.pixels()) == target, f"{language} / {kind} / {status}: wrong error"
            actual = ui.pixels()
            assert actual[:384 * 720 * 4] == initial[:384 * 720 * 4], "game rows changed on error"
            assert actual[430 * 720 * 4:] == initial[430 * 720 * 4:], "button hints changed on error"
            assert len(phone.read_text().splitlines()) == 1
            assert curl.exists() == (status == "ready")
            if curl.exists():
                assert len(curl.read_text().splitlines()) == 1
            assert not any(p.is_file() for p in roms.rglob("*")) and not (folder / "changed").exists()
            # Normal movement must erase the extra guidance without a full redraw.
            with ui.panel.open("r+b") as panel:
                panel.write(b"mark")
            ui.press("down")
            wait_for(lambda: region(ui.pixels()) == credit, "credit after navigation")
            assert ui.pixels()[:4] == b"mark"
            ui.press("up")
            wait_for(lambda: ui.pixels() == b"mark" + initial[4:], "exact original shelf after navigation")
        finally:
            if ui.process.poll() is None:
                ui.press("b")
                ui.press("b")
            assert ui.end(5) == 0
    finally:
        if old_override is not None:
            os.environ["BIRD_GAMES_ONLINE"] = old_override


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", action="append")
    parser.add_argument("--pictures", type=Path)
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or not CC:
        print("SKIP: Free Games screen requires Linux and a C compiler")
        return 77
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    failed = total = 0
    with tempfile.TemporaryDirectory(prefix="bird-games-network-") as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", folder / "languages"],
                       check=True, timeout=60)
        app, witness, tools = build(folder)
        languages = args.language or ["en", *sorted(p.stem for p in (folder / "languages").glob("*.birdlang"))]
        for language in languages:
            for kind in ("single", "all"):
                for status, message, guide in CASES:
                    total += 1
                    name = f"{language}-{kind}-{status}"
                    try:
                        exercise(folder / name, app, witness, tools, language, status, message, guide, kind, args.pictures)
                        print(f"ok: {name}", flush=True)
                    except AssertionError as error:
                        failed += 1
                        print(f"FAIL: {error}", flush=True)
    print(f"{total - failed} passed, {failed} failed")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
