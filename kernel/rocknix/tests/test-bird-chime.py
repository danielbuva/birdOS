#!/usr/bin/env python3
"""The menu's sounds (tools/system/bird-chime.c) against a real PulseAudio with
a null output: what is heard, and when there is no stream at all."""
import array
import os
import pathlib
import shutil
import socket
import struct
import subprocess
from host_wait import process_communicate, process_wait
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
SOURCE = ROOT / "tools/system/bird-chime.c"
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC or not shutil.which("pulseaudio") or not shutil.which("pactl"):
    print("SKIP: needs Linux, a compiler, pulseaudio and pactl")
    sys.exit(77)

with tempfile.TemporaryDirectory() as temporary:
    tmp = pathlib.Path(temporary)
    program, root = tmp / "bird-chime", tmp / "root"
    state, run, music = root / "storage/bird-data/Bird/state", root / "run/bird", root / "storage/bird-data/Bird/music"
    for directory in (state, run, music, tmp / "proc/123", tmp / "pulse"):
        directory.mkdir(parents=True)
    # A player that only says it runs.
    player = tmp / "player"
    player.write_text(f"#!/bin/sh\necho $$ >{tmp}/player.pid\nexec sleep 100\n")
    player.chmod(0o755)
    name = f"bird-chime-test-{os.getpid()}"
    built = subprocess.run([CC, "-Wall", "-Wextra", "-Werror", "-O2", "-std=gnu11", f'-DROOT="{root}"',
                            f'-DPROCESSES="{tmp}/proc"', f'-DMIXER="{tmp}/no-mixer"', f'-DADDRESS="{name}"', f'-DPLAYER="{player}"',
                            str(SOURCE), "-o", str(program), "-lpulse"], capture_output=True, text=True)
    if "pulse/pulseaudio.h" in built.stderr:
        print("SKIP: needs the development files of libpulse")
        sys.exit(77)
    assert built.returncode == 0, built.stderr

    env = {**os.environ, "XDG_RUNTIME_DIR": str(tmp / "pulse"), "HOME": str(tmp)}
    env.pop("PULSE_SERVER", None)
    server = subprocess.Popen(["pulseaudio", "-n", "--daemonize=no", "--exit-idle-time=-1", "--disable-shm=true",
                               "-L", "module-null-sink sink_name=out rate=48000 channels=2",
                               "-L", f"module-native-protocol-unix socket={tmp}/pulse/native auth-anonymous=1"],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env["PULSE_SERVER"] = f"unix:{tmp}/pulse/native"
    chime = recorder = None
    try:
        def ask(*args):
            return subprocess.run(["pactl", *args], env=env, capture_output=True, text=True).stdout

        def streams():
            return len([line for line in ask("list", "short", "sink-inputs").splitlines() if line])

        def settled(want, what, seconds=5):
            end = time.time() + seconds
            while time.time() < end:
                if streams() == want:
                    return
                time.sleep(0.05)
            raise AssertionError(f"{what}: {streams()} streams")

        for _ in range(100):
            if "out" in ask("list", "short", "sinks"):
                break
            time.sleep(0.05)

        # Off: it ends at once and opens nothing.
        assert subprocess.run([str(program)], env=env, timeout=5).returncode == 0

        def start(choice, menu=True):
            (state / "menu-sound").write_text(choice)
            (tmp / "proc/123/comm").write_text("bird-launcher\n" if menu else "retroarch\n")
            process = subprocess.Popen([str(program)], env=env)
            time.sleep(0.4)
            assert process.poll() is None
            return process

        sender = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

        def tell(what):
            sender.sendto(what.encode(), "\0" + name)

        def loudest(seconds, action):
            capture = subprocess.Popen(["parec", "--device=out.monitor", "--format=s16le", "--rate=48000",
                                        "--channels=2", "--latency-msec=20"], env=env, stdout=subprocess.PIPE)
            time.sleep(0.3)
            action()
            time.sleep(seconds)
            capture.terminate()
            data = process_communicate(capture, "audio capture EOF after terminate", 30)[0]
            samples = array.array("h", data[:len(data) // 2 * 2])
            return max((abs(v) for v in samples), default=0)

        # bird-click has the socket: asked for it once the server is there, and taken when free.
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        holder.bind("\0" + name)
        holder.settimeout(5)
        chime = start("clicks")
        assert holder.recv(1) == b"r", "did not ask for the socket"
        holder.close()
        time.sleep(0.4)
        assert streams() == 0, "a stream before any press"
        peak = loudest(2.0, lambda: tell("m"))
        assert 1500 < peak < 8000, f"a click peaked at {peak}"
        assert streams() == 1
        tell("g")
        settled(0, "a game starts")
        tell("s")          # only the menu says it, so the menu is back
        settled(1, "a press")
        (run / "standby.state").write_text("x")
        settled(0, "standby")
        tell("m")
        time.sleep(0.3)
        assert streams() == 0, "sound in standby"
        (run / "standby.state").unlink()
        tell("m")
        settled(1, "after standby")
        settled(0, "no press for a while", seconds=12)
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        # A look's own sound, while its menu says it is the one up; else ours.
        chime = start("clicks")
        flat = ([9000] * 24 + [-9000] * 24) * 50
        (state / "menu-sounds").write_bytes(struct.pack("<8s24s9I", b"BSOUNDS1", b"plain", len(flat), *[0] * 8)
                                            + struct.pack(f"<{len(flat)}h", *flat))
        for marker, theirs in (("plain\n", True), ("", False)):
            (run / "bird-first-frame-ready").write_text(marker)
            tell("h")
            peak = loudest(2.0, lambda: tell("m"))
            assert (7900 < peak <= 8192) == theirs, f"marker {marker!r}: peak {peak}"
            tell("g")
            settled(0, "a game starts")
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        chime = start("music", menu=False)
        time.sleep(0.3)
        assert streams() == 0, "music over a game"
        tell("h")
        settled(1, "the menu is back")
        assert loudest(1.5, lambda: None) > 800, "our tune is silent"
        (run / "music.now").write_text("playing\n")   # a song from Listen goes on in the menu
        settled(0, "our tune over kept music")
        (run / "music.now").unlink()
        settled(1, "the kept music is over")
        tell("g")
        settled(0, "a game starts")
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        # The menu left as it started, and its 'g' went to nobody.
        chime = start("music")
        settled(1, "music in the menu")
        (tmp / "proc/123/comm").write_text("retroarch\n")
        settled(0, "music over a game")
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        # A file of the person's goes to the player, which is gone with the menu.
        (music / "song.ogg").write_bytes(b"x")
        chime = start("both")
        for _ in range(100):
            if (tmp / "player.pid").exists() and (tmp / "player.pid").read_text():
                break
            time.sleep(0.05)
        pid = int((tmp / "player.pid").read_text())
        assert streams() == 0, "our tune beside the person's"
        tell("m")
        settled(1, "clicks beside the music")
        tell("g")
        settled(0, "a game starts")
        time.sleep(0.2)
        try:
            os.kill(pid, 0)
            raise AssertionError("the player outlived the menu")
        except ProcessLookupError:
            pass
        print("ok - menu sounds: heard in the menu, no stream for a game, in standby or at rest")
    finally:
        for process in (chime, server):
            if process:
                process.kill()
                process_wait(process, "killed chime fixture cleanup")
