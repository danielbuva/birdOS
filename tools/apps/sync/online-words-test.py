#!/usr/bin/env python3
"""Test only Sync's foreground Wi-Fi exception text and native message box.

Read the actual literal map in App.online without importing or invoking the
sync app, then draw it with the existing bird-ask component. No sync engine,
network, transfer, authentication, background hook or user profile runs.
"""
import argparse
from functools import partial
import os
import ast
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
SYNC, KIT = ROOT / "tools/apps/sync", ROOT / "apps/kit"
sys.path.insert(0, str(KIT))
from try_app import App, beside  # noqa: E402

CC = shutil.which(os.environ["CC"]) if "CC" in os.environ else shutil.which("clang") or shutil.which("gcc")
GUIDE = "No Wi-Fi. Set it up in Settings > Network > Wi-Fi first."
GENERIC = "Couldn't join the Wi-Fi network."
CASES = ((75, GUIDE), (77, GUIDE), (69, "This system has no Wi-Fi"),
         (78, "No Wi-Fi network is saved yet. Connect in Settings > Network > Wi-Fi."),
         (0, GENERIC), (1, GENERIC), (127, GENERIC))


def messages():
    tree = ast.parse((SYNC / "sync_screen.py").read_text())
    app = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
    method = next(n for n in app.body if isinstance(n, ast.FunctionDef) and n.name == "online")
    maps = []
    for node in ast.walk(method):
        if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call) or not isinstance(node.exc.func, ast.Name):
            continue
        if node.exc.func.id != "Trouble" or len(node.exc.args) != 1:
            continue
        call = node.exc.args[0]
        if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "get"
                and isinstance(call.func.value, ast.Dict) and len(call.args) == 2
                and ast.unparse(call.args[0]) == "self.wifi.wait()"):
            maps.append((ast.literal_eval(call.func.value), ast.literal_eval(call.args[1])))
    assert len(maps) == 1, "review the foreground Wi-Fi result message selection"
    return maps[0]


def capture(executable, env, message, picture=None):
    ui = App([str(executable), "message", "Own cloud", message], env=env, stdout=subprocess.PIPE)
    try:
        end = time.monotonic() + 5
        previous = b""
        while time.monotonic() < end:
            pixels = ui.pixels()
            if any(pixels) and pixels == previous:
                break
            previous = pixels
            ui.settle(.08)
        else:
            raise AssertionError("timed out waiting for the native message")
        assert ui.process.poll() is None
        if picture:
            ui.shot(picture)
        return pixels
    finally:
        if ui.process.poll() is None:
            ui.press("a")
        assert ui.end(5) == 0
        assert ui.process.stdout.read() == b"ok\n"
        ui.process.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", action="append")
    parser.add_argument("--pictures", type=Path)
    args = parser.parse_args()
    if not sys.platform.startswith("linux") or not CC:
        print("SKIP: Sync's native message box requires Linux and a C compiler")
        return 77
    if args.pictures:
        args.pictures.mkdir(parents=True, exist_ok=True)
    mapping, fallback = messages()
    with tempfile.TemporaryDirectory(prefix="bird-sync-words-") as tmp:
        folder = Path(tmp)
        subprocess.run([sys.executable, "-B", ROOT / "generate-launcher-menu.py", "--languages", folder / "languages"],
                       check=True, timeout=60)
        executable = folder / "bird-ask"
        subprocess.run([CC, "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", f"-I{KIT}",
                        f"-I{ROOT / 'launcher'}", KIT / "bird-ask.c", KIT / "bird-kit.c", KIT / "qrcodegen.c",
                        "-o", executable], check=True, timeout=180)
        languages = args.language or ["en", *sorted(p.stem for p in (folder / "languages").glob("*.birdlang"))]

        def compare(language, code, message):
            env = {"KIT_LANGUAGE": language, "KIT_WORDS": str(folder / "languages")}
            actual_message = mapping.get(code, fallback)
            expected = capture(executable, env, message)
            actual = capture(executable, env, actual_message,
                             args.pictures / f"{language}-{code}.png" if args.pictures else None)
            assert actual_message == message and actual == expected, "wrong foreground message"

        return bool(beside({f"{language}-{code}": partial(compare, language, code, message)
                            for language in languages for code, message in CASES}))


if __name__ == "__main__":
    sys.exit(main())
