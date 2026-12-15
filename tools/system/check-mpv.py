"""Run the built player on synthetic audio inside the disposable Linux guest."""
import hashlib
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time


def play(folder, track, expected, action):
    ipc = folder / "mpv.sock"
    ipc.unlink(missing_ok=True)
    args = ["/usr/bin/mpv", "--bird-positions", "--pause", "--vo=null", "--ao=null",
            "--audio-display=no", "--input-gamepad=no", "--input-default-bindings=no",
            "--input-conf=/flash/bird/mpv-input.conf", "--msg-level=all=warn",
            f"--input-ipc-server={ipc}", str(track)]
    env = dict(HOME="/storage", LANG="C", PATH="/usr/bin:/bin", XDG_RUNTIME_DIR=str(folder))
    with subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL) as child, \
            socket.socket(socket.AF_UNIX) as sock:
        try:
            deadline = time.monotonic() + 10
            sock.settimeout(4)
            while True:
                try:
                    sock.connect(str(ipc))
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    assert child.poll() is None and time.monotonic() < deadline
                    time.sleep(.02)
            stream = sock.makefile("rb")

            def command(*args):
                sock.sendall(json.dumps(dict(command=args, request_id=1)).encode() + b"\n")
                while True:
                    reply = json.loads(stream.readline())
                    if reply.get("request_id") == 1:
                        if args[0] != "get_property":
                            assert reply["error"] == "success", (args, reply)
                        return reply.get("data")

            def prop(name):
                return command("get_property", name)

            def at(pos):
                while time.monotonic() < deadline:
                    value = prop("time-pos")
                    if value is not None and abs(value - pos) < .05 and prop("seeking") is False:
                        return
                    time.sleep(.02)
                raise AssertionError((pos, value))

            at(expected)
            assert prop("audio-codec-name") == "pcm_s16le" and prop("volume") == 73
            assert prop("pause") and not prop("mute")
            assert prop("save-position-on-quit") is (action not in ("opt-out", "manual"))
            command("seek", 18.25, "absolute+exact")
            at(18.25)
            if action == "replace":
                command("loadfile", str(track.with_name("Next.wav")), "replace")
                at(0)
                assert prop("filename") == "Next.wav" and prop("audio-codec-name") == "pcm_s16le"
            elif action == "disable":
                command("set_property", "save-position-on-quit", False)
                assert prop("save-position-on-quit") is False
            elif action == "manual":
                command("write-watch-later-config")
                command("seek", 20, "absolute+exact")
                at(20)
            if action == "interrupt":
                child.kill()
                assert child.wait(timeout=4) < 0
            elif action == "finish":
                command("seek", 29.5, "absolute+exact")
                at(29.5)
                command("cycle", "pause")
                assert child.wait(timeout=5) == 0
            else:
                sock.sendall(b'{"command":["quit"]}\n')
                assert child.wait(timeout=4) == 0
            stream.close()
        finally:
            if child.poll() is None:
                child.kill()


def check(folder):
    # Isolate the fixed /storage path. No fallback to the caller's HOME.
    os.unshare(os.CLONE_NEWNS)
    subprocess.run(["mount", "--make-rprivate", "/"], check=True)
    subprocess.run(["mount", "--bind", folder, "/storage"], check=True)
    root = Path("/storage")
    assert folder.samefile(root)
    cfg, state = root / ".config/mpv", root / ".local/state/mpv"
    for d in (cfg, state):
        (d / "watch_later").mkdir(parents=True)
    track = root / "One tune.wav"
    data = b"\x01\x10\x01\xf0" * (4000 * 30)
    track.write_bytes(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", len(data) + 36,
                                  b"WAVE", b"fmt ", 16, 1, 1, 8000, 16000, 2, 16,
                                  b"data", len(data)) + data)
    track.with_name("Next.wav").write_bytes(track.read_bytes())
    key = hashlib.md5(os.fsencode(track)).hexdigest().upper()
    saved = state / "bird-positions" / key
    conf = cfg / "mpv.conf"
    original = {conf: b"volume=73\n[custom]\nsave-position-on-quit=no",
                cfg / "input.conf": b"SPACE seek 66\n",
                cfg / "watch_later" / key: b"start=8.5\nsid=2\n",
                state / "watch_later" / key: b"start=12.5\naid=no\nmute=yes\nfuture=keep\n",
                state / "watch_later/notes": b"start=3\nmute=yes\n"}
    for path, data in original.items():
        path.write_bytes(data)
    for expected, action in ((12.5, "disable"), (12.5, "quit"), (18.25, "interrupt"),
                             (18.25, "finish"), (0, "replace"), (18.25, "finish"),
                             (0, "opt-out"), (0, "manual")):
        before = saved.read_bytes() if saved.exists() else None
        if action == "opt-out":
            original[conf] = b"volume=73\nsave-position-on-quit=no\n"
            conf.write_bytes(original[conf])
        play(folder, track, expected, action)
        assert all(path.read_bytes() == data for path, data in original.items())
        if action == "disable":
            assert not saved.exists()
            continue
        header, value, mtime = saved.read_text().split()
        pos = float(value)
        assert (header, mtime) == ("bird-mpv-1", "0")
        if action in ("quit", "replace", "manual"):
            # Audio can land one decoded sample before the requested time.
            assert abs(pos - 18.25) <= 1 / 8000 + 1e-6, pos
        elif action == "finish":
            assert pos == 0
        else:
            assert saved.read_bytes() == before
        print("Verified MPV position", action, pos, flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="mpv-") as tmp:
        check(Path(tmp))
