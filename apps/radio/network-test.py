#!/usr/bin/env python3
"""Drive Radio's directory errors on the native simulated panel.

Only local stand-ins are used: bird-phone reports its existing status and
curl reports a failed response. No station, directory, or Wi-Fi is contacted.
"""
import argparse
from functools import partial
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App, beside  # noqa: E402

APP = ROOT / "apps/radio"
KIT = ROOT / "apps/kit"
CC = shutil.which(os.environ["CC"]) if "CC" in os.environ else shutil.which("clang") or shutil.which("gcc")
GUIDE = "Set up Wi-Fi in Settings > Network > Wi-Fi"
SERVER = "Couldn't load. Press A to try again"
CASES = (
    ("75", "Couldn't join Wi-Fi", "Couldn't join Wi-Fi", GUIDE),
    ("77", "Wi-Fi is off", "Wi-Fi is off", GUIDE),
    ("78", GUIDE, GUIDE, ""),
    ("69", "This system has no Wi-Fi", "This system has no Wi-Fi", ""),
    ("ready", "", SERVER, ""),
)
WITNESS = r'''
#include "bird-kit.h"
#include <assert.h>
#include <string.h>
int main(int argc, char **argv)
{
    assert(argc == 4);
    assert(kit_open(0));
    kit_page("RADIO / COUNTRY");
    if (*argv[3]) {
        assert(kit_text_width(argv[2], 2) <= KIT_W);
        assert(kit_text_width(argv[3], 2) <= KIT_W);
        kit_text_center(208, 2, KIT_QUIET, argv[2]);
        kit_text_center(234, 2, KIT_QUIET, argv[3]);
    } else {
        assert(kit_text_width(argv[2], 2) <= KIT_W);
        kit_text_center(220, 2, KIT_QUIET, argv[2]);
    }
    kit_status(argv[1]);
    kit_show();
    while (kit_wait_press(-1).type != KIT_QUIT) {}
    kit_close();
    return 0;
}
'''


def region(pixels, top, bottom):
    return pixels[top * 720 * 4:bottom * 720 * 4]


