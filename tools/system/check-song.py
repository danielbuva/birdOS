"""Keep a song in a running game, then play it with the real frontend.

A song may change no save, no state and no setting, and needs the core that
made it. Runs in the disposable build container like check-pairs.py, with its
own /storage. check-song.py STOP.so CORE FRONTEND..."""
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
import time

pairs = runpy.run_path(str(Path(__file__).with_name("check-pairs.py")))
Game = pairs["Game"]
SONGS = Path("/storage/media/LISTEN/Game songs")
WORD = Path("/storage/bird-data/Bird/state/keep-song")
KEPT, AWAKE = Path("/run/bird/song-kept"), Path("/run/bird/stay-awake")
KEEP = "300 STREAMING_TOGGLE"


def play(game, song, *extra):
    """A song never ends by itself. (log, whether a closed lid may go on playing)"""
    env = dict(PATH="/usr/bin:/bin", HOME=str(game.folder), XDG_CONFIG_HOME=str(game.folder),
               BIRD_SONG=str(song), BIRD_SAVE_WRITER="1", INVOCATION_ID=os.urandom(16).hex())
    p = subprocess.Popen([*game.command, "-v", "--config", game.folder / "test.cfg", "-L", game.core, *extra, game.rom],
                         env=env, cwd=game.folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT)
    time.sleep(1.5)
    awake = AWAKE.exists() and subprocess.run(["flock", "-ns", AWAKE, "true"]).returncode == 1
    p.send_signal(signal.SIGTERM)
    log = p.communicate(timeout=10)[0].decode(errors="replace")
    assert p.returncode == 0, log[-2000:]
    return log, awake


def check(game):
    claims = lambda: {p.name for p in Path("/run/bird").iterdir() if p.name.startswith(("unsaved-", "saving-"))}
    others = claims()  # check-handover.py leaves some of its own
    game.rom = Path("/storage/roms/GB/Pair (USA) [!].gb")
    game.rom.parent.mkdir(parents=True, exist_ok=True)
    game.rom.write_bytes(pairs["cartridge"]())
    # Without the switch nothing happens.
    game.run(commands=KEEP, frames=400)
    assert not SONGS.exists() and not KEPT.exists()
    WORD.parent.mkdir(parents=True, exist_ok=True)
    SONGS.parents[1].mkdir(parents=True, exist_ok=True)  # the card has it
    WORD.write_text("on\n")
    for n in (1, 2):
        log = game.run(commands=KEEP, frames=400)
        song = SONGS / f"Pair {n}.song"
        assert f'Kept as "{song}"' in log and KEPT.exists(), log[-2000:]
        KEPT.unlink()
    head = song.read_bytes().split(b"\n", 5)
    assert head[:4] == [b"BIRDSONG1", b"GB/Pair (USA) [!].gb", b"gambatte", b"0"], head
    assert len(head[5]) == int(head[4].split()[1]) and song.stat().st_size < 8192
    # Played as bird-session.h does it.
    game.run(frames=5, auto=False)
    before = game.files()
    log, awake = play(game, song, "-Mnoload-nosave")
    assert awake and "[Song]" not in log, log[-2000:]
    # A loop, and a song of another core or with a damaged state.
    text = song.read_bytes()
    for data, works in ((text.replace(b"\n0\n", b"\n60\n", 1), True), (text.replace(b"gambatte", b"gambatt", 1), False),
                        (text[:-9] + bytes([text[-9] ^ 1]) + text[-8:], False), (text[:200], False), (b"", False)):
        song.write_bytes(data)
        log, awake = play(game, song, "-Mnoload-nosave")
        assert awake == works and ("can't be played" in log) != works, log[-2000:]
        assert song.read_bytes() == data
    assert game.files() == before
    assert claims() == others
    print("PASS songs kept, played, refused, and no save touched", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    if "CHECK_DISPOSABLE_RUN" not in os.environ or WORD.exists() or SONGS.exists():
        raise SystemExit("use the disposable build container without songs")
    stop, core, *command = sys.argv[1:]
    with tempfile.TemporaryDirectory(prefix="bird-song.") as tmp:
        check(Game(Path(tmp), command, Path(core), stop, False, True))
    shutil.rmtree(SONGS)
    WORD.unlink()
