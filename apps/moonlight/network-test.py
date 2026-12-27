#!/usr/bin/env python3
"""Moonlight's native foreground messages without any network discovery.

The existing finder is replaced at link time with a local no-host result.
No address is probed, no host is contacted, and the client is never started.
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
APP, KIT = ROOT / "apps/moonlight", ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
from try_app import App  # noqa: E402

CC = shutil.which(os.environ["CC"]) if "CC" in os.environ else shutil.which("clang") or shutil.which("gcc")
GUIDE = "Set up Wi-Fi in Settings > Network > Wi-Fi"
CASES = ("75", "77", "78", "69", "ready")
WITNESS = r'''
#include "bird-kit.h"
#include <assert.h>
#include <string.h>
int main(int argc, char **argv)
{
    assert(argc == 4 && kit_open(0));
    kit_page(!strcmp(argv[1], "home") ? "MOONLIGHT" : !strcmp(argv[1], "pc") ? "Test PC" : "Test game");
    if (!strcmp(argv[1], "play")) {
        assert(kit_text_width(argv[2], 2) <= KIT_W);
        kit_text_center(220, 2, KIT_TEXT, argv[2]);
        if (*argv[3]) {
            assert(kit_text_width(argv[3], 2) <= KIT_W);
            kit_text_center(246, 2, KIT_TEXT, argv[3]);
        }
    } else if (*argv[3]) {
        assert(kit_text_width(argv[2], 2) <= 620);
        kit_text(50, 366, 2, KIT_QUIET, argv[2]);
        assert(kit_text_wrap(50, 388, 620, 2, KIT_QUIET, argv[3]) <= 432);
    } else {
        assert(kit_text_width(argv[2], 2) <= 620);
        kit_status(argv[2]);
    }
    kit_show();
    while (kit_wait_press(-1).type != KIT_QUIT) {}
    kit_close();
    return 0;
}
'''
FINDER = r'''
#include "pc.h"
#include <assert.h>
#include <unistd.h>
void __wrap_pc_find(int out, const struct pc *known, int count, bool everywhere)
{
    (void)known; (void)count; (void)everywhere;
    assert(write(out, "none\n", 5) == 5);
    close(out);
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
    phone = tools / "bird-phone"
    phone.write_text('''#!/bin/sh
if [ "$TEST_WIFI" = retry ] && [ ! -e "$TEST_CALLS" ]; then
    printf '%s\\n' 75 > "$TEST_CALLS"
    exit 75
fi
printf '%s\\n' "$TEST_WIFI" >> "$TEST_CALLS"
if [ "$TEST_WIFI" = ready ] || [ "$TEST_WIFI" = retry ]; then
    printf '%s\\n' 'ready 127.0.0.1 locked'
    cat >/dev/null
else
    exit "$TEST_WIFI"
fi
''')
    phone.chmod(0o755)
    finder, draw = folder / "finder.c", folder / "witness.c"
    finder.write_text(FINDER)
    draw.write_text(WITNESS)
    flags = [CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
             f"-I{APP}", f"-I{KIT}", f"-I{ROOT / 'launcher'}"]
    common = [KIT / "bird-kit.c", KIT / "qrcodegen.c"]
    app, witness = folder / "moonlight", folder / "witness"
    subprocess.run(flags + [APP / "app.c", APP / "pc.c", finder, *common, "-Wl,--wrap=pc_find", "-o", app],
                   check=True, timeout=180)
    subprocess.run(flags + [draw, *common, "-o", witness], check=True, timeout=180)
    return app, witness, tools


def region(pixels, kind):
    top, bottom = (214, 270) if kind == "play" else (360, 434)
    return pixels[18 * 720 * 4:64 * 720 * 4] + pixels[top * 720 * 4:bottom * 720 * 4]


def expected(witness, env, kind, message, guide):
    ui = App([str(witness), kind, message, guide], env=env)
    try:
        wait_for(lambda: any(ui.pixels()), "reference screen")
        time.sleep(.08)
        assert ui.process.poll() is None
        return region(ui.pixels(), kind)
    finally:
        ui.process.terminate()
        assert ui.end(5) == 0


def message(kind, status):
    if status in ("75", "retry"):
        return ("Couldn't join Wi-Fi" if kind == "pc" else "Couldn't join Wi-Fi. X tries again", GUIDE)
    if status == "77":
        return "Wi-Fi is off", GUIDE
    if status == "78":
        return GUIDE, ""
    if status == "69":
        return "This system has no Wi-Fi", ""
    return ("No PC found. Is Sunshine running on it?" if kind == "home" else "Looking for the PC..."), ""


def exercise(folder, app, witness, tools, language, status, kind, pictures):
    folder.mkdir()
    home = folder / "home"
    (home / "pcs").mkdir(parents=True)
    if kind != "home":
        # A cached title on a disposable PC profile, no wake address and no host.
        (home / "pcs" / "D1-22").write_text("pc\t127.0.0.1\t\t47989\tTest PC\nlast\tTest game\napp\t1\tTest game\n")
    calls = folder / "calls"
    env = {"BIRD_HOME": str(home), "BIRD_MOONLIGHT_CLIENT": "/bin/false", "TEST_WIFI": status,
           "TEST_CALLS": str(calls), "PATH": f"{tools}:{os.environ['PATH']}",
           "KIT_LANGUAGE": language, "KIT_WORDS": str(folder.parent / "languages")}
    target = expected(witness, env, kind, *message(kind, status))
    start = expected(witness, env, "pc", *message("pc", status)) if kind == "play" else target
    ui = App([str(app)], env=env)
    try:
        wait_for(lambda: calls.exists() and any(ui.pixels()), "mocked Wi-Fi result")
        if kind == "play":
            try:
                wait_for(lambda: region(ui.pixels(), "pc") == start, "cached title screen", 2)
            except AssertionError:
                pass  # The old wording should not prevent the next real button press.
            ui.press("a")
        try:
            wait_for(lambda: region(ui.pixels(), kind) == target, "network message", 2)
        except AssertionError:
            pass
        if pictures:
            ui.shot(pictures / f"{language}-{kind}-{status}.png")
        assert region(ui.pixels(), kind) == target, f"{language} / {kind} / {status}: wrong network message"
        if status == "retry":
            ready = expected(witness, env, kind, *message(kind, "ready"))
            ui.press("x")
            wait_for(lambda: len(calls.read_text().splitlines()) == 2, "existing retry")
            wait_for(lambda: region(ui.pixels(), kind) == ready, "connected no-host message after retry")
            if pictures:
                ui.shot(pictures / f"{language}-{kind}-retried.png")
        assert len(calls.read_text().splitlines()) == (2 if status == "retry" else 1)
    finally:
        if ui.process.poll() is None:
            if kind == "play":
                ui.press("b")
            if kind != "home":
                ui.press("b")
            ui.press("b")
        assert ui.end(5) == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", action="append")
    parser.add_argument("--pictures", type=Path)
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or not CC:
        print("SKIP: Moonlight screen requires Linux and a C compiler")
        return 77
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    failed = total = 0
    with tempfile.TemporaryDirectory(prefix="bird-moonlight-network-") as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", folder / "languages"],
                       check=True, timeout=60)
        app, witness, tools = build(folder)
        languages = args.language or ["en", *sorted(p.stem for p in (folder / "languages").glob("*.birdlang"))]
        for language in languages:
            for kind in ("home", "pc", "play"):
                for status in (*CASES, "retry") if kind != "pc" else CASES:
                    total += 1
                    name = f"{language}-{kind}-{status}"
                    try:
                        exercise(folder / name, app, witness, tools, language, status, kind, args.pictures)
                        print(f"ok: {name}", flush=True)
                    except AssertionError as error:
                        failed += 1
                        print(f"FAIL: {error}", flush=True)
    print(f"{total - failed} passed, {failed} failed")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
