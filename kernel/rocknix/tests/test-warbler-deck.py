#!/usr/bin/env python3
"""Warbler Deck (apps/warbler-deck): the skin block, a person's .wsz read as
hostile, and the player with a real mpv on this computer. The player part needs
mpv and ffmpeg."""
import io
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "apps" / "warbler-deck"
sys.path[:0] = [str(APP), str(ROOT / "apps" / "kit")]
sys.dont_write_bytecode = True

if not sys.platform.startswith("linux") or not shutil.which("gcc"):
    print("SKIP: Warbler Deck builds against Linux, with gcc")
    sys.exit(77)

import skin  # noqa: E402


def bmp(width, height, pixels, bits=24):
    if bits == 24:
        rows = []
        for y in range(height - 1, -1, -1):
            row = b"".join(struct.pack("<I", p)[:3] for p in pixels[y * width:(y + 1) * width])
            rows.append(row + bytes(-len(row) % 4))
        palette = b""
    else:
        colours = sorted(set(pixels))[:256]
        index = {c: i for i, c in enumerate(colours)}
        rows = []
        for y in range(height - 1, -1, -1):
            row = bytes(index.get(p, 0) for p in pixels[y * width:(y + 1) * width])
            rows.append(row + bytes(-len(row) % 4))
        palette = b"".join(struct.pack("<I", c) for c in colours) + bytes(4 * (256 - len(colours)))
    body = b"".join(rows)
    start = 54 + len(palette)
    return (b"BM" + struct.pack("<IHHI", start + len(body), 0, 0, start) +
            struct.pack("<IiiHHIIiiII", 40, width, height, 1, bits, 0, len(body), 0, 0, 0, 0) +
            palette + body)


