#!/usr/bin/env python3
"""Exercise the stickless player's real MPV and input loop with a private pad."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT / "apps/kit"


def exercise(top, program, video):
    """Play only the local silent test clip. The pad and driver are fixtures."""
    pipe, shared = top / "pad", top / "pip"
    stick, mode, sleep = top / "stick", top / "dpad-mode", top / "asleep"
    assert not any(p.exists() for p in (pipe, shared, mode, stick, sleep, top/"place"))
    os.mkfifo(pipe)
    pad = os.open(pipe, os.O_RDWR)
    env = dict(os.environ, HOME=str(top), KIT_PAD="/dev/null", KIT_FB="/dev/null",
               KIT_LANGUAGE="en", KIT_LAYOUT=str(top/"layout"), KIT_LAYOUT_STYLE=str(top/"style"))
    (top/"layout").write_text("normal\n")
    (top/"style").write_text("colour\n")
    stick.write_text("0\n")
    menu, x, b, up, down, left, right = 316, 308, 304, 544, 545, 546, 547
    head = struct.Struct("<IiIIiiiiiiiii")
    def state():
        try:
            with shared.open("rb") as f:
                data = f.read(head.size)
        except FileNotFoundError:
            return {}
        if len(data) != head.size:
            return {}
        row = dict(zip("magic pid seq front x y w h focus cover mute leaving bar".split(), head.unpack(data)))
        return row if row["magic"] == 0x31706962 else {}

    def hint():
        with shared.open("rb") as f:
            f.seek(head.size)
            return f.read(640*52*2)

    def wait(cond, seconds=3):
        end = time.monotonic()+seconds
        while not cond():
            assert player.poll() is None and time.monotonic()<end, (state(), player.poll())
            time.sleep(.003)

    def grab():
        with shared.open("r+b") as f:
            f.seek(32)
            f.write(struct.pack("<i", 1))
        time.sleep(.16)

    def key(code, val, kind=1):
        os.write(pad, struct.pack("qqHHi", 0, 0, kind, code, val))

    def tap(code):
        key(code, 1)
        key(code, 0)

    def chord():
        key(menu, 1)
        key(x, 1)
        key(x, 2)
        key(x, 0)
        key(menu, 0)

    try:
        for run in (0, 1):
            start = time.monotonic()
            player = subprocess.Popen([str(program), str(video)], cwd=top, env=env)
            try:
                wait(lambda: state().get("w"), 8)
                launch = (time.monotonic()-start)*1000
                row = state()
                assert row["pid"] == player.pid and row["w"] == 300 and row["h"] == 168
                assert len(hint())==640*52*2 and len(set(hint()))>1
                if not run:
                    assert (row["x"], row["y"]) == (329, 11)
                    chord()
                    time.sleep(.08)
                    assert not mode.exists() and stick.read_text()=="0\n" and not state()["focus"]
                    # A direction sent to the game as a stick must be
                    # released before the window accepts any commands.
                    key(0, -32768, 3)  # EV_ABS, ABS_X
                    grab()
                    chord()
                    time.sleep(.08)
                    assert state()["x"] == 329 and not mode.exists()
                    key(0, 0, 3)
                    time.sleep(.16)
                    # With the menu locked, M + X must neither close the
                    # window nor toggle its movement or remembered mode.
                    lock = top / "lock"
                    lock.touch()
                    chord()
                    tap(left)
                    wait(lambda: state()["x"] == 11)
                    assert state()["focus"] and not mode.exists() and stick.read_text()=="0\n"
                    lock.unlink()
                    corner = hint()
                    t = time.monotonic()
                    chord()
                    wait(lambda: mode.exists() and mode.read_text()=="1\n" and hint()!=corner)
                    toggled = (time.monotonic()-t)*1000
                    assert state()["focus"] and stick.read_text()=="1\n"
                    moving = hint()
                    tap(right)
                    wait(lambda: state()["x"]>11)
                    time.sleep(.06)
                    assert state()["x"] == 24, state()
                    t = time.monotonic()
                    key(right, 1)
                    key(down, 1)
                    wait(lambda: state()["x"]>24 and state()["y"]>11)
                    first = (time.monotonic()-t)*1000
                    time.sleep(.08)
                    key(right, 0)
                    key(down, 0)
                    time.sleep(.06)
                    p = state()
                    assert 24 < p["x"] < 329 and 11 < p["y"] < 301
                    time.sleep(.08)
                    assert (p["x"], p["y"]) == (state()["x"], state()["y"])
                    sleep.touch()
                    key(right,1)
                    time.sleep(.10)
                    sleep.unlink()
                    time.sleep(.07)
                    key(right,0)
                    assert state()["x"] == p["x"]
                    key(0,1,5)  # SW_LID
                    tap(up)
                    key(0,0,5)
                    time.sleep(.08)
                    assert state()["y"]==p["y"]
                    key(left,1)
                    key(3,0,0)  # SYN_DROPPED
                    key(0,0,0)
                    time.sleep(.06)
                    p = state()
                    time.sleep(.08)
                    assert state()["x"]==p["x"]
                    key(left,0)
                    tap(menu)
                    wait(lambda: not state()["focus"])
                    assert stick.read_text()=="1\n"
                    stick.write_text("0\n")
                    grab()
                    wait(lambda: hint()==corner)
                    stick.write_text("1\n")
                    tap(b)
                    wait(lambda: not state()["focus"])
                    grab()
                    wait(lambda: hint()==moving)
                    print("player first frame %.2f ms, switch %.2f ms, diagonal %.2f ms" %
                          (launch, toggled, first), flush=True)
                else:
                    assert hint()==moving and mode.read_text()=="1\n"
                    grab()
                    chord()
                    wait(lambda: mode.read_text()=="0\n" and hint()==corner)
                    assert state()["focus"] and stick.read_text()=="0\n"
                    tap(right)
                    wait(lambda: state()["x"]==329)
                    print("reopen %.2f ms, previous mode and both help bars verified" % launch, flush=True)
                tap(x)
                assert player.wait(timeout=5)==0 and not shared.exists()
            finally:
                if player.poll() is None:
                    player.terminate()
                    try:
                        player.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        player.kill()
                        player.wait()
    finally:
        os.close(pad)
    print("PASS SP video focus, toggle, tap, diagonal, sleep, lid, dropped events, persistence and exit")


if __name__ == "__main__":
    cc = os.environ.get("CC") or shutil.which("cc")
    if (sys.platform != "linux" or not cc or not shutil.which("ffmpeg") or
            subprocess.run([cc, "-E", "-"], input="#include <mpv/render.h>\n", text=True,
                           capture_output=True).returncode):
        print("SKIP: Linux, a C compiler, MPV headers and FFmpeg required")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-pip-dpad-") as tmp:
        at = Path(tmp)
        program = at / "video"
        paths = {"BIRD_PIP_FILE": at/"pip", "BIRD_PIP_INPUT": at/"pad",
                 "BIRD_PIP_PLACE": at/"place", "BIRD_PIP_ASLEEP": at/"asleep",
                 "BIRD_DPAD_DEVICE": at/"stick", "BIRD_DPAD_DIR": at,
                 "BIRD_CONTRACT_HEADER": ROOT/"devices/rg35xxsp/bird-device-contract.h"}
        subprocess.run([cc, "-std=gnu11", "-Os", "-Wall", "-Wextra", "-Werror",
                        "-DKIT_COMPACT_HINTS", *[f'-D{name}="{path}"' for name, path in paths.items()],
                        f"-I{ROOT}/tools/system", f"-I{KIT}", ROOT/"tools/pip/bird-pip.c",
                        KIT/"bird-kit.c", KIT/"qrcodegen.c", "-lmpv", "-lm", "-o", program], check=True)
        video = at / "silent.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=black:s=640x360:r=24:d=90", "-an", "-c:v", "libx264",
                        "-threads", "1", "-preset", "ultrafast", video], check=True)
        exercise(at, program, video)
