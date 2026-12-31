"""Go back in a real frontend: Undo load and the in-game saves from before this session, and a
start at the title screen (bird-kept.h). Everything is asked for through the in-game menu, whose
program is a stand-in here. Use a disposable machine: the switches have fixed places under /storage.

  check-kept.py TEST-CORE GAMBATTE FRONTEND...   (the frontend of check-load.c)"""
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile

pairs = import_module("check-pairs")
handover = import_module("check-handover")
REAL = b"/usr/bin/bird-game-menu\0"
MENU = Path("/tmp/stand-in-game-menu")       # as long as the real one: the test build's name for it is written over
DATA = Path("/storage/bird-data/Bird")
WIDTH = 640 if os.environ.get("BIRD_DEVICE") else 720  # The frontend refuses a box wider than its panel.
STAND_IN = f"""#!{sys.executable}
# One line of $CHECK_ANSWERS for each time the menu opens: "left games;pick games".
import os, socket
s = socket.socket(fileno=4)
rows, shown, log = [], False, open(os.environ["CHECK_MENU"], "a")
answers = open(os.environ["CHECK_ANSWERS"]).read().splitlines()
open(os.environ["CHECK_ANSWERS"], "w").write("\\n".join(answers[1:]))
answers = answers[0].split(";") if answers else []
while text := s.recv(1024).decode():
    if text.startswith("row"):
        rows.append(text)
    if text == "go":
        log.write("\\n".join(rows) + "\\n\\n")
        log.flush()
        rows = []
        if not shown:
            s.send(b"show\t0 0 {WIDTH} 480")
        shown = True
        if not answers:
            break
        s.send(answers.pop(0).replace(" ", "\\t").encode())
"""


def rows(game):
    """What each opening of the menu showed: id -> (value, flags, note)."""
    shown = []
    for menu in game.menu.read_text().split("\n\n")[:-1]:
        shown.append({row.split("\t")[1]: row.split("\t")[3:] for row in menu.splitlines()})
    return shown


def play(game, *answers, at=20, **how):
    """A session. The menu opens every ten frames, once for each answer."""
    game.menu.write_text("")
    (game.folder / "answers").write_text("\n".join(answers))
    commands = ";".join(f"{at + 10 * i} BIRD_MENU game" for i in range(len(answers)))
    how.setdefault("frames", at + 10 * len(answers) + 20)
    how.setdefault("threaded", False)       # a load is there a few frames later, however busy the machine is
    env = {"CHECK_MENU": game.menu, "CHECK_ANSWERS": game.folder / "answers", **dict(how.pop("env", {}))}
    log = game.run(commands=how.pop("commands", commands), env=env, **how)
    return rows(game), log


def kept(game, kind):
    return sorted(p for p in game.save.iterdir() if f".srm.{kind}-" in p.name)


def total(path):
    return pairs.counters(pairs.plain(path))[0]


def progress(game):
    """An older state in slot 1 and a much newer in-game save. What the newer one counts."""
    game.put({})
    game.run(frames=40)
    old = game.files()["Pair.state.auto"]
    for _ in range(3):
        game.run(frames=120)
    (game.save / "Pair.state1").write_bytes(old)
    return game.count()[0]


def undo(game):
    newest = progress(game)
    before = game.files()
    play(game, "pick load")
    assert game.count()[0] < newest / 2
    save, = kept(game, "before")
    assert newest <= total(save) < newest * 1.1, (newest, total(save))
    after = game.files()
    # Another start. Nothing is in memory, and the row is there, with its age and asked twice.
    menu, log = play(game, "pick unload")
    assert menu[0]["unload"] == ["", "k!", "BACK TO WHERE YOU WERE JUST NOW"], menu
    assert pairs.RESUMED in log
    count = game.count()
    assert newest <= count[0] < newest * 1.5 and pairs.same(count), (newest, count)     # the machine too
    game.coherent()
    # Again: back to the session in between.
    play(game, "pick unload")
    assert game.count()[0] < newest / 2
    # Twice in one session, from the card and then from memory.
    game.put(after)
    menu, _ = play(game, "pick unload", "pick unload")
    assert menu[1]["unload"][1] == "k" and game.count()[0] < newest / 2
    # A state that a load brought is held back from the file as before.
    game.put(before)
    play(game, "pick load", "pick unload")
    assert newest <= game.count()[0]
    # The game ends while the state is still being read, or right after: nothing is dropped.
    for frames in (*range(21, 40), *[45] * 5):
        game.put(before)
        play(game, "pick load", frames=frames, threaded=True)
        copy = game.save / "Pair.state.unload"
        assert copy.exists() and pairs.counters(pairs.battery(pairs.plain(copy)))[0] >= newest, (frames, game.log[-2000:])
        assert total(game.srm) >= newest or total(kept(game, "before")[0]) >= newest
    print("PASS Undo load in the same and in a later session", flush=True)


