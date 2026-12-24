"""Leave the exit state in RAM, then stop its writer at every file change.

The card must always hold the old state or the complete new one, and a second
run of the writer must finish the job. Runs in the disposable build container
with its own /run/bird, like the failed-close check in check-pairs.py."""
import os
from pathlib import Path
import resource
import runpy
import shutil
import signal
import struct
import subprocess
import sys
import tempfile

pairs = runpy.run_path(str(Path(__file__).with_name("check-pairs.py")))
Game, plain, battery, counters, same = (pairs[k] for k in ("Game", "plain", "battery", "counters", "same"))
RESUMED, MIXED = pairs["RESUMED"], pairs["MIXED"]
RUN = Path("/run/bird")
HANDED = {"BIRD_SAVE_WRITER": "1"}
LATER = "It moves to a state slot on exit"
COPY = "Resuming from the copy in RAM"


def claims():
    return sorted(p.name for p in RUN.iterdir() if p.name.startswith(("unsaved-", "done-", "saving-")))


def leave(game, env=HANDED, **kw):
    owner = os.urandom(16).hex()
    log = game.run(owner=owner, env=env, **kw)
    assert not (RUN / ("saving-" + owner)).exists()
    return RUN / ("unsaved-" + owner), log


def write(game, claim, stop=None, status=0, limit=None, **env):
    def constrain():
        # Also reaches the buffered writes inside libc.
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    env = dict(env, PATH="/usr/bin:/bin", CHECK_ROOT="/", CHECK_LOG=str(game.steps))
    game.steps.unlink(missing_ok=True)
    if stop:
        env["CHECK_STOP"] = str(stop)
    p = subprocess.run([*game.command, "--bird-write-save", claim.name[8:]], env=env, cwd=game.folder,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
                       preexec_fn=constrain if limit else None)
    assert p.returncode == (-signal.SIGKILL if stop else status), (p, stop)
    return p.stderr


def snapshot(claim):
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in claim.iterdir()}


def restore(claim, files):
    for name in claims():
        shutil.rmtree(RUN / name)
    claim.mkdir(mode=0o700)
    for name, (data, when) in files.items():
        (claim / name).write_bytes(data)
        os.utime(claim / name, ns=(when, when))


def settled(game):
    """At worst an empty file, from a kill between its creation and its note."""
    for p in list(game.save.iterdir()):
        if p.name.startswith(".bird-save-"):
            assert not p.stat().st_size, p
            p.unlink()
    game.coherent()


def asked_twice(game):
    """A shutdown can ask a game twice. The second TERM, at any file change of
    its way out, may not end it (docs/POWER_OFF.md)."""
    for env, root in (({}, game.save), (HANDED, RUN)):
        game.put({})
        game.root = root
        claim, _ = leave(game, env=env, frames=10**7, twice=(0, 0))
        if claim.exists():
            write(game, claim)
        leave(game, env={})  # a save to resume
        claim, _ = leave(game, env=env, frames=10**7, twice=(0, 0))
        steps = len(game.steps.read_text().splitlines())
        if claim.exists():
            write(game, claim)
        assert steps
        for n in range(1, steps + 1):
            before = plain(game.auto)
            claim, log = leave(game, env=env, frames=10**7, twice=(n, .5 if n % 2 else .05))
            assert RESUMED in log, (n, log[-3000:])
            if env:
                assert claims() == [claim.name], (n, claims())
                state = (claim / "0.data").read_bytes()
                write(game, claim)
                assert plain(game.auto) == state, n
            assert not claims(), (n, claims())
            game.coherent()
            assert plain(game.auto) != before, n    # the new state is there
        assert RESUMED in leave(game, env={})[1]
        game.root = None
        print("PASS a second TERM at each of", steps, "file changes, state",
              "to RAM" if env else "to the card", flush=True)


def closes_late(core, folder):
    """The same core under the name of one that writes files while it closes.
    Its state is copied beside that, before the record is known."""
    data, name = core.read_bytes(), b"\0Gambatte\0"
    assert data.count(name) == 1
    late = folder / core.name
    late.write_bytes(data.replace(name, b"\0fake-08\0\0"))
    return late


def clear():
    for name in claims():
        shutil.rmtree(RUN / name) if (RUN / name).is_dir() else (RUN / name).unlink()


