#!/usr/bin/env python3
"""The programs behind pages of the menu (docs/MENU.md, Pages with a program behind them),
each the real one on a root of its own with the menu's side played by menu_page.py:
Profiles, Multiplayer and Bluetooth. Wi-Fi's page is in wifi-screen-host.c."""
import fcntl
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import menu_page
from menu_page import CHANGES, HEADING, PAGE, SELECT, Page

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC", "cc")
FLAGS = ["-O1", "-g", "-std=gnu11", "-Wall", "-Wextra", "-Werror", f"-I{ROOT/'apps/kit'}", f"-I{ROOT/'launcher'}",
         f"-I{ROOT/'tools/system'}"]
RUN = Path("/run/bird")


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def program(path, text):
    path.write_text("#!/bin/sh\n" + text)
    path.chmod(0o755)
    return path


def build(at):
    kit = [ROOT/"apps/kit/bird-kit.c", ROOT/"apps/kit/qrcodegen.c"]
    jobs = [subprocess.Popen([CC, *FLAGS, "-DKIT_PAGE", "-o", at/name, ROOT/f"tools/system/bird-{name}.c", *kit])
            for name in ("players", "together")]
    dbus = subprocess.run(["pkg-config", "--cflags", "--libs", "dbus-1"], capture_output=True, text=True)
    blue = dbus.returncode == 0 and shutil.which("dbus-daemon")
    if blue:
        for name, source in (("bluetooth", ROOT/"tools/system/bird-bluetooth.c"),
                             ("bluez", ROOT/"kernel/rocknix/tests/bird-bluez-host.c")):
            jobs.append(subprocess.Popen([CC, *FLAGS, "-o", at/name, source, *dbus.stdout.split()]))
    check(not any([j.wait() for j in jobs]), "a build")
    return blue


def players(at):
    """Settings > Profiles."""
    own = Path("/run/bird-data/Bird/players")
    own.mkdir(parents=True)
    Path("/storage/bird-data/Bird/players").symlink_to(own)
    (own/"names").write_text("1\tMaya\tplayer\n2\tLeo\tkid\n")
    page = Page([at/"players", "page"])
    read = page.read()
    check(read["name"] == "players" and read["flags"] == "", read)
    check([(r["label"], r["value"], r["a"], r["x"]) for r in read["rows"]] ==
          [("MAYA", "PLAYING", "EDIT", ""), ("LEO", "CHILD", "PLAY", "EDIT"),
           ("GUEST", "", "PLAY", ""), ("CREATE NEW PROFILE", "", "CREATE", "")], read)
    check(read["rows"][0]["flags"] & SELECT, "the highlight is on who plays")
    # Another page's program may start while this one still ends: each has a socket.
    (RUN/"together-game").write_text("")
    other = subprocess.Popen([at/"together", "page"], env={**os.environ, "KIT_PAGE_FILE": str(RUN/"other-page")})
    time.sleep(1)
    check(other.poll() is None, "a second page's program could not listen")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        s.sendto(b"Q", "\0bird-page-together")
    check(other.wait(8) == 0, "and it did not hear that it was left")
    was = {r["id"] for r in read["rows"]}
    page.press("X", "LEO")
    page.wait(lambda p: p["flags"] == "b")
    check(page.labels() == ["LEO", "RENAME", "KID MODE", "REMOVE"], page.read())
    check(not was & {r["id"] for r in page.read()["rows"][1:]}, "a question has rows of its own")
    check(page.row("KID MODE")["value"] == "ON", page.read())
    page.press("A", "KID MODE")
    page.wait(lambda p: p["flags"] == "")
    check("2\tLeo\tplayer" in (own/"names").read_text(), (own/"names").read_text())
    page.press("X", "LEO").press("B")
    page.wait(lambda p: len(p["rows"]) == 4)
    # Another person's folders and the keyboard need the menu gone.
    page.press("A", "LEO")
    page.wait(lambda p: p["flags"] == "e")
    check((RUN/"players-ask").read_text() == "play 2\n" and page.close() == 0, "who plays is asked for")
    for press, wants in ((("A", "CREATE NEW PROFILE"), "add"), (("X", "LEO"), "rename")):
        page = Page([at/"players", "page"])
        page.press(*press)
        if wants == "rename":
            page.press("A", "RENAME")
        page.wait(lambda p: p["flags"] == "e")
        check((RUN/"players-ask").read_text().split()[0] == wants and page.close() == 0, wants)
    page = Page([at/"players", "page"])
    check(not (RUN/"players-ask").exists() and page.leave() == 0, "an old ask is gone, and leaving ends it")


