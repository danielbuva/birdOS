"""Actual Moonlight foreground app, with a local no-Wi-Fi helper only."""
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app


def build(tree, work):
    cc = shutil.which("gcc") or shutil.which("clang")
    kit = tree / "apps/kit"
    app = tree / "apps/moonlight"
    exe = work / "moonlight-ui"
    # Existing build-time path options refer only to disposable paths.
    subprocess.run([cc, "-std=gnu11", "-O2", "-I", kit, "-I", tree / "launcher",
                    f'-DBIRD_WIFI_OFF_MARK="{work / "no-wifi-marker"}"',
                    f'-DBIRD_NETWORK_SCRIPT="{work / "no-network-script"}"',
                    app / "app.c", app / "pc.c", kit / "bird-kit.c",
                    kit / "qrcodegen.c", "-lm", "-ldl", "-o", exe],
                   check=True, timeout=120)
    tools = work / "mock-tools"
    tools.mkdir()
    phone = tools / "bird-phone"
    # Documented no-Wi-Fi result: no joining, discovery or client launch.
    phone.write_text('#!/bin/sh\nprintf "%s\\n" "$1" > "$MOONLIGHT_HELPER_CALL"\nexit 69\n')
    phone.chmod(0o755)
    return exe, tools


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = check()
        if result:
            return result
        time.sleep(.02)
    raise AssertionError("Moonlight did not reach expected observation")


class MoonlightUI:
    def __init__(self, exe, tools, home):
        call = home / "mock-helper-call"
        call.unlink(missing_ok=True)
        env = {"HOME": str(home), "BIRD_HOME": str(home), "BIRD_APP": str(home),
               "BIRD_MOONLIGHT_CLIENT": str(home / "no-client"),
               "MOONLIGHT_HELPER_CALL": str(call), "PATH": str(tools),
               "KIT_LANGUAGE": "en", "KIT_WORDS": str(home),
               "KIT_LAYOUT": str(home / "layout"),
               "KIT_LAYOUT_STYLE": str(home / "layout-style"),
               "KIT_LOOK": str(home / "kit-look"), "KIT_VOLUME": str(home / "volume"),
               "KIT_CONTROLS": str(home / "controls"), "KIT_DIM_AFTER": "300000"}
        self.app = try_app.App([exe], env=env)
        until(lambda: call.exists() and call.read_text() == "online\n")
        self.frame()

    def frame(self):
        last = None
        same = 0

        def stable():
            nonlocal last, same
            assert self.app.process.poll() is None
            frame = self.app.pixels()
            same = same + 1 if frame == last and any(frame) else 0
            last = frame
            return frame if same >= 3 else None
        return until(stable)

    def press(self, button):
        self.app.send(1, try_app.KEYS[button], 1)
        self.app.send(1, try_app.KEYS[button], 0)

    def changed(self, button):
        previous = self.frame()
        self.press(button)
        until(lambda: self.app.pixels() != previous)
        return self.frame()

    def close(self):
        self.press("b")
        assert self.app.process.wait(timeout=5) == 0
        self.app.end(0)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        if self.app.process.poll() is None:
            self.app.end(0)