def killed_leaving(game):
    """Kill the game at each file change in RAM on its way out. The next start
    goes on from the whole new state, else from the battery that is on the card, or
    from the earlier pair if the kill came before that."""
    game.put({})
    leave(game, env={})
    first, one = game.files(), game.count()
    game.root = RUN
    n, held = 0, 0
    while True:
        n += 1
        game.put(first)
        owner = os.urandom(16).hex()
        try:
            game.run(owner=owner, env=HANDED, stop=n)
        except AssertionError:
            assert "succeeded" in game.log, game.log[-3000:]
            break  # it ended before that change
        claim = RUN / ("unsaved-" + owner)
        if (claim / "job").exists():
            state = (claim / "0.data").read_bytes()
            write(game, claim)
            assert plain(game.auto) == state, n
            game.root = None
            assert RESUMED in game.run(), n
            game.root = RUN
            clear()
            continue
        held += (claim / "0.data").exists()
        assert not claim.exists() or not (claim / "0.data").exists() or \
            (claim / "0.data").read_bytes().endswith(b"END \0\0\0\0"), n
        game.root = None
        saved = plain(game.srm) != battery(plain(game.auto))
        copied = (claim / "0.data").exists()
        log = game.run()
        assert (RESUMED if copied or not saved else MIXED) in log and (COPY in log) == copied, (n, log[-3000:])
        assert game.count()[0] > one[0], n
        assert not copied or saved, n
        game.root = RUN
        clear()
    clear()
    game.root = None
    assert n > 5 and held, (n, held)
    print("PASS killed at each of", n - 1, "file changes on the way out", flush=True)


