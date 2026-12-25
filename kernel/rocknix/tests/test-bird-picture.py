#!/usr/bin/env python3
"""The last game's picture as plain pixels (tools/system/bird-picture.h): formats,
row order, halving, the switch, players and the lock, and the writer's patch."""
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

SYSTEM = Path(__file__).resolve().parents[3] / "tools/system"
CC = shutil.which("clang") or shutil.which("cc")

patch = (SYSTEM / "bird-handover.patch").read_text()
assert '#include "bird-picture.h"' in patch and "bird_picture_write(path, image->format" in patch
assert '"$recipe/bird-picture.h"' in (SYSTEM / "apps.sh").read_text()

PROGRAM = r"""
#include "bird-picture.h"
int main(int argc, char **argv)
{
   unsigned format = atoi(argv[1]), bgr24 = atoi(argv[2]), width = atoi(argv[3]), height = atoi(argv[4]);
   size_t size = (size_t)width * height * (bgr24 ? 3 : format == 1 ? 4 : 2);
   if (argc != 6) return 2;
   unsigned char *pixels = malloc(size);
   if (fread(pixels, 1, size, stdin) != size) return 2;
   return !bird_picture_write(argv[5], format, bgr24, width, height, 640, 576, pixels);
}
"""

with tempfile.TemporaryDirectory(prefix="bird-picture.") as tmp:
    top = Path(tmp)
    state, switch = top / "state", top / "switch"
    state.mkdir()
    (top / "main.c").write_text(PROGRAM)
    subprocess.run([CC, "-Wall", "-Wextra", "-Werror", f"-I{SYSTEM}", f'-DBIRD_PICTURE_STATE="{state}/"',
                    f'-DBIRD_PICTURE_SWITCH="{switch}"', str(top / "main.c"), "-o", str(top / "picture")],
                   check=True)
    kept = state / "resume-picture"
    game = top / "Game.state.auto"
    game.write_bytes(b"s" * 1234)

    def write(fmt, bgr24, width, height, pixels):
        return subprocess.run([str(top / "picture"), str(fmt), str(bgr24), str(width), str(height),
                               str(game)], input=pixels).returncode == 0

    def read():
        data = kept.read_bytes()
        magic, width, height, out_w, out_h, size, when, name = struct.unpack_from("<4sHHHHII236s", data)
        assert magic == b"BGP2" and (out_w, out_h) == (640, 576) and name.rstrip(b"\0").decode() == str(game)
        assert size == 1234 and when == int(game.stat().st_mtime)
        assert len(data) == 256 + width * height * 2
        return width, height, list(struct.unpack_from(f"<{width * height}H", data, 256))

    red, green, blue, white = 0xF800, 0x07E0, 0x001F, 0xFFFF
    # Handed over bottom row first: blue, white below; red, green on top.
    xrgb = struct.pack("<4I", 0x0000FF, 0xFFFFFF, 0xFF0000, 0x00FF00)
    assert not write(1, 0, 2, 2, xrgb) and not kept.exists(), "written without the switch"
    switch.touch()
    want = (2, 2, [red, green, blue, white])
    assert write(1, 0, 2, 2, xrgb) and read() == want
    assert write(2, 0, 2, 2, struct.pack("<4H", blue, white, red, green)) and read() == want
    assert write(0, 0, 2, 2, struct.pack("<4H", 0x001F, 0x7FFF, 0x7C00, 0x03E0)) and read() == want
    assert write(1, 1, 2, 2, bytes([255, 0, 0, 255, 255, 255, 0, 0, 255, 0, 255, 0])) and read() == want
    # Larger than 320x240: every second pixel of every second row.
    assert write(2, 0, 640, 480, b"\x1f\x00" * 640 * 480)
    assert read()[:2] == (320, 240) and set(read()[2]) == {blue}
    assert write(2, 0, 240, 160, b"\0\0" * 240 * 160) and read()[:2] == (240, 160)
    # Nobody else's picture stays behind a player or a lock.
    for name in ("player", "lock"):
        assert write(1, 0, 2, 2, xrgb) and kept.exists()
        (state / name).write_text("2\n")
        assert not write(1, 0, 2, 2, xrgb) and not kept.exists()
        (state / name).unlink()
    assert sorted(p.name for p in state.iterdir()) == []
    # No state, no picture.
    game.unlink()
    assert not write(1, 0, 2, 2, xrgb) and not kept.exists()

print("bird-picture: formats, rows, halving, switch, player, lock and the patch passed")