def together(at):
    """Play > Multiplayer, for a game of the menu's list."""
    game = Path("/storage/roms/SNES/Birds.sfc")
    game.parent.mkdir(parents=True)
    game.write_text("x")
    calls, link = RUN/"calls", RUN/"netplay"
    helper = program(RUN/"helper", f'''echo "$*" >>{calls}
case $1 in host|join|lan|bt-host|bt-join) mkdir -p {link};; stop) rm -rf {link};; esac
[ "$1" != lan ] || echo 127.0.0.1 >{link}/address
''')
    env = {"BIRD_LINK": str(helper), "BIRD_NETPLAY_DIR": str(link), "BIRD_LINK_STEADY_MS": "300",
           "BIRD_REQUEST": str(RUN/"request"), "BIRD_JOBS_MAY": str(RUN/"jobs-may"),
           "BIRD_CONTENT_CLIENT": str(program(RUN/"scope", f"""echo "$*" >>{RUN}/jobs
[ "$2" = rest ] && : >{RUN}/jobs-may"""))}
    jobs = lambda: (RUN/"jobs").read_text().split("\n")[:-1] if (RUN/"jobs").exists() else []

    def opened(path=game):
        for old in (calls, RUN/"together-ready", RUN/"request"):
            old.unlink(missing_ok=True)
        shutil.rmtree(link, ignore_errors=True)
        (RUN/"together-game").write_text(str(path))
        return Page([at/"together", "page"], env).wait(lambda p: len(p["rows"]) > 1)

    page = opened()
    rows = page.read()["rows"]
    check(rows[0]["label"] == "BIRDS" and rows[0]["flags"] & HEADING and
          [r["label"] for r in rows[1:3]] == ["HOST", "JOIN"], rows)
    page.press("A", "HOST")
    page.wait(lambda p: any(r["label"] == "START THE GAME" for r in p["rows"]))
    code = page.row("CODE")
    check(re.fullmatch(r"\d{4}", code["value"]) and not code["a"] and page.read()["flags"] == "b", code)
    check(page.row("START THE GAME")["flags"] & SELECT, "A starts it")
    page.press("A", "START THE GAME")
    page.wait(lambda p: p["flags"] == "e")
    check(page.close() == 0 and link.exists() and (RUN/"together-ready").exists(), "the link stays up for the game")
    check(calls.read_text().splitlines() == ["tidy", f"host {code['value']}",
                                             f"session host netplay {game} 10.42.42.1"], calls.read_text())
    # The run that has the screen starts it at once, and only once.
    check(subprocess.run([at/"together"], env={**os.environ, **env}).returncode == 23, "the game is started")
    check((RUN/"request").read_text() == f"1\nsnes9x\nBirds\n{game}\n", (RUN/"request").read_text())
    check(not (RUN/"together-ready").exists(), "the mark is used up")
    check(jobs() == [], "no download, so nothing is asked to rest")

    # A download rests while the page is open, and goes on when it is left.
    (RUN/"jobs-may").write_text("/flash/bird-releases/r\n")
    page = opened()
    check(jobs() == ["jobs rest"], jobs())
    page.press("Q", "")
    check(page.close() == 0, "left")
    for _ in range(50):
        if len(jobs()) > 1:
            break
        time.sleep(.1)
    check(jobs() == ["jobs rest", "jobs again"], jobs())
    (RUN/"jobs-may").unlink()

    # The page before still stops its radio: nothing is touched until it has ended.
    holder = subprocess.Popen(["flock", "-o", "/run/bird/page-radio", "sleep", "30"], start_new_session=True)
    time.sleep(.3)
    calls.write_text("")
    (RUN/"together-game").write_text(str(game))
    page = Page([at/"together", "page"], env).wait(lambda p: "GETTING" in str(p["rows"]))
    time.sleep(.5)
    check(calls.read_text() == "" and len(page.read()["rows"]) < 3, "it did not wait for its turn")
    holder.kill()                   # a killed program holds nobody
    page.wait(lambda p: any(r["label"] == "HOST" for r in p["rows"]), 2)
    check(page.leave() == 0, "left")
    with open("/run/bird/page-radio") as turn:
        fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
        calls.write_text("")
        page = Page([at/"together", "page"], env)
        check(page.leave() == 0 and calls.read_text() == "", "left while it waits: the radio is not its own")

    page = opened()
    page.press("A", "JOIN")
    page.wait(lambda p: any(r["label"] == "FIRST NUMBER" for r in p["rows"]))
    check(page.row("FIRST NUMBER")["flags"] & CHANGES, "a number changes with left and right")
    for _ in range(3):
        page.press(">", "FIRST NUMBER")
    page.press("<", "FOURTH NUMBER").press("A", "SECOND NUMBER")
    page.wait(lambda p: [r["value"] for r in p["rows"] if r["flags"] & CHANGES] == ["3", "1", "0", "9"])
    page.press("A", "JOIN")
    page.wait(lambda p: p["flags"] == "e")
    page.close()
    check("join 3109" in calls.read_text().splitlines(), calls.read_text())

    # Left half way, by B or with the whole page: the radio goes off again.
    page = opened()
    page.press("A", "HOST")
    page.wait(lambda p: any(r["label"] == "CODE" for r in p["rows"]))
    page.press("B")
    page.wait(lambda p: any(r["label"] == "HOST" for r in p["rows"]))
    check(calls.read_text().splitlines()[-1] == "stop" and page.leave() == 0, calls.read_text())
    page = opened()
    page.press("A", "HOST")
    page.wait(lambda p: any(r["label"] == "START THE GAME" for r in p["rows"]))  # It draws nothing more by itself.
    PAGE.unlink(missing_ok=True)    # the next page's file from here on
    check(page.leave() == 0 and not PAGE.exists(), "a program that was left wrote the page")
    check( calls.read_text().splitlines()[-1] == "stop" and not link.exists(), calls.read_text())

    # A game no two handhelds can play is not offered here either.
    bad = Path("/storage/roms/GBA/No.gba")
    bad.parent.mkdir()
    bad.write_text("x")
    (RUN/"together-game").write_text(str(bad))
    calls.write_text("")
    page = Page([at/"together", "page"], env)
    page.wait(lambda p: any("TOGETHER" in r["label"] for r in p["rows"]))
    page.leave()
    check("host" not in calls.read_text(), "nothing was opened for it")