def check(game, zipped):
    # Nobody to write it later: save before leaving, as ever.
    claim, log = leave(game, env={})
    assert not claims() and "succeeded" in log
    game.coherent()
    first, one = game.files(), game.count()

    # The battery lands before the game ends. The state waits in RAM.
    claim, log = leave(game)
    assert claims() == [claim.name] and RESUMED in log
    left, handed = game.files(), snapshot(claim)
    assert left["Pair.state.auto"] == first["Pair.state.auto"]
    two = game.count()
    assert two[0] > one[0] and (claim / "0.path").read_text() == str(game.auto)
    state = (claim / "0.data").read_bytes()
    assert battery(state) == plain(game.srm)
    write(game, claim)
    assert not claims() and plain(game.auto) == state
    assert game.auto.read_bytes().startswith(b"#RZIPv") == zipped
    game.coherent()
    write(game, claim)  # already done
    steps = game.steps_of(game, claim, left, handed)

    # Stop the writer anywhere, then run it again.
    for n in range(1, steps + 1):
        game.put(left)
        restore(claim, handed)
        write(game, claim, stop=n)
        assert plain(game.auto) in (plain_of(game, left), state), n
        if (claim / "job").exists():
            # The next launch need not wait for the second run.
            write(game, claim)
        elif claims():
            assert plain(game.auto) == state and claims() == ["done-" + claim.name[8:]]
            write(game, claim)
        assert not claims() and plain(game.auto) == state
        settled(game)
    print("PASS", steps, "stops in the writer", flush=True)

    # A state from another build is kept. The writer moves it to a slot, and
    # it is never missing from both places.
    legacy = pairs["without_pair"](plain_of(game, first))
    game.put(dict(first, **{"Pair.state.auto": legacy}))
    claim, log = leave(game)
    assert RESUMED in log and not game.slots() and game.auto.read_bytes() == legacy
    kept, handed = game.files(), snapshot(claim)
    state = (claim / "0.data").read_bytes()
    steps = game.steps_of(game, claim, kept, handed)
    for n in range(1, steps + 1):
        game.put(kept)
        restore(claim, handed)
        write(game, claim, stop=n)
        assert legacy in game.files().values(), n
        write(game, claim)
        slot, = game.slots()
        assert (game.save / slot).read_bytes() == legacy, n
        assert not claims() and plain(game.auto) == state
        settled(game)
    print("PASS", steps, "stops while keeping the earlier state", flush=True)

    # Play again before the writer has run. Then two claims for one path.
    game.put(first)
    a, _ = leave(game)
    at = game.count()
    b, log = leave(game, frames=1500, options=dict(savestate_automatic_interval=1))
    assert COPY in log and RESUMED in log, log[-2000:]
    assert game.count()[0] > at[0] and same(game.count())
    assert game.auto.read_bytes() == first["Pair.state.auto"]
    newest = (b / "0.data").read_bytes()
    c, log = leave(game)
    assert COPY in log and RESUMED in log and same(game.count())
    last = (c / "0.data").read_bytes()
    assert (a / "job").stat().st_mtime_ns < (b / "job").stat().st_mtime_ns < (c / "job").stat().st_mtime_ns
    for claim, data in ((a, None), (b, newest), (c, last)):
        write(game, claim)
        assert data is None or plain(game.auto) == data
    assert not claims()
    game.coherent()
    log = game.run()
    assert COPY not in log and RESUMED in log
    # A waiting state that no longer fits the battery follows the same order.
    newer = plain(game.srm)
    game.put(first)
    a, _ = leave(game)
    state = (a / "0.data").read_bytes()
    game.srm.write_bytes(newer)
    b, log = leave(game)
    assert COPY in log and LATER in log and RESUMED not in log and not game.slots(), log[-2000:]
    newest = (b / "0.data").read_bytes()
    write(game, a)
    write(game, b)
    slot, = game.slots()
    assert plain(game.save / slot) == state and plain(game.auto) == newest and not claims()
    game.coherent()
    # The first state of a new game exists only in RAM.
    game.put({})
    claim, _ = leave(game)
    assert not game.auto.exists()
    after, log = leave(game)
    assert COPY in log and RESUMED in log
    write(game, claim)
    write(game, after)
    game.coherent()
    print("PASS play again before the save has landed", flush=True)

    # Without room in RAM, save before leaving.
    low = game.folder / "meminfo"
    low.write_text("MemTotal: 1000 kB\nMemAvailable: 16 kB\n")
    for env in (dict(HANDED, CHECK_MEMINFO=str(low)), dict(HANDED, CHECK_FULL=str(RUN))):
        game.put(first)
        claim, log = leave(game, env=env)
        assert not claims() and "succeeded" in log and game.auto.read_bytes() != first["Pair.state.auto"]
        game.coherent()
    print("PASS no room in RAM", flush=True)

    # A full card keeps the old state on it and the new one in RAM.
    game.put(first)
    claim, _ = leave(game)
    before, handed = game.files(), snapshot(claim)
    state = handed["0.data"][0]
    write(game, claim, status=74, limit=1024)
    assert game.files() == before
    assert (claim / "failed").exists() and not (claim / "job").exists()
    assert (claim / "0.data").read_bytes() == state and (claim / "0.path").exists()
    write(game, claim)  # no job, nothing to do
    assert game.files() == before and claim.exists()

    # So does a damaged job. Without one the claim is a recovery copy, whole
    # as it is under its name, and the next start reads it.
    job = handed["job"][0]
    for name, data in (("job", job[:-1]), ("job", b""), ("job", job[:12] + bytes([job[12] ^ 1]) + job[13:]),
                       ("0.data", state[:-8]), ("0.data", state[:99] + bytes([state[99] ^ 1]) + state[100:]),
                       ("0.path", b"Pair.state.auto"), ("0.path", b"")):
        restore(claim, dict(handed, **{name: (data, 1)}))
        write(game, claim, status=74)
        assert game.files() == before and (claim / "failed").exists()
    restore(claim, {k: v for k, v in handed.items() if k != "job"})
    write(game, claim)
    assert game.files() == before and claim.exists()
    log = game.run()
    assert COPY in log and RESUMED in log and MIXED not in log, log[-3000:]
    shutil.rmtree(claim)
    for bad in ("../x", "A" * 32, "0" * 31):
        write(game, Path("unsaved-" + bad), status=2)
    print("PASS full card and damaged jobs", flush=True)


FILM = 48


def ring(before, taken):
    """What a game with Last time on leaves in its claim (bird-recap.h)."""
    head = struct.pack("<8s4I", b"BIRDFLM1", 0, before, taken, 0)
    sizes = b"".join(struct.pack("<2H", *((8, 4) if i < taken else (0, 0))) for i in range(FILM))
    slots = b"".join((struct.pack("<H", i) * 32 if i < taken else b"").ljust(240 * 160 * 2, b"\0")
                     for i in range(FILM))
    return head + sizes + slots


def film(game):
    """(the state it names, the first pixel of each picture)"""
    data = plain(game.save / "Pair.state.auto.film")
    tag, state, _, count, _ = struct.unpack_from("<8s4I", data)
    sizes = struct.unpack_from(f"<{2 * FILM}H", data, 24)
    assert tag == b"BIRDFLM1" and sizes == (8, 4) * count + (0, 0) * (FILM - count)
    assert len(data) == 24 + 4 * FILM + 64 * count
    return state, [struct.unpack_from("<H", data, 24 + 4 * FILM + 64 * i)[0] for i in range(count)]


