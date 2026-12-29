#!/usr/bin/env python3
"""The video window's player (tools/pip/bird-pip.c, docs/PIP.md) with the real
MPV library: a generated video with subtitles, buttons written into a pipe, and
the shared file read as the game's program reads it."""
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PIP, KIT = ROOT / "tools/pip", ROOT / "apps/kit"
BAR, PX = 720 * 52, 400 * 300
HEAD = struct.Struct("<IiIIiiiiiiiii")
NAMES = "magic pid seq front x y w h focus covered game_sound leaving bar_y".split()
A, B, X, Y, L1, R1, UP, DOWN, LEFT, RIGHT, MENU, L2 = 305, 304, 308, 307, 310, 311, 544, 545, 546, 547, 316, 312

cc = os.environ.get("CC") or shutil.which("cc")
if not cc or not shutil.which("ffmpeg"):
    print("SKIP: no C compiler or ffmpeg")
    sys.exit(77)
if subprocess.run([cc, "-E", "-"], input="#include <mpv/render.h>\n", text=True,
                  capture_output=True).returncode:
    print("SKIP: no MPV headers (libmpv-dev)")
    sys.exit(77)


def until(holds, what, seconds=10):
    end = time.monotonic() + seconds
    while not holds():
        if time.monotonic() > end:
            raise AssertionError(what)
        time.sleep(0.02)


