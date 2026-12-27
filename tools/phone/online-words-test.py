#!/usr/bin/env python3
"""Native kit component test of the shared foreground Wi-Fi message only.

No phone program, network, connection, authentication or remote app runs.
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
PHONE, KIT = ROOT / "tools/phone", ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
from try_app import App  # noqa: E402

CC = shutil.which(os.environ["CC"]) if "CC" in os.environ else shutil.which("clang") or shutil.which("gcc")
GUIDE = "Set up Wi-Fi in Settings > Network > Wi-Fi"
GENERIC = "Couldn't connect to Wi-Fi. Is the handheld near the router?"
CASES = ((75, "Couldn't join Wi-Fi", GUIDE), (77, "", ""),
         (69, "This system has no Wi-Fi", ""),
         (78, "No Wi-Fi network is saved yet. Connect in Settings > Network > Wi-Fi.", ""),
         (0, GENERIC, ""), (1, GENERIC, ""), (127, GENERIC, ""))
HARNESS = r'''
#define _GNU_SOURCE
#include "bird-kit.h"
#include "bird-online.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv)
{
    assert(argc == 4 && kit_open(0));
    (void)online_start; /* compiled, never called */
    kit_page("Guide");
    kit_show();
    if (!strcmp(argv[1], "expected")) {
        if (*argv[3]) {
            char message[512];
            int n = snprintf(message, sizeof(message), "%s\n%s", kit_word(argv[2]), kit_word(argv[3]));
            assert(n >= 0 && (size_t)n < sizeof(message));
            kit_message("Guide", message);
        } else if (*argv[2])
            kit_message("Guide", argv[2]);
    } else
        online_trouble("Guide", atoi(argv[1]));
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
    }
    kit_close();
    return 0;
}
'''


def capture(executable, args, env, modal, picture=None):
    ui = App([str(executable), *args], env=env)
    try:
        end = time.monotonic() + 5
        previous = b""
        center = (240 * 720 + 360) * 4
        while time.monotonic() < end:
            pixels = ui.pixels()
            box = pixels[center:center + 4] != pixels[:4]
            if any(pixels) and pixels == previous and box == modal:
                break
            previous = pixels
            time.sleep(.08)
        else:
            raise AssertionError("timed out waiting for the native foreground screen")
        assert ui.process.poll() is None
        if picture:
            ui.shot(picture)
        return pixels
    finally:
        if ui.process.poll() is None:
            if modal:
                ui.press("a")
            ui.press("b")
        assert ui.end(5) == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", action="append")
    parser.add_argument("--pictures", type=Path)
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or not CC:
        print("SKIP: shared foreground message needs Linux and a C compiler")
        return 77
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    failed = total = 0
    with tempfile.TemporaryDirectory(prefix="bird-online-words-") as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", folder / "languages"],
                       check=True, timeout=60)
        source, executable = folder / "message.c", folder / "message"
        source.write_text(HARNESS)
        subprocess.run([CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{PHONE}", f"-I{KIT}",
                        f"-I{ROOT / 'launcher'}", source, KIT / "bird-kit.c", KIT / "qrcodegen.c", "-o", executable],
                       check=True, timeout=180)
        languages = args.language or ["en", *sorted(p.stem for p in (folder / "languages").glob("*.birdlang"))]
        for language in languages:
            env = {"KIT_LANGUAGE": language, "KIT_WORDS": str(folder / "languages")}
            for code, message, guide in CASES:
                total += 1
                name = f"{language}-{code}"
                try:
                    expected = capture(executable, ["expected", message, guide], env, bool(message))
                    actual = capture(executable, [str(code), "", ""], env, bool(message),
                                     args.pictures / f"{name}.png" if args.pictures else None)
                    assert actual == expected, f"{name}: wrong foreground message"
                    print(f"ok: {name}", flush=True)
                except AssertionError as error:
                    failed += 1
                    print(f"FAIL: {error}", flush=True)
    print(f"{total - failed} passed, {failed} failed")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
