"""Current birdOS in-game menu's public process boundary.

Only this adapter knows the present host socket messages, synthetic panel,
and button event bridge. It does not launch a game, a real scope or a
provider, mount a card, or link tests into a program's private functions.
"""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import socket
import struct
import subprocess
import sys
import time


W, H = 720, 480
KEYS = {"Up": 544, "Down": 545, "Left": 546, "Right": 547,
        "A": 305, "B": 304, "Menu": 316}


def build(root, work, compiler):
    exe = work / "bird-game-menu"
    # Complete program (the real entry point plus its local app libraries).
    # Redirect configurable service roots to fixtures; no source modification.
    subprocess.run([compiler, "-O1", "-std=gnu11",
                    f"-I{root / 'apps/kit'}", f"-I{root / 'tools/system'}",
                    f"-I{root / 'tools/phone'}",
                    f'-DBIRD_MUSIC_RUN="{work}/music"',
                    f'-DBIRD_PERF_ROOT="{work}/perf"',
                    f'-DBIRD_RUN="{work}/perf/run"',
                    "-o", exe, root / "apps/game-menu/game-menu.c",
                    root / "apps/guide/guide.c", root / "apps/notes/notes.c",
                    root / "apps/patches/patches.c", root / "apps/kit/bird-kit.c",
                    root / "apps/kit/qrcodegen.c", "-lm"],
                   check=True, timeout=120)
    return exe


class Menu:
    def __init__(self, exe, directory, game, recents=(), selected=None):
        self.directory = directory
        directory.mkdir()
        self.roms = directory / "roms"
        game = self.roms / game
        # Names only: no fake ROM or save files. The synthetic scope
        # responds to a list query and accepts no launch request.
        scope = directory / "scope"
        lines = "a" * 32 + "\n" + "".join(
            f"{name}\t{self.roms / 'GB' / (name + '.gb')}\n" for name in recents)
        scope.write_text(
            "#!/bin/sh\n"
            "case $1 in\n"
            f"switch-list) {'printf %s ' + shlex.quote(lines) if recents else 'exit 1'} ;;\n"
            "switch-warm) : ;;\n"
            "*) exit 2 ;;\n"
            "esac\n", encoding="utf-8")
        scope.chmod(0o700)
        (directory / "keys").touch()
        (directory / "battery").write_text("80\n", encoding="ascii")
        (directory / "left").write_text("90\n", encoding="ascii")
        (directory / "layout").write_text("normal\n", encoding="ascii")
        (directory / "style").write_text("colour\n", encoding="ascii")
        (directory / "words").mkdir()
        (directory / "home").mkdir()
        (directory / "media").mkdir()
        os.mkfifo(directory / "pad")

        self.panel = os.memfd_create("conformance-panel")
        os.ftruncate(self.panel, W * H * 4)
        self.host, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.host.settimeout(5)
        self.pad = os.open(directory / "pad", os.O_RDWR)

        paths = {
            "HOME": "home", "KIT_PAD": "pad", "KIT_RUN": ".", "KIT_LIGHT": "light",
            "KIT_DIMMING": "dimming", "KIT_LAYOUT": "layout", "KIT_LAYOUT_STYLE": "style",
            "KIT_WORDS": "words", "KIT_CONTROLS": "controls", "KIT_LOOK": "look",
            "BIRD_LOCK": "lock", "MENU_KEYS": "keys", "MENU_SCOPE": "scope",
            "MENU_ROMS": "roms", "MENU_ART": "art", "MENU_CARD": "no-display-device",
            "MENU_BATTERY": "battery", "MENU_LEFT": "left", "MENU_DPAD": "no-dpad-device",
            "BIRD_MEDIA": "media", "BIRD_GUIDE_STATE": "places", "BIRD_GUIDE_SHARE": ".",
            "BIRD_NOTES": "notes", "BIRD_NOTES_FORM": "notes-form",
            "BIRD_PATCH_INDEX": "patch-index", "BIRD_PATCH_RECORDS": "patches.tsv",
            "BIRD_ROMS": "roms", "BIRD_PATCH_QUEUE": "patch-queue",
        }
        env = {name: str(directory / leaf) for name, leaf in paths.items()}
        env.update(PATH=os.environ["PATH"], LANG="C", KIT_LANGUAGE="en")
        # The documented host protocol gives the menu a display and a
        # sequenced-packet socket at descriptors 3 and 4.
        bridge = (
            "import os,fcntl,sys;"
            "p=fcntl.fcntl(int(sys.argv[1]),fcntl.F_DUPFD_CLOEXEC,10);"
            "s=fcntl.fcntl(int(sys.argv[2]),fcntl.F_DUPFD_CLOEXEC,10);"
            "os.dup2(p,3);os.dup2(s,4);os.closerange(5,1024);"
            "os.execv(sys.argv[3],[sys.argv[3]])"
        )
        self.log = (directory / "menu.log").open("w+")
        self.process = subprocess.Popen(
            [sys.executable, "-c", bridge, str(self.panel), str(child.fileno()), str(exe)],
            cwd=directory, env=env, pass_fds=(self.panel, child.fileno()),
            stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log)
        child.close()
        self.send("game", str(game))
        if selected is not None:
            self.send("at", selected)
        # Resume is provided by the menu itself. The host's one legitimate
        # settings row makes the ordinary navigation intent unambiguous.
        self.send("row", "settings", "ALL SETTINGS", "", "", "EVERYTHING ELSE")
        self.send("go")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        self.host.close()
        if self.process.poll() is None:
            # Test cleanup only; no game or save process was started.
            try:
                self.process.wait(3)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(3)
        os.close(self.panel)
        os.close(self.pad)
        self.log.close()

    def send(self, *fields):
        self.host.sendall("\t".join(fields).encode("utf-8"))

    def packet(self):
        text = self.host.recv(1024)
        return text.decode("utf-8").split("\t") if text else []

    def picture_is_ready(self):
        answer = self.packet()
        assert len(answer) == 5 and answer[0] == "show", answer
        x, y, w, h = map(int, answer[1:])
        assert 0 <= x < W and 0 <= y < H and w > 0 and h > 0
        assert x + w <= W and y + h <= H
        assert any(self.picture()), "empty synthetic display"
        return (x, y, w, h)

    def picture(self):
        data = os.pread(self.panel, W * H * 4, 0)
        assert len(data) == W * H * 4
        return data

    def press(self, name):
        key = KEYS[name.removesuffix(" (quick second tap)")]
        for value in (1, 0):
            # Real Linux input_event shape for this 64-bit host's FIFO;
            # this belongs only to the physical-input adapter.
            os.write(self.pad, struct.pack("<qqHHi", 0, 0, 1, key, value) + bytes(24))
        time.sleep(.035)

    def settled_picture(self):
        # A visual state must come to rest, but no performance threshold
        # or image checksum is the product contract.
        end = time.monotonic() + 5
        previous = self.picture()
        while time.monotonic() < end:
            time.sleep(.15)
            current = self.picture()
            if current == previous:
                return current
            previous = current
        raise AssertionError("picture did not settle")

    def finish(self, *, expected=None):
        answer = []
        while packet := self.packet():
            if packet[0] != "show":
                answer.append(packet)
        assert answer == ([] if expected is None else [["pick", expected]]), answer
        assert self.process.wait(3) == 0
        assert not (self.directory / "switch-pick").exists(), "unexpected switch request"
        assert not (self.directory / "keys").stat().st_size, "unexpected device-directed keys"