def stops(game):
    """Killed at any change of a file: the newer in-game save stays somewhere."""
    newest = progress(game)
    before = game.files()
    play(game, "pick load", interval=1)
    steps = game.steps.read_text().splitlines()
    for n in range(1, len(steps) + 1):
        game.put(before)
        play(game, "pick load", interval=1, stop=n)
        saves = [game.srm, *kept(game, "before")]
        assert any(total(p) >= newest for p in saves if p.exists()), (steps[n - 1], list(game.save.iterdir()))
        unload = game.save / "Pair.state.unload"
        if unload.exists():
            assert pairs.counters(pairs.battery(pairs.plain(unload)))[0] >= newest
    print("PASS", len(steps), "stops while a state is loaded and played on", flush=True)


def saves(game):
    row = DATA / "dev/in-game-saves"
    newest = progress(game)
    play(game, "pick load")
    row.unlink(missing_ok=True)
    menu, _ = play(game, "pick nothing")
    assert "games" not in menu[0]
    row.touch()
    count = len(kept(game, "before")) + len(kept(game, "was"))
    menu, _ = play(game, "right games;right games;left games;left games;pick games")
    assert menu[0]["games"][0] == f"1 OF {count}" == menu[4]["games"][0] and menu[1]["games"][0] == f"{count} OF {count}", menu
    # The newest is the one from before the load. The game starts again from it.
    saved, session = game.count()
    assert newest <= saved and session < saved / 2, (newest, saved, session)
    # And one can go back from that as well.
    menu, _ = play(game, "pick unload")
    assert game.count()[0] < newest / 2, (newest, game.count())
    print("PASS in-game saves", flush=True)


def bounds(game):
    progress(game)
    for _ in range(12):
        play(game, "pick load", "pick load", "pick unload", interval=1, frames=80)
    assert len(kept(game, "before")) <= 6 and len(kept(game, "was")) <= 4, list(game.save.iterdir())
    assert not [p for p in game.save.iterdir() if ".bird-save-" in p.name]
    print("PASS", len(kept(game, "before")), "and", len(kept(game, "was")), "kept saves after many loads", flush=True)


def title(game):
    """The same game under /storage/roms, where choices name it."""
    choices, setting = DATA / "state/play-choices", DATA / "state/game-start"
    left = game.save / "Pair.state.left"
    here = str(game.rom)
    others = handover.claims()               # check-pairs.py kills frontends, and their marks stay here
    newest = progress(game)
    before = game.files()
    for text, word, starts in (("", "", False), (f"{here}\t-\t-\t-\ttitle\n", "", True), ("system:GB\t-\t-\t-\ttitle\n", "", True),
                               (f"system:GB\t-\t-\t-\ttitle\n{here}\tmgba\t-\tfastest\tresume\n", "title", False),
                               (f"{here}.gb\t-\t-\t-\ttitle\nsystem:GBC\t-\t-\t-\ttitle\n", "", False), ("", "title\n", True),
                               ("", "resume", False)):
        choices.write_text(text)
        setting.write_text(word)
        game.put(before)
        _, log = play(game, "pick nothing")
        assert (pairs.RESUMED not in log) == starts == ("title screen" in log), (text, word, log[-1500:])
        # The cartridge here saves all the time, so this was more than a look.
        assert left.exists() == starts
        if starts:
            assert left.read_bytes() == before["Pair.state.auto"]
            assert game.count()[0] >= newest and game.count()[1] < newest / 2
            game.coherent()
    choices.write_text(f"{here}\t-\t-\t-\ttitle\n")
    # The way back is in the menu, first while the resume point is still in its place, then beside it.
    game.put(before)
    menu, _ = play(game, "pick left")
    assert menu[0]["left"][1] == "k" and pairs.same(game.count()) and game.count()[0] >= newest, menu
    game.put(before)
    play(game, frames=200)
    saved, session = game.count()
    assert left.exists()
    menu, _ = play(game, "pick left")
    assert game.count()[0] > saved and session < game.count()[1] < session * 1.6, (saved, session, game.count())
    # The state waits in RAM and the writer behind the menu puts it on the card (bird-handover.h),
    # with the older one still waiting there as well.
    for waits in (False, True):
        game.put(before)
        choices.write_text("")
        waiting = [handover.leave(game)[0]] if waits else []
        point = (waiting[0] / "0.data").read_bytes() if waits else pairs.plain(game.auto)
        choices.write_text(f"{here}\t-\t-\t-\ttitle\n")
        claim, log = handover.leave(game, frames=60)
        assert "title screen" in log and claim.is_dir(), log[-1500:]
        for each in (*waiting, claim):
            handover.write(game, each)
        assert handover.claims() == others and game.count()[1] < newest / 2, game.log[-1500:]
        assert pairs.plain(left) == point
        game.coherent()
    # A finished cartridge writes nothing: only a look, and the resume point stays.
    game.rom.write_bytes(pairs.cartridge(finite=True))
    game.put({})
    choices.write_text("")
    game.run(frames=120)
    point = game.auto.read_bytes()
    save = game.srm.read_bytes()
    choices.write_text(f"{here}\t-\t-\t-\ttitle\n")
    game.rom.write_bytes(bytes(pairs.cartridge(finite=True)).replace(bytes.fromhex("af ea 00 c0"), bytes.fromhex("18 fe 00 c0")))
    for _ in range(3):
        play(game, "pick nothing")
        assert game.auto.read_bytes() == point and game.srm.read_bytes() == save and not left.exists()
    choices.write_text("")
    print("PASS starts at the title screen", flush=True)


