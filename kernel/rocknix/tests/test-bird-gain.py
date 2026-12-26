#!/usr/bin/env python3
"""A wake and the output standby muted, and release (tools/system/bird-gain.c), against a real
PulseAudio with two null outputs. check-run.py holds the rest, in the guest."""
import os
import pathlib
import shutil
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC or not shutil.which("pulseaudio") or not shutil.which("pactl"):
    print("SKIP: needs Linux, a compiler, pulseaudio and pactl")
    sys.exit(77)

with tempfile.TemporaryDirectory() as temporary:
    tmp = pathlib.Path(temporary)
    tool, root = tmp / "bird-gain", tmp / "root"
    state = root / "run/bird/standby.state"
    settings = root / "storage/.config/system/configs/system.cfg"
    for directory in (state.parent, settings.parent, tmp / "pulse"):
        directory.mkdir(parents=True)
    built = subprocess.run([CC, "-Wall", "-Wextra", "-Werror", "-O2", "-std=gnu11", f'-DROOT="{root}"', "-o", tool,
                            ROOT / "tools/system/bird-gain.c", "-lpulse"], capture_output=True, text=True)
    if built.returncode:
        if "pulse/pulseaudio.h" in built.stderr:
            print("SKIP: needs libpulse-dev")
            sys.exit(77)
        sys.exit(built.stderr)
    env = {**os.environ, "XDG_RUNTIME_DIR": str(tmp / "pulse"), "HOME": str(tmp)}
    server = subprocess.Popen(["pulseaudio", "-n", "--daemonize=no", "--exit-idle-time=-1", "--disable-shm=true",
                               "-L", "module-null-sink sink_name=codec channels=2",
                               "-L", "module-null-sink sink_name=headset channels=2",
                               "-L", f"module-native-protocol-unix socket={tmp}/pulse/native auth-anonymous=1"],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    env["PULSE_SERVER"] = f"unix:{tmp}/pulse/native"
    try:
        def pactl(*args):
            return subprocess.run(["pactl", *args], env=env, capture_output=True, text=True).stdout.strip()

        def gain(*args):
            with state.open("rb") as lease:
                done = subprocess.run([tool, *args], env=env, stdin=lease, capture_output=True, text=True, timeout=5)
            return done.returncode, done.stdout

        def muted(name):
            return pactl("get-sink-mute", name) == "Mute: yes"

        for _ in range(100):
            if "headset" in pactl("list", "short", "sinks"):
                break
            time.sleep(0.05)
        settings.write_text("audio.volume=40\n")
        for came in (False, True):
            pactl("set-default-sink", "codec")
            state.write_text("")
            status, codec = gain("audible")
            assert not status and not gain("mute", codec)[0] and muted("codec")
            if came:
                pactl("set-default-sink", "headset")
                pactl("set-sink-mute", "headset", "1")  # not standby's: it stays
            assert not gain("wake", codec)[0], "the wake failed"
            assert not muted("codec"), "the output that standby muted stays silent"
            assert "40%" in pactl("get-sink-volume", "codec")
            assert muted("headset") == came
        assert gain("wake", codec)[0], "an audible output was changed"
        assert gain("wake", "77:gone:")[0], "an output that is gone was found"
        pactl("set-sink-mute", "codec", "1")
        with state.open("rb") as old:
            state.unlink()
            state.write_text("")
            assert subprocess.run([tool, "wake", codec], env=env, stdin=old, timeout=5).returncode
        assert muted("codec"), "a wake that is over changed the output"
        print("ok - a wake releases the output that standby muted, in use or not, and no other")

        # A port that closes behind the menu: its streams end, those of others don't.
        players = [subprocess.Popen(["pacat", "/dev/zero"], env=env, stderr=subprocess.DEVNULL) for _ in range(3)]
        try:
            def streams():
                heard = {}
                for part in pactl("list", "sink-inputs").split("Sink Input #")[1:]:
                    heard[int(part.split('application.process.id = "')[1].split('"')[0])] = "Mute: yes" in part
                return heard
            for _ in range(100):
                if len(streams()) == 3:
                    break
                time.sleep(0.05)
            programs = tmp / "cgroup.procs"
            programs.write_text(f"1\n{players[0].pid}\n{players[2].pid}\n")
            assert not gain("silence", programs)[0], "the port's streams were not muted"
            assert streams() == {players[0].pid: True, players[1].pid: False, players[2].pid: True}, streams()
            programs.write_text("")
            assert gain("silence", programs)[0] and gain("silence", tmp / "nothing")[0]
        finally:
            for player in players:
                player.kill()
                process_wait(player, "a player's end")
        print("ok - the streams of a port that closes behind the menu are silent, and no others")

        # The small player (apps/player) plays straight to the chip the service lets go of.
        def state_of(name):
            return next(line.split()[-1] for line in pactl("list", "short", "sinks").splitlines() if name in line)
        pactl("set-default-sink", "codec")
        before = state_of("headset")
        assert state_of("codec") != "SUSPENDED"
        assert not gain("release")[0]
        assert state_of("codec") == "SUSPENDED" and state_of("headset") == before
        assert not gain("release")[0], "a second time does no harm"
        print("ok - release closes the output in use and no other")
    finally:
        server.kill()
        process_wait(server, "killed gain server exit")
