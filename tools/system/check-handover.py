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
            check(Game(Path(tmp), command, Path(core), stop, False, zipped), zipped)