def archive(files, compression=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def converted(data, folder, app=APP):
    (folder / "in.wsz").write_bytes(data)
    out = folder / "skin.bin"
    out.unlink(missing_ok=True)
    result = subprocess.run([sys.executable, "-I", "-B", app / "skin.py", out, folder / "in.wsz"],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode in (0, 1), result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    return out.read_bytes() if out.exists() else None


def skins(folder):
    own = skin.block(skin.load())
    assert len(own) == 4 * (2 + 24 + 4 + sum(w * h for _, w, h in skin.SHEETS))
    # A broken replacement must never disturb the skin the player is drawing.
    (folder / "check.c").write_text(r"""
#define main player_main
#include "deck.c"
#undef main
#include <assert.h>
int main(void)
{
    assert(read_skin("own"));
    assert(!read_skin("short") && !read_skin("long") && !read_skin("bad"));
    assert(wb_whole(skin, sizeof(*skin)) && skin->text != 0x102030);
    assert(read_skin("other") && skin->text == 0x102030);
    strcpy(home, ".");
    strcpy(app, ".");
    char chosen[PATH_SIZE];
    assert(!mkfifo("state", 0600));
    assert(!read_state(chosen, sizeof(chosen)) && !read_skin("state"));
    assert(!convert_skin("state") && !song_file("state"));
    assert(!unlink("state"));
    strcpy(chosen_skin, "good.wsz");
    strcpy(skins[1], "missing.wsz");
    skin_count = 2;
    skin_cursor = 0;
    setenv("BIRD_PYTHON", "/bin/false", 1);
    next_skin();
    assert(!strcmp(chosen_skin, "good.wsz") && skin->text == 0x102030);
    next_skin();
    assert(!strcmp(chosen_skin, "warbler") && skin->text != 0x102030);
    assert(said_until);
    said_until = 0;  /* the skin name has disappeared */
    assert(next_frame(1) == -1 && next_frame(0) == -1);
    idle = 0;
    assert(next_frame(1) == TICK_MS);
    helping = 1;
    now.bar[0] = 5;
    assert(next_frame(1) == -1 && next_frame(0) == -1);
    helping = 0;
    paused = 1;
    assert(next_frame(1) == TICK_MS);
    now.bar[0] = 0;
    assert(next_frame(1) == -1);
    say("IN ORDER");
    set_now();
    assert(next_frame(1) > TICK_MS);
    said_until = clock_ms() - 1;
    assert(next_frame(1) == 0);
    tick();
    assert(!said_until && next_frame(1) == -1);
    setenv("BIRD_WARBLER_MPV", "/bin/false", 1);
    strcpy(ipc, "check.ipc");
    assert(!start_mpv(0) && !mpv && sock < 0);
    assert(waitpid(-1, NULL, WNOHANG) < 0 && errno == ECHILD);
    free(skin);
}
""")
    kit = ROOT / "apps/kit"
    subprocess.run(["gcc", "-I", APP, "-I", kit, "-o", folder / "check", folder / "check.c",
                    kit / "bird-kit.c", kit / "qrcodegen.c", "-lm"], check=True)

    # A skin made of our own sheets in another tone comes back as that.
    drawn = skin.load()
    files = {}
    for name, width, height in skin.SHEETS:
        files[f"Some Folder/{name}.BMP"] = bmp(width, height, [p ^ 0x202020 for p in drawn["sheets"][name]],
                                                8 if name == "TEXT" else 24)
    files["viscolor.txt"] = "1,2,3, // ground\n" * 24
    files["pledit.txt"] = "[Text]\nNormal=#102030\nCurrent=405060\nNormalBG=#000000\nSelectedBG=#FFFFFF\n"
    got = converted(archive(files), folder)
    want = skin.block(drawn)
    assert got and len(got) == len(want) and got != want
    header = struct.unpack_from("<30I", got)
    assert header[2] == 0x010203 and header[26:30] == (0x102030, 0x405060, 0, 0xFFFFFF)
    for name, data in (("own", own), ("other", got), ("short", got[:-1]),
                       ("long", got + b"x"), ("bad", bytes(4) + got[4:])):
        (folder / name).write_bytes(data)
    (folder / "own.skin").write_bytes(own)
    subprocess.run([folder / "check"], cwd=folder, check=True, timeout=5)
    first = struct.unpack_from("<I", got, 120)[0]
    assert first == drawn["sheets"]["MAIN"][0] ^ 0x202020

    # A colour list of nothing but empty lines once took hours. The player waits for this.
    start = time.monotonic()
    assert converted(archive({**files, "pledit.txt": b"\n" * 1_000_000 + b"Normal=#102030\n"}), folder)
    assert time.monotonic() - start < 20

    # Only one picture: the rest stays ours.
    partial = archive({"main.bmp": files["Some Folder/MAIN.BMP"], "pledit.txt": files["pledit.txt"],
                       "viscolor.txt": files["viscolor.txt"]})
    got = converted(partial, folder)
    assert got[-400:] == want[-400:] and got[120:124] != want[120:124]
    # The installed block can supply the other windows without the generator.
    built = folder / "built"
    built.mkdir()
    for name in ("skin.py", "skin.h"):
        shutil.copy(APP / name, built)
    (built / "own.skin").write_bytes(own)
    if sys.byteorder == "little":
        assert converted(partial, folder, built) == got
        assert (built / "own.skin").read_bytes() == own
    shutil.copy(APP / "own_skin.py", built)
    (built / "own.skin").write_bytes(own[:-1])
    assert converted(partial, folder, built) == got

    # Refused, with nothing written.
    for bad in (b"not a zip", archive({}), archive({"readme.txt": "x"}),
                archive({"main.bmp": b"BM" + bytes(3_000_000)}),             # a member over the limit
                bytes(5 << 20),                                              # a file over the limit
                archive({"main.bmp": b"BM" + struct.pack("<IHHI", 0, 0, 0, 54) +
                         struct.pack("<IiiHHIIiiII", 40, 1 << 30, 1 << 30, 1, 24, 0, 0, 0, 0, 0, 0)}),
                archive({f"{i}.bmp": b"" for i in range(400)})):
        assert converted(bad, folder) is None, bad[:40]

    # Damaged in any way: a whole skin or none.
    good = archive({"main.bmp": files["Some Folder/MAIN.BMP"], "text.bmp": files["Some Folder/TEXT.BMP"],
                    "pledit.txt": files["pledit.txt"]})
    random.seed(1)
    for _ in range(400):
        data = bytearray(good)
        for _ in range(random.randint(1, 20)):
            data[random.randrange(len(data))] = random.randrange(256)
        if random.random() < 0.3:
            del data[random.randrange(len(data)):]
        (folder / "in.wsz").write_bytes(data)
        try:
            out = skin.block(skin.load(folder / "in.wsz"))
        except Exception:       # skin.py says it and writes nothing
            continue
        assert len(out) == len(want)
    for _ in range(3000):       # the picture reader alone
        data = bytearray(bmp(8, 8, [random.randrange(1 << 24) for _ in range(64)], random.choice((8, 24))))
        for _ in range(random.randint(1, 8)):
            data[random.randrange(min(len(data), 60))] = random.randrange(256)
        try:
            w, h, pixels = skin.bmp(bytes(data))
            assert len(pixels) == w * h
        except (ValueError, struct.error):
            pass


def player(folder):
    from try_app import App
    kit = ROOT / "apps" / "kit"
    subprocess.run(["gcc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-U_FORTIFY_SOURCE",
                    "-I", APP, "-I", kit, "-I", ROOT / "launcher", "-o", folder / "deck", APP / "deck.c",
                    kit / "bird-kit.c", kit / "qrcodegen.c", "-lm"], check=True)
    app, home, media, run = (folder / n for n in ("app", "home", "media", "run"))
    for n in (app, home, run, media / "LISTEN/Album", media / "LISTEN/Warbler"):
        n.mkdir(parents=True)
    for name in ("skin.py", "own_skin.py", "skin.h"):
        shutil.copy(APP / name, app)
    (app / "own.skin").write_bytes(skin.block(skin.load()))
    env = dict(BIRD_HOME=str(home), BIRD_APP=str(app), BIRD_MEDIA=str(media), BIRD_WARBLER_RUN=str(run),
               BIRD_WARBLER_AO="--ao=null", BIRD_WARBLER_LIGHT=str(folder / "none"),
               BIRD_PYTHON=sys.executable)
    empty = folder / "empty"
    empty.mkdir()
    marker = folder / "unexpected-player"
    marker.write_text('#!/bin/sh\ntouch "$BIRD_HOME/started"\nexit 1\n')
    marker.chmod(0o755)
    deck = App([str(folder / "deck")], env={**env, "BIRD_HOME": str(empty), "BIRD_WARBLER_MPV": str(marker)})
    for button in ("a", "a", "r1", "r2", "y", "up", "b", "b"):
        deck.press(button)
    assert deck.end() == 0
    assert not (empty / "started").exists()
    assert "volume 85" in (empty / "state").read_text() and "eq 1" in (empty / "state").read_text()

    # This player cannot finish starting until A has closed the help card.
    warm = folder / "warm"
    warm.mkdir()
    (warm / "item.wav").touch()
    (warm / "last").write_text(str(warm / "item.wav"))
    slow = warm / "player"
    slow.write_text(f"""#!{sys.executable}
import os, time
from pathlib import Path
home = Path(os.environ['BIRD_HOME'])
(home / 'starting').touch()
end = time.monotonic() + 4
while time.monotonic() < end:
    if (home / 'help-seen').exists():
        (home / 'closed').touch()
        break
    time.sleep(0.01)
raise SystemExit(1)
""")
    slow.chmod(0o755)
    deck = App([str(folder / "deck")], env={**env, "BIRD_HOME": str(warm), "BIRD_WARBLER_MPV": str(slow)})
    try:
        for name, key in (("starting", "a"), ("closed", "b")):
            end = time.monotonic() + 5
            while not (warm / name).exists():
                assert time.monotonic() < end and deck.process.poll() is None
                time.sleep(0.01)
            deck.press(key)
    finally:
        code = deck.end()
    assert code == 1  # the player failed, and B dismissed its error
    if not shutil.which("mpv") or not shutil.which("ffmpeg"):
        print("skip - no mpv or ffmpeg, playback did not run")
        return
    env["BIRD_WARBLER_MPV"] = shutil.which("mpv")
    for i, tone in ((1, 220), (2, 2000)):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f={tone}:d=20",
                        "-metadata", f"title=Tone {i}", media / f"LISTEN/Album/0{i}.mp3"], check=True)
    deck = App([str(folder / "deck"), str(media / "LISTEN/Album/01.mp3")], env=env)

    def lit_bars():
        # Bar pixels in the little window: anything but its black ground.
        pixels = deck.pixels()
        return sum(pixels[y * 2880 + x * 4:y * 2880 + x * 4 + 3] != bytes((0x0A, 0x08, 0x05))
                   for y in range(86, 118) for x in range(133, 285, 4))

    def until(check, seconds=8):
        end = time.time() + seconds
        while not check():
            assert time.time() < end and deck.process.poll() is None
            time.sleep(0.05)

    deck.press("a")                                     # the first start shows the buttons
    until(lambda: (home / "help-seen").exists())
    until(lambda: lit_bars() > 0)                       # the song is heard and measured
    deck.press("y")
    for name in ("right", "up", "up"):
        deck.press(name)
    until(lambda: (home / "state").exists() and "eq 1\ngain 0 0 4" in (home / "state").read_text())
    deck.press("y")
    deck.press("r1", settle=1.0)
    until(lambda: (home / "last").read_text().endswith("02.mp3"))
    deck.press("a")                                     # pause: the bars fall
    until(lambda: lit_bars() == 0)
    deck.press("a")
    until(lambda: lit_bars() > 0)
    (media / "LISTEN/Warbler/dusk.wsz").write_bytes(archive({"main.bmp": bmp(275, 116, [0x800000] * 31900)}))
    deck.press("start")                                 # the buttons again
    deck.press("x")                                     # next skin, and the card closes
    deck.press("b")
    assert deck.end() == 0
    assert subprocess.run(["pgrep", "-f", str(run / "warbler.ipc")], capture_output=True).returncode == 1
    assert not (run / "warbler.ipc").exists()
    # The new skin is found at the next start and left where the menu looks.
    (home / "state").write_text("volume 80\n")
    deck = App([str(folder / "deck")], env=env)
    until(lambda: (home / "skin.bin").exists())
    deck.press("b", settle=0.5)
    assert deck.end() == 0


with tempfile.TemporaryDirectory() as tmp:
    skins(Path(tmp))
    player(Path(tmp))
print("warbler deck: ok")
