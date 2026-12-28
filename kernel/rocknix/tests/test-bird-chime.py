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
from host_wait import process_wait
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
    soon = tmp / "bird-chime-soon"   # rests after 1.5 s instead of 8
    for output, extra in ((program, []), (soon, ["-DIDLE_USEC=1500000"])):
        built = subprocess.run([CC, "-Wall", "-Wextra", "-Werror", "-O2", "-std=gnu11", f'-DROOT="{root}"',
                                f'-DPROCESSES="{tmp}/proc"', f'-DMIXER="{tmp}/no-mixer"', f'-DADDRESS="{name}"', f'-DPLAYER="{player}"',
                                *extra, str(SOURCE), "-o", str(output), "-lpulse"], capture_output=True, text=True)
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

        def start(choice, menu=True, program=program):
            (state / "menu-sound").write_text(choice)
            (tmp / "proc/123/comm").write_text((menu if isinstance(menu, str) else "bird-launcher" if menu else "retroarch")+"\n")
            process = subprocess.Popen([str(program)], env=env)
            time.sleep(0.4)
            assert process.poll() is None
            return process

        sender = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

        def tell(what):
            sender.sendto(what.encode(), "\0" + name)

        def loudest(seconds, action):
            # Into a file: a pipe that nobody reads is full after 0.3 s, and the rest was lost.
            with open(tmp / "heard", "w+b") as heard:
                capture = subprocess.Popen(["parec", "--device=out.monitor", "--format=s16le", "--rate=48000",
                                            "--channels=2", "--latency-msec=20"], env=env, stdout=heard)
                end = time.time() + 10
                while not heard.seek(0, os.SEEK_END):
                    assert time.time() < end, "the recorder did not start"
                    time.sleep(0.02)
                action()
                time.sleep(seconds)
                capture.terminate()
                process_wait(capture, "audio capture end after terminate")
                heard.seek(0)
                data = heard.read()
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
        tell("g")
        settled(0, "another game starts")
        for _ in range(20):  # the press that starts a game, and the menu gone while its stream is still being made
            tell("s")
            tell("g")
            time.sleep(0.03)
        time.sleep(0.5)
        settled(0, "twenty games started", seconds=1)
        tell("m")
        settled(1, "a press after them")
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

        # A look's own tune plays where ours would, while its menu is up. Ours is quiet (about 4,700 at
        # most); this one is one bass note, so loud and quiet parts can't be mistaken for it.
        tune = struct.pack("<4sBB3B3x", b"TUN1", 60, 8, 0, 0, 0) + bytes(3 * 128) + bytes([2] * 8) + bytes(120)
        (state / "menu-sounds").write_bytes(struct.pack("<8s24s9I", b"BSOUNDS1", b"plain", *[0] * 9) + tune)
        chime = start("music", menu=False)
        for marker, theirs in (("plain\n", True), ("", False)):
            (run / "bird-first-frame-ready").write_text(marker)
            tell("h")
            settled(1, "music in the menu")
            peak = loudest(2.0, lambda: None)
            assert (500 < peak <= 1800) == theirs, f"marker {marker!r}: tune peak {peak}"
            tell("g")
            settled(0, "a game starts")
        chime.kill()
        process_wait(chime, "killed chime fixture exit")
        (state / "menu-sounds").unlink()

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
        for _ in range(10):  # the menu there and gone at once
            tell("g")
            tell("h")
            tell("g")
            time.sleep(0.03)
        settled(0, "ten games started", seconds=1)
        tell("h")
        settled(1, "the menu is back after them")
        tell("g")
        settled(0, "a game starts")
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        # Music chosen in a theme after a game: its own program is called menu.
        chime = start("music", menu="menu")
        settled(1, "music in a theme's menu")
        time.sleep(1.2)
        assert streams() == 1, "the second look took a theme for a game"
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        # The menu left as it started, and its 'g' went to nobody.
        chime = start("music")
        settled(1, "music in the menu")
        (tmp / "proc/123/comm").write_text("retroarch\n")
        settled(0, "music over a game")
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        # Nobody hears it at volume 0: the music rests, and begins when the volume goes up.
        def volume(percent, sink="out"):
            ask("set-sink-volume", sink, f"{percent}%")

        def stays(want, what, seconds):
            end = time.time() + seconds
            while time.time() < end:
                assert streams() == want, f"{what}: {streams()} streams"
                time.sleep(0.05)

        volume(0)
        chime = start("music", program=soon)
        stays(0, "music at volume 0", 0.5)
        volume(5)
        settled(1, "the volume goes up", seconds=1)
        volume(0)
        stays(1, "just down at 0", 0.8)
        volume(5)
        stays(1, "only passing 0", 2.0)
        volume(0)
        settled(0, "at 0 for a while", seconds=4)
        volume(30)
        settled(1, "up again", seconds=1)
        ask("set-sink-mute", "out", "1")
        settled(0, "muted", seconds=4)
        ask("load-module", "module-null-sink", "sink_name=headset")
        ask("set-default-sink", "headset")
        settled(1, "a headset with its own volume", seconds=1)
        ask("set-default-sink", "out")
        settled(0, "back on the muted speaker", seconds=4)
        tell("g")
        ask("set-sink-mute", "out", "0")
        stays(0, "unmuted by a game", 0.5)
        tell("h")
        settled(1, "the menu is back, and heard", seconds=1)
        tell("g")
        volume(0)
        settled(0, "a game starts")
        tell("h")
        settled(0, "turned down in a game", seconds=4)
        chime.kill()
        process_wait(chime, "killed chime fixture exit")
        # The clicks keep their way, also at 0. The sound process gone and back changes nothing.
        chime = start("both", program=soon)
        stays(0, "both at volume 0", 0.4)
        for _ in range(10):
            tell("s")
            tell("g")
            time.sleep(0.03)
        settled(0, "ten games started at volume 0", seconds=1)
        tell("m")
        settled(1, "a press at volume 0", seconds=1)
        settled(0, "no press for a while", seconds=4)
        volume(100)
        settled(1, "the music with the clicks", seconds=1)

        # The tune is written far ahead, so the program sleeps. A press has a stream of its own, which only
        # rests afterward, and the tune goes on under it.
        def turns():
            text = pathlib.Path(f"/proc/{chime.pid}/status").read_text()
            return sum(int(line.split()[1]) for line in text.splitlines() if "ctxt_switches" in line)

        def resting():
            return ask("list", "sink-inputs").count("Corked: yes")

        time.sleep(1)
        before = turns()
        time.sleep(3)
        assert turns() - before < 30, f"woke {turns() - before} times in 3 s at rest"
        for press in ("a press over the music", "a press after a rest"):
            assert loudest(0.5, lambda: tell("s")) > 3500, press
            settled(2, press, seconds=1)
            assert not resting(), press
            end = time.time() + 4
            while not resting():
                assert time.time() < end, "the clicks don't rest"
                time.sleep(0.05)
            stays(2, "the clicks rest, the music goes on", 0.3)
            assert loudest(1.5, lambda: None) > 800, "no music while the clicks rest"
        tell("s")
        tell("g")
        settled(0, "a game starts over both", seconds=1)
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
        assert loudest(0.5, lambda: None) == 0, "our tune beside the person's"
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
        chime.kill()
        process_wait(chime, "killed chime fixture exit")

        # The player rests and begins the same way.
        def played():
            text = (tmp / "player.pid").read_text() if (tmp / "player.pid").exists() else ""
            if text.strip():
                try:
                    os.kill(int(text), 0)
                    return True
                except ProcessLookupError:
                    pass
            return False

        def playing(want, what, seconds):
            end = time.time() + seconds
            while time.time() < end:
                if played() == want:
                    return
                time.sleep(0.05)
            raise AssertionError(what)

        volume(0)
        chime = start("music", program=soon)
        assert not played(), "a player at volume 0"
        volume(40)
        playing(True, "no player when the volume goes up", 2)
        volume(0)
        playing(False, "a player long after the volume went to 0", 4)
        print("ok - menu sounds: heard in the menu, no stream for a game, in standby or at rest")
    finally:
        for process in (chime, server):
            if process:
                process.kill()
                process_wait(process, "killed chime fixture cleanup")
