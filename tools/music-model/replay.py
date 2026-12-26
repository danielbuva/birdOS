#!/usr/bin/env python3
"""The real keeper (tools/music/bird-music.c) told random words, with a player that only pretends to play.

    replay.py [--runs 40] [--seed 1] [--source FOLDER]

After every word it has to do what `model.blood` says: sound or not, the lock that keeps a closed lid from
sleeping, Wi-Fi, and the state it shows. FOLDER holds another bird-music.c and bird-music.h."""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import fcntl
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]

PLAYER = r'''#!/usr/bin/env python3
import json, os, socket, sys, threading, time
path = next(a.split("=", 1)[1] for a in sys.argv if a.startswith("--input-ipc-server="))
state = {"pause": False, "loaded": "", "volume": 100, "at": 0}
clients, lock = [], threading.Lock()
def tell(**what):
    line = (json.dumps(what, separators=(",", ":")) + "\n").encode()
    for c in list(clients):
        try: c.sendall(line)
        except OSError: clients.remove(c)
def loaded(name):
    time.sleep(float(os.environ.get("LOADS", ".03")))
    with lock:
        if state["loaded"] == name: tell(event="playback-restart")
def serve(c):
    clients.append(c)
    for line in c.makefile():
        command = json.loads(line)["command"]
        with lock:
            if command[0] == "set_property": state[command[1]] = command[2]
            elif command[0] == "loadfile" and command[2] == "replace":
                state["loaded"] = command[1]
                threading.Thread(target=loaded, args=(command[1],), daemon=True).start()
            elif command[0] == "stop":
                state["loaded"] = ""
                tell(event="end-file", reason="stop")
                tell(event="property-change", id=3, name="idle-active", data=True)
            elif command[0] == "seek": tell(event="playback-restart")
            elif command[0] == "quit": os._exit(0)
            elif command[0] == "state": c.sendall((json.dumps({"state": state}) + "\n").encode())
s = socket.socket(socket.AF_UNIX); s.bind(path); s.listen()
while True: threading.Thread(target=serve, args=(s.accept()[0],), daemon=True).start()
'''