def wait_for(test, what, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return
        time.sleep(.02)
    raise AssertionError(f"timed out waiting for {what}")


def build(folder):
    flags = [CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
             f"-I{APP}", f"-I{KIT}", f"-I{ROOT / 'launcher'}"]
    common = [KIT / "bird-kit.c", KIT / "qrcodegen.c"]
    app = folder / "radio"
    subprocess.run(flags + [APP / "app.c", APP / "radio-data.c", APP / "radio-player.c",
                            *common, "-o", app], check=True, timeout=180)
    source = folder / "witness.c"
    source.write_text(WITNESS)
    witness = folder / "witness"
    subprocess.run(flags + [source, *common, "-o", witness], check=True, timeout=180)
    return app, witness


def local_tools(folder):
    tools = folder / "tools"
    tools.mkdir()
    (tools / "bird-phone").write_text("""#!/bin/sh
if [ "$TEST_WIFI" = ready ] || [ "$TEST_WIFI" = lost ]; then
    printf '%s\\n' 'ready 10.0.0.2 locked'
    if [ "$TEST_WIFI" = lost ]; then
        for i in $(seq 1000); do
            [ ! -e "$TEST_LOST" ] || break
            sleep .02
        done
        [ -e "$TEST_LOST" ] || exit 75
        # Separate writes also exercise a fragmented notification line.
        printf '%s' lo
        sleep .05
        printf '%s\\n' st
        for i in $(seq 1000); do
            [ ! -e "$TEST_REJOIN" ] || break
            sleep .02
        done
        [ -e "$TEST_REJOIN" ] || exit 75
        printf '%s\\n' 'ready 10.0.0.2 locked'
    fi
    cat >/dev/null
else
    exit "$TEST_WIFI"
fi
""")
    (tools / "curl").write_text("""#!/bin/sh
printf '%s\\n' failed >>"$TEST_CURL_CALLS"
exit 22
""")
    # Exercise a working local player independently from Wi-Fi. A failed
    # launch has its own status line and a separate retry test.
    (tools / "mpv").write_text(f"""#!{sys.executable}
import socket, sys
path, = [a.split("=", 1)[1] for a in sys.argv if a.startswith("--input-ipc-server=")]
with socket.socket(socket.AF_UNIX) as listener:
    listener.bind(path)
    listener.listen()
    connection, _ = listener.accept()
    with connection:
        while connection.recv(4096):
            pass
""")
    for tool in tools.iterdir():
        tool.chmod(0o755)
    return tools


def environment(folder, tools, language, status):
    folder.mkdir()
    for name in ("home", "media", "run"):
        (folder / name).mkdir()
    calls = folder / "curl-calls"
    env = {"PATH": f"{tools}:{os.environ['PATH']}",
           "BIRD_HOME": str(folder / "home"), "BIRD_MEDIA": str(folder / "media"),
           "BIRD_RADIO_RUN": str(folder / "run"), "BIRD_RADIO_CURL": str(tools / "curl"),
           "BIRD_RADIO_MPV": str(tools / "mpv"), "BIRD_RADIO_KEEPER": "/nonexistent",
           "BIRD_RADIO_LID_SETTING": str(folder / "lid"),
           "TEST_WIFI": status, "TEST_CURL_CALLS": str(calls),
           "TEST_LOST": str(folder / "lost"), "TEST_REJOIN": str(folder / "rejoin"),
           "KIT_LANGUAGE": language, "KIT_WORDS": str(folder.parent / "languages")}
    return env, calls


def reference(witness, env, footer, message, guide):
    expected = App([str(witness), footer, message, guide], env=env)
    try:
        wait_for(lambda: any(region(expected.pixels(), 400, 432)), "reference screen")
        expected.settle(2)             # All of it, not only the footer's first pixels.
        target = expected.pixels()
        assert expected.process.poll() is None
        return target
    finally:
        expected.process.terminate()
        assert expected.end(5) == 0


def exercise(folder, app, witness, tools, language, status, footer, message, guide, pictures):
    env, calls = environment(folder, tools, language, status)
    target = reference(witness, env, footer, message, guide)
    ui = App([str(app)], env=env)
    try:
        footer_pixels = region(target, 400, 432)
        wait_for(lambda: any(region(ui.pixels(), 18, 65))
                 and region(ui.pixels(), 400, 432) == footer_pixels, "Wi-Fi result")
        ui.press("down")
        ui.press("a")                  # Country reads from the directory.
        wait_for(lambda: calls.exists() and len(calls.read_text().splitlines()) >= 2,
                 "local failed directory replies")
        # Keep the old picture even when the regression fails.
        try:
            wait_for(lambda: region(ui.pixels(), 190, 275) == region(target, 190, 275),
                     "directory error", 2)
        except AssertionError:
            pass
        actual = ui.pixels()
        if pictures:
            ui.shot(pictures / f"{language}-{status}.png")
        assert region(actual, 190, 275) == region(target, 190, 275), (
            f"{language} / {status}: wrong directory error or Wi-Fi guidance")
        assert region(actual, 400, 432) == footer_pixels, f"{language} / {status}: status changed"
    finally:
        if ui.process.poll() is None:
            ui.press("b")
            ui.press("b")
        assert ui.end(5) == 0


def exercise_loss(folder, app, witness, tools, language, pictures):
    env, calls = environment(folder, tools, language, "lost")
    ready = reference(witness, env, "", SERVER, "")
    lost = reference(witness, env, "NO WI-FI", "NO WI-FI", GUIDE)
    ui = App([str(app)], env=env)

    def matches(target):
        actual = ui.pixels()
        return (region(actual, 190, 275) == region(target, 190, 275)
                and region(actual, 400, 432) == region(target, 400, 432))

    def capture(name):
        if pictures:
            ui.shot(pictures / f"{language}-loss-{name}.png")

    try:
        wait_for(lambda: any(region(ui.pixels(), 18, 65))
                 and region(ui.pixels(), 400, 432) == region(ready, 400, 432), "initial Wi-Fi ready")
        ui.press("down")
        ui.press("a")
        wait_for(lambda: calls.exists() and len(calls.read_text().splitlines()) >= 2,
                 "local failed directory replies")
        wait_for(lambda: matches(ready), "server failure with Wi-Fi ready")
        first = ui.pixels()
        capture("before")
        (folder / "lost").touch()
        try:
            wait_for(lambda: matches(lost), "lost Wi-Fi guidance")
        finally:
            capture("lost")
        (folder / "rejoin").touch()
        wait_for(lambda: len(calls.read_text().splitlines()) >= 4, "existing retry after Wi-Fi ready")
        wait_for(lambda: matches(ready), "server failure after Wi-Fi ready")
        assert ui.pixels() == first, f"{language}: server failure frame changed after rejoin"
        capture("rejoined")
    finally:
        (folder / "lost").touch()
        (folder / "rejoin").touch()
        if ui.process.poll() is None:
            ui.press("b")
            ui.press("b")
        assert ui.end(5) == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pictures", type=Path)
    parser.add_argument("--language", choices=("en", "es", "pt", "fr", "de", "it", "ru", "zh", "ja", "ko"),
                        action="append")
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or not CC:
        print("SKIP: the Radio screen needs Linux and a C compiler")
        return 77
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bird-radio-network-") as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py",
                        "--languages", folder / "languages"], check=True, timeout=60)
        app, witness = build(folder)
        tools = local_tools(folder)
        languages = args.language or ["en", *sorted(p.stem for p in (folder / "languages").glob("*.birdlang"))]
        cases = {}
        for language in languages:
            for status, footer, message, guide in CASES:
                cases[f"{language} / {status}"] = partial(exercise, folder / f"{language}-{status}", app, witness, tools,
                                                          language, status, footer, message, guide, args.pictures)
            cases[f"{language} / lost and rejoined"] = partial(exercise_loss, folder / f"{language}-loss", app, witness,
                                                               tools, language, args.pictures)
        return bool(beside(cases))


if __name__ == "__main__":
    sys.exit(main())
