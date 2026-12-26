#!/usr/bin/env python3
"""The player that goes on after its app is left (tools/music): the real keeper
with the real mpv, on files of its own. Needs mpv."""
import atexit
import signal
import fcntl
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

T, VOL, GAMES, URL = 1, 2, 3, 4  # the lines of the status file, after the state

ROOT = Path(__file__).resolve().parents[3]

if not sys.platform.startswith("linux"):
    print("SKIP: the keeper builds against Linux only")
    sys.exit(77)


def script(path, text):
    path.write_text("#!/bin/sh\n" + text)
    path.chmod(0o755)


def until(what, limit=8):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        got = what()
        if got:
            return got
        time.sleep(0.02)
    raise AssertionError("timed out")


scratch = tempfile.mkdtemp()
atexit.register(shutil.rmtree, scratch, True)  # after the keeper is stopped
if True:
    tmp = Path(scratch)
    run = tmp / "run"
    run.mkdir()
    keeper = tmp / "bird-music"
    mpv = shutil.which("mpv")
    script(tmp / "mpv", f'exec {mpv} "$@" --ao=null\n')
    # bird-init's systemd-run: the service is started beside the caller.
    script(tmp / "spawn", 'while [ "${1#--}" != "$1" ]; do shift; done\n"$@" >/dev/null 2>&1 &\n')
    script(tmp / "phone", f'echo on >>{tmp}/phone.log; cat >/dev/null; echo off >>{tmp}/phone.log\n')
    defines = {
        "BIRD_MUSIC_RUN": run, "BIRD_MUSIC_MPV": tmp / "mpv", "BIRD_MUSIC_PHONE": tmp / "phone",
        "BIRD_MUSIC_SELF": keeper, "BIRD_MUSIC_SPAWN": tmp / "spawn", "BIRD_MUSIC_GAMES": tmp / "games",
        "BIRD_MUSIC_POSITIONS": tmp / "none",
        "BIRD_MUSIC_LID_SETTING": tmp / "lid-sound", "BIRD_MUSIC_LID": tmp / "lid-closed",
    }
    flags = ["cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror"]
    flags += [f'-D{name}="{value}"' for name, value in defines.items()]
    subprocess.run(flags + [f"-I{ROOT}/tools/system", ROOT / "tools/music/bird-music.c", "-o", keeper], check=True)
    if not mpv:
        print("SKIP: mpv is not installed")
        sys.exit(77)

    folder = tmp / "Listen"
    folder.mkdir()
    for name in ("01 first", "02 second"):
        with wave.open(str(folder / f"{name}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"".join(struct.pack("<h", (i % 40) * 100) for i in range(8000 * 60)))

    def tell(*words):
        return subprocess.run([keeper, "tell", *words]).returncode

    def now():
        try:
            return (run / "music.now").read_text().split("\n")
        except FileNotFoundError:
            return None

    def player(name):
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(3)
            s.connect(str(run / "music-mpv.sock"))
            s.sendall(json.dumps({"command": ["get_property", name], "request_id": 7}).encode() + b"\n")
            buffer = b""
            while True:
                buffer += s.recv(4096)
                for line in buffer.split(b"\n")[:-1]:
                    reply = json.loads(line)
                    if reply.get("request_id") == 7:
                        return reply.get("data")

    def awake():
        try:
            with open(run / "music-awake", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            return True
        return False

    # Whatever fails below, no keeper is left running.
    atexit.register(lambda: subprocess.run([keeper, "tell", "stop"]))

    def gone():
        return not (run / "music.sock").exists() and not (run / "music-mpv.sock").exists()

    # Nothing plays: saying anything but take or up starts nothing.
    assert tell("toggle") == 1 and not (run / "music.sock").exists()
    assert tell("content game") == 1

    # The Listen player leaves a song at 5 s.
    assert tell(f"take 5\n{folder}/01 first.wav") == 0
    until(lambda: now() and now()[0] == "playing" and now()[T] == "01 first")
    assert until(lambda: (player("time-pos") or 0) >= 5)
    until(awake)
    assert until(lambda: player("playlist-count") == 2)
    tell("toggle")
    until(lambda: now()[0] == "paused" and player("pause") is True)
    until(lambda: not awake())
    tell("toggle")
    until(lambda: now()[0] == "playing" and player("pause") is False)
    tell("down-volume")
    until(lambda: now()[VOL] == "90" and player("volume") == 90)
    tell("next")
    until(lambda: now()[T] == "02 second")
    tell("prev")
    until(lambda: now()[T] == "01 first")

    # A game: turned down by default; the choice moves on to keep, then pause.
    tell("content game")
    until(lambda: player("volume") == 31)
    assert now()[GAMES] == "quieter" and now()[0] == "playing"
    tell("games")
    until(lambda: now()[GAMES] == "keep" and player("volume") == 90)
    tell("games")
    until(lambda: now()[GAMES] == "pause" and now()[0] == "paused")
    assert (tmp / "games").read_text() == "pause"
    tell("content off")
    until(lambda: now()[0] == "playing" and player("volume") == 90)
    # What the person paused stays paused after a game.
    tell("toggle")
    tell("content game")
    tell("content off")
    time.sleep(0.3)
    assert now()[0] == "paused" and player("pause") is True
    tell("toggle")
    tell("content watch")
    until(lambda: now()[0] == "paused")
    tell("content off")
    until(lambda: now()[0] == "playing")
    # LID AUDIO off: no lock. The handheld sleeping pauses it, waking goes on.
    (tmp / "lid-sound").write_text("off\n")
    tell("alone")
    until(lambda: not awake())
    (tmp / "lid-sound").unlink()
    tell("wake")
    until(awake)
    tell("rest")
    until(lambda: now()[0] == "paused" and not awake())
    tell("wake")
    until(lambda: now()[0] == "playing")
    # Headphones gone: only behind a closed lid.
    tell("unplugged")
    time.sleep(0.2)
    assert now()[0] == "playing"
    (tmp / "lid-closed").touch()
    tell("unplugged")
    until(lambda: now()[0] == "paused")
    (tmp / "lid-closed").unlink()
    tell("toggle")
    until(lambda: now()[0] == "playing")
    # Another song chosen in Listen takes its place.
    tell("content listen")
    until(gone)
    assert now() is None and not awake()

    # An app drives the player, then leaves a stream behind.
    app = subprocess.Popen(["sleep", "60"])
    assert tell("up") == 0
    assert tell(f"attach {app.pid} radio") == 0
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(str(run / "music-mpv.sock"))
        s.sendall(json.dumps({"command": ["loadfile", str(folder / "01 first.wav")]}).encode() + b"\n")
    assert now() is None and not awake(), "while the app is there the screen and the lock are its own"
    tell("leave 0\nhttp://127.0.0.1:9/none\nSome station")
    until(lambda: now() and now()[URL] == "http://127.0.0.1:9/none")
    until(lambda: (tmp / "phone.log").exists())
    # The app that left it may start again without the sound being taken away.
    tell("content app radio")
    time.sleep(0.2)
    assert now()[0] == "playing"
    tell("content app tv")
    until(lambda: now()[0] == "paused")
    until(lambda: (tmp / "phone.log").read_text() == "on\noff\n")
    tell("stop")
    until(gone)
    app.kill()
    app.wait()

    # An app ended by force takes its sound with it.
    app = subprocess.Popen(["sleep", "60"])
    assert tell("up") == 0 and tell(f"attach {app.pid} radio") == 0
    time.sleep(0.2)
    app.kill()
    app.wait()
    until(gone)

    # Power off's SIGTERM: a stream has no place to save and ends at once; a
    # file's place is saved first. Neither is waited for longer than that.
    for what in ("stream", "file"):
        if what == "file":
            assert tell(f"take 0\n{folder}/01 first.wav") == 0
        else:
            app = subprocess.Popen(["sleep", "60"])
            assert tell("up") == 0 and tell(f"attach {app.pid} radio") == 0
            assert tell("leave 0\nhttp://127.0.0.1:9/none\nSome station") == 0
        until(lambda: now() and now()[0] == "playing")
        time.sleep(0.5)
        pid = int(subprocess.check_output(["pgrep", "-f", "-o", f"{keeper} keep"]))
        started = time.monotonic()
        os.kill(pid, signal.SIGTERM)
        until(lambda: not Path(f"/proc/{pid}").exists() or Path(f"/proc/{pid}/stat").read_text().split()[2] == "Z")
        took = time.monotonic() - started
        assert gone() and took < 0.9, (what, took)
        print(f"SIGTERM, a {what}: gone in {took * 1000:.0f} ms")
    app.kill()
    app.wait()

    # mpv ended by force: the keeper ends by itself, and a stop after that finds nothing.
    assert tell(f"take 0\n{folder}/01 first.wav") == 0
    until(lambda: now() and now()[0] == "playing")
    keeper_pid = int(subprocess.check_output(["pgrep", "-f", "-o", f"{keeper} keep"]))
    subprocess.run(["pkill", "-KILL", "-P", str(keeper_pid)], check=True)
    until(gone)
    assert tell("stop") == 1

    # The keeper itself ended by force: the file that keeps the menu's music silent goes too.
    assert tell(f"take 0\n{folder}/01 first.wav") == 0
    until(lambda: now() and now()[0] == "playing")
    os.kill(int(subprocess.check_output(["pgrep", "-f", "-o", f"{keeper} keep"])), signal.SIGKILL)
    until(lambda: not (run / "music.now").exists())
    subprocess.run(["pkill", "-KILL", "-f", str(run / "music-mpv.sock")])

print("ok")
