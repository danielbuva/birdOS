#!/usr/bin/env python3
"""Tell the player why a port did not run.

supervisor.sh starts this only after a port that closed at once, or when
prepare-ports.sh or bird-run.h left word in /run/bird/port-notice. The text comes from the
port's own port.json, which PortMaster's ports carry: "rtr" says it is ready to
run, "inst" which files the player must add, "runtime" what it runs on. Without
a reason to show it exits quietly and the menu returns.
"""
import json
import os
import re
import sys
import textwrap
import unicodedata
from pathlib import Path

NOTICE = Path("/run/bird/port-notice")
EXIT_LOG = Path("/storage/bird-data/Bird/log/content-exit-latest.log")
PORTS = Path("/storage/roms/ports")
SCREEN = "/flash/bird/bird-input-tester"
COLUMNS, TITLE_COLUMNS = 52, 33
SOON = 10.0
READ = 1 << 20  # Of a script or a port.json. Some scripts carry a whole game.
LETTERS = 8000  # Far more than the screen shows, and one start can hand over.


def start_of(path):
    with path.open(errors="replace") as f:
        return f.read(READ)


def plain(text):
    """What the screen's font can draw: printable ASCII and line ends."""
    text = str(text).replace("\r", "").replace("\t", " ")
    text = text.translate({0x2014: "-", 0x2013: "-", 0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"'})
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c for c in text if c == "\n" or " " <= c <= "~")


def wrap(text):
    lines = []
    for line in plain(text).strip()[:LETTERS].split("\n"):
        lines += textwrap.wrap(line, COLUMNS, break_on_hyphens=False) or [""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def prepared(word):
    kind, _, name = word.strip().partition(" ")
    if kind == "replaced":
        return ("This card had a PortMaster from another system. birdOS now uses its own.\n\n"
                f"The old folder is still there, as ROMS/Ports/{name}. "
                "Your ports and their saves stayed where they were.")
    if kind == "kept":
        return ("birdOS does not recognize the PortMaster folder on this card, so it changed nothing "
                "and ports can't start.\n\n"
                "Rename ROMS/Ports/PortMaster on a computer, then start the port again.")
    if kind == "unready":
        return ("The game could not start: the handheld was still getting ready after half a minute.\n\n"
                "Try it again. If this comes back, switch the handheld off and on.")
    if kind == "failed":
        return ("PortMaster could not be set up, so ports can't start.\n\n"
                "Check that BIRD-DATA has free space, then try again.")
    return None


def folders(where, names=None):
    try:
        return sorted(where.glob(names) if names else (p for p in where.iterdir() if p.is_dir()))
    except OSError:
        return []


def details(script, ports):
    """The port.json that lists this start script, and its attributes."""
    try:
        text = start_of(script)
    except OSError:
        return None, ""
    named = [ports / name for name in re.findall(r"/ports/([\w.+-]+)", text) if name != "PortMaster"]
    for folder in dict.fromkeys(named + folders(ports)):
        for path in [folder / "port.json", *folders(folder, "*.port.json")]:
            try:
                port = json.loads(start_of(path))
                if script.name.lower() in (str(item).lower() for item in port["items"]):
                    return port["attr"], text
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                continue
    return None, text


def missing_runtime(attr, text, ports):
    """A runtime that this script fetches itself, and that is not there."""
    wanted = attr.get("runtime") or []
    for name in wanted if isinstance(wanted, list) else [wanted]:
        name = str(name).removesuffix(".squashfs")
        if ("runtime_check" in text and name in text and "/" not in name and
                not (ports / "PortMaster/libs" / f"{name}.squashfs").is_file()):
            return name
    return None


def left_by_player(started, log):
    """Select + Start wrote its time after this port began."""
    try:
        found = re.search(r"exit request uptime=([\d.]+)", log.read_text(errors="replace"))
        return bool(found) and float(found[1]) >= started
    except (OSError, ValueError):
        return False


def message(script, started, now, notice=NOTICE, ports=PORTS, log=EXIT_LOG):
    try:
        text = prepared(notice.read_text(errors="replace"))
        if text:
            return ("GAMES" if text.startswith("The game") else "PORTS"), text
    except OSError:
        pass
    if not script or left_by_player(started, log):
        return None
    attr, source = details(Path(script), ports)
    if not isinstance(attr, dict):
        return None
    title = attr.get("title") or Path(script).stem
    runtime = missing_runtime(attr, source, ports)
    if runtime:
        return title, (f"This port runs on {runtime}, which is not on this card.\n\n"
                       "Open Tools > PortMaster with Wi-Fi and install the port again. "
                       "That downloads what is missing.")
    if attr.get("rtr") is not False or now - started > SOON:
        return None
    return title, ("This port closed right away. It needs game files that you add yourself.\n\n" +
                   (plain(attr.get("inst") or "").strip() or
                    "It does not say which ones. Look it up on portmaster.games."))


def main(script="", started=""):
    now = float(Path("/proc/uptime").read_text().split()[0])
    said = message(script, float(started or now), now)
    if not said:
        return 0
    title, text = said
    print(f"bird port notice shown for {Path(script).name or 'PortMaster'}", flush=True)
    os.execv(SCREEN, [SCREEN, "--notice", plain(title).replace("\n", " ")[:TITLE_COLUMNS], wrap(text)])


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