def films(game, stop=None, term=False):
    """The films' own process, which a power off ends with TERM."""
    env = dict(PATH="/usr/bin:/bin", CHECK_ROOT="/", CHECK_LOG=str(game.steps))
    game.steps.unlink(missing_ok=True)
    if stop:
        env["CHECK_STOP"] = str(stop)
    if term:
        env["CHECK_TERM"] = "1"
    p = subprocess.run([*game.command, "--bird-write-save", "films"], env=env, cwd=game.folder,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    assert p.returncode == (-signal.SIGKILL if stop and not term else 0), (p, stop)
    return len(game.steps.read_text().splitlines()) if game.steps.exists() else 0


def waiting():
    return sorted(RUN.glob("film-*"))


def check_film(game):
    """The film lands after its state, on its own, and no fault of it costs the state."""
    named = lambda data: struct.unpack_from("<I", data, len(data) - 16)[0]
    game.put({})
    one, _ = leave(game)
    first = (one / "0.data").read_bytes()
    (one / "recap").write_bytes(ring(0, 45))
    write(game, one)
    # The claim is gone, which is all that a power off waits for.
    assert not claims() and len(waiting()) == 1 and not (game.save / "Pair.state.auto.film").exists()
    films(game)
    assert not waiting() and film(game) == (named(first), list(range(45)))
    two, _ = leave(game)
    left = game.files()
    state = (two / "0.data").read_bytes()
    handed = dict(snapshot(two), recap=(ring(named(first), 5), 1))
    old = named(first), list(range(45))
    both = named(state), list(range(2, 45)) + list(range(5))
    steps = game.steps_of(game, two, left, handed)
    for n in range(1, steps + 1):
        for path in waiting():
            path.unlink()
        game.put(left)
        restore(two, handed)
        write(game, two, stop=n)
        assert plain(game.auto) in (first, state) and film(game) == old, n
        if claims():
            write(game, two)
        assert not claims() and plain(game.auto) == state and len(waiting()) == 1, n
        settled(game)
    ready, = waiting()
    data, after = ready.read_bytes(), game.files()
    ends = films(game)
    assert film(game) == both
    for term in (False, True):
        for n in range(1, ends + 1):
            for path in waiting():
                path.unlink()
            game.put(after)
            ready.write_bytes(data)
            films(game, n, term)
            assert plain(game.auto) == state and film(game) in (old, both), (n, term)
            # A power off leaves nothing half written on the card.
            assert not term or not list(game.save.glob(".bird-save-*")), n
            films(game)
            assert plain(game.auto) == state and film(game) == both, (n, term)
    # Damaged, cut short or not ours: the state lands without it.
    for bad in (b"", ring(0, 9)[:-1], b"X" + ring(0, 9)[1:], ring(0, 0)):
        game.put(left)
        restore(two, dict(handed, recap=(bad, 1)))
        write(game, two)
        films(game)
        assert not claims() and not waiting() and plain(game.auto) == state
        assert film(game) == old
    print("PASS", steps, "stops with a film,", ends, "in it, each by a kill and by a power off", flush=True)


def plain_of(game, files):
    path = game.folder / "decode"
    path.write_bytes(files["Pair.state.auto"])
    return plain(path)


def steps_of(game, claim, files, handed):
    game.put(files)
    restore(claim, handed)
    write(game, claim)
    return len(game.steps.read_text().splitlines())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("enable Python checks")
    if "CHECK_DISPOSABLE_RUN" not in os.environ or any(RUN.iterdir()):
        raise SystemExit("use the disposable build container with an empty /run/bird")
    stop, core, *command = sys.argv[1:]
    Game.steps_of = staticmethod(steps_of)
    for zipped in (False, True):
        with tempfile.TemporaryDirectory(prefix="bird-handover.") as tmp:
            print("compressed", zipped, flush=True)
            game = Game(Path(tmp), command, Path(core), stop, False, zipped)
            check(game, zipped)
            check_film(game)
            killed_leaving(game)
        with tempfile.TemporaryDirectory(prefix="bird-late.") as tmp:
            print("a core that closes late", flush=True)
            folder = Path(tmp)
            (folder / "core").mkdir()
            game = Game(folder, command, closes_late(Path(core), folder / "core"), stop, False, zipped)
            check(game, zipped)
            killed_leaving(game)
        with tempfile.TemporaryDirectory(prefix="bird-twice.") as tmp:
            asked_twice(Game(Path(tmp), command, Path(core), stop, False, zipped))