class Keeper:
    def __init__(self, folder, source):
        self.top, self.run, self.exe = folder, folder/"run", folder/"bird-music"
        self.song = "/LISTEN/one.wav"
        self.run.mkdir()
        self.script("mpv", PLAYER)
        self.script("spawn", '#!/bin/sh\nwhile [ "${1#--}" != "$1" ]; do shift; done\n"$@" >/dev/null 2>&1 &\n')
        self.script("phone", f"#!/bin/sh\n: >{folder}/wifi.$$\ncat >/dev/null\nrm {folder}/wifi.$$\n")
        names = {"RUN": self.run, "MPV": folder/"mpv", "PHONE": folder/"phone", "SELF": self.exe,
                 "SPAWN": folder/"spawn", "GAMES": folder/"games",
                 "LID_SETTING": folder/"lid-sound", "LID": folder/"lid-closed"}
        subprocess.run(["cc", "-std=gnu11", "-O1", *[f'-DBIRD_MUSIC_{k}="{v}"' for k, v in names.items()],
                        f"-I{source}", f"-I{ROOT}/tools/system", str(source/"bird-music.c"), "-o", str(self.exe)], check=True)

    def script(self, name, text):
        (self.top/name).write_text(text)
        (self.top/name).chmod(0o755)

    def tell(self, words):
        return not subprocess.run([self.exe, "tell", words]).returncode

    def player(self):
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(3)
            s.connect(str(self.run/"music-mpv.sock"))
            s.sendall(b'{"command":["state"]}\n')
            for line in s.makefile():
                if '"state"' in line:
                    return json.loads(line)["state"]

    def seen(self):
        """(sound, lock, Wi-Fi, state shown), or None without a keeper"""
        try:
            shown = (self.run/"music.now").read_text().split("\n")[0]
            p = self.player()
        except (FileNotFoundError, ConnectionError):
            return None
        try:
            with open(self.run/"music-awake", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            awake = False
        except OSError:
            awake = True
        return bool(p["loaded"]) and not p["pause"], awake, any(self.top.glob("wifi.*")), shown

    def settled(self, want):
        end = time.monotonic() + 1.5
        while True:
            got = self.seen()
            if got == want or time.monotonic() > end:
                return got
            time.sleep(.01)


def one(k, chance, steps):
    """What the person wants is `wish`: the last word on the row they pressed."""
    said, app = [], None
    choice = "quieter"
    (k.top/"games").unlink(missing_ok=True)
    stream = chance.random() < .4
    if stream:
        app = subprocess.Popen(["sleep", "60"])
        assert k.tell("up") and k.tell(f"attach {app.pid} radio")
        with socket.socket(socket.AF_UNIX) as s:    # what the app had loaded
            s.connect(str(k.run/"music-mpv.sock"))
            s.sendall(b'{"command":["loadfile","http://127.0.0.1:9/none","replace"]}\n')
            time.sleep(.02)
        k.tell("leave 0\nhttp://127.0.0.1:9/none\nStation")
        said.append("the radio is left playing")
    else:
        at = chance.choice([0, 5])
        assert k.tell(f"take {at}\n{k.song}")
        while not (k.run/"music.now").exists():     # a word before that is lost: nobody is that fast
            time.sleep(.002)
        said.append(f"a song is left playing at {at} s")
    wish, held, card, shut, rests = True, False, "off", False, False
    lid_plays = chance.random() < .7
    (k.top/"lid-sound").write_text("on\n" if lid_plays else "off\n")
    (k.top/"lid-closed").unlink(missing_ok=True)
    if chance.random() < .5:                        # else the next word comes before it has loaded
        k.settled((True, lid_plays, stream, "playing"))
    try:
        for _ in range(steps):
            what = chance.choice(["toggle", "toggle", "card", "card", "card", "games", "lid", "lid"])
            if shut:                                # what bird-standby says, and nobody presses anything
                (k.top/"lid-closed").unlink()
                k.tell("wake")
                what, shut, rests = "the lid opens", False, False
            elif what == "lid":
                shut, what = True, "the lid closes"
                (k.top/"lid-closed").touch()
                if lid_plays and wish and not held:
                    k.tell("alone")
                    if chance.random() < .5:
                        k.tell("unplugged")
                        what, wish = "the lid closes, headphones are pulled out", False
                rests = not (lid_plays and wish and not held)
                if rests:
                    k.tell("rest")
            elif what == "toggle" and card in ("off", "game"):
                if held:                            # the row says PLAY when nothing sounds
                    what, wish, held = "toggle (PLAY, while the game holds it)", True, False
                else:
                    wish = not wish
                k.tell("toggle")
            elif what == "card":
                card = chance.choice(["game", "watch", "app tv"]) if card == "off" else "off"
                what = f"content {card}"
                held = card in ("watch", "app tv") or card == "game" and choice == "pause"
                k.tell(what)
            elif what == "games" and card == "game":
                choice = {"quieter": "keep", "keep": "pause", "pause": "quieter"}[choice]
                what = f"in games: {choice}"
                held = choice == "pause"
                k.tell("games")
            else:
                continue
            said.append(what)
            sound = wish and not held and not rests
            want = sound, sound and lid_plays, sound and stream, "playing" if sound else "paused"
            if chance.random() < .3:
                continue                            # the next word at once
            time.sleep(.05)
            got = k.settled(want)
            if got != want:
                return said, want, got
    finally:
        k.tell("stop")
        if app:
            app.kill()
            app.wait()
        end = time.monotonic() + 3
        while (k.run/"music-mpv.sock").exists() and time.monotonic() < end:
            time.sleep(.01)
        time.sleep(.05)
    return None


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--runs", type=int, default=40)
    ask.add_argument("--seed", type=int, default=1)
    ask.add_argument("--source", type=Path, default=ROOT/"tools/music")
    args = ask.parse_args()
    bad = 0
    kinds = {}
    with tempfile.TemporaryDirectory(prefix="bird-music-") as top:
        k = Keeper(Path(top), args.source.resolve())
        for n in range(args.runs):
            found = one(k, random.Random(args.seed + n), 8)
            if found:
                bad += 1
                said, want, got = found
                kinds.setdefault((said[-1], want, got), said)
    for (last, want, got), said in sorted(kinds.items(), key=lambda item: len(item[1]))[:6]:
        print("\n".join(f"  {s}" for s in said))
        print(f"    sound, lock, Wi-Fi, shown: {got}, wanted {want}")
    print(f"{args.runs} runs, {bad} not as described")
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
