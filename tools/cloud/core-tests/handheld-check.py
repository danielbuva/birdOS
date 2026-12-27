#!/usr/bin/env python3
"""On a handheld: does each added system start, show, sound, answer a button, save and leave?

    python3 handheld-check.py [SYSTEM ...]      (kit.py makes the card folders)

Run it over SSH and open each game from the menu when it asks. It watches what a
program can see (the emulator running, sound going out, the state file written,
the emulator gone) and asks for what only a person can (picture, sound heard,
the button). The answers go to Bird/log/new-systems-check.txt. It changes no
setting and deletes nothing.
"""
import os
import pathlib
import socket
import sys
import time

PROC = pathlib.Path(os.environ.get("CHECK_PROC", "/proc"))
ALSA = pathlib.Path(os.environ.get("CHECK_ALSA", "/proc/asound"))
STORAGE = pathlib.Path(os.environ.get("CHECK_STORAGE", "/storage"))
PORT = int(os.environ.get("CHECK_PORT", "55355"))
WAIT = float(os.environ.get("CHECK_WAIT", "90"))

# folder, core, the test file, what A should do (None: the program has no A test)
SYSTEMS = (
    ("APPLE2", "applewin", "bird.dsk", "A RECEIVED, and the tone rises"),
    ("PC88", "quasi88", "bird-pc88.d88", "the colours change and the beep stops"),
    ("PC98", "np2kai", "pc98.d88", "the colour and the tone change"),
    ("X1", "x1", "bird-x1.d88", "four colours become eight and the tone drops"),
    ("VIC20", "vice_xvic", "vic20.prg", "A RECEIVED, and the tone changes"),
    ("PLUS4", "vice_xplus4", "plus4.prg", "A RECEIVED, and the tone changes"),
    ("C128", "vice_x128", "c128.prg", "A RECEIVED, and the tone changes"),
    ("PET", "vice_xpet", "pet.prg", "A RECEIVED, and the tone changes"),
    ("DAPHNE", "hypseushw", "bird.bat", "A RECEIVED"),
    ("J2ME", "nano_j2me", "birddiag.jar", "the picture and the tone change"),
    ("ONSCRIPTER", "onscripter", "bird test", "the picture changes and a tone plays (silent before)"),
    ("WOLF", "ecwolf", "wolf", "the game's menu answers"),
)

# Cores that have no save states, by their own account.
NO_STATES = {"hypseushw", "onscripter"}


def emulator(core):
    """The process that has this core, or None."""
    for entry in PROC.glob("[0-9]*"):
        try:
            words = (entry / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        # A game from the menu runs as "retroarch --bird-session SYSTEM CORE GAME ..."
        # and names no core file; one through the script does.
        if words[1:2] == [b"--bird-session"] and words[3:4] == [core.encode()]:
            return entry.name
        if any(w.endswith(f"/{core}_libretro.so".encode()) for w in words):
            return entry.name
    return None


def until(what, seconds=WAIT):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.2)
    return False


def command(text, answer=False):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
        link.settimeout(2)
        link.sendto(text.encode(), ("127.0.0.1", PORT))
        if not answer:
            return ""
        try:
            return link.recv(4096).decode(errors="replace").strip()
        except OSError:
            return ""


def sounding():
    for status in ALSA.glob("card*/pcm*p/sub*/status"):
        try:
            if "state: RUNNING" in status.read_text():
                return True
        except OSError:
            pass
    return False


def states(core):
    found = {}
    for folder in (STORAGE / "bird-data/States").glob(f"{core}*"):
        for path in folder.glob("**/*.state*"):
            found[path] = path.stat().st_mtime_ns
    return found


def yes(question):
    return input(f"  {question} [y/n] ").strip().lower().startswith("y")


def check(folder, core, name, button):
    print(f"\n{folder}: open {name} from the menu.")
    result = {}
    result["start"] = until(lambda: emulator(core)) and \
        until(lambda: command("GET_STATUS", True).startswith("GET_STATUS PLAYING"))
    if not result["start"]:
        return result
    time.sleep(5)
    result["sound out"] = sounding()
    result["picture"] = yes("Is there a picture, the right way up and filling the screen sensibly?")
    result["sound heard"] = yes("Do you hear a tone?")
    if button:
        result["button"] = yes(f"Press A. Do you see this: {button}?")
    if core not in NO_STATES:
        before = states(core)
        command("SAVE_STATE")
        result["save"] = until(lambda: any(states(core).get(p) != t for p, t in before.items()) or
                               set(states(core)) - set(before), 15)
    print("  Now leave the game the way you always do.")
    result["exit"] = until(lambda: not emulator(core))
    return result


def main(wanted):
    picked = [s for s in SYSTEMS if not wanted or s[0] in wanted]
    if len(picked) != (len(wanted) or len(SYSTEMS)):
        sys.exit(f"systems: {' '.join(s[0] for s in SYSTEMS)}")
    lines = []
    for folder, core, name, button in picked:
        result = check(folder, core, name, button)
        bad = [k for k, ok in result.items() if not ok]
        lines.append(f"{folder}: " + ("all passed: " + ", ".join(result) if not bad else "FAILED: " + ", ".join(bad)))
        print(" ", lines[-1])
    log = STORAGE / "bird-data/Bird/log"
    if log.is_dir():
        with open(log / "new-systems-check.txt", "a") as out:
            out.write("\n".join([time.strftime("%Y-%m-%d %H:%M"), *lines]) + "\n")
    print("\n" + "\n".join(lines))
    return 1 if any("FAILED" in line for line in lines) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
