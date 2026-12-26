#!/usr/bin/env python3
"""Whose save it is when games come and go with a second card: the real
bird-scope against folders, and stopped before each of its changes."""
import fcntl
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from systemd_fixture import systemd_flags


def own_mounts():
    """A mount namespace for this test alone, where that is allowed."""
    try:
        os.unshare(os.CLONE_NEWNS)
    except (AttributeError, OSError):
        return False
    return not subprocess.run(["mount", "--make-rprivate", "/"], capture_output=True).returncode


ROOT = Path(__file__).resolve().parents[3]
CC, CFLAGS, LIBS = systemd_flags()
CUT = re.search(r"CUT = r'''\n(.*?)'''", (ROOT/"kernel/rocknix/tests/test-save-adoption.py").read_text(), re.S)[1]

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    run, data, roms, client, shim = tmp/"run", tmp/"data", tmp/"data/ROMS", tmp/"bird-scope", tmp/"cut.so"
    table = subprocess.run(["bash", ROOT/"tools/system/content-tuples.sh", ROOT/"kernel/rocknix/stock-root/run-content.sh"],
                           check=True, capture_output=True, text=True).stdout
    (tmp/"content-tuples.h").write_text(table)
    said = tmp/"said"
    for name, text in (("screen", f'printf "%s|" "$@" >{said}'), ("attach", f"mv {tmp}/late {tmp}/two/snes/Late.sfc")):
        (tmp/name).write_text(f"#!/bin/sh\n{text}\n")
        (tmp/name).chmod(0o755)
    subprocess.run([CC, *CFLAGS, "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-format-truncation",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f'-DROMS="{roms}/"', f'-DPART_SCREEN="{tmp}/screen"',
                    f'-DSECOND_DISK="{tmp}/disk"', f'-DSECOND_ATTACH="{tmp}/attach"', "-DSECOND_SECONDS=1", f"-I{tmp}", "-o", client,
                    ROOT/"tools/system/bird-scope.c", *LIBS], check=True)
    (tmp/"cut.c").write_text(CUT)
    subprocess.run([CC, "-shared", "-fPIC", "-o", shim, tmp/"cut.c", "-ldl"], check=True)
    plain = tmp/"plain"
    subprocess.run([CC, *CFLAGS, "-O1", "-w", f'-DBIRD_RUN="{run}"', f'-DDATA="{data}"', f'-DROMS="{roms}/"', f"-I{tmp}",
                    "-o", plain, ROOT/"tools/system/bird-scope.c", *LIBS], check=True)

    def put(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def fresh():
        for path in (run, data, tmp/"two"):
            shutil.rmtree(path, ignore_errors=True)
        for path in (run, data/"Saves", data/"States", data/"Bird/state", roms/"SNES/.sd2", roms/"NDS/.sd2", roms/"PS/.sd2"):
            path.mkdir(parents=True)
        for system, folder in (("SNES", "sfc"), ("NDS", "nds"), ("PS", "psx")):
            (tmp/"two"/folder).mkdir(parents=True)
            (roms/system/".sd2"/folder).symlink_to(tmp/"two"/folder)

    def start(path, cut=0, ok=True):
        """What a start would use: (title, file), or None when it was cut."""
        env = dict(os.environ, LD_PRELOAD=str(shim), CUT=str(cut)) if cut else None
        r = subprocess.run([plain if cut else client, "owner", roms/path], capture_output=True, text=True, env=env, timeout=30)
        if cut and r.returncode == 99:
            return None
        assert (r.returncode == 0) == ok, (r.returncode, r.stdout, r.stderr)
        return ok and tuple(r.stdout.splitlines())

    def files():
        return {str(p.relative_to(data)): p.read_text() for p in data.rglob("*")
                if p.is_file() and "ROMS/SNES" not in str(p) and "/." not in str(p.relative_to(data))}

    SFC, ONE = "SNES/.sd2/sfc/Shelf/Zelda.sfc", "SNES/Shelf/Zelda.sfc"
    SAVES = data/"Saves"/next(row.split('"')[9] for row in table.splitlines() if '"SNES"' in row)

    # A folder of another name (keep-layout) is mounted at the start of its
    # game, and saves go by the system's own name.
    if own_mounts():
        fresh()
        put(roms/"megadrive/Sonic.md", "a game")
        assert start("MD/.as/megadrive/Sonic.md") == ("MD/Sonic.md", str(roms/"MD/.as/megadrive/Sonic.md"))
        assert (roms/"MD/.as/megadrive/Sonic.md").read_text() == "a game"
        assert start("MD/.as/megadrive/Sonic.md")[0] == "MD/Sonic.md"      # mounted once, not again
        assert subprocess.run(["grep", "-c", "/MD/.as/megadrive", "/proc/self/mounts"],
                              capture_output=True, text=True).stdout.strip() == "1"
        assert not list(data.rglob(".games"))
        subprocess.run(["umount", roms/"MD/.as/megadrive"], check=True)

    # A card that never met another: nothing is looked at or written.
    fresh()
    put(roms/ONE, "game a")
    assert start(ONE) == (ONE, str(roms/ONE)) and not list(data.rglob(".games"))

    # The same game from the second card goes on with the same save, whichever
    # card it is on, and under another system's folder name.
    put(SAVES/ONE/"Zelda.srm", "forty hours")
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game a")
    assert start(SFC) == (ONE, str(roms/SFC))
    (roms/ONE).unlink()
    assert start(SFC)[0] == ONE
    put(roms/ONE, "game a")
    assert start(ONE)[0] == ONE

    # Another game of that name: its own place, the first one's stays as it is.
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    other = start(SFC)[0]
    assert re.fullmatch(re.escape(ONE) + "@[0-9a-f]{8}", other), other
    assert (SAVES/other/"Zelda.srm").read_text() == "forty hours"      # a newer version goes on
    put(SAVES/other/"Zelda.srm", "b's own")
    put(SAVES/ONE/"Zelda.srm", "forty-one hours")
    assert start(SFC)[0] == other and start(ONE)[0] == ONE
    assert (SAVES/other/"Zelda.srm").read_text() == "b's own"
    assert (SAVES/ONE/"Zelda.srm").read_text() == "forty-one hours"
    # Also with the first game gone from the first card.
    (roms/ONE).unlink()
    assert start(SFC)[0] == other

    # A game of the first card only was never written down. Once it is gone, a
    # second card's game of its name takes its saves, and they are copied aside.
    def kept(note):
        for _ in range(500):
            if note.exists() and int(note.read_text(), 16) == 1:
                return
            time.sleep(0.01)
        raise AssertionError("the old saves were not kept")

    STATES = data/"States"/next(row.split('"')[11] for row in table.splitlines() if '"SNES"' in row)
    fresh()
    put(roms/ONE, "game a")
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(STATES/ONE/"Zelda.state.auto", "by the door")
    assert start(ONE)[0] == ONE and not list(data.rglob(".games"))
    (roms/ONE).unlink()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    assert start(SFC)[0] == ONE
    kept(data/"Saves/.games"/(ONE + "@was"))
    put(SAVES/ONE/"Zelda.srm", "b's own"), put(STATES/ONE/"Zelda.state.auto", "b's")
    assert start(SFC)[0] == ONE
    was = SAVES/(ONE + "@was")/"Zelda.srm", STATES/(ONE + "@was")/"Zelda.state.auto"
    assert [p.read_text() for p in was] == ["forty hours", "by the door"]
    # A copy that a cut stopped is finished later, and keeps what it had.
    was[1].unlink()
    put(data/"Saves/.games"/(ONE + "@was"), "%016x\n" % 2)
    assert start(SFC)[0] == ONE
    kept(data/"Saves/.games"/(ONE + "@was"))
    assert [p.read_text() for p in was] == ["forty hours", "b's"]
    # Someone else plays: their Saves and States are mounts, which no rename leaves (docs/PLAYERS.md).
    if own_mounts():
        shutil.move(STATES/ONE/"Zelda.state.auto", tmp/"kept-state")
        subprocess.run(["mount", "-t", "tmpfs", "tmpfs", data/"States"], check=True)
        put(STATES/ONE/"Zelda.state.auto", "theirs")
        (run/"player").write_text("2\n")
        put(data/"Saves/.games"/(ONE + "@was"), "%016x\n" % 2)
        assert start(SFC)[0] == ONE
        kept(data/"Saves/.games"/(ONE + "@was"))
        assert was[1].read_text() == "theirs"
        subprocess.run(["umount", data/"States"], check=True)
        (run/"player").unlink()
    # Nothing there, nothing kept.
    fresh()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    assert start(SFC)[0] == ONE and not list(data.rglob("*@was*"))
    # DS saves are single files.
    fresh()
    put(roms/"NDS/Mario.dsv", "stars"), put(tmp/"two/nds/Mario.nds", "game a")
    start("NDS/.sd2/nds/Mario.nds")
    kept(data/"Saves/.games/NDS/Mario.dsv@was")
    assert (roms/"NDS/Mario@was.dsv").read_text() == "stars"

    # Two games of one name on two cards that take turns.
    fresh()
    for turn in range(2):
        for game in "ab":
            put(tmp/"two/sfc/Shelf/Zelda.sfc", "game " + game)
            title = start(SFC)[0]
            if not turn:
                put(SAVES/title/"Zelda.srm", game)
            assert (SAVES/title/"Zelda.srm").read_text() == game

    # Discs whose list reads the same differ by what it names.
    fresh()
    cue = 'FILE "Track.bin" BINARY\n'
    put(roms/"PS/Game.cue", cue), put(roms/"PS/Track.bin", "disc a")
    put(tmp/"two/psx/Game.cue", cue), put(tmp/"two/psx/Track.bin", "disc b")
    assert "@" in start("PS/.sd2/psx/Game.cue")[0]
    put(tmp/"two/psx/Track.bin", "disc a")
    assert "@" not in start("PS/.sd2/psx/Game.cue")[0]
    put(tmp/"two/psx/List.m3u", "#EXTM3U\r\nGame.cue\r\n")
    assert start("PS/.sd2/psx/List.m3u")[0] == "PS/List.m3u"

    # DS saves lie together and go by the file's name.
    fresh()
    put(roms/"NDS/Mario.dsv", "stars")
    put(tmp/"two/nds/deep/Mario.nds", "game a")
    assert start("NDS/.sd2/nds/deep/Mario.nds")[1] == str(roms/"NDS/.sd2/nds/deep/Mario.nds")
    put(tmp/"two/nds/deep/Mario.nds", "game b")
    for _ in range(2):
        link = Path(start("NDS/.sd2/nds/deep/Mario.nds")[1])
        assert re.fullmatch(r"Mario@[0-9a-f]{8}\.nds", link.name) and link.read_text() == "game b"
        assert (roms/"NDS"/(link.stem + ".dsv")).read_text() == "stars" == (roms/"NDS/Mario.dsv").read_text()

    # Stopped before each change: no save is lost, and the next start is right.
    cut = 1
    while True:
        fresh()
        put(roms/ONE, "game a")
        put(SAVES/ONE/"Zelda.srm", "forty hours")
        put(SAVES/ONE/"Zelda.rtc", "clock")
        put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
        done = start(SFC, cut)
        assert (SAVES/ONE/"Zelda.srm").read_text() == "forty hours"
        title = start(SFC)[0]
        assert "@" in title and (SAVES/title/"Zelda.srm").read_text() == "forty hours"
        assert (SAVES/title/"Zelda.rtc").read_text() == "clock"
        assert not (data/"Saves/.bird-adopt").exists()
        if done:
            break
        cut += 1
    assert cut > 8, cut

    # The same with the first game gone: the copy of its saves is made in the end,
    # and before that nobody but the copy's own start has a claim to them.
    def cut_copy(cut):
        fresh()
        put(SAVES/ONE/"Zelda.srm", "forty hours"), put(STATES/ONE/"Zelda.state.auto", "by the door")
        put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
        done = start(SFC, cut)
        assert start(SFC)[0] == ONE
        kept(data/"Saves/.games"/(ONE + "@was"))
        assert [p.read_text() for p in was] == ["forty hours", "by the door"], cut
        return done
    for cut in range(1, 100):
        if cut_copy(cut):
            break
    assert cut > 8, cut

    # A copy that stands still: a start with nothing to copy goes on, one whose old
    # saves are to be copied waits before its game can write over them.
    def waits(change=None):
        with open(run/"save-was.lock", "a") as copying:
            fcntl.flock(copying, fcntl.LOCK_EX)
            assert start("SNES/.sd2/sfc/Shelf/Other.sfc")
            late = subprocess.Popen([client, "owner", roms/SFC], stdout=subprocess.PIPE, text=True)
            try:
                late.communicate(timeout=0.5)
                raise AssertionError("it did not wait")
            except subprocess.TimeoutExpired:
                assert not (SAVES/(ONE + "@was")).exists()
            if change:
                change()
        assert late.communicate(timeout=30)[0].splitlines()[0] == ONE and late.returncode == 0
    fresh()
    note = data/"Saves/.games"/(ONE + "@was")
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    put(tmp/"two/sfc/Shelf/Other.sfc", "game c")
    waits()
    kept(note)
    assert (SAVES/(ONE + "@was")/"Zelda.srm").read_text() == "forty hours"
    # Started again during its first copy: once that is through, nothing is left to do.
    shutil.rmtree(SAVES/(ONE + "@was"))
    note.write_text(f"{2:016x}\n")
    waits(lambda: note.write_text(f"{1:016x}\n"))
    assert not (SAVES/(ONE + "@was")).exists()

    # A card that fails between two files of a disc: no start, and no name taken
    # with a mark that the whole disc does not have. A track that was never
    # there is the emulator's to report. A folder of the game's name is no game.
    fresh()
    put(tmp/"two/psx/Game.cue", 'FILE "Track.bin" BINARY\n')
    (tmp/"two/psx/Track.bin").symlink_to("Track.bin")       # can't be opened, as after an I/O error
    start("PS/.sd2/psx/Game.cue", ok=False)
    assert not list(data.rglob(".games/PS/*"))
    (tmp/"two/psx/Track.bin").unlink()
    (roms/"PS/Game.cue").mkdir()
    assert start("PS/.sd2/psx/Game.cue")[0] == "PS/Game.cue"
    # The first card's game is there and can't be read: nobody takes its saves.
    fresh()
    (roms/ONE).parent.mkdir()
    (roms/ONE).symlink_to("Zelda.sfc")
    put(SAVES/ONE/"Zelda.srm", "forty hours"), put(tmp/"two/sfc/Shelf/Zelda.sfc", "game b")
    start(SFC, ok=False)
    assert not list(data.rglob(".games/SNES/*"))

    # A save that can't be kept apart is no permission to start.
    fresh()
    put(tmp/"two/sfc/Shelf/Zelda.sfc", "game a")
    put(data/"Saves/.games", "in the way")
    start(SFC, ok=False)
    fresh()
    start(SFC, ok=False)        # nothing to read

    # A game chosen before the card is attached, and one whose card is gone.
    def choose(path):
        said.unlink(missing_ok=True)
        request = run/"request"
        request.write_text(f"2\nx\nName\n{roms/path}\n")
        code = subprocess.run([client, "run", request], capture_output=True, timeout=30).returncode
        return code, said.exists() and said.read_text(), request.exists()

    fresh()
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert code == 76 and "SECOND CARD IS NOT IN" in text and not left
    (tmp/"disk").touch()
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert code == 76 and "NOT FOUND ON THE CARD" in text and not left
    (tmp/"two/snes").mkdir()
    (roms/"SNES/.sd2/snes").symlink_to(tmp/"two/snes")
    put(tmp/"late", "game")
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert (roms/"SNES/.sd2/snes/Late.sfc").exists() and not text and left, (code, text)
    # A card that doesn't answer: the menu comes back all the same.
    (roms/"SNES/.sd2/snes/Late.sfc").unlink()
    (tmp/"attach").write_text("#!/bin/sh\nexec sleep 25\n")
    began = time.monotonic()
    code, text, left = choose("SNES/.sd2/snes/Late.sfc")
    assert code == 76 and "NO ANSWER FROM CARD 2" in text and not left, (code, text)
    assert 1 <= time.monotonic() - began < 10
print("PASS saves of games on a second card")
