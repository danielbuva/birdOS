#!/usr/bin/env python3
"""The playtime screens on a computer: history, a game with its box art and the
year's picture as a PNG (docs/PLAYTIME.md)."""
import atexit
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
CC = shutil.which(os.environ.get("CC", "clang")) or shutil.which("cc")
if not sys.platform.startswith("linux") or not CC:
    print("SKIP: the screens need Linux and a compiler")
    sys.exit(77)
NOON = 1797940800  # 2026-12-22 12:00:00 UTC
GAME = "/storage/roms/GBA/Moss Kingdom (USA).zip"
RED = 0xF800  # as the card stores it


def fnv(text):
    value = 14695981039346656037
    for byte in text.encode():
        value = (value ^ byte) * 1099511628211 % (1 << 64)
    return value


def art(folder):
    """One 64x64 red picture, as the scraper writes it (bird-art.h)."""
    body = struct.pack("<QQIHHB3sI", fnv(GAME), 1, 0, 64, 64, ord("B"), bytes(3), 0)
    total = (14695981039346656037 ^ 1 ^ (1 << 32)) % (1 << 64)
    for (word,) in struct.iter_unpack("<Q", body):
        total = (total ^ word) * 1099511628211 % (1 << 64)
        total ^= total >> 32
    (folder / "GBA.a").write_bytes(struct.pack("<QQQII", 0x3154524144524942, 1, total, 1, 0) + body)
    (folder / "GBA.pix").write_bytes(struct.pack("<HHI", RED, RED, 0) * 256)


