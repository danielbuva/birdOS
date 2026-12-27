#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One of everything a person can open, from the menu's request to its program.

The whole of bird-scope with every fixed path moved below a temporary folder, so
no root is needed. A book, a film and a song have no emulator and no save folder:
8ae21b36 took the length of that missing name, and all three crashed. Stand-ins:
the programs, the kiosk, bird-init's socket, and play()'s own group of processes,
which test-app-start.py and check-run.py try for real."""
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
import threading

from systemd_fixture import systemd_flags

ROOT = Path(__file__).resolve().parents[3]
CC, CFLAGS, LIBS = systemd_flags()
# The real child(), without the scope around it.
PLAY = r'''static int play(struct game *g, struct scope *s)
{
    int gate[2], status;
    (void)s;
    if (kiosk(g) && !kiosk_wait(g))
        return 98;
    if (pipe2(gate, O_CLOEXEC))
        return 97;
    fflush(stdout);
    pid_t pid = fork();
    if (!pid) {
        close(gate[1]);
        child(g, gate[0]);
    }
    if (write(gate[1], "0123456789abcdef0123456789abcdefA", 33) != 33 || waitpid(pid, &status, 0) != pid)
        return 96;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}

'''


class Card:
    def __init__(self, top):
        self.top = top

    def put(self, path, data="x"):
        path = self.top / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path

    def program(self, path, name=None):
        self.put(path, f'#!/bin/sh\necho "{name or Path(path).name}" "$@" >"{self.top}/opened"\n').chmod(0o755)

    def build(self):
        source = self.top / "source"
        source.mkdir()
        for old in (ROOT / "tools/system").glob("bird-*.[ch]"):
            text = re.sub(r'"/(?=(?:storage|run|var|flash|usr|sys)\b)', f'"{self.top}/', old.read_text())
            if old.name == "bird-run.h":
                text, found = re.subn(r"^static int play\(.*?^}\n", lambda _: PLAY, text, flags=re.M | re.S)
                assert found == 1
                # What follows a game in the background is not for this test.
                text = text.replace("start_saves(true);", "")
            (source / old.name).write_text(text)
        # What the build mounts from launcher/ beside them.
        notice = (ROOT / "launcher/bird-notice.h").read_text()
        (source / "bird-notice.h").write_text(re.sub(r'"/(?=run/)', f'"{self.top}/', notice))
        (source / "bird-layout.h").write_text((ROOT / "launcher/bird-layout.h").read_text().replace('"/storage/', f'"{self.top}/storage/'))
        for name, more in (("tuples", ()), ("others", ("others",))):
            (source / f"content-{name}.h").write_bytes(subprocess.check_output(
                ["bash", ROOT / "tools/system/content-tuples.sh", ROOT / "kernel/rocknix/stock-root/run-content.sh", *more]))
        self.scope = self.top / "bird-scope"
        subprocess.run([CC, "-std=gnu11", "-O1", "-g", "-w", *CFLAGS, "-o", self.scope, source / "bird-scope.c", *LIBS], check=True)

    def fill(self):
        """What a handheld has once applications are ready."""
        for folder in ("run/bird", "var/log", "var/run/0-runtime-dir", "storage/.config/profile.d", "storage/roms/ports",
                       "storage/roms/savestates/psp/ppsspp-sa", "storage/bird-data/Bird/log", "storage/bird-data/Bird/state",
                       "run/bird/portmaster-pycache"):
            (self.top / folder).mkdir(parents=True)
        (self.top / "storage/roms/Ports").symlink_to("ports")
        self.put("run/bird/application-contract-ready", "contract_revision=bird-application-v1\npublished_uptime=0.42\n")
        self.put("sys/devices/system/cpu/cpufreq/policy0/scaling_governor")
        self.put("storage/.config/system/configs/system.cfg", "system.language=en\n")
        self.put("storage/.config/retroarch/retroarch.cfg", 'video_fullscreen_x = "0"\nvideo_fullscreen_y = "0"\n'
                 'network_cmd_enable = "true"\nnetwork_cmd_port = "55355"\nconfig_save_on_exit = "false"\n')
        self.put("storage/.config/ppsspp/PSP/SYSTEM/ppsspp.ini", "[General]\n")
        self.put("storage/bird-data/Bird/state/save-profile", "bird-saves-v1\n")
        self.put("storage/bird-data/Bird/state/saves-p2", "")
        self.put("usr/lib/libretro/snes9x_libretro.so")
        self.put("usr/lib/libretro/snes9x_libretro.info")
        self.put("usr/lib/bird/core-id/snes9x", "0" * 64 + "_" + "0" * 64 + "\n")
        for name in ("usr/bin/retroarch", "usr/bin/ppsspp", "usr/bin/start_drastic.sh", "usr/bin/bash", "usr/bin/mpv",
                     "flash/bird/bird-mpv-player.sh", "flash/bird/bird-mpv-controls",
                     "flash/bird/bird-input-tester", "usr/lib/koreader/luajit"):
            self.program(name)
        self.put("usr/lib/koreader/reader.lua")
        self.put("usr/lib/libdrastouch.so")
        # The person's own DraStic (bird-drastic.h): its sizes and build ID.
        for name, size in (("drastic", 1581200), ("system/drastic_bios_arm7.bin", 16384),
                           ("system/drastic_bios_arm9.bin", 4096), ("drastic_logo_0.raw", 120000),
                           ("drastic_logo_1.raw", 120000), ("game_database.xml", 1)):
            # The build ID, and a section table inside the file.
            build = (bytes(40) + struct.pack("<Q10xHH", 64, 64, 1) + bytes(558) +
                     bytes.fromhex("7a5e0e5fc6e52e6e8f5499c3d4d667ef51db0748")) if name == "drastic" else b""
            self.put(f"storage/bird-data/DraStic/{name}", build.ljust(size, b"\0")).chmod(0o755)
        self.put("storage/roms/ports/PortMaster/.bird-release-complete", "one\n")
        self.put("run/bird/ports-ready", "one\n")
        self.put("flash/bird/bird-kiosk", f'#!/bin/sh\n: >"{self.top}/run/bird/kr"\n'
                 f'mv "{self.top}/run/bird/kr" "{self.top}/run/bird/kiosk-ready"\nexec sleep 100\n').chmod(0o755)
        self.app("reader", "opens\tREAD/Comics\n")

    def app(self, name, more):
        """An installed app, mounted already."""
        text = (f"birdapp\t1\nid\t{name}\nnumber\t1\nversion\t1.0\nname\tReader\nstart\twindow\tbin/run\n"
                f"row\ttools\tREADER\n{more}").encode()
        data = bytes(4096) + text + b"birdapp1" + struct.pack("<IIQQ", len(text), 0, 4096, 0)
        self.put(f"storage/bird-data/Bird/apps/{name}-1.birdapp", data)
        self.put("storage/bird-data/Bird/apps/installed.tsv",
                 f"bird-apps 1\napp\t{name}\t1\t1.0\t{len(data)}\tREADER\n{more.replace('opens', 'opens' + chr(9) + name)}end\t2\n")
        self.put(f"run/bird/apps/{name}-1/app.tsv", text)
        self.program(f"run/bird/apps/{name}-1/bin/run", "app")

    def open(self, request, command="run", want=0):
        """What was started, or why nothing was."""
        opened, asked = self.top / "opened", self.put("run/bird/bird-launch-request", request)
        opened.unlink(missing_ok=True)
        logs = self.top / "storage/bird-data/Bird/log"
        for old in logs.iterdir():
            old.unlink()
        with (self.top / "said").open("w+") as said:
            status = subprocess.run([self.scope, command, asked], stdout=said, stderr=said, timeout=30).returncode
        assert not list((self.top / "run/bird").glob("content-runner-*")), f"{request!r} left its lease, status {status}"
        assert status == want, (request, status, (self.top / "said").read_text(),
                             "".join(p.read_text() for p in logs.iterdir()))
        assert not asked.exists(), f"{request!r} would start again"
        return opened.read_text().replace(f"{self.top}/", "/").rstrip("\n") if opened.exists() else None


with tempfile.TemporaryDirectory(prefix="bird-open.") as tmp:
    card = Card(Path(tmp))
    card.build()
    card.fill()
    init = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    init.bind(f"{tmp}/run/bird/init.sock")

    def answer():
        while True:
            question, sender = init.recvfrom(200)
            init.sendto(b"done" if question == b"state bird-mounts" else b"running", sender)
    threading.Thread(target=answer, daemon=True).start()

    media, roms, saves = "storage/media", "storage/roms", "/storage/bird-data"
    everything = (
        ("a book", 7, f"{media}/READ/A Book.epub", "x", "luajit reader.lua {}"),
        ("a comic", 7, f"{media}/READ/A Comic.cbz", "x", "luajit reader.lua {}"),
        ("an old comic", 7, f"{media}/READ/A Comic.CBR", "x", "luajit reader.lua {}"),
        ("a film", 6, f"{media}/WATCH/A Film.mkv", "x", "bird-mpv-player.sh {} kiosk"),
        ("a song", 6, f"{media}/LISTEN/A Song.mp3", "x", "bird-mpv-player.sh {} kiosk"),
        ("a file an app opens", 7, f"{media}/READ/Comics/One.cbz", "x", "app {}"),
        ("a port", 3, f"{roms}/Ports/A Port.sh", "x", "bash /storage/roms/ports/A Port.sh"),
        ("a PSP game", 1, f"{roms}/PSP/A Game.iso", "x", "ppsspp --pause-menu-exit {}"),
        ("a DS game", 1, f"{roms}/NDS/A Game.nds", "x", "start_drastic.sh {}"),
        ("a game", 1, f"{roms}/SNES/A Game.sfc", "x", "retroarch --bird-session snes snes9x {} "
         f"{saves}/Saves/snes9x_p2/SNES/A Game.sfc {saves}/States/snes9x_p2_s1/SNES/A Game.sfc"),
        ("a song kept from that game", 6, f"{media}/LISTEN/Kept.song", "BIRDSONG1\nSNES/A Game.sfc\nsnes9x\n0\nx",
         "retroarch --bird-session snes snes9x /storage/roms/SNES/A Game.sfc "
         f"{saves}/Saves/snes9x_p2/SNES/A Game.sfc {saves}/States/snes9x_p2_s1/SNES/A Game.sfc"),
    )
    for what, kind, path, data, program in everything:
        file = card.put(path, data)
        opened = card.open(f"{kind}\n-\nNAME\n{file}\n")
        assert opened == program.format(f"/{path}"), (what, opened)
        print(f"ok - {what}")
    assert card.open("reader\n", "app") == "app"
    print("ok - an app")

    # DSperate, the second emulator for DS (bird-dsperate.h). No build has it yet: the program is the switch.
    ds, options = roms + "/NDS/A Game.nds", "--saves {} --states /storage/roms/savestates/nds/dsperate /{}"
    first = "dsperate --defaults /usr/share/dsperate/birdos.ini --default ui.language={} --default user.language={} "

    def play(saves="/storage/roms/NDS", ui="en", number=1, want=0):
        (card.top / "run/bird/kiosk-ready").unlink(missing_ok=True)
        opened = card.open(f"1\n-\nNAME\n{card.top / ds}\n", want=want)
        if want:
            assert opened is None, opened
            return
        assert opened == first.format(ui, number) + options.format(saves, ds), opened
        assert not (card.top / "run/bird/kiosk-ready").exists(), "a compositor started"

    (card.top / "usr/bin").mkdir(exist_ok=True)
    card.put("usr/share/dsperate/birdos.ini")
    card.put("usr/bin/dsperate", f'#!/bin/sh\necho "dsperate $*" >"{tmp}/opened"\nenv >"{tmp}/env"\n').chmod(0o755)
    choices = card.put("storage/bird-data/Bird/state/play-choices", f"system:NDS\t-\tsaver\n")
    assert card.open(f"1\n-\nNAME\n{card.top / ds}\n") == f"start_drastic.sh /{ds}"
    print("ok - DraStic stays the usual one")
    choices.write_text("system:NDS\tdsperate\t-\n")
    play()
    given = (card.top / "env").read_text().splitlines()
    assert "SDL_VIDEODRIVER=kmsdrm" in given and "XDG_CONFIG_HOME=/storage/.config" in given
    assert not [line for line in given if line.startswith(("WAYLAND_DISPLAY=", "J_CONF="))]
    # Settings meant for DraStic's starter don't concern it, and it needs no compositor's files.
    settings = card.top / "storage/.config/system/configs/system.cfg"
    before = settings.read_text()
    settings.write_text(before + "nds.cpugovernor=ondemand\n")
    play()
    settings.write_text(before)
    choices.write_text(f"system:NDS\tdsperate\t-\n{card.top / ds}\tdrastic\t-\n")
    assert card.open(f"1\n-\nNAME\n{card.top / ds}\n") == f"start_drastic.sh /{ds}"
    print("ok - DSperate when it is chosen, without a compositor")
    choices.unlink()
    (card.top / "storage/bird-data/DraStic").rename(card.top / "drastic-away")
    play()
    print("ok - DSperate when there is no DraStic")
    state = card.top / "storage/bird-data/Bird/state"
    for code, number in (("fr", 2), ("es", 5), ("ja", 1)):
        (state / "language").write_text(code + "\n")
        play(ui=code, number=number)
    (state / "game-language").write_text("off\n")
    (state / "language").write_text("de\n")
    play(ui="de")
    (state / "language").unlink()
    (state / "game-language").unlink()
    print("ok - DSperate speaks the menu's language")
    # The save is where DraStic has it.
    backup = card.top / "storage/.config/drastic/backup"
    backup.parent.mkdir(parents=True, exist_ok=True)
    backup.symlink_to(card.top / "storage/roms/NDS")
    play()          # the same folder, by its own name
    backup.unlink()
    card.put("storage/.config/drastic/backup/A Game.dsv", "old")
    play("/storage/.config/drastic/backup")
    other = card.put("storage/roms/NDS/A Game.dsv", "new")
    play(want=1)
    other.unlink()
    (backup / "A Game.dsv").unlink()
    backup.rmdir()
    print("ok - DSperate and DraStic have one save, and two that differ start nothing")
    who = card.put("run/bird/player", "ana\n")
    play("/storage/bird-data/Bird/players/ana/nds")
    assert f"XDG_CONFIG_HOME={tmp}/storage/.config/bird-players/ana" in (card.top / "env").read_text().splitlines()
    who.write_text("-\n")
    play(want=1)
    who.unlink()
    print("ok - another player has saves and settings of their own")
    (card.top / "drastic-away").rename(card.top / "storage/bird-data/DraStic")
    (card.top / "usr/bin/dsperate").unlink()

    # In a build with parts these paths lead nowhere until the part is attached. Nothing can be
    # attached here, so each has to name its own part. A book went on without, and never opened.
    def away(path, part):
        path = card.top / path
        path.rename(path.with_name(path.name + ".whole"))
        path.symlink_to(f"{card.top}/run/bird/packs/{part}/{path.name}")

    for part, path, title, opens in (
            ("koreader", "usr/lib/koreader", "BOOKS", ("a book", "a comic")),
            ("mpv", "usr/bin/mpv", "THE PLAYER", ("a film", "a song")),
            ("ppsspp", "usr/bin/ppsspp", "PSP", ("a PSP game",)),
            ("retroarch", "usr/bin/retroarch", "RETROARCH", ("a game",))):
        away(path, part)
        for what, kind, path, data, _ in everything:
            if what in opens:
                file = card.put(path, data)
                opened = card.open(f"{kind}\n-\nNAME\n{file}\n", want=76)
                assert opened == f"bird-input-tester --part-damaged {title}", (what, opened)
                print(f"ok - {what} asks for its part")