def large(game):
    """A state of a megabyte, several loads in a row, and a core that can't undo."""
    game.rom = game.folder / "Pair.tst"
    unload = game.save / "Pair.state.unload"
    game.rom.write_bytes(bytes([1, 0, 0, 0, 16 | 2]))
    game.put({"Pair.srm": struct.pack("<I", 101)})
    game.run(threaded=False)
    old = game.auto.read_bytes()
    game.rom.write_bytes(bytes([2, 0, 0, 0, 16 | 2]))
    game.put({"Pair.srm": struct.pack("<I", 202), "Pair.state1": old})
    game.run(commands=";".join(f"{n} LOAD_STATE_SLOT 1" for n in range(12, 780, 12)), frames=800, auto=False)
    # The newest of them: the machine that an earlier one brought.
    assert struct.unpack_from("<I", pairs.plain(unload), 16) == (1,)
    assert pairs.plain(unload)[-8:] == b"END \0\0\0\0"
    assert [pairs.plain(p) for p in kept(game, "before")] == [struct.pack("<I", 202)]
    assert pairs.plain(game.srm) == struct.pack("<I", 202)       # nothing was saved in the game since
    assert game.log.count("restore 1 ") > 1
    # One load, and the game ends at the same moment.
    game.run(commands="12 LOAD_STATE_SLOT 1", frames=16, auto=False)
    assert struct.unpack_from("<I", pairs.plain(unload), 16) == (2,)
    game.rom.write_bytes(bytes([2, 0, 0, 0, 16 | 2 | 1]))
    game.run(commands="12 LOAD_STATE_SLOT 1", auto=False)
    assert not unload.exists()
    print("PASS a large state, many loads and a core without undo", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    core, gambatte, *command = sys.argv[1:]
    if "CHECK_DISPOSABLE_RUN" not in os.environ:
        raise SystemExit("this check writes to /storage: only on a disposable machine")
    # The build has no right to put anything into /usr/bin, so a copy of the test build asks for a menu in /tmp.
    program = Path(command[-1])
    body, name = program.read_bytes(), bytes(MENU) + b"\0"
    assert len(name) == len(REAL) and body.count(REAL) == 1, body.count(REAL)
    command[-1] = "/tmp/check-kept"
    Path(command[-1]).write_bytes(body.replace(REAL, name))
    Path(command[-1]).chmod(0o755)
    MENU.write_text(STAND_IN)
    MENU.chmod(0o755)
    for name in ("dev", "state"):
        (DATA / name).mkdir(parents=True, exist_ok=True)
    roms = Path("/storage/roms/GB")

    def one(check, zipped, folder=None):
        if not folder:
            with tempfile.TemporaryDirectory() as folder:
                return one(check, zipped, Path(folder))
        game = pairs.Game(folder, command, Path(core if check is large else gambatte), None, False, zipped)
        game.menu = folder / "menu"
        check(game)

    try:
        with ThreadPoolExecutor(4) as pool:
            for done in [pool.submit(one, check, zipped)
                         for check in (stops, undo, bounds, large) for zipped in (False, True)]:
                done.result()
        for zipped in (False, True):         # their switches are for everything on the machine
            one(saves, zipped)
            shutil.rmtree(roms, ignore_errors=True)
            roms.mkdir(parents=True)
            one(title, zipped, roms)
    finally:
        MENU.unlink()
        Path(command[-1]).unlink()