def folders():
    """The menu's list of systems is the program's."""
    menu = re.search(r'#define TOGETHER_FOLDERS "([^"]+) "', (ROOT/"launcher/bird-page.h").read_text())[1].split()
    source = (ROOT/"tools/system/bird-together.c").read_text()
    table = re.search(r"systems\[\] = \{(.*?)\n\};", source, re.S)[1]
    known = re.findall(r'\{"([A-Z0-9]+)"', table)
    check(known and sorted(menu) == sorted(known), (menu, known))
    told = (ROOT/"docs/NETPLAY.md").read_text()
    check(not {"GBA", "NDS", "N64", "PS", "DC", "SATURN"} & set(menu), menu)
    check("Game Boy" in told, "docs/NETPLAY.md lists them")


def bluetooth(at):
    settings = Path("/storage/.config/system/configs/system.cfg")
    settings.parent.mkdir(parents=True)
    settings.write_text("controllers.bluetooth.enabled=1\n")
    bins = RUN/"bin"
    bins.mkdir()
    program(bins/"bash", f'[ "$1" != -c ] || echo "controllers.bluetooth.enabled=$4" >{settings}\n')
    program(bins/"modprobe", "")
    program(bins/"systemctl", "")
    (RUN/"bus.conf").write_text(
        '<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" '
        '"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd"><busconfig><listen>unix:path=/run/bird/bus'
        '</listen><policy context="default"><allow own="*"/><allow user="*"/><allow receive_sender="*"/>'
        + "".join(f'<allow {w}_type="{t}"/>' for w in ("send", "receive")
                  for t in ("method_call", "method_return", "signal", "error")) + "</policy></busconfig>")
    env = {"PATH": f"{bins}:{os.environ['PATH']}", "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/run/bird/bus"}
    bus = subprocess.Popen(["dbus-daemon", f"--config-file={RUN/'bus.conf'}"], stderr=subprocess.DEVNULL)
    bluez = None
    try:
        for _ in range(200):
            if (RUN/"bus").exists():
                break
            time.sleep(.02)
        bluez = subprocess.Popen([at/"bluez"], env={**os.environ, **env}, stdout=subprocess.PIPE)
        check(bluez.stdout.readline() == b"ready\n", "the stand-in for BlueZ")

        def has(label, value=None, note=""):
            return page.wait(lambda p: any(r["label"] == label and value in (None, r["value"]) for r in p["rows"]) and
                             note in p["note"])

        page = Page([at/"bluetooth", "page"], env)
        has("WIRELESS CONTROLLER")
        read = page.read()
        check(read["name"] == "bluetooth" and page.row("BLUETOOTH")["value"] == "ON", read)
        check(page.labels() == ["BLUETOOTH", "KNOWN DEVICES", "8BITDO ZERO 2", "OTHER DEVICES", "KITCHEN SPEAKER",
                                "WIRELESS CONTROLLER"], read)
        check(page.row("8BITDO ZERO 2")["x"] == "FORGET" and not page.row("KITCHEN SPEAKER")["x"], read)
        page.press("A", "8BITDO ZERO 2")
        has("8BITDO ZERO 2", "CONNECTED")
        page.wait(lambda p: p["flags"] == "")
        page.press("X", "8BITDO ZERO 2")
        page.wait(lambda p: "AGAIN" in "".join(r["note"] for r in p["rows"]))
        page.press("A", "8BITDO ZERO 2")        # anything else disarms it
        has("8BITDO ZERO 2", "")
        page.wait(lambda p: p["flags"] == "" and not any(r["note"] for r in p["rows"]))
        page.press("A", "WIRELESS CONTROLLER")
        has("WIRELESS CONTROLLER", "CONNECTED", "PAIRED")
        # Off, the known devices stay in the list, from the bonds on the card, and nothing else.
        bond = Path("/storage/.cache/bluetooth/00:AA:01:00:00:01/00:AA:01:01:00:01")
        bond.mkdir(parents=True)
        (bond/"info").write_text("[General]\nName=8BitDo Zero 2\n[LinkKey]\nKey=00\n")
        page.press(">", "BLUETOOTH")
        has("BLUETOOTH", "OFF")
        page.wait(lambda p: p["flags"] == "")
        check("enabled=0" in settings.read_text(), settings.read_text())
        check(page.labels() == ["BLUETOOTH", "KNOWN DEVICES", "8BITDO ZERO 2"], page.read())
        known = page.row("8BITDO ZERO 2")
        check((known["a"], known["x"], page.row("BLUETOOTH")["a"]) == ("CONNECT", "FORGET", "TURN ON"), known)
        check(page.leave() == 0, "leaving ends it")
        # The same when the page is opened with Bluetooth off, and one can be forgotten there.
        page = Page([at/"bluetooth", "page"], env)
        has("BLUETOOTH", "OFF")
        check(page.labels() == ["BLUETOOTH", "KNOWN DEVICES", "8BITDO ZERO 2"], page.read())
        page.press("X", "8BITDO ZERO 2")
        page.wait(lambda p: "AGAIN" in "".join(r["note"] for r in p["rows"]))
        page.press("X", "8BITDO ZERO 2")
        page.wait(lambda p: len(p["rows"]) == 1)
        check(not bond.exists() and page.row("BLUETOOTH")["value"] == "OFF", page.read())
        check(page.leave() == 0, "leaving ends it")
    finally:
        for process in (bluez, bus):
            if process:
                process.kill()
                process.wait()


def lone(at):
    """A menu that went away without a word leaves nothing behind."""
    source = (ROOT/"apps/kit/bird-kit-page.h").read_text()
    check("KIT_PAGE_LOOK_MS 10000" in source, "how often it looks")
    page = Page([at/"players", "page"])
    page.menu.close()
    end = time.monotonic() + 15
    while page.program.poll() is None and time.monotonic() < end:
        time.sleep(.1)
    check(page.program.poll() == 0, "it stayed after the menu had gone")


menu_page.own_root()
folders()
with tempfile.TemporaryDirectory() as name:
    here = Path(name)
    blue = build(here)
    players(here)
    together(here)
    if blue:
        bluetooth(here)
    else:
        print("skip - Bluetooth's page: no libdbus or dbus-daemon on this host")
    lone(here)
print("PASS the programs behind the menu's pages")
