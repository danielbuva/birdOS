#!/usr/bin/env python3
"""Native kit message box for Browser's reported Wi-Fi result.

This is the exact foreground wording helper and renderer, not a WPE engine or
starter integration test. It uses no network, site or browser process.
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
APP, KIT = ROOT / "apps/browser", ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
from try_app import App  # noqa: E402

CC = shutil.which(os.environ["CC"]) if "CC" in os.environ else shutil.which("clang") or shutil.which("gcc")
GUIDE = "Set up Wi-Fi in Settings > Network > Wi-Fi"
GENERIC = "Wi-Fi stopped working. Exit the browser and open it again."
CASES = ((75, "Couldn't join Wi-Fi", GUIDE), (77, "Wi-Fi is off", GUIDE),
         (69, "This card has no Wi-Fi part. Add it in Settings > Applications.", ""),
         (78, "No Wi-Fi network is saved yet. Connect in Settings > Network > Wi-Fi.", ""),
         (0, GENERIC, ""), (1, GENERIC, ""), (127, GENERIC, ""))
HARNESS = r'''
#include "bird-kit.h"
#include "network-words.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv)
{
    assert(argc == 4 && kit_open(0));
    kit_page("BROWSER");
    char message[512];
    const char *text;
    if (!strcmp(argv[1], "expected")) {
        if (*argv[3]) {
            int n = snprintf(message, sizeof(message), "%s\n%s", kit_word(argv[2]), kit_word(argv[3]));
            assert(n >= 0 && (size_t)n < sizeof(message));
            text = message;
        } else
            text = argv[2];
    } else
        text = browser_net_words(atoi(argv[1]), message, sizeof(message));
    kit_message("NO WI-FI", text);
    kit_close();
    return 0;
}
'''


def capture(executable, args, env, picture=None):
    ui = App([str(executable), *args], env=env)
    try:
        # The message box must be drawn and stable before comparing it.
        end = time.monotonic() + 5
        previous = b""
        while time.monotonic() < end:
            pixels = ui.pixels()
            if any(pixels) and pixels == previous:
                break
            previous = pixels
            time.sleep(.08)
        else:
            raise AssertionError("timed out waiting for the native message box")
        assert ui.process.poll() is None
        if picture:
            ui.shot(picture)
        return pixels
    finally:
        if ui.process.poll() is None:
            ui.press("a")
        assert ui.end(5) == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", action="append")
    parser.add_argument("--pictures", type=Path)
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or not CC:
        print("SKIP: Browser message box needs Linux and a C compiler")
        return 77
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    failures = total = 0
    with tempfile.TemporaryDirectory(prefix="bird-browser-network-") as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", folder / "languages"],
                       check=True, timeout=60)
        source, executable = folder / "message.c", folder / "message"
        source.write_text(HARNESS)
        subprocess.run([CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{APP}", f"-I{KIT}",
                        f"-I{ROOT / 'launcher'}", source, KIT / "bird-kit.c", KIT / "qrcodegen.c", "-o", executable],
                       check=True, timeout=180)
        languages = args.language or ["en", *sorted(p.stem for p in (folder / "languages").glob("*.birdlang"))]
        for language in languages:
            env = {"KIT_LANGUAGE": language, "KIT_WORDS": str(folder / "languages")}
            for code, message, guide in CASES:
                total += 1
                name = f"{language}-{code}"
                try:
                    expected = capture(executable, ["expected", message, guide], env)
                    actual = capture(executable, [str(code), "", ""], env,
                                     args.pictures / f"{name}.png" if args.pictures else None)
                    assert actual == expected, f"{name}: wrong Wi-Fi message box"
                    print(f"ok: {name}", flush=True)
                except AssertionError as error:
                    failures += 1
                    print(f"FAIL: {error}", flush=True)
    print(f"{total - failures} passed, {failures} failed")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
