#!/usr/bin/env python3
"""The screen limits, enforced (docs/PLAYTIME.md)."""
import os
import socket
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App  # noqa: E402

NOON = 1797940800  # 2026-12-22 12:00 UTC


def main():
    if not sys.platform.startswith("linux"):
        print("SKIP: builds against Linux's clocks and headers")
        sys.exit(77)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        binary = work / "bird-playlimit"
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1",
                        "-DGRACE=1", "-I", str(ROOT / "apps/kit"), "-I", str(ROOT / "apps/playtime"),
                        "-o", str(binary), str(ROOT / "tools/system/bird-playlimit.c"),
                        str(ROOT / "apps/kit/bird-kit.c"), str(ROOT / "apps/kit/qrcodegen.c")], check=True)
        state = work / "state"
        state.mkdir()
        suspended = work / "suspended"
        suspend = work / "suspend"
        suspend.write_text(f'#!/bin/sh\necho "$1" >>"{suspended}"\n: >"{work}/asleep"\n')
        suspend.chmod(0o755)
        led = work / "led"
        led.write_text("0\n")
        env = dict(os.environ, TZ="UTC", BIRD_PLAYTIME_STATE=str(state), BIRD_HOME=str(state),
                   BIRD_PLAYTIME_BOOT="ffffffff", BIRD_PLAYTIME_UPTIME="4000",
                   BIRD_PLAYTIME_EPOCH=str(NOON), BIRD_PLAY_LED=str(led),
                   BIRD_PLAY_SUSPEND=str(suspend), BIRD_PLAY_ASLEEP=str(work / "asleep"))

        def run(verb, **more):
            return subprocess.run([binary, verb], env={**env, **more}, timeout=20).returncode

        def gate(*steps):
            app = App([str(binary), "gate"], env=env)
            time.sleep(0.5)
            for step in steps:
                app.press(step)
            return app.end(2)

        # No limit file, or time left: nothing is shown.
        assert run("gate") == 0
        (state / "play-limit").write_text("daily=120\n")
        assert run("gate") == 0

        # Over the limit: B refuses, A gives a quarter of an hour.
        (state / "play-limit").write_text("daily=60\n")
        assert gate("b") == 10
        assert not (state / "play-extra").exists()
        assert gate("a") == 0
        assert run("gate") == 0
        assert run("gate", BIRD_PLAYTIME_UPTIME="4899") == 0
        (state / "playtime-totals").unlink(missing_ok=True)

        # With a code, A alone gives nothing: a wrong code refuses.
        (state / "play-extra").unlink()
        (state / "play-limit").write_text("daily=60\ncode=BCDE\n")
        assert gate("a", "x", "x", "x", "x", "a") == 10
        assert gate("a", "up", "down", "left", "right") == 0
        (state / "play-extra").unlink()

        # The gate writes no totals: that waits for the end of the game.
        (state / "play-log").write_text(f"\nq aaaaaaaa 100 {NOON - 9000}\n")
        (state / "play-limit").write_text("daily=120\n")
        assert run("gate") == 0 and not (state / "playtime-totals").exists()
        assert run("fold") == 0 and "b aaaaaaaa" in (state / "playtime-totals").read_text()

        # At the limit the watcher tells the game, lights the lamp and ends.
        game = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            game.bind(("127.0.0.1", 55355))
        except OSError:
            game = None
        (state / "play-limit").write_text("daily=60\n")
        assert run("watch") == 0
        assert led.read_text() == "0\n" and not suspended.exists()
        if game:
            game.settimeout(2)
            assert game.recv(200) == b"SHOW_MSG Time is up\n"
        else:
            print("skip - RetroArch's port is taken")

        # With sleep chosen it sleeps once, and not again while asleep.
        (state / "play-limit").write_text("daily=60\nsleep=1\n")
        watcher = subprocess.Popen([binary, "watch"], env=env)
        time.sleep(4)
        watcher.kill()
        process_wait(watcher, "killed playlimit watcher exit")
        assert suspended.read_text() == "power\n"

        # Without any limit it ends at once.
        (state / "play-limit").unlink()
        assert run("watch") == 0
    print("playlimit ok")


if __name__ == "__main__":
    main()