def read_png(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, chunks = 8, {}
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        assert struct.unpack(">I", data[at + 8 + size:at + 12 + size])[0] == zlib.crc32(kind + body)
        chunks[kind] = body
        at += 12 + size
    width, height = struct.unpack(">II", chunks[b"IHDR"][:8])
    raw = zlib.decompress(chunks[b"IDAT"])
    assert len(raw) == height * (width * 3 + 1)
    return width, height, raw


with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    state, arts, media = folder / "state", folder / "art", folder / "media"
    for new in (state, arts, media, folder / "players"):
        new.mkdir()
    art(arts)
    # A long history grows the table several times. The repeated title near
    # the end must still find its first row and replace the large duration.
    (state / "playtime-totals").write_text(
        "bird-playtime 1\nt 9999 1 0 /storage/roms/GB/Test 1.gb\n" +
        "".join(f"t 1 1 0 /storage/roms/GB/Entry {i}.gb\nf {NOON} /storage/roms/GB/Entry {i}.gb\n"
                for i in range(1000)) +
        "".join(f"t {i * 60} 1 0 /storage/roms/GB/Test {i}.gb\n" for i in range(1, 10)))
    (state / "play-log").write_text(
        f"\ng aaaaaaaa 0 {NOON} {GAME}\n\ne aaaaaaaa 600 {NOON + 600} 0\n")
    (folder / "players/names").write_text("1\tAL/EX\tplayer\n")
    san = ["-fsanitize=address,undefined", "-fno-sanitize-recover"]
    if subprocess.run([CC, *san, "-x", "c", "-", "-o", "/dev/null"], input=b"int main(void){return 0;}",
                      capture_output=True).returncode:
        san = []
    # Draw a full-width third cover as well as the old 64-square one.
    for model, w, h in (("rg35xxsp", 640, 480), (None, 720, 480), ("rgcubexx", 720, 720)):
        define = []
        if model:
            header = ROOT / "devices" / model / "bird-device-contract.h"
            define = [f'-DBIRD_CONTRACT_HEADER="{header}"']
        subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1", *san, *define,
                        "-I", ROOT / "apps/kit", pathlib.Path(__file__).with_name("playtime-year-layout-host.c"),
                        ROOT / "apps/kit/bird-kit.c", ROOT / "apps/kit/qrcodegen.c", "-o", folder / "year"],
                       check=True)
        pixels = subprocess.check_output([folder / "year"], cwd=folder)
        width, height, raw = read_png(folder / "Photos/My year/My 2026.png")
        assert (width, height) == (w * 2, h * 2) and len(pixels) == w * h * 4
        stride = 1 + 3 * width
        for y in range(h):
            line = raw[y * 2 * stride:(y * 2 + 1) * stride]
            assert line[0] == 0 and line == raw[(y * 2 + 1) * stride:(y * 2 + 2) * stride]
            source = pixels[y * w * 4:(y + 1) * w * 4]
            for channel in range(3):
                assert line[1 + channel::6] == line[4 + channel::6] == source[2 - channel::4]

    wrap = folder / "title.c"
    wrap.write_text("""#include <stdlib.h>
char *__real_strdup(const char *);
char *__wrap_strdup(const char *s)
{
    return getenv("FAIL_TITLE") ? NULL : __real_strdup(s);
}
""")
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1", *san, "-I", ROOT / "apps/kit",
                    wrap, "-Wl,--wrap=strdup",
                    "-o", folder / "playtime", ROOT / "apps/playtime/screen.c", ROOT / "apps/kit/bird-kit.c",
                    ROOT / "apps/kit/qrcodegen.c"], check=True)
    sys.path.insert(0, str(ROOT / "apps/kit"))
    import fcntl
    import try_app

    env = dict(
        TZ="UTC", BIRD_PLAYTIME_STATE=str(state), BIRD_HOME=str(state), BIRD_PLAYTIME_BOOT="ffffffff",
        BIRD_PLAYTIME_UPTIME="10", BIRD_PLAYTIME_EPOCH=str(NOON + 3600), BIRD_PLAYTIME_ART=str(arts),
        BIRD_MEDIA=str(media))
    command = [str(folder / "playtime"), "time"]

    def shown(color, what, title=False):
        end = time.time() + 10
        while time.time() < end:
            pixels = app.pixels()
            if title:
                # The plain app header has text, not a solid color bar.
                if any(struct.unpack_from("<I", pixels, (y * 720 + x) * 4)[0] == color
                       for y in range(26, 47) for x in range(66, 656)):
                    return
            elif struct.pack("<I", color)[:3] in pixels:
                return
            time.sleep(0.05)
        raise AssertionError(f"not on the screen: {what}")

    # The history of a later birdOS, or one that can't be read, gives a message. Even while it is up,
    # another reader can take the lock and the journal is untouched.
    totals = state / "playtime-totals"
    good = totals.read_bytes()
    original = (state / "play-log").read_bytes()
    for pipe in (False, True):
        if pipe:
            totals.unlink()
            os.mkfifo(totals)
        else:
            totals.write_bytes(b"bird-playtime 9\n")
        app = try_app.App(command, env=env)
        atexit.register(app.process.kill)
        shown(0xD9D9D9, "the history error")
        assert struct.pack("<I", 0x272727) * 10 in app.pixels()
        with (state / "playtime.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        app.press("b")
        assert app.end() == 0
        assert (state / "play-log").read_bytes() == original
        if not pipe:
            assert totals.read_bytes() == b"bird-playtime 9\n"
    totals.unlink()
    totals.write_bytes(good)

    app = try_app.App(command, env=dict(env, FAIL_TITLE="1"))
    atexit.register(app.process.kill)
    shown(0xD9D9D9, "the memory error")
    assert struct.pack("<I", 0x272727) * 10 in app.pixels()
    app.press("b")
    assert app.end(1) == 0
    assert totals.read_bytes() == good and (state / "play-log").read_bytes() == original

    for path, page in (("player", "time"), ("play-limit", "limits")):
        os.mkfifo(state / path)
        app = try_app.App([command[0], page], env=env)
        atexit.register(app.process.kill)
        shown(0xD9D9D9, "the settings error")
        assert struct.pack("<I", 0x272727) * 10 in app.pixels()
        app.press("b")
        assert app.end(1) == 0
        (state / path).unlink()

    # The other counter never lets go. A message replaces the empty page and
    # B exits without touching the journal or the totals.
    with (state / "playtime.lock").open("w") as locked:
        fcntl.flock(locked, fcntl.LOCK_EX)
        kept = {p: p.read_bytes() for p in (state / "play-log", state / "playtime-totals")}
        app = try_app.App(command, env=env)
        atexit.register(app.process.kill)
        shown(0xD9D9D9, "the message")
        assert struct.pack("<I", 0x272727) * 10 in app.pixels()  # the message box
        app.press("b")
        assert app.end() == 0
        assert all(p.read_bytes() == text for p, text in kept.items())

        # B during the wait returns right away, without a second press to
        # dismiss a message. The same lock is still held by this test.
        app = try_app.App(command, env=env)
        atexit.register(app.process.kill)
        shown(0xF1F1F1, "the title while waiting", title=True)
        app.press("b")
        assert app.end(1) == 0

        # A short overlap should still give the normal list when the other
        # counter is done. Leave the lock held until the page is visible.
        app = try_app.App(command, env=env)
        atexit.register(app.process.kill)
        shown(0xF1F1F1, "the title on the next try", title=True)
        time.sleep(0.15)
        assert struct.pack("<I", 0xD9D9D9) not in app.pixels()
    shown(0xD9D9D9, "the list")
    app.press("left", settle=0.2)  # at the beginning, while the first frame finishes
    first = app.pixels()
    app.press("up", settle=0.2)
    assert app.pixels() != first
    app.press("down", settle=0.2)
    assert app.pixels() == first
    app.press("a")
    shown(0xFF0000, "the box art beside the game")
    app.press("b")
    for button in ("r1", "r1", "a"):  # systems, history, one day
        app.press(button, settle=0.2)
    day = app.pixels()
    app.press("x", settle=0.2)
    assert app.pixels() != day
    app.press("x", settle=0.2)
    assert app.pixels() == day
    app.press("a")
    shown(0xFF0000, "the game from the day's list")
    for button in ("b", "b", "x", "x", "r1"):  # day, history, weeks, months, year
        app.press(button, settle=0.2)
    shown(0xFF0000, "the box art on the year")
    app.press("a", settle=0.5)
    picture = media / "Photos/My year/AL-EX 2026.png"
    end = time.time() + 10
    while not picture.exists() and time.time() < end:
        time.sleep(0.05)
    width, height, raw = read_png(picture)
    assert (width, height) == (1440, 960) and b"\xff\x00\x00" * 4 in raw
    assert picture.stat().st_size < 200_000
    for button in ("a", "b"):  # the "saved" box, then out
        app.press(button, settle=0.3)
    status = app.end()
    assert status == 0, status
print("playtime screens ok")
