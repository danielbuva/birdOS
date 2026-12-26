#!/usr/bin/env python3
"""handheld-check.py against a made-up emulator: a process list, a sound card
and the command port. Nothing here says anything about a handheld."""
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent


def run(tmp, *, saves, cmdline=b"retroarch\0-L\0/usr/lib/libretro/x1_libretro.so\0"):
    proc, alsa, storage = tmp / "proc/7", tmp / "asound/card0/pcm0p/sub0", tmp / "storage"
    proc.mkdir(parents=True)
    alsa.mkdir(parents=True)
    (storage / "bird-data/Bird/log").mkdir(parents=True)
    (proc / "cmdline").write_bytes(cmdline)
    (alsa / "status").write_text("state: RUNNING\n")
    port = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    port.bind(("127.0.0.1", 0))

    def emulator():
        while True:
            try:
                text, sender = port.recvfrom(100)
            except OSError:
                return
            if text == b"GET_STATUS":
                port.sendto(b"GET_STATUS PLAYING x1,bird-x1,crc32=0", sender)
            elif text == b"SAVE_STATE":
                if saves:
                    state = storage / "bird-data/States/x1_p2/X1/bird-x1.d88/bird-x1.state"
                    state.parent.mkdir(parents=True)
                    state.write_text("x")
                    time.sleep(0.5)
                (proc / "cmdline").unlink()  # and the person leaves

    threading.Thread(target=emulator, daemon=True).start()
    env = dict(os.environ, CHECK_PROC=str(tmp / "proc"), CHECK_ALSA=str(tmp / "asound"), CHECK_STORAGE=str(storage),
               CHECK_PORT=str(port.getsockname()[1]), CHECK_WAIT="10")
    done = subprocess.run([sys.executable, "-B", str(HERE / "handheld-check.py"), "X1"], env=env,
                          input="y\ny\ny\n", capture_output=True, text=True, timeout=90)
    port.close()
    return done, (storage / "bird-data/Bird/log/new-systems-check.txt").read_text()


with tempfile.TemporaryDirectory() as directory:
    done, log = run(pathlib.Path(directory) / "good", saves=True)
    assert done.returncode == 0 and "X1: all passed" in log, done.stdout + done.stderr
    assert "sound out" in log and "save" in log
    done, log = run(pathlib.Path(directory) / "menu", saves=True,
                    cmdline=b"retroarch\0--bird-session\0x1\0x1\0/storage/roms/X1/bird-x1.d88\0")
    assert done.returncode == 0 and "X1: all passed" in log, done.stdout + done.stderr
    done, log = run(pathlib.Path(directory) / "bad", saves=False)
    assert done.returncode == 1 and "FAILED: save" in log, done.stdout + done.stderr
print("PASS the handheld check records what passed and what failed")
