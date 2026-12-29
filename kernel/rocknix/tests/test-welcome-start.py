#!/usr/bin/env python3
"""A new card's start, with the real menu on a computer (tools/look/film.c): one plain screen until
the welcome is asked for, the menu when there is none to open, and no change for any other card."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which(os.environ.get("CC", "clang"))
if not sys.platform.startswith("linux") or not CC:
    print("SKIP: the film needs Linux and a compiler")
    sys.exit(77)
sys.path.insert(0, str(ROOT / "tools/look"))
import demo

FRAME = 720 * 480 * 4
PATHS = dict(HANDOFF_ACTION_PATH="/run/bird/bird-launch-action", STORAGE_READY_SIGNAL="/run/bird/bird-storage-ready",
             STORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready")

# Power is never among the buttons ignored: the menu reads only the gamepad, which has no
# Power key, and the button's own device is read by bird-fixed-controls.
contract = (ROOT / "launcher/bird-device-contract.h").read_text()
words = contract.split("BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS {")[1].split("}")[0].split(",")
assert not int(words[116 // 64].strip().rstrip("UL"), 16) >> (116 % 64) & 1, "the gamepad has KEY_POWER"
assert '#define POWER_NODE "/dev/input/event0"' in (ROOT / "kernel/rocknix/stock-root/bird-fixed-controls.c").read_text()
assert '#define BIRD_DEVICE_INPUT_NODE "/dev/input/event4"' in contract

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    film = tmp / "film"
    subprocess.run([CC, "-std=gnu11", "-O1", "-w", "-DFILM_PLAIN", *(f'-D{k}="{v}"' for k, v in PATHS.items()),
                    "-o", film, ROOT / "tools/look/film.c"], check=True)

    def start(name, mark, note, script):
        """One plain screen (True) or a menu, for every frame; what the menu said; the mark left."""
        card = tmp / name
        demo.make_card(card / "storage")
        demo.make_handheld(card)
        state = card / "storage/bird-data/Bird/state"
        if mark:
            (state / "welcome").write_text("1\n")
        if note:
            (card / "opt/bird/theme").mkdir(parents=True)
            (card / "opt/bird/theme/home").write_text(note)
        (tmp / "script").write_text(script)
        done = subprocess.run([film, card, tmp / "script"], capture_output=True, check=True)
        data = done.stdout
        plain = [len(set(memoryview(data[at:at + FRAME]).cast("I"))) == 1 for at in range(0, len(data), FRAME)]
        assert plain, name
        return plain, done.stderr.decode(errors="replace"), (state / "welcome").exists()

    # The card is ready after 300 ms. Buttons pressed before that change nothing.
    plain, said, left = start("new", True, "-welcome\n", "100 d\n100 a\n200 H\n900 .\n")
    assert all(plain) and "manage-system-welcome" in said and not left, (plain, said, left)
    # A power cut after the menu took the mark, before the start was rewritten.
    plain, said, left = start("cut", False, "-welcome\n", "300 H\n900 .\n")
    assert plain[0] and not plain[-1] and "manage-system-welcome" not in said, (plain, said)
    # A card that never gets ready.
    plain, said, left = start("slow", True, "-welcome\n", "3600 .\n100 .\n")
    assert plain[0] and not plain[-1] and left, (plain, said, left)
    # Any other card: its menu from the first frame.
    plain, said, left = start("usual", False, "games\n-create\n", "300 H\n600 .\n")
    assert not any(plain), plain
# The program a new card starts with in place of its theme (launcher/bird-welcome-first.h).
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    film = tmp / "film"
    subprocess.run([CC, "-std=gnu11", "-O1", "-w", "-DFILM_PLAIN", "-DBIRD_WELCOME_FIRST",
                    *(f'-D{k}="{v}"' for k, v in PATHS.items()), "-o", film, ROOT / "tools/look/film.c", "-lm"],
                   check=True)

    def first(name, mark, look, script):
        """The frames; what the menu left for the supervisor in /run/bird; the mark left."""
        card = tmp / name
        demo.make_card(card / "storage")
        demo.make_handheld(card)
        state = card / "storage/bird-data/Bird/state"
        if mark:
            (state / "welcome").write_text("1\n")
        (state / "start-look").write_text(look.ljust(31) + "\n")
        (tmp / "script").write_text(script)
        done = subprocess.run([film, card, tmp / "script"], capture_output=True, check=True)
        data = done.stdout
        frames = [memoryview(data[at:at + FRAME]).cast("I") for at in range(0, len(data), FRAME)]
        run = card / "run/bird"
        left = {p.name: p.read_bytes() for p in run.iterdir() if p.is_file()}
        return frames, left, (state / "welcome").exists()

    def quail(frame):
        """How much of the screen is him: his orange. No menu has any."""
        return sum(1 for pixel in frame if pixel & 0xffffff in (0xf27d33, 0xff8a3c, 0xff984d, 0xe36f29))

    # A new card: he flies in from above, the card is ready meanwhile, and the welcome opens
    # once he has landed. Its own menu is never on the screen.
    frames, left, mark = first("new", True, "xmbird", "100 d\n200 a\n300 H\n900 .\n")
    assert not quail(frames[0]) and quail(frames[-1]) > 2000, "he flies in from above"
    assert all(frame[0] == 0xff0a0e14 and frame[-1] == 0xff0a0e14 for frame in frames), "the menu showed"
    assert left["bird-launch-action"] == b"23\n" and left["bird-launch-request"] == b"welcome\n", left
    assert "welcome-landed" in left and left["bird-first-frame-ready"] == b"xmbird\n" and not mark, left
    assert 15 <= len(frames) <= 30, len(frames)  # The flight is 0.65 s.
    # The next start when the rewrite did not happen: straight on to the theme, no greeting.
    frames, left, mark = first("again", False, "xmbird", "300 H\n900 .\n")
    assert left["bird-launch-action"] == b"13\n" and left["bird-first-frame-ready"] == b"xmbird\n", left
    assert "welcome-landed" not in left and "bird-launch-request" not in left, left
    assert all(frame[0] == 0xff0a0e14 for frame in frames), "our menu showed"
    # No theme on the card: our menu is the next one.
    frames, left, mark = first("plain", False, "", "300 H\n900 .\n")
    assert left["bird-launch-action"] == b"13\n" and left["bird-first-frame-ready"] == b"", left
    # A card that never gets ready ends in a menu after a few seconds, and keeps its mark.
    frames, left, mark = first("slow", True, "xmbird", "3600 .\n100 .\n")
    assert frames[-1][0] != 0xff0a0e14 or len(set(frames[-1])) > 1, "no menu came"
    assert mark and "bird-launch-action" not in left, left
print("ok - a new card shows one plain screen, then the welcome; any other card its menu at once")