with tempfile.TemporaryDirectory(prefix="bird-pip-") as temporary:
    top = Path(temporary)
    paths = {"BIRD_PIP_FILE": top / "pip", "BIRD_PIP_PLACE": top / "place", "BIRD_PIP_INPUT": top / "pad",
             "PLAYER_ROOT": f"{top}/", "PLAYER_NOW": top / "player", "BIRD_PIP_ASLEEP": top / "standby.state"}
    program = top / "bird-pip"
    # Notes the order of the two calls that decide whether the video's place is saved.
    (top / "order.c").write_text(f'''#include <mpv/render.h>
#include <stdio.h>
static void note(const char *what) {{
    FILE *f = fopen("{top}/order", "a");
    if (f) {{ fprintf(f, "%s\\n", what); fclose(f); }}
}}
int __real_mpv_command(mpv_handle *mpv, const char **args);
void __real_mpv_render_context_free(mpv_render_context *render);
int __wrap_mpv_command(mpv_handle *mpv, const char **args) {{ note(args[0]); return __real_mpv_command(mpv, args); }}
void __wrap_mpv_render_context_free(mpv_render_context *render) {{ note("free"); __real_mpv_render_context_free(render); }}
''')
    subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                    *[f'-D{name}="{path}"' for name, path in paths.items()],
                    f"-I{ROOT}/tools/system", f"-I{KIT}", "-o", str(program), str(PIP / "bird-pip.c"),
                    str(KIT / "bird-kit.c"), str(KIT / "qrcodegen.c"), str(top / "order.c"),
                    "-Wl,--wrap=mpv_command,--wrap=mpv_render_context_free", "-lmpv", "-lm"], check=True)

    # Black with a line of subtitles: anything bright in the window is the subtitle.
    video = top / "film one.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=640x360:r=30:d=120",
                    "-c:v", "libx264", "-preset", "ultrafast", str(video)], check=True)
    (top / "film one.srt").write_text("1\n00:00:00,000 --> 00:02:00,000\nSUBTITLES SURVIVE\n")
    # The log of launches: the video watched last, then games.
    (top / "players/2").mkdir(parents=True)
    (top / "player").write_text("2\n")
    recent = top / "players/2/recent.txt"
    recent.write_text(f"/gone/old.mkv\n{video}\n/storage/roms/GB/a.gb\napp:clock\n")

    os.mkfifo(top / "pad")
    pad = os.open(top / "pad", os.O_RDWR)
    environment = dict(os.environ, KIT_PAD="/dev/null", KIT_FB="/dev/null", HOME=str(top))

    def read():
        try:
            data = paths["BIRD_PIP_FILE"].read_bytes()
        except FileNotFoundError:
            return {}, b""
        return dict(zip(NAMES, HEAD.unpack_from(data))), data

    def shared():
        return read()[0]

    def poke(name, value):
        with open(paths["BIRD_PIP_FILE"], "r+b") as file:
            file.seek(NAMES.index(name) * 4)
            file.write(struct.pack("<i", value))

    def bright():
        """Pixels of the window that are far from black."""
        s, data = read()
        start = HEAD.size + BAR * 2 + s["front"] * PX * 2
        pixels = memoryview(data)[start:start + s["w"] * s["h"] * 2].cast("H")
        return sum(1 for p in pixels if (p >> 12) > 9 and (p >> 8 & 15) > 9)

    def event(kind, code, value):
        os.write(pad, struct.pack("qqHHi", 0, 0, kind, code, value))

    def press(code):
        event(1, code, 1)
        time.sleep(0.03)
        event(1, code, 0)
        time.sleep(0.15)

    def still(seconds=0.6):
        time.sleep(0.3)
        before = shared()["seq"]
        time.sleep(seconds)
        return shared()["seq"] == before

    # A torn setting must not take effect. The first adjustment keeps all its bytes.
    window = paths["BIRD_PIP_PLACE"]
    damaged = b"0 301 42\n\0old"
    window.write_bytes(damaged)
    (top / "other").write_text("kept")
    (top / "place.new").symlink_to(top / "other")
    # No file named: the last video in the log.
    player = subprocess.Popen([str(program)], env=environment, stderr=subprocess.DEVNULL)
    until(lambda: shared().get("w"), "no picture")
    s = shared()
    assert (s["w"], s["h"], s["x"], s["y"]) == (300, 168, 409, 11), s
    until(lambda: bright() > 100, "no subtitle in the window")
    assert bright() < 300 * 168 // 3, "the window is not black around its subtitle"
    # A second one leaves at once: one window at a time.
    assert subprocess.run([str(program)], env=environment, timeout=5).returncode == 0 and shared()["pid"] == player.pid

    # Without the buttons, presses are the game's.
    press(R1)
    assert shared()["w"] == 300

    # Menu + A: the game's program sets focus while the two are still held.
    event(1, MENU, 1)
    event(1, A, 1)
    poke("focus", 1)
    time.sleep(0.3)
    event(1, A, 0)
    event(1, MENU, 0)
    time.sleep(0.3)
    press(R1)
    until(lambda: shared()["w"] == 400 and bright() > 100, "R1 did not make it bigger")
    assert (shared()["h"], shared()["x"], shared()["y"]) == (224, 309, 11), shared()
    press(L1)
    press(L1)
    until(lambda: shared()["w"] == 220, "L1 did not make it smaller")
    until(lambda: bright() > 60, "no subtitle in the small window")
    press(DOWN)
    press(LEFT)
    assert (shared()["x"], shared()["y"], shared()["bar_y"]) == (11, 480 - 122 - 11, 4), shared()
    press(UP)
    assert (shared()["y"], shared()["bar_y"]) == (11, 424), shared()
    # The left stick moves it as far as it is pushed; a slight touch does nothing.
    event(3, 0, 4000)
    time.sleep(0.3)
    assert shared()["x"] == 11
    event(3, 0, 32767)
    time.sleep(0.25)
    event(3, 0, 0)
    time.sleep(0.1)
    moved = shared()["x"]
    assert 60 < moved < 300, moved
    # The same push on a pad that reports often must not send the window to the far edge.
    press(LEFT)
    end = time.monotonic() + 0.25
    high = 32767
    while time.monotonic() < end:
        event(3, 0, high)
        event(0, 0, 0)
        high ^= 1
        time.sleep(0.002)
    event(3, 0, 0)
    time.sleep(0.1)
    moved = shared()["x"]
    assert 60 < moved < 300, moved
    event(3, 1, 20000)
    time.sleep(0.25)
    event(3, 1, 0)
    time.sleep(0.1)
    assert shared()["y"] > 20 and shared()["x"] == moved, shared()
    press(RIGHT)
    assert shared()["x"] == 720 - 220 - 11
    press(Y)
    assert shared()["game_sound"] == 1
    press(A)
    assert still(), "A did not pause"
    press(A)
    assert not still(), "A did not play again"
    # Pressed in a bag: nothing. The window has the buttons alone, so standby can't take them away.
    before = shared()
    paths["BIRD_PIP_ASLEEP"].touch()
    event(3, 0, -32768)
    press(R1)
    press(X)
    event(3, 0, 0)
    time.sleep(0.15)
    paths["BIRD_PIP_ASLEEP"].unlink()
    assert shared()["w"] == 220 and player.poll() is None, "a press in a bag reached the window"
    assert shared()["x"] == before["x"], "the stick moved the window in standby"
    # Standby can start halfway through a push, with no further input report.
    event(3, 0, -32768)
    until(lambda: shared()["x"] < before["x"], "the stick did not start moving")
    paths["BIRD_PIP_ASLEEP"].touch()
    time.sleep(0.08)
    stopped = shared()["x"]
    time.sleep(0.15)
    assert 11 < stopped == shared()["x"], "the window kept moving during standby"
    paths["BIRD_PIP_ASLEEP"].unlink()
    time.sleep(0.1)
    assert stopped == shared()["x"], "an old push came back after standby"
    event(3, 0, 0)
    press(RIGHT)
    # Closing the lid can happen before the standby marker appears.
    event(5, 0, 1)
    time.sleep(0.2)
    event(3, 0, -32768)
    press(L1)
    press(X)
    event(3, 0, 0)
    event(5, 0, 0)
    time.sleep(0.15)
    assert player.poll() is None and shared()["x"] == before["x"], "the window changed under a closed lid"
    event(3, 0, -32768)
    until(lambda: shared()["x"] < before["x"], "the stick did not work after opening the lid")
    event(3, 0, 0)
    press(RIGHT)
    # Of too many events the kernel keeps none: a button that came up among them isn't held any more.
    event(1, L2, 1)
    event(0, 3, 0)
    time.sleep(0.2)
    # Back only once nothing is held.
    event(1, B, 1)
    time.sleep(0.2)
    assert shared()["focus"] == 1
    event(1, B, 0)
    until(lambda: shared()["focus"] == 0, "B did not give the buttons back")
    until(lambda: window.read_bytes() != damaged, "the window was not saved")
    assert window.read_text().split()[0] == "0"
    assert (top / "place.damaged").read_bytes() == damaged
    assert (top / "other").read_text() == "kept"
    saved = window.stat()

    # The in-game menu covers the game: the video waits for it.
    poke("covered", 1)
    assert still(), "the video went on under the menu"
    poke("covered", 0)
    assert not still(), "the video did not go on"
    # A shut lid pauses it too.
    event(5, 0, 1)
    assert still(), "the video went on behind a shut lid"
    event(5, 0, 0)
    assert not still()

    # X closes it, and the window is where it was the next time.
    place = (shared()["x"], shared()["y"], shared()["w"])
    poke("focus", 1)
    time.sleep(0.3)
    press(X)
    player.wait(10)
    assert player.returncode == 0 and not paths["BIRD_PIP_FILE"].exists()
    # mpv saves the place of a video that is still playing, so the picture goes last.
    order = (top / "order").read_text().split()
    assert order[-2:] == ["quit-watch-later", "free"], order
    player = subprocess.Popen([str(program), str(video)], env=environment, stderr=subprocess.DEVNULL)
    until(lambda: shared().get("w"), "no picture the second time")
    assert (shared()["x"], shared()["y"], shared()["w"]) == place, (shared(), place)
    player.send_signal(signal.SIGTERM)
    player.wait(10)
    assert player.returncode == 0 and not paths["BIRD_PIP_FILE"].exists()
    assert (window.stat().st_ino, window.stat().st_mtime_ns) == (saved.st_ino, saved.st_mtime_ns)

    # A pipe in place of the setting must neither delay the player nor be replaced.
    window.unlink()
    os.mkfifo(window)
    with subprocess.Popen([str(program)], env=environment, stderr=subprocess.DEVNULL) as player:
        try:
            until(lambda: shared().get("w"), "waiting for a setting")
            poke("focus", 1)
            time.sleep(0.3)
            press(R1)
            assert shared()["w"] == 400
            player.send_signal(signal.SIGTERM)
            assert player.wait(10) == 0
        finally:
            if player.poll() is None:
                player.kill()
    assert window.is_fifo()
    window.unlink()

    # The game ends without closing the window: the player goes with it.
    subprocess.run(["sh", "-c", f'"{program}" 2>/dev/null & sleep 1.5'], env=environment, check=True)
    until(lambda: not paths["BIRD_PIP_FILE"].exists(), "the player outlived its game")

    # A file's own subtitle look is left alone: a sign it places high stays whole
    # inside the window, where an enlarged one would run out of the top.
    styled = top / "styled.mp4"
    styled.write_bytes(video.read_bytes())
    (top / "styled.ass").write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, Alignment\nStyle: Default,sans,40,&H0000FFFF,2\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Text\n"
        "Dialogue: 0,0:00:00.00,0:02:00.00,Default,{\\pos(320,50)}A SIGN AT THE TOP\n")
    player = subprocess.Popen([str(program), str(styled)], env=environment, stderr=subprocess.DEVNULL)
    until(lambda: shared().get("w") and bright() > 40, "no styled subtitle")
    s, data = read()
    start = HEAD.size + BAR * 2 + s["front"] * PX * 2
    top_rows = memoryview(data)[start:start + s["w"] * 3 * 2].cast("H")
    assert not any((p >> 12) > 9 and (p >> 8 & 15) > 9 for p in top_rows), "the sign ran out of the window"
    player.send_signal(signal.SIGTERM)
    player.wait(10)

    # Nothing to play, or a broken file: it says so and leaves nothing behind.
    (top / "bad.mp4").write_text("not a video")
    bad = subprocess.run([str(program), str(top / "bad.mp4")], env=environment, timeout=20,
                         stderr=subprocess.DEVNULL)
    assert not paths["BIRD_PIP_FILE"].exists(), bad
    recent.write_text("/storage/roms/GB/a.gb\n")
    assert subprocess.run([str(program)], env=environment, timeout=5).returncode == 1

print("ok")
