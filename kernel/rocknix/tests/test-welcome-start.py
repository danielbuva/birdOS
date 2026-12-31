#!/usr/bin/env python3
"""The program a new card starts with in place of its theme (launcher/bird-welcome-first.h), run on a
computer (tools/look/film.c): he flies in, then the welcome, then the theme, and never our menu.
The ordinary menu program has none of it."""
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

PATHS = dict(HANDOFF_ACTION_PATH="/run/bird/bird-launch-action", STORAGE_READY_SIGNAL="/run/bird/bird-storage-ready",
             STORAGE_ANCHOR_MARKER="/run/bird/bird-storage-anchor-ready")

# Power is never among the buttons ignored: the menu reads only the gamepad, which has no
# Power key, and the button's own device is read by bird-fixed-controls.
contract = (ROOT / "launcher/bird-device-contract.h").read_text()
words = contract.split("BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS {")[1].split("}")[0].split(",")
assert not int(words[116 // 64].strip().rstrip("UL"), 16) >> (116 % 64) & 1, "the gamepad has KEY_POWER"
assert '#define POWER_NODE "/dev/input/event0"' in (ROOT / "kernel/rocknix/stock-root/bird-fixed-controls.c").read_text()
assert '#define BIRD_DEVICE_INPUT_NODE "/dev/input/event4"' in contract

# One mechanism: none of the welcome program is part of the ordinary menu program, whose start
# never holds its menu back.
code = subprocess.run([CC, "-std=gnu11", "-E", "-w", *(f'-D{k}="{v}"' for k, v in PATHS.items()),
                       ROOT / "tools/look/film.c"], check=True, capture_output=True, text=True).stdout
for word in ("welcome_screen", "welcome_hold", "welcome_image", "welcome_fly", "welcome_asked"):
    assert word not in code, f"the ordinary menu program has {word}"

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    film = tmp / "film"
    def build(device=None):
        flags = []
        if device:
            folder = ROOT / "devices" / device
            flags = [f'-DBIRD_CONTRACT_HEADER="{folder}/bird-device-contract.h"',
                     f'-DBIRD_THEME_HEADER="{folder}/theme.generated.h"']
        subprocess.run([CC, "-std=gnu11", "-O1", "-w", "-DFILM_PLAIN", "-DBIRD_WELCOME_FIRST", *flags,
                        *(f'-D{k}="{v}"' for k, v in PATHS.items()), "-o", film, ROOT / "tools/look/film.c", "-lm"],
                       check=True)

    def first(name, mark, look, script, size=720 * 480 * 4):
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
        assert len(data) % size == 0, (name, len(data), size)
        frames = [memoryview(data[at:at + size]).cast("I") for at in range(0, len(data), size)]
        run = card / "run/bird"
        left = {p.name: p.read_bytes() for p in run.iterdir() if p.is_file()}
        return frames, left, (state / "welcome").exists()

    def quail(frame):
        """How much of the screen is him: his orange. No menu has any."""
        return sum(1 for pixel in frame if pixel & 0xffffff in (0xf27d33, 0xff8a3c, 0xff984d, 0xe36f29))

    # A new card: he flies in from above, the card is ready meanwhile, and the welcome opens
    # once he has landed. Its own menu is never on the screen.
    def landing(name, width, height):
        frames, left, mark = first(name, True, "xmbird", "100 d\n200 a\n300 H\n900 .\n", width * height * 4)
        assert not quail(frames[0]) and quail(frames[-1]) > 2000, "he flies in from above"
        assert all(frame[0] == 0xff0a0e14 and frame[-1] == 0xff0a0e14 for frame in frames), "the menu showed"
        assert left["bird-launch-action"] == b"23\n" and left["bird-launch-request"] == b"welcome\n", left
        assert "welcome-landed" in left and left["bird-first-frame-ready"] == b"xmbird\n" and not mark, left
        assert 15 <= len(frames) <= 30, len(frames)  # The flight is 0.65 s.
        # Welcome resumes at its central perch. Compare the same 640 by 480
        # around the centre, so changing resolution cannot move him at handoff.
        frame = frames[-1].cast("B")
        start = ((height - 480) // 2 * width + (width - 640) // 2) * 4
        return b"".join(frame[pos:pos + 640 * 4] for pos in range(start, start + 480 * width * 4, width * 4))

    build()
    landed = landing("new", 720, 480)
    # The next start when the rewrite did not happen: straight on to the theme, no greeting.
    frames, left, mark = first("again", False, "xmbird", "300 H\n900 .\n")
    assert left["bird-launch-action"] == b"13\n" and left["bird-first-frame-ready"] == b"xmbird\n", left
    assert "welcome-landed" not in left and "bird-launch-request" not in left, left
    assert all(frame[0] == 0xff0a0e14 for frame in frames), "our menu showed"
    # No theme on the card: our menu is the next one.
    frames, left, mark = first("plain", False, "", "300 H\n900 .\n")
    assert left["bird-launch-action"] == b"13\n" and left["bird-first-frame-ready"] == b"", left
    # A card that never gets ready ends in a menu after 20 seconds, and keeps its mark.
    frames, left, mark = first("slow", True, "xmbird", "19000 .\n1600 .\n100 .\n")
    assert frames[-1][0] != 0xff0a0e14 or len(set(frames[-1])) > 1, "no menu came"
    assert mark and "bird-launch-action" not in left, left

    for device, width, height in (("rg35xxsp", 640, 480), ("rgcubexx", 720, 720)):
        build(device)
        assert landing(device, width, height) == landed, (device, "he landed off his perch")
print("ok - a new card sees him fly in, then the welcome; the ordinary menu program has none of it")
